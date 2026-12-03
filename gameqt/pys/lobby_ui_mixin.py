#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시작 로비 화면, 인트로 애니메이션, 3D 실시간 고정 뷰어 캐릭터 선택창(Idle & 점프 모션), 배경음/효과음 증폭 모듈"""

import json
import os
import subprocess
import threading
import time
import wave
import cv2
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from PyQt5.QtCore import (
    Qt, QEvent, QTimer, QPoint, QRectF, QSize, QEasingCurve, QPropertyAnimation,
    QParallelAnimationGroup, QSequentialAnimationGroup,
)
from PyQt5.QtGui import (
    QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
)
from PyQt5.QtWidgets import (
    QWidget, QPushButton, QLabel, QDialog, QVBoxLayout, QHBoxLayout, QFrame, QCheckBox
)

from camera_dialogs import SettingsDialog
from papa64_rig import Papa64CharacterRig
from boss_lee_rig import BossLeeCharacterRig


class CharacterPreviewRig:
    """캐릭터 선택창 전용 3D 프리뷰 리그 (평상시 숨쉬기 Idle -> 선택 시 신나게 폴짝폴짝 점프)"""

    def __init__(self, plys_dir: str, char_key: str, wear_glasses: bool = True):
        self.char_key = char_key
        self.wear_glasses = bool(wear_glasses)
        self.phase = 0.0
        self.jump_phase = 0.0
        self.selected = False
        self.actors = {}
        self.meshes = {}
        self._ped_rim_actor = None

        if char_key == "lee":
            BossLeeCharacterRig(plys_dir, scale=1.0, wear_glasses=wear_glasses).ensure_assets()
            parts = ("torso", "head", "glasses", "arm_l", "arm_r_palm", "leg_l", "leg_r")
            prefix = "lgy"
        else:
            Papa64CharacterRig(plys_dir, scale=1.0).ensure_assets()
            parts = ("torso", "head", "arm_l", "arm_r", "leg_l", "leg_r")
            prefix = "papa64"

        for p in parts:
            ply_path = os.path.join(plys_dir, f"{prefix}_{p}.ply")
            if os.path.exists(ply_path):
                self.meshes[p] = pv.read(ply_path)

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

    def add_to_plotter(self, plotter: QtInteractor):
        ped_top = pv.Cylinder(center=(0.0, 0.0, -0.9), direction=(0, 0, 1), radius=14.5, height=1.8, resolution=40)
        ped_rim = pv.Disc(center=(0.0, 0.0, 0.02), inner=13.2, outer=14.8, normal=(0, 0, 1), c_res=40)
        plotter.add_mesh(ped_top, color="#cbd5e1", smooth_shading=True, specular=0.25, render=False)
        self._ped_rim_actor = plotter.add_mesh(ped_rim, color="#94a3b8", lighting=False, render=False)

        self.actors = {}
        is_lee = self.char_key == "lee"
        for p, mesh in self.meshes.items():
            if p == "glasses":
                act = plotter.add_mesh(
                    mesh, scalars="RGBA", rgba=True, smooth_shading=True, specular=0.55, specular_power=36, render=False
                )
                act.SetVisibility(self.wear_glasses)
                self.actors[p] = act
            else:
                s_col = "RGBA" if "RGBA" in mesh.point_data else "RGB"
                self.actors[p] = plotter.add_mesh(
                    mesh,
                    scalars=s_col,
                    rgb=True,
                    smooth_shading=is_lee,
                    specular=0.30 if is_lee else 0.18,
                    specular_power=26,
                    render=False,
                )
        self.apply_pose()

    def set_selected(self, sel: bool):
        if bool(sel) and not self.selected:
            self.jump_phase = 0.0
        self.selected = bool(sel)
        if self._ped_rim_actor is not None:
            try:
                col = (0.14, 0.39, 0.92) if self.selected else (0.58, 0.64, 0.72)
                self._ped_rim_actor.GetProperty().SetColor(*col)
            except Exception:
                pass
        self.apply_pose()

    def set_glasses_visible(self, wear: bool):
        self.wear_glasses = bool(wear)
        if "glasses" in self.actors:
            self.actors["glasses"].SetVisibility(self.wear_glasses)

    def step(self, dt: float = 0.035):
        self.phase += dt * 3.0
        if self.selected:
            self.jump_phase += dt * 7.2
        self.apply_pose()

    def apply_pose(self):
        if not self.actors:
            return

        r_key = "arm_r_palm" if self.char_key == "lee" else "arm_r"

        if not self.selected:
            s = float(np.sin(self.phase))
            hip_z = 11.4 + 0.25 * s
            yaw = 4.0 * float(np.sin(self.phase * 0.5))
            trx, try_, trz = 0.0, 0.0, 0.0
            hrx, hry, hrz = 2.0 * s, (-3.0 if self.char_key == "lee" else 0.0), -yaw * 0.5
            sh_dz = 0.22 * max(0.0, s)

            if self.char_key == "lee":
                ar_rot = (26.0 + 3.0 * s, 0.0, -14.0)
                al_rot = (-6.0, 10.0, 8.0)
            else:
                ar_rot = (18.0 + 2.5 * s, 0.0, -8.0)
                al_rot = (-6.0, 8.0, 8.0)

            ll_rot = (0.0, -2.5, 0.0)
            lr_rot = (0.0, 2.5, 0.0)
        else:
            s_raw = float(np.sin(self.jump_phase))
            air = max(0.0, s_raw)
            crouch = max(0.0, -s_raw) * 0.35

            jump_h = 7.2 * (air ** 0.82) - 1.1 * crouch
            hip_z = 11.4 + jump_h
            yaw = 9.0 * float(np.sin(self.jump_phase * 0.5))
            trx = 5.0 * air - 4.0 * crouch
            try_ = 3.5 * float(np.cos(self.jump_phase * 0.5))
            trz = 0.0
            hrx = -6.0 * air + 3.0 * crouch
            hry = 0.0
            hrz = 0.0
            sh_dz = 0.7 * air

            if self.char_key == "lee":
                ar_rot = (58.0 + 42.0 * air, 0.0, -22.0 - 14.0 * air)
                al_rot = (45.0 + 55.0 * air, 18.0, 18.0)
            else:
                ar_rot = (48.0 + 42.0 * air, 0.0, -16.0)
                al_rot = (55.0 + 60.0 * air, 20.0, 18.0)

            ll_rot = (18.0 * air - 10.0 * crouch, -6.0 - 5.0 * air, 0.0)
            lr_rot = (-14.0 * air - 10.0 * crouch, 6.0 + 5.0 * air, 0.0)

        M_root = self._mat4(0.0, 0.0, 0.0, 0.0, 0.0, yaw)
        M_pelvis = M_root @ self._mat4(0.0, 0.0, hip_z)
        M_torso = M_pelvis @ self._mat4(0.0, 0.0, 0.0, trx, try_, trz)
        M_head = M_torso @ self._mat4(0.0, 0.0, 14.8 + 0.4 * sh_dz, hrx, hry, hrz)

        mats = {
            "torso": M_torso,
            "head": M_head,
            "glasses": M_head,
            "arm_l": M_torso @ self._mat4(-5.85, 1.5, 10.8 + sh_dz, *al_rot),
            r_key: M_torso @ self._mat4(5.75, 1.9, 10.6 + sh_dz, *ar_rot),
            "leg_l": M_pelvis @ self._mat4(-3.5, 0.0, 0.0, *ll_rot),
            "leg_r": M_pelvis @ self._mat4(3.5, 0.0, 0.0, *lr_rot),
        }
        for p, act in self.actors.items():
            if p in mats:
                act.user_matrix = mats[p]


