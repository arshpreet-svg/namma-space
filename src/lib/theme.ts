export type ThemeName = 'cobalt' | 'neon' | 'ice';

export type Theme = {
  name: ThemeName;
  label: string;
  accent: string;
  hi: string;
  soft: string;
  deep: string;
  cap: string;
  wall: string;
  wallEm: string;
  floor: string;
  bg: string;
  amb: string;
  rgb: string;
  hiRgb: string;
};

export const THEMES: Record<ThemeName, Theme> = {
  cobalt: {
    name: 'cobalt',
    label: 'COBALT',
    accent: '#1f5bff',
    hi: '#5b8cff',
    soft: '#9db9ff',
    deep: '#2a4aa8',
    cap: '#6f98ff',
    wall: '#3a455f',
    wallEm: '#16203d',
    floor: '#1a2133',
    bg: '#07090d',
    amb: '#a9bfff',
    rgb: '31, 91, 255',
    hiRgb: '91, 140, 255',
  },
  neon: {
    name: 'neon',
    label: 'NEON',
    accent: '#ff2d95',
    hi: '#ff6ec0',
    soft: '#ffb8e0',
    deep: '#a1125e',
    cap: '#ff7ac6',
    wall: '#44304f',
    wallEm: '#2c1040',
    floor: '#1d1428',
    bg: '#0a0610',
    amb: '#ffb4e8',
    rgb: '255, 45, 149',
    hiRgb: '255, 110, 192',
  },
  ice: {
    name: 'ice',
    label: 'ICE',
    accent: '#14b4f0',
    hi: '#6fdcff',
    soft: '#d2f4ff',
    deep: '#0b6f9c',
    cap: '#8fe6ff',
    wall: '#4b6678',
    wallEm: '#1a3a4c',
    floor: '#1b2c38',
    bg: '#050f16',
    amb: '#d8f5ff',
    rgb: '20, 180, 240',
    hiRgb: '111, 220, 255',
  },
};

export const THEME_ORDER: ThemeName[] = ['cobalt', 'neon', 'ice'];

export function applyThemeCss(t: Theme) {
  const s = document.documentElement.style;
  s.setProperty('--cobalt', t.accent);
  s.setProperty('--cobalt-hi', t.hi);
  s.setProperty('--cobalt-soft', t.soft);
  s.setProperty('--accent-rgb', t.rgb);
  s.setProperty('--hi-rgb', t.hiRgb);
  s.setProperty('--glow', `0 0 18px rgba(${t.rgb}, 0.55)`);
}

export const hexA = (hex: string, a: number) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
};
