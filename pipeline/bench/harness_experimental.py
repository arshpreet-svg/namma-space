"""Bake-off harness: run a reconstruction backend on one clip and score it.

Usage (from pipeline/):
    python -m bench.harness --clip ../data/raw/room1.mp4 --backend vggt \
        --truth ../data/raw/room1_truth.json --out ../data/work/room1_vggt

truth json: {"distances": [{"name": "wall A", "a": [x,y,z], "b": [x,y,z], "metres": 4.60}, ...]}
  where a/b are picked points in the reconstructed (levelled) cloud, OR
        {"floor_area_m2": 14.2, "room_length_m": 4.6} for a coarse check when points aren't picked.

Metrics written to <out>/metrics.json: wall time, peak VRAM, point count, floor-plane flatness,
scale error vs tape, nav-grid free/blocked/unknown fractions.
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
import numpy as np
import torch

from vortex2.keyframes import select_keyframes
from vortex2.navgrid import build_grid, save_grid, FREE, BLOCKED, UNKNOWN


def level_to_floor(points: np.ndarray, cam_heights_hint: float | None = None, iters: int = 400, tol: float = 0.04,
                   up_prior: np.ndarray | None = None, max_tilt_deg: float = 12.0, cams: np.ndarray | None = None):
    """RANSAC the dominant horizontal-ish plane and rotate so it becomes y=0 with +y up.
    Assumes the floor is the large plane facing the cameras' 'down' side (lowest dense plane)."""
    rng = np.random.default_rng(0)
    n = len(points)
    sub = points[rng.choice(n, min(n, 60000), replace=False)]
    best, best_inl = None, -1
    for _ in range(iters):
        a, b, c = sub[rng.choice(len(sub), 3, replace=False)]
        nrm = np.cross(b - a, c - a)
        l = np.linalg.norm(nrm)
        if l < 1e-9:
            continue
        nrm /= l
        if up_prior is not None and abs(float(nrm @ up_prior)) < np.cos(np.radians(max_tilt_deg)):
            continue  # not roughly horizontal w.r.t. how the phone was held (rejects tall rack faces / walls)
        d = -nrm @ a
        if up_prior is not None and cams is not None:
            sg = 1.0 if nrm @ up_prior > 0 else -1.0
            if np.median(cams @ (sg * nrm) + sg * d) < 0.2:
                continue  # plane is not below the phone: ceiling or rack top, not the floor
        inl = int((np.abs(sub @ nrm + d) < tol).sum())
        if inl > best_inl:
            best, best_inl = (nrm, d), inl
    if best is None:  # no plane passed the priors: floor = prior normal through the low points
        nrm = up_prior.copy()
        hts = sub @ nrm
        d = -float(np.percentile(hts, 3))
        best = (nrm, d)
    nrm, d = best
    # orient normal toward the bulk of the points (floor normal points up into the room)
    if up_prior is not None:
        if nrm @ up_prior < 0:
            nrm, d = -nrm, -d
    elif (points @ nrm + d).mean() < 0:
        nrm, d = -nrm, -d
    up = np.array([0.0, 1.0, 0.0])
    v = np.cross(nrm, up)
    s, c = np.linalg.norm(v), float(nrm @ up)
    if s < 1e-8:
        R = np.eye(3) if c > 0 else np.diag([1, -1, -1.0])
    else:
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + vx + vx @ vx * ((1 - c) / s**2)
    out = (points @ R.T)
    shift = float(np.median(out[np.abs(points @ nrm + d) < tol, 1]))
    out[:, 1] -= shift
    return out, R, shift


def level_by_walk(points: np.ndarray, cams: np.ndarray, g: np.ndarray):
    """Level a forward walk without trusting plane RANSAC (tall racks/walls out-vote a barely-seen floor).
    g = gravity-up estimate; the floor is the low band of points directly beneath the camera path."""
    up = np.array([0.0, 1.0, 0.0])
    v = np.cross(g, up); sn, c = np.linalg.norm(v), float(g @ up)
    if sn < 1e-8:
        R = np.eye(3) if c > 0 else np.diag([1, -1, -1.0])
    else:
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + vx + vx @ vx * ((1 - c) / sn**2)
    P = points @ R.T; C = cams @ R.T
    L = max(float(np.linalg.norm(C[-1, [0, 2]] - C[0, [0, 2]])), 1e-6)
    from scipy.spatial import cKDTree
    dist, _ = cKDTree(C[:, [0, 2]]).query(P[:, [0, 2]])
    under = (dist < 0.12 * L) & (P[:, 1] < np.median(C[:, 1]))
    floor = float(np.percentile(P[under, 1], 5)) if under.sum() > 200 else float(np.percentile(P[:, 1], 3))
    P[:, 1] -= floor
    return P, R, floor


