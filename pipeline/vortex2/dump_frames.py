import sys, pickle, cv2, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vortex2.semantics import load_views
V = load_views(sys.argv[1]); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
for i in [int(x) for x in sys.argv[3].split(",")]:
    im = cv2.resize(V[i]["rgb"][:, :, ::-1], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(str(out / f"raw_{i:03d}.png"), V[i]["rgb"][:, :, ::-1])
    for x in range(0, 518, 50):
        cv2.line(im, (x * 2, 0), (x * 2, 587), (0, 255, 255), 1); cv2.putText(im, str(x), (x * 2 + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    for y in range(0, 294, 50):
        cv2.line(im, (0, y * 2), (1035, y * 2), (0, 255, 255), 1); cv2.putText(im, str(y), (2, y * 2 + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    cv2.imwrite(str(out / f"grid_{i:03d}.png"), im)
