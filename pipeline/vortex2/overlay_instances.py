"""Debug: project instance 3D boxes into keyframes to check them by eye."""
import json, sys, pickle, cv2, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vortex2.semantics import cam_params, load_views
sd = Path(sys.argv[1]); views = sys.argv[2]; out = Path(sys.argv[3]); out.mkdir(exist_ok=True, parents=True)
V = load_views(views); cams, K, H, W = cam_params(sd / "poses.json", V)
ins = json.load(open(sd / "instances.json"))
COL = {"m2f-coco": (90, 255, 120), "m2f-ade": (255, 200, 80), "owlv2": (90, 120, 255)}
for i in [int(x) for x in sys.argv[4].split(",")]:
    img = V[i]["rgb"][:, :, ::-1].copy(); Rn, tn = cams[i]
    for o in ins:
        x0, z0, x1, z1 = o["bbox"]; y0, y1 = o["y"]
        pts = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
        Xc = pts @ Rn.T + tn
        if (Xc[:, 2] < 0.3).any(): continue
        u = K[0, 0] * Xc[:, 0] / Xc[:, 2] + K[0, 2]; v = K[1, 1] * Xc[:, 1] / Xc[:, 2] + K[1, 2]
        if u.max() < 0 or u.min() > W or v.max() < 0 or v.min() > H: continue
        c = COL.get(o["source"], (255, 255, 255))
        cv2.rectangle(img, (int(u.min()), int(v.min())), (int(u.max()), int(v.max())), c, 1)
        cv2.putText(img, o["label"], (int(u.min()), max(10, int(v.min()) - 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, c, 1, cv2.LINE_AA)
    cv2.imwrite(str(out / f"ov_{i:03d}.jpg"), img)
