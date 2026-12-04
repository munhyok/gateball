#!/usr/bin/env python3
"""Unit tests for routing robot BLOCKED (AI 샷 차단) into HAZARD_HOLD relocation box."""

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

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
GUI_MAIN_APP = ROOT / "cobot2_ws" / "src" / "gateball_gui" / "gateball_gui" / "main_app.py"
MOTION_NODE = ROOT / "cobot2_ws" / "src" / "gateball_core" / "gateball_core" / "motion_control_node.py"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from turn_rules_mixin import TurnRulesMixin  # noqa: E402
from vision_terrain_mixin import VisionTerrainMixin  # noqa: E402


class _FakeRig:
    def set_visibility(self, _v):
        pass


class _FakeLabel:
    def __init__(self):
        self.visible = True
        self.text = ""

    def hide(self):
        self.visible = False

    def show(self):
        self.visible = True

    def setText(self, t):
        self.text = t


class _FakePlotter:
    def render(self):
        pass


class _HazardHoldHarness(TurnRulesMixin):
    def __init__(self):
        self.size_mm = 450.0
        self.warp_size = 480
        self.game_mode = "AI_VS_HUMAN"
        self.current_turn_type = "AI_BOT"
        self.turn_phase = "AIMING"
        self.next_target_stage = 1
        self.ai_target_stage = 1
        self.locked_ball_xy_mm = (-120.0, -120.0)
        self.ai_locked_ball_xy_mm = (140.0, 90.0)
        self.ball_spin_deg = 0.0
        self.ai_ball_spin_deg = 0.0
        self._prev_turn_ball_xy_mm = None
        self._prev_ai_turn_ball_xy_mm = (100.0, 60.0)
        self.locked_gates_pose_mm = {}
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.goal_pole_detected = False
        self.locked_plants = []
        self._held_actions = set()
        self.player_rig = _FakeRig()
        self.lbl_top_banner = _FakeLabel()
        self.loading_overlay = _FakeLabel()
        self.play_plotter = _FakePlotter()
        self.overlays = []
        self.drop_markers = []
        self.phases = []

    def _set_active_ball_actor_pose(self, *_a, **_kw):
        pass

    def _update_ball_pos_hud(self, *_a, **_kw):
        pass

    def _sync_address_rig_and_guide(self):
        pass

    def _apply_striking_perspective_camera(self):
        pass

    def _set_aim_guide_visible(self, _v):
        pass

    def _set_play_ctrl_visible(self, _v):
        pass

    def _init_live_trajectory(self, _xy):
        pass

    def _update_hazard_drop_marker(self, drop_xy=None, visible=False, render_now=False):
        self.drop_markers.append((drop_xy, visible))

    def _show_loading_overlay(self, title="", desc="", show_sim_btn=False, show_hazard_btn=False):
        self.overlays.append((title, desc, show_hazard_btn))

    def _set_tilted_top_camera(self, *_a, **_kw):
        pass

    def _update_phase_status_ui(self):
        pass

    def _on_phase_changed(self, phase):
        self.phases.append(phase)

    def _rescan_field_from_cameras(self, scan_gates=False, render_scene=True):
        pass


