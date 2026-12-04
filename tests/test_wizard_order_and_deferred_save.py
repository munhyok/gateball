#!/usr/bin/env python3
"""Tests for reordered setup wizard and commit-on-completion calibration persistence."""

import ast
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEvent, QLibraryInfo, QPoint, Qt  # noqa: E402
from PyQt5.QtGui import QKeyEvent, QMouseEvent  # noqa: E402

_sys_qt_plugins = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _sys_qt_plugins:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _sys_qt_plugins

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pyvista as pv  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from plant_scan_core import ScanConfig  # noqa: E402
from plant_scan_mixin import PlantScanMixin  # noqa: E402
from setup_wizard_mixin import SetupWizardMixin  # noqa: E402
from vision_terrain_mixin import VisionTerrainMixin  # noqa: E402


class _StubBtn:
    def __init__(self):
        self.text = ""
        self.visible = True

    def setText(self, t):
        self.text = t

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def setVisible(self, v):
        self.visible = bool(v)


class _StubLbl:
    def width(self):
        return 640

    def height(self):
        return 480


class _WizardTestHarness(VisionTerrainMixin, PlantScanMixin, SetupWizardMixin):
    DEPTH_COURT_CFG = VisionTerrainMixin.DEPTH_COURT_CFG

    def __init__(self, tmpdir: Path, real2: bool = True):
        self.base_dir = str(tmpdir)
        self.npys_dir = str(tmpdir / "npys")
        self.jsons_dir = str(tmpdir / "jsons")
        self.plys_dir = str(tmpdir / "plys")
        self.images_dir = str(tmpdir / "images")
        for d in (self.npys_dir, self.jsons_dir, self.plys_dir, self.images_dir):
            os.makedirs(d, exist_ok=True)

        self.corners_path = str(tmpdir / "npys" / "corners_webcam_450mm.npy")
        self.corners2_path = str(tmpdir / "npys" / "corners_webcam2_450mm.npy")
        self.depth_corners_path = str(tmpdir / "npys" / "corners_depth_450mm.npy")
        self.floor_path = str(tmpdir / "npys" / "floor_450mm.npy")
        self.terrain_ply_path = str(tmpdir / "plys" / "golf_terrain_map.ply")
        self.cam2_fb_pairs_path = str(tmpdir / "jsons" / "cam2_feedback_pairs.json")
        self.cam2_H_path = str(tmpdir / "npys" / "H_cam2_to_cam1_mm.npy")

        self.warp_size = 480
        self.grid_res = 20
        self.size_mm = 450.0
        self.real2 = bool(real2)
        self.swap_webcams = False
        self._is_closing = False
        self._is_transitioning = False
        self._wizard_step_transitioning = False
        self._held_actions = set()

        self.setup_page = object()
        self.play_page = object()
        self.lobby_page = object()
        self.stack = SimpleNamespace(
            current=self.setup_page,
            currentWidget=lambda: self.stack.current,
            setCurrentWidget=lambda w: setattr(self.stack, "current", w),
        )

        self.cam = SimpleNamespace(
            latest_depth=np.full((480, 640), 700.0, dtype=np.float32),
            latest_bgr=np.full((480, 640, 3), (40, 130, 40), dtype=np.uint8),
            _active_depth_topic="/camera/depth/image_rect_raw",
            last_frame_monotonic=0.0,
        )
        self.bgr2 = np.full((480, 640, 3), (40, 130, 40), dtype=np.uint8)
        self.pts = []
        self.pts2 = []
        self.depth_pts = []
        self.pts_confirmed = False
        self.pts2_confirmed = False
        self.depth_pts_confirmed = False
        self.terrain_ready = False
        self._terrain_mesh = None
        self.height_grid = None
        self.floor_mm = None
        self._floor_valid_mask = None
        self.latest_warped_depth = None
        self.latest_warped_bgr = np.full((480, 480, 3), (40, 130, 40), dtype=np.uint8)
        self.cam2_fb_pairs = []
        self.H_cam2_to_mm = None
        self._cam2_offset_mm = (0.0, 0.0)
        self.gates_pose_mm = {}
        self.locked_gates_pose_mm = {}
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self._latest_gates_px = {}
        self._latest_gates_boxes = {}
        self.goal_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = None
        self.goal_pole_detected = False
        self.ball_found = False
        self.ball2_found = False
        self.ever_ball_found = False
        self.ball_xy_mm = (0.0, 0.0)
        self.ball2_xy_mm = (0.0, 0.0)
        self._ball_offset_xy_mm = (0.0, 0.0)
        self.gates_locked = False
        self.setup_wizard_step = "cam1_corners"

        self.btn_wizard_sub2 = _StubBtn()
        self.btn_wizard_retry = _StubBtn()
        self.btn_quick_skip = _StubBtn()
        self.lbl_setup_cam = _StubLbl()
        self.lbl_setup_status = _StubBtn()
        self.badges_history = []
        self.plant_scans_started = 0

        # Minimal timer stubs to avoid PyQt widget parent issues during _init_plant_scan
        self.plant_scan_config = ScanConfig()
        self.detected_plants = []
        self.locked_plants = []
        self.plants_confirmed = False
        self._plant_scan_result = None
        self._plant_scan_signature = None
        self._plant_preview_bgr = None
        self._plant_scan_state = "idle"
        self._plant_scan_serial = 0
        self._plant_worker = None
        self._plant_restart_pending = False
        self._plant_close_pending = False
        self._plant_after_review = "ball_5pts"
        self._plant_frames = []
        self._plant_last_raw_ref = None
        self._plant_capture_timer = SimpleNamespace(stop=lambda: None)

    def get_logical_cam_streams(self):
        return (
            self.cam.latest_bgr,
            True,
            "CAM1",
            self.bgr2 if self.real2 else None,
            self.real2,
            "CAM2" if self.real2 else "미연결",
        )

    def _stop_all_animations(self):
        pass

    def _bind_step_badge_clicks_once(self):
        pass

    def _update_stage_viewport_sizes(self):
        pass

    def _update_step_badges(self, active_idx: int):
        self.badges_history.append(active_idx)

    def _set_papa_stage_animated(self, _stage: str):
        pass

    def _set_papa_dialog(self, *_args, **_kwargs):
        pass

    def _style_confirm_button(self, *_args, **_kwargs):
        pass

    def _play_setup_char_pop(self):
        pass

    def _render_setup_preview(self):
        pass

    def _update_gate_lock_ui(self, locked: bool = True):
        self.gates_locked = bool(locked)

    def _start_plant_scan(self):
        self.plant_scans_started += 1
        self._plant_scan_state = "review"
        self._plant_scan_result = {
            "objects": [{"id": "tree_1", "name": "tree", "name_ko": "나무", "centroid_mm": [30.0, 20.0],
                         "polygon_mm": [[20.0, 10.0], [40.0, 10.0], [40.0, 30.0], [20.0, 30.0]],
                         "confidence": 0.9, "observed_frames": 3, "total_frames": 3, "area_mm2": 400.0}],
            "unstable_objects": [],
            "counts": {"tree": 1, "rock": 0},
            "captured_frames": 3,
            "model_sha256": "deadbeef",
            "model_names": {"0": "tree", "1": "rock"},
            "homography_raw_cam1_to_map": np.eye(3).tolist(),
            "preview_bgr": np.zeros((480, 480, 3), dtype=np.uint8),
        }

    def _plant_camera_context(self):
        sig = {"shape": [480, 640, 3], "pts": self.pts}
        return self.cam.latest_bgr, sig

    def _plant_review_dialog(self, allow_accept=True):
        return True

    def unlock_gate_positions(self):
        self.gates_locked = False
        self.locked_gates_pose_mm = {}

    def enter_game_play_page(self):
        self._commit_completed_calibration()
        return True


