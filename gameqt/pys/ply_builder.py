#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3D 경기장 기물/구름/염소/이경영/김사장 PLY 절차적 생성 전용 모듈(평상시 게임 실행과 분리)"""

import os
import numpy as np

ASSET_SPEC_VERSION = "v5_turn_golf_balls_white_orange"
SCENERY_SPEC_VERSION = "v1_goat_cloud_ply"
BOSS_RIG_VERSION = "v6_mii_rough_allback_nanninggu_boxers_clean"
PAPA64_RIG_VERSION = "v3_n64_mallet_front_fixed"


class _MeshBuilder:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.colors = []
        self._v_offset = 0

    def add_part(self, v: np.ndarray, f: np.ndarray, rgba, shade_ao: bool = True):
        v = np.asarray(v, dtype=np.float32)
        f = np.asarray(f, dtype=np.int32)
        c = np.tile(np.asarray(rgba, dtype=np.float32), (len(v), 1))
        if shade_ao and len(v) > 0:
            z_min, z_max = float(v[:, 2].min()), float(v[:, 2].max())
            span = max(z_max - z_min, 1.0)
            ao = 0.82 + 0.24 * ((v[:, 2] - z_min) / span)
            c[:, :3] = np.clip(c[:, :3] * ao[:, None], 0, 255)
        self.verts.append(v)
        self.faces.append(f + self._v_offset)
        self.colors.append(c.astype(np.uint8))
        self._v_offset += len(v)

    def build(self):
        V = np.vstack(self.verts).astype(np.float32)
        F = np.vstack(self.faces).astype(np.int32)
        C = np.vstack(self.colors).astype(np.uint8)
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        vn = np.zeros_like(V)
        np.add.at(vn, F[:, 0], fn)
        np.add.at(vn, F[:, 1], fn)
        np.add.at(vn, F[:, 2], fn)
        N = (vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-8)).astype(np.float32)
        return V, F, N, C


def _write_binary_ply(filename: str, V: np.ndarray, F: np.ndarray, N: np.ndarray, C: np.ndarray):
    header = (
        "ply\nformat binary_little_endian 1.0\n"
        f"element vertex {len(V)}\n"
        "property float x\nproperty float y\nproperty float z\n"
        "property float nx\nproperty float ny\nproperty float nz\n"
        "property uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\n"
        f"element face {len(F)}\n"
        "property list uchar int vertex_indices\nend_header\n"
    ).encode("ascii")

    with open(filename, "wb") as fp:
        fp.write(header)
        v_dtype = np.dtype([
            ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
            ("nx", "<f4"), ("ny", "<f4"), ("nz", "<f4"),
            ("r", "u1"), ("g", "u1"), ("b", "u1"), ("a", "u1"),
        ])
        v_buf = np.empty(len(V), dtype=v_dtype)
        v_buf["x"], v_buf["y"], v_buf["z"] = V[:, 0], V[:, 1], V[:, 2]
        v_buf["nx"], v_buf["ny"], v_buf["nz"] = N[:, 0], N[:, 1], N[:, 2]
        v_buf["r"], v_buf["g"], v_buf["b"], v_buf["a"] = C[:, 0], C[:, 1], C[:, 2], C[:, 3]
        fp.write(v_buf.tobytes())

        f_dtype = np.dtype([("cnt", "u1"), ("i0", "<i4"), ("i1", "<i4"), ("i2", "<i4")])
        f_buf = np.empty(len(F), dtype=f_dtype)
        f_buf["cnt"] = 3
        f_buf["i0"], f_buf["i1"], f_buf["i2"] = F[:, 0], F[:, 1], F[:, 2]
        fp.write(f_buf.tobytes())


def _make_sweep_tube(path_pts: np.ndarray, radii: np.ndarray, n_seg: int = 24):
    angles = np.linspace(0, 2 * np.pi, n_seg, endpoint=False)
    tangents = np.zeros_like(path_pts)
    tangents[0] = path_pts[1] - path_pts[0]
    tangents[-1] = path_pts[-1] - path_pts[-2]
    tangents[1:-1] = path_pts[2:] - path_pts[:-2]
    tangents /= np.linalg.norm(tangents, axis=1, keepdims=True)

    binormal = np.array([0.0, 1.0, 0.0])
    verts = []
    for pt, tan, r in zip(path_pts, tangents, radii):
        normal = np.cross(binormal, tan)
        normal /= np.linalg.norm(normal)
        for a in angles:
            verts.append(pt + r * (np.cos(a) * normal + np.sin(a) * binormal))
    verts = np.array(verts, dtype=np.float32)

    faces = []
    for i in range(len(path_pts) - 1):
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            v0, v1 = i * n_seg + j, i * n_seg + jn
            v2, v3 = (i + 1) * n_seg + jn, (i + 1) * n_seg + j
            faces.extend([[v0, v1, v2], [v0, v2, v3]])
    return verts, np.array(faces, dtype=np.int32)


def _make_lathe_profile(cx: float, cy: float, profile_rz: list, n_seg: int = 24, scale_y: float = 1.0):
    angles = np.linspace(0, 2 * np.pi, n_seg, endpoint=False)
    verts = [[cx + r * np.cos(a), cy + r * scale_y * np.sin(a), z] for r, z in profile_rz for a in angles]
    verts = np.array(verts, dtype=np.float32)
    faces = []
    nr = len(profile_rz)
    for i in range(nr - 1):
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            v0, v1 = i * n_seg + j, i * n_seg + jn
            v2, v3 = (i + 1) * n_seg + jn, (i + 1) * n_seg + j
            faces.extend([[v0, v1, v2], [v0, v2, v3]])
    if profile_rz[0][0] > 1e-4:
        bc = len(verts)
        verts = np.vstack([verts, [[cx, cy, profile_rz[0][1]]]])
        for j in range(n_seg):
            faces.append([bc, (j + 1) % n_seg, j])
    if profile_rz[-1][0] > 1e-4:
        tc = len(verts)
        verts = np.vstack([verts, [[cx, cy, profile_rz[-1][1]]]])
        base = (nr - 1) * n_seg
        for j in range(n_seg):
            faces.append([tc, base + j, base + (j + 1) % n_seg])
    return verts, np.array(faces, dtype=np.int32)


def _make_sharp_box(cx, cy, cz, sx, sy, sz):
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    quads = [
        [[cx - hx, cy - hy, cz - hz], [cx + hx, cy - hy, cz - hz], [cx + hx, cy - hy, cz + hz], [cx - hx, cy - hy, cz + hz]],
        [[cx + hx, cy + hy, cz - hz], [cx - hx, cy + hy, cz - hz], [cx - hx, cy + hy, cz + hz], [cx + hx, cy + hy, cz + hz]],
        [[cx + hx, cy - hy, cz - hz], [cx + hx, cy + hy, cz - hz], [cx + hx, cy + hy, cz + hz], [cx + hx, cy - hy, cz + hz]],
        [[cx - hx, cy + hy, cz - hz], [cx - hx, cy - hy, cz - hz], [cx - hx, cy - hy, cz + hz], [cx - hx, cy + hy, cz + hz]],
        [[cx - hx, cy - hy, cz + hz], [cx + hx, cy - hy, cz + hz], [cx + hx, cy + hy, cz + hz], [cx - hx, cy + hy, cz + hz]],
        [[cx - hx, cy + hy, cz - hz], [cx + hx, cy + hy, cz - hz], [cx + hx, cy - hy, cz - hz], [cx - hx, cy - hy, cz - hz]],
    ]
    verts, faces = [], []
    for idx, q in enumerate(quads):
        b = idx * 4
        verts.extend(q)
        faces.extend([[b, b + 1, b + 2], [b, b + 2, b + 3]])
    return np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)


def _make_bevel_box(cx, cy, cz, sx, sy, sz, bevel=0.6):
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    b = min(bevel, hx * 0.4, hy * 0.4, hz * 0.4)
    pts_xy = [
        (hx - b, -hy), (hx, -hy + b), (hx, hy - b), (hx - b, hy),
        (-hx + b, hy), (-hx, hy - b), (-hx, -hy + b), (-hx + b, -hy),
    ]
    layers = [(-hz, 0.88), (-hz + b, 1.0), (hz - b, 1.0), (hz, 0.88)]
    verts = np.array([[cx + px * sc, cy + py * sc, cz + zo] for zo, sc in layers for px, py in pts_xy], dtype=np.float32)
    faces, n_p = [], len(pts_xy)
    for i in range(len(layers) - 1):
        for j in range(n_p):
            jn = (j + 1) % n_p
            v0, v1, v2, v3 = i * n_p + j, i * n_p + jn, (i + 1) * n_p + jn, (i + 1) * n_p + j
            faces.extend([[v0, v1, v2], [v0, v2, v3]])
    bot_c = len(verts)
    verts = np.vstack([verts, [[cx, cy, cz - hz]]])
    for j in range(n_p):
        faces.append([bot_c, (j + 1) % n_p, j])
    top_c = len(verts)
    verts = np.vstack([verts, [[cx, cy, cz + hz]]])
    base = (len(layers) - 1) * n_p
    for j in range(n_p):
        faces.append([top_c, base + j, base + (j + 1) % n_p])
    return verts, np.array(faces, dtype=np.int32)


