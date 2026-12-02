"""Offline synthetic-image smoke test for the installed FP16 SD 1.5 inpaint model."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'

import torch
from PIL import Image, ImageDraw
from diffusers import StableDiffusionInpaintPipeline

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from application.config import ROOT
from application.models.availability import _diffusion_smoke_signature, diffusion_model_status


def main() -> None:
    status = diffusion_model_status()
    if not status.get('weights_present'):
        raise SystemExit(status.get('detail', 'The local checkpoint is incomplete.'))
    folder = ROOT / 'ai_models' / 'diffusion'
    pipeline = StableDiffusionInpaintPipeline.from_pretrained(
        str(folder), local_files_only=True, variant='fp16', dtype=torch.float32,
        safety_checker=None, requires_safety_checker=False,
    ).to('cpu')
    pipeline.set_progress_bar_config(disable=True)
    room = Image.new('RGB', (64, 64), (220, 215, 205))
    mask = Image.new('L', room.size, 0)
    ImageDraw.Draw(mask).rectangle((20, 20, 43, 43), fill=255)
    result = pipeline(
        prompt='a neutral interior detail', image=room, mask_image=mask,
        height=64, width=64, num_inference_steps=1, guidance_scale=1.0,
        generator=torch.Generator(device='cpu').manual_seed(1),
    ).images[0]
    if result.size != room.size or result.mode != 'RGB':
        raise SystemExit(f'Unexpected inference output: {result.mode} {result.size}')
    record = {
        'success': True, 'device': 'CPU', 'image_size': list(result.size),
        'steps': 1, 'input': 'synthetic 64x64 image and mask; no user room data',
        'signature': _diffusion_smoke_signature(folder),
        'verified_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    marker = ROOT / 'assets' / 'model_status' / 'diffusion_smoke.json'
    marker.parent.mkdir(parents=True, exist_ok=True)
    temporary = marker.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(record, indent=2), encoding='utf-8')
    temporary.replace(marker)
    print(json.dumps({'success': True, 'device': 'CPU', 'image_size': result.size, 'steps': 1, 'record': str(marker)}, indent=2))


if __name__ == '__main__':
    main()
