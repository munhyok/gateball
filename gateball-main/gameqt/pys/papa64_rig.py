#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""김사장(Papa64) 말렛 어드레스 및 스윙 관절 애니메이션 모듈"""

import os
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from ply_builder import PAPA64_RIG_VERSION, build_papa64_plys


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
        build_papa64_plys(self.base_dir)

    def add_to_plotter(self, plotter: QtInteractor, prefix: str = "papa64"):
        self.actors = {}
        for p, mesh in self.meshes.items():
            s_col = "RGBA" if "RGBA" in mesh.point_data else "RGB"
            self.actors[p] = plotter.add_mesh(
                mesh, scalars=s_col, rgb=True, smooth_shading=False, specular=0.18, name=f"{prefix}_{p}", render=False
            )
        self.apply_pose()

    def set_visibility(self, visible: bool):
        vis = bool(visible)
        for act in self.actors.values():
            act.SetVisibility(vis)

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
        cx, sx = np.cos(rx), np.sin(rx)
        cy, sy = np.cos(ry), np.sin(ry)
        cz, sz = np.cos(rz), np.sin(rz)
        return np.array([
            [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx, tx],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx, ty],
            [-sy,     cy * sx,                cy * cx,                tz],
            [0.0,     0.0,                    0.0,                    1.0],
        ], dtype=np.float64)

    def apply_pose(self):
        if not self.actors:
            return
        sc = self.scale
        wx, wy, wz = self.pos_xyz
        M_root = self._mat4(wx, wy, wz, 0.0, 0.0, self.yaw_deg)

        hip_z = 11.4
        trx = try_ = trz = hrx = hry = hrz = sh_dz = 0.0
        al_rot, ar_rot = (15.0, 0.0, 0.0), (15.0, 0.0, 0.0)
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
            if p in mats:
                act.user_matrix = mats[p]