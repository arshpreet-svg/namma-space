import type { Pt } from './pathfind';

export const PREVIEW_SPEED = 6.5;
export const LEAD = 0.8;
export const TAIL = 1.4;

export function previewTotal(path: Pt[]) {
  let d = 0;
  for (let i = 1; i < path.length; i++) d += Math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]);
  return d;
}

export function previewDuration(path: Pt[]) {
  return LEAD + previewTotal(path) / PREVIEW_SPEED + TAIL;
}

export function previewPoint(path: Pt[], t: number) {
  const total = previewTotal(path);
  const done = t > LEAD + total / PREVIEW_SPEED + TAIL;
  const s = Math.min(total, Math.max(0, t - LEAD) * PREVIEW_SPEED);
  let acc = 0;
  for (let i = 1; i < path.length; i++) {
    const sl = Math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]) || 1e-6;
    if (acc + sl >= s || i === path.length - 1) {
      const k = Math.min(1, (s - acc) / sl);
      return {
        x: path[i - 1][0] + (path[i][0] - path[i - 1][0]) * k,
        z: path[i - 1][1] + (path[i][1] - path[i - 1][1]) * k,
        tx: (path[i][0] - path[i - 1][0]) / sl,
        tz: (path[i][1] - path[i - 1][1]) / sl,
        done,
      };
    }
    acc += sl;
  }
  return { x: path[0][0], z: path[0][1], tx: 0, tz: -1, done: true };
}
