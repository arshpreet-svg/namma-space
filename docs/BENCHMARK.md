# Benchmark - TUM RGB-D `freiburg1_desk`

Real handheld indoor sequence with motion-capture trajectory and Kinect depth. 128 frames sampled uniformly from the
613-frame sequence, RTX 3050 6 GB laptop, bf16. All numbers are measured by `pipeline/bench/tum_eval.py` and
`tum_sweep.py` (raw results: `data/bench/tum/results.json`, `sweep.json`).

Metrics are computed after one Sim(3) alignment of our monocular reconstruction to the ground-truth frame:
ATE = camera-trajectory RMSE; AbsRel / delta1 = depth vs Kinect (0.3-5 m); Prec / Recall / F = 3D surface vs a
ground-truth cloud built from Kinect depth + mocap poses, at a 5 cm threshold.

## 1. Window / resolution sweep (what to run on a 6 GB GPU)

| Configuration | ATE (cm) | Depth AbsRel | delta1 | Acc. mean / median (cm) | Prec @5cm | Recall @5cm | F @5cm | Time (s) | Peak VRAM (GB) |
|---|---|---|---|---|---|---|---|---|---|
| **518 px, 16-frame windows, 6 overlap** | **3.10** | **0.030** | **0.992** | **2.70 / 1.55** | **0.854** | 0.487 | 0.621 | 220 | 4.21 |
| 392 px, 16-frame windows, 5 overlap (old default) | 5.77 | 0.047 | 0.991 | 4.27 / 2.04 | 0.731 | 0.562 | 0.635 | 105 | 3.53 |
| 392 px, 16-frame windows, 8 overlap | 5.71 | 0.047 | 0.991 | 3.98 / 1.82 | 0.763 | 0.582 | 0.661 | 84 | 3.53 |
| 392 px, 24-frame windows, 8 overlap | 6.35 | 0.048 | 0.991 | 4.04 / 1.79 | 0.763 | 0.598 | 0.670 | 79 | 3.98 |
| 700 px, 12-frame windows, 4 overlap | 6.72 | 0.048 | 0.990 | 5.23 / 2.08 | 0.692 | 0.492 | 0.575 | 519 | 4.79 |
| 700 px, 8-frame windows, 3 overlap (previous default) | 8.81 | 0.064 | 0.989 | 6.16 / 2.91 | 0.629 | 0.467 | 0.536 | 378 | 4.08 |

Finding: short windows (many Sim(3) joins) drift. Higher resolution only helps when windows stay long. The new
default is the first row: ~1.9x lower trajectory error and ~1.6x lower depth error than the previous default.

## 2. Refinement stages (on the 700 px / 8-frame run, same reconstruction)

| Stage | Prec @5cm | Recall @5cm | F @5cm | Acc. mean (cm) |
|---|---|---|---|---|
| none | 0.629 | 0.467 | 0.536 | 6.16 |
| + multi-view consistency filter | 0.667 | 0.430 | 0.523 | 5.61 |
| + plane snapping | 0.628 | 0.461 | 0.532 | 6.19 |

- The consistency filter removes unsupported (floating) points: precision up 3.8 points, mean error down 0.55 cm,
  at the price of 3.7 points of completeness. Use it where false geometry hurts more than missing geometry (navigation).
- Plane snapping gave no measurable gain on this cluttered desk scene (few large planes). Its value is expected on
  empty walls and floors; it is not yet proven on a benchmark with large planar surfaces.

## 3. Published context (NOT re-run here - different protocols, shown for orientation only)

| System | Reported | Source |
|---|---|---|
| MASt3R-SLAM | mean ATE about 3.0 cm over 9 TUM RGB-D sequences (SLAM, all frames, loop closure) | stated in the Pow3R-SLAM paper (arXiv 2609.38054) |
| VGGT-SLAM++ | mean ATE 3.6 cm on TUM | arXiv 2604.06830 |
| MASt3R-SLAM / DROID-SLAM | 4.7 / 4.9 cm mean ATE on 7-Scenes | VGGT-SLAM++ paper table |

