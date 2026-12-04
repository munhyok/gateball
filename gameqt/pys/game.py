#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3D 턴제 게이트볼 메인 실행 파일 (김사장/이경영/카리나 3종 캐릭터 + 자유 창 조절 + 클린 풀스크린 뷰어 통합 버전)"""

import glob
import json
import os
import sys
import threading
import time

_HERE_DIR = os.path.dirname(os.path.abspath(__file__))
if _HERE_DIR not in sys.path:
    sys.path.insert(0, _HERE_DIR)

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")

import cv2
import numpy as np
import pyvista as pv
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication, QMainWindow, QStackedWidget, QMessageBox

import game_config as cfg
from assets_3d import ensure_latest_3d_assets
from papa64_rig import Papa64CharacterRig
from boss_lee_rig import BossLeeCharacterRig
from karina_rig import KarinaCharacterRig
from camera_dialogs import (
    HybridCameraReceiver,
    HAS_ROS2,
    rclpy,
    apply_cap_camera_settings,
    apply_v4l2_camera_settings,
)
from vision_terrain_mixin import VisionTerrainMixin
from lobby_ui_mixin import LobbyUiMixin
from setup_page_mixin import SetupPageMixin
from play_scene_mixin import PlaySceneMixin
from input_camera_mixin import InputCameraMixin
from turn_rules_mixin import TurnRulesMixin
from plant_scan_mixin import PlantScanMixin


class SecondaryWebcamReceiver:
    """1번 웹캠 및 RealSense 포트를 피해 두 번째 USB 웹캠을 백그라운드 스레드로 수신"""

    def __init__(self, primary_cam, preferred_name: str = "c270", cam_settings: dict = None):
        self.primary_cam = primary_cam
        self.preferred_name = preferred_name.lower()
        self.webcam_idx = -1
        self.latest_bgr = None
        self.last_frame_monotonic = 0.0
        self.connected = False
        self._cam_settings = dict(cam_settings) if cam_settings else None
        self._pending_cam_props = None
        self._stop_event = threading.Event()
        self._cap = None
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def apply_camera_settings(self, settings: dict):
        if not isinstance(settings, dict):
            return
        self._cam_settings = dict(settings)
        if not self.connected or self.webcam_idx < 0:
            return
        if not apply_v4l2_camera_settings(self.webcam_idx, self._cam_settings):
            self._pending_cam_props = dict(self._cam_settings)

    def _candidate_indices(self) -> list:
        exclude_idx = getattr(self.primary_cam, "webcam_idx", -1)
        preferred = []
        others = []

        sys_nodes = sorted(glob.glob("/sys/class/video4linux/video*"))
        if sys_nodes:
            for node in sys_nodes:
                base = os.path.basename(node)
                if not base.startswith("video"):
                    continue
                try:
                    idx = int(base.replace("video", ""))
                except ValueError:
                    continue
                if idx == exclude_idx:
                    continue

                idx_file = os.path.join(node, "index")
                if os.path.exists(idx_file):
                    try:
                        with open(idx_file, "r", encoding="utf-8", errors="ignore") as f:
                            if f.read().strip() != "0":
                                continue
                    except Exception:
                        pass

                name_str = ""
                name_file = os.path.join(node, "name")
                if os.path.exists(name_file):
                    try:
                        with open(name_file, "r", encoding="utf-8", errors="ignore") as f:
                            name_str = f.read().strip().lower()
                    except Exception:
                        pass

                if any(skip in name_str for skip in ("realsense", "depth", "metadata")):
                    continue

                if self.preferred_name in name_str or "webcam" in name_str or "logitech" in name_str:
                    preferred.append(idx)
                else:
                    others.append(idx)
        else:
            others = [i for i in range(12) if i != exclude_idx]

        return preferred + others

    @staticmethod
    def _try_open_device(idx: int):
        profiles = [
            (cv2.CAP_V4L2, True, 640, 480, 30),
            (cv2.CAP_V4L2, True, 320, 240, 15),
            (cv2.CAP_ANY, False, 640, 480, 30),
        ]
        for api, use_mjpg, w, h, fps in profiles:
            cap = None
            try:
                cap = cv2.VideoCapture(idx, api)
                if not cap.isOpened():
                    cap.release()
                    continue
                if use_mjpg:
                    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
                cap.set(cv2.CAP_PROP_FPS, fps)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

                for _ in range(6):
                    ret, frame = cap.read()
                    if ret and frame is not None and frame.size > 0:
                        return cap, frame
                    time.sleep(0.03)
                cap.release()
            except Exception:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
        return None, None

    def _worker(self):
        time.sleep(0.35)
        fail_streak = 0

        while not self._stop_event.is_set():
            if self._cap is None or not self.connected:
                opened_cap = None
                first_frame = None
                opened_idx = -1
                for idx in self._candidate_indices():
                    if self._stop_event.is_set():
                        return
                    cap, frm = self._try_open_device(idx)
                    if cap is not None:
                        opened_cap, first_frame, opened_idx = cap, frm, idx
                        break

                if opened_cap is not None:
                    self._cap = opened_cap
                    self.webcam_idx = opened_idx
                    self.latest_bgr = first_frame
                    self.last_frame_monotonic = time.monotonic()
                    self.connected = True
                    fail_streak = 0
                    if self._cam_settings is not None:
                        self.apply_camera_settings(self._cam_settings)
                else:
                    self.connected = False
                    self.webcam_idx = -1
                    time.sleep(1.5)
                    continue

            try:
                pending = self._pending_cam_props
                if pending is not None:
                    self._pending_cam_props = None
                    apply_cap_camera_settings(self._cap, pending)
                ret, frame = self._cap.read()
                if ret and frame is not None and frame.size > 0:
                    self.latest_bgr = frame
                    self.last_frame_monotonic = time.monotonic()
                    fail_streak = 0
                else:
                    fail_streak += 1
                    if fail_streak >= 15:
                        self._release_cap()
                    else:
                        time.sleep(0.02)
            except Exception:
                self._release_cap()
                time.sleep(0.5)

    def _release_cap(self):
        self.connected = False
        self.webcam_idx = -1
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def force_rescan(self):
        self.latest_bgr = None
        self._release_cap()

    def shutdown(self):
        self._stop_event.set()
        self._release_cap()