def _lp_ellipsoid(cx, cy, cz, rx, ry, rz, n_lat=7, n_lon=10):
    verts = [[cx, cy, cz - rz]]
    for i in range(1, n_lat):
        phi = -np.pi / 2 + np.pi * i / n_lat
        cp, sp = np.cos(phi), np.sin(phi)
        for j in range(n_lon):
            th = 2 * np.pi * j / n_lon
            verts.append([cx + rx * cp * np.cos(th), cy + ry * cp * np.sin(th), cz + rz * sp])
    verts.append([cx, cy, cz + rz])
    verts = np.array(verts, dtype=np.float32)
    faces = [[0, 1 + (j + 1) % n_lon, 1 + j] for j in range(n_lon)]
    for i in range(n_lat - 2):
        r0, r1 = 1 + i * n_lon, 1 + (i + 1) * n_lon
        for j in range(n_lon):
            jn = (j + 1) % n_lon
            faces.extend([[r0 + j, r0 + jn, r1 + jn], [r0 + j, r1 + jn, r1 + j]])
    top_i, r_last = len(verts) - 1, 1 + (n_lat - 2) * n_lon
    for j in range(n_lon):
        faces.append([top_i, r_last + j, r_last + (j + 1) % n_lon])
    return verts, np.array(faces, dtype=np.int32)


def _lp_spike(base_pt, tip_pt, radius=2.8, n_seg=5):
    b_pt, t_pt = np.asarray(base_pt, dtype=np.float32), np.asarray(tip_pt, dtype=np.float32)
    d = t_pt - b_pt
    d /= max(float(np.linalg.norm(d)), 1e-6)
    up = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    if abs(float(np.dot(d, up))) > 0.9:
        up = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    u = np.cross(up, d)
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    verts = [b_pt + radius * (np.cos(2 * np.pi * j / n_seg) * u + np.sin(2 * np.pi * j / n_seg) * w) for j in range(n_seg)]
    verts.extend([t_pt, b_pt])
    faces = []
    for j in range(n_seg):
        jn = (j + 1) % n_seg
        faces.extend([[j, jn, n_seg], [n_seg + 1, jn, j]])
    return np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)


def _xf(v, rot_xyz=(0, 0, 0), trans=(0, 0, 0)):
    rx, ry, rz = np.deg2rad(rot_xyz)
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float32)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float32)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float32)
    return (v @ (Rz @ Ry @ Rx).T) + np.asarray(trans, dtype=np.float32)


def _build_gate_42mm_ply(gate_num: int, main_rgba, trim_rgba, out_path: str):
    mb = _MeshBuilder()
    half_span, pipe_r, frame_h, corner_r = 18.5, 2.5, 40.0, 7.0
    z_top_c = frame_h - pipe_r
    z_arc_0 = z_top_c - corner_r

    pts = [[-half_span, 0.0, z] for z in np.linspace(-3.5, z_arc_0, 9, endpoint=False)]
    cx_l, cx_r = -half_span + corner_r, half_span - corner_r
    for th in np.linspace(np.pi, np.pi / 2.0, 14, endpoint=False):
        pts.append([cx_l + corner_r * np.cos(th), 0.0, z_arc_0 + corner_r * np.sin(th)])
    for x in np.linspace(cx_l, cx_r, 8, endpoint=False):
        pts.append([x, 0.0, z_top_c])
    for th in np.linspace(np.pi / 2.0, 0.0, 14, endpoint=False):
        pts.append([cx_r + corner_r * np.cos(th), 0.0, z_arc_0 + corner_r * np.sin(th)])
    for z in np.linspace(z_arc_0, -3.5, 10):
        pts.append([half_span, 0.0, z])

    pts = np.array(pts, dtype=np.float32)
    mb.add_part(*_make_sweep_tube(pts, np.full(len(pts), pipe_r, dtype=np.float32), 24), main_rgba, shade_ao=True)

    gunmetal = [52, 58, 68, 255]
    for sx in (-half_span, half_span):
        mb.add_part(*_make_lathe_profile(sx, 0.0, [(3.9, -0.5), (3.9, 1.2), (3.3, 2.2), (3.1, 4.5), (2.6, 5.2)], 22), gunmetal)
        for rz in (5.6, z_arc_0 - 0.8):
            mb.add_part(
                *_make_lathe_profile(sx, 0.0, [(2.52, rz - 0.6), (2.95, rz - 0.35), (2.95, rz + 0.35), (2.52, rz + 0.6)], 20),
                trim_rgba,
                shade_ao=False,
            )

    plate_cz = frame_h + 1.8
    mb.add_part(*_make_bevel_box(0.0, 0.0, plate_cz, 14.6, 3.2, 10.4, 0.8), trim_rgba)
    mb.add_part(*_make_sharp_box(0.0, 0.0, plate_cz, 12.4, 3.8, 8.2), [248, 248, 244, 255], shade_ao=False)
    for clx in (-5.6, 5.6):
        mb.add_part(*_make_bevel_box(clx, 0.0, z_top_c, 1.7, 5.4, 5.5, 0.45), gunmetal)

    if gate_num == 1:
        segs = [(0.35, plate_cz, 1.5, 5.6), (-0.65, plate_cz + 2.0, 1.75, 1.2), (0.25, plate_cz - 2.3, 3.7, 1.2)]
    elif gate_num == 2:
        segs = [
            (0.0, plate_cz + 2.25, 4.3, 1.2), (1.55, plate_cz + 1.12, 1.2, 2.3),
            (0.0, plate_cz, 4.3, 1.2), (-1.55, plate_cz - 1.12, 1.2, 2.3), (0.0, plate_cz - 2.25, 4.3, 1.2),
        ]
    else:
        segs = [
            (0.0, plate_cz + 2.25, 4.3, 1.2), (1.55, plate_cz, 1.2, 5.7),
            (0.25, plate_cz, 3.5, 1.2), (0.0, plate_cz - 2.25, 4.3, 1.2),
        ]

    digit_col = [20, 24, 32, 255]
    for u, nz, wu, wz in segs:
        mb.add_part(*_make_sharp_box(+u, -2.25, nz, wu, 0.8, wz), digit_col, shade_ao=False)
        mb.add_part(*_make_sharp_box(-u, +2.25, nz, wu, 0.8, wz), digit_col, shade_ao=False)
    _write_binary_ply(out_path, *mb.build())


def _build_yellow_goal_pole_ply(out_path: str):
    mb = _MeshBuilder()
    mb.add_part(*_make_lathe_profile(0.0, 0.0, [(4.6, -1.0), (4.6, 1.2), (3.6, 2.5), (3.0, 4.5)], 24), [52, 58, 68, 255])
    mb.add_part(*_make_lathe_profile(0.0, 0.0, [(2.8, -3.5), (2.8, 45.0), (2.4, 47.2), (1.2, 48.4), (0.01, 48.8)], 24), [255, 214, 0, 255])
    for rz, col in ((33.0, [30, 35, 44, 255]), (38.5, [214, 40, 40, 255])):
        mb.add_part(
            *_make_lathe_profile(0.0, 0.0, [(2.82, rz - 1.3), (3.02, rz - 1.0), (3.02, rz + 1.0), (2.82, rz + 1.3)], 24),
            col,
            shade_ao=False,
        )
    _write_binary_ply(out_path, *mb.build())


