#!/usr/bin/env python3
"""Unit tests for gate-avoidance swing limits, kinematics, and failure recovery."""

import importlib.util
import math
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
CORE_DIR = ROOT / "cobot2_ws" / "src" / "gateball_core"
MOTION_PATH = CORE_DIR / "gateball_core" / "motion_control_node.py"


def _load_motion_module():
    if str(CORE_DIR) not in sys.path:
        sys.path.insert(0, str(CORE_DIR))
    try:
        import rclpy  # noqa: F401
        from gateball_core import motion_control_node as mod
        return mod
    except ImportError:
        pass

    stubs = {}

    class _DummyNode:
        def __init__(self, *args, **kwargs):
            self._params = {}

        def declare_parameter(self, name, val):
            self._params[name] = types.SimpleNamespace(value=val)

        def get_parameter(self, name):
            return self._params.get(name, types.SimpleNamespace(value=None))

        def create_publisher(self, *args, **kwargs):
            return MagicMock()

        def create_subscription(self, *args, **kwargs):
            return MagicMock()

        def create_timer(self, *args, **kwargs):
            return MagicMock()

        def get_logger(self):
            return types.SimpleNamespace(
                info=lambda *a, **k: None,
                warning=lambda *a, **k: None,
                error=lambda *a, **k: None,
            )

    rclpy_mod = types.ModuleType("rclpy")
    rclpy_mod.ok = lambda: True
    rclpy_exec = types.ModuleType("rclpy.executors")
    rclpy_exec.MultiThreadedExecutor = MagicMock()
    rclpy_node = types.ModuleType("rclpy.node")
    rclpy_node.Node = _DummyNode

    geom_mod = types.ModuleType("geometry_msgs")
    geom_msg = types.ModuleType("geometry_msgs.msg")
    geom_msg.Point = MagicMock()

    std_mod = types.ModuleType("std_msgs")
    std_msg = types.ModuleType("std_msgs.msg")
    for name in ("Bool", "Float32", "String"):
        setattr(std_msg, name, MagicMock())

    gmsgs_mod = types.ModuleType("gateball_msgs")
    gmsgs_msg = types.ModuleType("gateball_msgs.msg")
    for name in ("FieldScan", "GameState", "ShotCommand"):
        setattr(gmsgs_msg, name, MagicMock())

    mongo_mod = types.ModuleType("gateball_core.db.mongo_handler")
    mongo_mod.GateballMongoHandler = MagicMock()
    mongo_mod.utc_now = lambda: None

    stubs.update({
        "rclpy": rclpy_mod,
        "rclpy.executors": rclpy_exec,
        "rclpy.node": rclpy_node,
        "geometry_msgs": geom_mod,
        "geometry_msgs.msg": geom_msg,
        "std_msgs": std_mod,
        "std_msgs.msg": std_msg,
        "gateball_msgs": gmsgs_mod,
        "gateball_msgs.msg": gmsgs_msg,
        "gateball_core.db.mongo_handler": mongo_mod,
    })

    saved = {k: sys.modules.get(k) for k in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location("_test_motion_control_node", MOTION_PATH)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, prev in saved.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev


motion_mod = _load_motion_module()
MotionControlNode = motion_mod.MotionControlNode


def _make_harness(dry_run=True):
    h = object.__new__(MotionControlNode)
    h._lock = threading.Lock()
    h._stop_event = threading.Event()
    h.dry_run = dry_run
    h.dsr = None
    h.calib = {
        "z_floor_base_mm": 335.0,
        "z_min_limit_mm": 250.0,
        "z_safe_clearance_mm": 80.0,
        "back_offset_mm": 0.0,
        "min_reach_mm": 180.0,
        "max_reach_mm": 820.0,
    }
    h.min_reach_mm = 180.0
    h.max_reach_mm = 820.0
    h.j5_min_abs_deg = 12.0
    h.j3_min_abs_deg = 12.0
    h.j3_max_abs_deg = 155.0
    h.j6_max_abs_deg = 310.0
    h.mallet_length_mm = 238.0
    h.swing_down_z_mm = 10.0
    h.z_min_limit_mm = 250.0
    h.z_floor_base_mm = 335.0
    h.z_safe_clearance_mm = 80.0
    h.lift_z_mm = 550.0
    h.post_swing_wait_sec = 0.0
    h.input_swing_min_deg = 15.6
    h.input_swing_max_deg = 35.0
    h.max_swing_ry_deg = 12.0
    h.swing_level_steps = 5
    h.swing_ry_sign = -1.0
    h.tool_down_z_sign = 1.0
    h.swing_back_mm = 30.0
    h.swing_through_mm = 30.0
    h.min_swing_deg = 15.6
    h.max_swing_deg = 35.0
    h.rz_sign = -1.0
    h.base_rx_deg = 0.0
    h.base_ry_deg = 180.0
    h.base_rz_zero_deg = 0.0
    h.home_joint = [0.0, 0.0, 90.0, 0.0, 90.0, 0.0]
    h.park_posx = [350.0, 0.0, 550.0, 0.0, 180.0, 0.0]
    h.safe_polygon = motion_mod.DEFAULT_SAFE_MAP_POLYGON
    h.expanded_safe_polygon = motion_mod._expand_polygon_from_center(h.safe_polygon, 120.0)
    h._latest_gate_poses = ()
    h._latest_gate_game_id = ""
    h._current_game_id = "g1"
    h._current_turn_num = 1
    h._current_player_type = "HUMAN"
    h._latest_ball_xy = (0.0, 0.0)
    h._latest_surface_z_mm = 0.0
    h._latest_ball_found = True
    h._aligned_game_aim_deg = 0.0
    h._aligned_robot_rz_deg = 0.0
    h._sim_rz_deg = 0.0
    h._last_swing_stages = []
    h._last_swing_moved_tool = False
    h._last_human_swing_moved = False
    h._plant_cache_list = []
    h._get_plant_obstacles = lambda: list(h._plant_cache_list)
    h.get_logger = lambda: types.SimpleNamespace(
        info=lambda *a, **k: None,
        warning=lambda *a, **k: None,
        error=lambda *a, **k: None,
    )
    h._recover_controller_state = MagicMock()
    h._ensure_gateball_tcp = MagicMock()
    h._publish_singularity_alert = MagicMock()
    h._publish_gesture_warning = MagicMock()
    h._publish_status = MagicMock()
    h._save_robot_log = MagicMock()
    h._clear_singularity_alert = MagicMock()
    h._set_busy = MagicMock()
    h._measure_tool_force_n = MagicMock(return_value=14.0)
    h._post_swing_lift_and_clear = MagicMock(return_value=[350.0, 0.0, 550.0, 0.0, 180.0, 0.0])
    h._move_xy_then_z = MagicMock()
    h.use_depth_surface_z = False
    h._auto_align_after_human_swing = False
    return h


class GateSwingTests(unittest.TestCase):
    def test_gate_ray_clearance_detects_front_and_rear_distances(self):
        # Gate centered at (35, 0), yaw=90deg -> bar runs along Y, thickness +/-15mm along X (20..50mm).
        gates = ((35.0, 0.0, 90.0),)
        rear_mm, front_mm = MotionControlNode._gate_ray_clearance_mm((0.0, 0.0), 0.0, gates)
        self.assertTrue(math.isinf(rear_mm))
        self.assertAlmostEqual(front_mm, 19.5, places=3)

        # Aiming away (-X, 180deg) puts the gate behind the ball.
        rear_b, front_b = MotionControlNode._gate_ray_clearance_mm((0.0, 0.0), 180.0, gates)
        self.assertAlmostEqual(rear_b, 19.5, places=3)
        self.assertTrue(math.isinf(front_b))

    def test_limit_gate_swing_redistributes_and_respects_wall_and_plants(self):
        h = _make_harness()
        # Gate behind ball at x=-28mm (expanded edge at -13mm -> rear_mm = 12.5mm -> rear_cap ~ 2.89deg).
        h._latest_gate_poses = ((-28.0, 0.0, 90.0),)
        prof = h._compute_ry_swing_profile(16.0)  # Level 1 -> back=2.4, through=2.4

        # With more restrictive rear gate at -23mm -> rear_mm=7.5mm -> rear_cap ~ 1.73deg (< 2.4deg)
        h._latest_gate_poses = ((-23.0, 0.0, 90.0),)
        back_ry, through_ry = h._limit_gate_swing(prof, (0.0, 0.0), 0.0, 10.0)
        self.assertLess(back_ry, prof["back_ry"])
        self.assertGreater(through_ry, prof["through_ry"])
        self.assertAlmostEqual(back_ry + through_ry, prof["back_ry"] + prof["through_ry"], places=4)

        # Near front wall (ball at x=208, aim=0): redistribution to front must be rejected if > 215mm.
        h._latest_gate_poses = ((185.0, 0.0, 90.0),)  # rear_mm = 208 - (185+15) - 0.5 = 7.5mm
        back_w, through_w = h._limit_gate_swing(prof, (208.0, 0.0), 0.0, 10.0)
        self.assertAlmostEqual(through_w, prof["through_ry"], places=4)  # No extra forward expansion into wall

    def test_rejects_zero_backswing_before_vertical_drop(self):
        h = _make_harness(dry_run=True)
        # Gate 16mm behind ball -> rear_mm = 0.5mm -> back_mm ~ 0.5mm < 5.0mm -> must reject!
        h._latest_gate_poses = ((-16.0, 0.0, 90.0),)
        ok, _, reason = h._execute_3stage_movel_swing(20.0, 335.0, ball_xy=(0.0, 0.0), aim_deg=0.0)
        self.assertFalse(ok)
        self.assertIn("백스윙", reason)
        self.assertEqual(h._last_swing_stages, [])

    def test_rejects_insufficient_forward_follow_through(self):
        h = _make_harness(dry_run=True)
        # Gate 16mm ahead of ball -> front_mm = 0.5mm -> through_ry too small to clear down-offset!
        h._latest_gate_poses = ((16.0, 0.0, 90.0),)
        ok, _, reason = h._execute_3stage_movel_swing(35.0, 335.0, ball_xy=(0.0, 0.0), aim_deg=0.0)
        self.assertFalse(ok)
        self.assertIn("전진 스윙", reason)

    def test_gate_limited_stage3_failure_blocks_fallback_and_lifts_safely(self):
        h = _make_harness(dry_run=False)
        h._latest_gate_poses = ((40.0, 0.0, 90.0),)  # front_mm = 24.5mm -> limits level 5 through_ry (~5.9deg)
        movel_calls = []

        def fake_movel(pose, **kwargs):
            movel_calls.append(list(pose))
            # Stage 1 (back) & Stage 2 (down) succeed; Stage 3 (strike) fails!
            return 0 if len(movel_calls) <= 2 else -1

        h.dsr = types.SimpleNamespace(
            DR_TOOL=1,
            DR_MV_MOD_REL=1,
            movel=fake_movel,
        )

        ok, _, reason = h._execute_3stage_movel_swing(35.0, 335.0, ball_xy=(0.0, 0.0), aim_deg=0.0)
        self.assertFalse(ok)
        self.assertIn("추가 전진 재시도 금지", reason)
        # Exactly 3 movel calls (back, down, failed strike) — NO 4th fallback_push!
        self.assertEqual(len(movel_calls), 3)
        # Must lift and clear safely because Stage 1 & 2 already moved the tool down!
        h._post_swing_lift_and_clear.assert_called_once()
        self.assertTrue(h._last_swing_moved_tool)

    def test_ai_shot_prechecks_gate_clearance_before_moving_robot(self):
        h = _make_harness(dry_run=True)
        h._latest_ball_xy = (0.0, 0.0)
        h._latest_gate_poses = ((16.0, 0.0, 90.0),)
        res = h.execute_ai_shot({"aim_deg": 0.0, "power_percent": 100.0})
        self.assertFalse(res["success"])
        self.assertEqual(res["reason"], "gate_swing_block")
        h._move_xy_then_z.assert_not_called()

    def test_human_swing_checks_plants_at_post_jog_aim_and_preserves_align_on_block(self):
        h = _make_harness(dry_run=True)
        h._latest_ball_xy = (0.0, 0.0)
        h._aligned_game_aim_deg = 0.0
        h._aligned_robot_rz_deg = 0.0
        # Plant sits along +Y (90deg), clear of initial aim 0deg.
        h._plant_cache_list = [{
            "id": "tree_01",
            "name": "tree",
            "name_ko": "나무",
            "x": 0.0,
            "y": 40.0,
            "radius_mm": 12.0,
            "polygon_mm": [(-8.0, 32.0), (8.0, 32.0), (8.0, 48.0), (-8.0, 48.0)],
        }]
        # User jogged +90deg toward the plant; _compute_game_aim_from_rz should reflect 90deg.
        h._get_actual_facing_rz = lambda: 90.0
        anchor = [445.0, 0.0, 335.0, 0.0, 180.0, 0.0]
        out = h._run_human_swing(anchor, 35.0)
        self.assertEqual(out, anchor)
        self.assertFalse(h._last_human_swing_moved)
        h._publish_gesture_warning.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
