"""3-panel sync video in the Namma Space classroom-demo style:
  1 ORIGINAL VIDEO | 2 POINT MAP (VGGT-1B) | 3 RENDERED MESH  -- panels 2 and 3 rendered from the solved camera poses.
usage: python compose3.py CLIP SCENE_DIR OUT.mp4 [--title "..."] [--note "..."] [--slow 1.6]
"""
import argparse, json
from pathlib import Path
import numpy as np, cv2, imageio
import open3d as o3d
from open3d.visualization import rendering
from scipy.spatial.transform import Rotation as Rot, Slerp

W, H = 1280, 720
PW, PH = 426, 358
TOP = 180
BG = (14, 10, 8)
F = cv2.FONT_HERSHEY_DUPLEX
BLUE = (246, 130, 59)


def load(d):
    d = Path(d)
    pj = json.loads((d / "poses.json").read_text())
    P = np.array([p["p"] for p in pj["poses"]], float)
    R = np.array([np.array(p["R"]).reshape(3, 3) for p in pj["poses"]])
    pts = np.fromfile(d / "cloud_pos.bin", np.float32).reshape(-1, 3)
    col = np.fromfile(d / "cloud_col.bin", np.uint8).reshape(-1, 3)
    mesh = o3d.io.read_triangle_mesh(str(d / "mesh.ply"))
    return P, R, pj["fovy"], pts, col, mesh


def path(P, R, n):
    tk = np.linspace(0, 1, len(P)); t = np.linspace(0, 1, n)
    Pi = np.stack([np.interp(t, tk, P[:, i]) for i in range(3)], 1)
    ker = np.ones(7) / 7
    Pi = np.stack([np.convolve(np.pad(Pi[:, i], 3, mode="edge"), ker, "valid") for i in range(3)], 1)
    return Pi, Slerp(tk, Rot.from_matrix(R))(t).as_matrix()


def point_map(pts, col, eye, Rgl, fovy):
    """White-dot point map like the VGGT panel: points shaded by depth, tinted slightly with their colour."""
    Rcv = Rgl @ np.diag([1.0, -1.0, -1.0])
    X = (pts - eye) @ Rcv
    z = X[:, 2]; m = (z > 0.1) & (z < 25)
    f = (PH / 2) / np.tan(np.radians(fovy) / 2)
    u = (X[m, 0] / z[m] * f + PW / 2).astype(int); v = (X[m, 1] / z[m] * f + PH / 2).astype(int)
    zz = z[m]; cc = col[m][:, ::-1].astype(np.float32)
    k = (u >= 0) & (u < PW) & (v >= 0) & (v < PH)
    u, v, zz, cc = u[k], v[k], zz[k], cc[k]
    shade = np.clip(1.25 - zz / 9.0, 0.25, 1.0)[:, None]
    c = (0.65 * 235 + 0.35 * cc) * shade
    o = np.argsort(-zz)
    img = np.zeros((PH, PW, 3), np.float32)
    img[v[o], u[o]] = c[o]
    return img.clip(0, 255).astype(np.uint8)


def mesh_renderer(mesh):
    r = rendering.OffscreenRenderer(PW, PH)
    r.scene.set_background([0.03, 0.04, 0.06, 1])
    r.scene.view.set_color_grading(rendering.ColorGrading(rendering.ColorGrading.Quality.HIGH,
                                                          rendering.ColorGrading.ToneMapping.LINEAR))
    m = rendering.MaterialRecord(); m.shader = "defaultUnlit"
    r.scene.add_geometry("mesh", mesh, m)
    return r


def text(img, s, xy, scale, col, th=1):
    cv2.putText(img, s, xy, F, scale, col, th, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip"); ap.add_argument("scene"); ap.add_argument("out")
    ap.add_argument("--title", default="one walkthrough video  to  a navigable 3D model  -  all three views play in sync")
    ap.add_argument("--note", default="Point map and mesh are rendered from the solved camera poses  |  empty areas were never seen by the camera  |  stock clip, scale estimated")
    ap.add_argument("--slow", type=float, default=1.6)
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.clip); frames = []
    while True:
        ok, fr = cap.read()
        if not ok: break
        frames.append(cv2.resize(fr, (PW, PH), interpolation=cv2.INTER_AREA))
    fps_src = cap.get(cv2.CAP_PROP_FPS) or 25
    n = int(len(frames) / fps_src * a.slow * 30)
    P, R, fovy, pts, col, mesh = load(a.scene)
    Pi, Ri = path(P, R, n)
    rm = mesh_renderer(mesh)

    wr = imageio.get_writer(a.out, fps=30, codec="libx264", quality=8, macro_block_size=1)
    for i in range(n):
        can = np.full((H, W, 3), BG, np.uint8)
        cv2.rectangle(can, (0, 120), (W, 172), (26, 18, 12), -1)
        text(can, "NAMMA SPACE", (18, 154), 0.8, (255, 255, 255), 2)
        text(can, a.title, (215, 152), 0.48, (200, 190, 180))
        f = frames[min(int(i / n * len(frames)), len(frames) - 1)]
        eye, Rg = Pi[i], Ri[i]
        fwd = -Rg[:, 2]; upv = Rg[:, 1]
        rm.setup_camera(fovy, eye + fwd, eye, upv)
        mimg = cv2.cvtColor(np.asarray(rm.render_to_image()), cv2.COLOR_RGB2BGR)
        pimg = point_map(pts, col, eye, Rg, fovy)
        for k, (img, lab) in enumerate([(f, "1  ORIGINAL VIDEO"), (pimg, "2  POINT MAP  (VGGT-1B)"), (mimg, "3  RENDERED MESH")]):
            x = k * (PW + 1)
            can[TOP:TOP + PH, x:x + PW] = img
            tw = cv2.getTextSize(lab, F, 0.5, 1)[0][0]
            cv2.rectangle(can, (x + 8, TOP + 6), (x + 22 + tw, TOP + 30), (30, 24, 20), -1)
            text(can, lab, (x + 15, TOP + 24), 0.5, (255, 255, 255))
        cv2.line(can, (0, TOP - 1), (W, TOP - 1), BLUE, 2); cv2.line(can, (0, TOP + PH), (W, TOP + PH), BLUE, 2)
        text(can, a.note, (18, TOP + PH + 26), 0.45, (215, 205, 195))
        wr.append_data(cv2.cvtColor(can, cv2.COLOR_BGR2RGB))
    wr.close()
    print("wrote", a.out, n, "frames", round(n / 30, 1), "s", flush=True)
    import os; os._exit(0)


if __name__ == "__main__":
    main()
