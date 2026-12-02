from __future__ import annotations
from pathlib import Path
import uuid
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from application.config import ROOT
from application.models.model_manager import MANAGER,ModelUnavailable
from application.models.availability import diffusion_model_status
from application.backend.image_compositor import place_assets, validate_floor_plane, _room_to_image
from application.backend.layout_engine import corners
from application.backend.design_profiles import build_room_design_prompt
import json
import time

def diffusion_status():
    status=diffusion_model_status(); weights=ROOT/'ai_models/diffusion'
    deps=status.get('dependencies',{})
    package_available=all(deps.get(name) not in (None,'missing') for name in ('diffusers','accelerate'))
    return {'package_available':package_available,'weights_available':bool(status.get('weights_present')),'weights_path':str(weights),'torch':MANAGER.resources(),'ready':status['ready'],'state':status['state'],'detail':status['detail']}
def _has_diffusers():
    try: import diffusers,accelerate; return True
    except Exception:return False

def configure_pipeline_memory(pipe):
    """Apply optional attention/VAE memory optimizations across Diffusers APIs."""
    if callable(getattr(pipe,'enable_attention_slicing',None)):
        pipe.enable_attention_slicing()
    elif callable(getattr(pipe,'set_attention_slice',None)):
        pipe.set_attention_slice('auto')
    vae=getattr(pipe,'vae',None)
    if callable(getattr(vae,'enable_slicing',None)):
        vae.enable_slicing()


def _room_edit_mask(room_path, project_id, size):
    """Build an edit region from local semantic room labels while protecting openings."""
    from PIL import ImageFilter
    source = Image.open(room_path).convert('RGB')
    width, height = source.size
    class_masks = {}
    try:
        from application.backend.room_analyzer import analyze
        result = analyze(room_path, project_id)
        for label, path in result.get('masks', {}).items():
            if Path(path).is_file():
                class_masks[label.lower()] = Image.open(path).convert('L').resize((width, height), Image.Resampling.NEAREST)
    except Exception:
        # Existing manually supplied mask files can still support a design when
        # the optional analyzer cannot run in the current environment.
        folder = ROOT / 'assets' / 'masks' / project_id
        for path in folder.glob('class-*.png'):
            label = path.stem.rsplit('-', 1)[-1].lower()
            try: class_masks[label] = Image.open(path).convert('L').resize((width, height), Image.Resampling.NEAREST)
            except OSError: pass

    mask = Image.new('L', (width, height), 0)
    editable_labels = ('floor', 'sofa', 'chair', 'table', 'cabinet', 'bed', 'rug', 'furniture')
    for label, region in class_masks.items():
        if any(token in label for token in editable_labels):
            mask = Image.fromarray(np.maximum(np.asarray(mask), np.asarray(region)).astype('uint8'), 'L')

    # Let the model add grounded furniture where wall meets floor. Start from
    # the semantic floor boundary per column; preserve all detected openings.
    floor = class_masks.get('floor')
    if floor is not None:
        floor_pixels = np.asarray(floor) > 127
        floor_top = np.full(width, height, dtype=np.int32)
        for x in range(width):
            ys = np.flatnonzero(floor_pixels[:, x])
            if ys.size:
                floor_top[x] = int(ys.min())
        extension = max(24, int(height * .24))
        editable = np.zeros((height, width), dtype=bool)
        for x, top in enumerate(floor_top):
            if top < height:
                y0 = max(0, int(top) - extension)
                editable[y0:, x] = True
        if editable.any():
            mask = Image.fromarray(np.maximum(np.asarray(mask), editable.astype('uint8') * 255).astype('uint8'), 'L')

    protect = Image.new('L', (width, height), 0)
    for label, region in class_masks.items():
        if any(token in label for token in ('window', 'door', 'ceiling')):
            protect = Image.fromarray(np.maximum(np.asarray(protect), np.asarray(region)).astype('uint8'), 'L')
    # When segmentation yields no useable edit labels, safely offer a lower-room
    # edit band. The user is still shown the original photo for comparison.
    if np.asarray(mask).mean() < 5:
        fallback = Image.new('L', (width, height), 0)
        ImageDraw.Draw(fallback).polygon([(0, int(height * .54)), (width, int(height * .54)), (width, height), (0, height)], fill=255)
        mask = fallback
    mask = Image.fromarray(np.where(np.asarray(protect) > 127, 0, np.asarray(mask)).astype('uint8'), 'L')
    # The checkpoint often invents a blank border at the image edge when the
    # whole floor is editable. Preserve the bottom strip of the source photo;
    # the soft edge below feathers the transition into the inpainted floor.
    editable = np.asarray(mask).copy()
    editable[int(height * .94):, :] = 0
    mask = Image.fromarray(editable, 'L')
    mask = mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(4))
    scaled = source.copy(); scaled.thumbnail(size, Image.Resampling.LANCZOS)
    left = (size[0] - scaled.width) // 2; top = (size[1] - scaled.height) // 2
    canvas = Image.new('RGB', size, (232, 229, 222)); canvas.paste(scaled, (left, top))
    mask_canvas = Image.new('L', size, 0)
    resized_mask = mask.resize(scaled.size, Image.Resampling.LANCZOS)
    mask_canvas.paste(resized_mask, (left, top))
    return source, mask, canvas, mask_canvas, (left, top, scaled.width, scaled.height)


