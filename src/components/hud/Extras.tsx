'use client';

import { useEffect, useRef, useState } from 'react';
import { POIS, Cat, SCENE, SIZE, catCounts, poiById } from '@/lib/venue';
import { previewDuration } from '@/lib/preview';
import { CINE_T } from '@/components/world/Player';
import { headingDeg, lockPointer, player } from '@/lib/player';
import { useStore } from '@/lib/store';
import { CatIcon, catLabel } from './CatIcon';

const PX = 5;
const SPAN = 140;
const CARD: [string, number][] = [
  ['N', 0],
  ['NE', 45],
  ['E', 90],
  ['SE', 135],
  ['S', 180],
  ['SW', 225],
  ['W', 270],
  ['NW', 315],
];

export function CompassTape() {
  const strip = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLDivElement>(null);
  const deg = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    let raf = 0;
    const loop = () => {
      const h = headingDeg();
      if (strip.current) strip.current.style.transform = `translateX(${-(h + 360) * PX}px)`;
      if (deg.current) deg.current.textContent = String(Math.round(h) % 360).padStart(3, '0');
      const dest = poiById(useStore.getState().destId);
      if (mark.current) {
        if (!dest) mark.current.style.opacity = '0';
        else {
          const b = ((Math.atan2(dest.x - player.x, -(dest.z - player.z)) * 180) / Math.PI + 360) % 360;
          let rel = b - h;
          rel = ((rel + 540) % 360) - 180;
          const lim = SPAN / 2 - 4;
          const c = Math.max(-lim, Math.min(lim, rel));
          mark.current.style.opacity = '1';
          mark.current.style.transform = `translateX(${c * PX}px)`;
        }
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);

  const ticks: React.ReactNode[] = [];
  for (let d = 0; d < 1080; d += 5) {
    const m = d % 360;
    const card = CARD.find((c) => c[1] === m);
    ticks.push(
      <div key={d} className={`tk${m % 15 === 0 ? ' big' : ''}${card ? ' card' : ''}`} style={{ left: d * PX }}>
        {card ? <span>{card[0]}</span> : m % 30 === 0 ? <em>{m}</em> : null}
      </div>,
    );
  }

  return (
    <div className="tape" style={{ width: SPAN * PX }}>
      <div className="tape-win">
        <div className="tape-strip" ref={strip} style={{ left: '50%' }}>
          {ticks}
        </div>
        <div className="tape-mark" ref={mark}>
          <i />
        </div>
      </div>
      <div className="tape-center">
        <span ref={deg}>000</span>
      </div>
    </div>
  );
}

export function Vitals() {
  const bar = useRef<HTMLDivElement>(null);
  const spd = useRef<HTMLDivElement>(null);
  const lab = useRef<HTMLElement>(null);

  useEffect(() => {
    let raf = 0;
    const hud = document.querySelector('.hud') as HTMLElement | null;
    const loop = () => {
      if (bar.current) bar.current.style.width = `${player.stamina * 100}%`;
      if (spd.current) spd.current.style.width = `${Math.min(1, player.speed / 6.2) * 100}%`;
      if (lab.current) lab.current.textContent = `${player.speed.toFixed(1)} M/S`;
      if (hud) {
        hud.dataset.sprint = player.sprinting && player.speed > 4 ? '1' : '0';
        hud.dataset.vit = player.sprinting || player.stamina < 0.98 ? '1' : '0';
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);

  return (
    <div className="vitals">
      <div className="vt">
        <small>STAMINA</small>
        <div className="vt-bar">
          <i ref={bar} />
        </div>
      </div>
      <div className="vt">
        <small>
          SPEED <b ref={lab}>0.0 M/S</b>
        </small>
        <div className="vt-bar alt">
          <i ref={spd} />
        </div>
      </div>
    </div>
  );
}

export function FeedList() {
  const feed = useStore((s) => s.feed);
  return (
    <div className="feed">
      {feed.map((f) => (
        <div key={f.id} className="feed-item">
          <i />
          {f.text}
        </div>
      ))}
    </div>
  );
}

import { CAT_COLOR } from '@/lib/venue';

const R1 = 120;
const R2 = 250;

function seg(i: number) {
  const a0 = ((i * 45 - 22.5 - 90) * Math.PI) / 180;
  const a1 = ((i * 45 + 22.5 - 90) * Math.PI) / 180;
  const g = 0.012;
  const p = (r: number, a: number) => `${Math.cos(a) * r},${Math.sin(a) * r}`;
  return `M${p(R1, a0 + g)} L${p(R2, a0 + g)} A${R2},${R2} 0 0 1 ${p(R2, a1 - g)} L${p(R1, a1 - g)} A${R1},${R1} 0 0 0 ${p(R1, a0 + g)}Z`;
}

export function Wheel() {
  const [hot, setHot] = useState<number | null>(null);
  const WHEEL: Cat[] = catCounts()
    .filter(([c]) => c !== 'pin')
    .slice(0, 8)
    .map(([c]) => c);

  const close = () => {
    useStore.getState().set({ overlay: 'none' });
    lockPointer();
  };
  const pick = (i: number) => {
    useStore.getState().set({ overlay: 'search', query: '', catFilter: WHEEL[i] });
  };

  const onMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const dx = e.clientX - (r.left + r.width / 2);
    const dy = e.clientY - (r.top + r.height / 2);
    if (Math.hypot(dx, dy) < 60) return setHot(null);
    const a = ((Math.atan2(dx, -dy) * 180) / Math.PI + 360 + 22.5) % 360;
    const k = Math.floor(a / 45) % 8;
    setHot(k < WHEEL.length ? k : null);
  };

  const n = hot !== null ? POIS.filter((p) => p.cat === WHEEL[hot]).length : 0;

  return (
    <div className="overlay wheel-overlay" onClick={close}>
      <div className="wheel" onMouseMove={onMove} onClick={(e) => e.stopPropagation()}>
        <svg viewBox="-270 -270 540 540">
          <circle r={R2 + 14} className="w-ring" />
          {WHEEL.map((c, i) => {
            const a = (i * 45 * Math.PI) / 180;
            return (
              <g key={c} className={`w-seg${hot === i ? ' on' : ''}`} onClick={() => pick(i)}>
                <path d={seg(i)} />
                <foreignObject
                  x={Math.sin(a) * 185 - 40}
                  y={-Math.cos(a) * 185 - 28}
                  width="80"
                  height="56"
                  style={{ pointerEvents: 'none' }}
                >
                  <div className="w-lab" style={{ color: CAT_COLOR[c] }}>
                    <CatIcon cat={c} size={22} />
                    <span>{catLabel[c]}</span>
                  </div>
                </foreignObject>
              </g>
            );
          })}
        </svg>
        <div className="w-core">
          <small>QUICK FIND</small>
          <b>{hot !== null ? `${n} PLACE${n === 1 ? '' : 'S'}` : 'SELECT'}</b>
          <em>TAB to close</em>
        </div>
      </div>
    </div>
  );
}

export function Cine() {
  const bar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let raf = 0;
    const loop = () => {
      const s = useStore.getState();
      if (bar.current) bar.current.style.width = `${Math.min(1, (performance.now() - s.cineStart) / 1000 / CINE_T) * 100}%`;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  return (
    <div className="cine" onClick={() => useStore.getState().set({ cinematic: false })}>
      <div className="lb top" />
      <div className="lb bot" />
      <div className="cine-title">
        <small>NOW ENTERING</small>
        <h1>NAMMA SPACE</h1>
        <p>
          {SCENE.name.toUpperCase()} · {Math.round(SIZE.w)} × {Math.round(SIZE.d)} M · {POIS.length} PLACES
        </p>
      </div>
      <div className="cine-skip">
        <span>PRESS ANY KEY TO SKIP</span>
        <div className="cine-bar">
          <i ref={bar} />
        </div>
      </div>
    </div>
  );
}

export function PreviewRibbon() {
  const pv = useStore((s) => s.preview);
  const dest = poiById(useStore((s) => s.destId));
  const bar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let raf = 0;
    const loop = () => {
      const p = useStore.getState().preview;
      if (p && bar.current) bar.current.style.width = `${Math.min(1, (performance.now() - p.start) / 1000 / previewDuration(p.path)) * 100}%`;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  if (!pv) return null;
  return (
    <div className="pv-ribbon">
      <small>ROUTE PREVIEW</small>
      <b>{dest ? dest.name.toUpperCase() : ''}</b>
      <em>PRESS ANY KEY TO SKIP</em>
      <div className="cine-bar">
        <i ref={bar} />
      </div>
    </div>
  );
}
