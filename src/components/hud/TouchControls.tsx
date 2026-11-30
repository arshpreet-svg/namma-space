'use client';

import { useEffect, useRef, useState } from 'react';
import { joy, keys, player } from '@/lib/player';

const R = 56;

export function TouchControls() {
  const [touch, setTouch] = useState(false);
  const [knob, setKnob] = useState({ x: 0, y: 0 });
  const [sprint, setSprint] = useState(false);
  const base = useRef<HTMLDivElement>(null);
  const look = useRef<HTMLDivElement>(null);
  const last = useRef<{ x: number; y: number; t: number; sx: number; sy: number; moved: number } | null>(null);

  useEffect(() => {
    setTouch(window.matchMedia('(pointer: coarse)').matches);
    return () => {
      joy.x = 0;
      joy.y = 0;
    };
  }, []);

  if (!touch) return null;

  const stick = (e: React.PointerEvent) => {
    const r = base.current!.getBoundingClientRect();
    let dx = e.clientX - (r.left + r.width / 2);
    let dy = e.clientY - (r.top + r.height / 2);
    const d = Math.hypot(dx, dy);
    if (d > R) {
      dx = (dx / d) * R;
      dy = (dy / d) * R;
    }
    setKnob({ x: dx, y: dy });
    joy.x = dx / R;
    joy.y = -dy / R;
  };

  const endStick = () => {
    setKnob({ x: 0, y: 0 });
    joy.x = 0;
    joy.y = 0;
  };

  return (
    <>
      <div
        className="touch-look"
        ref={look}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          last.current = { x: e.clientX, y: e.clientY, t: performance.now(), sx: e.clientX, sy: e.clientY, moved: 0 };
        }}
        onPointerMove={(e) => {
          const l = last.current;
          if (!l) return;
          const dx = e.clientX - l.x;
          const dy = e.clientY - l.y;
          l.moved += Math.abs(dx) + Math.abs(dy);
          player.yaw -= dx * 0.006;
          player.pitch = Math.max(-1.3, Math.min(1.3, player.pitch - dy * 0.006));
          l.x = e.clientX;
          l.y = e.clientY;
        }}
        onPointerUp={(e) => {
          const l = last.current;
          last.current = null;
          if (l && l.moved < 10 && performance.now() - l.t < 300 && look.current) {
            look.current.style.pointerEvents = 'none';
            const el = document.elementFromPoint(e.clientX, e.clientY) as HTMLElement | null;
            look.current.style.pointerEvents = '';
            (el?.closest('.pin') as HTMLElement | null)?.click();
          }
        }}
      />
      <div
        className="joy"
        ref={base}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          stick(e);
        }}
        onPointerMove={(e) => {
          if (e.buttons || e.pointerType === 'touch') stick(e);
        }}
        onPointerUp={endStick}
        onPointerCancel={endStick}
      >
        <div className="joy-knob" style={{ transform: `translate(${knob.x}px, ${knob.y}px)` }} />
      </div>
      <button
        className={`sprint-btn${sprint ? ' on' : ''}`}
        onPointerDown={() => {
          const on = !sprint;
          setSprint(on);
          if (on) keys.add('ShiftLeft');
          else keys.delete('ShiftLeft');
        }}
      >
        SPRINT
      </button>
    </>
  );
}
