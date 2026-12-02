from __future__ import annotations
from application.frontend.common import *

def _open_project(pid,page='Room Setup'):
    st.session_state.active_project_id=pid; st.session_state.project_id=pid; navigate_to(page)

SHOWCASE=Path(__file__).resolve().parents[1]/'assets'/'homepage_showcase'

def _project_photo(project,width='stretch'):
    path=project.get('image_path')
    if path and Path(path).is_file(): st.image(path,width=width)
    else: st.markdown('<div class="photo-placeholder"><span>ROOM PHOTOGRAPHS</span><i>No room view added yet</i></div>',unsafe_allow_html=True)

def page_dashboard():
    data=store.projects()
    st.markdown("<div class='eyebrow'>LOCAL DESIGN WORKSPACE</div><h1 class='welcome-title'>See the potential in your space.</h1><p class='welcome-sub'>Transform the room you have into a space you'll love. Plan layouts, organize your furniture and explore new possibilities.</p>",unsafe_allow_html=True)
    cta,how=st.columns([1.15,1],vertical_alignment='center')
    with cta:
        demo=next((project for project in data if project.get('is_demo')),None)
        if demo:
            if st.button('Open ready-to-use demo project',type='primary',icon=':material/play_arrow:',key='open_demo_project'):
                _open_project(demo['id'])
            if st.button('＋  Create a different room project',key='create_project_cta'): navigate_to('Projects')
        elif st.button('＋  Create a room project',type='primary',key='create_project_cta'):
            navigate_to('Projects')
    with how: st.markdown("<a class='showcase-link' href='#explore-whats-possible'>Explore how it works <span>↓</span></a>",unsafe_allow_html=True)

    st.markdown("<div class='transformation-note'><span class='eyebrow'>A ROOM, REIMAGINED</span><span class='example-tag'>ILLUSTRATIVE EXAMPLE</span></div>",unsafe_allow_html=True)
    before,after=st.columns(2,gap='small')
    with before:
        st.markdown("<div class='photo-label'><span>BEFORE</span><span>THE ROOM TODAY</span></div>",unsafe_allow_html=True)
        st.image(str(SHOWCASE/'living-room-before.jpg'),width='stretch')
    with after:
        st.markdown("<div class='photo-label'><span>AFTER</span><span>A NEW PERSPECTIVE</span></div>",unsafe_allow_html=True)
        st.image(str(SHOWCASE/'living-room-after.jpg'),width='stretch')
    st.markdown("<div class='transformation-caption'><strong>A brighter, more functional living space.</strong><span>Thoughtful furniture placement, natural textures and room to breathe.</span></div>",unsafe_allow_html=True)

    full_projects={project['id']:store.get_project(project['id']) for project in data}
    total_p=len(data); total_f=sum(p['furniture_count'] for p in data); total_l=sum(p['layout_count'] for p in data)
    total_g=sum(sum(is_current_visual_study(generation,full_projects[p['id']]) for generation in full_projects[p['id']]['generations']) for p in data)
    metrics=st.columns(4)
    for col,value,label in zip(metrics,(total_p,total_f,total_l,total_g),('ROOM PROJECTS','FURNITURE PIECES','SAVED LAYOUTS','VISUAL STUDIES')):
        with col: st.markdown(f'<div class="metric"><strong>{value:02d}</strong><span>{label}</span></div>',unsafe_allow_html=True)

    st.markdown("<div id='explore-whats-possible'></div>",unsafe_allow_html=True)
    section_title("Explore what's possible",'ILLUSTRATIVE DESIGN EXAMPLES')
    examples=[
        ('bedroom','BEDROOM','WARM CONTEMPORARY','A calmer bedroom, layered for comfort.'),
        ('small-apartment','SMALL APARTMENT','SPACE OPTIMIZATION','A clearer path through a compact home.'),
        ('home-office','HOME OFFICE','MINIMALIST','A focused workspace with room to think.'),
    ]
    gallery=st.columns(3,gap='medium')
    for col,(slug,room,style,copy) in zip(gallery,examples):
        with col:
            st.markdown(f"<div class='gallery-meta'><span>{room}</span><span>{style}</span></div>",unsafe_allow_html=True)
            pair=st.columns(2,gap='small')
            with pair[0]:
                st.image(str(SHOWCASE/f'{slug}-before.jpg'),width='stretch')
                st.markdown("<div class='mini-label'>BEFORE</div>",unsafe_allow_html=True)
            with pair[1]:
                st.image(str(SHOWCASE/f'{slug}-after.jpg'),width='stretch')
                st.markdown("<div class='mini-label'>AFTER</div>",unsafe_allow_html=True)
            st.markdown(f"<div class='gallery-copy'>{copy}</div>",unsafe_allow_html=True)

    if data:
        section_title('Pick up where you left off','LATEST PROJECT')
        featured=data[0]
        left,right=st.columns([1.5,1],gap='large',vertical_alignment='center')
        with left: _project_photo(featured)
        with right:
            st.markdown(f"<div class='eyebrow'>{featured.get('room_type','ROOM PROJECT').upper()}</div><h2 class='feature-title'>{featured['name']}</h2><p class='feature-copy'>{featured['furniture_count']} furniture pieces · {featured['layout_count']} layouts · Updated {featured['updated_at'][:10]}</p>",unsafe_allow_html=True)
            if st.button('Continue designing',type='primary',icon=':material/arrow_forward:',key='continue_featured'): _open_project(featured['id'])
            st.caption('Your room measurements and saved alternatives are ready when you are.')
        section_title('Recent projects',f'{len(data)} IN YOUR WORKSPACE')
        grid=st.columns(min(3,len(data)),gap='medium')
        for i,project in enumerate(data[:3]):
            with grid[i]:
                _project_photo(project)
                st.markdown(f"<div class='project-name'>{project['name']}</div><div class='smallnote'>{project.get('room_type','Room')} · {project['furniture_count']} pieces · {project['updated_at'][:10]}</div>",unsafe_allow_html=True)
                if st.button('Open project',key='recent_'+project['id'],icon=':material/arrow_forward:'): _open_project(project['id'])

        activity=[]
        for project in data:
            full=full_projects[project['id']]
            for generation in full['generations']:
                if is_current_visual_study(generation,full): activity.append({**generation,'project_name':project['name']})
        activity.sort(key=lambda g:g['created_at'],reverse=True)
        section_title('Recent design activity',f'{len(activity)} VISUAL STUDIES')
        if not activity: st.markdown('<div class="quiet-empty">Your saved visual studies will appear here.</div>',unsafe_allow_html=True)
        else:
            activity_cols=st.columns(min(4,len(activity)))
            for i,g in enumerate(activity[:4]):
                with activity_cols[i]:
                    if Path(g['image_path']).is_file(): st.image(g['image_path'],width='stretch')
                    st.markdown(f"<div class='project-name'>{g['project_name']}</div><div class='smallnote'>{g['method']} · {g['created_at'][:10]}</div>",unsafe_allow_html=True)
                    if g['favourite']: st.caption('Saved favourite')

