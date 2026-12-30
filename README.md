# Tiny Render

**A small deterministic CPU rasterizer for programmatic 3D animation, written in [Blood](https://github.com/anomalyco/blood).**

Tiny Render turns evaluated triangle meshes, cameras and basic materials into frames without a GPU, editor or game engine. The default *Studio* preset is deliberately soft: ambient and directional fills, local contact occlusion, no projected shadow map. Python adapters handle mesh packing, image conversion and parallel jobs; pixels are drawn by the native Blood executable.

## Tiny Render in action

![Native Tiny Render scene, rasterized on the CPU](examples/native-demo.gif)

A deterministic procedural scene rendered by Tiny Render itself. Reproduce it using the smoke test in Quick start.

## Example animation workflow

https://github.com/user-attachments/assets/4948a537-b87a-4886-981a-a8838d57a2b9

**Doze andares e uma casquinha** — an 81-second illustrative short showing the kind of visual storytelling a code-driven workflow can support. It was rendered with a **different backend (ModernGL/llvmpipe)**, not Tiny Render, and is not a renderer output or benchmark. [Original 720 × 1280 MP4](examples/elevador-privativo.mp4) · [Animated preview](examples/elevador-privativo-preview.gif). The inline player uses a smaller viewing copy.

## Features

- Perspective and orthographic cameras, depth-buffer visibility and near/far clipping.
- Per-corner normals, basic roughness/metalness and diffuse Studio lighting.
- A native procedural animation demo and a binary mesh input format (RBS).
- Static color/depth caching for batches with unchanged camera, lighting and geometry.
- Deterministic frames; optional projected-shadow and adaptive shadow preview modes.
- NumPy/Pillow adapters for evaluated geometry, with ordered PNG output, frame hashes and provenance.

A compact CPU renderer, not a full PBR path tracer. No transparency/refraction, texture sampling, GI, motion blur, rigging or antialiasing. Geometry and animation evaluation happen upstream. Tested on Linux x86-64; other platforms are unverified.

## Quick start

Requirements: Blood **0.0.23** (with its matching standard library), Clang, Python 3.12, NumPy, Pillow, FFmpeg and ffprobe. Use the [official Blood release](https://github.com/anomalyco/blood/releases/tag/v0.0.23); its Linux x86-64 archive can be checked against release SHA-256 `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`. Extract it locally rather than installing system-wide.

```sh
git clone https://github.com/renanliberato/tiny-render.git
cd tiny-render
python -m pip install numpy Pillow
bash build-studio.sh /absolute/path/to/blood "$PWD/target/render-blood"
bash smoke.sh "$PWD/target/render-blood" "$PWD/target/smoke"
bash benchmark60.sh "$PWD/target/render-blood" "$PWD/target/benchmark60"
```

The smoke test builds a 24-frame native scene twice, compares the pixels, then encodes and decodes a 24 fps H.264 clip. The second script renders 60 genuinely distinct 540 × 960 frames, checks deterministic sequential/parallel output, and encodes a 60 fps clip. Output directories must be new.

```sh
mkdir -p target/native
target/render-blood demo target/native 540 960 60
ffmpeg -framerate 60 -i target/native/%d.ppm -c:v libx264 -pix_fmt yuv420p target/native.mp4
```

## Render evaluated meshes

See [input contract](docs/INPUT.md) for the portable mesh/manifest schema. Supply your own evaluated geometry; Tiny Render does not need Blender installed.

```sh
# One 24 fps sequence with ordered PNGs and checkpoint-friendly provenance.
python render_studio.py --bin target/render-blood --input ./evaluated \
  --out target/frames --width 540 --height 960 --workers 4
ffmpeg -framerate 24 -i target/frames/%06d.png -c:v libx264 -pix_fmt yuv420p target/frames.mp4

# Direct conversion from a frame range, selecting a light preset.
python bridge.py --bin target/render-blood --input ./evaluated \
  --out target/stills --start 0 --frames 24 --preset studio
python batch.py --bin target/render-blood --input ./evaluated \
  --out target/batch --frames 24 --workers 4
```

The Studio sequence adapter currently requires a 24 fps evaluated source manifest. The native demo supports other frame counts and playback can be encoded at the desired cadence. Distinguish **render throughput** from encoded playback rate.

## Measured performance

CPU-only Linux measurements at 540 × 960, Blood 0.0.23 / Clang 19.1.7. These are historical samples, not guaranteed performance or standardized hardware benchmarks. All timings include the stages named; no GPU involved.

| Workload | Frames | NPZ → PNG / output | Throughput |
| --- | ---: | --- | ---: |
| Native procedural demo (PPM, 4 workers) | 60 | 0.575 s | 104.3 fps |
| Native demo + H.264 encoding | 60 | 1.076 s | 55.8 fps |
| Evaluated mechanical animation, 63,688 triangles (PPM, 4 workers) | 60 | 1.046 s | 57.4 fps |
| Same animation (PNG, 4 workers) | 60 | 1.587 s | 37.8 fps |
| Evaluated animated character, 325,298 triangles (PNG, 4 workers) | 36 | 3.11 s | 11.6 fps |

The heavier sample was compared against VTK EGL/SSAO on the **same evaluated geometry and camera** in sequential CPU runs. Tiny Render took 3.11 s from NPZ to PNG versus 11.00 s for VTK. The shared Blender export took 58.03 s; H.264 mux was 0.43 / 0.58 s respectively. Full totals were 61.57 / 69.60 s, so export dominated. VTK and Tiny Render approximate lighting differently; the comparison is not pixel equivalence or a universal speedup, and upstream Blender export is excluded from the other raster figures.

Run `benchmark60.sh` above to measure your own machine. The historical native and evaluated mesh measurements used genuinely evaluated/distinct poses, not interpolation of repeated frames. The 60-frame native run produced 60 distinct PPM hashes.

## Repository layout

| File | Role |
| --- | --- |
| `main.blood` | Native rasterizer, procedural demo and renderer tests |
| `bridge.py` | Convert evaluated NPZ meshes to RBS and render individual frames |
| `batch.py` | Parallel, camera-aware static caching |
| `render_studio.py` | Ordered 24 fps frame sequence and provenance |
| `build-studio.sh` | Pinned compiler checks, tests and build |
| `smoke.sh`, `benchmark60.sh` | Reproducible native smoke test and throughput measurement |

No license has been specified in this repository.
