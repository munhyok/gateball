#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""카메라 수신기(C270 웹캠 + ROS2 RealSense Depth), 환경설정 다이얼로그, 전용 인터랙터"""

import os
import threading
import time
import cv2
import numpy as np
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSlider, QPushButton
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

    # 기본값: 16UC1 / mono16 (mm 단위 uint16)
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

class HybridCameraReceiver:
    def __init__(self, webcam_name: str = "C270", fallback_idx: int = 8, use_internal_ros: bool = True):
        self.latest_bgr = None
        self._fresh_bgr_sample = None  # AI_SOLO_FRESH_SCAN_STEP1
        self.latest_depth = None
        self._smooth_depth = None
        self._active_depth_topic = None
        self._depth_err_logged = False
        self._depth_first_logged = False
        self.webcam_idx = find_webcam_index(webcam_name, fallback_idx)
        self.webcam_ok = False
        self.depth_ok = False

        self._running = True
        self._cap = cv2.VideoCapture(self.webcam_idx, cv2.CAP_V4L2)
        if self._cap.isOpened():
            self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.webcam_ok = True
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

    def _webcam_loop(self):
        while self._running and self._cap is not None and self._cap.isOpened():
            ret, frame = self._cap.read()
            if ret and frame is not None:
                self.latest_bgr = frame
                self._fresh_bgr_sample = (frame, time.monotonic())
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

class SettingsDialog(QDialog):
    def __init__(self, current_res: str, current_vol: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("환경 설정 (해상도 & 사운드)")
        self.setFixedWidth(310)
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
        layout.addSpacing(14)

        vol_hdr = QHBoxLayout()
        lbl_vol_title = QLabel("배경음악 / 효과음 소리 크기:")
        lbl_vol_title.setStyleSheet("font-weight: bold;")
        self.lbl_vol_val = QLabel(f"{current_vol}%" if current_vol > 0 else "음소거 (0%)")
        self.lbl_vol_val.setStyleSheet("font-weight: bold; color: #16a34a;")
        vol_hdr.addWidget(lbl_vol_title)
        vol_hdr.addStretch()
        vol_hdr.addWidget(self.lbl_vol_val)
        layout.addLayout(vol_hdr)

        self.sld_vol = QSlider(Qt.Horizontal)
        self.sld_vol.setRange(0, 100)
        self.sld_vol.setSingleStep(5)
        self.sld_vol.setPageStep(10)
        self.sld_vol.setValue(int(np.clip(current_vol, 0, 100)))
        self.sld_vol.valueChanged.connect(self._on_vol_changed)
        layout.addWidget(self.sld_vol)
        layout.addSpacing(16)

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

    def _on_vol_changed(self, val: int):
        if val <= 0:
            self.lbl_vol_val.setText("음소거 (0%)")
            self.lbl_vol_val.setStyleSheet("font-weight: bold; color: #dc2626;")
        else:
            self.lbl_vol_val.setText(f"{val}%")
            self.lbl_vol_val.setStyleSheet("font-weight: bold; color: #16a34a;")

    def selected_settings(self):
        text = self.cmb_res.currentText()
        w, h = map(int, text.split("x"))
        return text, w, h, int(self.sld_vol.value())
