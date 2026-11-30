"""instances.json (vortex2.semantics) -> pois.json (web viewer POI type), plus aisle entry/end zones.
usage: python make_pois.py SCENE_DIR
"""
import json, sys
from collections import Counter
from pathlib import Path

SKIP = {"Light"}                     # ceiling fixtures are not walkable destinations
TAGS = {
    "Pallet Rack": ["rack", "racking", "storage", "pallets"], "Shelf": ["rack", "shelving", "storage", "stock"],
    "Cardboard Box": ["box", "carton", "parcel", "stock"], "Sack": ["bag", "bags", "stock"],
    "Door": ["exit", "entrance", "doorway"], "Stairs": ["staircase", "steps", "upstairs"],
    "Ladder": ["steps", "access"], "Pillar": ["column", "post"], "Forklift": ["truck", "lifter"],
    "Fire Extinguisher": ["fire", "safety", "extinguisher"], "Pallet": ["skid", "pallets"],
}

d = Path(sys.argv[1])
inst = json.loads((d / "instances.json").read_text())
inst = [o for o in inst if o["label"] not in SKIP]
total = Counter(o["label"] for o in inst)
seen = Counter()
pois = []
# order racks/shelves along the walking direction so "Shelf 1" is the first one you pass
cams = json.loads((d / "cams.json").read_text())
c0, c1 = cams[0], cams[-1]
ax, az = c1[0] - c0[0], c1[2] - c0[2]
inst.sort(key=lambda o: (o["label"], (o["position"][0] - c0[0]) * ax + (o["position"][1] - c0[2]) * az))
for o in inst:
    lab = o["label"]
    seen[lab] += 1
    name = f"{lab} {seen[lab]}" if total[lab] > 1 else lab
    p = {"id": o["id"], "label": name, "kind": "object", "position": o["position"],
         "tags": sorted(set(TAGS.get(lab, []) + [lab.lower(), o.get("cat", "")]) - {""}),
         "height": round(max(o["y"]) if "y" in o else 0.8, 2)}
    if o.get("bbox"):
        p["bbox"] = o["bbox"]
    pois.append(p)
# zones from the capture path: where the walk started and where it ended
pois.append({"id": "zone-entry", "label": "Walk start", "kind": "zone", "position": [round(c0[0], 2), round(c0[2], 2)],
             "tags": ["start", "entry", "entrance", "aisle"], "height": 1.0})
pois.append({"id": "zone-end", "label": "Walk end", "kind": "zone", "position": [round(c1[0], 2), round(c1[2], 2)],
             "tags": ["end", "far end", "aisle"], "height": 1.0})
(d / "pois.json").write_text(json.dumps(pois, indent=1))
print(d.name, len(pois), "POIs:", ", ".join(p["label"] for p in pois))
