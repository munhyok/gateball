#!/usr/bin/env python3
"""Unit tests for gate-aware swing range limiting and MotionControlNode integration."""

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_DIR = ROOT / "cobot2_ws" / "src" / "gateball_core"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

from gateball_core.physics.trajectory_math import limit_gate_swing_profile  # noqa: E402

try:
    import rclpy
    from geometry_msgs.msg import Point
    from gateball_core.motion_control_node import MotionControlNode
    from gateball_msgs.msg import FieldScan, GameState

    HAS_ROS_RUNTIME = True
except ImportError:
    HAS_ROS_RUNTIME = False


CORNERS = [[-225, 225], [225, 225], [225, -225], [-225, -225]]
CFG = dict(arena_corners_mm=CORNERS, base_corners_mm=CORNERS)
POSE = [0, 0, 335, 0, 180, 0]
FAR = [(1, 150, 150, 90), (2, -150, 150, 90), (3, 150, -150, 90)]


def check(gates, pose=POSE, back=12, front=12, cfg=CFG):
    return limit_gate_swing_profile(pose, gates, cfg, back, front, 10)


class GateSwingGeometryTests(unittest.TestCase):
    def test_far_unchanged_all_levels(self):
        for i in range(1, 6):
            a = 2.4 * i
            self.assertEqual(check(FAR, back=a, front=a)[:2], (a, a))

    def test_rear_only(self):
        b, f, _ = check([(1, -42, 0, 90), *FAR[1:]])
        self.assertLess(b, 12)
        self.assertEqual(f, 12)

    def test_front_only(self):
        b, f, _ = check([(1, 42, 0, 90), *FAR[1:]])
        self.assertEqual(b, 12)
        self.assertLess(f, 12)

    def test_both(self):
        b, f, _ = check([(1, -42, 0, 90), (2, 42, 0, 90), FAR[2]])
        self.assertLess(b, 12)
        self.assertLess(f, 12)

    def test_too_close(self):
        self.assertEqual(check([(1, 10, 0, 90), *FAR[1:]])[:2], (None, None))

    def test_lateral_gate_unchanged(self):
        self.assertEqual(check([(1, 0, 65, 0), *FAR[1:]])[:2], (12, 12))

    def test_rotated_tcp(self):
        b, f, _ = check([(1, 0, -42, 0), *FAR[1:]], pose=[0, 0, 335, 90, 180, 0])
        self.assertLess(b, 12)
        self.assertEqual(f, 12)

    def test_missing_gate(self):
        self.assertEqual(check(FAR[:2])[:2], (None, None))

    def test_nan_gate(self):
        self.assertEqual(check([(1, float("nan"), 0, 0), *FAR[1:]])[:2], (None, None))

    def test_invalid_pose(self):
        self.assertEqual(check(FAR, pose=[0, 0, 335, 0, float("nan"), 0])[:2], (None, None))

    def test_configured_homography(self):
        shifted = [[x + 450, y] for x, y in CORNERS]
        cfg = dict(arena_corners_mm=CORNERS, base_corners_mm=shifted)
        b, f, _ = check([(1, 42, 0, 90), *FAR[1:]], pose=[450, 0, 335, 0, 180, 0], cfg=cfg)
        self.assertEqual(b, 12)
        self.assertLess(f, 12)


class GateSwingNodeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if HAS_ROS_RUNTIME and not rclpy.ok():
            rclpy.init()

    @classmethod
    def tearDownClass(cls):
        if HAS_ROS_RUNTIME and rclpy.ok():
            rclpy.shutdown()

    def _make_node(self):
        calib = dict(
            arena_corners_mm=CORNERS,
            base_corners_mm=CORNERS,
            use_gateball_tcp=True,
            tcp_name="tool_base_tcp",
            z_floor_base_mm=335.0,
            z_min_limit_mm=250.0,
            lift_z_mm=550.0,
            max_reach_mm=820.0,
            min_reach_mm=0.0,
            mallet_length_mm=238.0,
            back_offset_mm=0.0,
            swing_down_z_mm=10.0,
            max_swing_ry_deg=12.0,
            swing_level_steps=5,
            swing_ry_sign=-1.0,
            tool_down_z_sign=1.0,
            input_swing_min_deg=15.6,
            input_swing_max_deg=35.0,
            min_swing_deg=15.6,
            max_swing_deg=35.0,
        )
        return MotionControlNode(dsr_module=None, dry_run=True, calib=calib)

    @staticmethod
    def _send_state_and_scan(node, game_id="game_test_01", gates=FAR, ball_xy=(0.0, 0.0)):
        gs = GameState()
        gs.game_id = game_id
        gs.status = "PLAYING"
        gs.turn_number = 1
        gs.current_player_type = "HUMAN"
        node._on_game_state(gs)

        fs = FieldScan()
        fs.header.frame_id = "arena_mm"
        fs.game_id = game_id
        fs.ball_positions = [Point(x=float(ball_xy[0]), y=float(ball_xy[1]), z=0.0)]
        fs.gate_numbers = [int(g[0]) for g in gates]
        fs.gate_positions = [Point(x=float(g[1]), y=float(g[2]), z=0.0) for g in gates]
        fs.gate_angles_deg = [float(g[3]) for g in gates]
        node._on_field_scan(fs)

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_blocks_without_or_stale_gate_scan(self):
        node = self._make_node()
        try:
            ok, _, reason = node._execute_3stage_movel_swing(35.0, 335.0, start_pose=list(POSE))
            self.assertFalse(ok)
            self.assertTrue(node._last_swing_precheck_blocked)
            self.assertIn("만료", reason)

            self._send_state_and_scan(node, game_id="g1", gates=FAR)
            # Expire gate scan (> 1.5s) and verify mismatch / staleness fails closed.
            gid, ts, gates = node._gate_swing_scan
            node._gate_swing_scan = (gid, ts - 2.0, gates)
            ok2, _, _ = node._execute_3stage_movel_swing(35.0, 335.0, start_pose=list(POSE))
            self.assertFalse(ok2)

            self._send_state_and_scan(node, game_id="other_game", gates=FAR)
            with node._lock:
                node._current_game_id = "g1"
            ok3, _, _ = node._execute_3stage_movel_swing(35.0, 335.0, start_pose=list(POSE))
            self.assertFalse(ok3)
        finally:
            node.shutdown()
            node.destroy_node()

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_limits_follow_through_near_front_gate(self):
        node = self._make_node()
        try:
            self._send_state_and_scan(node, gates=[(1, 42, 0, 90), *FAR[1:]])
            ok, _, reason = node._execute_3stage_movel_swing(35.0, 335.0, start_pose=list(POSE))
            self.assertTrue(ok, reason)
            self.assertFalse(node._last_swing_precheck_blocked)
            back_stage = node._last_swing_stages[0]["pose"][4]
            strike_stage = node._last_swing_stages[2]["pose"][4]
            # swing_ry_sign=-1 -> pose_back Ry = +12.0, pose_strike Ry = -(12.0 + limited_front)
            self.assertAlmostEqual(back_stage, 12.0, places=2)
            self.assertLess(abs(strike_stage) - 12.0, 12.0)
        finally:
            node.shutdown()
            node.destroy_node()

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_ai_shot_precheck_blocks_before_move(self):
        node = self._make_node()
        try:
            self._send_state_and_scan(node, gates=[(1, 10, 0, 90), *FAR[1:]], ball_xy=(0.0, 0.0))
            res = node.execute_ai_shot({"aim_deg": 0.0, "power_percent": 100.0})
            self.assertFalse(res["success"])
            self.assertFalse(hasattr(node, "_last_move_sequence"))
        finally:
            node.shutdown()
            node.destroy_node()

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_ai_shot_post_move_block_lifts_safely(self):
        node = self._make_node()
        try:
            # Precheck passes at t=0 (far gates), then gate scan expires during the 2s wait -> post-move check blocks & lifts.
            self._send_state_and_scan(node, gates=FAR, ball_xy=(0.0, 0.0))
            lift_calls = []
            orig_lift = node._post_swing_lift_and_clear

            def spy_lift(*args, **kwargs):
                lift_calls.append((args, kwargs))
                return orig_lift(*args, **kwargs)

            node._post_swing_lift_and_clear = spy_lift
            res = node.execute_ai_shot({"aim_deg": 0.0, "power_percent": 100.0})
            self.assertFalse(res["success"])
            self.assertTrue(hasattr(node, "_last_move_sequence"))
            self.assertEqual(len(lift_calls), 1)
        finally:
            node.shutdown()
            node.destroy_node()

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_human_swing_block_preserves_alignment_ref(self):
        node = self._make_node()
        try:
            self._send_state_and_scan(node, gates=[(1, 10, 0, 90), *FAR[1:]], ball_xy=(0.0, 0.0))
            node._aligned_game_aim_deg = 0.0
            node._aligned_robot_rz_deg = 0.0
            node._sim_rz_deg = 0.0
            out_pose = node._run_human_swing(list(POSE), 35.0)
            self.assertEqual(out_pose, list(POSE))
            self.assertEqual(node._aligned_game_aim_deg, 0.0)
            self.assertEqual(node._aligned_robot_rz_deg, 0.0)

            # Now move gate far away and confirm swing executes and clears alignment ref.
            self._send_state_and_scan(node, gates=FAR, ball_xy=(0.0, 0.0))
            node._run_human_swing(list(POSE), 35.0)
            self.assertIsNone(node._aligned_game_aim_deg)
            self.assertIsNone(node._aligned_robot_rz_deg)
        finally:
            node.shutdown()
            node.destroy_node()


if __name__ == "__main__":
    unittest.main(verbosity=2)
