import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest

from application.backend.layout_engine import generate, validate
from application.database import store
from application.schemas.models import Furniture


class FurnitureProjectWorkflowTests(unittest.TestCase):
    def test_active_room_has_confirmed_project_delete_control(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            database = Path(temp_dir) / 'active-delete-ui.sqlite3'
            with patch.object(store, 'DB_PATH', database):
                store.init_db()
                project_id = store.create_project('Active room to remove', 'Bedroom')
                app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py')
                app.session_state['active_project_id'] = project_id
                app.session_state['project_id'] = project_id
                app.session_state['page'] = 'Room Setup'
                app.run(timeout=30)
                delete_key = 'delete_active_project_' + project_id
                confirm_key = 'confirm_active_delete_' + project_id
                app.button(key=delete_key).click().run(timeout=30)
                self.assertTrue(any(button.key == confirm_key for button in app.button))
                app.button(key=confirm_key).click().run(timeout=30)
                self.assertIsNone(store.get_project(project_id))

    def test_project_gallery_delete_control_requires_confirmation(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            database = Path(temp_dir) / 'delete-project-ui.sqlite3'
            with patch.object(store, 'DB_PATH', database):
                store.init_db()
                project_id = store.create_project('Project to remove', 'Bedroom')
                app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py')
                app.session_state['active_project_id'] = project_id
                app.session_state['project_id'] = project_id
                app.session_state['page'] = 'Projects'
                app.run(timeout=30)
                self.assertFalse(app.exception, [item.message for item in app.exception])
                app.button(key='del_' + project_id).click().run(timeout=30)
                self.assertTrue(any(button.key == 'confirm_project_delete' for button in app.button))
                app.button(key='confirm_project_delete').click().run(timeout=30)
                self.assertIsNone(store.get_project(project_id))

    def test_project_page_adds_library_and_new_furniture_then_generates_layout(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            database = Path(temp_dir) / 'ui-workflow.sqlite3'
            with patch.object(store, 'DB_PATH', database):
                store.init_db()
                project_id = store.create_project('UI living room')
                store.update_project(project_id, room_json=json.dumps({'length': 5, 'width': 4, 'openings': []}), image_path='room.jpg')
                library_piece = Furniture(
                    id=str(uuid.uuid4()), name='Saved sofa', category='Sofa', quantity=1,
                    width=1.2, depth=.7, height=.8, colour='Olive', material='Linen',
                )
                store.save_library_item(library_piece.model_dump())
                try:
                    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py')
                    app.session_state['project_id'] = project_id
                    app.session_state['page'] = 'Furniture Library'
                    app.run(timeout=30)
                    self.assertFalse(app.exception, [item.message for item in app.exception])
                    self.assertTrue(any('Furniture & Inventory' in str(item.value) for item in app.markdown))

                    app.button(key='add_library_' + library_piece.id).click().run(timeout=30)
                    self.assertFalse(app.exception, [item.message for item in app.exception])
                    project_sofa = store.get_project(project_id)['furniture'][0]
                    self.assertEqual(project_sofa['source_library_id'], library_piece.id)

                    new_name = [item for item in app.text_input if item.label == 'Furniture name'][-1]
                    new_name.set_value('Room chair')
                    app.button(key='FormSubmitter:new_project_furniture-Add furniture to this room').click().run(timeout=30)
                    chair = next(item for item in store.get_project(project_id)['furniture'] if item['name'] == 'Room chair')

                    app.number_input(key='qty_' + project_sofa['id']).set_value(2)
                    app.button(key='FormSubmitter:edit_project_furniture_' + project_sofa['id'] + '-Save furniture changes').click().run(timeout=30)
                    self.assertEqual(next(item for item in store.get_project(project_id)['furniture'] if item['id'] == project_sofa['id'])['quantity'], 2)

                    app.session_state['page'] = 'Layout Studio'
                    app.run(timeout=30)
                    next(button for button in app.button if button.label == 'Generate feasible arrangements').click().run(timeout=30)
                    self.assertFalse(app.exception, [item.message for item in app.exception])
                    reopened = store.get_project(project_id)
                    self.assertGreaterEqual(len(reopened['layouts']), 1)
                    placements = json.loads(reopened['layouts'][0]['placements_json'])
                    self.assertEqual(sum(piece['id'] == project_sofa['id'] for piece in placements), 2)
                    self.assertEqual(sum(piece['id'] == chair['id'] for piece in placements), 1)
                    self.assertEqual(len(reopened['furniture']), 2)

                    app.session_state['page'] = 'Furniture Library'
                    app.run(timeout=30)
                    app.button(key='remove_project_' + project_sofa['id']).click().run(timeout=30)
                    self.assertTrue(any(button.key == 'confirm_remove_' + project_sofa['id'] for button in app.button))
                    app.button(key='confirm_remove_' + project_sofa['id']).click().run(timeout=30)
                    self.assertNotIn(project_sofa['id'], {item['id'] for item in store.get_project(project_id)['furniture']})
                    self.assertTrue(Path(store.library_items()[0]['image_path']).is_file())
                finally:
                    store.delete_project(project_id)
                    store.delete_library_item(library_piece.id)

    def test_library_copy_edit_layout_reopen_and_safe_removal(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root = Path(temp_dir)
            database = root / 'workflow.sqlite3'
            original_photo = root / 'sofa.jpg'
            Image.new('RGB', (320, 220), (120, 135, 115)).save(original_photo)
            project_a = project_b = None
            library_id = str(uuid.uuid4())

            with patch.object(store, 'DB_PATH', database):
                store.init_db()
                project_a = store.create_project('Living room', 'Living room')
                project_b = store.create_project('Guest room', 'Bedroom')
                sofa = Furniture(
                    id=library_id, name='Library sofa', category='Sofa', quantity=1,
                    width=1.4, depth=.75, height=.8, colour='Olive', material='Linen',
                    image_path=str(original_photo),
                )
                store.save_library_item(sofa.model_dump())
                library_photo = store.library_items()[0]['image_path']

                first_id = store.import_library_item(project_a, library_id)
                second_id = store.import_library_item(project_b, library_id)
                self.assertEqual(store.import_library_item(project_a, library_id), first_id)
                self.assertNotEqual(first_id, second_id)
                first = store.get_project(project_a)['furniture'][0]
                second = store.get_project(project_b)['furniture'][0]
                self.assertEqual(first['source_library_id'], library_id)
                self.assertNotEqual(first['image_path'], library_photo)
                self.assertNotEqual(first['image_path'], second['image_path'])
                self.assertTrue(Path(first['image_path']).is_file())
                self.assertTrue(Path(second['image_path']).is_file())

                store.save_furniture(project_a, {**first, 'quantity': 2, 'width': 1.1})
                chair = Furniture(
                    id=str(uuid.uuid4()), name='Project chair', category='Chair', quantity=1,
                    width=.55, depth=.55, height=.85, colour='Natural', material='Oak',
                )
                store.save_furniture(project_a, chair)
                inventory = store.get_project(project_a)['furniture']
                self.assertEqual(len(inventory), 2)
                self.assertEqual(store.library_items()[0]['width'], 1.4)
                self.assertEqual(store.library_items()[0]['quantity'], 1)

                alternatives = generate(inventory, 5, 4, clearance=.25, seed=41, count=1)
                self.assertTrue(alternatives)
                layout = alternatives[0]
                self.assertEqual(validate(layout, 5, 4, clearance=.25), [])
                self.assertEqual(sum(p['id'] == first_id for p in layout), 2)
                self.assertEqual(sum(p['id'] == chair.id for p in layout), 1)
                self.assertTrue(any(p['category'] == 'Sofa' and p['width'] == 1.1 for p in layout))
                self.assertTrue(any(p['id'] == first_id and p['height'] == .8 for p in layout))
                store.save_layout(project_a, 41, 80, 'workflow layout', layout)

                reopened = store.get_project(project_a)
                self.assertEqual({item['id'] for item in reopened['furniture']}, {first_id, chair.id})
                self.assertEqual(next(item for item in reopened['furniture'] if item['id'] == first_id)['quantity'], 2)
                self.assertEqual(len(reopened['layouts']), 1)

                store.delete_furniture(first_id)
                self.assertEqual(store.get_project(project_a)['furniture'][0]['id'], chair.id)
                self.assertTrue(Path(library_photo).is_file())
                self.assertEqual(len(store.library_items()), 1)
                self.assertTrue(Path(second['image_path']).is_file())

                store.delete_project(project_a)
                project_a = None
                store.delete_project(project_b)
                project_b = None
                store.delete_library_item(library_id)
                self.assertFalse(Path(library_photo).exists())


if __name__ == '__main__':
    unittest.main()
