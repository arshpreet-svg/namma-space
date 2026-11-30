import { create } from 'zustand';
import { poiById, setCustomPoi } from './venue';
import type { Cat } from './venue';
import { findPath, pathLength, Pt, Risk } from './pathfind';
import { player, yawToward } from './player';
import { lineClear, nearestFree } from './grid';
import { THEMES, THEME_ORDER, ThemeName, applyThemeCss } from './theme';
import { setMuted, sfx } from './sound';

export type Nav = {
  distance: number;
  eta: number;
  toCorner: number;
  angle: number;
  next: 'left' | 'right' | 'straight' | null;
  progress: number;
};

type Overlay = 'none' | 'search' | 'map' | 'wheel';

export type Feed = { id: number; text: string };
let feedId = 0;

const ls = (k: string) => {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
};
const lsSet = (k: string, v: string) => {
  try {
    localStorage.setItem(k, v);
  } catch {}
};

type State = {
  sceneStatus: 'loading' | 'ready' | 'error';
  sceneProgress: number;
  sceneText: string;
  risk: Risk | null;
  started: boolean;
  locked: boolean;
  overlay: Overlay;
  selectedId: string | null;
  destId: string | null;
  aimedId: string | null;
  path: Pt[];
  nav: Nav | null;
  routeTotal: number;
  arrived: string | null;
  flash: number;
  zone: string;
  help: boolean;
  query: string;
  catFilter: Cat | null;
  cinematic: boolean;
  cineStart: number;
  preview: { start: number; path: Pt[] } | null;
  pingAt: number;
  theme: ThemeName;
  mode: 'dark' | 'light';
  muted: boolean;
  feed: Feed[];
  push: (text: string) => void;
  set: (p: Partial<State>) => void;
  select: (id: string | null) => void;
  startRoute: (id: string) => void;
  routeToPoint: (x: number, z: number, name?: string) => void;
  cancelRoute: () => void;
  teleport: (id: string) => void;
  startPreview: () => void;
  cycleTheme: () => void;
  toggleMode: () => void;
  toggleMute: () => void;
};

const savedTheme = (ls('nm-theme') as ThemeName) in THEMES ? (ls('nm-theme') as ThemeName) : 'cobalt';
const savedMode: 'dark' | 'light' = ls('nm-mode') === 'light' ? 'light' : 'dark';
const savedMute = ls('nm-muted') === '1';
if (typeof document !== 'undefined') document.documentElement.dataset.mode = savedMode;
if (typeof document !== 'undefined') applyThemeCss(THEMES[savedTheme]);
setMuted(savedMute);

export const useStore = create<State>((set, get) => ({
  sceneStatus: 'loading',
  sceneProgress: 0,
  sceneText: 'Starting',
  risk: null,
  started: false,
  locked: false,
  overlay: 'none',
  selectedId: null,
  destId: null,
  aimedId: null,
  path: [],
  nav: null,
  routeTotal: 0,
  arrived: null,
  flash: 0,
  zone: '',
  help: true,
  query: '',
  catFilter: null,
  cinematic: false,
  cineStart: 0,
  preview: null,
  pingAt: 0,
  theme: savedTheme,
  mode: savedMode,
  muted: savedMute,
  feed: [],
  push: (text) => {
    const id = ++feedId;
    set((s) => ({ feed: [...s.feed.slice(-3), { id, text }] }));
    setTimeout(() => set((s) => ({ feed: s.feed.filter((f) => f.id !== id) })), 3800);
  },
  set: (p) => set(p),
  select: (id) => {
    if (id) sfx.select();
    set({ selectedId: id });
  },
  startRoute: (id) => {
    const poi = poiById(id);
    if (!poi) return;
    const p = findPath(player.x, player.z, poi.x, poi.z);
    if (p && p.length > 1) player.turnTarget = yawToward(p[1][0] - player.x, p[1][1] - player.z);
    set({
      destId: id,
      selectedId: null,
      path: p ?? [],
      risk: p?.risk ?? null,
      routeTotal: p ? pathLength(p) : 0,
      arrived: null,
      nav: null,
      pingAt: performance.now(),
    });
    sfx.route();
    get().push(`ROUTE SET · ${poi.name.toUpperCase()}`);
  },
  routeToPoint: (x, z, name) => {
    setCustomPoi(x, z, name);
    get().startRoute('custom');
  },
  cancelRoute: () => {
    if (get().destId) {
      sfx.cancel();
      get().push('ROUTE CANCELLED');
    }
    set({ destId: null, path: [], nav: null, routeTotal: 0, preview: null, risk: null });
  },
  teleport: (id) => {
    const poi = poiById(id);
    if (!poi) return;
    const [sx, sz] = nearestFree(poi.x, poi.z);
    const ddx = poi.x - sx;
    const ddz = poi.z - sz;
    const dd = Math.hypot(ddx, ddz);
    let ux = player.x - poi.x;
    let uz = player.z - poi.z;
    const ul = Math.hypot(ux, uz);
    if (dd > 0.05) {
      ux = -ddx;
      uz = -ddz;
    } else if (ul < 0.01) {
      ux = 0;
      uz = 1;
    }
    const un = Math.hypot(ux, uz) || 1;
    let tx = sx;
    let tz = sz;
    for (const back of [1.6, 1.2, 0.8, 0.4]) {
      const [bx, bz] = nearestFree(sx + (ux / un) * back, sz + (uz / un) * back);
      if (lineClear(bx, bz, sx, sz)) {
        tx = bx;
        tz = bz;
        break;
      }
    }
    player.x = tx;
    player.z = tz;
    player.turnTarget = null;
    if (Math.hypot(poi.x - tx, poi.z - tz) > 0.5) {
      player.yaw = yawToward(poi.x - tx, poi.z - tz);
      player.pitch = 0;
    }
    const s = get();
    sfx.teleport();
    set({ flash: s.flash + 1, selectedId: null, arrived: null });
    get().push(`TELEPORTED · ${poi.name.toUpperCase()}`);
    if (s.destId) get().startRoute(s.destId);
  },
  startPreview: () => {
    const s = get();
    if (!s.destId || s.path.length < 2 || s.cinematic || s.preview) return;
    sfx.preview();
    set({ preview: { start: performance.now(), path: s.path.map((p) => [...p] as Pt) }, overlay: 'none' });
  },
  cycleTheme: () => {
    const i = THEME_ORDER.indexOf(get().theme);
    const next = THEME_ORDER[(i + 1) % THEME_ORDER.length];
    applyThemeCss(THEMES[next]);
    lsSet('nm-theme', next);
    sfx.chip();
    set({ theme: next });
    get().push(`STYLE · ${THEMES[next].label}`);
  },
  toggleMode: () => {
    const next = get().mode === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.mode = next;
    lsSet('nm-mode', next);
    sfx.chip();
    set({ mode: next });
    get().push(next === 'light' ? 'LIGHT MODE' : 'DARK MODE');
  },
  toggleMute: () => {
    const m = !get().muted;
    setMuted(m);
    lsSet('nm-muted', m ? '1' : '0');
    set({ muted: m });
    get().push(m ? 'SOUND OFF' : 'SOUND ON');
  },
}));

export const useTheme = () => THEMES[useStore((s) => s.theme)];
export const themeNow = () => THEMES[useStore.getState().theme];

export const isLight = () => useStore.getState().mode === 'light';
