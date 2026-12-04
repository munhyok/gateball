#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gate confirmation -> tree/rock scan -> explicit operator review -> game scene.

Camera ownership remains with the existing game receivers. Worker inference
uses copied raw CAM1 frames and never takes over /dev/video*. Qt/VTK updates
happen only on the main thread. Cancellation discards stale results.
"""
from __future__ import annotations

import copy
import time
from pathlib import Path

import cv2
import numpy as np
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QMessageBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from plant_scan_core import (
    MAP_MM, ScanConfig, calibration_signature, load_config,
    resolve_model_path, save_scan,
)
from plant_scan_worker import PlantScanWorker
from plant_rendering import add_detected_plants


class PlantScanMixin:
    def _init_plant_scan(self):
        self.plant_scan_config = ScanConfig()
        self.detected_plants = []
        self.locked_plants = []
        self.plants_confirmed = False
        self._plant_scan_result = None
        self._plant_scan_signature = None
        self._plant_preview_bgr = None
        self._plant_scan_state = "idle"
        self._plant_scan_message = "아직 식물·암초를 스캔하지 않았습니다."
        self._plant_scan_serial = 0
        self._plant_worker = None
        self._plant_restart_pending = False
        self._plant_close_pending = False
        self._plant_after_review = "ball_5pts"
        self._plant_frames = []
        self._plant_last_raw_ref = None
        self._plant_capture_timer = QTimer(self)
        self._plant_capture_timer.timeout.connect(self._collect_plant_frame)

    def _cancel_plant_scan(self, clear=True):
        self._plant_scan_serial += 1
        self._plant_restart_pending = False
        self._plant_capture_timer.stop()
        self._plant_frames = []
        self._plant_last_raw_ref = None
        worker = self._plant_worker
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
        if clear:
            self.plants_confirmed = False
            self.locked_plants = []
            self.detected_plants = []
            self._plant_scan_result = None
            self._plant_scan_signature = None
            self._plant_preview_bgr = None
            self._plant_scan_state = "idle"
            self._play_scene_built = False

    def _plant_camera_context(self):
        frame, real, tag, _, _, _ = self.get_logical_cam_streams()
        if not real or frame is None or frame.size == 0:
            raise RuntimeError("실제 CAM1 영상이 없습니다. 카메라 연결/스왑을 확인하세요. 가짜 영상은 인식에 사용하지 않습니다.")
        receiver = self.cam2 if self.swap_webcams else self.cam
        stamp = float(getattr(receiver, "last_frame_monotonic", 0.0))
        if stamp <= 0 or time.monotonic() - stamp > self.plant_scan_config.max_frame_age_s:
            raise RuntimeError("CAM1 영상 갱신이 멈췄습니다. 카메라 연결을 확인하고 다시 스캔하세요.")
        signature = calibration_signature(self.pts, frame.shape, self.swap_webcams, tag)
        return frame, signature

    def _enter_plant_scan_step(self):
        self.calib_mode = "webcam"
        self._update_step_badges(4)
        self._set_papa_stage_animated("papa2")
        self.btn_wizard_retry.setText("다시 스캔")
        self.btn_wizard_sub2.hide()
        self._start_plant_scan()

    def _plant_status(self, message, ready=False):
        self._plant_scan_message = message
        if self.stack.currentWidget() is self.setup_page and self.setup_wizard_step == "plants":
            self._set_papa_dialog("STEP 5 · 식물·암초 인식", message, praise_mode=ready)
            self._style_confirm_button(ready, "결과 확인·확정" if ready else "인식 대기")
            self.btn_wizard_sub2.setText("인식 목록")
            self.btn_wizard_sub2.setVisible(self._plant_scan_result is not None)
        print(f"[PlantScan] {message}", flush=True)

    def _start_plant_scan(self):
        self._cancel_plant_scan(clear=True)
        if self._plant_worker is not None and self._plant_worker.isRunning():
            self._plant_restart_pending = True
            self._plant_status("이전 분석을 중단한 뒤 새 영상을 수집합니다.")
            return
        try:
            self.plant_scan_config = load_config(self.base_dir)
            if not np.isclose(float(self.size_mm), MAP_MM):
                raise ValueError("이 통합본의 스캔/스윙 좌표는 450×450mm 경기장 기준입니다.")
            model_path = resolve_model_path(self.base_dir, self.plant_scan_config)
            if not model_path.is_file():
                raise FileNotFoundError(f"모델을 찾지 못했습니다: {model_path}")
            _, self._plant_scan_signature = self._plant_camera_context()
            self._plant_scan_model_path = model_path
            self._plant_capture_started = time.monotonic()
            self._plant_scan_state = "collecting"
            self._plant_status("나무·암초를 모두 놓고 손/로봇을 시야 밖에 두세요. 인식 중에는 배치를 움직이지 마세요.")
            self._render_setup_preview()
            self._plant_capture_timer.start(self.plant_scan_config.sample_interval_ms)
            self._collect_plant_frame()
        except Exception as exc:
            self._plant_scan_error(self._plant_scan_serial, str(exc))

    def _collect_plant_frame(self):
        if self._is_closing or self._plant_close_pending or self.stack.currentWidget() is not self.setup_page or self.setup_wizard_step != "plants":
            self._cancel_plant_scan(clear=True)
            return
        try:
            if time.monotonic() - self._plant_capture_started > self.plant_scan_config.capture_timeout_s:
                raise RuntimeError("새 CAM1 프레임 수집 시간이 초과됐습니다. 영상 갱신과 연결을 확인하세요.")
            frame, signature = self._plant_camera_context()
            if signature != self._plant_scan_signature:
                raise RuntimeError("스캔 중 카메라/해상도/모서리가 바뀌었습니다. 경기장 경계를 다시 확인하세요.")
            if frame is self._plant_last_raw_ref:
                return  # A frozen capture must not count as three observations.
            self._plant_last_raw_ref = frame
            self._plant_frames.append(frame.copy())
            count = len(self._plant_frames)
            if count < self.plant_scan_config.scan_frames:
                self._plant_status(f"CAM1 영상 수집 {count}/{self.plant_scan_config.scan_frames} · 배치를 움직이지 마세요.")
                return
            self._plant_capture_timer.stop()
            frames = self._plant_frames
            self._plant_frames = []
            self._plant_last_raw_ref = None
            self._plant_scan_state = "inferencing"
            worker = PlantScanWorker(self._plant_scan_serial, frames,
                                     np.asarray(self.pts, dtype=np.float32).copy(),
                                     self.plant_scan_config, self._plant_scan_model_path, self)
            self._plant_worker = worker
            worker.progress.connect(self._plant_scan_progress)
            worker.failed.connect(self._plant_scan_error)
            worker.result_ready.connect(self._plant_scan_finished)
            worker.finished.connect(self._plant_thread_finished)
            worker.start()
        except Exception as exc:
            self._plant_scan_error(self._plant_scan_serial, str(exc))

    def _plant_scan_progress(self, serial, message):
        if serial == self._plant_scan_serial and not self._plant_close_pending:
            self._plant_status(message)

    def _plant_scan_error(self, serial, message):
        if serial != self._plant_scan_serial or self._plant_close_pending:
            return
        self._plant_capture_timer.stop()
        self._plant_frames = []
        self.plants_confirmed = False
        self._plant_scan_state = "error"
        self._plant_status(f"인식 실패: {message} · 해결 후 [다시 스캔]을 누르세요.")

    def _plant_scan_finished(self, serial, result):
        if serial != self._plant_scan_serial or self._is_closing or self._plant_close_pending:
            return
        if self.stack.currentWidget() is not self.setup_page or self.setup_wizard_step != "plants":
            return
        try:
            _, signature = self._plant_camera_context()
            if signature != self._plant_scan_signature:
                raise RuntimeError("카메라 보정이 바뀌었습니다. 다시 스캔하세요.")
            self._plant_scan_result = result
            self.detected_plants = result["objects"]
            self._plant_preview_bgr = result["preview_bgr"]
            self._plant_scan_state = "review"
            self._render_setup_preview()
            tree, rock = result["counts"].get("tree", 0), result["counts"].get("rock", 0)
            unstable = len(result["unstable_objects"])
            self._plant_status(
                f"나무 {tree}개 · 암초 {rock}개 / 불안정 후보 {unstable}개 제외. "
                "실제 개수·위치를 비교하세요. 누락/변경 시 다시 스캔하세요.", ready=True)
        except Exception as exc:
            self._plant_scan_error(serial, str(exc))

    def _plant_thread_finished(self):
        worker = self.sender()
        if worker is self._plant_worker:
            self._plant_worker = None
        if worker is not None:
            worker.deleteLater()
        if self._plant_close_pending:
            QTimer.singleShot(0, self.close)
        elif self._plant_restart_pending and self.stack.currentWidget() is self.setup_page and self.setup_wizard_step == "plants":
            self._plant_restart_pending = False
            QTimer.singleShot(0, self._start_plant_scan)

    def _plant_review_dialog(self, allow_accept=False):
        result = self._plant_scan_result
        if result is None:
            return False
        dialog = QDialog(self)
        dialog.setWindowTitle("식물·암초 인식 결과 — 실제 배치와 비교")
        dialog.resize(780, 430)
        layout = QVBoxLayout(dialog)
        summary = QLabel(
            f'나무 {result["counts"].get("tree", 0)}개 · 암초 {result["counts"].get("rock", 0)}개\n'
            "좌표: 경기장 중심 (0,0), 오른쪽 +X, 위쪽 +Y, 단위 mm.\n"
            "높이/입체 모양은 표시용입니다. 식물 종(소나무 등)이나 실제 높이를 측정한 결과가 아닙니다."
        )
        summary.setWordWrap(True)
        layout.addWidget(summary)
        rows = [(o, "채택") for o in result["objects"]]
        rows += [(o, "제외(불안정)") for o in result["unstable_objects"]]
        table = QTableWidget(len(rows), 8)
        table.setHorizontalHeaderLabels(["ID", "종류", "X (mm)", "Y (mm)", "신뢰도", "검출 프레임", "투영 면적", "상태"])
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        for row, (obj, state) in enumerate(rows):
            x, y = obj["centroid_mm"]
            values = [obj.get("id", "—"), obj["name_ko"], f"{x:.1f}", f"{y:.1f}",
                      f'{obj["confidence"]:.2f}', f'{obj["observed_frames"]}/{obj["total_frames"]}',
                      f'{obj["area_mm2"]:.1f} mm²', state]
            for col, val in enumerate(values):
                table.setItem(row, col, QTableWidgetItem(val))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(table)
        if not result["objects"]:
            note = QLabel("채택된 물체가 0개입니다. '실제로 없음'과 '미검출'은 다릅니다.\n실제 경기장에 물체가 있으면 확정하지 말고 재스캔하세요.")
            note.setWordWrap(True)
            layout.addWidget(note)
        if allow_accept:
            check = QCheckBox("실제 배치와 수량·좌표를 비교했고, 누락/이동이 없음을 확인했습니다.")
            layout.addWidget(check)
            buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            buttons.button(QDialogButtonBox.Ok).setText("이 배치로 확정")
            buttons.button(QDialogButtonBox.Cancel).setText("돌아가서 재확인")
            buttons.button(QDialogButtonBox.Ok).setEnabled(False)
            check.toggled.connect(buttons.button(QDialogButtonBox.Ok).setEnabled)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
        else:
            buttons = QDialogButtonBox(QDialogButtonBox.Close)
            buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog.exec_() == QDialog.Accepted

    def _show_plant_results(self):
        self._plant_review_dialog(allow_accept=False)

    def _confirm_plant_scan(self):
        if self._plant_scan_state != "review" or self._plant_scan_result is None:
            return
        serial = self._plant_scan_serial
        if not self._plant_review_dialog(allow_accept=True):
            return
        if serial != self._plant_scan_serial or self._is_closing:
            return
        try:
            _, signature = self._plant_camera_context()
            if signature != self._plant_scan_signature:
                raise RuntimeError("촬영 이후 보정이 바뀌었습니다. 다시 스캔하세요.")
            result = self._plant_scan_result
            metadata = dict(signature)
            metadata.update({"model_sha256": result["model_sha256"], "model_names": result["model_names"],
                             "homography_raw_cam1_to_map": result["homography_raw_cam1_to_map"],
                             "source": "live_cam1"})
            if bool(getattr(self, "_calibration_commit_pending", False)):
                self._pending_plant_scan_commit = (result, metadata, self.plant_scan_config)
            else:
                save_scan(Path(self.jsons_dir) / "locked_plants.json", result, metadata, self.plant_scan_config)
            self.locked_plants = copy.deepcopy(result["objects"])
            self.plants_confirmed = True
            self._play_scene_built = False
            if not bool(getattr(self, "_calibration_commit_pending", False)):
                # Nonessential preview save must not silently invalidate a successful JSON save.
                preview_path = Path(self.base_dir) / "images" / "plant_scan_last.png"
                if not cv2.imwrite(str(preview_path), result["preview_bgr"]):
                    print(f"[PlantScan] 미리보기 PNG 저장 실패: {preview_path}", flush=True)
            if self._plant_after_review == "start_game":
                self.enter_game_play_page()
            else:
                self._enter_wizard_step("ball_5pts")
        except Exception as exc:
            QMessageBox.warning(self, "식물 배치 확정 실패", str(exc))

    def _plant_start_allowed(self):
        if not self.plants_confirmed:
            return False
        try:
            _, signature = self._plant_camera_context()
            return signature == self._plant_scan_signature
        except Exception:
            return False

    def _require_plant_scan_before_play(self):
        if self._plant_start_allowed():
            return True
        self._plant_after_review = "start_game"
        self.stack.setCurrentWidget(self.setup_page)
        self._enter_wizard_step("plants")
        return False

    def _render_plant_scan_camera(self, live_bgr, out_w, out_h):
        image = self._plant_preview_bgr if self._plant_preview_bgr is not None else live_bgr
        if image is None:
            return np.full((out_h, out_w, 3), 25, np.uint8)
        h, w = image.shape[:2]
        scale = min(out_w / w, max(out_h - 38, 1) / h)
        rw, rh = max(1, int(w * scale)), max(1, int(h * scale))
        resized = cv2.resize(image, (rw, rh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((out_h, out_w, 3), (15, 23, 42), np.uint8)
        x0, y0 = (out_w - rw) // 2, 38 + max(0, (out_h - 38 - rh) // 2)
        canvas[y0:y0 + rh, x0:x0 + rw] = resized
        return canvas

    def _add_plants_to_plotter(self, plotter, preview=False):
        objects = self.detected_plants if preview and self.setup_wizard_step == "plants" else self.locked_plants
        if objects:
            add_detected_plants(plotter, objects, self._surface_z_mm, self.plant_scan_config,
                                prefix="setup_plant" if preview else "play_plant")

    def _draw_plant_minimap(self, canvas, mm_to_px):
        overlay = canvas.copy()
        for obj in self.locked_plants:
            poly = np.asarray([mm_to_px(float(x), float(y)) for x, y in obj["polygon_mm"]], dtype=np.int32)
            color = (70, 185, 70) if obj["name"] == "tree" else (170, 160, 155)
            cv2.fillPoly(overlay, [poly], color)
            cv2.polylines(overlay, [poly], True, color, 1, cv2.LINE_AA)
        cv2.addWeighted(canvas, .35, overlay, .65, 0, canvas)

    def _shutdown_plant_scan(self):
        """Do not destroy a live QThread or interrupt PyTorch native code mid-call."""
        self._plant_capture_timer.stop()
        self._plant_scan_serial += 1
        self._plant_restart_pending = False
        worker = self._plant_worker
        if worker is not None and worker.isRunning():
            self._plant_close_pending = True
            worker.requestInterruption()
            self.setEnabled(False)
            return False  # closeEvent ignores once; worker.finished schedules close().
        return True
