#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""듀얼캠 융합, 공 궤적 기록, 게이트/골스틱 통과 판정 및 턴 상태 전환 모듈"""

import cv2
import numpy as np
from PyQt5.QtCore import QTimer

import game_config as cfg
from play_loop_mixin import PlayLoopMixin


class TurnRulesMixin(PlayLoopMixin):
    TRACK_BASE_JUMP_MM = 90.0
    TRACK_MISS_EXPAND_MM = 38.0
    TRACK_MAX_JUMP_CAP_MM = 280.0
    TRACK_MIN_STEP_MM = 2.5
    AIMING_RESCAN_INTERVAL_S = 1.0

    def _is_ai_turn(self) -> bool:
        return (
            getattr(self, "game_mode", "PRACTICE") in ("AI_VS_HUMAN", "AI_SOLO")
            and getattr(self, "current_turn_type", "HUMAN") == "AI_BOT"
        )

    def _active_stage(self) -> int:
        return int(self.ai_target_stage if self._is_ai_turn() else self.next_target_stage)

    def _active_target_stage(self) -> int:
        return self._active_stage()

    def _suggest_aim_angle_to_next_target(self, from_xy) -> float:
        bx, by = from_xy
        tx, ty = 0.0, 0.0
        stage = self._active_target_stage()
        if stage in (1, 2, 3) and stage in self.locked_gates_pose_mm:
            tx, ty, _ = self.locked_gates_pose_mm[stage]
        elif stage == 4:
            tx, ty = self.locked_pole_xy_mm
        dx, dy = tx - bx, ty - by
        if np.hypot(dx, dy) < 1e-3:
            return 45.0
        return float(np.rad2deg(np.arctan2(dy, dx)) % 360.0)

    def _detect_ball_on_cam2(self, warped_bgr2):
        saved = (
            getattr(self, "_ball_streak", 0),
            getattr(self, "_latest_gates_px", {}),
            getattr(self, "_latest_gates_boxes", {}),
            getattr(self, "goal_pole_xy_mm", (0.0, 0.0)),
            getattr(self, "goal_pole_detected", False),
            getattr(self, "_latest_pole_px", None),
            getattr(self, "_locked_gate_exclude", None),
        )
        self._ball_streak = getattr(self, "_ball_streak_cam2", 0)
        # CAM2는 각도가 다르므로 CAM1 시점의 게이트 마스크로 가리지 않도록 임시 해제
        self._locked_gate_exclude = None
        try:
            raw_xy, b2_found, b2_px, _, _, _, _ = self._detect_scene(warped_bgr2, track_gates=False)
            self._ball_streak_cam2 = getattr(self, "_ball_streak", 0)
        finally:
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
                return (float(np.clip(mapped[0], -225.0, 225.0)), float(np.clip(mapped[1], -225.0, 225.0))), True, b2_px
        else:
            self._latest_b2_warp_px = None
        return raw_xy, b2_found, b2_px

    def _fuse_dual_cameras(self, c1_found: bool, c1_xy, c2_found: bool, c2_xy, check_jump: bool):
        ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
        lx, ly = getattr(self, "_traj_last_valid_xy", self.locked_ball_xy_mm)
        missed = getattr(self, "_traj_missed_frames", 0)
        phase = getattr(self, "turn_phase", "")
        if check_jump and phase in ("AIMING", "ROBOT_APPROACH"):
            allowed_jump = 35.0
        else:
            allowed_jump = min(self.TRACK_MAX_JUMP_CAP_MM, self.TRACK_BASE_JUMP_MM + missed * self.TRACK_MISS_EXPAND_MM)

        ok1 = bool(c1_found) and (not check_jump or float(np.hypot(c1_xy[0] - lx, c1_xy[1] - ly)) <= allowed_jump)
        ok2 = bool(c2_found)
        c2_corr = (0.0, 0.0)
        if ok2:
            c2_corr = (float(np.clip(c2_xy[0] + ox, -220.0, 220.0)), float(np.clip(c2_xy[1] + oy, -220.0, 220.0)))
            if check_jump and float(np.hypot(c2_corr[0] - lx, c2_corr[1] - ly)) > allowed_jump:
                ok2 = False

        has_fb = getattr(self, "H_cam2_to_mm", None) is not None
        # 플레이 중에는 CAM1 로봇팔 오인식이 _cam2_offset_mm을 오염시키지 않도록 Setup(check_jump=False)에서만 보정
        if ok1 and ok2 and (not check_jump) and (not has_fb):
            raw_dx, raw_dy = float(c1_xy[0] - c2_xy[0]), float(c1_xy[1] - c2_xy[1])
            if np.hypot(raw_dx, raw_dy) <= 45.0:
                ox = 0.80 * ox + 0.20 * raw_dx
                oy = 0.80 * oy + 0.20 * raw_dy
                self._cam2_offset_mm = (ox, oy)
                c2_corr = (float(np.clip(c2_xy[0] + ox, -220.0, 220.0)), float(np.clip(c2_xy[1] + oy, -220.0, 220.0)))

        # 공 트래킹 메인: CAM2 우선 (CAM1 로봇팔 간섭 회피), CAM2 미검출/미연결 시에만 CAM1 폴백
        if ok2:
            self._active_cam_source = "CAM2"
            return True, c2_corr, "CAM2"
        if ok1:
            self._active_cam_source = "CAM1"
            return True, (float(c1_xy[0]), float(c1_xy[1])), "CAM1"
        self._active_cam_source = "NONE"
        self._ball_confidence = max(0.0, float(getattr(self, "_ball_confidence", 0.0) or 0.0) * 0.96)
        return False, (lx, ly), "NONE"

    def _probe_current_ball_from_cams(self, bgr1, bgr2, M_bgr1, M_bgr2):
        """CAM1 / CAM2 워프 화면에서 현재 공 위치를 한 번 찍어 반환"""
        c1_found, c1_xy = False, self.ball_xy_mm
        c2_found, c2_xy = False, self.ball2_xy_mm

        if M_bgr1 is not None and bgr1 is not None:
            warped1 = cv2.warpPerspective(bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
            self.latest_warped_bgr = warped1
            c1_xy, c1_found, _, _, _, _, _ = self._detect_scene(warped1, track_gates=False)

        if M_bgr2 is not None and bgr2 is not None:
            warped2 = cv2.warpPerspective(bgr2, M_bgr2, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
            self.latest_warped_bgr2 = warped2
            c2_xy, c2_found, _ = self._detect_ball_on_cam2(warped2)

        self.ball_found, self.ball_xy_mm = c1_found, c1_xy
        self.ball2_found, self.ball2_xy_mm = c2_found, c2_xy
        return self._fuse_dual_cameras(c1_found, c1_xy, c2_found, c2_xy, check_jump=False)

    def _sync_aiming_ball_position(self, new_xy):
        # 로봇이 공 근처로 접근/타격 중일 때는 채·로봇팔 가림으로 공 위치가 튀지 않도록 기존 좌표 고정
        if getattr(self, "_robot_state", "IDLE") in ("MOVING", "ALIGNING", "SWINGING", "STRIKING", "EXECUTING"):
            self._aim_reacquire_streak = 0
            return False
        if getattr(self, "_pending_ai_shot", None) is not None:
            self._aim_reacquire_streak = 0
            return False
        cur_conf = max(
            float(getattr(self, "_last_ball_conf_c1", 1.0)),
            float(getattr(self, "_last_ball_conf_c2", 1.0)),
        )
        if cur_conf < 0.50:
            self._aim_reacquire_streak = 0
            return False

        nx, ny = float(new_xy[0]), float(new_xy[1])
        ox, oy = self.locked_ball_xy_mm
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
        self.locked_ball_xy_mm = (nx, ny)
        self.ever_ball_found = True
        self.last_valid_ball_xy_mm = (nx, ny)
        self._init_live_trajectory((nx, ny))
        self._set_ball_actor_pose(nx, ny, roll_deg=self.ball_spin_deg)
        self._sync_address_rig_and_guide()
        self._apply_striking_perspective_camera()
        self._update_ball_pos_hud((nx, ny))
        return True

    def _init_live_trajectory(self, start_xy):
        sx, sy = float(start_xy[0]), float(start_xy[1])
        self._traj_points_mm = [(sx, sy)]
        self._traj_last_valid_xy = (sx, sy)
        self._traj_smooth_xy = (sx, sy)
        self._traj_missed_frames = 0
        self._traj_event_log = ""
        self._roll_path_mm = [(sx, sy)]
        self._roll_cum_dist = np.array([0.0], dtype=np.float32)

    def _step_live_trajectory(self, fused_found: bool, fused_xy):
        if not hasattr(self, "_traj_points_mm"):
            self._init_live_trajectory(self.locked_ball_xy_mm)
        if not fused_found:
            self._traj_missed_frames += 1
            return False

        self._traj_missed_frames = 0
        px_s, py_s = getattr(self, "_traj_smooth_xy", self._traj_last_valid_xy)
        sx = 0.65 * float(fused_xy[0]) + 0.35 * px_s
        sy = 0.65 * float(fused_xy[1]) + 0.35 * py_s
        self._traj_smooth_xy = (sx, sy)

        lx, ly = self._traj_last_valid_xy
        if float(np.hypot(sx - lx, sy - ly)) >= self.TRACK_MIN_STEP_MM:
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

        safe_hw = getattr(cfg, "GATE_SAFE_HALF_WIDTH_MM", 36.0)
        safe_hd = getattr(cfg, "GATE_SAFE_HALF_DEPTH_MM", 30.0)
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
                    continue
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
        safe_hw = getattr(cfg, "GATE_SAFE_HALF_WIDTH_MM", 36.0) + 6.0
        safe_hd = getattr(cfg, "GATE_SAFE_HALF_DEPTH_MM", 30.0) + 6.0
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
        self._hazard_cand_xy = self.locked_ball_xy_mm
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self._init_live_trajectory(self.locked_ball_xy_mm)

        rx, ry = hazard["drop_xy"]
        prev_xy = hazard.get("prev_xy")
        prev_hint = ""
        if prev_xy is not None and float(np.hypot(prev_xy[0] - self.locked_ball_xy_mm[0], prev_xy[1] - self.locked_ball_xy_mm[1])) >= 8.0:
            prev_hint = f"\n(또는 이전 위치 ({prev_xy[0]:.0f}, {prev_xy[1]:.0f}))"

        if hasattr(self, "_update_hazard_drop_marker"):
            self._update_hazard_drop_marker((rx, ry), visible=True, render_now=False)

        self._show_loading_overlay(
            title=f"⚠ {hazard['reason']} — 로봇 접근 불가",
            desc=f"파란 원 추천 위치 ({rx:.0f}, {ry:.0f})로 공을 옮겨주세요{prev_hint}",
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
        hazard = self._check_ball_hazard_and_recommend(
            self.locked_ball_xy_mm, getattr(self, "_prev_turn_ball_xy_mm", None)
        )
        if not hazard["is_hazard"]:
            self._active_hazard_info = None
            if hasattr(self, "_update_hazard_drop_marker"):
                self._update_hazard_drop_marker(visible=False, render_now=False)
            self._enter_phase_robot_approach()
        else:
            self._enter_phase_hazard_hold(hazard)

    def _enter_phase_robot_approach(self):
        hazard = self._check_ball_hazard_and_recommend(
            self.locked_ball_xy_mm, getattr(self, "_prev_turn_ball_xy_mm", None)
        )
        if hazard["is_hazard"]:
            self._enter_phase_hazard_hold(hazard)
            return

        self._active_hazard_info = None
        if hasattr(self, "_update_hazard_drop_marker"):
            self._update_hazard_drop_marker(visible=False, render_now=False)

        self.turn_phase = "ROBOT_APPROACH"
        self.phase_timer_s = 0.0
        self._held_actions.clear()
        self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self._init_live_trajectory(self.locked_ball_xy_mm)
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
        self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)
        if hasattr(self, "_scenery") and self._scenery is not None and hasattr(self._scenery, "set_clouds_opacity"):
            self._scenery.set_clouds_opacity(0.14)
        is_ai = self._is_ai_turn()
        self.loading_overlay.hide()
        if is_ai:
            self.lbl_top_banner.setText("🤖 로키 봇(AI)이 최적의 타격 전략을 계산 중입니다...")
            self.lbl_top_banner.show()
            if hasattr(self, "_reposition_play_hud"):
                self._reposition_play_hud()
        else:
            self.lbl_top_banner.hide()
        self._set_play_ctrl_visible(not is_ai)
        self.player_rig.state = "address"
        self.player_rig.set_visibility(True)
        self._sync_address_rig_and_guide()
        self._apply_striking_perspective_camera()
        self._update_phase_status_ui()
        self.play_plotter.render()
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("AIMING")
        if (not is_ai) and getattr(self, "selected_character", "kim") == "lee" and hasattr(self, "_play_sfx_nonblocking"):
            self._play_sfx_nonblocking("mymood.wav")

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
        self._prev_turn_ball_xy_mm = (float(self.locked_ball_xy_mm[0]), float(self.locked_ball_xy_mm[1]))
        self.turn_phase = "SWINGING"
        if self._is_ai_turn():
            self.ai_stroke_count += 1
        else:
            self.stroke_count += 1
        self._held_actions.clear()
        self._init_live_trajectory(self.locked_ball_xy_mm)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self.player_rig.trigger_swing()
        if (not from_ai) and getattr(self, "selected_character", "kim") == "lee" and hasattr(self, "_play_sfx_nonblocking"):
            self._play_sfx_nonblocking("youngcha.wav")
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
        bx, by = self.locked_ball_xy_mm
        nx = float(np.clip(bx + cfg.SIM_SHOT_DIST_MM * np.cos(rad), -205.0, 205.0))
        ny = float(np.clip(by + cfg.SIM_SHOT_DIST_MM * np.sin(rad), -205.0, 205.0))
        self._enter_phase_ball_rolling((nx, ny), is_sim_shot=True)

    def _enter_phase_ball_rolling(self, new_ball_xy, is_sim_shot: bool = False):
        self.turn_phase = "BALL_ROLLING"
        self.phase_timer_s = 0.0
        self._is_sim_rolling = bool(is_sim_shot)
        if hasattr(self, "_scenery") and self._scenery is not None and hasattr(self._scenery, "set_clouds_opacity"):
            self._scenery.set_clouds_opacity(0.04)
        start_pt = (float(self.locked_ball_xy_mm[0]), float(self.locked_ball_xy_mm[1]))
        end_pt = (float(new_ball_xy[0]), float(new_ball_xy[1]))
        self.roll_start_xy_mm, self.roll_end_xy_mm = start_pt, end_pt
        self.roll_progress = 0.0

        if is_sim_shot or not hasattr(self, "_traj_points_mm") or len(self._traj_points_mm) < 2:
            path = [start_pt, end_pt]
        else:
            self._check_gateball_segment(self._traj_last_valid_xy, end_pt, render_ring=False)
            path = list(self._traj_points_mm)
            if np.hypot(end_pt[0] - path[-1][0], end_pt[1] - path[-1][1]) >= 1.5:
                path.append(end_pt)

        cum_d = [0.0]
        for i in range(1, len(path)):
            cum_d.append(cum_d[-1] + float(np.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])))
        self._roll_path_mm = path
        self._roll_cum_dist = np.array(cum_d, dtype=np.float32)
        self.roll_duration_s = float(np.clip(cfg.ROLL_BASE_SEC + float(self._roll_cum_dist[-1]) / cfg.ROLL_DIST_DIVISOR, cfg.ROLL_MIN_SEC, cfg.ROLL_MAX_SEC))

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
        self._update_ball_pos_hud(self.locked_ball_xy_mm)

    def reset_game_progress(self):
        if hasattr(self, "_rescan_field_from_cameras"):
            self._rescan_field_from_cameras(scan_gates=True, render_scene=True)
        self.turn_number = 1
        self.ai_target_stage = 1
        self.ai_score = 0
        self.ai_stroke_count = 0
        self.current_turn_type = "AI_BOT" if getattr(self, "game_mode", "PRACTICE") == "AI_SOLO" else "HUMAN"
        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0
        self._ball_streak = 0
        self._ball_streak_cam2 = 0
        self._prev_turn_ball_xy_mm = None
        self._active_hazard_info = None
        self._held_actions.clear()
        self._init_live_trajectory(self.locked_ball_xy_mm)
        self._update_rule_board_ui()
        self._update_target_highlight_ring(render_now=False)
        self._enter_phase_robot_approach()

    def _update_rule_board_ui(self):
        stage = self._active_target_stage()
        t_str = f"{stage}게이트" if stage in (1, 2, 3) else ("골스틱" if stage == 4 else "완주!")
        mode = getattr(self, "game_mode", "PRACTICE")
        if mode == "AI_VS_HUMAN":
            turn_tag = "🤖AI차례" if self._is_ai_turn() else "🙋내차례"
            self.lbl_score_title.setText(
                f"⛳ 나 {self.score} vs AI {self.ai_score} · {turn_tag} ({self.turn_number}T · {t_str})"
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

        if len(self.pts) == 4 and bgr1 is not None:
            M_bgr1 = cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
            warped1 = cv2.warpPerspective(bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
            self.latest_warped_bgr = warped1
            c1_xy, c1_found, _, g_pose_map, _, _, _ = self._detect_scene(warped1, track_gates=scan_gates)
            self.ball_xy_mm, self.ball_found = c1_xy, c1_found
            if scan_gates and g_pose_map:
                self.gates_pose_mm = g_pose_map

        if real2 and bgr2 is not None and len(getattr(self, "pts2", [])) == 4:
            M_bgr2 = cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)
            warped2 = cv2.warpPerspective(bgr2, M_bgr2, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
            self.latest_warped_bgr2 = warped2
            c2_xy, c2_found, _ = self._detect_ball_on_cam2(warped2)
            self.ball2_xy_mm, self.ball2_found = c2_xy, c2_found

        fused_ok, fused_xy, _ = self._fuse_dual_cameras(c1_found, c1_xy, c2_found, c2_xy, check_jump=False)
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

        if scan_gates:
            if not self.gates_pose_mm and not self.goal_pole_detected and hasattr(self, "_load_locked_gates_from_disk"):
                self._load_locked_gates_from_disk()
            if self.gates_pose_mm or self.goal_pole_detected:
                self._lock_current_gates()
                self._update_gate_lock_ui(locked=True)

        self._cur_display_ball_xy = self.locked_ball_xy_mm
        self._update_ball_pos_hud(self.locked_ball_xy_mm)
        self._init_live_trajectory(self.locked_ball_xy_mm)
        print(
            f"[FieldScan] ball={self.ball_found}({getattr(self, '_active_cam_source', '?')}) "
            f"{tuple(round(x, 1) for x in self.locked_ball_xy_mm)}, "
            f"gates={sorted(self.locked_gates_pose_mm.keys())}, pole={self.goal_pole_detected}",
            flush=True,
        )

        if render_scene and self.stack.currentWidget() is self.play_page:
            self._play_scene_built = False
            self._rebuild_play_scene()
            if self.turn_phase == "AIMING":
                self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)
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
        if depth is not None and bgr1 is not None and self.latest_warped_depth is None:
            d_src = self._get_effective_depth_corners(bgr1.shape, depth.shape)
            if d_src is not None:
                valid_d = (depth > 200.0) & (depth < 1500.0)
                med_d = float(np.median(depth[valid_d])) if np.any(valid_d) else 700.0
                clean_d = np.where(valid_d, depth, med_d).astype(np.float32)
                dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
                M_d = cv2.getPerspectiveTransform(d_src, dst_warp)
                self.latest_warped_depth = cv2.warpPerspective(
                    clean_d, M_d, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                )

        if not self.terrain_ready or self._terrain_mesh is None:
            if not (hasattr(self, "_load_saved_terrain_ply") and self._load_saved_terrain_ply()):
                self._run_terrain_extraction(show_in_setup=False)

        if not self.ball_found and not self.ever_ball_found:
            self.locked_ball_xy_mm = (-120.0, -120.0)

        self._cur_display_ball_xy = self.locked_ball_xy_mm
        self._prev_turn_ball_xy_mm = None
        self._active_hazard_info = None
        self.cam_zoom_scale = 1.0
        self.turn_number = 1
        self.ai_target_stage = 1
        self.ai_score = 0
        self.ai_stroke_count = 0
        self.current_turn_type = "AI_BOT" if getattr(self, "game_mode", "PRACTICE") == "AI_SOLO" else "HUMAN"
        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0
        self._is_sim_rolling = False
        self._init_live_trajectory(self.locked_ball_xy_mm)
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