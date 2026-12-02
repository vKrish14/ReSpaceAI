"""Prepare cached, verified outputs for ReSpaceAI's ready-to-open local demo."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageFilter
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from application.config import ROOT
from application.database import store
from application.demo_data import (CURATED_ASSET_SLUGS, DEMO_PROJECT_ID, SAMPLE_CATALOG,
                                   _stable_id, ensure_demo_data)
from application.backend.layout_engine import validate, score
from application.frontend.common import project_visual_signature


def _neutral_backdrop_matte(source: str | Path, destination: str | Path) -> str:
    """Remove the neutral studio backdrop from the lamp photo, retaining its dark stem."""
    original = Image.open(source).convert("RGB")
    pixels = np.asarray(original, dtype=np.int16)
    chroma = pixels.max(axis=2) - pixels.min(axis=2)
    luminance = pixels.mean(axis=2)
    # This photo has an evenly lit, neutral gray studio background. The lamp's
    # black metal stem is retained by the low-luminance guard.
    yy, xx = np.indices(chroma.shape)
    # The source is a single lamp against a neutral gray field. Restrict the
    # matte to its photographed bounds, key neutral gray pixels, and retain the
    # chromatic shade plus the very dark stem and base.
    lamp_roi = (xx >= 250) & (xx <= 680) & (yy >= 75) & (yy <= 1160)
    foreground = lamp_roi & ((chroma >= 16) | (luminance < 30) | (luminance > 210))
    alpha = np.where(foreground, 255, 0).astype(np.uint8)
    alpha_image = Image.fromarray(alpha, mode="L").filter(ImageFilter.GaussianBlur(.45))
    output = original.convert("RGBA")
    output.putalpha(alpha_image)
    bounds = alpha_image.point(lambda value: 255 if value > 24 else 0).getbbox()
    if bounds:
        output = output.crop(bounds)
    output.save(destination)
    from application.backend.image_compositor import valid_transparent_cutout
    if not valid_transparent_cutout(destination):
        Path(destination).unlink(missing_ok=True)
        raise RuntimeError("The neutral-background matte did not pass foreground transparency validation.")
    return str(destination)


def _breuer_chair_matte(source: str | Path, destination: str | Path) -> str:
    """Separate the orange tubular-steel chair from its neutral product-photo field."""
    original = Image.open(source).convert("RGB")
    pixels = np.asarray(original, dtype=np.int16)
    chroma = pixels.max(axis=2) - pixels.min(axis=2)
    luminance = pixels.mean(axis=2)
    yy, xx = np.indices(chroma.shape)
    # This source photo is 600x800 with the chair isolated in the center. Its
    # orange upholstery and dark frame distinguish it from the pale gray field;
    # a narrow dilation recovers the bright chrome tubes at those edges.
    roi = (xx >= 108) & (xx <= 490) & (yy >= 248) & (yy <= 670)
    from scipy import ndimage
    core = roi & ((chroma >= 18) | (luminance < 112))
    foreground = roi & ndimage.binary_dilation(core, iterations=6)
    alpha_image = Image.fromarray(np.where(foreground, 255, 0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(.45))
    output = original.convert("RGBA")
    output.putalpha(alpha_image)
    bounds = alpha_image.point(lambda value: 255 if value > 24 else 0).getbbox()
    if bounds: output = output.crop(bounds)
    output.save(destination)
    from application.backend.image_compositor import valid_transparent_cutout
    if not valid_transparent_cutout(destination):
        Path(destination).unlink(missing_ok=True)
        raise RuntimeError("The chair matte did not pass foreground transparency validation.")
    return str(destination)


def main() -> int:
    pid = ensure_demo_data(ensure_layouts=True)
    if not pid:
        raise RuntimeError("The local demo dataset could not be initialized; see assets/demo/manifest.json and required photo files.")
    project = store.get_project(pid)
    room = json.loads(project["room_json"])
    image_path = Path(project["image_path"])
    if image_path.drive.upper() != "F:":
        raise RuntimeError(f"Demo room photo escaped the F: storage policy: {image_path}")

    from application.backend.furniture_manager import extraction_status, extract_background
    status = extraction_status()
    extraction_results = []
    for item in project["furniture"]:
        if not item.get("image_path") or not Path(item["image_path"]).is_file():
            extraction_results.append({"name": item["name"], "state": "missing-photo"})
            continue
        cutout_ok = False
        if item.get("cutout_path") and Path(item["cutout_path"]).is_file():
            from application.backend.image_compositor import valid_transparent_cutout
            cutout_ok = valid_transparent_cutout(item["cutout_path"])
        if not cutout_ok and status["ready"]:
            try:
                cutout = extract_background(item["image_path"], pid, item["id"])
                store.save_furniture(pid, {**item, "cutout_path": cutout})
                cutout_ok = True
                # Also preserve the reusable foreground in the global catalog for future demo resets.
                library = next((entry for entry in store.library_items() if entry["id"] == item.get("source_library_id")), None)
                if library and not library.get("cutout_path"):
                    library_cutout = extract_background(library["image_path"], "library", library["id"])
                    store.save_library_item({**library, "cutout_path": library_cutout})
                print(f"Foreground extracted · {item['name']}")
            except Exception as exc:
                print(f"Foreground extraction unavailable · {item['name']}: {type(exc).__name__}: {exc}")
                if item.get("source_library_id") and "floor lamp" in str(item.get("name", "")).casefold():
                    try:
                        cutout = _neutral_backdrop_matte(item["image_path"], ROOT / "assets" / "furniture" / pid / f"{item['id']}_foreground.png")
                        status_label = "Neutral studio-background matte · transparency validated"
                        store.save_furniture(pid, {**item, "cutout_path": cutout, "image_processing_status": status_label})
                        library = next((entry for entry in store.library_items() if entry["id"] == item["source_library_id"]), None)
                        if library:
                            lib_cutout = _neutral_backdrop_matte(library["image_path"], ROOT / "assets" / "furniture" / "library" / f"{library['id']}_foreground.png")
                            store.save_library_item({**library, "cutout_path": lib_cutout, "image_processing_status": status_label})
                        cutout_ok = True
                        print(f"Studio-background matte created · {item['name']}")
                    except Exception as matte_error:
                        print(f"Foreground matte unavailable · {item['name']}: {type(matte_error).__name__}: {matte_error}")
                if item.get("source_library_id") and "breuer" in str(item.get("name", "")).casefold():
                    try:
                        cutout = _breuer_chair_matte(item["image_path"], ROOT / "assets" / "furniture" / pid / f"{item['id']}_foreground.png")
                        label = "Neutral studio-background matte · transparency validated"
                        store.save_furniture(pid, {**item, "cutout_path": cutout, "image_processing_status": label})
                        library = next((entry for entry in store.library_items() if entry["id"] == item["source_library_id"]), None)
                        if library:
                            lib_cutout = _breuer_chair_matte(library["image_path"], ROOT / "assets" / "furniture" / "library" / f"{library['id']}_foreground.png")
                            store.save_library_item({**library, "cutout_path": lib_cutout, "image_processing_status": label})
                        cutout_ok = True
                        print(f"Studio-background matte created · {item['name']}")
                    except Exception as matte_error:
                        print(f"Foreground matte unavailable · {item['name']}: {type(matte_error).__name__}: {matte_error}")
        if cutout_ok and "floor lamp" not in item["name"].casefold() and "breuer" not in item["name"].casefold():
            label = "U2Net foreground extraction · transparency validated"
            if item.get("image_processing_status") != label:
                store.save_furniture(pid, {**item, "image_processing_status": label})
            library = next((entry for entry in store.library_items() if entry["id"] == item.get("source_library_id")), None)
            if library and library.get("image_processing_status") != label:
                store.save_library_item({**library, "image_processing_status": label})
        extraction_results.append({"id": item["id"], "name": item["name"], "cutout_ready": cutout_ok})

    # Recompute this one studio photo's matte deterministically; its gray field
    # varies in tone, so the generic U2Net pass cannot isolate the full lamp.
    for item in store.get_project(pid)["furniture"]:
        if "breuer" in item["name"].casefold() and item.get("source_library_id"):
            try:
                cutout = _breuer_chair_matte(item["image_path"], ROOT / "assets" / "furniture" / pid / f"{item['id']}_foreground.png")
                label = "Neutral studio-background matte · transparency validated"
                store.save_furniture(pid, {**item, "cutout_path": cutout, "image_processing_status": label})
                library = next((entry for entry in store.library_items() if entry["id"] == item["source_library_id"]), None)
                if library:
                    lib_cutout = _breuer_chair_matte(library["image_path"], ROOT / "assets" / "furniture" / "library" / f"{library['id']}_foreground.png")
                    store.save_library_item({**library, "cutout_path": lib_cutout, "image_processing_status": label})
                print(f"Studio-background matte verified · {item['name']}")
            except Exception as exc:
                print(f"Studio-background matte failed · {item['name']}: {type(exc).__name__}: {exc}")
        if "floor lamp" in item["name"].casefold() and item.get("source_library_id"):
            try:
                cutout = _neutral_backdrop_matte(item["image_path"], ROOT / "assets" / "furniture" / pid / f"{item['id']}_foreground.png")
                label = "Connected neutral studio-background matte · transparency validated"
                store.save_furniture(pid, {**item, "cutout_path": cutout, "image_processing_status": label})
                library = next((entry for entry in store.library_items() if entry["id"] == item["source_library_id"]), None)
                if library:
                    lib_cutout = _neutral_backdrop_matte(library["image_path"], ROOT / "assets" / "furniture" / "library" / f"{library['id']}_foreground.png")
                    store.save_library_item({**library, "cutout_path": lib_cutout, "image_processing_status": label})
                print(f"Studio-background matte verified · {item['name']}")
            except Exception as exc:
                print(f"Studio-background matte failed · {item['name']}: {type(exc).__name__}: {exc}")

    project = store.get_project(pid)
    layouts = []
    for record in project["layouts"]:
        placements = json.loads(record["placements_json"])
        errors = validate(placements, room["length"], room["width"], room.get("openings", []), .45)
        actual_ids = {item["id"] for item in project["furniture"]}
        placement_ids = {item["id"] for item in placements}
        inventory_match = placement_ids == actual_ids
        valid = not errors and inventory_match
        layouts.append({"id": record["id"], "score": score(placements,room["length"],room["width"],project["objective"],.45), "stored_score": record["score"], "placements": len(placements),
                       "geometry_valid": not bool(errors), "inventory_matches": inventory_match,
                       "valid": valid, "errors": errors})
    if len([layout for layout in layouts if layout["valid"]]) < 3:
        raise RuntimeError(f"Expected at least three valid distinct layouts; checked {len(layouts)}: {layouts}")
    print(f"Layouts · {len(layouts)} checked · {sum(bool(x['valid']) for x in layouts)} valid")

    from application.models.availability import vision_model_status
    from application.backend.room_analyzer import analyze
    from application.backend.depth_estimator import estimate
    model_results = {}
    for task, function in (("segmentation", analyze), ("depth", estimate)):
        readiness = vision_model_status(task)
        if not readiness["ready"]:
            model_results[task] = {"state": readiness["state"], "detail": readiness["detail"], "inference_ran": False}
            print(f"{task} · {readiness['state']} · {readiness['detail']}")
            continue
        try:
            result = function(str(image_path), pid)
            if task == "segmentation":
                model_results[task] = {"state": "inference complete", "device": result.get("device"),
                                       "labels": result.get("labels", {}), "overlay": result.get("overlay"),
                                       "inference_ran": True}
            else:
                model_results[task] = {"state": "inference complete", "map": str(result),
                                       "inference_ran": True}
            print(f"{task} · actual local inference complete")
        except Exception as exc:
            model_results[task] = {"state": "inference failed", "error": f"{type(exc).__name__}: {exc}",
                                   "inference_ran": False}
            print(f"{task} · failed: {type(exc).__name__}: {exc}")

    project = store.get_project(pid)
    valid_ids = {row["id"] for row in layouts if row["valid"]}
    valid_records = [layout for layout in project["layouts"] if layout["id"] in valid_ids]
    layout_pick = next((layout for layout in valid_records if layout.get("favourite")),
                       max(valid_records, key=lambda record: record["score"]))
    from application.backend.image_compositor import valid_transparent_cutout, composite, validate_floor_plane
    placements = json.loads(layout_pick["placements_json"])
    item_by_id = {item["id"]: item for item in project["furniture"]}
    placements = [{**placement, **{key: item_by_id[placement["id"]].get(key) for key in ("image_path", "cutout_path", "colour", "material")}}
                  for placement in placements]
    missing_cutouts = [placement["name"] for placement in placements if not valid_transparent_cutout(placement.get("cutout_path"))]
    visual = {"state": "not-created", "method": None, "path": None, "quality_note": None}
    with Image.open(image_path) as room_photo:
        plane_error = validate_floor_plane(room.get("floor_plane"), room_photo.size, image_path, (room["length"], room["width"]))
    if not missing_cutouts and not plane_error:
        existing = next((g for g in project["generations"] if g.get("layout_id") == layout_pick["id"]
                         and g.get("method") == "Reference composite" and Path(g["image_path"]).is_file()
                         and "floor-plane-calibrated:v1" in (g.get("prompt") or "")), None)
        current_inputs = [image_path, *(Path(item_by_id[placement["id"]]["cutout_path"]) for placement in placements)]
        current_input_mtime = max(path.stat().st_mtime_ns for path in current_inputs if path.is_file())
        if existing and Path(existing["image_path"]).stat().st_mtime_ns >= current_input_mtime:
            output = existing["image_path"]
        else:
            output = composite(str(image_path), placements, pid, seed=263, exposure=1.0,
                               room_length=room["length"], room_width=room["width"], floor_plane=room["floor_plane"])
            signature=project_visual_signature(project,placements)
            store.save_generation(pid, layout_pick["id"], 263, "Reference composite",
                                  f"demo-cached · transparent-cutouts-validated · floor-plane-calibrated:v1 · input-signature:{signature} · calibrated planning composite, not photorealistic",
                                  output)
        with Image.open(output) as image:
            size = image.size
        visual = {"state": "saved demo reference composite", "method": "traditional Pillow compositing",
                  "path": str(output), "dimensions_px": list(size), "quality_note": "Perspective-calibrated 2D reference; not photorealistic or diffusion-generated."}
        print(f"Reference composite · {output} · {size[0]} × {size[1]}")
    else:
        reasons=[]
        if missing_cutouts: reasons.append("Missing verified transparent foregrounds: " + ", ".join(missing_cutouts))
        if plane_error: reasons.append(plane_error)
        visual = {"state": "not-created", "method": None, "path": None,
                  "quality_note": "No transformed image was created. " + " ".join(reasons)}
        print("No visual transformation created. " + " ".join(reasons))

    final = store.get_project(pid)
    all_library = store.library_items()
    demo_ids = {_stable_id("library", slug) for slug in CURATED_ASSET_SLUGS | {row[0] for row in SAMPLE_CATALOG}}
    demo_library = [item for item in all_library if item["id"] in demo_ids]
    image_checks = []
    for item in demo_library:
        path = Path(item.get("image_path") or "")
        local = bool(path.is_file() and path.resolve().is_relative_to(ROOT.resolve()))
        decoded = False
        if local:
            try:
                with Image.open(path) as image: image.verify()
                decoded = True
            except Exception:
                decoded = False
        image_checks.append({"id": item["id"], "name": item["name"], "local_on_f": local, "decodes": decoded})
    if len(demo_library) < 20 or any(not row["local_on_f"] or not row["decodes"] for row in image_checks):
        raise RuntimeError("The demo catalog has missing, invalid or off-drive furniture photos: " + str(image_checks))
    categories = sorted({item["category"] for item in demo_library})
    report = {
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
        "storage": {"workspace": str(ROOT), "demo_assets": str(ROOT / "assets" / "demo"),
                    "room_image": str(image_path), "database": str(ROOT / "storage" / "database" / "respace.sqlite3")},
        "project": {"id": pid, "name": final["name"], "type": final["room_type"],
                    "dimensions_m": {"length": room["length"], "width": room["width"], "ceiling_height": room["ceiling_height"]},
                    "openings": room.get("openings", []), "furniture_count": len(final["furniture"])},
        "library": {"item_count": len(all_library), "demo_item_count": len(demo_library),
                    "categories": categories, "photo_count": len(image_checks), "image_checks": image_checks},
        "furniture_foregrounds": extraction_results, "layouts": layouts, "models": model_results,
        "visual_study": visual, "saved_generations": len(final["generations"]),
    }
    report_path = ROOT / "assets" / "demo" / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Demo validation report · {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

