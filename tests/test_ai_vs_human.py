#!/usr/bin/env python3
"""Unit tests for AI_VS_HUMAN (2-ball white/orange, 1-turn-1-shot, EASY/NORMAL/HARD difficulty)."""

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
CORE_DIR = ROOT / "cobot2_ws" / "src" / "gateball_core"
GUI_DIR = ROOT / "cobot2_ws" / "src" / "gateball_gui"
for p in (PYS_DIR, CORE_DIR, GUI_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import ply_builder
from turn_rules_mixin import TurnRulesMixin
from vision_terrain_mixin import VisionTerrainMixin


class DualBallHarness(VisionTerrainMixin, TurnRulesMixin):
    def __init__(self):
        self.warp_size = 480
        self.grid_res = 150
        self.size_mm = 450.0
        self.game_mode = "AI_VS_HUMAN"
        self.ai_difficulty = "NORMAL"
        self.ai_first_turn = "HUMAN"
        self.current_turn_type = "HUMAN"
        self.turn_phase = "WAIT_SETTLE"
        self.turn_number = 1
        self.score = 0
        self.ai_score = 0
        self.stroke_count = 0
        self.ai_stroke_count = 0
        self.next_target_stage = 1
        self.ai_target_stage = 1
        self.ball_radius = 4.0
        self.pole_hit_radius_mm = 16.0

        self.ball_xy_mm = (-120.0, -120.0)
        self.ball2_xy_mm = (-120.0, -120.0)
        self.locked_ball_xy_mm = (-120.0, -120.0)
        self.last_valid_ball_xy_mm = (-120.0, -120.0)
        self.ball_found = False
        self.ball2_found = False
        self.ever_ball_found = False

        self.ai_ball_xy_mm = (120.0, -120.0)
        self.ai_ball2_xy_mm = (120.0, -120.0)
        self.ai_locked_ball_xy_mm = (120.0, -120.0)
        self.ai_last_valid_ball_xy_mm = (120.0, -120.0)
        self.ai_ball_found = False
        self.ai_ball2_found = False
        self.ai_ever_ball_found = False

        self.gates_locked = True
        self.gates_pose_mm = {1: (-90.0, 20.0, 0.0), 2: (10.0, 125.0, -45.0), 3: (115.0, -30.0, 90.0)}
        self.locked_gates_pose_mm = dict(self.gates_pose_mm)
        self.locked_gates_px = {}
        self.locked_gates_boxes = {}
        self._latest_gates_px = {}
        self._latest_gates_boxes = {}
        self.goal_pole_xy_mm = (0.0, 0.0)
        self.locked_pole_xy_mm = (0.0, 0.0)
        self.goal_pole_detected = True
        self.locked_pole_px = (240.0, 240.0)
        self._locked_gate_exclude = None
        self.locked_plants = []
        self._ball_streak = 0
        self._ball_streak_cam2 = 0

    def _mm_to_warp_px(self, x_mm: float, y_mm: float):
        u = ((float(x_mm) + self.size_mm / 2.0) / self.size_mm) * self.warp_size
        v = ((self.size_mm / 2.0 - float(y_mm)) / self.size_mm) * self.warp_size
        return (u, v)


class AiVsHumanTests(unittest.TestCase):
    def test_build_court_plys_creates_white_and_orange_balls(self):
        with tempfile.TemporaryDirectory() as d:
            ply_builder.build_court_plys(d)
            self.assertTrue(os.path.exists(os.path.join(d, "ball_white.ply")))
            self.assertTrue(os.path.exists(os.path.join(d, "ball_orange.ply")))
            self.assertGreater(os.path.getsize(os.path.join(d, "ball_orange.ply")), 1000)

    def test_dual_ball_vision_detects_white_and_orange_separately_from_gate2(self):
        h = DualBallHarness()
        img = np.full((480, 480, 3), (42, 115, 52), dtype=np.uint8)  # green grass BGR

        # Gate 2 elongated orange/pink bar near (10, 125)mm -> should NOT be detected as orange ball
        g2_u, g2_v = h._mm_to_warp_px(10.0, 125.0)
        cv2.rectangle(img, (int(g2_u - 24), int(g2_v - 4)), (int(g2_u + 24), int(g2_v + 4)), (160, 75, 220), -1)

        # White ball at (-100, -100)mm
        wu, wv = h._mm_to_warp_px(-100.0, -100.0)
        cv2.circle(img, (int(round(wu)), int(round(wv))), 7, (245, 245, 245), -1)

        # Purple AI ball at (110, -80)mm (default AI ball color)
        ou, ov = h._mm_to_warp_px(110.0, -80.0)
        cv2.circle(img, (int(round(ou)), int(round(ov))), 7, (215, 45, 165), -1)

        w_xy, w_found, *_ = h._detect_scene(img, track_gates=False)
        self.assertTrue(w_found)
        self.assertLess(np.hypot(w_xy[0] - (-100.0), w_xy[1] - (-100.0)), 10.0)

        self.assertTrue(getattr(h, "_latest_c1_orange_found", False))
        o_xy = h._latest_c1_orange_xy
        self.assertLess(np.hypot(o_xy[0] - 110.0, o_xy[1] - (-80.0)), 10.0)

    def test_active_ball_and_first_turn_resolution(self):
        h = DualBallHarness()
        h.current_turn_type = "HUMAN"
        self.assertEqual(h._active_ball_xy(), (-120.0, -120.0))
        self.assertEqual(h._opponent_ball_xy(), (120.0, -120.0))

        h.current_turn_type = "AI_BOT"
        self.assertEqual(h._active_ball_xy(), (120.0, -120.0))
        self.assertEqual(h._opponent_ball_xy(), (-120.0, -120.0))

        h._set_active_ball_xy((45.0, 60.0))
        self.assertEqual(h.ai_locked_ball_xy_mm, (45.0, 60.0))
        self.assertEqual(h.locked_ball_xy_mm, (-120.0, -120.0))

        h.ai_first_turn = "AI_BOT"
        self.assertEqual(h._resolve_first_turn_type(), "AI_BOT")
        h.ai_first_turn = "HUMAN"
        self.assertEqual(h._resolve_first_turn_type(), "HUMAN")
        h.ai_first_turn = "RANDOM"
        self.assertIn(h._resolve_first_turn_type(), ("HUMAN", "AI_BOT"))

    def test_ros_ai_strategy_difficulties_and_two_ball_scan(self):
        try:
            import rclpy
            from geometry_msgs.msg import Point
            from gateball_msgs.msg import FieldScan
            from gateball_core.ai_strategy_node import AIStrategyNode, _live_scan_payload
            from gateball_core.motion_control_node import MotionControlNode
        except ImportError as exc:
            self.skipTest(f"ROS2 workspace not sourced: {exc}")

        if not rclpy.ok():
            rclpy.init()

        scan_msg = FieldScan()
        scan_msg.header.frame_id = "arena_mm"
        scan_msg.game_id = "g_test"
        scan_msg.ball_ids = ["b_white", "b_red"]
        scan_msg.ball_colors = ["WHITE", "ORANGE"]
        scan_msg.ball_positions = [Point(x=-90.0, y=-60.0, z=0.0), Point(x=100.0, y=-80.0, z=0.0)]
        scan_msg.balls_in_bounds = [True, True]
        scan_msg.gate_numbers = [1, 2, 3]
        scan_msg.gate_positions = [
            Point(x=-90.0, y=20.0, z=0.0),
            Point(x=10.0, y=125.0, z=0.0),
            Point(x=115.0, y=-30.0, z=0.0),
        ]
        scan_msg.gate_angles_deg = [0.0, -45.0, 90.0]

        parsed = _live_scan_payload(scan_msg, 1.0)
        self.assertEqual(len(parsed["balls"]), 2)
        self.assertEqual({b["ball_id"] for b in parsed["balls"]}, {"b_white", "b_red"})

        # MotionControlNode switches target ball based on current_player_type
        motion = MotionControlNode(dry_run=True)
        try:
            motion._current_player_type = "HUMAN"
            motion._on_field_scan(scan_msg)
            self.assertEqual(motion._latest_ball_xy, (-90.0, -60.0))

            motion._current_player_type = "AI_BOT"
            motion._refresh_active_ball_from_cache_locked()
            self.assertEqual(motion._latest_ball_xy, (100.0, -80.0))
        finally:
            motion.destroy_node()

        # AIStrategyNode difficulty behaviors
        strat = AIStrategyNode()
        try:
            robot_ball = {"base_coords": {"x": 80.0, "y": -80.0}}
            opp_ball = {"base_coords": {"x": -40.0, "y": -20.0}}
            gates = [
                {"gate_number": 1, "base_coords": {"x": -90.0, "y": 20.0}, "angle_deg": 0.0},
                {"gate_number": 2, "base_coords": {"x": 10.0, "y": 125.0}, "angle_deg": -45.0},
                {"gate_number": 3, "base_coords": {"x": 115.0, "y": -30.0}, "angle_deg": 90.0},
            ]
            goal_pole = {"base_coords": {"x": 0.0, "y": 0.0}}

            # HARD + losing -> triggers SPARK_ATTACK when clear LOS
            llm_hard = {"strategy": "PASS_GATE", "tactical_intent": "", "voice_comment": ""}
            res_hard = strat._select_target_and_math(
                robot_ball=robot_ball,
                opponent_ball=opp_ball,
                target_gate=gates[0],
                goal_pole=goal_pole,
                gates=gates,
                target_gate_num=1,
                llm_out=llm_hard,
                friction_factor=1.1,
                plant_obstacles=[],
                solo=False,
                difficulty="HARD",
                score_gap=-1,
                human_gate_progress=3,
            )
            self.assertIsNotNone(res_hard)
            self.assertEqual(res_hard[4], "SPARK_ATTACK")

            # EASY -> always PASS_GATE direct aim, no SPARK_ATTACK even when losing
            llm_easy = {"strategy": "PASS_GATE", "tactical_intent": "", "voice_comment": ""}
            res_easy = strat._select_target_and_math(
                robot_ball=robot_ball,
                opponent_ball=opp_ball,
                target_gate=gates[0],
                goal_pole=goal_pole,
                gates=gates,
                target_gate_num=1,
                llm_out=llm_easy,
                friction_factor=1.3,
                plant_obstacles=[],
                solo=False,
                difficulty="EASY",
                score_gap=-2,
                human_gate_progress=4,
            )
            self.assertIsNotNone(res_easy)
            self.assertEqual(res_easy[4], "PASS_GATE")

            # NORMAL -> geometry plan (PASS_GATE or DEFENSIVE_POSITIONING)
            llm_norm = {"strategy": "PASS_GATE", "tactical_intent": "", "voice_comment": ""}
            res_norm = strat._select_target_and_math(
                robot_ball=robot_ball,
                opponent_ball=opp_ball,
                target_gate=gates[0],
                goal_pole=goal_pole,
                gates=gates,
                target_gate_num=1,
                llm_out=llm_norm,
                friction_factor=1.1,
                plant_obstacles=[],
                solo=False,
                difficulty="NORMAL",
                score_gap=0,
                human_gate_progress=1,
            )
            self.assertIsNotNone(res_norm)
            self.assertIn(res_norm[4], ("PASS_GATE", "DEFENSIVE_POSITIONING"))
        finally:
            strat.shutdown()
            strat.destroy_node()

    def test_save_ai_decision_upserts_by_game_and_turn_and_dashboard_avoids_mock_id(self):
        import importlib
        import ast

        mongo_mod = importlib.import_module("gateball_core.db.mongo_handler")
        handler = object.__new__(mongo_mod.GateballMongoHandler)

        class _UniqueAiDecisionsCol:
            def __init__(self):
                self.docs = [
                    {
                        "_id": "dec_20261127_001",
                        "game_id": "game_20261127_101",
                        "turn_number": 2,
                        "player_id": "bot_m0609",
                    }
                ]

            def update_one(self, flt, upd, upsert=False):
                matched = next(
                    (d for d in self.docs if all(d.get(k) == v for k, v in flt.items())),
                    None,
                )
                if matched is not None:
                    matched.update(upd.get("$set", {}))
                    return
                if upsert:
                    new_doc = dict(upd.get("$setOnInsert", {}))
                    new_doc.update(upd.get("$set", {}))
                    self.docs.append(new_doc)

            def find_one(self, flt, proj=None):
                matched = next(
                    (d for d in self.docs if all(d.get(k) == v for k, v in flt.items())),
                    None,
                )
                if matched is None:
                    return None
                return {"_id": matched["_id"]} if proj else dict(matched)

        fake_col = _UniqueAiDecisionsCol()
        handler.ai_decisions = fake_col

        saved_id = handler.save_ai_decision(
            {
                "_id": "dec_game_20261127_101_t2",
                "game_id": "game_20261127_101",
                "turn_number": 2,
                "player_id": "bot_m0609",
                "calculated_action": {"aim_deg": 12.5},
            }
        )
        self.assertEqual(saved_id, "dec_20261127_001")
        self.assertEqual(len(fake_col.docs), 1)
        self.assertEqual(fake_col.docs[0]["calculated_action"], {"aim_deg": 12.5})

        new_id = handler.save_ai_decision(
            {
                "_id": "dec_game_20261204_01_t1",
                "game_id": "game_20261204_01",
                "turn_number": 1,
                "player_id": "bot_m0609",
            }
        )
        self.assertEqual(new_id, "dec_game_20261204_01_t1")
        self.assertEqual(len(fake_col.docs), 2)

        dash_path = GUI_DIR / "gateball_gui" / "ui" / "dashboard_view.py"
        main_path = GUI_DIR / "gateball_gui" / "main_app.py"
        dash_src = dash_path.read_text(encoding="utf-8")
        self.assertNotIn('"game_20261127_101"', dash_src)
        main_src = main_path.read_text(encoding="utf-8")
        self.assertIn("_active_play_game_id", main_src)
        ast.parse(main_src, filename=str(main_path))
        ast.parse(dash_src, filename=str(dash_path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
