# Capture SOP v2 - phone video to 3D digital twin

Why v2: the Round 1 SOP gave a metric scale prior and a single loop. Measurements since then (TUM benchmark, house test)
show the two biggest remaining errors are (a) **unseen areas** - forward-only walks leave the sides of rooms empty - and
(b) **drift on long walks**. Everything below targets those two, plus scale confidence.

## Equipment
- One phone, **1x main lens**, 4K or 1080p, 30 fps, **video stabilisation on**, lens wiped clean.
- **Scale marker (new):** an A4 sheet with a printed ArUco marker (or a 1 m folding rule). Place it flat on the floor
  or a wall at the start point, in view for the first 5 seconds. It gives an independent scale check; the 1.35 m
  chest-height prior is the fallback.
- Optional: a second person to keep the space clear.

## Before filming (2 minutes)
1. Lights on, blinds so windows are not blown out; close mirrors/curtains over large glass where possible.
2. Doors open, floor clear of loose cables and bags; people and pets out of the room.
3. Place the scale marker. Note the room and floor name for the POI sheet.

## Walking protocol (one continuous clip, 90-150 s per room or zone)
1. **Start at the doorway, marker in view, hold still 3 s.**
2. **Perimeter pass (60-70% of the time):** walk the walls slowly (about 0.5 m/s), phone at chest height, tilted about
   15 degrees down so the floor stays in frame.
3. **Side-look sweeps (new):** every 2 m, stop for 1 s and pan 45 degrees toward the wall, then 45 degrees back. This is
   what fills the sides of rooms; forward-only walking never sees them.
4. **Corner orbits:** at each corner, a 3 s gentle orbit capturing both walls and the floor corner.
5. **Interior pass:** weave around central furniture so every table, sofa and shelf is seen from at least 3 sides, with
   about 70% overlap between viewpoints. Look under and beside thin furniture (chairs, stools) from 1 m, not only from
   across the room.
6. **Loop closure (required):** return to the exact start point and hold the marker in view again for 3 s. The pipeline
   detects this and removes accumulated drift.
7. **Doorways and hallways:** pause 2 s at each threshold, pan 45 degrees each way, then step through and keep going.
   Reconstruct multi-room spaces as one continuous walk where possible.

## Do / do not
| Do | Do not |
|---|---|
| Move slowly, turn gradually | Whip-pan, run, or point at blank ceilings |
| Keep height roughly constant | Raise/lower the phone mid-walk |
| Re-film any gap shown on the coverage map | Assume forward-only coverage is enough |
| Keep lighting constant | Film into windows with auto-exposure swinging |

## Coverage check (new, after processing)
The pipeline writes a plan-view coverage map with each cell marked observed / predicted / unknown. Any large unknown or
predicted region inside the space means **re-film that area** (a 20-30 s sub-walk that overlaps known parts). Predicted
areas are guesses from wall/floor planes, never ground truth, and navigation can be told not to route through them.

## Quality gate before submitting a clip
- Duration 90-150 s per zone, sharp when paused at random frames.
- Marker visible at start and end; start and end positions match.
- No people or pets in frame; no long stretches of blank wall (add a pan to a textured area).

## Budget (Round 3, per venue zone)
Capture 5-8 min, processing about 10-15 min on the RTX 3050 (518 px, 16-frame windows), POI check 5 min.
