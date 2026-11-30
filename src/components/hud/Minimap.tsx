'use client';

import { useEffect, useRef } from 'react';
import { CAT_COLOR, POIS, poiById } from '@/lib/venue';
import { drawMap } from '@/lib/mapimg';
import { compassName, headingDeg, player } from '@/lib/player';
import { themeNow, isLight, useStore } from '@/lib/store';

const S = 264;
const RADIUS_M = 13;

const ink = () => (isLight() ? '#0b1220' : '#fff');
const inkA = (a: number) => (isLight() ? `rgba(11,18,32,${a})` : `rgba(255,255,255,${a})`);

export function Minimap() {
  const cv = useRef<HTMLCanvasElement>(null);
  const ring = useRef<HTMLDivElement>(null);
  const head = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const canvas = cv.current!;
    const ctx = canvas.getContext('2d')!;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = S * dpr;
    canvas.height = S * dpr;
    const c = S / 2;
    const ppm = (S / 2 - 4) / RADIUS_M;
    let raf = 0;

    const draw = (time: number) => {
      const s = useStore.getState();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, S, S);
      ctx.save();
      ctx.beginPath();
      ctx.arc(c, c, c - 3, 0, Math.PI * 2);
      ctx.clip();
      ctx.fillStyle = isLight() ? '#dbe3f2' : '#07090d';
      ctx.fillRect(0, 0, S, S);

      ctx.translate(c, c);
      ctx.rotate(player.yaw);
      ctx.scale(ppm, ppm);
      ctx.translate(-player.x, -player.z);

      drawMap(ctx);

      if (s.path.length > 1) {
        ctx.strokeStyle = ink();
        ctx.lineWidth = 0.34;
        ctx.lineJoin = 'round';
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(s.path[0][0], s.path[0][1]);
        for (const p of s.path) ctx.lineTo(p[0], p[1]);
        ctx.stroke();
      }

      for (const p of POIS) {
        const dest = p.id === s.destId;
        ctx.fillStyle = dest ? ink() : CAT_COLOR[p.cat];
        ctx.beginPath();
        ctx.arc(p.x, p.z, dest ? 0.55 : 0.4, 0, Math.PI * 2);
        ctx.fill();
        if (dest) {
          const k = (time % 1400) / 1400;
          ctx.strokeStyle = inkA(1 - k);
          ctx.lineWidth = 0.12;
          ctx.beginPath();
          ctx.arc(p.x, p.z, 0.6 + k * 1.6, 0, Math.PI * 2);
          ctx.stroke();
        }
      }
      const cd = poiById(s.destId);
      if (cd && cd.id === 'custom') {
        ctx.fillStyle = ink();
        ctx.beginPath();
        ctx.arc(cd.x, cd.z, 0.55, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      const dest = poiById(s.destId);
      if (dest) {
        const dx = dest.x - player.x;
        const dz = dest.z - player.z;
        const d = Math.hypot(dx, dz);
        if (d > RADIUS_M - 0.5) {
          const cs = Math.cos(player.yaw);
          const sn = Math.sin(player.yaw);
          const rx = dx * cs - dz * sn;
          const rz = dx * sn + dz * cs;
          const a = Math.atan2(rz, rx);
          const er = c - 12;
          ctx.save();
          ctx.translate(c + Math.cos(a) * er, c + Math.sin(a) * er);
          ctx.rotate(a);
          ctx.fillStyle = ink();
          ctx.beginPath();
          ctx.moveTo(8, 0);
          ctx.lineTo(-5, -6);
          ctx.lineTo(-5, 6);
          ctx.closePath();
          ctx.fill();
          ctx.restore();
        }
      }

      const sw = ((time / 2200) % 1) * Math.PI * 2;
      const sg = ctx.createConicGradient(sw, c, c);
      sg.addColorStop(0, 'rgba(120,160,255,0.0)');
      sg.addColorStop(0.9, 'rgba(120,160,255,0.0)');
      sg.addColorStop(1, 'rgba(120,160,255,0.28)');
      ctx.fillStyle = sg;
      ctx.beginPath();
      ctx.arc(c, c, c - 3, 0, Math.PI * 2);
      ctx.fill();
      for (let k = 0; k < 2; k++) {
        const f = ((time / 2600 + k * 0.5) % 1);
        ctx.strokeStyle = `rgba(110,150,255,${0.35 * (1 - f)})`;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(c, c, f * (c - 6), 0, Math.PI * 2);
        ctx.stroke();
      }

      const age = (performance.now() - s.pingAt) / 1000;
      if (age < 1.4) {
        ctx.strokeStyle = inkA(0.9 * (1 - age / 1.4));
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(c, c, (age / 1.4) * (c - 6), 0, Math.PI * 2);
        ctx.stroke();
      }

      const g = ctx.createRadialGradient(c, c, 0, c, c, 70);
      g.addColorStop(0, 'rgba(91,140,255,0.38)');
      g.addColorStop(1, 'rgba(91,140,255,0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.moveTo(c, c);
      ctx.arc(c, c, 70, -Math.PI / 2 - 0.65, -Math.PI / 2 + 0.65);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = ink();
      ctx.strokeStyle = '#1f5bff';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(c, c - 9);
      ctx.lineTo(c + 6.5, c + 7);
      ctx.lineTo(c, c + 3.5);
      ctx.lineTo(c - 6.5, c + 7);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      if (ring.current) ring.current.style.setProperty('--yaw', `${(player.yaw * 180) / Math.PI}deg`);
      if (head.current) {
        const h = headingDeg();
        head.current.textContent = `${compassName(h)} ${String(Math.round(h) % 360).padStart(3, '0')}°`;
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, []);

  return (
    <div className="minimap" style={{ width: S, height: S }}>
      <canvas ref={cv} style={{ width: S, height: S }} />
      <div className="mm-ring" ref={ring}>
        <div className="mm-rot">
          <div className="mm-ticks" />
          {[
            ['N', 0],
            ['E', 90],
            ['S', 180],
            ['W', 270],
          ].map(([l, a]) => (
            <div key={l} className={`mm-l${l === 'N' ? ' n' : ''}`} style={{ ['--a' as string]: `${a}deg` }}>
              <span>{l}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="mm-notch" />
      <div className="mm-head">
        <span ref={head}>N 000°</span>
      </div>
    </div>
  );
}
