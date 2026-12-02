# ReSpaceAI

ReSpaceAI is an AI-powered interior design platform that transforms room photographs into redesigned, personalized interiors using generative AI.
It combines computer vision, intelligent layout optimization and image generation to understand spaces and create cohesive design concepts.
Users can explore furniture, customize interior styles, and generate, compare and save room transformations through one integrated application.

Final Output (Local Image generation model):

<img width="1448" height="1086" alt="image" src="https://github.com/user-attachments/assets/049fedad-23ce-457d-ae2a-6ee38a26512c" />

<img width="1856" height="766" alt="image" src="https://github.com/user-attachments/assets/1b8abdb0-0351-4590-b6e2-60a81ca985e5" />

Segmentation:

<img width="1917" height="622" alt="image" src="https://github.com/user-attachments/assets/5b875093-b35b-4380-a4b3-e12b84aba0d0" />

Depth Estimation:

<img width="921" height="726" alt="image" src="https://github.com/user-attachments/assets/2d0172f6-e6a4-4b6b-beb0-d21de94c55e9" />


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
