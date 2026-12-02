# ReSpaceAI demo preparation

Updated 25 November 2026. The ready-to-use demo demonstrates local project setup, reusable furniture, geometric layout planning and source-image analysis. It does **not** demonstrate a successful room transformation.

## Ready-to-open dataset

`application/demo_data.py` seeds the marked project **Scandinavian Living Room · Demo** and 25 reusable furniture records. The pristine seed contains five independent library-derived furniture associations and four saved layouts. Startup is idempotent and offline. The catalog retains image source/license metadata in `assets/demo/manifest.json`.

## What a live walkthrough can demonstrate

1. Open the demo or create a room project.
2. Enter measured room size and opening positions. Upload multiple room views and choose which saved view is primary for analysis and Visual Studio.
3. Review the actual saved SegFormer semantic segmentation and MiDaS relative-depth map. Explain that semantic classes are pixel regions and depth is not a metric measurement.
4. Browse the Furniture Library, add or edit room-specific inventory, and generate arrangements. Each selected layout is validated against the current entered geometry and inventory.
5. Open Visual Studio to see calibration readiness. It refuses to invent corners when the actual floor boundaries are clipped or unsupported.

## Image output status

The four poor historical demo composites have been removed from both the demo project's generation history and its project-specific generated-image folder. No replacement furniture transformation is available because the demo photograph does not provide four supported visible floor corners. The Amsterdam chair has a U2Net cutout saved to this project; it retains a paper product label and needs a cleaner source before a presentation-quality composite. The 2D composite, when all prerequisites pass, is a planning reference, not photorealistic rendering. Placement sizing now follows the layout's measured floor footprint through the validated homography; the regression test covers a low, wide table so its height no longer incorrectly constrains its width.

Actual SD 1.5 FP16 inpainting ran on two room photographs on CPU. Ladder removal is rejected due to a remaining ghost outline. A localized floor edit was visually plausible, but it is not furniture placement or a whole-room redesign. Comparison images and runtime/resource details are in `assets/visual_validation/results/`; those trials are not presented as completed ReSpaceAI transformations. Eight local SegFormer calibration trials across real room photos rejected the available candidates for unsupported or clipped boundaries; the candidate report and overlays are preserved for review.

The dedicated validation project uses explicitly assumed test dimensions and records three rejected photo candidates in `assets/visual_validation/calibration-candidate-results.json`. Do not change corner-support or frame-clipping thresholds for a demo. Do not present the illustrative homepage gallery as output generated from the active project.

## Verification

Run `environment\Scripts\python.exe -m pytest application\tests -q` and `environment\Scripts\python.exe scripts\verify_demo.py` in an isolated database when the active demo has user edits. Current verification is recorded in `DEVELOPMENT_STATUS.md`. The Codex embedded browser was used to inspect Steps 6 and 7: the old bad demo images are absent, calibration blocks the current photo, and the project inventory/layout summary remains visible. This does not claim a new transformation. The separate native Windows-browser bridge still cannot enforce URL policy.

All demo photos, furniture assets, inference outputs and model files remain on F:. Sources/license information is in `assets/demo/manifest.json` and `assets/visual_validation/` metadata.