Our best configuration measured 3.1 cm on one sequence. This is not a like-for-like comparison: ours is a single
sequence with 128 uniformly sampled frames and no loop closure, theirs is a mean over several sequences. It shows we are
in the same range, not that we beat them. Closed commercial systems (Matterport, Polycam, Apple RoomPlan) publish no
comparable numbers and were not benchmarked.

## 4. What was not solved

- Thin structures (chair legs, rails): not measured and not fixed. Candidates that report better fine-detail depth:
  Depth Pro, MoGe-2 / MoGe-3, PromptDA. Not run (large weights, slow connection).
- Unseen regions: planar hole-filling is implemented (`vortex2/refine.py`, predicted points exported separately and
  flagged), but it is not benchmarked, and it cannot invent geometry the camera never saw.
- Completeness is limited (about 49%) by the confidence and edge filters and by forward-only coverage.

## 5. Later additions (same TUM fr1/desk protocol, 128 frames, 518 px / 16-frame windows)

| Variant | ATE (cm) | Depth AbsRel | Acc. mean (cm) | Prec @5cm | Recall @5cm | Edge F1 |
|---|---|---|---|---|---|---|
| baseline (no loop closure) | 3.10 | 0.0303 | 2.70 | 0.854 | 0.487 | 0.149 |
| + loop closure (frames 6 and 104, 163 ORB inliers) | 2.75 | 0.0303 | 2.76 | 0.846 | 0.482 | - |
| + detail transfer (Depth Anything V2 Small) | 3.10 | 0.0310 | 3.66 | 0.775 | 0.562 | 0.225 |

- Loop closure improves the trajectory by about 11% on this sequence; surface metrics are unchanged within noise.
  Tested on one sequence only (the larger fr1/room download was cancelled for network reasons).
- Detail transfer raises edge fidelity by 52% and completeness by 7.5 points but costs about 1 cm of mean surface
  accuracy, so it is opt-in (`refine_run --detail`), not a default.
- Edge F1 compares depth discontinuities with the Kinect ground truth (2 px tolerance); it is a proxy for thin structures.

## 6. Semantic segmentation (stock house scan, 128 keyframes)

Pipeline: `pipeline/vortex2/semantics.py`. All models Apache-2.0 (no Ultralytics/AGPL in this path).

| Stage | Model | What it gives |
|---|---|---|
| Structure + furniture, 150 classes | Mask2Former Swin-S, ADE20K semantic | wall, floor, ceiling, door, window, stairs + many objects |
| Object instances | Mask2Former Swin-S, COCO instance | separate chairs, sofas, tables, plants, TVs |
| Open vocabulary | OWLv2 base (21-word list, editable with `--vocab`) | lamp, painting, armchair, coffee table, fireplace, ... |
| 3D labelling | per-vertex voting over every keyframe that sees the vertex (ray-cast visibility), k-NN smoothing | labels.bin: one class per mesh vertex |

Measured on this scan (no ground-truth labels exist, so these are coverage and consistency numbers, not accuracy):

| | Before (YOLO11s-seg, 6 COCO classes) | Now |
|---|---|---|
| Distinct object types found | 6 | 21 |
| Object instances | 27 | 77 (see caveats) |
| Labelled mesh | none | 93% of 259k vertices seen by >=2 keyframes, 29 classes |
| Structure labelled | no | wall 41%, ceiling 19%, floor 14%, window 8%, door 3% of surface |
| Footprints used by the planner | no | 34 floor-standing objects added as obstacles |
| POIs routable from spawn | n/a | 76 of 76 (53 strict, 1 crossing unscanned floor, 22 only to the nearest reachable point, median 1.9 m short; flagged in the UI) |

Checks done: instance 3D boxes were projected back into keyframes and sit on the right objects (plant, dining chairs, sofa, coffee table, chandelier, lamp, mirror, painting).

