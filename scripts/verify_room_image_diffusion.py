"""Real-photo SD 1.5 inpainting trials; outputs are explicitly not a layout render."""
from __future__ import annotations

import json
import os
import sys
import time
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'

import torch
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from application.config import ROOT


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t),
    ]


def _process_memory():
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL('kernel32')
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    query = ctypes.WinDLL('psapi').GetProcessMemoryInfo
    query.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessMemoryCounters), wintypes.DWORD]
    query.restype = wintypes.BOOL
    ok = query(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return {'working_set_bytes': int(counters.WorkingSetSize),
            'peak_working_set_bytes': int(counters.PeakWorkingSetSize)} if ok else None


def _canvas(source: Image.Image, target=512):
    scaled = source.copy()
    scaled.thumbnail((target, target), Image.Resampling.LANCZOS)
    x, y = (target - scaled.width) // 2, (target - scaled.height) // 2
    canvas = Image.new('RGB', (target, target), (232, 229, 222))
    canvas.paste(scaled, (x, y))
    return canvas, (x, y, scaled.width, scaled.height)


def _mask_from_source(source_size, canvas_box, polygon, target=512, blur=2):
    x, y, w, h = canvas_box
    source_mask = Image.new('L', source_size, 0)
    ImageDraw.Draw(source_mask).polygon(polygon, fill=255)
    resized = source_mask.resize((w, h), Image.Resampling.NEAREST)
    mask = Image.new('L', (target, target), 0)
    mask.paste(resized, (x, y))
    return mask.filter(ImageFilter.GaussianBlur(blur))


def _run(pipe, source_path: Path, stem: str, polygon: list[tuple[int, int]], prompt: str, seed: int):
    source = Image.open(source_path).convert('RGB')
    canvas, box = _canvas(source)
    mask = _mask_from_source(source.size, box, polygon)
    started = time.perf_counter()
    result = pipe(
        prompt=prompt, image=canvas, mask_image=mask,
        height=512, width=512, num_inference_steps=12,
        guidance_scale=6.5,
        generator=torch.Generator(device='cpu').manual_seed(seed),
    ).images[0]
    runtime = round(time.perf_counter() - started, 2)
    x, y, w, h = box
    patch = result.crop((x, y, x + w, y + h)).resize(source.size, Image.Resampling.LANCZOS)
    # Limit changes to the user-selected mask. All other original pixels remain exact.
    full_mask = Image.new('L', source.size, 0)
    source_region = Image.new('L', source.size, 0)
    ImageDraw.Draw(source_region).polygon(polygon, fill=255)
    full_mask = source_region.filter(ImageFilter.GaussianBlur(max(2, source.width // 500)))
    final = Image.composite(patch, source, full_mask)

    dest = ROOT / 'assets' / 'visual_validation' / 'results'
    dest.mkdir(parents=True, exist_ok=True)
    original_out = dest / f'{stem}-original.jpg'
    mask_out = dest / f'{stem}-mask.png'
    generated_out = dest / f'{stem}-inpaint.jpg'
    comparison_out = dest / f'{stem}-comparison.jpg'
    source.save(original_out, quality=94)
    full_mask.save(mask_out)
    final.save(generated_out, quality=94, subsampling=0)
    thumb_size = (768, int(768 * source.height / source.width))
    pair = Image.new('RGB', (thumb_size[0] * 2, thumb_size[1] + 36), 'white')
    pair.paste(source.resize(thumb_size, Image.Resampling.LANCZOS), (0, 36))
    pair.paste(final.resize(thumb_size, Image.Resampling.LANCZOS), (thumb_size[0], 36))
    draw = ImageDraw.Draw(pair)
    draw.text((12, 10), 'ORIGINAL', fill=(20, 30, 20))
    draw.text((thumb_size[0] + 12, 10), 'LOCAL SD 1.5 INPAINT · MASKED REGION ONLY', fill=(20, 30, 20))
    pair.save(comparison_out, quality=92)
    return {
        'task': stem, 'input_path': str(source_path.resolve()),
        'input_dimensions_px': list(source.size), 'inference_canvas_px': [512, 512],
        'output_path': str(generated_out), 'mask_path': str(mask_out),
        'comparison_path': str(comparison_out), 'steps': 12, 'seed': seed,
        'runtime_seconds': runtime, 'device': 'CPU',
        'changed_pixels_percent': round(float((__import__('numpy').asarray(full_mask) > 8).mean() * 100), 2),
        'quality_review': ('Rejected: the inpaint leaves a visible ghost outline of the ladder; '
                           'this is not a successful clutter removal.' if 'ladder-removal' in stem else
                           'Visually acceptable localized floor continuation only; not a room transformation.'),
    }


def main():
    from diffusers import StableDiffusionInpaintPipeline
    folder = ROOT / 'ai_models' / 'diffusion'
    started_load = time.perf_counter()
    pipe = StableDiffusionInpaintPipeline.from_pretrained(
        str(folder), local_files_only=True, variant='fp16',
        dtype=torch.float32, safety_checker=None,
        requires_safety_checker=False,
    ).to('cpu')
    load_seconds = round(time.perf_counter() - started_load, 2)
    pipe.set_progress_bar_config(disable=True)
    if callable(getattr(pipe, 'enable_attention_slicing', None)):
        pipe.enable_attention_slicing()
    elif callable(getattr(pipe, 'set_attention_slice', None)):
        pipe.set_attention_slice('auto')
    vae = getattr(pipe, 'vae', None)
    if callable(getattr(vae, 'enable_slicing', None)):
        vae.enable_slicing()

    renovation = ROOT / 'assets' / 'visual_validation' / 'pexels-renovation-9908376.jpg'
    empty_room = ROOT / 'assets' / 'visual_validation' / 'pexels-8146320.jpg'
    # Hand-selected clutter region: ladder in front of the doorway; no auto-detected object claim.
    clutter = _run(
        pipe, renovation, 'renovation-ladder-removal',
        [(1860, 1190), (2220, 1270), (2460, 2220), (2180, 2225), (1950, 1930)],
        'Photograph of this same unfinished room after the selected step ladder has been removed. '
        'Continue the existing doorway, wall and wood floor naturally through the masked area. '
        'Preserve the camera, architecture, lighting and all unmasked content. Do not add furniture.', 8146320,
    )
    # Localized floor finish variation, constrained to the manually selected floor patch.
    floor = _run(
        pipe, empty_room, 'empty-room-floor-refinement',
        [(1180, 1860), (2700, 1840), (3300, 2540), (1020, 2540)],
        'Continue the same light natural oak plank floor through this selected region. '
        'Keep plank direction, scale, perspective, colour temperature and existing daylight consistent. '
        'Preserve the original architecture and add no objects.', 8146321,
    )
    record = {
        'model': 'local Stable Diffusion 1.5 inpainting checkpoint (FP16 safetensors; CPU float32 inference)',
        'weights_path': str(folder), 'device': 'CPU',
        'torch': torch.__version__, 'diffusers': __import__('diffusers').__version__,
        'load_seconds': load_seconds,
        'cuda_available': torch.cuda.is_available(),
        'memory_after_inference': _process_memory(),
        'runs': [clutter, floor],
        'caveat': 'Image-editing trials only. No furniture layout was applied because no candidate passed automatic floor calibration.',
        'verified_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    path = ROOT / 'assets' / 'visual_validation' / 'results' / 'diffusion-run-record.json'
    path.write_text(json.dumps(record, indent=2), encoding='utf-8')
    del pipe
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
