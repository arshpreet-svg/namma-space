"""Rasterise a levelled metric point cloud (Y up, floor at y=0) into the 2D occupancy grid the web app uses.

A cell is BLOCKED if enough points lie between knee and head height (an obstacle a standing person
would hit), FREE if floor points were seen and nothing blocks it, and UNKNOWN otherwise.
"""
from __future__ import annotations
import json
import numpy as np

FREE, BLOCKED, UNKNOWN = 0, 1, 2


def build_grid(points: np.ndarray, cell: float = 0.1, y_lo: float = 0.25, y_hi: float = 1.8,
               min_pts: int = 3, floor_tol: float = 0.08, pad: float = 0.5):
    pts = np.asarray(points, dtype=np.float32)
    x, y, z = pts[:, 0], pts[:, 1], pts[:, 2]
    x0, z0 = x.min() - pad, z.min() - pad
    w = int(np.ceil((x.max() + pad - x0) / cell))
    h = int(np.ceil((z.max() + pad - z0) / cell))
    ix = np.clip(((x - x0) / cell).astype(int), 0, w - 1)
    iz = np.clip(((z - z0) / cell).astype(int), 0, h - 1)

    obst = (y > y_lo) & (y < y_hi)
    floor = np.abs(y) < floor_tol
    occ = np.zeros((h, w), np.int32)
    flo = np.zeros((h, w), np.int32)
    np.add.at(occ, (iz[obst], ix[obst]), 1)
    np.add.at(flo, (iz[floor], ix[floor]), 1)

    grid = np.full((h, w), UNKNOWN, np.uint8)
    grid[flo > 0] = FREE
    grid[occ >= min_pts] = BLOCKED
    return grid, (float(x0), float(z0)), cell


def grid_to_json(grid: np.ndarray, origin, cell: float) -> dict:
    ch = {FREE: ".", BLOCKED: "#", UNKNOWN: "?"}
    rows = ["".join(ch[int(v)] for v in r) for r in grid]
    return {"cell": cell, "origin": [origin[0], origin[1]], "size": [grid.shape[1], grid.shape[0]], "rows": rows}


def save_grid(path: str, grid, origin, cell):
    with open(path, "w") as f:
        json.dump(grid_to_json(grid, origin, cell), f)
