"""Semantic labelling of the reconstructed mesh.

1. Mask2Former (ADE20K, 150 classes, Apache-2.0) labels every keyframe: structure (wall, floor, ceiling, door, window)
   plus furniture and decor.
2. OWLv2 (Apache-2.0) open-vocabulary detector finds user-chosen objects the 150-class model does not know.
3. Every mesh vertex collects votes from all keyframes that actually see it (visibility from a ray-cast depth render of
   the mesh), then a k-NN vote smoothing pass cleans isolated errors.
4. Object-class vertices are clustered in 3D into instances with true extents and footprints.

Outputs next to the scene: labels.bin (uint8 per vertex, PLY vertex order), classes.json, instances.json.
"""
from __future__ import annotations
import argparse, json, pickle, time
from pathlib import Path
import numpy as np

STRUCT = {"wall", "floor", "ceiling", "door", "windowpane", "stairs", "stairway", "column", "building", "fence", "railing", "screen door"}
# ADE20K names we turn into searchable objects -> (display label, ui category)
OBJECTS = {
    "chair": ("Chair", "seating"), "armchair": ("Armchair", "seating"), "sofa": ("Sofa", "seating"), "ottoman": ("Ottoman", "seating"),
    "stool": ("Stool", "seating"), "bench": ("Bench", "seating"), "seat": ("Seat", "seating"), "bed": ("Bed", "seating"),
    "table": ("Table", "dining"), "coffee table": ("Coffee Table", "dining"), "desk": ("Desk", "dining"), "counter": ("Counter", "dining"),
    "kitchen island": ("Kitchen Island", "dining"), "bar": ("Bar", "dining"),
    "television receiver": ("TV", "display"), "screen": ("Screen", "display"), "monitor": ("Monitor", "display"), "computer": ("Computer", "display"),
    "plant": ("Plant", "plant"), "flower": ("Flowers", "plant"), "tree": ("Tree", "plant"),
    "lamp": ("Lamp", "decor"), "chandelier": ("Chandelier", "decor"), "light": ("Light", "decor"), "sconce": ("Wall Light", "decor"),
    "painting": ("Painting", "decor"), "mirror": ("Mirror", "decor"), "vase": ("Vase", "decor"), "cushion": ("Cushion", "decor"),
    "pillow": ("Pillow", "decor"), "rug": ("Rug", "decor"), "curtain": ("Curtain", "decor"), "fireplace": ("Fireplace", "decor"),
    "sculpture": ("Sculpture", "decor"), "poster": ("Poster", "decor"), "blind": ("Blinds", "decor"), "clock": ("Clock", "decor"),
    "cabinet": ("Cabinet", "storage"), "bookcase": ("Bookcase", "storage"), "shelf": ("Shelf", "storage"), "chest of drawers": ("Drawers", "storage"),
    "wardrobe": ("Wardrobe", "storage"), "refrigerator": ("Refrigerator", "appliance"), "stove": ("Stove", "appliance"), "oven": ("Oven", "appliance"),
    "sink": ("Sink", "appliance"), "washer": ("Washer", "appliance"), "microwave": ("Microwave", "appliance"), "dishwasher": ("Dishwasher", "appliance"),
    "door": ("Door", "access"), "stairs": ("Stairs", "access"), "stairway": ("Stairs", "access"),
}
# which open-vocabulary query counts as the same thing as an ADE label (to avoid duplicate instances)
SAME = {"couch": "sofa", "sofa": "sofa", "armchair": "armchair", "coffee table": "coffee table", "dining table": "table", "table": "table", "side table": "table",
        "floor lamp": "lamp", "table lamp": "lamp", "lamp": "lamp", "painting": "painting", "framed picture": "painting", "potted plant": "plant", "plant": "plant",
        "chandelier": "chandelier", "fireplace": "fireplace", "tv": "television receiver", "television": "television receiver", "vase": "vase",
        "cushion": "cushion", "throw pillow": "pillow", "rug": "rug", "mirror": "mirror", "chair": "chair", "dining chair": "chair", "bar stool": "stool", "stool": "stool"}
