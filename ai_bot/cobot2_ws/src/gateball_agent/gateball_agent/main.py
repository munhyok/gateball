"""ROKEY 음성 비서 & 중계 ROS 2 노드 (LLM 서빙 + /game/event + TTS)."""

from __future__ import annotations

import queue
import threading
import json
import math
import time
from collections import OrderedDict

import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

from gateball_msgs.msg import AgentStatus, GameState
from gateball_msgs.srv import AskAgent

from gateball_agent.agent import RokeyAgent
from gateball_agent.event_manager import BriefingTask, EventBriefingManager
from gateball_agent.tts import TTSManager


# AI_SOLO_COMMENTARY_STEP8
PREVIEW_TTL_SEC = 12.0
PREVIEW_STATE_TTL_SEC = 2.5
PREVIEW_REASONS = {
    "direct_gate_crossing": "게이트를 지나 반대편까지 이동하는 경로입니다.",
    "prepare_gate_entry": "직접 통과가 어려워 진입 위치를 먼저 조정하는 경로입니다.",
    "goal_pole_preview": "골스틱 접촉을 예상하는 경로입니다.",
}


def _parse_preview(raw, now):
    try:
        if not isinstance(raw, str) or len(raw) > 4096:
            return None
        p = json.loads(raw)
        if not isinstance(p, dict) or p.get("kind") != "AI_SOLO_PREVIEW":
            return None
        gid, turn = p["game_id"], p["turn_number"]
        if not isinstance(gid, str) or not gid or len(gid) > 128:
            return None
        if type(turn) is not int or turn < 1 or p["player_id"] != "bot_m0609":
            return None
        reason = PREVIEW_REASONS.get(p["reason"])
        if not reason:
            return None
        vals = [p[k] for k in ("aim_deg", "power_percent", "timestamp")]
        if any(type(v) not in (float, int) or not math.isfinite(v) for v in vals):
            return None
        aim, power, stamp = vals
        if not (-360 <= aim <= 360 and 0 <= power <= 100 and -1 <= now-stamp <= PREVIEW_TTL_SEC):
            return None
        text = (f"{turn}번째 턴 전략 미리보기. {reason} "
                f"방향 {aim:.1f}도, 파워 {power:.1f}퍼센트입니다. "
                "실제 로봇 타격은 아직 검증하지 않았습니다.")
        return gid, turn, stamp + PREVIEW_TTL_SEC, text
    except (ValueError, TypeError, KeyError, OverflowError):
        return None


def _preview_state_key(msg):
    if (msg.game_mode == "AI_SOLO" and msg.status == "PLAYING"
            and msg.current_player_type == "AI_BOT" and msg.current_player_id == "bot_m0609"):
        return (str(msg.game_id), int(msg.turn_number))
    return None