class CharacterSelectDialog(QDialog):
    """고정된 3D 뷰어로 Idle 대기하다가 선택하면 폴짝폴짝 뛰는 캐릭터 선택 다이얼로그"""

    def __init__(self, plys_dir: str, current_char: str = "kim", wear_glasses: bool = True, parent=None):
        super().__init__(parent)
        self.setWindowTitle("플레이 캐릭터 선택")
        self.setModal(True)
        self.setFixedSize(580, 445)
        self.plys_dir = plys_dir
        self.selected_char = current_char if current_char in ("kim", "lee") else "kim"
        self.wear_glasses = bool(wear_glasses)

        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLabel#dlg_title { color: #0f172a; font-size: 20px; font-weight: bold; }
            QCheckBox { color: #1e293b; font-size: 13px; font-weight: bold; spacing: 6px; }
            QPushButton#btn_ok {
                background-color: #16a34a; color: #ffffff; border: none;
                border-radius: 8px; font-size: 15px; font-weight: bold; padding: 9px 22px;
            }
            QPushButton#btn_ok:hover { background-color: #15803d; }
            QPushButton#btn_cancel {
                background-color: #e2e8f0; color: #334155; border: none;
                border-radius: 8px; font-size: 14px; font-weight: bold; padding: 9px 18px;
            }
            QPushButton#btn_cancel:hover { background-color: #cbd5e1; }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        lbl_title = QLabel("누구로 플레이하시겠습니까?")
        lbl_title.setObjectName("dlg_title")
        lbl_title.setAlignment(Qt.AlignCenter)
        root.addWidget(lbl_title)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)

        self.card_kim, self.plotter_kim, self.lbl_name_kim = self._create_viewer_card("kim", "김사장")
        self.card_lee, self.plotter_lee, self.lbl_name_lee = self._create_viewer_card("lee", "이경영")

        cards_row.addWidget(self.card_kim, stretch=1)
        cards_row.addWidget(self.card_lee, stretch=1)
        root.addLayout(cards_row, stretch=1)

        self.rig_kim = CharacterPreviewRig(self.plys_dir, "kim", wear_glasses=False)
        self.rig_lee = CharacterPreviewRig(self.plys_dir, "lee", wear_glasses=self.wear_glasses)
        self.rig_kim.add_to_plotter(self.plotter_kim)
        self.rig_lee.add_to_plotter(self.plotter_lee)
        self._lock_preview_camera(self.plotter_kim)
        self._lock_preview_camera(self.plotter_lee)

        self.chk_glasses = QCheckBox("뿔테 안경 착용 (이경영 전용)")
        self.chk_glasses.setChecked(self.wear_glasses)
        self.chk_glasses.setCursor(Qt.PointingHandCursor)
        self.chk_glasses.toggled.connect(self._on_glasses_toggled)
        root.addWidget(self.chk_glasses, alignment=Qt.AlignCenter)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("취소")
        btn_cancel.setObjectName("btn_cancel")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("적용하기")
        btn_ok.setObjectName("btn_ok")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        root.addLayout(btn_row)

        self._pick(self.selected_char)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(35)
        self._anim_timer.timeout.connect(self._on_anim_tick)
        self._anim_timer.start()

    def _create_viewer_card(self, key: str, title_str: str):
        card = QFrame(self)
        card.setCursor(Qt.PointingHandCursor)
        vlay = QVBoxLayout(card)
        vlay.setContentsMargins(8, 8, 8, 10)
        vlay.setSpacing(6)

        plotter = QtInteractor(card)
        plotter.set_background("#e0f2fe", top="#bae6fd")
        plotter.interactor.setCursor(Qt.PointingHandCursor)

        try:
            iren = plotter.iren.interactor
            iren.SetInteractorStyle(None)
        except Exception:
            pass
        plotter.interactor.installEventFilter(self)
        plotter.interactor.setProperty("char_key", key)
        card.installEventFilter(self)
        card.setProperty("char_key", key)

        lbl_name = QLabel(title_str, card)
        lbl_name.setAlignment(Qt.AlignCenter)
        lbl_name.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        vlay.addWidget(plotter.interactor, stretch=1)
        vlay.addWidget(lbl_name)
        return card, plotter, lbl_name

    @staticmethod
    def _lock_preview_camera(plotter: QtInteractor):
        plotter.camera_position = [
            (16.0, 94.0, 27.0),
            (0.0, 0.0, 20.5),
            (0.0, 0.0, 1.0),
        ]
        try:
            plotter.camera.view_angle = 33.0
        except Exception:
            pass
        plotter.reset_camera_clipping_range()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            c_key = obj.property("char_key")
            if c_key in ("kim", "lee"):
                self._pick(c_key)
                return True
        return super().eventFilter(obj, event)

    def _on_glasses_toggled(self, checked: bool):
        self.wear_glasses = bool(checked)
        self.rig_lee.set_glasses_visible(self.wear_glasses)
        self.plotter_lee.render()

    def _pick(self, key: str):
        self.selected_char = key
        is_kim = key == "kim"

        self.rig_kim.set_selected(is_kim)
        self.rig_lee.set_selected(not is_kim)

        sel_card_css = "QFrame { background-color: #eff6ff; border: 3px solid #2563eb; border-radius: 14px; }"
        unsel_card_css = "QFrame { background-color: #f8fafc; border: 2px solid #cbd5e1; border-radius: 14px; }"
        self.card_kim.setStyleSheet(sel_card_css if is_kim else unsel_card_css)
        self.card_lee.setStyleSheet(sel_card_css if not is_kim else unsel_card_css)

        sel_lbl_css = "color: #1d4ed8; font-size: 16px; font-weight: bold; border: none; background: transparent;"
        unsel_lbl_css = "color: #475569; font-size: 15px; font-weight: bold; border: none; background: transparent;"
        self.lbl_name_kim.setStyleSheet(sel_lbl_css if is_kim else unsel_lbl_css)
        self.lbl_name_lee.setStyleSheet(sel_lbl_css if not is_kim else unsel_lbl_css)

        self.plotter_kim.set_background("#dbeafe" if is_kim else "#f1f5f9", top="#93c5fd" if is_kim else "#e2e8f0")
        self.plotter_lee.set_background("#dbeafe" if not is_kim else "#f1f5f9", top="#93c5fd" if not is_kim else "#e2e8f0")
        self.chk_glasses.setEnabled(not is_kim)

    def _on_anim_tick(self):
        self.rig_kim.step(0.035)
        self.rig_lee.step(0.035)
        self._lock_preview_camera(self.plotter_kim)
        self._lock_preview_camera(self.plotter_lee)
        self.plotter_kim.render()
        self.plotter_lee.render()

    def _cleanup_plotters(self):
        if hasattr(self, "_anim_timer"):
            self._anim_timer.stop()
        for pl in (getattr(self, "plotter_kim", None), getattr(self, "plotter_lee", None)):
            if pl is not None:
                try:
                    pl.close()
                except Exception:
                    pass

    def accept(self):
        self._cleanup_plotters()
        super().accept()

    def reject(self):
        self._cleanup_plotters()
        super().reject()

    def closeEvent(self, event):
        self._cleanup_plotters()
        super().closeEvent(event)

    def result_selection(self):
        return self.selected_char, bool(self.chk_glasses.isChecked())


