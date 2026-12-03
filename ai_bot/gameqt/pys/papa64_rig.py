#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Papa64 캐릭터 모델링, 말렛 각도, 어드레스 & 스윙 관절 애니메이션 전용 모듈"""

import os
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from assets_3d import _MeshBuilder, _make_lathe_profile, _make_sharp_box, _write_binary_ply

PAPA64_RIG_VERSION = "v3_n64_mallet_front_fixed"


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
        self.state = "address"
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
        for p_name, is_r in (("papa64_arm_l.ply", False), ("papa64_arm_r.ply", True)):
            mb = _MeshBuilder()
            sx = 1.0 if is_r else -1.0
            mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(2.6, -4.2), (2.8, -1.5), (2.5, 1.2)], 9), POLO)
            mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(1.95, -9.2), (2.25, -6.2), (2.2, -3.8)], 9), SKIN)
            if is_r:
                mb.add_part(*_make_lathe_profile(sx * 0.6, 0.0, [(2.18, -9.6), (2.22, -8.1)], 10), RED, shade_ao=False)
            mb.add_part(*self._lp_ellipsoid(sx * 0.6, 0.4, -10.8, 2.4, 2.5, 2.3, 5, 8), SKIN)
            if is_r:
                grip_origin = (0.2, 1.2, -10.6)
                shaft_rot = (26.0, 0.0, 0.0)
                vsh, fsh = _make_lathe_profile(0.0, 0.0, [(0.55, -21.5), (0.55, -1.0), (0.88, 3.2)], 8)
                mb.add_part(self._xf(vsh, shaft_rot, grip_origin), fsh, SHAFT, shade_ao=False)

                tip = self._xf(np.array([[0.0, 0.0, -21.5]], dtype=np.float32), shaft_rot, grip_origin)[0]
                vmh, fmh = _make_lathe_profile(0.0, 0.0, [(2.3, -5.2), (2.3, 5.2)], 12)
                mb.add_part(self._xf(vmh, (0.0, 90.0, 0.0), tip), fmh, VISOR)
                for fx in (-5.4, 5.4):
                    vc, fc = _make_lathe_profile(0.0, 0.0, [(2.38, -0.45), (2.38, 0.45)], 12)
                    mb.add_part(self._xf(vc, (0.0, 90.0, 0.0), tip + np.array([fx, 0.0, 0.0], dtype=np.float32)), fc, GOLD, shade_ao=False)
            _write_binary_ply(os.path.join(self.base_dir, p_name), *mb.build())

        # 4) Legs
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
        bx, by = float(ball_xy[0]), float(ball_xy[1])
        fx, fy = float(np.cos(aim_rad)), float(np.sin(aim_rad))
        rx, ry = fy, -fx

        stand_dist = 23.5 * self.scale
        back_offset = -2.0 * self.scale
        px = bx - rx * stand_dist + fx * back_offset
        py = by - ry * stand_dist + fy * back_offset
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

        hip_z = 11.4
        trx = try_ = trz = hrx = hry = hrz = sh_dz = 0.0
        al_rot, ar_rot = (15.0, 0.0, 0.0), (15.0, 0.0, 0.0)
        # ValueError 수정 완료!
        ll_rot = (0.0, 0.0, 0.0)
        lr_rot = (0.0, 0.0, 0.0)

        if self.state == "address":
            s = float(np.sin(self.phase))
            hip_z = 11.35 + 0.16 * s
            sh_dz = 0.25 * max(0.0, s)
            trx = -18.0 + 0.8 * s
            hrx = -8.0 - 0.8 * s
            hrz = 20.0
            ar_rot = (30.0, -18.0, -8.0)
            al_rot = (32.0, 22.0, 12.0)
            ll_rot = (4.0, -4.0, 0.0)
            lr_rot = (4.0, 4.0, 0.0)

        elif self.state == "swing":
            u = float(np.clip(self.swing_progress, 0.0, 1.0))
            if u < 0.42:
                t = u / 0.42
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = -18.0 - 52.0 * e
                trz = -24.0 * e
            elif u < 0.68:
                t = (u - 0.42) / 0.26
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = -70.0 + 132.0 * e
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