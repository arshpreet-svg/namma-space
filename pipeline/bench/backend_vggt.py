"""VGGT-1B backend for a 6 GB laptop GPU.

* aggregator in bf16, depth head run one frame at a time (frames_chunk_size=1) -> 700 px wide fits in ~3.6 GB
* overlapping 8-frame windows, Sim(3)-stitched on shared anchor frames
* returns the fused cloud plus per-view depth/pose so a TSDF surface can be integrated afterwards
"""
from __future__ import annotations
import cv2
import numpy as np
import torch

WIN, OVERLAP, WIDTH = 16, 6, 518   # best of the TUM sweep: 3.1 cm ATE (700 px with short windows drifted to 8.8 cm)
CONF_KEEP = 0.6          # keep the most confident 60% of pixels
EDGE_REL = 0.06          # drop pixels whose depth jumps >6% to a neighbour (flying pixels at object edges)
CLOUD_STRIDE = 2


def _prep(frames):
    out = []
    for f in frames:
        h, w = f.shape[:2]
        nh = max(14, int(round(h * WIDTH / w / 14)) * 14)
        r = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2RGB), (WIDTH, nh), interpolation=cv2.INTER_AREA)
        out.append(torch.from_numpy(r).permute(2, 0, 1).float() / 255.0)
    return torch.stack(out)


def umeyama(src, dst):
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s0, d0 = src - mu_s, dst - mu_d
    U, D, Vt = np.linalg.svd(d0.T @ s0 / len(src))
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1
    R = U @ S @ Vt
    s = (D * np.diag(S)).sum() / ((s0**2).sum() / len(src))
    return s, R, mu_d - s * R @ mu_s


def robust_sim3(src, dst, iters=4):
    keep = np.ones(len(src), bool)
    for _ in range(iters):
        s, R, t = umeyama(src[keep], dst[keep])
        err = np.linalg.norm((s * (src @ R.T) + t) - dst, axis=1)
        keep = err < max(np.percentile(err, 70), 1e-9)
    return s, R, t


def edge_mask(depth):
    """True where depth is locally smooth (no large relative jump to any 4-neighbour)."""
    d = depth.astype(np.float32)
    ok = np.ones_like(d, bool)
    for dy, dx in ((0, 1), (1, 0)):
        a = d[: d.shape[0] - dy, : d.shape[1] - dx]
        b = d[dy:, dx:]
        jump = np.abs(a - b) / np.maximum(np.minimum(a, b), 1e-6) > EDGE_REL
        ok[: d.shape[0] - dy, : d.shape[1] - dx] &= ~jump
        ok[dy:, dx:] &= ~jump
    return ok


def find_loop(frames, k=24, min_inliers=45):
    """Best-matching (early, late) frame pair by ORB + fundamental-matrix RANSAC. None if the clip is not a loop."""
    n = len(frames)
    if n < 2 * k:
        k = n // 3
    orb = cv2.ORB_create(1500)
    feats = {}
    for i in list(range(0, k)) + list(range(n - k, n)):
        g = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, (480, int(g.shape[0] * 480 / g.shape[1])))
        feats[i] = orb.detectAndCompute(g, None)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING)
    best = None
    for i in range(0, k):
        for j in range(n - k, n):
            (ka, da), (kb, db) = feats[i], feats[j]
            if da is None or db is None or len(ka) < 30 or len(kb) < 30:
                continue
            good = [m for m, n2 in (p for p in bf.knnMatch(da, db, k=2) if len(p) == 2) if m.distance < 0.75 * n2.distance]
            if len(good) < min_inliers:
                continue
            a = np.float32([ka[m.queryIdx].pt for m in good])
            b = np.float32([kb[m.trainIdx].pt for m in good])
            _, mask = cv2.findFundamentalMat(a, b, cv2.FM_RANSAC, 2.0, 0.99)
            inl = int(mask.sum()) if mask is not None else 0
            if inl >= min_inliers and (best is None or inl > best[2]):
                best = (i, j, inl)
    return best


def _sim_compose_inverse(A, B):
    """D = A o B^-1 for Sim(3) tuples (s, R, t) acting as x' = s R x + t."""
    sA, RA, tA = A
    sB, RB, tB = B
    s = sA / sB
    R = RA @ RB.T
    return s, R, tA - s * R @ tB


def _apply_sim(v, s, R, t):
    """Apply x' = s R x + t to a view (points, depth scale, rigid camera extrinsic)."""
    v["pts"] = s * (v["pts"] @ R.T) + t
    v["depth"] = v["depth"] * s
    Rc, tc = v["E"][:3, :3], v["E"][:3, 3]
    Rn = Rc @ R.T
    v["E"][:3, :3], v["E"][:3, 3] = Rn, s * tc - Rn @ t


