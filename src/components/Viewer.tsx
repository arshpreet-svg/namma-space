'use client';

import { useEffect } from 'react';
import { Canvas } from '@react-three/fiber';
import { Bloom, EffectComposer, SMAA } from '@react-three/postprocessing';
import { Lights, Venue } from './world/Venue';
import { Dust, PoiPins, RouteLine } from './world/PoiPins';
import { Player } from './world/Player';
import { Controller } from './Controller';
import { Hud } from './hud/Hud';
import { useStore, useTheme } from '@/lib/store';
import { Ghost } from './world/Ghost';
import { keys, lockPointer, player } from '@/lib/player';
import { loadScene, sceneIdFromUrl } from '@/lib/loadScene';
import { SCENE } from '@/lib/venue';

if (typeof window !== 'undefined' && process.env.NODE_ENV !== 'production') {
  (window as unknown as Record<string, unknown>).__nm = { player, keys, store: useStore };
}

function Gate() {
  const progress = useStore((s) => s.sceneProgress);
  const text = useStore((s) => s.sceneText);
  const failed = useStore((s) => s.sceneStatus === 'error');
  return (
    <div className="intro">
      <div className="intro-grid" />
      <div className="intro-inner">
        <small className="eyebrow">DIGITAL TWIN · PUBLIC VIEWER</small>
        <h1 data-text="NAMMA SPACE">NAMMA SPACE</h1>
        <p>{failed ? 'Could not load this space.' : 'Loading the scanned space'}</p>
        <p style={{ fontSize: 14, opacity: 0.7 }}>{text}</p>
        {!failed && (
          <div className="boot">
            <i style={{ width: `${Math.round(progress * 100)}%`, animation: 'none' }} />
          </div>
        )}
      </div>
    </div>
  );
}

export default function Viewer() {
  const th = useTheme();
  const mode = useStore((s) => s.mode);
  const bg = mode === 'light' ? '#bcc5d6' : th.bg;
  const status = useStore((s) => s.sceneStatus);

  useEffect(() => {
    const set = useStore.getState().set;
    loadScene(sceneIdFromUrl(), (f, text) => set({ sceneProgress: f, sceneText: text }))
      .then(() => set({ sceneStatus: 'ready' }))
      .catch((e) => set({ sceneStatus: 'error', sceneText: String(e?.message ?? e) }));
  }, []);

  if (status !== 'ready') return <Gate />;
  return (
    <div
      className="stage"
      onClick={() => {
        const s = useStore.getState();
        if (s.started && !s.locked && s.overlay === 'none') lockPointer();
      }}
    >
      <Canvas camera={{ fov: 75, near: 0.05, far: 400, position: [player.x, SCENE.eye, player.z] }} dpr={[1, 2]}>
        <color key={`c${bg}`} attach="background" args={[bg]} />
        <Lights />
        <Venue />
        <PoiPins />
        <RouteLine />
        <Dust />
        <Ghost />
        <Player />
        <EffectComposer multisampling={0}>
          <Bloom intensity={mode === 'light' ? 0.05 : 0.85} luminanceThreshold={mode === 'light' ? 0.92 : 0.55} luminanceSmoothing={0.25} mipmapBlur />
          <SMAA />
        </EffectComposer>
      </Canvas>
      <Controller />
      <Hud />
    </div>
  );
}
