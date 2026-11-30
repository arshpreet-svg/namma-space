'use client';

import { ArrowUp, Flag } from 'lucide-react';
import { poiById } from '@/lib/venue';
import { useStore } from '@/lib/store';

export function RouteBanner() {
  const destId = useStore((s) => s.destId);
  const nav = useStore((s) => s.nav);
  const risk = useStore((s) => s.risk);
  const pathLen = useStore((s) => s.path.length);
  const arrived = useStore((s) => s.arrived);
  const dest = poiById(destId);
  const arrivedPoi = poiById(arrived);

  if (arrivedPoi) {
    return (
      <div className="arrived" key={arrivedPoi.id}>
        <small>DESTINATION REACHED</small>
        <h1>{arrivedPoi.name}</h1>
      </div>
    );
  }
  if (!dest) return null;

  const a = nav?.angle ?? 0;
  let line = pathLen === 0 ? 'NO ROUTE FOUND' : 'CALCULATING ROUTE';
  if (nav) {
    if (Math.abs(a) > 30) line = a > 0 ? 'TURN RIGHT' : 'TURN LEFT';
    else if (nav.next && nav.next !== 'straight') line = `CONTINUE ${Math.round(nav.toCorner)} M`;
    else line = 'HEAD STRAIGHT';
  }
  const then = nav?.next && nav.next !== 'straight' && Math.abs(a) <= 30 ? `THEN TURN ${nav.next.toUpperCase()}` : null;

  return (
    <div className="route panel">
      <div className="rt-arrow" style={{ transform: `rotate(${a}deg)` }}>
        <ArrowUp size={34} strokeWidth={3} />
      </div>
      <div className="rt-main">
        <small>
          <Flag size={11} /> {dest.name.toUpperCase()}
        </small>
        <b>{line}</b>
        {then && <em>{then}</em>}
        {risk && (risk.unk >= 3 || risk.pred >= 10) && (
          <em style={{ color: risk.unk >= 3 ? '#ff6b6b' : '#ffb02e' }}>
            {risk.unk >= 3
              ? `${risk.unk}% THROUGH UNSCANNED SPACE · BEST GUESS`
              : `${risk.pred}% OVER INFERRED FLOOR · NOT SEEN IN SCAN`}
          </em>
        )}
      </div>
      <div className="rt-stats">
        <div>
          <b>{nav ? Math.round(nav.distance) : '–'}</b>
          <small>METERS</small>
        </div>
        <div>
          <b>{nav ? Math.max(1, Math.round(nav.eta)) : '–'}</b>
          <small>SECONDS</small>
        </div>
      </div>
      <div className="rt-acts">
        <button onClick={() => useStore.getState().startPreview()}>
          <kbd>P</kbd> PREVIEW
        </button>
        <button onClick={() => useStore.getState().cancelRoute()}>
          <kbd>X</kbd> CANCEL
        </button>
      </div>
      <div className="rt-bar">
        <i style={{ width: `${(nav?.progress ?? 0) * 100}%` }} />
      </div>
    </div>
  );
}
