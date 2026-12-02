from __future__ import annotations
import importlib.util
import sys
from pathlib import Path

import streamlit as st

from application.config import ROOT
from application.models.model_manager import MANAGER
from application.models.ollama_client import ollama_status


def _stage(title, purpose, source, method, result, why, status='CORE'):
    with st.expander(f'{title}  ·  {status}'):
        a, b = st.columns(2, gap='large')
        with a:
            st.markdown(f"**Purpose**  {purpose}\n\n**Input**  {source}\n\n**Method**  {method}")
        with b:
            st.markdown(f"**Output**  {result}\n\n**Why it matters**  {why}")


def _architecture_diagram():
    rows = [
        [('01','Room photo + user inputs','Photo, measured room size, openings, objective','INPUT'),('02','Image preprocessing','RGB conversion and checkpoint processor','CORE'),('03','Semantic segmentation','SegFormer B0 labels and masks','OPTIONAL MODEL'),('04','Relative depth','DPT-Hybrid / MiDaS depth-like map','OPTIONAL MODEL')],
        [('05','Furniture inventory','User/library pieces with measured footprints','INPUT'),('06','Room geometry','Rectangle in metres and opening zones','CORE DATA'),('07','Layout generation','Seeded randomized position/rotation search','CORE'),('08','Collision + clearance','SAT overlap and pairwise distance checks','VALIDATION')],
        [('09','Layout scoring','Objective-weighted ranking of valid layouts','CORE'),('10','Extraction + composite','Optional U2Net cutout; Pillow reference composite','OPTIONAL + CORE'),('11','Diffusion refinement','Local SD 1.5 inpainting, if configured','OPTIONAL MODEL'),('12','Outputs + persistence','SVG plan, image studies, SQLite project records','OUTPUT')],
    ]
    row_html=[]
    for row in rows:
        nodes=[]
        for number,title,copy,badge in row:
            nodes.append(f"<div class='method-node'><div class='method-node-top'><span>{number}</span><em>{badge}</em></div><strong>{title}</strong><p>{copy}</p></div>")
        row_html.append("<div class='method-flow-row'>"+"<div class='method-link' aria-hidden='true'>→</div>".join(nodes)+"</div>")
    st.markdown(
        "<div class='method-diagram'><div class='method-diagram-label'>ROOM TRANSFORMATION PIPELINE <span>CORE PROCESSING · OPTIONAL LOCAL MODELS · USER INPUTS · VALIDATION · STORAGE</span></div>"+
        "<div class='method-row-label'>01—04 · PHOTO UNDERSTANDING</div>"+row_html[0]+
        "<div class='method-row-label'>05—09 · MEASURED SPATIAL PLANNING</div>"+row_html[1]+
        "<div class='method-row-label'>10—12 · VISUALIZATION AND DELIVERY</div>"+row_html[2]+
        "<div class='method-join' aria-hidden='true'>Room photo + validated layout feed the visual preview</div><div class='method-storage'><span aria-hidden='true'>F:</span><div><strong>Project persistence</strong><small>SQLite stores structured room, inventory, layout and generation records. Original photos, masks, plans and visual outputs stay in local project asset folders.</small></div><em>LOCAL STORAGE</em></div></div>",
        unsafe_allow_html=True,
    )

