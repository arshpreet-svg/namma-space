"""Run the refinement stages on a saved run and export a web scene.

    python -m vortex2.refine_run --src ../data/work/house_v2 --dst ../web/public/scenes/house4
"""
from __future__ import annotations
import argparse, json, pickle, time
from pathlib import Path
import numpy as np
from scipy import ndimage

from vortex2.refine import to_world_frame, backproject, consistency_mask, detect_planes, snap_depth
from vortex2.refuse import edge_ok


def predicted_fill(points, colors, plane, cell=0.05, close_m=0.8):
    """Fill holes inside a plane's observed extent. Returns (pts, cols) of PREDICTED samples."""
    n = plane["n"]
    a = np.cross(n, [0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0]); a /= np.linalg.norm(a)
    b = np.cross(n, a)
    sd = points @ n + plane["d"]
    sel = np.abs(sd) < 0.04
    if sel.sum() < 500:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.uint8)
    P, C = points[sel], colors[sel]
    u, v = P @ a, P @ b
    u0, v0 = u.min(), v.min()
    iu, iv = ((u - u0) / cell).astype(int), ((v - v0) / cell).astype(int)
    Hh, Ww = iv.max() + 1, iu.max() + 1
    if Hh * Ww > 6_000_000:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.uint8)
    occ = np.zeros((Hh, Ww), bool)
    occ[iv, iu] = True
    r = int(close_m / cell)
    pad = np.pad(occ, r)
    closed = ndimage.binary_closing(pad, structure=ndimage.generate_binary_structure(2, 1), iterations=r)[r:-r, r:-r]
    new = closed & ~occ
    if not new.any():
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.uint8)
    # colour of each new cell = colour of the nearest observed cell
    colimg = np.zeros((Hh, Ww, 3), np.float32)
    cnt = np.zeros((Hh, Ww), np.float32)
    np.add.at(colimg, (iv, iu), C.astype(np.float32)); np.add.at(cnt, (iv, iu), 1)
    colimg /= np.maximum(cnt, 1)[..., None]
    _, (ni, nj) = ndimage.distance_transform_edt(~occ, return_indices=True)
    jj, ii = np.nonzero(new)
    cc = colimg[ni[jj, ii], nj[jj, ii]]
    uu, vv = u0 + (ii + 0.5) * cell, v0 + (jj + 0.5) * cell
    d0 = -plane["d"]
    pts = uu[:, None] * a + vv[:, None] * b + d0 * n
    return pts.astype(np.float32), cc.astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--conf-keep", type=float, default=0.95)
    ap.add_argument("--edge-rel", type=float, default=0.12)
    ap.add_argument("--support", type=int, default=2)
    ap.add_argument("--no-consistency", action="store_true")
    ap.add_argument("--no-planes", action="store_true")
    ap.add_argument("--cloud-voxel", type=float, default=0.015)
    ap.add_argument("--outlier-nb", type=int, default=8)
    ap.add_argument("--nav-cell", type=float, default=0.1)
    ap.add_argument("--no-pois", action="store_true")
    ap.add_argument("--name", default="")
    ap.add_argument("--detail", action="store_true", help="transfer fine detail from a sharp monocular depth model")
    ap.add_argument("--detail-model", default="depth-anything/Depth-Anything-V2-Base-hf")
    ap.add_argument("--rescale", type=float, default=1.0, help="multiply model scale (e.g. 1.0/0.45 if the camera height guess changes)")
    a = ap.parse_args()
    from bench.harness import fuse_tsdf
    src, dst = Path(a.src), Path(a.dst)
    dst.mkdir(parents=True, exist_ok=True)
    d = pickle.load(open(src / "views.pkl", "rb"))
    V, R, shift, k = d["views"], d["R"], d["shift"], d["k"] * a.rescale
    n = len(V)
    stats = {}

    from vortex2.nav_grid import estimate_yaw, rot_y, build_nav, grid_stats, save_nav
    if a.detail:
        from vortex2.depth_refine import detail_transfer
        t = time.time()
        clipped = []
        for v in V:
            v["depth"], c = detail_transfer(v["depth"], v["conf"], v["rgb"], a.detail_model)
            clipped.append(c)
        stats["detail_model"] = a.detail_model
        stats["detail_clipped_pct"] = round(100 * float(np.mean(clipped)), 1)
        stats["t_detail_s"] = round(time.time() - t, 1)
    for v in V:
        v["valid"] = (v["conf"] >= np.percentile(v["conf"], 100 * (1 - a.conf_keep))) & edge_ok(v["depth"], a.edge_rel)
    # yaw-align the model so walls run along the grid axes (tidy plan view, tidy nav grid)
    probe = []
    for v in V[:: max(1, len(V) // 24)]:
        Rn0, tn0, D0 = to_world_frame(v, R, shift, k)
        pp, _, _ = backproject(D0, v["K"], Rn0, tn0, v["valid"])
        probe.append(pp[::7])
    theta = estimate_yaw(np.concatenate(probe))
    R = rot_y(theta) @ R
    stats["yaw_deg"] = round(float(np.degrees(theta)), 1)
    cams, depths, Ks = [], [], []
    for v in V:
        Rn, tn, D = to_world_frame(v, R, shift, k)
        cams.append((Rn, tn)); depths.append(D); Ks.append(v["K"])
    stats["pixels_before"] = int(sum(v["valid"].sum() for v in V))

    t = time.time()
    if not a.no_consistency:
        base = [v["valid"] for v in V]
        for i in range(n):
            V[i]["valid"] = consistency_mask(cams, depths, Ks, i, min_support=a.support, base_mask=base[i])
        stats["t_consistency_s"] = round(time.time() - t, 1)
    stats["pixels_after_consistency"] = int(sum(v["valid"].sum() for v in V))

    # gather points for plane detection
    P, C = [], []
    for i, v in enumerate(V):
        p, ys, xs = backproject(depths[i], Ks[i], *cams[i], v["valid"])
        s = slice(None, None, 3)
        P.append(p[s]); C.append(v["rgb"][ys, xs][s])
    P, C = np.concatenate(P), np.concatenate(C)

    planes, pred_p, pred_c = [], [], []
    if not a.no_planes:
        t = time.time()
        planes = detect_planes(P)
        stats["planes"] = [{"kind": p["kind"], "frac": round(p["frac"], 3), "n": p["n"].round(3).tolist()} for p in planes]
        snapped = total = 0
        for i, v in enumerate(V):
            nd, s, tot = snap_depth(depths[i], Ks[i], *cams[i], planes, v["valid"])
            depths[i] = nd; v["depth"] = nd / k
            snapped += s; total += tot
        stats["snapped_pct"] = round(100 * snapped / max(total, 1), 1)
        # recompute points from snapped depth for completion
        P2, C2 = [], []
        for i, v in enumerate(V):
            p, ys, xs = backproject(depths[i], Ks[i], *cams[i], v["valid"])
            P2.append(p[::3]); C2.append(v["rgb"][ys, xs][::3])
        P2, C2 = np.concatenate(P2), np.concatenate(C2)
        for pl in planes:
            cl = 1.0 if pl["kind"] == "horizontal" else 0.8
            pp, pc = predicted_fill(P2, C2, pl, close_m=cl)
            pred_p.append(pp); pred_c.append(pc)
        stats["t_planes_s"] = round(time.time() - t, 1)
    if pred_p:
        pp, pc = np.concatenate(pred_p), np.concatenate(pred_c)
        pp.astype(np.float32).tofile(dst / "pred_pos.bin"); pc.tofile(dst / "pred_col.bin")
        stats["predicted_points"] = int(len(pp))
    else:
        for f in ("pred_pos.bin", "pred_col.bin"):
            (dst / f).write_bytes(b"")
        stats["predicted_points"] = 0

    # final cloud + poses + mesh
    Pf, Cf, poses = [], [], []
    up = np.array([0.0, shift, 0.0])
    for i, v in enumerate(V):
        p, ys, xs = backproject(depths[i], Ks[i], *cams[i], v["valid"])
        Pf.append(p.astype(np.float32)); Cf.append(v["rgb"][ys, xs])
        Rn, tn = cams[i]
        c2w = Rn.T @ np.diag([1.0, -1.0, -1.0])
        poses.append({"p": (-Rn.T @ tn).round(4).tolist(), "R": c2w.round(5).ravel().tolist()})
    Pf, Cf = np.concatenate(Pf), np.concatenate(Cf)
    # even-density downsample (random sampling leaves speckle), then drop isolated points
    import open3d as o3d
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(Pf.astype(np.float64)))
    pc.colors = o3d.utility.Vector3dVector(Cf.astype(np.float64) / 255.0)
    pc = pc.voxel_down_sample(a.cloud_voxel)
    n_vox = len(pc.points)
    pc, _ = pc.remove_radius_outlier(nb_points=a.outlier_nb, radius=a.cloud_voxel * 4)
    stats["cloud_after_voxel"] = int(n_vox)
    stats["cloud_after_outlier_removal"] = int(len(pc.points))
    Pc = np.asarray(pc.points).astype(np.float32)
    Cc = (np.asarray(pc.colors) * 255).astype(np.uint8)
    Pc.tofile(dst / "cloud_pos.bin"); Cc.tofile(dst / "cloud_col.bin")
    H, W = V[0]["depth"].shape
    fovy = 2 * np.degrees(np.arctan(H / 2 / V[0]["K"][1, 1]))
    (dst / "poses.json").write_text(json.dumps({"fovy": round(float(fovy), 2), "aspect": round(W / H, 4), "poses": poses}))
    (dst / "cams.json").write_text(json.dumps([p["p"] for p in poses]))
    bounds = (np.percentile(Pf, 0.5, axis=0), np.percentile(Pf, 99.5, axis=0))
    t = time.time()
    grid, g_origin, g_cell = build_nav(V, cams, depths, Ks, bounds, pred_floor=(pp if pred_p else None), cell=a.nav_cell)
    save_nav(dst / "navgrid.json", grid, g_origin, g_cell)
    stats["nav"] = grid_stats(grid)
    stats["t_nav_s"] = round(time.time() - t, 1)
    if not a.no_pois:
        from vortex2.pois import extract_pois
        t = time.time()
        try:
            stats["pois"] = extract_pois(V, cams, depths, Ks, dst / "pois.json")
        except Exception as e:  # detector weights/packages missing: keep the rest of the scene usable
            stats["pois"] = {"error": str(e)[:120]}
        stats["t_pois_s"] = round(time.time() - t, 1)
    t = time.time()
    fuse_tsdf(V, R, shift, k, 0.02, dst / "mesh.ply", bounds)
    stats["t_tsdf_s"] = round(time.time() - t, 1)
    stats["pixels_final"] = int(len(Pf))
    (dst / "info.json").write_text(json.dumps({"name": a.name, "min": bounds[0].round(2).tolist(), "max": bounds[1].round(2).tolist(), **stats}))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