class AiMatchSetupDialog(QDialog):
    """AI 대결 모드 진입 전 난이도(하/중/상) 및 선공 선택 다이얼로그"""

    DIFFICULTIES = (
        ("EASY", "🐣 하 (입문)", "직선 위주 공략 · 실수 허용 · 마찰 보정 없음"),
        ("NORMAL", "⛳ 중 (일반)", "안전 경로·우회 탐색 · 기본 마찰 보정"),
        ("HARD", "🔥 상 (고수)", "LLM 전술 + 스파크 견제 · 풀 마찰 보정"),
    )
    FIRST_TURNS = (
        ("HUMAN", "🙋 나 먼저 (흰공)"),
        ("AI_BOT", "🤖 AI 먼저 (주황공)"),
        ("RANDOM", "🎲 랜덤"),
    )

    def __init__(self, current_diff: str = "NORMAL", current_first: str = "HUMAN", parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 대결 설정")
        self.setModal(True)
        self.setFixedSize(560, 440)
        self.selected_difficulty = current_diff if current_diff in ("EASY", "NORMAL", "HARD") else "NORMAL"
        self.selected_first_turn = current_first if current_first in ("HUMAN", "AI_BOT", "RANDOM") else "HUMAN"

        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLabel#ai_dlg_title { color: #0f172a; font-size: 20px; font-weight: bold; }
            QLabel#ai_dlg_sub { color: #475569; font-size: 13px; }
            QLabel#sec_lbl { color: #1e293b; font-size: 14px; font-weight: bold; }
            QPushButton#btn_start_ai {
                background-color: #16a34a; color: #ffffff; border: none;
                border-radius: 8px; font-size: 15px; font-weight: bold; padding: 10px 22px;
            }
            QPushButton#btn_start_ai:hover { background-color: #15803d; }
            QPushButton#btn_cancel_ai {
                background-color: #e2e8f0; color: #334155; border: none;
                border-radius: 8px; font-size: 14px; font-weight: bold; padding: 10px 18px;
            }
            QPushButton#btn_cancel_ai:hover { background-color: #cbd5e1; }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        lbl_title = QLabel("🤖 AI 대결 · 2공 교대 경기")
        lbl_title.setObjectName("ai_dlg_title")
        lbl_title.setAlignment(Qt.AlignCenter)
        root.addWidget(lbl_title)

        lbl_sub = QLabel("⚪ 흰공(도전자) vs 🟠 주황공(로키 봇) · 1턴 1타 교대 · 먼저 골스틱 완주 시 승리!")
        lbl_sub.setObjectName("ai_dlg_sub")
        lbl_sub.setAlignment(Qt.AlignCenter)
        root.addWidget(lbl_sub)

        lbl_d = QLabel("1. AI 난이도 선택")
        lbl_d.setObjectName("sec_lbl")
        root.addWidget(lbl_d)

        self._diff_cards = {}
        diff_row = QHBoxLayout()
        diff_row.setSpacing(10)
        for key, title, desc in self.DIFFICULTIES:
            card = QPushButton(f"{title}\n\n{desc}", self)
            card.setCursor(Qt.PointingHandCursor)
            card.setMinimumHeight(112)
            card.clicked.connect(lambda _, k=key: self._pick_difficulty(k))
            self._diff_cards[key] = card
            diff_row.addWidget(card, stretch=1)
        root.addLayout(diff_row)

        lbl_f = QLabel("2. 선공 선택")
        lbl_f.setObjectName("sec_lbl")
        root.addWidget(lbl_f)

        self._first_btns = {}
        first_row = QHBoxLayout()
        first_row.setSpacing(10)
        for key, title in self.FIRST_TURNS:
            btn = QPushButton(title, self)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(44)
            btn.clicked.connect(lambda _, k=key: self._pick_first_turn(k))
            self._first_btns[key] = btn
            first_row.addWidget(btn, stretch=1)
        root.addLayout(first_row)

        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("취소")
        btn_cancel.setObjectName("btn_cancel_ai")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("세팅으로 이동 →")
        btn_ok.setObjectName("btn_start_ai")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        root.addLayout(btn_row)

        self._refresh_styles()

    def _pick_difficulty(self, key: str):
        self.selected_difficulty = key
        self._refresh_styles()

    def _pick_first_turn(self, key: str):
        self.selected_first_turn = key
        self._refresh_styles()

    def _refresh_styles(self):
        for key, btn in self._diff_cards.items():
            sel = key == self.selected_difficulty
            if sel:
                btn.setStyleSheet(
                    "QPushButton { background-color: #eff6ff; color: #1e3a8a; border: 3px solid #2563eb; "
                    "border-radius: 12px; font-size: 13px; font-weight: bold; padding: 10px; text-align: center; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: #f8fafc; color: #475569; border: 2px solid #cbd5e1; "
                    "border-radius: 12px; font-size: 12px; font-weight: bold; padding: 10px; text-align: center; }"
                    "QPushButton:hover { background-color: #f1f5f9; }"
                )
        for key, btn in self._first_btns.items():
            sel = key == self.selected_first_turn
            if sel:
                btn.setStyleSheet(
                    "QPushButton { background-color: #ecfdf5; color: #065f46; border: 2px solid #10b981; "
                    "border-radius: 10px; font-size: 13px; font-weight: bold; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: #f8fafc; color: #475569; border: 1px solid #cbd5e1; "
                    "border-radius: 10px; font-size: 13px; font-weight: bold; }"
                    "QPushButton:hover { background-color: #f1f5f9; }"
                )

    def result_selection(self):
        return self.selected_difficulty, self.selected_first_turn


