#!/usr/bin/env python3
"""Unit tests for voice/chat START_GAME integration between gateball_agent and gateball_gui."""

import ast
import importlib.util
import json
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_PKG_ROOT = ROOT / "cobot2_ws" / "src" / "gateball_agent"
GUI_PKG_ROOT = ROOT / "cobot2_ws" / "src" / "gateball_gui"
for p in (str(AGENT_PKG_ROOT), str(GUI_PKG_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from gateball_agent.agent import RokeyAgent, _parse_start_game_request  # noqa: E402
from gateball_agent.tools import GateballToolRegistry  # noqa: E402


@contextmanager
def _ros_stub_modules():
    """Temporarily stub ROS 2 modules when running outside a sourced ROS environment."""
    if importlib.util.find_spec("rclpy") is not None and importlib.util.find_spec("gateball_msgs") is not None:
        yield
        return

    added = []

    def _ensure_mod(name: str, attrs: dict):
        if name in sys.modules:
            return sys.modules[name]
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod
        added.append(name)
        return mod

    class _DummyMsg:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    _ensure_mod("rclpy", {"ok": lambda: False, "init": lambda *a, **kw: None, "shutdown": lambda: None})
    _ensure_mod("rclpy.executors", {"SingleThreadedExecutor": object, "MultiThreadedExecutor": object})
    _ensure_mod("rclpy.callback_groups", {"ReentrantCallbackGroup": object})
    _ensure_mod("rclpy.node", {"Node": object})
    _ensure_mod("rclpy.qos", {"qos_profile_sensor_data": object})
    _ensure_mod("geometry_msgs", {})
    _ensure_mod("geometry_msgs.msg", {"Point": _DummyMsg})
    _ensure_mod("sensor_msgs", {})
    _ensure_mod("sensor_msgs.msg", {"CameraInfo": _DummyMsg, "Image": _DummyMsg})
    _ensure_mod("std_msgs", {})
    _ensure_mod("std_msgs.msg", {"Bool": _DummyMsg, "Float32": _DummyMsg, "String": _DummyMsg})
    _ensure_mod("gateball_msgs", {})
    _ensure_mod(
        "gateball_msgs.msg",
        {"AgentStatus": _DummyMsg, "FieldScan": _DummyMsg, "GameState": _DummyMsg, "ShotCommand": _DummyMsg},
    )
    _ensure_mod("gateball_msgs.srv", {"AskAgent": _DummyMsg})

    try:
        yield
    finally:
        for name in reversed(added):
            sys.modules.pop(name, None)


class VoiceStartGameTests(unittest.TestCase):
    def test_modified_files_parse_cleanly(self):
        targets = [
            AGENT_PKG_ROOT / "gateball_agent" / "main.py",
            AGENT_PKG_ROOT / "gateball_agent" / "agent.py",
            AGENT_PKG_ROOT / "gateball_agent" / "tools.py",
            GUI_PKG_ROOT / "gateball_gui" / "ros_bridge.py",
            GUI_PKG_ROOT / "gateball_gui" / "main_app.py",
            GUI_PKG_ROOT / "gateball_gui" / "pc_sim.py",
        ]
        for path in targets:
            source = path.read_text(encoding="utf-8")
            ast.parse(source, filename=str(path))

    def test_tool_registry_start_game_schema_and_dispatch(self):
        events = []
        reg = GateballToolRegistry(on_ui_command=lambda action, payload: events.append((action, payload)))

        schema_names = [s["function"]["name"] for s in reg.get_openai_schemas()]
        self.assertIn("start_game", schema_names)

        res_raw = reg.dispatch(
            "start_game",
            json.dumps(
                {
                    "mode": "vs",
                    "difficulty": "hard",
                    "first_turn": "ai",
                    "quick_start": True,
                }
            ),
        )
        res = json.loads(res_raw)
        self.assertTrue(res["ok"])
        self.assertTrue(res["dispatched"])
        self.assertEqual(res["game_mode"], "AI_VS_HUMAN")
        self.assertEqual(res["difficulty"], "HARD")
        self.assertEqual(res["first_turn"], "AI_BOT")
        self.assertTrue(res["quick_start"])
        self.assertEqual(
            events,
            [
                (
                    "START_GAME",
                    {
                        "game_mode": "AI_VS_HUMAN",
                        "difficulty": "HARD",
                        "first_turn": "AI_BOT",
                        "quick_start": True,
                    },
                )
            ],
        )

    def test_tool_registry_start_game_without_callback_returns_error(self):
        reg = GateballToolRegistry()
        res = json.loads(reg.start_game(mode="PRACTICE"))
        self.assertFalse(res["ok"])
        self.assertFalse(res["dispatched"])
        self.assertIn("on_ui_command", res["error"])

    def test_parse_start_game_request_and_fallback_reply(self):
        self.assertEqual(
            _parse_start_game_request("게임 시작해줘"),
            {"mode": "PRACTICE", "difficulty": "NORMAL", "first_turn": "HUMAN", "quick_start": False},
        )
        self.assertEqual(
            _parse_start_game_request("AI 대결 어려움 모드 AI 선공으로 바로 시작해"),
            {"mode": "AI_VS_HUMAN", "difficulty": "HARD", "first_turn": "AI_BOT", "quick_start": True},
        )
        self.assertEqual(
            _parse_start_game_request("AI 솔로 시뮬레이션 시작하자"),
            {"mode": "AI_SOLO", "difficulty": "NORMAL", "first_turn": "HUMAN", "quick_start": False},
        )
        self.assertIsNone(_parse_start_game_request("현재 게임 점수 알려줘"))
        self.assertIsNone(_parse_start_game_request("게임 규칙 설명해줘"))
        self.assertIsNone(_parse_start_game_request("로키 게임 시작 취소해"))

        dispatched = []
        agent = RokeyAgent(on_ui_command=lambda action, payload: dispatched.append((action, payload)))
        # Ensure offline fallback path is exercised deterministically even if OPENAI_API_KEY exists in env
        agent._client = None
        reply = agent.ask("연습 경기 바로 시작해줘")
        self.assertIn("혼자 연습 모드", reply)
        self.assertIn("빠른 시작", reply)
        self.assertEqual(len(dispatched), 1)
        self.assertEqual(dispatched[0][0], "START_GAME")
        self.assertEqual(dispatched[0][1]["game_mode"], "PRACTICE")
        self.assertTrue(dispatched[0][1]["quick_start"])

    def test_ros_bridge_on_ui_command_emits_signal(self):
        with _ros_stub_modules():
            from std_msgs.msg import String
            from gateball_gui.ros_bridge import RosBridgeThread

            bridge = RosBridgeThread()
            received = []
            bridge.ui_command_received.connect(received.append)

            bridge._on_ui_command(
                String(data=json.dumps({"action": "START_GAME", "game_mode": "AI_VS_HUMAN", "difficulty": "EASY"}))
            )
            bridge._on_ui_command(String(data="not-json"))
            bridge._on_ui_command(String(data=json.dumps(["not-a-dict"])))

            self.assertEqual(
                received,
                [{"action": "START_GAME", "game_mode": "AI_VS_HUMAN", "difficulty": "EASY"}],
            )

    def test_dispatch_voice_start_game_paths(self):
        with _ros_stub_modules():
            from gateball_gui.main_app import dispatch_voice_start_game

            class _FakeTimer:
                def __init__(self):
                    self.stopped = 0
                    self.started_ms = []

                def stop(self):
                    self.stopped += 1

                def start(self, ms):
                    self.started_ms.append(ms)

            class _FakeStack:
                def __init__(self, current):
                    self._current = current

                def currentWidget(self):
                    return self._current

            class _FakeDash:
                def __init__(self):
                    self.logs = []

                def append_log(self, src, msg):
                    self.logs.append((src, msg))

            class _FakeWindow:
                def __init__(self, in_play=False, turn_phase="AIMING", has_saved=True):
                    self._is_closing = False
                    self._is_transitioning = False
                    self.lobby_page = object()
                    self.setup_page = object()
                    self.play_page = object()
                    self.stack = _FakeStack(self.play_page if in_play else self.lobby_page)
                    self.turn_phase = turn_phase
                    self.game_mode = "PRACTICE"
                    self.ai_difficulty = "NORMAL"
                    self.ai_first_turn = "HUMAN"
                    self._saved_pts_backup = [(0, 0), (1, 0), (1, 1), (0, 1)] if has_saved else []
                    self.rokey_dashboard = _FakeDash()
                    self._bubble_reset_timer = _FakeTimer()
                    self.calls = []

                def _save_user_settings(self):
                    self.calls.append("save_settings")

                def enter_game_setup_page(self):
                    self.calls.append("enter_setup")
                    self.stack._current = self.setup_page

                def _quick_load_saved_and_start(self):
                    self.calls.append("quick_load")

                def _set_rokey_bubbles(self, mode, text, tag=""):
                    self.calls.append(("bubble", mode, text, tag))

            # 1) AI_VS_HUMAN with quick_start sets options without modal dialog and invokes quick_load
            win = _FakeWindow(in_play=False, has_saved=True)
            ok = dispatch_voice_start_game(win, mode="AI_VS_HUMAN", difficulty="HARD", first_turn="AI_BOT", quick_start=True)
            self.assertTrue(ok)
            self.assertEqual(win.game_mode, "AI_VS_HUMAN")
            self.assertEqual(win.ai_difficulty, "HARD")
            self.assertEqual(win.ai_first_turn, "AI_BOT")
            self.assertIn("save_settings", win.calls)
            self.assertIn("enter_setup", win.calls)
            self.assertIn("quick_load", win.calls)

            # 2) Already playing active match ignores start command safely
            playing_win = _FakeWindow(in_play=True, turn_phase="AIMING")
            self.assertFalse(dispatch_voice_start_game(playing_win, mode="PRACTICE"))
            self.assertEqual(playing_win.calls, [])

            # 3) Finished match (GAME_CLEAR) can start a new match via voice
            finished_win = _FakeWindow(in_play=True, turn_phase="GAME_CLEAR", has_saved=False)
            self.assertTrue(dispatch_voice_start_game(finished_win, mode="PRACTICE", quick_start=True))
            self.assertIn("enter_setup", finished_win.calls)
            self.assertNotIn("quick_load", finished_win.calls)


if __name__ == "__main__":
    unittest.main()
