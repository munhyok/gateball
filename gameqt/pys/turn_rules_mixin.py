#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""사용자 중심 위저드 뷰어 + 클린 인게임 HUD + 우하단 롤 스타일 미니맵(탑뷰↔CAM1 스왑) 렌더링 모듈"""

import cv2
import numpy as np

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPixmap

import game_config as cfg


class TurnRulesMixin:
    TRACK_BASE_JUMP_MM = 90.0
    TRACK_MISS_EXPAND_MM = 38.0
    TRACK_MAX_JUMP_CAP_MM = 280.0
    TRACK_MIN_STEP_MM = 2.5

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
                self._ball_streak,
                self._latest_gates_px,
                self._latest_gates_boxes,
                self.goal_pole_xy_mm,
                self.goal_pole_detected,
                self._latest_pole_px,
                self._locked_gate_exclude,
            ) = saved

        if b2_found and b2_px is not None:
            self._latest_b2_warp_px = (float(b2_px[0]), float(b2_px[1]))
            H_mat = getattr(self, "H_cam2_to_mm", None)
            if H_mat is not None:
                pt_arr = np.array([[[float(b2_px[0]), float(b2_px[1])]]], dtype=np.float32)
                mapped = cv2.perspectiveTransform(pt_arr, H_mat)[0][0]
                mx = float(np.clip(mapped[0], -225.0, 225.0))
                my = float(np.clip(mapped[1], -225.0, 225.0))
                return (mx, my), True, b2_px
        else:
            self._latest_b2_warp_px = None

        return raw_xy, b2_found, b2_px

    def _fuse_dual_cameras(self, c1_found: bool, c1_xy, c2_found: bool, c2_xy, check_jump: bool):
        ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
        lx, ly = getattr(self, "_traj_last_valid_xy", self.locked_ball_xy_mm)
        missed = getattr(self, "_traj_missed_frames", 0)
        allowed_jump = min(
            self.TRACK_MAX_JUMP_CAP_MM,
            self.TRACK_BASE_JUMP_MM + missed * self.TRACK_MISS_EXPAND_MM,
        )

        ok1 = bool(c1_found)
        if ok1 and check_jump:
            if float(np.hypot(c1_xy[0] - lx, c1_xy[1] - ly)) > allowed_jump:
                ok1 = False

        ok2 = bool(c2_found)
        c2_corr = (0.0, 0.0)
        if ok2:
            c2_corr = (
                float(np.clip(c2_xy[0] + ox, -220.0, 220.0)),
                float(np.clip(c2_xy[1] + oy, -220.0, 220.0)),
            )
            if check_jump and float(np.hypot(c2_corr[0] - lx, c2_corr[1] - ly)) > allowed_jump:
                ok2 = False

        has_fb = getattr(self, "H_cam2_to_mm", None) is not None

        # 플레이 중에는 CAM1 로봇팔 오인식이 _cam2_offset_mm을 오염시키지 않도록 Setup(check_jump=False)에서만 보정
        if ok1 and ok2 and (not check_jump) and (not has_fb):
            raw_dx = float(c1_xy[0] - c2_xy[0])
            raw_dy = float(c1_xy[1] - c2_xy[1])
            if np.hypot(raw_dx, raw_dy) <= 45.0:
                ox = 0.80 * ox + 0.20 * raw_dx
                oy = 0.80 * oy + 0.20 * raw_dy
                self._cam2_offset_mm = (ox, oy)
                c2_corr = (
                    float(np.clip(c2_xy[0] + ox, -220.0, 220.0)),
                    float(np.clip(c2_xy[1] + oy, -220.0, 220.0)),
                )

        # 공 트래킹 메인: CAM2 우선 (CAM1 로봇팔 간섭 회피), CAM2 미검출/미연결 시에만 CAM1 폴백
        if ok2:
            self._active_cam_source = "CAM2"
            return True, c2_corr, "CAM2"

        if ok1:
            self._active_cam_source = "CAM1"
            return True, (float(c1_xy[0]), float(c1_xy[1])), "CAM1"

        self._active_cam_source = "NONE"
        return False, (lx, ly), "NONE"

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
        step_dist = float(np.hypot(sx - lx, sy - ly))
        if step_dist >= self.TRACK_MIN_STEP_MM:
            prev_stage = self._active_target_stage()
            self._check_gateball_segment((lx, ly), (sx, sy), render_ring=True)
            if self._active_target_stage() > prev_stage:
                if prev_stage in (1, 2, 3):
                    self._traj_event_log = f"⛳ {prev_stage}게이트 통과! (+1점)"
                elif prev_stage == 4:
                    self._traj_event_log = "🏆 골스틱 명중! (+2점)"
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

    def _is_point_safe_for_robot(self, x_mm: float, y_mm: float):
        """로봇 말렛이 게이트·골스틱·외벽과 충돌 없이 접근 가능한 위치인지 판정"""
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
                # 게이트 정면 통과 가능 통로(|lu| < pass_hw) 중 아치 바 바로 아래(|ln| < bar_hd)만 제외하고 예외(안전) 허용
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

                # 아직 통과 전인 목표 게이트 앞에서는 진입했던 방향(prev_ln) 쪽으로 구제해 무단 통과를 방지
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
        self.player_rig.set_visibility(False)
        self._set_aim_guide_visible(False)
        self._set_play_ctrl_visible(False)
        self._init_live_trajectory(self.locked_ball_xy_mm)

        if self._is_ai_turn():
            if hasattr(self, "_on_phase_changed"):
                self._on_phase_changed("ROBOT_APPROACH")
            self._enter_phase_aiming()
            return

        self._show_loading_overlay(
            title="🤖 타격 위치로 이동 중...",
            desc="잠시만 기다려 주세요",
            show_sim_btn=False,
        )
        self.lbl_top_banner.hide()
        self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
        self._update_phase_status_ui()
        self.play_plotter.render()
        if hasattr(self, "_on_phase_changed"):
            self._on_phase_changed("ROBOT_APPROACH")

    def _enter_phase_aiming(self):
        self.turn_phase = "AIMING"
        self.phase_timer_s = 0.0
        self.cam_orbit_offset_deg = 0.0
        self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)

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

        wait_s = getattr(cfg, "MANUAL_MOVE_WAIT_SEC", 5.0)
        self._show_loading_overlay(
            title=f"⛳ 샷 진행 중... ({wait_s:.1f}초)",
            desc="",
            show_sim_btn=False,
        )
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

        start_pt = (float(self.locked_ball_xy_mm[0]), float(self.locked_ball_xy_mm[1]))
        end_pt = (float(new_ball_xy[0]), float(new_ball_xy[1]))
        self.roll_start_xy_mm = start_pt
        self.roll_end_xy_mm = end_pt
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
            seg = float(np.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]))
            cum_d.append(cum_d[-1] + seg)
        self._roll_path_mm = path
        self._roll_cum_dist = np.array(cum_d, dtype=np.float32)

        total_path_mm = float(self._roll_cum_dist[-1])
        self.roll_duration_s = float(
            np.clip(cfg.ROLL_BASE_SEC + total_path_mm / cfg.ROLL_DIST_DIVISOR, cfg.ROLL_MIN_SEC, cfg.ROLL_MAX_SEC)
        )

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
            dx = self.roll_end_xy_mm[0] - self.roll_start_xy_mm[0]
            dy = self.roll_end_xy_mm[1] - self.roll_start_xy_mm[1]
            return self.roll_end_xy_mm[0], self.roll_end_xy_mm[1], float(np.rad2deg(np.arctan2(dy, dx)))

        target_d = float(np.clip(ease_u, 0.0, 1.0)) * total_d
        idx = int(np.searchsorted(cum_d, target_d, side="right")) - 1
        idx = int(np.clip(idx, 0, len(path) - 2))

        d0, d1 = float(cum_d[idx]), float(cum_d[idx + 1])
        local_t = (target_d - d0) / max(d1 - d0, 1e-6)
        x0, y0 = path[idx]
        x1, y1 = path[idx + 1]
        cx = x0 + (x1 - x0) * local_t
        cy = y0 + (y1 - y0) * local_t
        yaw = float(np.rad2deg(np.arctan2(y1 - y0, x1 - x0)))
        return cx, cy, yaw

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
        if stage in (1, 2, 3):
            t_str = f"{stage}게이트"
        elif stage == 4:
            t_str = "골스틱"
        else:
            t_str = "완주!"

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

                u0 = (px - gx) * ux + (py - gy) * uy
                n0 = (px - gx) * nx + (py - gy) * ny
                u1 = (bx - gx) * ux + (by - gy) * uy
                n1 = (bx - gx) * nx + (by - gy) * ny

                passed = False
                if (n0 * n1 <= 0.0) and (abs(n0) > 0.2 or abs(n1) > 0.2):
                    t = abs(n0) / max(abs(n0) + abs(n1), 1e-6)
                    if abs(u0 + t * (u1 - u0)) <= 21.5:
                        passed = True
                if not passed and abs(u1) <= 19.0 and abs(n1) <= 7.5:
                    passed = True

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

    def enter_game_play_page(self):
        if self._is_transitioning:
            return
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

    # ------------------------------------------------------------------
    # 롤(LoL) 스타일 우하단 미니맵 렌더러 (탑뷰 <-> 실제 CAM1)
    # ------------------------------------------------------------------
    def _update_play_minimap_ui(self, bgr1, M_bgr1):
        if not hasattr(self, "lbl_minimap") or not self.minimap_frame.isVisible():
            return

        sz = getattr(self, "MINIMAP_SIZE_PX", 210)
        pad = 14
        inner = sz - 2 * pad
        bx, by = getattr(self, "_cur_display_ball_xy", self.locked_ball_xy_mm)

        def mm_to_px(x_mm: float, y_mm: float):
            u = int(round(pad + ((x_mm + self.size_mm / 2.0) / self.size_mm) * inner))
            v = int(round(pad + ((self.size_mm / 2.0 - y_mm) / self.size_mm) * inner))
            return int(np.clip(u, 2, sz - 3)), int(np.clip(v, 2, sz - 3))

        mode = getattr(self, "minimap_mode", "topview")

        if mode in ("cam1", "cam2"):
            if mode == "cam2":
                _, _, _, bgr2_live, real2_live, _ = self.get_logical_cam_streams()
                pts2_cur = getattr(self, "pts2", [])
                M_show = (
                    cv2.getPerspectiveTransform(
                        np.array(pts2_cur, dtype=np.float32),
                        np.float32([[0, 0], [sz, 0], [sz, sz], [0, sz]]),
                    )
                    if (real2_live and bgr2_live is not None and len(pts2_cur) == 4)
                    else None
                )
                bgr_show = bgr2_live if real2_live else None
                tag_txt = "CAM2(메인)"
                tag_col = "#FDE047"
            else:
                M_show = M_bgr1
                bgr_show = bgr1
                tag_txt = "실제 CAM1"
                tag_col = "#86EFAC"

            if M_show is not None and bgr_show is not None:
                canvas = cv2.warpPerspective(bgr_show, M_show, (sz, sz), flags=cv2.INTER_LINEAR)
            elif bgr_show is not None:
                h, w = bgr_show.shape[:2]
                side = min(h, w)
                y0, x0 = (h - side) // 2, (w - side) // 2
                canvas = cv2.resize(bgr_show[y0 : y0 + side, x0 : x0 + side], (sz, sz), interpolation=cv2.INTER_LINEAR)
            else:
                canvas = np.full((sz, sz, 3), (20, 28, 38), dtype=np.uint8)

            if M_show is not None:
                cu = int(round(((bx + self.size_mm / 2.0) / self.size_mm) * sz))
                cv_y = int(round(((self.size_mm / 2.0 - by) / self.size_mm) * sz))
                cv2.circle(canvas, (int(np.clip(cu, 4, sz - 5)), int(np.clip(cv_y, 4, sz - 5))), 7, (0, 255, 110), 2)
                if self.turn_phase == "HAZARD_HOLD" and getattr(self, "_active_hazard_info", None):
                    rx_m, ry_m = self._active_hazard_info["drop_xy"]
                    du = int(np.clip(round(((rx_m + self.size_mm / 2.0) / self.size_mm) * sz), 5, sz - 6))
                    dv = int(np.clip(round(((self.size_mm / 2.0 - ry_m) / self.size_mm) * sz), 5, sz - 6))
                    cv2.arrowedLine(
                        canvas,
                        (int(np.clip(cu, 4, sz - 5)), int(np.clip(cv_y, 4, sz - 5))),
                        (du, dv),
                        (238, 211, 34),
                        2,
                        cv2.LINE_AA,
                        tipLength=0.25,
                    )
                    cv2.circle(canvas, (du, dv), 7, (238, 211, 34), 2)

            overlay = canvas.copy()
            cv2.rectangle(overlay, (0, 0), (88, 24), (10, 16, 28), -1)
            cv2.addWeighted(overlay, 0.68, canvas, 0.32, 0, canvas)
            pix = self._to_qpixmap_with_hud(canvas, [(7, 16, tag_txt, tag_col, 8, True)])
            self.lbl_minimap.setPixmap(pix)
            return

        # ---- 그래픽 전술 탑뷰(Top-View) 모드 ----
        canvas = np.full((sz, sz, 3), (24, 48, 32), dtype=np.uint8)
        # 경기장 내부 잔디 구역
        cv2.rectangle(canvas, (pad, pad), (sz - pad, sz - pad), (38, 86, 46), -1)

        # 은은한 전술 격자선 (4x4 분할)
        for k in range(1, 4):
            g_pos = pad + int(round(inner * (k / 4.0)))
            cv2.line(canvas, (g_pos, pad), (g_pos, sz - pad), (48, 102, 56), 1)
            cv2.line(canvas, (pad, g_pos), (sz - pad, g_pos), (48, 102, 56), 1)

        # 경기장 외곽 민트-청록 테두리(오로라 경계 대응)
        cv2.rectangle(canvas, (pad, pad), (sz - pad, sz - pad), (195, 225, 90), 1)

        # 이번 샷 이동 궤적 점선/실선
        traj = getattr(self, "_traj_points_mm", [])
        if len(traj) >= 2:
            t_pts = np.array([mm_to_px(tx, ty) for (tx, ty) in traj], dtype=np.int32)
            cv2.polylines(canvas, [t_pts], False, (180, 235, 255), 1, cv2.LINE_AA)

        # 조준 중(AIMING)일 때 타격 방향 화살표 및 시야 부채꼴 표시
        b_px, b_py = mm_to_px(bx, by)
        if self.turn_phase == "AIMING":
            aim_rad = np.deg2rad(self.aim_yaw_deg)
            ax_mm = bx + 95.0 * float(np.cos(aim_rad))
            ay_mm = by + 95.0 * float(np.sin(aim_rad))
            a_px, a_py = mm_to_px(ax_mm, ay_mm)
            cv2.arrowedLine(canvas, (b_px, b_py), (a_px, a_py), (90, 235, 255), 2, cv2.LINE_AA, tipLength=0.22)

        # 게이트 1·2·3 표시 (실제 각도 반영 + 현재 목표 게이트 점멸 원)
        gate_cols = {1: (75, 75, 255), 2: (30, 155, 255), 3: (255, 145, 55)}
        active_stage = self._active_target_stage()
        pulse_r = int(11 + 2.5 * np.sin(getattr(self, "_swing_phase", 0.0) * 3.2))
        for gid in (1, 2, 3):
            if gid not in self.locked_gates_pose_mm:
                continue
            gx, gy, gyaw = self.locked_gates_pose_mm[gid]
            gu, gv = mm_to_px(gx, gy)
            if active_stage == gid:
                cv2.circle(canvas, (gu, gv), pulse_r, (0, 240, 255), 1, cv2.LINE_AA)

            rad = np.deg2rad(gyaw)
            half_len = 8.5
            dx = int(round(half_len * np.cos(rad)))
            dy = int(round(-half_len * np.sin(rad)))
            col = gate_cols[gid]
            cv2.line(canvas, (gu - dx, gv - dy), (gu + dx, gv + dy), (15, 20, 28), 5, cv2.LINE_AA)
            cv2.line(canvas, (gu - dx, gv - dy), (gu + dx, gv + dy), col, 3, cv2.LINE_AA)
            cv2.putText(canvas, str(gid), (gu + 5, gv - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (245, 250, 255), 1, cv2.LINE_AA)

        # 중앙 골스틱 표시
        px_mm, py_mm = self.locked_pole_xy_mm
        pu, pv_y = mm_to_px(px_mm, py_mm)
        if active_stage == 4:
            cv2.circle(canvas, (pu, pv_y), pulse_r, (0, 240, 255), 1, cv2.LINE_AA)
        cv2.circle(canvas, (pu, pv_y), 5, (15, 20, 28), -1, cv2.LINE_AA)
        cv2.circle(canvas, (pu, pv_y), 3, (0, 225, 255), -1, cv2.LINE_AA)

        # 현재 공 아이콘 (선명한 흰색 원 + 빨간 포인트)
        cv2.circle(canvas, (b_px, b_py), 6, (15, 23, 42), -1, cv2.LINE_AA)
        cv2.circle(canvas, (b_px, b_py), 4, (252, 252, 255), -1, cv2.LINE_AA)
        cv2.circle(canvas, (b_px, b_py), 1, (60, 60, 235), -1, cv2.LINE_AA)

        # 로봇 접근 불가 구역 대기 중(HAZARD_HOLD)일 때 추천 이동 위치(DROP!) 표시
        if self.turn_phase == "HAZARD_HOLD" and getattr(self, "_active_hazard_info", None):
            rx_m, ry_m = self._active_hazard_info["drop_xy"]
            d_px, d_py = mm_to_px(rx_m, ry_m)
            cv2.arrowedLine(canvas, (b_px, b_py), (d_px, d_py), (238, 211, 34), 2, cv2.LINE_AA, tipLength=0.24)
            cv2.circle(canvas, (d_px, d_py), pulse_r, (238, 211, 34), 2, cv2.LINE_AA)
            cv2.putText(canvas, "DROP", (max(4, d_px - 14), max(14, d_py - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (255, 245, 160), 1, cv2.LINE_AA)

        # 좌상단 모드 라벨
        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, 0), (68, 22), (10, 16, 28), -1)
        cv2.addWeighted(overlay, 0.62, canvas, 0.38, 0, canvas)
        pix = self._to_qpixmap_with_hud(canvas, [(7, 15, "맵 탑뷰", "#FDE047", 8, True)])
        self.lbl_minimap.setPixmap(pix)

    def _render_single_cam_tile(
        self,
        bgr,
        out_w: int,
        out_h: int,
        corners: list,
        M_mat,
        ball_px,
        is_play: bool,
        draw_gates: bool,
        g_boxes_map: dict,
        pole_px,
        fb_warp_pts: list = None,
        target_guide_mm=None,
        corner_col=(0, 0, 255),
        poly_col=(0, 255, 0),
        highlight_border_col=None,
    ):
        if bgr is None:
            tile = np.full((out_h, out_w, 3), (28, 32, 42), dtype=np.uint8)
            cv2.putText(tile, "NO SIGNAL (CAM2)", (max(10, out_w // 2 - 85), out_h // 2 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (100, 120, 255), 2)
            cv2.putText(tile, "Click to Rescan USB", (max(10, out_w // 2 - 85), out_h // 2 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (180, 195, 215), 1)
            return tile

        tile = cv2.resize(bgr, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
        sx, sy = out_w / float(max(bgr.shape[1], 1)), out_h / float(max(bgr.shape[0], 1))

        for i, pt in enumerate(corners):
            px, py = int(round(pt[0] * sx)), int(round(pt[1] * sy))
            cv2.circle(tile, (px, py), 6, (255, 255, 255), -1)
            cv2.circle(tile, (px, py), 5, corner_col, -1)
            cv2.putText(tile, str(i + 1), (px + 8, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 0, 0), 3)
            cv2.putText(tile, str(i + 1), (px + 8, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 255, 255), 2)

        if len(corners) == 4 and M_mat is not None:
            s_pts = np.array([[int(round(p[0] * sx)), int(round(p[1] * sy))] for p in corners], dtype=np.int32)
            cv2.polylines(tile, [s_pts], True, poly_col, 2)
            M_inv = np.linalg.inv(M_mat)

            if target_guide_mm is not None:
                tx_mm, ty_mm = target_guide_mm
                tw_x = ((tx_mm + self.size_mm / 2.0) / self.size_mm) * self.warp_size
                tw_y = ((self.size_mm / 2.0 - ty_mm) / self.size_mm) * self.warp_size
                orig_t = cv2.perspectiveTransform(np.array([[[tw_x, tw_y]]], dtype=np.float32), M_inv)[0][0]
                gx_p, gy_p = int(round(orig_t[0] * sx)), int(round(orig_t[1] * sy))
                pulse_r = int(22 + 5 * np.sin(getattr(self, "_swing_phase", 0.0) * 3.0))
                cv2.circle(tile, (gx_p, gy_p), pulse_r, (0, 230, 255), 2)
                cv2.circle(tile, (gx_p, gy_p), 6, (0, 230, 255), -1)
                cv2.putText(tile, "HERE!", (gx_p - 22, max(18, gy_p - pulse_r - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 3)
                cv2.putText(tile, "HERE!", (gx_p - 22, max(18, gy_p - pulse_r - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 240, 255), 2)

            if fb_warp_pts:
                for idx_f, (u2, v2) in enumerate(fb_warp_pts):
                    orig_f = cv2.perspectiveTransform(np.array([[[u2, v2]]], dtype=np.float32), M_inv)[0][0]
                    fx, fy = int(round(orig_f[0] * sx)), int(round(orig_f[1] * sy))
                    cv2.drawMarker(tile, (fx, fy), (255, 220, 0), cv2.MARKER_CROSS, 11, 2)
                    cv2.putText(tile, f"✓{idx_f+1}", (fx + 5, fy - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 240, 120), 1)

            if draw_gates:
                gate_bgr_map = {1: (60, 60, 255), 2: (0, 145, 255), 3: (255, 120, 40)}
                for gid, box_pts in g_boxes_map.items():
                    is_cur_target = is_play and (self.next_target_stage == gid)
                    b_col = (0, 255, 255) if is_cur_target else gate_bgr_map.get(gid, (80, 255, 80))
                    orig_box = cv2.perspectiveTransform(box_pts.reshape(-1, 1, 2).astype(np.float32), M_inv).reshape(-1, 2)
                    orig_box_s = np.column_stack([orig_box[:, 0] * sx, orig_box[:, 1] * sy]).astype(np.int32)
                    cv2.polylines(tile, [orig_box_s], True, b_col, 2)
                    gx_i, gy_i = int(orig_box_s[:, 0].mean()), int(orig_box_s[:, 1].min()) - 4
                    cv2.putText(tile, f"G{gid}", (gx_i - 10, max(14, gy_i)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 3)
                    cv2.putText(tile, f"G{gid}", (gx_i - 10, max(14, gy_i)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, b_col, 2)

                draw_pole_px = pole_px if pole_px is not None else (self.warp_size / 2.0, self.warp_size / 2.0)
                orig_pole = cv2.perspectiveTransform(
                    np.array([[[draw_pole_px[0], draw_pole_px[1]]]], dtype=np.float32), M_inv
                )[0][0]
                p_ix, p_iy = int(round(orig_pole[0] * sx)), int(round(orig_pole[1] * sy))
                cv2.circle(tile, (p_ix, p_iy), 7, (0, 215, 255), 2)
                cv2.putText(tile, "goalstick", (p_ix + 8, p_iy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (0, 0, 0), 3)
                cv2.putText(tile, "goalstick", (p_ix + 8, p_iy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (0, 230, 255), 1)

            if ball_px is not None:
                orig_pt = cv2.perspectiveTransform(np.array([[[ball_px[0], ball_px[1]]]], dtype=np.float32), M_inv)[0][0]
                b_ix, b_iy = int(round(orig_pt[0] * sx)), int(round(orig_pt[1] * sy))
                cv2.circle(tile, (b_ix, b_iy), 10, (0, 255, 80), 2)
                cv2.putText(tile, "ball", (b_ix + 10, b_iy - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 3)
                cv2.putText(tile, "ball", (b_ix + 10, b_iy - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 80), 2)

        if highlight_border_col is not None:
            cv2.rectangle(tile, (1, 1), (out_w - 2, out_h - 2), highlight_border_col, 2)

        return tile

    @staticmethod
    def _to_qpixmap_with_hud(vis_bgr, hud_items: list) -> QPixmap:
        rgb = cv2.cvtColor(vis_bgr, cv2.COLOR_BGR2RGB)
        h, w = vis_bgr.shape[:2]
        qimg = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888)
        pix = QPixmap.fromImage(qimg)
        if hud_items:
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.TextAntialiasing, True)
            for x, y, text, hex_col, pt_size, bold in hud_items:
                font = QFont("Sans Serif", pt_size)
                font.setBold(bold)
                painter.setFont(font)
                painter.setPen(QColor(hex_col))
                painter.drawText(x, y, text)
            painter.end()
        return pix

    def _on_timer(self):
        if self._is_closing or self._is_transitioning:
            return
        dt = 0.04
        self.cam.poll_ros()
        current_widget = self.stack.currentWidget()
        if current_widget not in (self.setup_page, self.play_page):
            return

        bgr1, real1, tag1, bgr2, real2, tag2 = self.get_logical_cam_streams()
        depth = self.cam.latest_depth if self.cam.latest_depth is not None else self._dummy_depth
        dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])

        M_bgr1 = (
            cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
            if len(self.pts) == 4
            else None
        )
        M_bgr2 = (
            cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)
            if (real2 and bgr2 is not None and len(self.pts2) == 4)
            else None
        )

        b1_px, b2_px, pole_px = None, None, None
        g_boxes_map = {}
        self._swing_phase += 0.045

        # ==================================================================
        # [A] 사용자 중심 위저드 설정 페이지 (Setup Wizard)
        # ==================================================================
        if current_widget is self.setup_page:
            wiz_step = getattr(self, "setup_wizard_step", "cam1_corners")

            d_src = self._get_effective_depth_corners(bgr1.shape, depth.shape)
            if d_src is not None:
                valid_d = (depth > 200.0) & (depth < 1500.0)
                med_d = float(np.median(depth[valid_d])) if np.any(valid_d) else 700.0
                clean_d = np.where(valid_d, depth, med_d).astype(np.float32)
                M_d = cv2.getPerspectiveTransform(d_src, dst_warp)
                self.latest_warped_depth = cv2.warpPerspective(
                    clean_d, M_d, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                )

            c1_found, c1_xy = False, self.ball_xy_mm
            prev_gate_keys = set(self.gates_pose_mm.keys())
            if M_bgr1 is not None:
                self.latest_warped_bgr = cv2.warpPerspective(
                    bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                )
                track_g = not self.gates_locked
                c1_xy, c1_found, b1_px, g_pose_map, _, g_boxes_map, pole_px = self._detect_scene(
                    self.latest_warped_bgr, track_gates=track_g
                )
                self.ball_xy_mm, self.ball_found = c1_xy, c1_found
                if c1_found:
                    self.ever_ball_found = True
                    self.last_valid_ball_xy_mm = (float(c1_xy[0]), float(c1_xy[1]))
                if track_g:
                    self.gates_pose_mm = g_pose_map
                    if wiz_step == "gates" and set(g_pose_map.keys()) != prev_gate_keys:
                        self._render_setup_preview()

            c2_found, c2_xy = False, self.ball2_xy_mm
            if M_bgr2 is not None:
                self.latest_warped_bgr2 = cv2.warpPerspective(
                    bgr2, M_bgr2, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                )
                c2_xy, c2_found, b2_px = self._detect_ball_on_cam2(self.latest_warped_bgr2)
                self.ball2_xy_mm, self.ball2_found = c2_xy, c2_found
            else:
                self.ball2_found = False
                self._latest_b2_warp_px = None

            self._fuse_dual_cameras(c1_found, c1_xy, c2_found, c2_xy, check_jump=False)

            if hasattr(self, "sync_wizard_live_state"):
                self.sync_wizard_live_state()

            if self.setup_viewer_wrap.isVisible() and not self.setup_view_locked:
                yaw_off = self._iso_swing_amp_deg * float(np.sin(self._swing_phase))
                self._set_tilted_top_camera(self.setup_plotter, yaw_offset_deg=yaw_off)
                self.setup_plotter.render()

            out_w = max(320, self.lbl_setup_cam.width())
            out_h = max(240, self.lbl_setup_cam.height())
            fb_pts_u2v2 = [(p["u2"], p["v2"]) for p in getattr(self, "cam2_fb_pairs", [])]
            hud = []

            if wiz_step in ("depth_corners", "terrain_verify"):
                d_cmap = self._depth_to_colormap_bgr(depth)
                vis = cv2.resize(d_cmap, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
                sx, sy = out_w / float(max(depth.shape[1], 1)), out_h / float(max(depth.shape[0], 1))
                for i, pt in enumerate(self.depth_pts):
                    px, py = int(round(pt[0] * sx)), int(round(pt[1] * sy))
                    cv2.circle(vis, (px, py), 6, (255, 255, 255), -1)
                    cv2.circle(vis, (px, py), 4, (0, 80, 255), -1)
                    cv2.putText(vis, f"{i+1}", (px + 8, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 3)
                    cv2.putText(vis, f"{i+1}", (px + 8, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
                if len(self.depth_pts) == 4:
                    s_pts = np.array([[int(round(p[0] * sx)), int(round(p[1] * sy))] for p in self.depth_pts], dtype=np.int32)
                    cv2.polylines(vis, [s_pts], True, (0, 255, 120), 2)
                cv2.rectangle(vis, (0, 0), (out_w, 34), (15, 23, 42), -1)
                hud = [(12, 23, "📡 지형 스캔 뷰어 — 왼쪽 상단부터 시계방향으로 4점을 클릭하세요", "#7DD3FC", 10, True)]

            elif wiz_step == "cam2_corners":
                vis = self._render_single_cam_tile(
                    bgr2 if real2 else None, out_w, out_h, self.pts2, M_bgr2, b2_px,
                    False, False, {}, None, fb_warp_pts=fb_pts_u2v2,
                    corner_col=(255, 160, 0), poly_col=(255, 210, 0)
                )
                cv2.rectangle(vis, (0, 0), (out_w, 34), (15, 23, 42), -1)
                hud = [(12, 23, f"🎥 보조 카메라 끝점 맞추기 ({len(self.pts2)}/4점)", "#FDE047", 10, True)]

            elif wiz_step == "ball_5pts":
                guide_mm = None
                b_idx = getattr(self, "ball_calib_idx", 0)
                targets = getattr(self, "BALL_5PT_TARGETS", [])
                if b_idx < len(targets):
                    guide_mm = targets[b_idx][1]

                if real2 and len(self.pts2) == 4:
                    vis = np.full((out_h, out_w, 3), (15, 23, 42), dtype=np.uint8)
                    half_w = out_w // 2
                    tile_h = max(180, out_h - 44)
                    t1 = self._render_single_cam_tile(
                        bgr1, half_w - 4, tile_h, self.pts, M_bgr1, b1_px,
                        False, True, g_boxes_map, pole_px, target_guide_mm=guide_mm,
                        corner_col=(0, 0, 255), poly_col=(0, 255, 0),
                        highlight_border_col=(0, 230, 110) if self.ball_found else (70, 85, 110)
                    )
                    t2 = self._render_single_cam_tile(
                        bgr2, half_w - 4, tile_h, self.pts2, M_bgr2, b2_px,
                        False, False, {}, None, fb_warp_pts=fb_pts_u2v2,
                        corner_col=(255, 160, 0), poly_col=(255, 210, 0),
                        highlight_border_col=(0, 220, 255) if self.ball2_found else (70, 85, 110)
                    )
                    vis[38 : 38 + tile_h, 2 : 2 + (half_w - 4)] = t1
                    vis[38 : 38 + tile_h, half_w + 2 : half_w + 2 + (half_w - 4)] = t2
                    c1_ok = "🟢 확인됨" if self.ball_found else "⚪ 찾는 중..."
                    c2_ok = "🟢 확인됨" if self.ball2_found else "⚪ 찾는 중..."
                    hud = [
                        (12, 25, f"🎯 상단 카메라 (HERE! 원 안에 공을 놓아보세요): {c1_ok}", "#86EFAC", 10, True),
                        (half_w + 12, 25, f"🎥 보조 카메라 동시 확인: {c2_ok} ({len(fb_pts_u2v2)}/5)", "#FDE047", 10, True),
                    ]
                else:
                    vis = self._render_single_cam_tile(
                        bgr1, out_w, out_h, self.pts, M_bgr1, b1_px,
                        False, True, g_boxes_map, pole_px, target_guide_mm=guide_mm
                    )
                    cv2.rectangle(vis, (0, 0), (out_w, 34), (15, 23, 42), -1)
                    hud = [(12, 23, f"🎯 노란색 HERE! 원 근처에 흰색 공을 놓아주세요 ({min(b_idx+1, 5)}/5)", "#86EFAC", 10, True)]

            else:
                draw_g = (wiz_step == "gates")
                vis = self._render_single_cam_tile(
                    bgr1, out_w, out_h, self.pts, M_bgr1, b1_px if draw_g else None,
                    False, draw_g, g_boxes_map, pole_px,
                    corner_col=(0, 0, 255), poly_col=(0, 255, 0)
                )
                cv2.rectangle(vis, (0, 0), (out_w, 34), (15, 23, 42), -1)
                if wiz_step == "cam1_corners":
                    hdr_t = f"🎥 경기장 경계 찍기 — 왼쪽 상단 모서리부터 시계방향으로 4점을 클릭하세요 ({len(self.pts)}/4)"
                else:
                    hdr_t = f"⛳ 게이트 인식 — 빨강(1) · 주황(2) · 파랑(3) 게이트 확인: {len(self.gates_pose_mm)}/3개"
                hud = [(12, 23, hdr_t, "#86EFAC", 10, True)]

            pix = self._to_qpixmap_with_hud(vis, hud)
            self.lbl_setup_cam.setPixmap(pix)
            if not self._setup_flip_timer.isActive():
                self._position_setup_character()
            return

        # ==================================================================
        # [B] 게임 플레이 페이지 (풀스크린 클린 3D 뷰어 + 우하단 롤 미니맵)
        # ==================================================================
        if current_widget is self.play_page and self._play_scene_built:
            tracking_open = self.turn_phase in ("SWINGING", "POST_SWING_WAIT", "WAIT_SETTLE", "HAZARD_HOLD")
            c1_found, c1_xy = False, self.locked_ball_xy_mm
            c2_found, c2_xy = False, self.locked_ball_xy_mm

            if tracking_open:
                if M_bgr1 is not None:
                    self.latest_warped_bgr = cv2.warpPerspective(
                        bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                    )
                    c1_xy, c1_found, _, _, _, _, _ = self._detect_scene(self.latest_warped_bgr, track_gates=False)
                if M_bgr2 is not None:
                    self.latest_warped_bgr2 = cv2.warpPerspective(
                        bgr2, M_bgr2, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                    )
                    c2_xy, c2_found, _ = self._detect_ball_on_cam2(self.latest_warped_bgr2)

                self.ball_found, self.ball_xy_mm = c1_found, c1_xy
                self.ball2_found, self.ball2_xy_mm = c2_found, c2_xy

                use_jump_gate = (
                    self.turn_phase != "HAZARD_HOLD"
                    and not (
                        self.turn_phase == "WAIT_SETTLE"
                        and self.phase_timer_s >= getattr(cfg, "MANUAL_MOVE_WAIT_SEC", 5.0)
                    )
                )
                fused_ok, fused_xy, _ = self._fuse_dual_cameras(
                    c1_found, c1_xy, c2_found, c2_xy, check_jump=use_jump_gate
                )
                if self.turn_phase != "HAZARD_HOLD":
                    self._step_live_trajectory(fused_ok, fused_xy)
                if fused_ok:
                    self._update_ball_pos_hud(fused_xy)
            else:
                fused_ok, fused_xy = False, self.locked_ball_xy_mm

            if hasattr(self, "_scenery") and self._scenery is not None:
                self._scenery.step(dt=dt)

            if self.turn_phase == "HAZARD_HOLD":
                if fused_ok:
                    self._set_ball_actor_pose(fused_xy[0], fused_xy[1], roll_deg=self.ball_spin_deg)
                    is_safe_now, _ = self._is_point_safe_for_robot(fused_xy[0], fused_xy[1])
                    if is_safe_now:
                        cand_xy = getattr(self, "_hazard_cand_xy", fused_xy)
                        jitter = float(np.hypot(fused_xy[0] - cand_xy[0], fused_xy[1] - cand_xy[1]))
                        if jitter <= getattr(cfg, "SETTLE_JITTER_MAX_MM", 5.0) * 1.5:
                            self._hazard_safe_streak = getattr(self, "_hazard_safe_streak", 0) + 1
                            self._hazard_cand_xy = (
                                0.70 * cand_xy[0] + 0.30 * fused_xy[0],
                                0.70 * cand_xy[1] + 0.30 * fused_xy[1],
                            )
                        else:
                            self._hazard_cand_xy = fused_xy
                            self._hazard_safe_streak = 1

                        if self._hazard_safe_streak >= 8:
                            self.locked_ball_xy_mm = (
                                float(self._hazard_cand_xy[0]),
                                float(self._hazard_cand_xy[1]),
                            )
                            self.ball_xy_mm = self.locked_ball_xy_mm
                            self.ball_found = True
                            self.ever_ball_found = True
                            self.last_valid_ball_xy_mm = self.locked_ball_xy_mm
                            self._cur_display_ball_xy = self.locked_ball_xy_mm
                            self._set_ball_actor_pose(
                                self.locked_ball_xy_mm[0], self.locked_ball_xy_mm[1], roll_deg=self.ball_spin_deg
                            )
                            self._update_ball_pos_hud(self.locked_ball_xy_mm)
                            self._enter_phase_robot_approach()
                    else:
                        self._hazard_safe_streak = 0
                        self._hazard_cand_xy = fused_xy
                self.play_plotter.render()

            elif self.turn_phase == "WAIT_SETTLE":
                self.phase_timer_s += dt
                wait_limit = getattr(cfg, "MANUAL_MOVE_WAIT_SEC", 5.0)
                remain_s = max(0.0, wait_limit - self.phase_timer_s)
                ev_note = getattr(self, "_traj_event_log", "")

                if remain_s > 0.0:
                    self.lbl_loading_title.setText(f"⛳ 샷 진행 중... ({remain_s:.1f}초)")
                    self.lbl_loading_desc.setText(ev_note)
                    self.lbl_loading_desc.setVisible(bool(ev_note))
                    if fused_ok:
                        self._settle_Candidate_xy = fused_xy
                else:
                    self.lbl_loading_title.setText("⛳ 공 정지 위치 확인 중...")
                    if fused_ok:
                        dist_from_old = float(
                            np.hypot(fused_xy[0] - self.locked_ball_xy_mm[0], fused_xy[1] - self.locked_ball_xy_mm[1])
                        )
                        if dist_from_old >= cfg.SETTLE_MOVE_MIN_MM or len(self._traj_points_mm) >= 3:
                            self._settle_moved_away = True

                        if self._settle_moved_away:
                            step_jitter = float(
                                np.hypot(fused_xy[0] - self._settle_Candidate_xy[0], fused_xy[1] - self._settle_Candidate_xy[1])
                            )
                            if step_jitter <= cfg.SETTLE_JITTER_MAX_MM:
                                self._settle_still_count += 1
                                self._settle_Candidate_xy = (
                                    0.70 * self._settle_Candidate_xy[0] + 0.30 * fused_xy[0],
                                    0.70 * self._settle_Candidate_xy[1] + 0.30 * fused_xy[1],
                                )
                            else:
                                self._settle_Candidate_xy = fused_xy
                                self._settle_still_count = 1

                            if self._settle_still_count >= self.settle_required_frames:
                                self._enter_phase_ball_rolling(self._settle_Candidate_xy, is_sim_shot=False)
                        else:
                            self.lbl_loading_desc.setText("공이 이동하면 자동으로 이어집니다")
                            self.lbl_loading_desc.show()
                    else:
                        self.lbl_loading_desc.setText("공 위치를 찾고 있습니다...")
                        self.lbl_loading_desc.show()

                self.play_plotter.render()

            elif self.turn_phase == "ROBOT_APPROACH":
                self.phase_timer_s += dt
                self.play_plotter.render()
                approach_done = (
                    self._should_finish_robot_approach()
                    if hasattr(self, "_should_finish_robot_approach")
                    else (self.phase_timer_s >= self.robot_approach_duration_s)
                )
                if approach_done:
                    self._enter_phase_aiming()

            elif self.turn_phase == "AIMING":
                changed = False
                is_human = getattr(self, "current_turn_type", "HUMAN") == "HUMAN"
                if is_human and "aim_l" in self._held_actions:
                    delta = cfg.AIM_TURN_SPEED_DEG * dt
                    self.aim_yaw_deg = (self.aim_yaw_deg + delta) % 360.0
                    if hasattr(self, "_on_keyboard_aim_changed"):
                        self._on_keyboard_aim_changed(delta)
                    changed = True
                if is_human and "aim_r" in self._held_actions:
                    delta = -cfg.AIM_TURN_SPEED_DEG * dt
                    self.aim_yaw_deg = (self.aim_yaw_deg + delta) % 360.0
                    if hasattr(self, "_on_keyboard_aim_changed"):
                        self._on_keyboard_aim_changed(delta)
                    changed = True
                if "cam_l" in self._held_actions:
                    self.cam_orbit_offset_deg = float(
                        np.clip(self.cam_orbit_offset_deg + cfg.CAM_ORBIT_SPEED_DEG * dt, -165.0, 165.0)
                    )
                    changed = True
                if "cam_r" in self._held_actions:
                    self.cam_orbit_offset_deg = float(
                        np.clip(self.cam_orbit_offset_deg - cfg.CAM_ORBIT_SPEED_DEG * dt, -165.0, 165.0)
                    )
                    changed = True
                if "zoom_in" in self._held_actions:
                    self.cam_zoom_scale = float(
                        np.clip(self.cam_zoom_scale * (1.0 - cfg.CAM_ZOOM_SPEED * dt), cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX)
                    )
                    changed = True
                if "zoom_out" in self._held_actions:
                    self.cam_zoom_scale = float(
                        np.clip(self.cam_zoom_scale * (1.0 + cfg.CAM_ZOOM_SPEED * dt), cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX)
                    )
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
                ease_prev = 1.0 - (1.0 - prev_u) ** cfg.ROLL_EASE_POWER
                ease_curr = 1.0 - (1.0 - self.roll_progress) ** cfg.ROLL_EASE_POWER

                px0, py0, _ = self._sample_roll_path(ease_prev)
                cur_x, cur_y, move_yaw = self._sample_roll_path(ease_curr)

                seg_d = float(np.hypot(cur_x - px0, cur_y - py0))
                self.ball_spin_deg = (self.ball_spin_deg + np.rad2deg(seg_d / self.ball_radius)) % 360.0
                self._set_ball_actor_pose(cur_x, cur_y, roll_deg=self.ball_spin_deg, move_yaw_deg=move_yaw)
                self._update_ball_pos_hud((cur_x, cur_y))

                if getattr(self, "_is_sim_rolling", False):
                    self._check_gateball_segment((px0, py0), (cur_x, cur_y), render_ring=False)

                self._apply_ball_rolling_camera(cur_x, cur_y)
                self.play_plotter.render()

                if self.roll_progress >= 1.0:
                    self.locked_ball_xy_mm = self.roll_end_xy_mm
                    self._set_ball_actor_pose(
                        self.locked_ball_xy_mm[0], self.locked_ball_xy_mm[1], roll_deg=self.ball_spin_deg
                    )
                    self._update_ball_pos_hud(self.locked_ball_xy_mm)
                    mode = getattr(self, "game_mode", "PRACTICE")
                    cleared = (
                        (mode == "AI_SOLO" and self.ai_target_stage > 4)
                        or (mode == "PRACTICE" and self.next_target_stage > 4)
                        or (mode == "AI_VS_HUMAN" and (self.next_target_stage > 4 or self.ai_target_stage > 4))
                    )
                    if cleared:
                        self.turn_phase = "GAME_CLEAR"
                        self._set_play_ctrl_visible(False)
                        if mode == "AI_VS_HUMAN":
                            win_txt = (
                                f"🏆 경기 종료! 나 {self.score}점 vs AI {self.ai_score}점"
                            )
                        elif mode == "AI_SOLO":
                            win_txt = f"🏆 AI 단독 완주 성공! ({self.ai_score}점 · {self.ai_stroke_count}타)"
                        else:
                            win_txt = "🏆 축하합니다! 모든 게이트와 골스틱 완주 성공!"
                        self.lbl_top_banner.setText(win_txt)
                        self.lbl_top_banner.show()
                        if hasattr(self, "_reposition_play_hud"):
                            self._reposition_play_hud()
                        self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
                        self.play_plotter.render()
                        if hasattr(self, "_on_phase_changed"):
                            self._on_phase_changed("GAME_CLEAR")
                    elif mode == "AI_VS_HUMAN":
                        self.turn_number += 1
                        self.current_turn_type = "AI_BOT" if self.current_turn_type == "HUMAN" else "HUMAN"
                        self._update_rule_board_ui()
                        self._update_target_highlight_ring(render_now=False)
                        self._enter_phase_robot_approach()
                    elif mode == "AI_SOLO":
                        self.turn_number += 1
                        self.current_turn_type = "AI_BOT"
                        self._update_rule_board_ui()
                        self._update_target_highlight_ring(render_now=False)
                        self._enter_phase_aiming()
                    elif hasattr(self, "_on_phase_changed"):
                        self._enter_phase_robot_approach()
                    else:
                        self._enter_phase_aiming()

            elif self.turn_phase == "GAME_CLEAR":
                self.play_plotter.render()

            # 매 프레임 우측 하단 롤 스타일 미니맵(탑뷰 <-> 실제 CAM1) 갱신
            M_mini = (
                cv2.getPerspectiveTransform(
                    np.array(self.pts, dtype=np.float32),
                    np.float32([[0, 0], [self.MINIMAP_SIZE_PX, 0], [self.MINIMAP_SIZE_PX, self.MINIMAP_SIZE_PX], [0, self.MINIMAP_SIZE_PX]]),
                )
                if len(self.pts) == 4
                else None
            )
            self._update_play_minimap_ui(bgr1, M_mini)