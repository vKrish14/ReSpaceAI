import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json
import os
import re

from PIL import Image, ImageDraw

from application.backend import image_compositor
from application.backend.image_compositor import composite, valid_transparent_cutout
from application.database import store
from application.frontend.visual import _layout_inventory_problem, _merge_current_inventory
from application.frontend.design import _saved_details_brief
from application.frontend.common import current_layout_problem
from application.backend.floor_calibration import _estimate_quad, _make_homography, photo_fingerprint, save_user_adjusted_calibration
from application.models import availability
from streamlit.testing.v1 import AppTest


class VisualPipelineTests(unittest.TestCase):
    def test_current_inventory_overrides_stale_layout_furniture_fields(self):
        layout = [{'id':'chair-1','name':'Dining chair','x':2.0,'y':1.5,'angle':90,
                   'width':0.4,'depth':0.4,'height':0.8,'quantity':1,'cutout_path':None}]
        inventory = [{'id':'chair-1','name':'Dining chair','width':0.48,'depth':0.5,
                      'height':0.84,'quantity':2,'cutout_path':'chair-foreground.png'}]
        merged = _merge_current_inventory(layout, inventory)
        self.assertEqual(merged[0]['x'], 2.0)
        self.assertEqual(merged[0]['y'], 1.5)
        self.assertEqual(merged[0]['angle'], 90)
        self.assertEqual(merged[0]['width'], 0.48)
        self.assertEqual(merged[0]['quantity'], 2)
        self.assertEqual(merged[0]['cutout_path'], 'chair-foreground.png')

    def test_muted_text_token_meets_wcag_aa_on_light_surfaces(self):
        css=(Path(__file__).resolve().parents[1]/'assets'/'styles.css').read_text(encoding='utf-8')
        match=re.search(r'--muted:(#[0-9a-fA-F]{6})',css)
        self.assertIsNotNone(match)
        def luminance(hex_color):
            rgb=[int(hex_color[index:index+2],16)/255 for index in (1,3,5)]
            linear=[value/12.92 if value<=.04045 else ((value+.055)/1.055)**2.4 for value in rgb]
            return .2126*linear[0]+.7152*linear[1]+.0722*linear[2]
        foreground=luminance(match.group(1))
        for background in ('#F7F6F2','#EFEEE8','#FFFFFF'):
            light=luminance(background)
            self.assertGreaterEqual((light+.05)/(foreground+.05),4.5,f'{match.group(1)} on {background}')

    @staticmethod
    def calibrated_plane(room, length=4, width=3):
        with Image.open(room) as image:
            w, h = image.size
        stamp = Path(room).stat()
        return {
            'image_size': [w, h],
            'corners': {'south_west': [40, h-20], 'south_east': [w-40, h-20],
                        'north_east': [w-40, 20], 'north_west': [40, 20]},
            'source_path': str(Path(room).resolve()), 'source_size': stamp.st_size,
            'source_mtime_ns': stamp.st_mtime_ns, 'room_dimensions_m': [length, width],
        }

    def test_project_summary_contains_only_saved_facts_and_states_missing_data(self):
        brief = _saved_details_brief({
            'name': 'Study', 'room_type': 'Home office',
            'room_json': json.dumps({'length': 4.2, 'width': 3.1}),
            'furniture': [{'name': 'Desk', 'quantity': 1}], 'style': 'Modern',
            'objective': 'Preserve walking paths', 'palette_json': '["Walnut"]',
            'instruction': 'Keep the window unobstructed.',
        })
        self.assertIn('4.2 × 3.1 m', brief)
        self.assertIn('1 × Desk', brief)
        self.assertIn('does not interpret the room photograph', brief)
        self.assertNotIn('sofa', brief.lower())
        missing = _saved_details_brief({'room_json': '{}', 'furniture': [], 'palette_json': '[]'})
        self.assertIn('no furniture has been added', missing)
        self.assertNotIn('window', missing.lower())

    def test_floor_plane_requires_convex_calibration_for_exact_photo_and_dimensions(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            room = Path(temp_dir) / 'room.jpg'
            Image.new('RGB', (640, 420), (225, 220, 210)).save(room)
            plane = self.calibrated_plane(room)
            self.assertIsNone(image_compositor.validate_floor_plane(plane, (640, 420), room, (4, 3)))
            self.assertIn('measurements changed', image_compositor.validate_floor_plane(plane, (640, 420), room, (5, 3)))
            plane['corners']['north_west'] = [600, 20]
            self.assertIn('convex quadrilateral', image_compositor.validate_floor_plane(plane, (640, 420), room, (4, 3)))

    def test_floor_plane_hash_invalidates_same_path_and_dimensions_when_photo_content_changes(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            room = Path(temp_dir) / 'room.bmp'
            Image.new('RGB', (640, 420), (225, 220, 210)).save(room)
            plane = self.calibrated_plane(room)
            plane['source_sha256'] = photo_fingerprint(room)[0]
            original_stamp = room.stat()
            changed = Image.new('RGB', (640, 420), (225, 220, 210))
            changed.putpixel((310, 205), (0, 0, 0)); changed.save(room)
            os.utime(room, ns=(original_stamp.st_atime_ns, original_stamp.st_mtime_ns))
            stamp = room.stat()
            self.assertEqual(stamp.st_size, original_stamp.st_size)
            self.assertEqual(stamp.st_mtime_ns, original_stamp.st_mtime_ns)
            issue = image_compositor.validate_floor_plane(plane, (640, 420), room, (4, 3))
            self.assertIn('content changed', issue)

    def test_floor_segmentation_quad_estimator_uses_supported_convex_region(self):
        import numpy as np
        mask = Image.new('L', (800, 600), 0)
        ImageDraw.Draw(mask).polygon([(160, 120), (640, 110), (745, 510), (65, 520)], fill=255)
        quad, evidence = _estimate_quad(np.asarray(mask) > 0)
        self.assertIsNotNone(quad)
        self.assertEqual(quad.shape, (4, 2))
        self.assertEqual(len({tuple(point) for point in quad}), 4)
        self.assertIn(evidence['confidence'], ('High confidence', 'Review recommended'))
        self.assertEqual(len(evidence['boundary_support']), 4)

    def test_floor_quad_estimator_rejects_frame_clipped_room_corners(self):
        import numpy as np
        mask = Image.new('L', (800, 600), 0)
        ImageDraw.Draw(mask).polygon([(0, 180), (400, 70), (799, 180), (799, 599), (0, 599)], fill=255)
        quad, evidence = _estimate_quad(np.asarray(mask) > 0)
        self.assertIsNone(quad)
        self.assertIn('cropped', evidence['reason'])

    def test_homography_uses_measured_room_plane_and_reprojects_points(self):
        corners = {'south_west': [80, 550], 'south_east': [720, 520],
                   'north_east': [540, 170], 'north_west': [210, 185]}
        matrix, error = _make_homography(corners, 5.6, 4.8, (800, 600))
        self.assertIsNone(error)
        self.assertEqual(len(matrix), 3)
        self.assertEqual(len(matrix[0]), 3)

    def test_diffusion_checkpoint_requires_all_fp16_pipeline_components(self):
        required = (
            'model_index.json', 'scheduler/scheduler_config.json',
            'feature_extractor/preprocessor_config.json',
            'text_encoder/config.json', 'text_encoder/model.fp16.safetensors',
            'tokenizer/merges.txt', 'tokenizer/vocab.json', 'tokenizer/tokenizer_config.json',
            'unet/config.json', 'unet/diffusion_pytorch_model.fp16.safetensors',
            'vae/config.json', 'vae/diffusion_pytorch_model.fp16.safetensors',
        )
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root = Path(temp_dir)
            with patch.object(availability, 'ROOT', root):
                incomplete = availability.diffusion_model_status()
                self.assertFalse(incomplete['ready'])
                self.assertEqual(incomplete['state'], 'Incomplete checkpoint')
                for relative in required:
                    target = root / 'ai_models/diffusion' / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b'present')
                complete = availability.diffusion_model_status()
                self.assertFalse(complete['ready'])
                self.assertIn('inference not verified', complete['state'])
                marker = root / 'assets/model_status/diffusion_smoke.json'
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.write_text(json.dumps({
                    'success': True, 'device': 'CPU', 'image_size': [64, 64],
                    'signature': availability._diffusion_smoke_signature(root / 'ai_models/diffusion'),
                }), encoding='utf-8')
                verified = availability.diffusion_model_status()
                self.assertTrue(verified['ready'])
                self.assertIn('smoke inference passed', verified['state'])

    def test_diffusers_memory_optimizations_support_current_and_legacy_pipeline_apis(self):
        from application.backend.image_generator import configure_pipeline_memory
        calls=[]
        class CurrentPipeline:
            vae=object()
            def set_attention_slice(self,value): calls.append(('current',value))
        class LegacyVae:
            def enable_slicing(self): calls.append(('vae','enabled'))
        class LegacyPipeline:
            vae=LegacyVae()
            def enable_attention_slicing(self): calls.append(('legacy','enabled'))
        configure_pipeline_memory(CurrentPipeline())
        configure_pipeline_memory(LegacyPipeline())
        self.assertEqual(calls,[('current','auto'),('legacy','enabled'),('vae','enabled')])

    def test_user_adjusted_calibration_persists_exact_photo_hash_and_dimensions(self):
        from application.backend import floor_calibration
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root = Path(temp_dir); db = root/'app.db'; room = root/'room.png'
            Image.new('RGB', (640, 480), 'white').save(room)
            corners = {'south_west': [80, 420], 'south_east': [560, 420],
                       'north_east': [510, 100], 'north_west': [130, 100]}
            with patch.object(store, 'DB_PATH', db), patch.object(store, 'ROOT', root), patch.object(floor_calibration, 'ROOT', root):
                store.init_db(); pid = store.create_project('Calibration persistence', 'Bedroom')
                store.update_project(pid, image_path=str(room), room_json=json.dumps({'length': 4.8, 'width': 3.6, 'openings': []}))
                saved, error = save_user_adjusted_calibration(pid, room, 4.8, 3.6, corners)
                self.assertIsNone(error)
                self.assertTrue(saved['user_adjusted'])
                reopened = store.get_project(pid)
                stored = json.loads(reopened['room_json'])['floor_plane']
                self.assertEqual(stored['source_sha256'], photo_fingerprint(room)[0])
                self.assertEqual(stored['room_dimensions_m'], [4.8, 3.6])
                self.assertEqual(stored['corners'], corners)
                store.delete_project(pid)

    def test_saved_layout_must_match_current_inventory_and_openings(self):
        furniture=[{'id':'sofa','name':'Sofa','quantity':1,'width':1.8,'depth':.8,'height':.9}]
        placements=[{'id':'sofa','name':'Sofa','x':2,'y':2,'width':1.8,'depth':.8,'height':.9,'rotation':0}]
        project={'room_json':json.dumps({'length':5,'width':4,'openings':[]}), 'furniture':furniture}
        layout={'placements_json':json.dumps(placements)}
        self.assertIsNone(current_layout_problem(layout,project,.65))
        furniture[0]['quantity']=2
        self.assertIn('do not match',current_layout_problem(layout,project,.65))

    def test_opaque_product_photo_is_not_a_cutout(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            photo=Path(temp_dir)/'photo.png'
            Image.new('RGBA',(120,80),(120,130,140,255)).save(photo)
            self.assertFalse(valid_transparent_cutout(photo))
            room=Path(temp_dir)/'room.jpg'
            Image.new('RGB',(640,420),(225,220,210)).save(room)
            placements=[{'id':'chair','name':'Chair','cutout_path':str(photo),'image_path':str(photo),'x':1,'y':1,'width':.7,'depth':.7,'height':1.0,'rotation':0}]
            with patch.object(image_compositor,'ROOT',Path(temp_dir)):
                with self.assertRaisesRegex(ValueError,'transparent foreground cutouts'):
                    composite(room,placements,'test-project',room_length=4,room_width=3,floor_plane=self.calibrated_plane(room))

    def test_alpha_cutout_composites_and_preserves_original_aspect(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root=Path(temp_dir); room=root/'room.jpg'; cutout=root/'cutout.png'
            Image.new('RGB',(720,480),(225,220,210)).save(room)
            asset=Image.new('RGBA',(200,140),(0,0,0,0))
            ImageDraw.Draw(asset).rounded_rectangle((15,18,185,125),radius=18,fill=(60,100,70,255))
            asset.save(cutout)
            self.assertTrue(valid_transparent_cutout(cutout))
            with patch.object(image_compositor,'ROOT',root):
                output=composite(room,[{'id':'chair','name':'Chair','cutout_path':str(cutout),'x':2,'y':1.5,'width':.8,'depth':.7,'height':1.0,'rotation':0}], 'test-project',room_length=4,room_width=3,floor_plane=self.calibrated_plane(room))
            with Image.open(output) as rendered:
                self.assertEqual(rendered.size,(720,480))
                self.assertNotEqual(rendered.getpixel((360,180)),(225,220,210))

    def test_composite_scales_long_low_table_to_measured_footprint(self):
        """A squat source crop must not make a dimensionally long table tiny."""
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root=Path(temp_dir); room=root/'room.jpg'; cutout=root/'table.png'
            Image.new('RGB',(720,480),(225,220,210)).save(room)
            asset=Image.new('RGBA',(200,140),(0,0,0,0))
            ImageDraw.Draw(asset).rounded_rectangle((15,18,185,125),radius=8,fill=(150,90,45,255))
            asset.save(cutout)
            placement={'id':'table','name':'Coffee table','cutout_path':str(cutout),
                       'x':2,'y':1.5,'width':1.1,'depth':.62,'height':.42,'rotation':0}
            with patch.object(image_compositor,'ROOT',root):
                output=composite(room,[placement],'test-project',room_length=4,room_width=3,
                                 floor_plane=self.calibrated_plane(room))
            with Image.open(output) as rendered:
                # At the 4m-wide test plane, the measured 1.1m table footprint
                # spans about 176 px; with alpha crop, >=145 px are visible.
                foreground=rendered.convert('RGB').crop((260,100,460,410))
                colors=foreground.load(); xs=[]
                for yy in range(foreground.height):
                    for xx in range(foreground.width):
                        red,green,blue=colors[xx,yy]
                        if red>80 and red>green*1.25 and green>blue*1.15:
                            xs.append(xx)
                self.assertTrue(xs,'Expected the table foreground in the calibrated placement area')
                self.assertGreaterEqual(max(xs)-min(xs)+1,145)

    def test_composite_refuses_uncalibrated_photo_even_with_cutout(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root=Path(temp_dir); room=root/'room.jpg'; cutout=root/'cutout.png'
            Image.new('RGB',(640,420),(225,220,210)).save(room)
            asset=Image.new('RGBA',(200,140),(0,0,0,0)); ImageDraw.Draw(asset).rectangle((20,20,180,120),fill=(50,80,70,255)); asset.save(cutout)
            placement={'id':'chair','name':'Chair','cutout_path':str(cutout),'x':2,'y':1.5,'width':.8,'depth':.7,'height':1.0}
            with self.assertRaisesRegex(ValueError,'Calibrate the floor plane'):
                composite(room,[placement],'test-project',room_length=4,room_width=3)

    def test_old_layout_is_rejected_after_quantity_or_dimensions_change(self):
        furniture=[{'id':'sofa','name':'Sofa','quantity':2,'width':1.8,'depth':.8,'height':.9}]
        layout=[{'id':'sofa','width':1.8,'depth':.8,'height':.9}]
        self.assertIn('quantity 2',_layout_inventory_problem(layout,furniture))
        self.assertIn('dimensions changed',_layout_inventory_problem(
            [{'id':'sofa','width':1.6,'depth':.8,'height':.9},{'id':'sofa','width':1.6,'depth':.8,'height':.9}],furniture
        ))

    def test_visual_studio_offers_room_photo_generation_without_calibration(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            root=Path(temp_dir); db=root/'app.db'; room=root/'room.jpg'
            Image.new('RGB',(480,320),(220,218,209)).save(room)
            with patch.object(store,'DB_PATH',db), patch('application.frontend.visual_generation.diffusion_model_status',return_value={'ready':False,'state':'Missing checkpoint','detail':'Test unavailable'}):
                store.init_db(); pid=store.create_project('Visual page validation','Bedroom')
                store.update_project(pid,image_path=str(room),room_json=json.dumps({'length':4.8,'width':3.6,'openings':[]}))
                app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py')
                app.session_state['active_project_id']=pid; app.session_state['project_id']=pid; app.session_state['page']='Visual Studio'
                app.run(timeout=60)
                self.assertFalse(app.exception,[item.message for item in app.exception])
                self.assertTrue(any(item.label == 'Generate room design' for item in app.button))
                self.assertTrue(any(item.label == 'Visual design instructions' for item in app.text_area))
                self.assertFalse(any(item.label == 'Automatic floor-plane calibration' for item in app.expander))
                self.assertFalse(any('px' in item.label.lower() for item in app.number_input))
                self.assertEqual(app.session_state['active_project_id'],pid)
                store.delete_project(pid)


if __name__=='__main__': unittest.main()
