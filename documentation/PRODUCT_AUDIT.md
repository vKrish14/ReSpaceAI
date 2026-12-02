# Product re-audit

Updated 25 November 2026. This audit is based on source inspection, database-backed checks, local inference evidence, a 15-route Streamlit render sweep, and a Codex embedded-browser inspection of Steps 6/7. Full manual interaction with every control remains outstanding.

## Disposition

| Area | Decision | Verified status |
| --- | --- | --- |
| Projects and active-room context | Keep | Project CRUD, active selection and SQLite persistence exist. Project removal has a confirmation step and cleans project-scoped records/assets while retaining reusable library items. |
| Room setup and room photos | Fix | Room dimensions, opening validation and photo persistence work. Multi-photo projects previously always used the first photo; Room Setup now lets the user choose the primary photo used by analysis and Visual Studio without deleting other views. |
| Room analysis | Keep | Local SegFormer and relative-depth adapters are integrated. Results are bound to the source photo; model readiness is separated from successful inference. Segmentation is semantic labeling, not object-instance detection. |
| Furniture Library and project inventory | Keep | Library records are copied into room projects; project quantity/dimension edits and association removal are independent of the source library item. |
| Layout Studio | Keep | Arrangements use entered dimensions and current inventory, with bounds, collision, opening and clearance checks. Saved plans are revalidated against current inputs before being treated as current. |
| Design Preferences | Keep | Preferences and the project summary derive from saved project data. The summary does not invent photo facts. |
| Visual Studio / calibration | Fix | Photo-specific floor-plane checks and geometry gates prevent unsupported corners. Tested real photos have not supplied a complete supported calibration, so this path correctly reports unavailable rather than creating a result. |
| Reference composite | Keep with limits | Requires calibration, validated layout, current inventory and transparent furniture assets. It is a 2D placement reference and should not be presented as photorealistic. |
| Diffusion refinement | Keep with limits | Local FP16 SD 1.5 inference works on CPU for inpainting. One tested clutter-removal output failed visual review; a floor-material patch was acceptable only as a localized edit. No successful room redesign is claimed. |
| Jar/label generation | Not applicable | No jar, packaging, product-label or product-variation workflow exists in the source code. No dimensions or generated product outputs are applicable. |
| Homepage examples | Keep, labeled illustrative | Showcase photographs are static illustrative examples; they are not generated from the active project. Metrics are database-derived. |
| Ollama diagnostics | Keep under Settings only | It is not called to produce room facts or design decisions. It is an optional service-status diagnostic, not part of normal room workflow. |

## Verified workflow checks

- The new primary-room-photo selection was exercised through Streamlit AppTest. The selected path persisted after reopening the project, and the full saved-view list remained intact.
- AppTest rendered all 15 destinations without application exceptions using an isolated test project. Visual Studio reached its real local calibration check; it did not manufacture a successful result.
- Automated tests cover furniture associations, layout invalidation, photo/calibration signatures, export dimensions, source preservation, model status and project persistence. Current counts and commands are in `DEVELOPMENT_STATUS.md`.
- The demo verifier confirms the visual-generation gate rejects an uncalibrated photograph.

## Remaining acceptance gaps

- No tested room photograph has passed strict four-corner calibration and no catalog-grounded, geometry-validated furniture transformation has been visually accepted.
- Eight local model-based photo trials have still not yielded supported four-corner calibration. UI controls have not all been clicked in a live desktop browser; route rendering and focused Step 6/7 inspection do not equal a complete interaction audit.
- The app can preserve and compare successful outputs, but acceptance of final results remains user-reviewed; the current diffusion model can produce visible artifacts.

## Removed or simplified

- No jar/label functionality was added; it does not fit ReSpaceAI's interior-design product scope.
- Model installation remains explicit and local; no model or image result is synthesized to make an unavailable stage appear successful.
- Multiple room views now have an explicit primary selection instead of silently forcing the first saved image into downstream stages.
