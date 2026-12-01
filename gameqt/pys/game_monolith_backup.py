#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
import subprocess
import sys
import threading
import time
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")

import cv2
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from PyQt5.QtCore import (
    Qt,
    QTimer,
    QPoint,
    QEvent,
    QEasingCurve,
    QPropertyAnimation,
    QParallelAnimationGroup,
    QSequentialAnimationGroup,
)
from PyQt5.QtGui import QImage, QPixmap, QTransform
from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QStackedWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QDialog,
    QComboBox,
    QSlider,
    QFrame,
)

try:
    import rclpy
    from sensor_msgs.msg import Image
    from cv_bridge import CvBridge

    HAS_ROS2 = True
except ImportError:
    HAS_ROS2 = False


class GameQtInteractor(QtInteractor):
    """PyVista(VTK)가 키보드(화살표/A/D/S)를 가로채지 못하도록 차단하는 전용 인터랙터"""

    def keyPressEvent(self, event):
        event.ignore()

    def keyReleaseEvent(self, event):
        event.ignore()


# ==============================================================================
# 1. 공통 로우폴리 & 기물 3D 메쉬 빌더 (외부 파일 의존성 0%)
# ==============================================================================
ASSET_SPEC_VERSION = "v4_turn_golf_ball_stripe"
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


# ==============================================================================
# 2. N64 마리오 스타일 6관절 캐릭터 ('Papa64' · 타격 어드레스 자세 & 측면 타격 스윙 지원)
# ==============================================================================
# ==============================================================================
# 2. N64 마리오 스타일 6관절 캐릭터 ('Papa64' · 정면 양손 그립 & 측면 타격 스윙 완비)
# ==============================================================================
class Papa64CharacterRig:
    PART_NAMES = ("torso", "head", "arm_l", "arm_r", "leg_l", "leg_r")

    def __init__(self, base_dir: str, scale: float = 1.08):
        self.base_dir = base_dir
        self.scale = float(scale)
        self.ensure_assets()

        self.meshes = {}
        for p in self.PART_NAMES:
            ply_path = os.path.join(self.base_dir, f"papa64_{p}.ply")
            if os.path.exists(ply_path):
                m = pv.read(ply_path)
                if abs(self.scale - 1.0) > 1e-4:
                    m.scale([self.scale, self.scale, self.scale], inplace=True)
                self.meshes[p] = m

        self.actors = {}
        self.state = "address"   # 'address' (타격준비) | 'swing' (타격스윙) | 'idle'
        self.phase = 0.0
        self.swing_progress = 0.0
        self.pos_xyz = [0.0, 0.0, 0.0]
        self.yaw_deg = 0.0

    def ensure_assets(self):
        stamp = os.path.join(self.base_dir, ".papa64_version")
        needed = [os.path.join(self.base_dir, f"papa64_{p}.ply") for p in self.PART_NAMES]
        if os.path.exists(stamp) and all(os.path.exists(f) for f in needed):
            try:
                with open(stamp, "r", encoding="utf-8") as fp:
                    if fp.read().strip() == PAPA64_RIG_VERSION:
                        return
            except Exception:
                pass
        self._generate_all_ply_parts()
        try:
            with open(stamp, "w", encoding="utf-8") as fp:
                fp.write(PAPA64_RIG_VERSION)
        except Exception:
            pass

    @staticmethod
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

    @staticmethod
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

    @staticmethod
    def _xf(v, rot_xyz=(0, 0, 0), trans=(0, 0, 0)):
        rx, ry, rz = np.deg2rad(rot_xyz)
        cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
        Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float32)
        Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float32)
        Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float32)
        return (v @ (Rz @ Ry @ Rx).T) + np.asarray(trans, dtype=np.float32)

    def _generate_all_ply_parts(self):
        SKIN, SKIN_D = [242, 184, 145, 255], [218, 152, 112, 255]
        POLO, COLLAR = [54, 58, 68, 255], [38, 42, 50, 255]
        HAIR, VISOR, VBAND = [78, 44, 28, 255], [32, 36, 44, 255], [58, 130, 110, 255]
        WHITE, LENS, RED = [244, 246, 250, 255], [178, 205, 58, 255], [225, 48, 42, 255]
        SHAFT, GOLD = [215, 222, 230, 255], [238, 190, 65, 255]

        # 1) Torso
        mb = _MeshBuilder()
        mb.add_part(*self._lp_ellipsoid(0, 0, 0.6, 6.6, 5.8, 4.6, 6, 10), SKIN)
        mb.add_part(*_make_lathe_profile(0, 0, [(7.2, 1.2), (7.4, 3.8), (7.0, 8.2), (6.2, 12.2), (3.5, 14.2)], 12, 0.86), POLO)
        vcl, fcl = _make_sharp_box(-2.2, 3.2, 13.8, 3.2, 2.4, 1.5)
        mb.add_part(self._xf(vcl, (12, -18, -15)), fcl, COLLAR, shade_ao=False)
        vcr, fcr = _make_sharp_box(2.2, 3.2, 13.8, 3.2, 2.4, 1.5)
        mb.add_part(self._xf(vcr, (12, 18, 15)), fcr, COLLAR, shade_ao=False)
        mb.add_part(*_make_sharp_box(0.0, 5.7, 10.6, 1.6, 0.8, 5.0), COLLAR, shade_ao=False)
        mb.add_part(*_make_lathe_profile(0, 0, [(2.8, 13.5), (2.7, 15.6)], 8), SKIN)
        _write_binary_ply(os.path.join(self.base_dir, "papa64_torso.ply"), *mb.build())

        # 2) Head
        mb = _MeshBuilder()
        hz = 8.2
        mb.add_part(*self._lp_ellipsoid(0, 0, hz, 8.6, 8.2, 8.4, 8, 12), SKIN)
        for sx in (-8.4, 8.4):
            mb.add_part(*self._lp_ellipsoid(sx, -0.4, hz - 0.5, 1.8, 2.2, 2.6, 5, 7), SKIN_D)
        mb.add_part(*self._lp_ellipsoid(0, 8.3, hz - 1.2, 1.7, 1.9, 1.5, 5, 7), SKIN_D)
        mb.add_part(*self._lp_ellipsoid(0, -0.8, hz + 1.8, 8.9, 8.4, 7.6, 7, 12), HAIR)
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
            mb.add_part(*self._lp_spike(b_pt, t_pt, rad, 5), HAIR)
        mb.add_part(*_make_lathe_profile(0, 0, [(9.15, hz + 1.6), (9.25, hz + 3.4), (8.95, hz + 5.0)], 14, 0.97), VISOR, shade_ao=False)
        mb.add_part(*_make_sharp_box(0.0, 8.9, hz + 3.5, 6.8, 1.0, 1.8), VBAND, shade_ao=False)
        vb, fb = self._lp_ellipsoid(0.0, 8.8, hz + 1.8, 7.8, 5.6, 0.95, 4, 12)
        mb.add_part(self._xf(vb, (-14, 0, 0)), fb, VISOR, shade_ao=False)
        sg_z = hz - 0.1
        mb.add_part(*_make_sharp_box(0.0, 8.2, sg_z + 1.2, 12.6, 1.6, 0.9), WHITE, shade_ao=False)
        for sx in (-1, 1):
            vl, fl = _make_sharp_box(sx * 3.3, 8.35, sg_z, 5.2, 1.3, 2.7)
            mb.add_part(self._xf(vl, (0, sx * 6, -sx * 8)), fl, LENS, shade_ao=False)
            mb.add_part(*_make_sharp_box(sx * 7.8, 3.8, sg_z + 0.6, 1.1, 8.8, 1.0), WHITE, shade_ao=False)
        _write_binary_ply(os.path.join(self.base_dir, "papa64_head.ply"), *mb.build())

        # 3) Arms + Gateball Mallet
        # 수학적 보정: z < 0 인 샤프트가 캐릭터 정면(+Y)으로 뻗으려면 Rx 회전각이 양수(+26도)여야 함!
        for p_name, is_r in (("papa64_arm_l.ply", False), ("papa64_arm_r.ply", True)):
            mb = _MeshBuilder()
            sx = 1.0 if is_r else -1.0
            mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(2.6, -4.2), (2.8, -1.5), (2.5, 1.2)], 9), POLO)
            mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(1.95, -9.2), (2.25, -6.2), (2.2, -3.8)], 9), SKIN)
            if is_r:
                mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(2.18, -9.6), (2.22, -8.1)], 10), RED, shade_ao=False)
            mb.add_part(*self._lp_ellipsoid(sx * 0.6, 0.4, -10.8, 2.4, 2.5, 2.3, 5, 8), SKIN)
            if is_r:
                # 오른손 그립에서 캐릭터 정면(+Y) 아래쪽 지면에 놓인 공 바로 뒤로 뻗는 게이트볼 스틱
                grip_origin = (0.2, 1.2, -10.6)
                shaft_rot = (26.0, 0.0, 0.0)   # +rx 회전 -> -Z 끝단이 +Y(정면 공 방향)로 전진!
                vsh, fsh = _make_lathe_profile(0.0, 0.0, [(0.55, -21.5), (0.55, -1.0), (0.88, 3.2)], 8)
                mb.add_part(self._xf(vsh, shaft_rot, grip_origin), fsh, SHAFT, shade_ao=False)

                tip = self._xf(np.array([[0.0, 0.0, -21.5]], dtype=np.float32), shaft_rot, grip_origin)[0]
                # 말렛 원통 헤드: 캐릭터의 타격 진행 축(-X 방향이 정면 샷 방향)과 나란히 정렬
                vmh, fmh = _make_lathe_profile(0.0, 0.0, [(2.3, -5.2), (2.3, 5.2)], 12)
                mb.add_part(self._xf(vmh, (0.0, 90.0, 0.0), tip), fmh, VISOR)
                for fx in (-5.4, 5.4):
                    vc, fc = _make_lathe_profile(0.0, 0.0, [(2.38, -0.45), (2.38, 0.45)], 12)
                    mb.add_part(self._xf(vc, (0.0, 90.0, 0.0), tip + np.array([fx, 0.0, 0.0], dtype=np.float32)), fc, GOLD, shade_ao=False)
            _write_binary_ply(os.path.join(self.base_dir, p_name), *mb.build())

        # 4) Legs (신발 밑창 최하단 z = -11.2 -> 골반 기본 높이 11.4로 두어 땅 파묻힘 원천 차단)
        for p_name in ("papa64_leg_l.ply", "papa64_leg_r.ply"):
            mb = _MeshBuilder()
            mb.add_part(*_make_lathe_profile(0.0, 0.0, [(2.2, -8.2), (2.6, -4.5), (2.8, 0.5)], 9), SKIN)
            mb.add_part(*self._lp_ellipsoid(0.0, 1.3, -9.4, 2.9, 4.1, 2.0, 5, 9), WHITE)
            mb.add_part(*self._lp_ellipsoid(0.0, 1.3, -10.5, 3.0, 4.2, 0.7, 4, 9), COLLAR, shade_ao=False)
            _write_binary_ply(os.path.join(self.base_dir, p_name), *mb.build())

    def add_to_plotter(self, plotter: QtInteractor, prefix: str = "papa64"):
        self.actors = {}
        for p, mesh in self.meshes.items():
            s_col = "RGBA" if "RGBA" in mesh.point_data else "RGB"
            self.actors[p] = plotter.add_mesh(
                mesh, scalars=s_col, rgb=True, smooth_shading=False, specular=0.18, name=f"{prefix}_{p}"
            )
        self.apply_pose()

    def set_visibility(self, visible: bool):
        for act in self.actors.values():
            act.SetVisibility(bool(visible))

    def place_for_address(self, ball_xy, aim_rad: float, surface_z_fn):
        """
        모두의 골프 타격 어드레스 구도:
        - 공 진행 방향 F = (cos(aim), sin(aim)), 우측 벡터 R = (sin(aim), -cos(aim))
        - 캐릭터는 공의 왼쪽(-R 방향으로 23.5*scale 거리)에 서서 정면(+Y)으로 공(+R 방향)을 바라봄
        - 이때 캐릭터 로컬 -X축이 정확히 공이 날아갈 정면(F)과 일치하며, 말렛 헤드가 공 바로 뒤편에 놓임!
        """
        bx, by = float(ball_xy[0]), float(ball_xy[1])
        fx, fy = float(np.cos(aim_rad)), float(np.sin(aim_rad))
        rx, ry = fy, -fx  # 진행 방향 기준 오른쪽 단위벡터 (+Right)

        stand_dist = 23.5 * self.scale
        back_offset = -2.0 * self.scale
        px = bx - rx * stand_dist + fx * back_offset
        py = by - ry * stand_dist + fy * back_offset
        # 캐릭터 두 발 위치와 공 주변 지면 중 높은 쪽을 반영해 경사면에서도 절대 파묻히지 않게 보정
        pz = max(float(surface_z_fn(px, py)), float(surface_z_fn(bx, by)) - 1.5)

        self.pos_xyz = [px, py, pz]
        self.yaw_deg = float(np.rad2deg(np.arctan2(-rx, ry)))

    def trigger_swing(self):
        if self.state != "swing":
            self.state = "swing"
            self.swing_progress = 0.0

    def step_animation(self, dt: float = 0.04, swing_duration_s: float = 0.62) -> bool:
        finished_swing = False
        if self.state == "swing":
            self.swing_progress += dt / max(swing_duration_s, 0.2)
            if self.swing_progress >= 1.0:
                self.swing_progress = 0.0
                self.state = "address"
                finished_swing = True
        else:
            self.phase += dt * 3.2
        self.apply_pose()
        return finished_swing

    @staticmethod
    def _mat4(tx=0.0, ty=0.0, tz=0.0, rx_deg=0.0, ry_deg=0.0, rz_deg=0.0):
        rx, ry, rz = np.deg2rad([rx_deg, ry_deg, rz_deg])
        cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
        Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float64)
        Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float64)
        Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float64)
        M = np.eye(4, dtype=np.float64)
        M[:3, :3] = Rz @ Ry @ Rx
        M[:3, 3] = [tx, ty, tz]
        return M

    def apply_pose(self):
        if not self.actors:
            return
        sc = self.scale
        wx, wy, wz = self.pos_xyz
        M_root = self._mat4(wx, wy, wz, 0.0, 0.0, self.yaw_deg)

        # 신발 밑창(-11.2)이 잔디 표면(z=0) 바로 위에 오도록 기본 골반 높이를 11.4로 설정
        hip_z = 11.4
        trx = try_ = trz = hrx = hry = hrz = sh_dz = 0.0
        al_rot, ar_rot = (15.0, 0.0, 0.0), (15.0, 0.0, 0.0)
        ll_rot, lr_rot = (0.0, 0.0, 0.0)

        if self.state == "address":
            # 상체를 공 쪽(+Y -> -rx 회전)으로 숙이고, 양팔은 앞(+Y -> +rx 회전)으로 모아 그립을 쥠!
            s = float(np.sin(self.phase))
            hip_z = 11.35 + 0.16 * s
            sh_dz = 0.25 * max(0.0, s)
            trx = -18.0 + 0.8 * s         # 상체 공 쪽으로 자연스럽게 숙임
            hrx = -8.0 - 0.8 * s          # 시선은 아래쪽 공과 정면 게이트 주시
            hrz = 20.0                    # 고개를 타격 목표 방향(-X쪽, 화면 정면)으로 살짝 돌림
            # 오른팔(+rx=30도 전방 내밀기, ry=-18도로 몸 중앙/공 뒤쪽에 말렛 헤드 정렬)
            ar_rot = (30.0, -18.0, -8.0)
            # 왼팔도 앞으로 모아 오른손 그립 위에 자연스럽게 포갬
            al_rot = (32.0, 22.0, 12.0)
            ll_rot = (4.0, -4.0, 0.0)     # 기마 스탠스로 양발 안정감 있게 벌림
            lr_rot = (4.0, 4.0, 0.0)

        elif self.state == "swing":
            # 백스윙(+X, 카메라 뒤쪽: ry < -18 -> 더 음수가 아니라 양수/음수 확인:
            # z<0인 팔에서 Ry(ry) 적용 시 x' = z*sin(ry) = -|z|*sin(ry).
            # 즉 ry < 0 이면 x' > 0 (백스윙, 카메라 쪽!), ry > 0 이면 x' < 0 (타격 정면 방향 임팩트!))
            u = float(np.clip(self.swing_progress, 0.0, 1.0))
            if u < 0.42:
                t = u / 0.42
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = -18.0 - 52.0 * e     # -70도까지 뒤쪽(+X)으로 시원하게 백스윙!
                trz = -24.0 * e
            elif u < 0.68:
                t = (u - 0.42) / 0.26
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = -70.0 + 132.0 * e    # 공을 관통해 정면(-X, +62도)으로 풀 임팩트!
                trz = -24.0 + 54.0 * e
            else:
                t = (u - 0.68) / 0.32
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = 62.0 * (1.0 - e) + (-18.0) * e
                trz = 30.0 * (1.0 - e)

            trx = -18.0
            hrx = -6.0
            hrz = 20.0 + 0.5 * trz
            ar_rot = (30.0, swing_ry, -8.0)
            al_rot = (32.0, swing_ry + 36.0, 12.0)
            ll_rot = (4.0, -5.0, 0.0)
            lr_rot = (4.0, 5.0, 0.0)

        else:
            s = float(np.sin(self.phase))
            hip_z = 11.4 + 0.30 * s
            sh_dz = 0.40 * max(0.0, s)

        M_pelvis = M_root @ self._mat4(0.0, 0.0, hip_z * sc)
        M_torso = M_pelvis @ self._mat4(0.0, 0.0, 0.0, trx, try_, trz)
        mats = {
            "torso": M_torso,
            "head": M_torso @ self._mat4(0.0, 0.0, (14.8 + 0.4 * sh_dz) * sc, hrx, hry, hrz),
            "arm_l": M_torso @ self._mat4(-5.8 * sc, 1.8 * sc, (10.8 + sh_dz) * sc, *al_rot),
            "arm_r": M_torso @ self._mat4(+5.4 * sc, 1.8 * sc, (10.8 + sh_dz) * sc, *ar_rot),
            "leg_l": M_pelvis @ self._mat4(-3.5 * sc, 0.0, 0.0, *ll_rot),
            "leg_r": M_pelvis @ self._mat4(+3.5 * sc, 0.0, 0.0, *lr_rot),
        }
        for p, act in self.actors.items():
            act.user_matrix = mats[p]


