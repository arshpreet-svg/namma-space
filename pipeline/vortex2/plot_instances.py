"""Debug plot: instances over the nav grid (top-down)."""
import json, sys, cv2, numpy as np
from pathlib import Path
sd = Path(sys.argv[1]); out = sys.argv[2]
nav = json.load(open(sd / "navgrid.json")); ins = json.load(open(sd / "instances.json"))
S = 14
w, h = nav["size"]; ox, oz = nav["origin"]; c = nav["cell"]
img = np.zeros((h * S // 1, w * S, 3), np.uint8) + 18
for j, row in enumerate(nav["rows"]):
    for i, ch in enumerate(row):
        col = {"#": (150, 120, 90), "?": (10, 10, 14), ",": (60, 90, 120)}.get(ch, (60, 52, 40))
        cv2.rectangle(img, (i * S, j * S), (i * S + S, j * S + S), col, -1)
COL = {"ade": (255, 200, 80), "m2f-ade": (255, 200, 80), "m2f-coco": (120, 255, 150), "owlv2": (90, 120, 255)}
for o in ins:
    x0, z0, x1, z1 = o["bbox"]; col = COL.get(o["source"], (255, 255, 255))
    p0 = (int((x0 - ox) / c * S), int((z0 - oz) / c * S)); p1 = (int((x1 - ox) / c * S), int((z1 - oz) / c * S))
    cv2.rectangle(img, p0, p1, col, 2)
    cv2.putText(img, f"{o['label']}", (p0[0], max(12, p0[1] - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1, cv2.LINE_AA)
cv2.imwrite(out, img)
print(len(ins), "instances plotted")
