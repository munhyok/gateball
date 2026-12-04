#!/usr/bin/env python3
"""Unit tests for PURPLE and CYAN AI ball testing in Cam2BallDetector & Cam2DebugDashboard."""

import ast
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QLibraryInfo  # noqa: E402

_sys_qt_plugins = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _sys_qt_plugins:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _sys_qt_plugins

import cv2  # noqa: E402
import numpy as np  # noqa: E402

if "cv2" in os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", "") and _sys_qt_plugins:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _sys_qt_plugins

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from cam2_ball_detector import Cam2BallDetector  # noqa: E402
from camera_dialogs import Cam2DebugDashboard  # noqa: E402


def _make_field_frame():
    img = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
    # Red, pink/orange, and blue gates inside ROI
    cv2.rectangle(img, (195, 290), (235, 296), (35, 35, 220), -1)
    cv2.rectangle(img, (220, 130), (260, 136), (175, 70, 230), -1)
    cv2.rectangle(img, (400, 220), (406, 260), (220, 75, 25), -1)
    # Cool-tinted artificial grass spot (H=83, G>B, V=110) must NOT trigger CYAN
    cv2.circle(img, (150, 200), 7, (95, 110, 45), -1)
    return img


class Cam2ColorDebugTests(unittest.TestCase):
    def test_modified_files_parse_cleanly(self):
        for fname in ("cam2_ball_detector.py", "camera_dialogs.py", "turn_rules_mixin.py"):
            path = PYS_DIR / fname
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_detects_purple_and_cyan_simultaneously_without_red_gate_false_positive(self):
        det = Cam2BallDetector()
        pts2 = [[120, 60], [520, 60], [560, 420], [80, 420]]
        img = _make_field_frame()
        # White human ball
        cv2.circle(img, (200, 360), 5, (248, 248, 248), -1)
        # Purple AI ball candidate (BGR: strong B & R, low G -> HSV H ~ 135)
        cv2.circle(img, (320, 260), 6, (215, 45, 165), -1)
        # Cyan AI ball candidate (BGR: strong B & G, low R -> HSV H ~ 92)
        cv2.circle(img, (390, 310), 6, (230, 200, 30), -1)

        res = det.detect(
            img,
            pts2,
            detect_orange=True,
            include_debug_views=True,
            ai_color_mode="BOTH",
        )
        by_color = {}
        for cand in res["orange_candidates"]:
            by_color.setdefault(cand["color"], []).append(cand)

        self.assertIn("PURPLE", by_color)
        self.assertIn("CYAN", by_color)
        self.assertNotIn("ORANGE", by_color)
        p_best = by_color["PURPLE"][0]
        c_best = by_color["CYAN"][0]
        self.assertLess(float(np.hypot(p_best["x"] - 320.0, p_best["y"] - 260.0)), 3.0)
        self.assertLess(float(np.hypot(c_best["x"] - 390.0, c_best["y"] - 310.0)), 3.0)
        self.assertIn("10 AI Color Mask", res["debug_views"])
        self.assertIn("09 Final", res["debug_views"])
        self.assertGreater(int(np.count_nonzero(res["debug_views"]["10 AI Color Mask"])), 20)

    def test_single_purple_or_cyan_mode_filters_other_color(self):
        det = Cam2BallDetector()
        pts2 = [[120, 60], [520, 60], [560, 420], [80, 420]]
        img = _make_field_frame()
        cv2.circle(img, (320, 260), 6, (215, 45, 165), -1)  # purple
        cv2.circle(img, (390, 310), 6, (230, 200, 30), -1)  # cyan

        res_p = det.detect(img, pts2, detect_orange=True, ai_color_mode="PURPLE")
        self.assertTrue(res_p["orange_candidates"])
        self.assertTrue(all(c["color"] == "PURPLE" for c in res_p["orange_candidates"]))

        res_c = det.detect(img, pts2, detect_orange=True, ai_color_mode="CYAN")
        self.assertTrue(res_c["orange_candidates"])
        self.assertTrue(all(c["color"] == "CYAN" for c in res_c["orange_candidates"]))

    def test_brown_and_three_color_comparison_mode(self):
        det = Cam2BallDetector()
        pts2 = [[120, 60], [520, 60], [560, 420], [80, 420]]
        img = _make_field_frame()
        cv2.circle(img, (320, 260), 6, (215, 45, 165), -1)  # purple
        cv2.circle(img, (390, 310), 6, (230, 200, 30), -1)  # cyan
        cv2.circle(img, (265, 215), 6, (45, 75, 130), -1)   # brown

        res_b = det.detect(img, pts2, detect_orange=True, ai_color_mode="BROWN")
        self.assertTrue(res_b["orange_candidates"])
        b_best = [c for c in res_b["orange_candidates"] if c["color"] == "BROWN"][0]
        self.assertLess(float(np.hypot(b_best["x"] - 265.0, b_best["y"] - 215.0)), 3.0)

        res_3 = det.detect(img, pts2, detect_orange=True, include_debug_views=True, ai_color_mode="TEST_3")
        colors_found = {c["color"] for c in res_3["orange_candidates"]}
        self.assertEqual(colors_found, {"PURPLE", "CYAN", "BROWN"})

    def test_cam2_debug_dashboard_exposes_color_selector_and_mask_view(self):
        from PyQt5.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        _ = app
        dash = Cam2DebugDashboard()
        self.assertEqual(dash.selected_ai_color(), "PURPLE")
        modes = [dash.cmb_ai_color.itemData(i) for i in range(dash.cmb_ai_color.count())]
        self.assertEqual(modes, ["PURPLE", "ORANGE", "CYAN", "BROWN", "BOTH", "TEST_3"])
        views = [dash.cmb_view.itemText(i) for i in range(dash.cmb_view.count())]
        self.assertIn("10 AI Color Mask", views)

        emitted = []
        dash.ai_color_changed.connect(emitted.append)
        dash.cmb_ai_color.setCurrentIndex(4)
        self.assertEqual(dash.selected_ai_color(), "BOTH")
        self.assertEqual(emitted, ["BOTH"])


if __name__ == "__main__":
    unittest.main()
