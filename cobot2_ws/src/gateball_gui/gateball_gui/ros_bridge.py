"""QThread 기반 ROS 2 Spin & PyQt Signal 브리지."""

from __future__ import annotations

import json
import threading
import time
import uuid
from typing import Any, Dict, Optional, Tuple

import rclpy
from geometry_msgs.msg import Point
from PyQt5.QtCore import QThread, pyqtSignal
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image
from std_msgs.msg import Bool, Float32, String

from gateball_msgs.msg import AgentStatus, FieldScan, GameState, ShotCommand
from gateball_msgs.srv import AskAgent


class RosBridgeThread(QThread):
    """ROS 2 토픽/서비스를 PyQt 시그널로 연결하는 백그라운드 스레드."""

    agent_status_received = pyqtSignal(str, str, str, str)
    agent_reply_received = pyqtSignal(bool, str, str)
    ui_command_received = pyqtSignal(dict)
    game_state_received = pyqtSignal(dict)
    game_event_received = pyqtSignal(dict)
    field_scan_received = pyqtSignal(dict)
    shot_command_received = pyqtSignal(str, str, float, float)  # sender, player_id, aim_deg, power_percent
    robot_status_received = pyqtSignal(str, str)  # state, message
    robot_aim_received = pyqtSignal(float, float, bool, bool)  # rz_deg, aim_deg, jogging, aligned
    gesture_warning_received = pyqtSignal(str)
    singularity_alert_received = pyqtSignal(str)
    robot_busy_received = pyqtSignal(bool)
    ros_error = pyqtSignal(str)

    def __init__(self, parent=None, depth_callback=None, cam_info_callback=None) -> None:
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._depth_callback = depth_callback
        self._cam_info_callback = cam_info_callback
        self._node: Node | None = None
        self._executor: SingleThreadedExecutor | None = None
        self._depth_node: Node | None = None
        self._depth_executor: SingleThreadedExecutor | None = None
        self._depth_thread: threading.Thread | None = None
        self._ask_client = None
        self._cmd_pub = None
        self._shot_pub = None
        self._event_pub = None
        self._state_pub = None
        self._scan_pub = None
        self._gesture_rz_pub = None
        self._gesture_swing_pub = None
        self._align_pub = None
        self._recover_pub = None

    def run(self) -> None:
        if not rclpy.ok():
            rclpy.init()

        self._node = rclpy.create_node("gateball_gui_node")
        self._executor = SingleThreadedExecutor()
        self._executor.add_node(self._node)

        self._ask_client = self._node.create_client(AskAgent, "/agent/ask")
        self._cmd_pub = self._node.create_publisher(String, "/agent/command", 10)
        self._shot_pub = self._node.create_publisher(ShotCommand, "/hri/shot_command", 10)
        self._event_pub = self._node.create_publisher(String, "/game/event", 10)
        self._state_pub = self._node.create_publisher(GameState, "/game/state", 10)
        self._scan_pub = self._node.create_publisher(FieldScan, "/vision/field_scan", 10)
        self._gesture_rz_pub = self._node.create_publisher(Float32, "/gesture_rz", 10)
        self._gesture_swing_pub = self._node.create_publisher(Float32, "/gesture_swing", 10)
        self._align_pub = self._node.create_publisher(String, "/robot/align_request", 10)
        self._recover_pub = self._node.create_publisher(Bool, "/recover_home", 10)

        self._node.create_subscription(
            AgentStatus,
            "/agent/status",
            self._on_agent_status,
            10,
        )
        self._node.create_subscription(
            String,
            "/agent/ui_command",
            self._on_ui_command,
            10,
        )
        self._node.create_subscription(
            GameState,
            "/game/state",
            self._on_game_state,
            10,
        )
        self._node.create_subscription(
            String,
            "/game/event",
            self._on_game_event,
            10,
        )
        self._node.create_subscription(
            FieldScan,
            "/vision/field_scan",
            self._on_field_scan,
            10,
        )
        self._node.create_subscription(
            ShotCommand,
            "/hri/shot_command",
            self._on_shot_command,
            10,
        )
        self._node.create_subscription(
            String,
            "/robot/status",
            self._on_robot_status,
            10,
        )
        self._node.create_subscription(
            String,
            "/robot/aim_feedback",
            self._on_robot_aim_feedback,
            10,
        )
        self._node.create_subscription(
            String,
            "/gesture_warning",
            self._on_gesture_warning,
            10,
        )
        self._node.create_subscription(
            String,
            "/singularity_alert",
            self._on_singularity_alert,
            10,
        )
        self._node.create_subscription(
            Bool,
            "/robot_busy",
            self._on_robot_busy,
            10,
        )
        if self._depth_callback is not None or self._cam_info_callback is not None:
            self._start_depth_thread()

        try:
            while not self._stop_event.is_set() and rclpy.ok():
                self._executor.spin_once(timeout_sec=0.01)
        finally:
            if self._depth_thread is not None:
                self._depth_thread.join(timeout=1.5)
                self._depth_thread = None
            if self._executor is not None and self._node is not None:
                self._executor.remove_node(self._node)
            if self._node is not None:
                self._node.destroy_node()

    def _start_depth_thread(self) -> None:
        """무거운 RealSense Depth 이미지 회전·EMA 콜백이 제어/조준 토픽 수신을 막지 않도록 전용 스레드로 분리."""
        self._depth_node = rclpy.create_node("gateball_gui_depth_node")
        self._depth_executor = SingleThreadedExecutor()
        self._depth_executor.add_node(self._depth_node)
        if self._depth_callback is not None:
            for d_topic in (
                "/camera/camera/depth/image_rect_raw",
                "/camera/depth/image_rect_raw",
                "/camera/camera/aligned_depth_to_color/image_raw",
                "/camera/aligned_depth_to_color/image_raw",
                "/camera/camera/depth/image_raw",
                "/camera/depth/image_raw",
            ):
                self._depth_node.create_subscription(
                    Image,
                    d_topic,
                    lambda msg, t=d_topic: self._depth_callback(msg, t),
                    qos_profile_sensor_data,
                )
        if self._cam_info_callback is not None:
            for info_topic in (
                "/camera/camera/depth/camera_info",
                "/camera/depth/camera_info",
                "/camera/camera/aligned_depth_to_color/camera_info",
                "/camera/aligned_depth_to_color/camera_info",
            ):
                prefix = info_topic.rsplit("/", 1)[0]
                self._depth_node.create_subscription(
                    CameraInfo,
                    info_topic,
                    lambda msg, p=prefix: self._cam_info_callback(msg, p),
                    qos_profile_sensor_data,
                )

        def _spin_depth() -> None:
            try:
                while not self._stop_event.is_set() and rclpy.ok():
                    self._depth_executor.spin_once(timeout_sec=0.03)
            finally:
                if self._depth_executor is not None and self._depth_node is not None:
                    try:
                        self._depth_executor.remove_node(self._depth_node)
                    except Exception:
                        pass
                if self._depth_node is not None:
                    try:
                        self._depth_node.destroy_node()
                    except Exception:
                        pass

        self._depth_thread = threading.Thread(target=_spin_depth, daemon=True, name="ros_depth_spin")
        self._depth_thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _on_agent_status(self, msg: AgentStatus) -> None:
        self.agent_status_received.emit(msg.state, msg.source, msg.text, msg.game_id)

    def _on_ui_command(self, msg: String) -> None:
        try:
            data = json.loads(msg.data or "{}")
            if isinstance(data, dict):
                self.ui_command_received.emit(data)
        except Exception:
            pass

    def _on_shot_command(self, msg: ShotCommand) -> None:
        self.shot_command_received.emit(
            str(msg.sender or ""),
            str(msg.player_id or ""),
            float(msg.aim_deg),
            float(msg.power_percent),
        )

    def _on_robot_status(self, msg: String) -> None:
        try:
            data = json.loads(msg.data or "{}")
            self.robot_status_received.emit(
                str(data.get("state", "IDLE")),
                str(data.get("message", "")),
            )
        except Exception:
            pass

    def _on_robot_aim_feedback(self, msg: String) -> None:
        try:
            data = json.loads(msg.data or "{}")
            self.robot_aim_received.emit(
                float(data.get("rz_deg", 0.0)),
                float(data.get("aim_deg", 0.0)),
                bool(data.get("jogging", False)),
                bool(data.get("aligned", False)),
            )
        except Exception:
            pass

    def _on_gesture_warning(self, msg: String) -> None:
        text = str(msg.data or "").strip()
        if text:
            self.gesture_warning_received.emit(text)

    def _on_singularity_alert(self, msg: String) -> None:
        self.singularity_alert_received.emit(str(msg.data or "").strip())

    def _on_robot_busy(self, msg: Bool) -> None:
        self.robot_busy_received.emit(bool(msg.data))

    def _on_game_event(self, msg: String) -> None:
        try:
            data = json.loads(msg.data or "{}")
            if isinstance(data, dict):
                self.game_event_received.emit(data)
        except Exception:
            pass

    def _on_game_state(self, msg: GameState) -> None:
        payload: Dict[str, Any] = {
            "game_id": msg.game_id,
            "game_mode": msg.game_mode,
            "status": msg.status,
            "turn_number": msg.turn_number,
            "current_player_id": msg.current_player_id,
            "current_player_type": msg.current_player_type,
            "red_score": msg.red_score,
            "white_score": msg.white_score,
            "red_gate_progress": msg.red_gate_progress,
            "white_gate_progress": msg.white_gate_progress,
            "difficulty": getattr(msg, "difficulty", "") or "NORMAL",
        }
        self.game_state_received.emit(payload)

    def _on_field_scan(self, msg: FieldScan) -> None:
        balls = []
        for idx, ball_id in enumerate(msg.ball_ids):
            pos = msg.ball_positions[idx] if idx < len(msg.ball_positions) else None
            balls.append(
                {
                    "ball_id": ball_id,
                    "color": msg.ball_colors[idx] if idx < len(msg.ball_colors) else "",
                    "x": pos.x if pos else 0.0,
                    "y": pos.y if pos else 0.0,
                    "z": pos.z if pos else 0.0,
                    "in_bounds": msg.balls_in_bounds[idx] if idx < len(msg.balls_in_bounds) else True,
                }
            )
        gates = []
        for idx, gate_num in enumerate(msg.gate_numbers):
            pos = msg.gate_positions[idx] if idx < len(msg.gate_positions) else None
            gates.append(
                {
                    "gate_number": gate_num,
                    "x": pos.x if pos else 0.0,
                    "y": pos.y if pos else 0.0,
                    "angle_deg": msg.gate_angles_deg[idx] if idx < len(msg.gate_angles_deg) else 0.0,
                }
            )
        self.field_scan_received.emit({"game_id": msg.game_id, "balls": balls, "gates": gates})

    def ask_agent(self, user_text: str, game_id: str = "", source: str = "TEXT") -> None:
        """비동기로 /agent/ask 서비스를 호출합니다."""
        if self._ask_client is None:
            if source.startswith("VOICE:"):
                self.send_agent_command("BARGE_END:" + source[6:])
            self.ros_error.emit("ROS 브리지가 아직 초기화되지 않았습니다.")
            return
        if not self._ask_client.service_is_ready():
            if not self._ask_client.wait_for_service(timeout_sec=0.5):
                if source.startswith("VOICE:"):
                    self.send_agent_command("BARGE_END:" + source[6:])
                self.ros_error.emit("/agent/ask 서비스(gateball_agent)가 실행 중이 아닙니다.")
                return

        req = AskAgent.Request()
        req.user_text = user_text
        req.game_id = game_id
        req.source = source

        try:
            future = self._ask_client.call_async(req)
        except Exception as exc:
            if source.startswith("VOICE:"):
                self.send_agent_command("BARGE_END:" + source[6:])
            self.ros_error.emit(str(exc))
            return

        def _done(fut) -> None:
            if source.startswith("VOICE:"):
                try:
                    fut.result()
                except Exception:
                    self.send_agent_command("BARGE_END:" + source[6:])
            self._on_ask_done(fut)

        future.add_done_callback(_done)

    def _on_ask_done(self, future) -> None:
        try:
            res = future.result()
            self.agent_reply_received.emit(res.success, res.reply_text, res.error_reason)
        except Exception as exc:
            self.agent_reply_received.emit(False, "", str(exc))

    def send_agent_command(self, command: str) -> None:
        if self._cmd_pub is not None:
            msg = String()
            msg.data = command
            self._cmd_pub.publish(msg)

    def send_shot_command(self, player_id: str, aim_deg: float, power_percent: float) -> None:
        if self._shot_pub is not None:
            msg = ShotCommand()
            msg.sender = "MANUAL_GUI"
            msg.player_id = player_id
            msg.aim_deg = float(aim_deg)
            msg.power_percent = float(power_percent)
            msg.timestamp = time.time()
            self._shot_pub.publish(msg)

    def publish_game_event(
        self,
        event_type: str,
        game_id: str = "",
        player_id: str = "player_1",
        score_points: int = 0,
        message: str = "",
        event_id: str = "",
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        if self._event_pub is None or not rclpy.ok():
            return
        payload: Dict[str, Any] = {
            "event_id": event_id or f"{event_type.lower()}_{uuid.uuid4().hex[:8]}",
            "type": event_type,
            "game_id": game_id,
            "player_id": player_id,
            "score_points": int(score_points),
            "message": message,
        }
        if extra:
            payload.update(extra)
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self._event_pub.publish(msg)

    def publish_game_state(
        self,
        game_id: str,
        status: str,
        turn_number: int,
        white_score: int,
        white_gate_progress: int,
        current_player_id: str = "player_1",
        current_player_type: str = "HUMAN",
        game_mode: str = "PRACTICE",
        red_score: int = 0,
        red_gate_progress: int = 1,
        difficulty: str = "NORMAL",
    ) -> None:
        if self._state_pub is None or not rclpy.ok():
            return
        msg = GameState()
        msg.game_id = game_id
        msg.game_mode = game_mode
        msg.status = status
        msg.turn_number = int(turn_number)
        msg.current_player_id = current_player_id
        msg.current_player_type = current_player_type
        msg.red_score = int(red_score)
        msg.white_score = int(white_score)
        msg.red_gate_progress = int(red_gate_progress)
        msg.white_gate_progress = int(white_gate_progress)
        msg.difficulty = str(difficulty or "NORMAL")
        self._state_pub.publish(msg)

    def publish_field_scan(
        self,
        game_id: str,
        ball_xy_mm: Optional[Tuple[float, float]],
        ball_found: bool,
        gates_pose_mm: Dict[int, Tuple[float, float, float]],
        pole_xy_mm: Tuple[float, float] = (0.0, 0.0),
        scan_trigger: str = "TIMER",
        ball_surface_z_mm: float = 0.0,
        balls: Optional[list] = None,
    ) -> None:
        if self._scan_pub is None or self._node is None or not rclpy.ok():
            return
        msg = FieldScan()
        msg.header.stamp = self._node.get_clock().now().to_msg()
        msg.header.frame_id = "arena_mm"
        msg.game_id = game_id
        msg.scan_trigger = scan_trigger

        if balls is not None:
            for item in balls:
                if not item.get("found", True):
                    continue
                xy = item.get("xy")
                if xy is None:
                    continue
                bx, by = float(xy[0]), float(xy[1])
                bz = float(item.get("z", 0.0))
                msg.ball_ids.append(str(item.get("ball_id", "b_white")))
                msg.ball_colors.append(str(item.get("color", "WHITE")).upper())
                msg.ball_positions.append(Point(x=bx, y=by, z=bz))
                in_bounds = abs(bx) <= 225.0 and abs(by) <= 225.0
                msg.balls_in_bounds.append(bool(in_bounds))
        elif ball_found and ball_xy_mm is not None:
            msg.ball_ids = ["b_white"]
            msg.ball_colors = ["WHITE"]
            msg.ball_positions = [
                Point(x=float(ball_xy_mm[0]), y=float(ball_xy_mm[1]), z=float(ball_surface_z_mm))
            ]
            in_bounds = abs(ball_xy_mm[0]) <= 225.0 and abs(ball_xy_mm[1]) <= 225.0
            msg.balls_in_bounds = [bool(in_bounds)]

        gate_nums = sorted(gates_pose_mm.keys())
        msg.gate_numbers = [int(g) for g in gate_nums]
        msg.gate_positions = [
            Point(x=float(gates_pose_mm[g][0]), y=float(gates_pose_mm[g][1]), z=0.0)
            for g in gate_nums
        ]
        msg.gate_angles_deg = [float(gates_pose_mm[g][2]) for g in gate_nums]
        self._scan_pub.publish(msg)

    def publish_gesture_rz(self, angle_deg: float) -> None:
        if self._gesture_rz_pub is not None and rclpy.ok():
            msg = Float32()
            msg.data = float(angle_deg)
            self._gesture_rz_pub.publish(msg)

    def publish_gesture_swing(self, swing_deg: float) -> None:
        if self._gesture_swing_pub is not None and rclpy.ok():
            msg = Float32()
            msg.data = float(swing_deg)
            self._gesture_swing_pub.publish(msg)

    def publish_align_request(
        self,
        aim_deg: float = 0.0,
        ball_xy_mm: Optional[Tuple[float, float]] = None,
        surface_z_mm: float = 0.0,
    ) -> None:
        if self._align_pub is not None and rclpy.ok():
            payload: Dict[str, Any] = {"action": "ALIGN", "aim_deg": float(aim_deg)}
            if ball_xy_mm is not None:
                payload["ball_xy_mm"] = [float(ball_xy_mm[0]), float(ball_xy_mm[1])]
                payload["surface_z_mm"] = float(surface_z_mm)
            msg = String()
            msg.data = json.dumps(payload, ensure_ascii=False)
            self._align_pub.publish(msg)

    def has_align_subscriber(self) -> bool:
        if self._align_pub is None or not rclpy.ok():
            return False
        try:
            return int(self._align_pub.get_subscription_count()) > 0
        except Exception:
            return False

    def has_shot_subscriber(self) -> bool:
        if self._shot_pub is None or not rclpy.ok():
            return False
        try:
            return int(self._shot_pub.get_subscription_count()) > 0
        except Exception:
            return False

    def publish_terrain_scan_pose_request(self) -> None:
        if self._align_pub is not None and rclpy.ok():
            msg = String()
            msg.data = json.dumps({"action": "TERRAIN_SCAN"}, ensure_ascii=False)
            self._align_pub.publish(msg)

    def publish_recover_home(self) -> None:
        if self._recover_pub is not None and rclpy.ok():
            msg = Bool()
            msg.data = True
            self._recover_pub.publish(msg)
