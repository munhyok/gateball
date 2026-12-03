#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3D 기물(게이트 1·2·3, 중앙 노란 막대, 골프공) 절차적 메쉬(.ply) 생성 모듈"""

import os
import numpy as np

ASSET_SPEC_VERSION = "v4_turn_golf_ball_stripe"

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

def _build_white_golf_ball_ply(out_path: str, radius: float = 4.0):
    """공이 데구르르 굴러가는 회전감이 눈으로 잘 보이도록 딤플과 은은한 적도 라인을 넣은 흰색 공"""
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
    rgb = np.clip(np.array([250.0, 252.0, 255.0]) * (1.0 - 0.18 * prof)[:, None], 185, 255)
    # 굴러가는 회전이 확실히 보이도록 게이트볼 공인구 느낌의 빨간 투톤 라인 마킹 추가
    stripe = np.abs(verts[:, 0]) < 0.11
    rgb[stripe] = [225, 55, 50]
    C[:, :3] = rgb.astype(np.uint8)
    _write_binary_ply(out_path, V, faces, N, C)

def ensure_latest_3d_assets(base_dir: str):
    stamp_path = os.path.join(base_dir, ".asset_spec_version")
    required = ["gate_1.ply", "gate_2.ply", "gate_3.ply", "goal_pole.ply", "ball_white.ply"]
    if os.path.exists(stamp_path) and all(os.path.exists(os.path.join(base_dir, f)) for f in required):
        try:
            with open(stamp_path, "r", encoding="utf-8") as fp:
                if fp.read().strip() == ASSET_SPEC_VERSION:
                    return
        except Exception:
            pass

    _build_gate_42mm_ply(1, [214, 40, 40, 255], [238, 194, 78, 255], os.path.join(base_dir, "gate_1.ply"))
    _build_gate_42mm_ply(2, [255, 109, 0, 255], [230, 234, 240, 255], os.path.join(base_dir, "gate_2.ply"))
    _build_gate_42mm_ply(3, [29, 78, 216, 255], [238, 194, 78, 255], os.path.join(base_dir, "gate_3.ply"))
    _build_yellow_goal_pole_ply(os.path.join(base_dir, "goal_pole.ply"))
    _build_white_golf_ball_ply(os.path.join(base_dir, "ball_white.ply"), radius=4.0)
    try:
        with open(stamp_path, "w", encoding="utf-8") as fp:
            fp.write(ASSET_SPEC_VERSION)
    except Exception:
        pass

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


def ensure_scenery_ply_assets(plys_dir: str):
    """구름 및 다관절 염소(.ply) 파츠 생성"""
    os.makedirs(plys_dir, exist_ok=True)
    cloud_path = os.path.join(plys_dir, "cloud_puffy.ply")
    body_path = os.path.join(plys_dir, "goat_body.ply")
    head_path = os.path.join(plys_dir, "goat_head.ply")
    leg_path = os.path.join(plys_dir, "goat_leg.ply")

    if all(os.path.exists(p) for p in (cloud_path, body_path, head_path, leg_path)):
        return

    # 1) 구름 PLY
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
    _write_binary_ply(cloud_path, *mb_c.build())

    wool = [248, 246, 240, 255]
    wool_shade = [224, 220, 212, 255]
    face_col = [62, 56, 52, 255]
    horn_col = [118, 92, 66, 255]
    hoof_col = [36, 34, 34, 255]
    nose_col = [225, 150, 155, 255]

    # 2) 염소 몸통 PLY
    mb_b = _MeshBuilder()
    v, f = _lp_ellipsoid(0.0, 0.0, 0.0, 9.5, 14.5, 8.5, n_lat=8, n_lon=12)
    mb_b.add_part(v, f, wool, shade_ao=True)
    for ty, tz, tr in [(-7.0, 7.2, 4.5), (0.0, 8.0, 5.0), (6.5, 7.0, 4.2)]:
        vt, ft = _lp_ellipsoid(0.0, ty, tz, 6.2, tr, 3.4, n_lat=5, n_lon=8)
        mb_b.add_part(vt, ft, wool_shade, shade_ao=True)
    vt_tail, ft_tail = _lp_ellipsoid(0.0, -15.2, 3.2, 2.2, 3.2, 2.2, n_lat=5, n_lon=7)
    mb_b.add_part(vt_tail, ft_tail, wool, shade_ao=False)
    _write_binary_ply(body_path, *mb_b.build())

    # 3) 염소 머리 PLY (목 기점 (0, 0, 0) 기준 앞(+Y) 방향 배치)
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
    _write_binary_ply(head_path, *mb_h.build())

    # 4) 염소 다리 PLY (관절 피벗 (0, 0, 0) 기준 아래(-Z)로 뻗음)
    mb_l = _MeshBuilder()
    vl, fl = _make_lathe_profile(0.0, 0.0, [(2.3, -10.2), (2.7, -5.0), (3.0, 0.0)], n_seg=9)
    mb_l.add_part(vl, fl, face_col, shade_ao=True)
    vhf, fhf = _lp_ellipsoid(0.0, 0.4, -11.4, 2.5, 3.1, 1.6, n_lat=5, n_lon=8)
    mb_l.add_part(vhf, fhf, hoof_col, shade_ao=False)
    _write_binary_ply(leg_path, *mb_l.build())
