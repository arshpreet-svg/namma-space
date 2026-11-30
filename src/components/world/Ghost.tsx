'use client';

import { useRef } from 'react';
import * as THREE from 'three';
import { useFrame } from '@react-three/fiber';
import { useStore, useTheme } from '@/lib/store';
import { previewPoint } from '@/lib/preview';

export function Ghost() {
  const g = useRef<THREE.Group>(null);
  const th = useTheme();

  useFrame(({ clock }) => {
    const grp = g.current;
    if (!grp) return;
    const pv = useStore.getState().preview;
    if (!pv) {
      grp.visible = false;
      return;
    }
    const p = previewPoint(pv.path, (performance.now() - pv.start) / 1000);
    grp.visible = true;
    grp.position.set(p.x, Math.abs(Math.sin(clock.elapsedTime * 11)) * 0.08, p.z);
    grp.rotation.y = Math.atan2(-p.tx, -p.tz);
  });

  return (
    <group ref={g} visible={false}>
      <mesh position={[0, 0.95, 0]}>
        <capsuleGeometry args={[0.28, 0.9, 4, 14]} />
        <meshBasicMaterial color="#ffffff" toneMapped={false} transparent opacity={0.92} />
      </mesh>
      <mesh position={[0, 1.38, -0.2]}>
        <boxGeometry args={[0.36, 0.14, 0.2]} />
        <meshBasicMaterial color={th.accent} toneMapped={false} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.04, 0]}>
        <ringGeometry args={[0.55, 0.75, 32]} />
        <meshBasicMaterial color={th.soft} toneMapped={false} transparent opacity={0.9} />
      </mesh>
      <pointLight position={[0, 1.2, 0]} color={th.hi} intensity={6} distance={8} />
    </group>
  );
}
