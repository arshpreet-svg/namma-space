"""Benchmark our pipeline variants on a TUM RGB-D sequence (real indoor video + mocap ground truth + Kinect depth).

Metrics (all after the single Sim(3) that aligns our monocular reconstruction to the ground-truth frame):
  ATE RMSE (cm)            camera trajectory error                      (lower is better)
  Depth AbsRel / delta1    per-pixel depth vs Kinect, valid GT 0.3-5 m  (lower / higher)
  Accuracy (cm)            mean distance prediction -> GT surface       (lower)
  Completeness (%)         share of GT surface within 5 cm of prediction (higher)
  F-score @5 cm            harmonic mean of precision/recall at 5 cm    (higher)

    python -m bench.tum_eval --seq ../data/bench/tum/rgbd_dataset_freiburg1_desk --n 128 --out ../data/bench/tum/results.json
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
import numpy as np
import cv2
import torch
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot

FX, FY, CX, CY = 517.3, 516.5, 318.6, 255.3   # TUM freiburg1 intrinsics
DEPTH_SCALE = 5000.0


def read_list(p):
    out = []
    for line in open(p):
        if line.startswith("#") or not line.strip():
            continue
        t = line.split()
        out.append((float(t[0]), t[1:]))
    return out


def associate(a, b, maxdt=0.02):
    tb = np.array([t for t, _ in b])
    res = []
    for t, v in a:
        j = int(np.argmin(np.abs(tb - t)))
        if abs(tb[j] - t) < maxdt:
            res.append((t, v, b[j][1]))
    return res


def load_sequence(seq: Path, n: int):
    rgb = read_list(seq / "rgb.txt")
    dep = read_list(seq / "depth.txt")
    gt = read_list(seq / "groundtruth.txt")
    rd = associate(rgb, dep)
    full = []
    gt_t = np.array([t for t, _ in gt])
    for t, rgbf, depf in rd:
        j = int(np.argmin(np.abs(gt_t - t)))
        if abs(gt_t[j] - t) < 0.02:
            full.append((t, rgbf[0], depf[0], [float(x) for x in gt[j][1]]))
    idx = np.linspace(0, len(full) - 1, n).round().astype(int)
    frames, depths, poses = [], [], []
    for i in idx:
        t, rf, df, g = full[i]
        frames.append(cv2.imread(str(seq / rf)))
        depths.append(cv2.imread(str(seq / df), cv2.IMREAD_UNCHANGED).astype(np.float32) / DEPTH_SCALE)
        tx, ty, tz, qx, qy, qz, qw = g
        T = np.eye(4)
        T[:3, :3] = Rot.from_quat([qx, qy, qz, qw]).as_matrix()
        T[:3, 3] = [tx, ty, tz]
        poses.append(T)  # camera -> world
    return frames, depths, poses


def umeyama(src, dst):
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s0, d0 = src - mu_s, dst - mu_d
    U, D, Vt = np.linalg.svd(d0.T @ s0 / len(src))
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1
    R = U @ S @ Vt
    s = (D * np.diag(S)).sum() / ((s0 ** 2).sum() / len(src))
    return s, R, mu_d - s * R @ mu_s


def backproject_gt(depth, T, stride=4):
    H, W = depth.shape
    ys, xs = np.mgrid[0:H:stride, 0:W:stride]
    z = depth[ys, xs]
    m = (z > 0.3) & (z < 5.0)
    x = (xs[m] - CX) * z[m] / FX
    y = (ys[m] - CY) * z[m] / FY
    p = np.stack([x, y, z[m]], 1)
    return p @ T[:3, :3].T + T[:3, 3]


def evaluate(rec_views, cam_centers, gt_frames_depth, gt_poses, name, valid_override=None, depth_override=None):
    n = len(rec_views)
    gt_c = np.array([T[:3, 3] for T in gt_poses])
    s, R, t = umeyama(cam_centers, gt_c)
    aligned = s * (cam_centers @ R.T) + t
    ate = float(np.sqrt(((aligned - gt_c) ** 2).sum(1).mean()))

    # pred world -> GT world:  p_gt = s R p + t.  Each view: points = Rv^T (xc - tv) in pred world.
    pred_pts, abs_rel, d1 = [], [], []
    for i, v in enumerate(rec_views):
        D = (depth_override[i] if depth_override is not None else v["depth"]) * s
        valid = v["valid"] if valid_override is None else valid_override[i]
        H, W = D.shape
        K = v["K"]
        Rv, tv = v["E"][:3, :3], v["E"][:3, 3]
        ys, xs = np.nonzero(valid)
        z = D[ys, xs]
        xc = np.stack([(xs - K[0, 2]) * z / K[0, 0], (ys - K[1, 2]) * z / K[1, 1], z], 1)
        pw = (xc / s - tv) @ Rv
        pred_pts.append((s * (pw @ R.T) + t)[::4])
        g = cv2.resize(gt_frames_depth[i], (W, H), interpolation=cv2.INTER_NEAREST)
        m = (g > 0.3) & (g < 5.0) & valid
        if m.sum() > 100:
            e, gg = D[m], g[m]
            abs_rel.append(np.mean(np.abs(e - gg) / gg))
            d1.append(np.mean(np.maximum(e / gg, gg / e) < 1.25))
    pred = np.concatenate(pred_pts)
    gt = np.concatenate([backproject_gt(gt_frames_depth[i], gt_poses[i]) for i in range(n)])

    def vox(p, v=0.02):
        k = np.floor(p / v).astype(np.int64)
        _, ui = np.unique(k, axis=0, return_index=True)
        return p[ui]

    pred_v, gt_v = vox(pred), vox(gt)
    d_pg, _ = cKDTree(gt_v).query(pred_v)   # accuracy
    d_gp, _ = cKDTree(pred_v).query(gt_v)   # completeness
    th = 0.05
    prec, rec = float((d_pg < th).mean()), float((d_gp < th).mean())
    return {
        "variant": name, "ate_rmse_cm": round(ate * 100, 2), "scale_factor": round(float(s), 3),
        "depth_absrel": round(float(np.mean(abs_rel)), 4), "depth_delta1": round(float(np.mean(d1)), 4),
        "accuracy_mean_cm": round(float(d_pg.mean() * 100), 2), "accuracy_median_cm": round(float(np.median(d_pg) * 100), 2),
        "precision_5cm": round(prec, 4), "completeness_5cm": round(rec, 4),
        "fscore_5cm": round(2 * prec * rec / max(prec + rec, 1e-9), 4), "pred_points": int(len(pred_v)),
    }


def run_vggt(frames, width, win, overlap):
    import bench.backend_vggt as bv
    bv.WIDTH, bv.WIN, bv.OVERLAP = width, win, overlap
    torch.cuda.reset_peak_memory_stats()
    t = time.time()
    rec = bv.reconstruct(frames)
    return rec, time.time() - t, torch.cuda.max_memory_allocated() / 2**30


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq", required=True)
    ap.add_argument("--n", type=int, default=128)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    frames, gdep, gposes = load_sequence(Path(a.seq), a.n)
    print("frames", len(frames), frames[0].shape)
    results = []

    for tag, width, win, ov in (("VGGT 392px (baseline)", 392, 16, 5), ("VGGT 700px", 700, 8, 3)):
        rec, secs, vram = run_vggt(frames, width, win, ov)
        r = evaluate(rec["views"], rec["cam_centers"], gdep, gposes, tag)
        r.update({"time_s": round(secs, 1), "peak_vram_gb": round(vram, 2)})
        results.append(r)
        print(json.dumps(r), flush=True)
        json.dump(results, open(a.out, "w"), indent=1)
        if width == 700:
            from vortex2.refine import consistency_mask, detect_planes, snap_depth, backproject
            V = rec["views"]
            cams = [(v["E"][:3, :3], v["E"][:3, 3]) for v in V]
            depths = [v["depth"] for v in V]
            Ks = [v["K"] for v in V]
            t = time.time()
            cons = [consistency_mask(cams, depths, Ks, i, min_support=2, base_mask=V[i]["valid"]) for i in range(len(V))]
            r = evaluate(V, rec["cam_centers"], gdep, gposes, "VGGT 700px + multi-view consistency", valid_override=cons)
            r.update({"time_s": round(secs + time.time() - t, 1), "peak_vram_gb": round(vram, 2)})
            results.append(r)
            print(json.dumps(r), flush=True)
            t = time.time()
            P = []
            for i in range(len(V)):
                p, _, _ = backproject(depths[i], Ks[i], *cams[i], cons[i])
                P.append(p[::3])
            planes = detect_planes(np.concatenate(P), dist=0.02)
            snapped = [snap_depth(depths[i], Ks[i], *cams[i], planes, cons[i], tol=0.03)[0] for i in range(len(V))]
            r = evaluate(V, rec["cam_centers"], gdep, gposes, "VGGT 700px + consistency + plane snapping",
                         valid_override=cons, depth_override=snapped)
            r.update({"time_s": round(secs + time.time() - t, 1), "peak_vram_gb": round(vram, 2)})
            results.append(r)
            print(json.dumps(r), flush=True)
        json.dump(results, open(a.out, "w"), indent=1)
        del rec
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
