from __future__ import annotations
from application.frontend.common import *

def page_history():
    header('LIBRARY','Design history','Saved visual studies and project reports, in the order they were created.')
    all_generations=[]
    for summary in store.projects():
        project=store.get_project(summary['id'])
        for gen in project['generations']: all_generations.append({**gen,'project_name':project['name'],'project_id':project['id'],'current_quality_gate':is_current_visual_study(gen,project)})
    all_generations.sort(key=lambda g:g['created_at'],reverse=True)
    if not all_generations: st.markdown('<div class="quiet-empty">Saved visual studies will appear here after you create a composite.</div>',unsafe_allow_html=True)
    else:
        projects=['All projects']+sorted({g['project_name'] for g in all_generations}); a,b=st.columns([2,1]); query=a.text_input('Search designs',placeholder='Study, project or prompt'); selected_project=b.selectbox('Project',projects)
        visible=[g for g in all_generations if query.lower() in (g['project_name']+' '+g['method']+' '+g['prompt']).lower() and (selected_project=='All projects' or selected_project==g['project_name'])]
        section_title('Visual timeline',f'{len(visible)} STUDIES')
        cols=st.columns(3,gap='large')
        for i,g in enumerate(visible):
            with cols[i%3]:
                if Path(g['image_path']).is_file(): st.image(g['image_path'],width='stretch')
                st.markdown(f"<div class='project-name'>{g['method']}</div><div class='smallnote'>{g['project_name']} · {g['created_at'][:10]} · Seed {g['seed']}</div>",unsafe_allow_html=True)
                if not g['current_quality_gate']: st.warning('Historical or stale output · it does not pass the current photo, inventory, geometry and floor-plane checks. Not presented as a validated transformation.')
                st.caption(g['prompt'])
                x,y=st.columns(2)
                if x.button('Saved' if g['favourite'] else 'Save',key='histfav_'+g['id'],help='Toggle favourite'): store.toggle_favourite('generations',g['id']); st.rerun()
                if Path(g['image_path']).is_file(): y.download_button('Download',Path(g['image_path']).read_bytes(),file_name=Path(g['image_path']).name,mime='image/jpeg',key='histdl_'+g['id'])
    section_title('Project reports')
    for summary in store.projects():
        p=store.get_project(summary['id'])
        with st.expander(f"{p['name']} · {p['room_type']}"):
            report={'project':{k:p[k] for k in ('id','name','room_type','room_notes','created_at','updated_at','style','objective','instruction','palette_json')},'room':json.loads(p['room_json'] or '{}'),'furniture':p['furniture'],'layouts':[{**{k:l[k] for k in ('id','seed','explanation','created_at','favourite')},'current_score':current_layout_score(l,p,.65),'placements':json.loads(l['placements_json']),'passes_current_geometry_and_inventory':is_current_valid_layout(l,p,.65)} for l in p['layouts']],'visual_studies':[{**{k:g[k] for k in ('id','layout_id','seed','method','prompt','image_path','created_at','favourite')},'current_quality_gate':is_current_visual_study(g,p)} for g in p['generations']]}
            st.download_button('Export project report · JSON',json.dumps(report,indent=2),file_name=f"respace-{p['id'][:8]}-report.json",mime='application/json',key='report_'+p['id'])

def page_saved():
    header('LIBRARY','Saved designs','Your favourite visual studies and validated floor plans across all rooms.')
    favourite_images=[]; favourite_layouts=[]
    for summary in store.projects():
        p=store.get_project(summary['id'])
        favourite_images += [{**g,'project_name':p['name']} for g in p['generations'] if g['favourite'] and is_current_visual_study(g,p)]
        favourite_layouts += [{**l,'current_score':current_layout_score(l,p,.65),'project_name':p['name'],'room':json.loads(p['room_json'] or '{}')} for l in p['layouts'] if l['favourite'] and is_current_valid_layout(l,p,.65)]
    st.markdown(f"<div class='smallnote'>{len(favourite_images)} VISUAL STUDIES · {len(favourite_layouts)} FLOOR PLANS</div>",unsafe_allow_html=True)
    if not favourite_images and not favourite_layouts: st.markdown('<div class="quiet-empty">Save a favourite from Visual Studio or Layout Studio to collect it here.</div>',unsafe_allow_html=True); return
    if favourite_images:
        section_title('Favourite visual studies')
        cols=st.columns(3,gap='large')
        for i,g in enumerate(favourite_images):
            with cols[i%3]:
                st.image(g['image_path'],width='stretch'); st.markdown(f"<div class='project-name'>{g['project_name']}</div><div class='smallnote'>{g['method']} · {g['created_at'][:10]}</div>",unsafe_allow_html=True)
                a,b=st.columns(2)
                if a.button('Remove favourite',key='unsave_gen_'+g['id']): store.toggle_favourite('generations',g['id']); st.rerun()
                b.download_button('Download',Path(g['image_path']).read_bytes(),file_name=Path(g['image_path']).name,mime='image/jpeg',key='saved_img_'+g['id'])
    if favourite_layouts:
        section_title('Favourite floor plans')
        for l in favourite_layouts:
            room=l['room']
            with st.expander(f"{l['project_name']} · current heuristic {l['current_score']:.0f}/100 · Seed {l['seed']}"):
                placements=json.loads(l['placements_json']); st.components.v1.html(svg_floorplan(placements,room.get('length',5),room.get('width',4),room.get('openings',[])),height=450,scrolling=False)
                st.caption(l['explanation']); a,b=st.columns(2)
                a.download_button('Export floor plan · SVG',svg_floorplan(placements,room.get('length',5),room.get('width',4),room.get('openings',[])),file_name=f"respace-{l['id'][:8]}.svg",mime='image/svg+xml',key='saved_layout_'+l['id'])
                if b.button('Remove favourite',key='unsave_layout_'+l['id']): store.toggle_favourite('layouts',l['id']); st.rerun()
