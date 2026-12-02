from __future__ import annotations

import importlib.metadata as metadata
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import ctypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "missing"


def folder_size(path: Path) -> int:
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file()) if path.is_dir() else 0


def image_evidence(path: Path) -> dict[str, object]:
    try:
        from PIL import Image

        with Image.open(path) as image:
            return {"exists": True, "path": str(path), "dimensions": list(image.size), "mode": image.mode, "bytes": path.stat().st_size, "modified": __import__('datetime').datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec='seconds')}
    except (OSError, ValueError):
        return {"exists": False, "path": str(path)}


def model_inventory() -> list[dict[str, object]]:
    from application.config import ROOT
    from application.database.store import projects
    from application.models.availability import diffusion_model_status

    project = next(iter(projects()), None)
    project_id = project["id"] if project else ""
    outputs = ROOT / "assets/masks" / project_id if project_id else ROOT / "assets/masks/__no_active_project__"
    seg_deps = {name: package_version(name) for name in ("torch", "transformers")}
    rembg_deps = {name: package_version(name) for name in ("rembg", "onnxruntime")}
    diffusion_deps = {name: package_version(name) for name in ("torch", "diffusers", "accelerate")}
    seg_weights = ROOT / "ai_models/segmentation"
    depth_weights = ROOT / "ai_models/depth"
    u2net = Path(os.getenv("U2NET_HOME", str(ROOT / "ai_models/background_removal"))) / "models/u2net/u2net.onnx"
    diffusion_weights = ROOT / "ai_models/diffusion"
    diffusion = diffusion_model_status()
    diffusion_record_path = ROOT / "assets/visual_validation/results/diffusion-run-record.json"
    try:
        diffusion_record = json.loads(diffusion_record_path.read_text(encoding="utf-8"))
        recorded_runs = diffusion_record.get("runs", [])
        existing_runs = [run for run in recorded_runs if Path(run.get("output_path", "")).is_file()]
    except (OSError, ValueError, TypeError):
        diffusion_record, existing_runs = {}, []
    ollama_exe = shutil.which("ollama")
    try:
        import requests

        response = requests.get("http://127.0.0.1:11434/api/tags", timeout=1)
        ollama_models = response.json().get("models", []) if response.ok else None
    except Exception:
        ollama_models = None

    seg_evidence = image_evidence(outputs / "segmentation_overlay.png")
    depth_evidence = image_evidence(outputs / "relative_depth.png")
    cutout_candidates = sorted((ROOT / "assets/furniture").glob("*/*_foreground.png"))
    cutout_evidence = image_evidence(cutout_candidates[-1]) if cutout_candidates else {"exists": False}
    if cutout_evidence.get("exists"):
        from application.backend.image_compositor import valid_transparent_cutout

        cutout_evidence["valid_transparent_foreground"] = valid_transparent_cutout(cutout_candidates[-1])

    try:
        import torch

        torch_status = {"version": torch.__version__, "cuda_available": torch.cuda.is_available(), "cuda_build": torch.version.cuda}
        if torch.cuda.is_available():
            torch_status["gpu"] = torch.cuda.get_device_name(0)
            torch_status["vram_total_gb"] = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2)
    except Exception as exc:
        torch_status = {"error": f"{type(exc).__name__}: {exc}"}

    rows = [
        {"model": "SegFormer B0", "purpose": "ADE20K semantic masks", "dependencies": seg_deps, "weights_present": (seg_weights / "config.json").is_file() and any((seg_weights / name).is_file() for name in ("model.safetensors", "pytorch_model.bin")), "weights_path": str(seg_weights), "weights_bytes": folder_size(seg_weights), "actual_inference_tested": seg_evidence.get("exists", False), "output": seg_evidence, "status": "Actual CPU inference passed" if seg_evidence.get("exists") else "Not tested"},
        {"model": "MiDaS / DPT-Hybrid", "purpose": "Relative depth map", "dependencies": seg_deps, "weights_present": (depth_weights / "config.json").is_file() and (depth_weights / "pytorch_model.bin").is_file(), "weights_path": str(depth_weights), "weights_bytes": folder_size(depth_weights), "actual_inference_tested": depth_evidence.get("exists", False), "output": depth_evidence, "status": "Actual CPU inference passed" if depth_evidence.get("exists") else "Not tested"},
        {"model": "rembg / U2Net", "purpose": "Transparent furniture foreground", "dependencies": rembg_deps, "weights_present": u2net.is_file(), "weights_path": str(u2net), "weights_bytes": u2net.stat().st_size if u2net.is_file() else 0, "actual_inference_tested": bool(cutout_evidence.get("valid_transparent_foreground")), "output": cutout_evidence, "status": "Actual CPU inference passed" if cutout_evidence.get("valid_transparent_foreground") else "Not tested"},
        {"model": "Stable Diffusion 1.5 inpainting", "purpose": "Optional local masked image refinement", "dependencies": diffusion.get("dependencies", diffusion_deps), "weights_present": diffusion.get("weights_present", False), "weights_path": diffusion.get("storage_path", str(diffusion_weights)), "weights_bytes": diffusion.get("size_bytes", folder_size(diffusion_weights)), "actual_inference_tested": bool(existing_runs), "inference_record": str(diffusion_record_path) if diffusion_record else None, "recorded_runs": [{"task": run.get("task"), "device": run.get("device"), "runtime_seconds": run.get("runtime_seconds"), "quality_review": run.get("quality_review"), "output_exists": Path(run.get("output_path", "")).is_file()} for run in existing_runs], "status": diffusion.get("detail", diffusion.get("state", "Not verified"))},
        {"model": "Ollama local service", "purpose": "Diagnostic only; not used to create room facts or design briefs", "dependencies": {"ollama executable": ollama_exe or "missing", "service": "running" if ollama_models is not None else "unavailable"}, "weights_present": bool(ollama_models), "weights_path": os.getenv("OLLAMA_MODELS", str(ROOT / "ai_models/ollama")), "weights_bytes": folder_size(Path(os.getenv("OLLAMA_MODELS", str(ROOT / "ai_models/ollama")))), "actual_inference_tested": False, "models": ollama_models, "status": "Not installed or running" if not ollama_exe or ollama_models is None else "Service reachable; invocation not tested"},
    ]
    return rows


