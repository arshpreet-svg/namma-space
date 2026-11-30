import { NavGrid, PREDICTED, UNKNOWN } from './navgrid';

export interface PathResult {
    points: [number, number][];
    raw: [number, number][];
  length: number;
}

class MinHeap {
  private h: number[] = [];
  private f: Float64Array;
  constructor(size: number) { this.f = new Float64Array(size); }
  get size() { return this.h.length; }
  push(node: number, score: number) {
    this.f[node] = score;
    const h = this.h;
    h.push(node);
    let i = h.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (this.f[h[p]] <= this.f[h[i]]) break;
      [h[p], h[i]] = [h[i], h[p]];
      i = p;
    }
  }
  pop(): number {
    const h = this.h;
    const top = h[0];
    const last = h.pop()!;
    if (h.length) {
      h[0] = last;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1, r = l + 1;
        let m = i;
        if (l < h.length && this.f[h[l]] < this.f[h[m]]) m = l;
        if (r < h.length && this.f[h[r]] < this.f[h[m]]) m = r;
        if (m === i) break;
        [h[m], h[i]] = [h[i], h[m]];
        i = m;
      }
    }
    return top;
  }
}

const SQRT2 = Math.SQRT2;
const DIRS: [number, number, number][] = [
  [1, 0, 1], [-1, 0, 1], [0, 1, 1], [0, -1, 1],
  [1, 1, SQRT2], [1, -1, SQRT2], [-1, 1, SQRT2], [-1, -1, SQRT2],
];

export function findPath(grid: NavGrid, sx: number, sz: number, gx: number, gz: number): PathResult | null {
  const s = grid.nearestFree(...grid.worldToCell(sx, sz));
  const g = grid.nearestFree(...grid.worldToCell(gx, gz));
  if (!s || !g) return null;

  const W = grid.width;
  const N = W * grid.height;
  const gScore = new Float64Array(N).fill(Infinity);
  const came = new Int32Array(N).fill(-1);
  const closed = new Uint8Array(N);
  const open = new MinHeap(N);

  const sIdx = grid.idx(s[0], s[1]);
  const gIdx = grid.idx(g[0], g[1]);
  const heur = (i: number, j: number) => {
    const dx = Math.abs(i - g[0]), dz = Math.abs(j - g[1]);
    return (dx + dz) + (SQRT2 - 2) * Math.min(dx, dz);
  };

  gScore[sIdx] = 0;
  open.push(sIdx, heur(s[0], s[1]));

  while (open.size) {
    const cur = open.pop();
    if (closed[cur]) continue;
    closed[cur] = 1;
    if (cur === gIdx) break;
    const ci = cur % W, cj = (cur / W) | 0;
    for (const [di, dj, cost] of DIRS) {
      const ni = ci + di, nj = cj + dj;
      if (!grid.isFree(ni, nj)) continue;
      if (di !== 0 && dj !== 0 && (!grid.isFree(ci + di, cj) || !grid.isFree(ci, cj + dj))) continue;
      const n = grid.idx(ni, nj);
      if (closed[n]) continue;
      const cs = grid.cells[n];
      const t = gScore[cur] + cost * (cs === PREDICTED ? 1.6 : cs === UNKNOWN ? 4 : 1);
      if (t < gScore[n]) {
        gScore[n] = t;
        came[n] = cur;
        open.push(n, t + heur(ni, nj));
      }
    }
  }

  if (came[gIdx] === -1 && sIdx !== gIdx) return null;

  const rawCells: [number, number][] = [];
  for (let n = gIdx; n !== -1; n = came[n]) rawCells.push(grid.cellToWorld(n % W, (n / W) | 0));
  rawCells.reverse();
  const raw = rawCells;
  const points = smoothPath(grid, raw);
  let length = 0;
  for (let k = 1; k < points.length; k++) length += Math.hypot(points[k][0] - points[k - 1][0], points[k][1] - points[k - 1][1]);
  return { points, raw, length };
}

export function smoothPath(grid: NavGrid, pts: [number, number][]): [number, number][] {
  if (pts.length <= 2) return pts.slice();
  const cum: number[] = [0];
  for (let k = 1; k < pts.length; k++) cum.push(cum[k - 1] + grid.riskLength(pts[k - 1][0], pts[k - 1][1], pts[k][0], pts[k][1]));
  const out: [number, number][] = [pts[0]];
  let anchor = 0;
  while (anchor < pts.length - 1) {
    let far = pts.length - 1;
    for (; far > anchor + 1; far--) {
      const [ax, az] = pts[anchor], [bx, bz] = pts[far];
      if (!grid.lineOfSight(ax, az, bx, bz)) continue;
      if (grid.riskLength(ax, az, bx, bz) <= cum[far] - cum[anchor] + grid.cell * 0.5) break;
    }
    out.push(pts[far]);
    anchor = far;
  }
  return out;
}
