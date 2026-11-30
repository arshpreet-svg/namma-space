'use client';

import { useEffect } from 'react';
import * as THREE from 'three';
import { useFrame, useThree } from '@react-three/fiber';
import { joy, keys, player } from '@/lib/player';
import { useStore } from '@/lib/store';
import { isBlocked } from '@/lib/grid';
import { sfx } from '@/lib/sound';
import { previewPoint } from '@/lib/preview';
import { SCENE, SPAWN } from '@/lib/venue';

const vel = { x: 0, z: 0 };
export const CINE_T = 8.5;

const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z);
let curves: { pos: THREE.CatmullRomCurve3; tgt: THREE.CatmullRomCurve3 } | null = null;

function cineCurves() {
  if (curves) return curves;
  const cx = (SCENE.minX + SCENE.maxX) / 2;
  const cz = (SCENE.minZ + SCENE.maxZ) / 2;
  const w = SCENE.maxX - SCENE.minX;
  const d = SCENE.maxZ - SCENE.minZ;
  const rx = w * 0.55 + 6;
  const rz = d * 0.55 + 6;
  const hi = Math.min(60, Math.max(w, d) * 0.45 + 8);
  const a0 = SPAWN.yaw + Math.PI;
  const orbit = [0, 1, 2, 3, 4].map((k) => {
    const a = a0 + (k / 5) * Math.PI * 2;
    return V(cx + Math.sin(a) * rx, hi * (1 - k * 0.12), cz + Math.cos(a) * rz);
  });
  const fx = -Math.sin(SPAWN.yaw);
  const fz = -Math.cos(SPAWN.yaw);
  const eye = V(SPAWN.x, SCENE.eye, SPAWN.z);
  const pos = new THREE.CatmullRomCurve3([...orbit, V(SPAWN.x - fx * 6, SCENE.eye + 3, SPAWN.z - fz * 6), eye], false, 'catmullrom', 0.5);
  const tgt = new THREE.CatmullRomCurve3(
    [V(cx, 0, cz), V(cx, 0, cz), V(cx, 0, cz), V(cx, 0, cz), V(cx, 0, cz), V(SPAWN.x, 0.5, SPAWN.z), V(SPAWN.x + fx * 6, SCENE.eye, SPAWN.z + fz * 6)],
    false,
    'catmullrom',
    0.5,
  );
  curves = { pos, tgt };
  return curves;
}
const tmp = new THREE.Vector3();
let stepAcc = 0;
let wasWide = false;

export function Player() {
  const { camera, gl } = useThree();

  useEffect(() => {
    camera.rotation.order = 'YXZ';
    const onMove = (e: MouseEvent) => {
      if (document.pointerLockElement !== gl.domElement) return;
      if (Math.abs(e.movementX) > 3) player.turnTarget = null;
      player.yaw -= e.movementX * 0.0022;
      player.pitch = Math.max(-1.3, Math.min(1.3, player.pitch - e.movementY * 0.0022));
    };
    document.addEventListener('mousemove', onMove);
    return () => document.removeEventListener('mousemove', onMove);
  }, [camera, gl]);

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const s = useStore.getState();
    const now = performance.now();
    const cam = camera as THREE.PerspectiveCamera;
    let wide = false;

    if (s.cinematic) {
      wide = true;
      const t = (now - s.cineStart) / 1000;
      if (t >= CINE_T) s.set({ cinematic: false });
      else {
        const u = t / CINE_T;
        const e = u < 0.5 ? 2 * u * u : -1 + (4 - 2 * u) * u;
        const cc = cineCurves();
        cam.position.copy(cc.pos.getPoint(e));
        cam.lookAt(cc.tgt.getPoint(e));
      }
    } else if (s.preview) {
      wide = true;
      const p = previewPoint(s.preview.path, (now - s.preview.start) / 1000);
      if (p.done) s.set({ preview: null, flash: s.flash + 1 });
      else {
        tmp.set(p.x - p.tx * 6.5, SCENE.eye + 6.5, p.z - p.tz * 6.5);
        cam.position.lerp(tmp, 1 - Math.exp(-3.2 * dt));
        cam.lookAt(p.x, 0.8, p.z);
      }
    }

    if (wide !== wasWide) {
      wasWide = wide;
      cam.far = wide ? 900 : 400;
      cam.updateProjectionMatrix();
    }
    if (wide && (s.cinematic || s.preview)) return;

    let tx = 0;
    let tz = 0;
    if (s.started && s.overlay === 'none') {
      const turn = (keys.has('ArrowLeft') ? 1 : 0) - (keys.has('ArrowRight') ? 1 : 0);
      if (turn) {
        player.turnTarget = null;
        player.yaw += turn * 1.9 * dt;
      }
      const jy = Math.abs(joy.y) > 0.15 ? joy.y : 0;
      const jx = Math.abs(joy.x) > 0.15 ? joy.x : 0;
      const f = (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0) + jy;
      const r = (keys.has('KeyD') ? 1 : 0) - (keys.has('KeyA') ? 1 : 0) + jx;
      if (f || r) {
        const sy = Math.sin(player.yaw);
        const cy = Math.cos(player.yaw);
        let dx = -sy * f + cy * r;
        let dz = -cy * f - sy * r;
        const l = Math.hypot(dx, dz) || 1;
        const want = keys.has('ShiftLeft') || keys.has('ShiftRight');
        const sprint = want && player.stamina > (player.sprinting ? 0 : 0.15);
        player.sprinting = sprint;
        const sp = sprint ? 6.2 : 3.2;
        dx = (dx / l) * sp;
        dz = (dz / l) * sp;
        tx = dx;
        tz = dz;
      }
    }
    if (player.turnTarget !== null) {
      let d = player.turnTarget - player.yaw;
      d = Math.atan2(Math.sin(d), Math.cos(d));
      player.yaw += d * (1 - Math.exp(-7 * dt));
      if (Math.abs(d) < 0.01) player.turnTarget = null;
    }
    if (!(tx || tz)) player.sprinting = false;
    player.stamina = Math.max(0, Math.min(1, player.stamina + (player.sprinting ? -0.22 : 0.16) * dt));
    const k = 1 - Math.exp(-12 * dt);
    vel.x += (tx - vel.x) * k;
    vel.z += (tz - vel.z) * k;
    const nx = player.x + vel.x * dt;
    const nz = player.z + vel.z * dt;
    if (!isBlocked(nx, player.z)) player.x = nx;
    else vel.x = 0;
    if (!isBlocked(player.x, nz)) player.z = nz;
    else vel.z = 0;
    player.speed = Math.hypot(vel.x, vel.z);
    stepAcc += player.speed * dt;
    if (stepAcc > 1.7) {
      stepAcc = 0;
      sfx.step(player.sprinting);
    }
    const bob = Math.sin(state.clock.elapsedTime * 9) * 0.03 * Math.min(1, player.speed / 3);
    camera.position.set(player.x, SCENE.eye + bob, player.z);
    camera.rotation.set(player.pitch, player.yaw, 0);
  });

  return null;
}
