from __future__ import annotations
import gc, logging, threading, time
from datetime import datetime, timezone
from contextlib import contextmanager
from application.utils.system_info import available_ram_gb

log=logging.getLogger("respace.models")
class ModelUnavailable(RuntimeError): pass
class ModelManager:
    """Serializes optional model tasks; nothing downloads or loads until explicitly requested."""
    def __init__(self): self._lock=threading.Lock(); self._cache={}; self._last_runs={}
    def last_run(self,name=None):
        return dict(self._last_runs.get(name)) if name in self._last_runs else ({key:dict(value) for key,value in self._last_runs.items()} if name is None else None)
    def resources(self):
        ram=available_ram_gb()
        try:
            import torch
            cuda=torch.cuda.is_available(); free,total=torch.cuda.mem_get_info() if cuda else (0,0)
            return {"cuda":cuda,"gpu_free_gb":round(free/1024**3,2),"gpu_total_gb":round(total/1024**3,2),"ram_available_gb":round(ram,2) if ram else None,"torch":torch.__version__}
        except Exception: return {"cuda":False,"gpu_free_gb":0,"gpu_total_gb":0,"ram_available_gb":round(ram,2) if ram else None,"torch":"unavailable"}
    @contextmanager
    def task(self,name,device=None):
        with self._lock:
            start=time.perf_counter(); started=datetime.now(timezone.utc).isoformat(timespec='seconds'); log.info("%s started",name)
            try:
                yield
                self._last_runs[name]={"state":"Success","device":device or "unreported","started_at":started,"seconds":round(time.perf_counter()-start,2)}
            except Exception as e:
                self._last_runs[name]={"state":"Failed","device":device or "unreported","started_at":started,"seconds":round(time.perf_counter()-start,2),"reason":type(e).__name__}
                if isinstance(e,MemoryError): raise ModelUnavailable(f"{name} exhausted system memory. Try a smaller image or disable other local model tasks.") from e
                if "out of memory" in str(e).lower(): raise ModelUnavailable(f"{name} ran out of memory. Try a smaller image or CPU mode.") from e
                raise
            finally:
                self._cache.clear(); gc.collect()
                try:
                    import torch
                    if torch.cuda.is_available(): torch.cuda.empty_cache()
                except Exception: pass
                log.info("%s finished in %.2fs",name,time.perf_counter()-start)

    def with_device_fallback(self,name,preferred_device,inference):
        """Run one serialized model task and retry on CPU only after a CUDA OOM."""
        try:
            with self.task(name,preferred_device): return inference(preferred_device)
        except ModelUnavailable as exc:
            oom=any(token in str(exc).lower() for token in ("out of memory","exhausted system memory"))
            if preferred_device!="cuda" or not oom: raise
            log.warning("%s CUDA allocation failed; retrying once on CPU",name)
            with self.task(name+" (CPU fallback)","cpu"): return inference("cpu")

MANAGER=ModelManager()
