from pathlib import Path
import json
import hashlib
from PIL import Image
from application.config import ROOT
from application.models.model_manager import MANAGER, ModelUnavailable
from application.models.vision_transformers import import_vision_components, image_processor_backend_kwargs

MODEL_ID="nvidia/segformer-b0-finetuned-ade-512-512"
def _photo_sha256(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024*1024),b''): digest.update(block)
    return digest.hexdigest()

def analyze(image_path,project_id,classes=None):
    """Run actual local SegFormer inference only when dependencies/weights already exist."""
    try:
        import torch
        transformers, _, _, SegformerImageProcessor, SegformerForSemanticSegmentation = import_vision_components()
    except Exception as e: raise ModelUnavailable(f"Segmentation could not import its local PyTorch/Transformers vision runtime: {type(e).__name__}: {e}") from e
    device="cuda" if torch.cuda.is_available() and MANAGER.resources()["gpu_free_gb"]>2.2 else "cpu"
    cache=ROOT/'ai_models/segmentation'
    source=str(cache) if (cache/'config.json').exists() else MODEL_ID
    try:
        def infer(run_device):
            processor=SegformerImageProcessor.from_pretrained(source,cache_dir=str(cache),local_files_only=True,**image_processor_backend_kwargs(transformers))
            model=SegformerForSemanticSegmentation.from_pretrained(source,cache_dir=str(cache),local_files_only=True).to(run_device).eval()
            image=Image.open(image_path).convert('RGB')
            if max(image.size)>1536: image.thumbnail((1536,1536),Image.Resampling.LANCZOS)
            inputs=processor(images=image,return_tensors='pt').to(run_device)
            with torch.inference_mode(): logits=model(**inputs).logits
            pred=torch.nn.functional.interpolate(logits,size=(image.height,image.width),mode='bilinear',align_corners=False).argmax(1)[0].cpu().numpy()
            labels={int(i):v for i,v in model.config.id2label.items()}; candidates={i for i,v in labels.items() if (classes is None and str(v).lower() in {'floor','wall','ceiling','bed','sofa','chair','table','cabinet','windowpane','door'}) or (classes and v in classes)}
            # A checkpoint's label inventory is not a list of detections. Only
            # report classes with a non-trivial pixel region in this inference.
            total=max(1,int(pred.size)); coverage={i:float((pred==i).sum())/total for i in candidates}
            chosen={i for i,share in coverage.items() if share >= .002}
            detected_labels={int(i):labels[i] for i in chosen}
            overlay=Image.blend(image,Image.fromarray(_color_mask(pred,chosen,labels)),.46) if chosen else image.copy()
            out=ROOT/'assets/masks'/project_id; out.mkdir(parents=True,exist_ok=True); dest=out/'segmentation_overlay.png'; overlay.save(dest)
            masks={}
            coverage_by_name={}
            for i in chosen:
                label=str(labels[i]); mask_path=out/f"class-{i}-{''.join(ch.lower() if ch.isalnum() else '-' for ch in label).strip('-')}.png"
                Image.fromarray((pred==i).astype('uint8')*255).save(mask_path); masks[label]=str(mask_path)
                coverage_by_name[label]=round(coverage[i]*100,2)
            source_path=Path(image_path).resolve(); stamp=source_path.stat()
            result={"analysis_version":2,"overlay":str(dest),"masks":masks,"labels":{str(i):detected_labels[i] for i in chosen},"class_coverage_percent":coverage_by_name,"label_semantics":"semantic pixel regions; not instance/object detection","device":run_device,"shape":list(pred.shape),"source_path":str(source_path),"source_size":stamp.st_size,"source_mtime_ns":stamp.st_mtime_ns,"source_sha256":_photo_sha256(source_path)}
            (out/'segmentation_result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
            return result
        return MANAGER.with_device_fallback("room segmentation",device,infer)
    except OSError as e: raise ModelUnavailable("SegFormer weights are not installed locally. Use Settings → Model setup for the optional model; no network download was attempted.") from e
def _color_mask(pred,chosen,labels):
    import numpy as np
    out=np.zeros((*pred.shape,3),dtype=np.uint8)
    palette={"floor":(119,145,119),"wall":(202,178,148),"bed":(170,130,170),"sofa":(148,130,112),"chair":(192,149,102),"table":(145,159,174)}
    for i in chosen: out[pred==i]=palette.get(str(labels[i]).lower(),(165,135,110))
    return out