SMALL = {"chair", "stool", "seat", "lamp", "cushion", "pillow", "vase", "plant", "flower", "sconce", "armchair", "ottoman", "clock"}  # tight clustering so neighbours stay separate
DEFAULT_VOCAB = ["sofa", "armchair", "coffee table", "side table", "dining table", "dining chair", "bar stool", "floor lamp", "table lamp", "chandelier",
                 "painting", "mirror", "potted plant", "vase", "fireplace", "television", "throw pillow", "rug", "bookshelf", "kitchen island", "refrigerator"]


def palette(n):
    rng = np.random.RandomState(7)
    pal = rng.randint(60, 235, size=(n, 3))
    return pal.astype(np.uint8)


def load_views(views_pkl):
    d = pickle.load(open(views_pkl, "rb"))
    return d["views"]


def cam_params(poses_json, V):
    P = json.loads(Path(poses_json).read_text())
    H, W = V[0]["depth"].shape
    K = V[0]["K"].astype(np.float64)
    D = np.diag([1.0, -1.0, -1.0])
    cams = []
    for p in P["poses"]:
        c2w = np.array(p["R"]).reshape(3, 3)
        Rn = D @ c2w.T
        C = np.array(p["p"])
        cams.append((Rn, -Rn @ C))
    return cams, K, H, W


# ---------------------------------------------------------------- 2D models
def run_mask2former(rgbs, model_id, H, W, batch=4, device="cuda"):
    import torch
    from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation
    proc = AutoImageProcessor.from_pretrained(model_id)
    model = Mask2FormerForUniversalSegmentation.from_pretrained(model_id).to(device).eval().half()
    names = [model.config.id2label[i] for i in range(len(model.config.id2label))]
    lab = np.zeros((len(rgbs), H, W), np.uint8)
    cf = np.zeros((len(rgbs), H, W), np.uint8)
    with torch.no_grad():
        for s in range(0, len(rgbs), batch):
            inp = proc(images=list(rgbs[s:s + batch]), return_tensors="pt")
            inp = {k: v.to(device).half() if v.dtype == torch.float32 else v.to(device) for k, v in inp.items()}
            out = model(**inp)
            cls = out.class_queries_logits.float().softmax(-1)[..., :-1]
            msk = out.masks_queries_logits.float().sigmoid()
            seg = torch.einsum("bqc,bqhw->bchw", cls, msk)
            seg = torch.nn.functional.interpolate(seg, size=(H, W), mode="bilinear", align_corners=False)
            seg = seg / seg.sum(1, keepdim=True).clamp_min(1e-6)
            c, l = seg.max(1)
            lab[s:s + batch] = l.cpu().numpy().astype(np.uint8)
            cf[s:s + batch] = (c.cpu().numpy() * 255).astype(np.uint8)
    del model
    torch.cuda.empty_cache()
    return lab, cf, names


def run_owl(rgbs, vocab, model_id="google/owlv2-base-patch16-ensemble", thr=0.25, device="cuda"):
    """Returns per-view list of (query_index, score, (x0,y0,x1,y1)) in image pixels."""
    import torch
    from PIL import Image
    from transformers import Owlv2Processor, Owlv2ForObjectDetection
    proc = Owlv2Processor.from_pretrained(model_id)
    model = Owlv2ForObjectDetection.from_pretrained(model_id).to(device).eval().half()
    texts = [[f"a photo of a {q}" for q in vocab]]
    res = []
    with torch.no_grad():
        for im in rgbs:
            H, W = im.shape[:2]
            inp = proc(text=texts, images=Image.fromarray(im), return_tensors="pt")
            inp = {k: (v.to(device).half() if v.dtype == torch.float32 else v.to(device)) for k, v in inp.items()}
            out = model(**inp)
            side = max(H, W)
            r = proc.image_processor.post_process_object_detection(out, threshold=thr, target_sizes=torch.tensor([[side, side]], device=device))[0]
            dets = []
            for s, l, b in zip(r["scores"].cpu().numpy(), r["labels"].cpu().numpy(), r["boxes"].cpu().numpy()):
                x0, y0, x1, y1 = np.clip(b, 0, [W, H, W, H])
                if x1 - x0 > 8 and y1 - y0 > 8:
                    dets.append((int(l), float(s), (float(x0), float(y0), float(x1), float(y1))))
            res.append(dets)
    del model
    torch.cuda.empty_cache()
    return res


