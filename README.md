# Namma Space

Turn a phone walkthrough video of an indoor space into an interactive 3D web twin: walk it in first person, tag and search points of interest (POIs), and get obstacle-aware walking routes. Built for Techfest 2026-27, Namma Space.

**Live app:** https://arshpreet-svg.github.io/namma-space/?scene=office&nocine
Other scenes: `?scene=classroom`, `?scene=wa1129`, `?scene=rack`, `?scene=fabric`, `?scene=derelict`. Remove `nocine` to play the intro.

## Contents

1. [Project status](#project-status)
2. [How it works](#how-it-works)
3. [Capture SOP](#capture-sop)
4. [Reconstruction pipeline](#reconstruction-pipeline)
5. [Measured results](#measured-results)
6. [Web app: walkthrough, POIs, search, navigation](#web-app)
7. [Scene data format](#scene-data-format)
8. [Run it](#run-it)
9. [Repository map](#repository-map)
10. [Known limits](#known-limits)
11. [Roadmap](#roadmap)
12. [Credits and licences](#credits-and-licences)

## Project status

| Stage | Status |
|---|---|
| Capture SOP (v2) | Written. See `docs/SOP_v2.md`. |
| Reconstruction pipeline (video to mesh, poses, nav grid) | Working offline on an NVIDIA GPU. Lives in the team repo, see [Repository map](#repository-map). |
| Free-roam web viewer (WASD and mouse) | Done. |
| POI labelling and click-to-reveal | Done. |
| Spatial search with jump-to | Done. |
| Desktop navigation (obstacle-aware path, turn-by-turn) | Done. |
| Light and dark mode | Done. |
| In-browser video upload and reconstruction | Not built. Reconstruction needs a GPU backend. |
| AR navigation (bonus) | Not built. An Android capture app exists in source form and has not been built or tested. |

## How it works

```
phone video  ->  keyframes  ->  camera poses + depth (VGGT)
             ->  refinement (consistency filter, loop closure, plane snapping)
             ->  3D surface (mesh.ply) + camera path (poses.json)
             ->  occupancy grid (navgrid.json): observed / predicted / blocked / unknown cells
             ->  semantics + detection  ->  POIs (pois.json)
             ->  web app: walk, search, route
```

Routing runs in the browser. The grid is inflated by the agent radius so routes keep clear of walls and furniture, and A* searches only floor cells. Routes that cross floor the camera never saw are flagged to the user, not hidden.

## Capture SOP

Full text: [`docs/SOP_v2.md`](docs/SOP_v2.md). Summary:

- One phone, 1x main lens, 1080p or 4K at 30 fps, stabilisation on.
- A printed ArUco marker or a 1 m rule at the start point for an independent scale check. Fallback is a 1.35 m chest-height prior.
- One continuous clip of 90 to 150 s per zone: start at the doorway holding still for 3 s, perimeter pass at about 0.5 m/s, side-look sweeps every 2 m, corner orbits, an interior pass seeing each object from at least 3 sides, then return to the start point for loop closure.
- A coverage map after processing marks observed, predicted and unknown cells. Large unknown areas mean re-film that part.
- Round 3 budget per venue zone: capture 5 to 8 min, processing about 10 to 15 min on an RTX 3050, POI check 5 min.

## Reconstruction pipeline

Python, in `pipeline/` and `tools/` of this repository:

- `bench/` reconstruction harness with VGGT, COLMAP and Depth Anything 3 backends, plus TUM benchmark scripts.
- `vortex2/` keyframe selection, refinement, nav grid, semantics, POI export.
- `tools/` scene composition, POI generation and deterministic demo recorders.

A ready-to-run Colab notebook is in [`notebooks/namma_space_colab.ipynb`](notebooks/namma_space_colab.ipynb) ([open in Colab](https://colab.research.google.com/github/arshpreet-svg/namma-space/blob/main/notebooks/namma_space_colab.ipynb)). Command line for a new video is in [`SETUP.md`](SETUP.md). In short: run `bench.harness` on the clip, then `vortex2.refine_run` to write a scene folder, then `vortex2.semantics` and `make_pois.py` for POIs. Needs Python 3.11 and an NVIDIA GPU with 6 GB or more. It does not run on a Mac.

## Measured results

From [`docs/BENCHMARK.md`](docs/BENCHMARK.md). Measured on TUM RGB-D `freiburg1_desk`, 128 sampled frames, RTX 3050 6 GB.

| Configuration | Trajectory error (ATE) | Depth AbsRel | Surface precision at 5 cm |
|---|---|---|---|
| 518 px, 16-frame windows (current default) | 3.10 cm | 0.030 | 0.854 |
| Same plus loop closure | 2.75 cm | 0.030 | 0.846 |
| Previous default (700 px, 8-frame windows) | 8.81 cm | 0.064 | 0.629 |

Context and caveats:

- This is one sequence, so it shows the pipeline is in the range of published systems, not that it beats them. Published figures in the benchmark file were not re-run.
- Completeness is about 49 percent, limited by confidence filters and forward-only coverage.
- A held-out classroom check was poor: 4 chairs and 3 desks found where the room has about 20 of each. This is documented in the benchmark file along with the likely cause.

## Web app

Next.js, React, three.js through react-three-fiber, zustand. Static export, no server.

- **Walkthrough.** First-person movement with WASD and mouse, sprint, compass, minimap and a full map overlay. Touch controls on mobile.
- **POI tagging.** Every labelled room, zone or object is a pin in the 3D scene. Aim at a pin and select it to open its card with name, category, footprint and height.
- **Spatial search.** `/` opens search by name or category with category filters. Each result can be routed to or jumped to. `Tab` opens a quick-find wheel.
- **Navigation.** A* over a 10 cm occupancy grid. If no clear route exists, clearance is relaxed in steps and the route reports how much of it crosses unscanned or inferred floor. If nothing works the banner says "No route found".
- **Guidance.** Route line in the scene and on the minimap, turn-by-turn banner with distance, time and next turn, route preview, arrival detection and cancel.
- **Light and dark mode** with three accent styles. The choice is remembered.

| Key | Action |
|---|---|
| W A S D | move |
| Mouse | look |
| Shift | sprint |
| / | search |
| Tab | quick find |
| E | select aimed POI |
| M | map |
| P | preview route |
| X | cancel route |
| C | cycle accent style |
| L | light / dark mode |
| H | help |

## Scene data format

Each scene lives in `public/scenes/<id>/`:

| File | Contents |
|---|---|
| `mesh.ply` | coloured surface mesh of the reconstruction |
| `poses.json` | camera poses from the capture; the first pose is the spawn point |
| `navgrid.json` | occupancy grid with free, blocked, predicted-free and unknown cells |
| `pois.json` | labelled POIs with position, category tags, height and footprint |
| `info.json` | scene name and bounds |

To add a scene, copy those five files into a new folder and open `?scene=<folder>`.

Bundled scenes. `office`, `rack`, `fabric` and `derelict` are from stock video clips; `classroom` and `wa1129` are classroom scenes reconstructed by the team pipeline from classroom video clips:

| Scene | Description | POIs |
|---|---|---|
| `office` | Open-plan office | 50 |
| `rack` | High-bay pallet aisle | 20 |
| `fabric` | Fabric storage racks | 28 |
| `derelict` | Derelict warehouse hall | 8 |
| `classroom` | Empty classroom | 16 |
| `wa1129` | Classroom with desks and chairs (WhatsApp clip, 29 Nov) | 67 |

## Run it

```
npm install
npm run dev
```

Open http://localhost:3000/?scene=office&nocine.

Static build for hosting:

```
NEXT_PUBLIC_BASE_PATH=/namma-space npm run build
```

The site is exported to `out/`. Leave `NEXT_PUBLIC_BASE_PATH` unset when hosting at the domain root.

## Repository map

This repository holds the web app, the reconstruction pipeline, the capture app source and the project documents.

| Path | Contents |
|---|---|
| `src/lib/loadScene.ts` | loads a scene and builds the grid |
| `src/lib/grid.ts` | planning, relaxed and tight navigation grids |
| `src/lib/pathfind.ts` | A* wrapper with fallbacks and route-risk flags |
| `src/lib/real/` | grid and A* implementation |
| `src/lib/venue.ts` | POIs, category mapping, search |
| `src/components/world/` | 3D scene: mesh, player, POI pins, route ghost |
| `src/components/hud/` | search, map, minimap, route banner, POI card |
| `public/scenes/` | bundled scene data |
| `pipeline/` | reconstruction: VGGT harness, refinement, nav grid, semantics, POIs, benchmarks |
| `tools/` | POI generation, comparison-video composers, deterministic demo recorder |
| `vortex-capture/` | Android capture app source (ARCore poses, IMU, coverage hints); unbuilt and untested |
| `notebooks/` | Colab notebook that runs the pipeline on a free GPU |
| `media/` | short web-app demo video, classroom reference video and stills |
| `docs/` | capture SOP, benchmark, credits |

The original Vite viewer, the 3-panel and 5-panel comparison videos and the raw stock footage are in the team repo: https://github.com/VICTOR-VIT-projects/loda-lasun-123. The footage is not copied here because it is third-party stock. The weights the pipeline needs (VGGT and others) are downloaded from Hugging Face on first run.

## Known limits

- Four of the six bundled scenes (office, rack, fabric, derelict) were reconstructed from short stock clips, not from a space the team captured. They have little observed floor, so some routes cross inferred floor and the app flags this. A few POIs sit outside the walkable area and have no route (two in the office scene, one in the rack scene).
- Reconstruction quality on dense rooms with many similar chairs and desks is weak, as the classroom check showed.
- The Android capture app (`vortex-capture/`) is source only. It has not been built or run on a device.
- Reconstruction does not run on a Mac or in the browser.

## Roadmap

- Upload a video in the app and reconstruct on a GPU backend.
- Per-view instance splitting to improve POI detection in dense rooms.
- Build and test the Android capture app, then AR arrow overlays for on-site navigation.
- Capture and reconstruct real venues instead of stock clips.

## Credits and licences

Full table in [`docs/CREDITS.md`](docs/CREDITS.md).

- Web app: Next.js, React, three.js, @react-three/fiber, @react-three/drei, @react-three/postprocessing, postprocessing, zustand, lucide-react (all MIT).
- Pipeline: VGGT (Meta and Oxford VGG, check checkpoint licence), Depth Anything V2 Small (Apache-2.0), Mask2Former (Apache-2.0), Ultralytics YOLO11 (AGPL-3.0), Open3D (MIT), PyTorch, OpenCV, NumPy, SciPy.
- Benchmark data: TUM RGB-D (CC BY 4.0), used for evaluation only and not shipped.
- Demo footage: stock clips from Pexels, Pixabay and Mixkit under their free licences. The clips are not included here.
