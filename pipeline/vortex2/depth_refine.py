"""Fine-detail depth: transfer local detail from a sharp relative-depth model onto VGGT's consistent depth.

VGGT gives globally consistent, metric-aligned depth but smooths thin structures (chair legs, rails).
A monocular model such as Depth Anything V2 gives sharp edges but only up to an unknown affine map of inverse depth.
Per view we
  1. fit inv_vggt ~ a * disp + b on confident pixels (robust, iteratively re-weighted),
  2. split both inverse-depth maps into low and high frequency,
  3. output  low(inv_vggt) + clip(high(aligned_disp)),
so the global shape/scale stays VGGT's and only local detail is added. Detail amplitude is clipped so a bad
monocular prediction cannot move a surface by more than `max_rel` of its inverse depth.
"""
from __future__ import annotations
import numpy as np
import cv2
import torch

_MODEL = {}


def load(name="depth-anything/Depth-Anything-V2-Base-hf", device="cuda"):
    if name not in _MODEL:
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        proc = AutoImageProcessor.from_pretrained(name)
        model = AutoModelForDepthEstimation.from_pretrained(name, torch_dtype=torch.float16).to(device).eval()
        _MODEL[name] = (proc, model)
    return _MODEL[name]


@torch.no_grad()
def relative_disparity(rgb: np.ndarray, name: str, scale: float = 2.0, device="cuda") -> np.ndarray:
    """rgb HxWx3 uint8 -> HxW float32 relative inverse depth (larger = closer), computed at `scale` x resolution."""
    proc, model = load(name, device)
    H, W = rgb.shape[:2]
    big = cv2.resize(rgb, (int(W * scale) // 14 * 14, int(H * scale) // 14 * 14), interpolation=cv2.INTER_CUBIC)
    inp = proc(images=big, return_tensors="pt", do_resize=False)
    out = model(pixel_values=inp["pixel_values"].to(device, torch.float16)).predicted_depth
    d = out[0].float().cpu().numpy()
    return cv2.resize(d, (W, H), interpolation=cv2.INTER_AREA)


def fit_affine(disp, inv, weight_mask, iters=4):
    x, y = disp[weight_mask], inv[weight_mask]
    if len(x) < 500:
        return None
    a, b = np.polyfit(x, y, 1)
    for _ in range(iters):
        r = np.abs(a * x + b - y)
        w = 1.0 / np.maximum(r, np.percentile(r, 30) + 1e-6)
        a, b = np.polyfit(x, y, 1, w=np.sqrt(w))
    return float(a), float(b)


def detail_transfer(depth, conf, rgb, name, sigma=4.0, max_rel=0.25, conf_pct=60, scale=2.0):
    """Returns refined depth (same units as `depth`) and the fraction of pixels whose detail was clipped."""
    disp = relative_disparity(rgb, name, scale=scale)
    inv = 1.0 / np.maximum(depth, 1e-3)
    ok = conf >= np.percentile(conf, conf_pct)
    ab = fit_affine(disp, inv, ok)
    if ab is None or ab[0] <= 0:
        return depth, 0.0
    aligned = ab[0] * disp + ab[1]
    low_v = cv2.GaussianBlur(inv, (0, 0), sigma)
    low_a = cv2.GaussianBlur(aligned, (0, 0), sigma)
    detail = aligned - low_a
    lim = max_rel * np.maximum(low_v, 1e-3)
    clipped = float((np.abs(detail) > lim).mean())
    detail = np.clip(detail, -lim, lim)
    out_inv = np.maximum(low_v + detail, 1e-3)
    return (1.0 / out_inv).astype(np.float32), clipped
