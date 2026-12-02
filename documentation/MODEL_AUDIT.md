# ReSpaceAI local model audit

Updated 24 November 2026 · workspace `F:\ReSpaceAI` · model/cache storage `F:\ReSpaceAI\ai_models` and `F:\AI_Cache`.

## Current runtime and weights

| Model | Local state | Verified inference | Limits |
| --- | --- | --- | --- |
| SegFormer B0 ADE20K | Torch 2.6.0+cpu, Transformers 5.12.1; 45.4 MB local checkpoint | Actual CPU room-photo segmentation | Semantic pixel regions only; no measured instance-detection accuracy. |
| Intel DPT-Hybrid MiDaS | Torch 2.6.0+cpu, Transformers 5.12.1; 489.7 MB local checkpoint | Actual CPU relative-depth output | Relative depth is not metric room geometry. |
| rembg/U2Net | rembg 2.0.87, ONNX Runtime 1.27.0; 176 MB local checkpoint | Actual local furniture-photo extraction | Output quality depends on the source photo; original images remain preserved. |
| Stable Diffusion 1.5 inpainting | Diffusers 0.43.0, Accelerate 1.16.0; about 2.2 GB FP16 weights | Synthetic CPU smoke test and two actual 512 × 512 room-photo inpainting trials | Ladder removal was rejected after visual review. Floor continuation was only a localized material edit. Neither proves successful room transformation. |
| Ollama | Not installed/running | None | Not used for room analysis or project facts. |

PyTorch is CPU-only on the verified environment; CUDA is unavailable to this runtime despite the installed NVIDIA GPU. Model files, inference caches and generated outputs are stored on F:. No model downloads occur at application startup.

## Real-photo diffusion trials

`assets/visual_validation/results/diffusion-run-record.json` records exact inputs/outputs, dimensions, inference canvas, device, versions, runtime and memory. In short:

- Ladder-region removal: 77.93 s on CPU, 3000 × 2250 source and output. Rejected because a ghost ladder outline remained.
- Floor-region continuation: 78.35 s on CPU, 4000 × 2670 source and output. Acceptable only as a localized floor edit; it is not a room redesign.
- Process peak working set after both runs: 5.63 GB.

Side-by-side images are `renovation-ladder-removal-comparison.jpg` and `empty-room-floor-refinement-comparison.jpg` in that results directory. They are image-editing experiments, not validated furniture compositions.

## Calibration and transformation status

Three openly licensed room-photo candidates were run through local SegFormer and the strict automatic floor-calibration pipeline. None passed the visible-boundary and frame-clipping checks. The photo-specific evidence is in `assets/visual_validation/calibration-candidate-results.json`. The dedicated test project documents its 4.8 × 3.8 × 2.7 m values as assumed inputs, not photograph-derived measurements.

The current visual workflow still requires a valid exact-photo calibration, current geometry-validated layout and transparent catalog furniture assets. No four-corner homography was saved for the rejected candidates. Therefore no successful furniture-grounded transformation is claimed.

## Repeatable checks

- `environment\Scripts\python.exe -m pytest application\tests -q`
- `environment\Scripts\python.exe scripts\diagnose.py`
- `environment\Scripts\python.exe scripts\verify_local_models.py` runs SegFormer, MiDaS, U2Net, layout validation and persistence in an isolated database. It skips the reference composite unless `--floor-plane` supplies a visually reviewed calibration matching the exact image and room dimensions; it never invents corners.
- `environment\Scripts\python.exe scripts\verify_room_image_diffusion.py` is a separate actual room-photo inpainting trial. Its output quality must be reviewed; execution success alone is not acceptance.

The machine-readable result from the latest isolated verifier is `documentation/model-audit/workflow-result.json`. It must be read as a current run record, not as proof of a calibrated redesign.
