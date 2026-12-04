#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""6단계 위저드(①경계→②보조캠→③지형→④게이트→⑤식물·암초→⑥공확인) + 완료 시 일괄 저장 모듈"""

import os
import numpy as np
from PyQt5.QtCore import Qt, QTimer


class SetupWizardMixin:
    BALL_5PT_TARGETS = [
        ("좌상단", (-135.0, 135.0), "노란 원(좌상단 HERE!) 안에 공을 놓아주세요! 1초 유지 시 자동 넘어갑니다."),
        ("우상단", (135.0, 135.0), "좋아요! 이번엔 오른쪽 위(우상단 HERE!) 노란 원에 놓아보세요!"),
        ("우하단", (135.0, -135.0), "잘하고 계십니다! 오른쪽 아래(우하단 HERE!) 노란 원에 놓아보세요!"),
        ("좌하단", (-135.0, -135.0), "거의 다 왔습니다! 왼쪽 아래(좌하단 HERE!) 노란 원에 놓아보세요!"),
        ("중앙 근처", (0.0, -52.0), "마지막 보정! 골스틱 아래쪽(중앙 근처 HERE!) 노란 원에 놓아보세요!"),
    ]

    AUTO_CAM1_HOLD_SEC = 1.2
    AUTO_DEPTH_HOLD_SEC = 1.5
    AUTO_TERRAIN_PREVIEW_SEC = 0.85
    AUTO_GATES_HOLD_SEC = 1.2
    AUTO_CAM2_HOLD_SEC = 2.2
    AUTO_CAM2_MIN_CONF = 0.78
    AUTO_BALL_TARGET_HOLD_SEC = 1.0
    AUTO_BALL_TARGET_RADIUS_MM = 58.0
    AUTO_TEE_START_HOLD_SEC = 1.5

    # =========================================================================
    # 1. 저장 파일 백업 및 공 5지점 아핀 좌표 보정 모델
    # =========================================================================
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

    def _ball_affine_path(self) -> str:
        npys_dir = getattr(self, "npys_dir", os.path.dirname(getattr(self, "corners_path", "")))
        return os.path.join(npys_dir, "ball_affine_2x3.npy")

    def _load_ball_5pt_affine(self):
        p = self._ball_affine_path()
        if os.path.exists(p):
            try:
                mat = np.load(p)
                if mat.shape == (2, 3):
                    self._ball_affine_2x3 = mat.astype(np.float32)
                    self.ball_calib_done = True
                    return True
            except Exception:
                pass
        return False

    def _is_calibration_deferred(self) -> bool:
        return bool(getattr(self, "_calibration_commit_pending", False))

    def _sync_cam2_after_gates(self):
        if len(getattr(self, "pts2", [])) == 4 and hasattr(self, "_ensure_cam2_pts2_aligned_with_gates"):
            _, _, _, bgr2_c, real2_c, _ = self.get_logical_cam_streams()
            if real2_c and bgr2_c is not None:
                self._ensure_cam2_pts2_aligned_with_gates(
                    bgr2_c,
                    force=True,
                    save_disk=not self._is_calibration_deferred(),
                )

    def _commit_completed_calibration(self):
        """보정 마법사가 끝까지 완료되어 플레이에 진입할 때만 모든 보정 결과를 디스크에 저장한다."""
        from pathlib import Path
        import json
        import cv2
        import pyvista as pv
        from plant_scan_core import save_scan

        self._calibration_commit_pending = False

        if getattr(self, "pts_confirmed", False) and len(getattr(self, "pts", [])) == 4 and getattr(self, "corners_path", ""):
            try:
                np.save(self.corners_path, np.array(self.pts, dtype=np.float32))
            except Exception as exc:
                print(f"[Calibration] CAM1 저장 실패: {exc}", flush=True)

        c2_path = getattr(self, "corners2_path", "")
        if c2_path:
            if getattr(self, "pts2_confirmed", False) and len(getattr(self, "pts2", [])) == 4 and not getattr(self, "_cam2_skipped", False):
                try:
                    np.save(c2_path, np.array(self.pts2, dtype=np.float32))
                except Exception as exc:
                    print(f"[Calibration] CAM2 저장 실패: {exc}", flush=True)
            elif getattr(self, "_cam2_skipped", False) and os.path.exists(c2_path):
                try:
                    os.remove(c2_path)
                except Exception:
                    pass

        if getattr(self, "depth_pts_confirmed", False) and len(getattr(self, "depth_pts", [])) == 4 and getattr(self, "depth_corners_path", ""):
            try:
                np.save(self.depth_corners_path, np.array(self.depth_pts, dtype=np.float32))
            except Exception as exc:
                print(f"[Calibration] Depth ROI 저장 실패: {exc}", flush=True)

        pending_floor = getattr(self, "_pending_floor_zero", None)
        if pending_floor is not None and getattr(self, "floor_path", ""):
            floor_arr, floor_valid, floor_sig = pending_floor
            try:
                np.save(self.floor_path, floor_arr)
                np.savez_compressed(
                    self.floor_path + ".roi.npz",
                    floor_mm=floor_arr,
                    valid=floor_valid,
                    signature=np.array(floor_sig),
                )
            except Exception as exc:
                print(f"[Calibration] 바닥 영점 저장 실패: {exc}", flush=True)
            self._pending_floor_zero = None

        pending_tm = getattr(self, "_pending_terrain_tm", None)
        if pending_tm is not None and getattr(self, "terrain_ply_path", ""):
            try:
                pending_tm.export(self.terrain_ply_path)
                self._terrain_mesh = pv.read(self.terrain_ply_path)
            except Exception as exc:
                print(f"[Calibration] 지형 PLY 저장 실패: {exc}", flush=True)
            self._pending_terrain_tm = None

        if getattr(self, "locked_gates_pose_mm", None) and hasattr(self, "_save_locked_gates_to_disk"):
            self._save_locked_gates_to_disk()

        pending_plant = getattr(self, "_pending_plant_scan_commit", None)
        if pending_plant is not None:
            result, metadata, plant_cfg = pending_plant
            try:
                save_scan(Path(self.jsons_dir) / "locked_plants.json", result, metadata, plant_cfg)
                preview_path = Path(self.base_dir) / "images" / "plant_scan_last.png"
                if not cv2.imwrite(str(preview_path), result["preview_bgr"]):
                    print(f"[PlantScan] 미리보기 PNG 저장 실패: {preview_path}", flush=True)
            except Exception as exc:
                print(f"[Calibration] 식물 스캔 저장 실패: {exc}", flush=True)
            self._pending_plant_scan_commit = None

        mat = getattr(self, "_ball_affine_2x3", None)
        if mat is not None and len(getattr(self, "ball_calib_samples", [])) >= 4:
            try:
                np.save(self._ball_affine_path(), mat)
            except Exception:
                pass

        if getattr(self, "_pending_cam2_fb_dirty", False):
            fb_path = getattr(self, "cam2_fb_pairs_path", "")
            h_path = getattr(self, "cam2_H_path", "")
            if fb_path:
                try:
                    with open(fb_path, "w", encoding="utf-8") as f:
                        json.dump(getattr(self, "cam2_fb_pairs", []), f, indent=2)
                except Exception:
                    pass
            h_mat = getattr(self, "H_cam2_to_mm", None)
            if h_path:
                if h_mat is not None:
                    try:
                        np.save(h_path, h_mat)
                    except Exception:
                        pass
                elif os.path.exists(h_path):
                    try:
                        os.remove(h_path)
                    except Exception:
                        pass
            self._pending_cam2_fb_dirty = False

        self._refresh_saved_backups()

    def _fit_ball_5pt_affine(self):
        samples = getattr(self, "ball_calib_samples", [])
        if len(samples) < 3:
            self._ball_affine_2x3 = None
            return

        src = np.array([s[0] for s in samples], dtype=np.float32)
        dst = np.array([s[1] for s in samples], dtype=np.float32)

        if len(samples) >= 4:
            A = np.column_stack([src[:, 0], src[:, 1], np.ones(len(src), dtype=np.float32)])
            cx, _, _, _ = np.linalg.lstsq(A, dst[:, 0], rcond=None)
            cy, _, _, _ = np.linalg.lstsq(A, dst[:, 1], rcond=None)
            M = np.vstack([cx, cy]).astype(np.float32)
            if 0.75 <= M[0, 0] <= 1.25 and 0.75 <= M[1, 1] <= 1.25 and abs(M[0, 1]) < 0.25 and abs(M[1, 0]) < 0.25:
                self._ball_affine_2x3 = M
                if not self._is_calibration_deferred():
                    try:
                        np.save(self._ball_affine_path(), M)
                    except Exception:
                        pass
                return

        self._ball_affine_2x3 = None
        diff = dst - src
        self._ball_offset_xy_mm = (float(np.median(diff[:, 0])), float(np.median(diff[:, 1])))

    def apply_ball_calibration_mm(self, raw_xy_mm):
        x, y = float(raw_xy_mm[0]), float(raw_xy_mm[1])
        M = getattr(self, "_ball_affine_2x3", None)
        if M is not None and M.shape == (2, 3):
            nx = M[0, 0] * x + M[0, 1] * y + M[0, 2]
            ny = M[1, 0] * x + M[1, 1] * y + M[1, 2]
            return (float(np.clip(nx, -224.0, 224.0)), float(np.clip(ny, -224.0, 224.0)))
        ox, oy = getattr(self, "_ball_offset_xy_mm", (0.0, 0.0))
        return (float(np.clip(x + ox, -224.0, 224.0)), float(np.clip(y + oy, -224.0, 224.0)))

    def get_current_ball_target_info(self):
        if getattr(self, "setup_wizard_step", "") != "ball_5pts":
            return None
        if getattr(self, "ball_calib_done", False) or self.ball_calib_idx >= len(self.BALL_5PT_TARGETS):
            prog = min(1.0, float(getattr(self, "_auto_tee_hold", 0.0)) / self.AUTO_TEE_START_HOLD_SEC)
            return ("START", None, prog)
        idx = int(getattr(self, "ball_calib_idx", 0))
        if 0 <= idx < len(self.BALL_5PT_TARGETS):
            name, t_xy, _ = self.BALL_5PT_TARGETS[idx]
            prog = min(1.0, float(getattr(self, "_auto_ball_hold", 0.0)) / self.AUTO_BALL_TARGET_HOLD_SEC)
            return (name, t_xy, prog)
        return None

    def _refresh_saved_backups(self):
        # 완료 저장된 디스크 파일(.npy)만 백업 대상으로 읽어 미확정 임시 좌표가 섞이지 않도록 한다.
        self._saved_pts_backup = self._load_pts_npy(getattr(self, "corners_path", ""))
        self._saved_pts2_backup = self._load_pts_npy(getattr(self, "corners2_path", ""))
        self._saved_depth_backup = self._load_pts_npy(getattr(self, "depth_corners_path", ""))
        # 바닥 영점은 _update_depth_roi_warp()가 ROI 메타데이터(.roi.npz) 일치 시에만 복원합니다.

    def _clear_detected_gates_cache(self):
        self.gates_pose_mm = {}
        self._latest_gates_px = {}
        self._latest_gates_boxes = {}
        self._gate_miss_streak = {}
        self.goal_pole_detected = False
        self._latest_pole_px = None

    def _bind_step_badge_clicks_once(self):
        """상단 ①~⑥ 단계 배지를 클릭하면 언제든 해당 단계로 돌아가 수정할 수 있도록 연결"""
        if getattr(self, "_step_badges_clickable_bound", False):
            return
        badges = getattr(self, "_step_badges", None)
        if not badges or len(badges) < 6:
            return
        self._step_badges_clickable_bound = True
        step_keys = ("cam1_corners", "cam2_corners", "depth_corners", "gates", "plants", "ball_5pts")
        for idx, lbl in enumerate(badges[:6]):
            lbl.setCursor(Qt.PointingHandCursor)
            lbl.setToolTip("클릭하면 이 단계를 다시 확인·수정합니다.")
            lbl.mousePressEvent = lambda ev, sk=step_keys[idx]: self._on_step_badge_clicked(sk)

    def _on_step_badge_clicked(self, target_step: str):
        if getattr(self, "_wizard_step_transitioning", False):
            return
        if target_step != "cam1_corners" and (len(self.pts) < 4 or not getattr(self, "pts_confirmed", False)):
            return
        if target_step in ("depth_corners", "gates", "plants", "ball_5pts"):
            real2 = False
            if hasattr(self, "get_logical_cam_streams"):
                _, _, _, _, real2, _ = self.get_logical_cam_streams()
            if real2 and not (getattr(self, "pts2_confirmed", False) or getattr(self, "_cam2_skipped", False)):
                return
        if target_step in ("gates", "plants", "ball_5pts") and not getattr(self, "terrain_ready", False):
            return
        if target_step in ("plants", "ball_5pts") and not getattr(self, "gates_locked", False):
            return
        if target_step == "ball_5pts" and not getattr(self, "plants_confirmed", False):
            return
        if target_step == "cam2_corners":
            self._cam2_return_to_ball = (getattr(self, "setup_wizard_step", "") == "ball_5pts")
        self._enter_wizard_step(target_step)

    # =========================================================================
    # 2. 페이지 진입 및 상단 바 버튼 시그널 핸들러
    # =========================================================================
    def _reset_auto_timers(self):
        self._auto_cam1_hold = 0.0
        self._auto_depth_hold = 0.0
        self._auto_terrain_hold = 0.0
        self._auto_gates_hold = 0.0
        self._auto_cam2_hold = 0.0
        self._auto_ball_hold = 0.0
        self._auto_tee_hold = 0.0

    def enter_game_setup_page(self, *args):
        if getattr(self, "_is_transitioning", False):
            return
        self._is_transitioning = True
        self._held_actions.clear()
        self._stop_all_animations()
        self._bind_step_badge_clicks_once()

        self._cancel_plant_scan(clear=True)
        self._calibration_commit_pending = True
        self._pending_floor_zero = None
        self._pending_terrain_tm = None
        self._pending_plant_scan_commit = None
        self._pending_cam2_fb_dirty = False
        self._cam2_skipped = False
        self._cam2_return_to_ball = False
        self._plant_after_review = "ball_5pts"
        self._depth_roi_signature = None
        self._preserve_loaded_terrain_once = False
        self._roi_requires_rescan = False
        self._depth_terrain_dirty = False

        self._refresh_saved_backups()
        has_saved_all = (len(self._saved_pts_backup) == 4) and (
            len(self._saved_depth_backup) == 4 or os.path.exists(self.terrain_ply_path)
        )
        if hasattr(self, "btn_quick_skip"):
            self.btn_quick_skip.setVisible(has_saved_all)

        self.pts = []
        self.pts_confirmed = False
        self._cam1_manual_override = False
        self._cam1_smooth_pts = None

        self.pts2 = []
        self.pts2_confirmed = False
        self._cam2_manual_override = False
        self._cam2_smooth_pts = None
        if hasattr(self, "_cam2_quad_history"):
            self._cam2_quad_history.clear()

        self.depth_pts = []
        self.depth_pts_confirmed = False
        self._depth_manual_override = False
        self._depth_smooth_pts = None
        self._last_depth_fail_quad = None
        self._selected_corner_idx = 0
        self._drag_corner_idx = None

        self.ball_calib_idx = 0
        self.ball_calib_samples = []
        self.ball_calib_done = False
        self._ball_affine_2x3 = None
        self._ball_offset_xy_mm = (0.0, 0.0)

        self._clear_detected_gates_cache()
        self.unlock_gate_positions()

        self.stack.setCurrentWidget(self.setup_page)
        self._is_transitioning = False

        self._enter_wizard_step("cam1_corners")
        QTimer.singleShot(25, self._update_stage_viewport_sizes)
        QTimer.singleShot(30, self._play_setup_char_pop)

    def _quick_load_saved_and_start(self, *args):
        """상단 [⚡ 이전 보정 불러오기] 클릭 시 완료 저장값(CAM1/CAM2/Depth ROI·지형·게이트) 복원 후 식물 스캔 거쳐 시작"""
        self._refresh_saved_backups()
        if len(getattr(self, "_saved_pts_backup", [])) < 4:
            self._set_papa_dialog(
                "저장된 세팅 없음",
                "이전 경기장 경계(CAM1 4점) 기록이 없어요. 잠시 기다리시면 자동으로 잡아드릴게요!",
                praise_mode=False,
            )
            return

        self._calibration_commit_pending = True
        self._pending_floor_zero = None
        self._pending_terrain_tm = None
        self._pending_plant_scan_commit = None
        self._pending_cam2_fb_dirty = False
        self._cam2_skipped = False
        self._cam2_return_to_ball = False

        self.pts = list(self._saved_pts_backup)
        self.pts_confirmed = True
        self._cam1_manual_override = True
        self._cam1_smooth_pts = list(self.pts)
        if hasattr(self, "_invalidate_cam_detector"):
            self._invalidate_cam_detector("CAM1")
        self._cam1_gates_dirty = True

        if len(getattr(self, "_saved_pts2_backup", [])) == 4:
            self.pts2 = list(self._saved_pts2_backup)
            self.pts2_confirmed = True
            self._cam2_manual_override = True
            self._cam2_smooth_pts = list(self.pts2)
            self._cam2_pts2_auto_aligned = False
            if hasattr(self, "_invalidate_cam_detector"):
                self._invalidate_cam_detector("CAM2")
            self._cam2_gates_dirty = True

        if len(getattr(self, "_saved_depth_backup", [])) == 4:
            self.depth_pts = list(self._saved_depth_backup)
            self.depth_pts_confirmed = True
            self._depth_manual_override = True
            self._pending_default_depth_roi = False
            self._depth_smooth_pts = list(self.depth_pts)

        if hasattr(self, "_load_cam2_feedback_model"):
            self._load_cam2_feedback_model()
        if getattr(self, "H_cam2_to_mm", None) is not None and len(getattr(self, "pts2", [])) == 4:
            self._cam2_pts2_auto_aligned = True
        self._load_ball_5pt_affine()

        raw_depth = getattr(getattr(self, "cam", None), "latest_depth", None)
        if raw_depth is not None and len(getattr(self, "depth_pts", [])) == 4 and hasattr(self, "_update_depth_roi_warp"):
            self._update_depth_roi_warp(raw_depth)
        else:
            self._depth_roi_signature = None

        # 이전 enter_game_setup_page()에서 depth_pts=[] 상태로 생긴 재스캔 플래그 해제 후 저장 지형 복원
        self._roi_requires_rescan = False
        self._depth_terrain_dirty = False
        loaded_terrain = bool(hasattr(self, "_load_saved_terrain_ply") and self._load_saved_terrain_ply())
        if loaded_terrain:
            self._roi_requires_rescan = False
            self._depth_terrain_dirty = False
            self._preserve_loaded_terrain_once = bool(raw_depth is None)
        else:
            self._preserve_loaded_terrain_once = False

        loaded_gates = bool(hasattr(self, "_load_locked_gates_from_disk") and self._load_locked_gates_from_disk())
        if loaded_gates and hasattr(self, "_update_gate_lock_ui"):
            self.gates_locked = True
            self._update_gate_lock_ui(locked=True)
        else:
            self.gates_locked = False
            self.gates_pose_mm = {}
            self._rescan_field_from_cameras(scan_gates=True, render_scene=False)

        self._plant_after_review = "start_game"
        self._enter_wizard_step("plants")

    def _on_wizard_swap_cameras(self, *args):
        if hasattr(self, "_toggle_webcam_swap"):
            self._toggle_webcam_swap()
        self.pts = []
        self.pts_confirmed = False
        self._cam1_smooth_pts = None
        self.pts2 = []
        self.pts2_confirmed = False
        self._cam2_manual_override = False
        self._cam2_smooth_pts = None
        self._enter_wizard_step("cam1_corners")

    def _go_to_cam2_or_ball_step(self):
        self._plant_after_review = "ball_5pts"
        self._enter_wizard_step("plants")

    # =========================================================================
    # 3. 6단계 위저드 스텝 진입 제어 (①경계 → ②보조캠 → ③지형 → ④게이트 → ⑤식물·암초 → ⑥공확인)
    # =========================================================================
    def _enter_wizard_step(self, step_name: str):
        self._bind_step_badge_clicks_once()
        if getattr(self, "setup_wizard_step", "") == "plants" and step_name != "plants":
            self._cancel_plant_scan(clear=False)
        self._wizard_step_transitioning = False
        self.setup_wizard_step = step_name
        self._reset_auto_timers()
        self.btn_wizard_sub2.hide()
        self.btn_wizard_retry.show()
        self._update_stage_viewport_sizes()

        if step_name == "cam1_corners":
            self.calib_mode = "webcam"
            keep_cam1 = bool(
                getattr(self, "pts_confirmed", False)
                and len(getattr(self, "pts", [])) == 4
            )
            if keep_cam1:
                self._cam1_manual_override = True
            else:
                self.pts_confirmed = False
                self._cam1_manual_override = False
                self._cam1_smooth_pts = None
            self._selected_corner_idx = 0
            self._drag_corner_idx = None
            self._update_step_badges(0)
            self._set_papa_stage_animated("papa3" if keep_cam1 else "papa2")
            self.btn_wizard_retry.setText("다시 자동탐색")
            self._set_papa_dialog(
                "STEP 1 · 메인 카메라(CAM1) 경기장 자동 인식",
                "상단 카메라에서 450×450 잔디 매트를 자동으로 찾는 중입니다... (인식 후 수동 미세조정 가능)",
                praise_mode=keep_cam1,
            )
            self._style_confirm_button(keep_cam1, "확정! →" if keep_cam1 else "자동 인식 중")

        elif step_name == "depth_corners":
            skip_init = bool(getattr(self, "_skip_initial_depth_roi", False))
            self._skip_initial_depth_roi = False
            self.calib_mode = "depth"
            keep_depth = bool(
                not skip_init
                and getattr(self, "depth_pts_confirmed", False)
                and len(getattr(self, "depth_pts", [])) == 4
            )
            if keep_depth:
                self._depth_manual_override = True
                self._pending_default_depth_roi = False
                self._selected_corner_idx = 0
                self._drag_corner_idx = None
                self._update_step_badges(2)
                self._set_papa_stage_animated("papa3")
                self.btn_wizard_retry.setText("ROI 다시 지정")
                self.btn_wizard_sub2.setText("빈 바닥 영점")
                self.btn_wizard_sub2.show()
                self._render_setup_preview()
                self._set_papa_dialog(
                    "STEP 3 · Depth ROI 확인 및 조정",
                    "확정했던 ROI 4점이 유지되어 있습니다. 모서리를 수정한 뒤 [지형 확정! →]를 누르세요. (0점부터 다시: [ROI 다시 지정] / 우클릭)",
                    praise_mode=True,
                )
                self._style_confirm_button(True, "지형 확정! →")
                self._update_stage_viewport_sizes()
                return

            self.depth_pts = []
            self.depth_pts_confirmed = False
            self._depth_manual_override = bool(self.DEPTH_COURT_CFG.get("depth_manual_roi", True))
            self._pending_default_depth_roi = False
            self._last_depth_roi_ok = False
            self.latest_warped_depth_valid_mask = None
            self._depth_roi_source_mask = None
            self._depth_smooth_pts = None
            self._last_depth_fail_quad = None
            self._selected_corner_idx = 0
            self._drag_corner_idx = None
            self.latest_warped_depth = None
            self._update_step_badges(2)
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 스캔")
            self.btn_wizard_sub2.setText("빈 바닥 영점")
            self.btn_wizard_sub2.show()
            self._render_setup_preview()
            self._set_papa_dialog(
                "STEP 3 · 리얼센스 뎁스 450×450 엄격 검증",
                "뎁스 컬러맵과 실제 3D 변 길이(450mm)를 검증하고 있습니다... (측정 완료 후 수동 미세조정 가능)",
                praise_mode=False,
            )
            self._style_confirm_button(False, "검증 대기 중")
            if self._depth_manual_override:
                self.btn_wizard_retry.setText("ROI 다시 지정")
                if not skip_init:
                    self._init_default_or_saved_depth_roi()
                if len(self.depth_pts) == 4:
                    self._depth_terrain_dirty = True
                    self._set_papa_stage_animated("papa3")
                    self._set_papa_dialog(
                        "STEP 3 · 초기 Depth ROI 확인 및 조정",
                        "기본(또는 이전 완료된) ROI 4점이 표시되었습니다. 모서리를 맞추고 [지형 확정! →]를 누르세요. (0점부터 다시: [ROI 다시 지정] / 우클릭)",
                        praise_mode=True,
                    )
                    self._style_confirm_button(True, "지형 확정! →")
                else:
                    self._set_papa_dialog(
                        "STEP 3 · Depth 관심 영역(ROI) 직접 지정",
                        "Depth 화면에서 경기장 좌상→우상→우하→좌하 모서리를 클릭하세요. 네 점 내부만 높이를 계산합니다.",
                        praise_mode=False,
                    )
                    self._style_confirm_button(False, "ROI 0/4점")

        elif step_name == "terrain_verify":
            self.calib_mode = "depth"
            self._update_step_badges(2)
            self._set_papa_stage_animated("papa3")
            self.btn_wizard_retry.setText("다시 스캔")
            self.btn_wizard_sub2.setText("빈 바닥 영점")
            self.btn_wizard_sub2.show()
            self._set_papa_dialog(
                "STEP 3 · 3D 지형 추출 완료!",
                "지형과 골스틱 스캔이 완료되었습니다! 잠시 후 게이트 배치 단계로 자동 이동합니다.",
                praise_mode=True,
            )
            self._style_confirm_button(True, "다음! →")

        elif step_name == "gates":
            self._cancel_plant_scan(clear=True)
            self._plant_after_review = "ball_5pts"
            self.calib_mode = "webcam"
            self._update_step_badges(3)
            self._gates_praised = False
            self._clear_detected_gates_cache()
            self.unlock_gate_positions()
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 찾기")
            self._set_papa_dialog(
                "STEP 4 · 게이트 3개 & 골스틱 자동 인식",
                "빨강(1)·주황(2)·파랑(3) 게이트와 골스틱을 배치하세요! 3개 모두 잡히면 1.2초 후 확정되어 식물 스캔으로 이동합니다.",
                praise_mode=False,
            )
            self._style_confirm_button(False, "게이트 탐색 중")

        elif step_name == "plants":
            self._enter_plant_scan_step()

        elif step_name == "cam2_corners":
            self.calib_mode = "webcam"
            self._update_step_badges(1)
            self._set_papa_stage_animated("papa2")
            self.btn_wizard_retry.setText("다시 자동탐색")

            _, _, _, _, real2, _ = self.get_logical_cam_streams()

            # 보조캠 미연결이면 즉시 건너뛰기
            if not real2:
                self.pts2 = []
                self.pts2_confirmed = False
                self._cam2_skipped = True
                next_step = "ball_5pts" if getattr(self, "_cam2_return_to_ball", False) else "depth_corners"
                self._cam2_return_to_ball = False
                self._set_papa_dialog(
                    "STEP 2 · 보조(CAM2) 미연결 (자동 건너뛰기)",
                    "보조 카메라가 연결되어 있지 않아 상단 카메라 단독 모드로 진행합니다!",
                    praise_mode=True,
                )
                self._style_confirm_button(False, "자동 이동 중")
                self._wizard_step_transitioning = True
                QTimer.singleShot(180, lambda ns=next_step: self._enter_wizard_step(ns) if not self._is_closing else None)
                self._update_stage_viewport_sizes()
                return

            # 확정된 CAM2 ROI가 이미 있으면 유지하고, 미확정이면 실시간 자동 탐색으로 시작
            keep_cam2 = bool(
                getattr(self, "pts2_confirmed", False)
                and len(getattr(self, "pts2", [])) == 4
            )
            if keep_cam2:
                self._cam2_manual_override = True
            else:
                self.pts2 = []
                self.pts2_confirmed = False
                self._cam2_manual_override = False
                self._cam2_smooth_pts = None
                if hasattr(self, "_cam2_quad_history"):
                    self._cam2_quad_history.clear()
                if hasattr(self, "_reset_cam2_feedback_points"):
                    self._reset_cam2_feedback_points()

            self.btn_wizard_sub2.setText("보조캠 안 쓰기(건너뛰기)")
            self.btn_wizard_sub2.show()
            self._set_papa_dialog(
                "STEP 2 · 보조(CAM2) 경기장 실시간 자동 인식",
                "지정된 CAM2 ROI 4점이 유지되어 있습니다. 필요 시 모서리를 수정한 뒤 [확정! →]을 누르세요."
                if keep_cam2
                else "보조 카메라의 잔디 4모서리(CAM1과 같은 순서: 좌상→우상→우하→좌하)를 맞추는 중입니다! 완료되면 [확정! →]을 누르세요.",
                praise_mode=keep_cam2,
            )
            self._style_confirm_button(keep_cam2, "확정! →" if keep_cam2 else "자동 정렬 중")

        elif step_name == "ball_5pts":
            self.calib_mode = "webcam"
            self._update_step_badges(5)
            self.ball_calib_idx = 0
            self.ball_calib_samples = []
            self.ball_calib_done = False
            self._cam1_gates_dirty = True
            self._cam2_gates_dirty = True
            self._last_cam2_ball_raw_px = None
            if hasattr(self, "_reset_cam2_feedback_points"):
                self._reset_cam2_feedback_points()
            self.btn_wizard_retry.setText("처음 위치부터")
            self.btn_wizard_sub2.setText("보정 건너뛰기")
            self.btn_wizard_sub2.show()
            self._update_ball_5pt_prompt()

        self._update_stage_viewport_sizes()

    def _update_ball_5pt_prompt(self):
        if not getattr(self, "ball_calib_done", False) and self.ball_calib_idx < len(self.BALL_5PT_TARGETS):
            pos_name, _, msg = self.BALL_5PT_TARGETS[self.ball_calib_idx]
            self._set_papa_stage_animated("papa2")
            self._set_papa_dialog(
                f"STEP 6 · 공 5지점 자동 보정 ({self.ball_calib_idx + 1}/5 — {pos_name})",
                msg,
                praise_mode=False,
            )
            self._style_confirm_button(False, f"{self.ball_calib_idx + 1}/5 대기중")
        else:
            self.ball_calib_done = True
            self.btn_wizard_sub2.hide()
            self._set_papa_stage_animated("papa3")
            if getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN":
                self._set_papa_dialog(
                    "STEP 6 완료 · 흰공(나) & 보라공(AI)을 시작 위치에 놓으세요!",
                    "5곳 좌표 보정이 모두 끝났습니다! 흰공과 보라공을 시작 위치에 놓고 손을 치우면 1.5초 후 자동 시작됩니다!",
                    praise_mode=True,
                )
            else:
                self._set_papa_dialog(
                    "STEP 6 완료 · 이제 시작(티샷) 위치에 공을 놓으세요!",
                    "5곳 좌표 보정이 모두 끝났습니다! 원하는 시작 위치에 공을 내려놓고 손을 치우면 1.5초 후 자동 시작됩니다!",
                    praise_mode=True,
                )
            self._style_confirm_button(True, "⛳ 바로 시작!", is_start=True)

    # =========================================================================
    # 4. 실시간 무클릭 자동 전환 루프
    # =========================================================================
    def tick_wizard_automation(
        self,
        dt_sec: float,
        cam1_ok: bool = False,
        depth_ok: bool = False,
        depth_msg: str = "",
        cam2_ok: bool = False,
        cam2_conf: float = 0.0,
        cam2_msg: str = "",
    ):
        if getattr(self, "_wizard_step_transitioning", False):
            return

        dt = float(np.clip(dt_sec, 0.005, 0.20))
        step = getattr(self, "setup_wizard_step", "cam1_corners")

        # plants 단계는 비동기 YOLO 스캔 & 사용자 검수 다이얼로그 전용이므로 자동 전환 개입 금지
        if step == "plants":
            return

        if step == "cam1_corners":
            if getattr(self, "_cam1_manual_override", False) and len(self.pts) == 4:
                idx = int(getattr(self, "_selected_corner_idx", 0)) % 4
                px, py = self.pts[idx]
                self._set_papa_stage_animated("papa3")
                self._style_confirm_button(True, "확정! →")
                self._set_papa_dialog(
                    f"STEP 1 · CAM1 측정 완료! (#{idx + 1}번 점 선택: {px:.1f}, {py:.1f}px)",
                    "모서리를 드래그·클릭하거나 방향키(±1px, 1~4번 점 전환)로 세밀하게 조정한 뒤 [확정! →]을 누르세요 (우클릭: 다시 자동탐색)",
                    praise_mode=True,
                )
                return

            if cam1_ok and len(self.pts) == 4:
                self._auto_cam1_hold = getattr(self, "_auto_cam1_hold", 0.0) + dt
                self._set_papa_stage_animated("papa3")
                self._style_confirm_button(True, "즉시 확정!")
                self._set_papa_dialog(
                    "STEP 1 · 경기장 외곽 포착 중...",
                    f"네 모서리 흔들림 확인 중 ({self._auto_cam1_hold:.1f}초 / {self.AUTO_CAM1_HOLD_SEC:.1f}초 · 안정 시 미세조정 모드로 고정)",
                    praise_mode=True,
                )
                if self._auto_cam1_hold >= self.AUTO_CAM1_HOLD_SEC:
                    self._cam1_manual_override = True
                    self._selected_corner_idx = 0
            else:
                self._auto_cam1_hold = max(0.0, getattr(self, "_auto_cam1_hold", 0.0) - dt * 2.0)
                if len(self.pts) < 4:
                    self._set_papa_stage_animated("papa2")
                    self._style_confirm_button(False, f"{len(self.pts)}/4점" if len(self.pts) > 0 else "외곽 탐색 중")
                    self._set_papa_dialog(
                        "STEP 1 · 메인 카메라(CAM1) 경기장 자동 인식",
                        "초록색 450×450 잔디 매트를 찾고 있습니다... (모서리 4곳을 직접 클릭해도 됩니다)",
                        praise_mode=False,
                    )

        elif step == "depth_corners":
            if getattr(self, "_depth_manual_override", False) and len(self.depth_pts) < 4:
                self._style_confirm_button(False, f"ROI {len(self.depth_pts)}/4점")
                self._set_papa_dialog(
                    "STEP 3 · Depth ROI 지정",
                    f"경기장 좌상→우상→우하→좌하를 클릭하세요 ({len(self.depth_pts)}/4). 우클릭: 처음부터 다시 지정",
                    praise_mode=False,
                )
                return
            if getattr(self, "_depth_manual_override", False) and len(self.depth_pts) == 4:
                if not getattr(self, "_last_depth_roi_ok", False):
                    self._style_confirm_button(False, "ROI 확인 필요")
                    self._set_papa_dialog(
                        "STEP 3 · ROI/Depth 확인",
                        getattr(self, "_depth_roi_status", "Depth 수신 대기"),
                        praise_mode=False,
                    )
                    return
                idx = int(getattr(self, "_selected_corner_idx", 0)) % 4
                px, py = self.depth_pts[idx]
                self._set_papa_stage_animated("papa3")
                self._style_confirm_button(True, "지형 확정! →")
                self._set_papa_dialog(
                    f"STEP 3 · 뎁스 측정 완료! (#{idx + 1}번 점 선택: {px:.1f}, {py:.1f}px)",
                    "모서리를 드래그하거나 방향키(±1px, 1~4번 전환)로 조정하며 오른쪽 3D 지형을 확인하세요. 완료되면 [지형 확정! →]을 누르세요!",
                    praise_mode=True,
                )
                return

            if depth_ok and len(self.depth_pts) == 4:
                self._auto_depth_hold = getattr(self, "_auto_depth_hold", 0.0) + dt
                self._set_papa_stage_animated("papa3")
                self._style_confirm_button(True, "즉시 확정!")
                self._set_papa_dialog(
                    "STEP 3 · 뎁스 엄격 검증 통과!",
                    f"{depth_msg} — 안정화 중 ({self._auto_depth_hold:.1f}초 / {self.AUTO_DEPTH_HOLD_SEC:.1f}초 · 완료 시 미세조정 모드로 고정)",
                    praise_mode=True,
                )
                if self._auto_depth_hold >= self.AUTO_DEPTH_HOLD_SEC:
                    self._depth_manual_override = True
                    self._selected_corner_idx = 0
                    self._run_terrain_extraction(show_in_setup=True)
            else:
                self._auto_depth_hold = 0.0
                self.depth_pts_confirmed = False
                self._set_papa_stage_animated("papa2")
                self._style_confirm_button(len(self.depth_pts) == 4, "수동 확정" if len(self.depth_pts) == 4 else "검증 잠금됨")
                reason = depth_msg if depth_msg else "파란 바닥 위 450×450 잔디 매트를 탐색 중입니다..."
                self._set_papa_dialog(
                    "STEP 3 · 뎁스 엄격 검증 대기 중",
                    f"⚠ {reason} — 매트 4변이 다 보이게 해주세요. (수동으로 4모서리를 클릭해 맞출 수도 있습니다)",
                    praise_mode=False,
                )

        elif step == "terrain_verify":
            self._auto_terrain_hold = getattr(self, "_auto_terrain_hold", 0.0) + dt
            if self._auto_terrain_hold >= self.AUTO_TERRAIN_PREVIEW_SEC:
                self._wizard_step_transitioning = True
                self._enter_wizard_step("gates")

        elif step == "gates":
            found_ids = sorted(list(self.gates_pose_mm.keys()))
            pole_txt = "골스틱 확인됨" if self.goal_pole_detected else "골스틱 탐색중"
            if set(found_ids) >= {1, 2, 3}:
                self._auto_gates_hold = getattr(self, "_auto_gates_hold", 0.0) + dt
                if not self._gates_praised:
                    self._gates_praised = True
                    self._set_papa_stage_animated("papa3")
                self.btn_wizard_sub2.hide()
                self._style_confirm_button(True, "확정!")
                self._set_papa_dialog(
                    f"STEP 4 · 게이트 1·2·3 모두 포착 완료! ({pole_txt})",
                    f"손을 치운 상태로 잠시만 유지하세요! ({self._auto_gates_hold:.1f}초 / {self.AUTO_GATES_HOLD_SEC:.1f}초 후 확정 및 식물 스캔으로 이동)",
                    praise_mode=True,
                )
                if self._auto_gates_hold >= self.AUTO_GATES_HOLD_SEC:
                    self._wizard_step_transitioning = True
                    self._lock_current_gates()
                    self._update_gate_lock_ui(locked=True)
                    self._sync_cam2_after_gates()
                    self._run_terrain_extraction(show_in_setup=True)
                    self._go_to_cam2_or_ball_step()
            else:
                self._auto_gates_hold = max(0.0, getattr(self, "_auto_gates_hold", 0.0) - dt * 1.5)
                if self._gates_praised:
                    self._gates_praised = False
                    self._set_papa_stage_animated("papa2")
                missing = [gid for gid in (1, 2, 3) if gid not in found_ids]
                self._set_papa_dialog(
                    f"STEP 4 · 게이트 배치 중 ({len(found_ids)}/3개 인식 · {pole_txt})",
                    f"빨강(1)·주황(2)·파랑(3) 게이트를 놓아주세요! 미인식 게이트: {missing}",
                    praise_mode=False,
                )
                if len(found_ids) >= 1:
                    self.btn_wizard_sub2.setText(f"{len(found_ids)}개만 확정")
                    self.btn_wizard_sub2.show()
                else:
                    self.btn_wizard_sub2.hide()
                self._style_confirm_button(False, "게이트 대기")

        # [STEP 2] 보조캠 실시간 자동 인식 (안정화 시 수동 미세조정 고정 -> [확정!]으로 다음 단계 이동)
        elif step == "cam2_corners":
            if getattr(self, "_cam2_manual_override", False):
                if len(self.pts2) == 4:
                    idx = int(getattr(self, "_selected_corner_idx", 0)) % 4
                    px, py = self.pts2[idx]
                    self._set_papa_stage_animated("papa3")
                    self._style_confirm_button(True, "확정! →")
                    self._set_papa_dialog(
                        f"STEP 2 · 보조캠 측정 완료! (#{idx + 1}번 점 선택: {px:.1f}, {py:.1f}px)",
                        "드래그·클릭 또는 방향키(±1px, 1~4번 점 전환)로 모서리를 다듬은 뒤 [확정! →]을 누르세요 (우클릭: 다시 자동탐색)",
                        praise_mode=True,
                    )
                else:
                    self._style_confirm_button(False, f"{len(self.pts2)}/4점")
                return

            if cam2_ok and len(self.pts2) == 4 and cam2_conf >= self.AUTO_CAM2_MIN_CONF:
                self._auto_cam2_hold = getattr(self, "_auto_cam2_hold", 0.0) + dt
                self._set_papa_stage_animated("papa3")
                self._style_confirm_button(True, "즉시 확정!")
                self._set_papa_dialog(
                    f"STEP 2 · 보조캠 끝점 포착 ({cam2_msg})",
                    f"테두리 안정화 중 ({self._auto_cam2_hold:.1f}초 / {self.AUTO_CAM2_HOLD_SEC:.1f}초 · 완료 시 미세조정 모드로 고정)",
                    praise_mode=True,
                )
                if self._auto_cam2_hold >= self.AUTO_CAM2_HOLD_SEC:
                    self._cam2_manual_override = True
                    self._selected_corner_idx = 0
            else:
                self._auto_cam2_hold = max(0.0, getattr(self, "_auto_cam2_hold", 0.0) - dt * 1.8)
                self._set_papa_stage_animated("papa2")
                self._style_confirm_button(len(self.pts2) == 4, "확정!" if len(self.pts2) == 4 else "자동 탐색 중")
                hint = cam2_msg if cam2_msg else "잔디 매트 4모서리를 분석하고 있습니다..."
                self._set_papa_dialog(
                    "STEP 2 · 보조(CAM2) 경기장 실시간 탐색 중",
                    f"{hint} — 모서리를 직접 마우스로 클릭해 맞출 수도 있고, 안 쓰시려면 [보조캠 안 쓰기]를 누르세요.",
                    praise_mode=False,
                )

        # [STEP 6] CAM1 중심 노란 원(HERE!) 공 5지점 자동 보정 (보조캠 미검출 때문에 멈추지 않도록 분리!)
        elif step == "ball_5pts":
            raw_c1 = getattr(self, "_raw_c1_ball_xy_mm", self.ball_xy_mm)

            if not getattr(self, "ball_calib_done", False) and self.ball_calib_idx < len(self.BALL_5PT_TARGETS):
                pos_name, (tx, ty), base_msg = self.BALL_5PT_TARGETS[self.ball_calib_idx]

                if self.ball_found:
                    dist_mm = float(np.hypot(raw_c1[0] - tx, raw_c1[1] - ty))
                    prev_xy = getattr(self, "_prev_calib_ball_xy", raw_c1)
                    move_mm = float(np.hypot(raw_c1[0] - prev_xy[0], raw_c1[1] - prev_xy[1]))
                    self._prev_calib_ball_xy = raw_c1

                    if dist_mm <= self.AUTO_BALL_TARGET_RADIUS_MM and move_mm < 6.5:
                        self._auto_ball_hold = getattr(self, "_auto_ball_hold", 0.0) + dt
                        self._style_confirm_button(True, "즉시 확인!")
                        c2_tag = "듀얼캠 동시포착!" if self.ball2_found else "상단캠 포착!"
                        self._set_papa_dialog(
                            f"STEP 6 · [{self.ball_calib_idx + 1}/5 {pos_name}] {c2_tag}",
                            f"좋아요! 움직이지 마세요 ({self._auto_ball_hold:.1f}초 / {self.AUTO_BALL_TARGET_HOLD_SEC:.1f}초)",
                            praise_mode=True,
                        )
                        if self._auto_ball_hold >= self.AUTO_BALL_TARGET_HOLD_SEC:
                            self.ball_calib_samples.append((raw_c1, (tx, ty)))
                            if self.ball2_found and hasattr(self, "_capture_cam1_to_cam2_feedback_point"):
                                self._capture_cam1_to_cam2_feedback_point(allow_overwrite=False)
                            self._auto_ball_hold = 0.0
                            self.ball_calib_idx += 1
                            if self.ball_calib_idx >= len(self.BALL_5PT_TARGETS):
                                self._fit_ball_5pt_affine()
                                self.ball_calib_done = True
                            self._update_ball_5pt_prompt()
                    else:
                        self._auto_ball_hold = max(0.0, getattr(self, "_auto_ball_hold", 0.0) - dt * 2.0)
                        self._style_confirm_button(True, "확인!")
                        self._set_papa_dialog(
                            f"STEP 6 · 공 위치 이동 필요 ({self.ball_calib_idx + 1}/5 — {pos_name})",
                            f"왼쪽 화면의 노란색 HERE! 원 안으로 공을 옮겨주세요 (현재 거리 {dist_mm:.0f}mm · 보조캠 수정은 오른쪽 화면 클릭)",
                            praise_mode=False,
                        )
                else:
                    self._auto_ball_hold = max(0.0, getattr(self, "_auto_ball_hold", 0.0) - dt * 2.0)
                    self._style_confirm_button(False, f"{self.ball_calib_idx + 1}/5 대기중")
                    self._set_papa_dialog(
                        f"STEP 6 · 공 5지점 자동 보정 ({self.ball_calib_idx + 1}/5 — {pos_name})",
                        base_msg,
                        praise_mode=False,
                    )
            else:
                is_dual = getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN"
                ai_ok = (not is_dual) or bool(getattr(self, "ai_ball_found", False) or getattr(self, "ai_ball2_found", False))
                if self.ball_found or self.ball2_found:
                    cur_xy = self.ball_xy_mm if self.ball_found else self.ball2_xy_mm
                    prev_tee = getattr(self, "_prev_tee_ball_xy", cur_xy)
                    move_mm = float(np.hypot(cur_xy[0] - prev_tee[0], cur_xy[1] - prev_tee[1]))
                    self._prev_tee_ball_xy = cur_xy

                    if is_dual and not ai_ok:
                        self._auto_tee_hold = 0.0
                        self._set_papa_dialog(
                            "STEP 6 · 흰공 확인! 보라공(AI)을 놓아주세요",
                            f"흰공 위치 ({cur_xy[0]:.0f}, {cur_xy[1]:.0f})mm 확인됨 · 보라공을 시작 위치에 놓거나 [바로 시작!]을 누르세요.",
                            praise_mode=False,
                        )
                    elif move_mm < 5.0:
                        self._auto_tee_hold = getattr(self, "_auto_tee_hold", 0.0) + dt
                        if is_dual:
                            ai_xy = getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
                            msg_tee = (
                                f"흰공 ({cur_xy[0]:.0f}, {cur_xy[1]:.0f}) · 보라공 ({ai_xy[0]:.0f}, {ai_xy[1]:.0f})mm 확인 중... "
                                f"({self._auto_tee_hold:.1f}초 / {self.AUTO_TEE_START_HOLD_SEC:.1f}초 후 자동 시작!)"
                            )
                        else:
                            msg_tee = (
                                f"시작 위치 ({cur_xy[0]:.0f}, {cur_xy[1]:.0f})mm 확인 중... "
                                f"({self._auto_tee_hold:.1f}초 / {self.AUTO_TEE_START_HOLD_SEC:.1f}초 후 자동 시작!)"
                            )
                        self._set_papa_dialog(
                            "STEP 6 완료 · 티샷 시작 위치 포착!",
                            msg_tee,
                            praise_mode=True,
                        )
                        if self._auto_tee_hold >= self.AUTO_TEE_START_HOLD_SEC:
                            self._wizard_step_transitioning = True
                            self.enter_game_play_page()
                    else:
                        self._auto_tee_hold = 0.0
                else:
                    self._auto_tee_hold = max(0.0, getattr(self, "_auto_tee_hold", 0.0) - dt * 2.0)

    def _celebrate_and_advance(self, praise_text: str, next_step: str, delay_ms: int = 850):
        self._wizard_step_transitioning = True
        self._set_papa_stage_animated("papa3")
        self._set_papa_dialog("굿! 잘했어요!", praise_text, praise_mode=True)
        self._style_confirm_button(False, "굿! →")

        def _go():
            if not self._is_closing and self.stack.currentWidget() is self.setup_page:
                self._enter_wizard_step(next_step)

        QTimer.singleShot(delay_ms, _go)

    # =========================================================================
    # 5. 수동 버튼 & 실시간 꼭짓점 미세 클릭 수정 핸들러
    # =========================================================================
    def _on_wizard_confirm_clicked(self, *args):
        if getattr(self, "_wizard_step_transitioning", False):
            return
        step = self.setup_wizard_step

        if step == "cam1_corners":
            if len(self.pts) < 4:
                return
            self.pts_confirmed = True
            self._cam1_manual_override = True
            if not self._is_calibration_deferred():
                np.save(self.corners_path, np.array(self.pts, dtype=np.float32))
            self._enter_wizard_step("cam2_corners")

        elif step == "cam2_corners":
            if len(getattr(self, "pts2", [])) < 4:
                return
            if getattr(self, "locked_gates_pose_mm", None) or getattr(self, "gates_pose_mm", None):
                self._sync_cam2_after_gates()
            self.pts2_confirmed = True
            self._cam2_manual_override = True
            self._cam2_skipped = False
            if not self._is_calibration_deferred() and getattr(self, "corners2_path", ""):
                np.save(self.corners2_path, np.array(self.pts2, dtype=np.float32))
            next_step = "ball_5pts" if getattr(self, "_cam2_return_to_ball", False) else "depth_corners"
            self._cam2_return_to_ball = False
            self._enter_wizard_step(next_step)

        elif step == "depth_corners":
            if len(self.depth_pts) < 4 or not (
                getattr(self, "_last_depth_valid", False) or getattr(self, "_depth_manual_override", False)
            ):
                return
            raw_depth = getattr(getattr(self, "cam", None), "latest_depth", None)
            if raw_depth is not None and not self._update_depth_roi_warp(raw_depth):
                self._style_confirm_button(False, "ROI/Depth 확인 필요")
                return
            self.depth_pts_confirmed = True
            if not self._is_calibration_deferred():
                np.save(self.depth_corners_path, np.array(self.depth_pts, dtype=np.float32))
            if self._run_terrain_extraction(show_in_setup=True) is False:
                return
            self._enter_wizard_step("gates")

        elif step == "terrain_verify":
            if not self.terrain_ready:
                self._run_terrain_extraction(show_in_setup=True)
            self._enter_wizard_step("gates")

        elif step == "gates":
            if not self.gates_pose_mm:
                return
            self._lock_current_gates()
            self._update_gate_lock_ui(locked=True)
            self._sync_cam2_after_gates()
            self._run_terrain_extraction(show_in_setup=True)
            self._go_to_cam2_or_ball_step()

        elif step == "plants":
            self._confirm_plant_scan()

        elif step == "ball_5pts":
            if not getattr(self, "ball_calib_done", False) and self.ball_calib_idx < len(self.BALL_5PT_TARGETS):
                if not self.ball_found:
                    return
                raw_c1 = getattr(self, "_raw_c1_ball_xy_mm", self.ball_xy_mm)
                t_xy = self.BALL_5PT_TARGETS[self.ball_calib_idx][1]
                self.ball_calib_samples.append((raw_c1, t_xy))
                if self.ball2_found and hasattr(self, "_capture_cam1_to_cam2_feedback_point"):
                    self._capture_cam1_to_cam2_feedback_point(allow_overwrite=False)
                self.ball_calib_idx += 1
                if self.ball_calib_idx >= len(self.BALL_5PT_TARGETS):
                    self._fit_ball_5pt_affine()
                    self.ball_calib_done = True
                self._update_ball_5pt_prompt()
            else:
                self.enter_game_play_page()

    def _on_wizard_retry_clicked(self, *args):
        if getattr(self, "_wizard_step_transitioning", False):
            return
        step = self.setup_wizard_step

        if step == "cam1_corners":
            self.pts = []
            self.pts_confirmed = False
            self._cam1_manual_override = False
            self._cam1_smooth_pts = None
            self._drag_corner_idx = None
            if not self._is_calibration_deferred() and os.path.exists(self.corners_path):
                try:
                    os.remove(self.corners_path)
                except Exception:
                    pass
            self._enter_wizard_step("cam1_corners")

        elif step in ("depth_corners", "terrain_verify"):
            self._skip_initial_depth_roi = True
            self._pending_default_depth_roi = False
            self.depth_pts = []
            self.depth_pts_confirmed = False
            self._depth_manual_override = False
            self._depth_smooth_pts = None
            self._drag_corner_idx = None
            if not self._is_calibration_deferred() and os.path.exists(self.depth_corners_path):
                try:
                    os.remove(self.depth_corners_path)
                except Exception:
                    pass
            if hasattr(self, "_on_terrain_scan_pose_requested"):
                self._on_terrain_scan_pose_requested()
            self._enter_wizard_step("depth_corners")

        elif step == "gates":
            self._clear_detected_gates_cache()
            self.unlock_gate_positions()
            if hasattr(self, "_on_terrain_scan_pose_requested"):
                self._on_terrain_scan_pose_requested()
            self._enter_wizard_step("gates")

        elif step == "plants":
            if hasattr(self, "_on_terrain_scan_pose_requested"):
                self._on_terrain_scan_pose_requested()
            self._start_plant_scan()

        elif step == "cam2_corners":
            if hasattr(self, "_reset_cam2_corners"):
                self._reset_cam2_corners()
            self.pts2 = []
            self.pts2_confirmed = False
            self._cam2_manual_override = False
            self._cam2_smooth_pts = None
            if hasattr(self, "_cam2_quad_history"):
                self._cam2_quad_history.clear()
            self._enter_wizard_step("cam2_corners")

        elif step == "ball_5pts":
            self._enter_wizard_step("ball_5pts")

    def _on_wizard_sub2_clicked(self, *args):
        if getattr(self, "_wizard_step_transitioning", False):
            return
        step = self.setup_wizard_step

        if step in ("depth_corners", "terrain_verify"):
            if len(self.depth_pts) == 4 and self.latest_warped_depth is not None:
                if not self.save_floor_zero():
                    self._set_papa_dialog(
                        "STEP 3 · 영점 저장 실패",
                        getattr(self, "_depth_roi_status", "ROI와 Depth를 확인하세요."),
                        praise_mode=False,
                    )
                    return
                self._run_terrain_extraction(show_in_setup=True)
                self._set_papa_dialog(
                    "STEP 3 · 빈 바닥 영점 적용 완료!",
                    "현재 바닥 높이를 기준 영점으로 반영하고 지형을 다시 스캔했습니다!",
                    praise_mode=True,
                )
            else:
                self._set_papa_dialog(
                    "STEP 3 · 안내",
                    "먼저 뎁스 경기장 4모서리가 초록색으로 검증 통과되어야 영점을 저장할 수 있습니다!",
                    praise_mode=False,
                )

        elif step == "plants":
            self._show_plant_results()

        elif step == "gates" and self.gates_pose_mm:
            self._lock_current_gates()
            self._update_gate_lock_ui(locked=True)
            self._sync_cam2_after_gates()
            self._run_terrain_extraction(show_in_setup=True)
            self._plant_after_review = "ball_5pts"
            self._celebrate_and_advance("게이트를 확정했어요! 나무·암초를 인식합니다.", "plants", delay_ms=800)

        elif step == "cam2_corners":
            if hasattr(self, "_reset_cam2_corners"):
                self._reset_cam2_corners()
            self.pts2 = []
            self.pts2_confirmed = False
            self._cam2_skipped = True
            next_step = "ball_5pts" if getattr(self, "_cam2_return_to_ball", False) else "depth_corners"
            self._cam2_return_to_ball = False
            self._enter_wizard_step(next_step)

        elif step == "ball_5pts":
            self.ball_calib_done = True
            self.ball_calib_idx = len(self.BALL_5PT_TARGETS)
            self._update_ball_5pt_prompt()

    def _init_default_or_saved_depth_roi(self, depth_arr=None):
        """수동 Depth ROI 시작 시 저장된 4점 또는 기본 초기 4점 박스를 미리 채웁니다."""
        d_arr = depth_arr if depth_arr is not None else getattr(getattr(self, "cam", None), "latest_depth", None)
        if d_arr is None:
            d_arr = getattr(self, "_dummy_depth", None)
        saved = self._load_pts_npy(self.depth_corners_path) if hasattr(self, "_load_pts_npy") else []
        if len(saved) == 4:
            pts_arr = np.asarray(saved, dtype=np.float32).reshape(4, 2)
            if d_arr is not None and d_arr.ndim >= 2:
                dh, dw = d_arr.shape[:2]
                pts_arr[:, 0] = np.clip(pts_arr[:, 0], 0.0, float(max(dw - 1, 1)))
                pts_arr[:, 1] = np.clip(pts_arr[:, 1], 0.0, float(max(dh - 1, 1)))
            self.depth_pts = pts_arr.tolist()
            self._pending_default_depth_roi = False
            return
        if d_arr is not None and d_arr.ndim >= 2:
            dh, dw = d_arr.shape[:2]
            self._pending_default_depth_roi = False
        else:
            dh, dw = 480, 640
            self._pending_default_depth_roi = True
        if hasattr(self, "_get_default_depth_roi_pts"):
            self.depth_pts = self._get_default_depth_roi_pts(dw, dh)

    def _active_corner_context(self):
        """현재 위저드 스텝(cam1_corners/depth_corners/cam2_corners)의 점 리스트·이미지 크기·저장 경로를 반환."""
        step = getattr(self, "setup_wizard_step", "")
        if step == "cam1_corners":
            bgr1, _, _, _, _, _ = self.get_logical_cam_streams()
            if bgr1 is None:
                return None
            h, w = bgr1.shape[:2]
            return ("cam1_corners", self.pts, "_cam1_manual_override", "pts_confirmed", self.corners_path, w, h)
        if step == "depth_corners":
            depth = self.cam.latest_depth if getattr(self.cam, "latest_depth", None) is not None else getattr(self, "_dummy_depth", None)
            if depth is None:
                return None
            h, w = depth.shape[:2]
            return ("depth_corners", self.depth_pts, "_depth_manual_override", "depth_pts_confirmed", self.depth_corners_path, w, h)
        if step == "cam2_corners":
            _, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
            if not real2 or bgr2 is None:
                return None
            h, w = bgr2.shape[:2]
            return ("cam2_corners", self.pts2, "_cam2_manual_override", "pts2_confirmed", self.corners2_path, w, h)
        return None

    def _setup_label_to_img_xy(self, pos, img_w: int, img_h: int):
        lbl_w = max(1, self.lbl_setup_cam.width())
        lbl_h = max(1, self.lbl_setup_cam.height())
        mx = float(np.clip(pos.x(), 0, lbl_w - 1))
        my = float(np.clip(pos.y(), 0, lbl_h - 1))
        cx = float(np.clip(mx * (img_w / lbl_w), 0.0, max(0.0, img_w - 1.0)))
        cy = float(np.clip(my * (img_h / lbl_h), 0.0, max(0.0, img_h - 1.0)))
        return cx, cy

    def _save_active_corner_context(self, ctx, refresh_terrain: bool = False):
        step, pts_list, override_attr, conf_attr, save_path, _, _ = ctx
        setattr(self, override_attr, True)
        if self._is_calibration_deferred():
            # 보정 완료 전에는 메모리 초안만 수정하고, 사용자가 [확정!]을 누를 때까지 미확정 상태 및 기존 디스크 파일을 보존한다.
            if conf_attr:
                setattr(self, conf_attr, False)
            if step == "depth_corners" and refresh_terrain:
                self._depth_terrain_dirty = True
            return
        if conf_attr and len(pts_list) == 4:
            setattr(self, conf_attr, True)
            if save_path:
                np.save(save_path, np.array(pts_list, dtype=np.float32))
            if step == "depth_corners" and refresh_terrain:
                self._depth_terrain_dirty = True

    def _on_setup_cam_click(self, event):
        if getattr(self, "_wizard_step_transitioning", False):
            return
        if event.button() == Qt.RightButton:
            self._on_wizard_retry_clicked()
            return
        if event.button() != Qt.LeftButton:
            return

        lbl_w = max(1, self.lbl_setup_cam.width())
        mx = float(np.clip(event.pos().x(), 0, lbl_w - 1))

        # STEP 6 분할 화면에서 우측(보조캠 타일)을 클릭하면 보조캠 수정으로 이동! (확인 후 STEP 6 복귀)
        if self.setup_wizard_step == "ball_5pts":
            _, _, _, _, real2, _ = self.get_logical_cam_streams()
            if real2 and len(getattr(self, "pts2", [])) == 4 and mx > (lbl_w // 2):
                self._cam2_return_to_ball = True
                self._enter_wizard_step("cam2_corners")
            return

        if self.setup_wizard_step == "cam2_corners":
            _, _, _, bgr2, real2, _ = self.get_logical_cam_streams()
            if not real2 or bgr2 is None:
                if hasattr(self, "cam2") and self.cam2 is not None:
                    self.cam2.force_rescan()
                return

        ctx = self._active_corner_context()
        if ctx is None:
            return
        step, pts_list, override_attr, _, _, img_w, img_h = ctx
        cx_img, cy_img = self._setup_label_to_img_xy(event.pos(), img_w, img_h)

        setattr(self, override_attr, True)
        if step == "cam1_corners":
            self._auto_cam1_hold = 0.0
        elif step == "depth_corners":
            self._auto_depth_hold = 0.0
            self._pending_default_depth_roi = False
        elif step == "cam2_corners":
            self._auto_cam2_hold = 0.0

        if len(pts_list) == 4:
            arr = np.array(pts_list, dtype=np.float32)
            nearest_i = int(np.argmin(np.hypot(arr[:, 0] - cx_img, arr[:, 1] - cy_img)))
            self._selected_corner_idx = nearest_i
            self._drag_corner_idx = nearest_i
            pts_list[nearest_i] = [cx_img, cy_img]
            self._save_active_corner_context(ctx, refresh_terrain=False)
        else:
            pts_list.append([cx_img, cy_img])
            if step == "cam1_corners":
                self.pts_confirmed = False
            elif step == "depth_corners":
                self.depth_pts_confirmed = False
            elif step == "cam2_corners":
                self.pts2_confirmed = False
            self._selected_corner_idx = len(pts_list) - 1
            if len(pts_list) == 4:
                ordered = self._order_quad_cw(np.array(pts_list, dtype=np.float32))
                if (
                    step == "cam2_corners"
                    and (getattr(self, "locked_gates_pose_mm", None) or getattr(self, "gates_pose_mm", None))
                    and hasattr(self, "_align_cam2_quad_to_cam1_gates")
                ):
                    _, _, _, bgr2, _, _ = self.get_logical_cam_streams()
                    if bgr2 is not None:
                        ordered = self._align_cam2_quad_to_cam1_gates(bgr2, np.array(ordered, dtype=np.float32)).tolist()
                pts_list[:] = ordered
                self._selected_corner_idx = 0
                self._save_active_corner_context(ctx, refresh_terrain=True)

    def _on_setup_cam_move(self, event):
        if getattr(self, "_wizard_step_transitioning", False):
            return
        drag_i = getattr(self, "_drag_corner_idx", None)
        if drag_i is None or not (event.buttons() & Qt.LeftButton):
            return
        ctx = self._active_corner_context()
        if ctx is None:
            return
        _, pts_list, _, _, _, img_w, img_h = ctx
        if len(pts_list) != 4 or not (0 <= drag_i < 4):
            return
        cx_img, cy_img = self._setup_label_to_img_xy(event.pos(), img_w, img_h)
        pts_list[drag_i] = [cx_img, cy_img]

    def _on_setup_cam_release(self, event):
        drag_i = getattr(self, "_drag_corner_idx", None)
        if drag_i is None:
            return
        self._drag_corner_idx = None
        ctx = self._active_corner_context()
        if ctx is not None:
            self._save_active_corner_context(ctx, refresh_terrain=True)

    def _handle_setup_corner_key(self, event, dry_check: bool = False) -> bool:
        """세팅 페이지 네모 모서리 1px 미세조정(방향키 / 1~4 선택 / Tab 순환 / Enter 확정)."""
        ctx = self._active_corner_context()
        if ctx is None:
            return False
        _, pts_list, _, _, _, img_w, img_h = ctx
        k = event.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            if len(pts_list) == 4:
                if not dry_check:
                    self._on_wizard_confirm_clicked()
                return True
            return False

        if len(pts_list) != 4:
            return False

        if k in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4):
            if not dry_check:
                self._selected_corner_idx = k - Qt.Key_1
            return True
        if k == Qt.Key_Tab:
            if not dry_check:
                self._selected_corner_idx = (int(getattr(self, "_selected_corner_idx", 0)) + 1) % 4
            return True

        deltas = {
            Qt.Key_Left: (-1.0, 0.0),
            Qt.Key_Right: (1.0, 0.0),
            Qt.Key_Up: (0.0, -1.0),
            Qt.Key_Down: (0.0, 1.0),
        }
        if k not in deltas:
            return False
        if not dry_check:
            step_px = 5.0 if (event.modifiers() & Qt.ShiftModifier) else 1.0
            dx, dy = deltas[k]
            idx = int(getattr(self, "_selected_corner_idx", 0)) % 4
            nx = float(np.clip(pts_list[idx][0] + dx * step_px, 0.0, max(0.0, img_w - 1.0)))
            ny = float(np.clip(pts_list[idx][1] + dy * step_px, 0.0, max(0.0, img_h - 1.0)))
            pts_list[idx] = [nx, ny]
            self._save_active_corner_context(ctx, refresh_terrain=True)
        return True
