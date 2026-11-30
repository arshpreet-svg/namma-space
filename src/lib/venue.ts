export type Cat =
  | 'reception'
  | 'meeting'
  | 'cafe'
  | 'lounge'
  | 'restroom'
  | 'server'
  | 'exit'
  | 'lift'
  | 'desk'
  | 'storage'
  | 'aisle'
  | 'object'
  | 'pin';

export type Poi = {
  id: string;
  name: string;
  cat: Cat;
  x: number;
  z: number;
  h: number;
  zone: string;
  desc: string;
  tags: string[];
  kind: string;
  bbox?: [number, number, number, number];
};

export type Zone = { name: string; x1: number; z1: number; x2: number; z2: number; tint: string; color: string };

export const CAT_COLOR: Record<Cat, string> = {
  meeting: '#5b8cff',
  cafe: '#ffb02e',
  lounge: '#b98cff',
  restroom: '#2fd9c8',
  reception: '#7cc4ff',
  server: '#ff5568',
  exit: '#3ee68c',
  lift: '#b4c0e0',
  desk: '#ff8f5b',
  storage: '#e0c46a',
  aisle: '#6ad0ff',
  object: '#9fb0d8',
  pin: '#ffffff',
};

export const SIZE = { w: 1, d: 1, x0: 0, z0: 0 };
export const SPAWN = { x: 0, z: 0, yaw: 0 };
export const SCENE = { id: '', name: '', eye: 1.4, minY: 0, maxY: 3, minX: 0, maxX: 1, minZ: 0, maxZ: 1 };
export const ZONES: Zone[] = [];
export const POIS: Poi[] = [];

export type RawPoi = {
  id: string;
  label: string;
  kind: string;
  position: [number, number];
  height?: number;
  bbox?: [number, number, number, number];
  tags?: string[];
};

const CAT_RULES: [RegExp, Cat][] = [
  [/door|exit|entrance|gate/, 'exit'],
  [/lift|elevator|stair|ladder|escalator/, 'lift'],
  [/toilet|restroom|washroom|bathroom|\bwc\b/, 'restroom'],
  [/server|network|rack room/, 'server'],
  [/cafe|kitchen|pantry|canteen|coffee|food/, 'cafe'],
  [/counter|reception|front desk|help desk/, 'reception'],
  [/chair|seat|sofa|couch|bench|stool/, 'lounge'],
  [/desk|monitor|computer|laptop|workstation|screen|keyboard/, 'desk'],
  [/table|meeting|conference|boardroom/, 'meeting'],
  [/shelf|shelv|pallet|cabinet|locker|storage|sack|carton|cardboard|box|crate|bin/, 'storage'],
  [/aisle|walk|corridor|hall/, 'aisle'],
];

export function catOf(label: string, tags: string[] = []): Cat {
  const l = label.toLowerCase();
  for (const [re, cat] of CAT_RULES) if (re.test(l)) return cat;
  const t = tags.join(' ').toLowerCase();
  for (const [re, cat] of CAT_RULES) if (re.test(t)) return cat;
  return 'object';
}

export function setScene(
  id: string,
  info: { name?: string; min: number[]; max: number[] },
  eye: number,
  spawn: { x: number; z: number; yaw: number },
  grid: { originX: number; originZ: number; width: number; height: number; cell: number },
  raw: RawPoi[],
) {
  SCENE.id = id;
  SCENE.name = info.name ?? id;
  SCENE.eye = eye;
  SCENE.minX = info.min[0];
  SCENE.minY = info.min[1];
  SCENE.minZ = info.min[2];
  SCENE.maxX = info.max[0];
  SCENE.maxY = info.max[1];
  SCENE.maxZ = info.max[2];
  SIZE.x0 = grid.originX;
  SIZE.z0 = grid.originZ;
  SIZE.w = grid.width * grid.cell;
  SIZE.d = grid.height * grid.cell;
  Object.assign(SPAWN, spawn);
  POIS.length = 0;
  const seen = new Set<string>();
  for (const r of raw) {
    if (seen.has(r.id)) continue;
    seen.add(r.id);
    const tags = r.tags ?? [];
    const cat = catOf(r.label, tags);
    const h = r.height ?? 0.7;
    POIS.push({
      id: r.id,
      name: r.label,
      cat,
      x: r.position[0],
      z: r.position[1],
      h,
      zone: '',
      desc: describe(r, cat, h),
      tags,
      kind: r.kind,
      bbox: r.bbox,
    });
  }
  for (const p of POIS) p.zone = zoneAt(p.x, p.z);
}

