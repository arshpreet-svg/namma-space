import { NavGrid } from './real/navgrid';

export const AGENT_RADIUS = 0.3;

export const nav = {
  grid: null as NavGrid | null,
  plan: null as NavGrid | null,
  relaxed: null as NavGrid | null,
  tight: null as NavGrid | null,
};

export function setGrid(grid: NavGrid) {
  nav.grid = grid;
  nav.plan = grid.inflate(AGENT_RADIUS);
  nav.relaxed = grid.inflate(0.18, false);
  nav.relaxed.allowUnknown = true;
  nav.tight = grid.inflate(0.08, false);
  nav.tight.allowUnknown = true;
}

export function isBlocked(x: number, z: number): boolean {
  const p = nav.plan;
  if (!p) return true;
  const [i, j] = p.worldToCell(x, z);
  return !p.isFree(i, j);
}

export function nearestFree(x: number, z: number): [number, number] {
  const p = nav.plan;
  if (!p) return [x, z];
  const [i, j] = p.worldToCell(x, z);
  const c = p.nearestFree(i, j, 80);
  return c ? p.cellToWorld(c[0], c[1]) : [x, z];
}

export function lineClear(x0: number, z0: number, x1: number, z1: number): boolean {
  const p = nav.plan;
  return p ? p.lineOfSight(x0, z0, x1, z1) : false;
}
