from __future__ import annotations

import json
from html import escape
from pathlib import Path

import streamlit as st

from application.frontend.common import active, header, navigate_to, section_title, workflow_steps
from application.database import store
from application.backend.layout_engine import validate


MODES = {
    'Declutter': 'Plan the measured furniture you want to keep. Object removal from a room photograph is not available until you mark a removal mask.',
    'Reorganize': 'Use the current project inventory to explore a more usable measured arrangement.',
    'Furniture Upgrade': 'Add replacement or complementary pieces in Furniture & Inventory, then plan the updated inventory.',
    'Complete Room Transformation': 'Combine a measured furniture plan, saved design direction, and a quality-gated visual study.',
}


def page_transformation():
    project = active()
    header('ROOM TRANSFORMATION', 'Shape a new direction', 'A guided room redesign using your saved project, real furniture inventory, measured layouts, and the available visual tools.')
    workflow_steps('Room Transformation')

    if not project:
        st.info('Create or open a room project to start a transformation.')
        if st.button('Open Projects', type='primary', icon=':material/folder_open:'):
            navigate_to('Projects')
        return

    room = json.loads(project.get('room_json') or '{}')
    image_path = project.get('image_path')
    photo_ready = bool(image_path and Path(image_path).is_file())
    try:
        length, width = float(room.get('length') or 0), float(room.get('width') or 0)
    except (TypeError, ValueError):
        length = width = 0
    measurements_ready = length > 0 and width > 0
    furniture = project.get('furniture', [])
    inventory_ready = bool(furniture)
    layouts = project.get('layouts', [])
    current_layouts = []
    for layout in layouts:
        try:
            placements = json.loads(layout['placements_json'])
            errors = validate(placements, length, width, room.get('openings', []), float(st.session_state.get('clearance', .65))) if measurements_ready else ['Room measurements are missing.']
            expected = {item['id']: item for item in furniture}
            counts = {}
            for placement in placements:
                counts[placement.get('id')] = counts.get(placement.get('id'), 0) + 1
            if counts != {ident: int(item.get('quantity', 1)) for ident, item in expected.items()}:
                errors.append('This layout does not match the current inventory.')
            if not errors:
                current_layouts.append((layout, placements))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            continue

    from application.models.availability import diffusion_model_status
    diffusion = diffusion_model_status()

    with st.container(key='transformation_summary'):
        context = st.columns([1.25, 1, 1, 1])
        with context[0]:
            st.markdown(f"<div class='visual-context'><span>ACTIVE PROJECT</span><strong>{escape(project['name'])}</strong><small>{escape(project.get('room_type','Room'))}</small></div>", unsafe_allow_html=True)
        with context[1]:
            st.metric('MEASURED ROOM', f'{length:g} × {width:g} m' if measurements_ready else 'Not entered')
        with context[2]:
            st.metric('PROJECT INVENTORY', f'{sum(int(item.get("quantity",1)) for item in furniture)} pieces')
        with context[3]:
            st.metric('VALID LAYOUTS', str(len(current_layouts)))

    section_title('Choose a transformation goal', 'SAVED WITH THIS PROJECT')
    prior_mode = project.get('instruction', '').split('Transformation goal: ', 1)[-1].split('\n', 1)[0]
    mode_options = list(MODES)
    default_mode = prior_mode if prior_mode in MODES else 'Complete Room Transformation'
    with st.form('room_transformation_direction'):
        mode = st.radio('Transformation goal', mode_options, index=mode_options.index(default_mode), horizontal=True)
        st.caption(MODES[mode])
        st.caption(f"Interior style: **{project.get('style') or 'Contemporary'}** · change the primary style in Design Preferences.")
        a, b = st.columns(2)
        with a:
            objective_options = ['Maximize open space', 'Improve furniture accessibility', 'Preserve walking paths', 'Improve visual balance', 'Conversation-oriented arrangement', 'Maximize usable space']
            current_objective = project.get('objective') if project.get('objective') in objective_options else objective_options[2]
            objective = st.selectbox('Layout priority', objective_options, index=objective_options.index(current_objective))
        with b:
            st.markdown('<div class="analysis-model-card"><strong>Photo transformation</strong><p>Visual Studio edits the room photograph with the local generative model. A measured furniture layout is optional and remains a separate planning result.</p></div>', unsafe_allow_html=True)
        instruction = st.text_area('Direction for visual refinement', project.get('instruction', '').replace(f'Transformation goal: {prior_mode}\n', '', 1) if prior_mode in MODES else project.get('instruction', ''), placeholder='Describe materials, mood, furniture and other visual changes. The model edits the source photo and may not reproduce metric placements exactly.')
        submitted = st.form_submit_button('Save transformation direction', type='primary', icon=':material/save:')
    if submitted:
        saved_instruction = f'Transformation goal: {mode}\n{instruction.strip()}'.strip()
        store.update_project(project['id'], objective=objective, instruction=saved_instruction)
        st.session_state.pending_notice = 'Transformation direction saved to the active project.'
        st.rerun()

    section_title('Project data and readiness', 'CURRENT SAVED INPUTS')
    ready_rows = [
        ('Room photograph', photo_ready, 'Uploaded project photograph' if photo_ready else 'Upload a photograph in Room Setup.'),
        ('Measured room geometry', measurements_ready, f'{length:g} × {width:g} m entered in the project' if measurements_ready else 'Enter measured length and width in Room Setup. Image analysis does not supply metric dimensions.'),
        ('Furniture inventory', inventory_ready, f'{len(furniture)} saved furniture entries' if inventory_ready else 'Add real catalogue or personal furniture in Furniture & Inventory.'),
        ('Validated layout', bool(current_layouts), f'{len(current_layouts)} layout(s) match current inventory and geometry' if current_layouts else 'Generate and validate a layout in Layout Studio.'),
        ('Local generative photo editor', diffusion['ready'], diffusion['detail']),
    ]
    for label, ready, detail in ready_rows:
        state = 'READY' if ready else 'NEEDS INPUT'
        state_class = 'ready' if ready else 'blocked'
        st.markdown(f"<div class='analysis-model-card'><strong><span class='status-word {state_class}'>{state}</span> &nbsp; {escape(label)}</strong><p>{escape(detail)}</p></div>", unsafe_allow_html=True)

    if inventory_ready:
        section_title('Furniture in this plan', 'PROJECT-SPECIFIC INVENTORY')
        cols = st.columns(min(4, len(furniture)))
        for index, item in enumerate(furniture):
            with cols[index % len(cols)]:
                with st.container(border=True):
                    image = item.get('image_path')
                    if image and Path(image).is_file():
                        st.image(image, width='stretch')
                    else:
                        st.markdown('<div class="photo-placeholder compact"><span>FURNITURE PHOTO</span><i>Not added</i></div>', unsafe_allow_html=True)
                    st.markdown(f"**{escape(item.get('name','Furniture'))}**")
                    st.caption(f"{escape(item.get('category','Uncategorized'))} · {float(item.get('width') or 0):g} × {float(item.get('depth') or 0):g} × {float(item.get('height') or 0):g} m · qty {int(item.get('quantity') or 1)}")

    section_title('Continue the workflow', 'A TRANSFORMATION USES THE EXISTING VERIFIED TOOLS')
    buttons = st.columns(4)
    if buttons[0].button('Room Setup', icon=':material/meeting_room:', use_container_width=True):
        navigate_to('Room Setup')
    if buttons[1].button('Furniture & Inventory', icon=':material/chair:', use_container_width=True):
        navigate_to('Furniture Library')
    if buttons[2].button('Generate layouts', type='primary', icon=':material/grid_view:', use_container_width=True, disabled=not (photo_ready and measurements_ready and inventory_ready)):
        navigate_to('Layout Studio')
    if buttons[3].button('Review visuals', icon=':material/image_search:', use_container_width=True, disabled=not current_layouts):
        navigate_to('Visual Studio')

    st.caption('Measured layouts remain independent planning results. Visual Studio edits the source photo with a local image-generation model; visual results are not proof of metric furniture placement.')
