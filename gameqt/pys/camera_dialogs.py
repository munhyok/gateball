#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""카메라 수신기(C270 웹캠 + ROS2 RealSense Depth), 환경설정 다이얼로그, 전용 인터랙터"""

import os
import shutil
import subprocess
import threading
import time
import cv2
import numpy as np
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSlider, QPushButton, QCheckBox,
    QWidget, QTextEdit, QFrame
)

try:
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image
    HAS_ROS2 = True
except ImportError:
    rclpy = None
    qos_profile_sensor_data = None
    HAS_ROS2 = False

try:
    from cv_bridge import CvBridge
except Exception:
    CvBridge = None


def _decode_depth_image_msg(depth_msg, bridge=None):
    """cv_bridge 또는 순수 NumPy로 sensor_msgs/Image Depth 메시지를 float32 mm 배열로 디코딩."""
    if bridge is not None:
        try:
            arr = bridge.imgmsg_to_cv2(depth_msg, desired_encoding="passthrough")
            if getattr(depth_msg, "encoding", "") == "32FC1":
                arr_f = np.asarray(arr, dtype=np.float32)
                finite = np.isfinite(arr_f) & (arr_f > 0.0)
                if np.any(finite) and float(np.nanmax(arr_f[finite])) < 20.0:
                    arr_f = arr_f * 1000.0
                return arr_f
            return arr
        except Exception:
            pass

    h = int(getattr(depth_msg, "height", 0))
    w = int(getattr(depth_msg, "width", 0))
    step = int(getattr(depth_msg, "step", 0))
    enc = str(getattr(depth_msg, "encoding", "") or "").lower()
    raw = bytes(getattr(depth_msg, "data", b""))
    if h <= 0 or w <= 0 or not raw:
        raise ValueError(f"Invalid depth image shape=({h},{w}), encoding={enc}")

    big_endian = bool(getattr(depth_msg, "is_bigendian", 0))
    if "32fc1" in enc or "float" in enc:
        dt = np.dtype(">f4" if big_endian else "<f4")
        cols = max(w, step // 4) if step >= w * 4 else w
        arr = np.frombuffer(raw, dtype=dt, count=h * cols).reshape(h, cols)[:, :w].astype(np.float32)
        finite = np.isfinite(arr) & (arr > 0.0)
        if np.any(finite) and float(np.nanmax(arr[finite])) < 20.0:
            arr = arr * 1000.0
        return arr

    dt = np.dtype(">u2" if big_endian else "<u2")
    cols = max(w, step // 2) if step >= w * 2 else w
    return np.frombuffer(raw, dtype=dt, count=h * cols).reshape(h, cols)[:, :w]

class GameQtInteractor(QtInteractor):
    """PyVista(VTK)가 키보드(화살표/A/D/S)를 가로채지 못하도록 차단하는 전용 인터랙터"""

    def keyPressEvent(self, event):
        event.ignore()

    def keyReleaseEvent(self, event):
        event.ignore()

def find_webcam_index(preferred_name: str = "C270", fallback_idx: int = 8) -> int:
    v4l_root = "/sys/class/video4linux"
    if os.path.isdir(v4l_root):
        matched = []
        for entry in os.listdir(v4l_root):
            if not entry.startswith("video"):
                continue
            try:
                with open(os.path.join(v4l_root, entry, "name"), "r", encoding="utf-8", errors="ignore") as f:
                    if preferred_name.lower() in f.read().strip().lower():
                        matched.append(int(entry.replace("video", "")))
            except Exception:
                pass
        if matched:
            return min(matched)
    return fallback_idx

def apply_v4l2_camera_settings(webcam_idx: int, settings: dict) -> bool:
    """v4l2-ctl로 웹캠 밝기 및 자동/수동 노출을 즉시 적용합니다."""
    if not isinstance(settings, dict):
        return False
    try:
        idx = int(webcam_idx)
    except (TypeError, ValueError):
        return False
    dev = f"/dev/video{idx}"
    if idx < 0 or not os.path.exists(dev) or not shutil.which("v4l2-ctl"):
        return False
    bright = int(np.clip(int(settings.get("brightness", 128)), 0, 255))
    auto_exp = bool(settings.get("auto_exposure", True))
    exp_abs = int(np.clip(int(settings.get("exposure", 156)), 10, 500))
    exp_mode = 3 if auto_exp else 1
    try:
        subprocess.run(
            ["v4l2-ctl", "-d", dev, "-c", f"brightness={bright}", "-c", f"auto_exposure={exp_mode}"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=0.6,
        )
        if not auto_exp:
            subprocess.run(
                ["v4l2-ctl", "-d", dev, "-c", f"exposure_time_absolute={exp_abs}"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=0.6,
            )
        return True
    except Exception:
        return False


def apply_cap_camera_settings(cap, settings: dict) -> None:
    """v4l2-ctl 미지원 환경용 OpenCV VideoCapture 직접 속성 설정 폴백."""
    if cap is None or not isinstance(settings, dict):
        return
    try:
        bright = int(np.clip(int(settings.get("brightness", 128)), 0, 255))
        auto_exp = bool(settings.get("auto_exposure", True))
        exp_abs = int(np.clip(int(settings.get("exposure", 156)), 10, 500))
        cap.set(cv2.CAP_PROP_BRIGHTNESS, bright)
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 3 if auto_exp else 1)
        if not auto_exp:
            cap.set(cv2.CAP_PROP_EXPOSURE, exp_abs)
    except Exception:
        pass


class HybridCameraReceiver:
    def __init__(
        self,
        webcam_name: str = "C270",
        fallback_idx: int = 8,
        use_internal_ros: bool = True,
        cam_settings: dict = None,
    ):
        self.latest_bgr = None
        self.last_frame_monotonic = 0.0
        self.latest_depth = None
        self._smooth_depth = None
        self._active_depth_topic = None
        self._depth_err_logged = False
        self._depth_first_logged = False
        self.webcam_idx = find_webcam_index(webcam_name, fallback_idx)
        self.webcam_ok = False
        self.depth_ok = False
        self._cam_settings = dict(cam_settings) if cam_settings else None
        self._pending_cam_props = None

        self._running = True
        self._cap = cv2.VideoCapture(self.webcam_idx, cv2.CAP_V4L2)
        if self._cap.isOpened():
            self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.webcam_ok = True
            if self._cam_settings is not None:
                self.apply_camera_settings(self._cam_settings)
            self._cam_thread = threading.Thread(target=self._webcam_loop, daemon=True)
            self._cam_thread.start()
        else:
            self._cam_thread = None

        depth_topics = [
            "/camera/camera/depth/image_rect_raw",
            "/camera/depth/image_rect_raw",
            "/camera/camera/aligned_depth_to_color/image_raw",
            "/camera/aligned_depth_to_color/image_raw",
            "/camera/camera/depth/image_raw",
            "/camera/depth/image_raw",
        ]
        self._topic_priority = {t: idx for idx, t in enumerate(depth_topics)}
        self.bridge = CvBridge() if (HAS_ROS2 and CvBridge is not None) else None
        self.node = None
        self._depth_subs = []
        if HAS_ROS2 and use_internal_ros:
            if not rclpy.ok():
                rclpy.init()
            self.node = rclpy.create_node("sand_golf_depth_only_node")
            qos_arg = qos_profile_sensor_data if qos_profile_sensor_data is not None else 5
            for d_topic in depth_topics:
                self._depth_subs.append(
                    self.node.create_subscription(Image, d_topic, lambda msg, t=d_topic: self._on_depth(msg, t), qos_arg)
                )

    def apply_camera_settings(self, settings: dict):
        if not isinstance(settings, dict):
            return
        self._cam_settings = dict(settings)
        if not self.webcam_ok:
            return
        if not apply_v4l2_camera_settings(self.webcam_idx, self._cam_settings):
            self._pending_cam_props = dict(self._cam_settings)

    def _webcam_loop(self):
        while self._running and self._cap is not None and self._cap.isOpened():
            pending = self._pending_cam_props
            if pending is not None:
                self._pending_cam_props = None
                apply_cap_camera_settings(self._cap, pending)
            ret, frame = self._cap.read()
            if ret and frame is not None:
                self.latest_bgr = frame
                self.last_frame_monotonic = time.monotonic()
            else:
                time.sleep(0.01)

    def _on_depth(self, depth_msg, topic_name: str):
        prio = self._topic_priority.get(topic_name, 99)
        if self._active_depth_topic is None or (
            prio < self._topic_priority.get(self._active_depth_topic, 99)
        ):
            self._active_depth_topic = topic_name
            self._smooth_depth = None
        if topic_name != self._active_depth_topic:
            return
        try:
            d_arr = _decode_depth_image_msg(depth_msg, self.bridge)
            d_rot = cv2.rotate(d_arr, cv2.ROTATE_180).astype(np.float32)
            if self._smooth_depth is None or self._smooth_depth.shape != d_rot.shape:
                self._smooth_depth = d_rot
            else:
                v_new = (d_rot > 200.0) & (d_rot < 1500.0)
                v_old = (self._smooth_depth > 200.0) & (self._smooth_depth < 1500.0)
                both = v_new & v_old
                only_new = v_new & (~v_old)
                self._smooth_depth[both] = 0.80 * self._smooth_depth[both] + 0.20 * d_rot[both]
                self._smooth_depth[only_new] = d_rot[only_new]
            self.latest_depth = self._smooth_depth.copy()
            self.depth_ok = True
            if not self._depth_first_logged:
                self._depth_first_logged = True
                print(
                    f"[RealSense] Depth 수신 시작: {topic_name} ({d_rot.shape[1]}x{d_rot.shape[0]}, enc={getattr(depth_msg, 'encoding', '?')})",
                    flush=True,
                )
        except Exception as exc:
            if not self._depth_err_logged:
                self._depth_err_logged = True
                print(f"[RealSense] Depth 디코딩 오류 ({topic_name}): {exc}", flush=True)

    def poll_ros(self):
        if self.node is not None and rclpy.ok():
            rclpy.spin_once(self.node, timeout_sec=0.001)

    def shutdown(self):
        self._running = False
        if self._cam_thread is not None:
            self._cam_thread.join(timeout=0.3)
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        if self.node is not None:
            try:
                self.node.destroy_node()
            except Exception:
                pass
            self.node = None

class Cam2DebugDashboard(QWidget):
    """음성 대시보드와 동일한 도킹/플로팅 패널 형태의 CAM2 실시간 공 추적 디버그 대시보드."""

    ai_color_changed = pyqtSignal(str)

    VIEW_NAMES = (
        "01 ROI",
        "02 Gates",
        "03 Green suppression",
        "04 Canny",
        "05 Hough candidates",
        "06 White mask",
        "07 Gate occlusion",
        "08 Gate search",
        "09 Final",
    )
    EXTRA_VIEW_NAMES = ("10 AI Color Mask",)
    AI_COLOR_CHOICES = (
        ("보라 (PURPLE) ★기본", "PURPLE"),
        ("주황 (ORANGE)", "ORANGE"),
        ("하늘 (CYAN)", "CYAN"),
        ("갈색 (BROWN)", "BROWN"),
        ("보라+하늘 동시 비교", "BOTH"),
        ("보라+하늘+갈색 비교", "TEST_3"),
    )

    def __init__(self, parent=None, on_rescan=None):
        super().__init__(parent)
        self._on_rescan = on_rescan
        self._last_mode_tag = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(6)
        self.lbl_state_badge = QLabel("CAM2: IDLE")
        self.lbl_mode_badge = QLabel("MODE: -")
        self.lbl_perf_badge = QLabel("0.0 ms")
        for b_lbl in (self.lbl_state_badge, self.lbl_mode_badge, self.lbl_perf_badge):
            b_lbl.setStyleSheet(
                "background-color: #1e293b; color: #e2e8f0; border: 1px solid #334155;"
                "border-radius: 5px; padding: 3px 8px; font-weight: bold; font-size: 11px;"
            )
            badge_row.addWidget(b_lbl)
        badge_row.addStretch(1)
        layout.addLayout(badge_row)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(6)
        lbl_mode = QLabel("뷰:")
        lbl_mode.setStyleSheet("font-weight: bold;")
        self.cmb_view = QComboBox()
        self.cmb_view.addItem("전체 9단계 (3×3)")
        for name in self.VIEW_NAMES + self.EXTRA_VIEW_NAMES:
            self.cmb_view.addItem(name)

        self.btn_rescan = QPushButton("↻ 게이트 재스캔")
        self.btn_rescan.setStyleSheet("padding: 4px 10px; font-weight: bold;")
        self.btn_rescan.clicked.connect(self._handle_rescan)

        ctrl_row.addWidget(lbl_mode)
        ctrl_row.addWidget(self.cmb_view, 1)
        ctrl_row.addWidget(self.btn_rescan)
        layout.addLayout(ctrl_row)

        color_row = QHBoxLayout()
        color_row.setSpacing(6)
        lbl_ai_col = QLabel("AI 공 테스트:")
        lbl_ai_col.setStyleSheet("font-weight: bold;")
        self.cmb_ai_color = QComboBox()
        for label_txt, key in self.AI_COLOR_CHOICES:
            self.cmb_ai_color.addItem(label_txt, key)
        self.cmb_ai_color.currentIndexChanged.connect(self._on_ai_color_changed)
        color_row.addWidget(lbl_ai_col)
        color_row.addWidget(self.cmb_ai_color, 1)
        layout.addLayout(color_row)

        self.lbl_telemetry = QLabel("CAM2 대기 중...")
        self.lbl_telemetry.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold;")
        layout.addWidget(self.lbl_telemetry)

        self.lbl_canvas = QLabel("CAM2 디버그 영상 대기 중...")
        self.lbl_canvas.setAlignment(Qt.AlignCenter)
        self.lbl_canvas.setMinimumSize(320, 260)
        self.lbl_canvas.setStyleSheet(
            "background-color: #0f172a; color: #cbd5e1; border: 1px solid #334155; border-radius: 6px;"
        )
        layout.addWidget(self.lbl_canvas, 1)

        log_hdr = QHBoxLayout()
        lbl_log = QLabel("CAM2 추적 디버그 로그")
        lbl_log.setStyleSheet("font-weight: bold; font-size: 11px;")
        self.btn_clear_log = QPushButton("지우기")
        self.btn_clear_log.setFixedWidth(56)
        self.btn_clear_log.clicked.connect(lambda: self.debug_log_view.clear())
        log_hdr.addWidget(lbl_log)
        log_hdr.addStretch(1)
        log_hdr.addWidget(self.btn_clear_log)
        layout.addLayout(log_hdr)

        self.debug_log_view = QTextEdit()
        self.debug_log_view.setReadOnly(True)
        self.debug_log_view.document().setMaximumBlockCount(120)
        self.debug_log_view.setFixedHeight(92)
        self.debug_log_view.setStyleSheet(
            "background-color: #0b1220; color: #cbd5e1; border: 1px solid #334155; font-size: 11px;"
        )
        self.debug_log_view.setPlaceholderText("CAM2 검출 모드 전환, 좌표 및 게이트 재스캔 로그가 표시됩니다.")
        layout.addWidget(self.debug_log_view)

    def selected_ai_color(self) -> str:
        val = self.cmb_ai_color.currentData() if hasattr(self, "cmb_ai_color") else None
        return str(val or "PURPLE")

    def _on_ai_color_changed(self, _idx: int) -> None:
        code = self.selected_ai_color()
        self.append_log(f"AI 공 색상 테스트 모드 변경: {self.cmb_ai_color.currentText()} ({code})")
        self.ai_color_changed.emit(code)

    def _handle_rescan(self):
        self.append_log("게이트 마스크 수동 재스캔 요청")
        if callable(self._on_rescan):
            self._on_rescan()

    def append_log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.debug_log_view.append(f"[{ts}] {msg}")

    def _compose_mosaic(self, views: dict) -> np.ndarray:
        tile_w, tile_h = 260, 185
        canvas = np.full((tile_h * 3, tile_w * 3, 3), (15, 23, 42), dtype=np.uint8)
        for idx, name in enumerate(self.VIEW_NAMES):
            img = views.get(name)
            r, c = divmod(idx, 3)
            x0, y0 = c * tile_w, r * tile_h
            if img is None or img.size == 0:
                continue
            ih, iw = img.shape[:2]
            sc = min((tile_w - 4) / float(max(iw, 1)), (tile_h - 22) / float(max(ih, 1)))
            rw = max(1, int(round(iw * sc)))
            rh = max(1, int(round(ih * sc)))
            resized = cv2.resize(img, (rw, rh), interpolation=cv2.INTER_LINEAR)
            px = x0 + (tile_w - rw) // 2
            py = y0 + 18 + ((tile_h - 18) - rh) // 2
            canvas[py : py + rh, px : px + rw] = resized
            cv2.rectangle(canvas, (x0, y0), (x0 + tile_w - 1, y0 + 18), (30, 41, 59), -1)
            cv2.putText(canvas, name, (x0 + 6, y0 + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (253, 224, 71), 1, cv2.LINE_AA)
            cv2.rectangle(canvas, (x0, y0), (x0 + tile_w - 1, y0 + tile_h - 1), (51, 65, 85), 1)
        return canvas

    def update_views(self, views: dict, status_text: str, badge_info: dict = None):
        self.lbl_telemetry.setText(status_text)
        info = badge_info or {}
        found = bool(info.get("found", False))
        mode = str(info.get("mode", "-"))
        elapsed_ms = float(info.get("elapsed_ms", 0.0))
        conf = float(info.get("conf", 0.0))

        state_txt = "CAM2: FOUND" if found else "CAM2: WAIT"
        state_col = "#16a34a" if found else "#64748b"
        self.lbl_state_badge.setText(state_txt)
        self.lbl_state_badge.setStyleSheet(
            f"background-color: {state_col}; color: #ffffff; border-radius: 5px; padding: 3px 8px; font-weight: bold; font-size: 11px;"
        )
        self.lbl_mode_badge.setText(f"MODE: {mode} ({conf:.2f})")
        self.lbl_perf_badge.setText(f"{elapsed_ms:.1f} ms")

        if mode != self._last_mode_tag and views:
            self._last_mode_tag = mode
            self.append_log(status_text)

        if not views:
            self.lbl_canvas.setPixmap(QPixmap())
            self.lbl_canvas.setText(status_text)
            return

        sel = self.cmb_view.currentText()
        if sel == "전체 9단계 (3×3)":
            canvas = self._compose_mosaic(views)
        else:
            img = views.get(sel)
            if img is None or img.size == 0:
                return
            canvas = img

        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        qimg = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg)
        target_sz = self.lbl_canvas.size()
        if target_sz.width() > 32 and target_sz.height() > 32:
            pix = pix.scaled(target_sz, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.lbl_canvas.setText("")
        self.lbl_canvas.setPixmap(pix)

    def set_cam1_fallback_status(self, xy_mm):
        """CAM2 미검출 시 CAM1 폴백 스캔 성공 상태를 대시보드 배지/로그에 반영한다."""
        msg = f"CAM2 미검출 → CAM1 스캔 폴백 | mm=({xy_mm[0]:.1f},{xy_mm[1]:.1f})"
        self.lbl_state_badge.setText("CAM1: FALLBACK")
        self.lbl_state_badge.setStyleSheet(
            "background-color: #d97706; color: #ffffff; border-radius: 5px; padding: 3px 8px; font-weight: bold; font-size: 11px;"
        )
        self.lbl_telemetry.setText(msg)
        if self._last_mode_tag != "CAM1_FALLBACK":
            self._last_mode_tag = "CAM1_FALLBACK"
            self.append_log(msg)


class SettingsDialog(QDialog):
    def __init__(
        self,
        current_res: str,
        current_vol: int,
        parent=None,
        cam_settings=None,
        on_cam_change=None,
        cam2_debug_enabled: bool = False,
        on_debug_change=None,
        sfx_volume: int = None,
        tts_volume: int = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("환경 설정 (해상도 · 사운드 · 웹캠)")
        self.setFixedWidth(360)
        self._on_cam_change = on_cam_change
        self._on_debug_change = on_debug_change
        if cam2_debug_enabled is False and parent is not None and hasattr(parent, "_is_cam2_debug_visible"):
            cam2_debug_enabled = bool(parent._is_cam2_debug_visible())
        self._debug_open = bool(cam2_debug_enabled)
        cam_cfg = dict(cam_settings or {})
        init_bright = int(np.clip(int(cam_cfg.get("brightness", 128)), 0, 255))
        init_auto_exp = bool(cam_cfg.get("auto_exposure", True))
        init_exp = int(np.clip(int(cam_cfg.get("exposure", 156)), 10, 500))

        layout = QVBoxLayout(self)

        lbl_res = QLabel("창 해상도 선택:")
        lbl_res.setStyleSheet("font-weight: bold;")
        layout.addWidget(lbl_res)

        self.cmb_res = QComboBox()
        self.cmb_res.addItems(["1280x720", "1600x900", "1920x1080"])
        idx = self.cmb_res.findText(current_res)
        if idx >= 0:
            self.cmb_res.setCurrentIndex(idx)
        layout.addWidget(self.cmb_res)
        layout.addSpacing(12)

        init_bgm = int(np.clip(int(current_vol), 0, 100))
        init_sfx = int(np.clip(int(current_vol if sfx_volume is None else sfx_volume), 0, 100))
        init_tts = int(np.clip(int(85 if tts_volume is None else tts_volume), 0, 100))

        self.sld_vol, self.lbl_vol_val = self._add_volume_slider(layout, "배경음악 (BGM):", init_bgm)
        self.sld_sfx_vol, self.lbl_sfx_vol_val = self._add_volume_slider(layout, "효과음 (캐릭터 · 샷):", init_sfx)
        self.sld_tts_vol, self.lbl_tts_vol_val = self._add_volume_slider(layout, "AI 비서 목소리 (로키):", init_tts)
        layout.addSpacing(12)

        cam_hdr = QHBoxLayout()
        lbl_cam_title = QLabel("웹캠 밝기 (CAM1 · CAM2 동시):")
        lbl_cam_title.setStyleSheet("font-weight: bold;")
        self.lbl_bright_val = QLabel(str(init_bright))
        self.lbl_bright_val.setStyleSheet("font-weight: bold; color: #0284c7;")
        btn_cam_reset = QPushButton("기본값")
        btn_cam_reset.setFixedHeight(22)
        btn_cam_reset.setStyleSheet("padding: 2px 8px; font-size: 11px;")
        btn_cam_reset.clicked.connect(self._reset_cam_defaults)
        cam_hdr.addWidget(lbl_cam_title)
        cam_hdr.addStretch()
        cam_hdr.addWidget(self.lbl_bright_val)
        cam_hdr.addWidget(btn_cam_reset)
        layout.addLayout(cam_hdr)

        self.sld_bright = QSlider(Qt.Horizontal)
        self.sld_bright.setRange(0, 255)
        self.sld_bright.setSingleStep(4)
        self.sld_bright.setPageStep(16)
        self.sld_bright.setValue(init_bright)
        self.sld_bright.valueChanged.connect(self._on_cam_ui_changed)
        layout.addWidget(self.sld_bright)

        exp_hdr = QHBoxLayout()
        self.chk_manual_exp = QCheckBox("수동 노출 고정 (빛번짐·노란색 오검출 감소)")
        self.chk_manual_exp.setChecked(not init_auto_exp)
        self.chk_manual_exp.toggled.connect(self._on_cam_ui_changed)
        self.lbl_exp_val = QLabel("자동" if init_auto_exp else str(init_exp))
        self.lbl_exp_val.setStyleSheet("font-weight: bold; color: #0284c7;")
        exp_hdr.addWidget(self.chk_manual_exp)
        exp_hdr.addStretch()
        exp_hdr.addWidget(self.lbl_exp_val)
        layout.addLayout(exp_hdr)

        self.sld_exp = QSlider(Qt.Horizontal)
        self.sld_exp.setRange(10, 500)
        self.sld_exp.setSingleStep(5)
        self.sld_exp.setPageStep(20)
        self.sld_exp.setValue(init_exp)
        self.sld_exp.setEnabled(not init_auto_exp)
        self.sld_exp.valueChanged.connect(self._on_cam_ui_changed)
        layout.addWidget(self.sld_exp)
        layout.addSpacing(10)

        self.btn_cam2_debug = QPushButton(
            "📷 CAM2 디버그 대시보드 닫기" if self._debug_open else "📷 CAM2 디버그 대시보드 열기",
            self,
        )
        self.btn_cam2_debug.setStyleSheet(
            "background-color: #1e293b; color: #f8fafc; font-weight: bold; padding: 7px; border-radius: 5px;"
        )
        self.btn_cam2_debug.clicked.connect(self._on_debug_btn_clicked)
        layout.addWidget(self.btn_cam2_debug)
        layout.addSpacing(8)

        btn_row = QHBoxLayout()
        btn_ok = QPushButton("적용")
        btn_ok.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 6px; border-radius: 5px;"
        )
        btn_cancel = QPushButton("취소")
        btn_cancel.setStyleSheet("padding: 6px;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

    def _on_cam_ui_changed(self, *_args):
        bright = int(self.sld_bright.value())
        manual = bool(self.chk_manual_exp.isChecked())
        exp_val = int(self.sld_exp.value())
        self.lbl_bright_val.setText(str(bright))
        self.sld_exp.setEnabled(manual)
        self.lbl_exp_val.setText(str(exp_val) if manual else "자동")
        if callable(self._on_cam_change):
            self._on_cam_change(self.selected_cam_settings())

    def _reset_cam_defaults(self):
        self.sld_bright.blockSignals(True)
        self.chk_manual_exp.blockSignals(True)
        self.sld_exp.blockSignals(True)
        self.sld_bright.setValue(128)
        self.chk_manual_exp.setChecked(False)
        self.sld_exp.setValue(156)
        self.sld_bright.blockSignals(False)
        self.chk_manual_exp.blockSignals(False)
        self.sld_exp.blockSignals(False)
        self._on_cam_ui_changed()

    @staticmethod
    def _update_vol_label(label: QLabel, val: int) -> None:
        if val <= 0:
            label.setText("음소거 (0%)")
            label.setStyleSheet("font-weight: bold; color: #dc2626;")
        else:
            label.setText(f"{val}%")
            label.setStyleSheet("font-weight: bold; color: #16a34a;")

    def _add_volume_slider(self, parent_layout, title: str, init_val: int):
        hdr = QHBoxLayout()
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-weight: bold;")
        lbl_val = QLabel()
        self._update_vol_label(lbl_val, init_val)
        hdr.addWidget(lbl_title)
        hdr.addStretch()
        hdr.addWidget(lbl_val)
        parent_layout.addLayout(hdr)

        sld = QSlider(Qt.Horizontal)
        sld.setRange(0, 100)
        sld.setSingleStep(5)
        sld.setPageStep(10)
        sld.setValue(int(np.clip(init_val, 0, 100)))
        sld.valueChanged.connect(lambda v, target=lbl_val: self._update_vol_label(target, v))
        parent_layout.addWidget(sld)
        parent_layout.addSpacing(6)
        return sld, lbl_val

    def _on_vol_changed(self, val: int):
        self._update_vol_label(self.lbl_vol_val, val)

    def selected_settings(self):
        text = self.cmb_res.currentText()
        w, h = map(int, text.split("x"))
        return text, w, h, int(self.sld_vol.value())

    def selected_audio_settings(self) -> dict:
        return {
            "bgm_volume": int(self.sld_vol.value()),
            "sfx_volume": int(self.sld_sfx_vol.value()),
            "tts_volume": int(self.sld_tts_vol.value()),
        }

    def _on_debug_btn_clicked(self):
        new_state = not self._debug_open
        if callable(self._on_debug_change):
            self._on_debug_change(new_state)
        elif self.parent() is not None and hasattr(self.parent(), "_set_cam2_debug_enabled"):
            self.parent()._set_cam2_debug_enabled(new_state)
        self._debug_open = bool(
            self.parent()._is_cam2_debug_visible()
            if (self.parent() is not None and hasattr(self.parent(), "_is_cam2_debug_visible"))
            else new_state
        )
        self.btn_cam2_debug.setText(
            "📷 CAM2 디버그 대시보드 닫기" if self._debug_open else "📷 CAM2 디버그 대시보드 열기"
        )

    def selected_debug_enabled(self) -> bool:
        return bool(self._debug_open)

    def selected_cam_settings(self) -> dict:
        return {
            "brightness": int(self.sld_bright.value()),
            "auto_exposure": not bool(self.chk_manual_exp.isChecked()),
            "exposure": int(self.sld_exp.value()),
        }
