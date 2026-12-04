#!/usr/bin/env python3
"""Regression tests for saved ROI & terrain restoration in _quick_load_saved_and_start."""

import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QLibraryInfo  # noqa: E402

_sys_qt_plugins = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _sys_qt_plugins:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _sys_qt_plugins

import numpy as np  # noqa: E402
import pyvista as pv  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from setup_wizard_mixin import SetupWizardMixin  # noqa: E402
from vision_terrain_mixin import VisionTerrainMixin  # noqa: E402


class _FakeBtn:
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


class _FakeCam:
    def __init__(self, depth=None):
        self.latest_depth = depth
        self._active_depth_topic = "/camera/depth/image_rect_raw"


class _QuickLoadHarness(VisionTerrainMixin, SetupWizardMixin):
    DEPTH_COURT_CFG = VisionTerrainMixin.DEPTH_COURT_CFG

    def __init__(self, tmpdir: Path, depth_arr=None):
        self.npys_dir = str(tmpdir / "npys")
        self.jsons_dir = str(tmpdir / "jsons")
        self.plys_dir = str(tmpdir / "plys")
        os.makedirs(self.npys_dir, exist_ok=True)
        os.makedirs(self.jsons_dir, exist_ok=True)
        os.makedirs(self.plys_dir, exist_ok=True)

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
        self.cam = _FakeCam(depth=depth_arr)
        self.cam2_fb_pairs = []
        self.H_cam2_to_mm = None
        self.pts = []
        self.pts2 = []
        self.depth_pts = []
        self.pts_confirmed = False
        self.pts2_confirmed = False
        self.depth_pts_confirmed = False
        self.terrain_ready = False
        self._terrain_mesh = None
        self.height_grid = None
        self.locked_plants = []
        self.plants_confirmed = False
        self.gates_pose_mm = {}
        self.locked_gates_pose_mm = {}
        self.goal_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_xy_mm = (0.0, 0.0)
        self._roi_requires_rescan = False
        self._depth_terrain_dirty = False
        self._depth_roi_signature = None
        self.invalidated = []
        self.btn_wizard_sub2 = _FakeBtn()
        self.btn_wizard_retry = _FakeBtn()
        self.btn_quick_skip = _FakeBtn()
        self.entered_steps = []

        # Save valid ROIs and terrain PLY to disk
        np.save(self.corners_path, np.array([[100, 50], [500, 50], [520, 440], [80, 440]], dtype=np.float32))
        np.save(self.corners2_path, np.array([[70, 430], [150, 80], [530, 75], [600, 440]], dtype=np.float32))
        np.save(self.depth_corners_path, np.array([[180, 90], [500, 95], [495, 420], [175, 415]], dtype=np.float32))
        lin = np.linspace(-225.0, 225.0, self.grid_res)
        X, Y = np.meshgrid(lin, -lin)
        pts = np.column_stack([X.ravel(), Y.ravel(), np.full(self.grid_res * self.grid_res, 2.5, dtype=np.float32)])
        pv.PolyData(pts).save(self.terrain_ply_path)

    def _invalidate_cam_detector(self, cam_tag: str):
        self.invalidated.append(cam_tag)

    def _update_gate_lock_ui(self, locked: bool = True):
        pass

    def _load_locked_gates_from_disk(self) -> bool:
        return True

    def _cancel_plant_scan(self, clear: bool = False):
        pass

    def _enter_plant_scan_step(self):
        self.entered_steps.append("plants")

    def _bind_step_badge_clicks_once(self):
        pass

    def _reset_auto_timers(self):
        pass

    def _update_stage_viewport_sizes(self):
        pass

    def _update_step_badges(self, _idx: int):
        pass

    def _set_papa_stage_animated(self, _stage: str):
        pass

    def _set_papa_dialog(self, *_a, **_kw):
        pass

    def _style_confirm_button(self, *_a, **_kw):
        pass

    def get_logical_cam_streams(self):
        return (None, False, "CAM1", np.zeros((480, 640, 3), dtype=np.uint8), True, "CAM2")


class QuickLoadRoiTests(unittest.TestCase):
    def test_modified_files_parse_cleanly(self):
        for fname in ("setup_wizard_mixin.py", "vision_terrain_mixin.py"):
            path = PYS_DIR / fname
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_quick_load_restores_all_rois_and_preserves_terrain_when_depth_fails_prior_tick(self):
        with tempfile.TemporaryDirectory() as d:
            depth = np.full((480, 640), 700.0, dtype=np.float32)
            h = _QuickLoadHarness(Path(d), depth_arr=depth)

            # Simulate enter_game_setup_page clearing depth_pts -> failed _update_depth_roi_warp setting _roi_requires_rescan=True
            h.depth_pts = []
            self.assertFalse(h._update_depth_roi_warp(depth))
            self.assertTrue(h._roi_requires_rescan)

            # User clicks [⚡ 이전 보정 불러오기]
            h._quick_load_saved_and_start()

            self.assertEqual(len(h.pts), 4)
            self.assertEqual(len(h.pts2), 4)
            self.assertEqual(len(h.depth_pts), 4)
            self.assertTrue(h.pts_confirmed)
            self.assertTrue(h.pts2_confirmed)
            self.assertTrue(h.depth_pts_confirmed)
            self.assertTrue(h._cam1_manual_override)
            self.assertTrue(h._cam2_manual_override)
            self.assertTrue(h._depth_manual_override)
            self.assertEqual(set(h.invalidated), {"CAM1", "CAM2"})
            self.assertTrue(h.terrain_ready)
            self.assertIsNotNone(h._terrain_mesh)
            self.assertFalse(h._roi_requires_rescan)
            self.assertTrue(h._last_depth_roi_ok)

            # Subsequent setup/play ticks must NOT wipe restored terrain
            self.assertTrue(h._update_depth_roi_warp(depth))
            self.assertTrue(h.terrain_ready)
            self.assertIsNotNone(h._terrain_mesh)
            self.assertFalse(h._roi_requires_rescan)

    def test_quick_load_preserves_terrain_when_first_depth_arrives_later_and_badge_revisit_keeps_rois(self):
        with tempfile.TemporaryDirectory() as d:
            h = _QuickLoadHarness(Path(d), depth_arr=None)
            h._quick_load_saved_and_start()
            self.assertTrue(h.terrain_ready)
            self.assertTrue(h._preserve_loaded_terrain_once)

            # First real depth arrives on a later tick
            depth = np.full((480, 640), 700.0, dtype=np.float32)
            self.assertTrue(h._update_depth_roi_warp(depth))
            self.assertTrue(h.terrain_ready)
            self.assertIsNotNone(h._terrain_mesh)
            self.assertFalse(h._roi_requires_rescan)
            self.assertFalse(h._depth_terrain_dirty)

            # Revisiting CAM1 / CAM2 wizard step must NOT erase the loaded confirmed ROIs
            saved_pts = [list(p) for p in h.pts]
            saved_pts2 = [list(p) for p in h.pts2]
            h._enter_wizard_step("cam1_corners")
            self.assertEqual(h.pts, saved_pts)
            self.assertTrue(h.pts_confirmed)
            h._enter_wizard_step("cam2_corners")
            self.assertEqual(h.pts2, saved_pts2)
            self.assertTrue(h.pts2_confirmed)


if __name__ == "__main__":
    unittest.main()
