"""Scores 3D instances against hand-labelled 2D boxes by projecting them into the labelled keyframes.

usage: python -m vortex2.eval_instances <scene_dir> <views.pkl> <gt.json> [--baseline pois.json]
A predicted instance counts for a frame only if its centre is visible there (compared with a ray-cast depth render of the mesh).
"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vortex2.semantics import cam_params, load_views, render_depths

GROUP = {"Chair": "seat", "Armchair": "seat", "Sofa": "seat", "Seat": "seat", "Ottoman": "seat", "Bench": "seat", "Stool": "seat", "Bed": "seat",
         "Table": "table", "Coffee Table": "table", "Desk": "table", "Counter": "table", "Dining Table": "table", "Kitchen Island": "table",
         "Plant": "plant", "Flowers": "plant", "Lamp": "lamp", "Chandelier": "lamp", "Light": "lamp", "Painting": "painting", "Mirror": "mirror",
         "Vase": "vase", "Fireplace": "fireplace", "Door": "door"}
MIN = 15


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0


def project_instances(items, Rn, tn, K, H, W, zr):
    out = []
    for o in items:
        g = GROUP.get(o["label"])
        if g is None:
            continue
        x0, z0, x1, z1 = o["bbox"]
        y0, y1 = o["y"]
        pts = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
        Xc = pts @ Rn.T + tn
        if (Xc[:, 2] < 0.3).any():
            continue
        u = K[0, 0] * Xc[:, 0] / Xc[:, 2] + K[0, 2]
        v = K[1, 1] * Xc[:, 1] / Xc[:, 2] + K[1, 2]
        box = [max(0, u.min()), max(0, v.min()), min(W, u.max()), min(H, v.max())]
        if box[2] - box[0] < MIN or box[3] - box[1] < MIN:
            continue
        c = np.array([o["position"][0], (y0 + y1) / 2, o["position"][1]]) @ Rn.T + tn
        ui, vi = int(c[0] * K[0, 0] / c[2] + K[0, 2]), int(c[1] * K[1, 1] / c[2] + K[1, 2])
        if not (0 <= ui < W and 0 <= vi < H):
            continue
        d = c[2] - zr[vi, ui]
        if zr[vi, ui] <= 0 or not (-0.4 < d < 1.2):
            continue  # centre hidden behind other geometry in this view
        out.append((g, box))
    return out


def score(preds, gts, thr):
    res = {}
    for g in sorted({k for k in list(gts) + [p[0] for p in preds]}):
        P = [p[1] for p in preds if p[0] == g]
        G = gts.get(g, [])
        used = set()
        tp = 0
        for p in sorted(P, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):
            best, bj = 0, -1
            for j, gb in enumerate(G):
                if j in used:
                    continue
                s = iou(p, gb)
                if s > best:
                    best, bj = s, j
            if best >= thr:
                used.add(bj)
                tp += 1
        res[g] = (tp, len(P) - tp, len(G) - tp)
    return res


def main():
    sd = Path(sys.argv[1])
    views = sys.argv[2]
    gt = json.load(open(sys.argv[3]))
    base = sys.argv[sys.argv.index("--baseline") + 1] if "--baseline" in sys.argv else None
    import open3d as o3d
    V = load_views(views)
    cams, K, H, W = cam_params(sd / "poses.json", V)
    mesh = o3d.io.read_triangle_mesh(str(sd / "mesh.ply"))
    ids = [int(k) for k in gt if not k.startswith("_")]
    zr_all = render_depths(mesh, [cams[i] for i in ids], K, H, W)
    sets = {"new (Mask2Former + OWLv2)": json.load(open(sd / "instances.json"))}
    if base:
        b = json.load(open(base))
        sets["baseline (YOLO11s-seg)"] = [{"label": p["label"], "bbox": p["bbox"], "y": [0.0, p["height"]], "position": p["position"]} for p in b]
    report = {}
    for name, items in sets.items():
        for thr in (0.3, 0.5):
            tot = {}
            for zr, i in zip(zr_all, ids):
                gts = {g: [b for b in bs if b[2] - b[0] >= MIN and b[3] - b[1] >= MIN] for g, bs in gt[str(i)].items()}
                preds = project_instances(items, cams[i][0], cams[i][1], K, H, W, zr)
                for g, (tp, fp, fn) in score(preds, gts, thr).items():
                    t = tot.setdefault(g, [0, 0, 0])
                    t[0] += tp
                    t[1] += fp
                    t[2] += fn
            report[f"{name} @IoU{thr}"] = tot
    json.dump(report, open(sd / "eval_report.json", "w"), indent=1)
    for k, tot in report.items():
        print("\n" + k)
        TP = FP = FN = 0
        for g, (tp, fp, fn) in sorted(tot.items()):
            p = tp / max(tp + fp, 1)
            r = tp / max(tp + fn, 1)
            print(f"  {g:10s} TP {tp:3d} FP {fp:3d} FN {fn:3d}   P {p:.2f} R {r:.2f}")
            TP += tp
            FP += fp
            FN += fn
        p = TP / max(TP + FP, 1)
        r = TP / max(TP + FN, 1)
        print(f"  {'ALL':10s} TP {TP:3d} FP {FP:3d} FN {FN:3d}   P {p:.2f} R {r:.2f} F1 {2 * p * r / max(p + r, 1e-9):.2f}")


if __name__ == "__main__":
    main()