class SandGolfGameWindow(
    PlantScanMixin,
    LobbyUiMixin,
    SetupPageMixin,
    VisionTerrainMixin,
    PlaySceneMixin,
    InputCameraMixin,
    TurnRulesMixin,
    QMainWindow,
):
    SC_LEFT = cfg.SC_LEFT
    SC_RIGHT = cfg.SC_RIGHT
    SC_A = cfg.SC_A
    SC_D = cfg.SC_D
    SC_S = cfg.SC_S

    def __init__(self):
        super().__init__()
        self.setWindowTitle("청춘을 쳐라! 3D 게이트볼")
        self.setFocusPolicy(Qt.StrongFocus)
        self._is_closing = False
        self._is_transitioning = False

        _here = os.path.dirname(os.path.abspath(__file__))
        self.base_dir = os.path.dirname(_here) if os.path.basename(_here) == "pys" else _here

        self.pys_dir = os.path.join(self.base_dir, "pys")
        self.plys_dir = os.path.join(self.base_dir, "plys")
        self.npys_dir = os.path.join(self.base_dir, "npys")
        self.jsons_dir = os.path.join(self.base_dir, "jsons")
        self.images_dir = os.path.join(self.base_dir, "images")
        self.music_dir = os.path.join(self.base_dir, "music")
        for _d in (self.pys_dir, self.plys_dir, self.npys_dir, self.jsons_dir, self.images_dir, self.music_dir):
            os.makedirs(_d, exist_ok=True)

        self.settings_path = os.path.join(self.jsons_dir, "game_settings.json")
        self.dual_cam_cfg_path = os.path.join(self.jsons_dir, "dual_cam_config.json")
        self.cam2_fb_pairs_path = os.path.join(self.jsons_dir, "cam2_feedback_pairs.json")
        self.cam2_H_path = os.path.join(self.npys_dir, "H_cam2_to_cam1_mm.npy")
        self.corners_path = os.path.join(self.npys_dir, "corners_webcam_450mm.npy")
        self.corners2_path = os.path.join(self.npys_dir, "corners_webcam2_450mm.npy")
        self.depth_corners_path = os.path.join(self.npys_dir, "corners_depth_450mm.npy")
        self.floor_path = os.path.join(self.npys_dir, "floor_450mm.npy")
        self.terrain_ply_path = os.path.join(self.plys_dir, "golf_terrain_map.ply")

        ensure_latest_3d_assets(self.plys_dir)

        self.res_text = "1280x720"
        self.music_volume = 70
        self.sfx_volume = 70
        self.tts_volume = 85
        self.selected_character = "kim"
        self.lee_wear_glasses = True
        self._load_user_settings()

        self.cam_view_mode = "split"
        self.swap_webcams = False
        self._load_dual_cam_config()

        self.cam2_fb_pairs = []
        self.H_cam2_to_mm = None
        self._latest_b2_warp_px = None
        self._fb_status_msg = ""
        self.cam2_debug_dock = None
        self.cam2_debug_dashboard = None
        self._load_cam2_feedback_model()

        self._audio_proc = None
        self._audio_thread = None
        self._audio_restart_flag = False
        self._intro_done = False

        self.pts = np.load(self.corners_path).tolist() if os.path.exists(self.corners_path) else []
        self.pts2 = np.load(self.corners2_path).tolist() if os.path.exists(self.corners2_path) else []
        self.depth_pts = (
            np.load(self.depth_corners_path).tolist() if os.path.exists(self.depth_corners_path) else []
        )
        self.floor_mm = np.load(self.floor_path) if os.path.exists(self.floor_path) else None

        self.calib_mode = "webcam"
        self._disp_d_center = None

        self.warp_size = 480
        self.grid_res = 150
        self.size_mm = 450.0
        self._init_plant_scan()
        self.ball_radius = cfg.BALL_RADIUS_MM
        self.pole_hit_radius_mm = cfg.POLE_HIT_RADIUS_MM

        self.turn_phase = "ROBOT_APPROACH"
        self.phase_timer_s = 0.0

        self.robot_approach_duration_s = cfg.ROBOT_APPROACH_SEC
        self.post_swing_delay_s = cfg.POST_SWING_DELAY_SEC
        self.settle_required_frames = cfg.SETTLE_REQUIRED_FRAMES

        # 플레이어블 캐릭터 3종(김사장 / 이경영 / 카리나) 리그 준비 및 선택 적용 (카리나는 필요 시 지연 로드)
        self.papa_scale = cfg.PAPA_SCALE
        self.papa_swing_duration = cfg.PAPA_SWING_DURATION_SEC
        self._rig_kim = Papa64CharacterRig(self.plys_dir, scale=self.papa_scale)
        self._rig_lee = BossLeeCharacterRig(
            self.plys_dir, scale=self.papa_scale, wear_glasses=self.lee_wear_glasses
        )
        self._rig_karina = None
        if self.selected_character == "karina":
            self.player_rig = self._ensure_karina_rig()
        elif self.selected_character == "lee":
            self.player_rig = self._rig_lee
        else:
            self.player_rig = self._rig_kim

        self.locked_ball_xy_mm = (-120.0, -120.0)
        self.roll_start_xy_mm = (-120.0, -120.0)
        self.roll_end_xy_mm = (-120.0, -120.0)
        self.roll_progress = 0.0
        self.roll_duration_s = 1.2
        self.ball_spin_deg = 0.0

        self.aim_yaw_deg = 45.0
        self.cam_orbit_offset_deg = 0.0
        self.cam_zoom_scale = 1.0
        self._held_actions = set()

        self._settle_moved_away = False
        self._settle_Candidate_xy = (0.0, 0.0)
        self._settle_still_count = 0

        self.latest_warped_bgr = None
        self.latest_warped_bgr2 = None
        self.latest_warped_depth = None
        self.height_grid = None
        self.terrain_ready = False
        self._terrain_mesh = None
        self._play_scene_built = False

        self.ball_xy_mm = (-120.0, -120.0)
        self.ball_found = False
        self.ball2_xy_mm = (-120.0, -120.0)
        self.ball2_found = False
        self._cam2_offset_mm = (0.0, 0.0)
        self._active_cam_source = "CAM1"
        self._ball_streak = 0
        self._ball_streak_cam2 = 0
        self.ever_ball_found = False
        self.last_valid_ball_xy_mm = (-120.0, -120.0)

        self.gates_pose_mm = {}
        self._latest_gates_px = {}
        self._latest_gates_boxes = {}

        self.goal_pole_xy_mm = (0.0, 0.0)
        self.goal_pole_detected = False
        self._latest_pole_px = None

        self.gates_locked = False
        self.locked_gates_pose_mm = {}
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = None
        self._locked_gate_exclude = None

        self.game_mode = "PRACTICE"
        self.ai_difficulty = getattr(self, "ai_difficulty", "NORMAL")
        self.ai_first_turn = getattr(self, "ai_first_turn", "HUMAN")
        self.turn_number = 1
        self.current_turn_type = "HUMAN"
        self.ai_target_stage = 1
        self.ai_score = 0
        self.ai_stroke_count = 0

        self.ai_locked_ball_xy_mm = (120.0, -120.0)
        self.ai_ball_xy_mm = (120.0, -120.0)
        self.ai_ball_found = False
        self.ai_ball2_xy_mm = (120.0, -120.0)
        self.ai_ball2_found = False
        self.ai_ever_ball_found = False
        self.ai_last_valid_ball_xy_mm = (120.0, -120.0)
        self.ai_ball_spin_deg = 0.0
        self._result_dialog_shown = False

        self.next_target_stage = 1
        self.score = 0
        self.stroke_count = 0

        self._iso_base_yaw_deg = 16.0
        self._iso_elev_deg = 52.0
        self._iso_swing_amp_deg = 12.0
        self._iso_cam_dist = 980.0
        self._swing_phase = 0.0
        self.setup_view_locked = False

        self._ball_actor = None
        self._ai_ball_actor = None
        self._target_ring_actor = None
        self._aim_line_actor = None
        self._aim_dots_actor = None

        self._setup_char_stage = "papa2"
        self._flip_progress = 0.0
        self._flip_target_stage = "papa3"
        self._logo_frames = []
        self._logo_frame_idx = 0

        self._dummy_bgr, self._dummy_depth = self._build_dummy_frame()

        self._gate_asset_meshes = {}
        for gid in (1, 2, 3):
            g_path = os.path.join(self.plys_dir, f"gate_{gid}.ply")
            if os.path.exists(g_path):
                try:
                    self._gate_asset_meshes[gid] = pv.read(g_path)
                except Exception:
                    pass

        pole_path = os.path.join(self.plys_dir, "goal_pole.ply")
        self._pole_asset_mesh = pv.read(pole_path) if os.path.exists(pole_path) else None

        ball_path = os.path.join(self.plys_dir, "ball_white.ply")
        self._ball_asset_mesh = pv.read(ball_path) if os.path.exists(ball_path) else None

        ai_ball_path = os.path.join(self.plys_dir, "ball_orange.ply")
        self._ai_ball_asset_mesh = pv.read(ai_ball_path) if os.path.exists(ai_ball_path) else None

        use_internal_ros = not getattr(self, "_use_external_ros_depth", False)
        init_cam_cfg = self._current_cam_settings()
        self.cam = HybridCameraReceiver(
            webcam_name="C270",
            fallback_idx=8,
            use_internal_ros=use_internal_ros,
            cam_settings=init_cam_cfg,
        )
        self.cam2 = SecondaryWebcamReceiver(
            primary_cam=self.cam,
            preferred_name="c270",
            cam_settings=init_cam_cfg,
        )

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.lobby_page = self._build_lobby_page()
        self.setup_page = self._build_game_setup_page()
        self.play_page = self._build_game_play_page()

        self.stack.addWidget(self.lobby_page)
        self.stack.addWidget(self.setup_page)
        self.stack.addWidget(self.play_page)
        self.stack.setCurrentWidget(self.lobby_page)

        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.installEventFilter(self)

        init_w, init_h = map(int, self.res_text.split("x"))
        self.setMinimumSize(960, 600)
        self.resize(init_w, init_h)

        QTimer.singleShot(80, self._play_lobby_intro_animation)
        QTimer.singleShot(500, self._start_audio_sequence)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_timer)
        self.timer.start(40)
        if hasattr(self, "_ensure_cam2_debug_dock"):
            self._ensure_cam2_debug_dock()
        if getattr(self, "cam2_debug_enabled", False) and hasattr(self, "_set_cam2_debug_enabled"):
            QTimer.singleShot(120, lambda: self._set_cam2_debug_enabled(True) if not self._is_closing else None)

    def _ensure_karina_rig(self):
        if getattr(self, "_rig_karina", None) is None:
            self._rig_karina = KarinaCharacterRig(self.base_dir, scale=self.papa_scale)
        return self._rig_karina

    def apply_selected_character(self, char_key: str, wear_glasses: bool = True):
        """로비에서 선택한 캐릭터(김사장 / 이경영 / 카리나)와 안경 옵션을 즉시 반영"""
        if char_key in ("kim", "lee", "karina"):
            self.selected_character = char_key
        else:
            self.selected_character = "kim"
        self.lee_wear_glasses = bool(wear_glasses)
        self._rig_lee.set_glasses_visible(self.lee_wear_glasses)

        if self.selected_character == "karina":
            new_rig = self._ensure_karina_rig()
        elif self.selected_character == "lee":
            new_rig = self._rig_lee
        else:
            new_rig = self._rig_kim
        if self.player_rig is not new_rig:
            try:
                self.player_rig.set_visibility(False)
            except Exception:
                pass
            self.player_rig = new_rig
            self._play_scene_built = False

        if hasattr(self, "_refresh_lobby_character_visuals"):
            self._refresh_lobby_character_visuals()
        if hasattr(self, "_refresh_setup_character_pixmaps"):
            self._refresh_setup_character_pixmaps()

        if self.stack.currentWidget() is getattr(self, "play_page", None):
            self._rebuild_play_scene()
            if self.turn_phase == "AIMING":
                self.player_rig.state = "address"
                self.player_rig.set_visibility(True)
                self._sync_address_rig_and_guide()
                self.play_plotter.render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_is_closing", False) or not hasattr(self, "stack"):
            return

        cur = self.stack.currentWidget()
        if cur is getattr(self, "lobby_page", None):
            (papa_xy, logo_xy) = self._layout_lobby_widgets()
            anim_grp = getattr(self, "_lobby_anim_group", None)
            if anim_grp is None or anim_grp.state() == 0:
                self.lbl_papa.move(*papa_xy)
                self.lbl_logo.move(*logo_xy)

        self._reposition_overlays()
        if hasattr(self, "_reposition_play_hud"):
            self._reposition_play_hud()

    def _load_dual_cam_config(self):
        if os.path.exists(self.dual_cam_cfg_path):
            try:
                with open(self.dual_cam_cfg_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.swap_webcams = bool(data.get("swap_webcams", False))
            except Exception:
                pass

    def _save_dual_cam_config(self):
        try:
            with open(self.dual_cam_cfg_path, "w", encoding="utf-8") as f:
                json.dump({"swap_webcams": self.swap_webcams}, f, indent=2)
        except Exception:
            pass

    def _load_cam2_feedback_model(self):
        if os.path.exists(self.cam2_fb_pairs_path):
            try:
                with open(self.cam2_fb_pairs_path, "r", encoding="utf-8") as f:
                    self.cam2_fb_pairs = json.load(f)
            except Exception:
                self.cam2_fb_pairs = []
        if os.path.exists(self.cam2_H_path):
            try:
                mat = np.load(self.cam2_H_path)
                if mat.shape == (3, 3):
                    self.H_cam2_to_mm = mat.astype(np.float64)
            except Exception:
                self.H_cam2_to_mm = None

    def _cam2_warp_px_to_raw_mm(self, u2: float, v2: float):
        warp_sz = float(getattr(self, "warp_size", 480) or 480)
        sz_mm = float(getattr(self, "size_mm", 450.0) or 450.0)
        return (
            (float(u2) / warp_sz) * sz_mm - (sz_mm / 2.0),
            (sz_mm / 2.0) - (float(v2) / warp_sz) * sz_mm,
        )

    def _recompute_and_save_cam2_homography(self):
        defer_save = bool(getattr(self, "_calibration_commit_pending", False))
        if defer_save:
            self._pending_cam2_fb_dirty = True
        else:
            try:
                with open(self.cam2_fb_pairs_path, "w", encoding="utf-8") as f:
                    json.dump(self.cam2_fb_pairs, f, indent=2)
            except Exception:
                pass

        valid_pairs = []
        for p in self.cam2_fb_pairs:
            rx, ry = self._cam2_warp_px_to_raw_mm(p["u2"], p["v2"])
            if float(np.hypot(rx - float(p["x1"]), ry - float(p["y1"]))) <= 45.0:
                valid_pairs.append(p)

        if len(valid_pairs) < 4:
            self.H_cam2_to_mm = None
            if not defer_save and os.path.exists(self.cam2_H_path):
                try:
                    os.remove(self.cam2_H_path)
                except Exception:
                    pass
            return False

        def _fit_and_eval(subset):
            src = np.array([[p["u2"], p["v2"]] for p in subset], dtype=np.float32)
            dst = np.array([[p["x1"], p["y1"]] for p in subset], dtype=np.float32)
            H_cand, _ = cv2.findHomography(src, dst, 0)
            if H_cand is None or H_cand.shape != (3, 3):
                return None, 1e9
            proj = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H_cand).reshape(-1, 2)
            max_err = float(np.max(np.linalg.norm(proj - dst, axis=1)))
            return H_cand.astype(np.float64), max_err

        best_H, best_err = _fit_and_eval(valid_pairs)
        if (best_H is None or best_err > 6.0) and len(valid_pairs) >= 5:
            for drop_idx in range(len(valid_pairs)):
                sub = [p for i, p in enumerate(valid_pairs) if i != drop_idx]
                H_sub, err_sub = _fit_and_eval(sub)
                if H_sub is not None and err_sub < best_err * 0.5 and err_sub <= 15.0:
                    best_H, best_err = H_sub, err_sub

        if best_H is not None and best_err <= 15.0:
            self.H_cam2_to_mm = best_H
            if not defer_save:
                np.save(self.cam2_H_path, self.H_cam2_to_mm)
            self._cam2_offset_mm = (0.0, 0.0)
            return True

        self.H_cam2_to_mm = None
        if not defer_save and os.path.exists(self.cam2_H_path):
            try:
                os.remove(self.cam2_H_path)
            except Exception:
                pass
        return False

    def _capture_cam1_to_cam2_feedback_point(self, allow_overwrite: bool = True):
        if not self.ball_found or not self.ball2_found or self._latest_b2_warp_px is None:
            self._fb_status_msg = "CAM1 단독 확인 완료"
            return False

        u2, v2 = float(self._latest_b2_warp_px[0]), float(self._latest_b2_warp_px[1])
        x1, y1 = float(self.ball_xy_mm[0]), float(self.ball_xy_mm[1])
        raw_x, raw_y = self._cam2_warp_px_to_raw_mm(u2, v2)
        raw_err = float(np.hypot(raw_x - x1, raw_y - y1))
        if raw_err > 45.0:
            self._fb_status_msg = f"CAM2 오인식 제외 (오차 {raw_err:.0f}mm)"
            return False

        replaced = False
        if allow_overwrite:
            for idx, p in enumerate(self.cam2_fb_pairs):
                if np.hypot(p["x1"] - x1, p["y1"] - y1) < 25.0:
                    self.cam2_fb_pairs[idx] = {"u2": u2, "v2": v2, "x1": x1, "y1": y1}
                    replaced = True
                    break
        if not replaced:
            self.cam2_fb_pairs.append({"u2": u2, "v2": v2, "x1": x1, "y1": y1})

        ok = self._recompute_and_save_cam2_homography()
        n_pts = len(self.cam2_fb_pairs)
        self._fb_status_msg = f"피드백 {n_pts}점 완료" if ok else f"피드백 {n_pts}/4점 수집 중"
        return ok

    def _reset_cam2_feedback_points(self):
        self.cam2_fb_pairs = []
        self.H_cam2_to_mm = None
        self._cam2_offset_mm = (0.0, 0.0)
        self._fb_status_msg = ""
        if hasattr(self, "_invalidate_cam2_detector"):
            self._invalidate_cam2_detector()
        if bool(getattr(self, "_calibration_commit_pending", False)):
            self._pending_cam2_fb_dirty = True
            return
        for p in (self.cam2_fb_pairs_path, self.cam2_H_path):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass

    def get_logical_cam_streams(self):
        raw_a = self.cam.latest_bgr
        real_a = raw_a is not None
        tag_a = f"video{self.cam.webcam_idx}" if real_a else "미연결"

        raw_b = self.cam2.latest_bgr if hasattr(self, "cam2") and self.cam2 is not None else None
        real_b = raw_b is not None
        tag_b = f"video{self.cam2.webcam_idx}" if real_b else "미연결"

        if not self.swap_webcams:
            b1 = raw_a if real_a else self._dummy_bgr
            b2 = raw_b
            return b1, real_a, tag_a, b2, real_b, tag_b
        else:
            b1 = raw_b if real_b else self._dummy_bgr
            b2 = raw_a
            return b1, real_b, tag_b, b2, real_a, tag_a

    def _toggle_webcam_swap(self):
        if self.stack.currentWidget() is self.play_page:
            QMessageBox.information(
                self,
                "카메라 전환",
                "카메라 전환은 로비/경기 설정에서 하세요. 전환 후 경기장 경계를 다시 맞춰야 합니다.",
            )
            return
        self._cancel_plant_scan(clear=True)
        self.swap_webcams = not self.swap_webcams
        self._cam2_offset_mm = (0.0, 0.0)
        self._save_dual_cam_config()
        if self.stack.currentWidget() is self.setup_page:
            self.pts = []
            self.pts2 = []
            self._reset_cam2_feedback_points()
            self.unlock_gate_positions()
            self._enter_wizard_step("cam1_corners")
        if self.stack.currentWidget() is self.play_page:
            self.play_page.setFocus()

    def _reset_cam2_corners(self):
        self.pts2 = []
        self._cam2_pts2_auto_aligned = False
        if not bool(getattr(self, "_calibration_commit_pending", False)) and os.path.exists(self.corners2_path):
            try:
                os.remove(self.corners2_path)
            except Exception:
                pass
        self._reset_cam2_feedback_points()

    def closeEvent(self, event):
        if not self._shutdown_plant_scan():
            event.ignore()
            return
        self._is_closing = True
        self._held_actions.clear()
        self.timer.stop()
        self._stop_all_animations()
        self._stop_current_audio_proc()
        dbg_dock = getattr(self, "cam2_debug_dock", None)
        if dbg_dock is not None:
            try:
                dbg_dock.close()
            except Exception:
                pass
        for p in (getattr(self, "setup_plotter", None), getattr(self, "play_plotter", None)):
            if p is not None:
                try:
                    p.close()
                except Exception:
                    pass
        self.cam.shutdown()
        if hasattr(self, "cam2") and self.cam2 is not None:
            self.cam2.shutdown()
        super().closeEvent(event)


