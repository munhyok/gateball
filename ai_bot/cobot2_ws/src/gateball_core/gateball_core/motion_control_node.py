"""M0609 협동로봇 통합 제어 노드 (제스처 조그/스윙 + AI 임의 공 좌표 이동·정렬·타격 + F/T 로그)."""

from __future__ import annotations

import json
import math
import os
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

try:
    import DR_init
except ImportError:
    DR_init = None
import rclpy
import yaml
from geometry_msgs.msg import Point
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import Bool, Float32, String

from gateball_core.db.mongo_handler import GateballMongoHandler, utc_now
from gateball_core.self_motion_preflight import legacy_context, legacy_allowed  # AI_SOLO_MOTION_GUARD_STEP9B
from gateball_core.physics.trajectory_math import (
    DEFAULT_SAFE_MAP_POLYGON,
    calc_inward_rz_for_xy,
    check_swing_trajectory_safe,
    compute_robot_align_pose,
    point_in_polygon,
)
from gateball_msgs.msg import FieldScan, GameState, ShotCommand


JOG_SPEED_PCT = 25.0
CMD_TIMEOUT_SEC = 0.25


def _wrap_deg(angle: float) -> float:
    return (float(angle) + 180.0) % 360.0 - 180.0


def _zyz_to_base_yaw_deg(rx_deg: float, ry_deg: float, rz_deg: float) -> float:
    """M0609 ZYZ 오일러(rx, ry, rz)로부터 베이스 XY 평면상 툴 X축 방향각(CCW +)을 계산합니다.

    ry=180° 짐벌락 구간에서 rx·rz 조합이 변하더라도 R = Rz(rx) @ Ry(ry) @ Rz(rz) 의
    1열(툴 X축) XY 투영은 유일하게 결정되므로 물리 좌회전(CCW) 시 항상 +로 증가합니다.
    """
    ar = math.radians(float(rx_deg))
    bt = math.radians(float(ry_deg))
    gm = math.radians(float(rz_deg))
    ca, sa = math.cos(ar), math.sin(ar)
    cb, sb = math.cos(bt), math.sin(bt)
    cg, sg = math.cos(gm), math.sin(gm)
    r00 = ca * cb * cg - sa * sg
    r10 = sa * cb * cg + ca * sg
    return _wrap_deg(math.degrees(math.atan2(r10, r00)))


def _expand_polygon_from_center(polygon, margin_mm: float):
    """안전 맵 다각형을 중심 기준으로 margin_mm만큼 확장합니다."""
    if not polygon:
        return []
    cx = sum(p[0] for p in polygon) / len(polygon)
    cy = sum(p[1] for p in polygon) / len(polygon)
    expanded = []
    for px, py in polygon:
        dx = float(px) - cx
        dy = float(py) - cy
        dist = math.hypot(dx, dy)
        if dist > 1e-6:
            scale = (dist + float(margin_mm)) / dist
            expanded.append((cx + dx * scale, cy + dy * scale))
        else:
            expanded.append((float(px), float(py)))
    return expanded


def _load_robot_calibration(config_path: str = "") -> Dict[str, Any]:
    candidates = []
    if config_path:
        candidates.append(Path(config_path))
    try:
        from ament_index_python.packages import get_package_share_directory

        candidates.append(Path(get_package_share_directory("gateball_core")) / "config" / "field_config.yaml")
    except Exception:
        pass
    for parent in Path(__file__).resolve().parents:
        candidates.append(parent / "config" / "field_config.yaml")
        candidates.append(parent / "src" / "gateball_core" / "config" / "field_config.yaml")

    for path in candidates:
        if path.is_file():
            with path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            calib = data.get("robot_calibration")
            if isinstance(calib, dict):
                return calib
    return {}