def fuse_tsdf(views, R, shift, k, voxel, path, bounds):
    """Integrate every view's depth into a TSDF volume (poses already Sim(3)-aligned), applying the
    same floor-levelling rotation/shift and metric scale k that were applied to the points."""
    import open3d as o3d
    # UniformTSDFVolume: the ScalableTSDFVolume in this Open3D wheel returns empty meshes.
    lo, hi = np.asarray(bounds[0]) - 0.3, np.asarray(bounds[1]) + 0.3
    length = float((hi - lo).max())
    res = int(min(448, np.ceil(length / voxel)))
    voxel = length / res
    print(f"tsdf volume {length:.1f} m cube, {res}^3 voxels, voxel {voxel*100:.1f} cm")
    vol = o3d.pipelines.integration.UniformTSDFVolume(
        length=length, resolution=res, sdf_trunc=max(voxel * 4, 0.12),
        color_type=o3d.pipelines.integration.TSDFVolumeColorType.RGB8, origin=lo)
    up_shift = np.array([0.0, shift, 0.0])
    for v in views:
        Rg, tg = v["E"][:3, :3], v["E"][:3, 3]
        Rn = Rg @ R.T
        tn = k * (Rn @ up_shift + tg)
        E = np.eye(4)
        E[:3, :3], E[:3, 3] = Rn, tn
        d = (v["depth"] * k).astype(np.float32)
        d[~v["valid"]] = 0
        h, w = d.shape
        K = v["K"]
        intr = o3d.camera.PinholeCameraIntrinsic(w, h, K[0, 0], K[1, 1], K[0, 2], K[1, 2])
        rgbd = o3d.geometry.RGBDImage.create_from_color_and_depth(
            o3d.geometry.Image(np.ascontiguousarray(v["rgb"])), o3d.geometry.Image(d),
            depth_scale=1.0, depth_trunc=12.0, convert_rgb_to_intensity=False)
        vol.integrate(rgbd, intr, E)
    mesh = vol.extract_triangle_mesh()
    tri_cl, n_tri, _ = mesh.cluster_connected_triangles()
    tri_cl, n_tri = np.asarray(tri_cl), np.asarray(n_tri)
    mesh.remove_triangles_by_mask(n_tri[tri_cl] < 60)
    mesh.remove_unreferenced_vertices()
    mesh.compute_vertex_normals()
    o3d.io.write_triangle_mesh(str(path), mesh)
    print("tsdf mesh:", len(mesh.vertices), "verts", len(mesh.triangles), "tris")


def run_backend(name: str, frames: list[np.ndarray], loop: bool = True) -> dict:
    """Return {'points': (N,3) float32 metres-or-arbitrary, 'colors': (N,3) uint8, 'scale_is_metric': bool}."""
    if name == "vggt":
        from bench.backend_vggt import reconstruct
    elif name == "da3":
        from bench.backend_da3 import reconstruct
    elif name == "colmap_3dgs":
        from bench.backend_colmap import reconstruct
    else:
        raise SystemExit(f"unknown backend {name}")
    if name == "vggt":
        return reconstruct(frames, loop_close=loop)
    return reconstruct(frames)


