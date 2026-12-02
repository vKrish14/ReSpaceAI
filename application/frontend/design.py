from __future__ import annotations
from html import escape
import hashlib
from application.frontend.common import *


def _saved_details_brief(project):
    """Summarize saved project fields only; do not infer unseen room features."""
    room = json.loads(project.get('room_json') or '{}')
    room_type = (project.get('room_type') or '').strip()
    name = (project.get('name') or '').strip()
    dimensions = [room.get(key) for key in ('length', 'width', 'ceiling_height')]
    inventory = project.get('furniture') or []
    palette = json.loads(project.get('palette_json') or '[]')
    instruction = (project.get('instruction') or '').strip()

    lines = ['This summary uses saved project details only; it does not interpret the room photograph.']
    if name:
        lines.append(f'Project: {name}.')
    if room_type:
        lines.append(f'Room type: {room_type}.')
    if dimensions[0] and dimensions[1]:
        measurement = f'{float(dimensions[0]):g} × {float(dimensions[1]):g} m'
        if dimensions[2]:
            measurement += f' · ceiling {float(dimensions[2]):g} m'
        lines.append(f'Saved room measurements: {measurement}.')
    if inventory:
        pieces = ', '.join(
            f'{int(item.get("quantity") or 1)} × {item.get("name") or item.get("category") or "Unnamed item"}'
            for item in inventory
        )
        lines.append(f'Project inventory: {pieces}.')
    else:
        lines.append('Project inventory: no furniture has been added.')
    if project.get('style'):
        lines.append(f'Selected style: {project["style"]}.')
    if project.get('objective'):
        lines.append(f'Layout objective: {project["objective"]}.')
    if palette:
        lines.append('Saved colour direction: ' + ', '.join(map(str, palette)) + '.')
    if instruction:
        lines.append('Additional direction: ' + instruction)
    return '\n\n'.join(lines)


def _summary_fingerprint(project):
    fields={key:project.get(key) for key in ('name','room_type','room_json','style','objective','instruction','palette_json')}
    fields['furniture']=[{key:item.get(key) for key in ('id','name','category','quantity','width','depth','height')} for item in project.get('furniture',[])]
    packed=json.dumps(fields,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    return hashlib.sha256(packed.encode('utf-8')).hexdigest()

def page_preferences():
    p=active()
    if not p:return
    header('DESIGN DIRECTION','Choose the feeling','Set a visual direction and a practical layout priority. Geometry checks remain independent of style preferences.')
    workflow_steps('Design Preferences')
    styles=['Minimalist','Scandinavian','Modern','Contemporary','Industrial','Luxury','Traditional']
    descriptions={'Minimalist':'Quiet forms, clear surfaces','Scandinavian':'Light woods, soft texture','Modern':'Simple geometry, tonal contrast','Contemporary':'Balanced, warm materials','Industrial':'Honest finishes, dark accents','Luxury':'Layered materials, tailored detail','Traditional':'Classic forms, rich texture'}
    section_title('Interior style',p.get('style','Contemporary').upper())
    style=st.pills('Interior style',options=styles,default=p.get('style','Contemporary'),label_visibility='collapsed')
    cards=st.columns(min(4,len(styles)))
    for i,label in enumerate(styles):
        with cards[i%len(cards)]: st.markdown(f"<div class='style-note {'selected' if label==style else ''}'><strong>{label}</strong><span>{descriptions[label]}</span></div>",unsafe_allow_html=True)
    st.markdown('<div class="section-gap"></div>',unsafe_allow_html=True)
    with st.form('preferences'):
        a,b=st.columns(2,gap='large')
        with a:
            section_title('Layout priority')
            objective=st.selectbox('Choose a planning objective',['Maximize open space','Improve furniture accessibility','Preserve walking paths','Improve visual balance','Conversation-oriented arrangement','Maximize usable space'],index=['Maximize open space','Improve furniture accessibility','Preserve walking paths','Improve visual balance','Conversation-oriented arrangement','Maximize usable space'].index(p['objective']) if p['objective'] in ['Maximize open space','Improve furniture accessibility','Preserve walking paths','Improve visual balance','Conversation-oriented arrangement','Maximize usable space'] else 2)
            clearance=st.slider('Preferred clear path · m',.3,1.5,float(st.session_state.get('clearance',.65)),.05,help='A planning target, not a building-code guarantee.')
            accessible=st.checkbox('Prioritize accessible furniture approaches',value='accessibility' in p['objective'].lower())
        with b:
            section_title('Colour direction')
            palette_options=['Warm white','Sand','Stone','Natural oak','Walnut','Muted sage','Forest green','Terracotta','Charcoal','Soft blue']
            try: current_palette=json.loads(p.get('palette_json','[]'))
            except Exception: current_palette=[]
            palette=st.multiselect('Choose up to four colours or materials',palette_options,default=[x for x in current_palette if x in palette_options],max_selections=4)
            instruction=st.text_area('Additional direction',p['instruction'],placeholder='Keep the room light, use natural materials and preserve the path to the window.')
        submitted=st.form_submit_button('Save design direction',type='primary',icon=':material/save:')
        if submitted:
            objective='Improve furniture accessibility' if accessible else objective
            store.update_project(p['id'],style=style or p.get('style','Contemporary'),objective=objective,instruction=instruction,palette_json=json.dumps(palette)); st.session_state.clearance=clearance; st.session_state.pending_notice='Design direction saved.'; st.rerun()
    if st.button('Build summary from saved details',icon=':material/description:'):
        st.session_state['design_brief_'+p['id']]={'fingerprint':_summary_fingerprint(p),'text':_saved_details_brief(p)}
    brief=st.session_state.get('design_brief_'+p['id'])
    if isinstance(brief,dict) and brief.get('fingerprint')==_summary_fingerprint(p):
        st.markdown('<div class="quiet-note"><div class="eyebrow">SAVED PROJECT SUMMARY</div>'+escape(brief['text']).replace(chr(10), '<br>')+'</div>',unsafe_allow_html=True)
    elif brief:
        st.info('Project details changed after this summary was built. Rebuild it to show the current saved information.')
    st.caption('This summary lists project data you entered. It does not claim to detect features from the room photo.')
