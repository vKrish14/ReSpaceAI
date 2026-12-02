# Storage configuration

Workspace: `F:\ReSpaceAI`. AI cache: `F:\AI_Cache`. SQLite: `storage\database\respace.sqlite3`. Uploaded room/furniture photography and masks/visuals: project-scoped subdirectories of `assets\`. Model checkpoints: `ai_models\`.

The PowerShell launcher and `application/config.py` set `HF_HOME`, `HUGGINGFACE_HUB_CACHE`, `TORCH_HOME`, `PIP_CACHE_DIR`, `OLLAMA_MODELS`, `TEMP`, and `TMP` for the application process. This keeps direct Streamlit launches and local model work on F: while avoiding global user/machine environment changes. A non-F: `RESPACE_CACHE` override is ignored to honor the F:-only project policy. Python virtual environment is `F:\ReSpaceAI\environment`. A model download must be explicitly initiated and pass a free-space check first.
