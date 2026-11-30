"""Sharpest-frame-per-window keyframe selection (variance of the Laplacian)."""
from __future__ import annotations
import cv2
import numpy as np


def select_keyframes(video_path: str, n: int = 160, max_side: int = 960):
    """Split the clip into n equal windows and keep the sharpest frame of each.

    Returns a list of (frame_index, BGR image resized so the long side is max_side).
    """
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total <= 0:
        raise ValueError(f"cannot read frames from {video_path}")
    n = min(n, total)
    edges = np.linspace(0, total, n + 1).astype(int)
    out = []
    for w in range(n):
        best, best_s, best_i = None, -1.0, -1
        for i in range(edges[w], edges[w + 1]):
            cap.set(cv2.CAP_PROP_POS_FRAMES, i) if i == edges[w] else None
            ok, fr = cap.read()
            if not ok:
                break
            # sharpness on a small grayscale copy keeps this fast on 4K input
            g = cv2.cvtColor(cv2.resize(fr, (0, 0), fx=0.25, fy=0.25), cv2.COLOR_BGR2GRAY)
            s = cv2.Laplacian(g, cv2.CV_64F).var()
            if s > best_s:
                best, best_s, best_i = fr, s, i
        if best is not None:
            h, wd = best.shape[:2]
            k = max_side / max(h, wd)
            if k < 1:
                best = cv2.resize(best, (int(wd * k), int(h * k)), interpolation=cv2.INTER_AREA)
            out.append((best_i, best))
    cap.release()
    return out