@torch.no_grad()
def reconstruct(frames, loop_close=True):
    from vggt.models.vggt import VGGT
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri
    from vggt.utils.geometry import unproject_depth_map_to_point_map

    dev = "cuda"
    model = VGGT.from_pretrained("facebook/VGGT-1B").eval()
    model.track_head = None
    model.point_head = None
    model.aggregator.to(dev).to(torch.bfloat16)
    model.camera_head.to(dev)
    model.depth_head.to(dev)
    imgs = _prep(frames)
    n = len(frames)

    starts = list(range(0, max(1, n - OVERLAP), WIN - OVERLAP))
    if n >= WIN and starts[-1] + WIN < n:
        starts.append(n - WIN)
    starts = sorted(set(max(0, min(s, n - WIN)) for s in starts)) if n >= WIN else [0]

    def infer(idx):
        x = imgs[idx].to(dev)[None]
        with torch.autocast("cuda", dtype=torch.bfloat16):
            toks, ps = model.aggregator(x)
        pose = model.camera_head(toks)[-1]
        depth, conf = model.depth_head(toks, images=x, patch_start_idx=ps, frames_chunk_size=1)
        ext, intr = pose_encoding_to_extri_intri(pose, x.shape[-2:])
        ext, intr = ext[0].float().cpu().numpy(), intr[0].float().cpu().numpy()
        depth, conf = depth[0, ..., 0].float().cpu().numpy(), conf[0].float().cpu().numpy()
        pts = unproject_depth_map_to_point_map(depth[..., None], ext, intr)
        return ext, intr, depth, conf, pts

    views = {}   # frame idx -> dict(depth, conf, E, K, pts)
    for s0 in starts:
        idx = list(range(s0, min(n, s0 + WIN)))
        ext, intr, depth, conf, pts = infer(idx)

        sim = None
        shared = [i for i in idx if i in views]
        if shared:
            src, dst = [], []
            for i in shared:
                k = idx.index(i)
                m = (conf[k] > np.percentile(conf[k], 60)) & (views[i]["conf"] > np.percentile(views[i]["conf"], 60))
                sel = np.flatnonzero(m.ravel())
                sel = sel[:: max(1, len(sel) // 5000)]
                src.append(pts[k].reshape(-1, 3)[sel])
                dst.append(views[i]["pts"].reshape(-1, 3)[sel])
            sim = robust_sim3(np.concatenate(src), np.concatenate(dst))
        for k, i in enumerate(idx):
            if i in views:
                continue
            E = np.eye(4)
            E[:3] = ext[k]
            d, p = depth[k], pts[k]
            if sim is not None:
                s, R, t = sim
                p = s * (p @ R.T) + t
                d = d * s
                Rg = E[:3, :3] @ R.T
                E[:3, :3], E[:3, 3] = Rg, s * E[:3, 3] - Rg @ t
            views[i] = dict(depth=d, conf=conf[k], E=E, K=intr[k], pts=p)
        torch.cuda.empty_cache()

    loop_info = {"closed": False}
    if loop_close and n >= 3 * (WIN // 2):
        pair = find_loop(frames)
        if pair is not None:
            i0, j0, inl = pair
            half = WIN // 2
            A = [i for i in range(i0, min(n, i0 + half))]
            B = [j for j in range(max(0, j0 - half + 1), j0 + 1)]
            if A and B and max(A) < min(B) - 2:
                joint = A + B
                ext, intr, depth, conf, pts = infer(joint)
                torch.cuda.empty_cache()

                def fit(block):
                    src, dst = [], []
                    for i in block:
                        k = joint.index(i)
                        m = (conf[k] > np.percentile(conf[k], 60)) & (views[i]["conf"] > np.percentile(views[i]["conf"], 60))
                        sel = np.flatnonzero(m.ravel())
                        sel = sel[:: max(1, len(sel) // 5000)]
                        src.append(pts[k].reshape(-1, 3)[sel])
                        dst.append(views[i]["pts"].reshape(-1, 3)[sel])
                    return robust_sim3(np.concatenate(src), np.concatenate(dst))

                TA, TB = fit(A), fit(B)
                sD, RD, tD = _sim_compose_inverse(TA, TB)
                from scipy.spatial.transform import Rotation as Rot
                rv = Rot.from_matrix(RD).as_rotvec()
                scale_extent = float(np.linalg.norm(np.ptp(np.stack([views[i]["E"][:3, 3] for i in views]), axis=0)))
                rot_deg = float(np.degrees(np.linalg.norm(rv)))
                # sanity gate: a real loop only needs a SMALL correction; a large one means a false match
                # (e.g. repeating pillars/chairs at the start and end of a forward-only walk)
                plausible = 0.85 < sD < 1.18 and rot_deg < 20.0 and float(np.linalg.norm(tD)) < 0.35 * max(scale_extent, 1e-6)
                info = {"pair": [int(i0), int(j0)], "orb_inliers": int(inl), "scale_correction": round(float(sD), 4),
                        "rotation_deg": round(rot_deg, 2), "translation": round(float(np.linalg.norm(tD)), 4)}
                if plausible:
                    for m_idx in sorted(views):
                        f = float(np.clip((m_idx - i0) / max(1, (j0 - i0)), 0.0, 1.0))
                        if f == 0.0:
                            continue
                        _apply_sim(views[m_idx], sD ** f, Rot.from_rotvec(f * rv).as_matrix(), f * tD)
                    loop_info = {"closed": True, **info}
                else:
                    loop_info = {"closed": False, "rejected": "implausible correction (false loop match)", **info}

    order = sorted(views)
    P, C, cams, vlist = [], [], [], []
    for i in order:
        v = views[i]
        m = (v["conf"] >= np.percentile(v["conf"], 100 * (1 - CONF_KEEP))) & edge_mask(v["depth"])
        rgb = (imgs[i].permute(1, 2, 0).numpy() * 255).astype(np.uint8)
        v["valid"] = m
        v["rgb"] = rgb
        ms = m.copy()
        ms[::CLOUD_STRIDE, ::CLOUD_STRIDE] &= True
        keep = np.zeros_like(m)
        keep[::CLOUD_STRIDE, ::CLOUD_STRIDE] = m[::CLOUD_STRIDE, ::CLOUD_STRIDE]
        P.append(v["pts"][keep])
        C.append(rgb[keep])
        R, t = v["E"][:3, :3], v["E"][:3, 3]
        cams.append(-R.T @ t)
        vlist.append(v)
        del v["pts"]
    return {
        "points": np.concatenate(P).astype(np.float32),
        "colors": np.concatenate(C),
        "cam_centers": np.stack(cams).astype(np.float32),
        "views": vlist,
        "scale_is_metric": False,
        "loop": loop_info,
    }
