#!/usr/bin/env python3
"""Unit tests for automatic voice follow-up when ROKEY replies with a question ('?')."""

import ast
import importlib.util
import os
import sys
import time
import types
import unittest
from contextlib import contextmanager
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QObject, QCoreApplication, pyqtSignal  # noqa: E402
from PyQt5.QtWidgets import QApplication, QWidget  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AGENT_PKG_ROOT = ROOT / "cobot2_ws" / "src" / "gateball_agent"
GUI_PKG_ROOT = ROOT / "cobot2_ws" / "src" / "gateball_gui"
for p in (str(AGENT_PKG_ROOT), str(GUI_PKG_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from gateball_agent.conversation import ConversationManager  # noqa: E402
from gateball_gui.voice_worker import VoiceWorker  # noqa: E402


@contextmanager
def _ros_stub_modules():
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
        pass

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


class VoiceFollowupTests(unittest.TestCase):
    def test_files_parse_cleanly(self):
        targets = [
            AGENT_PKG_ROOT / "gateball_agent" / "conversation.py",
            AGENT_PKG_ROOT / "gateball_agent" / "main.py",
            GUI_PKG_ROOT / "gateball_gui" / "voice_worker.py",
            GUI_PKG_ROOT / "gateball_gui" / "main_app.py",
        ]
        for path in targets:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_conversation_touch_extends_idle_window(self):
        cm = ConversationManager(max_turns=6, idle_timeout_sec=0.15)
        cm.append_turn("게임 시작해줘", "어떤 모드로 시작할까요?")
        time.sleep(0.08)
        cm.touch()
        time.sleep(0.09)  # 0.17s total since append, but only 0.09s since touch()
        msgs = cm.get_messages()
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[1]["content"], "어떤 모드로 시작할까요?")

    def test_should_listen_followup_helper(self):
        with _ros_stub_modules():
            from gateball_gui.main_app import should_listen_followup

            self.assertTrue(should_listen_followup("어떤 모드로 시작할까요?"))
            self.assertTrue(should_listen_followup("난이도는 보통으로 할까요? 말씀해 주세요."))
            self.assertTrue(should_listen_followup("다시 시작할까요？"))
            self.assertFalse(should_listen_followup("혼자 연습 모드로 시작합니다."))
            self.assertFalse(should_listen_followup(""))
            self.assertFalse(should_listen_followup("[로컬 오류] 실패?"))

    def test_wire_voice_and_ros_triggers_followup_after_tts_idle(self):
        with _ros_stub_modules():
            from gateball_gui.main_app import _wire_voice_and_ros

            app = QApplication.instance() or QApplication([])
            _ = app

            class _FakeInput:
                def text(self):
                    return "g1"

            class _FakeDash(QWidget):
                ask_requested = pyqtSignal(str, str, str)
                wakeword_toggled = pyqtSignal(bool)
                ptt_clicked = pyqtSignal()
                cancel_tts_clicked = pyqtSignal()
                reset_memory_clicked = pyqtSignal()
                mic_device_selected = pyqtSignal(object)
                mic_refresh_requested = pyqtSignal()

                def __init__(self):
                    super().__init__()
                    self.game_id_input = _FakeInput()
                    self.logs = []

                def set_mic_devices(self, *_a):
                    pass

                def append_debug_log(self, msg):
                    self.logs.append(("DBG", msg))

                def append_log(self, src, msg):
                    self.logs.append((src, msg))

                def set_mic_state(self, *_a):
                    pass

                def set_wake_mode(self, *_a):
                    pass

                def update_audio_telemetry(self, *_a):
                    pass

                def set_agent_status(self, *_a):
                    pass

                def update_game_state(self, *_a):
                    pass

                def update_field_scan(self, *_a):
                    pass

            class _FakeRos(QObject):
                agent_status_received = pyqtSignal(str, str, str, str)
                agent_reply_received = pyqtSignal(bool, str, str)
                game_state_received = pyqtSignal(dict)
                field_scan_received = pyqtSignal(dict)
                ros_error = pyqtSignal(str)

                def __init__(self):
                    super().__init__()
                    self.asked = []
                    self.cmds = []

                def ask_agent(self, text, gid, src):
                    self.asked.append((text, gid, src))

                def send_agent_command(self, cmd):
                    self.cmds.append(cmd)

            class _FakeVoice(QObject):
                state_changed = pyqtSignal(str)
                wake_backend_changed = pyqtSignal(str, bool)
                interrupt_requested = pyqtSignal(str)
                interrupt_finished = pyqtSignal(str)
                wakeword_detected = pyqtSignal()
                voice_question_ready = pyqtSignal(str, str)
                error_occurred = pyqtSignal(str)
                debug_log = pyqtSignal(str)
                audio_telemetry = pyqtSignal(object, float, float, float)

                def __init__(self):
                    super().__init__()
                    self._wake_label = "안녕하세요"
                    import threading

                    self._agent_speaking = threading.Event()
                    self.ptt_calls = 0
                    self.followup_calls = 0

                def _current_device(self):
                    return None

                def set_wakeword_enabled(self, *_a):
                    pass

                def trigger_ptt(self):
                    self.ptt_calls += 1

                def trigger_followup(self, wait_sec=None):
                    self.followup_calls += 1

                def set_input_device(self, *_a):
                    pass

                def acknowledge_interrupt(self, *_a):
                    return True

                def set_agent_speaking(self, speaking):
                    if speaking:
                        self._agent_speaking.set()
                    else:
                        self._agent_speaking.clear()

            dash = _FakeDash()
            ros = _FakeRos()
            voice = _FakeVoice()
            _wire_voice_and_ros(dash, ros, voice)

            def _spin_ms(ms):
                end = time.monotonic() + ms / 1000.0
                while time.monotonic() < end:
                    QCoreApplication.processEvents()
                    time.sleep(0.01)

            # 1) Non-question reply must NOT trigger follow-up
            ros.agent_reply_received.emit(True, "현재 1대 0입니다.", "")
            ros.agent_status_received.emit("SPEAKING", "USER_REPLY", "현재 1대 0입니다.", "")
            ros.agent_status_received.emit("IDLE", "USER_REPLY", "현재 1대 0입니다.", "")
            _spin_ms(380)
            self.assertEqual(voice.followup_calls, 0)

            # 2) Question reply triggers follow-up AFTER USER_REPLY SPEAKING -> IDLE
            ros.agent_reply_received.emit(True, "혼자 연습 모드로 시작할까요?", "")
            ros.agent_status_received.emit("SPEAKING", "USER_REPLY", "혼자 연습 모드로 시작할까요?", "")
            _spin_ms(50)
            self.assertEqual(voice.followup_calls, 0)  # must wait for TTS completion
            ros.agent_status_received.emit("IDLE", "USER_REPLY", "혼자 연습 모드로 시작할까요?", "")
            _spin_ms(400)
            self.assertEqual(voice.followup_calls, 1)

            # 3) Cancel TTS before IDLE prevents follow-up
            ros.agent_reply_received.emit(True, "AI 난이도는 어떻게 할까요?", "")
            ros.agent_status_received.emit("SPEAKING", "USER_REPLY", "AI 난이도는 어떻게 할까요?", "")
            dash.cancel_tts_clicked.emit()
            ros.agent_status_received.emit("IDLE", "SYSTEM", "음성 안내를 중단했습니다.", "")
            _spin_ms(400)
            self.assertEqual(voice.followup_calls, 1)

    def test_voice_worker_followup_silent_timeout_does_not_emit_error(self):
        worker = VoiceWorker()
        worker.isRunning = lambda: True  # type: ignore[method-assign]
        errors = []
        states = []
        worker.error_occurred.connect(errors.append)
        worker.state_changed.connect(states.append)

        worker._record_vad = lambda _sd, wait_sec_override=None: None  # type: ignore[method-assign]
        os.environ["OPENAI_API_KEY"] = "test-dummy"
        ok = worker._record_and_transcribe(None, token="", silent_on_no_speech=True, wait_sec_override=4.5)
        self.assertFalse(ok)
        self.assertEqual(errors, [])
        self.assertIn("MIC_IDLE", states)

        # Verify trigger_followup sets the followup flag and wait duration
        worker.trigger_followup(wait_sec=5.0)
        self.assertTrue(worker._followup_requested.is_set())
        self.assertEqual(worker._followup_wait_sec, 5.0)


if __name__ == "__main__":
    unittest.main()