# ==============================================================================
# 3. 카메라 수신기 & 환경설정 다이얼로그
# ==============================================================================
def find_webcam_index(preferred_name: str = "C270", fallback_idx: int = 8) -> int:
    v4l_root = "/sys/class/video4linux"
    if os.path.isdir(v4l_root):
        matched = []
        for entry in os.listdir(v4l_root):
            if not entry.startswith("video"):
                continue
            try:
                with open(os.path.join(v4l_root, entry, "name"), "r", encoding="utf-8", errors="ignore") as f:
                    if preferred_name.lower() in f.read().strip().lower():
                        matched.append(int(entry.replace("video", "")))
            except Exception:
                pass
        if matched:
            return min(matched)
    return fallback_idx


class HybridCameraReceiver:
    def __init__(self, webcam_name: str = "C270", fallback_idx: int = 8):
        self.latest_bgr = None
        self.latest_depth = None
        self._smooth_depth = None
        self._active_depth_topic = None
        self.webcam_idx = find_webcam_index(webcam_name, fallback_idx)
        self.webcam_ok = False
        self.depth_ok = False

        self._running = True
        self._cap = cv2.VideoCapture(self.webcam_idx, cv2.CAP_V4L2)
        if self._cap.isOpened():
            self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.webcam_ok = True
            self._cam_thread = threading.Thread(target=self._webcam_loop, daemon=True)
            self._cam_thread.start()
        else:
            self._cam_thread = None

        self.node = None
        self._depth_subs = []
        if HAS_ROS2:
            if not rclpy.ok():
                rclpy.init()
            self.node = rclpy.create_node("sand_golf_depth_only_node")
            self.bridge = CvBridge()
            depth_topics = [
                "/camera/camera/depth/image_rect_raw",
                "/camera/depth/image_rect_raw",
                "/camera/camera/aligned_depth_to_color/image_raw",
                "/camera/aligned_depth_to_color/image_raw",
            ]
            self._topic_priority = {t: idx for idx, t in enumerate(depth_topics)}
            for d_topic in depth_topics:
                self._depth_subs.append(
                    self.node.create_subscription(Image, d_topic, lambda msg, t=d_topic: self._on_depth(msg, t), 5)
                )

    def _webcam_loop(self):
        while self._running and self._cap is not None and self._cap.isOpened():
            ret, frame = self._cap.read()
            if ret and frame is not None:
                self.latest_bgr = frame
            else:
                time.sleep(0.01)

    def _on_depth(self, depth_msg, topic_name: str):
        if self._active_depth_topic is None or (
            self._topic_priority[topic_name] < self._topic_priority[self._active_depth_topic]
        ):
            self._active_depth_topic = topic_name
            self._smooth_depth = None
        if topic_name != self._active_depth_topic:
            return
        try:
            d_arr = self.bridge.imgmsg_to_cv2(depth_msg, desired_encoding="passthrough")
            d_rot = cv2.rotate(d_arr, cv2.ROTATE_180).astype(np.float32)
            if self._smooth_depth is None or self._smooth_depth.shape != d_rot.shape:
                self._smooth_depth = d_rot
            else:
                v_new = (d_rot > 200.0) & (d_rot < 1500.0)
                v_old = (self._smooth_depth > 200.0) & (self._smooth_depth < 1500.0)
                both = v_new & v_old
                only_new = v_new & (~v_old)
                self._smooth_depth[both] = 0.80 * self._smooth_depth[both] + 0.20 * d_rot[both]
                self._smooth_depth[only_new] = d_rot[only_new]
            self.latest_depth = self._smooth_depth.copy()
            self.depth_ok = True
        except Exception:
            pass

    def poll_ros(self):
        if self.node is not None and rclpy.ok():
            rclpy.spin_once(self.node, timeout_sec=0.001)

    def shutdown(self):
        self._running = False
        if self._cam_thread is not None:
            self._cam_thread.join(timeout=0.3)
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        if self.node is not None:
            try:
                self.node.destroy_node()
            except Exception:
                pass
            self.node = None