def _technology_table():
    def has(package):
        try: return importlib.util.find_spec(package) is not None
        except (ImportError, ValueError): return False
    from application.models.availability import vision_model_status,diffusion_model_status
    from application.backend.furniture_manager import extraction_status
    seg=vision_model_status('segmentation'); depth=vision_model_status('depth')
    diffusion=diffusion_model_status(); extraction=extraction_status()
    torch_state=MANAGER.resources()
    ollama=ollama_status()
    rows=[
        ('Python',sys.version.split()[0],'Application runtime','Installed'),
        ('Streamlit',has('streamlit'),'UI and session workflow','Installed' if has('streamlit') else 'Missing'),
        ('Pydantic',has('pydantic'),'Input and persistence schemas','Installed' if has('pydantic') else 'Missing'),
        ('PyTorch',torch_state.get('torch'),'Optional neural inference','CUDA available' if torch_state.get('cuda') else 'CPU only'),
        ('Transformers',has('transformers'),'SegFormer and DPT/MiDaS adapters','Installed' if has('transformers') else 'Missing'),
        ('SegFormer B0',seg['ready'],'ADE20K semantic segmentation checkpoint',seg['state']),
        ('MiDaS / DPT-Hybrid',depth['ready'],'Monocular relative depth adapter',depth['state']),
        ('Pillow',has('PIL'),'Image loading, masks, compositing, and export','Installed' if has('PIL') else 'Missing'),
        ('NumPy',has('numpy'),'Segmentation mask arrays','Installed' if has('numpy') else 'Missing'),
        ('SQLite',has('sqlite3'),'Local structured persistence','Python standard library'),
        ('Diffusers + Accelerate',diffusion['ready'],'Optional local SD 1.5 inpainting adapter',diffusion['state']),
        ('Ollama',ollama is not None,'Optional local design-brief generation','Service reachable' if ollama is not None else 'Not reachable'),
        ('OpenCV',has('cv2'),'Not used by the current implementation','Not used'),
        ('SciPy',has('scipy'),'Not used by the current implementation','Not used'),
        ('rembg / U2Net',extraction['ready'],'Optional furniture photo cutout',extraction['state']),
    ]
    st.table([{'Technology':name,'Detected':str(detected),'Role in ReSpaceAI':role,'Current status':status} for name,detected,role,status in rows])


