#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시작 로비 화면, 인트로 애니메이션, 배경음/효과음 스레드, 환경설정 연동 모듈"""

import json
import os
import subprocess
import threading
import time
import cv2
import numpy as np

from PyQt5.QtCore import (
    Qt, QTimer, QPoint, QEasingCurve, QPropertyAnimation,
    QParallelAnimationGroup, QSequentialAnimationGroup,
)
from PyQt5.QtGui import QImage, QPixmap, QTransform
from PyQt5.QtWidgets import QWidget, QPushButton, QLabel, QDialog

from camera_dialogs import SettingsDialog

class LobbyUiMixin:
    def _load_user_settings(self):
        if not os.path.exists(self.settings_path):
            return
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            res = str(data.get("resolution", "1280x720"))
            if res in ("1280x720", "1600x900", "1920x1080"):
                self.res_text = res
            self.music_volume = int(np.clip(int(data.get("volume", 70)), 0, 100))
        except Exception:
            pass

    def _save_user_settings(self):
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump({"resolution": self.res_text, "volume": self.music_volume}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _stop_current_audio_proc(self):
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
        if self.width() == w and self.height() == h:
            return
        self._stop_all_animations()
        self.setFixedSize(w, h)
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
            QPushButton#btn_gear_main {
                color: #1f2937; background-color: #f3f4f6;
                border: 1px solid #d1d5db; border-radius: 8px; font-size: 20px;
            }
            QPushButton#btn_gear_main:hover { background-color: #e5e7eb; }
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
        self.btn_gear.clicked.connect(self.open_settings_dialog)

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

    def _select_game_mode(self, mode_name: str):
        self.game_mode = mode_name
        self.enter_game_setup_page()

    def _layout_lobby_widgets(self):
        pw, ph = max(self.lobby_page.width(), self.width()), max(self.lobby_page.height(), self.height())
        self.btn_gear.move(pw - self.btn_gear.width() - 20, 18)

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

    def open_settings_dialog(self):
        dlg = SettingsDialog(self.res_text, self.music_volume, self)
        if dlg.exec_() == QDialog.Accepted:
            res_str, w, h, new_vol = dlg.selected_settings()
            self.res_text = res_str
            self.apply_window_size(w, h)
            self._apply_new_volume(new_vol)
            self._save_user_settings()

    def _back_to_lobby(self):
        if self._is_transitioning:
            return
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()
        self.stack.setCurrentWidget(self.lobby_page)
        self._is_transitioning = False
        QTimer.singleShot(20, self._play_lobby_intro_animation)
