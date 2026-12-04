#!/usr/bin/env python3
"""Unit tests and performance check for integrated raw CAM2 ball tracking."""

import sys
import time
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from cam2_ball_detector import Cam2BallDetector  # noqa: E402
from turn_rules_mixin import TurnRulesMixin  # noqa: E402


class DummyCam2TurnHarness(TurnRulesMixin):
    def __init__(self):
        self.warp_size = 480
        self.size_mm = 450.0
        self.pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
        self.H_cam2_to_mm = None
        self._cam2_offset_mm = (0.0, 0.0)
        self.game_mode = "PRACTICE"
        self.turn_phase = "WAIT_SETTLE"
        self.gates_locked = True
        self.goal_pole_detected = True
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_px = (240.0, 240.0)
        self.locked_ball_xy_mm = (-120.0, -120.0)
        self.ball_xy_mm = (-120.0, -120.0)
        self.ball2_xy_mm = (-120.0, -120.0)
        self.ever_ball_found = True
        self._ball_confidence = 0.0

    def get_M_bgr2(self):
        dst_warp = np.float32([[0, 0], [480, 0], [480, 480], [0, 480]])
        return cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)


def _make_base_cam2_frame(add_noise_spots: bool = False):
    img = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
    if add_noise_spots:
        rng = np.random.default_rng(7)
        for _ in range(300):
            x = int(rng.integers(120, 520))
            y = int(rng.integers(60, 420))
            cv2.circle(img, (x, y), int(rng.integers(2, 5)), (210, 210, 210), -1)
    # Red, orange/pink, and blue gates inside ROI
    cv2.rectangle(img, (195, 290), (235, 296), (35, 35, 220), -1)
    cv2.rectangle(img, (220, 130), (260, 136), (175, 70, 230), -1)
    cv2.rectangle(img, (400, 220), (406, 260), (220, 75, 25), -1)
    return img


