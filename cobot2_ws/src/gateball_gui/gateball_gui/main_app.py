"""gateball_gui 메인 애플리케이션 진입점.

gameqt/game.py (또는 gui/game.py)를 상속하여
3D 게이트볼 게임 창 우측에 ROKEY 음성/채팅 도킹 패널을 통합 실행하거나,
--mode dashboard 로 경량 대시보드만 단독 실행할 수 있습니다.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import Optional

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")

from PyQt5.QtCore import QEvent, QLibraryInfo, QTimer, Qt
from PyQt5.QtGui import QGuiApplication

# opencv-contrib-python가 cv2/qt/plugins로 QT_QPA_PLATFORM_PLUGIN_PATH를 덮어써서
# 시스템 PyQt5(xcb)가 SIGABRT(-6)로 종료되는 현상을 방지
_SYS_QT_PLUGINS = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _SYS_QT_PLUGINS:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _SYS_QT_PLUGINS
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gateball_gui.gesture_worker import GestureWorker, MAX_RZ_DEG
from gateball_gui.native_hud import NativeHUD
from gateball_gui.ros_bridge import RosBridgeThread
from gateball_gui.ui.dashboard_view import DashboardWidget
from gateball_gui.ui.gesture_window import CompactGestureControlBar, GestureControlWindow, update_cam_label
from gateball_gui.ui.self_chat_overlay import SelfChatOverlay
from gateball_gui.ui.speech_bubble import RokeySpeechBubble
from gateball_gui.voice_worker import VoiceWorker, list_input_devices
import rclpy

if "cv2" in os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", "") and _SYS_QT_PLUGINS:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _SYS_QT_PLUGINS


def _find_original_gui_dir() -> Optional[Path]:
    for parent in Path(__file__).resolve().parents:
        for dirname in ("gameqt", "gui"):
            candidate = parent / dirname
            if (candidate / "pys" / "game.py").is_file():
                return candidate / "pys"
            if (candidate / "game.py").is_file():
                return candidate
    for fallback in (Path("/home/ubuntu/gateball/gameqt"), Path("/home/ubuntu/cobot2_ws/gui")):
        if (fallback / "pys" / "game.py").is_file():
            return fallback / "pys"
        if (fallback / "game.py").is_file():
            return fallback
    return None


def _is_interrupt_phrase(text: str) -> bool:
    norm = re.sub(r"[^가-힣a-z0-9]", "", text.lower())
    return norm in {"로키취소", "헬로로키취소", "로키취소해줘", "로키취소해주세요"}


def should_listen_followup(reply_text: str) -> bool:
    """AI 응답에 질문('?')이 포함되어 TTS 종료 후 호출어 없이 이어서 음성을 받을지 판별합니다."""
    clean = str(reply_text or "").strip()
    if not clean or clean.startswith("[로컬 오류]"):
        return False
    return ("?" in clean) or ("？" in clean)


def _auto_followup_enabled() -> bool:
    raw = os.getenv("VOICE_AUTO_FOLLOWUP", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _wire_voice_and_ros(
    dashboard: DashboardWidget,
    ros_bridge: RosBridgeThread,
    voice_worker: VoiceWorker,
) -> None:
    followup_state = {
        "pending": False,
        "armed_at": 0.0,
        "last_user_reply_idle_at": 0.0,
    }
    followup_timer = QTimer(dashboard)
    followup_timer.setSingleShot(True)

    def _clear_followup() -> None:
        followup_state["pending"] = False
        followup_timer.stop()

    def _start_followup_listen() -> None:
        if voice_worker._agent_speaking.is_set():
            return
        voice_worker.set_agent_speaking(False)
        dashboard.append_log("시스템", "AI 질문에 이어서 말씀해 주세요 (자동 대기).")
        voice_worker.trigger_followup()

    followup_timer.timeout.connect(_start_followup_listen)

    def _on_manual_ask(text: str, game_id: str, source: str) -> None:
        _clear_followup()
        ros_bridge.ask_agent(text, game_id, source)

    def _on_ptt_clicked() -> None:
        _clear_followup()
        voice_worker.trigger_ptt()

    def _on_cancel_tts() -> None:
        _clear_followup()
        ros_bridge.send_agent_command("CANCEL_TTS")

    dashboard.ask_requested.connect(_on_manual_ask)
    dashboard.wakeword_toggled.connect(voice_worker.set_wakeword_enabled)
    dashboard.ptt_clicked.connect(_on_ptt_clicked)
    dashboard.cancel_tts_clicked.connect(_on_cancel_tts)
    dashboard.reset_memory_clicked.connect(lambda: ros_bridge.send_agent_command("RESET_MEMORY"))

    def _populate_mics() -> None:
        devices = list_input_devices()
        dashboard.set_mic_devices(devices, voice_worker._current_device())
        dashboard.append_debug_log(f"입력 마이크 {max(0, len(devices) - 1)}개 검색됨")

    _populate_mics()
    dashboard.mic_device_selected.connect(voice_worker.set_input_device)
    dashboard.mic_refresh_requested.connect(_populate_mics)

    voice_worker.state_changed.connect(dashboard.set_mic_state)
    voice_worker.wake_backend_changed.connect(dashboard.set_wake_mode)

    def _on_interrupt_requested(token: str) -> None:
        _clear_followup()
        ros_bridge.send_agent_command("BARGE_IN:" + token)

    voice_worker.interrupt_requested.connect(_on_interrupt_requested)
    voice_worker.interrupt_finished.connect(lambda token: ros_bridge.send_agent_command("BARGE_END:" + token))
    voice_worker.wakeword_detected.connect(
        lambda: dashboard.append_log("시스템", f"'{voice_worker._wake_label}' 감지됨 — 말씀해 주세요.")
    )

    def _on_voice_text(text: str, token: str = "") -> None:
        _clear_followup()
        if _is_interrupt_phrase(text):
            ros_bridge.send_agent_command("CANCEL_TTS")
            if token:
                ros_bridge.send_agent_command("BARGE_END:" + token)
            dashboard.append_log("시스템", f"중단 명령 감지: {text}")
            return
        game_id = dashboard.game_id_input.text().strip()
        dashboard.append_log("나(음성)", text)
        source = "VOICE:" + token if token else "VOICE"
        ros_bridge.ask_agent(text, game_id, source)

    voice_worker.voice_question_ready.connect(_on_voice_text)
    voice_worker.error_occurred.connect(lambda err: dashboard.append_log("음성 오류", err))
    voice_worker.error_occurred.connect(lambda err: dashboard.append_debug_log(f"오류: {err}"))
    voice_worker.debug_log.connect(dashboard.append_debug_log)
    voice_worker.audio_telemetry.connect(dashboard.update_audio_telemetry)

    def _on_status(state: str, source: str, text: str, game_id: str) -> None:
        if source == "BARGE_ACK":
            _clear_followup()
            if voice_worker.acknowledge_interrupt(text):
                dashboard.set_agent_status("IDLE", "BARGE_ACK", "", game_id)
            return
        voice_worker.set_agent_speaking(state == "SPEAKING")
        dashboard.set_agent_status(state, source, text, game_id)
        if state == "IDLE":
            if source == "SYSTEM":
                _clear_followup()
            elif source == "USER_REPLY":
                now = time.monotonic()
                followup_state["last_user_reply_idle_at"] = now
                if followup_state["pending"] and _auto_followup_enabled():
                    armed_age = now - followup_state["armed_at"]
                    followup_state["pending"] = False
                    if armed_age <= 60.0:
                        followup_timer.start(300)

    def _on_reply(success: bool, reply_text: str, error_reason: str) -> None:
        if success:
            dashboard.append_log("로키", reply_text)
            if _auto_followup_enabled() and should_listen_followup(reply_text):
                now = time.monotonic()
                if (not voice_worker._agent_speaking.is_set()) and (
                    now - followup_state["last_user_reply_idle_at"]
                ) <= 0.8:
                    followup_state["pending"] = False
                    followup_timer.start(300)
                else:
                    followup_state["pending"] = True
                    followup_state["armed_at"] = now
                    dashboard.append_debug_log("질문형 응답('?') 감지 — 발화 종료 후 자동 음성 대기 예약")
            else:
                _clear_followup()
        else:
            _clear_followup()
            dashboard.append_log("로키 오류", error_reason or "응답 생성 실패")

    ros_bridge.agent_status_received.connect(_on_status)
    ros_bridge.agent_reply_received.connect(_on_reply)
    ros_bridge.game_state_received.connect(dashboard.update_game_state)
    ros_bridge.field_scan_received.connect(dashboard.update_field_scan)
    ros_bridge.ros_error.connect(lambda err: dashboard.append_log("ROS 오류", err))


class DashboardMainWindow(QMainWindow):
    """경량 PyQt5 대시보드 + ROKEY 음성/채팅 단독 실행 창."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("M0609 Mini Gateball - Dashboard & ROKEY Voice")
        self.resize(1120, 680)

        self.dashboard = DashboardWidget(self)
        self.setCentralWidget(self.dashboard)

        self.ros_bridge = RosBridgeThread(self)
        self.voice_worker = VoiceWorker(parent=self)
        _wire_voice_and_ros(self.dashboard, self.ros_bridge, self.voice_worker)

        self.ros_bridge.start()
        self.voice_worker.start()

    def closeEvent(self, event) -> None:
        self.voice_worker.stop()
        self.ros_bridge.stop()
        self.voice_worker.wait(2000)
        self.ros_bridge.wait(2000)
        if rclpy.ok():
            rclpy.shutdown()
        super().closeEvent(event)


