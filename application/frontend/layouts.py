from __future__ import annotations
from application.frontend.common import *
from collections import Counter


def _saved_layout_problem(placements, furniture, length, width, openings, clearance):
    expected = {item['id']: item for item in furniture}
    counts = Counter(row.get('id') for row in placements)
    if set(counts) != set(expected) or any(counts.get(item_id, 0) != int(item['quantity']) for item_id, item in expected.items()):
        return 'The saved placements do not match the current project inventory.'
    for row in placements:
        item = expected[row['id']]
        if any(abs(float(row.get(key, 0)) - float(item.get(key, 0))) > .001 for key in ('width', 'depth', 'height')):
            return f"{item['name']} dimensions changed after this layout was saved."
    errors = validate(placements, length, width, openings, clearance)
    return '; '.join(errors) if errors else None

def page_layouts():
    p=active()
    if not p:return
    room=json.loads(p['room_json'] or '{}'); L=float(room.get('length',0)); W=float(room.get('width',0)); openings=room.get('openings',[]); items=p['furniture']
    header('PLANNING WORKSPACE','Layout Studio','Explore measured furniture arrangements, inspect clearances and edit coordinates before saving.')
    workflow_steps('Layout Studio')
    if not L or not W or not p['image_path']:
        st.markdown('<div class="quiet-empty"><div class="eyebrow">ROOM SETUP NEEDED</div><p>Add a room photograph and measured dimensions before generating arrangements.</p></div>',unsafe_allow_html=True)
        if st.button('Open Room Setup',type='primary',icon=':material/meeting_room:'): st.session_state.page='Room Setup'; st.rerun()
        return
    if not items:
        st.markdown('<div class="quiet-empty"><div class="eyebrow">FURNITURE NEEDED</div><p>Add measured pieces from your collection to plan their placement.</p></div>',unsafe_allow_html=True)
        if st.button('Open Furniture & Inventory',type='primary',icon=':material/chair:'): st.session_state.page='Furniture Library'; st.rerun()
        return
    inventory_errors=furniture_validation_errors(items)
    if inventory_errors:
        st.error('Update the project inventory before generating layouts: '+' '.join(inventory_errors))
        if st.button('Review Furniture & Inventory',type='primary',icon=':material/chair:'): st.session_state.page='Furniture Library'; st.rerun()
        return
    room_a,room_b,room_c=st.columns([1,1,2]); room_a.metric('ROOM LENGTH',f'{L:g} m'); room_b.metric('ROOM WIDTH',f'{W:g} m'); room_c.markdown(f"<div class='model-note'>Planning with {len(items)} furniture entries · {len(openings)} openings · {p['objective']}</div>",unsafe_allow_html=True)
    with st.expander('Generation settings',expanded=False):
        a,b,c=st.columns([1,1,1]); clearance=a.slider('Clear path target · m',.3,1.2,float(st.session_state.get('clearance',.65)),.05); st.session_state.clearance=clearance; seed=b.number_input('Reproducible seed',0,2**31-1,41,1); count=c.select_slider('Alternatives',options=[3,4,5],value=4)
    if st.button('Generate feasible arrangements',type='primary',icon=':material/auto_awesome:'):
        with st.spinner('Exploring measured positions and validating clearance…'):
            candidates=generate(items,L,W,openings,clearance,int(seed),int(count),objective=p['objective'])
            ids=[]
            for ix,placements in enumerate(candidates):
                errors=validate(placements,L,W,openings,clearance)
                if not errors:
                    value=score(placements,L,W,p['objective'],clearance); reason=score_explanation(placements,L,W,p['objective'],value)
                    ids.append(store.save_layout(p['id'],int(seed)+ix,value,reason,placements))
            st.session_state['layout_ids_'+p['id']]=ids
            st.session_state['selected_layout_id_'+p['id']]=ids[0] if ids else None
            st.session_state['layout_count_msg_'+p['id']]=f"Found {len(ids)} distinct feasible arrangement(s)." if len(ids)<int(count) else ''
        st.rerun()
    p=store.get_project(p['id'])
    ids=st.session_state.get('layout_ids_'+p['id'],[])
    records={r['id']:r for r in p['layouts']}
    clearance=float(st.session_state.get('clearance',.65))
    stale_layouts=[]
    valid_saved=[]
    for saved in p['layouts']:
        saved_placements=json.loads(saved['placements_json'])
        problem=_saved_layout_problem(saved_placements,items,L,W,openings,clearance)
        if problem: stale_layouts.append((saved,problem))
        else: valid_saved.append(saved['id'])
    new_valid=[]
    for candidate_id in ids:
        candidate=next((layout for layout in p['layouts'] if layout['id']==candidate_id),None)
        if candidate and not _saved_layout_problem(json.loads(candidate['placements_json']),items,L,W,openings,clearance): new_valid.append(candidate_id)
    options=list(dict.fromkeys(new_valid+valid_saved))
    if stale_layouts:
        st.info(f"{len(stale_layouts)} saved layout(s) are hidden because room measurements, openings, or inventory changed. Regenerate to review the current project.")
    if not options:
        st.markdown('<div class="quiet-empty">No saved layout currently matches the room and furniture inventory. Generate new arrangements to create geometry-validated plans.</div>',unsafe_allow_html=True); return
    notice=st.session_state.pop('layout_count_msg_'+p['id'],'')
    if notice: st.info(notice)
    score_values={ident:score(json.loads(records[ident]['placements_json']),L,W,p['objective'],clearance) for ident in options}
    labels={ident:f"{('New' if ident in ids else 'Saved')} option · current heuristic {score_values[ident]:.1f}/100 · seed {records[ident]['seed']}" for ident in options}
    preferred=next((r['id'] for r in p['layouts'] if r.get('favourite')),options[0])
    default_id=st.session_state.get('selected_layout_id_'+p['id'],preferred); index=options.index(default_id) if default_id in options else 0
    selected_id=st.selectbox('Layout alternative',options,index=index,format_func=lambda ident:labels[ident],label_visibility='collapsed')
    record=records[selected_id]; placements=json.loads(record['placements_json']); validation=validate(placements,L,W,openings,float(st.session_state.get('clearance',.65))); current_score=score_values[selected_id]
    canvas,tools=st.columns([1.55,.85],gap='large')
    with canvas:
        st.markdown('<div class="image-caption">TOP-DOWN FLOOR PLAN · METRES</div>',unsafe_allow_html=True)
        st.components.v1.html(svg_floorplan(placements,L,W,openings,float(st.session_state.get('clearance',.65))),height=620,scrolling=False)
        st.markdown('<div class="floorplan-legend"><span><i class="furniture-key"></i> Furniture footprint</span><span><i class="clearance-key"></i> Clearance target</span><span><i class="door-key"></i> Door</span><span><i class="window-key"></i> Window</span></div>',unsafe_allow_html=True)
    with tools:
        st.markdown('<div class="eyebrow">ARRANGEMENT REVIEW</div>',unsafe_allow_html=True)
        st.markdown(f"<div class='layout-score'>{current_score:.0f}<small>/100</small></div><div class='smallnote'>CURRENT PLANNING HEURISTIC · {p['objective'].upper()}</div>",unsafe_allow_html=True)
        if validation: st.error('Needs adjustment · '+'; '.join(validation))
        else: st.success('Passes measured geometry checks')
        st.caption(score_explanation(placements,L,W,p['objective'],current_score))
        fav=bool(record['favourite']); aa,bb=st.columns(2)
        if aa.button('Saved' if fav else 'Save design',key='favlayout_'+selected_id,icon=':material/bookmark:'): store.toggle_favourite('layouts',selected_id); st.rerun()
        aa.download_button('Export SVG',svg_floorplan(placements,L,W,openings,float(st.session_state.get('clearance',.65))),file_name=f'respace-{selected_id[:8]}.svg',mime='image/svg+xml',key='layout_export_'+selected_id)
        if bb.button('Use in Visual Studio',key='choose_'+selected_id,icon=':material/arrow_forward:'): st.session_state.selected_layout=(selected_id,placements); st.session_state.page='Visual Studio'; st.rerun()
        section_title('Edit placement','METRES · 90° ROTATION')
        with st.form('edit_'+selected_id):
            edited=[]
            for j,item in enumerate(placements):
                st.markdown(f"<div class='opening-row-title'>{item['name']}</div>",unsafe_allow_html=True)
                x,y,z=st.columns([1,1,.8]); xx=x.number_input('X',0.,L,float(item['x']),.05,key=f'{selected_id}{j}x'); yy=y.number_input('Y',0.,W,float(item['y']),.05,key=f'{selected_id}{j}y'); rot=z.selectbox('Rotation',[0,90],index=1 if item.get('rotation')==90 else 0,key=f'{selected_id}{j}r')
                edited.append({**item,'x':xx,'y':yy,'rotation':rot})
            save=st.form_submit_button('Validate and save edits',type='primary',icon=':material/check:')
        if save:
            errors=validate(edited,L,W,openings,float(st.session_state.get('clearance',.65)))
            if errors: st.error('Not saved: '+'; '.join(errors))
            else:
                value=score(edited,L,W,p['objective'],float(st.session_state.get('clearance',.65))); reason=score_explanation(edited,L,W,p['objective'],value)
                new_id=store.save_layout(p['id'],record['seed'],value,reason,edited); st.session_state['selected_layout_id_'+p['id']]=new_id; st.session_state['layout_ids_'+p['id']]=[]; st.session_state.pending_notice='Edited arrangement validated and saved.'; st.rerun()
