'use client';

import { useEffect, useRef } from 'react';
import { CAT_COLOR, POIS, SIZE, poiById, zoneAt } from '@/lib/venue';
import { drawMap } from '@/lib/mapimg';
import { compassName, headingDeg, lockPointer, player } from '@/lib/player';
import { themeNow, isLight, useStore } from '@/lib/store';
import { nearestFree } from '@/lib/grid';

const W = 1080;
const H = 720;
const PAD = 40;
const layout = () => {
  const ppm = Math.min((W - PAD * 2) / SIZE.w, (H - PAD * 2) / SIZE.d);
  return { ppm, ox: (W - SIZE.w * ppm) / 2 - SIZE.x0 * ppm, oz: (H - SIZE.d * ppm) / 2 - SIZE.z0 * ppm };
};

type M = { x: number; y: number };

const hit = (m: M) => {
  const { ppm, ox, oz } = layout();
  let best: (typeof POIS)[number] | null = null;
  let bd = 24;
  for (const p of POIS) {
    const d = Math.hypot(ox + p.x * ppm - m.x, oz + p.z * ppm - m.y);
    if (d < bd) {
      bd = d;
      best = p;
    }
  }
  return best;
};

const ink = () => (isLight() ? '#1a2338' : '#fff');
const inkA = (a: number) => (isLight() ? `rgba(26,35,56,${a})` : `rgba(255,255,255,${a})`);

export function MapOverlay() {
  const cv = useRef<HTMLCanvasElement>(null);
  const mouse = useRef<M | null>(null);

  useEffect(() => {
    const canvas = cv.current!;
    const ctx = canvas.getContext('2d')!;
    let raf = 0;
    const draw = (time: number) => {
      const s = useStore.getState();
      const { ppm, ox, oz } = layout();
      ctx.clearRect(0, 0, W, H);
      ctx.save();
      ctx.translate(ox, oz);
      ctx.scale(ppm, ppm);
      drawMap(ctx);
      if (s.path.length > 1) {
        ctx.strokeStyle = ink();
        ctx.lineWidth = 0.25;
        ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(s.path[0][0], s.path[0][1]);
        for (const p of s.path) ctx.lineTo(p[0], p[1]);
        ctx.stroke();
      }
      ctx.restore();

      ctx.font = '700 14px Rajdhani, sans-serif';
      ctx.textAlign = 'center';
      const dp = poiById(s.destId);
      if (dp && dp.id === 'custom') {
        const x = ox + dp.x * ppm;
        const y = oz + dp.z * ppm;
        ctx.fillStyle = ink();
        ctx.beginPath();
        ctx.arc(x, y, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillText(dp.name.toUpperCase(), x, y - 14);
      }
      for (const p of POIS) {
        const x = ox + p.x * ppm;
        const y = oz + p.z * ppm;
        const dest = p.id === s.destId;
        ctx.fillStyle = dest ? ink() : CAT_COLOR[p.cat];
        ctx.beginPath();
        ctx.arc(x, y, dest ? 9 : 7, 0, Math.PI * 2);
        ctx.fill();
        if (dest) {
          const k = (time % 1400) / 1400;
          ctx.strokeStyle = inkA(1 - k);
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(x, y, 10 + k * 18, 0, Math.PI * 2);
          ctx.stroke();
        }
        ctx.fillStyle = '#dfe7ff';
        ctx.fillText(p.name.toUpperCase(), x, y - 14);
      }

      ctx.save();
      ctx.translate(ox + player.x * ppm, oz + player.z * ppm);
      ctx.rotate(-player.yaw);
      ctx.fillStyle = ink();
      ctx.strokeStyle = '#1f5bff';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(0, -12);
      ctx.lineTo(8, 9);
      ctx.lineTo(0, 4);
      ctx.lineTo(-8, 9);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.restore();
      const yp = (Math.sin(time / 300) + 1) / 2;
      ctx.strokeStyle = inkA(0.7 - yp * 0.5);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(ox + player.x * ppm, oz + player.z * ppm, 14 + yp * 14, 0, Math.PI * 2);
      ctx.stroke();

      const m = mouse.current;
      if (m) {
        const hp = hit(m);
        ctx.strokeStyle = ink();
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(m.x, m.y, 13, 0, Math.PI * 2);
        ctx.moveTo(m.x - 20, m.y);
        ctx.lineTo(m.x - 8, m.y);
        ctx.moveTo(m.x + 8, m.y);
        ctx.lineTo(m.x + 20, m.y);
        ctx.moveTo(m.x, m.y - 20);
        ctx.lineTo(m.x, m.y - 8);
        ctx.moveTo(m.x, m.y + 8);
        ctx.lineTo(m.x, m.y + 20);
        ctx.stroke();
        const label = hp ? `${hp.name.toUpperCase()} · INSPECT` : 'CLICK TO WALK HERE';
        ctx.font = '700 15px Rajdhani, sans-serif';
        const tw = ctx.measureText(label).width + 20;
        const lx = Math.min(W - tw - 6, m.x + 22);
        const ly = Math.max(26, m.y - 30);
        ctx.fillStyle = 'rgba(31,91,255,0.95)';
        ctx.fillRect(lx, ly - 18, tw, 26);
        ctx.fillStyle = ink();
        ctx.textAlign = 'left';
        ctx.fillText(label, lx + 10, ly);
        ctx.textAlign = 'center';
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, []);

  const local = (e: React.MouseEvent<HTMLCanvasElement>): M => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * W, y: ((e.clientY - r.top) / r.height) * H };
  };

  const onClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const m = local(e);
    const st = useStore.getState();
    const p = hit(m);
    if (p) {
      st.set({ overlay: 'none', selectedId: p.id });
      return;
    }
    const { ppm, ox, oz } = layout();
    const wx = (m.x - ox) / ppm;
    const wz = (m.y - oz) / ppm;
    if (wx < SIZE.x0 || wz < SIZE.z0 || wx > SIZE.x0 + SIZE.w || wz > SIZE.z0 + SIZE.d) return;
    const [fx, fz] = nearestFree(wx, wz);
    st.set({ overlay: 'none' });
    st.routeToPoint(fx, fz);
    lockPointer();
  };

  const here = zoneAt(player.x, player.z);

  return (
    <div
      className="overlay map-overlay"
      onClick={() => {
        useStore.getState().set({ overlay: 'none' });
        lockPointer();
      }}
    >
      <div className="map-panel panel" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <span className="eyebrow">PLAN VIEW</span>
          <span className="muted">
            YOU ARE IN <b className="here">{here.toUpperCase()}</b> · FACING {compassName(headingDeg())}
          </span>
        </div>
        <canvas
          ref={cv}
          width={W}
          height={H}
          onClick={onClick}
          onMouseMove={(e) => (mouse.current = local(e))}
          onMouseLeave={() => (mouse.current = null)}
        />
        <div className="map-foot muted">Click any floor spot to walk there · click a marker to inspect · M or ESC to close</div>
      </div>
    </div>
  );
}
