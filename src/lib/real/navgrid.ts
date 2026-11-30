export const FREE = 0;
export const BLOCKED = 1;
export const UNKNOWN = 2;
export const PREDICTED = 3;

export interface GridData {
  cell: number;
  originX: number;
  originZ: number;
  width: number;
  height: number;
    cells: Uint8Array;
}

export class NavGrid {
  readonly cell: number;
  readonly originX: number;
  readonly originZ: number;
  readonly width: number;
  readonly height: number;
  cells: Uint8Array;
    allowPredicted = true;
    allowUnknown = false;

  constructor(d: GridData) {
    this.cell = d.cell;
    this.originX = d.originX;
    this.originZ = d.originZ;
    this.width = d.width;
    this.height = d.height;
    this.cells = d.cells;
  }

  static empty(width: number, height: number, cell = 0.1, originX = 0, originZ = 0, fill = FREE) {
    return new NavGrid({ cell, originX, originZ, width, height, cells: new Uint8Array(width * height).fill(fill) });
  }

  inBounds(i: number, j: number) {
    return i >= 0 && j >= 0 && i < this.width && j < this.height;
  }

  idx(i: number, j: number) {
    return j * this.width + i;
  }

  worldToCell(x: number, z: number): [number, number] {
    return [Math.floor((x - this.originX) / this.cell), Math.floor((z - this.originZ) / this.cell)];
  }

  cellToWorld(i: number, j: number): [number, number] {
    return [this.originX + (i + 0.5) * this.cell, this.originZ + (j + 0.5) * this.cell];
  }

  isFree(i: number, j: number) {
    if (!this.inBounds(i, j)) return false;
    const c = this.cells[this.idx(i, j)];
    return c === FREE || (c === PREDICTED && this.allowPredicted) || (c === UNKNOWN && this.allowUnknown);
  }

    inflate(radius: number, growUnknown = true): NavGrid {
    const r = Math.ceil(radius / this.cell);
    const out = new Uint8Array(this.cells);
    const r2 = (radius / this.cell) ** 2;
    for (let j = 0; j < this.height; j++) {
      for (let i = 0; i < this.width; i++) {
        const c0 = this.cells[this.idx(i, j)];
        if (c0 === FREE || c0 === PREDICTED) continue;
        if (c0 === UNKNOWN && !growUnknown) continue;
        for (let dj = -r; dj <= r; dj++) {
          for (let di = -r; di <= r; di++) {
            if (di * di + dj * dj > r2) continue;
            const a = i + di, b = j + dj;
            if (this.inBounds(a, b) && (out[this.idx(a, b)] === FREE || out[this.idx(a, b)] === PREDICTED)) out[this.idx(a, b)] = BLOCKED;
          }
        }
      }
    }
    const ng = new NavGrid({ ...this, cells: out });
    ng.allowPredicted = this.allowPredicted;
    ng.allowUnknown = this.allowUnknown;
    return ng;
  }

    unknownLength(x0: number, z0: number, x1: number, z1: number): number {
    const dist = Math.hypot(x1 - x0, z1 - z0);
    const steps = Math.max(1, Math.ceil(dist / (this.cell * 0.5)));
    let n = 0;
    for (let s = 0; s <= steps; s++) {
      const t = s / steps;
      const [i, j] = this.worldToCell(x0 + (x1 - x0) * t, z0 + (z1 - z0) * t);
      if (this.inBounds(i, j) && this.cells[this.idx(i, j)] === UNKNOWN) n++;
    }
    return (n * dist) / (steps + 1);
  }

    riskLength(x0: number, z0: number, x1: number, z1: number): number {
    return this.predictedLength(x0, z0, x1, z1) + 3 * this.unknownLength(x0, z0, x1, z1);
  }

    nearestFree(i: number, j: number, maxR = 200): [number, number] | null {
    if (this.isFree(i, j)) return [i, j];
    for (let r = 1; r <= maxR; r++) {
      let best: [number, number] | null = null;
      let bestD = Infinity;
      for (let dj = -r; dj <= r; dj++) {
        for (let di = -r; di <= r; di++) {
          if (Math.max(Math.abs(di), Math.abs(dj)) !== r) continue;
          if (this.isFree(i + di, j + dj)) {
            const d = di * di + dj * dj;
            if (d < bestD) { bestD = d; best = [i + di, j + dj]; }
          }
        }
      }
      if (best) return best;
    }
    return null;
  }

    predictedLength(x0: number, z0: number, x1: number, z1: number): number {
    const dist = Math.hypot(x1 - x0, z1 - z0);
    const steps = Math.max(1, Math.ceil(dist / (this.cell * 0.5)));
    let n = 0;
    for (let s = 0; s <= steps; s++) {
      const t = s / steps;
      const [i, j] = this.worldToCell(x0 + (x1 - x0) * t, z0 + (z1 - z0) * t);
      if (this.inBounds(i, j) && this.cells[this.idx(i, j)] === PREDICTED) n++;
    }
    return (n * dist) / (steps + 1);
  }

    lineOfSight(x0: number, z0: number, x1: number, z1: number): boolean {
    const dist = Math.hypot(x1 - x0, z1 - z0);
    const steps = Math.max(1, Math.ceil(dist / (this.cell * 0.5)));
    for (let s = 0; s <= steps; s++) {
      const t = s / steps;
      const [i, j] = this.worldToCell(x0 + (x1 - x0) * t, z0 + (z1 - z0) * t);
      if (!this.isFree(i, j)) return false;
    }
    return true;
  }

  static fromJSON(o: { cell: number; origin: [number, number]; size: [number, number]; rows: string[] }): NavGrid {
    const [w, h] = o.size;
    const cells = new Uint8Array(w * h);
    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) {
        const c = o.rows[j][i];
        cells[j * w + i] = c === '#' ? BLOCKED : c === '?' ? UNKNOWN : c === ',' ? PREDICTED : FREE;
      }
    }
    return new NavGrid({ cell: o.cell, originX: o.origin[0], originZ: o.origin[1], width: w, height: h, cells });
  }
}
