import { FREE, BLOCKED, PREDICTED } from './real/navgrid';
import { nav } from './grid';

let cache: HTMLCanvasElement | null = null;
let key: unknown = null;

export function mapCanvas(): HTMLCanvasElement | null {
  const g = nav.grid;
  if (!g) return null;
  if (cache && key === g) return cache;
  const c = document.createElement('canvas');
  c.width = g.width;
  c.height = g.height;
  const ctx = c.getContext('2d')!;
  const img = ctx.createImageData(g.width, g.height);
  for (let i = 0; i < g.cells.length; i++) {
    const v = g.cells[i];
    const [r, gg, b, a] =
      v === FREE ? [34, 46, 72, 255] : v === PREDICTED ? [44, 60, 92, 255] : v === BLOCKED ? [122, 146, 214, 255] : [8, 10, 15, 255];
    img.data[i * 4] = r;
    img.data[i * 4 + 1] = gg;
    img.data[i * 4 + 2] = b;
    img.data[i * 4 + 3] = a;
  }
  ctx.putImageData(img, 0, 0);
  cache = c;
  key = g;
  return c;
}

export function drawMap(ctx: CanvasRenderingContext2D) {
  const g = nav.grid;
  const c = mapCanvas();
  if (!g || !c) return;
  const smooth = ctx.imageSmoothingEnabled;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(c, g.originX, g.originZ, g.width * g.cell, g.height * g.cell);
  ctx.imageSmoothingEnabled = smooth;
}
