import * as THREE from 'three';
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js';
import { NavGrid } from './real/navgrid';
import { setGrid } from './grid';
import { RawPoi, setScene } from './venue';
import { resetPlayer } from './player';

export const sceneGeo: { geometry: THREE.BufferGeometry | null } = { geometry: null };

export const sceneIdFromUrl = () => {
  const id = new URLSearchParams(window.location.search).get('scene') ?? 'office';
  return /^[A-Za-z0-9_-]+$/.test(id) ? id : 'office';
};

const json = async (u: string) => {
  const r = await fetch(u);
  if (!r.ok) throw new Error(`${u}: ${r.status}`);
  return r.json();
};

export async function loadScene(id: string, onProgress: (f: number, text: string) => void) {
  const base = `${process.env.NEXT_PUBLIC_BASE_PATH || ""}/scenes/${id}`;
  onProgress(0.05, 'Reading scene');
  const [info, poseFile, gridJson] = await Promise.all([json(`${base}/info.json`), json(`${base}/poses.json`), json(`${base}/navgrid.json`)]);
  const raw: RawPoi[] = await fetch(`${base}/pois.json`)
    .then((r) => (r.ok ? r.json() : []))
    .catch(() => []);

  onProgress(0.15, 'Downloading 3D surface');
  const buf = await (await fetch(`${base}/mesh.ply`)).arrayBuffer();
  onProgress(0.7, 'Building surface');
  const g = new PLYLoader().parse(buf);
  for (const name of Object.keys(g.attributes)) {
    const a = g.getAttribute(name) as THREE.BufferAttribute;
    if (a.array instanceof Float64Array) g.setAttribute(name, new THREE.BufferAttribute(new Float32Array(a.array), a.itemSize));
  }
  sceneGeo.geometry?.dispose();
  sceneGeo.geometry = g;

  const grid = NavGrid.fromJSON(gridJson);
  setGrid(grid);

  const poses = poseFile.poses as { p: number[]; R: number[] }[];
  const ys = poses.map((p) => p.p[1]).sort((a, b) => a - b);
  const eye = ys[Math.floor(ys.length / 2)];
  const p0 = poses[0];
  const yaw = Math.atan2(p0.R[2], p0.R[8]);
  setScene(id, info, eye, { x: p0.p[0], z: p0.p[2], yaw }, grid, raw);
  resetPlayer();
  onProgress(1, 'Ready');
}