def page_methodology():
    st.markdown("<div class='eyebrow'>RESPACEAI · TECHNICAL PRESENTATION</div><h1 class='method-title'>Inside the intelligence of ReSpaceAI</h1><p class='method-intro'>ReSpaceAI combines computer vision, spatial reasoning, deterministic geometric optimization and local generative image processing to help users understand and redesign interior spaces.</p>",unsafe_allow_html=True)
    tabs=st.tabs(['Overview','Architecture','Computer Vision','Algorithms','Math Foundations','Evaluation'])

    with tabs[0]:
        st.markdown("<div class='method-lead'><span>FROM PHOTOGRAPH TO PLAN</span><h2>Separate what a room looks like from what will fit inside it.</h2><p>Image models can add visual context. Measured geometry makes layout feasibility explicit. ReSpaceAI keeps those jobs separate: deterministic checks decide whether an arrangement fits, while image processing helps people preview the result.</p></div>",unsafe_allow_html=True)
        _architecture_diagram()
        st.markdown("<div class='method-footnote'>Neural stages are opt-in and use locally installed checkpoints. Current machine status is shown in the technology reference; no model is downloaded automatically.</div>",unsafe_allow_html=True)

    with tabs[1]:
        st.markdown("<div class='method-lead'><span>ARCHITECTURE · END TO END</span><h2>One measured scene, distinct vision and geometry stages.</h2><p>Open a stage for its purpose, input, method, output, and role in the application. Optional models are identified explicitly.</p></div>",unsafe_allow_html=True)
        _architecture_diagram()
        left,right=st.columns(2,gap='large')
        stages_left=[
            ('Room photograph and user inputs','Start a project with a room photo and room metadata.','Image file, room length and width, wall openings, furniture records and design objective.','Streamlit forms save project and room values through the SQLite store.','Project-scoped photo and structured room/inventory records.','Provides the visual reference and measured constraints.'),
            ('Image preprocessing','Prepare the image for the requested vision task.','Uploaded room photograph.','Pillow converts images to RGB. SegFormerImageProcessor or AutoImageProcessor prepares model tensors using the checkpoint processor.','Model-ready input tensors; original image dimensions retained for output resizing.','Keeps model input handling aligned with the selected checkpoint.'),
            ('Semantic segmentation','Identify selected semantic regions in the room image.','Room photo and optional requested class list.','SegFormer B0 fine-tuned on ADE20K; logits are bilinearly resized to the source image then argmax assigns a class per pixel.','Overlay and masks only for selected classes present in the checkpoint label map.','Adds image-level context; it does not supply measured room geometry.' ,'OPTIONAL · LOCAL WEIGHTS'),
            ('Relative depth estimation','Estimate relative near/far structure from one image.','Room photograph.','Intel DPT-Hybrid MiDaS adapter; predicted depth is bicubically resized and min-max mapped to 8-bit.','Grayscale relative-depth map.','Can help inspect scene structure; values are not physical distances.','OPTIONAL · LOCAL WEIGHTS'),
            ('Furniture inventory','Represent user-owned or library furniture.','Furniture image, width, depth, quantity, and descriptive metadata.','Stored records; optional rembg/U2Net adapter extracts an RGBA foreground when installed.','Dimensions and source/cutout asset paths.','Supplies real measured footprints to layout planning.','CUTOUT MODEL OPTIONAL'),
            ('Room geometry representation','Build a simple planning boundary.','Positive room length and width in metres, plus openings by wall, offset and span.','Axis-aligned rectangle [0,L] × [0,W] and rectangular opening keep-out zones.','Measured room rectangle and opening constraints.','Creates the frame used by geometric validation.','CORE'),
        ]
        stages_right=[
            ('Candidate layout generation','Explore multiple feasible placements reproducibly.','Furniture footprints, room dimensions, openings, clearance, seed and requested count.','Seeded Python random search. Items are sorted by area; each gets up to 80 placement attempts per candidate, with 0°/90° rotations when dimensions differ by more than 0.08 m.','Unique candidate placements; search stops at count or 1,400 candidate attempts.','Makes alternatives repeatable for a fixed input and seed.','CORE · HEURISTIC SEARCH'),
            ('Collision and clearance validation','Reject placements that violate spatial constraints.','Oriented furniture rectangles and measured room/opening geometry.','Corner-in-room checks; separating-axis rectangle overlap; edge distance for clearance; rectangular opening keep-outs. Default wall margin is 0.05 m.','Human-readable boundary, overlap, opening, or minimum-clearance errors.','Prevents invalid plans from being presented as feasible.','CORE GEOMETRY'),
            ('Layout scoring and ranking','Order valid alternatives for the selected objective.','Validated placements, room area, pairwise distances, furniture categories/dimensions and objective.','Weighted combination of open floor area, center balance, pairwise spacing and category-role proximity; objective changes the weights.','Bounded 0–100 planning heuristic and ranked alternatives.','Helps compare trade-offs; it is not a building-code or ergonomic rating.','CORE HEURISTIC'),
            ('Furniture extraction and compositing','Create a reference preview over the room photograph.','Room photo, furniture placements and furniture source/cutout images.','Pillow maps measured centers to an approximate image plane, resizes cutouts, adds a soft shadow and composites by alpha.','Saved reference-composite image.','Shows a visual arrangement without treating it as architectural rendering.','COMPOSITING CORE · EXTRACTION OPTIONAL'),
            ('Optional diffusion refinement','Generate a local image alternative in a limited floor region.','Room photo, placements, style/instruction, seed and local SD 1.5 inpainting checkpoint.','Masks placement-adjacent floor regions on a 512 px canvas, runs local inpainting, then composites the furniture references again.','Separate saved diffusion image, only when packages and weights are available.','Adds generative visual exploration; it does not validate geometry.','OPTIONAL · NOT AVAILABLE HERE'),
            ('Final output and persistence','Keep plans and visual work attached to a project.','Room, inventory, validated layouts, source photos, masks and generated images.','SQLite stores structured records; project assets are written to local asset directories. SVG is used for floor-plan export.','Reopenable project with saved layouts, history, images and exports.','Keeps the design workflow auditable and local.','CORE · LOCAL'),
        ]
        for container,items in ((left,stages_left),(right,stages_right)):
            with container:
                for item in items: _stage(*item)

    with tabs[2]:
        st.markdown("<div class='method-lead'><span>COMPUTER VISION</span><h2>Pixel labels and relative depth describe the photograph, not the measured room.</h2><p>These optional vision adapters run only when their dependencies and local weights are already present.</p></div>",unsafe_allow_html=True)
        st.subheader('Image representation and preprocessing')
        st.markdown('Uploaded room photos are loaded with Pillow and converted to RGB. The chosen Hugging Face image processor prepares the model tensor and handles checkpoint-specific resize/normalization. Segmentation logits are resized back to the source image dimensions before the class argmax is computed. The app stores the source photo separately from generated masks and overlays.')
        st.subheader('Semantic segmentation')
        st.markdown('SegFormer B0 produces per-class pixel scores. The app selects class IDs from the checkpoint’s `id2label` mapping and writes masks only for the configured labels that actually exist there (the default list includes floor, wall, ceiling, bed, sofa, chair, table, cabinet, windowpane and door). This is not a guarantee that each class is reliably detected in every photograph.')
        st.latex(r'\operatorname{IoU} = \frac{TP}{TP + FP + FN}')
        st.latex(r'\operatorname{Dice} = \frac{2TP}{2TP + FP + FN}')
        st.markdown('**TP** = correctly labeled pixels for a class; **FP** = pixels predicted as that class but labeled otherwise; **FN** = ground-truth pixels of the class that the model missed. IoU measures intersection over union; Dice is an overlap score that weights the intersection twice. These formulas are evaluation measures only: ReSpaceAI does not currently compute them because no annotated segmentation test set is included.')
        st.subheader('Monocular depth')
        st.markdown('The optional Intel DPT-Hybrid MiDaS adapter predicts a single-image depth-like map. The output is resized to the input dimensions and min-max normalized for display. It is relative image structure, not calibrated metres and not a replacement for user-entered room measurements.')
        st.subheader('Technology and availability')
        _technology_table()

    with tabs[3]:
        st.markdown("<div class='method-lead'><span>ALGORITHMS</span><h2>Feasibility is computed before visual styling.</h2><p>The core layout engine uses a bounded, seeded randomized search and exact checks for rectangular footprints.</p></div>",unsafe_allow_html=True)
        st.subheader('Room coordinates and rotated furniture')
        st.markdown('The room is a rectangle with length **L** and width **W**, in metres. Furniture uses its center `(cx, cy)`, width `w`, depth `d`, and rotation `θ`. The four local corners are rotated around the center before boundary and overlap checks.')
        st.latex(r'x\prime = c_x + x\cos\theta - y\sin\theta,\qquad y\prime = c_y + x\sin\theta + y\cos\theta')
        st.subheader('Collision and clearance')
        st.markdown('For two oriented rectangles, the separating-axis theorem tests the normals from both rectangles’ edges. If their projected intervals are disjoint on any tested axis, they do not overlap. Otherwise they intersect. For non-overlapping rectangles, the implementation computes the shortest vertex-to-edge distance in both directions and checks that it meets the requested clearance.')
        st.latex(r'\exists\,\mathbf{u}\in A_a\cup A_b:\;\max(\mathbf{p}_a\cdot\mathbf{u})\leq\min(\mathbf{p}_b\cdot\mathbf{u})\;\;\text{or}\;\;\max(\mathbf{p}_b\cdot\mathbf{u})\leq\min(\mathbf{p}_a\cdot\mathbf{u})')
        st.markdown('`Aₐ` and `Aᵦ` are the two rectangles’ edge-normal axes; `pₐ`, `pᵦ` are their corner sets. At least one separated axis means no overlap. When there is no overlap, feasibility also requires `d(Aₐ,Aᵦ) ≥ c`, where `c` is the requested pairwise clearance. Openings are simplified rectangular keep-out zones (door depth defaults to 0.8 m; other opening zones use 0.15 m).')
        st.subheader('Candidate search')
        st.markdown('The engine expands quantities into individual pieces, sorts pieces by descending footprint area, then samples center coordinates from the remaining room range using a seeded pseudo-random generator. It attempts rotations of 0° and 90° for non-square pieces. A candidate is kept only when boundaries, openings, overlap and pairwise clearance checks all pass. A signature set filters duplicates. This bounded heuristic search does not guarantee a global optimum or find every feasible layout.')
        st.subheader('Image compositing and generative refinement')
        st.markdown('**Reference composite:** Pillow places scaled furniture images on an approximate image plane from normalized measured centers, applies a blurred alpha shadow, then composites the layers. Brightness and a small seed-based color tint vary the preview. This is a deterministic compositing aid, not a physically calibrated render.\n\n**Optional diffusion:** the adapter resizes a working canvas to 512×512, creates blurred rounded masks near placement positions, and invokes a local `StableDiffusionInpaintPipeline` for 18 steps at guidance scale 6.5. The actual furniture references are composited over the result again. Diffusion is a separate optional image-generation stage and does not provide geometric proof.')

    with tabs[4]:
        st.markdown("<div class='method-lead'><span>MATHEMATICAL FOUNDATIONS</span><h2>A compact view of the implemented planning score.</h2><p>These terms describe the current layout engine; they are engineering heuristics chosen for ranking, not learned predictions.</p></div>",unsafe_allow_html=True)
        st.markdown('### Open floor fraction')
        st.latex(r'F=\max\!\left(0,\,1-\frac{\sum_i w_i d_i}{LW}\right)')
        st.markdown('`wᵢ dᵢ` is the unrotated footprint area of item *i*; `L W` is measured room area. `F` is clamped at zero and rewards arrangements that leave more plan area unoccupied. The implementation does not subtract openings from room area.')
        st.markdown('### Center balance')
        st.latex(r'B=\frac{1}{1+\frac{1}{\max(1,n)}\sum_i\left(|x_i-L/2|+|y_i-W/2|\right)}')
        st.markdown('`(xᵢ,yᵢ)` are furniture centers, `n` is the number of placements, and `L/2,W/2` is the room center. This uses Manhattan distance in metres and favors arrangements whose centers are nearer the room center.')
        st.markdown('### Pairwise circulation proxy')
        st.latex(r'C=\min\!\left(1,\,\frac{\overline{d}_{pair}}{\max(c,0.1)}\right)')
        st.markdown('`d̄_pair` is the mean shortest distance between each pair of furniture rectangles; with fewer than two items the target clearance `c` is used. `c` is the configured clearance in metres. This is a pairwise-spacing proxy; it does **not** prove a continuous accessible route.')
        st.markdown('### Objective-weighted score')
        st.markdown('The current value is `100 × (αX + βB + γC + δG)`, rounded to one decimal. `X = F` for the first four objectives and `X = 1 − F` for **Usable**. `G` is the average proximity fit for category-role pairs (sofa/seat to coffee table, sofa to side table, seat to lamp, desk to office chair, and bed to bedside table); target distances use their recorded dimensions plus a role-specific gap. Each fit is `max(0, 1 − |measured center distance − target| / max(target, 0.25 m))`. If no role pair exists, G defaults to 0.5. These are dimension-based ranking heuristics, not human-validated ergonomics. The configured objective selects weights:')
        st.table([
            {'Objective match':'Default / open space','α open floor':'0.62','β balance':'0.18','γ circulation':'0.12','δ role proximity':'0.08'},
            {'Objective match':'Access / walking / clearance','α open floor':'0.38','β balance':'0.14','γ circulation':'0.28','δ role proximity':'0.20'},
            {'Objective match':'Conversation','α open floor':'0.30','β balance':'0.18','γ circulation':'0.17','δ role proximity':'0.35'},
            {'Objective match':'Balance','α open floor':'0.36','β balance':'0.38','γ circulation':'0.14','δ role proximity':'0.12'},
            {'Objective match':'Usable','α open floor':'0.62 × (1 − F)','β balance':'0.18','γ circulation':'0.08','δ role proximity':'0.12'},
        ])
        st.markdown('For the **Usable** objective, the first weighted term is occupancy `1 − F` (the other objectives use open-floor fraction `F`). All weights sum to one. Saved plans are rescored using the current heuristic for display. A higher score is the engine’s preference under that selected heuristic; it is not an objective measure of design quality, code compliance, or accessibility.')

    with tabs[5]:
        st.markdown("<div class='method-lead'><span>EVALUATION</span><h2>Report what can be measured, and mark what still needs data.</h2><p>Current results cover deterministic geometry and runtime on this machine. Model-quality claims require model weights, representative inputs and ground truth.</p></div>",unsafe_allow_html=True)
        report_path=ROOT/'benchmarks/layout_benchmark.json'
        report={}
        if report_path.is_file():
            try:
                import json
                report=json.loads(report_path.read_text(encoding='utf-8'))
            except (OSError,ValueError): pass
        if report:
            a,b,c=st.columns(3)
            a.metric('Valid alternatives',f"{report.get('valid_layouts',0)} / requested 5")
            b.metric('Eight-item search',f"{report.get('seconds',0):.3f} s")
            c.metric('Validation status','All valid' if report.get('all_valid') else 'Review required')
            st.caption('Recorded seeded benchmark: eight furniture items in a 7 m × 5 m room, seed 2026. This is one CPU run, not a general performance guarantee.')
        st.markdown('### Evaluation status')
        st.markdown('**Measured in the repository:** automated geometry and persistence tests; fixed-seed repeatability; candidate generation time and valid result count in `benchmarks/layout_benchmark.json`; genuine CPU SegFormer, DPT-Hybrid and U2Net inference on the supplied room/furniture photos; and an isolated end-to-end workflow with layout validation, composite saving and reopen verification. The latest suite contains 26 passing tests.\n\n**Supported but needs an evaluation dataset:** collision, boundary, opening and clearance violation counts across held-out room/furniture cases; layout repeatability is tested for a fixed seed, while diversity is only deduplicated and is not yet quantified; segmentation IoU/Dice against pixel annotations; image quality review with a documented rubric.\n\n**Not measured here:** segmentation/depth accuracy, model inference latency, peak model memory, GPU throughput, and diffusion quality. PyTorch is CPU-only in the current runtime. Stable Diffusion dependencies/weights and Ollama are absent.\n\n**Future evaluation:** publish a fixed benchmark set with room and furniture annotations, define success and diversity measures before tuning the scoring weights, and log image-processing time plus per-stage inference latency and peak RAM/VRAM on each supported hardware profile.')


