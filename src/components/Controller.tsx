'use client';

import { useEffect } from 'react';
import { useStore, Nav } from '@/lib/store';
import { keys, lockPointer, player, relAngle, unlockPointer } from '@/lib/player';
import { POIS, poiById, zoneAt } from '@/lib/venue';
import { findPath, pathLength } from '@/lib/pathfind';
import { sfx } from '@/lib/sound';

const GAME_KEYS = new Set([
  'KeyW',
  'KeyA',
  'KeyS',
  'KeyD',
  'ArrowUp',
  'ArrowDown',
  'ArrowLeft',
  'ArrowRight',
  'ShiftLeft',
  'ShiftRight',
]);

function turnOf(ax: number, az: number, bx: number, bz: number, cx: number, cz: number) {
  const v1x = bx - ax;
  const v1z = bz - az;
  const v2x = cx - bx;
  const v2z = cz - bz;
  const a = (Math.atan2(v1x * v2z - v1z * v2x, v1x * v2x + v1z * v2z) * 180) / Math.PI;
  if (Math.abs(a) < 35) return 'straight' as const;
  return a > 0 ? ('right' as const) : ('left' as const);
}

export function Controller() {
  useEffect(() => {
    const st = () => useStore.getState();

    const onKeyDown = (e: KeyboardEvent) => {
      const s = st();
      if (!s.started) return;
      if (s.cinematic) {
        e.preventDefault();
        s.set({ cinematic: false });
        return;
      }
      if (s.preview) {
        e.preventDefault();
        s.set({ preview: null, flash: s.flash + 1 });
        return;
      }
      if (s.overlay === 'search') return;
      if (s.overlay === 'wheel') {
        if (e.code === 'Escape' || e.code === 'Tab') {
          e.preventDefault();
          s.set({ overlay: 'none' });
          lockPointer();
        }
        return;
      }
      if (e.code === 'Tab') {
        e.preventDefault();
        unlockPointer();
        keys.clear();
        s.set({ overlay: 'wheel' });
        return;
      }
      if (s.overlay === 'map') {
        if (e.code === 'Escape' || e.code === 'KeyM') {
          s.set({ overlay: 'none' });
          lockPointer();
        }
        return;
      }
      if (GAME_KEYS.has(e.code)) {
        keys.add(e.code);
        e.preventDefault();
        return;
      }
      if (e.code === 'Slash' || (e.code === 'KeyK' && (e.ctrlKey || e.metaKey))) {
        e.preventDefault();
        unlockPointer();
        s.set({ overlay: 'search', query: '', catFilter: null });
        keys.clear();
        return;
      }
      if (e.code === 'KeyM') {
        unlockPointer();
        s.set({ overlay: 'map' });
        keys.clear();
        return;
      }
      if (e.code === 'KeyE' && s.aimedId) {
        s.select(s.aimedId);
        return;
      }
      if (e.code === 'KeyP') {
        s.startPreview();
        return;
      }
      if (e.code === 'KeyC') {
        s.cycleTheme();
        return;
      }
      if (e.code === 'KeyL') {
        s.toggleMode();
        return;
      }
      if (e.code === 'KeyV') {
        s.toggleMute();
        return;
      }
      if (e.code === 'KeyH') {
        s.set({ help: !s.help });
        return;
      }
      if (e.code === 'KeyX') {
        s.cancelRoute();
        return;
      }
      if (s.selectedId) {
        if (e.code === 'Enter') {
          s.startRoute(s.selectedId);
        } else if (e.code === 'KeyT') {
          s.teleport(s.selectedId);
        } else if (e.code === 'Escape') {
          s.select(null);
        }
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      keys.delete(e.code);
    };

    const onBlur = () => keys.clear();

    const onLockChange = () => {
      const locked = !!document.pointerLockElement;
      st().set({ locked });
      if (!locked) keys.clear();
    };

    const onMouseDown = (e: MouseEvent) => {
      const s = st();
      if (s.cinematic) {
        s.set({ cinematic: false });
        return;
      }
      if (s.preview) {
        s.set({ preview: null, flash: s.flash + 1 });
        return;
      }
      if (e.button !== 0 || !document.pointerLockElement || s.overlay !== 'none') return;
      if (s.aimedId) s.select(s.aimedId);
    };

    document.addEventListener('keydown', onKeyDown);
    document.addEventListener('keyup', onKeyUp);
    document.addEventListener('pointerlockchange', onLockChange);
    document.addEventListener('mousedown', onMouseDown);
    window.addEventListener('blur', onBlur);

    let lastX = -999;
    let lastZ = -999;
    let lastDest: string | null = null;
    let arrivedTimer: ReturnType<typeof setTimeout> | undefined;

    const routeTick = () => {
      const s = st();
      const zone = zoneAt(player.x, player.z);
      if (zone !== s.zone) {
        s.set({ zone });
        if (s.zone && s.started) s.push(`ENTERED · ${zone.toUpperCase()}`);
      }
      if (!s.destId) {
        lastDest = null;
        return;
      }
      const poi = poiById(s.destId);
      if (!poi) return;
      const moved = Math.hypot(player.x - lastX, player.z - lastZ);
      if (moved < 0.25 && lastDest === s.destId && s.nav) return;
      lastX = player.x;
      lastZ = player.z;
      lastDest = s.destId;
      const p = findPath(player.x, player.z, poi.x, poi.z);
      if (!p) {
        s.set({ path: [], nav: null, risk: null });
        return;
      }
      const dist = pathLength(p);
      if (Math.hypot(player.x - poi.x, player.z - poi.z) < 1.4 || dist < 1.4) {
        s.set({ destId: null, path: [], nav: null, routeTotal: 0, arrived: poi.id });
        sfx.arrive();
        clearTimeout(arrivedTimer);
        arrivedTimer = setTimeout(() => st().set({ arrived: null }), 3600);
        return;
      }
      const p1 = p[1] ?? p[0];
      const toCorner = Math.hypot(p1[0] - player.x, p1[1] - player.z);
      const angle = relAngle(p1[0] - player.x, p1[1] - player.z);
      const p2 = p[2];
      const next = p2 ? turnOf(player.x, player.z, p1[0], p1[1], p2[0], p2[1]) : null;
      const total = Math.max(s.routeTotal, dist);
      const nav: Nav = {
        distance: dist,
        eta: dist / 1.4,
        toCorner,
        angle,
        next,
        progress: Math.min(1, Math.max(0, 1 - dist / total)),
      };
      s.set({ path: p, nav, routeTotal: total, risk: p.risk ?? null });
    };

    const aimTick = () => {
      const s = st();
      if (!document.pointerLockElement || s.overlay !== 'none') {
        if (s.aimedId) s.set({ aimedId: null });
        return;
      }
      const fx = -Math.sin(player.yaw);
      const fz = -Math.cos(player.yaw);
      let best: string | null = null;
      let bestA = 6;
      for (const p of POIS) {
        const dx = p.x - player.x;
        const dz = p.z - player.z;
        const d = Math.hypot(dx, dz);
        if (d > 18 || d < 0.2) continue;
        const a = (Math.acos(Math.max(-1, Math.min(1, (dx * fx + dz * fz) / d))) * 180) / Math.PI;
        if (a < bestA) {
          bestA = a;
          best = p.id;
        }
      }
      if (best !== s.aimedId) s.set({ aimedId: best });
    };

    const i1 = setInterval(routeTick, 250);
    const i2 = setInterval(aimTick, 90);

    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('keyup', onKeyUp);
      document.removeEventListener('pointerlockchange', onLockChange);
      document.removeEventListener('mousedown', onMouseDown);
      window.removeEventListener('blur', onBlur);
      clearInterval(i1);
      clearInterval(i2);
      clearTimeout(arrivedTimer);
    };
  }, []);

  return null;
}
