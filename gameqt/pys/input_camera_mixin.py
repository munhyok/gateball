#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""키보드(한/영 무관)·마우스 휠 입력 필터 및 3인칭 타격 시점/구름 중계 카메라 제어 모듈"""

import numpy as np
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt, QEvent
from PyQt5.QtWidgets import QApplication

import game_config as cfg

class InputCameraMixin:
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

        elif (
            self.stack.currentWidget() is getattr(self, "setup_page", None)
            and QApplication.activeModalWidget() is None
            and getattr(self, "setup_wizard_step", "") in ("cam1_corners", "depth_corners", "cam2_corners")
            and etype in (QEvent.ShortcutOverride, QEvent.KeyPress)
        ):
            if hasattr(self, "_handle_setup_corner_key") and self._handle_setup_corner_key(
                event, dry_check=(etype == QEvent.ShortcutOverride)
            ):
                event.accept()
                return True

        # 핵심 버그 수정: QApplication.activeModalWidget() 으로 호출해야 크래시가 나지 않음!
        elif self.stack.currentWidget() is getattr(self, "play_page", None) and QApplication.activeModalWidget() is None:
            # 마우스 휠로 타격 시점 언제든 확대/축소 가능!
            if etype == QEvent.Wheel and self.turn_phase in ("AIMING", "SWINGING", "POST_SWING_WAIT"):
                delta = event.angleDelta().y()
                if delta != 0:
                    factor = 0.88 if delta > 0 else 1.14
                    self.cam_zoom_scale = float(np.clip(self.cam_zoom_scale * factor, cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX))
                    self._apply_striking_perspective_camera()
                    self._update_phase_status_ui()
                    self.play_plotter.render()
                    event.accept()
                    return True

            # 한글 입력기(IBus/Fcitx) 조합 문자열에서도 ㅁ(A), ㅇ(D), ㄴ(S) 즉시 포착!
            elif etype == QEvent.InputMethod:
                s_all = (event.preeditString() + event.commitString()).lower()
                if self.turn_phase == "AIMING" and getattr(self, "current_turn_type", "HUMAN") == "HUMAN":
                    if "ㄴ" in s_all or "s" in s_all:
                        self._trigger_player_shot()
                        event.accept()
                        return True
                    if "ㅁ" in s_all or "a" in s_all:
                        self.aim_yaw_deg = (self.aim_yaw_deg + 4.5) % 360.0
                        if hasattr(self, "_on_keyboard_aim_changed"):
                            self._on_keyboard_aim_changed(4.5)
                        self._sync_address_rig_and_guide()
                        self._apply_striking_perspective_camera()
                        self._update_phase_status_ui()
                        self.play_plotter.render()
                        event.accept()
                        return True
                    if "ㅇ" in s_all or "d" in s_all:
                        self.aim_yaw_deg = (self.aim_yaw_deg - 4.5) % 360.0
                        if hasattr(self, "_on_keyboard_aim_changed"):
                            self._on_keyboard_aim_changed(-4.5)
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
                        if self.turn_phase == "AIMING" and getattr(self, "current_turn_type", "HUMAN") == "HUMAN":
                            self._trigger_player_shot()
                    elif act == "sim_shot" and etype == QEvent.KeyPress and not event.isAutoRepeat():
                        if self.turn_phase == "WAIT_SETTLE":
                            self._simulate_manual_ball_move()
                    event.accept()
                    return True

        return super().eventFilter(obj, event)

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
        bx, by = self._active_ball_xy() if hasattr(self, "_active_ball_xy") else self.locked_ball_xy_mm
        bz = self._surface_z_mm(bx, by) + self.ball_radius

        view_rad = np.deg2rad(self.aim_yaw_deg + self.cam_orbit_offset_deg)
        fx, fy = float(np.cos(view_rad)), float(np.sin(view_rad))
        rx, ry = fy, -fx  # 우측 단위벡터

        zs = float(self.cam_zoom_scale)
        cam_back = cfg.STRIKE_CAM_BACK_MM * zs
        cam_side = cfg.STRIKE_CAM_SIDE_MM * zs     # 살짝 왼쪽에서 잡아야 Papa64 전신과 공+말렛이 한 프레임에 시원하게 들어옴
        cam_z = bz + cfg.STRIKE_CAM_HEIGHT_MM * zs
        cx = bx - fx * cam_back + rx * cam_side
        cy = by - fy * cam_back + ry * cam_side

        look_ahead = cfg.STRIKE_LOOK_AHEAD_MM
        tx = bx + fx * look_ahead - rx * 3.0
        ty = by + fy * look_ahead - ry * 3.0
        tz = bz + 11.5

        self.play_plotter.camera_position = [
            (float(cx), float(cy), float(cam_z)),
            (float(tx), float(ty), float(tz)),
            (0.0, 0.0, 1.0),
        ]
        try:
            self.play_plotter.camera.view_angle = cfg.STRIKE_FOV_DEG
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