def score_scale(points: np.ndarray, truth: dict) -> dict:
    res = {}
    if "distances" in truth:
        errs = []
        for d in truth["distances"]:
            got = float(np.linalg.norm(np.array(d["a"]) - np.array(d["b"])))
            errs.append(abs(got - d["metres"]) / d["metres"] * 100)
        res["scale_err_pct_mean"] = float(np.mean(errs))
        res["scale_err_pct_max"] = float(np.max(errs))
    elif "room_length_m" in truth:
        ext = points[:, [0, 2]].max(0) - points[:, [0, 2]].min(0)
        res["room_extent_m"] = [float(ext[0]), float(ext[1])]
        res["scale_err_pct_vs_length"] = float(abs(ext.max() - truth["room_length_m"]) / truth["room_length_m"] * 100)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--backend", required=True, choices=["vggt", "da3", "colmap_3dgs"])
    ap.add_argument("--truth")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-keyframes", type=int, default=160)
    ap.add_argument("--save-views", action="store_true")
    ap.add_argument("--no-loop", action="store_true", help="disable loop closure (clip is not a closed loop)")
    ap.add_argument("--tsdf-voxel", type=float, default=0.02)
    ap.add_argument("--camera-height", type=float, default=1.35, help="metres above floor the phone was held (SOP: 1.35)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    kf = select_keyframes(a.clip, n=a.n_keyframes)
    t_kf = time.time() - t0
    frames = [f for _, f in kf]

    torch.cuda.reset_peak_memory_stats()
    t1 = time.time()
    rec = run_backend(a.backend, frames, loop=not a.no_loop)
    t_rec = time.time() - t1
    peak = torch.cuda.max_memory_allocated() / 2**30

    up_prior = None; walk_gravity = None
    if rec.get("views"):
        # phone 'up' in the reconstruction frame: camera -y axis (OpenCV) mapped to world, averaged over the walk
        ups = np.array([v["E"][:3, :3].T @ np.array([0.0, -1.0, 0.0]) for v in rec["views"]])
        up_prior = ups.mean(0) / np.linalg.norm(ups.mean(0))
        # gravity independent of phone pitch: the camera's right axis and the walking direction are both
        # horizontal, so their cross product is vertical (used when the walk is long enough to have a direction)
        rights = np.array([v["E"][:3, :3].T @ np.array([1.0, 0.0, 0.0]) for v in rec["views"]])
        cc = rec.get("cam_centers")
        if cc is not None and len(cc) > 4 and np.linalg.norm(cc[-1] - cc[0]) > 3 * np.linalg.norm(np.diff(cc, axis=0), axis=1).mean():
            walk = cc[-1] - cc[0]; walk /= np.linalg.norm(walk)
            g = np.cross(rights.mean(0), walk); g /= np.linalg.norm(g)
            if g @ up_prior < 0: g = -g
            if abs(g @ up_prior) > np.cos(np.radians(60)):
                up_prior = g
                walk_gravity = g
    if walk_gravity is not None:
        pts, R, shift = level_by_walk(rec["points"], rec["cam_centers"], walk_gravity)
    else:
        pts, R, shift = level_to_floor(rec["points"], up_prior=up_prior, cams=rec.get("cam_centers"))
    metric = rec.get("scale_is_metric", False)
    cam = None
    k = 1.0
    if not metric and "cam_centers" in rec:
        # camera-height prior from the SOP: phone held at ~1.35 m above the floor
        cam = rec["cam_centers"] @ R.T
        cam[:, 1] -= shift
        k = a.camera_height / max(float(np.median(cam[:, 1])), 1e-6)
        pts = pts * k
        cam = cam * k
        metric = True
    if a.save_views and rec.get("views"):
        import pickle
        pickle.dump({"views": rec["views"], "R": R, "shift": shift, "k": k}, open(out / "views.pkl", "wb"))
    t2 = time.time()
    if rec.get("views"):
        fuse_tsdf(rec["views"], R, shift, k, a.tsdf_voxel, out / "mesh_tsdf.ply", (np.percentile(pts, 0.5, axis=0), np.percentile(pts, 99.5, axis=0)))
    t_tsdf = time.time() - t2
    grid, origin, cell = build_grid(pts)
    save_grid(str(out / "navgrid.json"), grid, origin, cell)
    np.save(out / "points.npy", pts.astype(np.float32))
    if "colors" in rec:
        np.save(out / "colors.npy", rec["colors"])
    if cam is not None:
        np.save(out / "cams.npy", cam.astype(np.float32))

    metrics = {
        "backend": a.backend,
        "keyframes": len(frames),
        "t_keyframes_s": round(t_kf, 1),
        "t_reconstruct_s": round(t_rec, 1),
        "t_tsdf_s": round(t_tsdf, 1),
        "peak_vram_gb": round(peak, 2),
        "points": int(len(pts)),
        "scale_is_metric": metric,
        "loop": rec.get("loop"),
        "grid_free_pct": round(float((grid == FREE).mean() * 100), 1),
        "grid_blocked_pct": round(float((grid == BLOCKED).mean() * 100), 1),
        "grid_unknown_pct": round(float((grid == UNKNOWN).mean() * 100), 1),
        "floor_flatness_m": round(float(np.abs(pts[np.abs(pts[:, 1]) < 0.1, 1]).std()), 4),
    }
    if a.truth:
        metrics.update(score_scale(pts, json.load(open(a.truth))))
    json.dump(metrics, open(out / "metrics.json", "w"), indent=2)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