def dispatch_voice_start_game(
    window,
    mode: str = "PRACTICE",
    difficulty: str = "NORMAL",
    first_turn: str = "HUMAN",
    quick_start: bool = False,
) -> bool:
    """음성/채팅 START_GAME 명령을 받아 모달 다이얼로그 없이 게임 설정/시작 화면으로 진입시킵니다."""
    if getattr(window, "_is_closing", False) or getattr(window, "_is_transitioning", False):
        return False
    if (
        hasattr(window, "stack")
        and hasattr(window, "play_page")
        and window.stack.currentWidget() is window.play_page
        and getattr(window, "turn_phase", "") != "GAME_CLEAR"
    ):
        if hasattr(window, "rokey_dashboard"):
            window.rokey_dashboard.append_log("ROKEY 제어", "이미 경기가 진행 중이어서 새 시작을 건너뛰었습니다.")
        return False

    mode_norm = str(mode or "PRACTICE").strip().upper()
    if mode_norm not in ("PRACTICE", "AI_VS_HUMAN", "AI_SOLO"):
        mode_norm = "PRACTICE"
    diff_norm = str(difficulty or "NORMAL").strip().upper()
    if diff_norm not in ("EASY", "NORMAL", "HARD"):
        diff_norm = "NORMAL"
    first_norm = str(first_turn or "HUMAN").strip().upper()
    if first_norm not in ("HUMAN", "AI_BOT"):
        first_norm = "HUMAN"

    window.game_mode = mode_norm
    if mode_norm == "AI_VS_HUMAN":
        window.ai_difficulty = diff_norm
        window.ai_first_turn = first_norm
        if hasattr(window, "_save_user_settings"):
            window._save_user_settings()

    window.enter_game_setup_page()
    used_quick = False
    if (
        quick_start
        and len(getattr(window, "_saved_pts_backup", [])) >= 4
        and hasattr(window, "_quick_load_saved_and_start")
    ):
        window._quick_load_saved_and_start()
        used_quick = True

    if hasattr(window, "rokey_dashboard"):
        desc = f"{mode_norm} 모드 시작" + (" (이전 세팅 빠른 시작)" if used_quick else " (설정 화면 진입)")
        window.rokey_dashboard.append_log("ROKEY 제어", desc)
    if hasattr(window, "_bubble_reset_timer"):
        window._bubble_reset_timer.stop()
    if hasattr(window, "_set_rokey_bubbles"):
        window._set_rokey_bubbles("reply", f"{mode_norm} 모드로 경기를 시작합니다!", tag="🎮 음성 게임 시작")
    if hasattr(window, "_bubble_reset_timer"):
        window._bubble_reset_timer.start(5000)
    return True


