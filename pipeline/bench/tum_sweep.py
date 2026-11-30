"""Sweep window/overlap/resolution on a TUM sequence to find the most accurate VGGT configuration that fits 6 GB."""
import json, sys
from pathlib import Path
import torch
from bench.tum_eval import load_sequence, run_vggt, evaluate

seq, n, out = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
frames, gdep, gposes = load_sequence(seq, n)
res = []
for tag, w, win, ov in [("VGGT 518px, 16-frame windows, 6 overlap", 518, 16, 6),
                        ("VGGT 392px, 16-frame windows, 8 overlap", 392, 16, 8),
                        ("VGGT 700px, 12-frame windows, 4 overlap", 700, 12, 4),
                        ("VGGT 392px, 24-frame windows, 8 overlap", 392, 24, 8)]:
    try:
        rec, secs, vram = run_vggt(frames, w, win, ov)
        r = evaluate(rec["views"], rec["cam_centers"], gdep, gposes, tag)
        r.update({"time_s": round(secs, 1), "peak_vram_gb": round(vram, 2)})
    except Exception as e:
        r = {"variant": tag, "error": str(e)[:80]}
    res.append(r); print(json.dumps(r), flush=True)
    json.dump(res, open(out, "w"), indent=1)
    torch.cuda.empty_cache()
