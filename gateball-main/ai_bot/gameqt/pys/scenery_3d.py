#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""구름 및 다관절 염소(.ply) 생성, 초록 들판/이중 투명 빛기둥 오로라 경계/구름/염소 8마리 연출 모듈"""

import os
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from assets_3d import _MeshBuilder, _make_lathe_profile, _write_binary_ply
from papa64_rig import Papa64CharacterRig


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


def ensure_goat_and_cloud_plys(plys_dir: str):
    """구름 및 다관절 염소(몸통/머리/다리) .ply 파일 생성"""
    os.makedirs(plys_dir, exist_ok=True)
    cloud_path = os.path.join(plys_dir, "cloud_puffy.ply")
    body_path = os.path.join(plys_dir, "goat_body.ply")
    head_path = os.path.join(plys_dir, "goat_head.ply")
    leg_path = os.path.join(plys_dir, "goat_leg.ply")

    if all(os.path.exists(p) for p in (cloud_path, body_path, head_path, leg_path)):
        return

    # 1) 구름 PLY (뭉게구름 덩어리 조합)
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

    # 3) 염소 머리 PLY (목 기점 (0, 0, 0) 기준 앞(+Y) 방향)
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


class GoatGrazingRig:
    """다관절 염소 한 마리 리그 (몸통/머리/앞뒤 왼오른 다리)"""

    def __init__(self, part_meshes: dict, pos_xy, z_mm: float = 0.0, yaw_deg: float = 0.0, scale: float = 1.05, phase: float = 0.0):
        self.part_meshes = part_meshes
        self.pos_xy = (float(pos_xy[0]), float(pos_xy[1]))
        self.z_mm = float(z_mm)
        self.yaw_deg = float(yaw_deg)
        self.scale = float(scale)
        self.phase = float(phase)
        self.actors = {}

    def add_to_plotter(self, plotter: QtInteractor, prefix: str):
        self.actors = {}
        for part, base_mesh in self.part_meshes.items():
            m = base_mesh.copy()
            if abs(self.scale - 1.0) > 1e-4:
                m.scale([self.scale, self.scale, self.scale], inplace=True)
            s_col = "RGBA" if "RGBA" in m.point_data else "RGB"
            self.actors[part] = plotter.add_mesh(
                m, scalars=s_col, rgb=True, smooth_shading=False, specular=0.15, name=f"{prefix}_{part}", render=False
            )
        self.apply_pose()

    def step(self, dt: float = 0.04):
        self.phase += dt * 2.5
        self.apply_pose()

    def apply_pose(self):
        if not self.actors:
            return
        sc = self.scale
        gx, gy = self.pos_xy
        body_z = self.z_mm + (12.0 + 7.5) * sc
        graze_bob = 1.4 * np.sin(self.phase)
        head_pitch = -24.0 + 22.0 * np.sin(self.phase)

        m_root = Papa64CharacterRig._mat4(gx, gy, body_z + graze_bob * 0.3 * sc, 0.0, 0.0, self.yaw_deg)
        m_head = m_root @ Papa64CharacterRig._mat4(0.0, 12.5 * sc, 3.0 * sc, head_pitch, 0.0, 4.5 * np.sin(self.phase * 0.5))

        leg_swing = 5.5 * np.sin(self.phase)
        leg_offsets = {
            "leg_fl": (-5.8 * sc, 8.2 * sc, -6.5 * sc, (leg_swing, 0.0, 0.0)),
            "leg_fr": (5.8 * sc, 8.2 * sc, -6.5 * sc, (-leg_swing, 0.0, 0.0)),
            "leg_rl": (-5.8 * sc, -8.2 * sc, -6.5 * sc, (-leg_swing * 0.7, 0.0, 0.0)),
            "leg_rr": (5.8 * sc, -8.2 * sc, -6.5 * sc, (leg_swing * 0.7, 0.0, 0.0)),
        }

        if "body" in self.actors:
            self.actors["body"].user_matrix = m_root
        if "head" in self.actors:
            self.actors["head"].user_matrix = m_head
        for part, (lx, ly, lz, rot) in leg_offsets.items():
            if part in self.actors:
                self.actors[part].user_matrix = m_root @ Papa64CharacterRig._mat4(lx, ly, lz, *rot)


