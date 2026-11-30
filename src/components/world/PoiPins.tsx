'use client';

import { useRef } from 'react';
import * as THREE from 'three';
import { Html, Line } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import { CAT_COLOR, POIS, Poi, SCENE, poiById } from '@/lib/venue';
import { player } from '@/lib/player';
import { useStore, useTheme } from '@/lib/store';
import { CatIcon } from '@/components/hud/CatIcon';

function Pin({ poi }: { poi: Poi }) {
  const gem = useRef<THREE.Group>(null);
  const el = useRef<HTMLDivElement>(null);
  const dist = useRef<HTMLElement>(null);
  const isDest = useStore((s) => s.destId === poi.id);
  const isSel = useStore((s) => s.selectedId === poi.id);
  const isAim = useStore((s) => s.aimedId === poi.id);
  const hot = isDest || isSel || isAim;
  const top = Math.max(1.2, poi.h + 0.5);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (gem.current) {
      gem.current.rotation.y = t * 1.4;
      gem.current.position.y = top - 0.45 + Math.sin(t * 2 + poi.x) * 0.08;
    }
    if (!el.current) return;
    const st = useStore.getState();
    if (st.cinematic || st.preview) {
      el.current.style.opacity = '0';
      el.current.style.pointerEvents = 'none';
      return;
    }
    const dx = poi.x - player.x;
    const dz = poi.z - player.z;
    const d = Math.hypot(dx, dz) || 1;
    const dot = (dx * -Math.sin(player.yaw) + dz * -Math.cos(player.yaw)) / d;
    let o = dot > 0.1 ? Math.min(1, Math.max(0, 1 - (d - 9) / 9)) : 0;
    if (!hot && o > 0 && st.destId && st.destId !== poi.id) o *= 0.5;
    if (hot) o = dot > 0.05 ? 1 : 0;
    el.current.style.opacity = String(o);
    el.current.style.pointerEvents = o > 0.3 ? 'auto' : 'none';
    el.current.dataset.near = d < 8 || hot ? '1' : '0';
    if (dist.current) dist.current.textContent = `${Math.round(d)}m`;
  });

  const base = CAT_COLOR[poi.cat];
  const color = isDest ? '#ffffff' : base;

  return (
    <group position={[poi.x, 0, poi.z]}>
      <group ref={gem}>
        <mesh>
          <octahedronGeometry args={[0.2, 0]} />
          <meshBasicMaterial color={color} />
        </mesh>
        <mesh scale={1.5}>
          <octahedronGeometry args={[0.2, 0]} />
          <meshBasicMaterial color={color} wireframe />
        </mesh>
      </group>
      <mesh position={[0, top / 2, 0]}>
        <cylinderGeometry args={[0.012, 0.012, top, 6]} />
        <meshBasicMaterial color={color} transparent opacity={0.5} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]}>
        <ringGeometry args={[0.28, 0.36, 28]} />
        <meshBasicMaterial color={color} transparent opacity={0.8} />
      </mesh>
      <Html position={[0, top + 0.45, 0]} center zIndexRange={[10, 0]} pointerEvents="none">
        <div
          ref={el}
          style={{ ['--c' as string]: base }}
          className={`pin${hot ? ' hot' : ''}`}
          onClick={(e) => {
            e.stopPropagation();
            useStore.getState().select(poi.id);
          }}
        >
          <span className="pin-ico">
            <CatIcon cat={poi.cat} size={14} />
          </span>
          <span className="pin-name">{poi.name}</span>
          <em className="pin-dist" ref={dist} />
        </div>
      </Html>
    </group>
  );
}

export function PoiPins() {
  return (
    <>
      {POIS.map((p) => (
        <Pin key={p.id} poi={p} />
      ))}
    </>
  );
}

function GuideArrow() {
  const g = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    const grp = g.current;
    if (!grp) return;
    const pa = useStore.getState().path;
    if (pa.length < 2) {
      grp.visible = false;
      return;
    }
    const pts: [number, number][] = [[player.x, player.z], ...pa.slice(1)];
    let total = 0;
    for (let i = 1; i < pts.length; i++) total += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    if (total < 3.4) {
      grp.visible = false;
      return;
    }
    let acc = 0;
    for (let i = 1; i < pts.length; i++) {
      const sl = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) || 1e-6;
      if (acc + 3 >= 3 && acc + sl >= 3) {
        const t = (3 - acc) / sl;
        const x = pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * t;
        const z = pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t;
        const tx = (pts[i][0] - pts[i - 1][0]) / sl;
        const tz = (pts[i][1] - pts[i - 1][1]) / sl;
        grp.visible = true;
        grp.position.set(x, 1.05 + Math.sin(clock.elapsedTime * 3) * 0.06, z);
        grp.rotation.y = Math.atan2(-tx, -tz);
        return;
      }
      acc += sl;
    }
  });
  return (
    <group ref={g} visible={false}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, -0.3]}>
        <coneGeometry args={[0.36, 0.7, 4]} />
        <meshBasicMaterial color="#ffffff" toneMapped={false} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0.3]}>
        <cylinderGeometry args={[0.1, 0.1, 0.6, 8]} />
        <meshBasicMaterial color="#9db9ff" toneMapped={false} />
      </mesh>
    </group>
  );
}

