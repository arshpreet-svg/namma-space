import { findPath as astar } from './real/astar';
import { nav } from './grid';

export type Pt = [number, number];
export type Risk = { pred: number; unk: number; relaxed: boolean };
export type Route = Pt[] & { risk?: Risk };

export function findPath(sx: number, sz: number, gx: number, gz: number): Route | null {
  const plan = nav.plan;
  const relaxed = nav.relaxed;
  if (!plan || !relaxed) return null;
  const snap = (g: typeof plan, x: number, z: number): Pt | null => {
    const [i, j] = g.worldToCell(x, z);
    const c = g.nearestFree(i, j, 60);
    return c ? g.cellToWorld(c[0], c[1]) : null;
  };
  let used = plan;
  let target = snap(plan, gx, gz);
  let res = target ? astar(plan, sx, sz, target[0], target[1]) : null;
  if (!res) {
    used = relaxed;
    target = snap(relaxed, gx, gz);
    res = target ? astar(relaxed, sx, sz, target[0], target[1]) : null;
  }
  if (!res && nav.tight) {
    used = nav.tight;
    target = snap(nav.tight, gx, gz);
    res = target ? astar(nav.tight, sx, sz, target[0], target[1]) : null;
  }
  if (!res) return null;
  let pred = 0;
  let unk = 0;
  for (let k = 1; k < res.points.length; k++) {
    const [ax, az] = res.points[k - 1];
    const [bx, bz] = res.points[k];
    pred += used.predictedLength(ax, az, bx, bz);
    unk += used.unknownLength(ax, az, bx, bz);
  }
  const out = res.points.map((p) => [p[0], p[1]] as Pt) as Route;
  const len = Math.max(res.length, 0.01);
  out.risk = { pred: Math.round((100 * pred) / len), unk: Math.round((100 * unk) / len), relaxed: used !== plan };
  return out;
}

export function pathLength(p: Pt[]): number {
  let d = 0;
  for (let i = 1; i < p.length; i++) d += Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
  return d;
}
