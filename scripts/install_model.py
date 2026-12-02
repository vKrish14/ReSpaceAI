from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(r"F:\AI_Cache")
for key, value in {
    "HF_HOME": CACHE / "hf",
    "HF_HUB_CACHE": CACHE / "hf" / "hub",
    "HUGGINGFACE_HUB_CACHE": CACHE / "hf" / "hub",
    "TORCH_HOME": CACHE / "torch",
    "PIP_CACHE_DIR": CACHE / "pip",
    "TEMP": CACHE / "tmp",
    "TMP": CACHE / "tmp",
    "OLLAMA_MODELS": ROOT / "ai_models" / "ollama",
    "U2NET_HOME": ROOT / "ai_models" / "background_removal",
}.items():
    os.environ[key] = str(value)

MODELS = {
    "segmentation": ("SegFormer B0 ADE20K", 1.2, "nvidia/segformer-b0-finetuned-ade-512-512"),
    "depth": ("MiDaS / DPT-Hybrid", 2.5, "Intel/dpt-hybrid-midas"),
    "diffusion": ("Stable Diffusion 1.5 inpainting · fp16 safetensors", 2.2, "stable-diffusion-v1-5/stable-diffusion-inpainting"),
    "background-removal": ("U2Net rembg", 0.2, None),
}
MODEL_DIRS = {"background-removal": "background_removal"}


def install_u2net() -> Path:
    """Explicitly load rembg's official checksum-verified U2Net downloader."""
    try:
        from rembg import new_session
    except Exception as exc:
        raise SystemExit(
            f"rembg is unavailable in {Path(__import__('sys').executable)}. "
            "Install it into the F: environment with `environment\\Scripts\\python.exe -m pip install rembg[cpu]`."
        ) from exc
    session = new_session("u2net", providers=["CPUExecutionProvider"])
    session.inner_session = None
    path = ROOT / "ai_models/background_removal/models/u2net/u2net.onnx"
    if not path.is_file() or path.stat().st_size < 100_000_000:
        raise SystemExit("U2Net checkpoint did not pass the expected local-file check.")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Explicit, space-checked local model installer.")
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--estimate-gb", type=float)
    args = parser.parse_args()

    label, default, repo = MODELS[args.model]
    estimate = max(default, args.estimate_gb or 0)
    model_dir = ROOT / "ai_models" / MODEL_DIRS.get(args.model, args.model)
    if args.model == "background-removal":
        model_dir = ROOT / "ai_models/background_removal/models/u2net"
    free = shutil.disk_usage(ROOT.drive + "\\").free / 1024**3
    print(
        f"Model: {label}\nSource: {repo or 'Official rembg U2Net release (MD5 verified by rembg)'}"
        f"\nStorage: {model_dir}\nEstimated download and cache: {estimate:g} GB"
        f"\nFree on project drive: {free:.1f} GB"
    )
    if free < estimate + 2:
        raise SystemExit("Insufficient free space (requires model estimate plus 2 GB headroom).")
    if input("Proceed with a network download to F:? Type YES: ").strip() != "YES":
        raise SystemExit("Cancelled; no download started.")

    if args.model == "background-removal":
        print(f"Loading verified U2Net checkpoint at {install_u2net()}")
        return

    try:
        from huggingface_hub import snapshot_download
    except Exception as exc:
        raise SystemExit(f"Install huggingface-hub into the F: environment first: {exc}") from exc

    model_dir.mkdir(parents=True, exist_ok=True)
    try:
        options = {}
        if args.model == "diffusion":
            # Keep the offline project checkpoint compact and load only safe fp16 weights.
            # The CPU pipeline can upcast these weights to float32 at inference time.
            options["allow_patterns"] = [
                "model_index.json", "scheduler/**", "feature_extractor/**",
                "text_encoder/config.json", "text_encoder/model.fp16.safetensors",
                "tokenizer/**", "unet/config.json", "unet/diffusion_pytorch_model.fp16.safetensors",
                "vae/config.json", "vae/diffusion_pytorch_model.fp16.safetensors",
            ]
        path = snapshot_download(repo_id=repo, local_dir=str(model_dir), cache_dir=str(CACHE / "hf" / "hub"), **options)
        print(f"Model snapshot installed at {path}")
    except Exception as exc:
        raise SystemExit(f"Download or model-access error. No weights were installed successfully: {exc}") from exc


if __name__ == "__main__":
    main()
