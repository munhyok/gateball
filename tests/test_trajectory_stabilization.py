import os
import sys
import math
import unittest

import cv2
import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QLibraryInfo

_qt_plugin_path = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _qt_plugin_path:
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", _qt_plugin_path)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYS_DIR = os.path.join(ROOT_DIR, "gameqt", "pys")
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
for _p in (PYS_DIR, TESTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from cam2_ball_detector import Cam2BallDetector
from turn_rules_mixin import TurnRulesMixin
from vision_terrain_mixin import VisionTerrainMixin


def _make_base_turf(width=640, height=480, bgr=(38, 128, 42)):
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :] = bgr
    return img


class _TrajHarness(VisionTerrainMixin, TurnRulesMixin):
    def __init__(self):
        self.warp_size = 480
        self.size_mm = 450.0
        self.pts = [[80.0, 60.0], [560.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
        self.pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
        self.H_cam2_to_mm = None
        self.locked_pole_xy_mm = None
        self.locked_gates = []
        self.locked_plants = []
        self.locked_ball_xy_mm = (0.0, 0.0)
        self.ai_locked_ball_xy_mm = None
        self.ball_xy_mm = (0.0, 0.0)
        self.ball_found = False
        self.ever_ball_found = True
        self.next_target_stage = 1
        self.ai_target_stage = 1
        self.turn_phase = "BALL_ROLLING"
        self.current_turn_owner = "HUMAN"
        self.game_mode = "PRACTICE"
        self._cam2_ball_detector = None
        self._cam1_ball_detector = None
        self._cam1_last_ball_raw = None
        self._cam2_last_ball_raw = None
        self._traj_active = False
        self._traj_points_mm = []
        self._traj_last_valid_xy = None
        self._traj_missed_frames = 0
        self._traj_vel_xy = (0.0, 0.0)
        self._traj_pending_spike = None

    def _check_gateball_segment(self, p0, p1, render_ring=False):
        return False

    def get_M_bgr1(self):
        dst = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
        return cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst)

    def get_M_bgr2(self):
        dst = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
        return cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst)