def _build_golf_ball_ply(
    out_path: str,
    base_rgb=(250.0, 252.0, 255.0),
    stripe_rgb=(225, 55, 50),
    min_rgb_clip: float = 185.0,
    radius: float = 4.0,
):
    t = (1.0 + np.sqrt(5.0)) / 2.0
    verts = np.array([
        [-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
        [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
        [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1],
    ], dtype=np.float64)
    verts /= np.linalg.norm(verts, axis=1, keepdims=True)
    faces = np.array([
        [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
        [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
        [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
        [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1],
    ], dtype=np.int32)

    for _ in range(3):
        edge_mid, new_faces, v_list = {}, [], verts.tolist()

        def get_mid(i1, i2):
            key = (min(i1, i2), max(i1, i2))
            if key not in edge_mid:
                m = 0.5 * (np.array(v_list[i1]) + np.array(v_list[i2]))
                m /= np.linalg.norm(m)
                edge_mid[key] = len(v_list)
                v_list.append(m.tolist())
            return edge_mid[key]

        for f0, f1, f2 in faces:
            a, b, c = get_mid(f0, f1), get_mid(f1, f2), get_mid(f2, f0)
            new_faces.extend([[f0, a, c], [f1, b, a], [f2, c, b], [a, b, c]])
        verts, faces = np.array(v_list, dtype=np.float64), np.array(new_faces, dtype=np.int32)

    ga = np.pi * (3.0 - np.sqrt(5.0))
    d_dirs = np.array([
        [np.sqrt(max(0.0, 1.0 - (1.0 - (2.0 * i + 1.0) / 84.0) ** 2)) * np.cos(ga * i),
         np.sqrt(max(0.0, 1.0 - (1.0 - (2.0 * i + 1.0) / 84.0) ** 2)) * np.sin(ga * i),
         1.0 - (2.0 * i + 1.0) / 84.0]
        for i in range(84)
    ])
    ang = np.arccos(np.clip(verts @ d_dirs.T, -1.0, 1.0).max(axis=1))
    prof = np.where(ang < 0.16, 1.0 - (ang / 0.16) ** 2, 0.0)
    V = ((verts - verts * (prof[:, None] * 0.055)) * radius).astype(np.float32)

    fn = np.cross(V[faces[:, 1]] - V[faces[:, 0]], V[faces[:, 2]] - V[faces[:, 0]])
    vn = np.zeros_like(V)
    np.add.at(vn, faces[:, 0], fn)
    np.add.at(vn, faces[:, 1], fn)
    np.add.at(vn, faces[:, 2], fn)
    N = (vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-8)).astype(np.float32)

    C = np.zeros((len(V), 4), dtype=np.uint8)
    C[:, 3] = 255
    rgb = np.clip(np.array(base_rgb, dtype=np.float64) * (1.0 - 0.18 * prof)[:, None], min_rgb_clip, 255.0)
    stripe = np.abs(verts[:, 0]) < 0.11
    rgb[stripe] = stripe_rgb
    C[:, :3] = rgb.astype(np.uint8)
    _write_binary_ply(out_path, V, faces, N, C)


def build_court_plys(base_dir: str):
    os.makedirs(base_dir, exist_ok=True)
    _build_gate_42mm_ply(1, [214, 40, 40, 255], [238, 194, 78, 255], os.path.join(base_dir, "gate_1.ply"))
    _build_gate_42mm_ply(2, [255, 109, 0, 255], [230, 234, 240, 255], os.path.join(base_dir, "gate_2.ply"))
    _build_gate_42mm_ply(3, [29, 78, 216, 255], [238, 194, 78, 255], os.path.join(base_dir, "gate_3.ply"))
    _build_yellow_goal_pole_ply(os.path.join(base_dir, "goal_pole.ply"))
    _build_golf_ball_ply(
        os.path.join(base_dir, "ball_white.ply"),
        base_rgb=(250.0, 252.0, 255.0),
        stripe_rgb=(225, 55, 50),
        min_rgb_clip=185.0,
        radius=4.0,
    )
    _build_golf_ball_ply(
        os.path.join(base_dir, "ball_orange.ply"),
        base_rgb=(255.0, 128.0, 22.0),
        stripe_rgb=(255, 245, 215),
        min_rgb_clip=45.0,
        radius=4.0,
    )
    with open(os.path.join(base_dir, ".asset_spec_version"), "w", encoding="utf-8") as fp:
        fp.write(ASSET_SPEC_VERSION)


def build_scenery_plys(plys_dir: str):
    os.makedirs(plys_dir, exist_ok=True)
    mb_c = _MeshBuilder()
    puff_specs = [
        (0.0, 0.0, 1.5, 22.0, 16.0, 11.0, [252, 254, 255, 255]),
        (-16.0, -3.0, -1.0, 15.0, 12.0, 8.0, [238, 245, 252, 255]),
        (16.5, 2.0, -0.5, 16.0, 12.5, 8.5, [238, 245, 252, 255]),
        (-6.0, 8.5, 0.5, 13.0, 10.5, 7.5, [244, 249, 255, 255]),
        (7.5, -7.5, 0.0, 13.5, 10.5, 7.5, [234, 242, 250, 255]),
    ]
    for cx, cy, cz, rx, ry, rz, col in puff_specs:
        v, f = _lp_ellipsoid(cx, cy, cz, rx, ry, rz, n_lat=7, n_lon=11)
        mb_c.add_part(v, f, col, shade_ao=True)
    _write_binary_ply(os.path.join(plys_dir, "cloud_puffy.ply"), *mb_c.build())

    wool = [248, 246, 240, 255]
    wool_shade = [224, 220, 212, 255]
    face_col = [62, 56, 52, 255]
    horn_col = [118, 92, 66, 255]
    hoof_col = [36, 34, 34, 255]
    nose_col = [225, 150, 155, 255]

    mb_b = _MeshBuilder()
    v, f = _lp_ellipsoid(0.0, 0.0, 0.0, 9.5, 14.5, 8.5, n_lat=8, n_lon=12)
    mb_b.add_part(v, f, wool, shade_ao=True)
    for ty, tz, tr in [(-7.0, 7.2, 4.5), (0.0, 8.0, 5.0), (6.5, 7.0, 4.2)]:
        vt, ft = _lp_ellipsoid(0.0, ty, tz, 6.2, tr, 3.4, n_lat=5, n_lon=8)
        mb_b.add_part(vt, ft, wool_shade, shade_ao=True)
    vt_tail, ft_tail = _lp_ellipsoid(0.0, -15.2, 3.2, 2.2, 3.2, 2.2, n_lat=5, n_lon=7)
    mb_b.add_part(vt_tail, ft_tail, wool, shade_ao=False)
    _write_binary_ply(os.path.join(plys_dir, "goat_body.ply"), *mb_b.build())

    mb_h = _MeshBuilder()
    vh, fh = _lp_ellipsoid(0.0, 5.5, 3.5, 5.2, 7.2, 5.0, n_lat=7, n_lon=10)
    mb_h.add_part(vh, fh, wool, shade_ao=True)
    vm, fm = _lp_ellipsoid(0.0, 10.5, 2.2, 3.6, 4.2, 3.2, n_lat=6, n_lon=8)
    mb_h.add_part(vm, fm, face_col, shade_ao=True)
    vn, fn = _lp_ellipsoid(0.0, 14.4, 2.0, 1.5, 1.0, 1.1, n_lat=5, n_lon=7)
    mb_h.add_part(vn, fn, nose_col, shade_ao=False)
    for sx in (-1.0, 1.0):
        ve, fe = _lp_ellipsoid(sx * 5.8, 4.8, 2.2, 3.4, 1.4, 1.8, n_lat=5, n_lon=7)
        mb_h.add_part(ve, fe, face_col, shade_ao=False)
        vhorn, fhorn = _make_lathe_profile(sx * 2.8, 3.5, [(1.4, 7.2), (1.1, 10.2), (0.5, 12.6)], n_seg=8)
        mb_h.add_part(vhorn, fhorn, horn_col, shade_ao=True)
    _write_binary_ply(os.path.join(plys_dir, "goat_head.ply"), *mb_h.build())

    mb_l = _MeshBuilder()
    vl, fl = _make_lathe_profile(0.0, 0.0, [(2.3, -10.2), (2.7, -5.0), (3.0, 0.0)], n_seg=9)
    mb_l.add_part(vl, fl, face_col, shade_ao=True)
    vhf, fhf = _lp_ellipsoid(0.0, 0.4, -11.4, 2.5, 3.1, 1.6, n_lat=5, n_lon=8)
    mb_l.add_part(vhf, fhf, hoof_col, shade_ao=False)
    _write_binary_ply(os.path.join(plys_dir, "goat_leg.ply"), *mb_l.build())

    with open(os.path.join(plys_dir, ".scenery_spec_version"), "w", encoding="utf-8") as fp:
        fp.write(SCENERY_SPEC_VERSION)


def build_papa64_plys(base_dir: str):
    os.makedirs(base_dir, exist_ok=True)
    SKIN, SKIN_D = [242, 184, 145, 255], [218, 152, 112, 255]
    POLO, COLLAR = [54, 58, 68, 255], [38, 42, 50, 255]
    HAIR, VISOR, VBAND = [78, 44, 28, 255], [32, 36, 44, 255], [58, 130, 110, 255]
    WHITE, LENS, RED = [244, 246, 250, 255], [178, 205, 58, 255], [225, 48, 42, 255]
    SHAFT, GOLD = [215, 222, 230, 255], [238, 190, 65, 255]

    mb = _MeshBuilder()
    mb.add_part(*_lp_ellipsoid(0, 0, 0.6, 6.6, 5.8, 4.6, 6, 10), SKIN)
    mb.add_part(*_make_lathe_profile(0, 0, [(7.2, 1.2), (7.4, 3.8), (7.0, 8.2), (6.2, 12.2), (3.5, 14.2)], 12, 0.86), POLO)
    vcl, fcl = _make_sharp_box(-2.2, 3.2, 13.8, 3.2, 2.4, 1.5)
    mb.add_part(_xf(vcl, (12, -18, -15)), fcl, COLLAR, shade_ao=False)
    vcr, fcr = _make_sharp_box(2.2, 3.2, 13.8, 3.2, 2.4, 1.5)
    mb.add_part(_xf(vcr, (12, 18, 15)), fcr, COLLAR, shade_ao=False)
    mb.add_part(*_make_sharp_box(0.0, 5.7, 10.6, 1.6, 0.8, 5.0), COLLAR, shade_ao=False)
    mb.add_part(*_make_lathe_profile(0, 0, [(2.8, 13.5), (2.7, 15.6)], 8), SKIN)
    _write_binary_ply(os.path.join(base_dir, "papa64_torso.ply"), *mb.build())

    mb = _MeshBuilder()
    hz = 8.2
    mb.add_part(*_lp_ellipsoid(0, 0, hz, 8.6, 8.2, 8.4, 8, 12), SKIN)
    for sx in (-8.4, 8.4):
        mb.add_part(*_lp_ellipsoid(sx, -0.4, hz - 0.5, 1.8, 2.2, 2.6, 5, 7), SKIN_D)
    mb.add_part(*_lp_ellipsoid(0, 8.3, hz - 1.2, 1.7, 1.9, 1.5, 5, 7), SKIN_D)
    mb.add_part(*_lp_ellipsoid(0, -0.8, hz + 1.8, 8.9, 8.4, 7.6, 7, 12), HAIR)
    spikes = [
        ((0.0, 2.5, hz + 6.5), (0.0, 5.2, hz + 13.0), 3.4),
        ((-3.2, 2.0, hz + 6.2), (-5.2, 4.2, hz + 12.2), 3.2),
        ((3.2, 2.0, hz + 6.2), (5.2, 4.2, hz + 12.2), 3.2),
        ((0.0, -1.0, hz + 7.2), (0.5, -1.5, hz + 13.8), 3.8),
        ((-4.5, -0.8, hz + 6.0), (-7.2, -1.2, hz + 11.4), 3.3),
        ((4.5, -0.8, hz + 6.0), (7.2, -1.2, hz + 11.4), 3.3),
        ((-2.5, -4.2, hz + 5.5), (-3.8, -6.8, hz + 10.6), 3.4),
        ((2.5, -4.2, hz + 5.5), (3.8, -6.8, hz + 10.6), 3.4),
        ((0.0, 4.2, hz + 5.6), (-1.2, 7.6, hz + 11.2), 2.8),
    ]
    for b_pt, t_pt, rad in spikes:
        mb.add_part(*_lp_spike(b_pt, t_pt, rad, 5), HAIR)
    mb.add_part(*_make_lathe_profile(0, 0, [(9.15, hz + 1.6), (9.25, hz + 3.4), (8.95, hz + 5.0)], 14, 0.97), VISOR, shade_ao=False)
    mb.add_part(*_make_sharp_box(0.0, 8.9, hz + 3.5, 6.8, 1.0, 1.8), VBAND, shade_ao=False)
    vb, fb = _lp_ellipsoid(0.0, 8.8, hz + 1.8, 7.8, 5.6, 0.95, 4, 12)
    mb.add_part(_xf(vb, (-14, 0, 0)), fb, VISOR, shade_ao=False)
    sg_z = hz - 0.1
    mb.add_part(*_make_sharp_box(0.0, 8.2, sg_z + 1.2, 12.6, 1.6, 0.9), WHITE, shade_ao=False)
    for sx in (-1, 1):
        vl, fl = _make_sharp_box(sx * 3.3, 8.35, sg_z, 5.2, 1.3, 2.7)
        mb.add_part(_xf(vl, (0, sx * 6, -sx * 8)), fl, LENS, shade_ao=False)
        mb.add_part(*_make_sharp_box(sx * 7.8, 3.8, sg_z + 0.6, 1.1, 8.8, 1.0), WHITE, shade_ao=False)
    _write_binary_ply(os.path.join(base_dir, "papa64_head.ply"), *mb.build())

    for p_name, is_r in (("papa64_arm_l.ply", False), ("papa64_arm_r.ply", True)):
        mb = _MeshBuilder()
        sx = 1.0 if is_r else -1.0
        mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(2.6, -4.2), (2.8, -1.5), (2.5, 1.2)], 9), POLO)
        mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(1.95, -9.2), (2.25, -6.2), (2.2, -3.8)], 9), SKIN)
        if is_r:
            mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(2.18, -9.6), (2.22, -8.1)], 10), RED, shade_ao=False)
        mb.add_part(*_lp_ellipsoid(sx * 0.6, 0.4, -10.8, 2.4, 2.5, 2.3, 5, 8), SKIN)
        if is_r:
            grip_origin = (0.2, 1.2, -10.6)
            shaft_rot = (26.0, 0.0, 0.0)
            vsh, fsh = _make_lathe_profile(0.0, 0.0, [(0.55, -21.5), (0.55, -1.0), (0.88, 3.2)], 8)
            mb.add_part(_xf(vsh, shaft_rot, grip_origin), fsh, SHAFT, shade_ao=False)
            tip = _xf(np.array([[0.0, 0.0, -21.5]], dtype=np.float32), shaft_rot, grip_origin)[0]
            vmh, fmh = _make_lathe_profile(0.0, 0.0, [(2.3, -5.2), (2.3, 5.2)], 12)
            mb.add_part(_xf(vmh, (0.0, 90.0, 0.0), tip), fmh, VISOR)
            for fx in (-5.4, 5.4):
                vc, fc = _make_lathe_profile(0.0, 0.0, [(2.38, -0.45), (2.38, 0.45)], 12)
                mb.add_part(_xf(vc, (0.0, 90.0, 0.0), tip + np.array([fx, 0.0, 0.0], dtype=np.float32)), fc, GOLD, shade_ao=False)
        _write_binary_ply(os.path.join(base_dir, p_name), *mb.build())

    for p_name in ("papa64_leg_l.ply", "papa64_leg_r.ply"):
        mb = _MeshBuilder()
        mb.add_part(*_make_lathe_profile(0.0, 0.0, [(2.2, -8.2), (2.6, -4.5), (2.8, 0.5)], 9), SKIN)
        mb.add_part(*_lp_ellipsoid(0.0, 1.3, -9.4, 2.9, 4.1, 2.0, 5, 9), WHITE)
        mb.add_part(*_lp_ellipsoid(0.0, 1.3, -10.5, 3.0, 4.2, 0.7, 4, 9), COLLAR, shade_ao=False)
        _write_binary_ply(os.path.join(base_dir, p_name), *mb.build())

    with open(os.path.join(base_dir, ".papa64_version"), "w", encoding="utf-8") as fp:
        fp.write(PAPA64_RIG_VERSION)


