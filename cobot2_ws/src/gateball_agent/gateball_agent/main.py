"""ROKEY 음성 비서 & 중계 ROS 2 노드 (LLM 서빙 + /game/event + TTS)."""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from typing import Any, Dict, Optional

import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

from gateball_msgs.msg import AgentStatus
from gateball_msgs.srv import AskAgent

from gateball_agent.agent import RokeyAgent
from gateball_agent.event_manager import BriefingTask, EventBriefingManager
from gateball_agent.tts import TTSManager


class GateballAgentNode(Node):
    """GUI 음성과 텍스트 입력을 통합 서빙하고 경기 이벤트를 중계하는 ROS 2 노드."""

    def __init__(self) -> None:
        super().__init__("gateball_agent_node")

        self.declare_parameter("model", "gpt-4o")
        self.declare_parameter("enable_tts", True)
        self.declare_parameter("tts_voice", "ko-KR-SunHiNeural")
        self.declare_parameter("tts_volume", -1)
        self.declare_parameter("idle_timeout_sec", 10.0)

        model = self.get_parameter("model").get_parameter_value().string_value
        self.enable_tts = self.get_parameter("enable_tts").get_parameter_value().bool_value
        tts_voice = self.get_parameter("tts_voice").get_parameter_value().string_value
        param_tts_vol = self.get_parameter("tts_volume").get_parameter_value().integer_value
        init_tts_vol = param_tts_vol if param_tts_vol >= 0 else self._load_saved_tts_volume(default=85)
        idle_timeout = self.get_parameter("idle_timeout_sec").get_parameter_value().double_value

        self.cb_group = ReentrantCallbackGroup()

        self.agent = RokeyAgent(
            model=model,
            idle_timeout_sec=idle_timeout,
            on_ui_command=self.publish_ui_command,
        )
        self.event_manager = EventBriefingManager()
        self.tts = TTSManager(voice=tts_voice, volume=init_tts_vol)

        self._speak_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._stop_event = threading.Event()
        self._seq_counter = 0
        self._seq_lock = threading.Lock()
        self._barge_lock = threading.RLock()
        self._barge_token = ""
        self._barge_until = 0.0
        self._active_cancel: Optional[threading.Event] = None
        self._ask_lock = threading.Lock()

        self.status_pub = self.create_publisher(AgentStatus, "/agent/status", 10)
        self.ui_cmd_pub = self.create_publisher(String, "/agent/ui_command", 10)

        self.ask_srv = self.create_service(
            AskAgent,
            "/agent/ask",
            self.handle_ask,
            callback_group=self.cb_group,
        )
        self.event_sub = self.create_subscription(
            String,
            "/game/event",
            self.handle_game_event,
            10,
            callback_group=self.cb_group,
        )
        self.command_sub = self.create_subscription(
            String,
            "/agent/command",
            self.handle_agent_command,
            10,
            callback_group=self.cb_group,
        )

        self._tts_worker = threading.Thread(target=self._run_tts_worker, daemon=True)
        self._tts_worker.start()

        self.publish_status("IDLE", "SYSTEM", "로키 AI 에이전트가 준비되었습니다.", "")
        self.get_logger().info(
            "GateballAgentNode initialized (/agent/ask, /game/event, /agent/status, /agent/ui_command)."
        )

    @staticmethod
    def _load_saved_tts_volume(default: int = 85) -> int:
        candidates = [
            "/home/ubuntu/gateball/gameqt/jsons/game_settings.json",
            os.path.join(os.getcwd(), "gameqt", "jsons", "game_settings.json"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if "tts_volume" in data:
                        return max(0, min(100, int(data["tts_volume"])))
                except Exception:
                    pass
        return default

    def publish_ui_command(self, action: str, payload: Optional[Dict[str, Any]] = None) -> None:
        if self._stop_event.is_set() or not rclpy.ok():
            return
        body: Dict[str, Any] = {"action": str(action or "").strip().upper()}
        if isinstance(payload, dict):
            body.update(payload)
        msg = String()
        msg.data = json.dumps(body, ensure_ascii=False)
        try:
            self.ui_cmd_pub.publish(msg)
        except Exception as exc:
            self.get_logger().warning(f"Failed to publish /agent/ui_command: {exc}")

    def publish_status(self, state: str, source: str, text: str, game_id: str = "") -> None:
        if self._stop_event.is_set() or not rclpy.ok():
            return
        msg = AgentStatus()
        msg.state = state
        msg.source = source
        msg.text = text
        msg.game_id = game_id
        try:
            self.status_pub.publish(msg)
        except Exception:
            pass

    def _enqueue_speech(self, priority: int, source: str, text: str, game_id: str = "") -> None:
        with self._seq_lock:
            self._seq_counter += 1
            seq = self._seq_counter
        self._speak_queue.put(
            BriefingTask(priority=priority, seq=seq, source=source, text=text, game_id=game_id)
        )

    def _drain_speech(self) -> None:
        while True:
            try:
                self._speak_queue.get_nowait()
                self._speak_queue.task_done()
            except queue.Empty:
                break

    def _barge_active(self) -> bool:
        """_barge_lock 내부에서 호출: 만료된 GUI Barge-in 세션을 안전하게 해제합니다."""
        if self._barge_token and time.monotonic() >= self._barge_until:
            self._drain_speech()
            self._barge_token = ""
        return bool(self._barge_token)

    def _cancel_current_speech(self) -> None:
        if self._active_cancel is not None:
            self._active_cancel.set()
        self._drain_speech()
        self.tts.stop()

    def _finish_barge(self, token: str) -> bool:
        with self._barge_lock:
            if token and token == self._barge_token:
                self._drain_speech()
                self._barge_token = ""
                return True
        return False

    def handle_ask(self, request: AskAgent.Request, response: AskAgent.Response) -> AskAgent.Response:
        source = request.source.strip()
        token = source[6:] if source.startswith("VOICE:") else ""
        if not self._ask_lock.acquire(blocking=False):
            self._finish_barge(token)
            response.success = False
            response.error_reason = "이전 질문을 처리 중입니다. 답변 후 다시 불러주세요."
            return response
        try:
            return self._handle_ask_impl(request, response, token)
        finally:
            self._finish_barge(token)
            self._ask_lock.release()

    def _handle_ask_impl(
        self,
        request: AskAgent.Request,
        response: AskAgent.Response,
        token: str,
    ) -> AskAgent.Response:
        user_text = request.user_text.strip()
        game_id = request.game_id.strip()
        source = "VOICE" if token else (request.source.strip() or "TEXT")
        if token:
            with self._barge_lock:
                if not self._barge_active() or token != self._barge_token:
                    response.success = False
                    response.error_reason = "음성 질문 세션이 만료되었습니다. 다시 불러주세요."
                    return response
                self._barge_until = time.monotonic() + 120.0

        self.get_logger().info(f"[/agent/ask] source={source} game_id={game_id!r} text={user_text!r}")
        self.publish_status("THINKING", source, f"질문 처리 중: {user_text}", game_id)

        try:
            reply = self.agent.ask(user_text, game_id=game_id)
            response.success = True
            response.reply_text = reply
            response.error_reason = ""
            # 사용자 질문 답변은 우선순위 1로 즉시 발화
            with self._barge_lock:
                if token:
                    if self._finish_barge(token):
                        self._enqueue_speech(priority=1, source="USER_REPLY", text=reply, game_id=game_id)
                elif not self._barge_active():
                    self._enqueue_speech(priority=1, source="USER_REPLY", text=reply, game_id=game_id)
        except Exception as exc:
            self.get_logger().error(f"RokeyAgent error: {exc}")
            response.success = False
            response.reply_text = ""
            response.error_reason = str(exc)
            self.publish_status("ERROR", "SYSTEM", f"에이전트 오류: {exc}", game_id)

        return response

    def handle_game_event(self, msg: String) -> None:
        task = self.event_manager.build_task(msg.data)
        if task is None:
            return
        self.get_logger().info(f"[/game/event] queued briefing: {task.text!r}")
        self._speak_queue.put(task)

    def handle_agent_command(self, msg: String) -> None:
        cmd = msg.data.strip().upper()
        self.get_logger().info(f"[/agent/command] {cmd}")
        if cmd.startswith("BARGE_IN:"):
            token = cmd[9:]
            if len(token) != 32 or any(c not in "0123456789ABCDEF" for c in token):
                return
            with self._barge_lock:
                self._barge_token = token
                self._barge_until = time.monotonic() + 25.0
                self._cancel_current_speech()
                self.publish_status("IDLE", "BARGE_ACK", token, "")
        elif cmd.startswith("BARGE_END:"):
            self._finish_barge(cmd[10:])
        elif cmd == "CANCEL_TTS":
            with self._barge_lock:
                self._cancel_current_speech()
                self.publish_status("IDLE", "SYSTEM", "음성 안내를 중단했습니다.", "")
        elif cmd == "RESET_MEMORY":
            self.agent.conversation.reset()
            self.publish_status("IDLE", "SYSTEM", "대화 문맥을 초기화했습니다.", "")
        elif cmd.startswith("TTS_VOLUME:"):
            try:
                vol = max(0, min(100, int(float(cmd.split(":", 1)[1].strip()))))
            except ValueError:
                return
            self.tts.set_volume(vol)
            self.get_logger().info(f"[/agent/command] TTS volume -> {vol}%")

    def _run_tts_worker(self) -> None:
        while not self._stop_event.is_set():
            task = None
            cancel = None
            with self._barge_lock:
                if self._barge_active():
                    self._drain_speech()
                else:
                    try:
                        task = self._speak_queue.get_nowait()
                    except queue.Empty:
                        pass
                if task is not None:
                    cancel = threading.Event()
                    self._active_cancel = cancel

            if task is None:
                self._stop_event.wait(0.05)
                continue

            if task.source == "__STOP__" or self._stop_event.is_set():
                self._speak_queue.task_done()
                break

            try:
                with self._barge_lock:
                    if cancel.is_set() or self._barge_active():
                        continue
                    self.publish_status("SPEAKING", task.source, task.text, task.game_id)
                if self.enable_tts:
                    self.tts.speak(task.text, cancel_event=cancel)
            except Exception as exc:
                self.get_logger().warning(f"TTS task failed: {type(exc).__name__}")
            finally:
                self._speak_queue.task_done()
                if task.source == "USER_REPLY" and not cancel.is_set():
                    self.agent.conversation.touch()
                with self._barge_lock:
                    if self._active_cancel is cancel:
                        self._active_cancel = None
                    if (
                        not self._barge_active()
                        and not self._stop_event.is_set()
                        and rclpy.ok()
                        and self._speak_queue.empty()
                    ):
                        self.publish_status("IDLE", task.source, task.text, task.game_id)

    def shutdown(self) -> None:
        self._stop_event.set()
        self.tts.stop()
        self._speak_queue.put(BriefingTask(priority=99, seq=999999, source="__STOP__", text=""))
        self._tts_worker.join(timeout=2.0)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = GateballAgentNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
