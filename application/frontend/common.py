from __future__ import annotations
import json, uuid, sys, logging, shutil
from math import isfinite
from pathlib import Path
from urllib.parse import quote
import streamlit as st
from PIL import Image
from application.config import ROOT, CACHE
from application.database import store
from application.schemas.models import Furniture, Room, Opening, DesignRequest
from application.backend.layout_engine import generate, validate, score, score_explanation
from application.backend.floorplan import svg_floorplan
from application.models.model_manager import MANAGER, ModelUnavailable
from application.models.ollama_client import ollama_status
from pydantic import ValidationError

DESIGN_WORKFLOW = [
    ('Room Setup', 'Room Setup'),
    ('Room Analysis', 'Room Analysis'),
    ('Furniture & Inventory', 'Furniture Library'),
    ('Design Preferences', 'Design Intent'),
    ('Layout Studio', 'Layout Studio'),
    ('Visual Studio', 'Visual Studio'),
]


def navigate_to(page):
    """Navigate within the current Streamlit document and keep the project context."""
    st.session_state.page = page
    pid = st.session_state.get('active_project_id') or st.session_state.get('project_id')
    if pid:
        st.session_state.active_project_id = pid
        st.session_state.project_id = pid  # compatibility for existing page modules
    st.query_params['page'] = page
    st.rerun()


def header(kicker,title,sub=''):
    description=f'<p>{sub}</p>' if sub else ''
    st.markdown(f'<div class="page-header"><div class="eyebrow">{kicker}</div><h1>{title}</h1>{description}</div>',unsafe_allow_html=True)

def section_title(title,meta=''):
    tail=f'<span>{meta}</span>' if meta else ''
    st.markdown(f'<div class="section-title"><h2>{title}</h2>{tail}</div>',unsafe_allow_html=True)

def workflow_steps(current):
    compact_labels={'Room Setup':'Room Setup','Room Analysis':'Analysis','Furniture & Inventory':'Furniture','Design Preferences':'Preferences','Layout Studio':'Layouts','Visual Studio':'Visual Studio'}
    cols = st.columns(len(DESIGN_WORKFLOW), gap='small')
    for index, (label, page) in enumerate(DESIGN_WORKFLOW):
        if cols[index].button(
            f'{index + 1:02}  {compact_labels[label]}',
            type='primary' if label == current else 'secondary',
            key=f'workflow_{page.replace(" ", "_")}',
            use_container_width=True,
            help=label,
        ) and label != current:
            navigate_to(page)

def furniture_validation_errors(items, max_placements=20):
    errors=[]; total=0
    for item in items:
        name=item.get('name') or 'Unnamed furniture'
        try:
            quantity=int(item.get('quantity',1))
            dimensions=[float(item.get(key)) for key in ('width','depth','height')]
        except (TypeError,ValueError):
            errors.append(f'{name} needs a positive length, width, height and quantity.')
            continue
        if quantity<1 or any(not isfinite(value) or value<=0 or value>20 for value in dimensions):
            errors.append(f'{name} needs dimensions from 0 to 20 m and a quantity of at least one.')
            continue
        total+=quantity
    if total>max_placements:
        errors.append(f'The current layout generator supports up to {max_placements} physical furniture pieces per layout. Reduce the quantities before generating.')
    return errors

def current_layout_problem(layout, project, clearance=.65):
    """Return why a saved arrangement no longer passes current project checks."""
    try:
        room = json.loads(project.get('room_json') or '{}')
        length, width = float(room['length']), float(room['width'])
        placements = json.loads(layout['placements_json'])
        expected = {item['id']: item for item in project.get('furniture', [])}
        counts = {}
        for placement in placements:
            counts[placement['id']] = counts.get(placement['id'], 0) + 1
        if counts != {ident: int(item['quantity']) for ident, item in expected.items()}:
            return 'The placements do not match current project furniture or quantities.'
        for placement in placements:
            item = expected[placement['id']]
            if any(abs(float(placement.get(key, 0)) - float(item.get(key, 0))) > .001 for key in ('width', 'depth', 'height')):
                return f"{item['name']} dimensions changed after this layout was saved."
        errors = validate(placements, length, width, room.get('openings', []), clearance)
        return '; '.join(errors) if errors else None
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return 'The saved plan is incomplete or the room measurements are missing.'

def is_current_valid_layout(layout, project, clearance=.65):
    return current_layout_problem(layout, project, clearance) is None

def current_layout_score(layout, project, clearance=.65):
    try:
        room=json.loads(project.get('room_json') or '{}')
        placements=json.loads(layout['placements_json'])
        return score(placements,float(room['length']),float(room['width']),project.get('objective','Maximize open space'),clearance)
    except (KeyError,TypeError,ValueError,json.JSONDecodeError):
        return None

