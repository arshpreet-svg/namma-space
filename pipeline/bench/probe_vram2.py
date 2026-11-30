"""Probe: aggregator in bf16, depth head run one frame at a time (frames_chunk_size=1)."""
import sys, time, torch
from vggt.models.vggt import VGGT
S = int(sys.argv[1]); W = int(sys.argv[2])
m = VGGT.from_pretrained("facebook/VGGT-1B").eval()
m.track_head = None; m.point_head = None
m.aggregator.to("cuda").to(torch.bfloat16)
m.camera_head.to("cuda"); m.depth_head.to("cuda")
h = int(round(W * 0.5625 / 14)) * 14   # 16:9 landscape
x = torch.rand(1, S, 3, h, W, device="cuda")
torch.cuda.reset_peak_memory_stats(); t = time.time()
try:
    with torch.no_grad():
        with torch.autocast("cuda", dtype=torch.bfloat16):
            toks, ps = m.aggregator(x)
        pose = m.camera_head(toks)[-1]
        depth, conf = m.depth_head(toks, images=x, patch_start_idx=ps, frames_chunk_size=1)
    torch.cuda.synchronize()
    print(f"S={S} W={W}x{h} OK {time.time()-t:.1f}s peak {torch.cuda.max_memory_allocated()/2**30:.2f} GB depth {tuple(depth.shape)}")
except Exception as e:
    print(f"S={S} W={W}x{h} FAIL {str(e)[:50]!r} peak {torch.cuda.max_memory_allocated()/2**30:.2f} GB")