# ---------------------------------------------------------------- mesh voting
def render_depths(mesh, cams, K, H, W):
    import open3d as o3d
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(mesh))
    out = []
    Kt = o3d.core.Tensor(K, o3d.core.Dtype.Float64)
    for Rn, tn in cams:
        E = np.eye(4)
        E[:3, :3], E[:3, 3] = Rn, tn
        rays = scene.create_rays_pinhole(Kt, o3d.core.Tensor(E, o3d.core.Dtype.Float64), W, H)
        hit = scene.cast_rays(rays)["t_hit"].numpy()
        r = rays.numpy()
        P = r[..., :3] + r[..., 3:] * hit[..., None]
        z = (P @ Rn.T + tn)[..., 2]
        z[~np.isfinite(hit)] = 0
        out.append(z.astype(np.float32))
    return out


def project(Vx, Rn, tn, K):
    Xc = Vx @ Rn.T + tn
    z = Xc[:, 2]
    zz = np.where(z > 1e-6, z, 1e-6)
    u = K[0, 0] * Xc[:, 0] / zz + K[0, 2]
    v = K[1, 1] * Xc[:, 1] / zz + K[1, 2]
    return u, v, z


def vote(Vx, cams, K, H, W, zr, lab, cf, ncls):
    nv = len(Vx)
    votes = np.zeros((nv, ncls), np.float32)
    seen = np.zeros(nv, np.uint16)
    vis_all = []
    for i, (Rn, tn) in enumerate(cams):
        u, v, z = project(Vx, Rn, tn, K)
        ui, vi = np.round(u).astype(int), np.round(v).astype(int)
        ok = (z > 0.1) & (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
        idx = np.nonzero(ok)[0]
        zrend = zr[i][vi[idx], ui[idx]]
        vis = idx[(zrend > 0) & (np.abs(zrend - z[idx]) < 0.04 + 0.02 * z[idx])]
        vis_all.append(vis)
        c = lab[i][vi[vis], ui[vis]]
        w = 0.3 + cf[i][vi[vis], ui[vis]] / 255.0
        np.add.at(votes, (vis, c), w)
        seen[vis] += 1
    return votes, seen, vis_all


def smooth_votes(Vx, votes, k=8, chunk=100000):
    from scipy.spatial import cKDTree
    nn = cKDTree(Vx).query(Vx, k=k)[1]
    out = np.zeros_like(votes)
    for s in range(0, len(Vx), chunk):
        out[s:s + chunk] = votes[nn[s:s + chunk]].sum(1)
    return out


# ---------------------------------------------------------------- instances
def instances_from_vertices(Vx, mask, vis_all, nv, eps=0.14, min_verts=250, min_extent=0.15):  # eps: DBSCAN radius in metres
    import open3d as o3d
    idx = np.nonzero(mask)[0]
    if len(idx) < min_verts:
        return []
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(Vx[idx]))
    lab = np.asarray(pc.cluster_dbscan(eps=eps, min_points=12))
    out = []
    for c in sorted(set(lab) - {-1}):
        sel = idx[lab == c]
        if len(sel) < min_verts:
            continue
        P = Vx[sel]
        lo, hi = P.min(0), P.max(0)
        if max(hi[0] - lo[0], hi[2] - lo[2]) < min_extent:
            continue
        out.append((sel, lo, hi))
    return out


def count_support(sel, vis_all, nv):
    m = np.zeros(nv, bool)
    m[sel] = True
    return int(sum(m[v].sum() > 40 for v in vis_all))


