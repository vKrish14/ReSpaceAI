# ReSpace AI Implementation Plan

## Environment assessment (24 November 2026)

- Windows, Python 3.13.0, 16 GB system RAM.
- NVIDIA GeForce RTX 3050 Ti Laptop GPU, 4 GB VRAM; driver 610.62 is visible to `nvidia-smi`.
- Installed PyTorch is `2.6.0+cpu`; `torch.cuda.is_available()` is false. SegFormer, DPT-Hybrid and U2Net have since been installed and tested using CPU inference. The detected GPU is not used by this Torch build.
- Python 3.13.0, Streamlit 1.66, Transformers 5.12.1, Pillow 13, NumPy 2.5.5, rembg 2.0.87, ONNX Runtime 1.27, Diffusers 0.43.0, and Accelerate 1.16.0 are available in the current F: app environment (the environment shares the existing base Python packages to avoid duplicating the multi-GB Torch install).
- Ollama is not installed; no local LLM weights exist. Stable Diffusion 1.5 FP16 weights are installed locally; CPU smoke and two real room-photo inference runs are recorded separately from transformation quality acceptance.
- F: had about 53.7 GB free after installing SegFormer (45.4 MB), DPT-Hybrid (489.7 MB), and U2Net (176 MB). Model/cache paths are on F:. No downloads run during startup.
- The machine has 15.8 GB RAM and a 4 GB RTX 3050 Ti. Inference is sequential, lazy, CPU-capable and retries on CPU after a CUDA out-of-memory error.

## 1. Product architecture

Single-user local application using Streamlit for the responsive studio UI, SQLite for structured metadata, and project-relative asset storage for images and generated outputs. Backend modules isolate project persistence, room analysis, furniture processing, deterministic geometry, local model management, and compositing. No paid API or hosted inference is part of the execution path.

## 2. UI architecture and page structure

Premium warm-neutral Streamlit shell with persistent navigation: Overview, Projects, Furniture, Studio, and Settings. The studio follows a practical sequence: room setup, room analysis, inventory, preferences, candidate layouts/floor plan, and visual generation/history. Large image previews and clear model availability states take precedence over technical detail.

## 3. AI model selection and justification

- Segmentation: `nvidia/segformer-b0-finetuned-ade-512-512`, lazy-load via Transformers; inspect its actual label map and offer class selection. CPU default. No unsupported doors/windows claims.
- Depth: optional Transformers MiDaS small, lazy-loaded locally, with relative-depth caveat.
- Background removal: optional `rembg`/U2Net installation and local weights. Until installed, preserve the source photo and provide a transparent status; never represent a heuristic as AI extraction.
- Language: project summaries are generated from saved project fields only. Ollama is currently absent and not connected to project responses.
- Image generation: optional local SD 1.5 inpainting is operational on CPU, and the app distinguishes it from the Pillow reference composite. A complete room transformation remains gated on exact-photo floor calibration, current measured layout/inventory, transparent assets and visual quality review. Do not download weights automatically or pretend a composite is diffusion output.

## 4. Model storage and cache configuration

Project-local `.env` and launch scripts point HF, Torch, pip and Ollama storage to F:. `F:\AI_Cache` is the cache root; weights live in the corresponding `ai_models` subfolders. TEMP/TMP are set for the app process by the launcher to `F:\AI_Cache\tmp`. No persistent machine-wide environment mutation is required. Diagnostics check disk capacity before model installation.

## 5. Computer vision pipeline

Validate and persist JPG/JPEG/PNG/WEBP uploads; create thumbnails; optional SegFormer semantic segmentation, selected-class masks and overlay; optional MiDaS relative-depth map. Keep originals. Show unavailable model status and allow dimension/opening correction independently of CV. Furniture photos are retained; optional local foreground extraction generates a distinct asset.

## 6. Furniture layout algorithm

Represent a rectangular calibrated room in metres, openings as wall intervals, and furniture as rectangular footprints. Generate seeded randomized orientations/positions; use exact rotated-rectangle collision and boundary checks, configured wall clearance, door/window keep-out zones, and pairwise path clearance. Score feasible candidates for preference fit, free area, and balance; deduplicate distinct placements and return 3–5 only if that many valid solutions exist. Never label invalid candidates feasible. Persist seed and validation details. Drag/rotate UI edits revalidate before save.

