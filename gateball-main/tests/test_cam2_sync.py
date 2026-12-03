#!/usr/bin/env python3
"""Unit tests for CAM2 feedback outlier filtering and unwarped minimap display."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from game import SandGolfGameWindow  # noqa: E402
from play_loop_mixin import PlayLoopMixin  # noqa: E402


class DummyCam2Harness(PlayLoopMixin):
    def __init__(self, tmp_dir: Path):
        self.warp_size = 480
        self.size_mm = 450.0
        self.cam2_fb_pairs_path = str(tmp_dir / "cam2_feedback_pairs.json")
        self.cam2_H_path = str(tmp_dir / "H_cam2_to_cam1_mm.npy")
        self.cam2_fb_pairs = []
        self.H_cam2_to_mm = None
        self._cam2_offset_mm = (0.0, 0.0)
        self._fb_status_msg = ""
        self.ball_found = True
        self.ball2_found = True
        self.ball_xy_mm = (0.0, 0.0)
        self._latest_b2_warp_px = (240.0, 240.0)

    _cam2_warp_px_to_raw_mm = SandGolfGameWindow._cam2_warp_px_to_raw_mm
    _recompute_and_save_cam2_homography = SandGolfGameWindow._recompute_and_save_cam2_homography
    _capture_cam1_to_cam2_feedback_point = SandGolfGameWindow._capture_cam1_to_cam2_feedback_point


class Cam2SyncTests(unittest.TestCase):
    def test_saved_cam2_feedback_pairs_and_homography_are_clean(self):
        pairs_path = ROOT / "gameqt" / "jsons" / "cam2_feedback_pairs.json"
        h_path = ROOT / "gameqt" / "npys" / "H_cam2_to_cam1_mm.npy"
        if not pairs_path.is_file() or not h_path.is_file():
            self.skipTest("CAM2 calibration files not present on disk")
        pairs = json.loads(pairs_path.read_text(encoding="utf-8"))
        H2 = np.load(h_path)
        self.assertGreaterEqual(len(pairs), 4)
        self.assertEqual(H2.shape, (3, 3))
        for p in pairs:
            rx = (p["u2"] / 480.0) * 450.0 - 225.0
            ry = 225.0 - (p["v2"] / 480.0) * 450.0
            self.assertLessEqual(float(np.hypot(rx - p["x1"], ry - p["y1"])), 45.0)
            mapped = cv2.perspectiveTransform(np.array([[[p["u2"], p["v2"]]]], dtype=np.float32), H2)[0][0]
            self.assertLessEqual(float(np.hypot(mapped[0] - p["x1"], mapped[1] - p["y1"])), 5.0)

    def test_capture_rejects_outlier_and_recompute_drops_bad_5th_point(self):
        with tempfile.TemporaryDirectory() as d:
            h = DummyCam2Harness(Path(d))
            # Reject a 75mm outlier on capture
            h.ball_xy_mm = (135.0, 135.0)
            h._latest_b2_warp_px = (423.0, 166.0)  # raw=(171.6, 69.4) -> ~75mm off
            ok = h._capture_cam1_to_cam2_feedback_point(allow_overwrite=False)
            self.assertFalse(ok)
            self.assertEqual(len(h.cam2_fb_pairs), 0)

            # 4 valid shifted points + 1 slightly bad (30mm off) 5th point -> leave-one-out keeps clean H
            true_pts = [(-120.0, 120.0), (120.0, 120.0), (120.0, -120.0), (-120.0, -120.0)]
            for x1, y1 in true_pts:
                u2 = ((x1 + 10.0 + 225.0) / 450.0) * 480.0
                v2 = ((225.0 - (y1 - 8.0)) / 450.0) * 480.0
                h.cam2_fb_pairs.append({"u2": u2, "v2": v2, "x1": x1, "y1": y1})
            # 5th point within 45mm raw gate (28mm off) but inconsistent with homography
            u_bad = ((0.0 + 28.0 + 225.0) / 450.0) * 480.0
            v_bad = ((225.0 - 0.0) / 450.0) * 480.0
            h.cam2_fb_pairs.append({"u2": u_bad, "v2": v_bad, "x1": 0.0, "y1": 0.0})

            self.assertTrue(h._recompute_and_save_cam2_homography())
            self.assertIsNotNone(h.H_cam2_to_mm)
            for x1, y1 in true_pts:
                u2 = ((x1 + 10.0 + 225.0) / 450.0) * 480.0
                v2 = ((225.0 - (y1 - 8.0)) / 450.0) * 480.0
                mapped = cv2.perspectiveTransform(np.array([[[u2, v2]]], dtype=np.float32), h.H_cam2_to_mm)[0][0]
                self.assertLess(float(np.hypot(mapped[0] - x1, mapped[1] - y1)), 1.0)

    def test_play_minimap_cam2_uses_original_view_and_inverse_projection(self):
        loop_src = (PYS_DIR / "play_loop_mixin.py").read_text(encoding="utf-8")
        self.assertIn("CAM2(원본)", loop_src)
        self.assertIn("def _cam2_warp_to_canvas", loop_src)
        self.assertIn("def _mm_to_cam2_canvas", loop_src)

    def test_manual_field_rescan_triggers_robot_approach(self):
        turn_src = (PYS_DIR / "turn_rules_mixin.py").read_text(encoding="utf-8")
        scene_src = (PYS_DIR / "play_scene_mixin.py").read_text(encoding="utf-8")
        self.assertIn("def _on_manual_field_rescan_clicked", turn_src)
        self.assertIn("_on_manual_field_rescan_clicked", scene_src)
        self.assertNotIn("def _on_manual_rescan_clicked", turn_src)

    def test_manual_rescan_triggers_robot_approach(self):
        scene_src = (PYS_DIR / "play_scene_mixin.py").read_text(encoding="utf-8")
        turn_src = (PYS_DIR / "turn_rules_mixin.py").read_text(encoding="utf-8")
        self.assertIn("_on_manual_field_rescan_clicked", scene_src)
        self.assertIn("def _on_manual_field_rescan_clicked", turn_src)
        self.assertIn("self._enter_phase_robot_approach()", turn_src)

    def test_manual_rescan_triggers_robot_approach_on_human_turn(self):
        from turn_rules_mixin import TurnRulesMixin

        class RescanHarness:
            def __init__(self):
                self.play_page = object()
                self.stack = type("S", (), {"currentWidget": lambda _s: self.play_page})()
                self.turn_phase = "AIMING"
                self.game_mode = "PRACTICE"
                self.current_turn_type = "HUMAN"
                self._align_requested_in_rolling = True
                self.rescan_calls = []
                self.approach_calls = 0

            _is_ai_turn = TurnRulesMixin._is_ai_turn
            _on_manual_field_rescan_clicked = TurnRulesMixin._on_manual_field_rescan_clicked

            def _rescan_field_from_cameras(self, scan_gates=True, render_scene=False):
                self.rescan_calls.append((scan_gates, render_scene))

            def _enter_phase_robot_approach(self):
                self.approach_calls += 1

        h = RescanHarness()
        h._on_manual_field_rescan_clicked()
        self.assertEqual(h.rescan_calls, [(True, True)])
        self.assertEqual(h.approach_calls, 1)
        self.assertFalse(h._align_requested_in_rolling)

        # Should not trigger robot approach during SWINGING or AI turn
        h.turn_phase = "SWINGING"
        h._on_manual_field_rescan_clicked()
        self.assertEqual(h.approach_calls, 1)

        h.turn_phase = "AIMING"
        h.game_mode = "AI_VS_HUMAN"
        h.current_turn_type = "AI_BOT"
        h._on_manual_field_rescan_clicked()
        self.assertEqual(h.approach_calls, 1)

        scene_src = (PYS_DIR / "play_scene_mixin.py").read_text(encoding="utf-8")
        self.assertIn("_on_manual_field_rescan_clicked", scene_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