function describe(r: RawPoi, cat: Cat, h: number) {
  if (r.kind === 'zone') return 'Marked position along the scanned route.';
  const size = r.bbox ? `${(r.bbox[2] - r.bbox[0]).toFixed(1)} × ${(r.bbox[3] - r.bbox[1]).toFixed(1)} m footprint` : null;
  const lead = cat === 'object' ? 'Detected object' : 'Detected in the scan';
  return [lead, size, `${h.toFixed(1)} m high`].filter(Boolean).join(' · ') + '.';
}

export let customPoi: Poi | null = null;

export function setCustomPoi(x: number, z: number, name = 'Dropped Pin') {
  customPoi = { id: 'custom', name, cat: 'pin', x, z, h: 0.7, zone: zoneAt(x, z), desc: 'Custom destination.', tags: [], kind: 'pin' };
}

export const poiById = (id: string | null) =>
  id ? (id === 'custom' ? customPoi : POIS.find((p) => p.id === id) ?? null) : null;

export function zoneAt(x: number, z: number): string {
  let best: Poi | null = null;
  let ba = Infinity;
  for (const p of POIS) {
    if (p.kind === 'object' || !p.bbox) continue;
    const b = p.bbox;
    if (x < b[0] || x > b[2] || z < b[1] || z > b[3]) continue;
    const a = (b[2] - b[0]) * (b[3] - b[1]);
    if (a < ba) {
      ba = a;
      best = p;
    }
  }
  return best ? best.name : SCENE.name || 'Scene';
}

const RAW_SYNONYMS: Record<string, string[]> = {
  sofa: ['couch', 'settee', 'seating', 'sit'],
  chair: ['seat', 'seating', 'sit', 'stool'],
  table: ['desk'],
  desk: ['table', 'workstation'],
  toilet: ['restroom', 'washroom', 'bathroom', 'wc', 'loo'],
  restroom: ['toilet', 'washroom', 'bathroom'],
  exit: ['door', 'way out', 'egress'],
  door: ['exit', 'entrance'],
  meeting: ['conference', 'boardroom'],
  reception: ['front desk', 'help desk', 'entrance'],
  kitchen: ['pantry', 'cafeteria'],
  shelf: ['rack', 'shelving', 'racking'],
  rack: ['shelf', 'shelving'],
  stairs: ['staircase', 'steps'],
};

const SYNONYMS: Record<string, string[]> = (() => {
  const m: Record<string, Set<string>> = {};
  const add = (a: string, b: string) => {
    (m[a] ??= new Set()).add(b);
  };
  for (const [k, v] of Object.entries(RAW_SYNONYMS)) for (const w of v) {
    add(k, w);
    add(w, k);
    for (const o of v) if (o !== w) add(w, o);
  }
  return Object.fromEntries(Object.entries(m).map(([k, v]) => [k, [...v]]));
})();

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
const tokens = (s: string) =>
  norm(s)
    .split(' ')
    .filter(Boolean)
    .map((t) => (t.length > 3 && t.endsWith('s') ? t.slice(0, -1) : t));

export function searchPois(query: string): Poi[] {
  const q = tokens(query);
  if (!q.length) return POIS;
  const nq = norm(query);
  const scored: { p: Poi; s: number }[] = [];
  for (const p of POIS) {
    const label = norm(p.name);
    const lt = tokens(p.name);
    const tagt = p.tags.flatMap(tokens);
    let s = 0;
    if (label === nq) s += 100;
    else if (label.includes(nq)) s += 60;
    for (const t of q) {
      if (lt.includes(t)) s += 20;
      else if (lt.some((x) => x.startsWith(t) && t.length >= 2)) s += 12;
      else if ((SYNONYMS[t] ?? []).some((syn) => tokens(syn).every((w) => lt.includes(w)))) s += 9;
      if (tagt.includes(t)) s += 7;
      else if ((SYNONYMS[t] ?? []).some((syn) => tagt.includes(norm(syn)))) s += 4;
      if (p.cat === t) s += 5;
    }
    if (s > 0) scored.push({ p, s });
  }
  scored.sort((a, b) => b.s - a.s);
  return scored.map((e) => e.p);
}

export function catCounts() {
  const m = new Map<Cat, number>();
  for (const p of POIS) m.set(p.cat, (m.get(p.cat) ?? 0) + 1);
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}
