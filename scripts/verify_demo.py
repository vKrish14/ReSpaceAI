"""Check the real seeded demo, relationships, layouts, visual output, and idempotence."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from application.backend.image_compositor import valid_transparent_cutout, validate_floor_plane
from application.backend.layout_engine import validate, score
from application.database import store
from application.demo_data import (
    CURATED_ASSET_SLUGS,
    DEMO_PROJECT_ID,
    SAMPLE_CATALOG,
    _stable_id,
    ensure_demo_data,
)
from application.frontend.common import is_current_visual_study


def main() -> int:
    store.init_db()
    projects_before = {p["id"] for p in store.projects()}
    count_before = len(store.library_items())
    assert ensure_demo_data() == DEMO_PROJECT_ID
    count_once = len(store.library_items())
    assert ensure_demo_data() == DEMO_PROJECT_ID
    count_twice = len(store.library_items())
    assert count_once == count_twice
    assert count_twice >= 20

    project = store.get_project(DEMO_PROJECT_ID)
    assert project and project.get("is_demo")
    room = json.loads(project["room_json"])
    assert room.get("length") and room.get("width") and len(room.get("openings", [])) >= 2
    assert project.get("image_path") and Path(project["image_path"]).is_file()
    assert Path(project["image_path"]).resolve().is_relative_to(ROOT.resolve())
    expected = {item["source_library_id"] for item in project["furniture"]}
    library_by_id = {item["id"]: item for item in store.library_items()}
    assert len(project["furniture"]) == 5 and None not in expected
    item_checks = []
    for item in project["furniture"]:
        source = library_by_id[item["source_library_id"]]
        assert item["quantity"] > 0
        assert all(float(item[field]) > 0 for field in ("width", "depth", "height"))
        assert item["width"] == source["width"] and item["depth"] == source["depth"] and item["height"] == source["height"]
        for field in ("image_path", "cutout_path"):
            if item.get(field):
                path = Path(item[field])
                assert path.is_file() and path.resolve().is_relative_to(ROOT.resolve())
        if item.get("image_path"):
            with Image.open(item["image_path"]) as image: image.verify()
        item_checks.append({"name": item["name"], "library_id": source["id"],
                            "quantity": item["quantity"], "photo_exists": bool(item.get("image_path") and Path(item["image_path"]).is_file()),
                            "cutout_valid": valid_transparent_cutout(item.get("cutout_path")),
                            "dimensions_m": [item["width"], item["depth"], item["height"]]})

    valid_layouts = []
    signatures = set()
    for layout in project["layouts"]:
        placements = json.loads(layout["placements_json"])
        errors = validate(placements, room["length"], room["width"], room["openings"], .45)
        ids = {placement["id"] for placement in placements}
        match = ids == {item["id"] for item in project["furniture"]} and len(placements) == len(project["furniture"])
        signature = tuple(sorted((p["id"], round(p["x"], 2), round(p["y"], 2), p.get("rotation", 0)) for p in placements))
        signatures.add(signature)
        current_score = score(placements,room["length"],room["width"],project["objective"],.45)
        valid = not errors and match and 0 <= float(current_score) <= 100
        assert valid, {"layout": layout["id"], "errors": errors, "inventory_match": match}
        valid_layouts.append({"id": layout["id"], "score": current_score, "stored_score": layout["score"], "placements": len(placements), "valid": valid})
    assert len(valid_layouts) >= 3 and len(signatures) == len(valid_layouts)
    selected = next((layout for layout in project["layouts"] if layout.get("favourite")), project["layouts"][0])
    final_visual = next((generation for generation in project["generations"]
                         if generation.get("layout_id") == selected["id"]
                         and generation.get("method") == "Reference composite"
                         and is_current_visual_study(generation, project)
                         and Path(generation["image_path"]).is_file()), None)
    with Image.open(project["image_path"]) as room_photo:
        calibration_error = validate_floor_plane(room.get("floor_plane"), room_photo.size, project["image_path"], (room["length"], room["width"]))
    calibration_cache_path = ROOT / "assets" / "masks" / DEMO_PROJECT_ID / "floor_calibration.json"
    automatic_calibration = None
    if calibration_cache_path.is_file():
        try:
            record = json.loads(calibration_cache_path.read_text(encoding="utf-8"))
            from application.backend.floor_calibration import photo_fingerprint
            digest, _ = photo_fingerprint(project["image_path"])
            if (record.get("analysis_version") == 2 and record.get("source_sha256") == digest
                    and record.get("image_size") == list(room_photo.size)
                    and record.get("room_dimensions_m") == [room["length"], room["width"]]):
                automatic_calibration = {
                    "status": record.get("status"), "reason": record.get("reason"),
                    "confidence_evidence": record.get("evidence"),
                    "relative_depth_evidence": record.get("relative_depth_evidence"),
                    "source_sha256": digest, "image_size": record.get("image_size"),
                    "room_dimensions_m": record.get("room_dimensions_m"),
                }
                if record.get("status") == "Calibration unavailable":
                    assert calibration_error, "Automatic floor analysis rejected the photograph but a current calibration is still persisted."
        except (OSError, ValueError, TypeError):
            automatic_calibration = {"status": "Unreadable cache", "reason": "The cached photo analysis could not be checked."}
    if final_visual:
        assert not calibration_error, "A current visual exists without valid photo calibration."
    else:
        assert calibration_error, "The demo should only lack a visual when an explicit quality prerequisite is missing."
    # Catalog furniture may legitimately have no processed cutout yet. Such an
    # asset is reported in item_checks and blocks image composition in Visual
    # Studio; it must not make project/library/layout verification fail.
    assert all(not item.get("cutout_path") or valid_transparent_cutout(item.get("cutout_path"))
               for item in project["furniture"])
    if final_visual:
        assert all(valid_transparent_cutout(item.get("cutout_path")) for item in project["furniture"])
        with Image.open(final_visual["image_path"]) as visual:
            visual.verify()

    # Verify association removal against the real global record, then clean up
    # the temporary project and confirm the demo and user projects are intact.
    source = library_by_id[next(iter(expected))]
    source_photo = Path(source["image_path"])
    temp_project = store.create_project("Temporary demo safety verification", "Living room")
    try:
        furniture_id = store.import_library_item(temp_project, source["id"])
        store.delete_furniture(furniture_id)
        retained = next(item for item in store.library_items() if item["id"] == source["id"])
        assert Path(retained["image_path"]).is_file() == source_photo.is_file()
    finally:
        store.delete_project(temp_project)
    assert {p["id"] for p in store.projects()} == projects_before | {DEMO_PROJECT_ID}
    assert len(store.library_items()) == count_twice

    report_path = ROOT / "assets" / "demo" / "validation.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    demo_ids = {_stable_id("library", slug) for slug in CURATED_ASSET_SLUGS | {row[0] for row in SAMPLE_CATALOG}}
    # Keep the summary current when the verifier is run after the preparer;
    # older reports could otherwise retain a stale demo_item_count of zero.
    report.setdefault("library", {})["item_count"] = count_twice
    report["library"]["demo_item_count"] = sum(item_id in library_by_id for item_id in demo_ids)
    report["library"]["photo_count"] = sum(bool(item.get("image_path") and Path(item["image_path"]).is_file()) for item in library_by_id.values())
    report["library"]["categories"] = sorted({item["category"] for item in library_by_id.values()})
    report["workflow_validation"] = {
        "idempotent_library_count_first_second_run": [count_once, count_twice],
        "project_persisted": True,
        "room_photo_decodes": True,
        "project_furniture": item_checks,
        "layouts": valid_layouts,
        "all_layouts_geometrically_valid": True,
        "unique_layout_count": len(signatures),
        "selected_layout_id": selected["id"],
        "selected_layout_visual": final_visual["image_path"] if final_visual else None,
        "visual_transformation_state": "calibrated visual saved" if final_visual else "not generated · " + calibration_error,
        "automatic_floor_calibration": automatic_calibration,
        "historical_uncalibrated_outputs_excluded": sum("floor-plane-calibrated:v1" not in (generation.get("prompt") or "") for generation in project["generations"]),
        "project_removal_preserves_global_library_image": True,
        "preexisting_projects_preserved": True,
        "library_count_before_demo_seed": count_before,
    }
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"PASS · {len(store.library_items())} global library items · 5 demo associations · {len(valid_layouts)} distinct valid layouts")
    print("PASS · selected layout matches current inventory and geometry")
    if final_visual:
        print(f"PASS · calibrated visual matches selected layout · {final_visual['image_path']}")
    else:
        print(f"PASS · visual quality gate blocked uncalibrated output · {calibration_error}")
    print("PASS · repeat startup creates no duplicates · project removal leaves the library item intact")
    print(f"Report · {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

