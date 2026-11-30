"""Turn a harness output dir (points/colors/cams) into web assets: point cloud, Poisson mesh, camera path.

    python -m vortex2.export_scene --src ../data/work/house_vggt --dst ../web/public/scenes/house
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--cloud-points", type=int, default=1_200_000)
    ap.add_argument("--voxel", type=float, default=0.04)
    ap.add_argument("--depth", type=int, default=9)
    ap.add_argument("--tris", type=int, default=250_000)
    a = ap.parse_args()
    src, dst = Path(a.src), Path(a.dst)
    dst.mkdir(parents=True, exist_ok=True)

    pts = np.load(src / "points.npy")
    cols = np.load(src / "colors.npy")
    cams = np.load(src / "cams.npy")

    # ---- point cloud asset (random subsample keeps density uniform enough for a viewer)
    rng = np.random.default_rng(0)
    sel = rng.choice(len(pts), min(a.cloud_points, len(pts)), replace=False)
    pts[sel].astype(np.float32).tofile(dst / "cloud_pos.bin")
    cols[sel].astype(np.uint8).tofile(dst / "cloud_col.bin")
    (dst / "cams.json").write_text(json.dumps(cams.round(3).tolist()))

    # ---- mesh asset: prefer the TSDF surface fused from per-view depth; fall back to Poisson
    if (src / "mesh_tsdf.ply").exists():
        import shutil
        shutil.copy(src / "mesh_tsdf.ply", dst / "mesh.ply")
        m = o3d.io.read_triangle_mesh(str(dst / "mesh.ply"))
        print("tsdf mesh copied:", len(m.triangles), "tris")
        (dst / "info.json").write_text(json.dumps({"points": int(len(pts)), "mesh_tris": len(m.triangles), "mesh": "tsdf"}))
        return
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(pts.astype(np.float64))
    pcd.colors = o3d.utility.Vector3dVector(cols.astype(np.float64) / 255.0)
    pcd = pcd.voxel_down_sample(a.voxel)
    pcd, _ = pcd.remove_statistical_outlier(nb_neighbors=20, std_ratio=2.0)
    pcd.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=a.voxel * 3, max_nn=30))
    # orient every normal toward the nearest camera that observed the scene
    P = np.asarray(pcd.points)
    N = np.asarray(pcd.normals)
    _, ci = cKDTree(cams).query(P)
    flip = np.einsum("ij,ij->i", N, cams[ci] - P) < 0
    N[flip] *= -1
    pcd.normals = o3d.utility.Vector3dVector(N)
    print("poisson input points:", len(P))
    mesh, dens = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(pcd, depth=a.depth)
    dens = np.asarray(dens)
    mesh.remove_vertices_by_mask(dens < np.quantile(dens, 0.10))
    mesh.crop(pcd.get_axis_aligned_bounding_box())
    mesh = mesh.simplify_quadric_decimation(a.tris)
    mesh.remove_degenerate_triangles()
    mesh.compute_vertex_normals()
    o3d.io.write_triangle_mesh(str(dst / "mesh.ply"), mesh, write_ascii=False)
    print("mesh:", len(mesh.vertices), "verts,", len(mesh.triangles), "tris")
    bb = pcd.get_axis_aligned_bounding_box()
    (dst / "info.json").write_text(json.dumps({
        "min": bb.get_min_bound().round(2).tolist(), "max": bb.get_max_bound().round(2).tolist(),
        "points": int(len(pts)), "mesh_tris": len(mesh.triangles),
    }))


if __name__ == "__main__":
    main()
