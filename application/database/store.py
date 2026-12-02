from __future__ import annotations
import json, sqlite3, uuid, shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from application.config import DB_PATH, ROOT

@contextmanager
def connect():
    c=sqlite3.connect(DB_PATH); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback(); raise
    finally:
        c.close()

def init_db():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,room_json TEXT NOT NULL DEFAULT '{}',image_path TEXT,style TEXT NOT NULL DEFAULT 'Contemporary',objective TEXT NOT NULL DEFAULT 'Preserve walking paths',instruction TEXT NOT NULL DEFAULT '',room_type TEXT NOT NULL DEFAULT 'Living room',room_notes TEXT NOT NULL DEFAULT '',palette_json TEXT NOT NULL DEFAULT '[]',is_demo INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS furniture(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,name TEXT NOT NULL,category TEXT NOT NULL,quantity INTEGER NOT NULL,width REAL NOT NULL,depth REAL NOT NULL,height REAL NOT NULL,colour TEXT,material TEXT,style TEXT,image_path TEXT,cutout_path TEXT,notes TEXT,source_library_id TEXT REFERENCES furniture_library(id) ON DELETE SET NULL,source_image_url TEXT,source_license TEXT,image_processing_status TEXT);
        CREATE TABLE IF NOT EXISTS furniture_library(id TEXT PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,quantity INTEGER NOT NULL,width REAL NOT NULL,depth REAL NOT NULL,height REAL NOT NULL,colour TEXT,material TEXT,style TEXT,image_path TEXT,cutout_path TEXT,notes TEXT,created_at TEXT NOT NULL,source_image_url TEXT,source_license TEXT,image_processing_status TEXT);
        CREATE TABLE IF NOT EXISTS rooms(id TEXT PRIMARY KEY,project_id TEXT NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,room_type TEXT NOT NULL,length REAL NOT NULL,width REAL NOT NULL,ceiling_height REAL,openings_json TEXT NOT NULL DEFAULT '[]',photo_paths_json TEXT NOT NULL DEFAULT '[]',notes TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS layouts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,seed INTEGER NOT NULL,score REAL NOT NULL,explanation TEXT NOT NULL,placements_json TEXT NOT NULL,created_at TEXT NOT NULL,favourite INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS generations(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,layout_id TEXT REFERENCES layouts(id) ON DELETE SET NULL,seed INTEGER NOT NULL,method TEXT NOT NULL,prompt TEXT NOT NULL,image_path TEXT NOT NULL,created_at TEXT NOT NULL,favourite INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,event TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL);
        ''')
        # Rebuild two early-version tables to add relationships omitted by v1.
        event_fks=c.execute('PRAGMA foreign_key_list(events)').fetchall()
        if not any(r['table']=='projects' and r['from']=='project_id' for r in event_fks):
            c.execute('CREATE TABLE events_new(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,event TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL)')
            c.execute('INSERT INTO events_new SELECT e.id,e.project_id,e.event,e.payload,e.created_at FROM events e WHERE e.project_id IS NULL OR EXISTS(SELECT 1 FROM projects p WHERE p.id=e.project_id)')
            c.execute('DROP TABLE events'); c.execute('ALTER TABLE events_new RENAME TO events')
        gen_fks=c.execute('PRAGMA foreign_key_list(generations)').fetchall()
        if not any(r['table']=='layouts' and r['from']=='layout_id' for r in gen_fks):
            c.execute('CREATE TABLE generations_new(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,layout_id TEXT REFERENCES layouts(id) ON DELETE SET NULL,seed INTEGER NOT NULL,method TEXT NOT NULL,prompt TEXT NOT NULL,image_path TEXT NOT NULL,created_at TEXT NOT NULL,favourite INTEGER NOT NULL DEFAULT 0)')
            c.execute('''INSERT INTO generations_new SELECT g.id,g.project_id,CASE WHEN g.layout_id IS NULL OR EXISTS(SELECT 1 FROM layouts l WHERE l.id=g.layout_id) THEN g.layout_id ELSE NULL END,g.seed,g.method,g.prompt,g.image_path,g.created_at,g.favourite FROM generations g WHERE EXISTS(SELECT 1 FROM projects p WHERE p.id=g.project_id)''')
            c.execute('DROP TABLE generations'); c.execute('ALTER TABLE generations_new RENAME TO generations')
        # Safe additive migrations for databases created by earlier app versions.
        for table, col, decl in [('projects','room_type',"TEXT NOT NULL DEFAULT 'Living room'"),('projects','room_notes',"TEXT NOT NULL DEFAULT ''"),('projects','palette_json',"TEXT NOT NULL DEFAULT '[]'")]:
            have={r[1] for r in c.execute(f'PRAGMA table_info({table})')}
            if col not in have: c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {decl}')
        project_columns={r[1] for r in c.execute('PRAGMA table_info(projects)')}
        if 'is_demo' not in project_columns: c.execute('ALTER TABLE projects ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0')
        furniture_columns={r[1] for r in c.execute('PRAGMA table_info(furniture)')}
        if 'source_library_id' not in furniture_columns:
            c.execute('ALTER TABLE furniture ADD COLUMN source_library_id TEXT REFERENCES furniture_library(id) ON DELETE SET NULL')
        if 'source_image_url' not in furniture_columns: c.execute('ALTER TABLE furniture ADD COLUMN source_image_url TEXT')
        if 'source_license' not in furniture_columns: c.execute('ALTER TABLE furniture ADD COLUMN source_license TEXT')
        if 'image_processing_status' not in furniture_columns: c.execute('ALTER TABLE furniture ADD COLUMN image_processing_status TEXT')
        library_columns={r[1] for r in c.execute('PRAGMA table_info(furniture_library)')}
        if 'source_image_url' not in library_columns: c.execute('ALTER TABLE furniture_library ADD COLUMN source_image_url TEXT')
        if 'source_license' not in library_columns: c.execute('ALTER TABLE furniture_library ADD COLUMN source_license TEXT')
        if 'image_processing_status' not in library_columns: c.execute('ALTER TABLE furniture_library ADD COLUMN image_processing_status TEXT')
        c.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_furniture_project_library_source ON furniture(project_id,source_library_id) WHERE source_library_id IS NOT NULL')
        for row in c.execute('SELECT id,room_json,room_type,room_notes FROM projects').fetchall():
            try: room=json.loads(row['room_json'] or '{}')
            except (TypeError,json.JSONDecodeError): continue
            if room.get('length') and room.get('width'):
                c.execute('''INSERT OR IGNORE INTO rooms(id,project_id,room_type,length,width,ceiling_height,openings_json,photo_paths_json,notes,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)''',(str(uuid.uuid4()),row['id'],row['room_type'],room['length'],room['width'],room.get('ceiling_height'),json.dumps(room.get('openings',[])),json.dumps(room.get('image_paths',[])),row['room_notes'],now()))

def now(): return datetime.now(timezone.utc).isoformat()
def create_project(name,room_type='Living room'):
    pid=str(uuid.uuid4()); t=now()
    with connect() as c: c.execute("INSERT INTO projects(id,name,created_at,updated_at,room_type) VALUES(?,?,?,?,?)",(pid,name,t,t,room_type))
    (ROOT/'storage/projects'/pid).mkdir(parents=True,exist_ok=True)
    log_event(pid,"project_created",{"name":name}); return pid
def log_event(pid,event,payload):
    with connect() as c: c.execute("INSERT INTO events(project_id,event,payload,created_at) VALUES(?,?,?,?)",(pid,event,json.dumps(payload),now()))
def projects():
    with connect() as c: return [dict(r) for r in c.execute("SELECT p.*, (SELECT COUNT(*) FROM furniture f WHERE f.project_id=p.id) furniture_count, (SELECT COUNT(*) FROM layouts l WHERE l.project_id=p.id) layout_count, (SELECT COUNT(*) FROM generations g WHERE g.project_id=p.id) generation_count FROM projects p ORDER BY updated_at DESC")]
def get_project(pid):
    with connect() as c:
        row=c.execute("SELECT * FROM projects WHERE id=?",(pid,)).fetchone()
        if not row: return None
        out=dict(row); out['room']=(dict(c.execute('SELECT * FROM rooms WHERE project_id=?',(pid,)).fetchone()) if c.execute('SELECT 1 FROM rooms WHERE project_id=?',(pid,)).fetchone() else None); out['furniture']=[dict(x) for x in c.execute("SELECT * FROM furniture WHERE project_id=? ORDER BY rowid",(pid,))]; out['layouts']=[dict(x) for x in c.execute("SELECT * FROM layouts WHERE project_id=? ORDER BY created_at DESC",(pid,))]; out['generations']=[dict(x) for x in c.execute("SELECT * FROM generations WHERE project_id=? ORDER BY created_at DESC",(pid,))]; return out
def update_project(pid, **fields):
    allowed={"name","room_json","image_path","style","objective","instruction","room_type","room_notes","palette_json"}; fields={k:v for k,v in fields.items() if k in allowed}
    if not fields:return
    fields['updated_at']=now()
    with connect() as c:
        c.execute("UPDATE projects SET "+", ".join(f"{k}=?" for k in fields)+" WHERE id=?",(*fields.values(),pid))
        if 'room_json' in fields:
            room=json.loads(fields['room_json'] or '{}'); project=c.execute('SELECT room_type,room_notes FROM projects WHERE id=?',(pid,)).fetchone()
            if room.get('length') and room.get('width'):
                c.execute('''INSERT INTO rooms(id,project_id,room_type,length,width,ceiling_height,openings_json,photo_paths_json,notes,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET room_type=excluded.room_type,length=excluded.length,width=excluded.width,ceiling_height=excluded.ceiling_height,openings_json=excluded.openings_json,photo_paths_json=excluded.photo_paths_json,notes=excluded.notes,updated_at=excluded.updated_at''',
                (str(uuid.uuid4()),pid,project['room_type'],room['length'],room['width'],room.get('ceiling_height'),json.dumps(room.get('openings',[])),json.dumps(room.get('image_paths',[])),project['room_notes'],now()))
    log_event(pid,"project_updated",fields)
def save_furniture(pid,item):
    d=item.model_dump() if hasattr(item,"model_dump") else dict(item); d['project_id']=pid
    for key in ('source_library_id','source_image_url','source_license'): d.setdefault(key,None)
    d.setdefault('image_processing_status','photo-only · original preserved')
    with connect() as c:
        c.execute("""INSERT INTO furniture(id,project_id,name,category,quantity,width,depth,height,colour,material,style,image_path,cutout_path,notes,source_library_id,source_image_url,source_license,image_processing_status)
        VALUES(:id,:project_id,:name,:category,:quantity,:width,:depth,:height,:colour,:material,:style,:image_path,:cutout_path,:notes,:source_library_id,:source_image_url,:source_license,:image_processing_status)
        ON CONFLICT(id) DO UPDATE SET project_id=excluded.project_id,name=excluded.name,category=excluded.category,quantity=excluded.quantity,width=excluded.width,depth=excluded.depth,height=excluded.height,colour=excluded.colour,material=excluded.material,style=excluded.style,image_path=excluded.image_path,cutout_path=excluded.cutout_path,notes=excluded.notes,source_library_id=excluded.source_library_id,source_image_url=excluded.source_image_url,source_license=excluded.source_license,image_processing_status=excluded.image_processing_status""",d)
    log_event(pid,"furniture_saved",{"id":d['id'],"name":d['name']})
def delete_furniture(item_id):
    with connect() as c:
        row=c.execute('SELECT project_id,image_path,cutout_path FROM furniture WHERE id=?',(item_id,)).fetchone()
        c.execute("DELETE FROM furniture WHERE id=?",(item_id,))
    if row:
        project_assets=(ROOT/'assets/furniture'/row['project_id']).resolve()
        for value in (row['image_path'],row['cutout_path']):
            if value:
                path=Path(value).resolve()
                if path.is_relative_to(project_assets) and path.is_file():
                    try:
                        path.unlink()
                        if path.parent != project_assets: path.parent.rmdir()
                    except OSError: pass
        try: project_assets.rmdir()
        except OSError: pass
def library_items():
    with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM furniture_library ORDER BY name COLLATE NOCASE')]
def save_library_item(item):
    d=item.model_dump() if hasattr(item,'model_dump') else dict(item); d.setdefault('quantity',1); d.setdefault('height',.8); d.setdefault('colour',''); d.setdefault('material',''); d.setdefault('style',''); d.setdefault('image_path',None); d.setdefault('cutout_path',None); d.setdefault('notes',''); d.setdefault('source_image_url',None); d.setdefault('source_license',None); d.setdefault('image_processing_status','photo-only · original preserved')
    root=(ROOT/'assets/furniture/library'/d['id']).resolve(); root.mkdir(parents=True,exist_ok=True)
    for field in ('image_path','cutout_path'):
        value=d.get(field)
        if value and Path(value).exists():
            source=Path(value).resolve()
            if not source.is_relative_to((ROOT/'assets/furniture/library').resolve()):
                dest=root/(field+source.suffix); shutil.copy2(source,dest); d[field]=str(dest)
    with connect() as c:
        c.execute('''INSERT INTO furniture_library(id,name,category,quantity,width,depth,height,colour,material,style,image_path,cutout_path,notes,created_at,source_image_url,source_license,image_processing_status)
        VALUES(:id,:name,:category,:quantity,:width,:depth,:height,:colour,:material,:style,:image_path,:cutout_path,:notes,:created_at,:source_image_url,:source_license,:image_processing_status)
        ON CONFLICT(id) DO UPDATE SET name=excluded.name,category=excluded.category,quantity=excluded.quantity,width=excluded.width,depth=excluded.depth,height=excluded.height,colour=excluded.colour,material=excluded.material,style=excluded.style,image_path=excluded.image_path,cutout_path=excluded.cutout_path,notes=excluded.notes,created_at=excluded.created_at,source_image_url=excluded.source_image_url,source_license=excluded.source_license,image_processing_status=excluded.image_processing_status''',{**d,'created_at':now()})
def import_library_item(pid,item_id):
    with connect() as c: row=c.execute('SELECT * FROM furniture_library WHERE id=?',(item_id,)).fetchone()
    if not row: raise KeyError('Furniture item no longer exists in the saved library.')
    with connect() as c:
        existing=c.execute('SELECT id FROM furniture WHERE project_id=? AND source_library_id=?',(pid,item_id)).fetchone()
    if existing: return existing['id']
    d=dict(row); d['id']=str(uuid.uuid4()); d.pop('created_at',None); d['source_library_id']=item_id
    project_dir=(ROOT/'assets/furniture'/pid/d['id']).resolve()
    for field in ('image_path','cutout_path'):
        source_value=d.get(field)
        if source_value and Path(source_value).is_file():
            source=Path(source_value).resolve()
            project_dir.mkdir(parents=True,exist_ok=True)
            copied=project_dir/(field+source.suffix)
            shutil.copy2(source,copied)
            d[field]=str(copied)
    try:
        save_furniture(pid,d)
    except Exception:
        shutil.rmtree(project_dir,ignore_errors=True)
        with connect() as c:
            existing=c.execute('SELECT id FROM furniture WHERE project_id=? AND source_library_id=?',(pid,item_id)).fetchone()
        if existing: return existing['id']
        raise
    return d['id']
def delete_library_item(item_id):
    with connect() as c: row=c.execute('SELECT image_path,cutout_path FROM furniture_library WHERE id=?',(item_id,)).fetchone(); c.execute('DELETE FROM furniture_library WHERE id=?',(item_id,))
    if row:
        folders=set()
        for value in (row['image_path'],row['cutout_path']):
            if value:
                path=Path(value).resolve()
                try:
                    library=(ROOT/'assets/furniture/library').resolve()
                    if path.is_relative_to(library): folders.add(path.parent)
                except OSError: pass
        for folder in folders: shutil.rmtree(folder,ignore_errors=True)
def save_layout(pid,seed,score,explanation,placements):
    lid=str(uuid.uuid4())
    with connect() as c: c.execute("INSERT INTO layouts VALUES(?,?,?,?,?,?,?,0)",(lid,pid,seed,score,explanation,json.dumps(placements),now()))
    log_event(pid,"layout_saved",{"id":lid,"seed":seed,"score":score}); return lid
def toggle_favourite(table,ident):
    if table not in {"layouts","generations"}: raise ValueError("Invalid favourite type")
    with connect() as c: c.execute(f"UPDATE {table} SET favourite=1-favourite WHERE id=?",(ident,))
def save_generation(pid,layout_id,seed,method,prompt,path):
    gid=str(uuid.uuid4())
    with connect() as c: c.execute("INSERT INTO generations VALUES(?,?,?,?,?,?,?,?,0)",(gid,pid,layout_id,seed,method,prompt,str(path),now()))
    log_event(pid,"generation_saved",{"id":gid,"method":method}); return gid
def delete_project(pid):
    try: uuid.UUID(pid)
    except (ValueError,TypeError,AttributeError): raise ValueError('Project ID must be a valid UUID.')
    with connect() as c: c.execute("DELETE FROM projects WHERE id=?",(pid,))
    shutil.rmtree(ROOT/'storage/projects'/pid,ignore_errors=True)
    for base in ('rooms','furniture','masks','generated','previews'):
        shutil.rmtree(ROOT/'assets'/base/pid,ignore_errors=True)
