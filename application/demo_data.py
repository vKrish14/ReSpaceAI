"""Offline, idempotent initialization for the explicitly marked demo dataset."""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from application.config import ROOT
from application.database import store

DEMO_KEY = "respaceai-living-room-demo-v1"
DEMO_PROJECT_ID = str(uuid.uuid5(uuid.NAMESPACE_URL, DEMO_KEY + ":project"))
MANIFEST_PATH = ROOT / "assets" / "demo" / "manifest.json"

# The full bundled catalog is deliberately broader than this room's selection.
DEMO_INVENTORY = {
    "sample-sofa": 1,
    "armchair-breuer": 1,
    "sample-coffee-table": 1,
    "sidetable-met": 1,
    "floorlamp-modern": 1,
}

# Selected catalog cards have clean, relatively isolated source photos. This
# keep list excludes illustrative scans, awkward crops and redundant frames.
CURATED_ASSET_SLUGS = {
    "sofa-parlor", "sofa-studio", "armchair-tiffany", "armchair-rococo", "armchair-breuer",
    "bed-iron", "bed-davanzati", "bedside-antique", "coffee-wheels",
    "coffee-eames", "dining-white", "chair-amsterdam", "desk-writing",
    "chair-office-buerostuhl", "wardrobe-met", "cabinet-met", "bookshelf-saam",
    "sidetable-met", "tv-console", "floorlamp-met", "floorlamp-modern",
}

SAMPLE_CATALOG = [
    ("sample-sofa", "Noma Camel Velvet Sofa", "Sofa", "sofa.jpg", 2.05, .88, .82, "Terracotta", "Velvet, wood", "Scandinavian", "Local furniture photo provided in the sample folder."),
    ("sample-coffee-table", "Oak Lift-Top Coffee Table", "Coffee table", "table.jpg", 1.10, .62, .42, "Natural oak", "Oak veneer", "Contemporary", "Local furniture photo provided in the sample folder."),
    ("sample-writing-desk", "Walnut Writing Desk", "Desk", "desk.jpg", 1.45, .70, .75, "Walnut", "Wood", "Contemporary", "Local furniture photo provided in the sample folder."),
    ("sample-task-chair", "Mesh Ergonomic Task Chair", "Office chair", "chair.jpg", .66, .66, 1.10, "Charcoal", "Mesh, metal", "Modern", "Local furniture photo provided in the sample folder."),
]