def transform_room_photo(room_path, project_id, *, style, palette, room_type, instruction='',
                         objective='', furniture=None, seed=73, variants=1, steps=20, size=(512, 512)):
    """Generate actual room-photo redesigns from a source photo and style direction.

    This path is intentionally independent of floor calibration and catalog cutouts.
    The diffusion model creates the visual; geometry and reference compositing stay
    available as separate planning tools.
    """
    status = diffusion_status()
    if not status['ready']:
        raise ModelUnavailable(status['detail'])
    try:
        import torch
        from diffusers import StableDiffusionInpaintPipeline
    except Exception as exc:
        raise ModelUnavailable(f'Could not load the local image-generation runtime: {exc}') from exc
    if not Path(room_path).is_file():
        raise ModelUnavailable('The source room photograph is missing.')
    variants = max(1, min(2, int(variants)))
    source, full_mask, canvas, mask_canvas, box = _room_edit_mask(room_path, project_id, size)
    if np.asarray(mask_canvas).mean() < 6:
        raise ModelUnavailable('Room segmentation did not identify enough editable wall, floor, or furniture area.')
    if np.asarray(mask_canvas).mean() > 191:
        raise ModelUnavailable('The editable region covers too much of the photograph to preserve room architecture safely.')
    run_device = 'cuda' if torch.cuda.is_available() and MANAGER.resources()['gpu_free_gb'] >= 2.6 else 'cpu'
    folder = ROOT / 'ai_models' / 'diffusion'
    started_load = time.perf_counter()
    pipe = None
    results = []
    try:
        pipe = StableDiffusionInpaintPipeline.from_pretrained(
            str(folder), local_files_only=True, variant='fp16',
            dtype=torch.float16 if run_device == 'cuda' else torch.float32,
            safety_checker=None, requires_safety_checker=False,
        )
        configure_pipeline_memory(pipe)
        if run_device == 'cuda':
            if callable(getattr(pipe, 'enable_sequential_cpu_offload', None)):
                pipe.enable_sequential_cpu_offload()
            else:
                pipe.enable_model_cpu_offload()
        else:
            pipe.to('cpu')
        pipe.set_progress_bar_config(disable=True)
        load_seconds = round(time.perf_counter() - started_load, 2)
        prompt_inputs = dict(room_type=room_type, style=style, palette=palette, instruction=instruction,
                             objective=objective, furniture=furniture or [])
        for offset in range(variants):
            current_seed = int(seed) + offset
            prompt = build_room_design_prompt(**prompt_inputs, variant=offset, tokenizer=pipe.tokenizer, max_tokens=75)
            run_started = time.perf_counter()
            def infer(device):
                generator = torch.Generator(device='cpu').manual_seed(current_seed)
                return pipe(
                    prompt=prompt,
                    negative_prompt='unrelated room, altered camera viewpoint, warped walls, extra windows, duplicated furniture, floating objects, cutout collage, illustration, text, watermark, blurry, low detail',
                    image=canvas, mask_image=mask_canvas,
                    height=size[1], width=size[0], num_inference_steps=int(steps),
                    guidance_scale=7.0, generator=generator,
                ).images[0]
            if run_device == 'cuda':
                try:
                    with MANAGER.task('Room photo redesign · local diffusion', 'cuda'):
                        generated = infer('cuda')
                except ModelUnavailable as exc:
                    if 'out of memory' not in str(exc).lower():
                        raise
                    del pipe; pipe = None
                    torch.cuda.empty_cache()
                    pipe = StableDiffusionInpaintPipeline.from_pretrained(
                        str(folder), local_files_only=True, variant='fp16', dtype=torch.float32,
                        safety_checker=None, requires_safety_checker=False,
                    )
                    configure_pipeline_memory(pipe); pipe.to('cpu'); pipe.set_progress_bar_config(disable=True)
                    run_device = 'cpu'
                    with MANAGER.task('Room photo redesign · CPU fallback', 'cpu'):
                        generated = infer('cpu')
            else:
                with MANAGER.task('Room photo redesign · local diffusion', 'cpu'):
                    generated = infer('cpu')
            left, top, crop_width, crop_height = box
            generated = generated.crop((left, top, left + crop_width, top + crop_height)).resize(source.size, Image.Resampling.LANCZOS)
            # Keep the detected architecture and room boundary pixels exact.
            final = Image.composite(generated, source, full_mask)
            final = final.convert('RGB')
            if final.size != source.size or final.width < 256 or final.height < 256:
                raise ModelUnavailable('The generated image did not pass the output-dimension check.')
            diff = np.abs(np.asarray(final, dtype=np.int16) - np.asarray(source, dtype=np.int16)).mean(axis=2)
            changed = float((diff > 10).mean() * 100)
            if changed < 1.0:
                raise ModelUnavailable('The model returned an almost unchanged photograph. Try a more specific design instruction or another seed.')
            dest = ROOT / 'assets/generated' / project_id
            dest.mkdir(parents=True, exist_ok=True)
            output = dest / f'room-design-{current_seed}-{uuid.uuid4().hex[:8]}.jpg'
            final.save(output, quality=94, subsampling=0)
            results.append({
                'path': str(output), 'prompt': prompt, 'seed': current_seed, 'device': run_device,
                'runtime_seconds': round(time.perf_counter() - run_started, 2),
                'load_seconds': load_seconds, 'resolution': list(size), 'output_size': list(final.size),
                'prompt_token_count': len(pipe.tokenizer.encode(prompt, add_special_tokens=True)),
                'mask_coverage_percent': round(float(np.asarray(full_mask).mean() / 255 * 100), 2),
                'changed_pixels_percent': round(changed, 2),
                'model': 'Local Stable Diffusion 1.5 inpainting checkpoint · FP16 weights',
            })
        report = {'source': str(Path(room_path).resolve()), 'model': results[0]['model'], 'device': run_device,
                  'runs': results, 'verified_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        report_path = ROOT / 'assets/generated' / project_id / f'room-design-{seed}-report.json'
        report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        return results
    except ModelUnavailable:
        raise
    except Exception as exc:
        raise ModelUnavailable(f'Local room-photo generation failed: {type(exc).__name__}: {exc}') from exc
    finally:
        if pipe is not None:
            del pipe
        import gc
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

def refine_with_local_diffusion(room_path,placements,project_id,seed,style,instruction,room_length=None,room_width=None,steps=18,floor_plane=None):
    """Inpaint only calibrated layout footprints, then reapply exact furniture references."""
    status=diffusion_status()
    if not status['ready']: raise ModelUnavailable(status['detail'])
    try:
        import torch
        from diffusers import StableDiffusionInpaintPipeline
    except Exception as e: raise ModelUnavailable(f'Could not load the local diffusion runtime: {e}')
    image=Image.open(room_path).convert('RGB'); original_size=image.size
    calibration_error=validate_floor_plane(floor_plane,original_size,room_path,(room_length,room_width))
    if calibration_error: raise ModelUnavailable(calibration_error)
    if not placements: raise ModelUnavailable('A geometry-validated furniture layout is required before diffusion refinement.')
    image.thumbnail((512,512)); canvas=Image.new('RGB',(512,512),(238,234,225)); left=(512-image.width)//2; top=(512-image.height)//2; canvas.paste(image,(left,top))
    # Build mask polygons from measured furniture footprints projected through
    # the same calibrated homography used by the reference compositor.
    mask=Image.new('L',(512,512),0); d=ImageDraw.Draw(mask)
    project=_room_to_image(floor_plane,float(room_length),float(room_width))
    sx,sy=image.width/original_size[0],image.height/original_size[1]
    for p in placements:
        footprint=corners(p)
        projected=[project(x,y) for x,y in footprint]
        x0=left+min(point[0] for point in projected)*sx; x1=left+max(point[0] for point in projected)*sx
        baseline=top+max(point[1] for point in projected)*sy
        center=project(float(p['x']),float(p['y']))
        dx=.1 if float(p['x'])+.1<=float(room_length) else -.1
        dy=.1 if float(p['y'])+.1<=float(room_width) else -.1
        scale_m=(np.linalg.norm(project(float(p['x'])+dx,float(p['y']))-center)/abs(dx)
                 +np.linalg.norm(project(float(p['x']),float(p['y'])+dy)-center)/abs(dy))*.5
        height_px=scale_m*float(p.get('height',.8))*min(sx,sy)
        y0=top+min(point[1] for point in projected)*sy-height_px
        d.polygon([(x0,y0),(x1,y0),(x1,baseline),(x0,baseline)],fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(5))
    prompt=(f"Refine only the masked furniture footprints in this {style.lower()} interior photograph. "
            "Keep all unmasked pixels, walls, windows, doors, camera viewpoint, and room architecture unchanged. "
            "Do not add, remove, relocate, or duplicate furniture. The measured layout and selected catalog assets are authoritative. "
            f"User design direction: {instruction or 'none provided'}. [floor-plane-calibrated:v1]")
    device='cuda' if torch.cuda.is_available() and MANAGER.resources()['gpu_free_gb']>3.0 else 'cpu'
    try:
        with MANAGER.task('Stable Diffusion 1.5 inpainting'):
            pipe=StableDiffusionInpaintPipeline.from_pretrained(str(ROOT/'ai_models/diffusion'),local_files_only=True,variant='fp16',dtype=torch.float16 if device=='cuda' else torch.float32,safety_checker=None,requires_safety_checker=False)
            configure_pipeline_memory(pipe)
            if device=='cuda': pipe.enable_model_cpu_offload()
            else: pipe.to('cpu')
            generator=torch.Generator(device='cpu').manual_seed(int(seed))
            out=pipe(prompt=prompt,image=canvas,mask_image=mask,num_inference_steps=steps,guidance_scale=6.5,generator=generator).images[0]
            # Remove the letterbox and restore the source aspect ratio; resizing the full square
            # directly would stretch room geometry and the furniture placement.
            out=out.crop((left,top,left+image.width,top+image.height)).resize(original_size,Image.Resampling.LANCZOS)
            # Restore actual reference cutouts after generative refinement, keeping reference identity visible.
            final=place_assets(out,placements,room_length,room_width,floor_plane)
            dest=ROOT/'assets/generated'/project_id; dest.mkdir(parents=True,exist_ok=True); path=dest/f'generative-refinement-{seed}-{uuid.uuid4().hex[:8]}.jpg'; final.save(path,quality=95,subsampling=0)
            return str(path),prompt,device
    except OSError as e: raise ModelUnavailable(f"Local inpainting weights could not be loaded from {ROOT/'ai_models/diffusion'}: {e}") from e