class RobotBlockHazardHoldTests(unittest.TestCase):
    def test_modified_files_parse_cleanly(self):
        for path in (
            GUI_MAIN_APP,
            MOTION_NODE,
            PYS_DIR / "play_loop_mixin.py",
            PYS_DIR / "turn_rules_mixin.py",
        ):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_sync_aiming_triggers_hazard_hold_when_ball_moves_near_rock(self):
        h = _HazardHoldHarness()
        h.current_turn_type = "HUMAN"
        h.turn_phase = "AIMING"
        h.locked_ball_xy_mm = (50.0, 50.0)
        h.locked_plants = [
            {
                "id": "rock_01",
                "name": "rock",
                "name_ko": "암초",
                "centroid_mm": (150.0, -150.0),
                "polygon_mm": [(130.0, -170.0), (170.0, -170.0), (170.0, -130.0), (130.0, -130.0)],
            }
        ]
        # Ball relocated into rock hazard (< 22mm from rock_01 polygon, e.g. 10mm outside edge)
        # First 2 probes accumulate streak, 3rd confirms relocation & enters HAZARD_HOLD
        self.assertFalse(h._sync_aiming_ball_position((120.0, -150.0)))
        self.assertFalse(h._sync_aiming_ball_position((120.0, -150.0)))
        self.assertTrue(h._sync_aiming_ball_position((120.0, -150.0)))

        self.assertEqual(h.turn_phase, "HAZARD_HOLD")
        title, desc, show_btn = h.overlays[-1]
        self.assertIn("암초(rock_01)", title)
        self.assertTrue(show_btn)

    def test_raw_detector_tracks_real_ball_entering_rock_margin_without_far_glare_hijack(self):
        class _RawDetHarness(VisionTerrainMixin, TurnRulesMixin):
            def __init__(self):
                self.warp_size = 480
                self.size_mm = 450.0
                self.pts2 = [[120.0, 60.0], [520.0, 60.0], [560.0, 420.0], [80.0, 420.0]]
                self.H_cam2_to_mm = None
                self.locked_pole_xy_mm = None
                self.locked_gates = []
                self.locked_plants = [
                    {
                        "id": "rock_01",
                        "name": "rock",
                        "name_ko": "암초",
                        "centroid_mm": (150.0, -150.0),
                        "polygon_mm": [(130.0, -170.0), (170.0, -170.0), (170.0, -130.0), (130.0, -130.0)],
                    }
                ]
                self.locked_ball_xy_mm = (105.0, -150.0)
                self._traj_last_valid_xy = (105.0, -150.0)
                self.ai_locked_ball_xy_mm = None
                self.game_mode = "PRACTICE"
                self.turn_phase = "WAIT_SETTLE"
                self.ever_ball_found = True

            def get_M_bgr2(self):
                dst = np.float32([[0, 0], [480, 0], [480, 480], [0, 480]])
                return cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst)

        h = _RawDetHarness()
        M = h.get_M_bgr2()
        M_inv = np.linalg.inv(M)

        def mm_to_raw(x_mm, y_mm):
            u_w = ((float(x_mm) + 225.0) / 450.0) * 480.0
            v_w = ((225.0 - float(y_mm)) / 450.0) * 480.0
            px = cv2.perspectiveTransform(np.array([[[u_w, v_w]]], dtype=np.float32), M_inv)[0][0]
            return float(px[0]), float(px[1])

        # Ball stopped right next to rock edge (1.0mm outside polygon -> inside 22mm hazard!)
        rock_edge_px = mm_to_raw(129.0, -150.0)

        class _FakeDet:
            def detect(self, bgr, pts_raw, prior_raw_px=None, **kwargs):
                return {
                    "candidates": [
                        {"x": rock_edge_px[0], "y": rock_edge_px[1], "score": 0.9, "conf": 0.9, "src": "fake"}
                    ],
                    "orange_candidates": [],
                }

        h._cam2_ball_detector = _FakeDet()
        img = np.zeros((480, 640, 3), dtype=np.uint8)
        _, _, _, xy_mm, found, _ = h._run_raw_cam_ball_detector("CAM2", img, h.pts2, M, use_local_first=True)
        self.assertTrue(found)
        self.assertAlmostEqual(xy_mm[0], 129.0, delta=2.0)

    def test_execute_align_publishes_blocked_on_plant_safety_rejection(self):
        src = MOTION_NODE.read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "execute_align_to_ball"
        )
        fn_src = ast.get_source_segment(src, fn)
        self.assertIn('self._publish_status("BLOCKED"', fn_src)

    def test_robot_blocked_shows_relocation_overlay_and_requires_ball_move_before_resume(self):
        h = _HazardHoldHarness()
        hazard = {
            "is_hazard": True,
            "reason": "AI 샷 차단: 싱귤래리티/작업반경 초과",
            "drop_xy": (95.0, 60.0),
            "prev_xy": (100.0, 60.0),
            "robot_blocked": True,
            "blocked_xy": (140.0, 90.0),
        }
        h._enter_phase_hazard_hold(hazard)

        self.assertEqual(h.turn_phase, "HAZARD_HOLD")
        self.assertFalse(h.lbl_top_banner.visible)
        self.assertTrue(h.overlays)
        title, desc, show_btn = h.overlays[-1]
        self.assertIn("AI 샷 차단", title)
        self.assertIn("보라공(AI)", desc)
        self.assertIn("(95, 60)", desc)
        self.assertTrue(show_btn)
        self.assertEqual(h.drop_markers[-1], ((95.0, 60.0), True))

        # Rescan while AI ball hasn't moved (< 25mm) must keep HAZARD_HOLD active
        h.ai_locked_ball_xy_mm = (142.0, 88.0)
        h._on_hazard_rescan_clicked()
        self.assertEqual(h.turn_phase, "HAZARD_HOLD")

        # After moving the AI ball to the safe drop position (>= 25mm away), rescan resumes AI turn -> AIMING
        h.ai_locked_ball_xy_mm = (95.0, 60.0)
        h._on_hazard_rescan_clicked()
        self.assertEqual(h.turn_phase, "AIMING")
        self.assertIsNone(h._active_hazard_info)
        self.assertEqual(h.drop_markers[-1][1], False)

    def test_main_app_handles_blocked_outside_pending_and_uses_active_ball(self):
        src = GUI_MAIN_APP.read_text(encoding="utf-8")
        self.assertIn('"ROBOT_APPROACH", "AIMING", "SWINGING", "POST_SWING_WAIT", "WAIT_SETTLE"', src)
        self.assertIn('"robot_blocked": True', src)
        self.assertIn('self._active_ball_xy()', src)


if __name__ == "__main__":
    unittest.main()