def _stable_id(kind: str, slug: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{DEMO_KEY}:{kind}:{slug}"))


def _ensure_sample_assets() -> list[dict]:
    rows = []
    for slug, name, category, filename, length, width, height, colour, material, style, description in SAMPLE_CATALOG:
        source = ROOT / "sample" / filename
        if not source.is_file():
            continue
        target = ROOT / "assets" / "demo" / "catalog" / slug / "original.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file():
            shutil.copy2(source, target)
        rows.append({
            "slug": slug, "name": name, "category": category,
            "length": length, "width": width, "height": height,
            "colour": colour, "material": material, "style": style,
            "description": description, "image": str(target), "cutout": None,
            "image_status": "original-photo",
            "source": {"source_page": "", "license": "Workspace sample asset", "attribution": "Provided in the local ReSpaceAI sample folder"},
        })
    return rows


def _item_record(row: dict) -> dict:
    ident = _stable_id("library", row["slug"])
    source = row.get("source") or {}
    # These are the physical planning envelopes represented in the demo data.
    notes = row.get("description", "") + " Dimensions are demo planning measurements in metres; verify a physical item before real installation."
    return {
        "id": ident, "name": row["name"], "category": row["category"], "quantity": 1,
        "width": float(row["length"]), "depth": float(row["width"]), "height": float(row["height"]),
        "colour": row.get("colour") or "", "material": row.get("material") or "",
        "style": row.get("style") or "", "image_path": row["image"],
        "cutout_path": row.get("cutout"), "notes": notes,
        "source_image_url": source.get("source_page") or None,
        "source_license": source.get("license") or "Local sample asset",
    }


def _ensure_library(items: list[dict]) -> None:
    existing = {row["id"]: row for row in store.library_items()}
    for item in items:
        ident = item["id"]
        if ident not in existing:
            store.save_library_item(item)
        else:
            current = existing[ident]
            current_image = current.get("image_path")
            repaired = {}
            if not current_image or not Path(current_image).is_file():
                repaired["image_path"] = item["image_path"]
            for field in ("source_image_url", "source_license"):
                if not current.get(field) and item.get(field): repaired[field] = item[field]
            if not current.get("notes") and item.get("notes"): repaired["notes"] = item["notes"]
            if repaired:
                store.save_library_item({**current, **repaired})


def _ensure_project(manifest: dict) -> None:
    room_source = Path(manifest["room"]["file"])
    if not room_source.is_file():
        raise FileNotFoundError(f"Demo room photograph is missing: {room_source}")
    room_dir = ROOT / "assets" / "rooms" / DEMO_PROJECT_ID
    room_dir.mkdir(parents=True, exist_ok=True)
    room_photo = room_dir / "demo-room.jpg"
    if not room_photo.is_file():
        shutil.copy2(room_source, room_photo)
    now = store.now()
    with store.connect() as conn:
        conn.execute("""INSERT OR IGNORE INTO projects
            (id,name,created_at,updated_at,image_path,style,objective,instruction,room_type,room_notes,palette_json,is_demo)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,1)""",
            (DEMO_PROJECT_ID, "Scandinavian Living Room · Demo", now, now, str(room_photo),
             "Scandinavian", "Conversation-oriented arrangement",
             "A relaxed gathering space with warm oak, soft natural textures, layered seating and an open route from the doorway to the windows.",
             "Living room", "Keep the north window clear. Main entrance is on the south wall; leave a comfortable path into the room.",
             json.dumps(["Warm white", "Natural oak", "Muted sage", "Terracotta"])))
        conn.execute("UPDATE projects SET is_demo=1 WHERE id=?", (DEMO_PROJECT_ID,))
    project = store.get_project(DEMO_PROJECT_ID)
    room = json.loads(project["room_json"] or "{}")
    if not room.get("length") or not room.get("width"):
        data = {
            "length": 5.6, "width": 4.8, "ceiling_height": 2.7,
            "image_paths": [str(room_photo)],
            "openings": [
                {"kind": "door", "wall": "south", "offset": .35, "width": .9, "swing": "in", "keepout": .85},
                {"kind": "window", "wall": "north", "offset": 1.8, "width": 1.8, "swing": "fixed", "keepout": .15},
            ],
        }
        store.update_project(DEMO_PROJECT_ID, image_path=str(room_photo), room_json=json.dumps(data))
    elif not project.get("image_path") or not Path(project["image_path"]).is_file():
        store.update_project(DEMO_PROJECT_ID, image_path=str(room_photo), room_json=json.dumps({**room, "image_paths": [str(room_photo)]}))
    (ROOT / "storage" / "projects" / DEMO_PROJECT_ID).mkdir(parents=True, exist_ok=True)


def _ensure_inventory(items: list[dict]) -> None:
    rows_by_slug = {row["slug"]: row for row in items}
    current = store.get_project(DEMO_PROJECT_ID)["furniture"]
    associated = {item.get("source_library_id"): item for item in current if item.get("source_library_id")}
    for slug, quantity in DEMO_INVENTORY.items():
        row = rows_by_slug.get(slug)
        if not row:
            continue
        library_id = _stable_id("library", slug)
        if library_id in associated:
            continue
        imported = store.import_library_item(DEMO_PROJECT_ID, library_id)
        item = next(item for item in store.get_project(DEMO_PROJECT_ID)["furniture"] if item["id"] == imported)
        store.save_furniture(DEMO_PROJECT_ID, {**item, "quantity": quantity})


def ensure_demo_data(*, ensure_layouts: bool = True) -> str | None:
    """Repair missing demo records from local files; never download or run AI here."""
    try:
        store.init_db()
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        asset_rows = [row for row in manifest.get("items", []) if row.get("slug") in CURATED_ASSET_SLUGS
                      and row.get("image") and Path(row["image"]).is_file()]
        asset_rows.extend(_ensure_sample_assets())
        if len(asset_rows) < 20 or not Path(manifest.get("room", {}).get("file", "")).is_file():
            return None
        rows_by_slug = {row["slug"]: row for row in asset_rows}
        if not DEMO_INVENTORY.keys() <= rows_by_slug.keys():
            return None
        items = [_item_record(row) for row in asset_rows]
        _ensure_library(items)
        _ensure_project(manifest)
        _ensure_inventory(asset_rows)
        if ensure_layouts:
            _ensure_layouts()
        return DEMO_PROJECT_ID
    except Exception:
        # The rest of the app remains available if a demo photo/record is damaged.
        return None


def _ensure_layouts() -> None:
    project = store.get_project(DEMO_PROJECT_ID)
    if not project or len(project.get("layouts", [])) >= 3:
        return
    room = json.loads(project["room_json"] or "{}")
    from application.backend.layout_engine import conversation_layout, generate, score, score_explanation, validate
    lengths, width = float(room.get("length", 0)), float(room.get("width", 0))
    clearance = .45
    objective = project.get("objective", "Conversation-oriented arrangement")
    guided = conversation_layout(project["furniture"], lengths, width, room.get("openings", []), clearance)
    candidates = []
    if guided and not validate(guided, lengths, width, room.get("openings", []), clearance):
        candidates.append((260, guided, True))
    candidates.extend((263 + index, placements, False) for index, placements in enumerate(
        generate(project["furniture"], lengths, width, room.get("openings", []),
                 clearance, seed=263, count=4, attempts=1800, objective=objective)))
    signatures=set()
    saved=0
    for seed, placements, is_guided in candidates:
        if validate(placements, lengths, width, room.get("openings", []), clearance):
            continue
        signature=tuple((p['id'],round(p['x'],2),round(p['y'],2),p.get('rotation',0)) for p in placements)
        if signature in signatures: continue
        signatures.add(signature)
        value = score(placements, lengths, width, objective, clearance)
        reason = ("DEMO · Guided seating arrangement · " if is_guided else "DEMO · ") + score_explanation(placements, lengths, width, objective, value)
        ident=store.save_layout(DEMO_PROJECT_ID, seed, value, reason, placements)
        if is_guided: store.toggle_favourite('layouts', ident)
        saved+=1
        if saved>=4: break


def reset_demo_data() -> str | None:
    """Reset only the clearly marked demo project; keep the global catalog records."""
    project = store.get_project(DEMO_PROJECT_ID)
    if project:
        store.delete_project(DEMO_PROJECT_ID)
    return ensure_demo_data(ensure_layouts=True)

