"""Does fine-detail depth transfer help? Compares VGGT depth with and without detail transfer on a TUM sequence.

Adds an edge-fidelity metric: depth discontinuities (|grad log depth| above a threshold) are compared between the
prediction and the Kinect ground truth (precision / recall / F1 with a 2 px tolerance). Thin structures such as chair
legs show up as small, sharp discontinuities, so this is the closest measurable proxy available on TUM.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

import bench.backend_vggt as bv
from bench.tum_eval import load_sequence, evaluate
from vortex2.depth_refine import detail_transfer

seq, n, out, model = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]
frames, gdep, gposes = load_sequence(seq, n)
rec = bv.reconstruct(frames, loop_close=False)
V = rec["views"]


def edges(d, thr=0.08):
    ld = np.log(np.maximum(d, 1e-3)).astype(np.float32)
    gx = cv2.Sobel(ld, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(ld, cv2.CV_32F, 0, 1, ksize=3) / 8
    return np.hypot(gx, gy) > thr


def edge_scores(depths):
    tp_p = n_p = tp_r = n_r = 0
    for i, v in enumerate(V):
        H, W = depths[i].shape
        g = cv2.resize(gdep[i], (W, H), interpolation=cv2.INTER_NEAREST)
        ok = (g > 0.3) & (g < 5.0)
        ok = cv2.erode(ok.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        pe = edges(depths[i]) & ok
        ge = edges(np.where(g > 0.3, g, 1.0)) & ok
        k = np.ones((5, 5), np.uint8)
        pd, gd = cv2.dilate(pe.astype(np.uint8), k).astype(bool), cv2.dilate(ge.astype(np.uint8), k).astype(bool)
        tp_p += int((pe & gd).sum()); n_p += int(pe.sum())
        tp_r += int((ge & pd).sum()); n_r += int(ge.sum())
    p, r = tp_p / max(n_p, 1), tp_r / max(n_r, 1)
    return {"edge_precision": round(p, 4), "edge_recall": round(r, 4), "edge_f1": round(2 * p * r / max(p + r, 1e-9), 4)}


res = []
base = [v["depth"] for v in V]
r = evaluate(V, rec["cam_centers"], gdep, gposes, "VGGT 518px/16/6 (baseline depth)")
r.update(edge_scores(base)); res.append(r); print(json.dumps(r), flush=True)

refined, clipped = [], []
for v in V:
    d, c = detail_transfer(v["depth"], v["conf"], v["rgb"], model)
    refined.append(d); clipped.append(c)
r = evaluate(V, rec["cam_centers"], gdep, gposes, f"+ detail transfer ({model.split('/')[-1]})", depth_override=refined)
r.update(edge_scores(refined)); r["detail_clipped_pct"] = round(100 * float(np.mean(clipped)), 1)
res.append(r); print(json.dumps(r), flush=True)
json.dump(res, open(out, "w"), indent=1)
