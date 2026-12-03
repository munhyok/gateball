#!/usr/bin/env python3
"""Unit tests for character <-> robot Rz zero-reference synchronization."""

import ast
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_DIR = ROOT / "cobot2_ws" / "src" / "gateball_core"
GUI_DIR = ROOT / "cobot2_ws" / "src" / "gateball_gui"
for p in (str(CORE_DIR), str(GUI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import rclpy
    from std_msgs.msg import String
    from gateball_core.motion_control_node import MotionControlNode
    from gateball_gui.ros_bridge import RosBridgeThread

    HAS_ROS_RUNTIME = True
except ImportError:
    HAS_ROS_RUNTIME = False

from gateball_gui.gesture_worker import GestureWorker, LeftJoystickController, MAX_RZ_DEG  # noqa: E402


class AimRzSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if HAS_ROS_RUNTIME and not rclpy.ok():
            rclpy.init()

    @classmethod
    def tearDownClass(cls):
        if HAS_ROS_RUNTIME and rclpy.ok():
            rclpy.shutdown()

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_align_resets_rz_zero_and_preserves_ccw_sign(self):
        node = MotionControlNode(dsr_module=None, dry_run=True)
        try:
            node._latest_rz["val"] = -27.5
            node._latest_rz["dirty"] = True

            pose = node.execute_align_to_ball(
                aim_deg=120.0,
                ball_xy_override=(0.0, 0.0),
                surface_z_override=0.0,
            )
            self.assertIsNotNone(pose)
            self.assertEqual(node._aligned_game_aim_deg, 120.0)
            self.assertIsNotNone(node._aligned_robot_rz_deg)
            self.assertEqual(node._latest_rz["val"], 0.0)
            self.assertFalse(node._latest_rz["dirty"])
            self.assertTrue(node._rz_zero_reset_pending)

            base_yaw = float(node._aligned_robot_rz_deg)
            self.assertAlmostEqual(node._compute_game_aim_from_rz(base_yaw + 10.0), 130.0, places=2)
            self.assertAlmostEqual(node._compute_game_aim_from_rz(base_yaw - 15.0), 105.0, places=2)

            node.execute_terrain_scan_pose()
            self.assertIsNone(node._aligned_robot_rz_deg)
            self.assertIsNone(node._aligned_game_aim_deg)
        finally:
            node.shutdown()
            node.destroy_node()

    @unittest.skipUnless(HAS_ROS_RUNTIME, "rclpy/gateball_msgs not available in current environment")
    def test_ros_bridge_emits_aligned_flag(self):
        bridge = RosBridgeThread()
        received = []
        bridge.robot_aim_received.connect(lambda rz, aim, jog, aligned: received.append((rz, aim, jog, aligned)))
        msg = String()
        msg.data = json.dumps({"rz_deg": -90.0, "aim_deg": 45.0, "jogging": True, "aligned": True})
        bridge._on_robot_aim_feedback(msg)
        self.assertEqual(received, [(-90.0, 45.0, True, True)])

        msg2 = String()
        msg2.data = json.dumps({"rz_deg": 10.0, "aim_deg": 10.0, "jogging": False, "aligned": False})
        bridge._on_robot_aim_feedback(msg2)
        self.assertEqual(received[-1], (10.0, 10.0, False, False))

    def test_gesture_worker_silent_vs_emitting_zero_reset(self):
        worker = GestureWorker()
        ep0 = worker.current_rz_epoch()
        worker.left.angle = -35.0
        ep1 = worker.reset_rz_zero(emit_signal=False)
        self.assertTrue(worker._zero_silent_requested.is_set())
        self.assertFalse(worker._zero_requested.is_set())
        self.assertEqual(worker.left.angle, 0.0)
        self.assertEqual(ep1, ep0 + 1)

        ep2 = worker.reset_rz_zero(emit_signal=True)
        self.assertTrue(worker._zero_requested.is_set())
        self.assertEqual(ep2, ep1 + 1)

    def test_left_joystick_supports_plus_minus_150_deg(self):
        self.assertEqual(MAX_RZ_DEG, 150.0)
        ctrl = LeftJoystickController()
        t = 0.0
        ctrl.update(0.08, 0.52, "OPEN", t)  # enter RZ left
        for _ in range(180):
            t += 0.06
            ctrl.update(0.08, 0.52, "OPEN", t)
        self.assertEqual(ctrl.angle, -150.0)

        ctrl = LeftJoystickController()
        t = 0.0
        ctrl.update(0.45, 0.52, "OPEN", t)  # enter RZ right
        for _ in range(180):
            t += 0.06
            ctrl.update(0.45, 0.52, "OPEN", t)
        self.assertEqual(ctrl.angle, 150.0)

    def test_sync_hooks_and_syntax_across_modules(self):
        turn_src = (ROOT / "gameqt" / "pys" / "turn_rules_mixin.py").read_text(encoding="utf-8")
        self.assertIn("self.aim_yaw_deg = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm)", turn_src)

        motion_src = (CORE_DIR / "gateball_core" / "motion_control_node.py").read_text(encoding="utf-8")
        ast.parse(motion_src)
        self.assertIn("_rz_zero_reset_pending", motion_src)
        self.assertIn("just_stopped = was_jogging and (current_jog_dir == 0)", motion_src)
        self.assertIn("def _compute_ry_swing_profile", motion_src)
        self.assertIn("tool_base_tcp", motion_src)

        cfg_src = (CORE_DIR / "config" / "field_config.yaml").read_text(encoding="utf-8")
        self.assertIn('tcp_name: "tool_base_tcp"', cfg_src)
        self.assertIn("z_floor_base_mm: 335.0", cfg_src)
        self.assertIn("z_min_limit_mm: 250.0", cfg_src)
        self.assertIn("lift_z_mm: 550.0", cfg_src)
        self.assertIn("max_swing_ry_deg: 12.0", cfg_src)
        self.assertIn("rz_limit_deg: 150.0", cfg_src)

        bridge_src = (GUI_DIR / "gateball_gui" / "ros_bridge.py").read_text(encoding="utf-8")
        ast.parse(bridge_src)
        self.assertIn("robot_aim_received = pyqtSignal(float, float, bool, bool)", bridge_src)
        self.assertIn('bool(data.get("aligned", False))', bridge_src)

        main_src = (GUI_DIR / "gateball_gui" / "main_app.py").read_text(encoding="utf-8")
        ast.parse(main_src)
        self.assertIn("def _reset_aim_zero_reference", main_src)
        self.assertIn("def _on_robot_aim_received(self, rz_deg: float, aim_deg: float, jogging: bool, aligned: bool)", main_src)
        self.assertIn("if not aligned:", main_src)
        self.assertIn("if jogging or input_busy:", main_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
