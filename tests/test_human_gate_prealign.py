#!/usr/bin/env python3
"""Unit tests for human turn gate-directed pre-alignment and obstacle avoidance."""

import ast
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYS_DIR = ROOT / "gameqt" / "pys"
CORE_DIR = ROOT / "cobot2_ws" / "src" / "gateball_core"
GUI_DIR = ROOT / "cobot2_ws" / "src" / "gateball_gui"
for p in (str(PYS_DIR), str(CORE_DIR), str(GUI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from turn_rules_mixin import TurnRulesMixin  # noqa: E402

try:
    import rclpy
    from geometry_msgs.msg import Point
    from gateball_core.motion_control_node import MotionControlNode
    from gateball_msgs.msg import FieldScan, GameState

    HAS_ROS_RUNTIME = True
except ImportError:
    HAS_ROS_RUNTIME = False


class DummyAimHarness:
    def __init__(self):
        self.size_mm = 450.0
        self.game_mode = "AI_VS_HUMAN"
        self.current_turn_type = "HUMAN"
        self.next_target_stage = 1
        self.ai_target_stage = 3
        self.locked_gates_pose_mm = {
            1: (0.0, 80.0, 0.0),    # gate bar along X, passage along Y
            2: (100.0, -50.0, 90.0),
            3: (-90.0, -60.0, 0.0),
        }
        self.locked_pole_xy_mm = (10.0, -15.0)
        self.locked_plants = []

    _is_ai_turn = TurnRulesMixin._is_ai_turn
    _active_stage = TurnRulesMixin._active_stage
    _active_target_stage = TurnRulesMixin._active_target_stage
    _point_to_polygon_dist_mm = staticmethod(TurnRulesMixin._point_to_polygon_dist_mm)
    _plant_safe_margin_mm = staticmethod(TurnRulesMixin._plant_safe_margin_mm)
    _is_aim_blocked_by_plants = TurnRulesMixin._is_aim_blocked_by_plants
    _is_point_safe_for_robot = TurnRulesMixin._is_point_safe_for_robot
    _suggest_aim_angle_to_next_target = TurnRulesMixin._suggest_aim_angle_to_next_target


class HumanGatePrealignTests(unittest.TestCase):
    def test_direct_gate_entry_aims_straight_at_gate_center(self):
        h = DummyAimHarness()
        # Gate 1 at (0, 80), yaw=0 -> passage axis is Y. Ball at (0, -20) aims straight +Y (90 deg).
        ang = h._suggest_aim_angle_to_next_target((0.0, -20.0))
        self.assertAlmostEqual(ang, 90.0, places=2)

    def test_explicit_target_stage_overrides_ai_turn_during_rolling_prealign(self):
        h = DummyAimHarness()
        # Even while current_turn_type is still AI_BOT (ai_target_stage=3),
        # passing target_stage=next_target_stage aims at Gate 1 (human's gate).
        h.current_turn_type = "AI_BOT"
        h.next_target_stage = 1
        h.ai_target_stage = 3
        ang = h._suggest_aim_angle_to_next_target((0.0, -20.0), target_stage=h.next_target_stage)
        self.assertAlmostEqual(ang, 90.0, places=2)

    def test_side_ball_aims_toward_gate_front_entry_instead_of_post(self):
        h = DummyAimHarness()
        # Gate 1 at (0, 80), yaw=0 (posts along X). Ball at (-100, 85) is nearly inline with the post.
        # Entry point on ball's side (+Y) is (0, 80 + 55) = (0, 135).
        ang = h._suggest_aim_angle_to_next_target((-100.0, 85.0))
        expected = math.degrees(math.atan2(135.0 - 85.0, 0.0 - (-100.0))) % 360.0
        self.assertAlmostEqual(ang, expected, places=2)
        self.assertGreater(ang, 15.0)  # not aiming nearly 0 deg into the post

    def test_plant_obstacle_detours_aim_angle(self):
        h = DummyAimHarness()
        # Plant sits directly between ball (0, -20) and Gate 1 (0, 80) at (0, 30)
        h.locked_plants = [
            {
                "id": "p1",
                "name": "tree",
                "centroid_mm": (0.0, 30.0),
                "polygon_mm": [(-12.0, 18.0), (12.0, 18.0), (12.0, 42.0), (-12.0, 42.0)],
            }
        ]
        ang = h._suggest_aim_angle_to_next_target((0.0, -20.0))
        self.assertIsNone(h._is_aim_blocked_by_plants((0.0, -20.0), ang, max_dist_mm=100.0))
        diff_from_straight = abs(((ang - 90.0 + 180.0) % 360.0) - 180.0)
        self.assertGreater(diff_from_straight, 10.0)
        self.assertLessEqual(diff_from_straight, 80.0)

    def test_stage_4_aims_at_goal_pole(self):
        h = DummyAimHarness()
        h.next_target_stage = 4
        ang = h._suggest_aim_angle_to_next_target((-90.0, -15.0))
        self.assertAlmostEqual(ang, 0.0, places=2)

    def test_source_hooks_and_syntax_valid(self):
        turn_src = (PYS_DIR / "turn_rules_mixin.py").read_text(encoding="utf-8")
        ast.parse(turn_src)
        self.assertIn("def _suggest_aim_angle_to_next_target(self, from_xy, target_stage: Optional[int] = None)", turn_src)

        main_src = (GUI_DIR / "gateball_gui" / "main_app.py").read_text(encoding="utf-8")
        ast.parse(main_src)
        self.assertIn("next_aim = self._suggest_aim_angle_to_next_target(human_xy, target_stage=human_stage)", main_src)
        self.assertIn("gate_aim = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm, target_stage=human_stage)", main_src)

        motion_src = (CORE_DIR / "gateball_core" / "motion_control_node.py").read_text(encoding="utf-8")
        ast.parse(motion_src)
        self.assertIn("def _suggest_human_gate_aim(self, ball_xy: Tuple[float, float]) -> float:", motion_src)
        self.assertIn("gate_aim = self._suggest_human_gate_aim(ball_xy)", motion_src)

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_motion_control_node_recovers_toward_human_gate(self):
        if not rclpy.ok():
            rclpy.init()
        node = MotionControlNode(dsr_module=None, dry_run=True)
        try:
            scan = FieldScan()
            scan.gate_numbers = [1, 2, 3]
            scan.gate_positions = [Point(x=0.0, y=80.0, z=0.0), Point(x=100.0, y=-50.0, z=0.0), Point(x=-90.0, y=-60.0, z=0.0)]
            scan.gate_angles_deg = [0.0, 90.0, 0.0]
            scan.ball_ids = ["b_white"]
            scan.ball_positions = [Point(x=0.0, y=-20.0, z=0.0)]
            scan.balls_in_bounds = [True]
            scan.ball_colors = ["WHITE"]
            node._on_field_scan(scan)

            gs = GameState()
            gs.game_id = "test_g"
            gs.status = "PLAYING"
            gs.current_player_type = "HUMAN"
            gs.white_gate_progress = 1
            node._on_game_state(gs)

            node.execute_recover_home()
            self.assertAlmostEqual(node._aligned_game_aim_deg, 90.0, places=2)
        finally:
            node.shutdown()
            node.destroy_node()


if __name__ == "__main__":
    unittest.main(verbosity=2)