class Cam2BallDetectorTests(unittest.TestCase):
    def test_normal_and_partial_gate_ball_detection(self):
        det = Cam2BallDetector()
        pts2 = [[120, 60], [520, 60], [560, 420], [80, 420]]

        # Normal ball in open grass
        img_normal = _make_base_cam2_frame()
        cv2.circle(img_normal, (240, 350), 5, (248, 248, 248), -1)
        res_n = det.detect(img_normal, pts2)
        self.assertTrue(res_n["candidates"])
        best_n = res_n["candidates"][0]
        self.assertEqual(best_n["mode"], "NORMAL")
        self.assertLess(float(np.hypot(best_n["x"] - 240.0, best_n["y"] - 350.0)), 2.5)
        self.assertGreaterEqual(res_n["gates_count"], 2)

        # Ball partially occluded right behind the red gate bar (y=290..296)
        img_partial = _make_base_cam2_frame()
        cv2.circle(img_partial, (215, 290), 5, (248, 248, 248), -1)
        cv2.rectangle(img_partial, (195, 290), (235, 296), (35, 35, 220), -1)
        res_p = det.detect(img_partial, pts2)
        self.assertTrue(res_p["candidates"])
        best_p = res_p["candidates"][0]
        self.assertEqual(best_p["mode"], "PARTIAL")
        self.assertLess(float(np.hypot(best_p["x"] - 215.0, best_p["y"] - 290.0)), 4.0)

    def test_turn_mixin_integration_projects_warp_and_skips_goal_pole(self):
        h = DummyCam2TurnHarness()
        M_bgr2 = h.get_M_bgr2()
        M_inv = np.linalg.inv(M_bgr2)

        # Put a white distraction at the goal pole (0, 0) mm -> warp (240, 240), and real ball at (-110, 80) mm
        pole_raw = cv2.perspectiveTransform(np.array([[[240.0, 240.0]]], dtype=np.float32), M_inv)[0][0]
        ball_w_u = ((-110.0 + 225.0) / 450.0) * 480.0
        ball_w_v = ((225.0 - 80.0) / 450.0) * 480.0
        ball_raw = cv2.perspectiveTransform(np.array([[[ball_w_u, ball_w_v]]], dtype=np.float32), M_inv)[0][0]

        img = _make_base_cam2_frame()
        cv2.circle(img, (round(pole_raw[0]), round(pole_raw[1])), 5, (250, 250, 250), -1)
        cv2.circle(img, (round(ball_raw[0]), round(ball_raw[1])), 5, (248, 248, 248), -1)

        xy_mm, found, b2_warp_px = h._detect_ball_on_cam2(bgr2=img, M_bgr2=M_bgr2, use_local_first=False)
        self.assertTrue(found)
        self.assertIsNotNone(b2_warp_px)
        self.assertIsNotNone(h._latest_b2_warp_px)
        self.assertLess(float(np.hypot(xy_mm[0] - (-110.0), xy_mm[1] - 80.0)), 6.0)

    def test_ai_vs_human_detects_both_white_and_orange_balls(self):
        h = DummyCam2TurnHarness()
        h.game_mode = "AI_VS_HUMAN"
        M_bgr2 = h.get_M_bgr2()
        img = _make_base_cam2_frame()
        cv2.circle(img, (240, 350), 5, (248, 248, 248), -1)
        cv2.circle(img, (380, 180), 6, (215, 45, 165), -1)

        _, found, _ = h._detect_ball_on_cam2(bgr2=img, M_bgr2=M_bgr2, use_local_first=False)
        self.assertTrue(found)
        self.assertTrue(h._latest_c2_orange_found)
        self.assertIsNotNone(h._latest_ai_b2_warp_px)

    def test_realtime_throughput_budget_under_clutter(self):
        det = Cam2BallDetector()
        pts2 = [[120, 60], [520, 60], [560, 420], [80, 420]]

        # Realistic textured turf + 15 small glare specks
        rng = np.random.default_rng(7)
        base = _make_base_cam2_frame(add_noise_spots=False)
        noise = rng.integers(-18, 19, size=base.shape, dtype=np.int16)
        img = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        for _ in range(15):
            cv2.circle(img, (int(rng.integers(120, 520)), int(rng.integers(60, 420))), 2, (200, 220, 200), -1)
        cv2.circle(img, (240, 350), 6, (250, 250, 250), -1)

        # Warm up cache (simulates calibration lock)
        res0 = det.detect(img, pts2, prior_raw_px=None)
        self.assertTrue(res0["candidates"])
        prior = (res0["candidates"][0]["x"], res0["candidates"][0]["y"])

        n = 20
        t0 = time.perf_counter()
        for _ in range(n):
            det.detect(img, pts2, prior_raw_px=prior)
        t1 = time.perf_counter()
        local_ms = (t1 - t0) / n * 1000.0

        t2 = time.perf_counter()
        for _ in range(n):
            det.detect(img, pts2, prior_raw_px=None)
        t3 = time.perf_counter()
        full_ms = (t3 - t2) / n * 1000.0

        print(f"[CAM2 BENCH] local_ms={local_ms:.2f}ms, full_crop_ms={full_ms:.2f}ms")
        self.assertLess(local_ms, 10.0)
        self.assertLess(full_ms, 20.0)

    def test_debug_views_and_settings_dialog_integration(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication, QMainWindow, QDockWidget
        from PyQt5.QtCore import Qt
        from camera_dialogs import Cam2DebugDashboard, SettingsDialog

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)

        det = Cam2BallDetector()
        pts2 = [[120, 60], [520, 60], [560, 420], [80, 420]]
        img = _make_base_cam2_frame()
        cv2.circle(img, (240, 350), 5, (248, 248, 248), -1)
        res = det.detect(img, pts2, include_debug_views=True)
        views = res["debug_views"]
        self.assertEqual(set(views.keys()), set(Cam2DebugDashboard.VIEW_NAMES))
        for view_img in views.values():
            self.assertEqual(view_img.ndim, 3)
            self.assertEqual(view_img.shape[2], 3)

        win = QMainWindow()
        dock = QDockWidget("CAM2 Debug", win)
        dash = Cam2DebugDashboard(dock)
        dock.setWidget(dash)
        win.addDockWidget(Qt.RightDockWidgetArea, dock)
        dock.show()

        dash.update_views(
            views,
            "NORMAL | conf=0.80",
            badge_info={"found": True, "mode": "NORMAL", "conf": 0.80, "elapsed_ms": 4.2},
        )
        self.assertIsNotNone(dash.lbl_canvas.pixmap())
        self.assertEqual(dash.lbl_state_badge.text(), "CAM2: FOUND")
        dash.cmb_view.setCurrentText("04 Canny")
        dash.update_views(
            views,
            "NORMAL | conf=0.80",
            badge_info={"found": True, "mode": "NORMAL", "conf": 0.80, "elapsed_ms": 4.2},
        )
        self.assertIsNotNone(dash.lbl_canvas.pixmap())

        toggled = []
        s_dlg = SettingsDialog(
            "1280x720",
            70,
            cam2_debug_enabled=False,
            on_debug_change=lambda val: toggled.append(val),
        )
        self.assertFalse(s_dlg.selected_debug_enabled())
        self.assertIn("열기", s_dlg.btn_cam2_debug.text())
        s_dlg.btn_cam2_debug.click()
        self.assertTrue(s_dlg.selected_debug_enabled())
        self.assertIn("닫기", s_dlg.btn_cam2_debug.text())
        self.assertEqual(toggled, [True])
        s_dlg.close()
        win.close()

    def test_misrotated_pts2_auto_aligns_against_pink_gate_and_yellow_pole(self):
        from vision_terrain_mixin import VisionTerrainMixin

        class AlignHarness(VisionTerrainMixin, TurnRulesMixin):
            def __init__(self):
                self.warp_size = 480
                self.size_mm = 450.0
                # 90-deg misrotated [BL, TL, TR, BR]
                self.pts2 = [[133.4, 436.0], [77.9, 214.5], [392.3, 169.1], [619.5, 318.2]]
                self.H_cam2_to_mm = None
                self._cam2_offset_mm = (0.0, 0.0)
                self.game_mode = "PRACTICE"
                self.turn_phase = "AIMING"
                self.setup_wizard_step = "ball_5pts"
                self.gates_locked = True
                self.goal_pole_detected = True
                self.locked_pole_xy_mm = (-6.0, 16.7)
                self.locked_pole_px = (233.0, 222.0)
                self.locked_gates_pose_mm = {
                    1: (17.6, -145.6, 87.8),
                    2: (149.4, 0.8, 5.2),
                    3: (-88.4, 82.1, -35.4),
                }
                self.gates_pose_mm = dict(self.locked_gates_pose_mm)
                self.locked_ball_xy_mm = (-168.0, -189.0)
                self.ball_xy_mm = (-168.0, -189.0)
                self.ball2_xy_mm = (-168.0, -189.0)
                self.ever_ball_found = True
                self._ball_confidence = 0.0

        h = AlignHarness()
        img = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
        # Yellow pole center, Pink G2 top-right, Red G1 bottom-right, Blue G3 top-left, White ball bottom-left
        cv2.rectangle(img, (297, 200), (309, 250), (0, 225, 255), -1)
        cv2.rectangle(img, (413, 212), (453, 224), (175, 70, 230), -1)
        cv2.rectangle(img, (370, 278), (398, 310), (35, 35, 220), -1)
        cv2.rectangle(img, (196, 217), (236, 229), (220, 75, 25), -1)
        cv2.circle(img, (198, 391), 6, (250, 250, 250), -1)

        dst_warp = np.float32([[0, 0], [480, 0], [480, 480], [0, 480]])
        M_bgr2 = cv2.getPerspectiveTransform(np.array(h.pts2, dtype=np.float32), dst_warp)
        xy_mm, found, _ = h._detect_ball_on_cam2(bgr2=img, M_bgr2=M_bgr2, use_local_first=False)
        self.assertTrue(found)
        # Must auto-rotate pts2[0] to TL (77.9, 214.5) and place ball in bottom-left (x < -100, y < -100)
        self.assertLess(h.pts2[0][1], 250.0)
        self.assertLess(xy_mm[0], -100.0)
        self.assertLess(xy_mm[1], -100.0)

    def test_hazard_hold_allows_ball_placed_near_pole(self):
        h = DummyCam2TurnHarness()
        h.turn_phase = "HAZARD_HOLD"
        h.locked_pole_xy_mm = (0.0, 0.0)
        h.locked_ball_xy_mm = (-33.0, 199.0)  # far from pole -> prior_far_from_pole=True
        M_bgr2 = h.get_M_bgr2()
        M_inv = np.linalg.inv(M_bgr2)

        # Place ball ~22mm from pole (within old 40mm block, outside 10mm center guard)
        u_w = ((0.0 + 225.0) / 450.0) * 480.0
        v_w = ((225.0 - 22.0) / 450.0) * 480.0
        b_raw = cv2.perspectiveTransform(np.array([[[u_w, v_w]]], dtype=np.float32), M_inv)[0][0]

        img = _make_base_cam2_frame()
        cv2.circle(img, (round(b_raw[0]), round(b_raw[1])), 6, (250, 250, 250), -1)

        xy_mm, found, _ = h._detect_ball_on_cam2(bgr2=img, M_bgr2=M_bgr2, use_local_first=False)
        self.assertTrue(found)
        self.assertLess(float(np.hypot(xy_mm[0] - 0.0, xy_mm[1] - 22.0)), 6.0)

    def test_detect_ball_for_play_skips_cam1_on_cam2_hit_and_falls_back_on_miss(self):
        from vision_terrain_mixin import VisionTerrainMixin

        class DualFallbackHarness(VisionTerrainMixin, TurnRulesMixin):
            def __init__(self):
                self.warp_size = 480
                self.size_mm = 450.0
                self.pts = [[80.0, 60.0], [560.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.H_cam2_to_mm = None
                self._cam2_offset_mm = (0.0, 0.0)
                self.game_mode = "PRACTICE"
                self.turn_phase = "WAIT_SETTLE"
                self._robot_state = "IDLE"
                self.gates_locked = True
                self.goal_pole_detected = True
                self.locked_pole_xy_mm = (0.0, 0.0)
                self.locked_pole_px = (240.0, 240.0)
                self.locked_gates_pose_mm = {}
                self.locked_gates_px = {}
                self.locked_gates_boxes = {}
                self._locked_gate_exclude = None
                self.locked_ball_xy_mm = (-120.0, -120.0)
                self.ball_xy_mm = (-120.0, -120.0)
                self.ball2_xy_mm = (-120.0, -120.0)
                self._traj_last_valid_xy = (-120.0, -120.0)
                self._traj_missed_frames = 0
                self.ever_ball_found = True
                self._ball_confidence = 0.0
                self.cam1_calls = 0

            def _detect_scene(self, warped_bgr, track_gates=True):
                self.cam1_calls += 1
                self._last_ball_conf_c1 = 0.85
                return (45.0, 65.0), True, (288.0, 171.0), {}, {}, {}, None

        h = DualFallbackHarness()
        dst_warp = np.float32([[0, 0], [480, 0], [480, 480], [0, 480]])
        M1 = cv2.getPerspectiveTransform(np.array(h.pts, dtype=np.float32), dst_warp)
        M2 = cv2.getPerspectiveTransform(np.array(h.pts2, dtype=np.float32), dst_warp)
        M2_inv = np.linalg.inv(M2)
        bgr1 = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)

        # Case 1: CAM2 finds ball near (-110, -110) -> CAM1 should NOT be called
        u2 = ((-110.0 + 225.0) / 450.0) * 480.0
        v2 = ((225.0 - (-110.0)) / 450.0) * 480.0
        b2_raw = cv2.perspectiveTransform(np.array([[[u2, v2]]], dtype=np.float32), M2_inv)[0][0]
        bgr2_hit = _make_base_cam2_frame()
        cv2.circle(bgr2_hit, (round(b2_raw[0]), round(b2_raw[1])), 6, (250, 250, 250), -1)

        ok, _, src = h._detect_ball_for_play(bgr1, bgr2_hit, M1, M2, check_jump=True, use_local_first=False)
        self.assertTrue(ok)
        self.assertEqual(src, "CAM2")
        self.assertEqual(h.cam1_calls, 0)

        # Case 2: CAM2 fails (no ball in CAM2) -> falls back to CAM1 even with 248mm jump when robot is IDLE
        bgr2_miss = _make_base_cam2_frame()
        ok_fb, xy_fb, src_fb = h._detect_ball_for_play(bgr1, bgr2_miss, M1, M2, check_jump=True, use_local_first=False)
        self.assertTrue(ok_fb)
        self.assertEqual(src_fb, "CAM1")
        self.assertEqual(h.cam1_calls, 1)
        self.assertEqual(xy_fb, (45.0, 65.0))

    def test_cam1_uses_multistage_detector_for_partial_gate_ball_on_cam2_miss(self):
        from vision_terrain_mixin import VisionTerrainMixin

        class Cam1MultiStageHarness(VisionTerrainMixin, TurnRulesMixin):
            def __init__(self):
                self.warp_size = 480
                self.size_mm = 450.0
                self.pts = [[80.0, 60.0], [560.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.H_cam2_to_mm = None
                self._cam2_offset_mm = (0.0, 0.0)
                self.game_mode = "PRACTICE"
                self.turn_phase = "HAZARD_HOLD"
                self._robot_state = "IDLE"
                self.gates_locked = True
                self.goal_pole_detected = True
                self.locked_pole_xy_mm = (0.0, 0.0)
                self.locked_pole_px = (240.0, 240.0)
                self.locked_gates_pose_mm = {}
                self.locked_gates_px = {}
                self.locked_gates_boxes = {}
                self._locked_gate_exclude = None
                self.locked_ball_xy_mm = (-120.0, -120.0)
                self.ball_xy_mm = (-120.0, -120.0)
                self.ball2_xy_mm = (-120.0, -120.0)
                self._traj_last_valid_xy = (-120.0, -120.0)
                self._traj_missed_frames = 0
                self.ever_ball_found = True
                self._ball_confidence = 0.0
                self.legacy_scene_calls = 0

            def _detect_scene(self, warped_bgr, track_gates=True):
                self.legacy_scene_calls += 1
                return self.ball_xy_mm, False, None, {}, {}, {}, None

        h = Cam1MultiStageHarness()
        dst_warp = np.float32([[0, 0], [480, 0], [480, 480], [0, 480]])
        M1 = cv2.getPerspectiveTransform(np.array(h.pts, dtype=np.float32), dst_warp)
        M2 = cv2.getPerspectiveTransform(np.array(h.pts2, dtype=np.float32), dst_warp)

        # CAM1 raw image has red gate and a ball partially occluded right at the gate edge
        bgr1 = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
        cv2.circle(bgr1, (220, 290), 5, (250, 250, 250), -1)
        cv2.rectangle(bgr1, (195, 290), (245, 298), (35, 35, 220), -1)
        bgr2_miss = _make_base_cam2_frame()

        ok, _, src = h._detect_ball_for_play(bgr1, bgr2_miss, M1, M2, check_jump=False, use_local_first=False)
        self.assertTrue(ok)
        self.assertEqual(src, "CAM1")
        # Found directly by CAM1's multi-stage Cam2BallDetector without falling back to _detect_scene
        self.assertEqual(h.legacy_scene_calls, 0)
        self.assertIsNotNone(h._last_cam1_ball_raw_px)
        self.assertLess(float(np.hypot(h._last_cam1_ball_raw_px[0] - 220.0, h._last_cam1_ball_raw_px[1] - 290.0)), 4.0)

    def test_ai_vs_human_multistage_orange_ball_and_cam1_fallback(self):
        from vision_terrain_mixin import VisionTerrainMixin

        class AiOrangeHarness(VisionTerrainMixin, TurnRulesMixin):
            def __init__(self):
                self.warp_size = 480
                self.size_mm = 450.0
                self.pts = [[80.0, 60.0], [560.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.H_cam2_to_mm = None
                self._cam2_offset_mm = (0.0, 0.0)
                self.game_mode = "AI_VS_HUMAN"
                self.current_turn_type = "AI_BOT"
                self.turn_phase = "WAIT_SETTLE"
                self._robot_state = "IDLE"
                self.gates_locked = True
                self.goal_pole_detected = True
                self.locked_pole_xy_mm = (0.0, 0.0)
                self.locked_pole_px = (240.0, 240.0)
                self.locked_gates_pose_mm = {}
                self.locked_gates_px = {}
                self.locked_gates_boxes = {}
                self._locked_gate_exclude = None
                self.locked_ball_xy_mm = (-120.0, -120.0)
                self.ball_xy_mm = (-120.0, -120.0)
                self.ball2_xy_mm = (-120.0, -120.0)
                self.ai_locked_ball_xy_mm = (120.0, -120.0)
                self.ai_ball_xy_mm = (120.0, -120.0)
                self.ai_ball2_xy_mm = (120.0, -120.0)
                self._traj_last_valid_xy = (120.0, -120.0)
                self._traj_missed_frames = 0
                self.ever_ball_found = True
                self.ai_ever_ball_found = True
                self._ball_confidence = 0.0
                self.legacy_scene_calls = 0

            def _detect_scene(self, warped_bgr, track_gates=True):
                self.legacy_scene_calls += 1
                return self.ball_xy_mm, False, None, {}, {}, {}, None

        h = AiOrangeHarness()
        dst_warp = np.float32([[0, 0], [480, 0], [480, 480], [0, 480]])
        M1 = cv2.getPerspectiveTransform(np.array(h.pts, dtype=np.float32), dst_warp)
        M2 = cv2.getPerspectiveTransform(np.array(h.pts2, dtype=np.float32), dst_warp)

        # Purple AI ball partially occluded right behind red gate in CAM1, yellow pole in center, CAM2 misses
        bgr1 = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
        cv2.rectangle(bgr1, (314, 225), (326, 255), (0, 225, 255), -1)  # yellow pole distraction
        cv2.circle(bgr1, (220, 289), 6, (215, 45, 165), -1)  # purple ball near gate
        cv2.rectangle(bgr1, (195, 290), (245, 298), (35, 35, 220), -1)  # red gate occluding lower part
        cv2.circle(bgr1, (160, 340), 5, (250, 250, 250), -1)  # white ball

        bgr2_miss = _make_base_cam2_frame()
        ok, _, src = h._detect_ball_for_play(bgr1, bgr2_miss, M1, M2, check_jump=False, use_local_first=False)
        self.assertTrue(ok)
        self.assertEqual(src, "CAM1")
        self.assertEqual(h.legacy_scene_calls, 0)
        self.assertTrue(h._latest_c1_orange_found)
        self.assertTrue(h.ball_found)


if __name__ == "__main__":
    unittest.main(verbosity=2)