COCO_KEEP = {  # COCO instance class -> (display label, ui category, ade name it replaces)
    "chair": ("Chair", "seating", "chair"), "couch": ("Sofa", "seating", "sofa"), "bed": ("Bed", "seating", "bed"),
    "potted plant": ("Plant", "plant", "plant"), "dining table": ("Table", "dining", "table"), "tv": ("TV", "display", "television receiver"),
    "vase": ("Vase", "decor", "vase"), "clock": ("Clock", "decor", "clock"), "laptop": ("Laptop", "display", "computer"),
    "refrigerator": ("Refrigerator", "appliance", "refrigerator"), "oven": ("Oven", "appliance", "oven"), "sink": ("Sink", "appliance", "sink"),
    "microwave": ("Microwave", "appliance", "microwave"),
}
CFG = {"eps_small": 0.65, "eps_big": 1.2, "overlap": 0.45, "rel_support": 0.12, "min_views": 3, "pool_lo": 7.0, "pool_hi": 93.0}
BIG = {"Table", "Sofa", "Bed", "Rug", "Door", "Stairs", "Curtain", "Fireplace", "Cabinet", "Bookcase", "Coffee Table", "Counter", "Kitchen Island", "Wardrobe", "Refrigerator", "Blinds", "Shelf"}


def run_m2f_instances(rgbs, model_id, H, W, batch=4, device="cuda"):
    import torch
    from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation
    proc = AutoImageProcessor.from_pretrained(model_id)
    model = Mask2FormerForUniversalSegmentation.from_pretrained(model_id).to(device).eval().half()
    names = [model.config.id2label[i] for i in range(len(model.config.id2label))]
    res = []
    with torch.no_grad():
        for s in range(0, len(rgbs), batch):
            ims = list(rgbs[s:s + batch])
            inp = proc(images=ims, return_tensors="pt")
            inp = {k: v.to(device).half() if v.dtype == torch.float32 else v.to(device) for k, v in inp.items()}
            out = model(**inp)
            out.class_queries_logits = out.class_queries_logits.float()
            out.masks_queries_logits = out.masks_queries_logits.float()
            post = proc.post_process_instance_segmentation(out, threshold=0.5, target_sizes=[(H, W)] * len(ims), return_binary_maps=True)
            for r in post:
                items = []
                seg = r["segmentation"].cpu().numpy() if hasattr(r["segmentation"], "cpu") else np.asarray(r["segmentation"])
                for k, info in enumerate(r["segments_info"]):
                    items.append((names[info["label_id"]], float(info["score"]), seg[k] > 0))
                res.append(items)
    del model
    torch.cuda.empty_cache()
    return res, names


def lift(mask, z, cam, K, view, label, cat, conf, source, ade=None, min_px=80):
    import cv2
    m = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    ys, xs = np.nonzero(m & (z > 0))
    if len(ys) < min_px:
        return None
    zz = z[ys, xs]
    band = 1.5 if label in BIG else 0.55  # drop background depth that bleeds in at mask edges
    keep = np.abs(zz - np.median(zz)) < band
    ys, xs, zz = ys[keep], xs[keep], zz[keep]
    if len(ys) < min_px:
        return None
    Rn, tn = cam
    Xc = np.stack([(xs - K[0, 2]) * zz / K[0, 0], (ys - K[1, 2]) * zz / K[1, 1], zz], 1)
    P = (Xc - tn) @ Rn
    return {"label": label, "cat": cat, "view": view, "conf": float(conf), "source": source, "ade": ade, "n": int(len(ys)),
            "c": np.median(P, axis=0), "lo": np.percentile(P, 10, axis=0), "hi": np.percentile(P, 90, axis=0),
            "pts": P[np.random.RandomState(view).choice(len(P), min(len(P), 250), replace=False)]}


