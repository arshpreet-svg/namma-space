"""Probe: does a VGGT window of S frames fit in VRAM? Run one S per process."""
import sys, time, torch
from vggt.models.vggt import VGGT
S = int(sys.argv[1]); W = int(sys.argv[2]) if len(sys.argv) > 2 else 518
m = VGGT.from_pretrained("facebook/VGGT-1B").eval()
m.track_head = None; m.point_head = None  # depth+camera path; saves memory
m.aggregator.to("cuda").to(torch.bfloat16)
for n in ("camera_head", "depth_head"):
    getattr(m, n).to("cuda")
h = int(round(W * 0.75 / 14)) * 14
x = torch.rand(1, S, 3, h, W, device="cuda")
torch.cuda.reset_peak_memory_stats()
t = time.time()
try:
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
        o = m(x)
    torch.cuda.synchronize()
    print(f"S={S} W={W} OK {time.time()-t:.1f}s peak {torch.cuda.max_memory_allocated()/2**30:.2f} GB shapes",
          {k: tuple(v.shape) for k, v in o.items() if hasattr(v, 'shape')})
except Exception as e:
    print(f"S={S} W={W} FAIL {str(e)[:60]!r} peak {torch.cuda.max_memory_allocated()/2**30:.2f} GB")