class MotionControlNode(Node):
    """사람 제스처(/gesture_*)와 AI 전략 샷(/hri/shot_command)을 통합 수행하는 ROS 2 노드."""

    def __init__(
        self,
        dsr_module=None,
        dry_run: Optional[bool] = None,
        calib: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__("motion_control_node")

        env_dry = os.getenv("GATEBALL_ROBOT_DRY_RUN", "false").strip().lower() in ("1", "true", "yes")
        default_dry = bool(env_dry) if dry_run is None else bool(dry_run)
        self.declare_parameter("dry_run", default_dry)
        self.declare_parameter("config_path", "")
        self.declare_parameter("auto_align_after_human_swing", False)
        self.declare_parameter("move_home_on_startup", True)
        self.declare_parameter("move_terrain_scan_on_startup", True)
        self._auto_align_after_human_swing = bool(self.get_parameter("auto_align_after_human_swing").value)
        self._move_home_on_startup = bool(self.get_parameter("move_home_on_startup").value)
        self._move_terrain_scan_on_startup = bool(self.get_parameter("move_terrain_scan_on_startup").value)

        raw_dry = self.get_parameter("dry_run").value
        if isinstance(raw_dry, str):
            self.requested_dry_run = raw_dry.strip().lower() in ("1", "true", "yes")
        else:
            self.requested_dry_run = bool(raw_dry)
        self.dry_run = self.requested_dry_run or (dsr_module is None)
        cfg_override = str(self.get_parameter("config_path").value or "").strip()
        self.calib = calib if calib is not None else _load_robot_calibration(cfg_override)
        self.dsr = dsr_module

        self.robot_id = str(self.calib.get("robot_id", "dsr01"))
        self.rz_limit_deg = float(self.calib.get("rz_limit_deg", 45.0))
        self.rz_sign = float(self.calib.get("rz_sign", -1.0))
        self.swing_dir_sign = float(self.calib.get("swing_dir_sign", -1.0))
        self.swing_back_mm = float(self.calib.get("swing_back_mm", 30.0))
        self.swing_down_z_mm = float(self.calib.get("swing_down_z_mm", 15.0))
        self.swing_through_mm = float(self.calib.get("swing_through_mm", 1.0))
        self.swing_x_sign = float(self.calib.get("swing_x_sign", -1.0))
        self.tool_down_z_sign = float(self.calib.get("tool_down_z_sign", 1.0))
        self.min_swing_deg = float(self.calib.get("min_swing_deg", 15.0))
        self.max_swing_deg = float(self.calib.get("max_swing_deg", 35.0))
        self.use_gateball_tcp = bool(self.calib.get("use_gateball_tcp", True))
        self.tcp_name = str(self.calib.get("tcp_name", "gateball_tcp"))
        self.tcp_pose = [float(x) for x in self.calib.get("tcp_pose", [0.0, 0.0, 238.0, 0.0, 0.0, 0.0])]
        self.default_tcp_name = str(self.calib.get("default_tcp_name", "default_tcp"))
        self.z_floor_base_mm = float(self.calib.get("z_floor_base_mm", 60.0))
        self.z_safe_clearance_mm = float(self.calib.get("z_safe_clearance_mm", 80.0))
        self.z_min_limit_mm = float(self.calib.get("z_min_limit_mm", 15.0))
        self.lift_z_mm = float(self.calib.get("lift_z_mm", 400.0))
        self.post_swing_wait_sec = float(self.calib.get("post_swing_wait_sec", 3.0))
        self.min_reach_mm = float(self.calib.get("min_reach_mm", 180.0))
        self.max_reach_mm = float(self.calib.get("max_reach_mm", 820.0))
        self.expanded_safe_margin_mm = float(self.calib.get("expanded_safe_margin_mm", 120.0))
        self.j5_min_abs_deg = float(self.calib.get("j5_min_abs_deg", 12.0))
        self.j3_min_abs_deg = float(self.calib.get("j3_min_abs_deg", 12.0))
        self.j3_max_abs_deg = float(self.calib.get("j3_max_abs_deg", 155.0))
        self.j6_max_abs_deg = float(self.calib.get("j6_max_abs_deg", 310.0))
        self.home_joint = [float(x) for x in self.calib.get("home_joint", [0.0, 0.0, 90.0, 0.0, 90.0, 0.0])]
        self.park_posx = list(self.calib.get("park_posx", [350.0, 0.0, 400.0, 0.0, 180.0, 0.0]))
        self.terrain_scan_posx = [
            float(x) for x in self.calib.get("terrain_scan_posx", [322.55, 45.69, 383.27, 18.18, 180.00, 109.02])
        ]
        self.safe_polygon = self._resolve_safe_polygon()
        self.expanded_safe_polygon = _expand_polygon_from_center(
            self.safe_polygon, self.expanded_safe_margin_mm
        )

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._db: Optional[GateballMongoHandler] = None
        self._tcp_registered = False
        self._default_tcp_registered = False
        self._current_tcp_sim = self.tcp_name if self.use_gateball_tcp else self.default_tcp_name
        self._is_busy = False
        self._pending_recover_home = False
        self._last_singularity_warn_ts = 0.0
        self._last_swing_stages = []

        # 실시간 게임/비전 상태 캐시
        self._latest_ball_xy: Optional[Tuple[float, float]] = None
        self._latest_surface_z_mm: float = 0.0
        self._latest_ball_found: bool = False
        self._latest_ball_scan_ts: float = 0.0
        self._current_game_id: str = ""
        self._current_turn_num: int = 1
        self._current_player_type: str = "HUMAN"
        self._legacy_ai_context = None
        self._legacy_ai_state_ts = 0.0

        # 제스처 / AI 모션 큐
        self._latest_rz = {"val": 0.0, "last_recv": 0.0, "dirty": False}
        self._aligned_game_aim_deg: Optional[float] = None
        self._aligned_robot_rz_deg: Optional[float] = None
        self._sim_rz_deg: float = float(self.park_posx[5]) if len(self.park_posx) > 5 else 0.0
        self._gesture_swing_q: deque[float] = deque(maxlen=1)
        self._ai_shot_q: deque[Dict[str, Any]] = deque(maxlen=2)
        self._align_q: deque[Dict[str, Any]] = deque(maxlen=2)
        self._target_xyz_q: deque[Tuple[float, float, float]] = deque(maxlen=2)

        self.status_pub = self.create_publisher(String, "/robot/status", 10)
        self.rz_pub = self.create_publisher(Float32, "/robot/rz", 10)
        self.aim_feedback_pub = self.create_publisher(String, "/robot/aim_feedback", 10)
        self.warn_pub = self.create_publisher(String, "/gesture_warning", 10)
        self.sing_pub = self.create_publisher(String, "/singularity_alert", 10)
        self.busy_pub = self.create_publisher(Bool, "/robot_busy", 10)
        self.create_subscription(FieldScan, "/vision/field_scan", self._on_field_scan, 10)
        self.create_subscription(GameState, "/game/state", self._on_game_state, 10)
        self.create_subscription(Float32, "/gesture_rz", self._on_gesture_rz, 10)
        self.create_subscription(Float32, "/gesture_swing", self._on_gesture_swing, 10)
        self.create_subscription(ShotCommand, "/hri/shot_command", self._on_shot_command, 10)
        self.create_subscription(String, "/robot/align_request", self._on_align_request, 10)
        self.create_subscription(Point, "/target_xy", self._on_target_xy, 10)
        self.create_subscription(Bool, "/recover_home", self._on_recover_home, 10)

        self._publish_status("IDLE", "모션 제어 노드가 준비되었습니다.")
        self.get_logger().info(
            f"MotionControlNode initialized (dry_run={self.dry_run}, tcp={self.tcp_name}, "
            f"z_floor={self.z_floor_base_mm}mm, z_min={self.z_min_limit_mm}mm, lift_z={self.lift_z_mm}mm)."
        )

    def _resolve_safe_polygon(self):
        # arena_corners_mm [좌상, 우상, 우하, 좌하] <-> P1..P4 반시계/시계 경계 유지
        corners = self.calib.get("base_corners_mm")
        if isinstance(corners, (list, tuple)) and len(corners) == 4:
            return [(float(p[0]), float(p[1])) for p in corners]
        return list(DEFAULT_SAFE_MAP_POLYGON)

    def attach_dsr(self, dsr_module) -> None:
        self.dsr = dsr_module
        self.dry_run = self.requested_dry_run or (dsr_module is None)
        self.get_logger().info(f"DSR controller attached (dry_run={self.dry_run}).")

    def _publish_status(self, state: str, message: str, **extra: Any) -> None:
        payload: Dict[str, Any] = {
            "state": state,
            "message": message,
            "dry_run": self.dry_run,
            "timestamp": time.time(),
        }
        payload.update(extra)
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self.status_pub.publish(msg)

    def _ensure_db(self) -> Optional[GateballMongoHandler]:
        if self._db is not None:
            return self._db
        try:
            self._db = GateballMongoHandler(auto_ensure_indexes=False, server_selection_timeout_ms=1500)
            return self._db
        except Exception:
            self._db = None
            return None

    def _on_field_scan(self, msg: FieldScan) -> None:
        with self._lock:
            self._latest_ball_scan_ts = time.monotonic()
            if not msg.ball_positions:
                self._latest_ball_found = False
                return
            pos = msg.ball_positions[0]
            self._latest_ball_xy = (float(pos.x), float(pos.y))
            self._latest_surface_z_mm = float(pos.z)
            self._latest_ball_found = True

    def _on_game_state(self, msg: GameState) -> None:
        with self._lock:
            ctx = legacy_context(msg)
            if ctx != self._legacy_ai_context or not legacy_allowed(ctx, self._legacy_ai_state_ts, time.monotonic()):
                self._ai_shot_q.clear()
            self._legacy_ai_context = ctx
            self._legacy_ai_state_ts = time.monotonic()
            if msg.game_id:
                self._current_game_id = msg.game_id.strip()
            self._current_turn_num = int(msg.turn_number)
            p_type = (msg.current_player_type or "HUMAN").strip().upper()
            self._current_player_type = p_type

    def _on_gesture_rz(self, msg: Float32) -> None:
        with self._lock:
            if self._current_player_type == "AI_BOT" or self._is_busy:
                return
            self._latest_rz["val"] = float(msg.data)
            self._latest_rz["last_recv"] = time.monotonic()
            self._latest_rz["dirty"] = True

    def _on_gesture_swing(self, msg: Float32) -> None:
        val = float(msg.data)
        with self._lock:
            if self._current_player_type == "AI_BOT" or self._is_busy or abs(val) < 3.0:
                return
            self._gesture_swing_q.append(val)

    def _on_recover_home(self, msg: Bool) -> None:
        if msg.data:
            with self._lock:
                self._pending_recover_home = True

    def _on_shot_command(self, msg: ShotCommand) -> None:
        if (msg.sender or "").strip().upper() != "AI_STRATEGY":
            return
        with self._lock:
            if not legacy_allowed(self._legacy_ai_context, self._legacy_ai_state_ts, time.monotonic()):
                return
            if msg.player_id != self._legacy_ai_context[5]:
                return
            if not (math.isfinite(msg.aim_deg) and math.isfinite(msg.power_percent)
                    and -360 <= msg.aim_deg <= 360 and 0 <= msg.power_percent <= 100):
                return
            self._ai_shot_q.append(
                {
                    "_legacy_context": self._legacy_ai_context,
                    "player_id": msg.player_id or "bot_m0609",
                    "aim_deg": float(msg.aim_deg),
                    "power_percent": float(msg.power_percent),
                }
            )

    def _on_align_request(self, msg: String) -> None:
        action = "ALIGN"
        aim_deg = 0.0
        ball_xy = None
        surf_z = None
        try:
            data = json.loads(msg.data or "{}")
            if isinstance(data, dict):
                action = str(data.get("action", "ALIGN") or "ALIGN").upper()
                if "aim_deg" in data:
                    aim_deg = float(data["aim_deg"])
                raw_ball = data.get("ball_xy_mm")
                if isinstance(raw_ball, (list, tuple)) and len(raw_ball) >= 2:
                    ball_xy = (float(raw_ball[0]), float(raw_ball[1]))
                    surf_z = float(data.get("surface_z_mm", 0.0))
        except Exception:
            pass
        with self._lock:
            if action == "TERRAIN_SCAN":
                self._align_q.append({"action": "TERRAIN_SCAN"})
                return
            if ball_xy is not None:
                self._latest_ball_xy = ball_xy
                self._latest_surface_z_mm = float(surf_z or 0.0)
                self._latest_ball_found = True
            self._align_q.append({"action": "ALIGN", "aim_deg": aim_deg, "ball_xy": ball_xy, "surface_z_mm": surf_z})

    def _on_target_xy(self, msg: Point) -> None:
        tz = max(self.z_min_limit_mm, float(msg.z) if msg.z > 0.0 else self.z_floor_base_mm)
        with self._lock:
            self._target_xyz_q.append((float(msg.x), float(msg.y), tz))

    def _set_busy(self, busy: bool) -> None:
        self._is_busy = bool(busy)
        try:
            if rclpy.ok():
                self.busy_pub.publish(Bool(data=self._is_busy))
        except Exception:
            pass

    def _call_dsr_tcp_api(self, method_name: str, client_attr: str, req_builder, *args, timeout_sec: float = 3.0):
        """DSR_ROBOT2 TCP API가 spin_until_future_complete에서 타임아웃 없이 멈추지 않도록 호출합니다."""
        dsr_node = getattr(self.dsr, "g_node", None)
        if dsr_node is None and DR_init is not None:
            dsr_node = getattr(DR_init, "__dsr__node", None)
        client = getattr(self.dsr, client_attr, None)
        if dsr_node is not None and client is not None and hasattr(client, "wait_for_service"):
            if not client.wait_for_service(timeout_sec=timeout_sec):
                raise TimeoutError(f"DSR 서비스 대기 타임아웃: {client_attr}")
            req = req_builder()
            future = client.call_async(req)
            rclpy.spin_until_future_complete(dsr_node, future, timeout_sec=timeout_sec)
            if not future.done():
                raise TimeoutError(f"DSR 서비스 응답 타임아웃({timeout_sec:.1f}s): {method_name}")
            res = future.result()
            if res is None:
                return -1
            if method_name == "get_tcp":
                return getattr(res, "info", -1)
            return 0 if bool(getattr(res, "success", False)) else -1
        return getattr(self.dsr, method_name)(*args)

    def _dsr_get_tcp(self):
        return self._call_dsr_tcp_api(
            "get_tcp",
            "_ros2_get_current_tcp",
            lambda: self.dsr.GetCurrentTcp.Request(),
        )

    def _dsr_add_tcp(self, name: str, pose):
        def _build():
            req = self.dsr.ConfigCreateTcp.Request()
            req.name = name
            req.pos = [float(x) for x in pose]
            return req

        return self._call_dsr_tcp_api("add_tcp", "_ros2_config_create_tcp", _build, name, pose)

    def _dsr_del_tcp(self, name: str):
        def _build():
            req = self.dsr.ConfigDeleteTcp.Request()
            req.name = name
            return req

        return self._call_dsr_tcp_api("del_tcp", "_ros2_config_delete_tcp", _build, name)

    def _dsr_set_tcp(self, name: str):
        def _build():
            req = self.dsr.SetCurrentTcp.Request()
            req.name = name
            return req

        return self._call_dsr_tcp_api("set_tcp", "_ros2_set_current_tcp", _build, name)

    def _ensure_gateball_tcp(self, register_if_needed: bool = False, force: bool = False) -> bool:
        """TCP(Z=238.0mm)가 컨트롤러에 실제 등록·활성화되었는지 반환값과 get_tcp()로 검증합니다."""
        if not self.use_gateball_tcp:
            return True
        if self.dry_run or self.dsr is None:
            self._tcp_registered = True
            self._current_tcp_sim = self.tcp_name
            return True
        try:
            raw_cur = self._dsr_get_tcp()
            cur_tcp = raw_cur.strip() if isinstance(raw_cur, str) else ""
        except Exception as exc:
            self.get_logger().warning(f"[TCP CHECK] get_tcp 실패: {exc}")
            cur_tcp = ""

        if (not register_if_needed) and (not force) and self._tcp_registered and cur_tcp == self.tcp_name:
            return True

        ret_add = None
        ret_set = None
        try:
            if register_if_needed or not self._tcp_registered:
                ret_add = self._dsr_add_tcp(self.tcp_name, self.tcp_pose)
                # 이미 다른 값/모드로 등록돼 add_tcp가 -1을 반환하면 삭제 후 재등록 또는 MANUAL 전환 재시도
                if ret_add != 0:
                    if hasattr(self.dsr, "del_tcp"):
                        if cur_tcp == self.tcp_name:
                            try:
                                self._dsr_set_tcp("")
                            except Exception:
                                pass
                        try:
                            self._dsr_del_tcp(self.tcp_name)
                        except Exception:
                            pass
                        ret_add = self._dsr_add_tcp(self.tcp_name, self.tcp_pose)
                if ret_add != 0 and hasattr(self.dsr, "set_robot_mode") and hasattr(self.dsr, "ROBOT_MODE_MANUAL"):
                    try:
                        self.dsr.set_robot_mode(self.dsr.ROBOT_MODE_MANUAL)
                        if hasattr(self.dsr, "del_tcp"):
                            try:
                                self._dsr_del_tcp(self.tcp_name)
                            except Exception:
                                pass
                        ret_add = self._dsr_add_tcp(self.tcp_name, self.tcp_pose)
                    finally:
                        if hasattr(self.dsr, "ROBOT_MODE_AUTONOMOUS"):
                            try:
                                self.dsr.set_robot_mode(self.dsr.ROBOT_MODE_AUTONOMOUS)
                            except Exception:
                                pass

            raw_cur2 = self._dsr_get_tcp()
            cur_tcp2 = raw_cur2.strip() if isinstance(raw_cur2, str) else ""
            if force or (ret_add == 0) or (cur_tcp2 != self.tcp_name):
                ret_set = self._dsr_set_tcp(self.tcp_name)

            raw_after = self._dsr_get_tcp()
            after_tcp = raw_after.strip() if isinstance(raw_after, str) else repr(raw_after)
            if after_tcp == self.tcp_name:
                self._tcp_registered = True
                if register_if_needed or force or cur_tcp != self.tcp_name:
                    self.get_logger().info(
                        f"[TCP ACTIVE] '{self.tcp_name}' 적용 확인 완료 "
                        f"(pose={self.tcp_pose}, add_ret={ret_add}, set_ret={ret_set})"
                    )
                return True

            self._tcp_registered = False
            err_msg = (
                f"TCP '{self.tcp_name}' 적용 실패 — 바닥 충돌 방지를 위해 모션 차단 "
                f"(add_ret={ret_add}, set_ret={ret_set}, get_tcp={after_tcp!r})"
            )
            self.get_logger().error(f"[TCP ERROR] {err_msg}")
            self._publish_singularity_alert(err_msg)
            return False
        except Exception as exc:
            self._tcp_registered = False
            err_msg = f"TCP '{self.tcp_name}' 설정 예외 — 모션 차단: {exc}"
            self.get_logger().error(f"[TCP ERROR] {err_msg}")
            self._publish_singularity_alert(err_msg)
            return False

    def _get_pose_yaw_and_rz(self) -> Tuple[float, float]:
        """현재 로봇의 (베이스 XY 툴 방향각 deg [CCW +], raw ZYZ rz deg)를 반환합니다."""
        if self.dry_run or self.dsr is None:
            rx = float(self.calib.get("base_rx_deg", 0.0))
            ry = float(self.calib.get("base_ry_deg", 180.0))
            rz = float(self._sim_rz_deg)
            return _zyz_to_base_yaw_deg(rx, ry, rz), _wrap_deg(rz)
        cur_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
        rx, ry, rz = float(cur_posx[3]), float(cur_posx[4]), float(cur_posx[5])
        return _zyz_to_base_yaw_deg(rx, ry, rz), _wrap_deg(rz)

    def _get_actual_facing_rz(self) -> float:
        return self._get_pose_yaw_and_rz()[0]

    def _check_singularity_and_workspace(self, target_xyz=None) -> Tuple[bool, str]:
        """현재 관절 각도(J3, J5, J6) 및 목표 좌표의 특이점/작업반경 초과 여부를 판별합니다."""
        if not self.dry_run and self.dsr is not None:
            try:
                cur_posj = self.dsr.get_current_posj()
            except Exception as exc:
                return False, f"관절 상태 읽기 실패: {exc}"
            if cur_posj is not None and len(cur_posj) >= 6:
                j3, j5, j6 = float(cur_posj[2]), float(cur_posj[4]), float(cur_posj[5])
                if abs(j5) < self.j5_min_abs_deg:
                    return False, f"손목 싱귤래리티 위험 (J5={j5:.1f}°)"
                if abs(j3) < self.j3_min_abs_deg or abs(j3) > self.j3_max_abs_deg:
                    return False, f"팔꿈치 싱귤래리티 위험 (J3={j3:.1f}°)"
                if abs(j6) > self.j6_max_abs_deg:
                    return False, f"손목 6축 회전 한계 도달 (J6={j6:.1f}°)"

        if target_xyz is not None:
            tx, ty, tz = float(target_xyz[0]), float(target_xyz[1]), float(target_xyz[2])
            xy_dist = math.hypot(tx, ty)
            reach_3d = math.hypot(xy_dist, tz)
            if xy_dist < self.min_reach_mm:
                return False, f"숄더 싱귤래리티 구역 접근 (XY거리={xy_dist:.0f}mm)"
            if reach_3d > self.max_reach_mm:
                return False, f"로봇 최대 작업 반경 초과 ({reach_3d:.0f}mm)"
            if not point_in_polygon(tx, ty, self.expanded_safe_polygon):
                return False, f"안전 구역 이탈 목표 (X={tx:.0f}, Y={ty:.0f})"
        return True, ""

    def _publish_singularity_alert(self, reason: str, throttle: bool = True) -> None:
        now = time.monotonic()
        if throttle and (now - self._last_singularity_warn_ts) < 1.2:
            return
        self._last_singularity_warn_ts = now
        msg_str = f"[싱귤래리티/안전 차단] {reason}"
        self.get_logger().warning(msg_str)
        try:
            self.warn_pub.publish(String(data=msg_str))
            self.sing_pub.publish(String(data=reason))
        except Exception:
            pass
        self._publish_status("ERROR", reason)

    def _clear_singularity_alert(self) -> None:
        try:
            self.sing_pub.publish(String(data=""))
        except Exception:
            pass

    def _recover_controller_state(self) -> None:
        """안전 정지/특이점 상태 해제 후 gateball_tcp를 다시 활성화합니다."""
        if self.dry_run or self.dsr is None:
            self._ensure_gateball_tcp()
            return
        try:
            self.dsr.jog(self.dsr.JOG_AXIS_TASK_RZ, self.dsr.DR_BASE, 0.0)
            self.dsr.stop(self.dsr.DR_SSTOP)
            time.sleep(0.08)
            state = self.dsr.get_robot_state()
            if state in (3, 6):
                self.get_logger().warning(f"[RECOVER] 제어기 안전정지(state={state}) -> 자동 리셋 수행")
                self.dsr.set_robot_control(self.dsr.CONTROL_RESET_SAFET_STOP)
                time.sleep(0.25)
            elif state == 9:
                self.dsr.set_robot_control(self.dsr.CONTROL_RESET_RECOVERY)
                time.sleep(0.25)
        except Exception as exc:
            self.get_logger().warning(f"[RECOVER] 상태 복구 중 예외(무시 가능): {exc}")
        finally:
            self._ensure_gateball_tcp()

    def _publish_gesture_warning(self, warning_text: str) -> None:
        msg = String()
        msg.data = warning_text
        self.warn_pub.publish(msg)
        self._publish_status("ERROR", warning_text)

    def _stop_jog(self, current_dir: int) -> int:
        if current_dir != 0 and not self.dry_run and self.dsr is not None:
            self.dsr.jog(self.dsr.JOG_AXIS_TASK_RZ, self.dsr.DR_BASE, 0.0)
            time.sleep(0.05)
        return 0

    def _get_current_d_rz(self, anchor_pose) -> float:
        return _wrap_deg(self._get_actual_facing_rz() - float(anchor_pose[5]))

    def _compute_game_aim_from_rz(self, cur_yaw_deg: float) -> float:
        if self._aligned_robot_rz_deg is not None and self._aligned_game_aim_deg is not None:
            # _aligned_robot_rz_deg와 cur_yaw_deg 모두 베이스 XY CCW(+) 기준이므로 동일 부호(+delta)
            delta_yaw = _wrap_deg(float(cur_yaw_deg) - self._aligned_robot_rz_deg)
            return round((self._aligned_game_aim_deg + delta_yaw) % 360.0, 2)
        rz_zero = float(self.calib.get("base_rz_zero_deg", 0.0))
        return round((_wrap_deg(float(cur_yaw_deg) - rz_zero)) % 360.0, 2)

    def _publish_rz_feedback(self, cur_yaw_deg: float, jogging: bool = False) -> None:
        rz_msg = Float32()
        rz_msg.data = float(cur_yaw_deg)
        self.rz_pub.publish(rz_msg)

        aim_deg = self._compute_game_aim_from_rz(cur_yaw_deg)
        fb_msg = String()
        fb_msg.data = json.dumps(
            {
                "rz_deg": round(float(cur_yaw_deg), 2),
                "aim_deg": aim_deg,
                "jogging": bool(jogging),
                "aligned": self._aligned_robot_rz_deg is not None,
            },
            ensure_ascii=False,
        )
        self.aim_feedback_pub.publish(fb_msg)

    def _measure_tool_force_n(self) -> float:
        if self.dry_run or self.dsr is None:
            return 14.0
        try:
            f = self.dsr.get_tool_force()
            return float(sum(float(x) ** 2 for x in f[:3]) ** 0.5)
        except Exception:
            return 0.0

    def _swing_deg_from_power(self, power_percent: float) -> float:
        ratio = max(0.0, min(1.0, float(power_percent) / 100.0))
        return round(self.min_swing_deg + ratio * (self.max_swing_deg - self.min_swing_deg), 2)

    def _save_robot_log(
        self,
        game_id: str,
        turn_num: int,
        aim_deg: float,
        power_pct: float,
        impact_pose,
        peak_force_n: float,
        status: str = "SUCCESS",
        error_msg: Optional[str] = None,
    ) -> None:
        if not game_id:
            return
        db = self._ensure_db()
        if db is None:
            return
        try:
            db.save_robot_log(
                {
                    "_id": f"rlog_{game_id}_t{turn_num}_{uuid.uuid4().hex[:6]}",
                    "game_id": game_id,
                    "turn_id": f"turn_{turn_num:03d}",
                    "timestamp": utc_now(),
                    "motion_parameters": {
                        "target_aim_deg": float(aim_deg),
                        "commanded_power_percent": float(power_pct),
                    },
                    "kinematics": {
                        "tcp_impact_pose": [round(float(x), 2) for x in impact_pose],
                    },
                    "impact_metrics": {
                        "peak_force_n": round(float(peak_force_n), 2),
                        "threshold_n": 12.0,
                        "contact_confirmed": float(peak_force_n) >= 12.0,
                    },
                    "execution_status": status,
                    "error_msg": error_msg,
                }
            )
        except Exception as exc:
            self.get_logger().warning(f"Failed to save robot_log: {exc}")

    def _post_swing_lift_and_clear(
        self,
        strike_z_mm: Optional[float] = None,
        wait_sec: Optional[float] = None,
    ) -> list:
        """안전 Z 리프트 -> HOME_JOINT 정렬 -> Z=400mm 상승 후 대기하여 비전 시야를 확보합니다."""
        base_z = float(strike_z_mm if strike_z_mm is not None else self.z_floor_base_mm)
        dwell = float(self.post_swing_wait_sec if wait_sec is None else wait_sec)
        if not self.dry_run and self.dsr is not None:
            self._recover_controller_state()
            self._ensure_gateball_tcp()
            try:
                posj = self.dsr.get_current_posj()
                is_singularity = bool(posj and abs(posj[1]) < 5.0 and abs(posj[2]) < 5.0 and abs(posj[4]) < 5.0)
            except Exception:
                is_singularity = False
            if not is_singularity:
                cur_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
                safe_clear_z = max(float(cur_posx[2]) + self.z_safe_clearance_mm, base_z + self.z_safe_clearance_mm)
                if float(cur_posx[2]) < min(self.lift_z_mm, safe_clear_z) - 5.0:
                    retreat_pose = list(cur_posx)
                    retreat_pose[2] = min(self.lift_z_mm, safe_clear_z)
                    self.dsr.movel(retreat_pose, vel=[140.0, 55.0], acc=[280.0, 110.0])

            self.dsr.movej(self.home_joint, vel=60.0, acc=120.0)
            self._ensure_gateball_tcp()
            aligned_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
            up_pose = list(aligned_posx)
            up_pose[2] = self.lift_z_mm
            self.dsr.movel(up_pose, vel=[150.0, 60.0], acc=[300.0, 120.0])
            self.dsr.mwait()
            if dwell > 0.0:
                if hasattr(self.dsr, "wait"):
                    self.dsr.wait(dwell)
                else:
                    time.sleep(dwell)
            return list(up_pose)
        self._ensure_gateball_tcp()
        return [float(self.park_posx[0]), float(self.park_posx[1]), self.lift_z_mm, 0.0, 180.0, 0.0]

    def _move_xy_then_z(
        self,
        target_pose: list,
        vel_xy=(120.0, 45.0),
        acc_xy=(240.0, 90.0),
        vel_z=(80.0, 30.0),
        acc_z=(160.0, 60.0),
        approach_z_mm: Optional[float] = None,
    ) -> None:
        """충돌 방지를 위해 필요 시 수직 상승 후 XY 평면(자세 포함) 이동을 먼저 수행하고 마지막에 Z 하강합니다."""
        tx, ty, tz = float(target_pose[0]), float(target_pose[1]), float(target_pose[2])
        rx, ry, rz = float(target_pose[3]), float(target_pose[4]), float(target_pose[5])
        min_safe_z = max(
            tz,
            float(approach_z_mm) if approach_z_mm is not None else (tz + self.z_safe_clearance_mm),
            self.z_floor_base_mm + self.z_safe_clearance_mm,
        )

        if self.dry_run or self.dsr is None:
            transit_z = max(float(self.lift_z_mm), min_safe_z)
            self._last_move_sequence = [
                ("xy", [tx, ty, transit_z, rx, ry, rz]),
                ("z_down", [tx, ty, tz, rx, ry, rz]),
            ]
            return

        if not self._ensure_gateball_tcp(force=True):
            raise RuntimeError(f"TCP '{self.tcp_name}' 미적용으로 이동 차단")

        cur_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
        cur_x, cur_y, cur_z = float(cur_posx[0]), float(cur_posx[1]), float(cur_posx[2])
        cur_rx, cur_ry, cur_rz = float(cur_posx[3]), float(cur_posx[4]), float(cur_posx[5])
        transit_z = max(cur_z, min_safe_z)
        seq = []

        # 1) 현재 높이가 안전 이동 높이보다 낮으면 제자리에서 먼저 Z 상승
        if cur_z < transit_z - 3.0:
            lift_pose = [cur_x, cur_y, transit_z, cur_rx, cur_ry, cur_rz]
            seq.append(("z_lift", lift_pose))
            self.dsr.movel(lift_pose, vel=list(vel_xy), acc=list(acc_xy))

        # 2) 상공(transit_z)을 유지한 채 XY 및 말렛 방향(rx, ry, rz) 이동
        if math.hypot(tx - cur_x, ty - cur_y) > 0.5 or abs(transit_z - tz) > 1.0:
            xy_pose = [tx, ty, transit_z, rx, ry, rz]
            seq.append(("xy", xy_pose))
            self.dsr.movel(xy_pose, vel=list(vel_xy), acc=list(acc_xy))

        # 3) 목표 XY 바로 위에서 수직 Z 하강 (충분히 높다면 z_safe 경유 후 저속 최종 하강)
        step_z = float(approach_z_mm) if approach_z_mm is not None else (tz + self.z_safe_clearance_mm)
        if transit_z > max(tz, step_z) + 20.0 and step_z > tz + 3.0:
            pre_down_pose = [tx, ty, step_z, rx, ry, rz]
            seq.append(("z_pre_down", pre_down_pose))
            self.dsr.movel(pre_down_pose, vel=list(vel_xy), acc=list(acc_xy))

        if abs(transit_z - tz) > 0.5:
            down_pose = [tx, ty, tz, rx, ry, rz]
            seq.append(("z_down", down_pose))
            self.dsr.movel(down_pose, vel=list(vel_z), acc=list(acc_z))
        elif math.hypot(tx - cur_x, ty - cur_y) <= 0.5:
            final_pose = [tx, ty, tz, rx, ry, rz]
            seq.append(("z_down", final_pose))
            self.dsr.movel(final_pose, vel=list(vel_z), acc=list(acc_z))

        self.dsr.mwait()
        self._last_move_sequence = seq

    def execute_terrain_scan_pose(self) -> list:
        scan_pose = list(self.terrain_scan_posx)
        self._set_busy(True)
        self._publish_status(
            "MOVING",
            f"지형 스캔 고정 포즈로 이동 중 ({[round(x, 2) for x in scan_pose]})",
        )
        self.get_logger().info(
            f"Moving to terrain scan pose (TCP={self.tcp_name}, Z={self.tcp_pose[2]:.1f}mm): {[round(x, 2) for x in scan_pose]}"
        )
        try:
            self._ensure_gateball_tcp(register_if_needed=True, force=True)
            self._move_xy_then_z(
                scan_pose,
                vel_xy=(120.0, 45.0),
                acc_xy=(240.0, 90.0),
                vel_z=(120.0, 45.0),
                acc_z=(240.0, 90.0),
                approach_z_mm=float(scan_pose[2]),
            )
            self._aligned_robot_rz_deg = None
            self._aligned_game_aim_deg = None
            self._sim_rz_deg = float(scan_pose[5]) if len(scan_pose) > 5 else 0.0
            self._publish_status("DONE", "지형 스캔 포즈 도착 — Depth 경계 4점을 지정하세요.")
            return scan_pose
        finally:
            self._ensure_gateball_tcp()
            self._set_busy(False)

    def execute_target_xyz(self, target_xyz: Tuple[float, float, float]) -> list:
        tx, ty = float(target_xyz[0]), float(target_xyz[1])
        tz = max(self.z_min_limit_mm, float(target_xyz[2]))
        ok_ws, reason_ws = self._check_singularity_and_workspace((tx, ty, tz))
        if not ok_ws:
            self._publish_singularity_alert(f"목표 좌표 이동 차단: {reason_ws}", throttle=False)
            return list(self.park_posx)

        self._set_busy(True)
        try:
            self._ensure_gateball_tcp()
            inward_rz = calc_inward_rz_for_xy(tx, ty, self.safe_polygon, rz_sign=self.rz_sign)
            target_pose = [tx, ty, tz, 0.0, 180.0, inward_rz]
            self._publish_status(
                "ALIGNING",
                f"목표 좌표 이동 + 중앙 유도 (base=({tx:.1f}, {ty:.1f}), Z={tz:.1f}mm, Rz={inward_rz:.1f}°)",
            )
            self._move_xy_then_z(
                target_pose,
                vel_xy=(120.0, 50.0),
                acc_xy=(240.0, 100.0),
                vel_z=(90.0, 35.0),
                acc_z=(180.0, 70.0),
                approach_z_mm=max(self.lift_z_mm, tz + self.z_safe_clearance_mm),
            )
            self._sim_rz_deg = float(inward_rz)
            self._clear_singularity_alert()
            self._publish_status("READY_FOR_GESTURE", "목표 좌표 정렬 완료 — 제스처 조준/스윙 대기")
            return target_pose
        finally:
            self._set_busy(False)

    def execute_align_to_ball(
        self,
        aim_deg: float = 0.0,
        ball_xy_override: Optional[Tuple[float, float]] = None,
        surface_z_override: Optional[float] = None,
    ) -> Optional[list]:
        with self._lock:
            ball_xy = ball_xy_override if ball_xy_override is not None else self._latest_ball_xy
            surf_z = float(surface_z_override) if surface_z_override is not None else self._latest_surface_z_mm

        if ball_xy is None:
            self._publish_status("ERROR", "비전(/vision/field_scan)에서 공 좌표가 아직 수신되지 않았습니다.")
            return None

        plan = compute_robot_align_pose(ball_xy, aim_deg, surface_z_mm=surf_z, calib=self.calib)
        if not plan["is_reach_valid"]:
            msg = f"작업 반경 초과 ({plan['reach_mm']:.1f}mm): align_xy={plan['align_xy']}"
            self._publish_singularity_alert(msg, throttle=False)
            return None

        strike_pose = plan["strike_pose"]
        ok_ws, reason_ws = self._check_singularity_and_workspace(strike_pose[:3])
        if not ok_ws:
            self._publish_singularity_alert(f"정렬 차단: {reason_ws}", throttle=False)
            return None

        self._set_busy(True)
        try:
            self._ensure_gateball_tcp()
            self._publish_status(
                "ALIGNING",
                f"공 뒤 정렬 이동 중 (base={plan['align_xy']}, Z={plan['z_strike']:.1f}mm)",
                **plan,
            )
            self._move_xy_then_z(
                strike_pose,
                vel_xy=(120.0, 45.0),
                acc_xy=(240.0, 90.0),
                vel_z=(80.0, 30.0),
                acc_z=(160.0, 60.0),
                approach_z_mm=plan["z_safe"],
            )

            self._sim_rz_deg = float(strike_pose[5])
            aligned_yaw = (
                self._get_actual_facing_rz()
                if (not self.dry_run and self.dsr is not None)
                else _zyz_to_base_yaw_deg(strike_pose[3], strike_pose[4], strike_pose[5])
            )
            self._aligned_game_aim_deg = float(aim_deg)
            self._aligned_robot_rz_deg = float(aligned_yaw)
            self._clear_singularity_alert()
            self._publish_rz_feedback(aligned_yaw, jogging=False)
            self._publish_status("READY_FOR_GESTURE", "공 뒤 정렬 완료 — 제스처 조준/스윙 대기", **plan)
            return list(strike_pose)
        finally:
            self._set_busy(False)

    def _execute_3stage_movel_swing(self, swing_deg: float, cur_tcp_z: float) -> Tuple[bool, float, str]:
        """TCP(Z=238mm) 강제 확인 후 3단계 직선 movel 스윙(후퇴 -> Z하강 -> 전진 타격)을 실행합니다."""
        self._recover_controller_state()
        if not self._ensure_gateball_tcp(force=True):
            return False, 0.0, f"TCP '{self.tcp_name}' 미적용으로 스윙 차단"

        max_allow_down = max(0.0, float(cur_tcp_z) - self.z_min_limit_mm)
        safe_down_z = min(self.swing_down_z_mm, max_allow_down)

        power_ratio = min(max(abs(float(swing_deg)), 0.0), 45.0) / 45.0
        scale = 0.65 + 0.35 * power_ratio
        back_pull = self.swing_back_mm
        through_mm = self.swing_through_mm * scale
        total_strike = back_pull + through_mm

        vel_prep = 120.0
        vel_strike = 200.0 + 120.0 * power_ratio

        pose_back = [-back_pull * self.swing_x_sign, 0.0, 0.0, 0.0, 0.0, 0.0]
        pose_down = [0.0, 0.0, safe_down_z * self.tool_down_z_sign, 0.0, 0.0, 0.0]
        pose_strike = [total_strike * self.swing_x_sign, 0.0, 0.0, 0.0, 0.0, 0.0]
        fallback_push = [through_mm * self.swing_x_sign, 0.0, 0.0, 0.0, 0.0, 0.0]

        self._last_swing_stages = [
            {"stage": "back", "pose": pose_back, "vel": vel_prep},
            {"stage": "down", "pose": pose_down, "safe_down_z": safe_down_z, "vel": vel_prep},
            {"stage": "strike", "pose": pose_strike, "vel": vel_strike},
        ]
        self.get_logger().info(
            f"[SWING] TCP({cur_tcp_z:.1f}mm) 3단계 movel 스윙 "
            f"(뒤로 {back_pull:.0f}mm -> Z하강 {safe_down_z:.1f}mm -> 앞으로 {total_strike:.1f}mm)"
        )

        if self.dry_run or self.dsr is None:
            return True, round(12.0 + 6.0 * power_ratio, 2), "dry_run_3stage"

        peak_force = 0.0
        try:
            r1 = self.dsr.movel(
                pose_back,
                vel=[vel_prep, 20.0],
                acc=[vel_prep * 1.8, 40.0],
                ref=self.dsr.DR_TOOL,
                mod=self.dsr.DR_MV_MOD_REL,
            )
            if r1 != 0:
                raise RuntimeError(f"1단계 후퇴 movel 거부 (ret={r1})")

            if safe_down_z > 0.1:
                r2 = self.dsr.movel(
                    pose_down,
                    vel=[vel_prep, 20.0],
                    acc=[vel_prep * 1.8, 40.0],
                    ref=self.dsr.DR_TOOL,
                    mod=self.dsr.DR_MV_MOD_REL,
                )
                if r2 != 0:
                    raise RuntimeError(f"2단계 Z하강 movel 거부 (ret={r2})")

            r3 = self.dsr.movel(
                pose_strike,
                vel=[vel_strike, 20.0],
                acc=[vel_strike * 2.0, 40.0],
                ref=self.dsr.DR_TOOL,
                mod=self.dsr.DR_MV_MOD_REL,
            )
            peak_force = max(peak_force, self._measure_tool_force_n())
            if r3 == 0:
                return True, peak_force, ""
        except Exception as exc:
            self.get_logger().warning(f"[SWING] 3단계 스윙 예외({exc}) -> 전진 단발 타격 폴백")
            self._recover_controller_state()

        try:
            ret_fb = self.dsr.movel(
                fallback_push,
                vel=[vel_strike, 20.0],
                acc=[vel_strike * 2.0, 40.0],
                ref=self.dsr.DR_TOOL,
                mod=self.dsr.DR_MV_MOD_REL,
            )
            peak_force = max(peak_force, self._measure_tool_force_n())
        except Exception as exc2:
            reason = f"스윙 실행 불가(특이점 잠금) - R키로 홈 복귀 필요: {exc2}"
            self._publish_singularity_alert(reason, throttle=False)
            return False, peak_force, reason

        if ret_fb != 0:
            reason = "스윙 거부(작업반경/특이점) - R키로 안전 홈 복귀 필요"
            self._publish_singularity_alert(reason, throttle=False)
            return False, peak_force, reason
        return True, peak_force, ""

    def execute_ai_shot(self, shot: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            if (not legacy_allowed(self._legacy_ai_context, self._legacy_ai_state_ts, time.monotonic())
                    or shot.get("_legacy_context") != self._legacy_ai_context):
                return {"success": False, "reason": "legacy_ai_context_blocked"}
            ball_xy = self._latest_ball_xy
            surf_z = self._latest_surface_z_mm
            gid = self._current_game_id
            turn_num = self._current_turn_num

        if ball_xy is None:
            self._publish_status("ERROR", "공 좌표 미수신으로 AI 샷을 실행할 수 없습니다.")
            return {"success": False, "reason": "no_ball_scan"}

        aim_deg = float(shot["aim_deg"])
        power_pct = float(shot["power_percent"])
        swing_deg = self._swing_deg_from_power(power_pct)
        plan = compute_robot_align_pose(ball_xy, aim_deg, surface_z_mm=surf_z, calib=self.calib)

        if not plan["is_reach_valid"]:
            msg = f"AI 샷 작업 반경 초과 ({plan['reach_mm']:.1f}mm)"
            self._publish_singularity_alert(msg, throttle=False)
            self._save_robot_log(gid, turn_num, aim_deg, power_pct, plan["strike_pose"], 0.0, "OUT_OF_REACH", msg)
            return {"success": False, "reason": "out_of_reach"}

        if not point_in_polygon(plan["ball_base_xy"][0], plan["ball_base_xy"][1], self.safe_polygon):
            msg = f"AI 샷 안전 구역 이탈 감지: ball_base={plan['ball_base_xy']}"
            self._publish_singularity_alert(msg, throttle=False)
            self._save_robot_log(gid, turn_num, aim_deg, power_pct, plan["strike_pose"], 0.0, "OUT_OF_SAFE_ZONE", msg)
            return {"success": False, "reason": "out_of_safe_zone"}

        ok_ws, reason_ws = self._check_singularity_and_workspace(plan["strike_pose"][:3])
        if not ok_ws:
            self._publish_singularity_alert(f"AI 샷 차단: {reason_ws}", throttle=False)
            self._save_robot_log(gid, turn_num, aim_deg, power_pct, plan["strike_pose"], 0.0, "SINGULARITY_BLOCK", reason_ws)
            return {"success": False, "reason": "singularity_or_workspace"}

        self._set_busy(True)
        try:
            self._ensure_gateball_tcp()
            self._publish_status(
                "SWINGING",
                f"AI 타격 이동 중: aim={aim_deg:.1f}°, power={power_pct:.1f}%, Z={plan['z_strike']:.1f}mm",
                **plan,
            )

            self._move_xy_then_z(
                plan["strike_pose"],
                vel_xy=(130.0, 50.0),
                acc_xy=(260.0, 100.0),
                vel_z=(90.0, 35.0),
                acc_z=(180.0, 70.0),
                approach_z_mm=plan["z_safe"],
            )

            hit_ok, peak_force, err_reason = self._execute_3stage_movel_swing(swing_deg, plan["z_strike"])
            if not hit_ok:
                self._save_robot_log(
                    gid, turn_num, aim_deg, power_pct, plan["strike_pose"], peak_force, "SWING_REJECTED", err_reason
                )
                return {"success": False, "reason": err_reason or "swing_rejected"}

            clear_pose = self._post_swing_lift_and_clear(plan["z_strike"])
            self._clear_singularity_alert()
            self._save_robot_log(gid, turn_num, aim_deg, power_pct, plan["strike_pose"], peak_force)
            self._publish_status(
                "DONE",
                f"AI 타격 완료 (F/T={peak_force:.1f}N, Z={plan['z_strike']:.1f}mm, 리프트={clear_pose[2]:.0f}mm)",
                peak_force_n=peak_force,
                swing_deg=swing_deg,
                clear_pose=clear_pose,
                **plan,
            )
            return {"success": True, "plan": plan, "swing_deg": swing_deg, "peak_force_n": peak_force, "clear_pose": clear_pose}
        finally:
            self._set_busy(False)

    def _run_human_swing(self, anchor_pose: list, swing_deg: float) -> list:
        with self._lock:
            gid = self._current_game_id
            turn_num = self._current_turn_num

        self._ensure_gateball_tcp()
        if not self.dry_run and self.dsr is not None:
            cur_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
        else:
            cur_posx = list(anchor_pose)

        cur_xy = (float(cur_posx[0]), float(cur_posx[1]))
        is_safe, reason = check_swing_trajectory_safe(cur_xy, cur_xy, self.expanded_safe_polygon)
        if not is_safe:
            warn_txt = f"[경고] 현재 위치(X={cur_xy[0]:.1f}, Y={cur_xy[1]:.1f})가 안전 구역 바깥이므로 스윙 차단됨! ({reason})"
            self.get_logger().error(warn_txt)
            self._publish_gesture_warning(warn_txt)
            return anchor_pose

        self._set_busy(True)
        try:
            self._publish_status("SWINGING", f"3단계 직선 제스처 스윙 실행 중 ({swing_deg:.1f}°)")
            hit_ok, peak_force, err_reason = self._execute_3stage_movel_swing(swing_deg, float(cur_posx[2]))
            power_pct = ((swing_deg - self.min_swing_deg) / max(1.0, self.max_swing_deg - self.min_swing_deg)) * 100.0
            impact_pose = list(cur_posx)
            if not hit_ok:
                self._save_robot_log(
                    gid, turn_num, impact_pose[5], max(0.0, min(100.0, power_pct)), impact_pose, peak_force, "SWING_REJECTED", err_reason
                )
                return anchor_pose

            new_anchor = self._post_swing_lift_and_clear(float(cur_posx[2]))
            self._clear_singularity_alert()
            self._save_robot_log(gid, turn_num, impact_pose[5], max(0.0, min(100.0, power_pct)), impact_pose, peak_force)
        finally:
            self._set_busy(False)

        # C270 비전 재스캔 후 새 공 위치가 확인되면 자동으로 공 뒤 정렬 이동 (사람 턴)
        with self._lock:
            p_type = self._current_player_type
            next_ball_xy = self._latest_ball_xy
            ball_ok = self._latest_ball_found

        if self._auto_align_after_human_swing and p_type != "AI_BOT" and ball_ok and next_ball_xy is not None:
            bx, by = next_ball_xy
            inward_aim = math.degrees(math.atan2(-by, -bx)) if (abs(bx) > 1e-3 or abs(by) > 1e-3) else 0.0
            moved_pose = self.execute_align_to_ball(aim_deg=inward_aim)
            if moved_pose is not None:
                return moved_pose

        self._publish_status("IDLE", f"스윙 완료 (F/T={peak_force:.1f}N, Z={new_anchor[2]:.0f}mm 리프트)", peak_force_n=peak_force)
        return new_anchor

    def execute_recover_home(self, fallback_pose: Optional[list] = None) -> list:
        """GUI R키/버튼 요청 시 안전 홈 자세(HOME_JOINT) 복귀 후 가능하면 공 뒤로 재정렬합니다."""
        self._set_busy(True)
        try:
            self._recover_controller_state()
            self._ensure_gateball_tcp()
            self._publish_status("MOVING", f"안전 홈 자세({self.home_joint}) 복귀 중...")
            self.get_logger().info(f"[RECOVER HOME] 안전 홈 자세 복귀 시작: {self.home_joint}")
            if not self.dry_run and self.dsr is not None:
                self.dsr.movej(self.home_joint, vel=60.0, acc=120.0)
                if not self._ensure_gateball_tcp(force=True):
                    return list(fallback_pose or self.park_posx)
                cur_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
                up_pose = list(cur_posx)
                up_pose[2] = self.lift_z_mm
                self.dsr.movel(up_pose, vel=[140.0, 55.0], acc=[280.0, 110.0])
                self.dsr.mwait()
                recovered_pose = list(up_pose)
            else:
                recovered_pose = list(fallback_pose or self.park_posx)
                recovered_pose[2] = self.lift_z_mm

            self._clear_singularity_alert()
            with self._lock:
                ball_xy = self._latest_ball_xy
                ball_ok = self._latest_ball_found
                p_type = self._current_player_type
            if p_type != "AI_BOT" and ball_ok and ball_xy is not None:
                bx, by = ball_xy
                inward_aim = math.degrees(math.atan2(-by, -bx)) if (abs(bx) > 1e-3 or abs(by) > 1e-3) else 0.0
                self._set_busy(False)
                moved = self.execute_align_to_ball(aim_deg=inward_aim)
                if moved is not None:
                    return moved
            self._publish_status("IDLE", "안전 홈 복귀 완료")
            return recovered_pose
        finally:
            self._set_busy(False)

    def _wait_for_dsr_controller(self) -> bool:
        expected_srvs = (
            f"/{self.robot_id}/dsr_controller2/aux_control/get_current_posx",
            f"/{self.robot_id}/dsr_controller2/tcp/config_create_tcp",
            f"/{self.robot_id}/dsr_controller2/tcp/set_current_tcp",
            f"/{self.robot_id}/dsr_controller2/tcp/get_current_tcp",
        )
        dsr_client_attrs = (
            "_ros2_set_robot_mode",
            "_ros2_get_current_posx",
            "_ros2_get_current_posj",
            "_ros2_movej",
            "_ros2_get_current_tcp",
            "_ros2_config_create_tcp",
            "_ros2_set_current_tcp",
            "_ros2_config_delete_tcp",
        )
        last_warn_ts = 0.0
        dsr_node = getattr(self.dsr, "g_node", None) if self.dsr is not None else None
        if dsr_node is None and DR_init is not None:
            dsr_node = getattr(DR_init, "__dsr__node", None)
        while rclpy.ok() and not self._stop_event.is_set():
            try:
                names = {name for name, _ in self.get_service_names_and_types()}
            except Exception:
                names = set()
            graph_ready = all(srv in names for srv in expected_srvs)
            clients_ready = True
            pending_client = ""
            if graph_ready and self.dsr is not None:
                for attr in dsr_client_attrs:
                    client = getattr(self.dsr, attr, None)
                    if client is not None and hasattr(client, "wait_for_service"):
                        if not client.wait_for_service(timeout_sec=0.15):
                            clients_ready = False
                            pending_client = attr
                            break
                if clients_ready and dsr_node is not None:
                    try:
                        rclpy.spin_once(dsr_node, timeout_sec=0.05)
                    except Exception:
                        pass
            if graph_ready and clients_ready:
                self.get_logger().info("[CONTROLLER READY] dsr_controller2 및 DSR 클라이언트 서비스 연결 완료")
                return True
            now = time.monotonic()
            if now - last_warn_ts >= 3.0:
                last_warn_ts = now
                detail = f"클라이언트 대기({pending_client})" if pending_client else expected_srvs[0]
                msg = f"dsr_bringup2 컨트롤러 서비스({detail}) 연결 대기 중입니다..."
                self.get_logger().warning(msg)
                self._publish_status("WAITING_ROBOT", msg)
            time.sleep(0.3)
        return False

    def motion_loop(self) -> None:
        if not self.dry_run and self.dsr is not None:
            if not self._wait_for_dsr_controller():
                return
            self.get_logger().info("[STARTUP] gateball_tcp 등록·활성화 확인 시작...")
            # motion.py와 동일하게 AUTONOMOUS 전환 전 TCP(Z=238mm)를 먼저 등록·활성화하고 전환 후 재검증
            tcp_ok = self._ensure_gateball_tcp(register_if_needed=True, force=True)
            try:
                if hasattr(self.dsr, "ROBOT_MODE_AUTONOMOUS"):
                    self.dsr.set_robot_mode(self.dsr.ROBOT_MODE_AUTONOMOUS)
            except Exception as exc:
                self.get_logger().warning(f"set_robot_mode skipped: {exc}")
            tcp_ok = self._ensure_gateball_tcp(register_if_needed=not tcp_ok, force=True)
            self.dsr.set_velx(100.0, 30.0)
            self.dsr.set_accx(200.0, 60.0)
            try:
                posj = self.dsr.get_current_posj()
                has_posj = isinstance(posj, (list, tuple)) and len(posj) >= 6
                is_singularity = bool(has_posj and abs(posj[1]) < 5.0 and abs(posj[2]) < 5.0 and abs(posj[4]) < 5.0)
                already_home = bool(
                    has_posj and all(abs(float(posj[i]) - float(self.home_joint[i])) < 1.5 for i in range(6))
                )
                self.get_logger().info(
                    f"[STARTUP HOME CHECK] tcp_ok={tcp_ok}, has_posj={has_posj}, "
                    f"already_home={already_home}, is_singularity={is_singularity}, "
                    f"posj={[round(float(x), 2) for x in posj[:6]] if has_posj else posj}"
                )
                if tcp_ok and ((self._move_home_on_startup and not already_home) or is_singularity):
                    if not is_singularity:
                        cur_posx, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
                        safe_z = self.z_floor_base_mm + self.z_safe_clearance_mm
                        if float(cur_posx[2]) < safe_z - 5.0:
                            retreat = list(cur_posx)
                            retreat[2] = max(float(cur_posx[2]) + self.z_safe_clearance_mm, safe_z)
                            self.dsr.movel(retreat, vel=[120.0, 45.0], acc=[240.0, 90.0])
                    self._publish_status("MOVING", f"초기 HOME 자세({self.home_joint})로 이동 중...")
                    self.get_logger().info(f"초기 HOME 관절 자세로 이동: {self.home_joint}")
                    self.dsr.movej(self.home_joint, vel=40.0, acc=40.0)
                    self.dsr.mwait()
                    tcp_ok = self._ensure_gateball_tcp(force=True)
            except Exception as exc:
                self.get_logger().warning(f"Initial HOME move skipped: {exc}")
            if tcp_ok and self._move_terrain_scan_on_startup:
                try:
                    self.execute_terrain_scan_pose()
                except Exception as exc:
                    self.get_logger().warning(f"Initial terrain scan move skipped: {exc}")
            anchor_pose, _ = self.dsr.get_current_posx(self.dsr.DR_BASE)
            anchor_pose = list(anchor_pose)
            self._sim_rz_deg = self._get_actual_facing_rz()
            self._publish_status(
                "IDLE",
                "M0609 컨트롤러 연결 완료 — 초기 지형 스캔 포즈 준비됨"
                if self._move_terrain_scan_on_startup
                else "M0609 컨트롤러 연결 완료 — TCP 및 초기 HOME 준비됨",
            )
        else:
            self._ensure_gateball_tcp(register_if_needed=True, force=True)
            anchor_pose = self.execute_terrain_scan_pose() if self._move_terrain_scan_on_startup else list(self.park_posx)

        ref_rz = self._get_actual_facing_rz()
        self.get_logger().info(
            f"[ROBOT READY] tcp={self.tcp_name}, anchor_pose={[round(x, 2) for x in anchor_pose]}, base_yaw={ref_rz:.2f}°"
        )
        current_jog_dir = 0
        prev_rz_val = 0.0
        last_loop_ts = time.monotonic()
        last_rz_pub_ts = 0.0
        last_busy_pub_ts = 0.0
        last_pub_rz = ref_rz

        while rclpy.ok() and not self._stop_event.is_set():
            now = time.monotonic()
            loop_dt = max(0.0, min(0.1, now - last_loop_ts))
            last_loop_ts = now

            if (now - last_busy_pub_ts) >= 0.05:
                self._set_busy(self._is_busy)
                last_busy_pub_ts = now

            recover_now = False
            ai_shot = None
            target_xyz = None
            align_req = None
            swing_deg = None
            with self._lock:
                if self._pending_recover_home:
                    self._pending_recover_home = False
                    recover_now = True
                elif self._ai_shot_q:
                    pending = self._ai_shot_q.popleft()
                    if (legacy_allowed(self._legacy_ai_context, self._legacy_ai_state_ts, time.monotonic())
                            and pending.get("_legacy_context") == self._legacy_ai_context):
                        ai_shot = pending
                elif self._target_xyz_q:
                    target_xyz = self._target_xyz_q.popleft()
                elif self._align_q:
                    align_req = self._align_q.popleft()
                elif self._gesture_swing_q:
                    swing_deg = self._gesture_swing_q.popleft()

            if recover_now:
                current_jog_dir = self._stop_jog(current_jog_dir)
                try:
                    anchor_pose = self.execute_recover_home(anchor_pose)
                    ref_rz = (
                        float(self._aligned_robot_rz_deg)
                        if self._aligned_robot_rz_deg is not None
                        else self._get_actual_facing_rz()
                    )
                    if self._aligned_robot_rz_deg is None:
                        self._aligned_game_aim_deg = None
                except Exception as exc:
                    self.get_logger().error(f"Recover home error: {exc}")
                    self._publish_status("ERROR", f"홈 복귀 오류: {exc}")
                with self._lock:
                    self._gesture_swing_q.clear()
                    prev_rz_val = self._latest_rz["val"]
                    self._latest_rz["dirty"] = False
                continue

            if ai_shot is not None:
                current_jog_dir = self._stop_jog(current_jog_dir)
                try:
                    if not self.dry_run and self.dsr is not None:
                        self.dsr.mwait()
                    self.execute_ai_shot(ai_shot)
                except Exception as exc:
                    self.get_logger().error(f"AI shot execution error: {exc}")
                    self._publish_status("ERROR", f"AI 타격 오류: {exc}")
                with self._lock:
                    prev_rz_val = self._latest_rz["val"]
                    self._latest_rz["dirty"] = False
                continue

            if target_xyz is not None:
                current_jog_dir = self._stop_jog(current_jog_dir)
                try:
                    if not self.dry_run and self.dsr is not None:
                        self.dsr.mwait()
                    anchor_pose = self.execute_target_xyz(target_xyz)
                    ref_rz = self._get_actual_facing_rz()
                except Exception as exc:
                    self.get_logger().error(f"Target XYZ move error: {exc}")
                    self._publish_status("ERROR", f"목표 좌표 이동 오류: {exc}")
                with self._lock:
                    self._gesture_swing_q.clear()
                    prev_rz_val = self._latest_rz["val"]
                    self._latest_rz["dirty"] = False
                continue

            if align_req is not None:
                current_jog_dir = self._stop_jog(current_jog_dir)
                try:
                    if not self.dry_run and self.dsr is not None:
                        self.dsr.mwait()
                    if align_req.get("action") == "TERRAIN_SCAN":
                        new_anchor = self.execute_terrain_scan_pose()
                        if new_anchor is not None:
                            anchor_pose = new_anchor
                            ref_rz = self._get_actual_facing_rz()
                    else:
                        new_anchor = self.execute_align_to_ball(
                            align_req.get("aim_deg", 0.0),
                            ball_xy_override=align_req.get("ball_xy"),
                            surface_z_override=align_req.get("surface_z_mm"),
                        )
                        if new_anchor is not None:
                            anchor_pose = new_anchor
                            ref_rz = float(
                                self._aligned_robot_rz_deg
                                if self._aligned_robot_rz_deg is not None
                                else self._get_actual_facing_rz()
                            )
                except Exception as exc:
                    self.get_logger().error(f"Align execution error: {exc}")
                    self._publish_status("ERROR", f"공 뒤 정렬 오류: {exc}")
                continue

            if swing_deg is not None:
                current_jog_dir = self._stop_jog(current_jog_dir)
                try:
                    if not self.dry_run and self.dsr is not None:
                        self.dsr.mwait()
                    anchor_pose = self._run_human_swing(anchor_pose, swing_deg)
                    self._aligned_robot_rz_deg = None
                    self._aligned_game_aim_deg = None
                    ref_rz = self._get_actual_facing_rz()
                except Exception as exc:
                    self.get_logger().error(f"Human swing execution error: {exc}")
                    self._publish_status("ERROR", f"제스처 스윙 오류: {exc}")
                with self._lock:
                    self._gesture_swing_q.clear()
                    prev_rz_val = self._latest_rz["val"]
                    self._latest_rz["dirty"] = False
                continue

            with self._lock:
                p_type = self._current_player_type
                rz_val = self._latest_rz["val"]
                last_recv = self._latest_rz["last_recv"]
                dirty = self._latest_rz["dirty"]
                self._latest_rz["dirty"] = False

            if p_type == "AI_BOT":
                current_jog_dir = self._stop_jog(current_jog_dir)
                time.sleep(0.02)
                continue

            if last_recv > 0.0 and (now - last_recv) > CMD_TIMEOUT_SEC:
                if current_jog_dir != 0:
                    current_jog_dir = self._stop_jog(current_jog_dir)
                time.sleep(0.01)
                continue

            cached_yaw: Optional[float] = None
            if dirty:
                diff = rz_val - prev_rz_val
                prev_rz_val = rz_val
                desired_dir = 1 if diff > 0.05 else (-1 if diff < -0.05 else 0)
                cached_yaw = self._get_actual_facing_rz()
                cur_d_yaw = _wrap_deg(cached_yaw - ref_rz)
                # desired_dir == -1(LEFT) -> 베이스 XY CCW(+cur_d_yaw), +1(RIGHT) -> CW(-cur_d_yaw)
                if desired_dir == -1 and cur_d_yaw >= self.rz_limit_deg:
                    desired_dir = 0
                elif desired_dir == 1 and cur_d_yaw <= -self.rz_limit_deg:
                    desired_dir = 0

                if desired_dir != 0:
                    ok_rz, reason_rz = self._check_singularity_and_workspace()
                    if not ok_rz:
                        self._publish_singularity_alert(f"Rz 회전 차단: {reason_rz}")
                        current_jog_dir = self._stop_jog(current_jog_dir)
                        self._recover_controller_state()
                        time.sleep(0.01)
                        continue

                if desired_dir != current_jog_dir:
                    if desired_dir == 0:
                        current_jog_dir = self._stop_jog(current_jog_dir)
                    else:
                        if not self._ensure_gateball_tcp():
                            current_jog_dir = self._stop_jog(current_jog_dir)
                            time.sleep(0.01)
                            continue
                        if not self.dry_run and self.dsr is not None:
                            speed = JOG_SPEED_PCT * desired_dir
                            self.dsr.jog(self.dsr.JOG_AXIS_TASK_RZ, self.dsr.DR_BASE, speed)
                        current_jog_dir = desired_dir

            elif current_jog_dir != 0:
                ok_rz, reason_rz = self._check_singularity_and_workspace()
                cached_yaw = self._get_actual_facing_rz()
                cur_d_yaw = _wrap_deg(cached_yaw - ref_rz)
                if (
                    (not ok_rz)
                    or (current_jog_dir == -1 and cur_d_yaw >= self.rz_limit_deg)
                    or (current_jog_dir == 1 and cur_d_yaw <= -self.rz_limit_deg)
                ):
                    if not ok_rz:
                        self._publish_singularity_alert(f"Rz 회전 중 정지: {reason_rz}")
                        self._recover_controller_state()
                    current_jog_dir = self._stop_jog(current_jog_dir)

            if current_jog_dir != 0 and (self.dry_run or self.dsr is None):
                self._sim_rz_deg = float(self._sim_rz_deg + current_jog_dir * 20.0 * loop_dt)
                cached_yaw = self._get_actual_facing_rz()
                d_sim = _wrap_deg(cached_yaw - ref_rz)
                if abs(d_sim) > self.rz_limit_deg:
                    self._sim_rz_deg = float(self._sim_rz_deg - math.copysign(abs(d_sim) - self.rz_limit_deg, current_jog_dir))
                    cached_yaw = None

            poll_interval = 0.04 if (current_jog_dir != 0 or self._aligned_robot_rz_deg is not None) else 0.40
            if (now - last_rz_pub_ts) >= poll_interval:
                try:
                    cur_yaw = cached_yaw if cached_yaw is not None else self._get_actual_facing_rz()
                    if abs(_wrap_deg(cur_yaw - last_pub_rz)) >= 0.05 or (now - last_rz_pub_ts) >= 0.25:
                        self._publish_rz_feedback(cur_yaw, jogging=(current_jog_dir != 0))
                        last_pub_rz = cur_yaw
                    last_rz_pub_ts = now
                except Exception:
                    pass

            time.sleep(0.01)

        self._stop_jog(current_jog_dir)

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._db is not None:
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None


def main(args=None) -> None:
    rclpy.init(args=args)
    calib = _load_robot_calibration()
    node = MotionControlNode(dsr_module=None, dry_run=None, calib=calib)

    robot_id = str(calib.get("robot_id", "dsr01"))
    robot_model = str(calib.get("robot_model", "m0609"))
    dsr_node = None

    if not node.requested_dry_run:
        if DR_init is None:
            msg = "DR_init 모듈을 찾을 수 없어 dry_run 모드로 동작합니다."
            node.get_logger().error(msg)
            node._publish_status("ERROR", msg)
        else:
            try:
                DR_init.__dsr__id = robot_id
                DR_init.__dsr__model = robot_model
                dsr_node = rclpy.create_node("dsr_control_node", namespace=robot_id)
                DR_init.__dsr__node = dsr_node
                import DSR_ROBOT2 as dsr_mod  # noqa: N813

                node.attach_dsr(dsr_mod)
            except Exception as exc:
                msg = f"DSR_ROBOT2 초기화 실패 ({exc}) — dry_run 모드로 동작합니다."
                node.get_logger().error(msg)
                node._publish_status("ERROR", msg)
                if dsr_node is not None:
                    try:
                        dsr_node.destroy_node()
                    except Exception:
                        pass
                    dsr_node = None

    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    spin_thread = threading.Thread(target=executor.spin, daemon=True)
    spin_thread.start()

    try:
        node.motion_loop()
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        executor.shutdown()
        node.destroy_node()
        if dsr_node is not None:
            try:
                dsr_node.destroy_node()
            except Exception:
                pass
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