class SceneryController:
    """파란 하늘/구름 + 초록 들판 + 동서남북 염소 8마리 + 영롱한 이중 빛기둥 오로라 경계 컨트롤러"""

    GOAT_SPAWNS = [
        # 동쪽 (+X) 2마리
        ((310.0, -55.0), 115.0, 1.05, 0.0),
        ((330.0, 65.0), -130.0, 1.05, 1.4),
        # 서쪽 (-X) 2마리
        ((-310.0, -60.0), 65.0, 1.05, 2.2),
        ((-325.0, 60.0), -55.0, 1.05, 3.6),
        # 북쪽 (+Y) 2마리
        ((-65.0, 315.0), -165.0, 1.05, 0.8),
        ((65.0, 325.0), 155.0, 1.05, 2.9),
        # 남쪽 (-Y) 2마리
        ((-65.0, -315.0), 25.0, 1.05, 1.9),
        ((65.0, -325.0), -25.0, 1.05, 4.1),
    ]

    CLOUD_SPAWNS = [
        (-260.0, 220.0, 185.0, 2.4),
        (140.0, 260.0, 205.0, 2.8),
        (360.0, -120.0, 195.0, 2.2),
        (-340.0, -160.0, 175.0, 2.5),
        (20.0, -310.0, 215.0, 2.6),
        (-110.0, 380.0, 225.0, 2.3),
    ]

    def __init__(self, plys_dir: str, court_size_mm: float = 450.0):
        ensure_goat_and_cloud_plys(plys_dir)
        self.half_court = court_size_mm / 2.0
        cloud_p = os.path.join(plys_dir, "cloud_puffy.ply")
        self.cloud_mesh = pv.read(cloud_p) if os.path.exists(cloud_p) else None

        goat_parts = {}
        for part in ("body", "head", "leg_fl", "leg_fr", "leg_rl", "leg_rr"):
            src = "goat_leg.ply" if part.startswith("leg_") else f"goat_{part}.ply"
            p_path = os.path.join(plys_dir, src)
            if os.path.exists(p_path):
                goat_parts[part] = pv.read(p_path)

        self.goats = [
            GoatGrazingRig(goat_parts, pos_xy=xy, z_mm=-2.0, yaw_deg=yaw, scale=sc, phase=ph)
            for (xy, yaw, sc, ph) in self.GOAT_SPAWNS
        ]
        self.cloud_actors = []
        self.cloud_states = []
        self._aurora_grid = None
        self._aurora_actor = None
        self._time_s = 0.0

        self._init_aurora_geometry()

    @staticmethod
    def _rounded_square_loop(half_c: float, corner_r: float = 16.0, n_edge: int = 30, n_corner: int = 9):
        """모서리가 부드럽게 감기는 고해상도 둘레 좌표 및 외곽 법선 벡터 생성"""
        hi = half_c - corner_r
        pts, nrms = [], []
        for u in np.linspace(-hi, hi, n_edge, endpoint=False):
            pts.append((u, -half_c))
            nrms.append((0.0, -1.0))
        for a in np.linspace(-np.pi / 2.0, 0.0, n_corner, endpoint=False):
            pts.append((hi + corner_r * np.cos(a), -hi + corner_r * np.sin(a)))
            nrms.append((np.cos(a), np.sin(a)))
        for u in np.linspace(-hi, hi, n_edge, endpoint=False):
            pts.append((half_c, u))
            nrms.append((1.0, 0.0))
        for a in np.linspace(0.0, np.pi / 2.0, n_corner, endpoint=False):
            pts.append((hi + corner_r * np.cos(a), hi + corner_r * np.sin(a)))
            nrms.append((np.cos(a), np.sin(a)))
        for u in np.linspace(hi, -hi, n_edge, endpoint=False):
            pts.append((u, half_c))
            nrms.append((0.0, 1.0))
        for a in np.linspace(np.pi / 2.0, np.pi, n_corner, endpoint=False):
            pts.append((-hi + corner_r * np.cos(a), hi + corner_r * np.sin(a)))
            nrms.append((np.cos(a), np.sin(a)))
        for u in np.linspace(hi, -hi, n_edge, endpoint=False):
            pts.append((-half_c, u))
            nrms.append((-1.0, 0.0))
        for a in np.linspace(np.pi, 1.5 * np.pi, n_corner, endpoint=False):
            pts.append((-hi + corner_r * np.cos(a), -hi + corner_r * np.sin(a)))
            nrms.append((np.cos(a), np.sin(a)))

        pts.append(pts[0])
        nrms.append(nrms[0])
        return np.array(pts, dtype=np.float32), np.array(nrms, dtype=np.float32)

    def _init_aurora_geometry(self):
        self._aur_n_z = 18
        base_xy, base_nrm = self._rounded_square_loop(self.half_court + 1.5, corner_r=16.0, n_edge=30, n_corner=9)
        self._aur_n_loop = len(base_xy)
        self._aur_base_xy = base_xy
        self._aur_base_nrm = base_nrm
        self._aur_s = np.linspace(0.0, 2.0 * np.pi, self._aur_n_loop, dtype=np.float32)[None, :]
        self._aur_tz = np.linspace(0.0, 1.0, self._aur_n_z, dtype=np.float32)[:, None]
        self._aur_zero = np.zeros((self._aur_n_z, self._aur_n_loop), dtype=np.float32)

        faces = []
        n_l, n_z = self._aur_n_loop, self._aur_n_z
        pts_per_layer = n_l * n_z
        for layer_idx in range(2):
            off = layer_idx * pts_per_layer
            for zi in range(n_z - 1):
                for li in range(n_l - 1):
                    a = off + zi * n_l + li
                    b = a + 1
                    c = off + (zi + 1) * n_l + li
                    d = c + 1
                    faces.append([3, a, b, d])
                    faces.append([3, a, d, c])
        self._aur_faces = np.array(faces, dtype=np.int32)

    def _compute_aurora_verts_and_rgba(self, t_sec: float):
        """실제 극광처럼 하단 에메랄드-민트 발광 코어 + 세로 빛기둥 결 + 상단 딥블루 투명 소멸 계산"""
        s = self._aur_s
        tz = self._aur_tz
        zg = self._aur_zero
        bx = self._aur_base_xy[:, 0][None, :]
        by = self._aur_base_xy[:, 1][None, :]
        nx = self._aur_base_nrm[:, 0][None, :]
        ny = self._aur_base_nrm[:, 1][None, :]

        # [안쪽 메인 커튼] 부드러운 실크 물결 + 선명한 세로 빛기둥(Streak)
        sway1 = (
            3.5 * np.sin(4.0 * s + t_sec * 1.15 - tz * 1.4)
            + 1.8 * np.cos(9.0 * s - t_sec * 1.60 + tz * 2.0)
        ) * (tz ** 0.85)
        x1 = bx + nx * sway1
        y1 = by + ny * sway1
        z1 = -0.8 + tz * 66.0 + 2.4 * np.sin(5.0 * s + t_sec * 1.3) * tz

        rays1 = np.clip(
            0.46
            + 0.25 * np.sin(7.0 * s + t_sec * 0.95)
            + 0.18 * np.sin(17.0 * s - t_sec * 1.75 + 0.6 * np.sin(tz * 3.0))
            + 0.13 * np.cos(29.0 * s + t_sec * 2.35),
            0.05,
            1.0,
        )
        streak1 = rays1 ** 1.65
        env1 = (np.clip(tz / 0.13, 0.0, 1.0) ** 1.2) * (np.clip((1.0 - tz) / 0.87, 0.0, 1.0) ** 2.15)
        core1 = np.exp(-((tz - 0.16) / 0.12) ** 2) * (0.45 + 0.55 * streak1)

        alpha1 = zg + np.clip(env1 * (14.0 + 88.0 * streak1 + 36.0 * core1), 0.0, 118.0)
        r1 = zg + np.clip(20.0 + 26.0 * (1.0 - tz) + 128.0 * core1 + 32.0 * streak1 * (1.0 - tz), 0.0, 255.0)
        g1 = zg + np.clip(238.0 * (1.0 - 0.52 * tz) + 45.0 * core1, 0.0, 255.0)
        b1 = zg + np.clip(175.0 + 78.0 * tz + 35.0 * core1, 0.0, 255.0)

        # [바깥쪽 은은한 베일 커튼] 반대 방향으로 흐르며 입체감과 몽환적인 잔광 형성
        sway2 = (
            4.2 + 4.0 * np.cos(5.0 * s - t_sec * 0.85 + tz * 1.6)
            + 2.0 * np.sin(11.0 * s + t_sec * 1.35)
        ) * (0.25 + 0.75 * tz)
        x2 = bx + nx * sway2
        y2 = by + ny * sway2
        z2 = -0.8 + tz * 80.0 + 2.8 * np.cos(6.0 * s - t_sec * 1.0) * tz

        rays2 = np.clip(
            0.48 + 0.30 * np.cos(11.0 * s - t_sec * 1.25) + 0.22 * np.sin(23.0 * s + t_sec * 1.9),
            0.05,
            1.0,
        )
        env2 = np.clip(tz / 0.16, 0.0, 1.0) * (np.clip((1.0 - tz) / 0.84, 0.0, 1.0) ** 2.35)
        alpha2 = zg + np.clip(env2 * (8.0 + 46.0 * (rays2 ** 1.8)), 0.0, 56.0)
        r2 = zg + np.clip(24.0 + 28.0 * rays2, 0.0, 255.0)
        g2 = zg + np.clip(195.0 * (1.0 - 0.46 * tz) + 25.0 * rays2, 0.0, 255.0)
        b2 = zg + np.clip(215.0 + 40.0 * tz, 0.0, 255.0)

        v1 = np.stack([x1, y1, z1], axis=-1).reshape(-1, 3)
        v2 = np.stack([x2, y2, z2], axis=-1).reshape(-1, 3)
        c1 = np.stack([r1, g1, b1, alpha1], axis=-1).reshape(-1, 4)
        c2 = np.stack([r2, g2, b2, alpha2], axis=-1).reshape(-1, 4)

        return np.vstack([v1, v2]).astype(np.float32), np.vstack([c1, c2]).astype(np.uint8)

    def _build_aurora_mesh(self):
        verts, rgba = self._compute_aurora_verts_and_rgba(0.0)
        grid = pv.PolyData(verts, self._aur_faces)
        grid.point_data["RGBA"] = rgba
        return grid

    def add_to_plotter(self, plotter: QtInteractor):
        plotter.set_background("#bae6fd", top="#0284c7")
        try:
            plotter.enable_depth_peeling(number_of_peels=4, occlusion_ratio=0.0)
        except Exception:
            pass

        meadow = pv.Plane(
            center=(0.0, 0.0, -2.5), direction=(0.0, 0.0, 1.0),
            i_size=2600.0, j_size=2600.0, i_resolution=16, j_resolution=16
        )
        plotter.add_mesh(meadow, color="#4d9b38", smooth_shading=True, name="scenery_meadow", render=False)

        self._aurora_grid = self._build_aurora_mesh()
        self._aurora_actor = plotter.add_mesh(
            self._aurora_grid,
            scalars="RGBA",
            rgba=True,
            lighting=False,
            smooth_shading=True,
            name="scenery_aurora",
            render=False,
        )

        self.cloud_actors = []
        self.cloud_states = []
        if self.cloud_mesh is not None:
            for idx, (cx, cy, cz, sc) in enumerate(self.CLOUD_SPAWNS):
                cm = self.cloud_mesh.copy()
                cm.scale([sc, sc, sc * 0.75], inplace=True)
                act = plotter.add_mesh(
                    cm,
                    scalars="RGBA" if "RGBA" in cm.point_data else "RGB",
                    rgb=True,
                    smooth_shading=True,
                    name=f"scenery_cloud_{idx}",
                    render=False,
                )
                act.SetPosition(cx, cy, cz)
                self.cloud_actors.append(act)
                self.cloud_states.append([cx, cy, cz, 8.0 + 2.5 * (idx % 3)])

        for idx, goat in enumerate(self.goats):
            goat.add_to_plotter(plotter, prefix=f"scenery_goat_{idx}")

    def step(self, dt: float = 0.04):
        self._time_s += dt

        for act, st in zip(self.cloud_actors, self.cloud_states):
            st[0] += st[3] * dt
            if st[0] > 650.0:
                st[0] = -650.0
            act.SetPosition(st[0], st[1], st[2] + 3.0 * np.sin(self._time_s * 0.8 + st[1] * 0.01))

        for goat in self.goats:
            goat.step(dt=dt)

        if self._aurora_grid is not None:
            verts, rgba = self._compute_aurora_verts_and_rgba(self._time_s)
            self._aurora_grid.points[:] = verts
            self._aurora_grid.point_data["RGBA"][:] = rgba
            self._aurora_grid.Modified()