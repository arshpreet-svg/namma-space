'use client';

import { useMemo } from 'react';
import { X } from 'lucide-react';
import { CAT_COLOR, poiById } from '@/lib/venue';
import { player, lockPointer } from '@/lib/player';
import { findPath, pathLength } from '@/lib/pathfind';
import { useStore } from '@/lib/store';
import { CatIcon, catLabel } from './CatIcon';

export function PoiCard() {
  const id = useStore((s) => s.selectedId);
  const overlay = useStore((s) => s.overlay);
  const poi = poiById(id);
  const dist = useMemo(() => {
    if (!poi) return null;
    const p = findPath(player.x, player.z, poi.x, poi.z);
    return p ? pathLength(p) : null;
  }, [poi?.id]);

  if (!poi || overlay !== 'none') return null;
  const s = useStore.getState();
  const act = (fn: () => void) => () => {
    fn();
    lockPointer();
  };

  return (
    <div className="poi-card panel" key={poi.id} style={{ ['--c' as string]: CAT_COLOR[poi.cat] }}>
      <button className="close" onClick={() => s.select(null)} aria-label="Close">
        <X size={16} />
      </button>
      <div className="pc-cat">
        <span className="r-ico" style={{ ['--c' as string]: CAT_COLOR[poi.cat] }}>
          <CatIcon cat={poi.cat} size={18} />
        </span>
        <span className="eyebrow">{catLabel[poi.cat].toUpperCase()}</span>
      </div>
      <h2>{poi.name}</h2>
      <div className="pc-zone">{poi.zone}</div>
      <p>{poi.desc}</p>
      <div className="pc-stats">
        <div>
          <small>WALK</small>
          <b>{dist ? Math.round(dist) : '–'}<i> m</i></b>
        </div>
        <div>
          <small>TIME</small>
          <b>{dist ? Math.max(1, Math.round(dist / 1.4)) : '–'}<i> s</i></b>
        </div>
      </div>
      <div className="pc-tags">
        {poi.tags.slice(0, 4).map((t) => (
          <span key={t}>{t}</span>
        ))}
      </div>
      <div className="pc-actions">
        <button className="primary" onClick={act(() => s.startRoute(poi.id))}>
          NAVIGATE <kbd>ENTER</kbd>
        </button>
        <button className="ghost" onClick={act(() => s.teleport(poi.id))}>
          TELEPORT <kbd>T</kbd>
        </button>
      </div>
    </div>
  );
}
