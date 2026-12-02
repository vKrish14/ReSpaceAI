import tempfile,unittest,uuid
from pathlib import Path
from application.database import store
from application.config import CACHE

class PersistenceTests(unittest.TestCase):
    def test_application_cache_and_temporary_paths_stay_on_f_drive(self):
        self.assertEqual(CACHE.drive.upper(),'F:')
        for key in ('HF_HOME','HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE','TORCH_HOME','PIP_CACHE_DIR','TEMP','TMP'):
            self.assertEqual(Path(__import__('os').environ[key]).drive.upper(),'F:',key)

    def test_database_has_project_and_furniture_tables(self):
        store.init_db()
        with store.connect() as c:
            names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({'projects','furniture','layouts','generations'}<=names)
    def test_schema_validates_measured_dimensions(self):
        from application.schemas.models import Furniture
        from pydantic import ValidationError
        with self.assertRaises(ValidationError): Furniture(id='x',name='x',width=-1,depth=.5)
    def test_room_and_reusable_inventory_schema(self):
        with store.connect() as c:
            names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({'rooms','furniture_library','events'}<=names)

if __name__=='__main__': unittest.main()