def main() -> None:
    from application.config import ROOT, CACHE

    try:
        import psutil

        ram = {"total_gb": round(psutil.virtual_memory().total / 1024**3, 2), "available_gb": round(psutil.virtual_memory().available / 1024**3, 2)}
    except Exception:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        memory = MEMORYSTATUSEX()
        memory.dwLength = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            ram = {"total_gb": round(memory.ullTotalPhys / 1024**3, 2), "available_gb": round(memory.ullAvailPhys / 1024**3, 2)}
        else:
            ram = {"status": "unavailable"}
    usage = shutil.disk_usage(ROOT.drive + "\\")
    nvidia_smi = shutil.which("nvidia-smi")
    gpu_hardware = None
    if nvidia_smi:
        try:
            gpu_hardware = subprocess.run([nvidia_smi, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5, check=False).stdout.strip()
        except Exception as exc:
            gpu_hardware = f"unavailable: {type(exc).__name__}"
    try:
        import torch

        torch_status = {"version": torch.__version__, "cuda_available": torch.cuda.is_available(), "cuda_build": torch.version.cuda}
        if torch.cuda.is_available():
            torch_status["gpu"] = torch.cuda.get_device_name(0)
            torch_status["vram_total_gb"] = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2)
    except Exception as exc:
        torch_status = {"error": f"{type(exc).__name__}: {exc}"}

    cache_roots = {}
    for label, path in {
        "Hugging Face F cache": Path(os.getenv("HF_HOME", r"F:\AI_Cache\hf")),
        "Torch F cache": Path(os.getenv("TORCH_HOME", r"F:\AI_Cache\torch")),
        "Pip F cache": Path(os.getenv("PIP_CACHE_DIR", r"F:\AI_Cache\pip")),
        "Temporary F cache": Path(os.getenv("TEMP", r"F:\AI_Cache\tmp")),
        "Hugging Face existing user cache": Path.home() / ".cache/huggingface/hub",
        "Torch existing user cache": Path.home() / ".cache/torch",
    }.items():
        cache_roots[label] = {"path": str(path), "bytes": folder_size(path), "exists": path.is_dir()}

    hf_models = []
    for hub in (CACHE / "hf/hub", Path.home() / ".cache/huggingface/hub"):
        if hub.is_dir():
            hf_models.extend({"repo": child.name.removeprefix("models--").replace("--", "/"), "cache_path": str(child), "bytes": folder_size(child)} for child in hub.iterdir() if child.is_dir() and child.name.startswith("models--"))

    package_locations = {}
    for name in ("torch", "torchvision", "transformers", "diffusers", "accelerate", "rembg", "onnxruntime", "streamlit", "Pillow", "numpy"):
        try:
            package_locations[name] = str(metadata.distribution(name).locate_file(""))
        except metadata.PackageNotFoundError:
            package_locations[name] = "missing"

    report = {
        "platform": platform.platform(),
        "python": {"version": sys.version, "executable": sys.executable, "prefix": sys.prefix, "base_prefix": sys.base_prefix, "venv_on_F": Path(sys.prefix).drive.upper() == "F:"},
        "hardware": {"nvidia_smi_gpu": gpu_hardware, "pytorch": torch_status, "ram": ram},
        "storage_F": {"root": str(ROOT), "free_gb": round(usage.free / 1024**3, 2), "total_gb": round(usage.total / 1024**3, 2)},
        "environment_paths": {key: os.getenv(key) for key in ("HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "TORCH_HOME", "PIP_CACHE_DIR", "OLLAMA_MODELS", "U2NET_HOME", "TEMP", "TMP")},
        "packages": {name: package_version(name) for name in ("torch", "torchvision", "transformers", "diffusers", "accelerate", "rembg", "onnxruntime", "ollama", "streamlit", "Pillow", "numpy")},
        "package_locations": package_locations,
        "caches": cache_roots,
        "hugging_face_cached_repositories": hf_models,
        "ollama_executable": shutil.which("ollama"),
        "ollama_default_user_store": {"path": str(Path.home() / ".ollama/models"), "bytes": folder_size(Path.home() / ".ollama/models")},
        "models": model_inventory(),
    }
    print(json.dumps(report, indent=2))
    print("\nModel | Dependencies | Weights | Actual inference | Status")
    print("---|---|---|---|---")
    for item in report["models"]:
        deps = ", ".join(f"{name}: {version}" for name, version in item["dependencies"].items())
        print(f"{item['model']} | {deps} | {'present' if item['weights_present'] else 'missing'} | {'yes' if item['actual_inference_tested'] else 'no'} | {item['status']}")


if __name__ == "__main__":
    main()
