'use client';

import { useEffect, useRef } from 'react';
import { LayoutGrid, Map as MapIcon, Moon, Search, Sun, Volume2, VolumeX } from 'lucide-react';
import { useStore } from '@/lib/store';
import { lockPointer, player, unlockPointer } from '@/lib/player';
import { SCENE, poiById } from '@/lib/venue';
import { Minimap } from './Minimap';
import { SearchOverlay } from './SearchOverlay';
import { MapOverlay } from './MapOverlay';
import { PoiCard } from './PoiCard';
import { RouteBanner } from './RouteBanner';
import { CatIcon } from './CatIcon';
import { Cine, CompassTape, FeedList, PreviewRibbon, Vitals, Wheel } from './Extras';
import { initAudio, sfx } from '@/lib/sound';
import { TouchControls } from './TouchControls';

function Telemetry() {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let raf = 0;
    let frames = 0;
    let last = performance.now();
    let fps = 60;
    const loop = (t: number) => {
      frames++;
      if (t - last > 500) {
        fps = Math.round((frames * 1000) / (t - last));
        frames = 0;
        last = t;
      }
      if (el.current)
        el.current.textContent = `X ${player.x.toFixed(1).padStart(5, ' ')}  Z ${player.z.toFixed(1).padStart(5, ' ')}  ·  ${fps} FPS`;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  return <div className="telemetry" ref={el} />;
}

function Crosshair() {
  const aimed = useStore((s) => s.aimedId);
  const poi = poiById(aimed);
  return (
    <div className={`crosshair${poi ? ' lock' : ''}`}>
      <i />
      {poi && (
        <div className="aim-tag">
          <CatIcon cat={poi.cat} size={14} />
          <b>{poi.name}</b>
          <kbd>E</kbd>
        </div>
      )}
    </div>
  );
}

function ZoneTag() {
  const zone = useStore((s) => s.zone);
  const dest = useStore((s) => s.destId);
  const nav = useStore((s) => s.nav);
  return (
    <div className="zone" key={zone}>
      <small>{dest && nav ? `ROUTE ${Math.round((nav.progress ?? 0) * 100)}%` : 'CURRENT ZONE'}</small>
      <b>{zone || '—'}</b>
    </div>
  );
}

function Controls() {
  const items: [string, string][] = [
    ['W A S D', 'Move'],
    ['MOUSE / ← →', 'Look'],
    ['SHIFT', 'Sprint'],
    ['/', 'Search'],
    ['E', 'Select'],
    ['M', 'Map'],
    ['TAB', 'Quick find'],
    ['P', 'Preview route'],
    ['C', 'Style'],
    ['L', 'Light / dark'],
    ['V', 'Sound'],
    ['X', 'Cancel route'],
    ['ESC', 'Free cursor'],
  ];
  return (
    <div className="controls">
      {items.map(([k, v]) => (
        <div key={k}>
          <kbd>{k}</kbd>
          <span>{v}</span>
        </div>
      ))}
    </div>
  );
}

function Intro() {
  return (
    <div className="intro">
      <div className="intro-grid" />
      <div className="intro-inner">
        <small className="eyebrow">DIGITAL TWIN · PUBLIC VIEWER</small>
        <h1 data-text="NAMMA SPACE">NAMMA SPACE</h1>
        <p>{SCENE.name}. Walk the space. Find anything. Follow the line.</p>
        <div className="boot">
          <i />
        </div>
        <button
          className="enter"
          onClick={() => {
            initAudio();
            sfx.intro();
            const skip = new URLSearchParams(window.location.search).has('nocine');
            useStore.getState().set({ started: true, cinematic: !skip, cineStart: performance.now() });
            lockPointer();
          }}
        >
          ENTER SPACE
        </button>
        <div className="intro-keys">
          <span><kbd>WASD</kbd> move</span>
          <span><kbd>MOUSE</kbd> look</span>
          <span><kbd>/</kbd> search</span>
          <span><kbd>M</kbd> map</span>
        </div>
      </div>
    </div>
  );
}

export function Hud() {
  const started = useStore((s) => s.started);
  const locked = useStore((s) => s.locked);
  const overlay = useStore((s) => s.overlay);
  const flash = useStore((s) => s.flash);
  const help = useStore((s) => s.help);
  const cinematic = useStore((s) => s.cinematic);
  const preview = useStore((s) => s.preview);
  const muted = useStore((s) => s.muted);
  const mode = useStore((s) => s.mode);
  const overlayNow = overlay;

  useEffect(() => {
    if (!started) return;
    if (overlayNow === 'none') return;
    sfx.open();
    return () => sfx.close();
  }, [overlayNow, started]);

  useEffect(() => {
    if (!started || cinematic) return;
    useStore.getState().set({ help: true });
    const t = setTimeout(() => useStore.getState().set({ help: false }), 10000);
    return () => clearTimeout(t);
  }, [started, cinematic]);

  if (!started) return <Intro />;
  if (cinematic)
    return (
      <div className="hud" data-cine="1">
        <div className="vignette" />
        <Cine />
      </div>
    );

  return (
    <div className="hud" data-help={help ? '1' : '0'}>
      <div className="vignette" />
      <div className="scan" />
      {flash > 0 && <div className="flash" key={flash} />}

      <div className="speedlines" />
      <CompassTape />
      <FeedList />

      <div className="brand">
        <b>NAMMA<span>/</span>SPACE</b>
        <small>LIVE TWIN · RECONSTRUCTED SCAN</small>
        <Telemetry />
      </div>

      <div className="top-right">
        <button
          className="chip"
          onClick={() => {
            unlockPointer();
            useStore.getState().set({ overlay: 'wheel' });
          }}
        >
          <LayoutGrid size={15} /> <span className="lbl">FIND</span> <kbd>TAB</kbd>
        </button>
        <button
          className="chip"
          onClick={() => {
            unlockPointer();
            useStore.getState().set({ overlay: 'search', query: '', catFilter: null });
          }}
        >
          <Search size={15} /> <span className="lbl">SEARCH</span> <kbd>/</kbd>
        </button>
        <button
          className="chip"
          onClick={() => {
            unlockPointer();
            useStore.getState().set({ overlay: 'map' });
          }}
        >
          <MapIcon size={15} /> <span className="lbl">MAP</span> <kbd>M</kbd>
        </button>
      </div>

      {!locked && overlay === 'none' && (
        <button className="pause" onClick={lockPointer}>
          PAUSED · CLICK TO RESUME
        </button>
      )}

      <div className="toggles">
        <button className="chip sq" title="Sound (V)" onClick={() => useStore.getState().toggleMute()}>
          {muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
        </button>
        <button className="chip sq" title="Light / dark (L)" onClick={() => useStore.getState().toggleMode()}>
          {mode === 'light' ? <Moon size={16} /> : <Sun size={16} />}
        </button>
        <button className="chip sq" title="Style (C)" onClick={() => useStore.getState().cycleTheme()}>
          <i className="sw" />
        </button>
      </div>

      <Crosshair />
      {preview && <PreviewRibbon />}
      <RouteBanner />
      <PoiCard />

      <div className="bottom-left">
        <Minimap />
        <div className="bl-col">
          <ZoneTag />
          <Vitals />
        </div>
      </div>
      <Controls />
      <TouchControls />
      <div className="help-hint">
        <kbd>H</kbd> HELP
      </div>

      {overlay === 'search' && <SearchOverlay />}
      {overlay === 'map' && <MapOverlay />}
      {overlay === 'wheel' && <Wheel />}
    </div>
  );
}
