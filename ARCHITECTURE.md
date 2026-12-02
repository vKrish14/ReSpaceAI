# Architecture

## Application layers

ReSpaceAI is a local Streamlit application. `application/app.py` owns startup, design tokens, route selection, and the focused studio navigation. Page modules in `application/frontend/` provide the room, design, and technical presentation flows. Pydantic schemas validate structured records; `application/database/store.py` persists project metadata in SQLite; photos, masks, plans, and image outputs stay under project-scoped local asset folders.

## Room-to-layout path

1. A project records a room photograph, measured length/width, wall openings, furniture dimensions, quantity, and a design objective.
2. Pillow loads RGB images. Optional vision adapters use Transformers image processors and already-installed checkpoints for SegFormer B0 semantic segmentation or Intel DPT-Hybrid MiDaS relative depth. These outputs describe the photograph; they do not determine physical room geometry.
3. The deterministic layout engine represents the measured room as `[0,L] × [0,W]`, furniture as centered oriented rectangles, and openings as simplified rectangular keep-out zones.
4. A seeded randomized search proposes 0°/90° placements, then checks room boundaries, opening zones, rectangle intersection using the separating-axis theorem, and pairwise minimum edge distance. Candidates that pass are ranked by the selected weighted planning score.
5. `application/backend/floor_calibration.py` reuses or runs the actual SegFormer floor-class mask, applies morphological cleanup, finds the dominant floor region, and conservatively proposes four corners from its supported convex boundary. A current MiDaS relative-depth map can supply supplementary floor/wall separation evidence but is never interpreted as metric depth. The candidate homography uses the saved room length/width, is checked for convexity, invertibility, reprojection and interior-point stability, and is cached by the exact source-photo SHA-256 and room dimensions. High-confidence results are saved automatically; uncertain proposals require an on-photo visual review/drag correction, and insufficient or frame-cropped floor evidence is reported as unavailable. Calibration metadata carries source identity, image/room dimensions, method, confidence, correction state and timestamp. The visual pipeline still requires verified furniture cutouts and a current geometry-validated layout before Pillow creates a perspective-mapped 2D planning composite. It remains a visual aid, not geometric proof or a photorealistic renderer. SVG exports represent saved measured plans.
6. SQLite keeps projects, rooms, furniture, layouts, generations, favourites, and event metadata; image assets remain local and reopenable.

## Optional model execution

Segmentation, depth estimation, furniture background removal, and diffusion refinement are local adapters. Ollama is diagnostic only and is not used to generate project facts. They do not download weights automatically. `ModelManager` serializes neural tasks, records per-session outcome/device/duration, checks available resources, clears memory between tasks, retries once on CPU after a CUDA out-of-memory error, and translates memory failures into actionable errors. SegFormer B0, Intel DPT-Hybrid MiDaS, rembg/U2Net and the SD 1.5 FP16 inpainting checkpoint are present on F: and have completed local inference. SegFormer output is semantic pixel labeling, not instance-level object detection; MiDaS depth is relative, not metric. Room-photo diffusion trials are recorded separately from a successful furniture transformation: quality review rejected clutter removal, and the localized floor edit was not a whole-room redesign.

## Trust boundaries

Geometry validation is the authority for layout feasibility. Image composites and diffusion images are visual aids and cannot establish measurements, accessibility, or building-code compliance. Monocular depth is relative. Door/window keep-out regions and pairwise clearance are simplified planning constraints, not architectural simulation.