class SettingsDialog(QDialog):
    def __init__(self, current_res: str, current_vol: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("환경 설정 (해상도 & 사운드)")
        self.setFixedWidth(310)
        layout = QVBoxLayout(self)

        lbl_res = QLabel("창 해상도 선택:")
        lbl_res.setStyleSheet("font-weight: bold;")
        layout.addWidget(lbl_res)

        self.cmb_res = QComboBox()
        self.cmb_res.addItems(["1280x720", "1600x900", "1920x1080"])
        idx = self.cmb_res.findText(current_res)
        if idx >= 0:
            self.cmb_res.setCurrentIndex(idx)
        layout.addWidget(self.cmb_res)
        layout.addSpacing(14)

        vol_hdr = QHBoxLayout()
        lbl_vol_title = QLabel("배경음악 / 효과음 소리 크기:")
        lbl_vol_title.setStyleSheet("font-weight: bold;")
        self.lbl_vol_val = QLabel(f"{current_vol}%" if current_vol > 0 else "음소거 (0%)")
        self.lbl_vol_val.setStyleSheet("font-weight: bold; color: #16a34a;")
        vol_hdr.addWidget(lbl_vol_title)
        vol_hdr.addStretch()
        vol_hdr.addWidget(self.lbl_vol_val)
        layout.addLayout(vol_hdr)

        self.sld_vol = QSlider(Qt.Horizontal)
        self.sld_vol.setRange(0, 100)
        self.sld_vol.setSingleStep(5)
        self.sld_vol.setPageStep(10)
        self.sld_vol.setValue(int(np.clip(current_vol, 0, 100)))
        self.sld_vol.valueChanged.connect(self._on_vol_changed)
        layout.addWidget(self.sld_vol)
        layout.addSpacing(16)

        btn_row = QHBoxLayout()
        btn_ok = QPushButton("적용")
        btn_ok.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 6px; border-radius: 5px;"
        )
        btn_cancel = QPushButton("취소")
        btn_cancel.setStyleSheet("padding: 6px;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

    def _on_vol_changed(self, val: int):
        if val <= 0:
            self.lbl_vol_val.setText("음소거 (0%)")
            self.lbl_vol_val.setStyleSheet("font-weight: bold; color: #dc2626;")
        else:
            self.lbl_vol_val.setText(f"{val}%")
            self.lbl_vol_val.setStyleSheet("font-weight: bold; color: #16a34a;")

    def selected_settings(self):
        text = self.cmb_res.currentText()
        w, h = map(int, text.split("x"))
        return text, w, h, int(self.sld_vol.value())


# ==============================================================================
# 4. 메인 턴제 게이트볼 시나리오 윈도우 (7단계 상태 머신 완벽 내장)
# ==============================================================================
class SandGolfGameWindow(QMainWindow):
    # 리눅스 X11 물리 스캔코드 매핑 (한/영 키 상태와 무관하게 100% 동작)
    SC_LEFT = 113
    SC_RIGHT = 114
    SC_A = 38       # 'a' / 'ㅁ' (타격 조준 좌회전)
    SC_D = 40       # 'd' / 'ㅇ' (타격 조준 우회전)
    SC_S = 39       # 's' / 'ㄴ' (스윙 발동!)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("3D 게이트볼 (턴제 타격 시점 · 로봇암 시나리오 모드)")
        self.setFocusPolicy(Qt.StrongFocus)
        self._is_closing = False
        self._is_transitioning = False

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.settings_path = os.path.join(self.base_dir, "game_settings.json")
        self.corners_path = os.path.join(self.base_dir, "corners_webcam_450mm.npy")
        self.depth_corners_path = os.path.join(self.base_dir, "corners_depth_450mm.npy")
        self.floor_path = os.path.join(self.base_dir, "floor_450mm.npy")
        self.terrain_ply_path = os.path.join(self.base_dir, "golf_terrain_map.ply")

        ensure_latest_3d_assets(self.base_dir)

        self.res_text = "1280x720"
        self.music_volume = 70
        self._load_user_settings()

        self._audio_proc = None
        self._audio_thread = None
        self._audio_restart_flag = False
        self._intro_done = False

        self.pts = np.load(self.corners_path).tolist() if os.path.exists(self.corners_path) else []
        self.depth_pts = (
            np.load(self.depth_corners_path).tolist() if os.path.exists(self.depth_corners_path) else []
        )
        self.floor_mm = np.load(self.floor_path) if os.path.exists(self.floor_path) else None

        self.calib_mode = "webcam"
        self._disp_d_center = None

        self.warp_size = 480
        self.grid_res = 150
        self.size_mm = 450.0
        self.ball_radius = 4.0
        self.pole_hit_radius_mm = 16.0

        # ---- 시나리오 상태 머신 & 타격 시점 파라미터 ----
        # 상태 목록:
        #   'ROBOT_APPROACH' : 로봇암이 공 근처로 이동 중 (로딩창 ON, OpenCV OFF)
        #   'AIMING'         : 타격 시점 전환 완료 (좌우키: 시점회전, A/D: 타격방향, S/ㄴ: 스윙)
        #   'SWINGING'       : Papa64 스윙 모션 재생 중
        #   'POST_SWING_WAIT': 스윙 완료 후 0.5초 대기
        #   'WAIT_SETTLE'    : 로딩창 ON + OpenCV 가동! (수동으로 공을 옮기고 정지할 때까지 감지)
        #   'BALL_ROLLING'   : 이전 위치 -> 새 위치 공 굴러가기 모션 재생 & 로봇암 다음 위치 이동 준비
        #   'GAME_CLEAR'     : 5점 완주 클리어!
        self.turn_phase = "ROBOT_APPROACH"
        self.phase_timer_s = 0.0

        self.robot_approach_duration_s = 2.0   # 초기 로봇암 이동 연출 시간(초)
        self.post_swing_delay_s = 0.50         # 스윙 종료 후 로딩창 뜨기까지 대기 시간(0.5초)
        self.settle_required_frames = 18       # 새 위치에서 공이 몇 프레임(~0.9초) 정지해 있어야 확정할지

        self.papa_scale = 1.08                 # 탑뷰 약 4cm² 실물 사이즈
        self.papa_swing_duration = 0.62
        self.player_rig = Papa64CharacterRig(self.base_dir, scale=self.papa_scale)

        # 고정된 현재 턴 공 좌표 & 타격 후 굴러갈 목표 공 좌표
        self.locked_ball_xy_mm = (-120.0, -120.0)
        self.roll_start_xy_mm = (-120.0, -120.0)
        self.roll_end_xy_mm = (-120.0, -120.0)
        self.roll_progress = 0.0
        self.roll_duration_s = 1.2
        self.ball_spin_deg = 0.0

        # 타격 조준각(A/D키), 카메라 시점 오프셋(좌/우 화살표키), 줌 배율(상/하 화살표 & 마우스 휠)
        self.aim_yaw_deg = 45.0                # 월드 기준 공을 칠 방향 각도 (deg, 0=+X, 90=+Y)
        self.cam_orbit_offset_deg = 0.0        # 좌/우 방향키로 돌려보는 시점 오프셋
        self.cam_zoom_scale = 1.0              # 0.42(최대 확대) ~ 2.30(넓게 축소)
        self._held_actions = set()             # {'aim_l', 'aim_r', 'cam_l', 'cam_r', 'zoom_in', 'zoom_out'}

        # WAIT_SETTLE 단계에서 공 이동 및 정지 판정용 버퍼
        self._settle_moved_away = False
        self._settle_Candidate_xy = (0.0, 0.0)
        self._settle_still_count = 0

        self.latest_warped_bgr = None
        self.latest_warped_depth = None
        self.height_grid = None
        self.terrain_ready = False
        self._terrain_mesh = None
        self._play_scene_built = False

        self.ball_xy_mm = (-120.0, -120.0)
        self.ball_found = False
        self.ever_ball_found = False           # 설정 화면에서 한 번이라도 공을 감지했는지 기록!
        self.last_valid_ball_xy_mm = (-120.0, -120.0)
        self._ball_streak = 0

        self.gates_pose_mm = {}
        self._latest_gates_px = {}
        self._latest_gates_boxes = {}

        self.goal_pole_xy_mm = (0.0, 0.0)
        self.goal_pole_detected = False
        self._latest_pole_px = None

        self.gates_locked = False
        self.locked_gates_pose_mm = {}
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = None
        self._locked_gate_exclude = None

        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0

        self._iso_base_yaw_deg = 16.0
        self._iso_elev_deg = 52.0
        self._iso_swing_amp_deg = 12.0
        self._iso_cam_dist = 980.0
        self._swing_phase = 0.0
        self.setup_view_locked = False

        self._ball_actor = None
        self._target_ring_actor = None
        self._aim_line_actor = None
        self._aim_dots_actor = None

        self._setup_char_stage = "papa2"
        self._flip_progress = 0.0
        self._flip_target_stage = "papa3"
        self._logo_frames = []
        self._logo_frame_idx = 0

        self._dummy_bgr, self._dummy_depth = self._build_dummy_frame()

        self._gate_asset_meshes = {}
        for gid in (1, 2, 3):
            g_path = os.path.join(self.base_dir, f"gate_{gid}.ply")
            if os.path.exists(g_path):
                try:
                    self._gate_asset_meshes[gid] = pv.read(g_path)
                except Exception:
                    pass

        pole_path = os.path.join(self.base_dir, "goal_pole.ply")
        self._pole_asset_mesh = pv.read(pole_path) if os.path.exists(pole_path) else None

        ball_path = os.path.join(self.base_dir, "ball_white.ply")
        self._ball_asset_mesh = pv.read(ball_path) if os.path.exists(ball_path) else None

        self.cam = HybridCameraReceiver(webcam_name="C270", fallback_idx=8)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.lobby_page = self._build_lobby_page()
        self.setup_page = self._build_game_setup_page()
        self.play_page = self._build_game_play_page()

        self.stack.addWidget(self.lobby_page)
        self.stack.addWidget(self.setup_page)
        self.stack.addWidget(self.play_page)
        self.stack.setCurrentWidget(self.lobby_page)

        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.installEventFilter(self)

        init_w, init_h = map(int, self.res_text.split("x"))
        self.setFixedSize(init_w, init_h)
        QTimer.singleShot(80, self._play_lobby_intro_animation)
        QTimer.singleShot(500, self._start_audio_sequence)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_timer)
        self.timer.start(40)  # 25 FPS 부드러운 애니메이션 루프

    # ---- 환경설정 & 사운드 ----
    def _load_user_settings(self):
        if not os.path.exists(self.settings_path):
            return
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            res = str(data.get("resolution", "1280x720"))
            if res in ("1280x720", "1600x900", "1920x1080"):
                self.res_text = res
            self.music_volume = int(np.clip(int(data.get("volume", 70)), 0, 100))
        except Exception:
            pass

    def _save_user_settings(self):
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump({"resolution": self.res_text, "volume": self.music_volume}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _stop_current_audio_proc(self):
        proc = self._audio_proc
        self._audio_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _play_wav_blocking(self, wav_path: str):
        if not os.path.exists(wav_path) or self._is_closing:
            return
        if self.music_volume <= 0:
            while not self._is_closing and not self._audio_restart_flag:
                time.sleep(0.1)
            return
        pa_vol = int(round((self.music_volume / 100.0) * 65536))
        candidates = [
            ["paplay", f"--volume={pa_vol}", wav_path],
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(self.music_volume), wav_path],
            ["aplay", "-q", wav_path],
        ]
        for cmd in candidates:
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._audio_proc = proc
                while proc.poll() is None:
                    if self._is_closing or self._audio_restart_flag:
                        self._stop_current_audio_proc()
                        return
                    time.sleep(0.05)
                return
            except FileNotFoundError:
                continue

    def _start_audio_sequence(self):
        if self._is_closing or (self._audio_thread is not None and self._audio_thread.is_alive()):
            return

        def _worker():
            intro_path = os.path.join(self.base_dir, "intro.wav")
            bgm_path = os.path.join(self.base_dir, "bgm_main.wav")
            if not self._intro_done and os.path.exists(intro_path):
                self._audio_restart_flag = False
                self._play_wav_blocking(intro_path)
                self._intro_done = True
            while not self._is_closing:
                self._audio_restart_flag = False
                if os.path.exists(bgm_path):
                    self._play_wav_blocking(bgm_path)
                else:
                    time.sleep(0.3)
                time.sleep(0.05)

        self._audio_thread = threading.Thread(target=_worker, daemon=True)
        self._audio_thread.start()

    def _apply_new_volume(self, new_vol: int):
        if new_vol == self.music_volume:
            return
        self.music_volume = new_vol
        self._audio_restart_flag = True
        self._stop_current_audio_proc()
        if self._audio_thread is None or not self._audio_thread.is_alive():
            self._start_audio_sequence()

    # ---- 오버레이 위젯 배치 관리 (뷰어 리사이즈 대응) ----
    def _create_viewer_lock_button(self, parent_widget: QWidget, slot_fn) -> QPushButton:
        btn = QPushButton("🔓", parent_widget)
        btn.setFixedSize(38, 38)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.clicked.connect(slot_fn)
        self._style_viewer_lock_button(btn, locked=False)
        btn.raise_()
        return btn

    def _style_viewer_lock_button(self, btn: QPushButton, locked: bool):
        if locked:
            btn.setText("🔒")
            btn.setStyleSheet("""
                QPushButton { background-color: rgba(220, 38, 38, 225); color: #ffffff;
                              border: 1px solid #fca5a5; border-radius: 8px; font-size: 18px; }
            """)
        else:
            btn.setText("🔓")
            btn.setStyleSheet("""
                QPushButton { background-color: rgba(31, 41, 55, 200); color: #ffffff;
                              border: 1px solid #9ca3af; border-radius: 8px; font-size: 18px; }
            """)

    def _reposition_overlays(self):
        margin = 12
        if hasattr(self, "setup_viewer_wrap") and hasattr(self, "btn_setup_view_lock"):
            x = max(4, self.setup_viewer_wrap.width() - self.btn_setup_view_lock.width() - margin)
            self.btn_setup_view_lock.move(x, margin)
            self.btn_setup_view_lock.raise_()

        if hasattr(self, "play_viewer_wrap"):
            vw = self.play_viewer_wrap.width()
            vh = self.play_viewer_wrap.height()
            if hasattr(self, "loading_overlay"):
                ow, oh = min(560, max(340, vw - 40)), 185
                self.loading_overlay.setFixedSize(ow, oh)
                self.loading_overlay.move((vw - ow) // 2, (vh - oh) // 2)
                self.loading_overlay.raise_()
            if hasattr(self, "lbl_top_banner"):
                bw = min(520, max(280, vw - 30))
                self.lbl_top_banner.setFixedWidth(bw)
                self.lbl_top_banner.move((vw - bw) // 2, 14)
                self.lbl_top_banner.raise_()

    # ---- 타격 시점 전용 키보드 필터 (좌/우: 시점조정, A/D: 타격방향, S/ㄴ: 스윙!) ----
    def _map_key_to_action(self, event):
        k = event.key()
        sc = event.nativeScanCode()
        txt = event.text().lower()

        if k == Qt.Key_Left or sc == self.SC_LEFT:
            return "cam_l"
        if k == Qt.Key_Right or sc == self.SC_RIGHT:
            return "cam_r"
        if k in (Qt.Key_Up, Qt.Key_Plus, Qt.Key_Equal) or sc == 111:
            return "zoom_in"
        if k in (Qt.Key_Down, Qt.Key_Minus) or sc == 116:
            return "zoom_out"
        if k == Qt.Key_A or sc == self.SC_A or txt in ("a", "ㅁ"):
            return "aim_l"
        if k == Qt.Key_D or sc == self.SC_D or txt in ("d", "ㅇ"):
            return "aim_r"
        if k in (Qt.Key_S, Qt.Key_Space) or sc in (self.SC_S, 65) or txt in ("s", "ㄴ", " "):
            return "swing"
        if k in (Qt.Key_Return, Qt.Key_Enter):
            return "sim_shot"
        return None

    def eventFilter(self, obj, event):
        etype = event.type()

        if etype == QEvent.Resize:
            if obj in (getattr(self, "setup_viewer_wrap", None), getattr(self, "play_viewer_wrap", None)):
                self._reposition_overlays()

        elif etype == QEvent.WindowDeactivate:
            self._held_actions.clear()

        # 핵심 버그 수정: QApplication.activeModalWidget() 으로 호출해야 크래시가 나지 않음!
        elif self.stack.currentWidget() is getattr(self, "play_page", None) and QApplication.activeModalWidget() is None:
            # 마우스 휠로 타격 시점 언제든 확대/축소 가능!
            if etype == QEvent.Wheel and self.turn_phase in ("AIMING", "SWINGING", "POST_SWING_WAIT"):
                delta = event.angleDelta().y()
                if delta != 0:
                    factor = 0.88 if delta > 0 else 1.14
                    self.cam_zoom_scale = float(np.clip(self.cam_zoom_scale * factor, 0.42, 2.30))
                    self._apply_striking_perspective_camera()
                    self._update_phase_status_ui()
                    self.play_plotter.render()
                    event.accept()
                    return True

            # 한글 입력기(IBus/Fcitx) 조합 문자열에서도 ㅁ(A), ㅇ(D), ㄴ(S) 즉시 포착!
            elif etype == QEvent.InputMethod:
                s_all = (event.preeditString() + event.commitString()).lower()
                if self.turn_phase == "AIMING":
                    if "ㄴ" in s_all or "s" in s_all:
                        self._trigger_player_shot()
                        event.accept()
                        return True
                    if "ㅁ" in s_all or "a" in s_all:
                        self.aim_yaw_deg = (self.aim_yaw_deg + 4.5) % 360.0
                        self._sync_address_rig_and_guide()
                        self._apply_striking_perspective_camera()
                        self._update_phase_status_ui()
                        self.play_plotter.render()
                        event.accept()
                        return True
                    if "ㅇ" in s_all or "d" in s_all:
                        self.aim_yaw_deg = (self.aim_yaw_deg - 4.5) % 360.0
                        self._sync_address_rig_and_guide()
                        self._apply_striking_perspective_camera()
                        self._update_phase_status_ui()
                        self.play_plotter.render()
                        event.accept()
                        return True

            elif etype == QEvent.ShortcutOverride:
                if self._map_key_to_action(event) is not None:
                    event.accept()
                    return True

            elif etype in (QEvent.KeyPress, QEvent.KeyRelease):
                act = self._map_key_to_action(event)
                if act is not None:
                    if act in ("cam_l", "cam_r", "aim_l", "aim_r", "zoom_in", "zoom_out"):
                        if not event.isAutoRepeat():
                            if etype == QEvent.KeyPress:
                                self._held_actions.add(act)
                            else:
                                self._held_actions.discard(act)
                    elif act == "swing" and etype == QEvent.KeyPress and not event.isAutoRepeat():
                        if self.turn_phase == "AIMING":
                            self._trigger_player_shot()
                    elif act == "sim_shot" and etype == QEvent.KeyPress and not event.isAutoRepeat():
                        if self.turn_phase == "WAIT_SETTLE":
                            self._simulate_manual_ball_move()
                    event.accept()
                    return True

        return super().eventFilter(obj, event)

    # ---- 시점 카메라 제어 ----
    def toggle_setup_view_lock(self):
        self.setup_view_locked = not self.setup_view_locked
        self._style_viewer_lock_button(self.btn_setup_view_lock, self.setup_view_locked)

    def _set_tilted_top_camera(self, plotter: QtInteractor, yaw_offset_deg: float = 0.0):
        total_yaw = np.deg2rad(self._iso_base_yaw_deg + yaw_offset_deg)
        elev = np.deg2rad(self._iso_elev_deg)
        horiz = self._iso_cam_dist * np.cos(elev)
        z_cam = self._iso_cam_dist * np.sin(elev)
        x_cam, y_cam = horiz * np.sin(total_yaw), -horiz * np.cos(total_yaw)
        up_x, up_y, up_z = -np.sin(elev) * np.sin(total_yaw), np.sin(elev) * np.cos(total_yaw), np.cos(elev)
        plotter.camera_position = [
            (float(x_cam), float(y_cam), float(z_cam)),
            (0.0, 0.0, 8.0),
            (float(up_x), float(up_y), float(up_z)),
        ]
        plotter.reset_camera_clipping_range()

    def _apply_striking_perspective_camera(self):
        """
        모두의 골프 3인칭 타격 시점:
        - 화면 좌측엔 어드레스 자세의 Papa64 전신, 하단 중앙엔 공과 말렛 헤드, 정면 멀리 목표 게이트 배치
        - cam_zoom_scale 로 언제든 휠/상하키로 캐릭터와 채를 코앞까지 확대해 볼 수 있음!
        """
        bx, by = self.locked_ball_xy_mm
        bz = self._surface_z_mm(bx, by) + self.ball_radius

        view_rad = np.deg2rad(self.aim_yaw_deg + self.cam_orbit_offset_deg)
        fx, fy = float(np.cos(view_rad)), float(np.sin(view_rad))
        rx, ry = fy, -fx  # 우측 단위벡터

        zs = float(self.cam_zoom_scale)
        cam_back = 108.0 * zs
        cam_side = -8.5 * zs     # 살짝 왼쪽에서 잡아야 Papa64 전신과 공+말렛이 한 프레임에 시원하게 들어옴
        cam_z = bz + 32.0 * zs
        cx = bx - fx * cam_back + rx * cam_side
        cy = by - fy * cam_back + ry * cam_side

        look_ahead = 68.0
        tx = bx + fx * look_ahead - rx * 3.0
        ty = by + fy * look_ahead - ry * 3.0
        tz = bz + 11.5

        self.play_plotter.camera_position = [
            (float(cx), float(cy), float(cam_z)),
            (float(tx), float(ty), float(tz)),
            (0.0, 0.0, 1.0),
        ]
        try:
            self.play_plotter.camera.view_angle = 48.0
        except Exception:
            pass
        self.play_plotter.reset_camera_clipping_range()

    def _apply_ball_rolling_camera(self, cur_bx: float, cur_by: float):
        """공이 이전 위치 -> 새 위치로 굴러갈 때 전체 궤적과 게이트 통과가 한눈에 보이는 다이나믹 쿼터뷰"""
        bz = self._surface_z_mm(cur_bx, cur_by)
        # 공을 살짝 따라가면서 위에서 비스듬히 내려다보는 중계 시점
        cx = cur_bx * 0.45 + 40.0
        cy = cur_by * 0.45 - 360.0
        cz = 340.0
        self.play_plotter.camera_position = [
            (float(cx), float(cy), float(cz)),
            (float(cur_bx * 0.65), float(cur_by * 0.65), float(bz + 10.0)),
            (0.0, 0.25, 0.96),
        ]
        try:
            self.play_plotter.camera.view_angle = 36.0
        except Exception:
            pass
        self.play_plotter.reset_camera_clipping_range()

    # ---- 현재 단계에 맞는 자동 조준 추천각 계산 ----
    def _suggest_aim_angle_to_next_target(self, from_xy) -> float:
        bx, by = from_xy
        tx, ty = 0.0, 0.0
        if self.next_target_stage in (1, 2, 3) and self.next_target_stage in self.locked_gates_pose_mm:
            tx, ty, _ = self.locked_gates_pose_mm[self.next_target_stage]
        elif self.next_target_stage == 4:
            tx, ty = self.locked_pole_xy_mm
        dx, dy = tx - bx, ty - by
        if np.hypot(dx, dy) < 1e-3:
            return 45.0
        return float(np.rad2deg(np.arctan2(dy, dx)) % 360.0)

    # ---- 7단계 시나리오 상태 전환 메서드들 ----
    def _enter_phase_robot_approach(self):
        """2단계: 로봇암이 공 위치 근처로 이동 중 (뷰어에 공 고정 + 로딩창 표시, OpenCV OFF)"""
        self.turn_phase = "ROBOT_APPROACH"
        self.phase_timer_s = 0.0
        self._held_actions.clear()
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)

        self._show_loading_overlay(
            title="🤖 로봇암이 공을 치기 위해 이동 중이에요!",
            desc="웹캠 인식을 잠그고 뷰어에 공과 게이트 위치를 고정했습니다.\n잠시만 기다려 주세요...",
            show_sim_btn=False,
        )
        self.lbl_top_banner.hide()
        self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
        self._update_phase_status_ui()
        self.play_plotter.render()

    def _enter_phase_aiming(self):
        """3단계: 로봇암 도착 완료 -> 타격 시점 & Papa64 타격 자세 전환! (좌우키/A,D키/S키 활성화)"""
        self.turn_phase = "AIMING"
        self.phase_timer_s = 0.0
        self.cam_orbit_offset_deg = 0.0
        self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)

        self.loading_overlay.hide()
        self.lbl_top_banner.setText("⛳ 타격 시점  |  [A / D]: 칠 방향 조준   [◀ / ▶]: 시점 회전   [S / ㄴ]: 스윙 타격!")
        self.lbl_top_banner.show()

        self.player_rig.state = "address"
        self.player_rig.set_visibility(True)
        self._sync_address_rig_and_guide()
        self._apply_striking_perspective_camera()
        self._update_phase_status_ui()
        self.play_plotter.render()

    def _trigger_player_shot(self):
        """4단계: 'ㄴ'(S) 버튼 입력 -> Papa64 스윙 동작 발동 (실제 연동 시 여기서 로봇팔 스윙 명령 송신)"""
        if self.turn_phase != "AIMING":
            return
        self.turn_phase = "SWINGING"
        self.stroke_count += 1
        self._held_actions.clear()
        self._set_aim_guide_visible(False)
        self.player_rig.trigger_swing()
        self.lbl_top_banner.setText("💥 나이스 스윙!! (Papa64 & 로봇팔 타격 동작 수행 중)")
        self._update_phase_status_ui()

    def _enter_phase_wait_settle(self):
        """
        5단계: Papa64 스윙 완료 0.5초 후 진입!
        - 로봇팔이 웹캠을 가리지 않게 초기 자세로 빠지고, 공이 굴러가 멈출 때까지 로딩창 표시
        - 이때만 OpenCV가 가동되어 새 위치에 정지한 공을 자동 탐지함!
        """
        self.turn_phase = "WAIT_SETTLE"
        self.phase_timer_s = 0.0
        self._settle_moved_away = False
        self._settle_Candidate_xy = self.locked_ball_xy_mm
        self._settle_still_count = 0

        self._show_loading_overlay(
            title="⏳ 로봇팔 자세 초기화 & 멈춘 공 위치 확인 중...",
            desc=(
                "지금 OpenCV가 켜졌습니다! [테스트: 손으로 흰색 공을 굴려 원하는 곳에 놓으세요]\n"
                "공이 새 위치에서 흔들림 없이 멈추면 자동으로 감지하여 굴러가는 모션을 재생합니다!"
            ),
            show_sim_btn=True,
        )
        self.lbl_top_banner.hide()
        self._update_phase_status_ui()

    def _simulate_manual_ball_move(self):
        """카메라나 실제 공이 없을 때도 시나리오를 테스트할 수 있도록 조준 방향으로 115mm 굴려주는 버튼/엔터 기능"""
        if self.turn_phase != "WAIT_SETTLE":
            return
        rad = np.deg2rad(self.aim_yaw_deg)
        bx, by = self.locked_ball_xy_mm
        # 만약 다음 목표 게이트/골폴이 조준선 근처에 있으면 센스 있게 통과 지점 너머로 시뮬레이션 이동
        nx = float(np.clip(bx + 125.0 * np.cos(rad), -205.0, 205.0))
        ny = float(np.clip(by + 125.0 * np.sin(rad), -205.0, 205.0))
        self._enter_phase_ball_rolling((nx, ny))

    def _enter_phase_ball_rolling(self, new_ball_xy):
        """
        6단계: 멈춘 공 탐지 완료!
        - 다시 OpenCV를 끄고, 뷰어에서 치기 전 위치 -> 친 후 위치로 공이 굴러가는 모션 재생!
        - 동시에 로봇팔은 멈춘 공 위치로 이동해 다음 타격을 준비함
        """
        self.turn_phase = "BALL_ROLLING"
        self.phase_timer_s = 0.0
        self.roll_start_xy_mm = (float(self.locked_ball_xy_mm[0]), float(self.locked_ball_xy_mm[1]))
        self.roll_end_xy_mm = (float(new_ball_xy[0]), float(new_ball_xy[1]))
        self.roll_progress = 0.0

        dist = float(np.hypot(self.roll_end_xy_mm[0] - self.roll_start_xy_mm[0], self.roll_end_xy_mm[1] - self.roll_start_xy_mm[1]))
        self.roll_duration_s = float(np.clip(0.75 + dist / 150.0, 0.9, 2.3))

        self.loading_overlay.hide()
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)

        self.lbl_top_banner.setText("⚪ 공 이동 모션 재생 중... (🤖 동시에 로봇팔이 멈춘 공 위치로 이동해 타격 준비 중!)")
        self.lbl_top_banner.show()
        self._update_phase_status_ui()

    def _show_loading_overlay(self, title: str, desc: str, show_sim_btn: bool = False):
        self.lbl_loading_title.setText(title)
        self.lbl_loading_desc.setText(desc)
        self.btn_sim_move.setVisible(show_sim_btn)
        self._reposition_overlays()
        self.loading_overlay.show()
        self.loading_overlay.raise_()

    # ---- 조준 가이드라인 & 어드레스 동기화 ----
    def _set_aim_guide_visible(self, visible: bool):
        if self._aim_line_actor is not None:
            self._aim_line_actor.SetVisibility(bool(visible))
        if self._aim_dots_actor is not None:
            self._aim_dots_actor.SetVisibility(bool(visible))

    def _sync_address_rig_and_guide(self):
        aim_rad = np.deg2rad(self.aim_yaw_deg)
        self.player_rig.place_for_address(self.locked_ball_xy_mm, aim_rad, self._surface_z_mm)
        self.player_rig.apply_pose()

        # 지면 굴곡을 따라가는 노란색 타격 방향 가이드 점선 갱신
        bx, by = self.locked_ball_xy_mm
        fx, fy = float(np.cos(aim_rad)), float(np.sin(aim_rad))
        dists = np.linspace(10.0, 155.0, 14)
        pts = []
        for d in dists:
            gx = float(np.clip(bx + fx * d, -220.0, 220.0))
            gy = float(np.clip(by + fy * d, -220.0, 220.0))
            gz = self._surface_z_mm(gx, gy) + 2.2
            pts.append([gx, gy, gz])
        pts_arr = np.array(pts, dtype=np.float32)

        if self._aim_dots_actor is not None:
            self.play_plotter.remove_actor(self._aim_dots_actor, render=False)
        cloud = pv.PolyData(pts_arr)
        self._aim_dots_actor = self.play_plotter.add_mesh(
            cloud, color="#fde047", point_size=9, render_points_as_spheres=True, name="aim_dots_guide", render=False
        )
        self._set_aim_guide_visible(True)

    # ---- 로비 / 설정 / 플레이 UI 빌드 ----
    def _stop_all_animations(self):
        if hasattr(self, "_logo_idle_timer"):
            self._logo_idle_timer.stop()
        if hasattr(self, "_setup_flip_timer"):
            self._setup_flip_timer.stop()
        if hasattr(self, "_lobby_anim_group") and self._lobby_anim_group is not None:
            try:
                self._lobby_anim_group.stop()
            except Exception:
                pass
        if hasattr(self, "_setup_pop_anim") and self._setup_pop_anim is not None:
            try:
                self._setup_pop_anim.stop()
            except Exception:
                pass

    def apply_window_size(self, w: int, h: int):
        if self.width() == w and self.height() == h:
            return
        self._stop_all_animations()
        self.setFixedSize(w, h)
        QTimer.singleShot(30, self._reposition_overlays)
        if self.stack.currentWidget() is self.lobby_page:
            QTimer.singleShot(30, self._play_lobby_intro_animation)
        elif self.stack.currentWidget() is self.setup_page:
            QTimer.singleShot(30, self._position_setup_character)

    def _load_lobby_pixmap(self, filename: str, target_width: int, cut_outer_bg: bool = True) -> QPixmap:
        path = os.path.join(self.base_dir, filename)
        if not os.path.exists(path):
            return QPixmap()
        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            return QPixmap(path)

        h, w = img.shape[:2]
        scale = target_width / float(max(w, 1))
        new_w, new_h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

        if len(resized.shape) == 3 and resized.shape[2] == 4:
            rgba = np.ascontiguousarray(cv2.cvtColor(resized, cv2.COLOR_BGRA2RGBA))
            return QPixmap.fromImage(QImage(rgba.data, new_w, new_h, new_w * 4, QImage.Format_RGBA8888).copy())

        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        if cut_outer_bg:
            try:
                gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
                bright = (gray >= 232).astype(np.uint8) * 255
                ff_mask = np.zeros((new_h + 2, new_w + 2), dtype=np.uint8)
                seeds = [(x, 0) for x in range(0, new_w, max(1, new_w // 24))] + [
                    (x, new_h - 1) for x in range(0, new_w, max(1, new_w // 24))
                ] + [(0, y) for y in range(0, new_h, max(1, new_h // 24))] + [
                    (new_w - 1, y) for y in range(0, new_h, max(1, new_h // 24))
                ]
                for sx, sy in seeds:
                    if bright[sy, sx] == 255 and ff_mask[sy + 1, sx + 1] == 0:
                        cv2.floodFill(bright, ff_mask, (sx, sy), 128, loDiff=0, hiDiff=0, flags=4 | (255 << 8))
                outer_bg = ff_mask[1:-1, 1:-1] == 255
                bg_ratio = float(np.count_nonzero(outer_bg)) / max(float(new_w * new_h), 1.0)
                if 0.08 <= bg_ratio <= 0.75:
                    alpha = np.full((new_h, new_w, 1), 255, dtype=np.uint8)
                    alpha[outer_bg] = 0
                    rgba = np.ascontiguousarray(np.dstack([rgb, alpha]))
                    return QPixmap.fromImage(QImage(rgba.data, new_w, new_h, new_w * 4, QImage.Format_RGBA8888).copy())
            except Exception:
                pass

        rgb_c = np.ascontiguousarray(rgb)
        return QPixmap.fromImage(QImage(rgb_c.data, new_w, new_h, new_w * 3, QImage.Format_RGB888).copy())

    def _prebake_logo_frames(self, base_pm: QPixmap):
        self._logo_frames = []
        if base_pm.isNull():
            return
        for i in range(24):
            phase = (2.0 * np.pi * i) / 24.0
            tr = QTransform().rotate(2.2 * np.sin(phase)).scale(1.0 + 0.015 * np.cos(phase), 1.0 + 0.015 * np.cos(phase))
            self._logo_frames.append(base_pm.transformed(tr, Qt.SmoothTransformation))

    def _build_lobby_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("lobby_page")
        page.setStyleSheet("""
            QWidget#lobby_page { background-color: #ffffff; }
            QPushButton#btn_practice_main {
                background-color: #16a34a; color: #ffffff; border: none;
                border-radius: 10px; font-size: 18px; font-weight: bold;
            }
            QPushButton#btn_practice_main:hover { background-color: #15803d; }
            QPushButton#btn_gear_main {
                color: #1f2937; background-color: #f3f4f6;
                border: 1px solid #d1d5db; border-radius: 8px; font-size: 20px;
            }
            QPushButton#btn_gear_main:hover { background-color: #e5e7eb; }
        """)

        self.lbl_papa = QLabel(page)
        self.lbl_papa.setStyleSheet("background: transparent;")
        papa_pm = self._load_lobby_pixmap("papa.png", target_width=360, cut_outer_bg=True)
        if not papa_pm.isNull():
            self.lbl_papa.setPixmap(papa_pm)
            self.lbl_papa.setFixedSize(papa_pm.size())
        else:
            self.lbl_papa.setText("papa.png 없음")
            self.lbl_papa.adjustSize()

        self.lbl_logo = QLabel(page)
        self.lbl_logo.setAlignment(Qt.AlignCenter)
        self.lbl_logo.setStyleSheet("background: transparent;")
        self.logo_base_pm = self._load_lobby_pixmap("logo.png", target_width=520, cut_outer_bg=True)
        if not self.logo_base_pm.isNull():
            self._prebake_logo_frames(self.logo_base_pm)
            self.lbl_logo.setPixmap(self.logo_base_pm)
            self.lbl_logo.setFixedSize(self.logo_base_pm.size())
        else:
            self.lbl_logo.setText("청춘을쳐라! 게이트볼!")
            self.lbl_logo.setStyleSheet("color: #111827; font-size: 30px; font-weight: bold;")
            self.lbl_logo.adjustSize()

        self.btn_gear = QPushButton("⚙", page)
        self.btn_gear.setObjectName("btn_gear_main")
        self.btn_gear.setFixedSize(44, 44)
        self.btn_gear.clicked.connect(self.open_settings_dialog)

        self.btn_practice = QPushButton("연습모드", page)
        self.btn_practice.setObjectName("btn_practice_main")
        self.btn_practice.setFixedSize(220, 58)
        self.btn_practice.clicked.connect(self.enter_game_setup_page)

        self._logo_idle_timer = QTimer(page)
        self._logo_idle_timer.setInterval(65)
        self._logo_idle_timer.timeout.connect(self._animate_logo_idle)
        return page

    def _layout_lobby_widgets(self):
        pw, ph = max(self.lobby_page.width(), self.width()), max(self.lobby_page.height(), self.height())
        self.btn_gear.move(pw - self.btn_gear.width() - 20, 18)
        self.btn_practice.move((pw - self.btn_practice.width()) // 2, ph - self.btn_practice.height() - 28)
        papa_x, papa_y = (pw - self.lbl_papa.width()) // 2 - 30, max(120, ph - self.lbl_papa.height() - 86)
        logo_x, logo_y = (pw - self.lbl_logo.width()) // 2, max(36, int(ph * 0.08))
        self.lbl_papa.raise_()
        self.lbl_logo.raise_()
        self.btn_practice.raise_()
        self.btn_gear.raise_()
        return (papa_x, papa_y), (logo_x, logo_y)

    def _play_lobby_intro_animation(self):
        if self._is_closing or self.stack.currentWidget() is not self.lobby_page:
            return
        self._stop_all_animations()
        (papa_tx, papa_ty), (logo_tx, logo_ty) = self._layout_lobby_widgets()
        pw, ph = max(self.lobby_page.width(), self.width()), max(self.lobby_page.height(), self.height())

        papa_start = QPoint(papa_tx, ph + 50)
        self.lbl_papa.move(papa_start)
        anim_papa = QPropertyAnimation(self.lbl_papa, b"pos", self.lobby_page)
        anim_papa.setDuration(460)
        anim_papa.setStartValue(papa_start)
        anim_papa.setEndValue(QPoint(papa_tx, papa_ty))
        anim_papa.setEasingCurve(QEasingCurve.OutBack)

        logo_start = QPoint(pw + 90, logo_ty - 10)
        logo_skid_over = QPoint(logo_tx - 32, logo_ty + 4)
        logo_skid_back = QPoint(logo_tx + 10, logo_ty - 1)
        logo_final = QPoint(logo_tx, logo_ty)
        self.lbl_logo.move(logo_start)

        anim_logo_rush = QPropertyAnimation(self.lbl_logo, b"pos", self.lobby_page)
        anim_logo_rush.setDuration(300)
        anim_logo_rush.setStartValue(logo_start)
        anim_logo_rush.setEndValue(logo_skid_over)
        anim_logo_rush.setEasingCurve(QEasingCurve.OutExpo)

        anim_logo_s1 = QPropertyAnimation(self.lbl_logo, b"pos", self.lobby_page)
        anim_logo_s1.setDuration(95)
        anim_logo_s1.setStartValue(logo_skid_over)
        anim_logo_s1.setEndValue(logo_skid_back)
        anim_logo_s1.setEasingCurve(QEasingCurve.InOutQuad)

        anim_logo_s2 = QPropertyAnimation(self.lbl_logo, b"pos", self.lobby_page)
        anim_logo_s2.setDuration(105)
        anim_logo_s2.setStartValue(logo_skid_back)
        anim_logo_s2.setEndValue(logo_final)
        anim_logo_s2.setEasingCurve(QEasingCurve.OutQuad)

        seq_logo = QSequentialAnimationGroup(self.lobby_page)
        seq_logo.addPause(220)
        seq_logo.addAnimation(anim_logo_rush)
        seq_logo.addAnimation(anim_logo_s1)
        seq_logo.addAnimation(anim_logo_s2)

        group = QParallelAnimationGroup(self.lobby_page)
        group.addAnimation(anim_papa)
        group.addAnimation(seq_logo)
        group.finished.connect(self._start_logo_idle_motion)
        self._lobby_anim_group = group
        group.start()

    def _start_logo_idle_motion(self):
        if not self._is_closing and self.stack.currentWidget() is self.lobby_page:
            self._logo_frame_idx = 0
            self._logo_idle_timer.start()

    def _animate_logo_idle(self):
        if self._is_closing or self.stack.currentWidget() is not self.lobby_page or not self._logo_frames:
            return
        self.lbl_logo.setPixmap(self._logo_frames[self._logo_frame_idx % len(self._logo_frames)])
        self._logo_frame_idx += 1

    def open_settings_dialog(self):
        dlg = SettingsDialog(self.res_text, self.music_volume, self)
        if dlg.exec_() == QDialog.Accepted:
            res_str, w, h, new_vol = dlg.selected_settings()
            self.res_text = res_str
            self.apply_window_size(w, h)
            self._apply_new_volume(new_vol)
            self._save_user_settings()

    def _build_game_setup_page(self) -> QWidget:
        page = QWidget()
        root = QHBoxLayout(page)

        left = QVBoxLayout()
        cam_top_bar = QHBoxLayout()
        self.lbl_cam_mode_hdr = QLabel("현재 화면: C270 웹캠 (좌상->우상->우하->좌하 4점 클릭)")
        self.lbl_cam_mode_hdr.setStyleSheet("font-weight: bold;")
        self.btn_toggle_cam_mode = QPushButton("화면 전환: 리얼센스 뎁스(단차 강조) 보기")
        self.btn_toggle_cam_mode.clicked.connect(self.toggle_calib_mode)
        cam_top_bar.addWidget(self.lbl_cam_mode_hdr)
        cam_top_bar.addStretch()
        cam_top_bar.addWidget(self.btn_toggle_cam_mode)

        self.lbl_setup_cam = QLabel("카메라 화면 준비 중...")
        self.lbl_setup_cam.setAlignment(Qt.AlignCenter)
        self.lbl_setup_cam.setFixedSize(640, 360)
        self.lbl_setup_cam.setStyleSheet("background-color: #1b1b1b; color: #dddddd;")
        self.lbl_setup_cam.mousePressEvent = self._on_setup_cam_click

        self.lbl_detect_info = QLabel("탐지 상태: 대기 중")
        self.lbl_detect_info.setStyleSheet("padding: 6px; border: 1px solid #888;")

        left.addLayout(cam_top_bar)
        left.addWidget(self.lbl_setup_cam)
        left.addWidget(self.lbl_detect_info)
        left.addStretch()

        right = QFrame()
        right.setMinimumWidth(460)
        r_layout = QVBoxLayout(right)

        top_nav = QHBoxLayout()
        btn_back = QPushButton("← 시작화면")
        btn_back.clicked.connect(self._back_to_lobby)
        btn_gear_setup = QPushButton("⚙ 설정")
        btn_gear_setup.clicked.connect(self.open_settings_dialog)
        btn_reset_pts = QPushButton("현재 화면 모서리 초기화")
        btn_reset_pts.clicked.connect(self.reset_corners)
        top_nav.addWidget(btn_back)
        top_nav.addWidget(btn_gear_setup)
        top_nav.addStretch()
        top_nav.addWidget(btn_reset_pts)

        lbl_page_title = QLabel("게임설정 (초기 위치에서 게이트·중앙막대·공 인식 후 게임 시작!)")
        lbl_page_title.setAlignment(Qt.AlignCenter)
        lbl_page_title.setStyleSheet("font-size: 15px; font-weight: bold; padding: 3px;")

        step1_box = QFrame()
        step1_box.setStyleSheet("border: 1px solid #999; padding: 6px;")
        s1_layout = QVBoxLayout(step1_box)
        s1_layout.setContentsMargins(6, 4, 6, 4)
        s1_layout.addWidget(QLabel("1단계: 로봇암 초기 자세에서 맨바닥 영점 저장 후 잔디 굴곡 추출"))
        s1_btns = QHBoxLayout()
        btn_zero = QPushButton("빈 바닥 영점 (Depth)")
        btn_zero.clicked.connect(self.save_floor_zero)
        btn_terrain = QPushButton("맵 굴곡 렌더링 추출")
        btn_terrain.clicked.connect(self.extract_terrain_only)
        s1_btns.addWidget(btn_zero)
        s1_btns.addWidget(btn_terrain)
        s1_layout.addLayout(s1_btns)

        step2_box = QFrame()
        step2_box.setStyleSheet("border: 1px solid #999; padding: 6px;")
        s2_layout = QVBoxLayout(step2_box)
        s2_layout.setContentsMargins(6, 4, 6, 4)
        s2_layout.addWidget(QLabel("2단계: 게이트(1빨·2주·3파) + 중앙막대 + 초기 공 위치 확인 후 확정"))
        s2_btns = QHBoxLayout()
        self.btn_lock_gates = QPushButton("기물 위치 확정")
        self.btn_lock_gates.setStyleSheet("background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 5px;")
        self.btn_lock_gates.clicked.connect(self.confirm_gate_positions)

        self.btn_unlock_gates = QPushButton("확정 해제 (재배치)")
        self.btn_unlock_gates.setEnabled(False)
        self.btn_unlock_gates.clicked.connect(self.unlock_gate_positions)

        s2_btns.addWidget(self.btn_lock_gates, stretch=2)
        s2_btns.addWidget(self.btn_unlock_gates, stretch=1)
        s2_layout.addLayout(s2_btns)

        self.lbl_setup_status = QLabel(
            "안내: 로봇암이 화면을 가리지 않는 초기 자세에서 게이트와 흰색 공이 잘 잡히면 '게임 시작!'을 누르세요."
        )
        self.lbl_setup_status.setWordWrap(True)
        self.lbl_setup_status.setStyleSheet("padding: 6px; border: 1px solid #aaa; font-weight: bold;")

        self.setup_viewer_wrap = QFrame()
        self.setup_viewer_wrap.installEventFilter(self)
        sv_layout = QVBoxLayout(self.setup_viewer_wrap)
        sv_layout.setContentsMargins(0, 0, 0, 0)

        self.setup_plotter = GameQtInteractor(self.setup_viewer_wrap)
        self.setup_plotter.set_background("#1f242d")
        self.setup_plotter.show_axes()
        sv_layout.addWidget(self.setup_plotter.interactor)

        self.btn_setup_view_lock = self._create_viewer_lock_button(self.setup_viewer_wrap, self.toggle_setup_view_lock)

        self.btn_start_play = QPushButton("게임 시작! (공·게이트 위치 고정 & 로봇암 출발)")
        self.btn_start_play.setFixedHeight(46)
        self.btn_start_play.setStyleSheet("background-color: #16a34a; color: #ffffff; font-size: 16px; font-weight: bold;")
        self.btn_start_play.clicked.connect(self.enter_game_play_page)

        r_layout.addLayout(top_nav)
        r_layout.addWidget(lbl_page_title)
        r_layout.addWidget(step1_box)
        r_layout.addWidget(step2_box)
        r_layout.addWidget(self.lbl_setup_status)
        r_layout.addWidget(self.setup_viewer_wrap, stretch=1)
        r_layout.addWidget(self.btn_start_play)

        root.addLayout(left)
        root.addWidget(right, stretch=1)

        self.papa2_pm = self._load_lobby_pixmap("papa2.png", target_width=200, cut_outer_bg=True)
        self.papa3_pm = self._load_lobby_pixmap("papa3.png", target_width=200, cut_outer_bg=True)

        self.lbl_setup_char = QLabel(page)
        self.lbl_setup_char.setStyleSheet("background: transparent;")
        self._apply_setup_character_pixmap(self.papa2_pm, scale_x=1.0)

        self._setup_flip_timer = QTimer(page)
        self._setup_flip_timer.setInterval(25)
        self._setup_flip_timer.timeout.connect(self._step_setup_char_flip)
        return page

    def _make_hold_btn(self, label: str, act_name: str) -> QPushButton:
        b = QPushButton(label)
        b.setFixedHeight(32)
        b.setFocusPolicy(Qt.NoFocus)
        b.setStyleSheet(
            "QPushButton { background-color: #dbeafe; color: #1e3a8a; font-weight: bold; border: 1px solid #93c5fd; border-radius: 4px; padding: 0 8px; }"
            "QPushButton:pressed { background-color: #2563eb; color: #ffffff; }"
        )
        b.pressed.connect(lambda a=act_name: self._held_actions.add(a))
        b.released.connect(lambda a=act_name: self._held_actions.discard(a))
        return b

    def _build_game_play_page(self) -> QWidget:
        page = QWidget()
        page.setFocusPolicy(Qt.StrongFocus)
        root = QHBoxLayout(page)

        # ---- 좌측 상태/웹캠 모니터 패널 ----
        left = QVBoxLayout()
        self.lbl_play_cam_hdr = QLabel("C270 웹캠 모니터 [현재: OpenCV 대기 · 위치 고정됨]")
        self.lbl_play_cam_hdr.setStyleSheet("font-weight: bold;")
        self.lbl_play_cam = QLabel("웹캠 대기 중...")
        self.lbl_play_cam.setAlignment(Qt.AlignCenter)
        self.lbl_play_cam.setFixedSize(440, 248)
        self.lbl_play_cam.setStyleSheet("background-color: #1b1b1b; color: #dddddd;")

        # 게이트볼 점수 및 관문 보드
        rule_box = QFrame()
        rule_box.setStyleSheet("background-color: #111827; color: #f9fafb; border-radius: 6px; padding: 6px;")
        rb_layout = QVBoxLayout(rule_box)
        rb_layout.setContentsMargins(8, 6, 8, 6)

        score_row = QHBoxLayout()
        self.lbl_score_title = QLabel("점수: 0 / 5점 (0타) | 목표: 제1게이트(빨강)")
        self.lbl_score_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #fde047;")
        btn_reset_round = QPushButton("처음부터")
        btn_reset_round.setFixedWidth(80)
        btn_reset_round.setFocusPolicy(Qt.NoFocus)
        btn_reset_round.setStyleSheet(
            "background-color: #374151; color: #ffffff; border: 1px solid #6b7280; border-radius: 4px; padding: 3px;"
        )
        btn_reset_round.clicked.connect(self.reset_game_progress)
        score_row.addWidget(self.lbl_score_title, stretch=1)
        score_row.addWidget(btn_reset_round)

        self.lbl_stage_steps = QLabel("[👉] G1(빨강) → [ ] G2(주황) → [ ] G3(파랑) → [ ] 중앙막대(노랑)")
        self.lbl_stage_steps.setStyleSheet("font-size: 12px; color: #e5e7eb;")
        rb_layout.addLayout(score_row)
        rb_layout.addWidget(self.lbl_stage_steps)

        # 시나리오 진행 단계 표시 박스
        self.lbl_scenario_step = QLabel("진행 단계: 대기 중")
        self.lbl_scenario_step.setWordWrap(True)
        self.lbl_scenario_step.setStyleSheet(
            "font-size: 12px; font-weight: bold; padding: 7px; background-color: #fefce8; color: #854d0e; border: 1px solid #fde047; border-radius: 5px;"
        )

        # 타격 시점 조작 안내 & 마우스 보조 패드
        ctrl_frame = QFrame()
        ctrl_frame.setStyleSheet("background-color: #eff6ff; border: 1px solid #93c5fd; border-radius: 5px; padding: 5px;")
        cf_layout = QVBoxLayout(ctrl_frame)
        cf_layout.setContentsMargins(6, 4, 6, 4)

        self.lbl_papa_ctrl = QLabel("조준각: 45° | 시점오프셋: 0°\n[A / D]: 칠 방향 설정  ·  [◀ / ▶]: 시점 회전  ·  [S / ㄴ]: 스윙!")
        self.lbl_papa_ctrl.setStyleSheet("font-size: 12px; font-weight: bold; color: #1e3a8a; border: none;")
        cf_layout.addWidget(self.lbl_papa_ctrl)

        pad_row1 = QHBoxLayout()
        pad_row1.addWidget(self._make_hold_btn("🎯 좌조준(A)", "aim_l"))
        pad_row1.addWidget(self._make_hold_btn("🎯 우조준(D)", "aim_r"))
        pad_row1.addWidget(self._make_hold_btn("🎥 시점◀", "cam_l"))
        pad_row1.addWidget(self._make_hold_btn("🎥 시점▶", "cam_r"))
        cf_layout.addLayout(pad_row1)

        btn_swing_now = QPushButton("🏏 스윙 타격! (키보드 'S' 또는 'ㄴ')")
        btn_swing_now.setFixedHeight(36)
        btn_swing_now.setFocusPolicy(Qt.NoFocus)
        btn_swing_now.setStyleSheet(
            "QPushButton { background-color: #dc2626; color: #ffffff; font-size: 13px; font-weight: bold; border-radius: 5px; }"
            "QPushButton:hover { background-color: #b91c1c; }"
        )
        btn_swing_now.clicked.connect(self._trigger_player_shot)
        cf_layout.addWidget(btn_swing_now)

        self.lbl_play_coord = QLabel("고정 공 좌표: (-120.0, -120.0)mm")
        self.lbl_play_coord.setStyleSheet("font-size: 12px; font-weight: bold; padding: 5px; border: 1px solid #888;")

        self.lbl_gate_status = QLabel("고정 기물: 대기 중")
        self.lbl_gate_status.setWordWrap(True)
        self.lbl_gate_status.setStyleSheet("padding: 5px; border: 1px solid #888; font-size: 11px;")

        play_bottom_nav = QHBoxLayout()
        btn_back_setup = QPushButton("← 게임설정으로 돌아가기")
        btn_back_setup.setFocusPolicy(Qt.NoFocus)
        btn_back_setup.clicked.connect(self.enter_game_setup_page)
        btn_gear_play = QPushButton("⚙ 설정")
        btn_gear_play.setFixedWidth(85)
        btn_gear_play.setFocusPolicy(Qt.NoFocus)
        btn_gear_play.clicked.connect(self.open_settings_dialog)
        play_bottom_nav.addWidget(btn_back_setup, stretch=1)
        play_bottom_nav.addWidget(btn_gear_play)

        left.addWidget(self.lbl_play_cam_hdr)
        left.addWidget(self.lbl_play_cam)
        left.addWidget(rule_box)
        left.addWidget(self.lbl_scenario_step)
        left.addWidget(ctrl_frame)
        left.addWidget(self.lbl_play_coord)
        left.addWidget(self.lbl_gate_status)
        left.addStretch()
        left.addLayout(play_bottom_nav)

        # ---- 우측 메인 3D 골프 뷰어 + 반투명 로딩창 오버레이 ----
        right = QVBoxLayout()
        self.lbl_play_view_title = QLabel("3D 게이트볼 뷰어 [시나리오 모드]")
        self.lbl_play_view_title.setStyleSheet("font-size: 15px; font-weight: bold;")

        self.play_viewer_wrap = QFrame()
        self.play_viewer_wrap.installEventFilter(self)
        pv_layout = QVBoxLayout(self.play_viewer_wrap)
        pv_layout.setContentsMargins(0, 0, 0, 0)

        self.play_plotter = GameQtInteractor(self.play_viewer_wrap)
        # 업로드 사진처럼 맑은 하늘색/코스 분위기가 느껴지는 그라데이션 배경 적용
        self.play_plotter.set_background("#1e293b", top="#38bdf8")
        self.play_plotter.show_axes()
        self.play_plotter.interactor.setFocusPolicy(Qt.ClickFocus)
        try:
            iren = self.play_plotter.iren.interactor
            for vtk_ev in ("KeyPressEvent", "KeyReleaseEvent", "CharEvent"):
                iren.RemoveObservers(vtk_ev)
                if iren.GetInteractorStyle() is not None:
                    iren.GetInteractorStyle().RemoveObservers(vtk_ev)
        except Exception:
            pass
        pv_layout.addWidget(self.play_plotter.interactor)

        # 상단 HUD 안내 배너 (타격시점 / 공 굴러가기 중 안내)
        self.lbl_top_banner = QLabel("", self.play_viewer_wrap)
        self.lbl_top_banner.setAlignment(Qt.AlignCenter)
        self.lbl_top_banner.setWordWrap(True)
        self.lbl_top_banner.setStyleSheet(
            "background-color: rgba(15, 23, 42, 215); color: #fef08a; font-size: 13px; font-weight: bold; "
            "border: 1px solid #facc15; border-radius: 8px; padding: 7px 12px;"
        )
        self.lbl_top_banner.hide()

        # 중앙 로딩창 오버레이 (2번 로봇암 이동 / 5번 스윙 0.5초 후 공 정지 탐색 시 표시!)
        self.loading_overlay = QFrame(self.play_viewer_wrap)
        self.loading_overlay.setStyleSheet(
            "QFrame { background-color: rgba(17, 24, 39, 238); border: 2px solid #38bdf8; border-radius: 14px; }"
        )
        lo_layout = QVBoxLayout(self.loading_overlay)
        lo_layout.setContentsMargins(18, 16, 18, 16)

        self.lbl_loading_title = QLabel("🤖 로봇암이 공을 치기 위해 이동 중이에요!", self.loading_overlay)
        self.lbl_loading_title.setAlignment(Qt.AlignCenter)
        self.lbl_loading_title.setStyleSheet("color: #38bdf8; font-size: 17px; font-weight: bold; border: none;")

        self.lbl_loading_desc = QLabel("", self.loading_overlay)
        self.lbl_loading_desc.setAlignment(Qt.AlignCenter)
        self.lbl_loading_desc.setWordWrap(True)
        self.lbl_loading_desc.setStyleSheet("color: #f3f4f6; font-size: 13px; border: none;")

        self.btn_sim_move = QPushButton("⚡ [카메라 없이 가상 테스트 시 클릭: 조준 방향으로 공 굴리기 (Enter)]", self.loading_overlay)
        self.btn_sim_move.setFocusPolicy(Qt.NoFocus)
        self.btn_sim_move.setFixedHeight(34)
        self.btn_sim_move.setStyleSheet(
            "QPushButton { background-color: #2563eb; color: #ffffff; font-weight: bold; border-radius: 6px; border: none; padding: 4px 10px; }"
            "QPushButton:hover { background-color: #1d4ed8; }"
        )
        self.btn_sim_move.clicked.connect(self._simulate_manual_ball_move)

        lo_layout.addWidget(self.lbl_loading_title)
        lo_layout.addSpacing(6)
        lo_layout.addWidget(self.lbl_loading_desc, stretch=1)
        lo_layout.addWidget(self.btn_sim_move)
        self.loading_overlay.hide()

        right.addWidget(self.lbl_play_view_title)
        right.addWidget(self.play_viewer_wrap, stretch=1)

        root.addLayout(left)
        root.addLayout(right, stretch=1)
        return page

    def _update_phase_status_ui(self):
        bx, by = self.locked_ball_xy_mm
        bz = self._surface_z_mm(bx, by) + self.ball_radius
        zoom_pct = int(round((1.0 / max(self.cam_zoom_scale, 0.1)) * 100))
        self.lbl_play_coord.setText(f"뷰어 고정 공 좌표: ({bx:.1f}, {by:.1f}, {bz:.1f})mm  |  카메라 줌: {zoom_pct}%")
        self.lbl_papa_ctrl.setText(
            f"타격 조준각: {self.aim_yaw_deg:.0f}°  |  시점 회전: {self.cam_orbit_offset_deg:+.0f}°\n"
            "[A/D]: 칠 방향  ·  [◀/▶]: 시점회전  ·  [▲/▼·휠]: 확대/축소  ·  [S/ㄴ]: 스윙!"
        )

        phase_desc = {
            "ROBOT_APPROACH": "② 로봇암이 공 위치로 이동 중 (OpenCV OFF · 공 위치 고정)",
            "AIMING": "③ 타격 시점 완료! A/D로 방향 조준, 좌우키/휠로 시점 조절 후 'ㄴ'(S)으로 스윙하세요.",
            "SWINGING": "④ Papa64 & 로봇팔 스윙 타격 동작 수행 중!",
            "POST_SWING_WAIT": "④ 스윙 완료! (0.5초 후 로봇팔 초기화 및 공 탐색 로딩 전환)",
            "WAIT_SETTLE": "⑤ [OpenCV 가동 중!] 손으로 공을 원하는 위치로 옮기고 손을 떼어 정지시키세요.",
            "BALL_ROLLING": "⑥ 이전 위치 → 멈춘 위치 공 굴러가기 재생 중 (로봇팔 다음 타격 이동 준비)",
            "GAME_CLEAR": "🎉 모든 게이트 통과 및 중앙 노란 막대 터치 완주 성공!",
        }
        self.lbl_scenario_step.setText(phase_desc.get(self.turn_phase, self.turn_phase))

        opencv_active = self.turn_phase == "WAIT_SETTLE"
        self.lbl_play_cam_hdr.setText(
            "C270 웹캠 [🟢 OpenCV 공 정지 탐색 가동 중!]" if opencv_active else "C270 웹캠 [🔒 OpenCV 꺼짐 · 뷰어 좌표 고정]"
        )

    # ---- 게이트볼 규칙 판정 ----
    def reset_game_progress(self):
        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0
        self._ball_streak = 0
        self._held_actions.clear()
        self._update_rule_board_ui()
        self._update_target_highlight_ring(render_now=False)
        self._enter_phase_robot_approach()

    def _update_rule_board_ui(self):
        c1 = "✅" if self.next_target_stage > 1 else ("👉" if self.next_target_stage == 1 else " ")
        c2 = "✅" if self.next_target_stage > 2 else ("👉" if self.next_target_stage == 2 else " ")
        c3 = "✅" if self.next_target_stage > 3 else ("👉" if self.next_target_stage == 3 else " ")
        c4 = "✅" if self.next_target_stage > 4 else ("👉" if self.next_target_stage == 4 else " ")

        if self.next_target_stage == 1:
            t_str = "목표: 제1게이트(빨강)"
        elif self.next_target_stage == 2:
            t_str = "목표: 제2게이트(주황)"
        elif self.next_target_stage == 3:
            t_str = "목표: 제3게이트(파랑)"
        elif self.next_target_stage == 4:
            t_str = "목표: 중앙 노란 막대!"
        else:
            t_str = "🎉 5점 만점 완주!"

        self.lbl_score_title.setText(f"점수: {self.score}/5점 ({self.stroke_count}타) | {t_str}")
        self.lbl_stage_steps.setText(f"[{c1}] G1(빨강) → [{c2}] G2(주황) → [{c3}] G3(파랑) → [{c4}] 중앙막대(노랑)")

    def _check_gateball_segment(self, p0_xy, p1_xy):
        """공이 굴러가는 애니메이션 도중 게이트 통과 및 중앙 막대 충돌을 순차 판정"""
        if self.next_target_stage > 4:
            return
        px, py = p0_xy
        bx, by = p1_xy
        step_dist = float(np.hypot(bx - px, by - py))

        # 한 번의 긴 샷으로 게이트 통과 후 연달아 골폴까지 맞출 수도 있으므로 최대 2회 연쇄 체크
        for _ in range(2):
            if self.next_target_stage in (1, 2, 3):
                gid = self.next_target_stage
                if gid not in self.locked_gates_pose_mm:
                    break
                gx, gy, yaw_deg = self.locked_gates_pose_mm[gid]
                yaw_rad = np.deg2rad(yaw_deg)
                ux, uy = float(np.cos(yaw_rad)), float(np.sin(yaw_rad))
                nx, ny = -uy, ux

                u0 = (px - gx) * ux + (py - gy) * uy
                n0 = (px - gx) * nx + (py - gy) * ny
                u1 = (bx - gx) * ux + (by - gy) * uy
                n1 = (bx - gx) * nx + (by - gy) * ny

                passed = False
                if (n0 * n1 <= 0.0) and (abs(n0) > 0.2 or abs(n1) > 0.2):
                    t = abs(n0) / max(abs(n0) + abs(n1), 1e-6)
                    if abs(u0 + t * (u1 - u0)) <= 20.5:
                        passed = True
                if not passed and abs(u1) <= 18.0 and abs(n1) <= 6.5:
                    passed = True

                if passed:
                    self.score += 1
                    self.next_target_stage += 1
                    self._update_rule_board_ui()
                    self._update_target_highlight_ring(render_now=False)
                else:
                    break

            elif self.next_target_stage == 4:
                pole_x, pole_y = self.locked_pole_xy_mm
                if step_dist > 1e-4:
                    vx, vy = bx - px, by - py
                    t = np.clip(((pole_x - px) * vx + (pole_y - py) * vy) / (vx * vx + vy * vy), 0.0, 1.0)
                    dist_mm = float(np.hypot(pole_x - (px + t * vx), pole_y - (py + t * vy)))
                else:
                    dist_mm = float(np.hypot(pole_x - bx, pole_y - by))

                if dist_mm <= self.pole_hit_radius_mm:
                    self.score += 2
                    self.next_target_stage = 5
                    self._update_rule_board_ui()
                    self._update_target_highlight_ring(render_now=False)
                break

    # ---- 화면 전환 및 기물/초기 공 확정 ----
    def toggle_calib_mode(self):
        if self.calib_mode == "webcam":
            self.calib_mode = "depth"
            self.lbl_cam_mode_hdr.setText("현재 화면: 리얼센스 Depth 단차 강조 (초록/노랑 잔디 모서리 4점 클릭)")
            self.btn_toggle_cam_mode.setText("화면 전환: C270 웹캠 보기")
        else:
            self.calib_mode = "webcam"
            self.lbl_cam_mode_hdr.setText("현재 화면: C270 웹캠 (좌상->우상->우하->좌하 4점 클릭)")
            self.btn_toggle_cam_mode.setText("화면 전환: 리얼센스 뎁스(단차 강조) 보기")

    def _apply_setup_character_pixmap(self, base_pm: QPixmap, scale_x: float = 1.0):
        if base_pm.isNull():
            self.lbl_setup_char.setText("papa2/papa3 없음")
            self.lbl_setup_char.adjustSize()
            return
        sx = max(0.05, abs(float(scale_x)))
        transformed = base_pm.transformed(
            QTransform().scale(sx, 1.0), Qt.FastTransformation if sx < 0.35 else Qt.SmoothTransformation
        )
        self.lbl_setup_char.setPixmap(transformed)
        self.lbl_setup_char.resize(transformed.size())

    def _setup_char_anchor_pos(self) -> QPoint:
        ph = max(self.setup_page.height(), self.height())
        return QPoint(max(12, 28 + (200 - self.lbl_setup_char.width()) // 2), max(12, ph - self.lbl_setup_char.height() - 18))

    def _position_setup_character(self):
        if not self._is_closing:
            self.lbl_setup_char.move(self._setup_char_anchor_pos())
            self.lbl_setup_char.raise_()

    def _play_setup_char_pop(self):
        if self._is_closing or self.stack.currentWidget() is not self.setup_page:
            return
        self._stop_all_animations()
        self._setup_char_stage = "papa2" if not (self.terrain_ready and self.gates_locked) else "papa3"
        init_pm = self.papa3_pm if self._setup_char_stage == "papa3" else self.papa2_pm
        self._apply_setup_character_pixmap(init_pm, scale_x=1.0)
        target_pos = self._setup_char_anchor_pos()
        start_pos = QPoint(target_pos.x(), max(self.setup_page.height(), self.height()) + 40)
        self.lbl_setup_char.move(start_pos)
        self.lbl_setup_char.raise_()

        anim = QPropertyAnimation(self.lbl_setup_char, b"pos", self.setup_page)
        anim.setDuration(480)
        anim.setStartValue(start_pos)
        anim.setEndValue(target_pos)
        anim.setEasingCurve(QEasingCurve.OutBack)
        self._setup_pop_anim = anim
        anim.start()

    def _trigger_setup_char_flip_to_papa3(self):
        if self._setup_char_stage == "papa3" and not self._setup_flip_timer.isActive():
            return
        self._flip_progress = 0.0
        self._flip_target_stage = "papa3"
        self._setup_flip_timer.start()

    def _step_setup_char_flip(self):
        if self._is_closing or self.stack.currentWidget() is not self.setup_page:
            self._setup_flip_timer.stop()
            return
        self._flip_progress += 0.08
        if self._flip_progress < 0.5:
            scale_x = 1.0 - 0.95 * (self._flip_progress / 0.5)
            cur_pm = self.papa2_pm if self._setup_char_stage == "papa2" else self.papa3_pm
            self._apply_setup_character_pixmap(cur_pm, scale_x=scale_x)
        else:
            self._setup_char_stage = self._flip_target_stage
            scale_x = 0.05 + 0.95 * min(1.0, (self._flip_progress - 0.5) / 0.5)
            next_pm = self.papa3_pm if self._flip_target_stage == "papa3" else self.papa2_pm
            self._apply_setup_character_pixmap(next_pm, scale_x=scale_x)
        self._position_setup_character()
        if self._flip_progress >= 1.0:
            self._setup_flip_timer.stop()
            final_pm = self.papa3_pm if self._flip_target_stage == "papa3" else self.papa2_pm
            self._apply_setup_character_pixmap(final_pm, scale_x=1.0)
            self._position_setup_character()

    def _back_to_lobby(self):
        if self._is_transitioning:
            return
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()
        self.stack.setCurrentWidget(self.lobby_page)
        self._is_transitioning = False
        QTimer.singleShot(20, self._play_lobby_intro_animation)

    def enter_game_setup_page(self):
        if self._is_transitioning:
            return
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()
        self.stack.setCurrentWidget(self.setup_page)
        self._is_transitioning = False
        QTimer.singleShot(20, self._reposition_overlays)
        QTimer.singleShot(20, self._play_setup_char_pop)

    def enter_game_play_page(self):
        """1단계 -> 2단계 시작: 게임시작! 클릭 시 현재(또는 직전 유효) 인식된 공 위치와 게이트 위치를 고정"""
        if self._is_transitioning:
            return
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()

        if not self.terrain_ready or self._terrain_mesh is None:
            self._run_terrain_extraction(show_in_setup=False)

        if not self.gates_locked and (self.gates_pose_mm or self.goal_pole_detected):
            self._lock_current_gates()
            self._update_gate_lock_ui(locked=True)

        # 설정 화면에서 한 번이라도 공을 본 적이 있으면 무조건 실제 공 좌표로 고정!
        if self.ball_found:
            self.locked_ball_xy_mm = (float(self.ball_xy_mm[0]), float(self.ball_xy_mm[1]))
        elif self.ever_ball_found:
            self.locked_ball_xy_mm = (float(self.last_valid_ball_xy_mm[0]), float(self.last_valid_ball_xy_mm[1]))
        else:
            self.locked_ball_xy_mm = (-120.0, -120.0)

        self.cam_zoom_scale = 1.0
        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0
        self._update_rule_board_ui()

        self._play_scene_built = False
        self.stack.setCurrentWidget(self.play_page)
        self._is_transitioning = False
        self.activateWindow()
        self.play_page.setFocus()

        def _init_play():
            self._reposition_overlays()
            self._rebuild_play_scene()
            self._enter_phase_robot_approach()

        QTimer.singleShot(30, _init_play)

    def _update_gate_lock_ui(self, locked: bool):
        self.gates_locked = locked
        if locked:
            self.btn_lock_gates.setText(f"기물 확정 완료 (게이트 {len(self.locked_gates_pose_mm)}/3 · 중앙막대 고정)")
            self.btn_lock_gates.setStyleSheet("background-color: #15803d; color: #ffffff; font-weight: bold; padding: 5px;")
            self.btn_lock_gates.setEnabled(False)
            self.btn_unlock_gates.setEnabled(True)
        else:
            self.btn_lock_gates.setText("기물 위치 확정")
            self.btn_lock_gates.setStyleSheet("background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 5px;")
            self.btn_lock_gates.setEnabled(True)
            self.btn_unlock_gates.setEnabled(False)

    def confirm_gate_positions(self):
        if len(self.pts) < 4:
            self.lbl_setup_status.setText("먼저 C270 웹캠 모서리 4점을 지정해 주세요!")
            return
        if not self.gates_pose_mm:
            self.lbl_setup_status.setText("인식된 게이트가 없습니다! 빨강(G1)·주황(G2)·파랑(G3) 게이트를 올려주세요.")
            return

        self._lock_current_gates()
        self._update_gate_lock_ui(locked=True)
        self._play_scene_built = False
        self._render_setup_preview()

        cnt = len(self.locked_gates_pose_mm)
        pole_note = "실측위치" if self.locked_pole_px is not None else "맵정중앙(0,0)"
        if cnt >= 3 and self.terrain_ready:
            self._trigger_setup_char_flip_to_papa3()
            self.lbl_setup_status.setText(f"게이트 {cnt}/3개 및 중앙막대({pole_note}) 확정 완료! 공을 놓고 '게임 시작!'을 누르세요.")
        else:
            self.lbl_setup_status.setText(f"게이트 {cnt}/3개 · 중앙막대({pole_note}) 확정됨.")

    def unlock_gate_positions(self):
        self._update_gate_lock_ui(locked=False)
        self.locked_gates_pose_mm = {}
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = None
        self._locked_gate_exclude = None
        self._play_scene_built = False
        self._render_setup_preview()
        self.lbl_setup_status.setText("기물 확정이 해제되었습니다. 재배치 후 다시 확정하세요.")

    def reset_corners(self):
        if self.calib_mode == "webcam":
            self.pts = []
            self.unlock_gate_positions()
            if os.path.exists(self.corners_path):
                try:
                    os.remove(self.corners_path)
                except Exception:
                    pass
            self.lbl_setup_status.setText("C270 웹캠 모서리 4점이 초기화되었습니다.")
        else:
            self.depth_pts = []
            self.floor_mm = None
            for p in (self.depth_corners_path, self.floor_path):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except Exception:
                        pass
            self.lbl_setup_status.setText("리얼센스 Depth 모서리 및 바닥 영점이 초기화되었습니다.")

    def _on_setup_cam_click(self, event):
        if self.calib_mode == "webcam":
            if len(self.pts) >= 4:
                return
            ref_bgr = self.cam.latest_bgr if self.cam.latest_bgr is not None else self._dummy_bgr
            h, w = ref_bgr.shape[:2]
            self.pts.append([int(event.pos().x() * (w / 640.0)), int(event.pos().y() * (h / 360.0))])
            if len(self.pts) == 4:
                np.save(self.corners_path, np.array(self.pts, dtype=np.float32))
                self.lbl_setup_status.setText("웹캠 4점 완료! 뎁스 4점 및 굴곡 추출 후 게이트를 확정하세요.")
        else:
            if len(self.depth_pts) >= 4:
                return
            ref_d = self.cam.latest_depth if self.cam.latest_depth is not None else self._dummy_depth
            dh, dw = ref_d.shape[:2]
            self.depth_pts.append([int(event.pos().x() * (dw / 640.0)), int(event.pos().y() * (dh / 360.0))])
            if len(self.depth_pts) == 4:
                np.save(self.depth_corners_path, np.array(self.depth_pts, dtype=np.float32))
                self.lbl_setup_status.setText("뎁스 4점 완료! 1단계 영점/굴곡 추출 후 2단계 기물 확정을 누르세요.")

    # ---- 비전 처리 & 지형 추출 ----
    def _build_dummy_frame(self):
        bgr = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
        cv2.rectangle(bgr, (140, 60), (500, 420), (200, 200, 200), 2)
        cv2.rectangle(bgr, (195, 290), (235, 296), (35, 35, 220), -1)
        cv2.rectangle(bgr, (220, 130), (260, 136), (0, 115, 255), -1)
        cv2.rectangle(bgr, (400, 220), (406, 260), (220, 75, 25), -1)
        cv2.circle(bgr, (320, 240), 6, (0, 225, 255), -1)
        cv2.circle(bgr, (215, 350), 5, (250, 250, 250), -1)
        yy, xx = np.ogrid[:480, :640]
        depth = (720.0 - 18.0 * np.exp(-((xx - 320) ** 2 + (yy - 240) ** 2) / (2 * 70.0 ** 2))).astype(np.float32)
        return bgr, depth

    def _depth_to_colormap_bgr(self, depth_arr: np.ndarray) -> np.ndarray:
        h, w = depth_arr.shape[:2]
        valid = (depth_arr > 200.0) & (depth_arr < 1500.0)
        roi = depth_arr[h // 4 : (3 * h) // 4, w // 8 : (5 * w) // 8]
        roi_valid = (roi > 200.0) & (roi < 1500.0)
        med = float(np.median(roi[roi_valid])) if np.any(roi_valid) else (float(np.median(depth_arr[valid])) if np.any(valid) else 700.0)
        center = med if self._disp_d_center is None else (0.92 * self._disp_d_center + 0.08 * med)
        self._disp_d_center = center

        vmin, vmax = center - 35.0, center + 18.0
        smooth_d = cv2.GaussianBlur(np.clip(depth_arr, vmin, vmax), (5, 5), 0)
        cmap = cv2.applyColorMap(((vmax - smooth_d) / (vmax - vmin) * 255.0).astype(np.uint8), cv2.COLORMAP_TURBO)
        grad = cv2.magnitude(cv2.Sobel(smooth_d, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(smooth_d, cv2.CV_32F, 0, 1, ksize=3))
        edge_mask = (grad > 5.5) & valid
        cmap[edge_mask] = (0.45 * cmap[edge_mask].astype(np.float32) + 0.55 * 255.0).astype(np.uint8)
        cmap[~valid] = (25, 25, 25)
        return cmap

    def _contour_to_pose_mm(self, cnt):
        m = cv2.moments(cnt)
        if m["m00"] <= 0:
            return None
        cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
        x_mm = (cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)
        y_mm = (self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm
        rect = cv2.minAreaRect(cnt)
        (w_px, h_px), angle_deg = rect[1], rect[2]
        if w_px < h_px:
            angle_deg += 90.0
        return (float(x_mm), float(y_mm), -float(angle_deg)), (float(cx), float(cy)), cv2.boxPoints(rect)

    def _detect_scene(self, warped_bgr: np.ndarray, track_gates: bool = True):
        hsv = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2HSV)
        k_small = np.ones((3, 3), np.uint8)
        k_gate = np.ones((7, 7), np.uint8)
        grass_mask = cv2.inRange(hsv, np.array([35, 35, 15]), np.array([92, 255, 235]))
        border = 10

        def _pick_best_gate_contour(mask_img, min_area=18.0, max_area=4500.0, min_aspect=1.4):
            cnts, _ = cv2.findContours(mask_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            best_res, best_score = None, -1.0
            for c in cnts:
                area = cv2.contourArea(c)
                if area < min_area or area > max_area:
                    continue
                rw, rh = cv2.minAreaRect(c)[1]
                short_s, long_s = max(min(rw, rh), 1.0), max(rw, rh)
                aspect = long_s / short_s
                if aspect < min_aspect or long_s < 14.0:
                    continue
                score = area * min(aspect, 6.0)
                if score > best_score:
                    pose = self._contour_to_pose_mm(c)
                    if pose is not None:
                        best_score, best_res = score, pose
            return best_res

        if track_gates:
            gates_pose_mm, gates_px, gates_boxes = {}, {}, {}

            def _smooth_and_store(gid, res):
                if res is None:
                    if gid in self.gates_pose_mm:
                        gates_pose_mm[gid] = self.gates_pose_mm[gid]
                    return
                nx, ny, nyaw = res[0]
                if gid in self.gates_pose_mm:
                    px, py, pyaw = self.gates_pose_mm[gid]
                    nx, ny, nyaw = 0.7 * nx + 0.3 * px, 0.7 * ny + 0.3 * py, 0.7 * nyaw + 0.3 * pyaw
                gates_pose_mm[gid], gates_px[gid], gates_boxes[gid] = (float(nx), float(ny), float(nyaw)), res[1], res[2]

            white_pre = cv2.bitwise_and(cv2.inRange(hsv, np.array([0, 0, 195]), np.array([179, 58, 255])), cv2.bitwise_not(grass_mask))
            temp_ball_px = None
            wp_cnts, _ = cv2.findContours(white_pre, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for wc in wp_cnts:
                wa = cv2.contourArea(wc)
                if 35.0 <= wa <= 380.0:
                    peri = cv2.arcLength(wc, True)
                    if peri > 0 and (4.0 * np.pi * wa / (peri * peri)) > 0.55:
                        wm = cv2.moments(wc)
                        if wm["m00"] > 0:
                            temp_ball_px = (wm["m10"] / wm["m00"], wm["m01"] / wm["m00"])
                            break

            fg_center = cv2.bitwise_and(cv2.bitwise_not(grass_mask), cv2.inRange(hsv, np.array([0, 0, 75]), np.array([179, 255, 255])))
            fg_center = cv2.morphologyEx(cv2.morphologyEx(fg_center, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
            center_roi = np.zeros_like(fg_center)
            cv2.circle(center_roi, (self.warp_size // 2, self.warp_size // 2), int(round((75.0 / self.size_mm) * self.warp_size)), 255, -1)
            fg_center = cv2.bitwise_and(fg_center, center_roi)
            if temp_ball_px is not None:
                cv2.circle(fg_center, (int(round(temp_ball_px[0])), int(round(temp_ball_px[1]))), 14, 0, -1)

            c_cnts, _ = cv2.findContours(fg_center, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            best_pole_xy, best_pole_px, best_pole_score = None, None, -1e9
            for cnt in c_cnts:
                area = cv2.contourArea(cnt)
                if area < 3.0 or area > 260.0:
                    continue
                rw, rh = cv2.minAreaRect(cnt)[1]
                if (max(rw, rh) / max(min(rw, rh), 1.0)) > 2.3 or max(rw, rh) > 22.0:
                    continue
                m = cv2.moments(cnt)
                if m["m00"] <= 0:
                    continue
                cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
                x_mm = (cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)
                y_mm = (self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm
                score = 120.0 - float(np.hypot(x_mm, y_mm)) + 0.25 * area
                if score > best_pole_score:
                    best_pole_score, best_pole_xy, best_pole_px = score, (float(x_mm), float(y_mm)), (float(cx), float(cy))

            if best_pole_xy is not None:
                self.goal_pole_xy_mm = (
                    (0.7 * best_pole_xy[0] + 0.3 * self.goal_pole_xy_mm[0], 0.7 * best_pole_xy[1] + 0.3 * self.goal_pole_xy_mm[1])
                    if self.goal_pole_detected else best_pole_xy
                )
                self.goal_pole_detected = True
                self._latest_pole_px = best_pole_px
            elif not self.goal_pole_detected:
                self.goal_pole_xy_mm = (0.0, 0.0)
                self._latest_pole_px = None

            pole_cut = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
            if self._latest_pole_px is not None:
                cv2.circle(pole_cut, (int(round(self._latest_pole_px[0])), int(round(self._latest_pole_px[1]))), 13, 255, -1)

            red_lo = cv2.inRange(hsv, np.array([0, 65, 50]), np.array([8, 255, 255]))
            red_hi = cv2.inRange(hsv, np.array([165, 60, 50]), np.array([179, 255, 255]))
            red_mask = cv2.bitwise_and(red_lo | red_hi, cv2.bitwise_not(grass_mask | pole_cut))
            red_mask[:border, :] = red_mask[-border:, :] = red_mask[:, :border] = red_mask[:, -border:] = 0
            red_mask = cv2.morphologyEx(cv2.dilate(red_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(1, _pick_best_gate_contour(red_mask, 18.0, min_aspect=1.4))

            g1_cut = np.zeros_like(pole_cut)
            if 1 in gates_boxes and gates_boxes[1] is not None:
                cv2.fillPoly(g1_cut, [np.round(gates_boxes[1]).astype(np.int32)], 255)
                g1_cut = cv2.dilate(g1_cut, k_gate, iterations=1)

            orange_mask = cv2.bitwise_and(
                cv2.inRange(hsv, np.array([8, 65, 70]), np.array([36, 255, 255])),
                cv2.bitwise_not(grass_mask | pole_cut | g1_cut),
            )
            orange_mask[:border, :] = orange_mask[-border:, :] = orange_mask[:, :border] = orange_mask[:, -border:] = 0
            orange_mask = cv2.morphologyEx(cv2.dilate(orange_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(2, _pick_best_gate_contour(orange_mask, 18.0, min_aspect=1.6))

            blue_mask = cv2.bitwise_and(
                cv2.inRange(hsv, np.array([88, 45, 55]), np.array([136, 255, 255])),
                cv2.bitwise_not(grass_mask | pole_cut),
            )
            blue_mask[:border, :] = blue_mask[-border:, :] = blue_mask[:, :border] = blue_mask[:, -border:] = 0
            blue_mask = cv2.morphologyEx(cv2.dilate(blue_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(3, _pick_best_gate_contour(blue_mask, 18.0, min_aspect=1.4))

            gate_exclude = pole_cut.copy()
            for box_pts in gates_boxes.values():
                if box_pts is not None:
                    cv2.fillPoly(gate_exclude, [np.round(box_pts).astype(np.int32)], 255)
            gate_exclude = cv2.dilate(gate_exclude, k_gate, iterations=1)

            self._latest_gates_px, self._latest_gates_boxes = gates_px, gates_boxes
            pole_px = self._latest_pole_px
        else:
            gates_pose_mm, gates_px, gates_boxes = self.locked_gates_pose_mm, self.locked_gates_px, self.locked_gates_boxes
            pole_px, gate_exclude = self.locked_pole_px, self._locked_gate_exclude

        # 손이나 흰색 로봇암처럼 큰 물체(면적 > 420)가 화면에 들어오면 공 후보에서 자동 제외!
        white_raw = cv2.bitwise_and(cv2.inRange(hsv, np.array([0, 0, 185]), np.array([179, 68, 255])), cv2.bitwise_not(grass_mask))
        raw_cnts, _ = cv2.findContours(white_raw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        big_exclude = np.zeros_like(white_raw)
        for rc in raw_cnts:
            if cv2.contourArea(rc) > 420.0:
                cv2.drawContours(big_exclude, [rc], -1, 255, -1)
        white_mask = (
            cv2.bitwise_and(white_raw, cv2.bitwise_not(cv2.dilate(big_exclude, k_gate, iterations=2)))
            if np.any(big_exclude) else white_raw
        )
        white_mask = cv2.morphologyEx(cv2.morphologyEx(white_mask, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
        white_mask[:border, :] = white_mask[-border:, :] = white_mask[:, :border] = white_mask[:, -border:] = 0
        if gate_exclude is not None:
            white_mask = cv2.bitwise_and(white_mask, cv2.bitwise_not(gate_exclude))

        ball_xy, ball_px, ball_found, best_ball_score = self.ball_xy_mm, None, False, 0.0
        w_cnts, _ = cv2.findContours(white_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in w_cnts:
            area = cv2.contourArea(cnt)
            if area < 4.5 or area > 380.0:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 0:
                continue
            circ = 4.0 * np.pi * area / (peri * peri)
            if circ < 0.35:
                continue
            score = area * (circ ** 1.5)
            if score > best_ball_score:
                m = cv2.moments(cnt)
                if m["m00"] > 0:
                    best_ball_score = score
                    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
                    ball_xy = (
                        float((cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)),
                        float((self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm),
                    )
                    ball_px, ball_found = (float(cx), float(cy)), True

        return ball_xy, ball_found, ball_px, gates_pose_mm, gates_px, gates_boxes, pole_px

    def _lock_current_gates(self):
        self.locked_gates_pose_mm = dict(self.gates_pose_mm)
        self.locked_gates_px = dict(self._latest_gates_px)
        self.locked_gates_boxes = {k: v.copy() for k, v in self._latest_gates_boxes.items() if v is not None}
        if self.goal_pole_detected and self._latest_pole_px is not None:
            self.locked_pole_xy_mm, self.locked_pole_px = self.goal_pole_xy_mm, self._latest_pole_px
        else:
            self.locked_pole_xy_mm, self.locked_pole_px = (0.0, 0.0), (self.warp_size / 2.0, self.warp_size / 2.0)

        excl = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
        for box_pts in self.locked_gates_boxes.values():
            cv2.fillPoly(excl, [np.round(box_pts).astype(np.int32)], 255)
        if self.locked_pole_px is not None:
            cv2.circle(excl, (int(round(self.locked_pole_px[0])), int(round(self.locked_pole_px[1]))), 9, 255, -1)
        self._locked_gate_exclude = cv2.dilate(excl, np.ones((5, 5), np.uint8), iterations=1)

    def _get_effective_depth_corners(self, bgr_shape, depth_shape):
        if len(self.depth_pts) == 4:
            return np.array(self.depth_pts, dtype=np.float32)
        if len(self.pts) == 4:
            bh, bw = bgr_shape[:2]
            dh, dw = depth_shape[:2]
            rx, ry = dw / float(max(bw, 1)), dh / float(max(bh, 1))
            return np.array([[p[0] * rx, p[1] * ry] for p in self.pts], dtype=np.float32)
        return None

    def _mm_to_grid_rc(self, x_mm: float, y_mm: float):
        col = int(np.clip(((x_mm + self.size_mm / 2.0) / self.size_mm) * (self.grid_res - 1), 0, self.grid_res - 1))
        row = int(np.clip(((self.size_mm / 2.0 - y_mm) / self.size_mm) * (self.grid_res - 1), 0, self.grid_res - 1))
        return row, col

    def _surface_z_mm(self, x_mm: float, y_mm: float) -> float:
        if self.height_grid is None:
            return 0.0
        r, c = self._mm_to_grid_rc(x_mm, y_mm)
        return float(self.height_grid[r, c])

    # ---- 메인 루프: 시나리오 상태별 분기 처리 ----
    def _on_timer(self):
        if self._is_closing or self._is_transitioning:
            return
        dt = 0.04
        self.cam.poll_ros()
        current_widget = self.stack.currentWidget()
        if current_widget not in (self.setup_page, self.play_page):
            return

        bgr = self.cam.latest_bgr if self.cam.latest_bgr is not None else self._dummy_bgr
        depth = self.cam.latest_depth if self.cam.latest_depth is not None else self._dummy_depth
        cam_tag = f"C270({self.cam.webcam_idx})" if self.cam.latest_bgr is not None else "가상웹캠"
        dep_tag = "RS-Depth" if self.cam.latest_depth is not None else "가상Depth"
        dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])

        M_bgr, b_px, pole_px = None, None, None
        g_px_map, g_boxes_map = {}, {}

        # ======================================================================
        # [A] 게임 설정 페이지 (초기 자세에서 기물 + 공 실시간 인식)
        # ======================================================================
        if current_widget is self.setup_page:
            d_src = self._get_effective_depth_corners(bgr.shape, depth.shape)
            if d_src is not None:
                valid_d = (depth > 200.0) & (depth < 1500.0)
                med_d = float(np.median(depth[valid_d])) if np.any(valid_d) else 700.0
                clean_d = np.where(valid_d, depth, med_d).astype(np.float32)
                M_d = cv2.getPerspectiveTransform(d_src, dst_warp)
                self.latest_warped_depth = cv2.warpPerspective(clean_d, M_d, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)

            if len(self.pts) == 4:
                M_bgr = cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
                self.latest_warped_bgr = cv2.warpPerspective(bgr, M_bgr, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
                track_g = not self.gates_locked
                b_xy, b_found, b_px, g_pose_map, g_px_map, g_boxes_map, pole_px = self._detect_scene(
                    self.latest_warped_bgr, track_gates=track_g
                )
                self.ball_xy_mm, self.ball_found = b_xy, b_found
                if b_found:
                    self.ever_ball_found = True
                    self.last_valid_ball_xy_mm = (float(b_xy[0]), float(b_xy[1]))
                if track_g:
                    self.gates_pose_mm = g_pose_map

            if self.terrain_ready and not self.setup_view_locked:
                self._swing_phase += 0.045
                self._set_tilted_top_camera(self.setup_plotter, yaw_offset_deg=self._iso_swing_amp_deg * float(np.sin(self._swing_phase)))
                self.setup_plotter.render()

        # ======================================================================
        # [B] 게임 플레이 페이지 (7단계 턴제 시나리오 상태 머신)
        # ======================================================================
        elif current_widget is self.play_page and self._play_scene_built:
            if len(self.pts) == 4:
                M_bgr = cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
                g_px_map = self.locked_gates_px
                g_boxes_map = self.locked_gates_boxes
                pole_px = self.locked_pole_px

            # 시나리오 규칙: 오직 5단계('WAIT_SETTLE')에서만 OpenCV를 가동하여 멈춘 공을 탐지함!
            if self.turn_phase == "WAIT_SETTLE" and M_bgr is not None:
                self.latest_warped_bgr = cv2.warpPerspective(bgr, M_bgr, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
                det_xy, det_found, b_px, _, _, _, _ = self._detect_scene(self.latest_warped_bgr, track_gates=False)

                if det_found:
                    dist_from_old = float(np.hypot(det_xy[0] - self.locked_ball_xy_mm[0], det_xy[1] - self.locked_ball_xy_mm[1]))
                    if dist_from_old >= 10.0:
                        self._settle_moved_away = True

                    if self._settle_moved_away:
                        step_jitter = float(np.hypot(det_xy[0] - self._settle_Candidate_xy[0], det_xy[1] - self._settle_Candidate_xy[1]))
                        if step_jitter <= 3.8:
                            self._settle_still_count += 1
                            self._settle_Candidate_xy = (
                                0.75 * self._settle_Candidate_xy[0] + 0.25 * det_xy[0],
                                0.75 * self._settle_Candidate_xy[1] + 0.25 * det_xy[1],
                            )
                        else:
                            self._settle_Candidate_xy = det_xy
                            self._settle_still_count = 1

                        remain_pct = min(100, int(round((self._settle_still_count / float(self.settle_required_frames)) * 100)))
                        self.lbl_loading_desc.setText(
                            f"새 공 위치 감지됨: ({det_xy[0]:.0f}, {det_xy[1]:.0f})mm  ·  정지 확인 중 ({remain_pct}%)\n"
                            "손을 떼고 잠시만 기다리시면 뷰어에서 공 이동 모션이 재생됩니다!"
                        )

                        if self._settle_still_count >= self.settle_required_frames:
                            # 공 정지 확인 완료! OpenCV 종료 및 6단계 공 굴러가기 모션 시작!
                            self._enter_phase_ball_rolling(self._settle_Candidate_xy)
                    else:
                        self.lbl_loading_desc.setText(
                            "현재 공이 아직 타격 전 위치에 있습니다.\n"
                            "[수동 테스트: 손으로 흰색 공을 굴려 다른 위치에 놓은 뒤 손을 떼세요!]"
                        )

            # ---- 각 Phase 별 3D 애니메이션 갱신 ----
            if self.turn_phase == "ROBOT_APPROACH":
                self.phase_timer_s += dt
                if self.phase_timer_s >= self.robot_approach_duration_s:
                    self._enter_phase_aiming()

            elif self.turn_phase == "AIMING":
                # A/D: 칠 방향 회전, 좌/우 화살표: 시점 회전, 상/하 화살표: 줌 확대/축소
                changed = False
                if "aim_l" in self._held_actions:
                    self.aim_yaw_deg = (self.aim_yaw_deg + 72.0 * dt) % 360.0
                    changed = True
                if "aim_r" in self._held_actions:
                    self.aim_yaw_deg = (self.aim_yaw_deg - 72.0 * dt) % 360.0
                    changed = True
                if "cam_l" in self._held_actions:
                    self.cam_orbit_offset_deg = float(np.clip(self.cam_orbit_offset_deg + 85.0 * dt, -165.0, 165.0))
                    changed = True
                if "cam_r" in self._held_actions:
                    self.cam_orbit_offset_deg = float(np.clip(self.cam_orbit_offset_deg - 85.0 * dt, -165.0, 165.0))
                    changed = True
                if "zoom_in" in self._held_actions:
                    self.cam_zoom_scale = float(np.clip(self.cam_zoom_scale * (1.0 - 1.1 * dt), 0.42, 2.30))
                    changed = True
                if "zoom_out" in self._held_actions:
                    self.cam_zoom_scale = float(np.clip(self.cam_zoom_scale * (1.0 + 1.1 * dt), 0.42, 2.30))
                    changed = True

                self.player_rig.step_animation(dt=dt)
                if changed:
                    self._sync_address_rig_and_guide()
                    self._apply_striking_perspective_camera()
                    self._update_phase_status_ui()
                self.play_plotter.render()

            elif self.turn_phase == "SWINGING":
                finished = self.player_rig.step_animation(dt=dt, swing_duration_s=self.papa_swing_duration)
                self.play_plotter.render()
                if finished:
                    # 5번 시나리오: 스윙 끝나고 정확히 0.5초 대기 후 로딩창 오픈!
                    self.turn_phase = "POST_SWING_WAIT"
                    self.phase_timer_s = 0.0
                    self._update_phase_status_ui()

            elif self.turn_phase == "POST_SWING_WAIT":
                self.phase_timer_s += dt
                self.player_rig.step_animation(dt=dt)
                self.play_plotter.render()
                if self.phase_timer_s >= self.post_swing_delay_s:
                    self._enter_phase_wait_settle()

            elif self.turn_phase == "BALL_ROLLING":
                prev_u = self.roll_progress
                self.roll_progress = min(1.0, self.roll_progress + dt / max(self.roll_duration_s, 0.3))
                # 실제 잔디 마찰 감속처럼 부드러운 Ease-Out 감속 곡선 적용
                ease_prev = 1.0 - (1.0 - prev_u) ** 2.4
                ease_curr = 1.0 - (1.0 - self.roll_progress) ** 2.4

                sx0, sy0 = self.roll_start_xy_mm
                sx1, sy1 = self.roll_end_xy_mm
                p0_xy = (sx0 + (sx1 - sx0) * ease_prev, sy0 + (sy1 - sy0) * ease_prev)
                cur_x = sx0 + (sx1 - sx0) * ease_curr
                cur_y = sy0 + (sy1 - sy0) * ease_curr

                # 구간 이동량만큼 실제 공 구름 회전 행렬 적용!
                seg_d = float(np.hypot(cur_x - p0_xy[0], cur_y - p0_xy[1]))
                self.ball_spin_deg = (self.ball_spin_deg + np.rad2deg(seg_d / self.ball_radius)) % 360.0
                move_yaw = float(np.rad2deg(np.arctan2(sy1 - sy0, sx1 - sx0)))
                self._set_ball_actor_pose(cur_x, cur_y, roll_deg=self.ball_spin_deg, move_yaw_deg=move_yaw)

                # 실시간 게이트 통과 & 중앙 노란 막대 득점 판정!
                self._check_gateball_segment(p0_xy, (cur_x, cur_y))
                self._apply_ball_rolling_camera(cur_x, cur_y)
                self.play_plotter.render()

                if self.roll_progress >= 1.0:
                    self.locked_ball_xy_mm = self.roll_end_xy_mm
                    self._set_ball_actor_pose(self.locked_ball_xy_mm[0], self.locked_ball_xy_mm[1], roll_deg=self.ball_spin_deg)
                    if self.next_target_stage > 4:
                        self.turn_phase = "GAME_CLEAR"
                        self.lbl_top_banner.setText("🏆 축하합니다! 게이트 1·2·3 통과 후 중앙 노란 막대 명중! (총 5점 완주!)")
                        self.lbl_top_banner.show()
                        self._update_phase_status_ui()
                        self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
                        self.play_plotter.render()
                    else:
                        # 공이 굴러가는 동안 이미 로봇팔이 멈춘 공 위치로 이동 준비를 마쳤으므로 바로 다음 타격 시점으로 전환!
                        self._enter_phase_aiming()

        # ======================================================================
        # [C] 좌측 2D 카메라 모니터 렌더링
        # ======================================================================
        if current_widget is self.setup_page and self.calib_mode == "depth":
            d_cmap = self._depth_to_colormap_bgr(depth)
            vis = cv2.resize(d_cmap, (640, 360), interpolation=cv2.INTER_NEAREST)
            sx, sy = 640.0 / max(depth.shape[1], 1), 360.0 / max(depth.shape[0], 1)
            for i, pt in enumerate(self.depth_pts):
                px, py = int(round(pt[0] * sx)), int(round(pt[1] * sy))
                cv2.circle(vis, (px, py), 5, (255, 255, 255), -1)
                cv2.putText(vis, f"D{i+1}", (px + 6, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
            if len(self.depth_pts) == 4:
                s_pts = np.array([[int(round(p[0] * sx)), int(round(p[1] * sy))] for p in self.depth_pts], dtype=np.int32)
                cv2.polylines(vis, [s_pts], True, (0, 255, 0), 2)
        else:
            out_w, out_h = (640, 360) if current_widget is self.setup_page else (440, 248)
            vis = cv2.resize(bgr, (out_w, out_h), interpolation=cv2.INTER_NEAREST)
            sx, sy = out_w / float(max(bgr.shape[1], 1)), out_h / float(max(bgr.shape[0], 1))

            for i, pt in enumerate(self.pts):
                px, py = int(round(pt[0] * sx)), int(round(pt[1] * sy))
                cv2.circle(vis, (px, py), 5, (0, 0, 255), -1)
                cv2.putText(vis, str(i + 1), (px + 6, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 255, 255), 2)

            if len(self.pts) == 4 and M_bgr is not None:
                s_pts = np.array([[int(round(p[0] * sx)), int(round(p[1] * sy))] for p in self.pts], dtype=np.int32)
                cv2.polylines(vis, [s_pts], True, (0, 255, 0), 2)
                M_inv = np.linalg.inv(M_bgr)

                # 설정 페이지이거나 WAIT_SETTLE 일 때는 실시간 검출된 공 표시, 그 외엔 고정된 공 위치 표시
                if b_px is not None:
                    orig_pt = cv2.perspectiveTransform(np.array([[[b_px[0], b_px[1]]]], dtype=np.float32), M_inv)[0][0]
                    cv2.circle(vis, (int(round(orig_pt[0] * sx)), int(round(orig_pt[1] * sy))), 8, (0, 255, 255), 2)
                elif current_widget is self.play_page:
                    lx_px = ((self.locked_ball_xy_mm[0] + self.size_mm / 2.0) / self.size_mm) * self.warp_size
                    ly_px = ((self.size_mm / 2.0 - self.locked_ball_xy_mm[1]) / self.size_mm) * self.warp_size
                    orig_pt = cv2.perspectiveTransform(np.array([[[lx_px, ly_px]]], dtype=np.float32), M_inv)[0][0]
                    cv2.circle(vis, (int(round(orig_pt[0] * sx)), int(round(orig_pt[1] * sy))), 7, (180, 180, 255), 2)

                gate_bgr_map = {1: (60, 60, 255), 2: (0, 145, 255), 3: (255, 120, 40)}
                for gid, box_pts in g_boxes_map.items():
                    is_cur_target = (current_widget is self.play_page) and (self.next_target_stage == gid)
                    b_col = (0, 255, 255) if is_cur_target else gate_bgr_map.get(gid, (80, 255, 80))
                    orig_box = cv2.perspectiveTransform(box_pts.reshape(-1, 1, 2).astype(np.float32), M_inv).reshape(-1, 2)
                    orig_box_s = np.column_stack([orig_box[:, 0] * sx, orig_box[:, 1] * sy]).astype(np.int32)
                    cv2.polylines(vis, [orig_box_s], True, b_col, 2)

                draw_pole_px = pole_px if pole_px is not None else (self.warp_size / 2.0, self.warp_size / 2.0)
                orig_pole = cv2.perspectiveTransform(np.array([[[draw_pole_px[0], draw_pole_px[1]]]], dtype=np.float32), M_inv)[0][0]
                cv2.circle(vis, (int(round(orig_pole[0] * sx)), int(round(orig_pole[1] * sy))), 6, (0, 225, 255), 2)

        if current_widget is self.setup_page:
            corner_info = f"웹캠:{len(self.pts)}/4·뎁스:{len(self.depth_pts)}/4"
            if len(self.pts) == 4:
                b_txt = f"흰공:({self.ball_xy_mm[0]:.0f},{self.ball_xy_mm[1]:.0f})" if self.ball_found else "흰공:미검출"
                p_txt = "중앙막대:검출" if self.goal_pole_detected else "중앙막대:기본(0,0)"
                g_txt = f"확정됨({len(self.locked_gates_pose_mm)}/3)" if self.gates_locked else f"게이트({len(self.gates_pose_mm)}/3)"
                self.lbl_detect_info.setText(f"[{cam_tag}+{dep_tag}] {corner_info} | {b_txt} | {g_txt} | {p_txt}")
            else:
                self.lbl_detect_info.setText(f"[{cam_tag}+{dep_tag}] {corner_info} (양쪽 모두 4점 지정 필요)")

        rgb = cv2.cvtColor(vis, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb.data, vis.shape[1], vis.shape[0], vis.shape[1] * 3, QImage.Format_RGB888)
        if current_widget is self.setup_page:
            self.lbl_setup_cam.setPixmap(QPixmap.fromImage(qimg))
            if not self._setup_flip_timer.isActive():
                self._position_setup_character()
        elif current_widget is self.play_page:
            self.lbl_play_cam.setPixmap(QPixmap.fromImage(qimg))

    # ---- 지형 및 3D 씬 구성 ----
    def save_floor_zero(self):
        if self.latest_warped_depth is None:
            self.lbl_setup_status.setText("먼저 뎁스 화면 모서리 4점을 지정해 주세요!")
            return
        med = float(np.median(self.latest_warped_depth))
        cleaned = np.where(np.abs(self.latest_warped_depth - med) < 30.0, self.latest_warped_depth, med)
        self.floor_mm = cv2.GaussianBlur(cleaned, (15, 15), 0)
        np.save(self.floor_path, self.floor_mm)
        self.lbl_setup_status.setText("1단계: 빈 바닥 영점 저장 완료! 잔디만 깔고 '맵 굴곡 렌더링 추출'을 누르세요.")

    def extract_terrain_only(self):
        self._run_terrain_extraction(show_in_setup=True)

    def _add_pole_to_plotter(self, plotter: QtInteractor, px_mm: float, py_mm: float, name: str = None):
        pz = self._surface_z_mm(px_mm, py_mm)
        if self._pole_asset_mesh is not None:
            pole_obj = self._pole_asset_mesh.copy()
            pole_obj.translate((px_mm, py_mm, pz), inplace=True)
            s_col = "RGBA" if "RGBA" in pole_obj.point_data else "RGB"
            plotter.add_mesh(pole_obj, scalars=s_col, rgb=True, smooth_shading=True, specular=0.5, specular_power=28, name=name)
        else:
            cyl = pv.Cylinder(center=(px_mm, py_mm, pz + 24.0), direction=(0, 0, 1), radius=2.8, height=48.0)
            plotter.add_mesh(cyl, color="#FFD600", smooth_shading=True, name=name)

    def _render_setup_preview(self):
        self.setup_plotter.clear()
        self.setup_plotter.show_axes()
        if self._terrain_mesh is not None:
            mesh = self._terrain_mesh
            has_rgb = "RGB" in mesh.point_data or "RGBA" in mesh.point_data
            s_name = "RGBA" if "RGBA" in mesh.point_data else ("RGB" if "RGB" in mesh.point_data else None)
            self.setup_plotter.add_mesh(mesh, scalars=s_name, rgb=has_rgb, smooth_shading=True)

        if self.gates_locked:
            for gid, (gx, gy, yaw_deg) in self.locked_gates_pose_mm.items():
                gz = self._surface_z_mm(gx, gy)
                if gid in self._gate_asset_meshes:
                    gate_obj = self._gate_asset_meshes[gid].copy()
                    gate_obj.rotate_z(yaw_deg, inplace=True)
                    gate_obj.translate((gx, gy, gz), inplace=True)
                    s_col = "RGBA" if "RGBA" in gate_obj.point_data else "RGB"
                    self.setup_plotter.add_mesh(gate_obj, scalars=s_col, rgb=True, smooth_shading=True, specular=0.45, specular_power=25)
            px_mm, py_mm = self.locked_pole_xy_mm
            self._add_pole_to_plotter(self.setup_plotter, px_mm, py_mm)

        self.setup_plotter.show_grid(color="#777777", font_size=8)
        self._set_tilted_top_camera(self.setup_plotter, yaw_offset_deg=self._iso_swing_amp_deg * float(np.sin(self._swing_phase)))
        self.setup_plotter.render()
        self._reposition_overlays()

    def _run_terrain_extraction(self, show_in_setup: bool = True):
        if self.latest_warped_depth is None:
            # 모서리 미지정 가상 테스트일 때도 기본 잔디 평면을 생성해 시나리오 테스트 가능하도록 지원
            Z = np.zeros((self.grid_res, self.grid_res), dtype=np.float32)
        else:
            if self.floor_mm is None:
                self.floor_mm = np.full_like(self.latest_warped_depth, float(np.median(self.latest_warped_depth)))
            h_mm = np.clip(self.floor_mm - self.latest_warped_depth, 0.0, 120.0).astype(np.float32)
            h_mm[h_mm < 2.0] = 0.0
            Z = cv2.resize(cv2.GaussianBlur(cv2.medianBlur(h_mm, 5), (15, 15), 0), (self.grid_res, self.grid_res), interpolation=cv2.INTER_LINEAR)

        self.height_grid = Z
        lin = np.linspace(-self.size_mm / 2.0, self.size_mm / 2.0, self.grid_res)
        X, Y = np.meshgrid(lin, -lin)
        vertices = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])

        if self.latest_warped_bgr is not None:
            rgb_grid = cv2.cvtColor(cv2.resize(self.latest_warped_bgr, (self.grid_res, self.grid_res), interpolation=cv2.INTER_LINEAR), cv2.COLOR_BGR2RGB)
        else:
            shade = np.clip(72 + Z * 2.2, 50, 210).astype(np.uint8)
            rgb_grid = np.dstack([shade // 2, shade, shade // 2])

        vertex_colors = np.hstack([rgb_grid.reshape(-1, 3), np.full((self.grid_res * self.grid_res, 1), 255, dtype=np.uint8)])
        idx = np.arange(self.grid_res * self.grid_res).reshape(self.grid_res, self.grid_res)
        faces = np.vstack([
            np.column_stack([idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[:-1, 1:].ravel()]),
            np.column_stack([idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()]),
        ])
        trimesh.Trimesh(vertices=vertices, faces=faces, vertex_colors=vertex_colors, process=True).export(self.terrain_ply_path)

        self._terrain_mesh = pv.read(self.terrain_ply_path)
        self.terrain_ready = True
        self._play_scene_built = False
        if show_in_setup:
            self._render_setup_preview()
            self.lbl_setup_status.setText(f"1단계 굴곡 추출 완료 (최대 {Z.max():.1f}mm)! 이제 게이트와 공을 올리고 시작하세요.")

    def _update_target_highlight_ring(self, render_now: bool = False):
        if self._target_ring_actor is None:
            return
        if self.next_target_stage in (1, 2, 3) and self.next_target_stage in self.locked_gates_pose_mm:
            tx, ty, _ = self.locked_gates_pose_mm[self.next_target_stage]
            self._target_ring_actor.SetPosition(tx, ty, self._surface_z_mm(tx, ty) + 1.2)
            self._target_ring_actor.SetVisibility(True)
        elif self.next_target_stage == 4:
            tx, ty = self.locked_pole_xy_mm
            self._target_ring_actor.SetPosition(tx, ty, self._surface_z_mm(tx, ty) + 1.2)
            self._target_ring_actor.SetVisibility(True)
        else:
            self._target_ring_actor.SetVisibility(False)

        if render_now and self._play_scene_built:
            self.play_plotter.render()

    def _set_ball_actor_pose(self, bx: float, by: float, roll_deg: float = 0.0, move_yaw_deg: float = 0.0):
        """4x4 행렬로 공의 위치 이동 + 실제 굴러가는 구름 회전(Spin)을 동시에 표현"""
        if self._ball_actor is None:
            return
        bz = self._surface_z_mm(bx, by) + self.ball_radius
        yr = np.deg2rad(move_yaw_deg)
        rr = np.deg2rad(roll_deg)
        cy, sy = np.cos(yr), np.sin(yr)
        cr, sr = np.cos(rr), np.sin(rr)

        Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]], dtype=np.float64)
        Ry = np.array([[cr, 0, sr], [0, 1, 0], [-sr, 0, cr]], dtype=np.float64)
        M = np.eye(4, dtype=np.float64)
        M[:3, :3] = Rz @ Ry
        M[:3, 3] = [bx, by, bz]
        self._ball_actor.user_matrix = M

    def _rebuild_play_scene(self):
        if self._is_closing or self.stack.currentWidget() is not self.play_page:
            return
        if self._terrain_mesh is None and os.path.exists(self.terrain_ply_path):
            self._terrain_mesh = pv.read(self.terrain_ply_path)
        # 지형 메쉬에서 실제 Z 높이 격자를 복원하여 공과 Papa64가 잔디 속에 파묻히지 않게 보장!
        if self.height_grid is None and self._terrain_mesh is not None:
            pts_z = np.asarray(self._terrain_mesh.points[:, 2], dtype=np.float32)
            if pts_z.size == self.grid_res * self.grid_res:
                self.height_grid = pts_z.reshape(self.grid_res, self.grid_res)

        # 카메라 없이 바로 시작했을 경우 가상 기본 게이트 3개 자동 배치 (테스트 편의)
        if not self.locked_gates_pose_mm:
            self.locked_gates_pose_mm = {
                1: (-90.0, 20.0, 0.0),
                2: (10.0, 125.0, -45.0),
                3: (115.0, -30.0, 90.0),
            }
            self.locked_pole_xy_mm = (0.0, 0.0)

        if not self._play_scene_built:
            self._ball_actor = None
            self._target_ring_actor = None
            self._aim_dots_actor = None
            self.play_plotter.clear()
            self.play_plotter.show_axes()

            if self._terrain_mesh is not None:
                mesh = self._terrain_mesh
                has_rgb = "RGB" in mesh.point_data or "RGBA" in mesh.point_data
                s_name = "RGBA" if "RGBA" in mesh.point_data else ("RGB" if "RGB" in mesh.point_data else None)
                self.play_plotter.add_mesh(mesh, scalars=s_name, rgb=has_rgb, smooth_shading=True, name="play_terrain")

            # 경기장 외곽 라인 테두리 표시
            half = self.size_mm / 2.0
            border_pts = np.array([
                [-half, -half, 1.5], [half, -half, 1.5],
                [half, half, 1.5], [-half, half, 1.5], [-half, -half, 1.5]
            ], dtype=np.float32)
            self.play_plotter.add_lines(border_pts, color="#ffffff", width=3, connected=True, name="court_border")

            color_names = {1: "빨강", 2: "주황", 3: "파랑"}
            g_parts = []
            for gid in (1, 2, 3):
                if gid not in self.locked_gates_pose_mm:
                    g_parts.append(f"G{gid}({color_names[gid]}):미확정")
                    continue
                gx, gy, yaw_deg = self.locked_gates_pose_mm[gid]
                gz = self._surface_z_mm(gx, gy)
                if gid in self._gate_asset_meshes:
                    gate_obj = self._gate_asset_meshes[gid].copy()
                    gate_obj.rotate_z(yaw_deg, inplace=True)
                    gate_obj.translate((gx, gy, gz), inplace=True)
                    s_col = "RGBA" if "RGBA" in gate_obj.point_data else "RGB"
                    self.play_plotter.add_mesh(
                        gate_obj, scalars=s_col, rgb=True, smooth_shading=True, specular=0.45, specular_power=25, name=f"gate_mesh_{gid}"
                    )
                g_parts.append(f"G{gid}({gx:.0f},{gy:.0f})")

            px_mm, py_mm = self.locked_pole_xy_mm
            self._add_pole_to_plotter(self.play_plotter, px_mm, py_mm, name="goal_pole_mesh")
            g_parts.append(f"중앙막대({px_mm:.0f},{py_mm:.0f})")
            self.lbl_gate_status.setText("고정 기물 · " + " | ".join(g_parts))

            ring_mesh = pv.Disc(center=(0.0, 0.0, 0.0), inner=22.0, outer=26.5, normal=(0, 0, 1), c_res=40)
            self._target_ring_actor = self.play_plotter.add_mesh(ring_mesh, color="#facc15", opacity=0.85, name="target_ring")

            if self._ball_asset_mesh is not None:
                ball_mesh = self._ball_asset_mesh.copy()
                s_bcol = "RGBA" if "RGBA" in ball_mesh.point_data else "RGB"
                self._ball_actor = self.play_plotter.add_mesh(
                    ball_mesh, scalars=s_bcol, rgb=True, smooth_shading=True, specular=0.40, name="golf_ball"
                )
            else:
                ball_sphere = pv.Sphere(radius=self.ball_radius, center=(0.0, 0.0, 0.0))
                self._ball_actor = self.play_plotter.add_mesh(ball_sphere, color="#FFFFFF", smooth_shading=True, name="golf_ball")

            self.player_rig.add_to_plotter(self.play_plotter, prefix="papa64")
            self._play_scene_built = True

        self._set_ball_actor_pose(self.locked_ball_xy_mm[0], self.locked_ball_xy_mm[1])
        self._update_target_highlight_ring(render_now=False)
        self._reposition_overlays()

    def closeEvent(self, event):
        self._is_closing = True
        self._held_actions.clear()
        self.timer.stop()
        self._stop_all_animations()
        self._stop_current_audio_proc()
        for p in (getattr(self, "setup_plotter", None), getattr(self, "play_plotter", None)):
            if p is not None:
                try:
                    p.close()
                except Exception:
                    pass
        self.cam.shutdown()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    win = SandGolfGameWindow()
    win.show()
    ret = app.exec_()
    if HAS_ROS2 and rclpy.ok():
        try:
            rclpy.shutdown()
        except Exception:
            pass
    sys.exit(ret)


if __name__ == "__main__":
    main()