export function RouteLine() {
  const th = useTheme();
  const ping = useRef<(THREE.Mesh | null)[]>([]);
  const path = useStore((s) => s.path);
  const destId = useStore((s) => s.destId);
  const dash = useRef<any>(null);
  const chev = useRef<THREE.InstancedMesh>(null);
  const ring = useRef<THREE.Mesh>(null);

  useFrame(({ clock }, dt) => {
    if (dash.current?.material) dash.current.material.dashOffset -= dt * 0.9;
    if (ring.current) ring.current.rotation.z += dt * 1.5;
    const age = (performance.now() - useStore.getState().pingAt) / 1000;
    ping.current.forEach((m, i) => {
      if (!m) return;
      const ph = age / 2.0 - i * 0.22;
      if (ph > 0 && ph < 1) {
        m.visible = true;
        m.scale.setScalar(0.5 + ph * 9);
        (m.material as THREE.MeshBasicMaterial).opacity = (1 - ph) * 0.85;
      } else m.visible = false;
    });
    const m = chev.current;
    const pa = useStore.getState().path;
    if (m && pa.length > 1) {
      const gap = 1.3;
      let total = 0;
      for (let i = 1; i < pa.length; i++) total += Math.hypot(pa[i][0] - pa[i - 1][0], pa[i][1] - pa[i - 1][1]);
      const off = (clock.elapsedTime * 1.6) % gap;
      let n = 0;
      const o = new THREE.Object3D();
      for (let d = off; d < total && n < 80; d += gap) {
        let acc = 0;
        for (let i = 1; i < pa.length; i++) {
          const sl = Math.hypot(pa[i][0] - pa[i - 1][0], pa[i][1] - pa[i - 1][1]);
          if (acc + sl >= d) {
            const t = (d - acc) / sl;
            const x = pa[i - 1][0] + (pa[i][0] - pa[i - 1][0]) * t;
            const z = pa[i - 1][1] + (pa[i][1] - pa[i - 1][1]) * t;
            o.position.set(x, 0.08, z);
            o.rotation.set(-Math.PI / 2, 0, Math.atan2(pa[i][0] - pa[i - 1][0], -(pa[i][1] - pa[i - 1][1])) * -1 + Math.PI);
            o.updateMatrix();
            m.setMatrixAt(n++, o.matrix);
            break;
          }
          acc += sl;
        }
      }
      m.count = n;
      m.instanceMatrix.needsUpdate = true;
    }
  });

  const dest = poiById(destId);
  if (!dest || path.length < 2) return null;
  const pts = path.map(([x, z]) => new THREE.Vector3(x, 0.06, z));

  return (
    <group>
      <GuideArrow />
      <Line points={pts} color={th.accent} lineWidth={16} transparent opacity={0.22} />
      <Line ref={dash} points={pts} color={th.soft} lineWidth={4} dashed dashSize={0.55} gapSize={0.35} />
      <instancedMesh ref={chev} args={[undefined, undefined, 80]} frustumCulled={false}>
        <coneGeometry args={[0.28, 0.5, 3]} />
        <meshBasicMaterial color="#ffffff" transparent opacity={0.9} />
      </instancedMesh>
      <group position={[dest.x, 0, dest.z]}>
        <mesh position={[0, 4, 0]}>
          <cylinderGeometry args={[0.5, 0.5, 8, 24, 1, true]} />
          <meshBasicMaterial
            color={th.hi}
            transparent
            opacity={0.2}
            side={THREE.DoubleSide}
            depthWrite={false}
            blending={THREE.AdditiveBlending}
          />
        </mesh>
        {[0, 1, 2].map((i) => (
          <mesh key={i} ref={(m) => {
              ping.current[i] = m;
            }} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.08, 0]} visible={false}>
            <ringGeometry args={[0.9, 1, 48]} />
            <meshBasicMaterial color="#ffffff" transparent opacity={0.8} depthWrite={false} toneMapped={false} />
          </mesh>
        ))}
        <mesh ref={ring} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
          <ringGeometry args={[0.55, 0.75, 6]} />
          <meshBasicMaterial color="#ffffff" />
        </mesh>
      </group>
    </group>
  );
}

export function Dust() {
  const geo = useRef<THREE.BufferGeometry>(null);
  const N = 260;
  const pos = useRef(
    (() => {
      const a = new Float32Array(N * 3);
      for (let i = 0; i < N; i++) {
        a[i * 3] = SCENE.minX + Math.random() * (SCENE.maxX - SCENE.minX);
        a[i * 3 + 1] = Math.random() * 3;
        a[i * 3 + 2] = SCENE.minZ + Math.random() * (SCENE.maxZ - SCENE.minZ);
      }
      return a;
    })(),
  );
  useFrame((_, dt) => {
    const a = pos.current;
    for (let i = 0; i < N; i++) {
      a[i * 3 + 1] += dt * 0.08;
      if (a[i * 3 + 1] > 3) a[i * 3 + 1] = 0;
    }
    if (geo.current) geo.current.attributes.position.needsUpdate = true;
  });
  return (
    <points frustumCulled={false}>
      <bufferGeometry ref={geo}>
        <bufferAttribute attach="attributes-position" array={pos.current} count={N} itemSize={3} />
      </bufferGeometry>
      <pointsMaterial color="#7da2ff" size={0.045} transparent opacity={0.55} depthWrite={false} sizeAttenuation />
    </points>
  );
}