class TrajectoryStabilizationTests(unittest.TestCase):
    def test_step_live_trajectory_rejects_one_frame_spike_and_confirms_two_frame_move(self):
        h = _TrajHarness()
        h._init_live_trajectory((0.0, 0.0))

        # Smooth movement along +x
        self.assertTrue(h._step_live_trajectory(True, (5.0, 0.0)))
        self.assertTrue(h._step_live_trajectory(True, (11.0, 0.5)))
        self.assertTrue(h._step_live_trajectory(True, (18.0, 1.0)))
        pts_before_spike = list(h._traj_points_mm)
        valid_before_spike = h._traj_last_valid_xy

        # 1-frame glare spike (> 26mm jump) must be rejected and not added to trajectory
        accepted_spike = h._step_live_trajectory(True, (90.0, -75.0))
        self.assertFalse(accepted_spike)
        self.assertEqual(h._traj_points_mm, pts_before_spike)
        self.assertEqual(h._traj_last_valid_xy, valid_before_spike)
        self.assertIsNotNone(h._traj_pending_spike)

        # Next frame back near the real moving path clears pending spike & continues smoothly
        accepted_recover = h._step_live_trajectory(True, (24.0, 1.2))
        self.assertTrue(accepted_recover)
        self.assertIsNone(h._traj_pending_spike)
        self.assertLess(h._traj_last_valid_xy[0], 30.0)

        # 2 consecutive consistent frames (>26mm jump, <=22mm apart) confirm true new position
        first_new = h._step_live_trajectory(True, (95.0, 12.0))
        self.assertFalse(first_new)
        second_new = h._step_live_trajectory(True, (101.0, 13.0))
        self.assertTrue(second_new)
        self.assertIsNone(h._traj_pending_spike)
        self.assertGreater(h._traj_last_valid_xy[0], 90.0)
        self.assertAlmostEqual(h._traj_last_valid_xy[0], 101.0, places=2)
        self.assertAlmostEqual(h._traj_last_valid_xy[1], 13.0, places=2)

    def test_raw_detector_excludes_rock_ai_ball_and_prefers_near_prior_white_ball(self):
        h = _TrajHarness()
        h.game_mode = "AI_VS_HUMAN"
        h.turn_phase = "BALL_ROLLING"
        h.ever_ball_found = True
        h._traj_active = True
        h._traj_last_valid_xy = (-60.0, -50.0)
        h.locked_ball_xy_mm = (-60.0, -50.0)
        h.ai_locked_ball_xy_mm = (-50.0, -70.0)
        h.locked_plants = [
            {
                "name": "rock",
                "polygon_mm": [(-70.0, -35.0), (-45.0, -35.0), (-45.0, -15.0), (-70.0, -15.0)],
            }
        ]

        M = h.get_M_bgr2()
        M_inv = np.linalg.inv(M)

        def mm_to_raw(x_mm, y_mm):
            u_w = ((float(x_mm) + 225.0) / 450.0) * 480.0
            v_w = ((225.0 - float(y_mm)) / 450.0) * 480.0
            px = cv2.perspectiveTransform(np.array([[[u_w, v_w]]], dtype=np.float32), M_inv)[0][0]
            return float(px[0]), float(px[1])

        rock_px = mm_to_raw(-58.0, -25.0)
        ai_overlap_px = mm_to_raw(-52.0, -65.0)
        far_glare_px = mm_to_raw(140.0, 140.0)
        real_ball_px = mm_to_raw(-55.0, -48.0)

        class _FakeDetector:
            def detect(self, bgr, pts_raw, prior_raw_px=None, **kwargs):
                return {
                    "candidates": [
                        {"x": rock_px[0], "y": rock_px[1], "score": 1.0, "conf": 0.99, "src": "fake"},
                        {"x": ai_overlap_px[0], "y": ai_overlap_px[1], "score": 0.99, "conf": 0.98, "src": "fake"},
                        {"x": far_glare_px[0], "y": far_glare_px[1], "score": 0.98, "conf": 0.97, "src": "fake"},
                        {"x": real_ball_px[0], "y": real_ball_px[1], "score": 0.72, "conf": 0.72, "src": "fake"},
                    ],
                    "orange_candidates": [],
                }

        h._cam2_ball_detector = _FakeDetector()
        img = _make_base_turf()
        _, _, _, xy_mm, found, _ = h._run_raw_cam_ball_detector(
            "CAM2",
            img,
            h.pts2,
            M,
            use_local_first=False,
        )
        self.assertTrue(found)
        self.assertLess(math.hypot(xy_mm[0] - (-55.0), xy_mm[1] - (-48.0)), 3.0)

    def test_fuse_dual_cameras_rejects_uncorroborated_cam2_jump(self):
        h = _TrajHarness()
        h._traj_active = True
        h._traj_last_valid_xy = (0.0, 0.0)
        h.locked_ball_xy_mm = (0.0, 0.0)
        h._traj_missed_frames = 0

        # CAM2 jumps 44.7mm (within TRACK_BASE_JUMP_MM=58.0, but >= TRACK_SPIKE_JUMP_MM=26.0)
        # while CAM1 stays at (4.0, 2.0) and disagrees with CAM2 by 40.2mm (> 35.0mm)
        found, fused_xy, src = h._fuse_dual_cameras_for(
            True,
            (4.0, 2.0),
            True,
            (40.0, 20.0),
            check_jump=True,
        )
        self.assertTrue(found)
        self.assertIn("CAM1", str(src))
        self.assertLess(math.hypot(fused_xy[0] - 4.0, fused_xy[1] - 2.0), 1e-6)

    def test_cam2_detector_rejects_dim_and_saturated_false_whites(self):
        det = Cam2BallDetector()
        pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]

        # Dim greenish-gray spot (V < 125 and higher saturation): should not match white ball
        img_dim = _make_base_turf()
        cv2.circle(img_dim, (300, 240), 7, (95, 118, 95), -1)
        res_dim = det.detect(img_dim, pts2, prior_raw_px=None)
        self.assertEqual(len(res_dim["candidates"]), 0)

        # True bright white ball (high V, low S, clear contrast) passes
        img_white = _make_base_turf()
        cv2.circle(img_white, (300, 240), 7, (250, 250, 250), -1)
        res_white = det.detect(img_white, pts2, prior_raw_px=None)
        self.assertGreaterEqual(len(res_white["candidates"]), 1)
        cand = res_white["candidates"][0]
        self.assertLess(math.hypot(cand["x"] - 300.0, cand["y"] - 240.0), 4.0)


if __name__ == "__main__":
    unittest.main()
