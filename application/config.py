from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
for name in ("assets/rooms", "assets/furniture", "assets/masks", "assets/generated", "assets/previews", "storage/database", "storage/projects", "storage/history", "ai_models/segmentation", "ai_models/depth", "ai_models/background_removal", "ai_models/diffusion", "ai_models/ollama", "logs", "benchmarks"):
    (ROOT / name).mkdir(parents=True, exist_ok=True)
CACHE = Path(os.getenv("RESPACE_CACHE", r"F:\AI_Cache"))
if CACHE.drive.upper() != "F:":
    CACHE = Path(r"F:\AI_Cache")
# These are process-scoped paths. ReSpaceAI's data policy keeps project model
# caches, package caches and temporary inference files on F: even when a script
# is launched directly instead of through scripts/run.ps1.
for key, value in {
    "HF_HOME": CACHE / "hf",
    "HF_HUB_CACHE": CACHE / "hf" / "hub",
    "HUGGINGFACE_HUB_CACHE": CACHE / "hf" / "hub",
    "TORCH_HOME": CACHE / "torch",
    "PIP_CACHE_DIR": CACHE / "pip",
    "OLLAMA_MODELS": ROOT / "ai_models" / "ollama",
    "U2NET_HOME": ROOT / "ai_models" / "background_removal",
    "TEMP": CACHE / "tmp",
    "TMP": CACHE / "tmp",
}.items():
    os.environ[key] = str(value)
for folder in (CACHE / "hf" / "hub", CACHE / "torch", CACHE / "pip", CACHE / "tmp", ROOT / "ai_models" / "ollama", ROOT / "ai_models" / "background_removal"):
    folder.mkdir(parents=True, exist_ok=True)
DB_PATH = ROOT / "storage/database/respace.sqlite3"
APP_NAME = "ReSpaceAI"