def _smooth_ellipsoid(cx, cy, cz, rx, ry, rz, n_lat=18, n_lon=26):
    verts = [[cx, cy, cz - rz]]
    for i in range(1, n_lat):
        phi = -np.pi / 2.0 + np.pi * i / n_lat
        cp, sp = np.cos(phi), np.sin(phi)
        for j in range(n_lon):
            th = 2.0 * np.pi * j / n_lon
            verts.append([cx + rx * cp * np.cos(th), cy + ry * cp * np.sin(th), cz + rz * sp])
    verts.append([cx, cy, cz + rz])
    verts = np.array(verts, dtype=np.float32)
    faces = [[0, 1 + (j + 1) % n_lon, 1 + j] for j in range(n_lon)]
    for i in range(n_lat - 2):
        r0, r1 = 1 + i * n_lon, 1 + (i + 1) * n_lon
        for j in range(n_lon):
            jn = (j + 1) % n_lon
            faces.extend([[r0 + j, r0 + jn, r1 + jn], [r0 + j, r1 + jn, r1 + j]])
    top_i, r_last = len(verts) - 1, 1 + (n_lat - 2) * n_lon
    for j in range(n_lon):
        faces.append([top_i, r_last + j, r_last + (j + 1) % n_lon])
    return verts, np.array(faces, dtype=np.int32)


