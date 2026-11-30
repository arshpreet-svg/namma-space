'use client';

import { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import { useFrame, useThree } from '@react-three/fiber';
import { sceneGeo } from '@/lib/loadScene';
import { SCENE } from '@/lib/venue';
import { useStore, useTheme } from '@/lib/store';

export function Venue() {
  const { gl } = useThree();
  const clip = useMemo(() => new THREE.Plane(new THREE.Vector3(0, -1, 0), SCENE.eye + 0.9), []);
  const mat = useMemo(
    () => new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, fog: false }),
    [],
  );

  useEffect(() => {
    gl.localClippingEnabled = true;
  }, [gl]);

  useFrame(() => {
    const s = useStore.getState();
    const wide = s.cinematic || !!s.preview;
    const on = mat.clippingPlanes !== null && mat.clippingPlanes.length > 0;
    if (wide !== on) {
      mat.clippingPlanes = wide ? [clip] : null;
      mat.needsUpdate = true;
    }
  });

  const geo = sceneGeo.geometry;
  if (!geo) return null;
  return <mesh geometry={geo} material={mat} frustumCulled={false} />;
}

export function Lights() {
  const th = useTheme();
  return (
    <>
      <ambientLight intensity={1.0} color={th.amb} />
      <hemisphereLight args={['#c9d8ff', '#1a2038', 0.8]} />
    </>
  );
}
