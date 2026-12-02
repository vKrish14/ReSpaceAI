# Testing and verification

Updated 25 November 2026.

## Automated checks

```powershell
.\environment\Scripts\python.exe -m compileall -q application scripts
.\environment\Scripts\python.exe -m pytest application\tests -q
.\environment\Scripts\python.exe scripts\verify_demo.py
.\environment\Scripts\python.exe scripts\diagnose.py
```

The current suite passes **50 tests**. It covers geometry, inventory and saved-layout invalidation, current-inventory precedence over stale layout fields, persistence, photo/calibration signatures, direct Visual Studio access without a floor plan, style-specific prompt content, objective-specific generation prompts, image export dimensions, pipeline API compatibility, F:-only process cache paths, muted-text contrast and the low-wide-table footprint regression. `verify_demo.py` passed against an isolated F: database; it checks demo idempotence and confirms an uncalibrated measured visual is blocked. The active demo was not reset because it contains user-added furniture and layouts.

## Model and image checks

- `scripts\verify_local_models.py` performs actual CPU SegFormer, MiDaS and U2Net inference with local sample images, geometry validation and SQLite reopen in an isolated temporary database. It does not write an uncalibrated composite. Supply `--floor-plane <json>` only when a visually reviewed plane is bound to the exact photograph and entered dimensions.
- `scripts\verify_room_image_diffusion.py` performs real local SD 1.5 inpainting on full room photographs. Review its outputs; execution alone is not a quality pass.
- `scripts\verify_room_design_generation.py --project <uuid> --seed <n> --steps 20` exercises the direct room redesign path. The 512 × 512 CPU model canvas is slow and variable; the current best in-app candidate and the separate ImageGen quality benchmark are documented in `documentation\ROOM_GENERATION.md`.
- `scripts\benchmark.py` measures the seeded layout workload and writes `benchmarks\layout_benchmark.json`.

## UI route and browser status

An isolated Streamlit AppTest sweep rendered all 15 destinations with no application exceptions, including the Visual Studio objective selector and the no-calibration generation path. The primary-photo selector was exercised end-to-end in AppTest and persisted after reopening. These are route/workflow checks, not a substitute for desktop-browser interaction or visual review.

The application health endpoint `http://localhost:8501/_stcore/health` returned `ok`. Room Setup and Visual Studio were opened in the Codex embedded browser at the narrow split-pane width. A real photo-based generation completed through the app; the original and generated result were visible side by side, with review and download controls. This review did not click every control or persist the candidate to the project.

## Result acceptance

The direct room redesign path has produced a usable concept with minor furniture artifacts, and the app's review-before-save workflow handles it as a visual study. The local SD 1.5 model is not yet polished enough to claim production-quality image generation. Strict floor calibration is a separate prerequisite for metric furniture-grounded placement, and no such successful transformation is claimed.
