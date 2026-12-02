# Technical Decisions

## 2026-11-24

1. **Streamlit for the local UI.** Installed in the environment; supports a complete local workflow and custom CSS without a separate frontend build.
2. **SQLite plus filesystem assets.** Local, durable, no service dependency, and suitable for a single-user desktop app.
3. **Pillow and SVG for visualization.** Already installed and well suited to local image processing and interactive SVG floor plans embedded in the UI.
4. **SciPy-free deterministic core geometry (SciPy remains optional).** Exact rectangle geometry and seeded sampling avoid fragile optimizer dependencies and can validate every proposed placement.
5. **CPU-first model policy.** Installed Torch is CPU-only despite the NVIDIA GPU. Do not infer CUDA support from the driver. All model adapters are lazy and sequential.
6. **No model downloads at startup.** Optional installation is explicit, estimates F: space and requires confirmation. The current F: environment has local SegFormer, MiDaS, U2Net and SD 1.5 FP16 weights; presence and successful inference are reported separately.
7. **Explicitly separate compositing from diffusion.** A Pillow composite is a planning reference, not a neural generation. Local SD 1.5 inference is operational on CPU for inpainting, but room transformation remains gated on calibration, current geometry, cutouts and visual review.
8. **Local cache configuration scoped to app.** Launch scripts set F: paths for current process; avoid changing machine-wide TEMP/PIP settings as a side effect.
9. **Conservative layout validity.** Door/window zones and configurable clearances are hard constraints; if no valid candidate exists, report that instead of drawing a falsely validated layout.
