"""Read-only, local-only readiness checks for optional vision models."""
from __future__ import annotations

import importlib.util
import json
from importlib import metadata
from pathlib import Path

from application.config import ROOT


def _checkpoint_state(folder: Path, required_files: tuple[str, ...] = ('config.json',)) -> bool:
    return folder.is_dir() and all((folder / name).is_file() for name in required_files) and any(
        (folder / name).is_file() for name in ('model.safetensors', 'pytorch_model.bin', 'model.safetensors.index.json')
    )


def _folder_size(folder: Path) -> int:
    if not folder.is_dir():
        return 0
    return sum(path.stat().st_size for path in folder.rglob('*') if path.is_file())


def _package_versions(names: tuple[str, ...]) -> dict[str, str]:
    versions = {}
    for name in names:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = 'missing'
    return versions


def _diffusion_smoke_signature(folder: Path) -> dict[str, object]:
    """Cheap local fingerprint for the weights and configs used by the smoke test."""
    names = (
        'model_index.json', 'scheduler/scheduler_config.json',
        'feature_extractor/preprocessor_config.json',
        'text_encoder/config.json', 'text_encoder/model.fp16.safetensors',
        'tokenizer/merges.txt', 'tokenizer/vocab.json', 'tokenizer/tokenizer_config.json',
        'unet/config.json', 'unet/diffusion_pytorch_model.fp16.safetensors',
        'vae/config.json', 'vae/diffusion_pytorch_model.fp16.safetensors',
    )
    files = {}
    for name in names:
        path = folder / name
        stat = path.stat()
        files[name] = {'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns}
    return {'files': files, 'dependencies': _package_versions(('torch', 'diffusers', 'accelerate'))}


def vision_model_status(model: str) -> dict[str, object]:
    """Return status without fetching weights or making network requests."""
    if model not in {'segmentation', 'depth'}:
        raise ValueError(f'Unknown vision model: {model}')
    deps = ('torch', 'transformers')
    missing = [name for name in deps if importlib.util.find_spec(name) is None]
    if missing:
        return {'ready': False, 'state': 'Missing dependencies', 'detail': 'Install ' + ', '.join(missing) + ' into the F: application environment.', 'dependencies': _package_versions(deps), 'weights_present': False, 'storage_path': str(ROOT / ('ai_models/segmentation' if model == 'segmentation' else 'ai_models/depth')), 'size_bytes': 0}

    try:
        import torch
        if not getattr(torch, '__version__', None):
            raise RuntimeError('PyTorch imported without a version identifier')
        from application.models.vision_transformers import import_vision_components
        import_vision_components()
    except Exception as exc:
        return {'ready': False, 'state': 'Inference unavailable', 'detail': f'The local PyTorch/Transformers vision runtime cannot import: {type(exc).__name__}: {exc}', 'dependencies': _package_versions(deps), 'weights_present': False}

    folder = ROOT / ('ai_models/segmentation' if model == 'segmentation' else 'ai_models/depth')
    has_processor = folder.is_dir() and any((folder / name).is_file() for name in ('preprocessor_config.json','processor_config.json'))
    if not (_checkpoint_state(folder) and has_processor):
        title = 'SegFormer B0' if model == 'segmentation' else 'MiDaS / DPT-Hybrid'
        return {'ready': False, 'state': 'Missing checkpoint', 'detail': f'{title} local weights are not installed in {folder}. Use Model Setup; ReSpaceAI will not download them automatically.', 'dependencies': _package_versions(deps), 'weights_present': False, 'storage_path': str(folder), 'size_bytes': _folder_size(folder)}
    return {'ready': True, 'state': 'Ready to run', 'detail': 'Dependencies and local checkpoint are available.', 'dependencies': _package_versions(deps), 'weights_present': True, 'storage_path': str(folder), 'size_bytes': _folder_size(folder)}


def diffusion_model_status() -> dict[str, object]:
    missing = [name for name in ('torch', 'diffusers', 'accelerate') if importlib.util.find_spec(name) is None]
    if missing:
        return {'ready': False, 'state': 'Missing dependencies', 'detail': 'Install ' + ', '.join(missing) + ' in the F: application environment.', 'dependencies': _package_versions(('torch', 'diffusers', 'accelerate')), 'weights_present': False, 'storage_path': str(ROOT / 'ai_models/diffusion'), 'size_bytes': _folder_size(ROOT / 'ai_models/diffusion')}
    try:
        import torch  # noqa: F401
        import accelerate  # noqa: F401
        from diffusers import StableDiffusionInpaintPipeline  # noqa: F401
    except Exception as exc:
        return {'ready':False,'state':'Inference unavailable','detail':f'The local Diffusers runtime cannot import: {type(exc).__name__}: {exc}', 'dependencies': _package_versions(('torch', 'diffusers', 'accelerate')), 'weights_present': False}
    folder = ROOT / 'ai_models/diffusion'
    # A partial snapshot containing one safetensors file is not a usable
    # inpainting pipeline. Require every component that this install recipe
    # deliberately downloads, including the fp16 filenames selected below.
    required = (
        'model_index.json',
        'scheduler/scheduler_config.json',
        'feature_extractor/preprocessor_config.json',
        'text_encoder/config.json', 'text_encoder/model.fp16.safetensors',
        'tokenizer/merges.txt', 'tokenizer/vocab.json', 'tokenizer/tokenizer_config.json',
        'unet/config.json', 'unet/diffusion_pytorch_model.fp16.safetensors',
        'vae/config.json', 'vae/diffusion_pytorch_model.fp16.safetensors',
    )
    missing_files = [name for name in required if not (folder / name).is_file() or (folder / name).stat().st_size == 0]
    if missing_files:
        detail = (f'Stable Diffusion 1.5 inpainting snapshot is incomplete in {folder}. '
                  f'Missing or empty: {", ".join(missing_files)}. Open Model Setup; no download was attempted.')
        return {'ready': False, 'state': 'Incomplete checkpoint', 'detail': detail, 'dependencies': _package_versions(('torch', 'diffusers', 'accelerate')), 'weights_present': False, 'storage_path': str(folder), 'size_bytes': _folder_size(folder)}
    signature = _diffusion_smoke_signature(folder)
    smoke_path = ROOT / 'assets' / 'model_status' / 'diffusion_smoke.json'
    try:
        smoke = json.loads(smoke_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        smoke = {}
    verified = smoke.get('success') is True and smoke.get('signature') == signature
    if verified:
        return {'ready': True, 'state': f"Local {smoke.get('device', 'CPU')} smoke inference passed", 'detail': f"A {smoke.get('image_size', 'synthetic')} synthetic-image inpainting smoke test completed locally in {smoke.get('device', 'CPU')}. This verifies the pipeline runtime, not a room redesign; photo calibration, layout, inventory and visual quality gates still apply.", 'dependencies': _package_versions(('torch', 'diffusers', 'accelerate')), 'weights_present': True, 'storage_path': str(folder), 'size_bytes': _folder_size(folder), 'smoke_test': smoke}
    return {'ready': False, 'state': 'Checkpoint complete · inference not verified', 'detail': 'All required local FP16 inpainting files and runtime imports are present, but no successful smoke inference is recorded for these exact files and package versions.', 'dependencies': _package_versions(('torch', 'diffusers', 'accelerate')), 'weights_present': True, 'storage_path': str(folder), 'size_bytes': _folder_size(folder)}
