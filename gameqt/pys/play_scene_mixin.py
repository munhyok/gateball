#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""풀스크린 3D 플레이 뷰어 + 오버레이 조작 패드 + 우하단 롤 스타일 미니맵 + 나이스샷 투명 컷인 모듈"""

import os
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame, QSizeGrip
)

from camera_dialogs import GameQtInteractor
from scenery_3d import SceneryController
from karina_rig import NiceShotCutInOverlay


class PlaySceneMixin:
    MINIMAP_SIZE_PX = 210  # 롤(LoL) 미니맵 감성의 정사각형 크기

    def _make_hold_btn(self, label: str, act_name: str) -> QPushButton:
        b = QPushButton(label)
        b.setFixedSize(96, 42)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.setStyleSheet(
            "QPushButton {"
            "  background-color: rgba(15, 23, 42, 195); color: #f8fafc;"
            "  font-size: 13px; font-weight: bold;"
            "  border: 1px solid rgba(148, 163, 184, 150); border-radius: 10px;"
            "}"
            "QPushButton:hover { background-color: rgba(30, 41, 59, 230); border-color: #7dd3fc; }"
            "QPushButton:pressed { background-color: #0284c7; color: #ffffff; border-color: #bae6fd; }"
        )
        b.pressed.connect(lambda a=act_name: self._held_actions.add(a))
        b.released.connect(lambda a=act_name: self._held_actions.discard(a))
        return b

    def toggle_minimap_mode(self):
        """미니맵 모드 스왑: 'topview' -> 'cam2'(보조/메인 공 추적) -> 'cam1'(상단) 순환"""
        cur = getattr(self, "minimap_mode", "topview")
        has_cam2 = len(getattr(self, "pts2", [])) == 4
        if cur == "topview":
            self.minimap_mode = "cam2" if has_cam2 else "cam1"
        elif cur == "cam2":
            self.minimap_mode = "cam1"
        else:
            self.minimap_mode = "topview"
        if hasattr(self, "btn_minimap_swap"):
            lbl_map = {"topview": "⇄ CAM2" if has_cam2 else "⇄ CAM1", "cam2": "⇄ CAM1", "cam1": "⇄ 탑뷰"}
            self.btn_minimap_swap.setText(lbl_map.get(self.minimap_mode, "⇄ 탑뷰"))
        if self.stack.currentWidget() is getattr(self, "play_page", None):
            self.play_page.setFocus()

    def _build_game_play_page(self) -> QWidget:
        self.minimap_mode = "topview"

        page = QWidget()
        page.setFocusPolicy(Qt.StrongFocus)
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 화면 전체를 채우는 3D 게이트볼 뷰어 ----
        self.play_viewer_wrap = QFrame(page)
        self.play_viewer_wrap.setStyleSheet("QFrame { background-color: #0f172a; border: none; }")
        self.play_viewer_wrap.installEventFilter(self)
        pv_layout = QVBoxLayout(self.play_viewer_wrap)
        pv_layout.setContentsMargins(0, 0, 0, 0)
        pv_layout.setSpacing(0)

        self.play_plotter = GameQtInteractor(self.play_viewer_wrap)
        self.play_plotter.set_background("#bae6fd", top="#0284c7")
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

        # ---- 1) 좌상단 초소형 공 위치 좌표 (ball_pos : (x, y)) ----
        self.lbl_play_coord = QLabel("ball_pos : (-120, -120)", self.play_viewer_wrap)
        self.lbl_play_coord.setFocusPolicy(Qt.NoFocus)
        self.lbl_play_coord.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_play_coord.setStyleSheet(
            "background-color: rgba(15, 23, 42, 135); color: rgba(241, 245, 249, 220);"
            "font-family: Monospace; font-size: 11px; font-weight: bold;"
            "padding: 3px 8px; border-radius: 5px;"
        )
        self.lbl_play_coord.adjustSize()

        # ---- 2) 우상단 미니 점수 배지 & 심플 메뉴 버튼 ----
        self.play_top_right_bar = QFrame(self.play_viewer_wrap)
        self.play_top_right_bar.setStyleSheet("QFrame { background: transparent; border: none; }")
        tr_layout = QHBoxLayout(self.play_top_right_bar)
        tr_layout.setContentsMargins(0, 0, 0, 0)
        tr_layout.setSpacing(6)

        self.lbl_score_title = QLabel("⛳ 0 / 5점 (0타) · 1게이트", self.play_top_right_bar)
        self.lbl_score_title.setStyleSheet(
            "background-color: rgba(15, 23, 42, 175); color: #fde047;"
            "font-size: 12px; font-weight: bold; padding: 5px 11px;"
            "border: 1px solid rgba(250, 204, 21, 110); border-radius: 8px;"
        )

        mini_btn_css = (
            "QPushButton {"
            "  background-color: rgba(15, 23, 42, 175); color: #e2e8f0;"
            "  font-size: 12px; font-weight: bold; padding: 5px 9px;"
            "  border: 1px solid rgba(148, 163, 184, 120); border-radius: 8px;"
            "}"
            "QPushButton:hover { background-color: rgba(51, 65, 85, 225); color: #ffffff; }"
        )

        btn_reset_round = QPushButton("↺ 다시", self.play_top_right_bar)
        btn_reset_round.setCursor(Qt.PointingHandCursor)
        btn_reset_round.setFocusPolicy(Qt.NoFocus)
        btn_reset_round.setStyleSheet(mini_btn_css)
        btn_reset_round.clicked.connect(self.reset_game_progress)

        btn_back_setup = QPushButton("← 준비화면", self.play_top_right_bar)
        btn_back_setup.setCursor(Qt.PointingHandCursor)
        btn_back_setup.setFocusPolicy(Qt.NoFocus)
        btn_back_setup.setStyleSheet(mini_btn_css)
        btn_back_setup.clicked.connect(self.enter_game_setup_page)

        btn_gear_play = QPushButton("⚙", self.play_top_right_bar)
        btn_gear_play.setCursor(Qt.PointingHandCursor)
        btn_gear_play.setFocusPolicy(Qt.NoFocus)
        btn_gear_play.setStyleSheet(mini_btn_css)
        btn_gear_play.clicked.connect(self.open_settings_dialog)

        self.btn_toggle_turn = QPushButton("⇄ 턴 전환", self.play_top_right_bar)
        self.btn_toggle_turn.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_turn.setFocusPolicy(Qt.NoFocus)
        self.btn_toggle_turn.setStyleSheet(mini_btn_css)
        self.btn_toggle_turn.clicked.connect(
            lambda: self.toggle_turn_owner() if hasattr(self, "toggle_turn_owner") else None
        )
        self.btn_toggle_turn.hide()

        btn_rescan_field = QPushButton("🔍 재탐색", self.play_top_right_bar)
        btn_rescan_field.setCursor(Qt.PointingHandCursor)
        btn_rescan_field.setFocusPolicy(Qt.NoFocus)
        btn_rescan_field.setToolTip("현재 카메라 화면에서 공·게이트·골스틱 최신 위치를 다시 찾습니다.")
        btn_rescan_field.setStyleSheet(mini_btn_css)
        btn_rescan_field.clicked.connect(
            lambda: self._on_manual_field_rescan_clicked()
            if hasattr(self, "_on_manual_field_rescan_clicked")
            else (
                self._rescan_field_from_cameras(scan_gates=True, render_scene=True)
                if hasattr(self, "_rescan_field_from_cameras")
                else None
            )
        )

        tr_layout.addWidget(self.lbl_score_title)
        tr_layout.addWidget(self.btn_toggle_turn)
        tr_layout.addWidget(btn_rescan_field)
        tr_layout.addWidget(btn_reset_round)
        tr_layout.addWidget(btn_back_setup)
        tr_layout.addWidget(btn_gear_play)
        self.play_top_right_bar.adjustSize()

        # ---- 3) 상단 중앙 이벤트 알림 배너 ----
        self.lbl_top_banner = QLabel("", self.play_viewer_wrap)
        self.lbl_top_banner.setAlignment(Qt.AlignCenter)
        self.lbl_top_banner.setWordWrap(True)
        self.lbl_top_banner.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_top_banner.setStyleSheet(
            "background-color: rgba(15, 23, 42, 205); color: #fef08a; font-size: 14px; font-weight: bold; "
            "border: 1px solid #facc15; border-radius: 10px; padding: 7px 16px;"
        )
        self.lbl_top_banner.hide()

        # ---- 4) 하단 중앙 플로팅 조작 패드 (좌조준 / 우조준 / 스윙 / 시점변경) ----
        self.play_ctrl_bar = QFrame(self.play_viewer_wrap)
        self.play_ctrl_bar.setStyleSheet(
            "QFrame {"
            "  background-color: rgba(15, 23, 42, 155);"
            "  border: 1px solid rgba(148, 163, 184, 110);"
            "  border-radius: 16px;"
            "}"
        )
        cb_layout = QHBoxLayout(self.play_ctrl_bar)
        cb_layout.setContentsMargins(12, 8, 12, 8)
        cb_layout.setSpacing(8)

        self.btn_aim_l = self._make_hold_btn("◀ 좌조준", "aim_l")
        self.btn_aim_r = self._make_hold_btn("우조준 ▶", "aim_r")

        self.btn_swing_now = QPushButton("🏏 스윙!", self.play_ctrl_bar)
        self.btn_swing_now.setFixedSize(124, 46)
        self.btn_swing_now.setCursor(Qt.PointingHandCursor)
        self.btn_swing_now.setFocusPolicy(Qt.NoFocus)
        self.btn_swing_now.setStyleSheet(
            "QPushButton {"
            "  background-color: #dc2626; color: #ffffff;"
            "  font-size: 15px; font-weight: bold;"
            "  border: 2px solid #fca5a5; border-radius: 12px;"
            "}"
            "QPushButton:hover { background-color: #b91c1c; }"
            "QPushButton:pressed { background-color: #991b1b; }"
        )
        self.btn_swing_now.clicked.connect(self._trigger_player_shot)

        self.btn_cam_l = self._make_hold_btn("시점 ◀", "cam_l")
        self.btn_cam_r = self._make_hold_btn("▶ 시점", "cam_r")

        cb_layout.addWidget(self.btn_aim_l)
        cb_layout.addWidget(self.btn_aim_r)
        cb_layout.addWidget(self.btn_swing_now)
        cb_layout.addWidget(self.btn_cam_l)
        cb_layout.addWidget(self.btn_cam_r)
        self.play_ctrl_bar.adjustSize()

        # ---- 5) 우측 하단 롤(LoL) 스타일 정사각형 미니맵 (탑뷰 <-> 실제 CAM1 스왑) ----
        msz = self.MINIMAP_SIZE_PX
        self.minimap_frame = QFrame(self.play_viewer_wrap)
        self.minimap_frame.setFixedSize(msz + 8, msz + 8)
        self.minimap_frame.setStyleSheet(
            "QFrame {"
            "  background-color: rgba(10, 16, 28, 225);"
            "  border: 2px solid rgba(202, 168, 92, 215);"
            "  border-radius: 10px;"
            "}"
        )

        self.lbl_minimap = QLabel(self.minimap_frame)
        self.lbl_minimap.setGeometry(4, 4, msz, msz)
        self.lbl_minimap.setAlignment(Qt.AlignCenter)
        self.lbl_minimap.setCursor(Qt.PointingHandCursor)
        self.lbl_minimap.setToolTip("클릭하면 [맵 탑뷰 ↔ 실제 CAM1] 화면이 전환됩니다.")
        self.lbl_minimap.setStyleSheet("border: none; border-radius: 6px; background-color: #0b1320;")
        self.lbl_minimap.mousePressEvent = lambda ev: self.toggle_minimap_mode()

        self.btn_minimap_swap = QPushButton("⇄ CAM1", self.minimap_frame)
        self.btn_minimap_swap.setGeometry(msz - 62, 8, 62, 24)
        self.btn_minimap_swap.setCursor(Qt.PointingHandCursor)
        self.btn_minimap_swap.setFocusPolicy(Qt.NoFocus)
        self.btn_minimap_swap.setStyleSheet(
            "QPushButton {"
            "  background-color: rgba(15, 23, 42, 215); color: #fde047;"
            "  font-size: 11px; font-weight: bold;"
            "  border: 1px solid rgba(250, 204, 21, 150); border-radius: 6px;"
            "}"
            "QPushButton:hover { background-color: rgba(30, 41, 59, 245); color: #ffffff; }"
        )
        self.btn_minimap_swap.clicked.connect(self.toggle_minimap_mode)

        # ---- 6) 중앙 심플 안내 오버레이 ----
        self.loading_overlay = QFrame(self.play_viewer_wrap)
        self.loading_overlay.setStyleSheet(
            "QFrame { background-color: rgba(15, 23, 42, 215); border: 1px solid #38bdf8; border-radius: 14px; }"
        )
        lo_layout = QVBoxLayout(self.loading_overlay)
        lo_layout.setContentsMargins(20, 16, 20, 16)

        self.lbl_loading_title = QLabel("타격 준비 중...", self.loading_overlay)
        self.lbl_loading_title.setAlignment(Qt.AlignCenter)
        self.lbl_loading_title.setStyleSheet(
            "color: #f8fafc; font-size: 16px; font-weight: bold; border: none; background: transparent;"
        )

        self.lbl_loading_desc = QLabel("", self.loading_overlay)
        self.lbl_loading_desc.setAlignment(Qt.AlignCenter)
        self.lbl_loading_desc.setWordWrap(True)
        self.lbl_loading_desc.setStyleSheet(
            "color: #cbd5e1; font-size: 13px; border: none; background: transparent;"
        )

        self.btn_sim_move = QPushButton(self.loading_overlay)
        self.btn_sim_move.hide()

        self.btn_hazard_rescan = QPushButton("🔍 공 옮겼어요 · 재확인", self.loading_overlay)
        self.btn_hazard_rescan.setCursor(Qt.PointingHandCursor)
        self.btn_hazard_rescan.setFocusPolicy(Qt.NoFocus)
        self.btn_hazard_rescan.setFixedHeight(34)
        self.btn_hazard_rescan.setStyleSheet(
            "QPushButton {"
            "  background-color: #0284c7; color: #ffffff; font-size: 13px; font-weight: bold;"
            "  border: 1px solid #7dd3fc; border-radius: 8px; padding: 4px 14px;"
            "}"
            "QPushButton:hover { background-color: #0369a1; }"
        )
        self.btn_hazard_rescan.clicked.connect(
            lambda: self._on_hazard_rescan_clicked() if hasattr(self, "_on_hazard_rescan_clicked") else None
        )
        self.btn_hazard_rescan.hide()

        lo_layout.addWidget(self.lbl_loading_title)
        lo_layout.addWidget(self.lbl_loading_desc)
        lo_layout.addWidget(self.btn_hazard_rescan)
        self.loading_overlay.hide()

        # ---- 6-b) 좌상단 플로팅 제스처 미니캠 + 컨트롤 카드 (ROS/제스처 통합 시 자동 표시) ----
        self.play_gesture_section = QFrame(self.play_viewer_wrap)
        self.play_gesture_section.setObjectName("playGestureHud")
        self.play_gesture_section.setFixedWidth(348)
        self.play_gesture_section.setStyleSheet(
            "QFrame#playGestureHud {"
            "  background-color: rgba(15, 23, 42, 195);"
            "  border: 1px solid rgba(148, 163, 184, 125);"
            "  border-radius: 10px;"
            "}"
        )
        pg_layout = QVBoxLayout(self.play_gesture_section)
        pg_layout.setContentsMargins(8, 6, 8, 8)
        pg_layout.setSpacing(6)

        pg_hdr = QHBoxLayout()
        pg_hdr.setContentsMargins(2, 0, 0, 0)
        pg_hdr.setSpacing(6)
        lbl_pg_title = QLabel("🖐 제스처 조준 · 타격", self.play_gesture_section)
        lbl_pg_title.setStyleSheet(
            "color: #bae6fd; font-size: 11px; font-weight: bold; border: none; background: transparent;"
        )
        self.btn_gesture_collapse = QPushButton("▾", self.play_gesture_section)
        self.btn_gesture_collapse.setFixedSize(22, 20)
        self.btn_gesture_collapse.setCursor(Qt.PointingHandCursor)
        self.btn_gesture_collapse.setFocusPolicy(Qt.NoFocus)
        self.btn_gesture_collapse.setToolTip("제스처 패널 접기/펼치기")
        self.btn_gesture_collapse.setStyleSheet(
            "QPushButton { background: rgba(30, 41, 59, 200); color: #e2e8f0; border: 1px solid #475569; "
            "border-radius: 4px; font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { background: #334155; }"
        )
        pg_hdr.addWidget(lbl_pg_title, 1)
        pg_hdr.addWidget(self.btn_gesture_collapse)
        pg_layout.addLayout(pg_hdr)

        self.play_gesture_body = QWidget(self.play_gesture_section)
        self.play_gesture_body.setStyleSheet("background: transparent; border: none;")
        pgb_layout = QVBoxLayout(self.play_gesture_body)
        pgb_layout.setContentsMargins(0, 0, 0, 0)
        pgb_layout.setSpacing(5)

        self.lbl_play_gesture_cam = QLabel("제스처 캠 대기 중...", self.play_gesture_body)
        self.lbl_play_gesture_cam.setFixedSize(332, 126)
        self.lbl_play_gesture_cam.setAlignment(Qt.AlignCenter)
        self.lbl_play_gesture_cam.setStyleSheet(
            "background-color: #0b1220; color: #94a3b8; font-size: 11px; "
            "border: 1px solid #334155; border-radius: 6px;"
        )

        self.play_gesture_ctrl_host = QWidget(self.play_gesture_body)
        self.play_gesture_ctrl_host.setStyleSheet("background: transparent; border: none;")
        host_layout = QVBoxLayout(self.play_gesture_ctrl_host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(0)

        pgb_layout.addWidget(self.lbl_play_gesture_cam)
        pgb_layout.addWidget(self.play_gesture_ctrl_host)
        pg_layout.addWidget(self.play_gesture_body)

        def _toggle_gesture_hud_body():
            show_body = not self.play_gesture_body.isVisible()
            self.play_gesture_body.setVisible(show_body)
            self.btn_gesture_collapse.setText("▾" if show_body else "▸")
            self.play_gesture_section.adjustSize()
            self._reposition_play_hud()

        self.btn_gesture_collapse.clicked.connect(_toggle_gesture_hud_body)
        self.play_gesture_section.hide()

        # ---- 6-c) 나이스샷 비블로킹 투명 컷인 오버레이 (ingame_sanka + ingame_logo) ----
        self.nice_shot_overlay = NiceShotCutInOverlay(self.play_viewer_wrap, self.images_dir)

        # ---- 7) 우하단 창 크기 드래그 그립 ----
        self.play_size_grip = QSizeGrip(self.play_viewer_wrap)
        self.play_size_grip.setFixedSize(16, 16)
        self.play_size_grip.setStyleSheet("background: transparent;")

        # ---- 타 모듈 참조 호환용 숨김 더미 위젯 ----
        self.lbl_play_cam_hdr = QLabel(page)
        self.lbl_play_cam_hdr.hide()
        self.lbl_play_cam = QLabel(page)
        self.lbl_play_cam.hide()
        self.lbl_stage_steps = QLabel(page)
        self.lbl_stage_steps.hide()
        self.lbl_scenario_step = QLabel(page)
        self.lbl_scenario_step.hide()
        self.lbl_papa_ctrl = QLabel(page)
        self.lbl_papa_ctrl.hide()
        self.lbl_gate_status = QLabel(page)
        self.lbl_gate_status.hide()

        orig_resize = self.play_viewer_wrap.resizeEvent

        def _on_wrap_resize(ev):
            if orig_resize is not None:
                orig_resize(ev)
            self._reposition_play_hud()

        self.play_viewer_wrap.resizeEvent = _on_wrap_resize
        root.addWidget(self.play_viewer_wrap, stretch=1)
        return page

    def trigger_nice_shot_cutin(self, event_kind: str = "gate"):
        """샷 결과 발생 시 캐릭터별 투명 오버레이 컷인(김사장/이경영/카리나) 및 카리나 3D 세리머니 실행"""
        char_key = getattr(self, "selected_character", "kim")
        is_karina = (char_key == "karina")
        if hasattr(self, "nice_shot_overlay") and self.nice_shot_overlay is not None:
            self.nice_shot_overlay.show_cutin(
                event_kind=event_kind,
                is_karina=is_karina,
                char_key=char_key,
            )
        if is_karina and event_kind in ("gate", "pole", "power") and hasattr(self.player_rig, "trigger_celebration"):
            self.player_rig.trigger_celebration(
                prefer_twerk=(event_kind == "pole"),
                duration_s=2.6 if event_kind == "pole" else 2.1,
            )

    def _reposition_play_hud(self):
        if not hasattr(self, "play_viewer_wrap"):
            return
        vw = max(320, self.play_viewer_wrap.width())
        vh = max(240, self.play_viewer_wrap.height())

        if hasattr(self, "lbl_play_coord"):
            self.lbl_play_coord.adjustSize()
            self.lbl_play_coord.move(12, 10)
            self.lbl_play_coord.raise_()

        if hasattr(self, "play_gesture_section") and self.play_gesture_section.isVisible():
            self.play_gesture_section.adjustSize()
            gy = self.lbl_play_coord.y() + self.lbl_play_coord.height() + 6 if hasattr(self, "lbl_play_coord") else 40
            self.play_gesture_section.move(12, gy)
            self.play_gesture_section.raise_()

        if hasattr(self, "play_top_right_bar"):
            self.play_top_right_bar.adjustSize()
            self.play_top_right_bar.move(max(12, vw - self.play_top_right_bar.width() - 12), 10)
            self.play_top_right_bar.raise_()

        if hasattr(self, "lbl_top_banner"):
            bw = min(440, max(240, vw - 280))
            self.lbl_top_banner.setFixedWidth(bw)
            self.lbl_top_banner.adjustSize()
            self.lbl_top_banner.move((vw - bw) // 2, 12)
            self.lbl_top_banner.raise_()

        # 우하단 미니맵 먼저 배치 후, 창 폭이 좁을 때는 하단 조작 패드가 미니맵과 겹치지 않게 자동 회피
        mm_x = vw
        if hasattr(self, "minimap_frame"):
            mw = self.minimap_frame.width()
            mh = self.minimap_frame.height()
            mm_x = max(12, vw - mw - 14)
            mm_y = max(54, vh - mh - 14)
            self.minimap_frame.move(mm_x, mm_y)
            self.minimap_frame.raise_()

        if hasattr(self, "play_ctrl_bar"):
            self.play_ctrl_bar.adjustSize()
            cw = self.play_ctrl_bar.width()
            ch = self.play_ctrl_bar.height()
            cx = (vw - cw) // 2
            if cx + cw + 12 > mm_x:
                cx = max(12, mm_x - cw - 12)
            self.play_ctrl_bar.move(cx, max(60, vh - ch - 18))
            self.play_ctrl_bar.raise_()

        if hasattr(self, "loading_overlay"):
            need_btn = hasattr(self, "btn_hazard_rescan") and self.btn_hazard_rescan.isVisible()
            ow = min(430 if need_btn else 380, max(280, vw - 60))
            oh = 158 if need_btn else 108
            self.loading_overlay.setFixedSize(ow, oh)
            self.loading_overlay.move((vw - ow) // 2, (vh - oh) // 2)
            self.loading_overlay.raise_()

        if hasattr(self, "nice_shot_overlay") and self.nice_shot_overlay.isVisible():
            self.nice_shot_overlay.setGeometry(0, 0, vw, vh)
            self.nice_shot_overlay.raise_()

        if hasattr(self, "play_size_grip"):
            self.play_size_grip.move(vw - 16, vh - 16)
            self.play_size_grip.raise_()

        if hasattr(self, "_position_floating_bubbles"):
            self._position_floating_bubbles()

    def _show_loading_overlay(
        self, title: str, desc: str, show_sim_btn: bool = False, show_hazard_btn: bool = False
    ):
        self.lbl_loading_title.setText(title)
        self.lbl_loading_desc.setText(desc)
        self.lbl_loading_desc.setVisible(bool(desc.strip()))
        self.btn_sim_move.hide()
        if hasattr(self, "btn_hazard_rescan"):
            self.btn_hazard_rescan.setVisible(bool(show_hazard_btn))
        self._reposition_play_hud()
        self.loading_overlay.show()
        self.loading_overlay.raise_()

    def _update_hazard_drop_marker(self, drop_xy=None, visible: bool = False, render_now: bool = False):
        actor = getattr(self, "_hazard_drop_actor", None)
        if actor is None:
            return
        if visible and drop_xy is not None:
            dx, dy = float(drop_xy[0]), float(drop_xy[1])
            actor.SetPosition(dx, dy, self._surface_z_mm(dx, dy) + 1.6)
            actor.SetVisibility(True)
        else:
            actor.SetVisibility(False)
        if render_now and self._play_scene_built:
            self.play_plotter.render()

    def _set_aim_guide_visible(self, visible: bool):
        if self._aim_line_actor is not None:
            self._aim_line_actor.SetVisibility(bool(visible))
        if self._aim_dots_actor is not None:
            self._aim_dots_actor.SetVisibility(bool(visible))

    def _sync_address_rig_and_guide(self):
        aim_rad = np.deg2rad(self.aim_yaw_deg)
        ball_xy = self._active_ball_xy() if hasattr(self, "_active_ball_xy") else self.locked_ball_xy_mm
        self.player_rig.place_for_address(ball_xy, aim_rad, self._surface_z_mm)
        self.player_rig.apply_pose()

        bx, by = ball_xy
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
        blocked_plant = (
            self._is_aim_blocked_by_plants(ball_xy, self.aim_yaw_deg)
            if hasattr(self, "_is_aim_blocked_by_plants")
            else None
        )
        dot_color = "#f97316" if blocked_plant is not None else "#fde047"
        cloud = pv.PolyData(pts_arr)
        self._aim_dots_actor = self.play_plotter.add_mesh(
            cloud, color=dot_color, point_size=9, render_points_as_spheres=True, name="aim_dots_guide", render=False
        )
        self._set_aim_guide_visible(True)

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

    def _update_target_highlight_ring(self, render_now: bool = False):
        if self._target_ring_actor is None:
            return
        stage = self._active_target_stage() if hasattr(self, "_active_target_stage") else self.next_target_stage
        if stage in (1, 2, 3) and stage in self.locked_gates_pose_mm:
            tx, ty, _ = self.locked_gates_pose_mm[stage]
            self._target_ring_actor.SetPosition(tx, ty, self._surface_z_mm(tx, ty) + 1.2)
            self._target_ring_actor.SetVisibility(True)
        elif stage == 4:
            tx, ty = self.locked_pole_xy_mm
            self._target_ring_actor.SetPosition(tx, ty, self._surface_z_mm(tx, ty) + 1.2)
            self._target_ring_actor.SetVisibility(True)
        else:
            self._target_ring_actor.SetVisibility(False)

        if render_now and self._play_scene_built:
            self.play_plotter.render()

    def _apply_ball_actor_pose(self, actor, bx: float, by: float, roll_deg: float = 0.0, move_yaw_deg: float = 0.0):
        if actor is None:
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
        actor.user_matrix = M

    def _set_ball_actor_pose(self, bx: float, by: float, roll_deg: float = 0.0, move_yaw_deg: float = 0.0):
        self._apply_ball_actor_pose(self._ball_actor, bx, by, roll_deg=roll_deg, move_yaw_deg=move_yaw_deg)

    def _set_ai_ball_actor_pose(self, bx: float, by: float, roll_deg: float = 0.0, move_yaw_deg: float = 0.0):
        self._apply_ball_actor_pose(getattr(self, "_ai_ball_actor", None), bx, by, roll_deg=roll_deg, move_yaw_deg=move_yaw_deg)

    def _rebuild_play_scene(self):
        if self._is_closing or self.stack.currentWidget() is not self.play_page:
            return
        if self._terrain_mesh is None and os.path.exists(self.terrain_ply_path):
            self._terrain_mesh = pv.read(self.terrain_ply_path)
        if self.height_grid is None and self._terrain_mesh is not None:
            pts_z = np.asarray(self._terrain_mesh.points[:, 2], dtype=np.float32)
            if pts_z.size == self.grid_res * self.grid_res:
                self.height_grid = pts_z.reshape(self.grid_res, self.grid_res)

        if not self.locked_gates_pose_mm:
            self.locked_gates_pose_mm = {
                1: (-90.0, 20.0, 0.0),
                2: (10.0, 125.0, -45.0),
                3: (115.0, -30.0, 90.0),
            }
            self.locked_pole_xy_mm = (0.0, 0.0)

        if not self._play_scene_built:
            self._ball_actor = None
            self._ai_ball_actor = None
            self._target_ring_actor = None
            self._hazard_drop_actor = None
            self._aim_dots_actor = None
            self._scenery = None
            self.play_plotter.clear()

            self._scenery = SceneryController(self.plys_dir, court_size_mm=self.size_mm)
            self._scenery.add_to_plotter(self.play_plotter)

            if self._terrain_mesh is not None:
                mesh = self._terrain_mesh
                has_rgb = "RGB" in mesh.point_data or "RGBA" in mesh.point_data
                s_name = "RGBA" if "RGBA" in mesh.point_data else ("RGB" if "RGB" in mesh.point_data else None)
                self.play_plotter.add_mesh(mesh, scalars=s_name, rgb=has_rgb, smooth_shading=True, name="play_terrain")

            half = self.size_mm / 2.0
            border_pts = np.array([
                [-half, -half, 1.5], [half, -half, 1.5],
                [half, half, 1.5], [-half, half, 1.5], [-half, -half, 1.5]
            ], dtype=np.float32)
            self.play_plotter.add_lines(border_pts, color="#ffffff", width=3, connected=True, name="court_border")

            for gid in (1, 2, 3):
                if gid not in self.locked_gates_pose_mm:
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

            px_mm, py_mm = self.locked_pole_xy_mm
            self._add_pole_to_plotter(self.play_plotter, px_mm, py_mm, name="goal_pole_mesh")
            self._add_plants_to_plotter(self.play_plotter, preview=False)

            ring_mesh = pv.Disc(center=(0.0, 0.0, 0.0), inner=22.0, outer=26.5, normal=(0, 0, 1), c_res=40)
            self._target_ring_actor = self.play_plotter.add_mesh(ring_mesh, color="#facc15", opacity=0.85, name="target_ring")

            drop_mesh = pv.Disc(center=(0.0, 0.0, 0.0), inner=10.5, outer=14.5, normal=(0, 0, 1), c_res=40)
            self._hazard_drop_actor = self.play_plotter.add_mesh(drop_mesh, color="#22d3ee", opacity=0.92, name="hazard_drop_ring")
            self._hazard_drop_actor.SetVisibility(False)

            if self._ball_asset_mesh is not None:
                ball_mesh = self._ball_asset_mesh.copy()
                s_bcol = "RGBA" if "RGBA" in ball_mesh.point_data else "RGB"
                self._ball_actor = self.play_plotter.add_mesh(
                    ball_mesh, scalars=s_bcol, rgb=True, smooth_shading=True, specular=0.40, name="golf_ball"
                )
            else:
                ball_sphere = pv.Sphere(radius=self.ball_radius, center=(0.0, 0.0, 0.0))
                self._ball_actor = self.play_plotter.add_mesh(ball_sphere, color="#FFFFFF", smooth_shading=True, name="golf_ball")

            if getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN":
                ai_mesh = getattr(self, "_ai_ball_asset_mesh", None) or getattr(self, "_ball_asset_mesh", None)
                if ai_mesh is not None:
                    ai_copy = ai_mesh.copy()
                    s_acol = "RGBA" if "RGBA" in ai_copy.point_data else ("RGB" if "RGB" in ai_copy.point_data else None)
                    if s_acol is not None:
                        col_arr = np.array(ai_copy.point_data[s_acol], dtype=np.float32, copy=True)
                        # 기존 자산(.ply)을 보라색(#9333ea) 톤으로 재색상화
                        luma = np.clip((0.299 * col_arr[:, 0] + 0.587 * col_arr[:, 1] + 0.114 * col_arr[:, 2]) / 220.0, 0.45, 1.15)
                        col_arr[:, 0] = np.clip(147.0 * luma, 0.0, 255.0)
                        col_arr[:, 1] = np.clip(51.0 * luma, 0.0, 255.0)
                        col_arr[:, 2] = np.clip(234.0 * luma, 0.0, 255.0)
                        ai_copy.point_data[s_acol] = np.rint(col_arr).astype(np.uint8)
                        self._ai_ball_actor = self.play_plotter.add_mesh(
                            ai_copy, scalars=s_acol, rgb=True, smooth_shading=True, specular=0.40, name="ai_golf_ball"
                        )
                    else:
                        self._ai_ball_actor = self.play_plotter.add_mesh(
                            ai_copy, color="#9333ea", smooth_shading=True, name="ai_golf_ball"
                        )
                else:
                    ai_sphere = pv.Sphere(radius=self.ball_radius, center=(0.0, 0.0, 0.0))
                    self._ai_ball_actor = self.play_plotter.add_mesh(
                        ai_sphere, color="#9333ea", smooth_shading=True, name="ai_golf_ball"
                    )

            self.player_rig.add_to_plotter(self.play_plotter, prefix="papa64")
            self._play_scene_built = True

        self._set_ball_actor_pose(self.locked_ball_xy_mm[0], self.locked_ball_xy_mm[1])
        if getattr(self, "_ai_ball_actor", None) is not None:
            ai_xy = getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
            self._set_ai_ball_actor_pose(ai_xy[0], ai_xy[1])
        self._update_target_highlight_ring(render_now=False)
        self._reposition_overlays()
        self._reposition_play_hud()