#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""듀얼캠 융합, 공 궤적 기록, 게이트/골스틱 통과 판정 및 턴 상태 전환 모듈"""

import time
from typing import Optional
import cv2
import numpy as np
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QDockWidget

import game_config as cfg
from cam2_ball_detector import Cam2BallDetector
from camera_dialogs import Cam2DebugDashboard
from play_loop_mixin import PlayLoopMixin


class TurnRulesMixin(PlayLoopMixin):
    TRACK_BASE_JUMP_MM = 58.0
    TRACK_MISS_EXPAND_MM = 28.0
    TRACK_MAX_JUMP_CAP_MM = 280.0
    TRACK_MIN_STEP_MM = 2.5
    TRACK_SPIKE_JUMP_MM = 26.0
    TRACK_SPIKE_CLUSTER_MM = 22.0
    AIMING_RESCAN_INTERVAL_S = 1.0
    POWER_SHOT_CUTIN_DIST_MM = 135.0
    AIMING_SFX_BY_CHARACTER = {
        "lee": "mymood.wav",
    }
    SHOT_SFX_BY_CHARACTER = {
        "lee": "youngcha.wav",
        "karina": "karina.wav",
    }

    def _play_character_sfx(self, mapping: dict):
        if not hasattr(self, "_play_sfx_nonblocking"):
            return
        char_key = str(getattr(self, "selected_character", "kim") or "kim").lower()
        wav_name = mapping.get(char_key)
        if wav_name:
            self._play_sfx_nonblocking(wav_name)

    def _play_character_aiming_sfx(self):
        self._play_character_sfx(self.AIMING_SFX_BY_CHARACTER)

    def _play_character_shot_sfx(self):
        self._play_character_sfx(self.SHOT_SFX_BY_CHARACTER)

    def _is_ai_turn(self) -> bool:
        return (
            getattr(self, "game_mode", "PRACTICE") in ("AI_VS_HUMAN", "AI_SOLO")
            and getattr(self, "current_turn_type", "HUMAN") == "AI_BOT"
        )

    def _is_dual_ball_mode(self) -> bool:
        return getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN"

    def _active_ball_xy(self):
        if self._is_dual_ball_mode() and self._is_ai_turn():
            return getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
        return getattr(self, "locked_ball_xy_mm", (-120.0, -120.0))

    def _opponent_ball_xy(self):
        if not self._is_dual_ball_mode():
            return None
        if self._is_ai_turn():
            return getattr(self, "locked_ball_xy_mm", (-120.0, -120.0))
        return getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))

    def _set_active_ball_xy(self, xy):
        nx, ny = float(xy[0]), float(xy[1])
        if self._is_dual_ball_mode() and self._is_ai_turn():
            self.ai_locked_ball_xy_mm = (nx, ny)
            self.ai_ever_ball_found = True
            self.ai_last_valid_ball_xy_mm = (nx, ny)
        else:
            self.locked_ball_xy_mm = (nx, ny)
            self.ever_ball_found = True
            self.last_valid_ball_xy_mm = (nx, ny)

    def _set_active_ball_actor_pose(self, bx: float, by: float, roll_deg: float = 0.0, move_yaw_deg: float = 0.0):
        if self._is_dual_ball_mode() and self._is_ai_turn():
            if hasattr(self, "_set_ai_ball_actor_pose"):
                self._set_ai_ball_actor_pose(bx, by, roll_deg=roll_deg, move_yaw_deg=move_yaw_deg)
        elif hasattr(self, "_set_ball_actor_pose"):
            self._set_ball_actor_pose(bx, by, roll_deg=roll_deg, move_yaw_deg=move_yaw_deg)

    def _resolve_first_turn_type(self) -> str:
        mode = getattr(self, "game_mode", "PRACTICE")
        if mode == "AI_SOLO":
            return "AI_BOT"
        if mode == "AI_VS_HUMAN":
            pref = str(getattr(self, "ai_first_turn", "HUMAN")).upper()
            if pref == "RANDOM":
                return str(np.random.choice(["HUMAN", "AI_BOT"]))
            return "AI_BOT" if pref == "AI_BOT" else "HUMAN"
        return "HUMAN"

    def _active_stage(self) -> int:
        return int(self.ai_target_stage if self._is_ai_turn() else self.next_target_stage)

    def _active_target_stage(self) -> int:
        return self._active_stage()

    def _suggest_aim_angle_to_next_target(self, from_xy, target_stage: Optional[int] = None) -> float:
        bx, by = float(from_xy[0]), float(from_xy[1])
        tx, ty = 0.0, 0.0
        stage = int(target_stage) if target_stage is not None else self._active_target_stage()
        gates_map = getattr(self, "locked_gates_pose_mm", {}) or {}
        if stage in (1, 2, 3) and stage in gates_map:
            gx, gy, yaw_deg = gates_map[stage]
            tx, ty = float(gx), float(gy)
            rad = np.deg2rad(float(yaw_deg))
            ux, uy = float(np.cos(rad)), float(np.sin(rad))
            nx, ny = -uy, ux
            tang = (bx - tx) * ux + (by - ty) * uy
            norm = (bx - tx) * nx + (by - ty) * ny
            direct_entry_ok = abs(norm) >= 12.0 and (abs(tang) / abs(norm)) <= float(np.tan(np.deg2rad(55.0)))
            if not direct_entry_ok:
                side = 1.0 if norm >= 0.0 else -1.0
                limit = (float(getattr(self, "size_mm", 450.0)) / 2.0) - float(getattr(cfg, "WALL_SAFE_MARGIN_MM", 22.0))
                best_entry = None
                for off in (55.0, 45.0, 75.0):
                    cx = float(np.clip(tx + side * off * nx, -limit, limit))
                    cy = float(np.clip(ty + side * off * ny, -limit, limit))
                    if float(np.hypot(cx - bx, cy - by)) < 15.0:
                        continue
                    if not hasattr(self, "_is_point_safe_for_robot") or self._is_point_safe_for_robot(cx, cy)[0]:
                        best_entry = (cx, cy)
                        break
                if best_entry is not None:
                    tx, ty = best_entry
        elif stage == 4:
            px, py = getattr(self, "locked_pole_xy_mm", (0.0, 0.0))
            tx, ty = float(px), float(py)

        dx, dy = tx - bx, ty - by
        dist_mm = float(np.hypot(dx, dy))
        if dist_mm < 1e-3:
            return 45.0
        base_aim = float(np.rad2deg(np.arctan2(dy, dx)) % 360.0)

        if hasattr(self, "_is_aim_blocked_by_plants") and getattr(self, "locked_plants", None):
            check_dist = min(110.0, max(45.0, dist_mm))
            if self._is_aim_blocked_by_plants((bx, by), base_aim, max_dist_mm=check_dist) is not None:
                for off in (12.0, -12.0, 24.0, -24.0, 36.0, -36.0, 48.0, -48.0, 64.0, -64.0, 80.0, -80.0):
                    cand_aim = float((base_aim + off) % 360.0)
                    if self._is_aim_blocked_by_plants((bx, by), cand_aim, max_dist_mm=check_dist) is None:
                        return cand_aim
        return base_aim

    def _get_cam_detector(self, cam_tag: str) -> Cam2BallDetector:
        attr = "_cam1_ball_detector" if cam_tag == "CAM1" else "_cam2_ball_detector"
        det = getattr(self, attr, None)
        if det is None:
            det = Cam2BallDetector()
            setattr(self, attr, det)
        return det

    def _get_cam2_detector(self) -> Cam2BallDetector:
        return self._get_cam_detector("CAM2")

    def _invalidate_cam_detector(self, cam_tag: str):
        dirty_attr = "_cam1_gates_dirty" if cam_tag == "CAM1" else "_cam2_gates_dirty"
        raw_attr = "_last_cam1_ball_raw_px" if cam_tag == "CAM1" else "_last_cam2_ball_raw_px"
        det_attr = "_cam1_ball_detector" if cam_tag == "CAM1" else "_cam2_ball_detector"
        setattr(self, dirty_attr, True)
        setattr(self, raw_attr, None)
        if cam_tag == "CAM2":
            self._cam2_pole_px = None
        det = getattr(self, det_attr, None)
        if det is not None:
            det.invalidate()

    def _invalidate_cam2_detector(self):
        self._invalidate_cam_detector("CAM2")

    def _invalidate_cam1_detector(self):
        self._invalidate_cam_detector("CAM1")

    def _ensure_cam2_debug_dock(self):
        dock = getattr(self, "cam2_debug_dock", None)
        if dock is not None:
            return dock
        dock = QDockWidget("📷 CAM2 공 추적 디버그 대시보드", self)
        dock.setObjectName("cam2_debug_dock")
        dock.setAllowedAreas(Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
        dock.setFeatures(
            QDockWidget.DockWidgetClosable
            | QDockWidget.DockWidgetMovable
            | QDockWidget.DockWidgetFloatable
        )
        dock.setMinimumWidth(380)
        dash = Cam2DebugDashboard(dock, on_rescan=self._on_cam2_debug_rescan_clicked)
        dash.ai_color_changed.connect(self._on_cam2_debug_color_changed)
        dock.setWidget(dash)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        dock.hide()
        dock.visibilityChanged.connect(self._on_cam2_debug_dock_visibility_changed)
        self.cam2_debug_dock = dock
        self.cam2_debug_dashboard = dash
        if not hasattr(self, "cam2_ai_color_mode"):
            self.cam2_ai_color_mode = dash.selected_ai_color()
        return dock

    def _on_cam2_debug_color_changed(self, color_mode: str):
        self.cam2_ai_color_mode = str(color_mode or "PURPLE").upper()
        self._last_cam2_debug_render_t = 0.0
        if self._is_cam2_debug_visible():
            _, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
            self._tick_cam2_debug_window(bgr2 if real2 else None, None, force=True)

    def _on_cam2_debug_dock_visibility_changed(self, visible: bool):
        if getattr(self, "_is_closing", False):
            return
        self.cam2_debug_enabled = bool(visible)
        if hasattr(self, "_reposition_overlays"):
            QTimer.singleShot(20, self._reposition_overlays)
        if hasattr(self, "_reposition_play_hud"):
            QTimer.singleShot(20, self._reposition_play_hud)

    def _is_cam2_debug_visible(self) -> bool:
        dock = getattr(self, "cam2_debug_dock", None)
        return bool(dock is not None and dock.isVisible())

    def _on_cam2_debug_rescan_clicked(self):
        self._cam2_gates_dirty = True
        self._cam2_pts2_auto_aligned = False
        self._last_cam2_debug_render_t = 0.0
        _, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
        if real2 and bgr2 is not None and len(getattr(self, "pts2", [])) == 4:
            dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
            M_bgr2 = cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)
            self._detect_ball_on_cam2(bgr2=bgr2, M_bgr2=M_bgr2, refresh_gates=True, use_local_first=False)

    def _set_cam2_debug_enabled(self, enabled: bool):
        dock = self._ensure_cam2_debug_dock()
        show = bool(enabled)
        self.cam2_debug_enabled = show
        dock.setVisible(show)
        if show:
            dock.raise_()
            try:
                self.resizeDocks([dock], [420], Qt.Horizontal)
            except Exception:
                pass
            self._last_cam2_debug_render_t = 0.0
            _, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
            self._tick_cam2_debug_window(bgr2 if real2 else None, None, force=True)

    def _update_cam2_debug_window(self, res: dict, b2_found: bool, raw_xy, cand, orange_cand=None):
        dash = getattr(self, "cam2_debug_dashboard", None)
        if dash is None or not self._is_cam2_debug_visible():
            return
        views = res.get("debug_views") or {}
        if not views:
            return
        all_ai_cands = list(res.get("orange_candidates") or [])
        if orange_cand is not None and orange_cand not in all_ai_cands:
            all_ai_cands.insert(0, orange_cand)

        det = getattr(self, "_cam2_ball_detector", None)
        if det is not None and "02 Gates" in views:
            views = dict(views)
            views["09 Final"] = det.build_final_view(
                views["02 Gates"],
                cand if b2_found else None,
                all_ai_cands,
            )
        elapsed = float(res.get("elapsed_ms", 0.0))
        gates_n = int(res.get("gates_count", 0))
        if b2_found and cand is not None:
            status = (
                f"{cand['mode']} | conf={cand['conf']:.2f} | "
                f"raw=({cand['x']:.1f},{cand['y']:.1f}) | "
                f"mm=({raw_xy[0]:.1f},{raw_xy[1]:.1f}) | "
                f"gates={gates_n} | {elapsed:.1f}ms"
            )
            badge = {"found": True, "mode": cand["mode"], "conf": cand["conf"], "elapsed_ms": elapsed}
        else:
            status = f"NOT FOUND | gates={gates_n} | {elapsed:.1f}ms"
            badge = {"found": False, "mode": "NONE", "conf": 0.0, "elapsed_ms": elapsed}

        if all_ai_cands:
            seen_c = set()
            ai_parts = []
            for oc in all_ai_cands:
                cname = str(oc.get("color", "ORANGE") or "ORANGE").upper()
                if cname in seen_c:
                    continue
                seen_c.add(cname)
                hue_str = f" H{oc['hue']:.0f}/S{oc.get('sat', 0):.0f}" if "hue" in oc else ""
                ai_parts.append(f"{cname}({oc['conf']:.2f}{hue_str})")
            status += " | " + " ".join(ai_parts)
        else:
            test_mode = str(getattr(self, "cam2_ai_color_mode", "PURPLE") or "PURPLE").upper()
            status += f" | {test_mode}: NONE"
        dash.update_views(views, status, badge_info=badge)
        self._last_cam2_debug_render_t = time.monotonic()

    def _tick_cam2_debug_window(self, bgr2, M_bgr2=None, force: bool = False):
        if not self._is_cam2_debug_visible():
            return
        now = time.monotonic()
        last_t = float(getattr(self, "_last_cam2_debug_render_t", 0.0))
        if not force and (now - last_t) < 0.09:
            return
        dash = getattr(self, "cam2_debug_dashboard", None)
        if dash is None:
            return
        pts2 = getattr(self, "pts2", None)
        if bgr2 is None:
            dash.update_views({}, "CAM2 영상 신호 대기 중...", badge_info={"found": False, "mode": "NO_SIG"})
            self._last_cam2_debug_render_t = now
            return
        if pts2 is None or len(pts2) != 4:
            dash.update_views({}, "CAM2 4모서리(pts2) 캘리브레이션 대기 중...", badge_info={"found": False, "mode": "NO_ROI"})
            self._last_cam2_debug_render_t = now
            return
        if M_bgr2 is None:
            dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
            M_bgr2 = cv2.getPerspectiveTransform(np.array(pts2, dtype=np.float32), dst_warp)
        self._detect_ball_on_cam2(bgr2=bgr2, M_bgr2=M_bgr2, use_local_first=False)

    def _raw_px_to_warp_and_mm(self, cam_tag: str, raw_x: float, raw_y: float, M_bgr):
        warp_pt = cv2.perspectiveTransform(
            np.array([[[float(raw_x), float(raw_y)]]], dtype=np.float32), M_bgr
        )[0][0]
        u, v = float(warp_pt[0]), float(warp_pt[1])
        warp_sz = float(getattr(self, "warp_size", 480) or 480)
        sz_mm = float(getattr(self, "size_mm", 450.0) or 450.0)
        lin_xy = (
            float((u / warp_sz) * sz_mm - (sz_mm / 2.0)),
            float((sz_mm / 2.0) - (v / warp_sz) * sz_mm),
        )
        if cam_tag == "CAM2":
            H_mat = getattr(self, "H_cam2_to_mm", None)
            if H_mat is not None:
                mapped = cv2.perspectiveTransform(
                    np.array([[[u, v]]], dtype=np.float32), H_mat
                )[0][0]
                xy_mm = (
                    float(np.clip(mapped[0], -225.0, 225.0)),
                    float(np.clip(mapped[1], -225.0, 225.0)),
                )
            else:
                xy_mm = lin_xy
            return (u, v), lin_xy, xy_mm

        if getattr(self, "ball_calib_done", False) and hasattr(self, "apply_ball_calibration_mm"):
            cal_xy = self.apply_ball_calibration_mm(lin_xy)
            xy_mm = (float(cal_xy[0]), float(cal_xy[1]))
        else:
            xy_mm = lin_xy
        return (u, v), lin_xy, xy_mm

    def _cam2_raw_px_to_warp_and_mm(self, raw_x: float, raw_y: float, M_bgr2):
        uv, _, xy_mm = self._raw_px_to_warp_and_mm("CAM2", raw_x, raw_y, M_bgr2)
        return uv, xy_mm

    def _run_raw_cam_ball_detector(
        self,
        cam_tag: str,
        bgr: np.ndarray,
        pts,
        M_bgr,
        refresh_gates: bool = False,
        use_local_first: bool = True,
        include_debug_views: bool = False,
    ):
        det = self._get_cam_detector(cam_tag)
        dirty_attr = "_cam1_gates_dirty" if cam_tag == "CAM1" else "_cam2_gates_dirty"
        raw_attr = "_last_cam1_ball_raw_px" if cam_tag == "CAM1" else "_last_cam2_ball_raw_px"
        dirty = bool(refresh_gates or getattr(self, dirty_attr, False))
        setattr(self, dirty_attr, False)
        is_dual = (
            self._is_dual_ball_mode()
            if hasattr(self, "_is_dual_ball_mode")
            else (getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN")
        )
        prior_raw = getattr(self, raw_attr, None) if use_local_first else None
        ai_color_mode = str(getattr(self, "cam2_ai_color_mode", "PURPLE") or "PURPLE").upper()
        res = det.detect(
            bgr,
            pts,
            prior_raw_px=prior_raw,
            refresh_gates=dirty,
            detect_orange=bool(is_dual or include_debug_views),
            include_debug_views=include_debug_views,
            ai_color_mode=ai_color_mode,
        )

        pole_known = bool(
            getattr(self, "gates_locked", False)
            or getattr(self, "goal_pole_detected", False)
            or getattr(self, "locked_pole_px", None) is not None
        )
        pole_xy = tuple(
            getattr(self, "locked_pole_xy_mm", None) or getattr(self, "goal_pole_xy_mm", (0.0, 0.0))
        )
        prior_xy = getattr(self, "locked_ball_xy_mm", getattr(self, "ball_xy_mm", (0.0, 0.0)))
        prior_far_from_pole = (
            float(np.hypot(float(prior_xy[0]) - float(pole_xy[0]), float(prior_xy[1]) - float(pole_xy[1]))) >= 48.0
            if pole_known
            else False
        )
        phase = str(getattr(self, "turn_phase", ""))

        fallback_xy = getattr(self, "ball_xy_mm" if cam_tag == "CAM1" else "ball2_xy_mm", (0.0, 0.0))
        found = False
        warp_px = None
        final_xy = fallback_xy
        chosen_cand = None

        # 직전 추적 위치 근처 후보를 우선해 원거리 반사광/오탐지로 점프하는 현상 억제
        track_ref_xy = None
        if use_local_first or (
            getattr(self, "ever_ball_found", False)
            and phase in ("AIMING", "ROBOT_APPROACH", "WAIT_SETTLE", "BALL_ROLLING", "HAZARD_HOLD")
        ):
            track_ref_xy = getattr(self, "_traj_last_valid_xy", prior_xy)

        rock_polys = [
            obj.get("polygon_mm")
            for obj in (getattr(self, "locked_plants", None) or [])
            if str(obj.get("name", "")).lower() == "rock" and len(obj.get("polygon_mm") or []) >= 3
        ]
        opp_ball_xy = (
            getattr(self, "ai_locked_ball_xy_mm", None)
            if (is_dual and not (hasattr(self, "_is_ai_turn") and self._is_ai_turn()))
            else None
        )

        valid_white_cands = []
        for cand in res["candidates"]:
            uv, lin_xy, xy_mm = self._raw_px_to_warp_and_mm(cam_tag, cand["x"], cand["y"], M_bgr)
            if pole_known:
                pole_dist = float(np.hypot(xy_mm[0] - float(pole_xy[0]), xy_mm[1] - float(pole_xy[1])))
                if pole_dist < 10.0:
                    continue
                if prior_far_from_pole and phase in ("AIMING", "ROBOT_APPROACH") and pole_dist <= 40.0:
                    if cam_tag == "CAM2":
                        self._cam2_pole_px = uv
                    continue
            # 고정 바위(rock) 폴리곤 내부의 원거리 반사광 오탐은 제외하되, 직전 궤적이 근처에서 접근 중이거나 경계 밖(<22mm 해저드)은 허용
            dist_ref = (
                float(np.hypot(xy_mm[0] - float(track_ref_xy[0]), xy_mm[1] - float(track_ref_xy[1])))
                if track_ref_xy is not None
                else None
            )
            in_rock_interior = False
            if rock_polys and hasattr(self, "_point_to_polygon_dist_mm"):
                in_rock_interior = any(self._point_to_polygon_dist_mm(xy_mm[0], xy_mm[1], poly) <= 0.0 for poly in rock_polys)
            if in_rock_interior:
                if (dist_ref is None or dist_ref > 42.0) or float(cand.get("conf", 0.0)) < 0.72:
                    continue
            if opp_ball_xy is not None and float(np.hypot(xy_mm[0] - opp_ball_xy[0], xy_mm[1] - opp_ball_xy[1])) < 14.0:
                continue

            rank_score = float(cand["score"])
            if in_rock_interior:
                rank_score -= 0.9
            if dist_ref is not None:
                rank_score -= min(1.5, dist_ref / 45.0)
            valid_white_cands.append((rank_score, cand, uv, lin_xy, xy_mm))

        if valid_white_cands:
            valid_white_cands.sort(key=lambda item: item[0], reverse=True)
            _, cand, uv, lin_xy, xy_mm = valid_white_cands[0]
            found = True
            warp_px = uv
            final_xy = xy_mm
            chosen_cand = cand
            setattr(self, raw_attr, (float(cand["x"]), float(cand["y"])))
            if cam_tag == "CAM1":
                self._raw_c1_ball_xy_mm = lin_xy
                self._last_ball_conf_c1 = float(cand["conf"])
            else:
                self._latest_b2_warp_px = warp_px
                self._last_ball_conf_c2 = float(cand["conf"])
            prev_c = float(getattr(self, "_ball_confidence", 0.0) or 0.0)
            self._ball_confidence = max(float(cand["conf"]), 0.80 * prev_c + 0.20 * float(cand["conf"]))
            self._ball_last_seen_ts = time.monotonic()

        if not found:
            setattr(self, raw_attr, None)
            if cam_tag == "CAM1":
                self._last_ball_conf_c1 = 0.0
            else:
                self._latest_b2_warp_px = None
                self._last_ball_conf_c2 = 0.0

        chosen_orange = None
        if is_dual:
            o_found = False
            o_px = None
            o_xy = getattr(self, "ai_locked_ball_xy_mm", getattr(self, "ai_ball_xy_mm", (120.0, -120.0)))
            o_conf = 0.0
            for oc in res["orange_candidates"]:
                ouv, _, oxy_mm = self._raw_px_to_warp_and_mm(cam_tag, oc["x"], oc["y"], M_bgr)
                if pole_known:
                    if float(np.hypot(oxy_mm[0] - float(pole_xy[0]), oxy_mm[1] - float(pole_xy[1]))) < 10.0:
                        continue
                o_found = True
                o_px = ouv
                o_xy = oxy_mm
                o_conf = float(oc["conf"])
                chosen_orange = oc
                break
            if cam_tag == "CAM1":
                self._latest_c1_orange_found = o_found
                self._latest_c1_orange_px = o_px
                self._latest_c1_orange_xy = o_xy
                self._last_ai_ball_conf_c1 = o_conf if o_found else 0.0
            else:
                self._latest_c2_orange_found = o_found
                self._latest_c2_orange_px = o_px
                self._latest_ai_b2_warp_px = o_px
                self._latest_c2_orange_xy = o_xy
                self._last_ai_ball_conf_c2 = o_conf if o_found else 0.0
        else:
            if cam_tag == "CAM1":
                self._latest_c1_orange_found = False
                self._latest_c1_orange_px = None
            else:
                self._latest_c2_orange_found = False
                self._latest_c2_orange_px = None
                self._latest_ai_b2_warp_px = None

        return res, chosen_cand, chosen_orange, final_xy, found, warp_px

    def _detect_ball_on_cam1(
        self,
        bgr1=None,
        M_bgr1=None,
        refresh_gates: bool = False,
        use_local_first: bool = True,
        include_debug_views: bool = False,
    ):
        """CAM1도 test2 다단계 파이프라인(초록억제·Hough·게이트 occ/PARTIAL)으로 우선 검출하고 미검출 시 기존 _detect_scene으로 폴백."""
        pts1 = getattr(self, "pts", None)
        is_dual = (
            self._is_dual_ball_mode()
            if hasattr(self, "_is_dual_ball_mode")
            else (getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN")
        )
        c1_xy, c1_found, b1_px = getattr(self, "ball_xy_mm", (0.0, 0.0)), False, None
        raw_res = None
        chosen_cand = None
        chosen_orange = None

        if bgr1 is not None and M_bgr1 is not None and pts1 is not None and len(pts1) == 4:
            raw_res, chosen_cand, chosen_orange, c1_xy, c1_found, b1_px = self._run_raw_cam_ball_detector(
                "CAM1",
                bgr1,
                pts1,
                M_bgr1,
                refresh_gates=refresh_gates,
                use_local_first=use_local_first,
                include_debug_views=include_debug_views,
            )
            need_backup = (not c1_found) or (is_dual and not getattr(self, "_latest_c1_orange_found", False))
            if not need_backup:
                return c1_xy, c1_found, b1_px, raw_res, chosen_cand, chosen_orange

        # 다단계 Hough 미검출(심한 모션블러 등) 또는 테스트 훅용 기존 _detect_scene 백업
        if bgr1 is not None and M_bgr1 is not None:
            warped1 = cv2.warpPerspective(bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
            self.latest_warped_bgr = warped1
            s_xy, s_found, s_px, _, _, _, _ = self._detect_scene(warped1, track_gates=False)
            if not c1_found and s_found:
                c1_xy, c1_found, b1_px = s_xy, s_found, s_px

        return c1_xy, c1_found, b1_px, raw_res, chosen_cand, chosen_orange

    def _detect_ball_on_cam2(
        self,
        warped_bgr2=None,
        bgr2=None,
        M_bgr2=None,
        refresh_gates: bool = False,
        use_local_first: bool = True,
    ):
        pts2 = getattr(self, "pts2", None)
        if bgr2 is not None and M_bgr2 is not None and pts2 is not None and len(pts2) == 4:
            if (
                not getattr(self, "_cam2_pts2_auto_aligned", False)
                and getattr(self, "setup_wizard_step", "") != "cam2_corners"
                and hasattr(self, "_ensure_cam2_pts2_aligned_with_gates")
            ):
                if self._ensure_cam2_pts2_aligned_with_gates(bgr2):
                    pts2 = self.pts2
                    dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
                    M_bgr2 = cv2.getPerspectiveTransform(np.array(pts2, dtype=np.float32), dst_warp)
            dbg_due = self._is_cam2_debug_visible() and (
                (time.monotonic() - float(getattr(self, "_last_cam2_debug_render_t", 0.0))) >= 0.08
            )
            res, chosen_cand, chosen_orange, raw_xy, b2_found, b2_px = self._run_raw_cam_ball_detector(
                "CAM2",
                bgr2,
                pts2,
                M_bgr2,
                refresh_gates=refresh_gates,
                use_local_first=use_local_first,
                include_debug_views=dbg_due,
            )
            if dbg_due:
                self._update_cam2_debug_window(res, b2_found, raw_xy, chosen_cand, orange_cand=chosen_orange)
            return raw_xy, b2_found, b2_px

        if warped_bgr2 is None:
            self._latest_b2_warp_px = None
            self._latest_ai_b2_warp_px = None
            return getattr(self, "ball2_xy_mm", (0.0, 0.0)), False, None

        saved = (
            getattr(self, "_ball_streak", 0),
            getattr(self, "_latest_gates_px", {}),
            getattr(self, "_latest_gates_boxes", {}),
            getattr(self, "goal_pole_xy_mm", (0.0, 0.0)),
            getattr(self, "goal_pole_detected", False),
            getattr(self, "_latest_pole_px", None),
            getattr(self, "_locked_gate_exclude", None),
        )
        prev_cam2_flag = getattr(self, "_in_cam2_detect", False)
        self._ball_streak = getattr(self, "_ball_streak_cam2", 0)
        # CAM2는 각도가 다르므로 CAM1 시점의 게이트 마스크로 가리지 않도록 임시 해제
        self._locked_gate_exclude = None
        self._in_cam2_detect = True
        try:
            raw_xy, b2_found, b2_px, _, _, _, _ = self._detect_scene(warped_bgr2, track_gates=False)
            self._ball_streak_cam2 = getattr(self, "_ball_streak", 0)
        finally:
            self._in_cam2_detect = prev_cam2_flag
            (
                self._ball_streak, self._latest_gates_px, self._latest_gates_boxes,
                self.goal_pole_xy_mm, self.goal_pole_detected, self._latest_pole_px,
                self._locked_gate_exclude,
            ) = saved

        if b2_found and b2_px is not None:
            self._latest_b2_warp_px = (float(b2_px[0]), float(b2_px[1]))
            H_mat = getattr(self, "H_cam2_to_mm", None)
            if H_mat is not None:
                mapped = cv2.perspectiveTransform(np.array([[[float(b2_px[0]), float(b2_px[1])]]], dtype=np.float32), H_mat)[0][0]
                raw_xy = (float(np.clip(mapped[0], -225.0, 225.0)), float(np.clip(mapped[1], -225.0, 225.0)))
        else:
            self._latest_b2_warp_px = None

        if getattr(self, "_latest_c2_orange_found", False) and getattr(self, "_latest_c2_orange_px", None) is not None:
            o_px = self._latest_c2_orange_px
            self._latest_ai_b2_warp_px = (float(o_px[0]), float(o_px[1]))
            H_mat = getattr(self, "H_cam2_to_mm", None)
            if H_mat is not None:
                mapped_o = cv2.perspectiveTransform(np.array([[[float(o_px[0]), float(o_px[1])]]], dtype=np.float32), H_mat)[0][0]
                self._latest_c2_orange_xy = (
                    float(np.clip(mapped_o[0], -225.0, 225.0)),
                    float(np.clip(mapped_o[1], -225.0, 225.0)),
                )
        else:
            self._latest_ai_b2_warp_px = None

        return raw_xy, b2_found, b2_px

    def _fuse_dual_cameras_for(self, c1_found: bool, c1_xy, c2_found: bool, c2_xy, check_jump: bool, prior_xy=None, update_active_cam: bool = True):
        ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
        if prior_xy is not None:
            lx, ly = float(prior_xy[0]), float(prior_xy[1])
        else:
            lx, ly = getattr(self, "_traj_last_valid_xy", self._active_ball_xy())
        missed = getattr(self, "_traj_missed_frames", 0)
        phase = getattr(self, "turn_phase", "")
        if check_jump and phase in ("AIMING", "ROBOT_APPROACH"):
            allowed_jump = 35.0
        else:
            allowed_jump = min(self.TRACK_MAX_JUMP_CAP_MM, self.TRACK_BASE_JUMP_MM + missed * self.TRACK_MISS_EXPAND_MM)

        ok2 = bool(c2_found)
        c2_corr = (0.0, 0.0)
        if ok2:
            c2_corr = (float(np.clip(c2_xy[0] + ox, -220.0, 220.0)), float(np.clip(c2_xy[1] + oy, -220.0, 220.0)))
            if check_jump and float(np.hypot(c2_corr[0] - lx, c2_corr[1] - ly)) > allowed_jump:
                ok2 = False

        # CAM2가 실패했거나 점프 초과로 기각됐을 때 CAM1 폴백 허용 (로봇 정지 중이면 탐색 반경 확대)
        cam1_allowed_jump = allowed_jump
        if not ok2 and check_jump:
            robot_state = str(getattr(self, "_robot_state", "IDLE")).upper()
            robot_busy = robot_state in ("MOVING", "ALIGNING", "SWINGING", "STRIKING", "EXECUTING")
            c1_conf = max(
                float(getattr(self, "_last_ball_conf_c1", 0.0) or 0.0),
                float(getattr(self, "_last_ai_ball_conf_c1", 0.0) or 0.0),
            )
            if not robot_busy and c1_conf >= 0.55:
                cam1_allowed_jump = 9999.0 if (missed >= 2 or phase == "HAZARD_HOLD") else max(allowed_jump, float(self.TRACK_MAX_JUMP_CAP_MM))

        ok1 = bool(c1_found) and (not check_jump or float(np.hypot(c1_xy[0] - lx, c1_xy[1] - ly)) <= cam1_allowed_jump)

        has_fb = getattr(self, "H_cam2_to_mm", None) is not None
        # 플레이 중에는 CAM1 로봇팔 오인식이 _cam2_offset_mm을 오염시키지 않도록 Setup(check_jump=False)에서만 보정
        if ok1 and ok2 and (not check_jump) and (not has_fb):
            raw_dx, raw_dy = float(c1_xy[0] - c2_xy[0]), float(c1_xy[1] - c2_xy[1])
            if np.hypot(raw_dx, raw_dy) <= 45.0:
                ox = 0.80 * ox + 0.20 * raw_dx
                oy = 0.80 * oy + 0.20 * raw_dy
                self._cam2_offset_mm = (ox, oy)
                c2_corr = (float(np.clip(c2_xy[0] + ox, -220.0, 220.0)), float(np.clip(c2_xy[1] + oy, -220.0, 220.0)))

        if ok1 and ok2 and check_jump:
            # 양쪽 카메라가 모두 잡혔을 때 급격한 단일-캠 튐(>=26mm)이 반대쪽과 불일치하면 안정 좌표 우선
            ref_d2 = float(np.hypot(c2_corr[0] - lx, c2_corr[1] - ly))
            ref_d1 = float(np.hypot(float(c1_xy[0]) - lx, float(c1_xy[1]) - ly))
            cam12_gap = float(np.hypot(c2_corr[0] - float(c1_xy[0]), c2_corr[1] - float(c1_xy[1])))
            if ref_d2 >= self.TRACK_SPIKE_JUMP_MM and cam12_gap > 35.0 and ref_d1 < ref_d2 * 0.65:
                if update_active_cam:
                    self._active_cam_source = "CAM1"
                return True, (float(c1_xy[0]), float(c1_xy[1])), "CAM1"

        # 공 트래킹 메인: CAM2 우선 (CAM1 로봇팔 간섭 회피), CAM2 미검출/미연결 시에만 CAM1 폴백
        if ok2:
            if update_active_cam:
                self._active_cam_source = "CAM2"
            return True, c2_corr, "CAM2"
        if ok1:
            if update_active_cam:
                self._active_cam_source = "CAM1"
            return True, (float(c1_xy[0]), float(c1_xy[1])), "CAM1"
        if update_active_cam:
            self._active_cam_source = "NONE"
            self._ball_confidence = max(0.0, float(getattr(self, "_ball_confidence", 0.0) or 0.0) * 0.96)
        return False, (lx, ly), "NONE"

    def _fuse_dual_cameras(self, c1_found: bool, c1_xy, c2_found: bool, c2_xy, check_jump: bool):
        return self._fuse_dual_cameras_for(c1_found, c1_xy, c2_found, c2_xy, check_jump=check_jump)

    def _sync_ai_orange_from_latest(self, check_jump: bool = False):
        if not self._is_dual_ball_mode():
            return False, getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0)), "NONE"
        o1_found = bool(getattr(self, "_latest_c1_orange_found", False))
        o1_xy = getattr(self, "_latest_c1_orange_xy", getattr(self, "ai_ball_xy_mm", (120.0, -120.0)))
        o2_found = bool(getattr(self, "_latest_c2_orange_found", False))
        o2_xy = getattr(self, "_latest_c2_orange_xy", getattr(self, "ai_ball2_xy_mm", (120.0, -120.0)))
        self.ai_ball_found, self.ai_ball_xy_mm = o1_found, o1_xy
        self.ai_ball2_found, self.ai_ball2_xy_mm = o2_found, o2_xy
        prior = getattr(self, "_traj_last_valid_xy", self.ai_locked_ball_xy_mm) if self._is_ai_turn() else getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
        return self._fuse_dual_cameras_for(
            o1_found,
            o1_xy,
            o2_found,
            o2_xy,
            check_jump=check_jump,
            prior_xy=prior,
            update_active_cam=self._is_ai_turn(),
        )

    def _refresh_opponent_ball_after_shot(self):
        """당구식 충돌로 상대 공이 밀렸을 때 정지 직후 최신 카메라 프레임으로 상대 공 좌표를 갱신"""
        if not self._is_dual_ball_mode():
            return False
        if self._is_ai_turn():
            ok, xy, _ = self._fuse_dual_cameras_for(
                bool(getattr(self, "ball_found", False)),
                getattr(self, "ball_xy_mm", self.locked_ball_xy_mm),
                bool(getattr(self, "ball2_found", False)),
                getattr(self, "ball2_xy_mm", self.locked_ball_xy_mm),
                check_jump=False,
                prior_xy=self.locked_ball_xy_mm,
                update_active_cam=False,
            )
            conf = max(float(getattr(self, "_last_ball_conf_c1", 0.0)), float(getattr(self, "_last_ball_conf_c2", 0.0)))
            old_xy = self.locked_ball_xy_mm
            if ok and conf >= 0.48 and float(np.hypot(xy[0] - old_xy[0], xy[1] - old_xy[1])) >= 6.0:
                self.locked_ball_xy_mm = (float(xy[0]), float(xy[1]))
                self.last_valid_ball_xy_mm = self.locked_ball_xy_mm
                if hasattr(self, "_set_ball_actor_pose"):
                    self._set_ball_actor_pose(xy[0], xy[1], roll_deg=getattr(self, "ball_spin_deg", 0.0))
                return True
        else:
            ok, xy, _ = self._sync_ai_orange_from_latest(check_jump=False)
            conf = max(float(getattr(self, "_last_ai_ball_conf_c1", 0.0)), float(getattr(self, "_last_ai_ball_conf_c2", 0.0)))
            old_xy = getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
            if ok and conf >= 0.45 and float(np.hypot(xy[0] - old_xy[0], xy[1] - old_xy[1])) >= 6.0:
                self.ai_locked_ball_xy_mm = (float(xy[0]), float(xy[1]))
                self.ai_ever_ball_found = True
                self.ai_last_valid_ball_xy_mm = self.ai_locked_ball_xy_mm
                if hasattr(self, "_set_ai_ball_actor_pose"):
                    self._set_ai_ball_actor_pose(xy[0], xy[1], roll_deg=getattr(self, "ai_ball_spin_deg", 0.0))
                return True
        return False

    def _detect_ball_for_play(self, bgr1, bgr2, M_bgr1, M_bgr2, check_jump: bool, use_local_first: bool = True):
        """CAM2 우선 스캔 후 실패 시에만 CAM1으로 폴백 스캔한다."""
        is_dual = self._is_dual_ball_mode() if hasattr(self, "_is_dual_ball_mode") else (getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN")
        is_ai_now = is_dual and (self._is_ai_turn() if hasattr(self, "_is_ai_turn") else False)
        c1_found, c1_xy = False, self.ball_xy_mm
        c2_found, c2_xy = False, self.ball2_xy_mm

        if M_bgr2 is not None and bgr2 is not None:
            c2_xy, c2_found, _ = self._detect_ball_on_cam2(
                bgr2=bgr2, M_bgr2=M_bgr2, use_local_first=use_local_first
            )
        self.ball2_found, self.ball2_xy_mm = c2_found, c2_xy

        # CAM2 단독 판정이 유효한지 선확인
        need_cam1 = False
        if is_dual:
            if is_ai_now:
                o2_ok, _, _ = self._sync_ai_orange_from_latest(check_jump=check_jump)
                need_cam1 = (not o2_ok) or (not c2_found)
            else:
                c2_ok, _, _ = self._fuse_dual_cameras_for(
                    False, c1_xy, c2_found, c2_xy, check_jump=check_jump, update_active_cam=False
                )
                o2_found = bool(getattr(self, "_latest_c2_orange_found", False))
                need_cam1 = (not c2_ok) or (not o2_found)
        else:
            c2_ok, c2_corr_chk, _ = self._fuse_dual_cameras_for(
                False, c1_xy, c2_found, c2_xy, check_jump=check_jump, update_active_cam=False
            )
            need_cam1 = not c2_ok
            if c2_ok and check_jump:
                lx_chk, ly_chk = getattr(self, "_traj_last_valid_xy", self._active_ball_xy())
                if float(np.hypot(c2_corr_chk[0] - lx_chk, c2_corr_chk[1] - ly_chk)) >= self.TRACK_SPIKE_JUMP_MM:
                    need_cam1 = True

        c1_res = None
        c1_cand = None
        c1_orange = None
        if need_cam1 and M_bgr1 is not None and bgr1 is not None:
            c1_dbg = bool(self._is_cam2_debug_visible() and not c2_found)
            c1_xy, c1_found, _, c1_res, c1_cand, c1_orange = self._detect_ball_on_cam1(
                bgr1=bgr1,
                M_bgr1=M_bgr1,
                use_local_first=use_local_first,
                include_debug_views=c1_dbg,
            )
        self.ball_found, self.ball_xy_mm = c1_found, c1_xy

        if is_ai_now and hasattr(self, "_sync_ai_orange_from_latest"):
            fused_ok, fused_xy, fused_src = self._sync_ai_orange_from_latest(check_jump=check_jump)
        else:
            if is_dual and hasattr(self, "_sync_ai_orange_from_latest"):
                self._sync_ai_orange_from_latest(check_jump=False)
            fused_ok, fused_xy, fused_src = self._fuse_dual_cameras_for(
                c1_found, c1_xy, c2_found, c2_xy, check_jump=check_jump
            )

        if fused_ok and fused_src == "CAM1" and self._is_cam2_debug_visible():
            dash = getattr(self, "cam2_debug_dashboard", None)
            if dash is not None:
                if c1_res is not None and c1_res.get("debug_views"):
                    c1_views = dict(c1_res["debug_views"])
                    det1 = getattr(self, "_cam1_ball_detector", None)
                    if det1 is not None and "02 Gates" in c1_views:
                        c1_views["09 Final"] = det1.build_final_view(
                            c1_views["02 Gates"],
                            c1_cand,
                            [c1_orange] if c1_orange is not None else [],
                        )
                    dash.update_views(
                        c1_views,
                        f"CAM1 FALLBACK | mm=({fused_xy[0]:.1f},{fused_xy[1]:.1f})",
                        badge_info={
                            "found": True,
                            "mode": c1_cand["mode"] if c1_cand is not None else "CAM1",
                            "conf": c1_cand["conf"] if c1_cand is not None else float(getattr(self, "_last_ball_conf_c1", 0.0)),
                            "elapsed_ms": float(c1_res.get("elapsed_ms", 0.0)),
                        },
                    )
                dash.set_cam1_fallback_status(fused_xy)
                self._last_cam2_debug_render_t = time.monotonic()

        return fused_ok, fused_xy, fused_src

    def _probe_current_ball_from_cams(self, bgr1, bgr2, M_bgr1, M_bgr2):
        """CAM2 우선 탐색 후 미검출 시 CAM1으로 폴백해 현재 공 위치를 반환"""
        return self._detect_ball_for_play(
            bgr1, bgr2, M_bgr1, M_bgr2, check_jump=False, use_local_first=False
        )

    def _sync_aiming_ball_position(self, new_xy):
        # 로봇이 공 근처로 접근/타격 중일 때는 채·로봇팔 가림으로 공 위치가 튀지 않도록 기존 좌표 고정
        if getattr(self, "_robot_state", "IDLE") in ("MOVING", "ALIGNING", "SWINGING", "STRIKING", "EXECUTING"):
            self._aim_reacquire_streak = 0
            return False
        if getattr(self, "_pending_ai_shot", None) is not None:
            self._aim_reacquire_streak = 0
            return False
        if self._is_dual_ball_mode() and self._is_ai_turn():
            cur_conf = max(
                float(getattr(self, "_last_ai_ball_conf_c1", 1.0)),
                float(getattr(self, "_last_ai_ball_conf_c2", 1.0)),
            )
        else:
            cur_conf = max(
                float(getattr(self, "_last_ball_conf_c1", 1.0)),
                float(getattr(self, "_last_ball_conf_c2", 1.0)),
            )
        if cur_conf < 0.50:
            self._aim_reacquire_streak = 0
            return False

        nx, ny = float(new_xy[0]), float(new_xy[1])
        ox, oy = self._active_ball_xy()
        jump_dist = float(np.hypot(nx - ox, ny - oy))
        if jump_dist < 1.5:
            self._aim_reacquire_streak = 0
            return False
        if jump_dist >= 20.0:
            if cur_conf < 0.62:
                self._aim_reacquire_streak = 0
                return False
            cand = getattr(self, "_aim_reacquire_cand", None)
            if cand is not None and float(np.hypot(nx - cand[0], ny - cand[1])) <= 8.0:
                self._aim_reacquire_streak = getattr(self, "_aim_reacquire_streak", 0) + 1
            else:
                self._aim_reacquire_cand = (nx, ny)
                self._aim_reacquire_streak = 1
            if self._aim_reacquire_streak < 3:
                return False
        self._aim_reacquire_streak = 0
        self._set_active_ball_xy((nx, ny))
        self._init_live_trajectory((nx, ny))
        prev_xy = (
            getattr(self, "_prev_ai_turn_ball_xy_mm", None)
            if (self._is_dual_ball_mode() and self._is_ai_turn())
            else getattr(self, "_prev_turn_ball_xy_mm", None)
        )
        if hasattr(self, "_check_ball_hazard_and_recommend") and hasattr(self, "_enter_phase_hazard_hold"):
            hazard = self._check_ball_hazard_and_recommend((nx, ny), prev_xy)
            if hazard.get("is_hazard"):
                self._enter_phase_hazard_hold(hazard)
                return True
        spin = getattr(self, "ai_ball_spin_deg", 0.0) if (self._is_dual_ball_mode() and self._is_ai_turn()) else self.ball_spin_deg
        self._set_active_ball_actor_pose(nx, ny, roll_deg=spin)
        self._sync_address_rig_and_guide()
        self._apply_striking_perspective_camera()
        self._update_ball_pos_hud((nx, ny))
        return True

    def _init_live_trajectory(self, start_xy):
        sx, sy = float(start_xy[0]), float(start_xy[1])
        self._traj_points_mm = [(sx, sy)]
        self._traj_last_valid_xy = (sx, sy)
        self._traj_smooth_xy = (sx, sy)
        self._traj_vel_xy = (0.0, 0.0)
        self._traj_pending_spike = None
        self._traj_missed_frames = 0
        self._traj_event_log = ""
        self._nice_shot_cutin_shown_this_turn = False
        self._roll_path_mm = [(sx, sy)]
        self._roll_cum_dist = np.array([0.0], dtype=np.float32)

    def _step_live_trajectory(self, fused_found: bool, fused_xy):
        if not hasattr(self, "_traj_points_mm"):
            self._init_live_trajectory(self.locked_ball_xy_mm)
        if not fused_found:
            self._traj_missed_frames += 1
            vx, vy = getattr(self, "_traj_vel_xy", (0.0, 0.0))
            self._traj_vel_xy = (0.75 * vx, 0.75 * vy)
            if self._traj_missed_frames >= 2:
                self._traj_pending_spike = None
            return False

        nx, ny = float(fused_xy[0]), float(fused_xy[1])
        lx, ly = self._traj_last_valid_xy
        vx, vy = getattr(self, "_traj_vel_xy", (0.0, 0.0))
        px_pred, py_pred = lx + vx, ly + vy
        d_last = float(np.hypot(nx - lx, ny - ly))
        d_pred = float(np.hypot(nx - px_pred, ny - py_pred))
        jump = min(d_last, d_pred)
        missed_prev = int(getattr(self, "_traj_missed_frames", 0))

        # 한 프레임짜리 반사광/오탐 급점프(>=26mm)는 2프레임 연속 일관성 확인 전까지 경로에 반영하지 않음
        snap_on_confirm = False
        if jump >= self.TRACK_SPIKE_JUMP_MM and missed_prev < 2:
            pending = getattr(self, "_traj_pending_spike", None)
            if pending is not None and float(np.hypot(nx - pending[0], ny - pending[1])) <= self.TRACK_SPIKE_CLUSTER_MM:
                self._traj_pending_spike = None
                snap_on_confirm = True
            else:
                self._traj_pending_spike = (nx, ny)
                return False

        self._traj_pending_spike = None
        self._traj_missed_frames = 0
        if snap_on_confirm:
            sx, sy = nx, ny
        else:
            px_s, py_s = getattr(self, "_traj_smooth_xy", (lx, ly))
            sx = 0.60 * nx + 0.40 * px_s
            sy = 0.60 * ny + 0.40 * py_s
        self._traj_smooth_xy = (sx, sy)

        step_x, step_y = sx - lx, sy - ly
        step_norm = float(np.hypot(step_x, step_y))
        new_vx = 0.55 * step_x + 0.45 * vx
        new_vy = 0.55 * step_y + 0.45 * vy
        v_mag = float(np.hypot(new_vx, new_vy))
        if v_mag > 32.0:
            scale = 32.0 / v_mag
            new_vx *= scale
            new_vy *= scale
        self._traj_vel_xy = (float(new_vx), float(new_vy))

        if step_norm >= self.TRACK_MIN_STEP_MM:
            prev_stage = self._active_target_stage()
            self._check_gateball_segment((lx, ly), (sx, sy), render_ring=True)
            if self._active_target_stage() > prev_stage:
                self._traj_event_log = f"⛳ {prev_stage}게이트 통과! (+1점)" if prev_stage in (1, 2, 3) else "🏆 골스틱 명중! (+2점)"
            self._traj_last_valid_xy = (sx, sy)
            self._traj_points_mm.append((sx, sy))
        return True

    def _update_ball_pos_hud(self, xy=None):
        bx, by = xy if xy is not None else self.locked_ball_xy_mm
        self._cur_display_ball_xy = (float(bx), float(by))
        txt = f"ball_pos : ({bx:.0f}, {by:.0f})"
        if self.lbl_play_coord.text() != txt:
            self.lbl_play_coord.setText(txt)
            self.lbl_play_coord.adjustSize()

    def _set_play_ctrl_visible(self, visible: bool):
        if hasattr(self, "play_ctrl_bar"):
            self.play_ctrl_bar.setVisible(bool(visible))
            if visible and hasattr(self, "_reposition_play_hud"):
                self._reposition_play_hud()

    @staticmethod
    def _point_to_polygon_dist_mm(px: float, py: float, poly_pts) -> float:
        n = len(poly_pts)
        if n < 3:
            if n == 1:
                return float(np.hypot(px - float(poly_pts[0][0]), py - float(poly_pts[0][1])))
            return 1e9

        inside = False
        j = n - 1
        min_d = 1e9
        for i in range(n):
            ax, ay = float(poly_pts[j][0]), float(poly_pts[j][1])
            bx, by = float(poly_pts[i][0]), float(poly_pts[i][1])
            if ((by > py) != (ay > py)) and (px < (ax - bx) * (py - by) / (ay - by + 1e-12) + bx):
                inside = not inside
            vx, vy = bx - ax, by - ay
            seg_len_sq = vx * vx + vy * vy
            if seg_len_sq <= 1e-9:
                d = float(np.hypot(px - ax, py - ay))
            else:
                t = float(np.clip(((px - ax) * vx + (py - ay) * vy) / seg_len_sq, 0.0, 1.0))
                d = float(np.hypot(px - (ax + t * vx), py - (ay + t * vy)))
            if d < min_d:
                min_d = d
            j = i
        return 0.0 if inside else min_d

    @staticmethod
    def _plant_safe_margin_mm(obj: dict) -> float:
        name = str(obj.get("name", "")).lower()
        if name == "tree":
            return float(getattr(cfg, "TREE_SAFE_MARGIN_MM", 28.0))
        if name == "rock":
            return float(getattr(cfg, "ROCK_SAFE_MARGIN_MM", 22.0))
        return float(getattr(cfg, "PLANT_SAFE_MARGIN_MM", 24.0))

    def _is_aim_blocked_by_plants(self, ball_xy, aim_deg: float, max_dist_mm: float = 155.0):
        plants = getattr(self, "locked_plants", None) or []
        if not plants:
            return None
        bx, by = float(ball_xy[0]), float(ball_xy[1])
        rad = np.deg2rad(float(aim_deg))
        fx, fy = float(np.cos(rad)), float(np.sin(rad))
        ball_clear = float(getattr(cfg, "BALL_RADIUS_MM", 4.0)) + 3.0
        for d in np.linspace(10.0, float(max_dist_mm), 16):
            px, py = bx + fx * float(d), by + fy * float(d)
            for obj in plants:
                poly = obj.get("polygon_mm") or []
                if len(poly) >= 3:
                    if self._point_to_polygon_dist_mm(px, py, poly) <= ball_clear:
                        return obj
                else:
                    cx, cy = obj.get("centroid_mm", (0.0, 0.0))
                    if float(np.hypot(px - float(cx), py - float(cy))) <= (ball_clear + 10.0):
                        return obj
        return None

    def _is_point_safe_for_robot(self, x_mm: float, y_mm: float):
        """로봇 말렛이 게이트·골스틱·외벽·식물/암초와 충돌 없이 접근 가능한 위치인지 판정"""
        limit = (self.size_mm / 2.0) - getattr(cfg, "WALL_SAFE_MARGIN_MM", 22.0)
        if abs(x_mm) > limit or abs(y_mm) > limit:
            return False, "경기장 외곽 벽면 근처"

        safe_hw = getattr(cfg, "GATE_SAFE_HALF_WIDTH_MM", 42.0)
        safe_hd = getattr(cfg, "GATE_SAFE_HALF_DEPTH_MM", 42.0)
        pass_hw = getattr(cfg, "GATE_PASS_CORRIDOR_HALF_WIDTH_MM", 13.0)
        bar_hd = getattr(cfg, "GATE_BAR_HALF_DEPTH_MM", 10.0)
        for gid in (1, 2, 3):
            if gid not in self.locked_gates_pose_mm:
                continue
            gx, gy, yaw_deg = self.locked_gates_pose_mm[gid]
            rad = np.deg2rad(yaw_deg)
            ux, uy = float(np.cos(rad)), float(np.sin(rad))
            nx, ny = -uy, ux
            lu = (x_mm - gx) * ux + (y_mm - gy) * uy
            ln = (x_mm - gx) * nx + (y_mm - gy) * ny
            if abs(lu) < safe_hw and abs(ln) < safe_hd:
                if abs(lu) < pass_hw:
                    if abs(ln) < bar_hd:
                        return False, f"{gid}번 게이트 아치 아래"
                    return False, f"{gid}번 게이트 앞뒤 너무 가까움"
                return False, f"{gid}번 게이트 기둥 근처"

        if getattr(self, "goal_pole_detected", False) or self.locked_gates_pose_mm:
            px, py = self.locked_pole_xy_mm
            pole_r = getattr(cfg, "POLE_SAFE_RADIUS_MM", 32.0)
            if float(np.hypot(x_mm - px, y_mm - py)) < pole_r:
                return False, "골스틱 근처"

        for obj in getattr(self, "locked_plants", []) or []:
            margin = self._plant_safe_margin_mm(obj)
            poly = obj.get("polygon_mm") or []
            if len(poly) >= 3:
                dist = self._point_to_polygon_dist_mm(x_mm, y_mm, poly)
            else:
                cx, cy = obj.get("centroid_mm", (0.0, 0.0))
                dist = float(np.hypot(x_mm - float(cx), y_mm - float(cy)))
            if dist < margin:
                ko = str(obj.get("name_ko") or ("나무" if obj.get("name") == "tree" else "암초"))
                oid = str(obj.get("id") or "").strip()
                tag = f"{ko}({oid})" if oid else ko
                return False, f"{tag} 근처"

        return True, ""

    def _check_ball_hazard_and_recommend(self, ball_xy, prev_ball_xy=None) -> dict:
        bx, by = float(ball_xy[0]), float(ball_xy[1])
        is_safe, reason = self._is_point_safe_for_robot(bx, by)
        if is_safe:
            return {"is_hazard": False, "reason": "", "drop_xy": (bx, by), "prev_xy": prev_ball_xy}

        limit = (self.size_mm / 2.0) - getattr(cfg, "WALL_SAFE_MARGIN_MM", 22.0) - 4.0
        safe_hw = getattr(cfg, "GATE_SAFE_HALF_WIDTH_MM", 42.0) + 6.0
        safe_hd = getattr(cfg, "GATE_SAFE_HALF_DEPTH_MM", 42.0) + 6.0
        bar_out = getattr(cfg, "GATE_BAR_HALF_DEPTH_MM", 10.0) + 4.0
        pole_out = getattr(cfg, "POLE_SAFE_RADIUS_MM", 32.0) + 6.0

        def _clamp(cx: float, cy: float):
            return (float(np.clip(cx, -limit, limit)), float(np.clip(cy, -limit, limit)))

        candidates = []
        active_stage = self._active_stage() if hasattr(self, "_active_stage") else self.next_target_stage

        if "게이트" in reason:
            try:
                gid = int(reason.split("번")[0])
            except Exception:
                gid = active_stage
            if gid in self.locked_gates_pose_mm:
                gx, gy, yaw_deg = self.locked_gates_pose_mm[gid]
                rad = np.deg2rad(yaw_deg)
                ux, uy = float(np.cos(rad)), float(np.sin(rad))
                nx, ny = -uy, ux
                lu = (bx - gx) * ux + (by - gy) * uy
                ln = (bx - gx) * nx + (by - gy) * ny

                side_lock = None
                if gid == active_stage and prev_ball_xy is not None:
                    prev_ln = (float(prev_ball_xy[0]) - gx) * nx + (float(prev_ball_xy[1]) - gy) * ny
                    if abs(prev_ln) >= 2.0:
                        side_lock = 1.0 if prev_ln >= 0.0 else -1.0

                ln_signs = [side_lock] if side_lock is not None else [1.0, -1.0]
                for sgn in ln_signs:
                    if "아치" in reason:
                        candidates.append(_clamp(gx + lu * ux + sgn * bar_out * nx, gy + lu * uy + sgn * bar_out * ny))
                    candidates.append(_clamp(gx + lu * ux + sgn * safe_hd * nx, gy + lu * uy + sgn * safe_hd * ny))
                    for su in (-1.0, 1.0):
                        candidates.append(_clamp(gx + su * safe_hw * ux + sgn * 10.0 * nx, gy + su * safe_hw * uy + sgn * 10.0 * ny))
                        candidates.append(_clamp(gx + su * safe_hw * ux + sgn * safe_hd * nx, gy + su * safe_hw * uy + sgn * safe_hd * ny))
                if side_lock is None:
                    for su in (-1.0, 1.0):
                        candidates.append(_clamp(gx + su * safe_hw * ux + ln * nx, gy + su * safe_hw * uy + ln * ny))
        elif "골스틱" in reason:
            px, py = self.locked_pole_xy_mm
            for k in range(16):
                th = (2.0 * np.pi * k) / 16.0
                candidates.append(_clamp(px + pole_out * float(np.cos(th)), py + pole_out * float(np.sin(th))))
        elif "나무" in reason or "암초" in reason or "식물" in reason:
            for obj in getattr(self, "locked_plants", []) or []:
                cx, cy = obj.get("centroid_mm", (bx, by))
                poly = obj.get("polygon_mm") or []
                max_r = max(
                    [float(np.hypot(float(p[0]) - float(cx), float(p[1]) - float(cy))) for p in poly],
                    default=12.0,
                )
                out_r = max_r + self._plant_safe_margin_mm(obj) + 8.0
                for k in range(16):
                    th = (2.0 * np.pi * k) / 16.0
                    candidates.append(_clamp(float(cx) + out_r * float(np.cos(th)), float(cy) + out_r * float(np.sin(th))))
            for r in (28.0, 48.0, 72.0):
                for k in range(12):
                    th = (2.0 * np.pi * k) / 12.0
                    candidates.append(_clamp(bx + r * float(np.cos(th)), by + r * float(np.sin(th))))
        else:
            candidates.append(_clamp(bx, by))
            for r in (24.0, 48.0):
                for k in range(8):
                    th = (2.0 * np.pi * k) / 8.0
                    candidates.append(_clamp(bx + r * float(np.cos(th)), by + r * float(np.sin(th))))

        if prev_ball_xy is not None:
            candidates.append(_clamp(float(prev_ball_xy[0]), float(prev_ball_xy[1])))

        valid_pts = [pt for pt in candidates if self._is_point_safe_for_robot(pt[0], pt[1])[0]]
        if not valid_pts:
            for r in (36.0, 56.0, 84.0, 120.0):
                for k in range(16):
                    th = (2.0 * np.pi * k) / 16.0
                    cand = _clamp(bx + r * float(np.cos(th)), by + r * float(np.sin(th)))
                    if self._is_point_safe_for_robot(cand[0], cand[1])[0]:
                        valid_pts.append(cand)

        if valid_pts:
            drop_xy = min(valid_pts, key=lambda pt: float(np.hypot(pt[0] - bx, pt[1] - by)))
        else:
            drop_xy = _clamp(bx, by)

        return {
            "is_hazard": True,
            "reason": reason,
            "drop_xy": (round(drop_xy[0], 1), round(drop_xy[1], 1)),
            "prev_xy": prev_ball_xy,
        }

    def _enter_phase_hazard_hold(self, hazard: dict):
        self.turn_phase = "HAZARD_HOLD"
        self.phase_timer_s = 0.0
        self._held_actions.clear()
        self._active_hazard_info = hazard
        self._hazard_safe_streak = 0
        active_xy = self._active_ball_xy()
        self._hazard_cand_xy = active_xy
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self._init_live_trajectory(active_xy)

        rx, ry = hazard["drop_xy"]
        prev_xy = hazard.get("prev_xy")
        prev_hint = ""
        if prev_xy is not None and float(np.hypot(prev_xy[0] - active_xy[0], prev_xy[1] - active_xy[1])) >= 8.0:
            prev_hint = f"\n(또는 이전 위치 ({prev_xy[0]:.0f}, {prev_xy[1]:.0f}))"

        if hasattr(self, "_update_hazard_drop_marker"):
            self._update_hazard_drop_marker((rx, ry), visible=True, render_now=False)

        ball_tag = "보라공(AI)" if (self._is_dual_ball_mode() and self._is_ai_turn()) else "공"
        self._show_loading_overlay(
            title=f"⚠ {hazard['reason']} — 로봇 접근 불가",
            desc=f"파란 원 추천 위치 ({rx:.0f}, {ry:.0f})로 {ball_tag}을 옮겨주세요{prev_hint}",
            show_hazard_btn=True,
        )
        self.lbl_top_banner.hide()
        self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
        self._update_phase_status_ui()
        self.play_plotter.render()
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("HAZARD_HOLD")

    def _on_hazard_rescan_clicked(self):
        self._rescan_field_from_cameras(scan_gates=False, render_scene=True)
        prev_xy = (
            getattr(self, "_prev_ai_turn_ball_xy_mm", None)
            if (self._is_dual_ball_mode() and self._is_ai_turn())
            else getattr(self, "_prev_turn_ball_xy_mm", None)
        )
        cur_xy = self._active_ball_xy()
        active_hazard = getattr(self, "_active_hazard_info", None) or {}
        hazard = self._check_ball_hazard_and_recommend(cur_xy, prev_xy)
        if not hazard["is_hazard"] and active_hazard.get("robot_blocked") and active_hazard.get("blocked_xy") is not None:
            b_xy = active_hazard["blocked_xy"]
            if float(np.hypot(float(cur_xy[0]) - float(b_xy[0]), float(cur_xy[1]) - float(b_xy[1]))) < 25.0:
                hazard = dict(active_hazard)
        if not hazard["is_hazard"]:
            self._active_hazard_info = None
            if hasattr(self, "_update_hazard_drop_marker"):
                self._update_hazard_drop_marker(visible=False, render_now=False)
            self._enter_phase_robot_approach()
        else:
            self._enter_phase_hazard_hold(hazard)

    def _enter_phase_robot_approach(self):
        active_xy = self._active_ball_xy()
        prev_xy = (
            getattr(self, "_prev_ai_turn_ball_xy_mm", None)
            if (self._is_dual_ball_mode() and self._is_ai_turn())
            else getattr(self, "_prev_turn_ball_xy_mm", None)
        )
        hazard = self._check_ball_hazard_and_recommend(active_xy, prev_xy)
        if hazard["is_hazard"]:
            self._enter_phase_hazard_hold(hazard)
            return

        self._active_hazard_info = None
        if hasattr(self, "_update_hazard_drop_marker"):
            self._update_hazard_drop_marker(visible=False, render_now=False)

        self.turn_phase = "ROBOT_APPROACH"
        self.phase_timer_s = 0.0
        self._held_actions.clear()
        self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(active_xy)
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self._init_live_trajectory(active_xy)
        if hasattr(self, "_scenery") and self._scenery is not None and hasattr(self._scenery, "set_clouds_opacity"):
            self._scenery.set_clouds_opacity(0.05)

        if self._is_ai_turn():
            if hasattr(self, "_on_phase_changed"):
                self._on_phase_changed("ROBOT_APPROACH")
            self._enter_phase_aiming()
            return

        self._show_loading_overlay(title="🤖 타격 위치로 이동 중...", desc="잠시만 기다려 주세요", show_sim_btn=False)
        self.lbl_top_banner.hide()
        self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
        self._update_phase_status_ui()
        self.play_plotter.render()
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("ROBOT_APPROACH")

    def _enter_phase_aiming(self):
        self.turn_phase = "AIMING"
        self.phase_timer_s = 0.0
        self._aim_scan_accum_s = 0.0
        self.cam_orbit_offset_deg = 0.0
        if self._is_dual_ball_mode() and self._is_ai_turn():
            self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self._active_ball_xy())
        else:
            self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)
        if hasattr(self, "_scenery") and self._scenery is not None and hasattr(self._scenery, "set_clouds_opacity"):
            self._scenery.set_clouds_opacity(0.14)
        is_ai = self._is_ai_turn()
        self.loading_overlay.hide()
        if is_ai:
            diff_ko = {"EASY": "하", "NORMAL": "중", "HARD": "상"}.get(str(getattr(self, "ai_difficulty", "NORMAL")).upper(), "중")
            self.lbl_top_banner.setText(f"🤖 로키 봇(난이도 {diff_ko})이 최적의 타격 전략을 계산 중입니다...")
            self.lbl_top_banner.show()
            if hasattr(self, "_reposition_play_hud"):
                self._reposition_play_hud()
        else:
            self.lbl_top_banner.hide()
        self._set_play_ctrl_visible(not is_ai)
        if getattr(self.player_rig, "state", "address") != "celebrate":
            self.player_rig.state = "address"
        self.player_rig.set_visibility(True)
        self._sync_address_rig_and_guide()
        self._apply_striking_perspective_camera()
        self._update_phase_status_ui()
        self.play_plotter.render()
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("AIMING")
        self._play_character_aiming_sfx()

    def toggle_turn_owner(self):
        if getattr(self, "game_mode", "PRACTICE") != "AI_VS_HUMAN":
            return
        if self.turn_phase in ("SWINGING", "BALL_ROLLING", "GAME_CLEAR"):
            return
        self.current_turn_type = "AI_BOT" if self.current_turn_type == "HUMAN" else "HUMAN"
        self._update_rule_board_ui()
        self._update_target_highlight_ring(render_now=True)
        if self.turn_phase == "AIMING":
            self._enter_phase_aiming()

    def apply_ai_shot_command(self, aim_deg: float, power_percent: float):
        self.aim_yaw_deg = float(aim_deg) % 360.0
        self._sync_address_rig_and_guide()
        self._apply_striking_perspective_camera()
        self.play_plotter.render()
        if self.turn_phase == "AIMING":
            self._trigger_player_shot(from_ai=True, from_gesture=False)

    def _trigger_player_shot(self, from_ai: bool = False, from_gesture: bool = False):
        if self.turn_phase != "AIMING":
            return
        active_xy = self._active_ball_xy()
        if self._is_dual_ball_mode() and self._is_ai_turn():
            self._prev_ai_turn_ball_xy_mm = (float(active_xy[0]), float(active_xy[1]))
        else:
            self._prev_turn_ball_xy_mm = (float(active_xy[0]), float(active_xy[1]))
        self.turn_phase = "SWINGING"
        if self._is_ai_turn():
            self.ai_stroke_count += 1
        else:
            self.stroke_count += 1
        self._held_actions.clear()
        self._init_live_trajectory(active_xy)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self.player_rig.trigger_swing()
        self._play_character_shot_sfx()
        self._update_rule_board_ui()
        self.lbl_top_banner.hide()
        self._update_phase_status_ui()
        if hasattr(self, "_on_player_shot_fired"):
            self._on_player_shot_fired(self.aim_yaw_deg, from_ai=from_ai, from_gesture=from_gesture)
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("SWINGING")

    def _enter_phase_wait_settle(self):
        self.turn_phase = "WAIT_SETTLE"
        self.phase_timer_s = 0.0
        self._settle_moved_away = False
        self._settle_Candidate_xy = self._traj_last_valid_xy
        self._settle_still_count = 0
        self._set_play_ctrl_visible(False)
        if hasattr(self, "_scenery") and self._scenery is not None and hasattr(self._scenery, "set_clouds_opacity"):
            self._scenery.set_clouds_opacity(0.05)
        wait_s = getattr(cfg, "MANUAL_MOVE_WAIT_SEC", 3.0)
        self._show_loading_overlay(title=f"⛳ 샷 진행 중... ({wait_s:.1f}초)", desc="", show_sim_btn=False)
        self.lbl_top_banner.hide()
        self._update_phase_status_ui()
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("WAIT_SETTLE")

    def _simulate_manual_ball_move(self):
        if self.turn_phase != "WAIT_SETTLE":
            return
        rad = np.deg2rad(self.aim_yaw_deg)
        bx, by = self._active_ball_xy()
        nx = float(np.clip(bx + cfg.SIM_SHOT_DIST_MM * np.cos(rad), -205.0, 205.0))
        ny = float(np.clip(by + cfg.SIM_SHOT_DIST_MM * np.sin(rad), -205.0, 205.0))
        self._enter_phase_ball_rolling((nx, ny), is_sim_shot=True)

    def _enter_phase_ball_rolling(self, new_ball_xy, is_sim_shot: bool = False):
        self.turn_phase = "BALL_ROLLING"
        self.phase_timer_s = 0.0
        self._is_sim_rolling = bool(is_sim_shot)
        if hasattr(self, "_scenery") and self._scenery is not None and hasattr(self._scenery, "set_clouds_opacity"):
            self._scenery.set_clouds_opacity(0.04)
        active_xy = self._active_ball_xy()
        start_pt = (float(active_xy[0]), float(active_xy[1]))
        end_pt = (float(new_ball_xy[0]), float(new_ball_xy[1]))
        self.roll_start_xy_mm, self.roll_end_xy_mm = start_pt, end_pt
        self.roll_progress = 0.0

        if is_sim_shot or not hasattr(self, "_traj_points_mm") or len(self._traj_points_mm) < 2:
            path = [start_pt, end_pt]
        else:
            prev_st = self._active_target_stage()
            self._check_gateball_segment(self._traj_last_valid_xy, end_pt, render_ring=False)
            if self._active_target_stage() > prev_st and not getattr(self, "_traj_event_log", ""):
                self._traj_event_log = f"⛳ {prev_st}게이트 통과! (+1점)" if prev_st in (1, 2, 3) else "🏆 골스틱 명중! (+2점)"
            path = list(self._traj_points_mm)
            if np.hypot(end_pt[0] - path[-1][0], end_pt[1] - path[-1][1]) >= 1.5:
                path.append(end_pt)

        cum_d = [0.0]
        for i in range(1, len(path)):
            cum_d.append(cum_d[-1] + float(np.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])))
        self._roll_path_mm = path
        self._roll_cum_dist = np.array(cum_d, dtype=np.float32)
        total_roll_mm = float(self._roll_cum_dist[-1])
        self.roll_duration_s = float(np.clip(cfg.ROLL_BASE_SEC + total_roll_mm / cfg.ROLL_DIST_DIVISOR, cfg.ROLL_MIN_SEC, cfg.ROLL_MAX_SEC))

        # 사람 턴일 때 게이트/골폴 통과 컷인이 아직 안 떴다면:
        # - 강타(135mm 이상) 시 'power' 나이스샷 컷인 (이경영은 ingame_logo3)
        # - 못 친 샷(게이트 미통과 & 135mm 미만)이고 이경영 선택 시 'miss' 컷인 (ingame_boss_lee + ingame_logo1)
        if (
            not self._is_ai_turn()
            and not getattr(self, "_nice_shot_cutin_shown_this_turn", False)
            and hasattr(self, "trigger_nice_shot_cutin")
        ):
            if total_roll_mm >= self.POWER_SHOT_CUTIN_DIST_MM:
                self._nice_shot_cutin_shown_this_turn = True
                self.trigger_nice_shot_cutin("power")
            elif getattr(self, "selected_character", "kim") == "lee":
                self._nice_shot_cutin_shown_this_turn = True
                self.trigger_nice_shot_cutin("miss")

        self.loading_overlay.hide()
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)

        ev_note = getattr(self, "_traj_event_log", "")
        if ev_note:
            self.lbl_top_banner.setText(ev_note)
            self.lbl_top_banner.show()
            if hasattr(self, "_reposition_play_hud"):
                self._reposition_play_hud()
        else:
            self.lbl_top_banner.hide()
        self._update_phase_status_ui()
        if hasattr(self, "_on_ball_settled_for_ros"):
            self._on_ball_settled_for_ros(end_pt)
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("BALL_ROLLING")

    def _sample_roll_path(self, ease_u: float):
        path = getattr(self, "_roll_path_mm", [self.roll_start_xy_mm, self.roll_end_xy_mm])
        cum_d = getattr(self, "_roll_cum_dist", np.array([0.0, 1.0], dtype=np.float32))
        total_d = float(cum_d[-1])
        if total_d <= 1e-4 or len(path) < 2:
            return self.roll_end_xy_mm[0], self.roll_end_xy_mm[1], float(np.rad2deg(np.arctan2(self.roll_end_xy_mm[1] - self.roll_start_xy_mm[1], self.roll_end_xy_mm[0] - self.roll_start_xy_mm[0])))

        target_d = float(np.clip(ease_u, 0.0, 1.0)) * total_d
        idx = int(np.clip(np.searchsorted(cum_d, target_d, side="right") - 1, 0, len(path) - 2))
        d0, d1 = float(cum_d[idx]), float(cum_d[idx + 1])
        local_t = (target_d - d0) / max(d1 - d0, 1e-6)
        x0, y0 = path[idx]
        x1, y1 = path[idx + 1]
        return x0 + (x1 - x0) * local_t, y0 + (y1 - y0) * local_t, float(np.rad2deg(np.arctan2(y1 - y0, x1 - x0)))

    def _update_phase_status_ui(self):
        self._update_ball_pos_hud(self._active_ball_xy())

    def reset_game_progress(self):
        if hasattr(self, "_rescan_field_from_cameras"):
            self._rescan_field_from_cameras(scan_gates=True, render_scene=True)
        self.turn_number = 1
        self.ai_target_stage = 1
        self.ai_score = 0
        self.ai_stroke_count = 0
        self.current_turn_type = self._resolve_first_turn_type()
        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0
        self._ball_streak = 0
        self._ball_streak_cam2 = 0
        self._prev_turn_ball_xy_mm = None
        self._prev_ai_turn_ball_xy_mm = None
        self._active_hazard_info = None
        self._result_dialog_shown = False
        self._held_actions.clear()
        self._init_live_trajectory(self._active_ball_xy())
        self._update_rule_board_ui()
        self._update_target_highlight_ring(render_now=False)
        self._enter_phase_robot_approach()

    def _update_rule_board_ui(self):
        stage = self._active_target_stage()
        t_str = f"{stage}게이트" if stage in (1, 2, 3) else ("골스틱" if stage == 4 else "완주!")
        mode = getattr(self, "game_mode", "PRACTICE")
        if mode == "AI_VS_HUMAN":
            diff_ko = {"EASY": "하", "NORMAL": "중", "HARD": "상"}.get(str(getattr(self, "ai_difficulty", "NORMAL")).upper(), "중")
            turn_tag = "🟠AI차례" if self._is_ai_turn() else "⚪내차례"
            self.lbl_score_title.setText(
                f"⛳ 나 {self.score} vs AI({diff_ko}) {self.ai_score} · {turn_tag} ({self.turn_number}T · {t_str})"
            )
        elif mode == "AI_SOLO":
            self.lbl_score_title.setText(f"🔬 AI 단독 · {self.ai_score} / 5점 ({self.ai_stroke_count}타) · {t_str}")
        else:
            self.lbl_score_title.setText(f"⛳ {self.score} / 5점 ({self.stroke_count}타) · {t_str}")
        if hasattr(self, "btn_toggle_turn"):
            self.btn_toggle_turn.setVisible(mode == "AI_VS_HUMAN")
        if hasattr(self, "_reposition_play_hud"):
            self._reposition_play_hud()

    def _check_gateball_segment(self, p0_xy, p1_xy, render_ring: bool = False):
        is_ai = self._is_ai_turn()
        cur_stage = self.ai_target_stage if is_ai else self.next_target_stage
        if cur_stage > 4:
            return
        px, py = p0_xy
        bx, by = p1_xy
        step_dist = float(np.hypot(bx - px, by - py))

        for _ in range(2):
            cur_stage = self.ai_target_stage if is_ai else self.next_target_stage
            if cur_stage in (1, 2, 3):
                gid = cur_stage
                if gid not in self.locked_gates_pose_mm:
                    break
                gx, gy, yaw_deg = self.locked_gates_pose_mm[gid]
                yaw_rad = np.deg2rad(yaw_deg)
                ux, uy = float(np.cos(yaw_rad)), float(np.sin(yaw_rad))
                nx, ny = -uy, ux
                u0, n0 = (px - gx) * ux + (py - gy) * uy, (px - gx) * nx + (py - gy) * ny
                u1, n1 = (bx - gx) * ux + (by - gy) * uy, (bx - gx) * nx + (by - gy) * ny

                passed = ((n0 * n1 <= 0.0) and (abs(n0) > 0.2 or abs(n1) > 0.2) and abs(u0 + (abs(n0) / max(abs(n0) + abs(n1), 1e-6)) * (u1 - u0)) <= 21.5) or (abs(u1) <= 19.0 and abs(n1) <= 7.5)
                if passed:
                    prev_stage = cur_stage
                    if is_ai:
                        self.ai_score += 1
                        self.ai_target_stage += 1
                    else:
                        self.score += 1
                        self.next_target_stage += 1
                        if hasattr(self, "trigger_nice_shot_cutin"):
                            self._nice_shot_cutin_shown_this_turn = True
                            self.trigger_nice_shot_cutin("gate")
                    self._update_rule_board_ui()
                    self._update_target_highlight_ring(render_now=render_ring)
                    if hasattr(self, "_on_gate_progressed"):
                        self._on_gate_progressed(prev_stage, is_ai)
                else:
                    break

            elif cur_stage == 4:
                pole_x, pole_y = self.locked_pole_xy_mm
                if step_dist > 1e-4:
                    vx, vy = bx - px, by - py
                    t = np.clip(((pole_x - px) * vx + (pole_y - py) * vy) / (vx * vx + vy * vy), 0.0, 1.0)
                    dist_mm = float(np.hypot(pole_x - (px + t * vx), pole_y - (py + t * vy)))
                else:
                    dist_mm = float(np.hypot(pole_x - bx, pole_y - by))
                if dist_mm <= self.pole_hit_radius_mm + 4.0:
                    prev_stage = cur_stage
                    if is_ai:
                        self.ai_score += 2
                        self.ai_target_stage = 5
                    else:
                        self.score += 2
                        self.next_target_stage = 5
                        if hasattr(self, "trigger_nice_shot_cutin"):
                            self._nice_shot_cutin_shown_this_turn = True
                            self.trigger_nice_shot_cutin("pole")
                    self._update_rule_board_ui()
                    self._update_target_highlight_ring(render_now=render_ring)
                    if hasattr(self, "_on_gate_progressed"):
                        self._on_gate_progressed(prev_stage, is_ai)
                break

    def _rescan_field_from_cameras(self, scan_gates: bool = True, render_scene: bool = False):
        """현재 CAM1/CAM2 영상에서 공·게이트·골스틱 최신 위치를 즉시 재탐색하고 필요 시 3D 씬을 갱신"""
        bgr1, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
        dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])

        if scan_gates:
            self.gates_locked = False
            self.gates_pose_mm = {}
            self._latest_gates_px = {}
            self._latest_gates_boxes = {}
            self._gate_miss_streak = {}
            self.goal_pole_detected = False
            self._latest_pole_px = None
            self._locked_gate_exclude = None

        c1_found, c1_xy = False, self.locked_ball_xy_mm
        c2_found, c2_xy = False, self.locked_ball_xy_mm
        g_pose_map = {}

        if (scan_gates or not real2 or len(getattr(self, "pts2", [])) < 4) and len(self.pts) == 4 and bgr1 is not None:
            M_bgr1 = cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
            warped1 = cv2.warpPerspective(bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
            self.latest_warped_bgr = warped1
            c1_xy, c1_found, _, g_pose_map, _, _, _ = self._detect_scene(warped1, track_gates=scan_gates)
            self.ball_xy_mm, self.ball_found = c1_xy, c1_found
            if scan_gates and g_pose_map:
                self.gates_pose_mm = g_pose_map

        if real2 and bgr2 is not None and len(getattr(self, "pts2", [])) == 4:
            if scan_gates and hasattr(self, "_ensure_cam2_pts2_aligned_with_gates"):
                self._cam2_pts2_auto_aligned = False
                self._ensure_cam2_pts2_aligned_with_gates(bgr2, force=True)
            M_bgr2 = cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)
            c2_xy, c2_found, _ = self._detect_ball_on_cam2(
                bgr2=bgr2,
                M_bgr2=M_bgr2,
                refresh_gates=scan_gates,
                use_local_first=False,
            )
            self.ball2_xy_mm, self.ball2_found = c2_xy, c2_found

        # scan_gates=True일 때는 위에서 CAM1이 게이트+공을 이미 스캔했고, scan_gates=False에서 CAM2가 실패했으면 CAM1으로 다단계 폴백 스캔
        if (not scan_gates) and (not c2_found) and len(self.pts) == 4 and bgr1 is not None:
            M_bgr1 = cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
            c1_xy, c1_found, _, _, _, _ = self._detect_ball_on_cam1(
                bgr1=bgr1,
                M_bgr1=M_bgr1,
                refresh_gates=False,
                use_local_first=False,
            )
            self.ball_xy_mm, self.ball_found = c1_xy, c1_found

        fused_ok, fused_xy, _ = self._fuse_dual_cameras_for(c1_found, c1_xy, c2_found, c2_xy, check_jump=False, prior_xy=self.locked_ball_xy_mm)
        if fused_ok:
            self.ball_xy_mm = fused_xy
            self.ball_found = True
            self.ever_ball_found = True
            self.last_valid_ball_xy_mm = (float(fused_xy[0]), float(fused_xy[1]))
            self.locked_ball_xy_mm = (float(fused_xy[0]), float(fused_xy[1]))
        elif c1_found:
            self.ever_ball_found = True
            self.last_valid_ball_xy_mm = (float(c1_xy[0]), float(c1_xy[1]))
            self.locked_ball_xy_mm = (float(c1_xy[0]), float(c1_xy[1]))
        elif self.ever_ball_found:
            self.locked_ball_xy_mm = (float(self.last_valid_ball_xy_mm[0]), float(self.last_valid_ball_xy_mm[1]))

        if self._is_dual_ball_mode():
            o_ok, o_xy, _ = self._sync_ai_orange_from_latest(check_jump=False)
            if o_ok:
                self.ai_ball_xy_mm = o_xy
                self.ai_ball_found = True
                self.ai_ever_ball_found = True
                self.ai_last_valid_ball_xy_mm = (float(o_xy[0]), float(o_xy[1]))
                self.ai_locked_ball_xy_mm = (float(o_xy[0]), float(o_xy[1]))
            elif getattr(self, "ai_ever_ball_found", False):
                prev_ai = getattr(self, "ai_last_valid_ball_xy_mm", (120.0, -120.0))
                self.ai_locked_ball_xy_mm = (float(prev_ai[0]), float(prev_ai[1]))

        if scan_gates:
            if not self.gates_pose_mm and not self.goal_pole_detected and hasattr(self, "_load_locked_gates_from_disk"):
                self._load_locked_gates_from_disk()
            if self.gates_pose_mm or self.goal_pole_detected:
                self._lock_current_gates()
                self._update_gate_lock_ui(locked=True)

        active_xy = self._active_ball_xy()
        self._cur_display_ball_xy = active_xy
        self._update_ball_pos_hud(active_xy)
        self._init_live_trajectory(active_xy)
        print(
            f"[FieldScan] white={self.ball_found}({getattr(self, '_active_cam_source', '?')}) "
            f"{tuple(round(x, 1) for x in self.locked_ball_xy_mm)}, "
            f"orange={getattr(self, 'ai_ball_found', False)} {tuple(round(x, 1) for x in getattr(self, 'ai_locked_ball_xy_mm', (0.0, 0.0)))}, "
            f"gates={sorted(self.locked_gates_pose_mm.keys())}, pole={self.goal_pole_detected}",
            flush=True,
        )

        if render_scene and self.stack.currentWidget() is self.play_page:
            self._play_scene_built = False
            self._rebuild_play_scene()
            if self.turn_phase == "AIMING":
                self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self._active_ball_xy())
                self._sync_address_rig_and_guide()
                self._apply_striking_perspective_camera()
            self.play_plotter.render()
            if hasattr(self, "_publish_snapshot") and hasattr(self, "_current_game_id"):
                self._publish_snapshot(self._current_game_id(), scan_trigger="MANUAL_RESCAN")

    def _on_manual_field_rescan_clicked(self):
        """수동 재탐색 버튼 클릭 시 공·게이트를 재탐색하고 사람 턴이면 로봇도 새 공 위치로 이동·정렬."""
        if hasattr(self, "_align_requested_in_rolling"):
            self._align_requested_in_rolling = False
        self._rescan_field_from_cameras(scan_gates=True, render_scene=True)
        if (
            self.stack.currentWidget() is getattr(self, "play_page", None)
            and getattr(self, "turn_phase", "") in ("AIMING", "ROBOT_APPROACH", "HAZARD_HOLD", "WAIT_SETTLE")
            and not self._is_ai_turn()
        ):
            self._enter_phase_robot_approach()

    def enter_game_play_page(self):
        if self._is_transitioning:
            return False
        if not self._require_plant_scan_before_play():
            return False
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()

        self.ball_found = False
        self.ball2_found = False
        self.ever_ball_found = False
        self._ball_streak = 0
        self._ball_streak_cam2 = 0

        self._rescan_field_from_cameras(scan_gates=True, render_scene=False)
        bgr1, _, _, _, _, _ = self.get_logical_cam_streams()

        depth = self.cam.latest_depth if self.cam.latest_depth is not None else None
        if depth is not None and len(getattr(self, "depth_pts", [])) == 4:
            if not self._update_depth_roi_warp(depth):
                self._is_transitioning = False
                if hasattr(self, "lbl_setup_status"):
                    self.lbl_setup_status.setText(self._depth_roi_status)
                return False

        if not self.terrain_ready or self._terrain_mesh is None:
            if not (hasattr(self, "_load_saved_terrain_ply") and self._load_saved_terrain_ply()):
                if self._run_terrain_extraction(show_in_setup=False) is False:
                    self._is_transitioning = False
                    return False

        if hasattr(self, "_commit_completed_calibration"):
            self._commit_completed_calibration()

        if not self.ball_found and not self.ever_ball_found:
            self.locked_ball_xy_mm = (-120.0, -120.0)
        if self._is_dual_ball_mode() and not getattr(self, "ai_ball_found", False) and not getattr(self, "ai_ever_ball_found", False):
            self.ai_locked_ball_xy_mm = (120.0, -120.0)

        self.cam_zoom_scale = 1.0
        self.turn_number = 1
        self.ai_target_stage = 1
        self.ai_score = 0
        self.ai_stroke_count = 0
        self.current_turn_type = self._resolve_first_turn_type()
        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0
        self._prev_turn_ball_xy_mm = None
        self._prev_ai_turn_ball_xy_mm = None
        self._active_hazard_info = None
        self._result_dialog_shown = False
        self._is_sim_rolling = False
        active_xy = self._active_ball_xy()
        self._cur_display_ball_xy = active_xy
        self._init_live_trajectory(active_xy)
        self._update_rule_board_ui()

        self._play_scene_built = False
        self.stack.setCurrentWidget(self.play_page)
        self._is_transitioning = False
        self.activateWindow()
        self.play_page.setFocus()

        def _init_play():
            if not self.ball_found or len(self.locked_gates_pose_mm) < 3:
                self._rescan_field_from_cameras(scan_gates=(len(self.locked_gates_pose_mm) < 3), render_scene=False)
            self._reposition_overlays()
            if hasattr(self, "_reposition_play_hud"):
                self._reposition_play_hud()
            self._rebuild_play_scene()
            self._enter_phase_robot_approach()

        QTimer.singleShot(30, _init_play)
        return True