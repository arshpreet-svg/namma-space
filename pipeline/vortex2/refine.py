"""Geometry refinement on a saved run (views.pkl): remove stray points, flatten and complete planar structure.

Stages (all operate on per-view depth so the TSDF surface benefits automatically):
  1. multi-view consistency - a pixel survives only if its 3D point is confirmed (depth agrees within tol) by
     >= min_support neighbouring views. Floating dots in open space are not confirmed by other views.
  2. plane detection (RANSAC, iterative) - floor, ceiling, walls, large horizontal tops.
  3. plane snapping - depth of pixels lying within snap_tol of a plane is replaced by the exact ray/plane
     intersection, so walls and floors fuse as flat surfaces instead of wavy ones.
  4. predicted fill - holes inside each plane's observed extent are filled (morphological closing on the plane's
     own 2D grid); these cells are exported separately and marked PREDICTED so navigation can treat them differently.
"""
from __future__ import annotations
import numpy as np


def to_world_frame(v, R, shift, k):
    """Per-view camera in the levelled/scaled world: returns Rn, tn (cam = Rn @ world + tn), depth*k."""
    Rg, tg = v["E"][:3, :3], v["E"][:3, 3]
    Rn = Rg @ R.T
    tn = k * (Rn @ np.array([0.0, shift, 0.0]) + tg)
    return Rn, tn, v["depth"] * k


def backproject(depth, K, Rn, tn, mask=None):
    H, W = depth.shape
    ys, xs = np.mgrid[0:H, 0:W]
    if mask is not None:
        ys, xs = ys[mask], xs[mask]
        z = depth[mask]
    else:
        ys, xs, z = ys.ravel(), xs.ravel(), depth.ravel()
    xc = np.stack([(xs - K[0, 2]) * z / K[0, 0], (ys - K[1, 2]) * z / K[1, 1], z], 1)
    return (xc - tn) @ Rn, ys, xs


def consistency_mask(cams, depths, Ks, i, window=4, tol=0.03, min_support=2, base_mask=None):
    """Pixels of view i confirmed by >= min_support of the neighbouring views within +-window."""
    Rn, tn = cams[i]
    D = depths[i]
    mask = np.ones_like(D, bool) if base_mask is None else base_mask
    P, ys, xs = backproject(D, Ks[i], Rn, tn, mask)
    support = np.zeros(len(P), np.int16)
    seen = np.zeros(len(P), np.int16)
    for j in range(max(0, i - window), min(len(cams), i + window + 1)):
        if j == i:
            continue
        Rj, tj = cams[j]
        xc = P @ Rj.T + tj
        z = xc[:, 2]
        Kj = Ks[j]
        with np.errstate(divide="ignore", invalid="ignore"):
            u = np.round(Kj[0, 0] * xc[:, 0] / z + Kj[0, 2]).astype(int)
            w = np.round(Kj[1, 1] * xc[:, 1] / z + Kj[1, 2]).astype(int)
        H, W = depths[j].shape
        vis = (z > 0.05) & (u >= 0) & (u < W) & (w >= 0) & (w < H)
        dj = np.zeros_like(z)
        dj[vis] = depths[j][w[vis], u[vis]]
        ok = vis & (dj > 0) & (np.abs(z - dj) < tol * z)
        seen += vis
        support += ok
    keep = support >= np.minimum(min_support, np.maximum(seen, 1))
    # points never seen by another view are kept only at the sequence ends
    keep &= seen > 0
    out = np.zeros_like(D, bool)
    out[ys[keep], xs[keep]] = True
    return out


def detect_planes(points, max_planes=10, dist=0.03, min_frac=0.015, iters=600, seed=0):
    """Iterative RANSAC. Returns list of dict(n, d, inliers_frac, kind) with n unit normal, plane: n.x + d = 0."""
    import open3d as o3d
    rng = np.random.default_rng(seed)
    pts = points[rng.choice(len(points), min(len(points), 1_500_000), replace=False)]
    pcd = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts.astype(np.float64)))
    n0 = len(pts)
    planes = []
    for _ in range(max_planes):
        if len(pcd.points) < n0 * min_frac:
            break
        model, inl = pcd.segment_plane(distance_threshold=dist, ransac_n=3, num_iterations=iters)
        if len(inl) < n0 * min_frac:
            break
        n = np.array(model[:3]); d = model[3]
        l = np.linalg.norm(n); n, d = n / l, d / l
        ny = abs(n[1])
        kind = "horizontal" if ny > 0.9 else "wall" if ny < 0.25 else "other"
        planes.append({"n": n, "d": d, "frac": len(inl) / n0, "kind": kind})
        pcd = pcd.select_by_index(inl, invert=True)
    return planes


def snap_depth(D, K, Rn, tn, planes, valid, tol=0.04):
    """Replace depth by ray/plane intersection where the 3D point lies within tol of a plane."""
    H, W = D.shape
    P, ys, xs = backproject(D, K, Rn, tn, valid)
    out = D.copy()
    best = np.full(len(P), np.inf)
    cam_c = -Rn.T @ tn
    rays = P - cam_c
    snapped = np.zeros(len(P), bool)
    newz = D[ys, xs].copy()
    for pl in planes:
        sd = P @ pl["n"] + pl["d"]
        denom = rays @ pl["n"]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -(cam_c @ pl["n"] + pl["d"]) / denom
        ok = (np.abs(sd) < tol) & (np.abs(sd) < best) & (np.abs(denom) / np.linalg.norm(rays, axis=1) > 0.12) & (t > 0)
        if not ok.any():
            continue
        Q = cam_c + rays[ok] * t[ok, None]
        zc = (Q @ Rn.T + tn)[:, 2]
        newz[ok] = zc
        best[ok] = np.abs(sd[ok])
        snapped[ok] = True
    out[ys, xs] = newz
    return out, int(snapped.sum()), len(P)
