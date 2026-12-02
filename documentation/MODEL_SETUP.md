# Local model setup and status

Updated 25 November 2026. ReSpaceAI uses local inference and does not download models at startup. The Windows launcher and application configuration route ReSpaceAI-owned weights, caches, and temporary files to F:. Existing unrelated C: user caches are left untouched.

Inspect the current runtime without downloading anything:

```powershell
.\environment\Scripts\python.exe scripts\diagnose.py
```

## Verified inventory

| Model | Local state | Inference evidence | Current limitation |
| --- | --- | --- | --- |
| SegFormer B0 ADE20K | Torch 2.6.0+cpu, Transformers 5.12.1; 45.4 MB weights | Local CPU inference on room photos | Semantic regions, not instance detection. |
| MiDaS / Intel DPT-Hybrid | Torch 2.6.0+cpu, Transformers 5.12.1; 489.7 MB weights | Local CPU inference on room photos | Relative depth, not physical measurement. |
| rembg / U2Net | rembg 2.0.87, ONNX Runtime 1.27.0; 176 MB weights | Valid transparent output from local furniture photo | Quality depends on source photo. Original is preserved. |
| Stable Diffusion 1.5 inpainting | Diffusers 0.43.0, Accelerate 1.16.0; about 2.2 GB FP16 weights | Synthetic runtime smoke test plus two real CPU room-photo trials | Ladder removal was rejected; floor edit was only localized. No successful furniture-grounded room redesign is accepted. |
| Ollama | Not installed | Not used by project workflow | No generated room facts or summaries. |

The verified host has a 4 GB RTX 3050 Ti, but PyTorch is CPU-only and `torch.cuda.is_available()` is false. Actual model reports, runtimes and image outcomes are in `MODEL_AUDIT.md` and `assets/visual_validation/results/diffusion-run-record.json`.

## Explicit installation

Install only a missing model after reviewing its license and the F: capacity estimate. The installer requires confirmation and never runs automatically:

```powershell
.\environment\Scripts\python.exe scripts\install_model.py --model segmentation
.\environment\Scripts\python.exe scripts\install_model.py --model depth
.\environment\Scripts\python.exe scripts\install_model.py --model background-removal
.\environment\Scripts\python.exe scripts\install_model.py --model diffusion
```

These model files are already present in the current workspace. Do not rerun installation to address a visual-quality issue. Dependencies, weights, inference success and output quality are separate states.

## Verification and visual gates

- `scripts\verify_local_models.py` runs actual SegFormer, MiDaS and U2Net inference on local sample inputs, checks a geometry-validated layout and persistence in an isolated database, and skips reference compositing unless `--floor-plane` supplies a visually reviewed calibration for the exact photograph and entered room dimensions.
- `scripts\verify_room_image_diffusion.py` runs the separate actual room-photo inpainting trials. Inspect the outputs; model execution success does not establish acceptable quality.
- Room Visual Studio requires current photo calibration, geometry-validated layout, current project inventory and verified transparent furniture assets. It does not invent missing floor corners.

## Storage and troubleshooting

Model folders are under `F:\ReSpaceAI\ai_models`; caches and temporary files are under `F:\AI_Cache`. App configuration enforces process-scoped F: locations even when Windows starts with C: TEMP/TMP defaults. No global environment variables are modified.

- A missing model status means its local dependencies or checkpoint need explicit setup.
- A calibration warning means the photo does not support four visible, valid floor corners or its source/dimensions changed. Select another saved room view or visually correct only boundaries you can identify.
- CPU inference can take minutes and consume substantial system RAM. The installed GPU is not available to the current Torch build.
- C: Hugging Face data previously found by diagnostics belongs to an unrelated user cache; it is not referenced or modified by ReSpaceAI.
