"""Does loop closure help? Runs the best config with loop_close=True on a TUM sequence and compares to the no-loop result."""
import json, sys
from pathlib import Path
import torch
import bench.backend_vggt as bv
from bench.tum_eval import load_sequence, evaluate

seq, n, out = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
frames, gdep, gposes = load_sequence(seq, n)
res = []
for tag, lc in (("loop closure ON", True), ("loop closure OFF", False)):
    torch.cuda.reset_peak_memory_stats()
    rec = bv.reconstruct(frames, loop_close=lc)
    r = evaluate(rec["views"], rec["cam_centers"], gdep, gposes, f"VGGT 518px/16/6 + {tag}")
    r["loop"] = rec.get("loop"); r["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    res.append(r); print(json.dumps(r), flush=True)
    json.dump(res, open(out, "w"), indent=1)
    del rec; torch.cuda.empty_cache()