class MatchResultDialog(QDialog):
    """AI 대결 종료 결과 모달 (다시하기 / 난이도 변경 / 로비)"""

    DIFF_KO = {"EASY": "하 (입문)", "NORMAL": "중 (일반)", "HARD": "상 (고수)"}

    def __init__(
        self,
        human_score: int,
        ai_score: int,
        human_strokes: int,
        ai_strokes: int,
        difficulty: str,
        human_cleared: bool,
        ai_cleared: bool,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("AI 대결 결과")
        self.setModal(True)
        self.setFixedSize(460, 310)
        self.action_choice = "LOBBY"

        if human_cleared and not ai_cleared:
            headline = "🏆 승리! 도전자님이 먼저 완주했습니다!"
            accent = "#16a34a"
        elif ai_cleared and not human_cleared:
            headline = "🤖 아쉽네요! 로키 봇이 먼저 완주했습니다!"
            accent = "#dc2626"
        elif human_score > ai_score:
            headline = "🏆 승리! 도전자님의 점수 우세!"
            accent = "#16a34a"
        elif ai_score > human_score:
            headline = "🤖 패배! 로키 봇이 점수로 앞섰습니다."
            accent = "#dc2626"
        else:
            headline = "🤝 무승부! 박빙의 승부였습니다!"
            accent = "#2563eb"

        self.setStyleSheet("QDialog { background-color: #ffffff; }")
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        lbl_head = QLabel(headline)
        lbl_head.setAlignment(Qt.AlignCenter)
        lbl_head.setWordWrap(True)
        lbl_head.setStyleSheet(f"color: {accent}; font-size: 19px; font-weight: bold;")
        root.addWidget(lbl_head)

        diff_txt = self.DIFF_KO.get(str(difficulty).upper(), str(difficulty))
        lbl_badge = QLabel(f"난이도: {diff_txt}")
        lbl_badge.setAlignment(Qt.AlignCenter)
        lbl_badge.setStyleSheet(
            "background-color: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; "
            "border-radius: 8px; font-size: 12px; font-weight: bold; padding: 4px 10px;"
        )
        root.addWidget(lbl_badge, alignment=Qt.AlignCenter)

        box = QFrame(self)
        box.setStyleSheet("QFrame { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 12px; }")
        blay = QHBoxLayout(box)
        blay.setContentsMargins(16, 14, 16, 14)

        lbl_h = QLabel(f"⚪ 도전자 (흰공)\n{human_score} / 5점 ({human_strokes}타)")
        lbl_h.setAlignment(Qt.AlignCenter)
        lbl_h.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: bold; border: none;")

        lbl_vs = QLabel("VS")
        lbl_vs.setAlignment(Qt.AlignCenter)
        lbl_vs.setStyleSheet("color: #64748b; font-size: 15px; font-weight: bold; border: none;")

        lbl_a = QLabel(f"🟠 로키 봇 (주황공)\n{ai_score} / 5점 ({ai_strokes}타)")
        lbl_a.setAlignment(Qt.AlignCenter)
        lbl_a.setStyleSheet("color: #c2410c; font-size: 14px; font-weight: bold; border: none;")

        blay.addWidget(lbl_h, stretch=1)
        blay.addWidget(lbl_vs)
        blay.addWidget(lbl_a, stretch=1)
        root.addWidget(box)

        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_retry = QPushButton("🔄 다시하기")
        btn_retry.setCursor(Qt.PointingHandCursor)
        btn_retry.setStyleSheet(
            "QPushButton { background-color: #16a34a; color: #ffffff; border: none; border-radius: 8px; "
            "font-size: 13px; font-weight: bold; padding: 9px 14px; }"
            "QPushButton:hover { background-color: #15803d; }"
        )
        btn_retry.clicked.connect(lambda: self._choose("RETRY"))

        btn_diff = QPushButton("🎚 난이도 변경")
        btn_diff.setCursor(Qt.PointingHandCursor)
        btn_diff.setStyleSheet(
            "QPushButton { background-color: #2563eb; color: #ffffff; border: none; border-radius: 8px; "
            "font-size: 13px; font-weight: bold; padding: 9px 14px; }"
            "QPushButton:hover { background-color: #1d4ed8; }"
        )
        btn_diff.clicked.connect(lambda: self._choose("CHANGE_DIFF"))

        btn_lobby = QPushButton("🏠 로비로")
        btn_lobby.setCursor(Qt.PointingHandCursor)
        btn_lobby.setStyleSheet(
            "QPushButton { background-color: #e2e8f0; color: #334155; border: none; border-radius: 8px; "
            "font-size: 13px; font-weight: bold; padding: 9px 14px; }"
            "QPushButton:hover { background-color: #cbd5e1; }"
        )
        btn_lobby.clicked.connect(lambda: self._choose("LOBBY"))

        btn_row.addWidget(btn_retry, stretch=1)
        btn_row.addWidget(btn_diff, stretch=1)
        btn_row.addWidget(btn_lobby, stretch=1)
        root.addLayout(btn_row)

    def _choose(self, action: str):
        self.action_choice = action
        self.accept()


class LobbyUiMixin:
    SFX_BOOST_PRESETS = {
        "mymood.wav": (1.0, 2.0),
        "youngcha.wav": (1.3, 1.0),
    }

    def _load_user_settings(self):
        if not hasattr(self, "selected_character"):
            self.selected_character = "kim"
        if not hasattr(self, "lee_wear_glasses"):
            self.lee_wear_glasses = True
        if not hasattr(self, "cam_brightness"):
            self.cam_brightness = 128
        if not hasattr(self, "cam_auto_exposure"):
            self.cam_auto_exposure = True
        if not hasattr(self, "cam_exposure"):
            self.cam_exposure = 156
        if not hasattr(self, "ai_difficulty"):
            self.ai_difficulty = "NORMAL"
        if not hasattr(self, "ai_first_turn"):
            self.ai_first_turn = "HUMAN"
        if not hasattr(self, "cam2_debug_enabled"):
            self.cam2_debug_enabled = False

        if not os.path.exists(self.settings_path):
            return
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            res = str(data.get("resolution", "1280x720"))
            if res in ("1280x720", "1600x900", "1920x1080"):
                self.res_text = res
            self.music_volume = int(np.clip(int(data.get("volume", 70)), 0, 100))
            ch = str(data.get("character", "kim"))
            self.selected_character = "lee" if ch == "lee" else "kim"
            self.lee_wear_glasses = bool(data.get("lee_wear_glasses", True))
            self.cam_brightness = int(np.clip(int(data.get("cam_brightness", 128)), 0, 255))
            self.cam_auto_exposure = bool(data.get("cam_auto_exposure", True))
            self.cam_exposure = int(np.clip(int(data.get("cam_exposure", 156)), 10, 500))
            diff = str(data.get("ai_difficulty", "NORMAL")).upper()
            self.ai_difficulty = diff if diff in ("EASY", "NORMAL", "HARD") else "NORMAL"
            ft = str(data.get("ai_first_turn", "HUMAN")).upper()
            self.ai_first_turn = ft if ft in ("HUMAN", "AI_BOT", "RANDOM") else "HUMAN"
            self.cam2_debug_enabled = bool(data.get("cam2_debug_enabled", False))
        except Exception:
            pass

    def _current_cam_settings(self) -> dict:
        return {
            "brightness": int(np.clip(int(getattr(self, "cam_brightness", 128)), 0, 255)),
            "auto_exposure": bool(getattr(self, "cam_auto_exposure", True)),
            "exposure": int(np.clip(int(getattr(self, "cam_exposure", 156)), 10, 500)),
        }

    def _apply_cam_settings(self, cam_cfg: dict):
        if not isinstance(cam_cfg, dict):
            return
        for cam_obj in (getattr(self, "cam", None), getattr(self, "cam2", None)):
            if cam_obj is not None and hasattr(cam_obj, "apply_camera_settings"):
                cam_obj.apply_camera_settings(cam_cfg)

    def _save_user_settings(self):
        try:
            payload = {
                "resolution": self.res_text,
                "volume": self.music_volume,
                "character": getattr(self, "selected_character", "kim"),
                "lee_wear_glasses": bool(getattr(self, "lee_wear_glasses", True)),
                "cam_brightness": int(getattr(self, "cam_brightness", 128)),
                "cam_auto_exposure": bool(getattr(self, "cam_auto_exposure", True)),
                "cam_exposure": int(getattr(self, "cam_exposure", 156)),
                "ai_difficulty": getattr(self, "ai_difficulty", "NORMAL"),
                "ai_first_turn": getattr(self, "ai_first_turn", "HUMAN"),
                "cam2_debug_enabled": bool(getattr(self, "cam2_debug_enabled", False)),
            }
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    @staticmethod
    def _make_char_swap_icon(images_dir: str, size_px: int = 28) -> QIcon:
        for fname in ("char_swap.png", "swap_char.png", "character_swap.png"):
            cand = os.path.join(images_dir, fname)
            if os.path.exists(cand):
                return QIcon(cand)

        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        col = QColor("#111827")
        p.setPen(Qt.NoPen)
        p.setBrush(col)

        p.drawEllipse(QRectF(10.0, 5.0, 14.0, 14.0))
        path_p1 = QPainterPath()
        path_p1.moveTo(5.0, 33.0)
        path_p1.quadTo(5.0, 21.0, 17.0, 21.0)
        path_p1.quadTo(29.0, 21.0, 29.0, 33.0)
        path_p1.closeSubpath()
        p.drawPath(path_p1)

        p.drawEllipse(QRectF(40.0, 31.0, 14.0, 14.0))
        path_p2 = QPainterPath()
        path_p2.moveTo(35.0, 59.0)
        path_p2.quadTo(35.0, 47.0, 47.0, 47.0)
        path_p2.quadTo(59.0, 47.0, 59.0, 59.0)
        path_p2.closeSubpath()
        p.drawPath(path_p2)

        pen = QPen(col, 5.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path_a1 = QPainterPath()
        path_a1.moveTo(51.0, 24.0)
        path_a1.lineTo(51.0, 13.0)
        path_a1.lineTo(35.0, 13.0)
        p.drawPath(path_a1)

        path_a2 = QPainterPath()
        path_a2.moveTo(13.0, 40.0)
        path_a2.lineTo(13.0, 51.0)
        path_a2.lineTo(29.0, 51.0)
        p.drawPath(path_a2)

        p.setPen(Qt.NoPen)
        p.setBrush(col)
        head1 = QPolygonF([QPoint(27, 13), QPoint(37, 6), QPoint(37, 20)])
        head2 = QPolygonF([QPoint(37, 51), QPoint(27, 44), QPoint(27, 58)])
        p.drawPolygon(head1)
        p.drawPolygon(head2)
        p.end()

        return QIcon(pm.scaled(size_px, size_px, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _stop_sfx_proc(self):
        s_proc = getattr(self, "_sfx_proc", None)
        self._sfx_proc = None
        if s_proc is not None and s_proc.poll() is None:
            try:
                s_proc.terminate()
            except Exception:
                try:
                    s_proc.kill()
                except Exception:
                    pass

    def _ensure_boosted_wav(self, wav_path: str, gain: float) -> str:
        if gain <= 1.05:
            return wav_path
        base, ext = os.path.splitext(wav_path)
        boosted_path = f"{base}_boost_{int(round(gain * 100))}{ext}"
        if os.path.exists(boosted_path) and os.path.getsize(boosted_path) > 128:
            return boosted_path

        try:
            with wave.open(wav_path, "rb") as wf:
                params = wf.getparams()
                sampwidth = params.sampwidth
                raw = wf.readframes(params.nframes)

            if sampwidth == 2 and len(raw) > 0:
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
                peak = float(np.max(np.abs(samples))) if samples.size > 0 else 1.0
                auto_norm = min(31500.0 / max(peak, 1.0), gain * 1.2)
                eff_gain = max(auto_norm, gain * 0.90)
                boosted = np.clip(samples * eff_gain, -32767.0, 32767.0).astype(np.int16)
                with wave.open(boosted_path, "wb") as out_wf:
                    out_wf.setparams(params)
                    out_wf.writeframes(boosted.tobytes())
                return boosted_path
        except Exception:
            pass

        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "quiet", "-i", wav_path,
                    "-af", f"volume={gain},alimiter=limit=0.96", boosted_path,
                ],
                timeout=3.0,
                check=False,
            )
            if os.path.exists(boosted_path) and os.path.getsize(boosted_path) > 128:
                return boosted_path
        except Exception:
            pass

        return wav_path

    def _play_sfx_nonblocking(self, wav_filename: str, vol_boost: float = None, wav_gain: float = None):
        if getattr(self, "_is_closing", False) or self.music_volume <= 0:
            return
        wav_path = os.path.join(self.music_dir, wav_filename)
        if not os.path.exists(wav_path):
            return

        preset_vb, preset_wg = self.SFX_BOOST_PRESETS.get(wav_filename.lower(), (1.25, 1.0))
        eff_vb = float(vol_boost) if vol_boost is not None else preset_vb
        eff_wg = float(wav_gain) if wav_gain is not None else preset_wg

        play_path = self._ensure_boosted_wav(wav_path, eff_wg)
        self._stop_sfx_proc()

        eff_vol = int(np.clip(round(self.music_volume * eff_vb), 0, 200))
        pa_vol = int(np.clip(round((eff_vol / 100.0) * 65536), 0, 131072))
        ff_vol = int(np.clip(eff_vol, 0, 100))
        candidates = [
            ["paplay", f"--volume={pa_vol}", play_path],
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(ff_vol), play_path],
            ["aplay", "-q", play_path],
        ]
        for cmd in candidates:
            try:
                self._sfx_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except FileNotFoundError:
                continue

    def _stop_current_audio_proc(self):
        self._stop_sfx_proc()
        proc = self._audio_proc
        self._audio_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _play_wav_blocking(self, wav_path: str):
        if not os.path.exists(wav_path) or self._is_closing:
            return
        if self.music_volume <= 0:
            while not self._is_closing and not self._audio_restart_flag:
                time.sleep(0.1)
            return
        pa_vol = int(round((self.music_volume / 100.0) * 65536))
        candidates = [
            ["paplay", f"--volume={pa_vol}", wav_path],
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(self.music_volume), wav_path],
            ["aplay", "-q", wav_path],
        ]
        for cmd in candidates:
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._audio_proc = proc
                while proc.poll() is None:
                    if self._is_closing or self._audio_restart_flag:
                        self._stop_current_audio_proc()
                        return
                    time.sleep(0.05)
                return
            except FileNotFoundError:
                continue

    def _start_audio_sequence(self):
        if self._is_closing or (self._audio_thread is not None and self._audio_thread.is_alive()):
            return

        def _worker():
            intro_path = os.path.join(self.music_dir, "intro.wav")
            bgm_path = os.path.join(self.music_dir, "bgm_main.wav")
            if not self._intro_done and os.path.exists(intro_path):
                self._audio_restart_flag = False
                self._play_wav_blocking(intro_path)
                self._intro_done = True
            while not self._is_closing:
                self._audio_restart_flag = False
                if os.path.exists(bgm_path):
                    self._play_wav_blocking(bgm_path)
                else:
                    time.sleep(0.3)
                time.sleep(0.05)

        self._audio_thread = threading.Thread(target=_worker, daemon=True)
        self._audio_thread.start()

    def _apply_new_volume(self, new_vol: int):
        if new_vol == self.music_volume:
            return
        self.music_volume = new_vol
        self._audio_restart_flag = True
        self._stop_current_audio_proc()
        if self._audio_thread is None or not self._audio_thread.is_alive():
            self._start_audio_sequence()

    def _stop_all_animations(self):
        if hasattr(self, "_logo_idle_timer"):
            self._logo_idle_timer.stop()
        if hasattr(self, "_setup_flip_timer"):
            self._setup_flip_timer.stop()
        if hasattr(self, "_lobby_anim_group") and self._lobby_anim_group is not None:
            try:
                self._lobby_anim_group.stop()
            except Exception:
                pass
        if hasattr(self, "_setup_pop_anim") and self._setup_pop_anim is not None:
            try:
                self._setup_pop_anim.stop()
            except Exception:
                pass

    def apply_window_size(self, w: int, h: int):
        self._stop_all_animations()
        self.setMinimumSize(960, 600)
        if self.isMaximized():
            self.showNormal()
        self.resize(w, h)
        QTimer.singleShot(30, self._reposition_overlays)
        if self.stack.currentWidget() is self.lobby_page:
            QTimer.singleShot(30, self._play_lobby_intro_animation)
        elif self.stack.currentWidget() is self.setup_page:
            QTimer.singleShot(30, self._position_setup_character)

    def _load_lobby_pixmap(self, filename: str, target_width: int, cut_outer_bg: bool = True) -> QPixmap:
        path = os.path.join(self.images_dir, filename)
        if not os.path.exists(path):
            return QPixmap()
        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            return QPixmap(path)

        h, w = img.shape[:2]
        scale = target_width / float(max(w, 1))
        new_w, new_h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

        if len(resized.shape) == 3 and resized.shape[2] == 4:
            rgba = np.ascontiguousarray(cv2.cvtColor(resized, cv2.COLOR_BGRA2RGBA))
            return QPixmap.fromImage(QImage(rgba.data, new_w, new_h, new_w * 4, QImage.Format_RGBA8888).copy())

        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        if cut_outer_bg:
            try:
                gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
                bright = (gray >= 232).astype(np.uint8) * 255
                ff_mask = np.zeros((new_h + 2, new_w + 2), dtype=np.uint8)
                seeds = [(x, 0) for x in range(0, new_w, max(1, new_w // 24))] + [
                    (x, new_h - 1) for x in range(0, new_w, max(1, new_w // 24))
                ] + [(0, y) for y in range(0, new_h, max(1, new_h // 24))] + [
                    (new_w - 1, y) for y in range(0, new_h, max(1, new_h // 24))
                ]
                for sx, sy in seeds:
                    if bright[sy, sx] == 255 and ff_mask[sy + 1, sx + 1] == 0:
                        cv2.floodFill(bright, ff_mask, (sx, sy), 128, loDiff=0, hiDiff=0, flags=4 | (255 << 8))
                outer_bg = ff_mask[1:-1, 1:-1] == 255
                bg_ratio = float(np.count_nonzero(outer_bg)) / max(float(new_w * new_h), 1.0)
                if 0.08 <= bg_ratio <= 0.75:
                    alpha = np.full((new_h, new_w, 1), 255, dtype=np.uint8)
                    alpha[outer_bg] = 0
                    rgba = np.ascontiguousarray(np.dstack([rgb, alpha]))
                    return QPixmap.fromImage(QImage(rgba.data, new_w, new_h, new_w * 4, QImage.Format_RGBA8888).copy())
            except Exception:
                pass

        rgb_c = np.ascontiguousarray(rgb)
        return QPixmap.fromImage(QImage(rgb_c.data, new_w, new_h, new_w * 3, QImage.Format_RGB888).copy())

    def _prebake_logo_frames(self, base_pm: QPixmap):
        self._logo_frames = []
        if base_pm.isNull():
            return
        for i in range(24):
            phase = (2.0 * np.pi * i) / 24.0
            tr = QTransform().rotate(2.2 * np.sin(phase)).scale(1.0 + 0.015 * np.cos(phase), 1.0 + 0.015 * np.cos(phase))
            self._logo_frames.append(base_pm.transformed(tr, Qt.SmoothTransformation))

    def _build_lobby_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("lobby_page")
        page.setStyleSheet("""
            QWidget#lobby_page { background-color: #ffffff; }
            QPushButton#btn_practice_main {
                background-color: #16a34a; color: #ffffff; border: none;
                border-radius: 10px; font-size: 17px; font-weight: bold;
            }
            QPushButton#btn_practice_main:hover { background-color: #15803d; }
            QPushButton#btn_ai_vs_main {
                background-color: #2563eb; color: #ffffff; border: none;
                border-radius: 10px; font-size: 17px; font-weight: bold;
            }
            QPushButton#btn_ai_vs_main:hover { background-color: #1d4ed8; }
            QPushButton#btn_ai_solo_main {
                background-color: #7c3aed; color: #ffffff; border: none;
                border-radius: 10px; font-size: 17px; font-weight: bold;
            }
            QPushButton#btn_ai_solo_main:hover { background-color: #6d28d9; }
            QPushButton#btn_gear_main, QPushButton#btn_char_swap_main {
                color: #1f2937; background-color: #f3f4f6;
                border: 1px solid #d1d5db; border-radius: 8px; font-size: 20px;
            }
            QPushButton#btn_gear_main:hover, QPushButton#btn_char_swap_main:hover {
                background-color: #e5e7eb; border-color: #9ca3af;
            }
        """)

        self.lbl_papa = QLabel(page)
        self.lbl_papa.setStyleSheet("background: transparent;")
        papa_pm = self._load_lobby_pixmap("papa.png", target_width=360, cut_outer_bg=True)
        if not papa_pm.isNull():
            self.lbl_papa.setPixmap(papa_pm)
            self.lbl_papa.setFixedSize(papa_pm.size())
        else:
            self.lbl_papa.setText("papa.png 없음")
            self.lbl_papa.adjustSize()

        self.lbl_logo = QLabel(page)
        self.lbl_logo.setAlignment(Qt.AlignCenter)
        self.lbl_logo.setStyleSheet("background: transparent;")
        self.logo_base_pm = self._load_lobby_pixmap("logo.png", target_width=520, cut_outer_bg=True)
        if not self.logo_base_pm.isNull():
            self._prebake_logo_frames(self.logo_base_pm)
            self.lbl_logo.setPixmap(self.logo_base_pm)
            self.lbl_logo.setFixedSize(self.logo_base_pm.size())
        else:
            self.lbl_logo.setText("청춘을쳐라! 게이트볼!")
            self.lbl_logo.setStyleSheet("color: #111827; font-size: 30px; font-weight: bold;")
            self.lbl_logo.adjustSize()

        self.btn_gear = QPushButton("⚙", page)
        self.btn_gear.setObjectName("btn_gear_main")
        self.btn_gear.setFixedSize(44, 44)
        self.btn_gear.setCursor(Qt.PointingHandCursor)
        self.btn_gear.setToolTip("환경 설정")
        self.btn_gear.clicked.connect(self.open_settings_dialog)

        self.btn_char_swap = QPushButton(page)
        self.btn_char_swap.setObjectName("btn_char_swap_main")
        self.btn_char_swap.setFixedSize(44, 44)
        self.btn_char_swap.setCursor(Qt.PointingHandCursor)
        self.btn_char_swap.setIcon(self._make_char_swap_icon(self.images_dir, size_px=26))
        self.btn_char_swap.setIconSize(QSize(26, 26))
        self.btn_char_swap.clicked.connect(self.open_character_select_dialog)

        self.lbl_cur_char_badge = QLabel(page)
        self.lbl_cur_char_badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._refresh_lobby_char_badge()

        self.btn_practice = QPushButton("⛳ 연습모드", page)
        self.btn_practice.setObjectName("btn_practice_main")
        self.btn_practice.setFixedSize(200, 56)
        self.btn_practice.setCursor(Qt.PointingHandCursor)
        self.btn_practice.clicked.connect(lambda: self._select_game_mode("PRACTICE"))

        self.btn_ai_vs_human = QPushButton("🤖 AI 대결", page)
        self.btn_ai_vs_human.setObjectName("btn_ai_vs_main")
        self.btn_ai_vs_human.setFixedSize(200, 56)
        self.btn_ai_vs_human.setCursor(Qt.PointingHandCursor)
        self.btn_ai_vs_human.clicked.connect(lambda: self._select_game_mode("AI_VS_HUMAN"))

        self.btn_ai_solo = QPushButton("🔬 AI 혼자 테스트", page)
        self.btn_ai_solo.setObjectName("btn_ai_solo_main")
        self.btn_ai_solo.setFixedSize(210, 56)
        self.btn_ai_solo.setCursor(Qt.PointingHandCursor)
        self.btn_ai_solo.clicked.connect(lambda: self._select_game_mode("AI_SOLO"))

        self._logo_idle_timer = QTimer(page)
        self._logo_idle_timer.setInterval(65)
        self._logo_idle_timer.timeout.connect(self._animate_logo_idle)
        return page

    def open_ai_match_setup_dialog(self) -> bool:
        cur_diff = getattr(self, "ai_difficulty", "NORMAL")
        cur_first = getattr(self, "ai_first_turn", "HUMAN")
        dlg = AiMatchSetupDialog(cur_diff, cur_first, self)
        if dlg.exec_() == QDialog.Accepted:
            self.ai_difficulty, self.ai_first_turn = dlg.result_selection()
            self._save_user_settings()
            return True
        return False

    def _select_game_mode(self, mode_name: str):
        if mode_name == "AI_VS_HUMAN":
            if not self.open_ai_match_setup_dialog():
                return
        self.game_mode = mode_name
        self.enter_game_setup_page()

    def _refresh_lobby_char_badge(self):
        ch = getattr(self, "selected_character", "kim")
        name_txt = "이경영" if ch == "lee" else "김사장"
        if hasattr(self, "btn_char_swap"):
            self.btn_char_swap.setToolTip(f"캐릭터 변경 (현재: {name_txt})")
        if hasattr(self, "lbl_cur_char_badge"):
            self.lbl_cur_char_badge.setText(f"현재: {name_txt}")
            bg = "#eff6ff" if ch == "lee" else "#f0fdf4"
            fg = "#1d4ed8" if ch == "lee" else "#15803d"
            bd = "#93c5fd" if ch == "lee" else "#86efac"
            self.lbl_cur_char_badge.setStyleSheet(
                f"background-color: {bg}; color: {fg}; border: 1px solid {bd}; "
                "border-radius: 6px; font-size: 11px; font-weight: bold; padding: 3px 8px;"
            )
            self.lbl_cur_char_badge.adjustSize()

    def _layout_lobby_widgets(self):
        pw, ph = max(self.lobby_page.width(), self.width()), max(self.lobby_page.height(), self.height())
        gear_x, gear_y = pw - self.btn_gear.width() - 20, 18
        self.btn_gear.move(gear_x, gear_y)

        swap_x = gear_x
        swap_y = gear_y + self.btn_gear.height() + 8
        self.btn_char_swap.move(swap_x, swap_y)

        if hasattr(self, "lbl_cur_char_badge"):
            self.lbl_cur_char_badge.adjustSize()
            bx = swap_x - self.lbl_cur_char_badge.width() - 8
            by = swap_y + (self.btn_char_swap.height() - self.lbl_cur_char_badge.height()) // 2
            self.lbl_cur_char_badge.move(max(10, bx), by)
            self.lbl_cur_char_badge.raise_()

        gap = 14
        btns = [self.btn_practice, self.btn_ai_vs_human, self.btn_ai_solo]
        total_w = sum(b.width() for b in btns) + gap * (len(btns) - 1)
        start_x = max(16, (pw - total_w) // 2)
        btn_y = ph - 56 - 28
        cur_x = start_x
        for b in btns:
            b.move(cur_x, btn_y)
            cur_x += b.width() + gap

        papa_x, papa_y = (pw - self.lbl_papa.width()) // 2 - 30, max(120, ph - self.lbl_papa.height() - 86)
        logo_x, logo_y = (pw - self.lbl_logo.width()) // 2, max(36, int(ph * 0.08))
        self.lbl_papa.raise_()
        self.lbl_logo.raise_()
        for b in btns:
            b.raise_()
        self.btn_gear.raise_()
        self.btn_char_swap.raise_()
        return (papa_x, papa_y), (logo_x, logo_y)

    def _play_lobby_intro_animation(self):
        if self._is_closing or self.stack.currentWidget() is not self.lobby_page:
            return
        self._stop_all_animations()
        (papa_tx, papa_ty), (logo_tx, logo_ty) = self._layout_lobby_widgets()
        pw, ph = max(self.lobby_page.width(), self.width()), max(self.lobby_page.height(), self.height())

        papa_start = QPoint(papa_tx, ph + 50)
        self.lbl_papa.move(papa_start)
        anim_papa = QPropertyAnimation(self.lbl_papa, b"pos", self.lobby_page)
        anim_papa.setDuration(460)
        anim_papa.setStartValue(papa_start)
        anim_papa.setEndValue(QPoint(papa_tx, papa_ty))
        anim_papa.setEasingCurve(QEasingCurve.OutBack)

        logo_start = QPoint(pw + 90, logo_ty - 10)
        logo_skid_over = QPoint(logo_tx - 32, logo_ty + 4)
        logo_skid_back = QPoint(logo_tx + 10, logo_ty - 1)
        logo_final = QPoint(logo_tx, logo_ty)
        self.lbl_logo.move(logo_start)

        anim_logo_rush = QPropertyAnimation(self.lbl_logo, b"pos", self.lobby_page)
        anim_logo_rush.setDuration(300)
        anim_logo_rush.setStartValue(logo_start)
        anim_logo_rush.setEndValue(logo_skid_over)
        anim_logo_rush.setEasingCurve(QEasingCurve.OutExpo)

        anim_logo_s1 = QPropertyAnimation(self.lbl_logo, b"pos", self.lobby_page)
        anim_logo_s1.setDuration(95)
        anim_logo_s1.setStartValue(logo_skid_over)
        anim_logo_s1.setEndValue(logo_skid_back)
        anim_logo_s1.setEasingCurve(QEasingCurve.InOutQuad)

        anim_logo_s2 = QPropertyAnimation(self.lbl_logo, b"pos", self.lobby_page)
        anim_logo_s2.setDuration(105)
        anim_logo_s2.setStartValue(logo_skid_back)
        anim_logo_s2.setEndValue(logo_final)
        anim_logo_s2.setEasingCurve(QEasingCurve.OutQuad)

        seq_logo = QSequentialAnimationGroup(self.lobby_page)
        seq_logo.addPause(220)
        seq_logo.addAnimation(anim_logo_rush)
        seq_logo.addAnimation(anim_logo_s1)
        seq_logo.addAnimation(anim_logo_s2)

        group = QParallelAnimationGroup(self.lobby_page)
        group.addAnimation(anim_papa)
        group.addAnimation(seq_logo)
        group.finished.connect(self._start_logo_idle_motion)
        self._lobby_anim_group = group
        group.start()

    def _start_logo_idle_motion(self):
        if not self._is_closing and self.stack.currentWidget() is self.lobby_page:
            self._logo_frame_idx = 0
            self._logo_idle_timer.start()

    def _animate_logo_idle(self):
        if self._is_closing or self.stack.currentWidget() is not self.lobby_page or not self._logo_frames:
            return
        self.lbl_logo.setPixmap(self._logo_frames[self._logo_frame_idx % len(self._logo_frames)])
        self._logo_frame_idx += 1

    def open_character_select_dialog(self):
        cur_ch = getattr(self, "selected_character", "kim")
        cur_gl = getattr(self, "lee_wear_glasses", True)
        dlg = CharacterSelectDialog(self.plys_dir, cur_ch, cur_gl, self)
        if dlg.exec_() == QDialog.Accepted:
            new_ch, new_gl = dlg.result_selection()
            if hasattr(self, "apply_selected_character"):
                self.apply_selected_character(new_ch, new_gl)
            else:
                self.selected_character = new_ch
                self.lee_wear_glasses = new_gl
            self._refresh_lobby_char_badge()
            self._layout_lobby_widgets()
            self._save_user_settings()

    def open_settings_dialog(self):
        prev_cam = self._current_cam_settings()
        cur_debug = (
            self._is_cam2_debug_visible()
            if hasattr(self, "_is_cam2_debug_visible")
            else bool(getattr(self, "cam2_debug_enabled", False))
        )
        dlg = SettingsDialog(
            self.res_text,
            self.music_volume,
            self,
            cam_settings=prev_cam,
            on_cam_change=self._apply_cam_settings,
            cam2_debug_enabled=cur_debug,
            on_debug_change=getattr(self, "_set_cam2_debug_enabled", None),
        )
        if dlg.exec_() == QDialog.Accepted:
            res_str, w, h, new_vol = dlg.selected_settings()
            cam_cfg = dlg.selected_cam_settings()
            self.res_text = res_str
            self.apply_window_size(w, h)
            self._apply_new_volume(new_vol)
            self.cam_brightness = int(cam_cfg["brightness"])
            self.cam_auto_exposure = bool(cam_cfg["auto_exposure"])
            self.cam_exposure = int(cam_cfg["exposure"])
            self._apply_cam_settings(cam_cfg)
            self.cam2_debug_enabled = (
                self._is_cam2_debug_visible()
                if hasattr(self, "_is_cam2_debug_visible")
                else dlg.selected_debug_enabled()
            )
            self._save_user_settings()
        else:
            self._apply_cam_settings(prev_cam)
            self.cam2_debug_enabled = (
                self._is_cam2_debug_visible()
                if hasattr(self, "_is_cam2_debug_visible")
                else cur_debug
            )
            self._save_user_settings()

    def _back_to_lobby(self):
        if self._is_transitioning:
            return
        self._cancel_plant_scan(clear=True)
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()
        self._stop_sfx_proc()
        self.stack.setCurrentWidget(self.lobby_page)
        self._is_transitioning = False
        QTimer.singleShot(20, self._play_lobby_intro_animation)