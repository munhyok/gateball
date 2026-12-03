#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Finite background inference job. Never opens a camera or touches a Qt widget."""
import cv2
from PyQt5.QtCore import QThread, pyqtSignal
from plant_scan_core import MAP_PX, aggregate_detections, annotate_top_view, file_sha256


class PlantScanWorker(QThread):
    result_ready = pyqtSignal(int, object)
    failed = pyqtSignal(int, str)
    progress = pyqtSignal(int, str)

    def __init__(self, serial, frames, corners, config, model_path, parent=None):
        super().__init__(parent)
        self.serial = serial
        self.frames = frames
        self.corners = corners
        self.config = config
        self.model_path = str(model_path)

    def run(self):
        try:
            if self.isInterruptionRequested():
                return
            from swing_check_seg import SegDetector, make_homography
            self.progress.emit(self.serial, "YOLO 분할 모델을 불러오고 있습니다.")
            detector = SegDetector(self.model_path, confidence=self.config.confidence,
                                   device=self.config.device, imgsz=self.config.imgsz)
            H = make_homography(self.corners)
            all_detections = []
            for i, frame in enumerate(self.frames):
                if self.isInterruptionRequested():
                    return
                self.progress.emit(self.serial, f"식물·암초 분석 중 ({i + 1}/{len(self.frames)})")
                all_detections.append(detector.detect(frame, H))
            if self.isInterruptionRequested():
                return
            result = aggregate_detections(all_detections, self.config)
            top = cv2.warpPerspective(self.frames[-1], H, (MAP_PX, MAP_PX))
            result["preview_bgr"] = annotate_top_view(top, result["objects"])
            result["model_names"] = detector.model.names
            result["model_sha256"] = file_sha256(self.model_path)
            result["homography_raw_cam1_to_map"] = H.tolist()
            if not self.isInterruptionRequested():
                self.result_ready.emit(self.serial, result)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(self.serial, f"{type(exc).__name__}: {exc}")
        finally:
            self.frames = []
