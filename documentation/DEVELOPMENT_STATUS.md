# ReSpaceAI development status

Updated 25 November 2026. This file describes the current verified state; earlier contradictory installation reports have been removed.

## Working product workflows

- Local Streamlit application with persistent SQLite room projects, primary room photo, measured room dimensions/openings, notes and design preferences. Projects reopen from the database.
- Room photographs and furniture photos are preserved under `F:\ReSpaceAI\assets`. A room can retain multiple views; the user can now choose which saved view is primary for analysis and Visual Studio. Changing the primary view does not remove any saved photo.
- Furniture Library items can be independently associated with projects. Project quantities, dimensions and removal do not alter the original library record.
- Room Analysis can run local SegFormer B0 semantic segmentation and MiDaS/DPT-Hybrid relative depth. These are actual local inference; semantic classes are pixel labels, not instance detections, and depth is not metric.
- Layout Studio creates and persists arrangements from current project furniture and entered measurements, then validates boundaries, collisions, openings and clearance constraints. Layouts that no longer match current project inputs are hidden from current-result views.
- Visual Studio now generates directly from the active room photo and saved style/palette/instructions; it does not require floor calibration or furniture cutouts. A generation is reviewed before the user saves it. This direct SD 1.5 path is distinct from the measured layout and the Pillow placement reference composite.
- The transformation objective is now part of Visual Studio and changes the generation prompt; the duplicate Room Transformation navigation step redirects to Visual Studio for old links.
- Reference-composite sizing now maps each validated layout footprint through the saved room-to-photo homography, sizes against measured width/depth and height, aligns the cutout base to the near footprint edge, and keeps plan rotation in the floor footprint instead of turning an upright product photo sideways.
- Project summary text uses saved user-entered data only. No local LLM is used to invent room facts.
- Model installation does not start automatically. Project data, model weights, generated images, and caches are configured for F: and `F:\AI_Cache`.

## Current image-generation evidence

- Four direct photo-to-photo SD 1.5 inpainting runs were made against the seeded demo photograph. After reducing the mask from 92.12% to 43.84% and protecting the bottom edge, seed 91 produced a coherent 960 × 720 Scandinavian seating concept in 120 seconds on CPU. The windows and room shape are preserved; the accent chair and some small details have visible model artifacts. This is a useful concept, not yet a polished, production-grade render.
- A fifth local run on a second actual room photo completed in 107.04 seconds and was rejected after visual review: the doors remained, but the model produced distorted furniture and unrelated objects. A separate ImageGen edit of that second photo produced a coherent quality benchmark, stored separately from local-model results.
- A separate high-quality ImageGen edit of the same room photo is available at `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-imagegen-quality-reference.png`. It is a quality benchmark generated with the Codex ImageGen tool; the Streamlit app does not call that tool, and the asset is not saved as a local-model generation in SQLite.

- The local SD 1.5 FP16 inpainting pipeline has run on two full room photographs using CPU, Diffusers 0.43.0 and Torch 2.6.0+cpu. Both outputs were restored to source dimensions. A ladder-removal attempt was rejected after visual review because a ghost outline remained. A localized floor continuation was acceptable only as a material edit; it is not a furniture or whole-room redesign.
- No current room photograph tested has passed strict four-corner floor calibration. The project `Visual validation · Pexels 7027999` retains explicitly assumed test dimensions and rejected calibration evidence. The application did not save fabricated corners or promote an unvalidated result. Consequently the demo cannot produce a new valid composite until a suitable photograph is calibrated.
- Removed the four poor historical reference composites from the demo project's generation history and their project-specific `assets/generated` folder. The saved project, source room image, library items, project furniture, and layouts were preserved. The previously tiny-table symptom was caused by uniform “fit inside both dimensions” scaling; a regression test now asserts that a low, wide table uses its measured floor footprint.
- The direct image-generation path is verified, but its local checkpoint does not yet meet the polished SaaS output bar. The acceptance objective of a successful catalog-grounded room transformation is **not met**. A generated visual concept is never described as a metric-validated redesign.
- Jar, label, or other product-packaging generation is not part of this product's source code or workflows; no packaging dimensions are invented.

## Recent correction

Room Setup previously stored multiple uploaded photos but always treated the first view as active. It now displays the active photo and offers a primary-photo selector when multiple saved views exist. The action updates the photo used by downstream analysis and transformation checks while preserving the full photo list. Regression coverage exercises the Streamlit control and database persistence. The muted-text token was also corrected to a WCAG AA contrast level on the app's light surfaces, with a regression test; the active-project selector no longer emits a competing default-value warning. A diagnostic run found direct Python launches were inheriting Windows' C: TEMP/TMP paths; app configuration and the model installer now force process-scoped cache/temp paths to F: without changing machine-wide settings.