def _inter(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def dedupe(out, overlap=None):
    overlap = CFG["overlap"] if overlap is None else overlap
    """Second pass: same-class boxes that mostly overlap, or whose centres nearly coincide, are one object seen from different sides."""
    out = sorted(out, key=lambda o: -o["support"])
    res = []
    for o in out:
        a = (o["bbox"][2] - o["bbox"][0]) * (o["bbox"][3] - o["bbox"][1])
        dup = False
        for p in res:
            if p["label"] != o["label"]:
                continue
            b = (p["bbox"][2] - p["bbox"][0]) * (p["bbox"][3] - p["bbox"][1])
            if _inter(o["bbox"], p["bbox"]) / max(min(a, b), 1e-6) > overlap or np.hypot(o["position"][0] - p["position"][0], o["position"][1] - p["position"][1]) < 0.35:
                dup = True
                p["support"] = max(p["support"], o["support"])
                break
        if not dup:
            res.append(o)
    return res


def merge(dets, floor_y, min_views=None):
    min_views = CFG["min_views"] if min_views is None else min_views
    out = []
    for label in sorted({d["label"] for d in dets}):
        eps = CFG["eps_big"] if label in BIG else CFG["eps_small"]
        group = sorted([d for d in dets if d["label"] == label], key=lambda d: -d["conf"] * np.log1p(d["n"]))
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
        for cl in clusters:
            mem = cl["members"]
            views = {m["view"] for m in mem}
            src0 = max({m["source"] for m in mem}, key=lambda s_: sum(m["source"] == s_ for m in mem))
            if len(views) < (min_views + 1 if src0 == "owlv2" or label not in BIG else min_views):
                continue
            pool = np.concatenate([m["pts"] for m in mem])  # union over every view, so the box covers sides seen from different angles
            lo, hi = np.percentile(pool, CFG["pool_lo"], axis=0), np.percentile(pool, CFG["pool_hi"], axis=0)
            src = max({m["source"] for m in mem}, key=lambda s: sum(m["source"] == s for m in mem))
            out.append({"label": label, "cat": mem[0]["cat"], "source": src, "ade": mem[0]["ade"],
                        "position": [round(float(cl["c"][0]), 2), round(float(cl["c"][2]), 2)],
                        "bbox": [round(float(lo[0]), 2), round(float(lo[2]), 2), round(float(hi[0]), 2), round(float(hi[2]), 2)],
                        "y": [round(float(max(lo[1], floor_y)), 2), round(float(hi[1]), 2)], "support": len(views),
                        "score": round(float(np.mean([m["conf"] for m in mem])), 2)})
    out = dedupe(out)
    top = {}
    for o in out:
        top[o["label"]] = max(top.get(o["label"], 0), o["support"])
    out = [o for o in out if o["support"] >= max(4, CFG["rel_support"] * top[o["label"]])]  # weak detections relative to the class's best-seen instance are noise
    # drop open-vocabulary instances that duplicate something the closed models already found
    keep = []
    for o in out:
        if o["source"] == "owlv2":
            dup = False
            for p in out:
                if p["source"] == "owlv2" or p["label"] != o["label"] and p.get("ade") != o.get("ade"):
                    continue
                ix = max(0, min(o["bbox"][2], p["bbox"][2]) - max(o["bbox"][0], p["bbox"][0])) * max(0, min(o["bbox"][3], p["bbox"][3]) - max(o["bbox"][1], p["bbox"][1]))
                ar = max((o["bbox"][2] - o["bbox"][0]) * (o["bbox"][3] - o["bbox"][1]), 1e-6)
                if ix / ar > 0.3 or np.hypot(o["position"][0] - p["position"][0], o["position"][1] - p["position"][1]) < 0.5:
                    dup = True
                    break
            if dup:
                continue
        keep.append(o)
    return keep


# typical real heights in metres of objects whose size varies little between rooms; used to check the scene's metric scale
HEIGHT_PRIOR = {"Door": 2.0, "Desk": 0.75, "Table": 0.75, "Chair": 0.85, "Sofa": 0.85, "Refrigerator": 1.7}


def estimate_unit(insts, floor_y, min_n=4):
    """Scene units per metre, from instance heights against HEIGHT_PRIOR (median of ratios). None if too little evidence.

    Monocular scale comes from a camera-height prior, so a clip filmed at a different height gives a scene that is
    uniformly too big or too small. Distance thresholds below are in metres and must follow the real scale.
    """
    r = []
    for o in insts:
        h = HEIGHT_PRIOR.get(o["label"])
        if h and o["support"] >= 8:
            r.append(max(o["y"][1] - max(o["y"][0], floor_y), 1e-3) / h)
    return float(np.median(r)) if len(r) >= min_n else None


def rescale_dets(dets, s):
    out = []
    for d in dets:
        e = dict(d)
        for k in ("c", "lo", "hi", "pts"):
            e[k] = d[k] / s
        out.append(e)
    return out


def scale_aware_merge(dets, floor_y, tol=1.25):
    """merge() in metres. If the scene scale is off by more than tol, redo the merge in rescaled units, then map back."""
    insts = merge(dets, floor_y)
    s = estimate_unit(insts, floor_y)
    print("scene scale estimate (units per metre):", None if s is None else round(s, 2), flush=True)
    if s is None or 1 / tol < s < tol:
        return insts, 1.0 if s is None else s
    out = merge(rescale_dets(dets, s), floor_y / s)
    for o in out:
        o["position"] = [round(o["position"][0] * s, 2), round(o["position"][1] * s, 2)]
        o["bbox"] = [round(v * s, 2) for v in o["bbox"]]
        o["y"] = [round(max(v * s, floor_y), 2) if i == 0 else round(v * s, 2) for i, v in enumerate(o["y"])]
    return out, s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True, help="scene dir with mesh.ply and poses.json")
    ap.add_argument("--views", required=True, help="views.pkl with the keyframe rgb images")
    ap.add_argument("--m2f", default="facebook/mask2former-swin-small-ade-semantic")
    ap.add_argument("--vocab", default=",".join(DEFAULT_VOCAB))
    ap.add_argument("--no-owl", action="store_true")
    ap.add_argument("--no-coco", action="store_true")
    ap.add_argument("--scale-fix", action="store_true", help="experimental: estimate scene scale from door/desk/chair heights and merge in metres (off by default: not a clear win on the house scene, see BENCHMARK 7)")
    for k_, v_ in CFG.items():
        ap.add_argument("--" + k_.replace("_", "-"), type=type(v_), default=v_)
    ap.add_argument("--m2f-inst", default="facebook/mask2former-swin-small-coco-instance")
    ap.add_argument("--owl-thr", type=float, default=0.4)
    ap.add_argument("--debug", default="")
    a = ap.parse_args()
    for k_ in CFG:
        CFG[k_] = getattr(a, k_)
    import open3d as o3d
    sd = Path(a.scene)
    t0 = time.time()
    V = load_views(a.views)
    cams, K, H, W = cam_params(sd / "poses.json", V)
    rgbs = np.stack([v["rgb"] for v in V])
    mesh = o3d.io.read_triangle_mesh(str(sd / "mesh.ply"))
    Vx = np.asarray(mesh.vertices)
    nv = len(Vx)
    print("mesh verts", nv, "views", len(V), flush=True)

    lab, cf, names = run_mask2former(rgbs, a.m2f, H, W)
    ncls = len(names)
    print("mask2former done", round(time.time() - t0, 1), "s", flush=True)
    zr = render_depths(mesh, cams, K, H, W)
    votes, seen, vis_all = vote(Vx, cams, K, H, W, zr, lab, cf, ncls)
    print("voting done; verts seen by >=2 views:", round(float((seen >= 2).mean()), 3), flush=True)
    sv = smooth_votes(Vx, votes)
    vlab = sv.argmax(1).astype(np.uint8)
    vconf = sv.max(1) / np.maximum(sv.sum(1), 1e-6)
    vlab[seen == 0] = 255  # never seen by any keyframe
    names_l = [n.split(",")[0].strip() for n in names]
    floor_y = float(np.median(Vx[vlab == names_l.index("floor"), 1])) if (vlab == names_l.index("floor")).any() else 0.0

    # ---- instances: per-view masks lifted through the mesh depth, merged across views
    dets = []
    covered = set()
    if not a.no_coco:
        inst2d, coco_names = run_m2f_instances(rgbs, a.m2f_inst, H, W)
        for i, items in enumerate(inst2d):
            for nm, sc, mk in items:
                if nm not in COCO_KEEP:
                    continue
                covered.add(COCO_KEEP[nm][2])
                d = lift(mk, zr[i], cams[i], K, i, COCO_KEEP[nm][0], COCO_KEEP[nm][1], sc, "m2f-coco")
                if d:
                    dets.append(d)
        print("coco-instance detections", len(dets), round(time.time() - t0, 1), "s", flush=True)
    import cv2
    for ci, nm in enumerate(names_l):
        if nm not in OBJECTS or nm in covered or nm == "door" and False:
            continue
        label, cat = OBJECTS[nm]
        for i in range(len(V)):
            mk = (lab[i] == ci) & (cf[i] > 120)
            if mk.sum() < 200:
                continue
            n, cc = cv2.connectedComponents(mk.astype(np.uint8))
            for j in range(1, n):
                m2 = cc == j
                if m2.sum() < 200:
                    continue
                d = lift(m2, zr[i], cams[i], K, i, label, cat, float(cf[i][m2].mean()) / 255, "m2f-ade", nm)
                if d:
                    dets.append(d)
    print("total 2D detections lifted", len(dets), round(time.time() - t0, 1), "s", flush=True)

    # open vocabulary: boxes lifted with a depth band, same merge
    n_owl = 0
    if not a.no_owl:
        vocab = [q.strip() for q in a.vocab.split(",") if q.strip()]
        odet = run_owl(rgbs, vocab, thr=a.owl_thr)
        print("owl done", sum(len(d) for d in odet), "boxes", round(time.time() - t0, 1), "s", flush=True)
        for i, ds in enumerate(odet):
            for q, s, (x0, y0, x1, y1) in ds:
                mk = np.zeros((H, W), bool)
                mk[int(y0):int(y1), int(x0):int(x1)] = True
                z = zr[i]
                inb = mk & (z > 0)
                if inb.sum() < 150:
                    continue
                zm = np.percentile(z[inb], 30)
                mk &= (np.abs(z - zm) < 0.7)
                qn = vocab[q]
                tgt = SAME.get(qn)
                lbl = OBJECTS[tgt][0] if tgt in OBJECTS else qn.title()
                cat = OBJECTS[tgt][1] if tgt in OBJECTS else "decor"
                d = lift(mk, zr[i], cams[i], K, i, lbl, cat, s, "owlv2", tgt)
                if d:
                    dets.append(d)
    insts, unit = scale_aware_merge(dets, floor_y) if a.scale_fix else (merge(dets, floor_y), 1.0)
    n_owl = sum(o["source"] == "owlv2" for o in insts)
    print("instances", len(insts), "(open-vocab only:", n_owl, ")", round(time.time() - t0, 1), "s", flush=True)

    # export
    cnt: dict = {}
    for k, o in enumerate(sorted(insts, key=lambda o: (o["label"], -o["support"]))):
        cnt[o["label"]] = cnt.get(o["label"], 0) + 1
        o["id"] = f"{o['label'].lower().replace(' ', '-')}-{cnt[o['label']]}"
    insts.sort(key=lambda o: o["id"])
    pal = palette(ncls + 1)
    fixed = {"wall": (138, 150, 178), "floor": (214, 160, 96), "ceiling": (88, 98, 146), "door": (255, 140, 40), "windowpane": (70, 200, 230)}
    for n, c in fixed.items():
        if n in names_l:
            pal[names_l.index(n)] = c
    pal[255 if False else ncls] = (20, 22, 30)
    used = sorted({int(x) for x in np.unique(vlab) if x != 255})
    classes = [{"id": i, "name": names_l[i], "color": [int(c) for c in pal[i]], "kind": "structure" if names_l[i] in STRUCT else ("object" if names_l[i] in OBJECTS else "other"),
                "verts": int((vlab == i).sum())} for i in used]
    (sd / "labels.bin").write_bytes(vlab.tobytes())
    (sd / "classes.json").write_text(json.dumps({"unlabelled": 255, "classes": classes}, indent=1))
    (sd / "instances.json").write_text(json.dumps(insts, indent=1))
    print("classes used", len(used), "instances", len(insts), "total", round(time.time() - t0, 1), "s")
    if a.debug:
        import cv2
        dbg = Path(a.debug)
        dbg.mkdir(parents=True, exist_ok=True)
        for i in range(0, len(V), 16):
            ov_img = (0.55 * rgbs[i] + 0.45 * pal[lab[i]]).astype(np.uint8)
            cv2.imwrite(str(dbg / f"m2f_{i:03d}.jpg"), np.concatenate([rgbs[i], ov_img], 1)[:, :, ::-1])
    json.dump({"seen2": float((seen >= 2).mean()), "ade_instances": len([o for o in insts if o["source"].startswith("m2f")]), "owl_instances": n_owl,
               "by_label": {l: sum(o["label"] == l for o in insts) for l in sorted({o["label"] for o in insts})}}, open(sd / "semantics_stats.json", "w"), indent=1)


if __name__ == "__main__":
    main()