def _setup_ubuntu_app_icon() -> str:
    """7번 공 이미지를 정사각형으로 다듬고 우분투 Dock 톱니바퀴 아이콘을 대체 등록"""
    here = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.dirname(here) if os.path.basename(here) == "pys" else here
    img_dir = os.path.join(base_dir, "images")

    raw_icon_path = None
    for fname in ("icon.png", "icon.jpg", "icon.jpeg", "logo.png"):
        cand = os.path.join(img_dir, fname)
        if os.path.exists(cand):
            raw_icon_path = cand
            break
    if raw_icon_path is None:
        return ""

    sq_icon_path = os.path.join(img_dir, "icon_square.png")
    img = cv2.imread(raw_icon_path, cv2.IMREAD_UNCHANGED)
    if img is not None and img.size > 0:
        h, w = img.shape[:2]
        side = min(h, w)
        y0, x0 = (h - side) // 2, (w - side) // 2
        sq = cv2.resize(img[y0 : y0 + side, x0 : x0 + side], (256, 256), interpolation=cv2.INTER_AREA)
        cv2.imwrite(sq_icon_path, sq)
        icon_path = sq_icon_path
    else:
        icon_path = raw_icon_path

    try:
        apps_dir = os.path.expanduser("~/.local/share/applications")
        os.makedirs(apps_dir, exist_ok=True)
        desktop_path = os.path.join(apps_dir, "gateball3d.desktop")
        script_path = os.path.abspath(__file__)
        desktop_body = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=3D 게이트볼\n"
            f"Exec=python3 \"{script_path}\"\n"
            f"Icon={icon_path}\n"
            "Terminal=false\n"
            "StartupWMClass=gateball3d\n"
            "Categories=Game;\n"
        )
        with open(desktop_path, "w", encoding="utf-8") as f:
            f.write(desktop_body)
    except Exception:
        pass

    return icon_path


def main():
    icon_path = _setup_ubuntu_app_icon()

    app = QApplication(["gateball3d"] + sys.argv[1:])
    app.setApplicationName("gateball3d")
    app.setDesktopFileName("gateball3d")

    app_icon = QIcon(icon_path) if icon_path else None
    if app_icon is not None:
        app.setWindowIcon(app_icon)

    win = SandGolfGameWindow()
    if app_icon is not None:
        win.setWindowIcon(app_icon)
    win.show()

    ret = app.exec_()
    if HAS_ROS2 and rclpy is not None and rclpy.ok():
        try:
            rclpy.shutdown()
        except Exception:
            pass
    sys.exit(ret)


if __name__ == "__main__":
    main()