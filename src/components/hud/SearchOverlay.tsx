'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { Search } from 'lucide-react';
import { CAT_COLOR, Cat, POIS, catCounts, searchPois } from '@/lib/venue';
import { player, lockPointer } from '@/lib/player';
import { useStore } from '@/lib/store';
import { CatIcon, catLabel } from './CatIcon';

const chips = (): { cat: Cat | null; label: string }[] => [
  { cat: null, label: 'All' },
  ...catCounts()
    .filter(([c]) => c !== 'pin')
    .map(([c]) => ({ cat: c, label: catLabel[c] })),
];

export function SearchOverlay() {
  const [q, setQ] = useState(() => useStore.getState().query);
  const [idx, setIdx] = useState(0);
  const [cat, setCat] = useState<Cat | null>(() => useStore.getState().catFilter);
  const input = useRef<HTMLInputElement>(null);

  const dists = useMemo(() => {
    const m: Record<string, number> = {};
    for (const p of POIS) m[p.id] = Math.hypot(p.x - player.x, p.z - player.z);
    return m;
  }, []);

  const results = useMemo(() => {
    const r = searchPois(q).filter((p) => !cat || p.cat === cat);
    return [...r].sort((a, b) => (q.trim() ? 0 : dists[a.id] - dists[b.id]));
  }, [q, dists, cat]);

  useEffect(() => {
    input.current?.focus();
  }, []);
  useEffect(() => setIdx(0), [q, cat]);

  const close = () => {
    useStore.getState().set({ overlay: 'none' });
    lockPointer();
  };

  const go = (id: string, teleport: boolean) => {
    const s = useStore.getState();
    s.set({ overlay: 'none' });
    if (teleport) s.teleport(id);
    else s.startRoute(id);
    lockPointer();
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Tab') {
      e.preventDefault();
      const cs = chips();
      const i = cs.findIndex((c) => c.cat === cat);
      setCat(cs[(i + (e.shiftKey ? cs.length - 1 : 1)) % cs.length].cat);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      close();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setIdx((i) => Math.min(results.length - 1, i + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setIdx((i) => Math.max(0, i - 1));
    } else if (e.key === 'Enter' && results[idx]) {
      e.preventDefault();
      go(results[idx].id, e.shiftKey);
    }
  };

  return (
    <div className="overlay search-overlay" onClick={close}>
      <div className="search-panel panel" onClick={(e) => e.stopPropagation()} onKeyDown={onKey}>
        <div className="search-top">
          <Search size={20} />
          <input
            ref={input}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search chairs, desks, doors, shelves…"
            spellCheck={false}
          />
          <kbd>ESC</kbd>
        </div>
        <div className="chips">
          {chips().map((c) => {
            const n = c.cat ? POIS.filter((p) => p.cat === c.cat).length : POIS.length;
            return (
              <button
                key={c.label}
                className={`cchip${cat === c.cat ? ' on' : ''}`}
                style={{ ['--c' as string]: c.cat ? CAT_COLOR[c.cat] : '#5b8cff' }}
                onClick={() => {
                  setCat(c.cat);
                  input.current?.focus();
                }}
              >
                {c.cat && <CatIcon cat={c.cat} size={14} />}
                {c.label}
                <em>{n}</em>
              </button>
            );
          })}
        </div>
        <div className="search-meta">
          <span className="eyebrow">{q.trim() ? 'RESULTS' : 'NEAREST FIRST'}</span>
          <span className="muted">{results.length} found</span>
        </div>
        <div className="results">
          {results.length === 0 && <div className="empty">No place matches “{q}”.</div>}
          {results.map((p, i) => (
            <div
              key={p.id}
              className={`result${i === idx ? ' active' : ''}`}
              onMouseEnter={() => setIdx(i)}
              onClick={() => go(p.id, false)}
            >
              <span className="r-ico" style={{ ['--c' as string]: CAT_COLOR[p.cat] }}>
                <CatIcon cat={p.cat} size={18} />
              </span>
              <span className="r-main">
                <b>{p.name}</b>
                <small>
                  {catLabel[p.cat]} · {p.zone}
                </small>
              </span>
              <span className="r-dist">
                {Number.isFinite(dists[p.id]) ? Math.round(dists[p.id]) : '–'}
                <small> m</small>
              </span>
              <span className="r-act">
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    go(p.id, false);
                  }}
                >
                  ROUTE
                </button>
                <button
                  className="ghost"
                  onClick={(e) => {
                    e.stopPropagation();
                    go(p.id, true);
                  }}
                >
                  JUMP
                </button>
              </span>
            </div>
          ))}
        </div>
        <div className="search-foot">
          <span>
            <kbd>↑</kbd>
            <kbd>↓</kbd> select
          </span>
          <span>
            <kbd>ENTER</kbd> route
          </span>
          <span>
            <kbd>SHIFT</kbd>+<kbd>ENTER</kbd> jump there
          </span>
          <span>
            <kbd>TAB</kbd> category
          </span>
        </div>
      </div>
    </div>
  );
}