Caveats, stated plainly:
- No ground-truth segmentation. Instance counts are unverified; 18 chairs is likely a few too many (duplicates from different views) and some open-vocabulary hits are false positives. Next step is to hand-label about 20 frames and report mask IoU and instance precision/recall.
- Instance merging uses centroid distance and box overlap, so two touching chairs can still merge or one chair can split.
- 22 of 76 places can only be routed to the nearest reachable point (median 1.9 m short), because the scan has sealed pockets; the UI says so instead of failing.
- Scale of this stock clip is estimated, so box sizes in metres are approximate.

### 6b. Measured against a hand-labelled test set

Test set: `data/eval/gt_boxes.json`, 9 keyframes, 92 object boxes in 9 groups (seat, table, plant, lamp, painting, mirror, vase, fireplace, door), labelled by one annotator from grid overlays. 3D instances are projected into each frame (centre must be visible in the mesh depth render) and matched greedily by box IoU. Scorer: `pipeline/vortex2/eval_instances.py`; raw counts in `data/eval/eval_report.json`.

| System | IoU 0.3 P / R / F1 | IoU 0.5 P / R / F1 | Classes it can score |
|---|---|---|---|
| YOLO11s-seg baseline (6 COCO classes) | 0.49 / 0.39 / 0.44 | 0.29 / 0.23 / 0.25 | seat, table, plant, vase only |
| New (Mask2Former + OWLv2) | 0.39 / 0.64 / 0.48 | 0.27 / 0.45 / 0.33 | all 9 groups |

Per group at IoU 0.3, new vs baseline recall: seat 0.74 vs 0.67, plant 0.71 vs 0.29, table 0.55 vs 0.18. The baseline cannot find lamps, paintings, mirrors, fireplaces or doors at all.

Read this carefully:
- Precision is a lower bound for both systems: the annotator labelled only clearly visible objects, so real detections of unlabelled things (cushions, small lamps, background chairs) count as false positives.
- 9 frames and a single annotator is a small, biased set. The cross-view merge settings (pool 7/93 percentile boxes) were tuned on it, so the numbers are optimistic. A separate held-out set is the next step.
- Pooled-view boxes raised recall (seat 0.54 to 0.74) but make boxes larger, which costs precision at IoU 0.5.
- Doors and lamps are the weakest groups; doors project as many boxes because door masks are large and often split across frames.

## 7. Classroom held-out check and a scale experiment (Nov 2026)

Held-out set: `data/eval/gt_boxes_class.json`, 4 keyframes of scene `class1` (views `data/work/class_v1`), 109 boxes (seat, table, door), labelled by one annotator (Claude, from grid overlays; about +-5 px noise). It was not used to choose any default.

Finding: the shipped classroom result is poor. It has 4 chairs and 3 desks where the room has about 20 of each, and IoU 0.3 F1 is 0.02. The 3D boxes are large merged clusters (checked visually by projecting them into frames).

| Run (class1, IoU 0.3) | Chairs found | TP / FP / FN | F1 |
|---|---|---|---|
| shipped defaults | 4 | 1 / 20 / 65 | 0.02 |
| `--scale-fix` (scale estimate 0.46 units/m) | 6 | 1 / 27 / 65 | 0.02 |
| `--scale-fix --eps-small 0.3 --eps-big 0.8 --min-views 2` | 9 | 3 / 30 / 63 | 0.06 |
| `--scale-fix --eps-small 0.2 --eps-big 0.6 --min-views 2` | 9 | 7 / 33 / 59 | 0.13 |

- Door, desk and chair heights say the classroom scene is about 0.45x real scale, so metre-based merge distances over-merge. `--scale-fix` (new, off by default) estimates this and merges in metres.
- On the house scene the same estimator reports 0.53 and the score drops slightly (F1 0.48 to 0.45 at IoU 0.3, 77 to 89 instances), so it is not a clear win and is not the default. The height priors are not validated.
- The two tighter-eps rows were chosen after looking at this set, so they are not a clean held-out result.
- Remaining cause: in dense rooms the 2D masks join neighbouring desks and chairs, and COCO `dining table` rarely fires on school desks. Per-view instance splitting (e.g. depth-based watershed on each mask) is the next step.
