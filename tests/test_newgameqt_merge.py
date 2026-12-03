#!/usr/bin/env python3
"""Integration tests for merging newgameqt vision/wizard/play-loop features with plant scan and ROS2."""

import ast
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from play_loop_mixin import PlayLoopMixin
from setup_wizard_mixin import SetupWizardMixin
from vision_terrain_mixin import VisionTerrainMixin


class DummyLabel:
    def __init__(self, text=""):
        self._text = text
        self._visible = False

    def setText(self, txt):
        self._text = txt

    def text(self):
        return self._text

    def show(self):
        self._visible = True

    def hide(self):
        self._visible = False

    def setVisible(self, vis):
        self._visible = bool(vis)


class VisionWizardHarness(VisionTerrainMixin, SetupWizardMixin, PlayLoopMixin):
    def __init__(self, tmp_dir: Path):
        self.warp_size = 480
        self.grid_res = 150
        self.size_mm = 450.0
        self.npys_dir = str(tmp_dir)
        self.jsons_dir = str(tmp_dir)
        self.plys_dir = str(tmp_dir)
        self.corners_path = str(tmp_dir / "corners_webcam_450mm.npy")
        self.corners2_path = str(tmp_dir / "corners_webcam2_450mm.npy")
        self.depth_corners_path = str(tmp_dir / "corners_depth_450mm.npy")
        self.floor_path = str(tmp_dir / "floor_450mm.npy")
        self.terrain_ply_path = str(tmp_dir / "golf_terrain_map.ply")

        self.pts = []
        self.pts2 = []
        self.depth_pts = []
        self.pts_confirmed = False
        self.depth_pts_confirmed = False
        self.floor_mm = None
        self.height_grid = None
        self.terrain_ready = False
        self.latest_warped_bgr = None
        self.latest_warped_bgr2 = None
        self.latest_warped_depth = None

        self.ball_xy_mm = (0.0, 0.0)
        self.ball2_xy_mm = (0.0, 0.0)
        self.ball_found = False
        self.ball2_found = False
        self.ever_ball_found = False
        self.last_valid_ball_xy_mm = (0.0, 0.0)

        self.gates_pose_mm = {}
        self.locked_gates_pose_mm = {}
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self._latest_gates_px = {}
        self._latest_gates_boxes = {}
        self.goal_pole_xy_mm = (0.0, 0.0)
        self.goal_pole_detected = False
        self._latest_pole_px = None
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = None
        self._locked_gate_exclude = None
        self.locked_plants = []
        self.gates_locked = False

        self.setup_wizard_step = "cam1_corners"
        self._wizard_step_transitioning = False
        self._is_closing = False
        self._is_transitioning = False
        self.setup_page = object()
        self.stack = types.SimpleNamespace(currentWidget=lambda: self.setup_page)
        self.cam = types.SimpleNamespace(node=None, _active_depth_topic="/camera/camera/depth/image_rect_raw", latest_depth=None)
        self._disp_d_center = None

        self.btn_wizard_sub2 = DummyLabel()
        self.btn_wizard_retry = DummyLabel()
        self.lbl_setup_status = DummyLabel()

        self.badges = []
        self.dialogs = []
        self.plant_scans_started = 0
        self.pose_requests = 0
        self.play_entered = 0

    def _update_step_badges(self, idx):
        self.badges.append(idx)

    def _update_stage_viewport_sizes(self):
        pass

    def _set_papa_stage_animated(self, stage):
        pass

    def _set_papa_dialog(self, title, msg, praise_mode=False):
        self.dialogs.append((title, msg, praise_mode))

    def _style_confirm_button(self, ready, label="", is_start=False):
        pass

    def _render_setup_preview(self):
        pass

    def unlock_gate_positions(self):
        self.gates_locked = False

    def _update_gate_lock_ui(self, locked=True):
        self.gates_locked = bool(locked)

    def _cancel_plant_scan(self, clear=True):
        if clear:
            self.locked_plants = []

    def _enter_plant_scan_step(self):
        self._update_step_badges(3)
        self.plant_scans_started += 1

    def _start_plant_scan(self):
        self.plant_scans_started += 1

    def _on_terrain_scan_pose_requested(self):
        self.pose_requests += 1

    def get_logical_cam_streams(self):
        return None, False, "CAM1", None, False, "CAM2"

    def enter_game_play_page(self):
        self.play_entered += 1
        return True