def _write_initial_completed_calibration(h: _WizardTestHarness):
    old_c1 = np.array([[90, 50], [510, 50], [520, 430], [80, 430]], dtype=np.float32)
    old_c2 = np.array([[100, 70], [520, 70], [540, 410], [80, 410]], dtype=np.float32)
    old_d = np.array([[160, 80], [490, 80], [490, 410], [160, 410]], dtype=np.float32)
    np.save(h.corners_path, old_c1)
    np.save(h.corners2_path, old_c2)
    np.save(h.depth_corners_path, old_d)
    np.save(h.floor_path, np.full((h.warp_size, h.warp_size), 700.0, dtype=np.float32))
    lin = np.linspace(-225.0, 225.0, h.grid_res)
    X, Y = np.meshgrid(lin, -lin)
    verts = np.column_stack([X.ravel(), Y.ravel(), np.zeros(h.grid_res * h.grid_res, dtype=np.float32)])
    pv.PolyData(verts).save(h.terrain_ply_path)
    with open(Path(h.jsons_dir) / "locked_gates.json", "w", encoding="utf-8") as f:
        json.dump({"gates": {"1": [0.0, 90.0, 0.0]}, "pole": [0.0, 0.0]}, f)
    return old_c1, old_c2, old_d


class WizardOrderAndDeferredSaveTests(unittest.TestCase):
    def test_modified_files_parse_cleanly(self):
        for fname in (
            "setup_page_mixin.py",
            "setup_wizard_mixin.py",
            "vision_terrain_mixin.py",
            "plant_scan_mixin.py",
            "turn_rules_mixin.py",
            "lobby_ui_mixin.py",
            "game.py",
        ):
            path = PYS_DIR / fname
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_new_6_step_order_and_gate_sync_and_ball_cam2_return(self):
        with tempfile.TemporaryDirectory() as d:
            h = _WizardTestHarness(Path(d), real2=True)
            h.enter_game_setup_page()

            # Step 1: cam1_corners (badge 0)
            self.assertEqual(h.setup_wizard_step, "cam1_corners")
            self.assertEqual(h.badges_history[-1], 0)
            h.pts = [[80.0, 60.0], [560.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
            h._on_wizard_confirm_clicked()

            # Step 2: cam2_corners immediately follows cam1_corners (badge 1)
            self.assertEqual(h.setup_wizard_step, "cam2_corners")
            self.assertEqual(h.badges_history[-1], 1)

            # Start CAM2 with canonical [TL, TR, BR, BL] pixel order before gates are placed;
            # later when gates are locked rotated 90 deg CW in CAM2 view, gate sync must align pts2!
            h.pts2 = [[120.0, 80.0], [520.0, 80.0], [520.0, 400.0], [120.0, 400.0]]
            pts2_before_gate_sync = [list(p) for p in h.pts2]
            h._on_wizard_confirm_clicked()

            # Step 3: depth_corners follows cam2_corners (badge 2)
            self.assertEqual(h.setup_wizard_step, "depth_corners")
            self.assertEqual(h.badges_history[-1], 2)
            h.depth_pts = [[150.0, 70.0], [490.0, 70.0], [490.0, 410.0], [150.0, 410.0]]
            h._depth_manual_override = True
            h._on_wizard_confirm_clicked()

            # Step 4: gates (badge 3)
            self.assertEqual(h.setup_wizard_step, "gates")
            self.assertEqual(h.badges_history[-1], 3)

            # Paint gates rotated 90 deg in CAM2 frame so _sync_cam2_after_gates fixes pts2 order
            h.gates_pose_mm = {
                1: (-120.0, 120.0, 0.0),
                2: (120.0, 120.0, 0.0),
                3: (120.0, -120.0, 0.0),
            }
            bgr_sync = np.full((480, 640, 3), (45, 135, 50), dtype=np.uint8)
            cv2.circle(bgr_sync, (440, 140), 16, (20, 20, 230), -1)
            cv2.circle(bgr_sync, (440, 340), 16, (10, 140, 255), -1)
            cv2.circle(bgr_sync, (200, 340), 16, (230, 100, 20), -1)
            h.bgr2 = bgr_sync
            h._on_wizard_confirm_clicked()

            # CAM2 pts2 must be aligned once gates locked, and step must move to plants (badge 4)
            self.assertNotEqual(h.pts2, pts2_before_gate_sync)
            self.assertEqual(h.setup_wizard_step, "plants")
            self.assertEqual(h.badges_history[-1], 4)

            # Step 5 -> Step 6: confirming plants advances to ball_5pts (badge 5) and keeps pts2
            _, h._plant_scan_signature = h._plant_camera_context()
            h._confirm_plant_scan()
            self.assertEqual(h.setup_wizard_step, "ball_5pts")
            self.assertEqual(h.badges_history[-1], 5)
            self.assertEqual(len(h.pts2), 4)

            # Clicking right half in ball_5pts opens cam2_corners and confirming returns to ball_5pts
            ev = QMouseEvent(
                QEvent.MouseButtonPress,
                QPoint(500, 200),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            h._on_setup_cam_click(ev)
            self.assertEqual(h.setup_wizard_step, "cam2_corners")
            h._on_wizard_confirm_clicked()
            self.assertEqual(h.setup_wizard_step, "ball_5pts")

    def test_no_premature_save_or_confirm_before_wizard_completion(self):
        with tempfile.TemporaryDirectory() as d:
            h = _WizardTestHarness(Path(d), real2=True)
            old_c1, old_c2, old_d = _write_initial_completed_calibration(h)

            h.enter_game_setup_page()
            self.assertTrue(h._is_calibration_deferred())

            # 1) Auto stabilization hold on CAM1 must enter manual mode WITHOUT confirming or writing disk
            h.pts = [[111.0, 61.0], [541.0, 61.0], [541.0, 411.0], [111.0, 411.0]]
            for _ in range(15):
                h.tick_wizard_automation(0.1, cam1_ok=True)
            self.assertTrue(h._cam1_manual_override)
            self.assertFalse(h.pts_confirmed)
            self.assertTrue(np.allclose(np.load(h.corners_path), old_c1))

            # Clicking / moving corner edits draft in memory ONLY and keeps confirmed=False
            click_ev = QMouseEvent(
                QEvent.MouseButtonPress,
                QPoint(111, 61),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            h._on_setup_cam_click(click_ev)
            key_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
            h._handle_setup_corner_key(key_ev)
            self.assertFalse(h.pts_confirmed)
            self.assertTrue(np.allclose(np.load(h.corners_path), old_c1))

            # Uncommitted draft must NOT overwrite _refresh_saved_backups
            h._refresh_saved_backups()
            self.assertTrue(np.allclose(np.array(h._saved_pts_backup, dtype=np.float32), old_c1))

            # Confirm CAM1 -> advances in memory only, disk still old_c1
            new_c1 = [list(p) for p in h.pts]
            h._on_wizard_confirm_clicked()
            self.assertTrue(h.pts_confirmed)
            self.assertTrue(np.allclose(np.load(h.corners_path), old_c1))

            # 2) Auto hold on CAM2 -> NO auto confirm, NO disk write
            self.assertEqual(h.setup_wizard_step, "cam2_corners")
            h.pts2 = [[121.0, 71.0], [531.0, 71.0], [531.0, 401.0], [121.0, 401.0]]
            for _ in range(25):
                h.tick_wizard_automation(0.1, cam2_ok=True, cam2_conf=0.90)
            self.assertTrue(h._cam2_manual_override)
            self.assertFalse(h.pts2_confirmed)
            self.assertTrue(np.allclose(np.load(h.corners2_path), old_c2))
            new_c2 = [list(p) for p in h.pts2]
            h._on_wizard_confirm_clicked()
            self.assertTrue(np.allclose(np.load(h.corners2_path), old_c2))

            # 3) Depth ROI adjustment + Retry + floor zero + confirm -> disk STILL untouched!
            self.assertEqual(h.setup_wizard_step, "depth_corners")
            h.depth_pts = [[175.0, 85.0], [505.0, 85.0], [505.0, 415.0], [175.0, 415.0]]
            h._depth_manual_override = True
            h._update_depth_roi_warp(h.cam.latest_depth)
            self.assertTrue(h.save_floor_zero())
            new_d = [list(p) for p in h.depth_pts]
            h._on_wizard_confirm_clicked()
            self.assertTrue(np.allclose(np.load(h.depth_corners_path), old_d))

            # Retry in CAM1 must NOT delete corners_webcam_450mm.npy while deferred
            h._enter_wizard_step("cam1_corners")
            h._on_wizard_retry_clicked()
            self.assertTrue(os.path.exists(h.corners_path))
            self.assertTrue(np.allclose(np.load(h.corners_path), old_c1))

            # Restore CAM1/depth & proceed through gates -> plants -> abort before play
            h.pts = new_c1
            h.pts_confirmed = True
            h._enter_wizard_step("gates")
            h.gates_pose_mm = {1: (10.0, 80.0, 0.0), 2: (-90.0, -80.0, 0.0), 3: (90.0, -80.0, 0.0)}
            h._on_wizard_confirm_clicked()
            self.assertEqual(h.setup_wizard_step, "plants")
            _, h._plant_scan_signature = h._plant_camera_context()
            h._confirm_plant_scan()
            self.assertEqual(h.setup_wizard_step, "ball_5pts")

            # Still before play -> locked_gates.json, locked_plants.json, corners* MUST still equal initial state!
            with open(Path(h.jsons_dir) / "locked_gates.json", "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f)["gates"]["1"], [0.0, 90.0, 0.0])
            self.assertFalse((Path(h.jsons_dir) / "locked_plants.json").exists())
            self.assertTrue(np.allclose(np.load(h.corners_path), old_c1))
            self.assertTrue(np.allclose(np.load(h.corners2_path), old_c2))
            self.assertTrue(np.allclose(np.load(h.depth_corners_path), old_d))

            # Completing ball_5pts -> enter_game_play_page commits everything cleanly
            h.ball_calib_samples = [
                ((-135.0, 135.0), (-135.0, 135.0)),
                ((135.0, 135.0), (135.0, 135.0)),
                ((135.0, -135.0), (135.0, -135.0)),
                ((-135.0, -135.0), (-135.0, -135.0)),
            ]
            h._fit_ball_5pt_affine()
            self.assertFalse(os.path.exists(h._ball_affine_path()))
            h.enter_game_play_page()

            self.assertFalse(h._is_calibration_deferred())
            self.assertTrue(np.allclose(np.load(h.corners_path), np.array(new_c1, dtype=np.float32)))
            self.assertTrue(np.allclose(np.load(h.corners2_path), np.array(new_c2, dtype=np.float32)))
            self.assertTrue(np.allclose(np.load(h.depth_corners_path), np.array(new_d, dtype=np.float32)))
            self.assertTrue(os.path.exists(h.floor_path + ".roi.npz"))
            self.assertTrue((Path(h.jsons_dir) / "locked_plants.json").exists())
            self.assertTrue(os.path.exists(h._ball_affine_path()))
            with open(Path(h.jsons_dir) / "locked_gates.json", "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f)["gates"]["1"], [10.0, 80.0, 0.0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
