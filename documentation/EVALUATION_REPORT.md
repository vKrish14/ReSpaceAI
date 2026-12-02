# ReSpaceAI evaluation report

Updated 25 November 2026.

## Product evaluation

Project persistence, reusable furniture associations, room metadata and photo views, measured rectangular geometry, opening records, seeded layout generation, saved-layout revalidation, SVG export, and saved-output history are implemented. The app's AI claims are grounded in actual model records or user-entered data; SegFormer labels regions rather than object instances, and MiDaS depth is relative.

The room-planning workflow is usable through Streamlit routes, but the final transformation objective is not yet met. No tested image passed strict automatic floor calibration, so the current visual gates correctly prevent a catalog-grounded room composite. Actual diffusion runs on real room photos have been completed, but the clutter-removal result was rejected and the localized floor edit was not a whole-room redesign. The generated examples on the homepage are illustrative static imagery.

The source-code audit found no jar/label product-generation workflow. Such dimensions and acceptance criteria do not apply to ReSpaceAI.

## Verification evidence

- Full automated suite and compilation: **46 tests passed** after the inventory-precedence correction; see `DEVELOPMENT_STATUS.md`.
- `scripts/verify_demo.py` verifies demo seeding, furniture-library associations, persisted layouts, deletion safety, and the uncalibrated-visual block.
- A 15-route AppTest sweep rendered all destinations without application exceptions. This verifies route execution only; it is not human interaction or visual browser review.
- Local app health endpoint on port 8501 returned `ok`.
- Actual CPU model inference and reviewed image quality are detailed in `MODEL_AUDIT.md` and `assets/visual_validation/results/diffusion-run-record.json`.
- The Codex embedded browser was used to inspect Visual Studio Steps 6 and 7 at the available narrow split-pane width. The page visibly blocks uncalibrated output and reports zero current or historical visuals. Full control-by-control and viewport sign-off remain outstanding.

## Readiness assessment

**Core project and measured layout planning:** operational. **Room-analysis models:** locally operational with stated semantic/relative limits. **Actual room-photo diffusion:** operational for selected image-editing trials, with mixed quality. **Complete room transformation:** not accepted as ready until a suitable image passes calibration and a real furniture-grounded result passes visual review.
