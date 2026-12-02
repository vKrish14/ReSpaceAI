# ReSpaceAI

A local interior design studio for room projects, measured furniture inventories, checked 2D layouts, and locally stored visual studies.

## Current machine status

The verified machine has a 4 GB RTX 3050 Ti, but its installed PyTorch is CPU-only. Local SegFormer B0, MiDaS/DPT-Hybrid, U2Net and SD 1.5 FP16 weights are installed on F:. Photo-based room redesign now runs independently of floor calibration and cutout compositing. On the seeded demo, local SD 1.5 produced a 960 × 720 redesign in about two minutes on CPU; quality varies, and this checkpoint is not yet a production-quality image service. A separate high-quality image reference generated from the demo photo is in `assets\generated\2078df19-b9b4-50c9-8dec-f100e6329e69\room-design-imagegen-quality-reference.png`; it was made with Codex ImageGen and is not served by the app's local model. The app does not download models at startup. See `documentation\ROOM_GENERATION.md` for evidence and limitations.

## Run on Windows

From PowerShell:

```powershell
Set-Location F:\ReSpaceAI
.\scripts\setup.ps1
.\scripts\run.ps1
```

For a portable existing Python installation, install `requirements.txt` and run `streamlit run application\app.py`. `scripts\setup.ps1` creates the virtual environment on F: and installs core packages; `scripts\run.ps1` sets per-process HF/Torch/pip/Ollama/Streamlit caches under F: before launch. Neural models remain opt-in; see `documentation\MODEL_SETUP.md` and use `scripts\install_model.py` only after reviewing its space estimate and prompt.

## Tests and diagnostics

Install the development/test dependency set first if pytest is not available:

```powershell
python -m pip install --cache-dir F:\AI_Cache\pip -r requirements-dev.txt
```

```powershell
python -m pytest application\tests -q
python scripts\diagnose.py
python scripts\benchmark.py
```

## Local storage

SQLite is stored at `storage\database\respace.sqlite3`; images, masks, and outputs live in `assets\`. Model weights belong under `ai_models\` and caches under `F:\AI_Cache`. Read `documentation\STORAGE_CONFIGURATION.md` and `documentation\MODEL_SETUP.md` before installing weights.

## Product scope

The geometric layout is the authority for feasibility. The SVG plan reflects user-entered furniture dimensions and openings. A Pillow reference composite is a visual placement aid, not an architectural rendering or a diffusion result. Photo-based generation creates new pixels but remains a visual concept, not proof of feasible metric placement. Monocular depth is relative rather than a measurement. Read `documentation\DEVELOPMENT_STATUS.md`, `documentation\ROOM_GENERATION.md` and `documentation\KNOWN_LIMITATIONS.md` for the current visual-validation state.