def page_projects():
    data=store.projects(); header('WORKSPACE','Projects','Each room project keeps its photographs, measured geometry, furniture and design studies together.')
    with st.expander('＋ Create a room project',expanded=not bool(data)):
        with st.form('newproject'):
            a,b=st.columns([2,1]); name=a.text_input('Project name',placeholder='The living room'); kind=b.selectbox('Room type',['Living room','Bedroom','Dining room','Home office','Studio','Other']); submitted=st.form_submit_button('Create room project',type='primary',icon=':material/add:')
        if submitted:
            pid=store.create_project(name.strip() or 'Untitled room',kind); st.session_state.active_project_id=pid; st.session_state.project_id=pid; navigate_to('Room Setup')
    if not data:
        st.markdown('<div class="quiet-empty">Your project gallery is empty. Create a room project above to start.</div>',unsafe_allow_html=True); return
    a,b,c=st.columns([2,1,1]); query=a.text_input('Search projects',placeholder='Search by project name'); kind_filter=b.selectbox('Room type',['All room types']+sorted({p['room_type'] for p in data})); sort=c.selectbox('Sort by',['Recently updated','Name A–Z','Most visual studies'])
    filtered=[p for p in data if query.lower() in p['name'].lower() and (kind_filter=='All room types' or p['room_type']==kind_filter)]
    if sort=='Name A–Z': filtered.sort(key=lambda p:p['name'].lower())
    elif sort=='Most visual studies': filtered.sort(key=lambda p:p['generation_count'],reverse=True)
    if not filtered: st.markdown('<div class="quiet-empty">No projects match those filters.</div>',unsafe_allow_html=True); return
    section_title('Your rooms',f'{len(filtered)} PROJECTS')
    cols=st.columns(2,gap='large')
    for ix,p in enumerate(filtered):
        with cols[ix%2]:
            _project_photo(p)
            badge="<span class='demo-project-badge'>READY-TO-OPEN DEMO</span>" if p.get('is_demo') else ''
            st.markdown(f"<div class='project-name'>{p['name']}</div>{badge}<div class='smallnote'>{p['room_type']} · {p['furniture_count']} furniture pieces · {p['layout_count']} saved layouts · Updated {p['updated_at'][:10]}</div>",unsafe_allow_html=True)
            x,y=st.columns([1,1]);
            if x.button('Open project',key='pr_'+p['id'],type='primary',icon=':material/arrow_forward:'): _open_project(p['id'])
            if y.button('Delete project',key='del_'+p['id'],icon=':material/delete_outline:'): st.session_state['confirm_delete_project']=p['id']
    delete_id=st.session_state.get('confirm_delete_project')
    if delete_id:
        target=next((p for p in data if p['id']==delete_id),None)
        if target:
            st.warning(f"Delete **{target['name']}** and its saved room assets, furniture, layouts and visual studies?")
            x,y=st.columns(2)
            if x.button('Confirm deletion',type='primary',key='confirm_project_delete'): store.delete_project(delete_id); st.session_state.pop('confirm_delete_project',None); st.rerun()
            if y.button('Keep project',key='cancel_project_delete'): st.session_state.pop('confirm_delete_project',None); st.rerun()
