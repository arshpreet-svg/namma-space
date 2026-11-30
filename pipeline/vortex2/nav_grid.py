"""Navigation grid with explicit confidence states, built from per-view depth + solved camera poses.

Cell states (written to navgrid.json as one character per cell):
  '.'  FREE       observed floor, nothing in the person band above it
  '#'  BLOCKED    observed obstacle between knee and head height (walls, furniture)
  ','  PREDICTED  not seen as floor, but camera rays crossed it at person height without hitting anything,
                  or it is inside a predicted-fill region. Walkable only if the planner allows predicted cells.
  '?'  UNKNOWN    never observed

Also provides yaw alignment so walls run along the grid axes.
"""
from __future__ import annotations
import json
import numpy as np
from scipy import ndimage

FREE, BLOCKED, UNKNOWN, PREDICTED = 0, 1, 2, 3
BAND_LO, BAND_HI = 0.25, 1.8      # obstacle band above the floor (metres)


def estimate_yaw(points: np.ndarray, cell: float = 0.05) -> float:
    """Dominant wall direction (radians, mod 90 deg) from the gradient orientation of the obstacle-band footprint."""
    m = (points[:, 1] > 0.3) & (points[:, 1] < 1.6)
    p = points[m]
    if len(p) < 1000:
        return 0.0
    x0, z0 = p[:, 0].min(), p[:, 2].min()
    W = int((p[:, 0].max() - x0) / cell) + 1
    H = int((p[:, 2].max() - z0) / cell) + 1
    if W * H > 40_000_000:
        return 0.0
    occ = np.zeros((H, W), np.float32)
    np.add.at(occ, (((p[:, 2] - z0) / cell).astype(int), ((p[:, 0] - x0) / cell).astype(int)), 1)
    occ = ndimage.gaussian_filter(np.minimum(occ, 5), 1.0)
    gz, gx = np.gradient(occ)
    mag = np.hypot(gx, gz)
    ang = np.degrees(np.arctan2(gz, gx)) % 90.0
    hist, _ = np.histogram(ang, bins=90, range=(0, 90), weights=mag)
    hist = np.convolve(np.r_[hist[-3:], hist, hist[:3]], np.ones(5) / 5, mode="same")[3:-3]
    return float(np.radians(np.argmax(hist) + 0.5))


def rot_y(theta: float) -> np.ndarray:
    c, s = np.cos(theta), np.sin(theta)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def build_nav(views, cams, depths, Ks, bounds, pred_floor=None, cell=0.1, ray_stride=6, samples=90):
    """views: list with 'valid'; cams: [(Rn, tn)]; depths: scaled depth maps in the same (levelled, yawed) world."""
    lo, hi = bounds
    x0, z0 = lo[0] - 0.5, lo[2] - 0.5
    W = int(np.ceil((hi[0] + 0.5 - x0) / cell))
    H = int(np.ceil((hi[2] + 0.5 - z0) / cell))
    n = W * H
    blocked = np.zeros(n, np.int32)
    floor = np.zeros(n, np.int32)
    carved = np.zeros(n, np.int32)

    def cid(x, z):
        i = np.floor((x - x0) / cell).astype(np.int64)
        j = np.floor((z - z0) / cell).astype(np.int64)
        ok = (i >= 0) & (i < W) & (j >= 0) & (j < H)
        return j * W + i, ok

    ts = np.linspace(0.0, 1.0, samples, endpoint=False)[None, :]
    for v, (Rn, tn), D, K in zip(views, cams, depths, Ks):
        h, w = D.shape
        ys, xs = np.mgrid[0:h:ray_stride, 0:w:ray_stride]
        m = v["valid"][ys, xs]
        ys, xs = ys[m], xs[m]
        z = D[ys, xs]
        pc = np.stack([(xs - K[0, 2]) * z / K[0, 0], (ys - K[1, 2]) * z / K[1, 1], z], 1)
        P = (pc - tn) @ Rn
        c = -Rn.T @ tn
        # evidence at the hit
        ci, ok = cid(P[:, 0], P[:, 2])
        hy = P[:, 1]
        band = ok & (hy > BAND_LO) & (hy < BAND_HI)
        flo = ok & (np.abs(hy) < 0.08)
        blocked += np.bincount(ci[band], minlength=n)
        floor += np.bincount(ci[flo], minlength=n)
        # rays that did NOT end on an obstacle: crossed cells at person height are likely free
        free_ray = ~((hy > BAND_LO) & (hy < BAND_HI))
        if free_ray.any():
            Pf = P[free_ray]
            sx = c[0] + (Pf[:, 0:1] - c[0]) * ts
            sz = c[2] + (Pf[:, 2:3] - c[2]) * ts
            sy = c[1] + (Pf[:, 1:2] - c[1]) * ts
            inband = (sy > BAND_LO) & (sy < BAND_HI)
            idx, ok2 = cid(sx, sz)
            sel = ok2 & inband
            carved += np.bincount(idx[sel], minlength=n)

    grid = np.full(n, UNKNOWN, np.uint8)
    grid[carved >= 3] = PREDICTED
    if pred_floor is not None and len(pred_floor):
        pidx, pok = cid(pred_floor[:, 0], pred_floor[:, 2])
        pf = np.bincount(pidx[pok & (np.abs(pred_floor[:, 1]) < 0.1)], minlength=n)
        grid[(pf >= 1) & (grid == UNKNOWN)] = PREDICTED
    grid[floor >= 2] = FREE
    grid[blocked >= 3] = BLOCKED
    return grid.reshape(H, W), (float(x0), float(z0)), cell


def grid_stats(g: np.ndarray) -> dict:
    t = g.size
    return {"free_pct": round(100 * (g == FREE).sum() / t, 1), "blocked_pct": round(100 * (g == BLOCKED).sum() / t, 1),
            "predicted_pct": round(100 * (g == PREDICTED).sum() / t, 1), "unknown_pct": round(100 * (g == UNKNOWN).sum() / t, 1)}


def save_nav(path, grid, origin, cell):
    ch = {FREE: ".", BLOCKED: "#", UNKNOWN: "?", PREDICTED: ","}
    rows = ["".join(ch[int(v)] for v in r) for r in grid]
    json.dump({"cell": cell, "origin": [origin[0], origin[1]], "size": [grid.shape[1], grid.shape[0]], "rows": rows}, open(path, "w"))
