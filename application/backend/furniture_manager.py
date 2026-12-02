from pathlib import Path
from PIL import Image
from application.config import ROOT
from application.models.model_manager import MANAGER, ModelUnavailable
from application.backend.image_compositor import valid_transparent_cutout
import importlib.util
import os
from importlib import metadata


def _u2net_checkpoint() -> Path:
    # rembg resolves the official U2Net model under
    # <U2NET_HOME>/models/u2net/u2net.onnx.
    return Path(os.getenv('U2NET_HOME', str(ROOT / 'ai_models/background_removal'))) / 'models/u2net/u2net.onnx'

def extraction_status():
    model_path=_u2net_checkpoint()
    missing=[name for name in ('rembg','onnxruntime') if importlib.util.find_spec(name) is None]
    if missing:
        return {'ready':False,'state':'Missing dependencies','detail':'Install '+', '.join(missing)+' from requirements-ai.txt in the F: environment to extract transparent furniture foregrounds.','dependencies':{name:('missing' if name in missing else metadata.version(name)) for name in ('rembg','onnxruntime')},'weights_present':model_path.is_file(),'storage_path':str(model_path),'size_bytes':model_path.stat().st_size if model_path.is_file() else 0}
    try:
        from rembg import new_session, remove  # noqa: F401
    except Exception as exc:
        return {'ready':False,'state':'Inference unavailable','detail':f'The local rembg runtime cannot import: {type(exc).__name__}: {exc}','dependencies':{'rembg':metadata.version('rembg'),'onnxruntime':metadata.version('onnxruntime')},'weights_present':model_path.is_file(),'storage_path':str(model_path),'size_bytes':model_path.stat().st_size if model_path.is_file() else 0}
    if not model_path.is_file():
        return {'ready':False,'state':'Missing checkpoint','detail':f'Local U2Net weights are not installed at {model_path}. Model setup never downloads automatically.','dependencies':{'rembg':metadata.version('rembg'),'onnxruntime':metadata.version('onnxruntime')},'weights_present':False,'storage_path':str(model_path),'size_bytes':0}
    return {'ready':True,'state':'Ready to extract','detail':'rembg and local U2Net checkpoint are available.','dependencies':{'rembg':metadata.version('rembg'),'onnxruntime':metadata.version('onnxruntime')},'weights_present':True,'storage_path':str(model_path),'size_bytes':model_path.stat().st_size}

def extract_background(image_path,project_id,item_id):
    """Optional local rembg extraction. Retains original; never substitutes a fake mask."""
    status=extraction_status()
    if not status['ready']: raise ModelUnavailable(status['detail'])
    try: from rembg import remove, new_session
    except Exception as e: raise ModelUnavailable(f"Could not import rembg foreground extraction: {e}")
    model_path=_u2net_checkpoint()
    if not model_path.exists(): raise ModelUnavailable(f"The local U2Net checkpoint is missing: {model_path}. Review its license and setup instructions, then place it at this path.")
    target=ROOT/'assets/furniture'/project_id; target.mkdir(parents=True,exist_ok=True); dest=target/f'{item_id}_foreground.png'
    with MANAGER.task("furniture foreground extraction"):
        source=Image.open(image_path).convert('RGBA'); output=remove(source,session=new_session('u2net')); output.save(dest)
    if not valid_transparent_cutout(dest):
        dest.unlink(missing_ok=True)
        raise ModelUnavailable('The extraction output did not contain a valid transparent foreground. The original furniture photo was preserved.')
    return str(dest)
