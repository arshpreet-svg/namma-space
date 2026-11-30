"""5-panel comparison video.
Left: original clip.  Centre: Sambhav / PoseCam (mesh top, render bottom).  Right: Azlaan / Namma Space (mesh top, render bottom).
usage: python compose5.py CLIP SCENE_DIR OUT.mp4 [--slow 2.5] [--sambhav-dir DIR]
SCENE_DIR is a refine_run output (mesh.ply, cloud_pos.bin, cloud_col.bin, poses.json, info.json).
If --sambhav-dir is not given the centre column is a labelled placeholder.
"""
import argparse, json
from pathlib import Path
import numpy as np, cv2, imageio
import open3d as o3d
from open3d.visualization import rendering
from scipy.spatial.transform import Rotation as Rot, Slerp

W, H = 1920, 1080
COL = 640
PW, PH = 640, 360          # panel image size
BG = (18, 18, 22)
FONT = cv2.FONT_HERSHEY_SIMPLEX


def load_scene(d):
    d = Path(d)
    pj = json.loads((d / "poses.json").read_text())
    P = np.array([p["p"] for p in pj["poses"]], float)
    R = np.array([np.array(p["R"]).reshape(3, 3) for p in pj["poses"]])  # c2w, OpenGL axes
    mesh = o3d.io.read_triangle_mesh(str(d / "mesh.ply"))
    mesh.compute_vertex_normals()
    pts = np.fromfile(d / "cloud_pos.bin", np.float32).reshape(-1, 3)
    col = np.fromfile(d / "cloud_col.bin", np.uint8).reshape(-1, 3)
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts.astype(np.float64)))
    pc.colors = o3d.utility.Vector3dVector(col / 255.0)
    info = json.loads((d / "info.json").read_text()) if (d / "info.json").exists() else {}
    return dict(P=P, R=R, fovy=pj["fovy"], mesh=mesh, pc=pc, info=info)


def interp(sc, n_out):
    """Smooth camera path: n_out poses spread over the keyframe trajectory."""
    k = len(sc["P"])
    t_key = np.linspace(0, 1, k)
    t = np.linspace(0, 1, n_out)
    P = np.stack([np.interp(t, t_key, sc["P"][:, i]) for i in range(3)], 1)
    # light smoothing of positions
    ker = np.ones(9) / 9
    P = np.stack([np.convolve(np.pad(P[:, i], 4, mode="edge"), ker, "valid") for i in range(3)], 1)
    Rs = Slerp(t_key, Rot.from_matrix(sc["R"]))(t).as_matrix()
    return P, Rs


def make_renderer(fovy):
    r = rendering.OffscreenRenderer(PW, PH)
    r.scene.set_background([BG[2] / 255, BG[1] / 255, BG[0] / 255, 1])
    return r


def set_cam(r, fovy, eye, R_gl, back=0.0, up=0.0, tilt=0.0):
    fwd = -R_gl[:, 2]; upv = R_gl[:, 1]
    eye = eye - back * fwd + up * upv
    look = fwd - tilt * upv
    r.setup_camera(fovy, eye + look, eye, upv)


def mesh_renderer(sc):
    r = make_renderer(sc["fovy"])
    m = rendering.MaterialRecord(); m.shader = "defaultLit"; m.base_color = [0.78, 0.8, 0.85, 1]
    g = o3d.geometry.TriangleMesh(sc["mesh"]); g.vertex_colors = o3d.utility.Vector3dVector()
    r.scene.add_geometry("mesh", g, m)
    r.scene.scene.set_sun_light([0.3, -1, -0.4], [1, 1, 1], 60000)
    r.scene.scene.enable_sun_light(True)
    # camera path as a cyan line
    ls = o3d.geometry.LineSet(o3d.utility.Vector3dVector(sc["P"]),
                              o3d.utility.Vector2iVector([[i, i + 1] for i in range(len(sc["P"]) - 1)]))
    ls.paint_uniform_color([0.1, 0.85, 1.0])
    lm = rendering.MaterialRecord(); lm.shader = "unlitLine"; lm.line_width = 4
    r.scene.add_geometry("path", ls, lm)
    return r


def color_renderer(sc):
    r = make_renderer(sc["fovy"])
    has_col = sc["mesh"].has_vertex_colors()
    m = rendering.MaterialRecord(); m.shader = "defaultUnlit"
    if has_col:
        r.scene.add_geometry("mesh", sc["mesh"], m)
    m2 = rendering.MaterialRecord(); m2.shader = "defaultUnlit"; m2.point_size = 3
    r.scene.add_geometry("pc", sc["pc"], m2)
    return r


def splat(sc, eye, R_gl, w=PW, h=PH):
    """Exact-colour render: project coloured points from the camera pose with a z-buffer."""
    P = np.asarray(sc["pc"].points); C = (np.asarray(sc["pc"].colors) * 255).astype(np.uint8)[:, ::-1]
    R_cv = R_gl @ np.diag([1.0, -1.0, -1.0])        # c2w, OpenCV axes
    X = (P - eye) @ R_cv
    z = X[:, 2]; m = z > 0.05
    f = (h / 2) / np.tan(np.radians(sc["fovy"]) / 2)
    u = (X[m, 0] / z[m] * f + w / 2).astype(int); v = (X[m, 1] / z[m] * f + h / 2).astype(int)
    zz, cc = z[m], C[m]
    k = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    u, v, zz, cc = u[k], v[k], zz[k], cc[k]
    o = np.argsort(-zz)
    img = np.zeros((h, w, 3), np.uint8); zb = np.full((h, w), np.inf)
    img[v[o], u[o]] = cc[o]; zb[v[o], u[o]] = zz[o]
    hole = np.isinf(zb).astype(np.uint8)
    fill = cv2.dilate(img, np.ones((3, 3), np.uint8))
    img[hole > 0] = fill[hole > 0]
    img[(img.sum(2) == 0)] = BG
    return img


