#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""세팅 화면 UI 구성, 뷰어 락, 말풍선/캐릭터 애니메이션(김사장/이경영/카리나 자동 스왑) 및 3D 프리뷰 모듈"""

import numpy as np
from PyQt5.QtCore import Qt, QTimer, QPoint, QEasingCurve, QPropertyAnimation
from PyQt5.QtGui import QColor, QPixmap, QTransform
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QSplitter, QSizePolicy, QGraphicsDropShadowEffect
)

from camera_dialogs import GameQtInteractor
from setup_wizard_mixin import SetupWizardMixin


class SetupPageMixin(SetupWizardMixin):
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
            btn.setStyleSheet(
                "QPushButton { background-color: rgba(220, 38, 38, 225); color: #ffffff;"
                " border: 1px solid #fca5a5; border-radius: 8px; font-size: 18px; }"
            )
        else:
            btn.setText("🔓")
            btn.setStyleSheet(
                "QPushButton { background-color: rgba(31, 41, 55, 200); color: #ffffff;"
                " border: 1px solid #9ca3af; border-radius: 8px; font-size: 18px; }"
            )

    def toggle_setup_view_lock(self):
        self.setup_view_locked = not self.setup_view_locked
        self._style_viewer_lock_button(self.btn_setup_view_lock, self.setup_view_locked)

    def _build_game_setup_page(self) -> QWidget:
        self.setup_wizard_step = "cam1_corners"
        self.ball_calib_idx = 0
        self._wizard_step_transitioning = False
        self._gates_praised = False
        self._splitter_initialized = False

        page = QWidget()
        page.setObjectName("setup_wizard_page")
        page.setStyleSheet("""
            QWidget#setup_wizard_page { background-color: #0f172a; }
            QFrame#top_wizard_bar { background-color: #1e293b; border-bottom: 1px solid #334155; }
            QFrame#bottom_talk_bar { background-color: #1e293b; border-top: 2px solid #334155; }
            QPushButton#nav_util_btn {
                background-color: #334155; color: #f1f5f9; border: 1px solid #475569;
                border-radius: 8px; font-size: 12px; font-weight: bold; padding: 6px 10px;
            }
            QPushButton#nav_util_btn:hover { background-color: #475569; }
            QPushButton#sub_action_btn {
                background-color: #334155; color: #e2e8f0; border: 1px solid #64748b;
                border-radius: 10px; font-size: 14px; font-weight: bold; padding: 8px 16px;
            }
            QPushButton#sub_action_btn:hover { background-color: #475569; }
            QSplitter::handle { background-color: #334155; width: 8px; margin: 4px 2px; border-radius: 4px; }
            QSplitter::handle:hover { background-color: #38bdf8; }
        """)

        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("top_wizard_bar")
        top_bar.setFixedHeight(54)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(14, 6, 14, 6)
        tb_layout.setSpacing(6)

        btn_back = QPushButton("← 처음으로")
        btn_back.setObjectName("nav_util_btn")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.clicked.connect(self._back_to_lobby)

        btn_gear = QPushButton("⚙ 설정")
        btn_gear.setObjectName("nav_util_btn")
        btn_gear.setCursor(Qt.PointingHandCursor)
        btn_gear.clicked.connect(self.open_settings_dialog)

        self.btn_wizard_swap_cam = QPushButton("⇄ 카메라 스왑")
        self.btn_wizard_swap_cam.setObjectName("nav_util_btn")
        self.btn_wizard_swap_cam.setCursor(Qt.PointingHandCursor)
        self.btn_wizard_swap_cam.clicked.connect(self._on_wizard_swap_cameras)

        tb_layout.addWidget(btn_back)
        tb_layout.addWidget(btn_gear)
        tb_layout.addWidget(self.btn_wizard_swap_cam)
        tb_layout.addStretch(1)

        self._step_badges = []
        for title in ("① 경계", "② 보조캠", "③ 지형", "④ 게이트", "⑤ 식물·암초", "⑥ 공 확인"):
            lbl_b = QLabel(title)
            lbl_b.setAlignment(Qt.AlignCenter)
            lbl_b.setFixedHeight(32)
            self._step_badges.append(lbl_b)
            tb_layout.addWidget(lbl_b)

        tb_layout.addStretch(1)

        self.btn_quick_skip = QPushButton("⚡ 이전 보정 불러오기")
        self.btn_quick_skip.setObjectName("nav_util_btn")
        self.btn_quick_skip.setCursor(Qt.PointingHandCursor)
        self.btn_quick_skip.clicked.connect(self._quick_load_saved_and_start)
        tb_layout.addWidget(self.btn_quick_skip)

        self.wizard_stage_wrap = QWidget()
        stage_layout = QVBoxLayout(self.wizard_stage_wrap)
        stage_layout.setContentsMargins(16, 10, 16, 10)
        stage_layout.setSpacing(0)

        self.stage_splitter = QSplitter(Qt.Horizontal, self.wizard_stage_wrap)
        self.stage_splitter.setChildrenCollapsible(False)

        self.lbl_setup_cam = QLabel("카메라 연결 중...")
        self.lbl_setup_cam.setAlignment(Qt.AlignCenter)
        self.lbl_setup_cam.setMinimumSize(360, 260)
        self.lbl_setup_cam.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.lbl_setup_cam.setCursor(Qt.CrossCursor)
        self.lbl_setup_cam.setStyleSheet(
            "background-color: #020617; color: #cbd5e1; border: 2px solid #38bdf8; border-radius: 12px;"
        )
        self.lbl_setup_cam.setMouseTracking(True)
        self.lbl_setup_cam.mousePressEvent = self._on_setup_cam_click
        self.lbl_setup_cam.mouseMoveEvent = self._on_setup_cam_move
        self.lbl_setup_cam.mouseReleaseEvent = self._on_setup_cam_release

        self.setup_viewer_wrap = QFrame()
        self.setup_viewer_wrap.setMinimumSize(320, 260)
        self.setup_viewer_wrap.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setup_viewer_wrap.setStyleSheet(
            "QFrame { background-color: #1f242d; border: 2px solid #475569; border-radius: 12px; }"
        )
        self.setup_viewer_wrap.installEventFilter(self)
        sv_layout = QVBoxLayout(self.setup_viewer_wrap)
        sv_layout.setContentsMargins(2, 2, 2, 2)

        self.setup_plotter = GameQtInteractor(self.setup_viewer_wrap)
        self.setup_plotter.set_background("#1f242d")
        sv_layout.addWidget(self.setup_plotter.interactor)

        self.btn_setup_view_lock = self._create_viewer_lock_button(self.setup_viewer_wrap, self.toggle_setup_view_lock)

        self.stage_splitter.addWidget(self.lbl_setup_cam)
        self.stage_splitter.addWidget(self.setup_viewer_wrap)
        self.stage_splitter.setStretchFactor(0, 1)
        self.stage_splitter.setStretchFactor(1, 1)
        stage_layout.addWidget(self.stage_splitter, stretch=1)

        bottom_bar = QFrame()
        bottom_bar.setObjectName("bottom_talk_bar")
        bottom_bar.setFixedHeight(118)
        bb_layout = QHBoxLayout(bottom_bar)
        bb_layout.setContentsMargins(235, 12, 24, 12)
        bb_layout.setSpacing(14)

        self.speech_bubble_frame = QFrame()
        self.speech_bubble_frame.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 3px solid #38bdf8; border-radius: 18px; }"
        )
        shadow = QGraphicsDropShadowEffect(self.speech_bubble_frame)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.speech_bubble_frame.setGraphicsEffect(shadow)

        sb_layout = QVBoxLayout(self.speech_bubble_frame)
        sb_layout.setContentsMargins(20, 10, 20, 10)
        sb_layout.setSpacing(3)

        self.lbl_speech_step_tag = QLabel("STEP 1 · 경기장 경계 찾기")
        self.lbl_speech_step_tag.setStyleSheet(
            "color: #0284c7; font-size: 12px; font-weight: bold; border: none; background: transparent;"
        )
        self.lbl_papa_speech = QLabel("경기장 경계를 왼쪽 상단부터 시계방향으로 4점을 찍으세요!")
        self.lbl_papa_speech.setWordWrap(True)
        self.lbl_papa_speech.setStyleSheet(
            "color: #0f172a; font-size: 18px; font-weight: bold; border: none; background: transparent;"
        )
        sb_layout.addWidget(self.lbl_speech_step_tag)
        sb_layout.addWidget(self.lbl_papa_speech, stretch=1)

        btn_col = QHBoxLayout()
        btn_col.setSpacing(10)

        self.btn_wizard_sub2 = QPushButton("빈 바닥 영점")
        self.btn_wizard_sub2.setObjectName("sub_action_btn")
        self.btn_wizard_sub2.setFixedHeight(56)
        self.btn_wizard_sub2.setCursor(Qt.PointingHandCursor)
        self.btn_wizard_sub2.clicked.connect(self._on_wizard_sub2_clicked)
        self.btn_wizard_sub2.hide()

        self.btn_wizard_retry = QPushButton("다시 찍기")
        self.btn_wizard_retry.setObjectName("sub_action_btn")
        self.btn_wizard_retry.setFixedHeight(56)
        self.btn_wizard_retry.setCursor(Qt.PointingHandCursor)
        self.btn_wizard_retry.clicked.connect(self._on_wizard_retry_clicked)

        self.btn_wizard_confirm = QPushButton("확정!")
        self.btn_wizard_confirm.setFixedSize(195, 66)
        self.btn_wizard_confirm.setCursor(Qt.PointingHandCursor)
        self.btn_wizard_confirm.clicked.connect(self._on_wizard_confirm_clicked)

        btn_col.addWidget(self.btn_wizard_sub2)
        btn_col.addWidget(self.btn_wizard_retry)
        btn_col.addWidget(self.btn_wizard_confirm)

        bb_layout.addWidget(self.speech_bubble_frame, stretch=1)
        bb_layout.addLayout(btn_col)

        root.addWidget(top_bar)
        root.addWidget(self.wizard_stage_wrap, stretch=1)
        root.addWidget(bottom_bar)

        self.lbl_setup_status = QLabel(page)
        self.lbl_setup_status.hide()
        self.lbl_detect_info = QLabel(page)
        self.lbl_detect_info.hide()
        self.btn_lock_gates = QPushButton(page)
        self.btn_lock_gates.hide()
        self.btn_unlock_gates = QPushButton(page)
        self.btn_unlock_gates.hide()

        self._raw_papa2_pm = self._load_lobby_pixmap("papa2.png", target_width=195, cut_outer_bg=True)
        self._raw_papa3_pm = self._load_lobby_pixmap("papa3.png", target_width=195, cut_outer_bg=True)
        self._raw_lee2_pm = self._load_lobby_pixmap("boss_lee2", target_width=195, cut_outer_bg=True)
        self._raw_lee3_pm = self._load_lobby_pixmap("boss_lee3", target_width=195, cut_outer_bg=True)
        self._raw_sanka2_pm = self._load_lobby_pixmap("sanka2.png", target_width=195, cut_outer_bg=True)
        self._raw_sanka3_pm = self._load_lobby_pixmap("sanka3.png", target_width=195, cut_outer_bg=True)

        self.lbl_setup_char = QLabel(page)
        self.lbl_setup_char.setStyleSheet("background: transparent;")
        self._refresh_setup_character_pixmaps()

        self._setup_flip_timer = QTimer(page)
        self._setup_flip_timer.setInterval(24)
        self._setup_flip_timer.timeout.connect(self._step_setup_char_flip)

        self._style_confirm_button(enabled=False, text="확정!")
        self._update_step_badges(0)
        return page

    def _refresh_setup_character_pixmaps(self):
        ch = getattr(self, "selected_character", "kim")
        if ch == "karina":
            pm2 = getattr(self, "_raw_sanka2_pm", QPixmap())
            pm3 = getattr(self, "_raw_sanka3_pm", QPixmap())
        elif ch == "lee":
            pm2 = getattr(self, "_raw_lee2_pm", QPixmap())
            pm3 = getattr(self, "_raw_lee3_pm", QPixmap())
        else:
            pm2 = QPixmap()
            pm3 = QPixmap()

        self.papa2_pm = pm2 if not pm2.isNull() else getattr(self, "_raw_papa2_pm", QPixmap())
        self.papa3_pm = pm3 if not pm3.isNull() else getattr(self, "_raw_papa3_pm", QPixmap())

        if hasattr(self, "lbl_setup_char"):
            cur_pm = self.papa3_pm if getattr(self, "_setup_char_stage", "papa2") == "papa3" else self.papa2_pm
            self._apply_setup_character_pixmap(cur_pm, scale_x=1.0)
            if hasattr(self, "setup_page"):
                self._position_setup_character()

    def _style_confirm_button(self, enabled: bool, text: str = None, is_start: bool = False):
        if text is not None:
            self.btn_wizard_confirm.setText(text)
        self.btn_wizard_confirm.setEnabled(enabled)
        if not enabled:
            self.btn_wizard_confirm.setStyleSheet(
                "QPushButton { background-color: #334155; color: #94a3b8; border: 2px solid #475569; border-radius: 14px; font-size: 20px; font-weight: bold; }"
            )
        elif is_start:
            self.btn_wizard_confirm.setStyleSheet(
                "QPushButton { background-color: #ea580c; color: #ffffff; border: 2px solid #fdba74; border-radius: 14px; font-size: 21px; font-weight: bold; }"
                "QPushButton:hover { background-color: #c2410c; }"
            )
        else:
            self.btn_wizard_confirm.setStyleSheet(
                "QPushButton { background-color: #16a34a; color: #ffffff; border: 2px solid #86efac; border-radius: 14px; font-size: 20px; font-weight: bold; }"
                "QPushButton:hover { background-color: #15803d; }"
            )

    def _set_papa_dialog(self, step_tag: str, message: str, praise_mode: bool = False):
        if step_tag and self.lbl_speech_step_tag.text() != step_tag:
            self.lbl_speech_step_tag.setText(step_tag)
        if self.lbl_papa_speech.text() != message:
            self.lbl_papa_speech.setText(message)
        if praise_mode:
            self.speech_bubble_frame.setStyleSheet("QFrame { background-color: #f0fdf4; border: 3px solid #22c55e; border-radius: 18px; }")
            self.lbl_speech_step_tag.setStyleSheet("color: #15803d; font-size: 12px; font-weight: bold; border: none; background: transparent;")
        else:
            self.speech_bubble_frame.setStyleSheet("QFrame { background-color: #ffffff; border: 3px solid #38bdf8; border-radius: 18px; }")
            self.lbl_speech_step_tag.setStyleSheet("color: #0284c7; font-size: 12px; font-weight: bold; border: none; background: transparent;")

    def _update_step_badges(self, active_idx: int):
        for i, lbl in enumerate(getattr(self, "_step_badges", [])):
            if i < active_idx:
                lbl.setStyleSheet("background-color: #14532d; color: #86efac; border: 1px solid #22c55e; border-radius: 15px; font-size: 12px; font-weight: bold; padding: 0 11px;")
            elif i == active_idx:
                lbl.setStyleSheet("background-color: #0284c7; color: #ffffff; border: 2px solid #bae6fd; border-radius: 15px; font-size: 13px; font-weight: bold; padding: 0 13px;")
            else:
                lbl.setStyleSheet("background-color: #0f172a; color: #64748b; border: 1px solid #334155; border-radius: 15px; font-size: 12px; font-weight: bold; padding: 0 11px;")

    def _update_stage_viewport_sizes(self):
        show_3d = self.setup_wizard_step in ("depth_corners", "terrain_verify", "gates", "plants")
        if show_3d:
            was_hidden = not self.setup_viewer_wrap.isVisible()
            self.setup_viewer_wrap.show()
            if was_hidden or not self._splitter_initialized:
                total_w = max(800, self.width() - 40)
                self.stage_splitter.setSizes([int(total_w * 0.54), int(total_w * 0.46)])
                self._splitter_initialized = True
        else:
            self.setup_viewer_wrap.hide()
        self._reposition_overlays()

    def _reposition_overlays(self):
        margin = 12
        if hasattr(self, "setup_viewer_wrap") and hasattr(self, "btn_setup_view_lock"):
            x = max(4, self.setup_viewer_wrap.width() - self.btn_setup_view_lock.width() - margin)
            self.btn_setup_view_lock.move(x, margin)
            self.btn_setup_view_lock.raise_()
        if hasattr(self, "_reposition_play_hud"):
            self._reposition_play_hud()
        self._position_setup_character()

    def _apply_setup_character_pixmap(self, base_pm: QPixmap, scale_x: float = 1.0):
        if base_pm.isNull():
            self.lbl_setup_char.setText("Papa")
            self.lbl_setup_char.adjustSize()
            return
        sx = max(0.05, abs(float(scale_x)))
        transformed = base_pm.transformed(QTransform().scale(sx, 1.0), Qt.FastTransformation if sx < 0.35 else Qt.SmoothTransformation)
        self.lbl_setup_char.setPixmap(transformed)
        self.lbl_setup_char.resize(transformed.size())

    def _setup_char_anchor_pos(self) -> QPoint:
        sp = getattr(self, "setup_page", None)
        if sp is None and hasattr(self, "lbl_setup_char"):
            sp = self.lbl_setup_char.parentWidget()
        sp_h = sp.height() if sp is not None else 0
        ph = max(sp_h, self.height())
        return QPoint(max(10, 22 + (195 - self.lbl_setup_char.width()) // 2), max(10, ph - self.lbl_setup_char.height() - 6))

    def _position_setup_character(self):
        if not self._is_closing and hasattr(self, "lbl_setup_char"):
            self.lbl_setup_char.move(self._setup_char_anchor_pos())
            self.lbl_setup_char.raise_()

    def _play_setup_char_pop(self):
        if self._is_closing or self.stack.currentWidget() is not self.setup_page:
            return
        self._stop_all_animations()
        self._refresh_setup_character_pixmaps()
        init_pm = self.papa3_pm if self._setup_char_stage == "papa3" else self.papa2_pm
        self._apply_setup_character_pixmap(init_pm, scale_x=1.0)
        target_pos = self._setup_char_anchor_pos()
        start_pos = QPoint(target_pos.x(), max(self.setup_page.height(), self.height()) + 50)
        self.lbl_setup_char.move(start_pos)
        self.lbl_setup_char.raise_()

        anim = QPropertyAnimation(self.lbl_setup_char, b"pos", self.setup_page)
        anim.setDuration(440)
        anim.setStartValue(start_pos)
        anim.setEndValue(target_pos)
        anim.setEasingCurve(QEasingCurve.OutBack)
        self._setup_pop_anim = anim
        anim.start()

    def _set_papa_stage_animated(self, target_stage: str):
        if self._setup_char_stage == target_stage and not self._setup_flip_timer.isActive():
            return
        if self._setup_flip_timer.isActive() and self._flip_target_stage == target_stage:
            return
        self._flip_progress = 0.0
        self._flip_target_stage = target_stage
        self._setup_flip_timer.start()

    def _step_setup_char_flip(self):
        if self._is_closing or self.stack.currentWidget() is not self.setup_page:
            self._setup_flip_timer.stop()
            return
        self._flip_progress += 0.10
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

    def _update_gate_lock_ui(self, locked: bool):
        self.gates_locked = locked

    def unlock_gate_positions(self):
        self.gates_locked = False
        self.locked_gates_pose_mm = {}
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = None
        self._locked_gate_exclude = None
        self._play_scene_built = False
        if hasattr(self, "setup_plotter"):
            self._render_setup_preview()

    def _render_setup_preview(self):
        self.setup_plotter.clear()
        if self._terrain_mesh is not None:
            mesh = self._terrain_mesh
            has_rgb = "RGB" in mesh.point_data or "RGBA" in mesh.point_data
            s_name = "RGBA" if "RGBA" in mesh.point_data else ("RGB" if "RGB" in mesh.point_data else None)
            self.setup_plotter.add_mesh(mesh, scalars=s_name, rgb=has_rgb, smooth_shading=True)

        pose_source = self.locked_gates_pose_mm if self.gates_locked else self.gates_pose_mm
        if self.setup_wizard_step in ("gates", "plants", "cam2_corners", "ball_5pts") or self.gates_locked:
            for gid, (gx, gy, yaw_deg) in pose_source.items():
                gz = self._surface_z_mm(gx, gy)
                if gid in self._gate_asset_meshes:
                    gate_obj = self._gate_asset_meshes[gid].copy()
                    gate_obj.rotate_z(yaw_deg, inplace=True)
                    gate_obj.translate((gx, gy, gz), inplace=True)
                    s_col = "RGBA" if "RGBA" in gate_obj.point_data else "RGB"
                    self.setup_plotter.add_mesh(gate_obj, scalars=s_col, rgb=True, smooth_shading=True, specular=0.45, specular_power=25)
            px_mm, py_mm = self.locked_pole_xy_mm if self.gates_locked else self.goal_pole_xy_mm
            self._add_pole_to_plotter(self.setup_plotter, px_mm, py_mm)

        self._add_plants_to_plotter(self.setup_plotter, preview=True)
        self._set_tilted_top_camera(self.setup_plotter, yaw_offset_deg=self._iso_swing_amp_deg * float(np.sin(self._swing_phase)))
        self.setup_plotter.render()
        self._reposition_overlays()