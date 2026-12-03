#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""5단계 위저드(CAM1 -> Depth -> 게이트 -> CAM2 끝점 -> 공 5곳) + 마우스 드래그 스플리터 뷰어 모듈"""

import os
import numpy as np

from PyQt5.QtCore import Qt, QTimer, QPoint, QEasingCurve, QPropertyAnimation
from PyQt5.QtGui import QColor, QPixmap, QTransform
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QSplitter, QSizePolicy, QGraphicsDropShadowEffect
)

from camera_dialogs import GameQtInteractor


class SetupPageMixin:
    BALL_5PT_TARGETS = [
        ("좌상단", (-135.0, 135.0), "공을 경기장 왼쪽 위(좌상단)에 놓아보세요!"),
        ("우상단", (135.0, 135.0), "좋아요! 이번엔 공을 오른쪽 위(우상단)에 놓아보세요!"),
        ("우하단", (135.0, -135.0), "잘하고 있어요! 공을 오른쪽 아래(우하단)에 놓아보세요!"),
        ("좌하단", (-135.0, -135.0), "거의 다 왔어요! 공을 왼쪽 아래(좌하단)에 놓아보세요!"),
        ("중앙 근처", (0.0, -52.0), "마지막이에요! 골스틱 아래쪽(중앙 근처)에 공을 놓아보세요!"),
    ]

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
            btn.setStyleSheet("""
                QPushButton { background-color: rgba(220, 38, 38, 225); color: #ffffff;
                              border: 1px solid #fca5a5; border-radius: 8px; font-size: 18px; }
            """)
        else:
            btn.setText("🔓")
            btn.setStyleSheet("""
                QPushButton { background-color: rgba(31, 41, 55, 200); color: #ffffff;
                              border: 1px solid #9ca3af; border-radius: 8px; font-size: 18px; }
            """)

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
            QFrame#top_wizard_bar {
                background-color: #1e293b; border-bottom: 1px solid #334155;
            }
            QFrame#bottom_talk_bar {
                background-color: #1e293b; border-top: 2px solid #334155;
            }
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
            QSplitter::handle {
                background-color: #334155; width: 8px; margin: 4px 2px; border-radius: 4px;
            }
            QSplitter::handle:hover { background-color: #38bdf8; }
        """)

        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 1. 상단 단계 진행 헤더 바 ----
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
        self.btn_wizard_swap_cam.setToolTip("상단 카메라와 측면 보조 카메라가 반대로 떴을 때 누르세요.")
        self.btn_wizard_swap_cam.clicked.connect(self._on_wizard_swap_cameras)

        tb_layout.addWidget(btn_back)
        tb_layout.addWidget(btn_gear)
        tb_layout.addWidget(self.btn_wizard_swap_cam)
        tb_layout.addStretch(1)

        self._step_badges = []
        badge_titles = [
            "① 경기장 경계",
            "② 지형 스캔",
            "③ 게이트 배치",
            "④ 보조캠 끝점",
            "⑤ 공 위치 확인",
        ]
        for title in badge_titles:
            lbl_b = QLabel(title)
            lbl_b.setAlignment(Qt.AlignCenter)
            lbl_b.setFixedHeight(32)
            self._step_badges.append(lbl_b)
            tb_layout.addWidget(lbl_b)

        tb_layout.addStretch(1)

        self.btn_quick_skip = QPushButton("⚡ 이전 세팅으로 바로 시작")
        self.btn_quick_skip.setObjectName("nav_util_btn")
        self.btn_quick_skip.setCursor(Qt.PointingHandCursor)
        self.btn_quick_skip.clicked.connect(self._quick_load_saved_and_start)

        tb_layout.addWidget(self.btn_quick_skip)

        # ---- 2. 중앙 대화면 스테이지 (마우스 드래그 스플리터 적용!) ----
        self.wizard_stage_wrap = QWidget()
        stage_layout = QVBoxLayout(self.wizard_stage_wrap)
        stage_layout.setContentsMargins(16, 10, 16, 10)
        stage_layout.setSpacing(0)

        self.stage_splitter = QSplitter(Qt.Horizontal, self.wizard_stage_wrap)
        self.stage_splitter.setChildrenCollapsible(False)

        # QSizePolicy.Ignored를 지정해야 창을 키울 때뿐만 아니라 마우스로 다시 줄일 때도 부드럽게 줄어듦
        self.lbl_setup_cam = QLabel("카메라 연결 중...")
        self.lbl_setup_cam.setAlignment(Qt.AlignCenter)
        self.lbl_setup_cam.setMinimumSize(360, 260)
        self.lbl_setup_cam.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.lbl_setup_cam.setCursor(Qt.CrossCursor)
        self.lbl_setup_cam.setStyleSheet(
            "background-color: #020617; color: #cbd5e1; border: 2px solid #38bdf8; border-radius: 12px;"
        )
        self.lbl_setup_cam.mousePressEvent = self._on_setup_cam_click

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

        # ---- 3. 하단 말풍선 & 확정 액션 바 ----
        bottom_bar = QFrame()
        bottom_bar.setObjectName("bottom_talk_bar")
        bottom_bar.setFixedHeight(118)
        bb_layout = QHBoxLayout(bottom_bar)
        bb_layout.setContentsMargins(235, 12, 24, 12)
        bb_layout.setSpacing(14)

        self.speech_bubble_frame = QFrame()
        self.speech_bubble_frame.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 3px solid #38bdf8;
                border-radius: 18px;
            }
        """)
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

        # 타 모듈 호환용 숨김 위젯 유지
        self.lbl_setup_status = QLabel(page)
        self.lbl_setup_status.hide()
        self.lbl_detect_info = QLabel(page)
        self.lbl_detect_info.hide()
        self.btn_lock_gates = QPushButton(page)
        self.btn_lock_gates.hide()
        self.btn_unlock_gates = QPushButton(page)
        self.btn_unlock_gates.hide()

        # ---- 4. 좌측 하단 Papa2 / Papa3 캐릭터 오버레이 ----
        self.papa2_pm = self._load_lobby_pixmap("papa2.png", target_width=195, cut_outer_bg=True)
        self.papa3_pm = self._load_lobby_pixmap("papa3.png", target_width=195, cut_outer_bg=True)

        self.lbl_setup_char = QLabel(page)
        self.lbl_setup_char.setStyleSheet("background: transparent;")
        self._apply_setup_character_pixmap(self.papa2_pm, scale_x=1.0)

        self._setup_flip_timer = QTimer(page)
        self._setup_flip_timer.setInterval(24)
        self._setup_flip_timer.timeout.connect(self._step_setup_char_flip)

        self._style_confirm_button(enabled=False, text="확정!")
        self._update_step_badges(0)
        return page

    # ------------------------------------------------------------------
    # 스타일 / 레이아웃 / 캐릭터 애니메이션 헬퍼
    # ------------------------------------------------------------------
    def _style_confirm_button(self, enabled: bool, text: str = None, is_start: bool = False):
        if text is not None:
            self.btn_wizard_confirm.setText(text)
        self.btn_wizard_confirm.setEnabled(enabled)
        if not enabled:
            self.btn_wizard_confirm.setStyleSheet("""
                QPushButton {
                    background-color: #334155; color: #94a3b8;
                    border: 2px solid #475569; border-radius: 14px;
                    font-size: 20px; font-weight: bold;
                }
            """)
        elif is_start:
            self.btn_wizard_confirm.setStyleSheet("""
                QPushButton {
                    background-color: #ea580c; color: #ffffff;
                    border: 2px solid #fdba74; border-radius: 14px;
                    font-size: 21px; font-weight: bold;
                }
                QPushButton:hover { background-color: #c2410c; }
            """)
        else:
            self.btn_wizard_confirm.setStyleSheet("""
                QPushButton {
                    background-color: #16a34a; color: #ffffff;
                    border: 2px solid #86efac; border-radius: 14px;
                    font-size: 20px; font-weight: bold;
                }
                QPushButton:hover { background-color: #15803d; }
            """)

    def _set_papa_dialog(self, step_tag: str, message: str, praise_mode: bool = False):
        if step_tag and self.lbl_speech_step_tag.text() != step_tag:
            self.lbl_speech_step_tag.setText(step_tag)
        if self.lbl_papa_speech.text() != message:
            self.lbl_papa_speech.setText(message)

        if praise_mode:
            self.speech_bubble_frame.setStyleSheet("""
                QFrame {
                    background-color: #f0fdf4;
                    border: 3px solid #22c55e;
                    border-radius: 18px;
                }
            """)
            self.lbl_speech_step_tag.setStyleSheet(
                "color: #15803d; font-size: 12px; font-weight: bold; border: none; background: transparent;"
            )
        else:
            self.speech_bubble_frame.setStyleSheet("""
                QFrame {
                    background-color: #ffffff;
                    border: 3px solid #38bdf8;
                    border-radius: 18px;
                }
            """)
            self.lbl_speech_step_tag.setStyleSheet(
                "color: #0284c7; font-size: 12px; font-weight: bold; border: none; background: transparent;"
            )

    def _update_step_badges(self, active_idx: int):
        for i, lbl in enumerate(getattr(self, "_step_badges", [])):
            if i < active_idx:
                lbl.setStyleSheet(
                    "background-color: #14532d; color: #86efac; border: 1px solid #22c55e; "
                    "border-radius: 15px; font-size: 12px; font-weight: bold; padding: 0 11px;"
                )
            elif i == active_idx:
                lbl.setStyleSheet(
                    "background-color: #0284c7; color: #ffffff; border: 2px solid #bae6fd; "
                    "border-radius: 15px; font-size: 13px; font-weight: bold; padding: 0 13px;"
                )
            else:
                lbl.setStyleSheet(
                    "background-color: #0f172a; color: #64748b; border: 1px solid #334155; "
                    "border-radius: 15px; font-size: 12px; font-weight: bold; padding: 0 11px;"
                )

    def _update_stage_viewport_sizes(self):
        show_3d = self.setup_wizard_step in ("depth_corners", "terrain_verify", "gates")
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
        transformed = base_pm.transformed(
            QTransform().scale(sx, 1.0), Qt.FastTransformation if sx < 0.35 else Qt.SmoothTransformation
        )
        self.lbl_setup_char.setPixmap(transformed)
        self.lbl_setup_char.resize(transformed.size())

    def _setup_char_anchor_pos(self) -> QPoint:
        ph = max(self.setup_page.height(), self.height())
        return QPoint(max(10, 22 + (195 - self.lbl_setup_char.width()) // 2), max(10, ph - self.lbl_setup_char.height() - 6))

    def _position_setup_character(self):
        if not self._is_closing and hasattr(self, "lbl_setup_char"):
            self.lbl_setup_char.move(self._setup_char_anchor_pos())
            self.lbl_setup_char.raise_()

    def _play_setup_char_pop(self):
        if self._is_closing or self.stack.currentWidget() is not self.setup_page:
            return
        self._stop_all_animations()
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

    def _trigger_setup_char_flip_to_papa3(self):
        self._set_papa_stage_animated("papa3")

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

    # ------------------------------------------------------------------
    # 5단계 위저드 전환 로직 (1:CAM1 -> 2:Depth -> 3:게이트 -> 4:CAM2 끝점 -> 5:공 5곳 -> 시작)
    # ------------------------------------------------------------------
    @staticmethod
    def _load_pts_npy(path: str) -> list:
        if path and os.path.exists(path):
            try:
                arr = np.load(path)
                pts = arr.tolist()
                if isinstance(pts, list) and len(pts) == 4:
                    return pts
            except Exception:
                pass
        return []

    def _refresh_saved_backups(self):
        self._saved_pts_backup = list(self.pts) if len(getattr(self, "pts", [])) == 4 else self._load_pts_npy(self.corners_path)
        pts2_cur = list(getattr(self, "pts2", []))
        self._saved_pts2_backup = pts2_cur if len(pts2_cur) == 4 else self._load_pts_npy(getattr(self, "corners2_path", ""))
        self._saved_depth_backup = (
            list(self.depth_pts) if len(getattr(self, "depth_pts", [])) == 4 else self._load_pts_npy(self.depth_corners_path)
        )
        if self.floor_mm is None and os.path.exists(self.floor_path):
            try:
                self.floor_mm = np.load(self.floor_path)
            except Exception:
                pass

    def enter_game_setup_page(self):
        if self._is_transitioning:
            return
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()

        self._refresh_saved_backups()
        has_saved_all = (len(self._saved_pts_backup) == 4) and (
            len(self._saved_depth_backup) == 4 or os.path.exists(self.terrain_ply_path)
        )
        self.btn_quick_skip.setVisible(has_saved_all)

        self.pts = []
        self.pts2 = []
        self.depth_pts = []
        self.unlock_gate_positions()

        self.stack.setCurrentWidget(self.setup_page)
        self._is_transitioning = False

        self._enter_wizard_step("cam1_corners")
        QTimer.singleShot(25, self._update_stage_viewport_sizes)
        QTimer.singleShot(30, self._play_setup_char_pop)

    def _quick_load_saved_and_start(self):
        self._refresh_saved_backups()
        if len(getattr(self, "_saved_pts_backup", [])) < 4:
            self._set_papa_dialog(
                "저장된 세팅 없음",
                "이전 경기장 경계(CAM1 4점) 파일을 찾지 못했어요. 먼저 4점을 찍어주세요!",
                praise_mode=False,
            )
            return

        self.pts = list(self._saved_pts_backup)
        np.save(self.corners_path, np.array(self.pts, dtype=np.float32))

        if len(getattr(self, "_saved_pts2_backup", [])) == 4 and hasattr(self, "corners2_path"):
            self.pts2 = list(self._saved_pts2_backup)
            np.save(self.corners2_path, np.array(self.pts2, dtype=np.float32))

        if len(getattr(self, "_saved_depth_backup", [])) == 4:
            self.depth_pts = list(self._saved_depth_backup)
            np.save(self.depth_corners_path, np.array(self.depth_pts, dtype=np.float32))

        if hasattr(self, "_load_cam2_feedback_model"):
            self._load_cam2_feedback_model()

        # 저장된 지형 PLY를 우선 복원해 빈 평지(0mm)로 덮어쓰지 않도록 보호
        if hasattr(self, "_load_saved_terrain_ply"):
            self._load_saved_terrain_ply()

        # 게이트는 enter_game_play_page에서 현재 CAM1 화면을 먼저 새로 스캔하고, 미검출 시에만 파일 폴백 사용
        self.gates_locked = False
        self.gates_pose_mm = {}

        self.enter_game_play_page()

    def _on_wizard_swap_cameras(self):
        if hasattr(self, "_toggle_webcam_swap"):
            self._toggle_webcam_swap()

    def _go_to_cam2_or_ball_step(self):
        self.pts2 = []
        self._enter_wizard_step("cam2_corners")

    def _enter_wizard_step(self, step_name: str):
        self._wizard_step_transitioning = False
        self.setup_wizard_step = step_name
        self.btn_wizard_sub2.hide()
        self.btn_wizard_retry.show()

        if step_name == "cam1_corners":
            self.calib_mode = "webcam"
            self._update_step_badges(0)
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 찍기")
            if len(self.pts) >= 4:
                self._set_papa_stage_animated("papa3")
                self._set_papa_dialog("STEP 1 · 경기장 경계 완료!", "잘했어요! [확정!] 버튼을 눌러 다음 단계로 넘어가세요!", praise_mode=True)
                self._style_confirm_button(True, "확정!")
            else:
                self._set_papa_dialog(
                    "STEP 1 · 메인 카메라(CAM1) 경기장 경계 찍기",
                    f"경기장 경계를 왼쪽 상단부터 시계방향으로 4점을 찍으세요! (현재 {len(self.pts)}/4점)",
                    praise_mode=False,
                )
                self._style_confirm_button(False, "확정!")

        elif step_name == "depth_corners":
            self.calib_mode = "depth"
            self._update_step_badges(1)
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 찍기")
            self.btn_wizard_sub2.setText("빈 바닥 영점")
            self.btn_wizard_sub2.show()
            self._render_setup_preview()
            if hasattr(self, "_on_terrain_scan_pose_requested"):
                self._on_terrain_scan_pose_requested()

            if len(self.depth_pts) >= 4:
                self._set_papa_dialog(
                    "STEP 2 · 뎁스 4점 완료",
                    "4점을 다 찍었어요! [지형 확정!] 버튼을 눌러 지형을 스캔하세요!",
                    praise_mode=False,
                )
                self._style_confirm_button(True, "지형 확정!")
            else:
                self._set_papa_dialog(
                    "STEP 2 · 뎁스 화면 경기장 경계 찍기",
                    f"뎁스 화면에서도 경기장 경계를 왼쪽 상단부터 시계방향으로 4점을 찍으세요! (현재 {len(self.depth_pts)}/4점)",
                    praise_mode=False,
                )
                self._style_confirm_button(False, "지형 확정!")

        elif step_name == "terrain_verify":
            self.calib_mode = "depth"
            self._update_step_badges(1)
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 스캔")
            self.btn_wizard_sub2.setText("빈 바닥 영점")
            self.btn_wizard_sub2.show()
            self._set_papa_dialog(
                "STEP 2 · 지형 뷰어 확인",
                "지형이 잘 찍혔나요? goalstick을 제외하고 아무것도 있으면 안 돼요!",
                praise_mode=False,
            )
            self._style_confirm_button(True, "확정!")

        elif step_name == "gates":
            self.calib_mode = "webcam"
            self._update_step_badges(2)
            self._gates_praised = False
            self.unlock_gate_positions()
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 찾기")
            self._set_papa_dialog(
                "STEP 3 · 게이트 기물 배치",
                "게이트 기물을 놓으세요! 빨강(1번)·주황(2번)·파랑(3번) 게이트를 올려주세요!",
                praise_mode=False,
            )
            self._style_confirm_button(False, "확정!")

        elif step_name == "cam2_corners":
            self.calib_mode = "webcam"
            self._update_step_badges(3)
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 찍기")

            _, _, _, _, real2, _ = self.get_logical_cam_streams()
            has_prev_pts2 = len(getattr(self, "_saved_pts2_backup", [])) == 4

            if not real2:
                self.btn_wizard_sub2.setText("보조캠 건너뛰기")
                self.btn_wizard_sub2.show()
                self._set_papa_dialog(
                    "STEP 4 · 보조(CAM2) 카메라 연결 확인",
                    "보조 카메라 신호를 찾고 있어요! 화면을 클릭해 재탐색하거나 [보조캠 건너뛰기]를 누르세요.",
                    praise_mode=False,
                )
                self._style_confirm_button(False, "확정!")
            else:
                if has_prev_pts2 and len(self.pts2) < 4:
                    self.btn_wizard_sub2.setText("이전 끝점 유지")
                    self.btn_wizard_sub2.show()

                if len(self.pts2) >= 4:
                    self._set_papa_stage_animated("papa3")
                    self.btn_wizard_sub2.hide()
                    self._set_papa_dialog(
                        "STEP 4 · 보조(CAM2) 끝점 맞추기 완료!",
                        "굿! 보조 카메라의 끝점이 아주 잘 맞춰졌어요! [확정!] 버튼을 눌러주세요!",
                        praise_mode=True,
                    )
                    self._style_confirm_button(True, "확정!")
                else:
                    self._set_papa_dialog(
                        "STEP 4 · 보조(CAM2) 카메라 끝점 맞추기",
                        f"보조 카메라의 끝점을 맞추세요! 경기장 네 모서리를 시계방향으로 4점 찍어주세요! ({len(self.pts2)}/4점)",
                        praise_mode=False,
                    )
                    self._style_confirm_button(False, "확정!")

        elif step_name == "ball_5pts":
            self.calib_mode = "webcam"
            self._update_step_badges(4)
            self.ball_calib_idx = 0
            if hasattr(self, "_reset_cam2_feedback_points"):
                self._reset_cam2_feedback_points()
            self.btn_wizard_retry.setText("처음 위치부터")
            self._update_ball_5pt_prompt()

        self._update_stage_viewport_sizes()

    def _update_ball_5pt_prompt(self):
        if self.ball_calib_idx < len(self.BALL_5PT_TARGETS):
            pos_name, _, msg = self.BALL_5PT_TARGETS[self.ball_calib_idx]
            self._set_papa_stage_animated("papa2")
            self._set_papa_dialog(
                f"STEP 5 · 공 위치 확인 ({self.ball_calib_idx + 1}/5 — {pos_name})",
                msg,
                praise_mode=False,
            )
            self._style_confirm_button(False, "확인!")
        else:
            self._set_papa_stage_animated("papa3")
            self._set_papa_dialog(
                "STEP 5 · 5곳 확인 완료!",
                "굿! 잘했어요! 모든 준비가 끝났어요! 이제 시작할 위치에 공을 놓고 [⛳ 게임 시작!]을 눌러주세요!",
                praise_mode=True,
            )
            self._style_confirm_button(True, "⛳ 게임 시작!", is_start=True)

    def sync_wizard_live_state(self):
        if self._wizard_step_transitioning:
            return

        if self.setup_wizard_step == "gates":
            cnt = len(self.gates_pose_mm)
            if cnt >= 3:
                if not self._gates_praised:
                    self._gates_praised = True
                    self._set_papa_stage_animated("papa3")
                self.btn_wizard_sub2.hide()
                self._set_papa_dialog(
                    "STEP 3 · 게이트 3/3개 인식 완료!",
                    "잘했어요! 게이트 기물이 모두 확인됐어요. [확정!] 버튼을 눌러주세요!",
                    praise_mode=True,
                )
                self._style_confirm_button(True, "확정!")
            else:
                if self._gates_praised:
                    self._gates_praised = False
                    self._set_papa_stage_animated("papa2")
                self._set_papa_dialog(
                    f"STEP 3 · 게이트 기물을 놓으세요! ({cnt}/3개 인식 중)",
                    f"게이트 기물을 놓으세요! 빨강(1)·주황(2)·파랑(3) 게이트를 찾고 있어요. ({cnt}/3개)",
                    praise_mode=False,
                )
                if cnt >= 1:
                    self.btn_wizard_sub2.setText(f"{cnt}개만 확정")
                    self.btn_wizard_sub2.show()
                else:
                    self.btn_wizard_sub2.hide()
                self._style_confirm_button(False, "확정!")

        elif self.setup_wizard_step == "cam2_corners":
            _, _, _, _, real2, _ = self.get_logical_cam_streams()
            if real2 and self.btn_wizard_sub2.text() == "보조캠 건너뛰기":
                self._enter_wizard_step("cam2_corners")

        elif self.setup_wizard_step == "ball_5pts":
            if self.ball_calib_idx < len(self.BALL_5PT_TARGETS):
                _, _, _, _, real2, _ = self.get_logical_cam_streams()
                cam2_ready = real2 and len(getattr(self, "pts2", [])) == 4
                ball_ok = (self.ball_found and self.ball2_found) if cam2_ready else self.ball_found
                pos_name, _, base_msg = self.BALL_5PT_TARGETS[self.ball_calib_idx]
                if ball_ok:
                    self._set_papa_dialog(
                        f"STEP 5 · 공 인식 완료! ({self.ball_calib_idx + 1}/5 — {pos_name})",
                        f"{base_msg}  (🟢 공이 잡혔어요! [확인!]을 눌러주세요!)",
                        praise_mode=False,
                    )
                    self._style_confirm_button(True, "확인!")
                else:
                    wait_hint = " (양쪽 카메라에 공이 보이게 놓아주세요)" if cam2_ready else ""
                    self._set_papa_dialog(
                        f"STEP 5 · 공 위치 확인 ({self.ball_calib_idx + 1}/5 — {pos_name})",
                        f"{base_msg}{wait_hint}",
                        praise_mode=False,
                    )
                    self._style_confirm_button(False, "확인!")

    def _celebrate_and_advance(self, praise_text: str, next_step: str, delay_ms: int = 850):
        self._wizard_step_transitioning = True
        self._set_papa_stage_animated("papa3")
        self._set_papa_dialog("굿! 잘했어요!", praise_text, praise_mode=True)
        self._style_confirm_button(False, "굿! →")

        def _go():
            if not self._is_closing and self.stack.currentWidget() is self.setup_page:
                self._enter_wizard_step(next_step)

        QTimer.singleShot(delay_ms, _go)

    def _on_wizard_confirm_clicked(self):
        if self._wizard_step_transitioning:
            return

        step = self.setup_wizard_step

        if step == "cam1_corners":
            if len(self.pts) < 4:
                return
            self._enter_wizard_step("depth_corners")

        elif step == "depth_corners":
            if len(self.depth_pts) < 4:
                return
            self._run_terrain_extraction(show_in_setup=True)
            self._enter_wizard_step("terrain_verify")

        elif step == "terrain_verify":
            if not self.terrain_ready:
                self._run_terrain_extraction(show_in_setup=True)
            self._celebrate_and_advance("잘했어요! 지형이 아주 깔끔하게 확정됐어요!", "gates", delay_ms=900)

        elif step == "gates":
            if not self.gates_pose_mm:
                return
            self._lock_current_gates()
            self._update_gate_lock_ui(locked=True)
            self._play_scene_built = False
            self._render_setup_preview()
            self._go_to_cam2_or_ball_step()

        elif step == "cam2_corners":
            if len(getattr(self, "pts2", [])) < 4:
                return
            self._enter_wizard_step("ball_5pts")

        elif step == "ball_5pts":
            if self.ball_calib_idx < len(self.BALL_5PT_TARGETS):
                if not self.ball_found:
                    return
                if hasattr(self, "_capture_cam1_to_cam2_feedback_point"):
                    self._capture_cam1_to_cam2_feedback_point(allow_overwrite=False)
                self.ball_calib_idx += 1
                self._update_ball_5pt_prompt()
            else:
                self.enter_game_play_page()

    def _on_wizard_retry_clicked(self):
        if self._wizard_step_transitioning:
            return
        step = self.setup_wizard_step
        if step == "cam1_corners":
            self.pts = []
            if os.path.exists(self.corners_path):
                try:
                    os.remove(self.corners_path)
                except Exception:
                    pass
            self._enter_wizard_step("cam1_corners")

        elif step in ("depth_corners", "terrain_verify"):
            self.depth_pts = []
            if os.path.exists(self.depth_corners_path):
                try:
                    os.remove(self.depth_corners_path)
                except Exception:
                    pass
            self._enter_wizard_step("depth_corners")

        elif step == "gates":
            self.gates_pose_mm = {}
            self.unlock_gate_positions()
            self._enter_wizard_step("gates")

        elif step == "cam2_corners":
            if hasattr(self, "_reset_cam2_corners"):
                self._reset_cam2_corners()
            else:
                self.pts2 = []
            self._enter_wizard_step("cam2_corners")

        elif step == "ball_5pts":
            self._enter_wizard_step("ball_5pts")

    def _on_wizard_sub2_clicked(self):
        if self._wizard_step_transitioning:
            return
        if self.setup_wizard_step in ("depth_corners", "terrain_verify"):
            if len(self.depth_pts) == 4 and self.latest_warped_depth is not None:
                self.save_floor_zero()
                self._run_terrain_extraction(show_in_setup=True)
                self._set_papa_dialog(
                    "STEP 2 · 바닥 영점 저장 완료",
                    "빈 바닥 영점을 새로 맞췄어요! 지형이 잘 찍혔나요? goalstick을 제외하고 아무것도 있으면 안 돼요!",
                    praise_mode=False,
                )
                if self.setup_wizard_step == "depth_corners":
                    self._enter_wizard_step("terrain_verify")
            else:
                self._set_papa_dialog(
                    "STEP 2 · 안내",
                    "먼저 뎁스 화면에서 경기장 경계 4점을 모두 찍어주세요!",
                    praise_mode=False,
                )

        elif self.setup_wizard_step == "gates" and self.gates_pose_mm:
            self._lock_current_gates()
            self._update_gate_lock_ui(locked=True)
            self._play_scene_built = False
            self._render_setup_preview()
            self._celebrate_and_advance("잘했어요! 게이트 위치를 확정했어요!", "cam2_corners", delay_ms=850)

        elif self.setup_wizard_step == "cam2_corners":
            _, _, _, _, real2, _ = self.get_logical_cam_streams()
            if not real2:
                self._enter_wizard_step("ball_5pts")
            elif len(getattr(self, "_saved_pts2_backup", [])) == 4:
                self.pts2 = list(self._saved_pts2_backup)
                np.save(self.corners2_path, np.array(self.pts2, dtype=np.float32))
                self._celebrate_and_advance("굿! 이전에 맞춰둔 보조 카메라 끝점을 그대로 적용했어요!", "ball_5pts", delay_ms=800)

    # ------------------------------------------------------------------
    # 카메라 화면 클릭 & 프리뷰 렌더링
    # ------------------------------------------------------------------
    def _on_setup_cam_click(self, event):
        if self._wizard_step_transitioning:
            return

        if event.button() == Qt.RightButton:
            self._on_wizard_retry_clicked()
            return

        if event.button() != Qt.LeftButton:
            return

        lbl_w = max(1, self.lbl_setup_cam.width())
        lbl_h = max(1, self.lbl_setup_cam.height())
        mx, my = event.pos().x(), event.pos().y()

        if self.setup_wizard_step == "cam1_corners":
            if len(self.pts) >= 4:
                return
            bgr1, _, _, _, _, _ = self.get_logical_cam_streams()
            h1, w1 = bgr1.shape[:2]
            self.pts.append([float(mx * (w1 / lbl_w)), float(my * (h1 / lbl_h))])
            if len(self.pts) < 4:
                self._set_papa_dialog(
                    "STEP 1 · 메인 카메라(CAM1) 경기장 경계 찍기",
                    f"경기장 경계를 왼쪽 상단부터 시계방향으로 4점을 찍으세요! (현재 {len(self.pts)}/4점)",
                    praise_mode=False,
                )
            else:
                np.save(self.corners_path, np.array(self.pts, dtype=np.float32))
                self._set_papa_stage_animated("papa3")
                self._set_papa_dialog(
                    "STEP 1 · 4점 찍기 완료!",
                    "잘했어요! 이제 오른쪽 아래 초록색 [확정!] 버튼을 눌러주세요!",
                    praise_mode=True,
                )
                self._style_confirm_button(True, "확정!")

        elif self.setup_wizard_step == "cam2_corners":
            if len(self.pts2) >= 4:
                return
            _, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
            if not real2 or bgr2 is None:
                if hasattr(self, "cam2") and self.cam2 is not None:
                    self.cam2.force_rescan()
                return
            h2, w2 = bgr2.shape[:2]
            self.pts2.append([float(mx * (w2 / lbl_w)), float(my * (h2 / lbl_h))])
            if len(self.pts2) < 4:
                self._set_papa_dialog(
                    "STEP 4 · 보조(CAM2) 카메라 끝점 맞추기",
                    f"보조 카메라의 끝점을 맞추세요! 시계방향으로 4점을 찍어주세요! (현재 {len(self.pts2)}/4점)",
                    praise_mode=False,
                )
            else:
                np.save(self.corners2_path, np.array(self.pts2, dtype=np.float32))
                self.btn_wizard_sub2.hide()
                self._set_papa_stage_animated("papa3")
                self._set_papa_dialog(
                    "STEP 4 · 보조 카메라 끝점 완료!",
                    "굿! 보조 카메라의 끝점이 완벽하게 맞춰졌어요! [확정!] 버튼을 눌러 공 위치 확인으로 넘어가세요!",
                    praise_mode=True,
                )
                self._style_confirm_button(True, "확정!")

        elif self.setup_wizard_step == "depth_corners":
            if len(self.depth_pts) >= 4:
                return
            ref_d = self.cam.latest_depth if self.cam.latest_depth is not None else self._dummy_depth
            dh, dw = ref_d.shape[:2]
            self.depth_pts.append([float(mx * (dw / lbl_w)), float(my * (dh / lbl_h))])
            if len(self.depth_pts) < 4:
                self._set_papa_dialog(
                    "STEP 2 · 뎁스 화면 경기장 경계 찍기",
                    f"뎁스 화면에서도 경기장 경계를 왼쪽 상단부터 시계방향으로 4점을 찍으세요! (현재 {len(self.depth_pts)}/4점)",
                    praise_mode=False,
                )
            else:
                np.save(self.depth_corners_path, np.array(self.depth_pts, dtype=np.float32))
                self._set_papa_dialog(
                    "STEP 2 · 뎁스 4점 완료!",
                    "4점을 다 찍었어요! 오른쪽 아래 [지형 확정!] 버튼을 눌러 지형을 확인해 보세요!",
                    praise_mode=False,
                )
                self._style_confirm_button(True, "지형 확정!")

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
        if self.setup_wizard_step in ("gates", "cam2_corners", "ball_5pts") or self.gates_locked:
            for gid, (gx, gy, yaw_deg) in pose_source.items():
                gz = self._surface_z_mm(gx, gy)
                if gid in self._gate_asset_meshes:
                    gate_obj = self._gate_asset_meshes[gid].copy()
                    gate_obj.rotate_z(yaw_deg, inplace=True)
                    gate_obj.translate((gx, gy, gz), inplace=True)
                    s_col = "RGBA" if "RGBA" in gate_obj.point_data else "RGB"
                    self.setup_plotter.add_mesh(
                        gate_obj, scalars=s_col, rgb=True, smooth_shading=True, specular=0.45, specular_power=25
                    )
            px_mm, py_mm = self.locked_pole_xy_mm if self.gates_locked else self.goal_pole_xy_mm
            self._add_pole_to_plotter(self.setup_plotter, px_mm, py_mm)

        self._set_tilted_top_camera(
            self.setup_plotter, yaw_offset_deg=self._iso_swing_amp_deg * float(np.sin(self._swing_phase))
        )
        self.setup_plotter.render()
        self._reposition_overlays()