# Setup: build a scene from a video

Needs an NVIDIA GPU with 6 GB or more, Python 3.11 and Node 18 or newer. It does not run on a Mac. For a free GPU use the Colab notebook in `notebooks/`.

Model weights (VGGT, Mask2Former, OWLv2) download from Hugging Face on first run.

## 1. Python environment

```
python3.11 -m venv venv
source venv/bin/activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install numpy opencv-python open3d scipy tqdm transformers huggingface_hub safetensors einops imageio imageio-ffmpeg
pip install git+https://github.com/facebookresearch/vggt
```

On Windows activate with `venv\Scripts\activate`. Use the `cu124` index for RTX 30 and 40 series if `cu128` fails.

## 2. Reconstruct a video

```
cd pipeline
export PYTHONPATH=.
python -m bench.harness --clip my.mp4 --backend vggt --n-keyframes 128 --camera-height 1.35 --save-views --out ../data/work/mine
python -m vortex2.refine_run --src ../data/work/mine --dst ../scenes/mine --name "My space" --cloud-voxel 0.015 --no-pois
python -m vortex2.semantics --scene ../scenes/mine --views ../data/work/mine/views.pkl
python ../tools/make_pois.py ../scenes/mine
```

On Windows use `set PYTHONPATH=.` instead of `export`. Capture rules for a good result are in `docs/SOP_v2.md`.

## 3. Add the scene to the web app

Copy five files from `scenes/mine/` into `public/scenes/mine/`: `mesh.ply`, `poses.json`, `navgrid.json`, `pois.json`, `info.json`. Then:

```
npm install
npm run dev
```

Open http://localhost:3000/?scene=mine.

## 4. Publish

```
NEXT_PUBLIC_BASE_PATH=/namma-space npm run build
```

The static site is in `out/`. Host it on any static host. Leave `NEXT_PUBLIC_BASE_PATH` unset when serving from the domain root.

## 5. Benchmark (optional)

Download TUM RGB-D `freiburg1_desk` and run:

```
cd pipeline
python -m bench.tum_loop ../data/bench/tum/rgbd_dataset_freiburg1_desk 128 ../data/bench/tum/rerun.json
```

Expected: ATE about 3.1 cm without loop closure and about 2.75 cm with it.