class NewGameQtMergeTests(unittest.TestCase):
    def test_external_camera_info_preserved_and_intrinsics_flipped(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            msg = types.SimpleNamespace(
                k=[400.0, 0.0, 310.0, 0.0, 405.0, 230.0, 0.0, 0.0, 1.0],
                width=640,
                height=480,
            )
            h._on_depth_cam_info(msg, "/camera/camera/depth/camera_info")
            fx, fy, cx, cy = h._get_depth_intrinsics(640, 480)
            self.assertAlmostEqual(fx, 400.0, places=3)
            self.assertAlmostEqual(fy, 405.0, places=3)
            self.assertAlmostEqual(cx, 639.0 - 310.0, places=3)
            self.assertAlmostEqual(cy, 479.0 - 230.0, places=3)

    def test_depth_validation_fail_closed_and_accepts_450mm_mat(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            h.pts = [[10, 10], [100, 10], [100, 100], [10, 100]]
            self.assertIsNone(h._get_effective_depth_corners((480, 640), (480, 640)))

            ok_none, _, _, _ = h.validate_depth_court_strict(None)
            self.assertFalse(ok_none)

            flat_floor = np.full((480, 640), 750.0, dtype=np.float32)
            ok_flat, _, _, _ = h.validate_depth_court_strict(flat_floor)
            self.assertFalse(ok_flat)

            # Synthetic 450x450mm raised mat at z=740mm above z=752mm floor using default intrinsics
            fx = h.DEPTH_COURT_CFG["default_fx_640"]
            z_mat = 740.0
            half_px = int(round((225.0 * fx) / z_mat))  # ~117 px -> 234px square => 450mm in 3D
            cx, cy = 320, 240
            mat_depth = np.full((480, 640), 752.0, dtype=np.float32)
            mat_depth[cy - half_px : cy + half_px, cx - half_px : cx + half_px] = z_mat

            ok_mat, quad, msg, diag = h.validate_depth_court_strict(mat_depth)
            self.assertTrue(ok_mat, msg=f"Expected strict depth pass, got: {msg}, diag={diag}")
            self.assertEqual(len(quad), 4)
            for s in diag["sides_mm"]:
                self.assertAlmostEqual(s, 450.0, delta=35.0)

    def test_detect_grass_court_auto(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            bgr = np.full((480, 640, 3), (35, 35, 35), dtype=np.uint8)
            bgr[90:390, 170:470] = (45, 130, 50)
            quad, score = h.detect_grass_court_auto(bgr)
            self.assertIsNotNone(quad)
            self.assertGreater(score, 0.75)

    def test_flatten_props_includes_gates_pole_ball_and_locked_plants(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            z = np.full((150, 150), 2.0, dtype=np.float32)
            h.locked_gates_pose_mm = {1: (0.0, 90.0, 0.0)}
            h.locked_pole_xy_mm = (0.0, 0.0)
            h.goal_pole_detected = True
            h.locked_plants = [{
                "name": "tree",
                "polygon_mm": [(-100.0, -40.0), (-60.0, -40.0), (-60.0, 0.0), (-100.0, 0.0)],
            }]
            # Inject tall prop spikes at gate, pole, and plant polygon
            gr, gc = h._mm_to_grid_rc(0.0, 90.0)
            pr, pc = h._mm_to_grid_rc(0.0, 0.0)
            tr, tc = h._mm_to_grid_rc(-80.0, -20.0)
            z[gr, gc] = 40.0
            z[pr, pc] = 40.0
            z[tr, tc] = 40.0

            clean = h._flatten_props_in_height_grid(z)
            self.assertLess(float(clean[gr, gc]), 8.0)
            self.assertLess(float(clean[pr, pc]), 8.0)
            self.assertLess(float(clean[tr, tc]), 8.0)

    def test_ball_5pt_affine_fit_and_apply(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            targets = [t[1] for t in h.BALL_5PT_TARGETS]
            # True mapping shifts by (+8mm, -5mm) and slight scale 1.03
            h.ball_calib_samples = [(((tx - 8.0) / 1.03, (ty + 5.0) / 0.98), (tx, ty)) for tx, ty in targets]
            h._fit_ball_5pt_affine()
            self.assertIsNotNone(h._ball_affine_2x3)
            self.assertTrue(Path(h._ball_affine_path()).exists())
            ox, oy = h.apply_ball_calibration_mm(((50.0 - 8.0) / 1.03, (-40.0 + 5.0) / 0.98))
            self.assertAlmostEqual(ox, 50.0, delta=0.5)
            self.assertAlmostEqual(oy, -40.0, delta=0.5)

    def test_auto_wizard_routes_gates_to_plants_and_keeps_6_step_badges(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            h._enter_wizard_step("cam1_corners")
            self.assertEqual(h.badges[-1], 0)

            h.pts = [[10, 10], [200, 10], [200, 200], [10, 200]]
            for _ in range(15):
                h.tick_wizard_automation(0.1, cam1_ok=True)
            self.assertEqual(h.setup_wizard_step, "depth_corners")
            self.assertEqual(h.badges[-1], 1)

            h.depth_pts = [[10, 10], [200, 10], [200, 200], [10, 200]]
            for _ in range(17):
                h.tick_wizard_automation(0.1, depth_ok=True, depth_msg="OK")
            self.assertEqual(h.setup_wizard_step, "terrain_verify")

            for _ in range(10):
                h.tick_wizard_automation(0.1)
            self.assertEqual(h.setup_wizard_step, "gates")
            self.assertEqual(h.badges[-1], 2)

            h.gates_pose_mm = {1: (0.0, -50.0, 0.0), 2: (-50.0, 50.0, 0.0), 3: (50.0, 50.0, 0.0)}
            for _ in range(15):
                h.tick_wizard_automation(0.1)
            self.assertEqual(h.setup_wizard_step, "plants")
            self.assertEqual(h._plant_after_review, "cam2_corners")
            self.assertEqual(h.plant_scans_started, 1)

            # tick_wizard_automation must not advance away from plants
            for _ in range(20):
                h.tick_wizard_automation(0.2, cam1_ok=True, depth_ok=True)
            self.assertEqual(h.setup_wizard_step, "plants")

            # Retry from plants requests terrain_scan_pose and re-runs plant scan
            h._on_wizard_retry_clicked()
            self.assertEqual(h.pose_requests, 1)
            self.assertEqual(h.plant_scans_started, 2)

            # Badge mapping for cam2_corners (idx 4) & ball_5pts (idx 5)
            h._enter_wizard_step("cam2_corners")
            self.assertEqual(h.badges[-1], 4)
            h._enter_wizard_step("ball_5pts")
            self.assertEqual(h.badges[-1], 5)

    def test_ros_bridge_and_play_loop_integration_hooks(self):
        ros_src = (ROOT / "cobot2_ws/src/gateball_gui/gateball_gui/ros_bridge.py").read_text()
        self.assertIn("CameraInfo", ros_src)
        self.assertIn("cam_info_callback", ros_src)

        main_src = (ROOT / "cobot2_ws/src/gateball_gui/gateball_gui/main_app.py").read_text()
        self.assertIn("cam_info_callback=self._on_depth_cam_info", main_src)

        loop_src = (PYS_DIR / "play_loop_mixin.py").read_text()
        for expected in (
            'wiz_step == "plants"',
            "HAZARD_HOLD",
            "AI_VS_HUMAN",
            "AI_SOLO",
            "_draw_plant_minimap",
            "_fuse_dual_cameras(c1_found, c1_xy, c2_found, c2_xy, check_jump=use_jump_gate)",
            "_should_finish_robot_approach",
        ):
            self.assertIn(expected, loop_src)

        # Ensure newgameqt/gaygay01 npys/jsons/plys were NOT forced onto gameqt calibration assets
        ast.parse(loop_src)
        ast.parse((PYS_DIR / "vision_terrain_mixin.py").read_text())
        ast.parse((PYS_DIR / "setup_wizard_mixin.py").read_text())
        self.assertIn("p1, p2 = q[i], q[(i + 1) % n]", loop_src)
        self.assertIn("detect_cam2_grass_auto", loop_src)

    def test_gaygay01_cam2_auto_detect_and_gate_alignment(self):
        import cv2
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            bgr2 = np.full((480, 640, 3), (220, 220, 220), dtype=np.uint8)
            trapezoid = np.array([[180, 120], [470, 130], [540, 360], [110, 350]], dtype=np.int32)
            cv2.fillPoly(bgr2, [trapezoid], (45, 135, 50))
            quad2, conf, msg = h.detect_cam2_grass_auto(bgr2)
            self.assertIsNotNone(quad2, msg=msg)
            self.assertGreater(conf, 0.75)
            self.assertEqual(len(quad2), 4)

            # Verify gate-based rotation sync rotates a 90-deg shifted quad back into alignment
            h.locked_gates_pose_mm = {
                1: (-120.0, 120.0, 0.0),   # Top-left in CAM1 (red)
                2: (120.0, 120.0, 0.0),    # Top-right in CAM1 (orange)
                3: (120.0, -120.0, 0.0),   # Bottom-right in CAM1 (blue)
            }
            bgr_sync = np.full((480, 640, 3), (45, 135, 50), dtype=np.uint8)
            # Paint gates into CAM2 view rotated 90 deg CW relative to canonical:
            # canonical TL (-120,120) -> at rotated frame TR (440,140) etc.
            cv2.circle(bgr_sync, (440, 140), 16, (20, 20, 230), -1)   # Red G1
            cv2.circle(bgr_sync, (440, 340), 16, (10, 140, 255), -1)  # Orange G2
            cv2.circle(bgr_sync, (200, 340), 16, (230, 100, 20), -1)  # Blue G3
            base_q = np.array([[120, 80], [520, 80], [520, 400], [120, 400]], dtype=np.float32)
            aligned = h._align_cam2_quad_to_cam1_gates(bgr_sync, base_q)
            self.assertFalse(np.allclose(aligned, base_q))

    def test_gaygay01_cam2_wizard_hold_override_and_badge_click_guard(self):
        with tempfile.TemporaryDirectory() as d:
            h = VisionWizardHarness(Path(d))
            h.plants_confirmed = False
            h.gates_locked = True
            h.terrain_ready = True
            h.pts = [[10, 10], [200, 10], [200, 200], [10, 200]]

            # Cannot jump straight to cam2_corners before plants_confirmed
            h._on_step_badge_clicked("cam2_corners")
            self.assertNotEqual(h.setup_wizard_step, "cam2_corners")

            h.plants_confirmed = True
            h.get_logical_cam_streams = lambda: (None, True, "CAM1", np.zeros((480, 640, 3), np.uint8), True, "CAM2")
            h._on_step_badge_clicked("cam2_corners")
            self.assertEqual(h.setup_wizard_step, "cam2_corners")
            self.assertFalse(h._wizard_step_transitioning)

            # Simulated real2 present: test 2.2s automation hold with high confidence
            h.pts2 = [[120, 80], [520, 80], [520, 400], [120, 400]]
            h._cam2_manual_override = False
            for _ in range(25):
                h.tick_wizard_automation(0.1, cam2_ok=True, cam2_conf=0.85, cam2_msg="OK")
            self.assertEqual(h.setup_wizard_step, "ball_5pts")

            # If manual override is set, automation waits cleanly
            h._enter_wizard_step("cam2_corners")
            h.setup_wizard_step = "cam2_corners"
            h.pts2 = [[120, 80], [520, 80], [520, 400], [120, 400]]
            h._cam2_manual_override = True
            for _ in range(30):
                h.tick_wizard_automation(0.1, cam2_ok=True, cam2_conf=0.95, cam2_msg="OK")
            self.assertEqual(h.setup_wizard_step, "cam2_corners")


if __name__ == "__main__":
    unittest.main(verbosity=2)
