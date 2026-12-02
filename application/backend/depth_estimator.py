from pathlib import Path
import json
import hashlib
from PIL import Image
import numpy as np
from application.config import ROOT
from application.models.model_manager import MANAGER, ModelUnavailable
from application.models.vision_transformers import import_vision_components, image_processor_backend_kwargs

def _photo_sha256(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024*1024),b''): digest.update(block)
    return digest.hexdigest()

def estimate(image_path,project_id):
    try:
        import torch
        transformers, AutoImageProcessor, AutoModelForDepthEstimation, _, _ = import_vision_components()
    except Exception as e: raise ModelUnavailable(f"Depth estimation could not import its local PyTorch/Transformers vision runtime: {type(e).__name__}: {e}") from e
    model_id="Intel/dpt-hybrid-midas"; local=ROOT/'ai_models/depth'; model_source=str(local) if (local/'config.json').exists() else model_id; device="cuda" if torch.cuda.is_available() and MANAGER.resources()['gpu_free_gb']>2.3 else 'cpu'
    try:
        def infer(run_device):
            proc=AutoImageProcessor.from_pretrained(model_source,cache_dir=str(local),local_files_only=True,**image_processor_backend_kwargs(transformers)); model=AutoModelForDepthEstimation.from_pretrained(model_source,cache_dir=str(local),local_files_only=True).to(run_device).eval()
            im=Image.open(image_path).convert('RGB')
            if max(im.size)>1536: im.thumbnail((1536,1536),Image.Resampling.LANCZOS)
            x=proc(images=im,return_tensors='pt').to(run_device)
            with torch.inference_mode(): y=model(**x).predicted_depth
            y=torch.nn.functional.interpolate(y.unsqueeze(1),size=(im.height,im.width),mode='bicubic',align_corners=False).squeeze().cpu().numpy()
            if not np.isfinite(y).all() or float(np.ptp(y)) < 1e-6:
                raise ModelUnavailable('The local depth model returned no usable relative-depth variation for this image. No map was saved.')
            y=(255*(y-y.min())/max(1e-8,y.max()-y.min())).astype('uint8')
            dest=ROOT/'assets/masks'/project_id/'relative_depth.png'; dest.parent.mkdir(parents=True,exist_ok=True); Image.fromarray(y).save(dest)
            source=Path(image_path).resolve(); stamp=source.stat()
            (dest.parent/'relative_depth.json').write_text(json.dumps({'path':str(dest),'source_path':str(source),'source_size':stamp.st_size,'source_mtime_ns':stamp.st_mtime_ns,'source_sha256':_photo_sha256(source),'device':run_device,'shape':[im.height,im.width]},indent=2),encoding='utf-8')
            return str(dest)
        return MANAGER.with_device_fallback("relative depth estimation",device,infer)
    except OSError as e: raise ModelUnavailable("MiDaS weights are not installed locally. No network download was attempted.") from e
