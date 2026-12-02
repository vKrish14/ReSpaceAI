"""Run genuine local inference and an isolated room-design workflow smoke test.

This script never downloads models. It requires local checkpoints to be ready and
uses a temporary SQLite database so sample records cannot enter the user library.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

from application.backend.depth_estimator import estimate
from application.backend.furniture_manager import extract_background, extraction_status
from application.backend.image_compositor import composite, valid_transparent_cutout, validate_floor_plane
from application.backend.layout_engine import generate, score, score_explanation, validate
from application.backend.room_analyzer import analyze
from application.config import CACHE
from application.database import store
from application.models.availability import vision_model_status, diffusion_model_status
from application.models.model_manager import MANAGER


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--room", type=Path, default=ROOT / "sample/room.jpg")
    parser.add_argument("--furniture", type=Path, default=ROOT / "sample/sofa.jpg")
    parser.add_argument("--length", type=float, default=5.0)
    parser.add_argument("--width", type=float, default=4.0)
    parser.add_argument(
        "--floor-plane", type=Path,
        help="Optional visually reviewed calibration JSON bound to the exact room photo and dimensions. Without it, visual compositing is explicitly skipped.",
    )
    args = parser.parse_args()
    room_path, furniture_path = args.room.resolve(), args.furniture.resolve()
    for path in (room_path, furniture_path):
        if not path.is_file():
            raise SystemExit(f"Input photograph does not exist: {path}")

    model_states = {
        "segmentation": vision_model_status("segmentation"),
        "depth": vision_model_status("depth"),
        "foreground_extraction": extraction_status(),
    }
    unavailable = [name for name, status in model_states.items() if not status["ready"]]
    if unavailable:
        raise SystemExit("Local inference is unavailable for: " + ", ".join(unavailable))
    floor_plane = json.loads(args.floor_plane.read_text(encoding="utf-8")) if args.floor_plane else None

    audit_dir = ROOT / "documentation/model-audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    previous_db = store.DB_PATH
    project_id = None
    output_copy = audit_dir / "reference-composite.jpg"
    try:
        with tempfile.TemporaryDirectory(prefix="respace-model-audit-", dir=CACHE / "tmp") as temporary:
            store.DB_PATH = Path(temporary) / "isolated.sqlite3"
            store.init_db()
            project_id = store.create_project("Temporary local model verification", "Living room")
            store.update_project(
                project_id,
                image_path=str(room_path),
                room_json=json.dumps({"length": args.length, "width": args.width, "image_paths": [str(room_path)], "openings": [], **({"floor_plane": floor_plane} if floor_plane else {})}),
            )

            segmentation = analyze(str(room_path), project_id)
            depth_path = estimate(str(room_path), project_id)
            furniture_id = str(uuid.uuid4())
            original_asset = ROOT / "assets/furniture" / project_id / f"{furniture_id}_original{furniture_path.suffix.lower()}"
            original_asset.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(furniture_path, original_asset)
            cutout_path = Path(extract_background(str(original_asset), project_id, furniture_id))
            if not valid_transparent_cutout(cutout_path):
                raise RuntimeError("U2Net returned an invalid or opaque furniture output.")
            item = {
                "id": furniture_id,
                "name": "Sample sofa",
                "category": "Sofa",
                "quantity": 1,
                "width": 2.0,
                "depth": 0.9,
                "height": 0.9,
                "colour": "warm terracotta",
                "material": "fabric",
                "style": "Contemporary",
                "image_path": str(original_asset),
                "cutout_path": str(cutout_path),
                "notes": "Temporary verification item",
            }
            store.save_furniture(project_id, item)

            candidates = generate(store.get_project(project_id)["furniture"], args.length, args.width, [], 0.65, 41, 1)
            if not candidates or validate(candidates[0], args.length, args.width, [], 0.65):
                raise RuntimeError("Layout engine did not return a geometrically valid arrangement.")
            placements = candidates[0]
            layout_id = store.save_layout(project_id, 41, score(placements, args.length, args.width, "Maximize open space"), score_explanation(placements, args.length, args.width, "Maximize open space", score(placements, args.length, args.width, "Maximize open space")), placements)
            calibration_error = None
            if floor_plane:
                with Image.open(room_path) as room_image:
                    calibration_error = validate_floor_plane(floor_plane, room_image.size, room_path, (args.length, args.width))
            else:
                calibration_error = "No user-reviewed floor-plane calibration was supplied; no corners are inferred by this verifier."
            output_path = None
            generation_id = None
            if calibration_error is None:
                output_path = Path(composite(str(room_path), placements, project_id, 41, 1.0, args.length, args.width, floor_plane))
                generation_id = store.save_generation(project_id, layout_id, 41, "Reference composite", "Temporary local model verification · calibrated inputs", str(output_path))

            reopened = store.get_project(project_id)
            if not reopened or len(reopened["furniture"]) != 1 or not reopened["layouts"]:
                raise RuntimeError("Project furniture/layout did not persist in the isolated database.")
            if generation_id and not any(row["id"] == generation_id for row in reopened["generations"]):
                raise RuntimeError("The calibrated reference composite did not persist in the isolated database.")
            seg_preview = audit_dir / "segmentation-overlay.png"
            depth_preview = audit_dir / "relative-depth.png"
            cutout_preview = audit_dir / "sofa-foreground.png"
            shutil.copy2(segmentation["overlay"], seg_preview)
            shutil.copy2(depth_path, depth_preview)
            shutil.copy2(cutout_path, cutout_preview)
            if output_path:
                shutil.copy2(output_path, output_copy)
                with output_copy.open("rb") as file:
                    if file.read(2) != b"\xff\xd8":
                        raise RuntimeError("Reference composite did not save as a valid JPEG.")

            diffusion = diffusion_model_status()

            result = {
                "room_input": str(room_path),
                "room_size": [args.length, args.width],
                "segmentation": {"device": segmentation["device"], "output": str(seg_preview), "shape": segmentation["shape"], "classes": list(segmentation["labels"].values())},
                "relative_depth": {"device": (MANAGER.last_run("relative depth estimation") or {}).get("device", "unknown"), "output": str(depth_preview)},
                "furniture_cutout": str(cutout_preview),
                "cutout_valid": valid_transparent_cutout(cutout_path),
                "geometry_valid": not validate(placements, args.length, args.width, [], 0.65),
                "layout_id": layout_id,
                "generation_id": generation_id,
                "persisted_on_reopen": True,
                "visual_status": "Reference composite created from supplied calibration." if output_path else f"Reference composite skipped: {calibration_error}",
                "reference_composite": str(output_copy) if output_path else None,
                "diffusion": {
                    "ready": diffusion["ready"],
                    "state": diffusion["state"],
                    "detail": diffusion["detail"],
                    "room_photo_trials": str(ROOT / "assets/visual_validation/results/diffusion-run-record.json"),
                },
            }
            (audit_dir / "workflow-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            store.delete_project(project_id)
            project_id = None
            result["temporary_database_records_removed"] = True
            print(json.dumps(result, indent=2))
    finally:
        if project_id is not None:
            try:
                store.delete_project(project_id)
            except Exception:
                pass
        store.DB_PATH = previous_db


if __name__ == "__main__":
    main()