The embedded-browser demo exposed clipped room dimensions in the Transformation summary at the narrow Codex pane width. The summary now has a scoped metric-value style with smaller, wrapping values. The post-fix Step 7 review confirmed the 5.6 × 4.8 m values and active-project summary fit in the pane.

The Step 6 and Step 7 screens were reinspected in the Codex embedded browser at the narrow split-pane width. Step 6 shows no current or historical generated results after the four low-quality demo composites were removed; it blocks rendering because the room photo lacks supported floor corners. Step 7 shows the saved project, six room-specific furniture items and four layouts. A stale layout snapshot had overridden the current chair cutout path; Visual Studio now merges current project inventory over saved layout furniture fields while preserving the layout coordinates, with regression coverage. The Amsterdam chair foreground was extracted locally with U2Net into the project asset folder; the source library item and original photograph remain intact. The cutout retains a small paper inventory label on the seat, so it is transparent but not yet a presentation-quality asset.

Decorative Unicode pictographs and star/check glyphs were removed from app UI copy. Quality gates now use the readable text states `PASS`, `BLOCKED`, `READY`, and `NOT VERIFIED`; bookmark icons remain part of Streamlit's icon system.

## Verification

- `environment\Scripts\python.exe -m compileall -q application scripts`: passed.
- `environment\Scripts\python.exe -m pytest application\tests -q`: **50 passed** (including current-inventory precedence over stale layout furniture data, direct visual generation without calibration, distinct transformation prompts, primary room-photo selection/persistence, muted-text contrast, F:-only cache/temp paths and measured-footprint visual scaling).
- `environment\Scripts\python.exe -m unittest application.tests.test_visual_pipeline -v`: **17 passed**, including the long-low-table scaling regression and the uncalibrated-photo refusal.
- `environment\Scripts\python.exe scripts\verify_demo.py` against an isolated F: temporary database: passed; 25 global furniture items, 5 seeded demo associations and 4 distinct valid layouts. It confirms the uncalibrated demo visual is blocked. The verifier now treats missing cutouts as a blocked visual prerequisite rather than a broken furniture/project record. Running against the in-use database was not done because the saved demo has a user-added sixth furniture item and layout changes.
- `environment\Scripts\python.exe scripts\verify_local_models.py`: fresh SegFormer, MiDaS and U2Net inference passed on the local sample images; the measured layout and project persistence passed. The script correctly skipped image compositing because no reviewed photo calibration was supplied.
- `environment\Scripts\python.exe scripts\diagnose.py`: confirmed local checkpoints, recorded two real CPU diffusion image trials, CPU-only Torch, and F:-scoped process paths. Existing unrelated C: user caches were reported and left untouched.
- `http://localhost:8501/_stcore/health`: `ok`.
- AppTest rendered all 15 app destinations with no app exceptions using an isolated project; Visual Studio completed its local calibration status path.
- Interactive Codex embedded-browser walkthrough: opened the saved demo and verified the Room Setup, sidebar navigation and Visual Studio. The local diffusion model generated a room design from the active photo in 103.26 seconds; the result appeared next to the original with review and download controls. The selected 960 × 720 candidate is a coherent concept with minor furniture artifacts and was not auto-saved. A separate high-quality ImageGen reference was saved as a workspace asset.
- The native Windows-browser bridge remains unavailable under its URL policy. The Codex embedded tab is used for Step 6/7 post-patch verification; full browser coverage remains outstanding.
- Eight real room photos were processed or rechecked with local SegFormer and the floor-calibration pipeline: the existing Pexels candidates, two CC BY-SA Wikimedia Commons images, and three newly acquired Pexels images. Every candidate failed a strict boundary-support or frame-clipping check. Actual local evidence and preserved overlays are recorded in `assets/visual_validation/calibration-candidate-results.json` and `assets/visual_validation/results/`.

## Key files

- `application/frontend/rooms.py` — room details and saved-view selection.
- `application/frontend/visual_generation.py` — photo-based generation, review and save flow.
- `application/backend/image_generator.py` — direct room-photo inpainting and separate calibrated layout refinement.
- `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-imagegen-quality-reference.png` — high-quality image benchmark from the same source photo.
- `assets/visual_validation/calibration-candidate-results.json` — rejected real-photo calibration candidates.
- `assets/visual_validation/results/diffusion-run-record.json` — full-photo inference measurements and outputs.
