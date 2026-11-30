"""Semantic POIs: detect objects in the keyframes, lift each mask to 3D, merge detections of the same object across views.

Output (pois.json) matches the web app's POI type:
  {id, label, kind:'object', position:[x,z], bbox:[minx,minz,maxx,maxz], tags:[...], support:<views>, height:<m>}
Positions are in the levelled, yaw-aligned, metric-scaled world used by the nav grid and the mesh.
"""
from __future__ import annotations
import json
import numpy as np

# COCO classes that make useful indoor destinations -> (label, search tags)
KEEP = {
    56: ("Chair", ["seating", "seat"]), 57: ("Sofa", ["couch", "seating", "sit"]), 58: ("Plant", ["potted plant"]),
    59: ("Bed", ["sleep"]), 60: ("Dining Table", ["table", "desk"]), 61: ("Toilet", ["restroom", "washroom"]),
    62: ("TV", ["television", "screen"]), 63: ("Laptop", ["computer"]), 68: ("Microwave", ["kitchen"]),
    69: ("Oven", ["kitchen"]), 71: ("Sink", ["washroom", "kitchen"]), 72: ("Refrigerator", ["fridge", "kitchen"]),
    75: ("Vase", ["decor"]), 74: ("Clock", ["time"]),
}


def detect_views(V, cams, depths, Ks, weights="yolo11s-seg.pt", conf=0.3, every=2, min_pts=60):
    """Returns a list of per-view detections: dict(cls, conf, view, c (3,), lo (3,), hi (3,), n)."""
    from ultralytics import YOLO
    model = YOLO(weights)
    dets = []
    for i in range(0, len(V), every):
        v = V[i]
        rgb = v["rgb"]
        res = model.predict(rgb[:, :, ::-1], conf=conf, classes=list(KEEP), retina_masks=False, verbose=False)[0]
        if res.masks is None:
            continue
        H, W = depths[i].shape
        Rn, tn = cams[i]
        K = Ks[i]
        masks = res.masks.data.cpu().numpy()
        for m, c, p in zip(masks, res.boxes.cls.cpu().numpy(), res.boxes.conf.cpu().numpy()):
            mm = np.array(__import__("cv2").resize(m, (W, H), interpolation=__import__("cv2").INTER_NEAREST)) > 0.5
            mm &= v["valid"]
            ys, xs = np.nonzero(mm)
            if len(ys) < min_pts:
                continue
            z = depths[i][ys, xs]
            pc = np.stack([(xs - K[0, 2]) * z / K[0, 0], (ys - K[1, 2]) * z / K[1, 1], z], 1)
            P = (pc - tn) @ Rn
            lo, hi = np.percentile(P, 5, axis=0), np.percentile(P, 95, axis=0)
            dets.append({"cls": int(c), "conf": float(p), "view": i, "c": np.median(P, axis=0), "lo": lo, "hi": hi, "n": int(len(ys))})
    return dets


def merge_detections(dets, eps=0.6, min_views=3):
    """Greedy clustering per class on the floor-plane centroid; keeps clusters seen in >= min_views views."""
    out = []
    for cls in sorted({d["cls"] for d in dets}):
        group = sorted([d for d in dets if d["cls"] == cls], key=lambda d: -d["conf"] * np.log1p(d["n"]))
        clusters = []
        for d in group:
            best, bd = None, eps
            for cl in clusters:
                dist = np.hypot(cl["c"][0] - d["c"][0], cl["c"][2] - d["c"][2])
                if dist < bd:
                    best, bd = cl, dist
            if best is None:
                clusters.append({"c": d["c"].copy(), "members": [d]})
            else:
                best["members"].append(d)
                best["c"] = np.mean([m["c"] for m in best["members"]], axis=0)
        n = 0
        for cl in clusters:
            views = {m["view"] for m in cl["members"]}
            if len(views) < min_views:
                continue
            lo = np.median([m["lo"] for m in cl["members"]], axis=0)
            hi = np.median([m["hi"] for m in cl["members"]], axis=0)
            n += 1
            label, tags = KEEP[cls]
            out.append({
                "id": f"{label.lower().replace(' ', '-')}-{n}", "label": label, "kind": "object",
                "position": [round(float(cl["c"][0]), 2), round(float(cl["c"][2]), 2)],
                "bbox": [round(float(lo[0]), 2), round(float(lo[2]), 2), round(float(hi[0]), 2), round(float(hi[2]), 2)],
                "tags": tags, "support": len(views), "height": round(float(hi[1]), 2),
            })
    return out


def extract_pois(V, cams, depths, Ks, path, **kw):
    dets = detect_views(V, cams, depths, Ks, **kw)
    pois = merge_detections(dets)
    json.dump(pois, open(path, "w"), indent=1)
    return {"raw_detections": len(dets), "pois": len(pois), "by_label": {l: sum(p["label"] == l for p in pois) for l in sorted({p["label"] for p in pois})}}
