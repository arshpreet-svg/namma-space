# Namma Space: POIs and Navigation (Round 2)

Browser-based first-person viewer for reconstructed indoor spaces, with labelled points of interest, spatial search and obstacle-aware walking routes.

**Live app:** https://arshpreet-svg.github.io/namma-space/?scene=office&nocine

Other scenes: `?scene=rack`, `?scene=fabric`, `?scene=derelict`. Remove `nocine` to play the intro.

## What it does

- **Light and dark mode.** Toggle with `L` or the sun/moon button; the choice is remembered.
- **Walkthrough.** First-person movement with WASD and mouse, sprint, minimap, compass and a full map overlay. Touch controls on mobile.
- **POI tagging.** Every labelled room, zone or object appears as a pin in the 3D scene. Aim at a pin and select it to open its card (name, category, footprint, height).
- **Spatial search.** Press `/` to search by name or category, filter by category, and either route to the result or jump to it. `Tab` opens a quick-find wheel.
- **Navigation.** A* over a 10 cm occupancy grid built from the reconstruction. The grid is inflated by the agent radius so routes keep clear of walls and furniture, and routing only uses floor cells. If no clear route exists the app relaxes clearance in steps and reports how much of the route crosses unscanned or inferred floor. If nothing works it says "No route found".
- **Guidance.** Route line in the scene and on the minimap, turn-by-turn banner (distance, time, next turn), route preview (`P`), arrival detection and cancel (`X`).

## Controls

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
| L | light / dark mode |
| H | help |

## Run locally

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

## Scene data

Each scene lives in `public/scenes/<id>/`:

| File | Contents |
|---|---|
| `mesh.ply` | coloured surface mesh of the reconstruction |
| `poses.json` | camera poses from the capture (first pose is the spawn point) |
| `navgrid.json` | occupancy grid: free, blocked, predicted-free and unknown cells |
| `pois.json` | labelled POIs with position, category tags, height and footprint |
| `info.json` | scene name and bounds |

To add a scene, copy those five files into a new folder and open `?scene=<folder>`.

## Code map

- `src/lib/loadScene.ts` loads a scene and builds the grid.
- `src/lib/grid.ts` holds the navigation grids (planning, relaxed, tight).
- `src/lib/pathfind.ts` wraps A* with fallbacks and route-risk flags.
- `src/lib/real/` contains the grid and A* implementation.
- `src/lib/venue.ts` holds POIs, category mapping and search.
- `src/components/world/` is the 3D scene: mesh, player, POI pins, route ghost.
- `src/components/hud/` is the interface: search, map, minimap, route banner, POI card.

## Pipeline

Scenes are produced by a separate Python reconstruction pipeline (VGGT camera and depth estimation, TSDF fusion, occupancy grid, object detection for POIs). It needs a CUDA GPU and is not part of this repository. This repository is the viewer, search and navigation layer.

## Known limits

- The bundled scenes were reconstructed from short stock video clips, not from a space captured by the team. They have little observed floor, so some routes cross inferred floor and the app flags this. A few POIs sit outside the walkable area and have no route.
- Video upload and reconstruction in the browser are not implemented. Reconstruction runs offline on a GPU.
- AR navigation is not implemented.

## Credits and licences

- Next.js, React, three.js, @react-three/fiber, @react-three/drei, @react-three/postprocessing, postprocessing, zustand, lucide-react: MIT.
- Reconstruction pipeline: VGGT (Meta / Oxford VGG), Ultralytics YOLO11 (AGPL-3.0), Open3D (MIT), PyTorch, OpenCV, NumPy, SciPy.
- Demo footage: stock clips from Pexels, Pixabay and Mixkit under their free licences. The clips themselves are not included here.
