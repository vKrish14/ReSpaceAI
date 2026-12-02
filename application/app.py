from __future__ import annotations
import logging
import sys
from pathlib import Path
import streamlit as st
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from application.config import ROOT
from application.database import store
from application.demo_data import ensure_demo_data
from application.frontend.dashboard import page_dashboard,page_projects
from application.frontend.rooms import page_room,page_analysis
from application.frontend.furniture import page_furniture
from application.frontend.design import page_preferences
from application.frontend.layouts import page_layouts
from application.frontend.visual import page_compare
from application.frontend.visual_generation import page_visual
from application.frontend.history import page_history,page_saved
from application.frontend.settings import page_settings
from application.frontend.methodology import page_about,page_methodology
from application.frontend.common import navigate_to

store.init_db()
DEMO_PROJECT_ID=ensure_demo_data()
logging.basicConfig(filename=ROOT/'logs/respace.log',level=logging.INFO)
st.set_page_config(page_title="ReSpaceAI · Interior Studio",page_icon="R",layout="wide",initial_sidebar_state="expanded")
if DEMO_PROJECT_ID and not st.session_state.get('active_project_id') and not st.session_state.get('project_id'):
    st.session_state.active_project_id=DEMO_PROJECT_ID
    st.session_state.project_id=DEMO_PROJECT_ID
    st.session_state.clearance=.45
CSS=(Path(__file__).resolve().parent/'assets'/'styles.css').read_text(encoding='utf-8')
st.markdown(f'<style>{CSS}</style>',unsafe_allow_html=True)

PAGES=['Overview','Projects','Room Setup','Room Analysis','Furniture Library','Design Intent','Layout Studio','Visual Studio','Compare Designs','History','Saved Designs','Settings']
PAGES += ['Methodology','About']
requested_page=st.query_params.get('page')
if requested_page in PAGES:
    st.session_state.page=requested_page
ALIASES={'Studio':'Overview','Room setup':'Room Setup','Room analysis':'Room Analysis','Furniture':'Furniture Library','Design intent':'Design Intent','Layout studio':'Layout Studio','Visual study':'Visual Studio','Compare':'Compare Designs','Room Transformation':'Visual Studio'}
STUDIO_PAGES=['Overview','Room Setup','Room Analysis','Furniture Library','Design Intent','Layout Studio','Visual Studio','Compare Designs','History','Saved Designs','Settings']
def _sync_studio_page():
    st.session_state.page=st.session_state.studio_navigation
    st.query_params['page']=st.session_state.studio_navigation
def _choose_project():
    selected=st.session_state.get('active_project_selector')
    if selected:
        st.session_state.active_project_id=selected
        st.session_state.project_id=selected
with st.sidebar:
    st.markdown('<div class="brand"><div class="brand-mark">R</div><div><div class="brand-name">ReSpaceAI</div><div class="brand-caption">INTERIOR DESIGN STUDIO</div></div></div>',unsafe_allow_html=True)
    nav_page=requested_page or st.session_state.get('page','Overview')
    current=ALIASES.get(nav_page,nav_page if nav_page in PAGES else 'Overview')
    groups=[('WORKSPACE',[('Studio','Overview'),('Projects','Projects')]),('DISCOVER',[('Methodology','Methodology'),('About','About')])]
    for group,items in groups:
        st.markdown(f'<div class="nav-section">{group}</div>',unsafe_allow_html=True)
        for label,page_id in items:
            active=page_id==current or (label=='Studio' and current in STUDIO_PAGES)
            if st.button(label, key=f'sidebar_nav_{page_id}', type='primary' if active else 'secondary', use_container_width=True):
                target='Overview' if label=='Studio' else page_id
                navigate_to(target)
    if current in STUDIO_PAGES:
        st.session_state.studio_navigation=current
        studio_labels={'Overview':'Studio overview','Room Setup':'Room setup','Room Analysis':'Room analysis','Furniture Library':'Furniture & Inventory','Design Intent':'Design Preferences','Layout Studio':'Layout studio','Visual Studio':'Visual studio','Compare Designs':'Compare designs','Saved Designs':'Saved designs'}
        st.selectbox('STUDIO WORKSPACE',STUDIO_PAGES,key='studio_navigation',on_change=_sync_studio_page,format_func=lambda p:studio_labels.get(p,p))
    st.markdown('<div style="height:12px"></div>',unsafe_allow_html=True)
    projects=store.projects(); options=[p['id'] for p in projects]
    current_id=st.session_state.get('active_project_id') or st.session_state.get('project_id')
    if current_id not in options:
        current_id=options[0] if options else None
    if current_id:
        st.session_state.active_project_id=current_id
        st.session_state.project_id=current_id
        if st.session_state.get('active_project_selector') != current_id:
            st.session_state.active_project_selector=current_id
        st.selectbox('ACTIVE ROOM',options,key='active_project_selector',on_change=_choose_project,format_func=lambda k:next((('DEMO · '+p['name']) if p.get('is_demo') else p['name'] for p in projects if p['id']==k),k[:8]))
        st.markdown(f'<div class="active-room">◦ &nbsp; {next((p["room_type"] for p in projects if p["id"]==current_id),"Room project")}</div>',unsafe_allow_html=True)
    else:
        st.caption('No room projects yet. Create one from Projects.')
    st.markdown('<div class="smallnote" style="padding:8px 10px">PRIVATE · SAVED ON THIS DEVICE</div>',unsafe_allow_html=True)

dispatch={'Overview':page_dashboard,'Projects':page_projects,'Room Setup':page_room,'Room Analysis':page_analysis,'Furniture Library':page_furniture,'Design Intent':page_preferences,'Layout Studio':page_layouts,'Visual Studio':page_visual,'Compare Designs':page_compare,'History':page_history,'Saved Designs':page_saved,'Settings':page_settings,'Methodology':page_methodology,'About':page_about}
if st.session_state.get('pending_notice'):
    st.success(st.session_state.pop('pending_notice'))
page_value=st.query_params.get('page') or st.session_state.get('page',current)
active_page=ALIASES.get(page_value,page_value if page_value in PAGES else current)
st.session_state.page=active_page
dispatch[active_page]()