def _launch_integrated_game_window(dock_stylesheet: str = "", sim_mode: bool = False) -> Optional[QMainWindow]:
    gui_dir = _find_original_gui_dir()
    if gui_dir is None:
        print("[gateball_gui] gameqt/pys/game.py 경로를 찾지 못했습니다.", flush=True)
        return None
    print(f"[gateball_gui] gameqt/game.py 연동 시작: {gui_dir} (sim={sim_mode})", flush=True)
    if str(gui_dir) not in sys.path:
        sys.path.insert(0, str(gui_dir))

    import game as game_module
    from game import SandGolfGameWindow
    try:
        from camera_dialogs import SettingsDialog
    except ImportError:
        from game import SettingsDialog

    class IntegratedGameWindow(SandGolfGameWindow):
        """gameqt/game.py를 상속해 우측 도킹 패널(설정에서 열기)과 골퍼 말풍선·ROS 2를 연동한 통합 창."""

        DOCK_WIDTH = 400
        IDLE_PROMPT_TEXT = '"헬로우 로키"라고 불러주세요'

        def __init__(self) -> None:
            self._use_external_ros_depth = True
            super().__init__()
            self._last_ros_pub_ts = 0.0
            self._last_state_sig = None
            self._session_seq = 0
            self._active_play_game_id: Optional[str] = None
            self._bubble_mode = "idle"
            self._robot_state = "IDLE"
            self._robot_approach_ready = False
            self._robot_shot_done = False
            self._pending_ai_shot = None
            self._align_requested_in_rolling = False
            self._last_announced_turn = None
            self._last_ros_phase = ""
            self._hazard_paused = False
            self._robot_rz_deg: Optional[float] = None
            self._robot_is_jogging: bool = False
            self._aligned_base_aim_deg: Optional[float] = None
            self._target_robot_aim_deg: Optional[float] = None
            self._aim_dirty = False
            self._last_gesture_ui_ts = 0.0
            self._last_robot_aim_ts = 0.0
            self._last_kb_aim_ts = 0.0
            self._last_input_aim_ts = 0.0
            self._shared_rz_cmd = 0.0
            self._last_kb_pub_ts = 0.0
            self._last_gesture_rz_val: Optional[float] = 0.0
            self._expected_rz_epoch = 0
            self._awaiting_robot_sync_until = 0.0

            self.rokey_dock = QDockWidget("ROKEY AI 캐스터 & 음성 대시보드", self)
            self.rokey_dock.setObjectName("rokey_dock")
            self.rokey_dock.setAllowedAreas(Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
            self.rokey_dock.setFeatures(
                QDockWidget.DockWidgetClosable
                | QDockWidget.DockWidgetMovable
                | QDockWidget.DockWidgetFloatable
            )
            self.rokey_dock.setMinimumWidth(340)

            self.rokey_dashboard = DashboardWidget(self.rokey_dock, compact=True)
            if dock_stylesheet:
                self.rokey_dock.setStyleSheet(dock_stylesheet)
            self.rokey_dock.setWidget(self.rokey_dashboard)
            self.addDockWidget(Qt.RightDockWidgetArea, self.rokey_dock)
            self.rokey_dock.hide()  # 기본 숨김: 설정 -> 음성 대시보드 열기로 열람
            self.rokey_dock.visibilityChanged.connect(self._on_dock_visibility_changed)

            # 골퍼 캐릭터 말풍선 (로비 / 설정) + 풀스크린 플레이 화면 좌하단 플로팅 로키 안내 패널
            self.lobby_rokey_bubble = RokeySpeechBubble(self.lobby_page, max_width=340)
            self.setup_rokey_bubble = RokeySpeechBubble(self.setup_page, max_width=390)
            play_hud_parent = getattr(self, "play_viewer_wrap", self.play_page)
            self.play_rokey_bubble = RokeySpeechBubble(play_hud_parent, max_width=310, compact=False)

            self._bubble_reset_timer = QTimer(self)
            self._bubble_reset_timer.setSingleShot(True)
            self._bubble_reset_timer.timeout.connect(self._reset_bubbles_to_idle)

            self._depth_cam_info_map = {}
            self.ros_bridge = RosBridgeThread(
                self,
                depth_callback=self.cam._on_depth,
                cam_info_callback=self._on_depth_cam_info,
            )
            self.voice_worker = VoiceWorker(parent=self)
            self.gesture_window = GestureControlWindow()
            self.compact_gesture_bar = CompactGestureControlBar(self.play_gesture_ctrl_host)
            if hasattr(self, "play_gesture_ctrl_host") and self.play_gesture_ctrl_host.layout() is not None:
                self.play_gesture_ctrl_host.layout().addWidget(self.compact_gesture_bar)
                self.play_gesture_ctrl_host.setVisible(True)
            if hasattr(self, "play_gesture_section"):
                self.play_gesture_section.show()
                if hasattr(self, "_reposition_play_hud"):
                    self._reposition_play_hud()
            self.gesture_worker = GestureWorker(parent=self)
            _wire_voice_and_ros(self.rokey_dashboard, self.ros_bridge, self.voice_worker)
            self._wire_bubble_signals()
            self._wire_gesture_signals()
            self.voice_worker.wake_backend_changed.connect(self._on_wake_backend_changed)
            self.self_chat_overlay = SelfChatOverlay(self)
            self.native_hud = NativeHUD(self)

            # setFixedSize를 해제해 우측 도킹 패널 열기/닫기 시 함께 리사이즈되도록 조정
            self.setMinimumSize(960, 600)
            self.setMaximumSize(16777215, 16777215)
            gw, gh = self._current_game_wh()
            self._apply_integrated_window_size(gw, gh)

            self.ros_bridge.start()
            self.voice_worker.start()
            # 헬로 로키 상시 감시 기본 활성화
            self.rokey_dashboard.wakeword_btn.setChecked(True)
            self._set_rokey_bubbles("idle", self.IDLE_PROMPT_TEXT)
            QTimer.singleShot(800, self._sync_agent_tts_volume)

            # 게임 시작 시 로비 단계에서도 모션 노드가 연결되면 초기 지형 스캔 포즈(terrain_scan_posx)로 이동 요청
            self._startup_scan_sent = False
            self._startup_scan_attempts = 0
            self._startup_scan_timer = QTimer(self)
            self._startup_scan_timer.setInterval(250)
            self._startup_scan_timer.timeout.connect(self._poll_startup_terrain_scan_pose)
            self._startup_scan_timer.start()

        def _on_wake_backend_changed(self, label: str, _is_binary: bool) -> None:
            if label and "미사용" not in label:
                self.IDLE_PROMPT_TEXT = f'"{label}"라고 불러주세요'
            else:
                self.IDLE_PROMPT_TEXT = "마이크 버튼(🎙)을 눌러 질문해 주세요"
            if getattr(self, "_bubble_mode", "idle") == "idle":
                self._set_rokey_bubbles("idle", self.IDLE_PROMPT_TEXT)

        def _reposition_play_hud(self):
            super()._reposition_play_hud()
            chat = getattr(self, "self_chat_overlay", None)
            if chat is not None:
                chat.reposition()
            hud = getattr(self, "native_hud", None)
            if hud is not None:
                hud.reposition()

        def _current_game_wh(self) -> tuple[int, int]:
            try:
                gw, gh = map(int, self.res_text.split("x"))
                return gw, gh
            except Exception:
                return 1280, 720

        def _set_rokey_bubbles(self, mode: str, text: str, tag: str = "") -> None:
            self._bubble_mode = mode
            for bubble in (self.lobby_rokey_bubble, self.setup_rokey_bubble, self.play_rokey_bubble):
                bubble.set_state(mode, text, tag=tag)
            if hasattr(self, "wizard_stage_wrap") and hasattr(self, "setup_rokey_bubble"):
                self.setup_rokey_bubble.hide()
            self._position_floating_bubbles()

        def _reset_bubbles_to_idle(self) -> None:
            self._set_rokey_bubbles("idle", self.IDLE_PROMPT_TEXT)

        def _central_page_size(self, page=None) -> tuple[int, int]:
            if page is not None:
                return max(page.width(), 1), max(page.height(), 1)
            return max(self.width(), 1), max(self.height(), 1)

        def _position_floating_bubbles(self) -> None:
            if hasattr(self, "lobby_rokey_bubble") and hasattr(self, "lbl_papa"):
                pw, ph = self._central_page_size(self.lobby_page)
                self.lobby_rokey_bubble.adjustSize()
                bw = self.lobby_rokey_bubble.width()
                bh = self.lobby_rokey_bubble.height()
                bx = 20
                by = max(20, ph - bh - 24)
                if hasattr(self, "btn_practice") and (bx + bw + 12 > self.btn_practice.x()):
                    by = max(20, self.btn_practice.y() - bh - 12)
                self.lobby_rokey_bubble.move(bx, by)
                self.lobby_rokey_bubble.raise_()

            if hasattr(self, "setup_rokey_bubble") and hasattr(self, "lbl_setup_char"):
                if hasattr(self, "wizard_stage_wrap"):
                    self.setup_rokey_bubble.hide()
                else:
                    pw, ph = self._central_page_size(self.setup_page)
                    cx, cy = self.lbl_setup_char.x(), self.lbl_setup_char.y()
                    if cy > ph - 20:
                        cy = max(12, ph - self.lbl_setup_char.height() - 18)
                    bh = self.setup_rokey_bubble.height()
                    bx = cx + self.lbl_setup_char.width() + 10
                    by = min(max(440, cy + 16), max(12, ph - bh - 16))
                    self.setup_rokey_bubble.move(bx, by)
                    self.setup_rokey_bubble.raise_()

            if hasattr(self, "play_rokey_bubble") and hasattr(self, "play_viewer_wrap"):
                vw = max(self.play_viewer_wrap.width(), 320)
                vh = max(self.play_viewer_wrap.height(), 240)
                self.play_rokey_bubble.adjustSize()
                bw = self.play_rokey_bubble.width()
                bh = self.play_rokey_bubble.height()
                bx = 12
                by = max(60, vh - bh - 14)

                min_y = 48
                if hasattr(self, "play_gesture_section") and self.play_gesture_section.isVisible():
                    min_y = max(min_y, self.play_gesture_section.y() + self.play_gesture_section.height() + 8)

                ctrl_vis = hasattr(self, "play_ctrl_bar") and self.play_ctrl_bar.isVisible()
                mm_vis = hasattr(self, "minimap_frame") and self.minimap_frame.isVisible()
                if ctrl_vis and (bx + bw + 12 > self.play_ctrl_bar.x()):
                    by = max(min_y, self.play_ctrl_bar.y() - bh - 10)
                elif mm_vis and (bx + bw + 12 > self.minimap_frame.x()):
                    by = max(min_y, self.minimap_frame.y() - bh - 10)
                else:
                    by = max(min_y, by)

                self.play_rokey_bubble.move(bx, by)
                self.play_rokey_bubble.raise_()

        def _layout_lobby_widgets(self):
            res = super()._layout_lobby_widgets()
            self._position_floating_bubbles()
            return res

        def _position_setup_character(self):
            super()._position_setup_character()
            self._position_floating_bubbles()

        def enter_game_setup_page(self):
            self._stop_gesture_session()
            super().enter_game_setup_page()
            self._on_terrain_scan_pose_requested()
            QTimer.singleShot(30, self._position_floating_bubbles)

        def _back_to_lobby(self):
            self._stop_gesture_session()
            super()._back_to_lobby()

        def _wire_gesture_signals(self) -> None:
            self.gesture_worker.frame_ready.connect(self._on_gesture_frame_ready)
            self.gesture_worker.rz_changed_epoch.connect(self._on_gesture_rz_epoch_for_ui)
            self.gesture_worker.swing_triggered.connect(self.ros_bridge.publish_gesture_swing)
            self.gesture_worker.swing_triggered.connect(self._on_gesture_swing_for_ui)
            self.gesture_worker.error_occurred.connect(
                lambda msg: self._on_robot_status_received("ERROR", msg)
            )
            for ctrl in (self.compact_gesture_bar, self.gesture_window):
                ctrl.recalibrate_requested.connect(self.gesture_worker.recalibrate)
                ctrl.reset_zero_requested.connect(self._on_manual_rz_zero_requested)
                ctrl.align_to_ball_requested.connect(self._on_align_robot_to_ball)
                ctrl.recover_home_requested.connect(self._on_recover_home_requested)
            self.compact_gesture_bar.popout_requested.connect(self._toggle_gesture_popout)
            self.ros_bridge.robot_status_received.connect(self._on_robot_status_received)
            self.ros_bridge.robot_aim_received.connect(self._on_robot_aim_received)
            self.ros_bridge.gesture_warning_received.connect(self._on_gesture_safety_warning)
            self.ros_bridge.singularity_alert_received.connect(self._on_singularity_alert)
            self.ros_bridge.robot_busy_received.connect(self._on_robot_busy)

        def _on_gesture_safety_warning(self, message: str) -> None:
            if hasattr(self, "gesture_worker"):
                self.gesture_worker.set_safety_warning(message)
            self._on_robot_status_received("SAFETY_BLOCK", message)
            self.rokey_dashboard.append_log("안전 경고", message)

        def _on_singularity_alert(self, message: str) -> None:
            if hasattr(self, "gesture_worker"):
                self.gesture_worker.set_singularity_alert(message)
            if message:
                self._on_robot_status_received("SAFETY_BLOCK", f"특이점 경고: {message}")
                self.rokey_dashboard.append_log("특이점 경고", message)

        def _on_robot_busy(self, busy: bool) -> None:
            if hasattr(self, "gesture_worker"):
                self.gesture_worker.set_robot_busy(busy)

        def _on_recover_home_requested(self) -> None:
            if hasattr(self, "gesture_worker"):
                self._expected_rz_epoch = self.gesture_worker.clear_alerts_for_recover()
                self._last_gesture_rz_val = 0.0
            if (
                getattr(self, "turn_phase", "") in ("AIMING", "ROBOT_APPROACH")
                and getattr(self, "current_turn_type", "HUMAN") != "AI_BOT"
                and hasattr(self, "_suggest_aim_angle_to_next_target")
            ):
                human_stage = int(getattr(self, "next_target_stage", 1))
                gate_aim = self._suggest_aim_angle_to_next_target(self.locked_ball_xy_mm, target_stage=human_stage)
                self.aim_yaw_deg = gate_aim
                self._aim_dirty = True
                self._reset_aim_zero_reference(gate_aim)
            if hasattr(self, "ros_bridge"):
                self.ros_bridge.publish_recover_home()
            self._on_robot_status_received("MOVING", "안전 홈 복귀(R) 요청 발행")
            self.rokey_dashboard.append_log("로봇 복구", "안전 홈 복귀(R) 요청을 발행했습니다.")

        def _on_gesture_frame_ready(self, frame, data: dict) -> None:
            now = time.monotonic()
            if hasattr(self, "compact_gesture_bar"):
                self.compact_gesture_bar.update_state(data)
            if (now - getattr(self, "_last_gesture_ui_ts", 0.0)) < 0.065:
                return
            self._last_gesture_ui_ts = now
            if hasattr(self, "lbl_play_gesture_cam"):
                update_cam_label(self.lbl_play_gesture_cam, frame)
                if data.get("singularity_alert"):
                    self.lbl_play_gesture_cam.setStyleSheet("background: #080D16; border: 2px solid #EF4444;")
                else:
                    self.lbl_play_gesture_cam.setStyleSheet("background: #080D16; border: 1px solid #29374C;")
            if hasattr(self, "gesture_window") and self.gesture_window.isVisible():
                self.gesture_window.update_view(frame, data)

        def _toggle_gesture_popout(self) -> None:
            if not hasattr(self, "gesture_window"):
                return
            if self.gesture_window.isVisible():
                self.gesture_window.hide()
            else:
                self.gesture_window.show()
                self.gesture_window.raise_()

        def _poll_startup_terrain_scan_pose(self) -> None:
            if (
                self._is_closing
                or self._startup_scan_sent
                or (hasattr(self, "play_page") and self.stack.currentWidget() is self.play_page)
            ):
                self._startup_scan_timer.stop()
                return
            self._startup_scan_attempts += 1
            if hasattr(self, "ros_bridge") and self.ros_bridge.has_align_subscriber():
                self._on_terrain_scan_pose_requested()
                return
            if self._startup_scan_attempts >= 40:
                self._startup_scan_timer.stop()

        def _on_terrain_scan_pose_requested(self) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            self._startup_scan_sent = True
            if hasattr(self, "_startup_scan_timer"):
                self._startup_scan_timer.stop()
            self.ros_bridge.publish_terrain_scan_pose_request()
            self._on_robot_status_received("MOVING", "지형 스캔 고정 포즈로 이동 요청")

        def _reset_aim_zero_reference(self, base_aim_deg: Optional[float] = None) -> None:
            if base_aim_deg is not None:
                self._aligned_base_aim_deg = float(base_aim_deg) % 360.0
            self._shared_rz_cmd = 0.0
            self._last_gesture_rz_val = 0.0
            self._target_robot_aim_deg = None
            self._robot_is_jogging = False
            self._awaiting_robot_sync_until = 0.0
            if hasattr(self, "gesture_worker"):
                self._expected_rz_epoch = self.gesture_worker.reset_rz_zero(emit_signal=False)

        def _on_manual_rz_zero_requested(self) -> None:
            self._last_gesture_rz_val = 0.0
            if hasattr(self, "gesture_worker"):
                self._expected_rz_epoch = self.gesture_worker.reset_rz_zero(emit_signal=False)

        def _on_align_robot_to_ball(self) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            aim_deg = float(getattr(self, "aim_yaw_deg", 0.0))
            in_play = hasattr(self, "play_page") and self.stack.currentWidget() is self.play_page
            phase = getattr(self, "turn_phase", "")
            if in_play and phase == "BALL_ROLLING":
                ball_xy = getattr(self, "roll_end_xy_mm", self.locked_ball_xy_mm)
            elif in_play and phase != "WAIT_SETTLE":
                ball_xy = self.locked_ball_xy_mm
            else:
                ball_xy = self.ball_xy_mm if self.ball_found else None
            surf_z = self._surface_z_mm(ball_xy[0], ball_xy[1]) if ball_xy is not None else 0.0
            self._robot_approach_ready = False
            self._reset_aim_zero_reference(aim_deg)
            self.ros_bridge.publish_align_request(aim_deg, ball_xy_mm=ball_xy, surface_z_mm=surf_z)
            self._on_robot_status_received("MOVING", f"공 뒤 정렬 요청 ({aim_deg:.1f}°)")

        def _on_gesture_rz_epoch_for_ui(self, rz_val: float, epoch: int) -> None:
            if int(epoch) != int(getattr(self, "_expected_rz_epoch", 0)):
                return
            self._on_gesture_rz_for_ui(rz_val)

        def _on_gesture_rz_for_ui(self, rz_val: float) -> None:
            val = float(rz_val)
            prev = self._last_gesture_rz_val
            self._last_gesture_rz_val = val
            if getattr(self, "turn_phase", "") != "AIMING" or getattr(self, "current_turn_type", "HUMAN") != "HUMAN":
                return
            if prev is None:
                return
            delta = val - prev
            if abs(delta) < 1e-4:
                return
            now = time.monotonic()
            self._last_input_aim_ts = now
            self._awaiting_robot_sync_until = now + 1.2
            self._target_robot_aim_deg = None
            new_cmd = self._shared_rz_cmd + delta
            if self._aligned_base_aim_deg is not None:
                new_cmd = max(-MAX_RZ_DEG, min(MAX_RZ_DEG, new_cmd))
            applied_delta = new_cmd - self._shared_rz_cmd
            self._shared_rz_cmd = new_cmd
            if abs(applied_delta) >= 1e-4:
                # 제스처 LEFT(delta < 0)일 때 게임 조준각(aim_yaw_deg)이 + 방향(◀ 좌회전)으로 돌아가도록 부호 보정
                if self._aligned_base_aim_deg is not None:
                    self.aim_yaw_deg = (self._aligned_base_aim_deg - new_cmd) % 360.0
                else:
                    self.aim_yaw_deg = (float(getattr(self, "aim_yaw_deg", 0.0)) - applied_delta) % 360.0
                self._aim_dirty = True
            if hasattr(self, "ros_bridge"):
                self.ros_bridge.publish_gesture_rz(self._shared_rz_cmd)

        def _on_robot_aim_received(self, rz_deg: float, aim_deg: float, jogging: bool, aligned: bool) -> None:
            was_jogging = bool(getattr(self, "_robot_is_jogging", False))
            self._robot_rz_deg = float(rz_deg)
            self._robot_is_jogging = bool(jogging)
            now = time.monotonic()
            self._last_robot_aim_ts = now
            if not aligned:
                return
            if getattr(self, "turn_phase", "") != "AIMING" or getattr(self, "current_turn_type", "HUMAN") != "HUMAN":
                return
            if was_jogging and not self._robot_is_jogging:
                self._awaiting_robot_sync_until = 0.0
            held = getattr(self, "_held_actions", set())
            input_busy = (
                bool({"aim_l", "aim_r"} & held)
                or (now - self._last_input_aim_ts) < 0.65
                or now < getattr(self, "_awaiting_robot_sync_until", 0.0)
            )
            if jogging or input_busy:
                self._target_robot_aim_deg = None
                return
            self._target_robot_aim_deg = float(aim_deg) % 360.0

        def _on_keyboard_aim_changed(self, aim_delta_deg: float) -> None:
            if getattr(self, "turn_phase", "") != "AIMING" or getattr(self, "current_turn_type", "HUMAN") != "HUMAN":
                return
            now = time.monotonic()
            self._last_kb_aim_ts = now
            self._last_input_aim_ts = now
            self._awaiting_robot_sync_until = now + 1.2
            self._target_robot_aim_deg = None
            new_cmd = self._shared_rz_cmd - float(aim_delta_deg)
            if self._aligned_base_aim_deg is not None:
                new_cmd = max(-MAX_RZ_DEG, min(MAX_RZ_DEG, new_cmd))
                self.aim_yaw_deg = (self._aligned_base_aim_deg - new_cmd) % 360.0
                self._aim_dirty = True
            self._shared_rz_cmd = new_cmd
            if hasattr(self, "ros_bridge") and (now - self._last_kb_pub_ts) >= 0.04:
                self._last_kb_pub_ts = now
                self.ros_bridge.publish_gesture_rz(self._shared_rz_cmd)

        def _on_gesture_swing_for_ui(self, _swing_deg: float) -> None:
            if getattr(self, "turn_phase", "") == "AIMING" and getattr(self, "current_turn_type", "HUMAN") == "HUMAN":
                self._trigger_player_shot(from_ai=False, from_gesture=True)

        def _on_robot_status_received(self, state: str, message: str) -> None:
            self._robot_state = str(state or "IDLE").upper()
            if self._robot_state == "READY_FOR_GESTURE":
                self._robot_approach_ready = True
            if (
                self._robot_state == "DONE"
                and getattr(self, "turn_phase", "") in ("SWINGING", "POST_SWING_WAIT", "WAIT_SETTLE")
            ):
                self._robot_shot_done = True
            if hasattr(self, "compact_gesture_bar"):
                self.compact_gesture_bar.set_robot_status(state, message)
            if hasattr(self, "gesture_window"):
                self.gesture_window.set_robot_status(state, message)
            pending = getattr(self, "_pending_ai_shot", None)
            cur_phase = getattr(self, "turn_phase", "")
            in_play_page = hasattr(self, "play_page") and hasattr(self, "stack") and (
                self.stack.currentWidget() is self.play_page
            )
            if (
                self._robot_state == "BLOCKED"
                and in_play_page
                and cur_phase in ("ROBOT_APPROACH", "AIMING", "SWINGING", "POST_SWING_WAIT", "WAIT_SETTLE")
                and "중단" not in str(message or "")
                and hasattr(self, "_enter_phase_hazard_hold")
            ):
                self._pending_ai_shot = None
                self._is_sim_rolling = False
                if hasattr(self, "_stop_all_animations"):
                    self._stop_all_animations()
                hazard = self._build_robot_block_hazard_info(message)
                if hasattr(self, "_is_ai_turn") and self._is_ai_turn():
                    self.turn_number += 1
                    if hasattr(self, "_update_rule_board_ui"):
                        self._update_rule_board_ui()
                self._enter_phase_hazard_hold(hazard)
                return

            if (
                pending is not None
                and cur_phase == "AIMING"
                and self._is_ai_turn()
            ):
                if self._robot_state == "MOVING":
                    if hasattr(self, "lbl_top_banner"):
                        self.lbl_top_banner.setText("🤖 로봇 이동 중... (타격 위치 접근 대기)")
                        self.lbl_top_banner.show()
                        if hasattr(self, "_reposition_play_hud"):
                            self._reposition_play_hud()
                elif self._robot_state == "STRIKING":
                    if pending.get("ready_at") is None:
                        pending["ready_at"] = time.monotonic() + 2.0
                elif self._robot_state in ("BLOCKED", "ERROR"):
                    self._pending_ai_shot = None
                    if hasattr(self, "lbl_top_banner"):
                        self.lbl_top_banner.setText(f"⛔ 로봇 이동 불가: {message}")
                        self.lbl_top_banner.show()
                        if hasattr(self, "_reposition_play_hud"):
                            self._reposition_play_hud()

        def _sync_gesture_lock(self) -> None:
            if not hasattr(self, "gesture_worker"):
                return
            is_human_aiming = (
                getattr(self, "turn_phase", "") == "AIMING"
                and getattr(self, "current_turn_type", "HUMAN") == "HUMAN"
            )
            self.gesture_worker.set_locked(not is_human_aiming)

        def _should_finish_robot_approach(self) -> bool:
            if getattr(self, "current_turn_type", "HUMAN") == "AI_BOT":
                return True
            if self._robot_approach_ready:
                return True
            if getattr(self, "_robot_state", "IDLE") in ("MOVING", "ALIGNING", "EXECUTING"):
                return self.phase_timer_s >= max(float(self.robot_approach_duration_s), 15.0)
            return self.phase_timer_s >= float(self.robot_approach_duration_s)

        def _announce_turn_if_changed(self) -> None:
            if self.game_mode not in ("AI_VS_HUMAN", "AI_SOLO"):
                return
            turn_sig = (self._current_game_id(), int(self.turn_number), str(self.current_turn_type))
            if turn_sig == self._last_announced_turn:
                return
            self._last_announced_turn = turn_sig
            gid = self._current_game_id()
            p_id = "bot_m0609" if self.current_turn_type == "AI_BOT" else "player_1"
            msg_text = (
                "로키 봇(AI)의 차례입니다. 전략을 계산하고 로봇을 제어합니다!"
                if self.current_turn_type == "AI_BOT"
                else "도전자님의 차례입니다. 손 제스처로 조준·타격해 보세요!"
            )
            if hasattr(self, "ros_bridge"):
                self._publish_snapshot(gid, scan_trigger="TURN_CHANGE")
                self.ros_bridge.publish_game_event(
                    event_type="TURN_STARTED",
                    game_id=gid,
                    player_id=p_id,
                    message=msg_text,
                )
            self._publish_current_state("PLAYING")
            if self.current_turn_type == "AI_BOT":
                self._set_rokey_bubbles("thinking", "로키 봇이 최적의 샷을 계산하고 있어요...", tag="🤖 AI 턴")
            else:
                self._set_rokey_bubbles("idle", self.IDLE_PROMPT_TEXT)

        def _build_robot_block_hazard_info(self, message: str) -> dict:
            is_ai = bool(
                hasattr(self, "_is_dual_ball_mode")
                and self._is_dual_ball_mode()
                and hasattr(self, "_is_ai_turn")
                and self._is_ai_turn()
            )
            if hasattr(self, "_active_ball_xy"):
                ball_xy = tuple(self._active_ball_xy())
            else:
                ball_xy = tuple(
                    getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
                    if is_ai
                    else getattr(self, "locked_ball_xy_mm", (0.0, 0.0))
                )
            prev_xy = getattr(
                self,
                "_prev_ai_turn_ball_xy_mm" if is_ai else "_prev_turn_ball_xy_mm",
                None,
            )
            bx, by = float(ball_xy[0]), float(ball_xy[1])
            if hasattr(self, "_check_ball_hazard_and_recommend"):
                hazard = self._check_ball_hazard_and_recommend(ball_xy, prev_xy)
                if hazard.get("is_hazard"):
                    dx, dy = hazard.get("drop_xy", (bx, by))
                    if math.hypot(float(dx) - bx, float(dy) - by) >= 12.0:
                        return {
                            **hazard,
                            "reason": str(message or hazard.get("reason", "로봇 안전/작업범위 불가 위치")),
                            "robot_blocked": True,
                            "blocked_xy": (round(bx, 1), round(by, 1)),
                        }

            norm = math.hypot(bx, by)
            ux, uy = (-bx / norm, -by / norm) if norm > 1e-3 else (0.0, 1.0)
            drop_xy = (0.0, 0.0)
            candidates = []
            for step in (45.0, 75.0, 110.0, 150.0):
                candidates.append((max(-185.0, min(185.0, bx + step * ux)), max(-185.0, min(185.0, by + step * uy))))
            for step in (45.0, 75.0):
                for ang in range(0, 360, 45):
                    rad = math.radians(ang)
                    candidates.append(
                        (
                            max(-185.0, min(185.0, bx + step * math.cos(rad))),
                            max(-185.0, min(185.0, by + step * math.sin(rad))),
                        )
                    )
            for cx, cy in candidates:
                if math.hypot(cx - bx, cy - by) < 25.0:
                    continue
                ok = True
                if hasattr(self, "_is_point_safe_for_robot"):
                    ok, _ = self._is_point_safe_for_robot(cx, cy)
                if ok:
                    drop_xy = (round(cx, 1), round(cy, 1))
                    break
            return {
                "is_hazard": True,
                "reason": str(message or "로봇 안전/작업범위 불가 위치"),
                "drop_xy": drop_xy,
                "prev_xy": prev_xy,
                "robot_blocked": True,
                "blocked_xy": (round(bx, 1), round(by, 1)),
            }

        def _on_phase_changed(self, new_phase: str) -> None:
            self._sync_gesture_lock()
            was_hazard = (getattr(self, "_last_ros_phase", "") == "HAZARD_HOLD") or bool(
                getattr(self, "_hazard_paused", False)
            )
            self._last_ros_phase = str(new_phase or "")
            if new_phase == "SWINGING":
                self._robot_shot_done = False
            elif new_phase == "HAZARD_HOLD":
                self._pending_ai_shot = None
                self._hazard_paused = True
                info = getattr(self, "_active_hazard_info", None) or {}
                reason = info.get("reason", "장애물 근처")
                rx, ry = info.get("drop_xy", self.locked_ball_xy_mm)
                msg = f"{reason}로 로봇 접근이 위험해요. 추천 위치 ({rx:.0f}, {ry:.0f})로 공을 옮겨주세요!"
                self._on_robot_status_received("SAFETY_BLOCK", f"{reason} 접근 대기")
                self._set_rokey_bubbles("error", msg, tag="⚠ 충돌 방지 대기")
                self.rokey_dashboard.append_log("안전 대기", msg)
                self._publish_current_state("PAUSED")
            elif new_phase == "ROBOT_APPROACH":
                if getattr(self, "current_turn_type", "HUMAN") != "AI_BOT":
                    self._hazard_paused = False
                    if self._align_requested_in_rolling:
                        self._align_requested_in_rolling = False
                    elif hasattr(self, "ros_bridge"):
                        gid = self._current_game_id()
                        self._publish_snapshot(gid, scan_trigger="ROBOT_APPROACH")
                        self._publish_current_state("PLAYING")
                        self._on_align_robot_to_ball()
            elif new_phase == "AIMING":
                self._ball_hold_ts = time.monotonic()
                if self._aligned_base_aim_deg is not None and self._robot_approach_ready:
                    self.aim_yaw_deg = self._aligned_base_aim_deg
                self._reset_aim_zero_reference(
                    self._aligned_base_aim_deg if self._aligned_base_aim_deg is not None else self.aim_yaw_deg
                )
                self._aim_dirty = self._aligned_base_aim_deg is not None and self._robot_approach_ready
                if was_hazard:
                    self._hazard_paused = False
                    if hasattr(self, "ros_bridge"):
                        gid = self._current_game_id()
                        self._publish_snapshot(gid, scan_trigger="HAZARD_CLEARED")
                        self._publish_current_state("PLAYING")
                    if self._is_ai_turn():
                        self._on_robot_status_received("IDLE", "공 재위치 확인 완료 — AI 샷 계산 중")
                        self._set_rokey_bubbles(
                            "thinking",
                            "공 재위치 확인 완료! 로봇이 새 위치로 이동을 준비합니다...",
                            tag="🤖 AI 재개",
                        )
                    self.rokey_dashboard.append_log("안전 해제", "공 재위치 확인 완료 — 경기를 재개합니다.")
                self._announce_turn_if_changed()
            elif new_phase == "GAME_CLEAR":
                self._hazard_paused = False
                self._publish_current_state("FINISHED")

        def _on_player_shot_fired(self, aim_yaw_deg: float, from_ai: bool = False, from_gesture: bool = False) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            if not from_ai and not from_gesture:
                # 키보드 S/ㄴ 또는 GUI 버튼 스윙 시에도 실제 로봇암 스윙 트리거
                self.ros_bridge.publish_gesture_swing(24.0)

        def _on_ball_settled_for_ros(self, new_ball_xy) -> None:
            settled_xy = (float(new_ball_xy[0]), float(new_ball_xy[1]))
            mode = getattr(self, "game_mode", "PRACTICE")
            is_dual_ai_shot = (mode == "AI_VS_HUMAN") and self._is_ai_turn()
            if is_dual_ai_shot:
                self.ai_ball_xy_mm = settled_xy
                self.ai_ball_found = True
                self.ai_ever_ball_found = True
                self.ai_last_valid_ball_xy_mm = settled_xy
            else:
                self.ball_xy_mm = settled_xy
                self.ball_found = True
                self.ever_ball_found = True
                self.last_valid_ball_xy_mm = settled_xy
            if not hasattr(self, "ros_bridge"):
                return
            gid = self._current_game_id()
            self._publish_snapshot(gid, scan_trigger="BALL_SETTLED")
            next_is_human = (mode == "PRACTICE") or (
                mode == "AI_VS_HUMAN" and getattr(self, "current_turn_type", "HUMAN") == "AI_BOT"
            )
            cleared = (
                (mode == "AI_SOLO" and self.ai_target_stage > 4)
                or (mode == "PRACTICE" and self.next_target_stage > 4)
                or (mode == "AI_VS_HUMAN" and (self.next_target_stage > 4 or self.ai_target_stage > 4))
            )
            if next_is_human and not cleared:
                human_xy = tuple(getattr(self, "locked_ball_xy_mm", self.ball_xy_mm))
                hazard = (
                    self._check_ball_hazard_and_recommend(
                        human_xy, getattr(self, "_prev_turn_ball_xy_mm", None)
                    )
                    if hasattr(self, "_check_ball_hazard_and_recommend")
                    else {"is_hazard": False}
                )
                if hazard.get("is_hazard"):
                    self._robot_approach_ready = False
                    self._align_requested_in_rolling = False
                    self._on_robot_status_received(
                        "SAFETY_BLOCK", f"{hazard.get('reason', '장애물')} — 공 이동 대기"
                    )
                    return
                human_stage = int(getattr(self, "next_target_stage", 1))
                next_aim = self._suggest_aim_angle_to_next_target(human_xy, target_stage=human_stage)
                surf_z = self._surface_z_mm(human_xy[0], human_xy[1])
                self._robot_approach_ready = False
                self._align_requested_in_rolling = True
                self._reset_aim_zero_reference(next_aim)
                self.ros_bridge.publish_align_request(next_aim, ball_xy_mm=human_xy, surface_z_mm=surf_z)
                self._on_robot_status_received("MOVING", f"리플레이 중 다음 공({human_xy[0]:.0f},{human_xy[1]:.0f})으로 이동 요청")

        def _start_gesture_session(self) -> None:
            if hasattr(self, "gesture_worker"):
                self._sync_gesture_lock()
                if not self.gesture_worker.isRunning():
                    self.gesture_worker.start()

        def _stop_gesture_session(self) -> None:
            if hasattr(self, "gesture_worker") and self.gesture_worker.isRunning():
                self.gesture_worker.stop()
                self.gesture_worker.wait(2000)
            if hasattr(self, "gesture_window"):
                self.gesture_window.hide()

        def _wire_bubble_signals(self) -> None:
            self.voice_worker.wakeword_detected.connect(self._on_bubble_wakeword)
            self.voice_worker.state_changed.connect(self._on_bubble_mic_state)
            self.voice_worker.transcript_ready.connect(self._on_bubble_transcript)
            self.voice_worker.error_occurred.connect(self._on_bubble_voice_error)
            self.ros_bridge.agent_status_received.connect(self._on_bubble_agent_status)
            self.ros_bridge.agent_reply_received.connect(self._on_bubble_agent_reply)
            self.ros_bridge.ui_command_received.connect(self._on_ros_ui_command)
            self.ros_bridge.shot_command_received.connect(self._on_ros_shot_command)
            self.ros_bridge.game_event_received.connect(self._on_ros_game_event)

        def _on_ros_ui_command(self, payload: dict) -> None:
            if not isinstance(payload, dict) or getattr(self, "_is_closing", False):
                return
            action = str(payload.get("action", "") or "").strip().upper()
            if action != "START_GAME":
                return
            self._start_game_from_voice(
                mode=str(payload.get("game_mode", "PRACTICE") or "PRACTICE"),
                difficulty=str(payload.get("difficulty", getattr(self, "ai_difficulty", "NORMAL")) or "NORMAL"),
                first_turn=str(payload.get("first_turn", getattr(self, "ai_first_turn", "HUMAN")) or "HUMAN"),
                quick_start=bool(payload.get("quick_start", False)),
            )

        def _start_game_from_voice(
            self,
            mode: str = "PRACTICE",
            difficulty: str = "NORMAL",
            first_turn: str = "HUMAN",
            quick_start: bool = False,
        ) -> bool:
            return dispatch_voice_start_game(
                self,
                mode=mode,
                difficulty=difficulty,
                first_turn=first_turn,
                quick_start=quick_start,
            )

        def _on_ros_game_event(self, payload: dict) -> None:
            if not isinstance(payload, dict):
                return
            ev_type = str(payload.get("type", "") or "").strip().upper()
            reason = str(payload.get("reason", "") or "").strip()
            gid = str(payload.get("game_id", "") or "").strip()
            if ev_type != "GAME_END" or not reason:
                return
            if gid and gid != self._current_game_id():
                return
            if getattr(self, "turn_phase", "") == "GAME_CLEAR":
                return
            msg = str(payload.get("message", "") or "").strip() or "공 스캔 5회 재시도 실패로 경기를 종료합니다."
            self.turn_phase = "GAME_CLEAR"
            if hasattr(self, "loading_overlay"):
                self.loading_overlay.hide()
            if hasattr(self, "_set_play_ctrl_visible"):
                self._set_play_ctrl_visible(False)
            if hasattr(self, "lbl_top_banner"):
                self.lbl_top_banner.setText(f"⛔ {msg}")
                self.lbl_top_banner.show()
                if hasattr(self, "_reposition_play_hud"):
                    self._reposition_play_hud()
            self._bubble_reset_timer.stop()
            self._set_rokey_bubbles("error", msg, tag="⛔ 경기 종료")
            self.rokey_dashboard.append_log("경기 종료", msg)
            self._publish_current_state("FINISHED")

        def _on_ros_shot_command(self, sender: str, player_id: str, aim_deg: float, power_percent: float) -> None:
            if sender != "AI_STRATEGY":
                return
            self.aim_yaw_deg = float(aim_deg) % 360.0
            self._aim_dirty = True
            if hasattr(self, "_sync_address_rig_and_guide"):
                self._sync_address_rig_and_guide()
                if hasattr(self, "_apply_striking_perspective_camera"):
                    self._apply_striking_perspective_camera()
            if hasattr(self, "play_plotter") and self.play_plotter is not None:
                self.play_plotter.render()

            now = time.monotonic()
            has_robot = hasattr(self, "ros_bridge") and self.ros_bridge.has_shot_subscriber()
            self._pending_ai_shot = {
                "aim_deg": float(aim_deg),
                "power_percent": float(power_percent),
                "created_at": now,
                "ready_at": None if has_robot else (now + 2.0),
                "fallback_at": now + (22.0 if has_robot else 2.5),
            }
            if hasattr(self, "lbl_top_banner"):
                self.lbl_top_banner.setText(
                    "🤖 로봇 이동 중... (타격 위치로 이동 후 2초 뒤 샷)"
                    if has_robot
                    else "🤖 조준 완료! 2.0초 후 캐릭터 샷..."
                )
                self.lbl_top_banner.show()
                if hasattr(self, "_reposition_play_hud"):
                    self._reposition_play_hud()
            self.rokey_dashboard.append_log(
                "AI 봇",
                f"[{player_id}] 조준 {aim_deg:.1f}° / 파워 {power_percent:.1f}% — 로봇 이동 완료 후 2초 뒤 샷",
            )
            self._bubble_reset_timer.stop()
            self._set_rokey_bubbles(
                "reply",
                f"로봇이 타격 위치로 이동 중입니다...\n조준 {aim_deg:.1f}° · 파워 {power_percent:.1f}%",
                tag="🤖 AI 로봇 이동 중",
            )
            self._bubble_reset_timer.start(6000)

        def _on_bubble_wakeword(self) -> None:
            self._bubble_reset_timer.stop()
            self._set_rokey_bubbles("listening", "네! 듣고 있어요... 말씀해 주세요.")

        def _on_bubble_mic_state(self, state: str) -> None:
            if state == "INTERRUPTING":
                self._bubble_reset_timer.stop()
                self._set_rokey_bubbles("listening", "안내를 중단하고 있어요…")
            elif state == "RECORDING":
                self._bubble_reset_timer.stop()
                self._set_rokey_bubbles("listening", "네! 듣고 있어요... 말씀해 주세요.")
            elif state == "TRANSCRIBING":
                self._bubble_reset_timer.stop()
                self._set_rokey_bubbles("thinking", "말씀을 인식하고 있어요...")
            elif state in ("LISTENING_WAKEWORD", "MIC_IDLE") and getattr(self, "_bubble_mode", "") == "listening":
                self._reset_bubbles_to_idle()

        def _on_bubble_transcript(self, text: str) -> None:
            if _is_interrupt_phrase(text):
                self._bubble_reset_timer.stop()
                self._set_rokey_bubbles("idle", "안내를 중단했어요. 필요할 때 다시 불러주세요.")
                self._bubble_reset_timer.start(3000)
                return
            self._bubble_reset_timer.stop()
            self._set_rokey_bubbles("thinking", f'"{text}"\n로키가 확인하고 있어요...')

        def _on_bubble_voice_error(self, err: str) -> None:
            self._bubble_reset_timer.stop()
            short_msg = "음성이 잘 들리지 않았어요. 다시 불러주세요!" if "감지되지" in err else err
            self._set_rokey_bubbles("error", short_msg)
            self._bubble_reset_timer.start(3500)

        def _sync_agent_tts_volume(self) -> None:
            if hasattr(self, "ros_bridge"):
                vol = max(0, min(100, int(getattr(self, "tts_volume", 85))))
                self.ros_bridge.send_agent_command(f"TTS_VOLUME:{vol}")

        def _on_bubble_agent_status(self, state: str, source: str, text: str, _game_id: str) -> None:
            if state == "IDLE" and source == "SYSTEM":
                self._sync_agent_tts_volume()
            if state == "SPEAKING":
                self._bubble_reset_timer.stop()
                if source == "EVENT_BRIEFING" and text:
                    self._set_rokey_bubbles("reply", text, tag="📢 로키 중계")
            elif state == "IDLE" and self._bubble_mode in ("reply", "thinking"):
                self._bubble_reset_timer.start(5000)

        def _on_bubble_agent_reply(self, success: bool, reply_text: str, error_reason: str) -> None:
            self._bubble_reset_timer.stop()
            if success:
                self._set_rokey_bubbles("reply", reply_text, tag="💬 로키 답변")
                self._bubble_reset_timer.start(10000)
            else:
                self._set_rokey_bubbles("error", error_reason or "응답 생성에 실패했습니다.")
                self._bubble_reset_timer.start(4000)

        def open_settings_dialog(self):
            prev_cam = self._current_cam_settings()
            cur_debug = (
                self._is_cam2_debug_visible()
                if hasattr(self, "_is_cam2_debug_visible")
                else bool(getattr(self, "cam2_debug_enabled", False))
            )
            dlg = SettingsDialog(
                self.res_text,
                self.music_volume,
                self,
                cam_settings=prev_cam,
                on_cam_change=self._apply_cam_settings,
                cam2_debug_enabled=cur_debug,
                on_debug_change=getattr(self, "_set_cam2_debug_enabled", None),
                sfx_volume=int(getattr(self, "sfx_volume", self.music_volume)),
                tts_volume=int(getattr(self, "tts_volume", 85)),
            )
            layout = dlg.layout()
            if layout is not None:
                btn_voice = QPushButton(
                    "🎙 음성 대시보드 닫기" if self.rokey_dock.isVisible() else "🎙 음성 대시보드 열기",
                    dlg,
                )
                btn_voice.setStyleSheet(
                    "background-color: #1e293b; color: #f8fafc; font-weight: bold; padding: 7px; border-radius: 5px;"
                )

                def _toggle_voice_dock():
                    show = not self.rokey_dock.isVisible()
                    self.rokey_dock.setVisible(show)
                    if show:
                        self.rokey_dock.raise_()
                        self.resizeDocks([self.rokey_dock], [self.DOCK_WIDTH], Qt.Horizontal)
                    gw, gh = self._current_game_wh()
                    self._apply_integrated_window_size(gw, gh)
                    btn_voice.setText("🎙 음성 대시보드 닫기" if show else "🎙 음성 대시보드 열기")

                btn_voice.clicked.connect(_toggle_voice_dock)
                layout.insertWidget(max(0, layout.count() - 1), btn_voice)

                hud = self.native_hud
                btn_debug = QPushButton("🐞 디버깅창 숨기기" if hud.enabled else "🐞 디버깅창 보기", dlg)
                btn_debug.setStyleSheet(
                    "background-color: #1e293b; color: #f8fafc; font-weight: bold; padding: 7px; border-radius: 5px;"
                )

                def _toggle_debug_hud():
                    hud.set_enabled(not hud.enabled)
                    dlg.reject()

                btn_debug.clicked.connect(_toggle_debug_hud)
                layout.insertWidget(max(0, layout.count() - 1), btn_debug)

            if dlg.exec_() == QDialog.Accepted:
                res_str, w, h, _new_vol = dlg.selected_settings()
                audio_cfg = dlg.selected_audio_settings()
                cam_cfg = dlg.selected_cam_settings()
                self.res_text = res_str
                self.apply_window_size(w, h)
                self._apply_audio_settings(**audio_cfg)
                self.cam_brightness = int(cam_cfg["brightness"])
                self.cam_auto_exposure = bool(cam_cfg["auto_exposure"])
                self.cam_exposure = int(cam_cfg["exposure"])
                self._apply_cam_settings(cam_cfg)
                self.cam2_debug_enabled = (
                    self._is_cam2_debug_visible()
                    if hasattr(self, "_is_cam2_debug_visible")
                    else dlg.selected_debug_enabled()
                )
                self._save_user_settings()
            else:
                self._apply_cam_settings(prev_cam)

        def _apply_integrated_window_size(self, game_w: int, game_h: int) -> None:
            screen = QGuiApplication.primaryScreen()
            avail = screen.availableGeometry() if screen is not None else None
            dock_extra = self.DOCK_WIDTH if (hasattr(self, "rokey_dock") and not self.rokey_dock.isFloating() and self.rokey_dock.isVisible()) else 0
            target_w = game_w + dock_extra
            target_h = game_h
            if avail is not None:
                target_w = min(target_w, max(960, avail.width() - 20))
                target_h = min(target_h, max(600, avail.height() - 40))
            self.resize(target_w, target_h)

        def _on_dock_visibility_changed(self, _visible: bool) -> None:
            if not self._is_closing and self.isVisible():
                gw, gh = self._current_game_wh()
                self._apply_integrated_window_size(gw, gh)
            QTimer.singleShot(20, getattr(self, "_reposition_overlays", lambda: None))
            QTimer.singleShot(20, getattr(self, "_reposition_play_hud", lambda: None))
            if self.stack.currentWidget() is self.lobby_page:
                QTimer.singleShot(20, self._layout_lobby_widgets)
            elif self.stack.currentWidget() is self.setup_page:
                QTimer.singleShot(20, self._position_setup_character)

        def apply_window_size(self, w: int, h: int):
            self._stop_all_animations()
            self._apply_integrated_window_size(w, h)
            QTimer.singleShot(30, getattr(self, "_reposition_overlays", lambda: None))
            QTimer.singleShot(30, getattr(self, "_reposition_play_hud", lambda: None))
            if self.stack.currentWidget() is self.lobby_page:
                QTimer.singleShot(30, self._play_lobby_intro_animation)
            elif self.stack.currentWidget() is self.setup_page:
                QTimer.singleShot(30, self._position_setup_character)

        def _current_game_id(self) -> str:
            active_gid = getattr(self, "_active_play_game_id", None)
            if (
                active_gid
                and hasattr(self, "stack")
                and hasattr(self, "play_page")
                and self.stack.currentWidget() is self.play_page
            ):
                return active_gid
            return self.rokey_dashboard.game_id_input.text().strip() or self.rokey_dashboard.current_game_id

        def _start_new_game_session(self) -> str:
            self._session_seq += 1
            new_id = f"game_{time.strftime('%Y%m%d_%H%M%S')}_{self._session_seq:02d}"
            self._active_play_game_id = new_id
            self.rokey_dashboard.current_game_id = new_id
            self.rokey_dashboard.game_id_input.setText(new_id)
            return new_id

        def _fresh_ai_ball_xy(self, target_color: str = "white"):
            """AI 턴에서 최신 물리 카메라 프레임(1.5초 이내)으로 공 좌표를 검증합니다."""
            import math
            import cv2
            import numpy as np

            max_age = 1.5
            max_diff = 25.0
            half = float(self.size_mm) / 2.0
            now = time.monotonic()
            cameras = (self.cam, getattr(self, "cam2", None))
            if self.swap_webcams:
                cameras = cameras[::-1]
            corners = (self.pts, getattr(self, "pts2", []))
            dst = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])
            want_orange = str(target_color).lower() in ("orange", "purple", "cyan", "ai")
            prior_ref = (
                getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
                if want_orange
                else self.locked_ball_xy_mm
            )
            detections = {}
            for i, (camera, pts) in enumerate(zip(cameras, corners)):
                if camera is None or len(pts) != 4:
                    continue
                sample = getattr(camera, "_fresh_bgr_sample", None)
                if sample is not None:
                    frame, received = sample
                else:
                    frame = getattr(camera, "latest_bgr", None)
                    received = float(getattr(camera, "last_frame_monotonic", 0.0) or 0.0)
                if frame is None or received <= 0.0 or not (0.0 <= now - received <= max_age):
                    continue
                try:
                    matrix = cv2.getPerspectiveTransform(np.float32(pts), dst)
                    if not np.isfinite(matrix).all() or abs(np.linalg.det(matrix)) < 1e-12:
                        continue
                    warped = cv2.warpPerspective(
                        frame, matrix, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                    )
                    if i == 0:
                        xy, found, px, *_ = self._detect_scene(warped, track_gates=False)
                        if want_orange:
                            xy = getattr(self, "_latest_c1_orange_xy", prior_ref)
                            found = bool(getattr(self, "_latest_c1_orange_found", False))
                            px = getattr(self, "_latest_c1_orange_px", None)
                    else:
                        old_px = getattr(self, "_latest_b2_warp_px", None)
                        try:
                            xy, found, px = self._detect_ball_on_cam2(warped)
                        finally:
                            self._latest_b2_warp_px = old_px
                        if want_orange:
                            xy = getattr(self, "_latest_c2_orange_xy", prior_ref)
                            found = bool(getattr(self, "_latest_c2_orange_found", False))
                            px = getattr(self, "_latest_c2_orange_px", None)
                        if found:
                            ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
                            xy = (float(xy[0]) + ox, float(xy[1]) + oy)
                    if not found or px is None:
                        continue
                    if want_orange:
                        cam_conf = float(getattr(self, "_last_ai_ball_conf_c2" if i == 1 else "_last_ai_ball_conf_c1", 1.0))
                    else:
                        cam_conf = float(getattr(self, "_last_ball_conf_c2" if i == 1 else "_last_ball_conf_c1", 1.0))
                    if cam_conf < 0.42:
                        continue
                    x, y = map(float, xy)
                    if not (math.isfinite(x) and math.isfinite(y) and abs(x) <= half and abs(y) <= half):
                        continue
                    if not (0.0 <= time.monotonic() - received <= max_age):
                        continue
                    detections[i] = (x, y)
                except (cv2.error, ValueError, TypeError, ArithmeticError, IndexError):
                    continue
            if not detections:
                return None
            if 0 in detections and 1 in detections:
                if math.dist(detections[0], detections[1]) <= max_diff:
                    xy = (
                        0.5 * (detections[0][0] + detections[1][0]),
                        0.5 * (detections[0][1] + detections[1][1]),
                    )
                else:
                    d0 = math.dist(detections[0], prior_ref)
                    d1 = math.dist(detections[1], prior_ref)
                    if min(d0, d1) > max_diff:
                        return None
                    xy = detections[0] if d0 <= d1 else detections[1]
            else:
                xy = detections[1] if 1 in detections else detections[0]
            if self.stack.currentWidget() is self.play_page and self.turn_phase == "AIMING":
                if math.dist(xy, prior_ref) > max_diff:
                    return None
            return xy

        def _publish_snapshot(self, game_id: str, scan_trigger: str = "TIMER") -> None:
            if not hasattr(self, "ros_bridge"):
                return
            gates = self.locked_gates_pose_mm if self.gates_locked else self.gates_pose_mm
            pole = self.locked_pole_xy_mm if self.gates_locked else self.goal_pole_xy_mm
            in_play = hasattr(self, "play_page") and self.stack.currentWidget() is self.play_page
            use_locked_ball = in_play and getattr(self, "turn_phase", "") != "WAIT_SETTLE"
            is_dual = self.game_mode == "AI_VS_HUMAN"
            is_ai_now = is_dual and getattr(self, "current_turn_type", "HUMAN") == "AI_BOT"

            if use_locked_ball:
                if is_ai_now and getattr(self, "turn_phase", "") == "BALL_ROLLING":
                    ball_xy = self.locked_ball_xy_mm
                elif getattr(self, "turn_phase", "") == "BALL_ROLLING":
                    ball_xy = getattr(self, "roll_end_xy_mm", self.locked_ball_xy_mm)
                else:
                    ball_xy = self.locked_ball_xy_mm
            else:
                ball_xy = self.ball_xy_mm
            ball_ok = True if use_locked_ball else self.ball_found

            if is_dual:
                if use_locked_ball:
                    if is_ai_now and getattr(self, "turn_phase", "") == "BALL_ROLLING":
                        ai_xy = getattr(self, "roll_end_xy_mm", getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0)))
                    else:
                        ai_xy = getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
                else:
                    ai_xy = getattr(self, "ai_ball_xy_mm", (120.0, -120.0))
                ai_ok = True if use_locked_ball else bool(getattr(self, "ai_ball_found", False))
            else:
                ai_xy, ai_ok = (0.0, 0.0), False

            if (self.game_mode == "AI_SOLO" or (is_dual and is_ai_now)) and hasattr(self, "get_logical_cam_streams"):
                _, real1, _, _, real2, _ = self.get_logical_cam_streams()
                if real1 or real2:
                    fresh_xy = self._fresh_ai_ball_xy(target_color=("purple" if is_dual else "white"))
                    now_hold = time.monotonic()
                    if fresh_xy is not None:
                        if is_dual:
                            ai_xy = fresh_xy
                            ai_ok = True
                        else:
                            ball_xy = fresh_xy
                            ball_ok = True
                        self._ball_hold_ts = now_hold
                    elif self.turn_phase == "AIMING":
                        # 채/로봇팔 가림 시 엉뚱한 위치를 잡지 않고 직전 고신뢰 확정 좌표로 고정(Occlusion Hold)
                        known = bool(
                            getattr(self, "ai_ever_ball_found", False) or getattr(self, "ai_ball_found", False)
                            if is_dual
                            else (getattr(self, "ever_ball_found", False) or getattr(self, "ball_found", False))
                        )
                        robot_near = str(getattr(self, "_robot_state", "IDLE")).upper() in (
                            "MOVING", "ALIGNING", "SWINGING", "STRIKING", "EXECUTING", "READY_FOR_GESTURE"
                        )
                        hold_age = now_hold - float(getattr(self, "_ball_hold_ts", 0.0) or 0.0)
                        if known and (robot_near or hold_age <= 12.0 or getattr(self, "_pending_ai_shot", None) is not None):
                            if is_dual:
                                ai_xy = getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))
                                ai_ok = True
                            else:
                                ball_xy = self.locked_ball_xy_mm
                                ball_ok = True
                        else:
                            if is_dual:
                                ai_ok = False
                            else:
                                ball_ok = False

            surf_z = self._surface_z_mm(ball_xy[0], ball_xy[1]) if ball_ok else 0.0
            if is_dual:
                ai_z = self._surface_z_mm(ai_xy[0], ai_xy[1]) if ai_ok else 0.0
                balls_payload = [
                    {"ball_id": "b_white", "color": "WHITE", "xy": ball_xy, "z": surf_z, "found": ball_ok},
                    {"ball_id": "b_red", "color": "ORANGE", "xy": ai_xy, "z": ai_z, "found": ai_ok},
                ]
                self.ros_bridge.publish_field_scan(
                    game_id=game_id,
                    ball_xy_mm=ball_xy,
                    ball_found=ball_ok,
                    gates_pose_mm=gates,
                    pole_xy_mm=pole,
                    scan_trigger=scan_trigger,
                    ball_surface_z_mm=surf_z,
                    balls=balls_payload,
                )
                return

            self.ros_bridge.publish_field_scan(
                game_id=game_id,
                ball_xy_mm=ball_xy,
                ball_found=ball_ok,
                gates_pose_mm=gates,
                pole_xy_mm=pole,
                scan_trigger=scan_trigger,
                ball_surface_z_mm=surf_z,
            )

        def _publish_current_state(self, status: str) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            gid = self._current_game_id()
            p_type = self.current_turn_type if self.game_mode in ("AI_VS_HUMAN", "AI_SOLO") else "HUMAN"
            p_id = "bot_m0609" if p_type == "AI_BOT" else "player_1"
            diff = str(getattr(self, "ai_difficulty", "NORMAL") or "NORMAL").upper()
            sig = (
                gid,
                self.game_mode,
                status,
                int(self.turn_number),
                p_type,
                int(self.score),
                int(self.next_target_stage),
                int(self.ai_score),
                int(self.ai_target_stage),
                diff,
            )
            now = time.monotonic()
            if sig == self._last_state_sig and (now - getattr(self, "_last_state_pub_ts", 0.0)) < 1.0:
                return
            self._last_state_sig = sig
            self._last_state_pub_ts = now
            self.ros_bridge.publish_game_state(
                game_id=gid,
                status=status,
                turn_number=int(self.turn_number),
                white_score=int(self.score),
                white_gate_progress=int(self.next_target_stage),
                current_player_id=p_id,
                current_player_type=p_type,
                game_mode=self.game_mode,
                red_score=int(self.ai_score),
                red_gate_progress=int(self.ai_target_stage),
                difficulty=diff,
            )

        def _begin_play_session(self, trigger: str, msg_text: str) -> None:
            gid = self._start_new_game_session()
            self._last_state_sig = None
            self._ball_hold_ts = time.monotonic()
            is_ai_turn = self.game_mode in ("AI_VS_HUMAN", "AI_SOLO") and self.current_turn_type == "AI_BOT"
            self._last_announced_turn = (gid, int(self.turn_number), str(self.current_turn_type))
            p_id = "bot_m0609" if is_ai_turn else "player_1"
            if hasattr(self, "ros_bridge"):
                pole = self.locked_pole_xy_mm if self.gates_locked else self.goal_pole_xy_mm
                self._publish_snapshot(gid, scan_trigger=trigger)
                self.ros_bridge.publish_game_event(
                    event_type="TURN_STARTED",
                    game_id=gid,
                    player_id=p_id,
                    message=msg_text,
                    extra={"goal_pole": {"x": float(pole[0]), "y": float(pole[1])}},
                )
            init_status = "PAUSED" if getattr(self, "turn_phase", "") == "HAZARD_HOLD" else "PLAYING"
            self._publish_current_state(init_status)
            self.rokey_dashboard.append_log("시스템", f"새 경기 DB 세션 시작 ({self.game_mode}): {gid}")

        def toggle_turn_owner(self):
            super().toggle_turn_owner()
            if self.game_mode not in ("AI_VS_HUMAN", "AI_SOLO"):
                return
            self._sync_gesture_lock()
            self._announce_turn_if_changed()

        def enter_game_play_page(self):
            if not super().enter_game_play_page():
                if hasattr(self, "setup_page") and self.stack.currentWidget() is self.setup_page:
                    self._on_terrain_scan_pose_requested()
                return
            self._start_gesture_session()
            if self.game_mode == "AI_SOLO":
                msg = "AI 단독 필드 테스트를 시작합니다! 공 좌표를 분석해 첫 샷을 계산합니다."
            elif self.game_mode == "AI_VS_HUMAN":
                msg = (
                    "AI 대결을 시작합니다! AI 선공으로 전략을 계산합니다."
                    if self.current_turn_type == "AI_BOT"
                    else "AI 대결을 시작합니다! 도전자님 선공입니다."
                )
            else:
                msg = "연습 경기를 시작합니다. 제1게이트를 향해 조준해 보세요!"
            self._begin_play_session("GAME_START", msg)

        def reset_game_progress(self):
            self._pending_ai_shot = None
            self._robot_shot_done = False
            super().reset_game_progress()
            self._sync_gesture_lock()
            self._begin_play_session(
                "ROUND_RESET",
                "라운드가 초기화되었습니다. 제1게이트부터 다시 시작합니다.",
            )

        def _on_gate_progressed(self, prev_stage: int, is_ai_turn: bool) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            gid = self._current_game_id()
            pid = "bot_m0609" if is_ai_turn else "player_1"
            cur_score = self.ai_score if is_ai_turn else self.score
            who = "로키 봇" if is_ai_turn else "도전자님"
            if prev_stage in (1, 2, 3):
                self.rokey_dashboard.append_log("득점", f"{who} 제{prev_stage}게이트 통과 · {cur_score}/5점")
                self.ros_bridge.publish_game_event(
                    event_type="GATE_PASS",
                    game_id=gid,
                    player_id=pid,
                    score_points=1,
                    message=f"축하합니다! {who}이 제{prev_stage}게이트를 통과해 현재 {cur_score}점입니다!",
                    extra={"target_gate": prev_stage},
                )
                self._publish_current_state("PLAYING")
            elif prev_stage == 4:
                self.rokey_dashboard.append_log("득점", f"{who} 골스틱 명중 · {cur_score}/5점")
                self.ros_bridge.publish_game_event(
                    event_type="GOAL_POLE",
                    game_id=gid,
                    player_id=pid,
                    score_points=2,
                    message=f"골폴 명중! {who}이 최종 {cur_score}점으로 완주에 성공했습니다!",
                )
                self._publish_current_state("FINISHED")

        def _on_timer(self):
            if (
                not self._is_closing
                and not self._is_transitioning
                and getattr(self, "turn_phase", "") == "AIMING"
            ):
                if self._is_ai_turn():
                    pending = getattr(self, "_pending_ai_shot", None)
                    if pending is not None:
                        now_ts = time.monotonic()
                        ready_at = pending.get("ready_at")
                        fallback_at = pending.get("fallback_at")
                        if ready_at is not None:
                            rem = max(0.0, float(ready_at) - now_ts)
                            if rem > 0.0:
                                if hasattr(self, "lbl_top_banner"):
                                    self.lbl_top_banner.setText(f"⛳ 로봇 이동 완료! {rem:.1f}초 후 캐릭터 샷...")
                                    self.lbl_top_banner.show()
                            else:
                                self._pending_ai_shot = None
                                self.apply_ai_shot_command(pending["aim_deg"], pending["power_percent"])
                        elif fallback_at is not None and now_ts >= float(fallback_at):
                            self._pending_ai_shot = None
                            self.apply_ai_shot_command(pending["aim_deg"], pending["power_percent"])
                elif getattr(self, "current_turn_type", "HUMAN") == "HUMAN":
                    now_ts = time.monotonic()
                    held = getattr(self, "_held_actions", set())
                    input_busy = (
                        bool({"aim_l", "aim_r"} & held)
                        or (now_ts - self._last_input_aim_ts) < 0.65
                        or now_ts < getattr(self, "_awaiting_robot_sync_until", 0.0)
                    )
                    if self._target_robot_aim_deg is not None and not self._robot_is_jogging and not input_busy:
                        diff = ((self._target_robot_aim_deg - float(self.aim_yaw_deg) + 180.0) % 360.0) - 180.0
                        if abs(diff) >= 0.05:
                            step = diff if abs(diff) < 0.25 else diff * 0.45
                            self.aim_yaw_deg = (float(self.aim_yaw_deg) + step) % 360.0
                            self._aim_dirty = True
                        else:
                            self.aim_yaw_deg = float(self._target_robot_aim_deg) % 360.0
                            if self._aligned_base_aim_deg is not None:
                                rel_deg = ((self.aim_yaw_deg - self._aligned_base_aim_deg + 180.0) % 360.0) - 180.0
                                self._shared_rz_cmd = max(-MAX_RZ_DEG, min(MAX_RZ_DEG, -rel_deg))
                            self._target_robot_aim_deg = None
                    if self._aim_dirty and hasattr(self, "_sync_address_rig_and_guide"):
                        self._aim_dirty = False
                        self._sync_address_rig_and_guide()
                        self._apply_striking_perspective_camera()
            super()._on_timer()
            if self._is_closing or self._is_transitioning or not hasattr(self, "ros_bridge"):
                return
            current_widget = self.stack.currentWidget()
            if current_widget not in (self.setup_page, self.play_page):
                return
            now = time.monotonic()
            if now - self._last_ros_pub_ts < 0.2:
                return
            self._last_ros_pub_ts = now

            gid = self._current_game_id()
            self._publish_snapshot(gid, scan_trigger="TIMER")
            active_stage = self._active_stage()
            cur_phase = getattr(self, "turn_phase", "")
            status = (
                "FINISHED"
                if (active_stage > 4 or cur_phase == "GAME_CLEAR")
                else (
                    "PAUSED"
                    if cur_phase == "HAZARD_HOLD"
                    else ("PLAYING" if current_widget is self.play_page else "READY")
                )
            )
            self._publish_current_state(status)

        def eventFilter(self, obj, event):
            hud = getattr(self, "native_hud", None)
            chat = getattr(self, "self_chat_overlay", None)
            if event.type() in (
                QEvent.KeyPress,
                QEvent.KeyRelease,
                QEvent.ShortcutOverride,
                QEvent.InputMethod,
                QEvent.Wheel,
            ):
                focus = QApplication.focusWidget()
                for panel in (hud, chat):
                    if panel is not None and (
                        (isinstance(obj, QWidget) and (obj is panel or panel.isAncestorOf(obj)))
                        or (focus is not None and (focus is panel or panel.isAncestorOf(focus)))
                    ):
                        self._held_actions.clear()
                        return False
            # ROKEY 채팅 입력창에 포커스가 있을 때는 원본 게임의 S/Space/방향키 가로채기 우회
            if event.type() in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride, QEvent.InputMethod):
                if isinstance(QApplication.focusWidget(), QLineEdit):
                    return QMainWindow.eventFilter(self, obj, event)
            return super().eventFilter(obj, event)

        def closeEvent(self, event) -> None:
            if hasattr(self, "_startup_scan_timer"):
                self._startup_scan_timer.stop()
            if not self._shutdown_plant_scan():
                event.ignore()
                return
            self._stop_gesture_session()
            if hasattr(self, "gesture_window"):
                self.gesture_window.close()
            self.voice_worker.stop()
            self.ros_bridge.stop()
            self.voice_worker.wait(2000)
            self.ros_bridge.wait(2000)
            super().closeEvent(event)
            if rclpy.ok():
                try:
                    rclpy.shutdown()
                except Exception:
                    pass

    if sim_mode:
        from gateball_gui.pc_sim import create_sim_window

        return create_sim_window(game_module, IntegratedGameWindow)
    return IntegratedGameWindow()


