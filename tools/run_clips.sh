set -x
cd ~/namma_work/pipeline && . ../venv/bin/activate && export PYTHONPATH=.
V="pallet rack,shelf,cardboard box,pallet,forklift,door,fire extinguisher,ladder,staircase,pillar,barrel,trolley,sack,window,light"
for pair in ${PAIRS:-rack:px208160 fabric:p37208833 derelict:px41476}; do
  id=${pair%%:*}; clip=${pair##*:}
  [ -f ../data/work/$id/views.pkl ] || python -m bench.harness --clip ../footage/$clip.mp4 --backend vggt --n-keyframes 96 --camera-height 1.35 --save-views --no-loop --out ../data/work/$id 2>&1 | tail -3
  python -m vortex2.refine_run --src ../data/work/$id --dst ../scenes/$id --name "$id" --cloud-voxel 0.03 --no-pois 2>&1 | tail -2
  python -m vortex2.semantics --scene ../scenes/$id --views ../data/work/$id/views.pkl --vocab "$V" --no-coco 2>&1 | grep -v Warn | tail -4
done
echo ALL_DONE