class GateballAgentNode(Node):
    """GUI 음성과 텍스트 입력을 통합 서빙하고 경기 이벤트를 중계하는 ROS 2 노드."""

    def __init__(self) -> None:
        super().__init__("gateball_agent_node")

        self.declare_parameter("model", "gpt-4o")
        self.declare_parameter("enable_tts", True)
        self.declare_parameter("enable_strategy_preview", False)
        self.declare_parameter("tts_voice", "ko-KR-SunHiNeural")
        self.declare_parameter("idle_timeout_sec", 10.0)

        model = self.get_parameter("model").get_parameter_value().string_value
        self.enable_tts = self.get_parameter("enable_tts").get_parameter_value().bool_value
        tts_voice = self.get_parameter("tts_voice").get_parameter_value().string_value
        idle_timeout = self.get_parameter("idle_timeout_sec").get_parameter_value().double_value

        self.cb_group = ReentrantCallbackGroup()

        self.agent = RokeyAgent(model=model, idle_timeout_sec=idle_timeout)
        self.event_manager = EventBriefingManager()
        self.tts = TTSManager(voice=tts_voice)

        self._speak_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._stop_event = threading.Event()
        self._seq_counter = 0
        self._seq_lock = threading.Lock()
        self._barge_lock = threading.RLock()  # AI_SOLO_BARGE_IN_STEP16
        self._barge_token = ""
        self._barge_until = 0.0
        self._active_cancel = None
        self._ask_lock = threading.Lock()

        self.status_pub = self.create_publisher(AgentStatus, "/agent/status", 10)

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

        self._preview_lock = threading.Lock()
        self._preview_state = (None, 0.0)
        self._preview_seen = OrderedDict()
        if self.get_parameter("enable_strategy_preview").get_parameter_value().bool_value:
            # Require isolated test status and state. Never subscribe to shot commands.
            self.preview_state_sub = self.create_subscription(
                GameState, "/game/state", self._on_preview_state, 10)
            if (self.preview_state_sub.topic_name != "/self_test/game/state"
                    or self.status_pub.topic_name != "/self_test/agent/status"):
                self.destroy_subscription(self.preview_state_sub)
                self.get_logger().error("Preview commentary requires isolated test state/status remaps; disabled")
            else:
                self.preview_sub = self.create_subscription(
                    String, "/self_test/strategy_commentary", self._on_strategy_preview, 10)

        self._tts_worker = threading.Thread(target=self._run_tts_worker, daemon=True)
        self._tts_worker.start()

        self.publish_status("IDLE", "SYSTEM", "로키 AI 에이전트가 준비되었습니다.", "")
        self.get_logger().info("GateballAgentNode initialized (/agent/ask, /game/event, /agent/status).")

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

    def _drain_speech(self):
        while True:
            try:
                self._speak_queue.get_nowait()
                self._speak_queue.task_done()
            except queue.Empty:
                break

    def _barge_active(self):
        # Called under _barge_lock; expire a lost GUI session safely.
        if self._barge_token and time.monotonic() >= self._barge_until:
            self._drain_speech()
            self._barge_token = ""
        return bool(self._barge_token)

    def _cancel_current_speech(self):
        if self._active_cancel is not None:
            self._active_cancel.set()
        self._drain_speech()
        self.tts.stop()

    def _finish_barge(self, token):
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

    def _handle_ask_impl(self, request, response, token):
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
            if len(token) != 32 or any(c not in "0123456789ABCDEF" for c in token): return
            with self._barge_lock:
                self._barge_token = token
                self._barge_until = time.monotonic() + 90.0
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

    def _on_preview_state(self, msg):
        with self._preview_lock:
            self._preview_state = (_preview_state_key(msg), time.monotonic())

    def _preview_is_current(self, key, expires_at):
        current, received = self._preview_state
        return (current == key and 0 <= time.monotonic()-received <= PREVIEW_STATE_TTL_SEC
                and time.time() <= expires_at and not self._stop_event.is_set())

    def _on_strategy_preview(self, msg):
        parsed = _parse_preview(msg.data, time.time())
        if parsed is None:
            return
        gid, turn, expires, text = parsed
        key = (gid, turn)
        with self._preview_lock:
            if key in self._preview_seen or not self._preview_is_current(key, expires):
                return
            # Preview explanations are low priority; don't create a large backlog.
            if self._speak_queue.qsize() >= 8:
                return
            self._preview_seen[key] = None
            if len(self._preview_seen) > 512:
                self._preview_seen.popitem(last=False)
            with self._seq_lock:
                self._seq_counter += 1
                seq = self._seq_counter
            self._speak_queue.put(BriefingTask(priority=7, seq=seq,
                source="STRATEGY_PREVIEW", text=text, game_id=gid,
                turn_number=turn, expires_at=expires))

    def _run_tts_worker(self) -> None:
        while not self._stop_event.is_set():
            task = None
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

            if task is None or task.source == "__STOP__" or self._stop_event.is_set():
                self._speak_queue.task_done()
                break

            if task.source == "STRATEGY_PREVIEW":
                with self._preview_lock:
                    current = self._preview_is_current((task.game_id, task.turn_number), task.expires_at)
                if not current:
                    self._speak_queue.task_done()
                    with self._barge_lock:
                        if self._active_cancel is cancel: self._active_cancel = None
                        if not self._barge_active() and not self._stop_event.is_set() and rclpy.ok() and self._speak_queue.empty():
                            self.publish_status("IDLE", "STRATEGY_PREVIEW", "", task.game_id)
                    continue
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
                with self._barge_lock:
                    if self._active_cancel is cancel: self._active_cancel = None
                    if not self._barge_active() and not self._stop_event.is_set() and rclpy.ok() and self._speak_queue.empty():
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