def page_about():
    st.markdown("<div class='eyebrow'>THE DESIGN STUDIO</div><h1 class='method-title'>About ReSpaceAI</h1><p class='method-intro'>A local-first interior planning workspace for understanding a room, testing measured layouts, and exploring visual possibilities.</p>",unsafe_allow_html=True)
    st.markdown("<div class='method-lead'><span>DESIGN WITH WHAT YOU HAVE</span><h2>From the room in front of you to a plan you can evaluate.</h2><p>ReSpaceAI brings room photographs, measured dimensions, existing furniture and layout alternatives into one project. Geometry and image-making remain separate so a beautiful preview never substitutes for a valid measured plan.</p></div>",unsafe_allow_html=True)
    a,b=st.columns(2,gap='large')
    with a:
        st.subheader('A considered design workflow')
        st.markdown('Start with your room. Record its dimensions and openings, add furniture you own, choose a design direction, generate checked alternatives, and save the plans and visual studies you want to revisit.')
    with b:
        st.subheader('Local by design')
        st.markdown('Project records and images stay on this device. Optional vision and generative models run only when compatible local software and weights are available. The application does not silently download models or send room images to a hosted inference service.')
    if st.button('Open Studio →',type='primary',key='methodology_open_studio'): navigate_to('Overview')

