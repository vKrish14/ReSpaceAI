from __future__ import annotations

import json
from html import escape
from pathlib import Path

import streamlit as st

from application.database import store
from application.frontend.common import (
    MANAGER, active, header, is_current_visual_study, navigate_to,
    room_design_signature, workflow_steps,
)
from application.models.availability import diffusion_model_status
from application.backend.design_profiles import TRANSFORMATION_PROMPTS


def page_visual():
    project = active()
    if not project:
        return
    image_path = project.get('image_path')
    header('VISUAL STUDIO', 'Transform your room',
           'Generate a new interior from the active photograph. Measured layouts and furniture references can inform the brief, but do not control the image geometry.')
    workflow_steps('Visual Studio')
    if not image_path or not Path(image_path).is_file():
        st.error('The room photograph is missing. Add it in Room Setup before generating a design.')
        if st.button('Open Room Setup', type='primary'):
            navigate_to('Room Setup')
        return

    readiness = diffusion_model_status()
    summary = st.columns([1.4, 1, 1], gap='small')
    with summary[0]:
        st.markdown(f"<div class='visual-context'><span>ACTIVE ROOM</span><strong>{escape(project['name'])}</strong><small>{escape(project.get('room_type') or 'Room')}</small></div>", unsafe_allow_html=True)
    with summary[1]:
        st.markdown(f"<div class='visual-context'><span>PRIMARY STYLE</span><strong>{escape(project.get('style') or 'Contemporary')}</strong><small>Saved in Design Preferences</small></div>", unsafe_allow_html=True)
    with summary[2]:
        if st.button('Edit design direction', icon=':material/tune:'):
            navigate_to('Design Intent')

    if readiness['ready']:
        resources = MANAGER.resources()
        device = 'CUDA' if resources.get('cuda') else 'CPU'
        st.success(f"Local image model ready · {resources.get('torch', 'PyTorch')} · {device} · no hosted generation service")
    else:
        st.warning(readiness['detail'])
        if st.button('Open Model Setup', icon=':material/settings:'):
            navigate_to('Settings')

    try:
        palette = json.loads(project.get('palette_json') or '[]')
    except (TypeError, ValueError):
        palette = []
    st.markdown(f"**Saved palette:** {', '.join(palette) if palette else 'Use the selected style palette'}")
    saved_instruction = project.get('instruction') or ''
    saved_mode = ''
    instructions = saved_instruction
    if saved_instruction.startswith('Transformation goal: '):
        first_line, _, instructions = saved_instruction.partition('\n')
        saved_mode = first_line.split(':', 1)[1].strip()
        instructions = instructions.strip()
    if saved_mode not in TRANSFORMATION_PROMPTS:
        saved_mode = 'Complete Room Transformation'
    objective = st.selectbox(
        'Transformation objective', list(TRANSFORMATION_PROMPTS),
        index=list(TRANSFORMATION_PROMPTS).index(saved_mode),
        format_func=lambda value: value,
        key='room_design_objective_' + project['id'],
        help='Each objective changes the instructions sent to the generative model.',
    )
    st.caption(TRANSFORMATION_PROMPTS[objective])
    instructions = st.text_area(
        'Visual design instructions', value=instructions,
        key='room_design_instruction_' + project['id'], height=115,
        placeholder='Warm oak floor, cream walls, a comfortable beige sofa, natural textiles and warm ambient lighting. Keep the windows and room structure.',
    )
    seed = st.number_input('Variation seed', 0, 999999, 73, key='room_design_seed_' + project['id'])
    variants = st.selectbox('Number of variations', [1, 2], index=0,
                            format_func=lambda n: '1 variation · faster' if n == 1 else '2 variations · compare two directions',
                            key='room_design_variants_' + project['id'])
    candidate_key = 'room_design_candidate_' + project['id']
    candidate = st.session_state.get(candidate_key)
    generate, explanation = st.columns([1, 1.1], gap='large')
    if generate.button('Generate room design' if not candidate else 'Generate new variation',
                       type='primary', icon=':material/auto_awesome:',
                       disabled=not readiness['ready'], use_container_width=True,
                       key='generate_room_design'):
        try:
            # Saving the text with the generation keeps its input signature durable.
            stored_instruction = f'Transformation goal: {objective}\n{instructions.strip()}'.strip()
            store.update_project(project['id'], instruction=stored_instruction)
            project = store.get_project(project['id']) or project
            with st.spinner('Reading the room photo and generating locally… this can take a few minutes on CPU.'):
                from application.backend.image_generator import transform_room_photo
                results = transform_room_photo(
                    project['image_path'], project['id'],
                    style=project.get('style') or 'Contemporary', palette=palette,
                    room_type=project.get('room_type') or 'Room',
                    instruction=stored_instruction, objective=objective,
                    furniture=project.get('furniture') or [], seed=int(seed),
                    variants=int(variants), steps=20,
                )
            signature = room_design_signature(project)
            for result in results:
                result['prompt'] = f"room-photo-design:v1 · input-signature:{signature}\n{result['prompt']}"
            st.session_state[candidate_key] = {'results': results, 'signature': signature}
            st.rerun()
        except Exception as exc:
            st.error(f'Room design was not generated. {type(exc).__name__}: {exc}')
    with explanation:
        st.caption('This uses a local diffusion model to create new image pixels from the active room photograph. The result is a visual concept; it does not prove metric furniture placement.')

    current_signature = room_design_signature(project)
    candidate_current = bool(
        candidate and candidate.get('signature') == current_signature
        and candidate.get('results')
        and all(Path(row.get('path', '')).is_file() for row in candidate['results'])
    )
    if candidate and not candidate_current:
        st.warning('This candidate no longer matches the active source photo or saved design choices. Generate a fresh image before saving it.')

    saved = [row for row in project.get('generations', [])
             if Path(row.get('image_path', '')).is_file() and is_current_visual_study(row, project)]
    latest = saved[0] if saved else None
    selected = None
    if candidate_current:
        results = candidate['results']
        if len(results) > 1:
            index = st.selectbox('Compare generated variations', range(len(results)),
                                 format_func=lambda i: f"Variation {i + 1} · seed {results[i]['seed']}",
                                 key='room_design_choice_' + project['id'])
        else:
            index = 0
        selected = results[index]

    original, output = st.columns(2, gap='large')
    with original:
        st.markdown('<div class="image-caption">ORIGINAL ROOM PHOTOGRAPH</div>', unsafe_allow_html=True)
        st.image(project['image_path'], width='stretch')
    with output:
        if selected:
            st.markdown('<div class="image-caption">GENERATED DESIGN · REVIEW BEFORE SAVING</div>', unsafe_allow_html=True)
            st.image(selected['path'], width='stretch')
            st.caption(f"Local Stable Diffusion 1.5 · {selected['device']} · {selected['resolution'][0]} × {selected['resolution'][1]} model canvas · {selected['runtime_seconds']} s · seed {selected['seed']} · {selected['changed_pixels_percent']}% of source pixels changed")
            review_key = f"room_design_review_{project['id']}_{selected['seed']}"
            if st.checkbox('I reviewed this variation and want to save it', key=review_key):
                if st.button('Save this design to the project', type='primary', icon=':material/save:', key=f"save_room_design_{project['id']}_{selected['seed']}"):
                    store.save_generation(project['id'], None, int(selected['seed']),
                                          f"Local Stable Diffusion 1.5 room design · {selected['device']}",
                                          selected['prompt'], selected['path'])
                    st.session_state.pop(candidate_key, None)
                    st.session_state.pending_notice = 'Generated room design saved to this project.'
                    st.rerun()
            st.download_button('Download generated image', Path(selected['path']).read_bytes(),
                               file_name=Path(selected['path']).name, mime='image/jpeg',
                               key=f"download_room_design_{selected['seed']}")
        elif latest:
            st.markdown(f"<div class='image-caption'>LATEST SAVED DESIGN · {escape(latest['method'].upper())}</div>", unsafe_allow_html=True)
            st.image(latest['image_path'], width='stretch')
            st.caption(f"Saved {latest['created_at'][:10]} · seed {latest['seed']}")
            st.download_button('Download saved image', Path(latest['image_path']).read_bytes(),
                               file_name=Path(latest['image_path']).name, mime='image/jpeg',
                               key='download_latest_room_design_' + latest['id'])
        else:
            st.markdown('<div class="image-caption">GENERATED ROOM DESIGN</div>', unsafe_allow_html=True)
            st.markdown('<div class="quiet-empty">Your generated room design will appear here. Generate one variation, review it, then save or refine the direction.</div>', unsafe_allow_html=True)

    if saved:
        from application.frontend.common import section_title
        section_title('Saved designs', f'{len(saved)} CURRENT')
        columns = st.columns(min(3, len(saved)))
        for index, row in enumerate(saved[:9]):
            with columns[index % len(columns)]:
                st.image(row['image_path'], width='stretch')
                st.markdown(f"<div class='project-name'>{escape(row['method'])}</div><div class='smallnote'>Seed {row['seed']} · {row['created_at'][:10]}</div>", unsafe_allow_html=True)
                a, b = st.columns(2)
                if a.button('Saved' if row['favourite'] else 'Save', key='room_design_favourite_' + row['id']):
                    store.toggle_favourite('generations', row['id']); st.rerun()
                b.download_button('Download', Path(row['image_path']).read_bytes(),
                                  file_name=Path(row['image_path']).name, mime='image/jpeg',
                                  key='room_design_saved_download_' + row['id'])
        if len(saved) > 1 and st.button('Compare saved designs', icon=':material/compare_arrows:'):
            navigate_to('Compare Designs')

    historical = [row for row in project.get('generations', [])
                  if Path(row.get('image_path', '')).is_file() and not is_current_visual_study(row, project)]
    if historical:
        with st.expander(f'{len(historical)} earlier visual output(s)'):
            st.caption('Earlier images are preserved for reference and may use past room inputs or a calibrated planning composite.')
            for row in historical[:8]:
                st.image(row['image_path'], caption=f"{row['method']} · {row['created_at'][:10]}", width='stretch')
