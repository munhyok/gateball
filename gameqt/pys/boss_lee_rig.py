#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이경영 캐릭터 왕손바닥 스윙 및 적색 타격 이펙트 모듈"""

import os
import numpy as np

try:
    import pyvista as pv
    from pyvistaqt import QtInteractor
except ImportError:
    pv = None
    QtInteractor = object

from ply_builder import BOSS_RIG_VERSION, _MeshBuilder, _lp_spike, _smooth_ellipsoid, build_boss_lee_plys


class BossLeeCharacterRig:
    PART_NAMES = ("torso", "head", "glasses", "arm_l", "arm_r_palm", "leg_l", "leg_r")

    def __init__(self, base_dir: str, scale: float = 1.08, wear_glasses: bool = True):
        self.base_dir = base_dir
        self.scale = float(scale)
        self.wear_glasses = bool(wear_glasses)
        self.ensure_assets()

        self.meshes = {}
        if pv is not None:
            for p in self.PART_NAMES:
                ply_path = os.path.join(self.base_dir, f"lgy_{p}.ply")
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
        self._last_ball_xyz = [0.0, 0.0, 4.0]
        self._aim_rad = 0.0

        self._fx_burst_actor = None
        self._fx_ring_actor = None
        self._fx_timer = 0.0
        self._fx_duration = 0.38
        self._fx_triggered_this_swing = False
        self._fx_origin_xyz = [0.0, 0.0, 4.0]

    def ensure_assets(self):
        os.makedirs(self.base_dir, exist_ok=True)
        stamp = os.path.join(self.base_dir, ".boss_lee_version")
        needed = [os.path.join(self.base_dir, f"lgy_{p}.ply") for p in self.PART_NAMES]
        if os.path.exists(stamp) and all(os.path.exists(f) for f in needed):
            try:
                with open(stamp, "r", encoding="utf-8") as fp:
                    if fp.read().strip() == BOSS_RIG_VERSION:
                        return
            except Exception:
                pass
        build_boss_lee_plys(self.base_dir)

    def _build_red_impact_burst_mesh(self):
        mb = _MeshBuilder()
        mb.add_part(*_smooth_ellipsoid(0, 0, 0, 4.6, 4.6, 3.3, 10, 16), [255, 115, 45, 245], shade_ao=False)
        for i in range(12):
            ang = (2.0 * np.pi * i) / 12.0
            elev = 0.22 if (i % 2 == 0) else 0.48
            length = 17.5 if (i % 2 == 0) else 12.5
            tip = (
                length * np.cos(ang) * np.cos(elev),
                length * np.sin(ang) * np.cos(elev),
                length * np.sin(elev) + 1.5,
            )
            base = (1.8 * np.cos(ang), 1.8 * np.sin(ang), 0.5)
            col = [255, 45, 35, 235] if (i % 2 == 0) else [210, 18, 28, 215]
            mb.add_part(*_lp_spike(base, tip, radius=1.9, n_seg=8), col, shade_ao=False)

        V, F, _, C = mb.build()
        pv_faces = np.hstack([np.full((len(F), 1), 3, dtype=np.int32), F]).ravel()
        mesh = pv.PolyData(V, pv_faces)
        mesh.point_data["RGBA"] = C
        return mesh

    def add_to_plotter(self, plotter: QtInteractor, prefix: str = "boss_lee"):
        self.actors = {}
        for p, mesh in self.meshes.items():
            if p == "glasses":
                self.actors[p] = plotter.add_mesh(
                    mesh, scalars="RGBA", rgba=True, smooth_shading=True,
                    specular=0.55, specular_power=36, name=f"{prefix}_{p}", render=False
                )
            else:
                s_col = "RGBA" if "RGBA" in mesh.point_data else "RGB"
                self.actors[p] = plotter.add_mesh(
                    mesh, scalars=s_col, rgb=True, smooth_shading=True,
                    specular=0.26, specular_power=24, name=f"{prefix}_{p}", render=False
                )

        self._fx_burst_actor = plotter.add_mesh(
            self._build_red_impact_burst_mesh(), scalars="RGBA", rgba=True,
            lighting=False, smooth_shading=True, name=f"{prefix}_red_burst", render=False
        )
        ring_mesh = pv.Disc(center=(0.0, 0.0, 0.0), inner=7.5, outer=12.5, normal=(0, 0, 1), c_res=40)
        self._fx_ring_actor = plotter.add_mesh(
            ring_mesh, color="#ff1e1e", opacity=0.88, lighting=False, name=f"{prefix}_red_ring", render=False
        )
        self._fx_burst_actor.SetVisibility(False)
        self._fx_ring_actor.SetVisibility(False)
        self.apply_pose()

    def set_glasses_visible(self, wear: bool):
        self.wear_glasses = bool(wear)
        if "glasses" in self.actors:
            head_vis = self.actors["head"].GetVisibility() if "head" in self.actors else True
            self.actors["glasses"].SetVisibility(bool(self.wear_glasses and head_vis))

    def set_visibility(self, visible: bool):
        vis = bool(visible)
        for p, act in self.actors.items():
            act.SetVisibility(vis and self.wear_glasses if p == "glasses" else vis)
        if not vis:
            if self._fx_burst_actor is not None:
                self._fx_burst_actor.SetVisibility(False)
            if self._fx_ring_actor is not None:
                self._fx_ring_actor.SetVisibility(False)

    def place_for_address(self, ball_xy, aim_rad: float, surface_z_fn):
        bx, by = float(ball_xy[0]), float(ball_xy[1])
        bz = float(surface_z_fn(bx, by))
        self._last_ball_xyz = [bx, by, bz + 4.0]
        self._aim_rad = float(aim_rad)

        fx, fy = float(np.cos(aim_rad)), float(np.sin(aim_rad))
        rx, ry = fy, -fx

        stand_dist = 19.8 * self.scale
        back_offset = -2.5 * self.scale
        px = bx - rx * stand_dist + fx * back_offset
        py = by - ry * stand_dist + fy * back_offset
        pz = max(float(surface_z_fn(px, py)), bz - 1.5)

        self.pos_xyz = [px, py, pz]
        self.yaw_deg = float(np.rad2deg(np.arctan2(-rx, ry)))

    def trigger_swing(self):
        if self.state != "swing":
            self.state = "swing"
            self.swing_progress = 0.0
            self._fx_triggered_this_swing = False

    def _trigger_red_impact_fx(self):
        self._fx_timer = self._fx_duration
        self._fx_origin_xyz = list(self._last_ball_xyz)
        if self._fx_burst_actor is not None:
            self._fx_burst_actor.SetVisibility(True)
        if self._fx_ring_actor is not None:
            self._fx_ring_actor.SetVisibility(True)
        self._update_red_impact_fx()

    def _update_red_impact_fx(self):
        if self._fx_timer <= 0.0:
            if self._fx_burst_actor is not None:
                self._fx_burst_actor.SetVisibility(False)
            if self._fx_ring_actor is not None:
                self._fx_ring_actor.SetVisibility(False)
            return

        u = 1.0 - (self._fx_timer / max(self._fx_duration, 1e-4))
        bx, by, bz = self._fx_origin_xyz
        aim_deg = float(np.rad2deg(self._aim_rad))

        if self._fx_burst_actor is not None:
            sc_b = (0.45 + 1.95 * (u ** 0.55)) * self.scale
            M_b = self._mat4(bx, by, bz + 1.5, 0.0, 0.0, aim_deg + u * 35.0)
            M_b[:3, :3] *= sc_b
            self._fx_burst_actor.user_matrix = M_b
            try:
                self._fx_burst_actor.GetProperty().SetOpacity(float(np.clip(1.0 - u ** 1.3, 0.0, 1.0)))
            except Exception:
                pass

        if self._fx_ring_actor is not None:
            sc_r = (0.35 + 2.65 * (u ** 0.65)) * self.scale
            M_r = self._mat4(bx, by, bz - 2.2, 0.0, 0.0, 0.0)
            M_r[:3, :3] *= sc_r
            self._fx_ring_actor.user_matrix = M_r
            try:
                self._fx_ring_actor.GetProperty().SetOpacity(float(np.clip(0.92 * (1.0 - u), 0.0, 1.0)))
            except Exception:
                pass

    def step_animation(self, dt: float = 0.04, swing_duration_s: float = 0.62) -> bool:
        finished_swing = False
        if self.state == "swing":
            prev_u = self.swing_progress
            self.swing_progress += dt / max(swing_duration_s, 0.2)
            if not self._fx_triggered_this_swing and prev_u < 0.56 <= self.swing_progress:
                self._fx_triggered_this_swing = True
                self._trigger_red_impact_fx()

            if self.swing_progress >= 1.0:
                self.swing_progress = 0.0
                self.state = "address"
                finished_swing = True
        else:
            self.phase += dt * 3.0

        if self._fx_timer > 0.0:
            self._fx_timer = max(0.0, self._fx_timer - dt)
            self._update_red_impact_fx()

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
        al_rot = (18.0, 15.0, 10.0)
        ar_rot = (22.0, -10.0, -6.0)
        ll_rot = (0.0, 0.0, 0.0)
        lr_rot = (0.0, 0.0, 0.0)

        if self.state == "address":
            s = float(np.sin(self.phase))
            hip_z = 11.2 + 0.18 * s
            sh_dz = 0.25 * max(0.0, s)
            trx = -18.0 + 0.8 * s
            hrx = -6.0 - 0.7 * s
            hry = -4.0
            hrz = 16.0
            ar_rot = (34.0, -14.0 + 3.0 * s, -6.0)
            al_rot = (-12.0, 26.0, 28.0)
            ll_rot = (4.0, -5.0, 0.0)
            lr_rot = (4.0, 5.0, 0.0)

        elif self.state == "swing":
            u = float(np.clip(self.swing_progress, 0.0, 1.0))
            if u < 0.40:
                t = u / 0.40
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = -14.0 - 72.0 * e
                trz = -34.0 * e
            elif u < 0.66:
                t = (u - 0.40) / 0.26
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = -86.0 + 160.0 * e
                trz = -34.0 + 72.0 * e
            else:
                t = (u - 0.66) / 0.34
                e = t * t * (3.0 - 2.0 * t)
                swing_ry = 74.0 * (1.0 - e) + (-14.0) * e
                trz = 38.0 * (1.0 - e)

            trx = -19.0
            hrx = -5.0
            hry = -4.0
            hrz = 16.0 + 0.45 * trz
            ar_rot = (34.0, swing_ry, -6.0)
            al_rot = (-10.0, 30.0, 24.0)
            ll_rot = (5.0, -6.0, 0.0)
            lr_rot = (5.0, 6.0, 0.0)

        M_pelvis = M_root @ self._mat4(0.0, 0.0, hip_z * sc)
        M_torso = M_pelvis @ self._mat4(0.0, 0.0, 0.0, trx, try_, trz)
        M_head = M_torso @ self._mat4(0.0, 0.0, (14.8 + 0.4 * sh_dz) * sc, hrx, hry, hrz)

        mats = {
            "torso": M_torso,
            "head": M_head,
            "glasses": M_head,
            "arm_l": M_torso @ self._mat4(-5.9 * sc, 1.4 * sc, (10.8 + sh_dz) * sc, *al_rot),
            "arm_r_palm": M_torso @ self._mat4(+5.8 * sc, 2.0 * sc, (10.6 + sh_dz) * sc, *ar_rot),
            "leg_l": M_pelvis @ self._mat4(-3.5 * sc, 0.0, 0.0, *ll_rot),
            "leg_r": M_pelvis @ self._mat4(+3.5 * sc, 0.0, 0.0, *lr_rot),
        }
        for p, act in self.actors.items():
            if p in mats:
                act.user_matrix = mats[p]