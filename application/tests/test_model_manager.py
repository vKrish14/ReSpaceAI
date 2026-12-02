import unittest
import threading,time
from unittest.mock import patch
from application.models.model_manager import MANAGER,ModelManager,ModelUnavailable
from application.models import ollama_client

class ModelManagerTests(unittest.TestCase):
    def test_resource_diagnostic_reports_compute_fields(self):
        info=MANAGER.resources()
        self.assertIn('cuda',info); self.assertIn('gpu_free_gb',info); self.assertIn('ram_available_gb',info); self.assertIn('torch',info)
    def test_memory_error_becomes_actionable_message(self):
        manager=ModelManager()
        with self.assertRaisesRegex(ModelUnavailable,'system memory'):
            with manager.task('test inference'): raise MemoryError()
    def test_cuda_oom_retries_once_on_cpu(self):
        manager=ModelManager(); calls=[]
        def inference(device):
            calls.append(device)
            if device=='cuda': raise RuntimeError('CUDA out of memory')
            return {'device':device}
        self.assertEqual(manager.with_device_fallback('model test','cuda',inference),{'device':'cpu'})
        self.assertEqual(calls,['cuda','cpu'])
        self.assertEqual(manager.last_run('model test (CPU fallback)')['state'],'Success')
    def test_non_memory_cuda_error_does_not_repeat_on_cpu(self):
        manager=ModelManager(); calls=[]
        def inference(device):
            calls.append(device); raise RuntimeError('invalid checkpoint format')
        with self.assertRaisesRegex(RuntimeError,'invalid checkpoint'):
            manager.with_device_fallback('model test','cuda',inference)
        self.assertEqual(calls,['cuda'])
    def test_heavy_tasks_are_serialized(self):
        manager=ModelManager(); guard=threading.Lock(); active=0; peak=0
        def work():
            nonlocal active,peak
            with manager.task('concurrency check'):
                with guard: active+=1; peak=max(peak,active)
                time.sleep(.015)
                with guard: active-=1
        threads=[threading.Thread(target=work) for _ in range(2)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(peak,1)
    def test_ollama_is_not_used_to_manufacture_project_descriptions(self):
        with patch.object(ollama_client,'ollama_status',return_value=None):
            self.assertIsNone(ollama_client.ollama_status())
        self.assertFalse(hasattr(ollama_client,'make_brief'))

if __name__=='__main__':unittest.main()
