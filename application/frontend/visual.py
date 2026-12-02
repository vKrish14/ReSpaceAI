from __future__ import annotations
from application.frontend.common import *
from collections import Counter
from html import escape
from PIL import Image, ImageDraw


def _floor_calibration_panel(project, room, length, width):
    from application.backend.floor_calibration import analyze_floor_plane, photo_fingerprint, save_user_adjusted_calibration
    from application.backend.image_compositor import validate_floor_plane
    from application.frontend.floor_editor import edit_floor_corners

    photo = Path(project['image_path'])
    with Image.open(photo) as source:
        image_size = source.size
    floor_plane = room.get('floor_plane')
    dimensions = (length, width) if length > 0 and width > 0 else None
    calibration_error = validate_floor_plane(floor_plane, image_size, photo, dimensions)
    analysis = None
    if calibration_error and dimensions:
        try:
            digest, _ = photo_fingerprint(photo)
            session_key = f'floor_calibration_{project["id"]}_{digest}_{length:g}_{width:g}'
            analysis = st.session_state.get(session_key)
            if analysis is None:
                with st.spinner('Analysing the floor region and checking the saved room measurements…'):
                    analysis = analyze_floor_plane(project['id'], photo, length, width)
                st.session_state[session_key] = analysis
            project = store.get_project(project['id']) or project
            room = json.loads(project.get('room_json') or '{}')
            floor_plane = room.get('floor_plane')
            calibration_error = validate_floor_plane(floor_plane, image_size, photo, dimensions)
        except Exception as exc:
            analysis = {'status': 'Calibration unavailable', 'reason': f'Automatic floor analysis could not complete: {type(exc).__name__}: {exc}'}

    saved_calibration = bool(not calibration_error and floor_plane)
    if saved_calibration:
        try:
            from application.backend.floor_calibration import render_saved_calibration
            analysis = dict(analysis or {})
            analysis['overlay_path'] = render_saved_calibration(project['id'], photo, floor_plane)
            analysis['status'] = floor_plane.get('confidence', 'Saved calibration · validated')
            analysis['corners'] = floor_plane.get('corners')
        except Exception:
            pass

    with st.expander('Automatic floor-plane calibration', expanded=bool(calibration_error)):
        st.markdown('SegFormer semantic floor pixels provide the primary image evidence. MiDaS relative depth is supplementary only; it does not provide metric distance or camera calibration.')
        if not dimensions:
            st.warning('Enter measured room length and width in Room Setup before calibrating this photograph.')
            st.image(photo, caption=f'Original photograph · {image_size[0]} × {image_size[1]} px', width='stretch')
            return project, room, floor_plane, 'Measured room length and width are missing.'

        if analysis is None:
            try:
                digest, _ = photo_fingerprint(photo)
                session_key = f'floor_calibration_{project["id"]}_{digest}_{length:g}_{width:g}'
                analysis = st.session_state.get(session_key)
                if analysis is None:
                    cache_path = ROOT / 'assets' / 'masks' / project['id'] / 'floor_calibration.json'
                    cached = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.is_file() else None
                    if (cached and cached.get('source_sha256') == digest and cached.get('image_size') == list(image_size)
                            and cached.get('room_dimensions_m') == [length, width]
                            and Path(cached.get('overlay_path', '')).is_file()):
                        analysis = cached
                        st.session_state[session_key] = cached
            except OSError:
                analysis = None
            except (ValueError, TypeError):
                analysis = None

        if calibration_error:
            state = (analysis or {}).get('status', 'Calibration unavailable')
            if state == 'Review recommended':
                st.warning('A floor-plane proposal is available and needs visual review before it can be saved.')
            else:
                st.error((analysis or {}).get('reason') or calibration_error)
        else:
            confidence = (floor_plane or {}).get('confidence', 'Previously calibrated · source and dimensions verified')
            st.success(f'{confidence} · calibration is tied to this exact photograph and the measured {length:g} × {width:g} m room.')

        if analysis and analysis.get('overlay_path') and Path(analysis['overlay_path']).is_file():
            caption = ('Saved calibration over the source photo · green tint is the current SegFormer floor-class mask' if saved_calibration
                       else 'SegFormer floor-region overlay · yellow outline marks the proposed floor plane where available')
            st.image(analysis['overlay_path'], caption=caption, width='stretch')
            coverage = analysis.get('segmentation_coverage_percent')
            facts = [f"Analysis status: {analysis.get('status', 'Unknown')}"]
            if coverage is not None:
                facts.append(f'Semantic floor-class coverage: {coverage:g}% of image pixels')
            facts.append(f"Relative depth: {'available as supplementary evidence only' if analysis.get('relative_depth_used') else 'not available for this photo'}")
            st.caption(' · '.join(facts))
            if analysis.get('evidence', {}).get('reasons'):
                for reason in analysis['evidence']['reasons']:
                    st.caption('Evidence: ' + reason)
        elif not analysis:
            preview = Image.open(photo).convert('RGB')
            if floor_plane and floor_plane.get('corners'):
                draw = ImageDraw.Draw(preview)
                names = ('south_west', 'south_east', 'north_east', 'north_west')
                points = [tuple(floor_plane['corners'][name]) for name in names]
                draw.line(points + [points[0]], fill=(246, 173, 73), width=max(3, preview.width // 240))
                for index, (x, y) in enumerate(points, 1):
                    radius = max(6, preview.width // 100)
                    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=(38, 59, 49), outline='white', width=3)
                    draw.text((x+radius+3, y-radius-3), str(index), fill=(38,59,49), stroke_width=2, stroke_fill='white')
            st.image(preview, caption='Saved floor calibration · source image and measured dimensions verified', width='stretch')

        saved_points = (floor_plane or {}).get('corners')
        proposed_points = (analysis or {}).get('corners')
        initial_points = saved_points or proposed_points
        if initial_points:
            default_points = [[float(initial_points[name][0]) / image_size[0], float(initial_points[name][1]) / image_size[1]]
                              for name in ('south_west', 'south_east', 'north_east', 'north_west')]
        else:
            default_points = []
        source_digest = (analysis or {}).get('source_sha256')
        if not source_digest:
            try:
                source_digest, _ = photo_fingerprint(photo)
            except OSError:
                source_digest = 'missing'

        with st.expander('Inspect or adjust corners on the photograph', expanded=bool(calibration_error)):
            st.markdown('Drag the four numbered markers to the visible floor boundary. If no proposal is available, click four visible floor-plane corners in order: south-west, south-east, north-east, north-west. The original image remains unchanged.')
            source_for_editor = (analysis or {}).get('overlay_path')
            if not source_for_editor or not Path(source_for_editor).is_file():
                source_for_editor = str(photo)
            editor_value = edit_floor_corners(source_for_editor, default_points=default_points, photo_key=f'{project["id"]}-{source_digest}-{length:g}-{width:g}')
            normalized_points = editor_value.get('points', []) if isinstance(editor_value, dict) else []
            if len(normalized_points) == 4:
                names = ('south_west', 'south_east', 'north_east', 'north_west')
                adjusted = {name: [round(float(point[0]) * image_size[0], 2), round(float(point[1]) * image_size[1], 2)]
                            for name, point in zip(names, normalized_points)}
                check = {'image_size': list(image_size), 'corners': adjusted}
                shape_error = validate_floor_plane(check, image_size)
                if shape_error:
                    st.warning(shape_error)
                else:
                    if st.button('Save reviewed floor calibration', type='primary', icon=':material/check_circle:', key='save_floor_calibration_'+project['id']):
                        try:
                            saved, issue = save_user_adjusted_calibration(project['id'], photo, length, width, adjusted)
                            if issue:
                                st.error(issue)
                            else:
                                st.session_state.pop(f'floor_calibration_{project["id"]}_{source_digest}_{length:g}_{width:g}', None)
                                st.session_state.pending_notice = 'Visually reviewed floor calibration saved for this photograph and measured room.'
                                st.rerun()
                        except Exception as exc:
                            st.error(f'Calibration was not saved: {type(exc).__name__}: {exc}')
            else:
                st.caption(f'{len(normalized_points)} of 4 floor corners placed.')
    return project, room, floor_plane, calibration_error

def _layout_inventory_problem(placements, furniture):
    expected={item['id']:item for item in furniture}
    actual=Counter(row.get('id') for row in placements)
    for item in furniture:
        if actual[item['id']] != int(item['quantity']):
            return f"{item['name']} is now quantity {item['quantity']}; this saved layout contains {actual[item['id']]}. Regenerate layouts after inventory changes."
    if set(actual) != set(expected):
        return 'This saved layout no longer matches the active room furniture. Regenerate layouts to use the current inventory.'
    for row in placements:
        item=expected[row['id']]
        if any(abs(float(row.get(key,0))-float(item.get(key,0)))>.001 for key in ('width','depth','height')):
            return f"{item['name']} dimensions changed after this layout was saved. Regenerate layouts before visualization."
    return None


def _merge_current_inventory(placements, furniture):
    """Keep placement geometry while taking mutable furniture data from the active project."""
    current = {item['id']: item for item in furniture}
    return [{**row, **current.get(row.get('id'), {})} for row in placements]

def _selected_layout(project):
    layouts=project['layouts']; chosen=st.session_state.get('selected_layout')
    options={r['id']:r for r in layouts}
    if chosen: options[chosen[0]]={'id':chosen[0],'placements_json':json.dumps(chosen[1]),'score':0,'seed':0}
    if not options:return None,None
    ids=list(options); preferred=next((r['id'] for r in layouts if r.get('favourite')),ids[0]); default=chosen[0] if chosen and chosen[0] in options else preferred
    scores={key:current_layout_score(options[key],project,float(st.session_state.get('clearance',.65))) for key in ids if options[key].get('score')}
    ident=st.selectbox('Selected arrangement',ids,index=ids.index(default),format_func=lambda key:f"Saved plan · current heuristic {scores[key]:.0f}/100 · {key[:8]}" if scores.get(key) is not None else f"Selected floor plan · {key[:8]}")
    record=options[ident]; raw=record['placements_json']; placements=json.loads(raw) if isinstance(raw,str) else raw
    return ident,placements

def page_visual():
    p=active()
    if not p:return
    if not p['image_path'] or not Path(p['image_path']).is_file(): st.error('The room photograph is missing. Upload it again in Room Setup.'); return
    room=json.loads(p['room_json'] or '{}'); L=float(room.get('length',0)); W=float(room.get('width',0))
    header('VISUALIZATION WORKSPACE','Visual Studio','Review the active room and layout. Floor analysis is automatic; uncertain corners can be adjusted directly on the photograph.')
    workflow_steps('Visual Studio')
    p,room,floor_plane,calibration_error=_floor_calibration_panel(p,room,L,W)
    if calibration_error:
        st.warning(calibration_error + ' The original room and validated floor plan remain available; the app will not create an uncalibrated furniture overlay.')
    ident,placements=_selected_layout(p)
    placements=placements or []
    layout_error=None; geometry_errors=[]; missing=[]; assets_status={}
    if placements:
        placements=_merge_current_inventory(placements,p['furniture'])
        layout_error=_layout_inventory_problem(placements,p['furniture'])
        geometry_errors=validate(placements,L,W,room.get('openings',[]),float(st.session_state.get('clearance',.65)))
        from application.backend.image_compositor import valid_transparent_cutout
        unique_items={item['id']:item for item in placements}
        assets_status={ident:valid_transparent_cutout(item.get('cutout_path')) for ident,item in unique_items.items()}
        missing=[item for item in unique_items.values() if not assets_status[item['id']]]
    else:
        unique_items={}

    # 1. Selected room and layout
    summary=st.columns([1.3,1,1],gap='small')
    with summary[0]: st.markdown(f"<div class='visual-context'><span>ACTIVE ROOM</span><strong>{escape(p['name'])}</strong><small>{escape(p['room_type'])} · {L:g} × {W:g} m</small></div>",unsafe_allow_html=True)
    with summary[1]: st.markdown(f"<div class='visual-context'><span>SELECTED LAYOUT</span><strong>{ident[:8] if ident else 'None selected'}</strong><small>{len(placements)} furniture placements</small></div>",unsafe_allow_html=True)
    with summary[2]:
        if st.button('Open Layout Studio',icon=':material/grid_view:',key='visual_layout_studio'): navigate_to('Layout Studio')
    if not placements:
        st.info('Generate and select a layout before creating a visual reference.')
        st.image(p['image_path'],caption='Original room photograph · no generated output',width='stretch')
        return
    if layout_error:
        st.warning(layout_error)
        if st.button('Regenerate layouts from current inventory',type='primary',key='refresh_layouts_visual'): navigate_to('Layout Studio')
    if geometry_errors: st.error('This layout does not pass current geometry checks: '+'; '.join(geometry_errors))

    # 2. Image assets and foreground extraction status.
    section_title('Furniture assets','TRANSPARENT FOREGROUNDS')
    from application.backend.furniture_manager import extraction_status
    extraction=extraction_status()
    if not extraction['ready']:
        st.markdown(f"<div class='analysis-model-card'><strong>{extraction['state']}</strong><p>{extraction['detail']}</p></div>",unsafe_allow_html=True)
    if not unique_items:
        st.markdown('<div class="quiet-empty">No furniture is associated with the selected layout.</div>',unsafe_allow_html=True)
    else:
        asset_cols=st.columns(min(4,len(unique_items)),gap='small')
        for ix,item in enumerate(unique_items.values()):
            with asset_cols[ix%len(asset_cols)]:
                with st.container(border=True):
                    image_path=item.get('image_path')
                    if image_path and Path(image_path).is_file(): st.image(image_path,width='stretch')
                    else: st.markdown('<div class="photo-placeholder compact"><span>FURNITURE PHOTO</span><i>Not added</i></div>',unsafe_allow_html=True)
                    st.markdown(f"<div class='project-name'>{item['name']}</div><div class='smallnote'>{item.get('width',0):g} × {item.get('depth',0):g} × {item.get('height',0):g} m · qty {item.get('quantity',1)}</div>",unsafe_allow_html=True)
                    ready=assets_status[item['id']]
                    st.markdown(f"<span class='inventory-selected-badge'>{'CUTOUT READY' if ready else 'NEEDS FOREGROUND EXTRACTION'}</span>",unsafe_allow_html=True)
                    if not ready and extraction['ready'] and image_path and Path(image_path).is_file():
                        if st.button('Extract foreground',key='extract_visual_'+item['id'],icon=':material/crop_free:'):
                            try:
                                from application.backend.furniture_manager import extract_background
                                path=extract_background(image_path,p['id'],item['id'])
                                store.save_furniture(p['id'],{**item,'cutout_path':path,'image_processing_status':'U2Net foreground extracted · transparency verified'})
                                st.session_state.pending_notice=f"Transparent foreground saved for {item['name']}; original photo preserved."
                                st.rerun()
                            except Exception as exc: st.error(str(exc))

    # 3. Distinguish deterministic reference output from actual local diffusion.
    from application.models.availability import diffusion_model_status
    diffusion=diffusion_model_status()
    section_title('Generation method','LOCAL MODEL STATUS')
    methods=st.columns(2,gap='medium')
    with methods[0]: st.markdown("<div class='generation-method reference'><strong>Reference Composite</strong><p>Perspective-mapped Pillow placement using the photo's validated floor calibration and selected measured layout. It is still a 2D planning study, not a 3D or photorealistic redesign.</p></div>",unsafe_allow_html=True)
    with methods[1]: st.markdown(f"<div class='generation-method'><strong>Generative Refinement · {diffusion['state']}</strong><p>{diffusion['detail']}</p></div>",unsafe_allow_html=True)
    if not diffusion['ready'] and st.button('Open Model Setup',icon=':material/settings:',key='visual_model_setup'): navigate_to('Settings')

    # 4. Large preview: never promote old opaque-photo collages as completed redesigns.
    valid_saved=[g for g in p['generations'] if g.get('layout_id')==ident and not layout_error and not geometry_errors and is_current_visual_study(g,p)]
    latest=valid_saved[0] if valid_saved else None
    candidate_key='pending_visual_candidate_'+p['id']
    candidate=st.session_state.get(candidate_key)
    candidate_problem=None
    if candidate:
        if candidate.get('layout_id')!=ident: candidate_problem='The preview belongs to a different layout.'
        elif candidate.get('input_signature')!=project_visual_signature(p,placements): candidate_problem='Room, inventory or layout inputs changed after this preview was created.'
        elif not Path(candidate.get('path','')).is_file(): candidate_problem='The preview image is missing.'
        elif layout_error or geometry_errors or calibration_error or missing: candidate_problem='A current geometry, inventory, foreground or calibration check no longer passes.'
    preview,controls=st.columns([2.15,1],gap='large')
    with preview:
        show_candidate=bool(candidate and not candidate_problem)
        preview_path=candidate['path'] if show_candidate else latest['image_path'] if latest else p['image_path']
        preview_label='PREVIEW · NOT YET ACCEPTED' if show_candidate else 'SAVED '+latest['method'].upper() if latest else 'ORIGINAL ROOM · NO CURRENT VISUAL OUTPUT'
        st.markdown(f"<div class='image-caption'>{preview_label}</div>",unsafe_allow_html=True)
        if show_candidate:
            original_view,candidate_view=st.columns(2,gap='small')
            with original_view: st.markdown('<div class="image-caption">ORIGINAL ROOM</div>',unsafe_allow_html=True); st.image(p['image_path'],width='stretch')
            with candidate_view: st.markdown('<div class="image-caption">CANDIDATE · REVIEW</div>',unsafe_allow_html=True); st.image(preview_path,width='stretch')
            st.warning('Review this candidate against the original room before accepting it. A geometry-valid floor plan does not prove visual realism.')
            st.markdown('**Eight-point visual review**')
            review_labels=[
                'Furniture arrangement looks coherent', 'Furniture proportions look plausible',
                'Furniture appears to rest on the floor', 'Perspective matches the room photo',
                'Furniture looks integrated rather than pasted', 'Room architecture is preserved',
                'The result matches the selected style', 'Selected layout passes current geometry and inventory checks',
            ]
            review_values=[]
            for index,label in enumerate(review_labels):
                if index==7:
                    review_values.append(st.checkbox(label,value=True,disabled=True,key='visual_review_geometry_'+ident))
                else:
                    review_values.append(st.checkbox(label,key=f'visual_review_{index}_{ident}'))
            accept_col,discard_col=st.columns(2)
            if accept_col.button('Accept and save visual',type='primary',disabled=not all(review_values),key='accept_visual_'+ident):
                store.save_generation(p['id'],ident,int(candidate['seed']),candidate['method'],candidate['prompt'],candidate['path'])
                st.session_state.pop(candidate_key,None)
                for index in range(7): st.session_state.pop(f'visual_review_{index}_{ident}',None)
                st.session_state.pending_notice='Reviewed visual saved to the current project.'
                st.rerun()
            if discard_col.button('Discard candidate',key='discard_visual_'+ident):
                try: Path(candidate['path']).unlink(missing_ok=True)
                except OSError: pass
                st.session_state.pop(candidate_key,None)
                for index in range(7): st.session_state.pop(f'visual_review_{index}_{ident}',None)
                st.rerun()
        else:
            st.image(preview_path,width='stretch')
        if not show_candidate and candidate_problem:
            st.warning('An earlier candidate is not current and cannot be accepted: '+candidate_problem)
            if st.button('Discard stale candidate',key='discard_stale_visual_'+p['id']):
                try: Path(candidate.get('path','')).unlink(missing_ok=True)
                except OSError: pass
                st.session_state.pop(candidate_key,None)
                st.rerun()
        if latest and not show_candidate:
            demo_cached = bool(p.get('is_demo') and latest['method'] == 'Reference composite')
            st.caption(("Saved demonstration reference composite · traditional Pillow photo compositing; not newly generated or diffusion-refined · " if demo_cached else "Saved to this project · ") + f"seed {latest['seed']} · {latest['created_at'][:10]}")
        elif not show_candidate and calibration_error:
            st.warning('No transformed image is shown because this room photo has no valid perspective calibration. Review the floor-plan validation status above.')
        elif not show_candidate and missing:
            st.warning('No composite is shown: ordinary furniture photos have backgrounds and would produce a visibly poor collage. Extract foregrounds above to enable a reference preview.')
        elif not show_candidate and not latest:
            st.caption('This is the original photograph. Create a reference composite from the selected layout when its geometry is valid.')
        legacy=[g for g in p['generations'] if Path(g['image_path']).is_file() and g not in valid_saved]
        if legacy:
            with st.expander(f'{len(legacy)} earlier saved visual(s) · review history'):
                st.warning('Earlier composites may contain opaque photo rectangles or use an outdated layout. They are historical previews, not a current redesign.')
                for study in legacy[:4]:
                    st.image(study['image_path'],caption=f"Historical · {study['method']} · {study['created_at'][:10]}",width='stretch')
    with controls:
        st.markdown('<div class="studio-panel"><div class="eyebrow">GENERATION SETTINGS</div>',unsafe_allow_html=True)
        st.markdown(f"<h2 class='panel-title'>{p['style']} direction</h2><div class='smallnote'>{len(placements)} placements · layout {ident[:8]}</div>",unsafe_allow_html=True)
        if not layout_error and not geometry_errors: st.success('Layout matches current inventory and passes the measured geometry checks. This does not validate photo perspective.')
        section_title('Transformation prerequisites','QUALITY GATES')
        st.markdown('\n'.join('- ' + line for line in [
            f"{'PASS' if not layout_error and not geometry_errors else 'BLOCKED'} · Current inventory and measured geometry",
            f"{'PASS' if not missing else 'BLOCKED'} · Verified transparent furniture cutouts ({len(unique_items)-len(missing)}/{len(unique_items)})",
            f"{'PASS' if not calibration_error else 'BLOCKED'} · Photo perspective calibrated to this image and room measurements",
            f"{'READY' if diffusion['ready'] else 'NOT VERIFIED'} · Local diffusion refinement ({diffusion['state']})",
        ]))
        seed=st.number_input('Variation seed',0,999999,73,key='visualseed')
        exposure=st.slider('Light exposure',.75,1.25,1.0,.05,key='visual_exposure')
        generate_disabled=bool(layout_error or geometry_errors or missing or calibration_error or candidate)
        if st.button('Create reference preview',type='primary',icon=':material/auto_awesome:',disabled=generate_disabled,use_container_width=True,key='create_reference'):
            try:
                from application.backend.image_compositor import composite
                prompt=f"{p['style']} · layout {ident} · transparent-cutouts-validated · floor-plane-calibrated:v1 · input-signature:{project_visual_signature(p,placements)} · calibrated planning composite, not photorealistic"
                out=composite(p['image_path'],placements,p['id'],int(seed),exposure,L,W,floor_plane)
                st.session_state[candidate_key]={'path':out,'layout_id':ident,'seed':int(seed),'method':'Reference composite','prompt':prompt,'input_signature':project_visual_signature(p,placements)}
                st.rerun()
            except Exception as exc: st.error(f'Reference composite was not created: {exc}')
        if st.button('Create diffusion refinement',disabled=generate_disabled or not diffusion['ready'],icon=':material/flare:',use_container_width=True,key='run_diffusion'):
            try:
                from application.backend.image_generator import refine_with_local_diffusion
                with st.spinner('Running the installed local inpainting model…'):
                    out,prompt,device=refine_with_local_diffusion(p['image_path'],placements,p['id'],int(seed),p['style'],p['instruction'],L,W,floor_plane=floor_plane)
                prompt=f"{prompt} · input-signature:{project_visual_signature(p,placements)}"
                st.session_state[candidate_key]={'path':out,'layout_id':ident,'seed':int(seed),'method':f'Stable Diffusion 1.5 inpainting · {device}','prompt':prompt,'input_signature':project_visual_signature(p,placements)}
                st.rerun()
            except Exception as exc: st.error(f'Local diffusion did not complete: {exc}')
        st.markdown('</div>',unsafe_allow_html=True)
        if st.button('Compare saved designs',icon=':material/compare_arrows:',key='visual_compare'): navigate_to('Compare Designs')
    studies=[g for g in p['generations'] if is_current_visual_study(g,p)]
    historical=[g for g in p['generations'] if Path(g['image_path']).is_file() and not is_current_visual_study(g,p)]
    section_title('Saved visual studies',f'{len(studies)} CURRENT · {len(historical)} HISTORICAL')
    if not studies: st.markdown('<div class="quiet-empty">No calibrated visual transformations are saved yet. The app will not promote an uncalibrated overlay.</div>',unsafe_allow_html=True)
    else:
        cols=st.columns(min(4,len(studies)))
        for i,g in enumerate(studies[:8]):
            with cols[i%len(cols)]:
                st.image(g['image_path'],width='stretch'); st.markdown(f"<div class='project-name'>{g['method']}</div><div class='smallnote'>Seed {g['seed']} · {g['created_at'][:10]}</div>",unsafe_allow_html=True)
                a,b=st.columns(2)
                if a.button('Saved' if g['favourite'] else 'Save',key='visfav_'+g['id'],help='Toggle favourite'): store.toggle_favourite('generations',g['id']); st.rerun()
                a.download_button('Download',Path(g['image_path']).read_bytes(),file_name=Path(g['image_path']).name,mime='image/jpeg',key='dl_'+g['id'])
    if historical:
        with st.expander(f'{len(historical)} historical visual output(s) · not quality checked'):
            st.warning('These images were made before floor-plane calibration and the current visual quality gates. They are excluded from current previews, comparisons and saved-design collections.')
            for study in historical[:4]:
                st.image(study['image_path'],caption=f"Historical · {study['method']} · {study['created_at'][:10]}",width='stretch')

def page_compare():
    p=active()
    if not p:return
    header('DESIGN REVIEW','Compare designs','Review the room against a visual study, compare two saved studies, or inspect alternative floor plans side by side.')
    mode=st.segmented_control('Comparison mode',['Room vs study','Two visual studies','Floor plans'],default='Room vs study')
    studies=[g for g in p['generations'] if is_current_visual_study(g,p)]
    if mode=='Room vs study':
        if not p['image_path'] or not Path(p['image_path']).is_file() or not studies: st.info('Add a room photograph and save at least one visual study.'); return
        chosen=st.selectbox('Visual study',studies,format_func=lambda g:f"{g['method']} · seed {g['seed']} · {g['created_at'][:10]}")
        left,right=st.columns(2,gap='large')
        with left: st.markdown('<div class="image-caption">EXISTING ROOM</div>',unsafe_allow_html=True); st.image(p['image_path'],width='stretch')
        with right: st.markdown(f"<div class='image-caption'>{chosen['method'].upper()}</div>",unsafe_allow_html=True); st.image(chosen['image_path'],width='stretch')
    elif mode=='Two visual studies':
        if len(studies)<2: st.info('Save at least two visual studies to compare them.'); return
        a,b=st.columns(2); left_pick=a.selectbox('First study',studies,index=0,format_func=lambda g:f"{g['method']} · {g['created_at'][:10]}"); right_pick=b.selectbox('Second study',studies,index=1,format_func=lambda g:f"{g['method']} · {g['created_at'][:10]}")
        left,right=st.columns(2,gap='large')
        with left: st.image(left_pick['image_path'],width='stretch'); st.caption(left_pick['method']+' · seed '+str(left_pick['seed']))
        with right: st.image(right_pick['image_path'],width='stretch'); st.caption(right_pick['method']+' · seed '+str(right_pick['seed']))
    else:
        layouts=[layout for layout in p['layouts'] if is_current_valid_layout(layout,p,.65)]
        stale_count=len(p['layouts'])-len(layouts)
        if stale_count: st.info(f'{stale_count} saved plan(s) are excluded because their inventory, measurements, openings, or clearance no longer pass current validation.')
        if len(layouts)<2: st.info('Generate or save two layouts to compare their measured arrangements.'); return
        labels={l['id']:{**l,'current_score':current_layout_score(l,p,.65)} for l in layouts}; a,b=st.columns(2); x=a.selectbox('First layout',list(labels),format_func=lambda k:f"Current heuristic {labels[k]['current_score']:.0f}/100 · {k[:8]}"); y=b.selectbox('Second layout',list(labels),index=min(1,len(labels)-1),format_func=lambda k:f"Current heuristic {labels[k]['current_score']:.0f}/100 · {k[:8]}")
        room=json.loads(p['room_json'] or '{}'); left,right=st.columns(2,gap='large')
        with left: st.components.v1.html(svg_floorplan(json.loads(labels[x]['placements_json']),room['length'],room['width'],room.get('openings',[])),height=500,scrolling=False)
        with right: st.components.v1.html(svg_floorplan(json.loads(labels[y]['placements_json']),room['length'],room['width'],room.get('openings',[])),height=500,scrolling=False)
    st.caption('Visual comparison helps review alternatives; only the saved measured floor plan is used for geometric validation.')