def _load_stylesheet() -> str:
    qss_path = Path(__file__).resolve().parent / "ui" / "style.qss"
    if qss_path.is_file():
        return qss_path.read_text(encoding="utf-8")
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="M0609 Mini Gateball GUI")
    parser.add_argument(
        "--mode",
        choices=("auto", "game", "dashboard", "sim"),
        default="auto",
        help="auto: gameqt/game.py 우측 도킹 연동 우선, sim: 카메라·로봇 없는 PC 시뮬레이션, dashboard: 경량 대시보드 단독 실행",
    )
    args, qt_args = parser.parse_known_args()

    if "cv2" in os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", ""):
        os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _SYS_QT_PLUGINS or ""
    app = QApplication([sys.argv[0]] + qt_args)
    qss = _load_stylesheet()
    print(f"[gateball_gui] mode={args.mode}, entry={__file__}, qpa={app.platformName()}", flush=True)

    window = None
    if args.mode in ("auto", "game", "sim"):
        try:
            window = _launch_integrated_game_window(dock_stylesheet=qss, sim_mode=(args.mode == "sim"))
            if window is None and args.mode in ("game", "sim"):
                raise FileNotFoundError("gameqt/pys/game.py 를 찾지 못했습니다.")
        except Exception as exc:
            if args.mode in ("game", "sim"):
                raise
            import traceback
            print(f"[gateball_gui] gameqt/game.py 연동 생략 -> 대시보드 모드 실행: {exc}", flush=True)
            traceback.print_exc()

    if window is None:
        if qss:
            app.setStyleSheet(qss)
        window = DashboardMainWindow()

    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
