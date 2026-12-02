import tempfile,unittest,json,uuid
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from application.database import store
from application.schemas.models import Furniture
from application.backend.layout_engine import generate,validate,score
from application.backend.image_compositor import composite
from application.frontend.common import project_visual_signature, is_current_visual_study

class EndToEndWorkflowTests(unittest.TestCase):
    def test_room_setup_does_not_require_legacy_opening_details(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as td:
            root=Path(td); db=root/'room-setup.sqlite3'; photo=root/'room.jpg'
            Image.new('RGB',(480,320),(220,215,205)).save(photo)
            openings=[{'kind':'window','wall':'invalid-legacy-wall','offset':99,'width':8}]
            with patch.object(store,'DB_PATH',db):
                store.init_db(); pid=store.create_project('Legacy room','Living room')
                store.update_project(pid,image_path=str(photo),room_json=json.dumps({'length':4,'width':3,'image_paths':[str(photo)],'openings':openings}))
                app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py')
                app.session_state['active_project_id']=pid; app.session_state['project_id']=pid; app.session_state['page']='Room Setup'
                app.run(timeout=60)
                self.assertFalse(app.exception,[item.message for item in app.exception])
                self.assertFalse(any('opening' in item.label.lower() for item in app.button))
                next(item for item in app.button if item.label=='Save room details').click().run()
                self.assertFalse(app.exception,[item.message for item in app.exception])
                saved=store.get_project(pid)
                self.assertEqual(json.loads(saved['room_json'])['openings'],openings)
                self.assertEqual(json.loads(saved['room_json'])['length'],4.0)
                store.delete_project(pid)

    def test_visual_studio_can_start_without_layout_or_floor_calibration(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as td:
            root=Path(td); db=root/'visual-room.sqlite3'; photo=root/'room.jpg'
            Image.new('RGB',(480,320),(220,215,205)).save(photo)
            with patch.object(store,'DB_PATH',db), patch('application.frontend.visual_generation.diffusion_model_status',return_value={'ready':False,'state':'Missing checkpoint','detail':'Test unavailable'}):
                store.init_db(); pid=store.create_project('Visual room','Living room')
                store.update_project(pid,image_path=str(photo),room_json=json.dumps({'length':4,'width':3}))
                app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py')
                app.session_state['active_project_id']=pid; app.session_state['project_id']=pid; app.session_state['page']='Visual Studio'
                app.run(timeout=60)
                self.assertFalse(app.exception,[item.message for item in app.exception])
                self.assertTrue(any(item.label=='Generate room design' for item in app.button))
                self.assertTrue(any(item.label=='Visual design instructions' for item in app.text_area))
                self.assertTrue(any(item.label=='Transformation objective' for item in app.selectbox))
                self.assertFalse(any(item.label=='Automatic floor-plane calibration' for item in app.expander))
                self.assertFalse(any('Generate and select a layout' in str(item.value) for item in app.info))
                store.delete_project(pid)

    def test_style_profiles_produce_distinct_generation_instructions(self):
        from application.backend.design_profiles import build_room_design_prompt
        scandi=build_room_design_prompt(room_type='Living room',style='Scandinavian',palette=['Natural oak'],instruction='Keep the window')
        industrial=build_room_design_prompt(room_type='Living room',style='Industrial',palette=['Charcoal'])
        self.assertIn('light oak',scandi)
        self.assertIn('dark-steel',industrial)
        self.assertIn('Keep the window',scandi)
        self.assertIn('Keep viewpoint',scandi)

    def test_transformation_objectives_change_the_generation_prompt(self):
        from application.backend.design_profiles import build_room_design_prompt
        prompts = {
            objective: build_room_design_prompt(room_type='Living room', style='Scandinavian',
                palette=['Warm white', 'Natural oak'], instruction='Transformation goal: ' + objective + '\nKeep the windows.',
                objective=objective)
            for objective in ('Declutter', 'Reorganize', 'Furniture Upgrade', 'Complete Room Transformation')
        }
        self.assertEqual(len(set(prompts.values())), 4)
        self.assertIn('Remove loose clutter', prompts['Declutter'])
        self.assertIn('Reorganize seating', prompts['Reorganize'])
        self.assertIn('Upgrade furniture', prompts['Furniture Upgrade'])
        self.assertIn('Redesign furniture', prompts['Complete Room Transformation'])

    def test_primary_room_photo_can_be_changed_without_losing_saved_views(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as td:
            root=Path(td); db=root/'photos.sqlite3'
            first=root/'front.jpg'; second=root/'window.jpg'
            Image.new('RGB',(320,220),(220,215,205)).save(first)
            Image.new('RGB',(320,220),(205,215,220)).save(second)
            with patch.object(store,'DB_PATH',db):
                store.init_db(); pid=store.create_project('Multiple room views','Living room')
                store.update_project(pid,room_json=json.dumps({'length':5,'width':4,'image_paths':[str(first),str(second)]}),image_path=str(first))
                app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app.py')
                app.session_state['active_project_id']=pid; app.session_state['project_id']=pid; app.session_state['page']='Room Setup'
                app.run(timeout=60)
                self.assertFalse(app.exception,[item.message for item in app.exception])
                picker=next(item for item in app.selectbox if item.label=='Photo used for analysis and Visual Studio')
                picker.set_value(str(second)).run()
                self.assertFalse(app.exception,[item.message for item in app.exception])
                next(item for item in app.button if item.label=='Use selected photo as primary').click().run()
                reopened=store.get_project(pid)
                self.assertEqual(reopened['image_path'],str(second))
                self.assertEqual(json.loads(reopened['room_json'])['image_paths'],[str(first),str(second)])
                store.delete_project(pid)

    def test_project_to_saved_visual_and_reopen(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as td:
            db=Path(td)/'workflow.sqlite3'
            with patch.object(store,'DB_PATH',db):
                store.init_db(); pid=store.create_project('Workflow room','Living room')
                room_dir=Path('assets/rooms')/pid; room_dir.mkdir(parents=True,exist_ok=True); room=room_dir/'room.jpg'; Image.new('RGB',(640,420),(226,221,211)).save(room)
                cutout_dir=Path('assets/furniture')/pid; cutout_dir.mkdir(parents=True,exist_ok=True); cutout=cutout_dir/'sofa.png'; sofa_mask=Image.new('RGBA',(180,110),(0,0,0,0)); ImageDraw.Draw(sofa_mask).rounded_rectangle((12,20,168,102),radius=18,fill=(92,111,94,255)); sofa_mask.save(cutout)
                stamp=room.stat()
                plane={'image_size':[640,420],'corners':{'south_west':[40,400],'south_east':[600,400],'north_east':[600,20],'north_west':[40,20]},'source_path':str(room.resolve()),'source_size':stamp.st_size,'source_mtime_ns':stamp.st_mtime_ns,'room_dimensions_m':[5.0,4.0]}
                room_data={'length':5.0,'width':4.0,'ceiling_height':2.7,'openings':[{'kind':'door','wall':'south','offset':3.8,'width':.8}],'image_paths':[str(room.resolve())],'floor_plane':plane}
                store.update_project(pid,room_json=json.dumps(room_data),image_path=str(room.resolve()),room_notes='Keep the radiator clear')
                sofa=Furniture(id=str(uuid.uuid4()),name='Sofa',category='Sofa',width=1.7,depth=.8,height=.8,image_path=str(cutout.resolve()),cutout_path=str(cutout.resolve()))
                store.save_furniture(pid,sofa); store.save_library_item(sofa.model_dump())
                self.assertEqual(len(store.library_items()),1)
                next_project=store.create_project('Reuse destination','Bedroom'); imported=store.import_library_item(next_project,sofa.id)
                imported_photo=store.get_project(next_project)['furniture'][0]['image_path']; self.assertTrue(Path(imported_photo).exists())
                items=store.get_project(pid)['furniture']; options=generate(items,5,4,[{'kind':'door','wall':'south','offset':3.8,'width':.8}],.45,73,3,objective='Maximize open space')
                self.assertGreaterEqual(len(options),1)
                selected=options[0]; self.assertEqual(validate(selected,5,4,[{'kind':'door','wall':'south','offset':3.8,'width':.8}],.45),[])
                self.assertEqual(selected[0]['cutout_path'],str(cutout.resolve()))
                changed=[{**selected[0],'x':4.9}]; self.assertTrue(validate(changed,5,4,clearance=.45))
                lid=store.save_layout(pid,73,score(selected,5,4,'Maximize open space'),'feasible',selected)
                delta=.05 if selected[0]['x']<2.5 else -.05
                edited=[{**selected[0],'x':selected[0]['x']+delta}]
                self.assertEqual(validate(edited,5,4,[{'kind':'door','wall':'south','offset':3.8,'width':.8}],.45),[])
                edited_lid=store.save_layout(pid,74,score(edited,5,4,'Maximize open space'),'edited and revalidated',edited)
                store.toggle_favourite('layouts',lid)
                output=composite(room,selected,pid,991,exposure=1.1,room_length=5,room_width=4,floor_plane=plane); self.assertTrue(Path(output).exists())
                project_data=store.get_project(pid)
                signature=project_visual_signature(project_data,selected)
                gid=store.save_generation(pid,lid,991,'Reference composite',f'floor-plane-calibrated:v1 · input-signature:{signature} · Warm contemporary planning composite',output)
                store.toggle_favourite('generations',gid)
                reopened=store.get_project(pid)
                self.assertTrue(is_current_visual_study(reopened['generations'][0],reopened))
                self.assertEqual(reopened['name'],'Workflow room'); self.assertEqual(reopened['room_type'],'Living room')
                self.assertEqual(reopened['room']['length'],5.0); self.assertEqual(reopened['furniture'][0]['name'],'Sofa')
                self.assertEqual({l['id'] for l in reopened['layouts']},{lid,edited_lid}); self.assertEqual(next(l for l in reopened['layouts'] if l['id']==lid)['favourite'],1); self.assertEqual(reopened['generations'][0]['id'],gid); self.assertEqual(reopened['generations'][0]['favourite'],1)
                store.update_project(pid,instruction='Changed after visual review')
                self.assertFalse(is_current_visual_study(store.get_project(pid)['generations'][0],store.get_project(pid)))
                store.delete_project(pid)
                self.assertIsNone(store.get_project(pid)); self.assertFalse(Path(output).exists()); self.assertTrue(Path(imported_photo).exists())
                store.delete_project(next_project); store.delete_library_item(sofa.id); self.assertFalse(Path(imported_photo).exists())

if __name__=='__main__': unittest.main()
