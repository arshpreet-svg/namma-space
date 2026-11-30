"""Re-fuse a saved run (views.pkl) with different filtering - no model re-run needed.

Writes web scene assets: cloud (round-sprite friendly), TSDF mesh, and per-view camera poses so the
viewer can render the reconstruction from EXACTLY the pose the phone had (side-by-side with the video).

    python -m vortex2.refuse --src ../data/work/house_v2 --dst ../web/public/scenes/house3
"""
from __future__ import annotations
import argparse, json, pickle
from pathlib import Path
import numpy as np


def edge_ok(depth, rel):
    d = depth.astype(np.float32)
    ok = np.ones_like(d, bool)
    for dy, dx in ((0, 1), (1, 0)):
        a, b = d[: d.shape[0] - dy, : d.shape[1] - dx], d[dy:, dx:]
        jump = np.abs(a - b) / np.maximum(np.minimum(a, b), 1e-6) > rel
        ok[: d.shape[0] - dy, : d.shape[1] - dx] &= ~jump
        ok[dy:, dx:] &= ~jump
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--conf-keep", type=float, default=0.85)
    ap.add_argument("--edge-rel", type=float, default=0.08)
    ap.add_argument("--cloud-points", type=int, default=2_500_000)
    ap.add_argument("--voxel", type=float, default=0.02)
    a = ap.parse_args()
    from bench.harness import fuse_tsdf
    src, dst = Path(a.src), Path(a.dst)
    dst.mkdir(parents=True, exist_ok=True)

    d = pickle.load(open(src / "views.pkl", "rb"))
    V, R, shift, k = d["views"], d["R"], d["shift"], d["k"]
    up = np.array([0.0, shift, 0.0])

    P, C, poses = [], [], []
    for v in V:
        v["valid"] = (v["conf"] >= np.percentile(v["conf"], 100 * (1 - a.conf_keep))) & edge_ok(v["depth"], a.edge_rel)
        Rg, tg = v["E"][:3, :3], v["E"][:3, 3]
        Rn = Rg @ R.T
        tn = k * (Rn @ up + tg)
        H, W = v["depth"].shape
        K = v["K"]
        ys, xs = np.nonzero(v["valid"])
        z = v["depth"][ys, xs] * k
        xc = np.stack([(xs - K[0, 2]) * z / K[0, 0], (ys - K[1, 2]) * z / K[1, 1], z], 1)
        P.append(((xc - tn) @ Rn).astype(np.float32))
        C.append(v["rgb"][ys, xs])
        c2w = Rn.T @ np.diag([1.0, -1.0, -1.0])           # OpenCV cam -> three.js cam (looks down -z, y up)
        poses.append({"p": (-Rn.T @ tn).round(4).tolist(), "R": c2w.round(5).ravel().tolist()})
        fovy = 2 * np.degrees(np.arctan(H / 2 / K[1, 1]))
        aspect = W / H
    P, C = np.concatenate(P), np.concatenate(C)
    rng = np.random.default_rng(0)
    sel = rng.choice(len(P), min(a.cloud_points, len(P)), replace=False)
    P[sel].tofile(dst / "cloud_pos.bin")
    C[sel].astype(np.uint8).tofile(dst / "cloud_col.bin")
    (dst / "poses.json").write_text(json.dumps({"fovy": round(float(fovy), 2), "aspect": round(aspect, 4), "poses": poses}))
    (dst / "cams.json").write_text(json.dumps([p["p"] for p in poses]))

    bounds = (np.percentile(P, 0.5, axis=0), np.percentile(P, 99.5, axis=0))
    fuse_tsdf(V, R, shift, k, a.voxel, dst / "mesh.ply", bounds)
    lo, hi = bounds
    (dst / "info.json").write_text(json.dumps({
        "min": lo.round(2).tolist(), "max": hi.round(2).tolist(), "views": len(V), "cloud_total": int(len(P)),
        "conf_keep": a.conf_keep, "edge_rel": a.edge_rel}))
    print("cloud pts", len(P), "-> shown", len(sel), "| bounds", lo.round(1), hi.round(1))


if __name__ == "__main__":
    main()