## 7. Image-generation architecture

The geometry-validated layout is the source of placement truth. The Pillow compositor scales extracted furniture cutouts through an exact-photo, user-reviewed floor homography derived from entered room dimensions; it does not use relative depth as metric geometry. Optional local inpainting refines masked regions sequentially. Compositing and diffusion are identified separately; neither promises architectural exactness.

## 8. GPU and RAM management

Central model manager serializes heavy tasks, tracks available CUDA/RAM, loads lazily, frees model references and CUDA cache between tasks, catches OOM, and records duration. CPU is the current supported execution path. GPU use is disabled unless CUDA is detected and free VRAM passes a configurable threshold; never overlap model inference.

## 9. Database architecture

SQLite with foreign keys and project UUIDs. Tables cover projects, room views/openings, furniture inventories/items, layout alternatives, generations/favourites and event history. Binary assets remain under `assets/` with relative paths. Project deletion removes associated asset directories after database cascade.

## 10. Module dependencies

Core runtime: Python 3.11–3.13, Streamlit, Pillow, Pydantic, SciPy, NumPy. Optional local AI: PyTorch (CUDA build only when supported), Transformers, Diffusers, Accelerate, rembg, Ollama. SQLite is built in. Optional test dependencies: pytest. Requirements separate core and AI extras; Python 3.13 compatibility must be checked before optional installation.

## 11. Testing strategy

Unit tests for geometry, openings, generation determinism/feasibility, ranking, schemas, storage persistence and cleanup, image transforms, model-manager serialization/fallback, and diagnostics. Integration tests use real local weights only when installed and explicitly opt in. No network-backed or mock outputs are displayed as production results. System diagnostic and benchmark scripts report missing runtime/model dependencies.

## 12. Performance benchmarks

Record model load time, inference time, peak VRAM/RAM and full workflow duration. Initial acceptance targets: project/dashboard <2 s, layout candidates <2 s for 10 items/100 attempts, image preprocessing <3 s for a 12 MP image on this CPU. Segmentation, depth and diffusion have no claimed latency until measured with actual local weights.

## 13. Risks and limitations

Current CPU-only Torch prevents CUDA inference, but genuine local segmentation, relative depth, furniture cutout extraction and SD 1.5 inpainting have been verified on CPU. Ollama is not installed and is not needed for project facts. No complete room transformation has yet passed calibration and quality review. Monocular depth is relative. Rectangular-room layout assumes user-entered dimensions and simplified openings. 2D geometry cannot guarantee real-world construction clearances. Perspective compositing is approximate, and diffusion may alter furniture identity/architecture. The latest F: free-space measurement is in `scripts/diagnose.py`; installers check capacity before an explicit download.

## 14. Implementation sequence

1. Establish F: directories and cache configuration.
2. Build schemas, SQLite repository and asset management.
3. Implement deterministic layout generation/validation/ranking.
4. Implement optional model manager, room CV and furniture extraction.
5. Implement compositor and optional diffusion/Ollama adapters.
6. Build premium Streamlit dashboard and guided studio, floor-plan editing, compare and history.
7. Add diagnostics, benchmark scripts, automated tests and setup documentation.
8. Run automated tests and the explicit local-model end-to-end verifier when compatible local weights are installed; report unavailable model-dependent steps honestly.

## 15. Definition of Done

The local app creates/reopens projects, saves rooms, measurements, openings, reusable furniture inventories and photos, generates reproducible feasible layouts, supports revalidation after edits, saves outputs/favourites and history, and has a guided workflow. SegFormer, DPT-Hybrid, U2Net and SD 1.5 perform local CPU inference. Diffusion has not yet produced an accepted furniture-grounded room redesign; Ollama is not installed and is not used for project facts. Calibration rejects unsupported boundaries. Read `DEVELOPMENT_STATUS.md` for the current evidence and unfinished acceptance criteria.
