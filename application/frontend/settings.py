from __future__ import annotations
from html import escape
from application.frontend.common import *

def _model_size(value):
    value=int(value or 0)
    if value>=1024**3:return f'{value/1024**3:.2f} GB'
    if value>=1024**2:return f'{value/1024**2:.1f} MB'
    if value>=1024:return f'{value/1024:.1f} KB'
    return f'{value} bytes'

def _model_card(name,purpose,status,last_run):
    dependency_text=', '.join(f'{key} {value}' for key,value in status.get('dependencies',{}).items()) or 'Not checked'
    weights='Present' if status.get('weights_present') else 'Missing'
    path=escape(str(status.get('storage_path','See diagnostics')))
    result='Not run this app session'
    if last_run:
        result=f"{last_run.get('state')} · {last_run.get('device')} · {last_run.get('seconds')} s"
    ready=bool(status.get('ready'))
    st.markdown(
        f"<div class='model-row'><div><strong>{escape(name)}</strong><span>{escape(purpose)} · {escape(str(status.get('detail','')))}</span>"
        f"<span>Dependencies: {escape(dependency_text)} · Weights: {weights} · Size: {_model_size(status.get('size_bytes',0))}</span>"
        f"<code>{path}</code><span>Latest inference: {escape(result)}</span></div>"
        f"<i class='availability {'ready' if ready else ''}'>{escape(str(status.get('state','UNKNOWN')).upper())}</i></div>",
        unsafe_allow_html=True,
    )

def page_settings():
    header('SYSTEM','Model Setup & local settings','Review local model requirements and F: storage before choosing any optional installation. Nothing downloads automatically.')
    r=MANAGER.resources(); disk=shutil.disk_usage(ROOT.drive+'\\'); free=disk.free/1024**3
    from application.models.availability import vision_model_status, diffusion_model_status
    from application.backend.furniture_manager import extraction_status
    section_title('Model availability')
    model_rows=[
        ('SegFormer B0','Room segmentation overlay and class masks',vision_model_status('segmentation'),'room segmentation'),
        ('MiDaS / DPT-Hybrid','Relative depth visualization (not metric distance)',vision_model_status('depth'),'relative depth estimation'),
        ('U2Net + rembg','Transparent furniture foreground extraction',extraction_status(),'furniture foreground extraction'),
        ('Stable Diffusion 1.5 inpainting','Optional generative refinement',diffusion_model_status(),'Stable Diffusion 1.5 inpainting'),
    ]
    for name,purpose,status,task in model_rows:
        _model_card(name,purpose,status,MANAGER.last_run(task))
    ollama=ollama_status()
    ollama_names=[item.get('name','') for item in (ollama or [])]
    selected_llm=next((name for name in ollama_names if name.startswith('qwen3:1.7b')),None)
    llm_status={'ready':bool(selected_llm),'state':'Installed · not used for room facts' if selected_llm else ('Not installed' if ollama is not None else 'Service unavailable'),'detail':'Ollama is not connected to project descriptions or room analysis. Project summaries use saved project fields only.','dependencies':{'Ollama service':'running' if ollama is not None else 'unavailable'},'weights_present':bool(selected_llm),'storage_path':str(ROOT/'ai_models/ollama'),'size_bytes':0}
    _model_card('Ollama · local service status','Not used to produce project facts, room analysis, or layout claims',llm_status,None)

    section_title('Compute status','LIVE DIAGNOSTICS')
    cards=st.columns(3)
    for col,value,label in zip(cards,(r['torch'],f"{r['gpu_free_gb']} / {r['gpu_total_gb']} GB",f"{r['ram_available_gb'] or '—'} GB"),('PYTORCH RUNTIME','FREE / TOTAL VRAM','AVAILABLE SYSTEM RAM')):
        with col: st.markdown(f'<div class="metric"><strong>{value}</strong><span>{label}</span></div>',unsafe_allow_html=True)
    if r['cuda']: st.success('CUDA is available to PyTorch. Inference still requires each model’s local files and adequate memory.')
    else: st.info('CPU inference mode · the current PyTorch runtime cannot use CUDA.')

    section_title('Storage configuration','LOCAL · F:')
    left,right=st.columns(2,gap='large')
    with left:
        st.markdown(f"<div class='storage-block'><span>PROJECT WORKSPACE</span><code>{ROOT}</code><span>DATABASE</span><code>{ROOT/'storage/database/respace.sqlite3'}</code><span>AI CACHE</span><code>{CACHE}</code><span>FREE PROJECT DRIVE SPACE</span><strong>{free:.1f} GB</strong></div>",unsafe_allow_html=True)
    with right:
        st.markdown('<div class="quiet-note"><div class="eyebrow">PRIVACY</div>Room photos, furniture images, projects and generated outputs stay on this device. Model downloads are never started automatically.</div>',unsafe_allow_html=True)
        st.caption('The launch script routes Streamlit, Hugging Face, Torch, pip and temporary files to F:.')
    with st.expander('AI model setup instructions',expanded=True):
        st.markdown('''Model installation is optional. The installer checks available F: space, requires you to type `YES`, and downloads only the model you select. Review model licenses and read `documentation/MODEL_SETUP.md` first.''')
        a,b=st.columns(2)
        with a: st.code('.\\environment\\Scripts\\python.exe scripts\\install_model.py --model segmentation\n.\\environment\\Scripts\\python.exe scripts\\install_model.py --model depth')
        with b: st.code('.\\environment\\Scripts\\python.exe scripts\\install_model.py --model background-removal\n.\\environment\\Scripts\\python.exe -m pip install "rembg[cpu]>=2.0.60"\n.\\environment\\Scripts\\python.exe scripts\\install_model.py --model diffusion')
        st.caption('Every model download asks you to type YES, checks F: free space first, and stays on local storage. CUDA is only used when the installed PyTorch build supports it and sufficient VRAM is available.')
    with st.expander('Hardware and package diagnostics'):
        if st.button('Run system diagnostics',icon=':material/monitor_heart:'):
            import subprocess
            out=subprocess.run([sys.executable,str(ROOT/'scripts/diagnose.py')],capture_output=True,text=True,cwd=ROOT); st.code(out.stdout+out.stderr)
        else: st.caption('Diagnostics include Python/package versions, CUDA availability, RAM, free F: storage, Ollama and checkpoint paths.')
    with st.expander('Ready-to-open demonstration project'):
        from application.demo_data import DEMO_PROJECT_ID, reset_demo_data
        demo=store.get_project(DEMO_PROJECT_ID)
        if demo:
            st.markdown(f"**{demo['name']}** · {len(demo['furniture'])} room furniture items · {len(demo['layouts'])} saved layouts · {len(demo['generations'])} visual studies")
            st.caption('The demo is stored in the same local database and uses locally saved photographs. Resetting it clears only this marked demo room; its reusable demo catalog and your other projects remain.')
            confirm=st.checkbox('Confirm: reset the demo room, layouts and visual studies',key='confirm_demo_reset')
            if st.button('Recreate demonstration project',type='primary',disabled=not confirm,icon=':material/restart_alt:',key='reset_demo_project'):
                restored=reset_demo_data()
                if restored:
                    st.session_state.active_project_id=restored; st.session_state.project_id=restored; st.session_state.clearance=.45
                    st.session_state.pending_notice='The demonstration project was recreated from its local source photos and catalog.'
                    navigate_to('Room Setup')
                else:
                    st.error('The demo could not be recreated because a required local photo is missing. Your other projects were not changed.')
        else:
            st.info('The demo catalog is unavailable. Run scripts\\download_demo_assets.py to restore open-licensed local photos, then restart ReSpaceAI.')
