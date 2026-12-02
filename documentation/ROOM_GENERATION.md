# Room image generation status

Updated 25 November 2026.

## What runs in ReSpaceAI

Visual Studio can generate directly from the current room photograph, the selected style and palette, and user-written instructions. This does not depend on floor calibration, a measured layout, or catalog cutouts. Generated candidates remain separate from saved project studies until the user reviews and saves one. Geometry-validated planning and the Pillow placement reference are separate workflows.

The in-app model is the locally installed Stable Diffusion 1.5 inpainting checkpoint. It runs at a 512 × 512 canvas, with a room photo mask that excludes detected windows and openings and protects the lower image edge. The final output is restored to the source dimensions. The current machine has 16.93 GB RAM and an RTX 3050 Ti with 4 GB VRAM, but its Torch installation is CPU-only; moving this run to CUDA would require a working CUDA build and does not guarantee better composition.

## Actual image evidence

Source: `assets/rooms/2078df19-b9b4-50c9-8dec-f100e6329e69/demo-room.jpg` (960 × 720).

| Candidate | Run | Visual review |
| --- | --- | --- |
| `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-91-a5522d76.jpg` | Generated through Visual Studio after objective consolidation; local SD 1.5, CPU, seed 91, 20 steps, 105.66 seconds; 75 prompt tokens, 43.84% mask coverage, 30.61% changed pixels; 960 × 720 output | Verified in the restarted live application beside the original, with review and download controls. Same useful Scandinavian concept with some visible chair and small-object artifacts. |
| `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-91-92b4b662.jpg` | Generated through Visual Studio in the live Streamlit application; local SD 1.5, CPU, seed 91, 20 steps, 103.26 seconds; 512 × 512 model canvas, 960 × 720 output | Appeared beside the original photo in the live UI with review checkbox and download control. Same general concept as the reviewed CLI candidate below, with visible small-object geometry artifacts. It was not auto-saved to the database. |
| `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-91-ad572812.jpg` | Local SD 1.5, CPU, seed 91, 20 steps, 120.12 seconds; 43.84% mask coverage, 29.12% changed pixels; 960 × 720 output | Coherent Scandinavian sofa/rug/chair concept, original windows retained, bottom edge clean. Some small furniture geometry is distorted. Useful as an in-app concept candidate; not polished enough to call production quality. |
| `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-107-bed179a2.jpg` | Local SD 1.5, CPU, seed 107, 24 steps, 135.35 seconds; 43.84% mask coverage; 960 × 720 output | Rejected: severe wall/radiator and furniture hallucinations. |
| `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-91-620cae08.jpg` | Local SD 1.5, CPU, seed 91, 20 steps, 117.34 seconds; 49.39% mask coverage; 960 × 720 output | Rejected: white bottom strip and several distorted objects. |
| `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-imagegen-quality-reference.png` | Generated with the Codex ImageGen tool from the same room photo | High-quality photorealistic benchmark with consistent furniture and lighting. This image was generated outside the Streamlit application and is not evidence that the app's local model reached this quality. |
| `assets/generated/room-check-pexels-7027999/room-design-imagegen-quality-reference.png` | Codex ImageGen benchmark from the second actual room photo | Coherent Scandinavian redesign with the original ceiling fan and wood door layout preserved. Generated outside the app. |

Second-photo validation used `assets/visual_validation/calibration-room-pexels-7027999.jpg`. Local SD 1.5 ran on CPU for 107.04 seconds at a 512 × 512 canvas, then restored the 5472 × 3648 source dimensions. It changed 36.72% of source pixels and retained both doors, but hallucinated distorted furniture, a television and a plant cluster; this run is rejected. Its output and report are retained under `assets/generated/room-check-pexels-7027999/` as failure evidence. The higher-quality ImageGen benchmark from the same input is separate and is not an application output.

The local run report at `assets/generated/2078df19-b9b4-50c9-8dec-f100e6329e69/room-design-91-report.json` records model, prompt, seed, runtime, output size, mask coverage and changed-pixel rate for the latest CLI seed-91 attempt.

## Release assessment

- **Verified:** direct room-photo diffusion runs end to end on the existing project without floor calibration or compositing.
- **Verified:** image output is reviewable before saving, can be downloaded, and style prompts are kept within the checkpoint's 77-token text window.
- **Partially verified:** a local generated candidate is visually coherent enough for a concept study, with residual object-shape artifacts.
- **Not met:** polished, consistently high-quality SaaS image generation. SD 1.5 on this CPU-only environment is slow and seed-sensitive. A good one-off benchmark made with Codex ImageGen is a separate tool, not an application provider.
- **Not met:** metric furniture placement from a generated image. Visual generation is not a geometry result; exact-photo calibration, inventory geometry, clearances and validated layouts remain separate evidence.

Repeat a real local run with:

```powershell
environment\Scripts\python.exe scripts\verify_room_design_generation.py --project 2078df19-b9b4-50c9-8dec-f100e6329e69 --seed 91 --steps 20
```

Do not interpret a process exit code or changed-pixel count as a visual-quality acceptance. Review the image before saving it into the project.