def project_visual_signature(project, placements):
    """Hash every saved input that can change a calibrated composite/refinement."""
    import hashlib
    def asset_stamp(value):
        if not value or not Path(value).is_file():
            return None
        path = Path(value).resolve(); stat = path.stat()
        return [str(path), stat.st_size, stat.st_mtime_ns]
    room = json.loads(project.get('room_json') or '{}')
    payload = {
        'photo': asset_stamp(project.get('image_path')),
        'dimensions': [room.get('length'), room.get('width')],
        'openings': room.get('openings', []),
        'floor_plane': room.get('floor_plane'),
        'style': project.get('style'), 'instruction': project.get('instruction'),
        'inventory': sorted([
            [item.get('id'), item.get('quantity'), item.get('width'), item.get('depth'), item.get('height'),
             asset_stamp(item.get('image_path')), asset_stamp(item.get('cutout_path'))]
            for item in project.get('furniture', [])
        ], key=lambda row: str(row[0])),
        'placements': sorted([[p.get(key) for key in ('id', 'x', 'y', 'width', 'depth', 'height', 'rotation')] for p in placements], key=lambda row: (str(row[0]), row[1] or 0, row[2] or 0)),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()

def room_design_signature(project):
    """Bind a generated photo study to the current source image and style inputs."""
    import hashlib
    photo = project.get('image_path') or ''
    digest = hashlib.sha256()
    try:
        with Path(photo).open('rb') as source:
            for block in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(block)
        photo_hash = digest.hexdigest()
    except OSError:
        photo_hash = 'missing'
    payload = {
        'photo_sha256': photo_hash, 'name': project.get('name'),
        'room_type': project.get('room_type'), 'style': project.get('style'),
        'objective': project.get('objective'), 'instruction': project.get('instruction'),
        'palette_json': project.get('palette_json'),
        'furniture': sorted([[item.get('id'), item.get('quantity'), item.get('name'), item.get('colour'), item.get('material')]
                             for item in project.get('furniture', [])], key=lambda row: str(row[0])),
    }
    packed = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(packed).hexdigest()

def is_current_visual_study(generation, project):
    """Check current inputs for either a source-photo design or a legacy floor composite."""
    path = Path(generation.get('image_path') or '')
    prompt = generation.get('prompt') or ''
    if not path.is_file():
        return False
    if 'room-photo-design:v1' in prompt:
        return f'input-signature:{room_design_signature(project)}' in prompt
    if 'floor-plane-calibrated:v1' not in prompt:
        return False
    try:
        layouts = {row['id']: row for row in project.get('layouts', [])}
        layout = layouts.get(generation.get('layout_id'))
        if not layout:
            return False
        room = json.loads(project.get('room_json') or '{}')
        length, width = float(room['length']), float(room['width'])
        plane = room.get('floor_plane')
        from application.backend.image_compositor import validate_floor_plane
        with Image.open(project['image_path']) as source:
            image_size = source.size
        if validate_floor_plane(plane, image_size, project['image_path'], (length, width)):
            return False
        placements = json.loads(layout['placements_json'])
        if current_layout_problem(layout, project, .65):
            return False
        return f'input-signature:{project_visual_signature(project, placements)}' in (generation.get('prompt') or '')
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError):
        return False

def image_save(upload,folder,pid,name):
    if not upload:return None
    dest=ROOT/'assets'/folder/pid; dest.mkdir(parents=True,exist_ok=True); path=dest/name
    try:
        im=Image.open(upload); im.verify(); upload.seek(0); im=Image.open(upload).convert('RGB'); im.thumbnail((4000,4000)); im.save(path,quality=94); return str(path)
    except Exception as e: raise ValueError(f"Could not read this image. Try a valid JPG, PNG, or WEBP file: {e}") from e

def save_reusable_copy(item):
    saved=dict(item); saved['id']=str(uuid.uuid4())
    target=ROOT/'assets/furniture/library'/saved['id']; target.mkdir(parents=True,exist_ok=True)
    for field in ('image_path','cutout_path'):
        source=saved.get(field)
        if source and Path(source).exists():
            dest=target/(field+Path(source).suffix); shutil.copy2(source,dest); saved[field]=str(dest)
    store.save_library_item(saved)
    return saved['id']

def opening_errors(length,width,openings):
    errors=[]
    for i,o in enumerate(openings):
        wall_length=length if o.get('wall') in ('north','south') else width
        offset=float(o.get('offset',0)); span=float(o.get('width',0))
        if offset<0 or span<=0 or offset+span>wall_length+1e-6: errors.append(f"{o.get('kind','Opening').title()} on {o.get('wall')} wall lies outside the measured {wall_length:g} m wall.")
        for prior in openings[:i]:
            if o.get('wall')==prior.get('wall') and offset<float(prior['offset'])+float(prior['width']) and float(prior['offset'])<offset+span: errors.append(f"Openings overlap on the {o.get('wall')} wall.")
    return errors

def active():
    projects = store.projects()
    valid_ids = {item['id'] for item in projects}
    pid = st.session_state.get('active_project_id') or st.session_state.get('project_id')
    if pid not in valid_ids:
        pid = projects[0]['id'] if projects else None
    st.session_state.active_project_id = pid
    st.session_state.project_id = pid  # compatibility for existing page modules
    p = store.get_project(pid) if pid else None
    if not p: st.info('Create a room project from Projects to open the design studio.'); return None
    return p