def panel(img, title, sub, accent):
    """Place a PWxPH image in a COLx540 tile with a title bar."""
    t = np.full((540, COL, 3), BG, np.uint8)
    cv2.rectangle(t, (0, 0), (COL, 4), accent, -1)
    cv2.putText(t, title, (16, 44), FONT, 0.85, (240, 240, 240), 2, cv2.LINE_AA)
    cv2.putText(t, sub, (16, 76), FONT, 0.55, (170, 170, 180), 1, cv2.LINE_AA)
    y0 = 540 - PH - 40
    t[y0:y0 + PH] = cv2.resize(img, (PW, PH))
    return t


def placeholder(lines):
    im = np.full((PH, PW, 3), (32, 30, 36), np.uint8)
    for i in range(0, PW + PH, 28):
        cv2.line(im, (i, 0), (i - PH, PH), (40, 38, 46), 10)
    for j, s in enumerate(lines):
        sz = cv2.getTextSize(s, FONT, 0.6, 1)[0]
        cv2.putText(im, s, ((PW - sz[0]) // 2, 140 + j * 32), FONT, 0.6, (200, 200, 210), 1, cv2.LINE_AA)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip"); ap.add_argument("scene"); ap.add_argument("out")
    ap.add_argument("--slow", type=float, default=2.5, help="play the clip this many times slower")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--sambhav-dir")
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.clip)
    frames = []
    while True:
        ok, f = cap.read()
        if not ok: break
        frames.append(cv2.resize(f, (PW, PH)))
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 25
    dur = len(frames) / src_fps * a.slow
    n = int(dur * a.fps)

    az = load_scene(a.scene)
    P, Rs = interp(az, n)
    rm = mesh_renderer(az)
    info = az["info"]
    pts = info.get("cloud_after_outlier_removal", len(az["pc"].points))
    tris = len(az["mesh"].triangles)

    sam = load_scene(a.sambhav_dir) if a.sambhav_dir else None
    if sam:
        Ps, Rss = interp(sam, n); sm, scol = mesh_renderer(sam), color_renderer(sam)
    ph = placeholder(["PoseCam (ARCore) tracks live on the phone,", "using camera + IMU sensors.",
                      "It cannot process a downloaded video.", "", "Needs a PoseCam phone recording."])

    W_ = imageio.get_writer(a.out, fps=a.fps, codec="libx264", quality=8, macro_block_size=1)
    A_SAM, A_AZ, A_SRC = (90, 170, 255), (255, 200, 40), (200, 200, 200)
    for i in range(n):
        f = frames[min(int(i / n * len(frames)), len(frames) - 1)]
        set_cam(rm, az["fovy"], P[i], Rs[i], back=1.2, up=2.2, tilt=0.6)
        a_mesh = cv2.cvtColor(np.asarray(rm.render_to_image()), cv2.COLOR_RGB2BGR)
        a_ren = splat(az, P[i], Rs[i])
        if sam:
            set_cam(sm, sam["fovy"], Ps[i], Rss[i], back=1.2, up=2.2, tilt=0.6); set_cam(scol, sam["fovy"], Ps[i], Rss[i])
            s_mesh = cv2.cvtColor(np.asarray(sm.render_to_image()), cv2.COLOR_RGB2BGR)
            s_ren = cv2.cvtColor(np.asarray(scol.render_to_image()), cv2.COLOR_RGB2BGR)
        else:
            s_mesh = s_ren = ph

        can = np.full((H, W, 3), BG, np.uint8)
        # left: original, full height column
        cv2.rectangle(can, (0, 0), (COL, 4), A_SRC, -1)
        cv2.putText(can, "ORIGINAL VIDEO", (16, 44), FONT, 0.85, (240, 240, 240), 2, cv2.LINE_AA)
        cv2.putText(can, "input to both systems", (16, 76), FONT, 0.55, (170, 170, 180), 1, cv2.LINE_AA)
        y0 = (H - PH) // 2
        can[y0:y0 + PH, :COL] = f
        cv2.putText(can, f"t = {i / a.fps / a.slow:4.1f} s  (x{1 / a.slow:.2f} speed)", (16, y0 + PH + 36), FONT, 0.55, (170, 170, 180), 1, cv2.LINE_AA)
        can[:540, COL:2 * COL] = panel(s_mesh, "SAMBHAV - PoseCam: mesh", "ARCore pose + phone sensors", A_SAM)
        can[540:, COL:2 * COL] = panel(s_ren, "SAMBHAV - PoseCam: render", "view from tracked camera", A_SAM)
        can[:540, 2 * COL:] = panel(a_mesh, "AZLAAN - Namma Space: mesh", f"VGGT-1B + TSDF, {tris:,} triangles, cyan = camera path", A_AZ)
        can[540:, 2 * COL:] = panel(a_ren, "AZLAAN - Namma Space: render", f"{pts:,} colour points, from reconstructed camera", A_AZ)
        cv2.line(can, (COL, 0), (COL, H), (60, 60, 70), 2); cv2.line(can, (2 * COL, 0), (2 * COL, H), (60, 60, 70), 2)
        cv2.line(can, (COL, 540), (W, 540), (60, 60, 70), 2)
        W_.append_data(cv2.cvtColor(can, cv2.COLOR_BGR2RGB))
    W_.close()
    print("wrote", a.out, n, "frames", round(n / a.fps, 1), "s", flush=True)
    import os; os._exit(0)


if __name__ == "__main__":
    main()