def _catmull_rom_chain(ctrl_pts, n_samples=22):
    P = np.asarray(ctrl_pts, dtype=np.float32)
    P_ext = np.vstack([2.0 * P[0] - P[1], P, 2.0 * P[-1] - P[-2]])
    n_seg = len(P) - 1
    out = []
    for i in range(n_seg):
        p0, p1, p2, p3 = P_ext[i], P_ext[i + 1], P_ext[i + 2], P_ext[i + 3]
        t_vals = np.linspace(0.0, 1.0, max(3, n_samples // n_seg), endpoint=(i == n_seg - 1))
        for t in t_vals:
            t2, t3 = t * t, t * t * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(pt)
    return np.array(out, dtype=np.float32)


def _smooth_capsule_curve(pts_3d, radii, n_seg=12, scale_b=1.0, closed=False):
    pts = np.asarray(pts_3d, dtype=np.float32)
    r_arr = np.full(len(pts), float(radii), dtype=np.float32) if np.isscalar(radii) else np.asarray(radii, dtype=np.float32)
    n_p = len(pts)
    tangents = np.zeros_like(pts)
    if closed:
        tangents = np.roll(pts, -1, axis=0) - np.roll(pts, 1, axis=0)
    else:
        tangents[0] = pts[1] - pts[0]
        tangents[-1] = pts[-1] - pts[-2]
        if n_p > 2:
            tangents[1:-1] = pts[2:] - pts[:-2]
    tangents /= np.maximum(np.linalg.norm(tangents, axis=1, keepdims=True), 1e-6)

    t0 = tangents[0]
    ref = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    if abs(float(np.dot(t0, ref))) > 0.9:
        ref = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    nrm = np.cross(ref, t0)
    nrm /= np.linalg.norm(nrm)

    angles = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
    ca, sa = np.cos(angles), np.sin(angles)
    verts = []
    for i in range(n_p):
        ti = tangents[i]
        nrm = nrm - np.dot(nrm, ti) * ti
        n_len = float(np.linalg.norm(nrm))
        if n_len < 1e-5:
            nrm = np.cross(np.array([1.0, 0.0, 0.0], dtype=np.float32), ti)
            n_len = float(np.linalg.norm(nrm))
        nrm /= max(n_len, 1e-6)
        binrm = np.cross(ti, nrm)
        r = r_arr[i]
        verts.append(pts[i][None, :] + r * (ca[:, None] * nrm[None, :] + (sa * scale_b)[:, None] * binrm[None, :]))

    verts = np.vstack(verts).astype(np.float32)
    faces = []
    ring_pairs = n_p if closed else (n_p - 1)
    for i in range(ring_pairs):
        inext = (i + 1) % n_p
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            v0, v1 = i * n_seg + j, i * n_seg + jn
            v2, v3 = inext * n_seg + jn, inext * n_seg + j
            faces.extend([[v0, v1, v2], [v0, v2, v3]])

    if not closed:
        c_start = len(verts)
        p_start = pts[0] - tangents[0] * (r_arr[0] * 0.45)
        p_end = pts[-1] + tangents[-1] * (r_arr[-1] * 0.45)
        verts = np.vstack([verts, [p_start, p_end]]).astype(np.float32)
        c_end = c_start + 1
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            faces.append([c_start, jn, j])
            base = (n_p - 1) * n_seg
            faces.append([c_end, base + j, base + jn])

    return verts, np.array(faces, dtype=np.int32)


def _head_profile_params(s_norm: float):
    if s_norm >= 0.0:
        u = max(0.0, (s_norm - 0.38) / 0.62)
        rx = 6.42 * np.sqrt(max(0.0, 1.0 - (s_norm ** 2) * 0.18)) * np.sqrt(max(0.0, 1.0 - u ** 2.3))
        ry = 6.65 * np.sqrt(max(0.0, 1.0 - (s_norm ** 2) * 0.15)) * np.sqrt(max(0.0, 1.0 - u ** 2.2))
        sq = 0.84
    else:
        d = -s_norm
        jaw_env = np.sqrt(max(0.0, 1.0 - (d ** 2.35)))
        taper_x = 1.0 - 0.24 * (d ** 1.35) + 0.035 * np.exp(-((d - 0.58) / 0.18) ** 2)
        taper_y = 1.0 - 0.12 * (d ** 1.45)
        rx = 6.42 * taper_x * jaw_env
        ry = 6.65 * taper_y * jaw_env
        sq = 0.84 - 0.08 * np.exp(-((d - 0.55) / 0.22) ** 2)
    return rx, ry, sq


def _head_surface_y(x: float, z: float, hz: float = 9.0) -> float:
    s = float(np.clip((z - hz) / 8.8, -0.98, 0.98))
    rx, ry, sq = _head_profile_params(s)
    if rx < 1e-3:
        return 0.0
    p = 2.0 / sq
    rem = max(0.001, 1.0 - abs(x / rx) ** p)
    return float(ry * (rem ** (1.0 / p)))


def _build_chiseled_head(hz: float = 9.0):
    n_lat, n_lon = 36, 48
    verts = [[0.0, 0.15, hz - 8.8]]
    for i in range(1, n_lat):
        phi = -np.pi / 2.0 + np.pi * i / n_lat
        s = float(np.sin(phi))
        rx, ry, sq = _head_profile_params(s)
        chin_fwd = 0.35 * np.exp(-((s + 0.72) / 0.28) ** 2)
        for j in range(n_lon):
            th = 2.0 * np.pi * j / n_lon
            ct, st = np.cos(th), np.sin(th)
            front_w = 0.5 + 0.5 * max(0.0, st)
            eff_sq = sq * front_w + 0.96 * (1.0 - front_w)
            vx = rx * np.sign(ct) * (abs(ct) ** eff_sq)
            vy = ry * np.sign(st) * (abs(st) ** eff_sq) + (chin_fwd if st > 0 else 0.0)
            vz = hz + 8.8 * s
            verts.append([vx, vy, vz])
    verts.append([0.0, 0.0, hz + 8.8])
    verts = np.array(verts, dtype=np.float32)

    faces = [[0, 1 + (j + 1) % n_lon, 1 + j] for j in range(n_lon)]
    for i in range(n_lat - 2):
        r0, r1 = 1 + i * n_lon, 1 + (i + 1) * n_lon
        for j in range(n_lon):
            jn = (j + 1) % n_lon
            faces.extend([[r0 + j, r0 + jn, r1 + jn], [r0 + j, r1 + jn, r1 + j]])
    top_i, r_last = len(verts) - 1, 1 + (n_lat - 2) * n_lon
    for j in range(n_lon):
        faces.append([top_i, r_last + j, r_last + (j + 1) % n_lon])
    return verts, np.array(faces, dtype=np.int32)


def build_boss_lee_plys(base_dir: str):
    os.makedirs(base_dir, exist_ok=True)
    SKIN = [228, 174, 136, 255]
    SKIN_WARM = [208, 150, 114, 255]
    WRINKLE_COL = [145, 92, 66, 255]
    NOSE_LINE = [106, 62, 44, 255]
    BROW_DARK = [32, 33, 38, 255]
    EYE_BLK = [20, 22, 26, 255]
    EYE_WHITE = [250, 252, 255, 255]
    MOUTH_DARK = [118, 62, 52, 255]
    HAIR_UND = [26, 28, 33, 255]
    H_BLK = [34, 37, 44, 255]
    H_ASH = [58, 63, 72, 255]
    H_GRAY = [96, 102, 114, 255]
    H_SILV = [152, 159, 172, 255]
    VEST_WHITE = [245, 244, 238, 255]
    VEST_RIB = [230, 228, 220, 255]
    BOXER_BLUE = [166, 186, 208, 255]
    BOXER_BAND = [142, 162, 186, 255]
    BOXER_DARK = [125, 144, 168, 255]
    FRAME_BLK = [20, 22, 28, 255]
    SILVER_MET = [210, 216, 226, 255]

    mb = _MeshBuilder()
    n_rings, n_seg = 28, 36
    z_vals = np.linspace(-1.2, 14.3, n_rings)
    angles = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
    t_verts, t_cols = [], []
    for zv in z_vals:
        if zv < 2.6:
            rx = 6.55 + 0.25 * ((zv + 1.2) / 3.8)
            ry = 5.35 + 0.35 * ((zv + 1.2) / 3.8)
        elif zv < 11.2:
            u_mid = (zv - 2.6) / 8.6
            belly_bulge = np.sin(u_mid * np.pi)
            rx = 6.80 + 0.38 * belly_bulge
            ry = 5.70 + 0.72 * belly_bulge
        else:
            u_top = (zv - 11.2) / 3.1
            rx = 6.80 * (1.0 - 0.48 * (u_top ** 1.35))
            ry = 5.65 * (1.0 - 0.46 * (u_top ** 1.35))

        belly_fwd = 0.88 * np.exp(-((zv - 5.8) / 3.1) ** 2)
        wrinkle_r = 0.12 * np.sin(zv * 2.6) * np.exp(-((zv - 4.8) / 2.6) ** 2)
        for a in angles:
            ca, sa = np.cos(a), np.sin(a)
            t_verts.append([(rx + wrinkle_r * abs(ca)) * ca, (ry + wrinkle_r) * sa + (belly_fwd * max(0.0, sa) if zv > 1.8 else 0.0), zv])
            if zv < 1.65:
                col = BOXER_BLUE
            elif zv < 2.28:
                col = BOXER_BAND
            elif zv < 2.58:
                col = VEST_RIB
            else:
                col = VEST_WHITE
            t_cols.append(col)

    t_verts = np.array(t_verts, dtype=np.float32)
    t_cols = np.array(t_cols, dtype=np.float32)
    ao = 0.86 + 0.18 * ((t_verts[:, 2] - (-1.2)) / 15.5)
    t_cols[:, :3] = np.clip(t_cols[:, :3] * ao[:, None], 0, 255)
    t_faces = []
    for i in range(n_rings - 1):
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            v0, v1 = i * n_seg + j, i * n_seg + jn
            v2, v3 = (i + 1) * n_seg + jn, (i + 1) * n_seg + j
            t_faces.extend([[v0, v1, v2], [v0, v2, v3]])
    b_idx, t_idx = len(t_verts), len(t_verts) + 1
    t_verts = np.vstack([t_verts, [[0.0, 0.0, -1.2], [0.0, 0.0, 14.3]]]).astype(np.float32)
    t_cols = np.vstack([t_cols, [BOXER_DARK, SKIN]]).astype(np.uint8)
    for j in range(n_seg):
        jn = (j + 1) % n_seg
        t_faces.append([b_idx, jn, j])
        base = (n_rings - 1) * n_seg
        t_faces.append([t_idx, base + j, base + jn])
    mb.verts.append(t_verts)
    mb.faces.append(np.array(t_faces, dtype=np.int32) + mb._v_offset)
    mb.colors.append(t_cols)
    mb._v_offset += len(t_verts)

    vn_v = np.array([
        [0.0, 5.14, 10.35], [-2.45, 2.82, 14.22], [2.45, 2.82, 14.22],
        [0.0, 4.25, 14.25], [-1.38, 4.42, 12.25], [1.38, 4.42, 12.25], [0.0, 4.85, 12.25],
    ], dtype=np.float32)
    vn_f = np.array([[0, 6, 4], [0, 5, 6], [4, 6, 3], [4, 3, 1], [6, 5, 2], [6, 2, 3]], dtype=np.int32)
    mb.add_part(vn_v, vn_f, SKIN, shade_ao=True)
    v_rib_pts = [[-2.55, 2.72, 14.18], [-1.45, 4.42, 12.22], [0.0, 5.16, 10.32], [1.45, 4.42, 12.22], [2.55, 2.72, 14.18]]
    mb.add_part(*_smooth_capsule_curve(_catmull_rom_chain(v_rib_pts, 22), 0.24, n_seg=10), VEST_RIB, shade_ao=True)
    mb.add_part(*_smooth_capsule_curve(_catmull_rom_chain([[-3.8, 5.25, 4.2], [-1.2, 6.45, 3.6], [2.4, 6.05, 4.1]], 14), 0.18, n_seg=8), VEST_RIB, shade_ao=False)
    mb.add_part(*_smooth_capsule_curve(_catmull_rom_chain([[-4.2, 4.85, 6.4], [-1.8, 6.35, 5.8], [1.5, 6.25, 6.2]], 14), 0.16, n_seg=8), VEST_RIB, shade_ao=False)
    mb.add_part(*_smooth_capsule_curve([[0.0, 5.62, 2.15], [0.0, 5.52, 0.45], [0.25, 5.38, -0.55]], 0.14, n_seg=8), BOXER_BAND, shade_ao=False)
    mb.add_part(*_make_lathe_profile(0.0, 0.15, [(2.85, 13.4), (2.72, 16.0)], n_seg=24), SKIN)
    _write_binary_ply(os.path.join(base_dir, "lgy_torso.ply"), *mb.build())

    mb = _MeshBuilder()
    hz = 9.0
    vh, fh = _build_chiseled_head(hz=hz)
    mb.add_part(vh, fh, SKIN, shade_ao=True)
    for sx in (-1.0, 1.0):
        ve, fe = _smooth_ellipsoid(0.0, 0.0, 0.0, 0.95, 1.55, 2.25, 12, 16)
        mb.add_part(_xf(ve, (0.0, sx * 5.0, -sx * 8.0), (sx * 6.42, -0.45, hz - 0.35)), fe, SKIN_WARM, shade_ao=True)

    cap_lat, cap_lon = 28, 52
    c_verts = []
    for i in range(cap_lat):
        u = i / float(cap_lat - 1)
        for j in range(cap_lon):
            th = 2.0 * np.pi * j / cap_lon
            ct, st = np.cos(th), np.sin(th)
            forehead_win = np.clip((st - 0.42) / 0.58, 0.0, 1.0) ** 0.78
            phi_min = -0.40 * np.clip(-st, 0.0, 1.0) + 0.52 * forehead_win - 0.02 * np.exp(-((st - 0.10) / 0.28) ** 2)
            phi = phi_min + u * (np.pi / 2.0 - phi_min)
            s = float(np.sin(phi))
            rx, ry, sq = _head_profile_params(min(s, 0.98))
            front_w = 0.5 + 0.5 * max(0.0, st)
            eff_sq = sq * front_w + 0.96 * (1.0 - front_w)
            cp = np.cos(phi)
            pomp_bed = 0.78 * np.sin(u * np.pi * 0.85) * (1.0 / (1.0 + np.exp(-(ct + 0.35) * 6.0)))
            pad_r = 0.58 + 0.35 * np.sin(u * np.pi)
            c_verts.append([
                (rx + pad_r) * cp * np.sign(ct) * (abs(ct) ** eff_sq),
                (ry + pad_r + 0.22 * pomp_bed) * cp * np.sign(st) * (abs(st) ** eff_sq) - 0.02,
                hz + 9.15 * s + 0.52 + pomp_bed,
            ])
    c_verts.append([-0.4, -0.3, hz + 9.90])
    c_verts = np.array(c_verts, dtype=np.float32)
    c_faces = []
    for i in range(cap_lat - 1):
        r0, r1 = i * cap_lon, (i + 1) * cap_lon
        for j in range(cap_lon):
            jn = (j + 1) % cap_lon
            c_faces.extend([[r0 + j, r0 + jn, r1 + jn], [r0 + j, r1 + jn, r1 + j]])
    top_c, rl = len(c_verts) - 1, (cap_lat - 1) * cap_lon
    for j in range(cap_lon):
        c_faces.append([top_c, rl + j, rl + (j + 1) % cap_lon])
    mb.add_part(c_verts, np.array(c_faces, dtype=np.int32), HAIR_UND, shade_ao=True)

    n_main = 28
    main_cols = [H_GRAY, H_BLK, H_ASH, H_SILV, H_BLK, H_ASH, H_GRAY, H_BLK, H_ASH, H_SILV, H_BLK, H_GRAY, H_ASH, H_BLK, H_GRAY, H_ASH, H_BLK, H_SILV, H_ASH, H_BLK, H_GRAY, H_ASH, H_BLK, H_SILV, H_ASH, H_BLK, H_GRAY, H_ASH]
    for idx, x0 in enumerate(np.linspace(5.55, -2.55, n_main)):
        tp = idx / float(n_main - 1)
        z0 = hz + 4.78 + 0.50 * np.sin(tp * np.pi * 0.92) - 0.48 * ((1.0 - tp) ** 3.2)
        y0 = _head_surface_y(min(abs(x0), 6.05), z0, hz) - 0.10
        diag_shift = 0.12 + 0.88 * np.sin(tp * np.pi * 0.78)
        arch = np.sin(tp * np.pi * 0.86 + 0.14)
        rough_h = 0.22 * ((idx % 3) - 1)
        curve = _catmull_rom_chain([
            [x0, y0, z0],
            [x0 - 0.58 * diag_shift, y0 + 0.45 * arch + 0.10 * (idx % 2), z0 + 1.82 + 1.25 * arch + rough_h],
            [x0 * (0.93 - 0.15 * diag_shift) - 0.70 * diag_shift, 0.15 - 0.35 * tp, hz + 8.68 + 1.25 * arch + rough_h * 0.7],
            [x0 * 0.76 - 0.40 * diag_shift, -5.55 - 0.35 * arch, hz + 6.45 + 0.55 * arch],
            [x0 * 0.56 - 0.18 * diag_shift, -6.78, hz + 2.1],
        ], n_samples=24)
        u_c = np.linspace(0.0, 1.0, len(curve))
        mb.add_part(*_smooth_capsule_curve(curve, 0.46 + 0.58 * np.sin(np.clip(u_c * 1.12, 0.0, 1.0) * np.pi), n_seg=10, scale_b=0.62), main_cols[idx % len(main_cols)], shade_ao=True)

    rt_cols = [H_ASH, H_BLK, H_GRAY, H_ASH, H_GRAY, H_SILV, H_GRAY, H_SILV, H_SILV, H_GRAY, H_SILV, H_SILV]
    for idx, z_start in enumerate(np.linspace(hz + 4.45, hz + 0.35, 12)):
        ts = idx / 11.0
        rx_wall, _, _ = _head_profile_params(float(np.clip((z_start + 0.6 - hz) / 8.8, -0.9, 0.9)))
        x0 = min(rx_wall - 0.15, 5.55 + 0.65 * (ts ** 0.65))
        y0 = _head_surface_y(min(x0, rx_wall - 0.15), z_start, hz) - 0.12
        curve = _catmull_rom_chain([[x0, y0, z_start], [rx_wall + 0.22, y0 - 1.75, z_start + 0.95 * (1.0 - 0.4 * ts)], [rx_wall + 0.12, -2.85, z_start + 1.15 * (1.0 - 0.45 * ts)], [4.85, -6.15, max(hz - 0.8, z_start + 0.2)]], n_samples=16)
        u_c = np.linspace(0.0, 1.0, len(curve))
        mb.add_part(*_smooth_capsule_curve(curve, 0.36 + 0.38 * np.sin(u_c * np.pi), n_seg=10, scale_b=0.55), rt_cols[idx], shade_ao=True)

    lt_cols = [H_BLK, H_SILV, H_GRAY, H_ASH, H_BLK, H_SILV, H_ASH, H_GRAY, H_BLK, H_SILV, H_GRAY, H_ASH, H_SILV, H_GRAY, H_SILV, H_GRAY, H_SILV, H_SILV]
    for idx in range(18):
        ts = idx / 17.0
        if ts < 0.55:
            u_top = ts / 0.55
            x0, z0 = -2.62 - 3.25 * (u_top ** 0.92), hz + 5.12 - 1.32 * (u_top ** 1.3)
        else:
            u_sb = (ts - 0.55) / 0.45
            x0, z0 = -5.87 - 0.38 * (u_sb ** 0.7), hz + 3.80 - 3.45 * u_sb
        rx_wall, _, _ = _head_profile_params(float(np.clip((z0 + 0.6 - hz) / 8.8, -0.9, 0.9)))
        x0 = max(-(rx_wall - 0.12), x0)
        y0 = _head_surface_y(min(abs(x0), rx_wall - 0.15), z0, hz) - 0.12
        lift = 1.48 * (1.0 - 0.58 * ts) + 0.12 * (idx % 2)
        curve = _catmull_rom_chain([[x0, y0, z0], [max(-(rx_wall + 0.22), x0 - 0.85), y0 - 1.55, z0 + lift], [-(rx_wall + 0.14), -2.65 - 0.6 * ts, z0 + lift * 0.92], [-4.80, -6.15, max(hz - 0.8, z0 + 0.1)]], n_samples=16)
        u_c = np.linspace(0.0, 1.0, len(curve))
        mb.add_part(*_smooth_capsule_curve(curve, 0.40 + 0.44 * np.sin(u_c * np.pi), n_seg=10, scale_b=0.56), lt_cols[idx], shade_ao=True)

    ny_n = _head_surface_y(0.0, hz - 1.98, hz)
    mb.add_part(*_smooth_capsule_curve([[0.0, _head_surface_y(0.0, hz + 0.85, hz) + 0.10, hz + 0.85], [0.0, _head_surface_y(0.0, hz - 0.55, hz) + 0.62, hz - 0.55], [0.0, _head_surface_y(0.0, hz - 1.80, hz) + 0.98, hz - 1.80]], [0.42, 0.56, 0.72], n_seg=14, scale_b=0.88), SKIN, shade_ao=True)
    mb.add_part(*_smooth_ellipsoid(0.0, ny_n + 0.85, hz - 1.98, 0.96, 0.84, 0.70, 12, 16), SKIN, shade_ao=True)
    for sx in (-1.0, 1.0):
        mb.add_part(*_smooth_ellipsoid(sx * 0.78, ny_n + 0.50, hz - 2.10, 0.58, 0.55, 0.50, 10, 14), SKIN_WARM, shade_ao=True)
    n_outline = [[-0.56, _head_surface_y(-0.56, hz + 0.15, hz) + 0.22, hz + 0.15], [-0.68, ny_n + 0.48, hz - 1.45], [-1.18, ny_n + 0.36, hz - 2.08], [-0.78, ny_n + 0.46, hz - 2.52], [0.0, ny_n + 0.60, hz - 2.44], [0.78, ny_n + 0.46, hz - 2.52], [1.18, ny_n + 0.36, hz - 2.08], [0.68, ny_n + 0.48, hz - 1.45], [0.56, _head_surface_y(0.56, hz + 0.15, hz) + 0.22, hz + 0.15]]
    mb.add_part(*_smooth_capsule_curve(_catmull_rom_chain(n_outline, 26), 0.095, n_seg=8), NOSE_LINE, shade_ao=False)

    for sx in (-1.0, 1.0):
        ex_c, ez_c = sx * 2.55, hz + 0.45
        ey_c = _head_surface_y(ex_c, ez_c, hz)
        vew, few = _smooth_ellipsoid(0.0, 0.0, 0.0, 1.36, 0.30, 0.42, 10, 16)
        mb.add_part(_xf(vew, (0.0, sx * 4.0, -sx * 16.0), (ex_c, ey_c - 0.04, ez_c - 0.06)), few, EYE_WHITE, shade_ao=False)
        vip, fip = _smooth_ellipsoid(0.0, 0.0, 0.0, 0.56, 0.22, 0.42, 10, 14)
        mb.add_part(_xf(vip, (0.0, 0.0, -sx * 14.0), (sx * 2.45, _head_surface_y(sx * 2.45, ez_c - 0.04, hz) + 0.18, ez_c - 0.04)), fip, EYE_BLK, shade_ao=False)
        mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.22, z] for x, z in zip([sx * 1.22, sx * 2.12, sx * 3.12, sx * 3.95], [ez_c + 0.10, ez_c + 0.22, ez_c + 0.16, ez_c - 0.14])], [0.13, 0.20, 0.20, 0.12], n_seg=10), EYE_BLK, shade_ao=False)
        mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.09, z] for x, z in zip([sx * 1.85, sx * 2.55, sx * 3.22], [ez_c - 0.58, ez_c - 0.66, ez_c - 0.56])], [0.06, 0.09, 0.06], n_seg=8), WRINKLE_COL, shade_ao=False)
        mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.24, z] for x, z in zip([sx * 1.02, sx * 2.22, sx * 3.52, sx * 4.42], [hz + 1.48, hz + 1.78, hz + 2.02, hz + 1.62])], [0.34, 0.44, 0.46, 0.22], n_seg=12, scale_b=0.52), BROW_DARK, shade_ao=False)
        mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.10, z] for x, z in [(sx * 1.38, hz - 1.98), (sx * 2.02, hz - 3.00), (sx * 2.42, hz - 4.10), (sx * 2.48, hz - 4.88)]], [0.07, 0.13, 0.12, 0.06], n_seg=8, scale_b=0.45), WRINKLE_COL, shade_ao=False)
        mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.07, z] for x, z in [(sx * 4.45, hz - 2.2), (sx * 4.05, hz - 3.6), (sx * 3.65, hz - 4.8)]], [0.06, 0.10, 0.06], n_seg=8, scale_b=0.4), SKIN_WARM, shade_ao=False)

    for sx in (-0.42, 0.42):
        mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.10, z] for x, z in zip([sx * 1.12, sx * 0.90, sx * 0.85], [hz + 2.55, hz + 1.92, hz + 1.35])], [0.07, 0.12, 0.07], n_seg=8, scale_b=0.45), WRINKLE_COL, shade_ao=False)
    mb.add_part(*_smooth_capsule_curve([[x, _head_surface_y(x, z, hz) + 0.15, z] for x, z in zip([-1.98, -1.00, 0.0, 1.00, 1.92], [hz - 4.12, hz - 4.44, hz - 4.48, hz - 4.48, hz - 4.44])], [0.10, 0.17, 0.19, 0.17, 0.11], n_seg=10, scale_b=0.55), MOUTH_DARK, shade_ao=False)
    mb.add_part(*_smooth_capsule_curve([[-0.90, _head_surface_y(-0.90, hz - 5.02, hz) + 0.10, hz - 5.02], [0.0, _head_surface_y(0.0, hz - 5.08, hz) + 0.12, hz - 5.08], [0.90, _head_surface_y(0.90, hz - 5.02, hz) + 0.10, hz - 5.02]], [0.07, 0.11, 0.07], n_seg=8), WRINKLE_COL, shade_ao=False)
    _write_binary_ply(os.path.join(base_dir, "lgy_head.ply"), *mb.build())

    mb = _MeshBuilder()
    gz = hz + 0.35
    gy_f = _head_surface_y(0.0, gz, hz) + 0.36
    mb.add_part(*_smooth_capsule_curve([[-0.88, gy_f + 0.05, gz + 0.42], [0.0, gy_f + 0.18, gz + 0.50], [0.88, gy_f + 0.05, gz + 0.42]], 0.24, n_seg=10), FRAME_BLK, shade_ao=False)
    for sx in (-1.0, 1.0):
        cx = sx * 2.65
        rim_pts = []
        for th in np.linspace(0.0, 2.0 * np.pi, 40, endpoint=False):
            ct, st = np.cos(th), np.sin(th)
            px = cx + np.sign(ct) * (abs(ct) ** 0.55) * 1.80 * (1.0 + 0.09 * st)
            pz = gz + np.sign(st) * (abs(st) ** 0.58) * 1.16 - 0.05 * ((px - cx) * sx)
            rim_pts.append([px, gy_f + 0.14 - 0.052 * (px ** 2), pz])
        mb.add_part(*_smooth_capsule_curve(rim_pts, 0.24, n_seg=12, scale_b=0.75, closed=True), FRAME_BLK, shade_ao=False)
        hx, hy = sx * 4.58, gy_f + 0.14 - 0.052 * ((sx * 4.58) ** 2)
        mb.add_part(*_smooth_ellipsoid(hx, hy, gz + 0.62, 0.22, 0.28, 0.18, 8, 10), SILVER_MET, shade_ao=False)
        mb.add_part(*_smooth_capsule_curve([[hx, hy, gz + 0.62], [sx * 5.82, hy - 2.1, gz + 0.65], [sx * 6.50, -0.2, gz + 0.52], [sx * 6.48, -1.8, gz - 0.25]], [0.23, 0.21, 0.19, 0.16], n_seg=10), FRAME_BLK, shade_ao=False)
    _write_binary_ply(os.path.join(base_dir, "lgy_glasses.ply"), *mb.build())

    mb = _MeshBuilder()
    mb.add_part(*_make_lathe_profile(-0.5, 0.0, [(2.52, -2.5), (2.68, -0.8), (2.75, 1.2)], 22), VEST_WHITE)
    mb.add_part(*_make_lathe_profile(-0.5, 0.0, [(2.55, -2.75), (2.54, -2.45)], 22), VEST_RIB, shade_ao=False)
    mb.add_part(*_make_lathe_profile(-0.5, 0.0, [(1.85, -9.6), (2.18, -5.8), (2.35, -2.4)], 20), SKIN)
    mb.add_part(*_smooth_ellipsoid(-0.5, 0.35, -10.7, 2.05, 2.25, 2.05, 14, 18), SKIN)
    _write_binary_ply(os.path.join(base_dir, "lgy_arm_l.ply"), *mb.build())

    mb = _MeshBuilder()
    mb.add_part(*_make_lathe_profile(0.5, 0.0, [(2.62, -2.2), (2.78, -0.6), (2.85, 1.2)], 22), VEST_WHITE)
    mb.add_part(*_make_lathe_profile(0.5, 0.0, [(2.65, -2.45), (2.64, -2.15)], 22), VEST_RIB, shade_ao=False)
    mb.add_part(*_make_lathe_profile(0.5, 0.0, [(2.28, -5.8), (2.42, -3.8), (2.48, -2.1)], 20), SKIN)
    hand_parts = _MeshBuilder()
    hand_parts.add_part(*_smooth_ellipsoid(0.0, 0.0, -5.6, 2.35, 6.2, 5.4, 20, 28), SKIN, shade_ao=True)
    hand_parts.add_part(*_smooth_ellipsoid(-0.85, 2.8, -4.2, 1.85, 3.2, 3.6, 16, 22), SKIN_WARM, shade_ao=True)
    hand_parts.add_part(*_smooth_ellipsoid(-0.65, -3.2, -5.2, 1.55, 2.4, 3.8, 14, 20), SKIN_WARM, shade_ao=True)
    hand_parts.add_part(*_smooth_capsule_curve([[-2.28, 3.8, -4.2], [-2.38, 0.6, -5.4], [-2.18, -2.8, -6.8]], 0.16, n_seg=10), WRINKLE_COL, shade_ao=False)
    hand_parts.add_part(*_smooth_capsule_curve([[-2.22, 3.2, -6.5], [-2.32, -0.5, -7.2], [-2.05, -3.8, -7.8]], 0.15, n_seg=10), WRINKLE_COL, shade_ao=False)
    for y0, y1, z0, z1, rads in [
        (4.1, 5.2, -9.2, -16.8, [1.42, 1.30, 1.15]),
        (1.35, 1.65, -9.8, -18.2, [1.50, 1.38, 1.20]),
        (-1.45, -1.95, -9.6, -17.1, [1.42, 1.30, 1.14]),
        (-4.05, -5.15, -8.8, -14.8, [1.26, 1.14, 0.98]),
    ]:
        vf, ff = _smooth_capsule_curve([[0.0, y0, z0], [-0.28, (y0 + y1) * 0.5, (z0 + z1) * 0.5], [-0.45, y1, z1]], rads, n_seg=16)
        hand_parts.add_part(vf, ff, SKIN, shade_ao=True)
        hand_parts.add_part(*_smooth_ellipsoid(-0.45, y1, z1 - rads[-1] * 0.25, rads[-1] * 0.96, rads[-1] * 0.98, rads[-1] * 1.05, 12, 16), SKIN, shade_ao=True)
    vt_h, ft_h = _smooth_capsule_curve([[-0.4, 4.4, -3.6], [-0.85, 7.2, -5.8], [-1.15, 9.2, -8.4]], [1.75, 1.52, 1.28], n_seg=16)
    hand_parts.add_part(vt_h, ft_h, SKIN, shade_ao=True)
    hand_parts.add_part(*_smooth_ellipsoid(-1.15, 9.35, -8.55, 1.24, 1.28, 1.24, 12, 16), SKIN, shade_ao=True)
    Vh, Fh, _, Ch = hand_parts.build()
    Vh_xf = _xf(Vh * np.array([1.05, 1.02, 0.86], dtype=np.float32), rot_xyz=(18.0, 0.0, -26.0), trans=(0.6, 2.2, -5.4))
    mb.verts.append(Vh_xf)
    mb.faces.append(Fh + mb._v_offset)
    mb.colors.append(Ch)
    mb._v_offset += len(Vh_xf)
    _write_binary_ply(os.path.join(base_dir, "lgy_arm_r_palm.ply"), *mb.build())

    for side_sx, p_name in ((-1.0, "lgy_leg_l.ply"), (1.0, "lgy_leg_r.ply")):
        mb = _MeshBuilder()
        mb.add_part(*_make_lathe_profile(0.0, 0.0, [(3.28, -3.7), (3.35, -1.5), (3.25, 1.0)], 22, scale_y=1.04), BOXER_BLUE)
        hem_pts = []
        for th in np.linspace(0.0, 2.0 * np.pi, 28, endpoint=False):
            ct, st = np.cos(th), np.sin(th)
            slit_up = 0.55 * np.exp(-(((th if side_sx > 0 else abs(th - np.pi)) - (0.0 if side_sx > 0 else 0.0)) ** 2) / 0.18)
            hem_pts.append([3.30 * ct, 3.42 * st, -3.72 + slit_up])
        mb.add_part(*_smooth_capsule_curve(hem_pts, 0.18, n_seg=8, closed=True), BOXER_BAND, shade_ao=False)
        mb.add_part(*_make_lathe_profile(0.0, 0.0, [(1.78, -9.4), (2.15, -6.5), (2.05, -5.0), (2.42, -3.3)], 20), SKIN)
        mb.add_part(*_smooth_ellipsoid(0.0, 1.45, -9.85, 2.25, 3.85, 1.35, 12, 18), SKIN)
        mb.add_part(*_smooth_ellipsoid(0.0, -0.75, -9.85, 1.95, 1.85, 1.35, 10, 14), SKIN_WARM)
        for ti, tx in enumerate(np.linspace(-1.45, 1.45, 5)):
            tr = 0.52 if (ti == 0 and side_sx > 0) or (ti == 4 and side_sx < 0) else 0.40
            mb.add_part(*_smooth_ellipsoid(tx, 4.95 - 0.22 * abs(ti - 2), -10.25, tr, tr * 1.35, tr * 0.85, 8, 10), SKIN_WARM)
        _write_binary_ply(os.path.join(base_dir, p_name), *mb.build())

    with open(os.path.join(base_dir, ".boss_lee_version"), "w", encoding="utf-8") as fp:
        fp.write(BOSS_RIG_VERSION)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    ply_dir = os.path.join(os.path.dirname(here) if os.path.basename(here) == "pys" else here, "plys")
    build_court_plys(ply_dir)
    build_scenery_plys(ply_dir)
    build_papa64_plys(ply_dir)
    build_boss_lee_plys(ply_dir)
    print("모든 PLY 에셋 생성 완료:", ply_dir)