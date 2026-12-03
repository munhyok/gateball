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

from gateball_gui.gesture_worker import GestureWorker
from gateball_gui.ros_bridge import RosBridgeThread
from gateball_gui.self_sync_preview import PreviewReceiver, TEXT as SYNC_TEXT  # AI_SOLO_SYNC_STEP9A
from gateball_gui.ui.dashboard_view import DashboardWidget
from gateball_gui.ui.self_chat_overlay import SelfChatOverlay
from gateball_gui.native_hud import NativeHUD  # AI_SOLO_ENTRY_STEP15
from gateball_gui.ui.gesture_window import CompactGestureControlBar, GestureControlWindow, update_cam_label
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
    for fallback in (Path.home() / "gateball/gameqt", Path.home() / "cobot2_ws/gui"):
        if (fallback / "pys" / "game.py").is_file():
            return fallback / "pys"
        if (fallback / "game.py").is_file():
            return fallback
    return None


def _is_interrupt_phrase(text: str) -> bool:
    norm = re.sub(r"[^가-힣a-z0-9]", "", text.lower())
    return norm in {"로키취소", "헬로로키취소", "로키취소해줘", "로키취소해주세요"}


def _wire_voice_and_ros(
    dashboard: DashboardWidget,
    ros_bridge: RosBridgeThread,
    voice_worker: VoiceWorker,
) -> None:
    dashboard.ask_requested.connect(ros_bridge.ask_agent)
    dashboard.wakeword_toggled.connect(voice_worker.set_wakeword_enabled)
    dashboard.ptt_clicked.connect(voice_worker.trigger_ptt)
    dashboard.cancel_tts_clicked.connect(lambda: ros_bridge.send_agent_command("CANCEL_TTS"))
    dashboard.reset_memory_clicked.connect(lambda: ros_bridge.send_agent_command("RESET_MEMORY"))

    def _populate_mics() -> None:
        devices = list_input_devices()
        dashboard.set_mic_devices(devices, voice_worker._current_device())
        dashboard.append_debug_log(f"입력 마이크 {max(0, len(devices) - 1)}개 검색됨")

    _populate_mics()
    dashboard.mic_device_selected.connect(voice_worker.set_input_device)
    dashboard.mic_refresh_requested.connect(_populate_mics)

    voice_worker.state_changed.connect(dashboard.set_mic_state)  # AI_SOLO_BARGE_IN_STEP16
    voice_worker.interrupt_requested.connect(lambda token: ros_bridge.send_agent_command("BARGE_IN:" + token))
    voice_worker.interrupt_finished.connect(lambda token: ros_bridge.send_agent_command("BARGE_END:" + token))
    voice_worker.wakeword_detected.connect(
        lambda: (
            dashboard.append_log("시스템", "'안녕하세요' 감지됨 — 말씀해 주세요."),
        )
    )

    def _on_voice_text(text: str, token: str) -> None:
        if _is_interrupt_phrase(text):
            ros_bridge.send_agent_command("CANCEL_TTS")
            ros_bridge.send_agent_command("BARGE_END:" + token)
            dashboard.append_log("시스템", f"중단 명령 감지: {text}")
            return
        game_id = dashboard.game_id_input.text().strip()
        dashboard.append_log("나(음성)", text)
        ros_bridge.ask_agent(text, game_id, "VOICE:" + token)

    voice_worker.voice_question_ready.connect(_on_voice_text)
    voice_worker.error_occurred.connect(lambda err: dashboard.append_log("음성 오류", err))
    voice_worker.error_occurred.connect(lambda err: dashboard.append_debug_log(f"오류: {err}"))
    voice_worker.debug_log.connect(dashboard.append_debug_log)
    voice_worker.audio_telemetry.connect(dashboard.update_audio_telemetry)

    def _on_status(state: str, source: str, text: str, game_id: str) -> None:
        if source == "BARGE_ACK":
            if voice_worker.acknowledge_interrupt(text):
                dashboard.set_agent_status("IDLE", "BARGE_ACK", "", game_id)
            return
        voice_worker.set_agent_speaking(state == "SPEAKING")
        dashboard.set_agent_status(state, source, text, game_id)

    def _on_reply(success: bool, reply_text: str, error_reason: str) -> None:
        if success:
            dashboard.append_log("로키", reply_text)
        else:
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


def _launch_integrated_game_window(dock_stylesheet: str = "") -> Optional[QMainWindow]:
    gui_dir = _find_original_gui_dir()
    if gui_dir is None:
        return None
    if str(gui_dir) not in sys.path:
        sys.path.insert(0, str(gui_dir))

    from game import SandGolfGameWindow
    try:
        from camera_dialogs import SettingsDialog
    except ImportError:
        from game import SettingsDialog

    class IntegratedGameWindow(SandGolfGameWindow):
        """gameqt/game.py를 상속해 우측 도킹 패널(설정에서 열기)과 골퍼 말풍선·ROS 2를 연동한 통합 창."""

        DOCK_WIDTH = 400
        IDLE_PROMPT_TEXT = '"안녕하세요"라고 불러주세요'

        def __init__(self) -> None:
            self._use_external_ros_depth = True
            super().__init__()
            self._last_ros_pub_ts = 0.0
            self._self_sync_preview = PreviewReceiver()
            self._last_state_sig = None
            self._session_seq = 0
            self._bubble_mode = "idle"
            self._robot_state = "IDLE"
            self._robot_approach_ready = False
            self._align_requested_in_rolling = False
            self._last_announced_turn = None
            self._robot_rz_deg: Optional[float] = None
            self._target_robot_aim_deg: Optional[float] = None
            self._aim_dirty = False
            self._last_gesture_ui_ts = 0.0
            self._last_robot_aim_ts = 0.0
            self._last_kb_aim_ts = 0.0
            self._virtual_kb_rz = 0.0
            self._last_kb_pub_ts = 0.0
            self._last_gesture_rz_val: Optional[float] = None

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

            self.ros_bridge = RosBridgeThread(self, depth_callback=self.cam._on_depth)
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
            self.self_chat_overlay = SelfChatOverlay(self)  # AI_SOLO_CHAT_OVERLAY_STEP7A
            self.native_hud = NativeHUD(self)

            # setFixedSize를 해제해 우측 도킹 패널 열기/닫기 시 함께 리사이즈되도록 조정
            self.setMinimumSize(960, 600)
            self.setMaximumSize(16777215, 16777215)
            gw, gh = self._current_game_wh()
            self._apply_integrated_window_size(gw, gh)

            self.ros_bridge.start()
            self.voice_worker.start()
            # 한국어 호출어 상시 감시 기본 활성화
            self.rokey_dashboard.wakeword_btn.setChecked(True)
            self._set_rokey_bubbles("idle", self.IDLE_PROMPT_TEXT)

        def _reposition_play_hud(self):
            super()._reposition_play_hud()
            chat = getattr(self, "self_chat_overlay", None)
            if chat is not None:
                chat.reposition()
            hud = getattr(self, "native_hud", None)
            if hud is not None: hud.reposition()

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
                papa_x = self.lbl_papa.x()
                papa_y = self.lbl_papa.y()
                # 인트로 애니메이션 중에는 최종 목표 x 기준 근처로 배치
                if papa_y > ph - 40:
                    papa_x = (pw - self.lbl_papa.width()) // 2 - 30
                    papa_y = max(120, ph - self.lbl_papa.height() - 86)
                bw = self.lobby_rokey_bubble.width()
                bh = self.lobby_rokey_bubble.height()
                bx = min(max(16, papa_x + self.lbl_papa.width() - 24), max(16, pw - bw - 20))
                by = min(max(120, papa_y + 18), max(120, ph - bh - 92))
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
            QTimer.singleShot(30, self._position_floating_bubbles)

        def _back_to_lobby(self):
            self._stop_gesture_session()
            super()._back_to_lobby()

        def _wire_gesture_signals(self) -> None:
            self.gesture_worker.frame_ready.connect(self._on_gesture_frame_ready)
            self.gesture_worker.rz_changed.connect(self.ros_bridge.publish_gesture_rz)
            self.gesture_worker.rz_changed.connect(self._on_gesture_rz_for_ui)
            self.gesture_worker.swing_triggered.connect(self.ros_bridge.publish_gesture_swing)
            self.gesture_worker.swing_triggered.connect(self._on_gesture_swing_for_ui)
            self.gesture_worker.error_occurred.connect(
                lambda msg: self._on_robot_status_received("ERROR", msg)
            )
            for ctrl in (self.compact_gesture_bar, self.gesture_window):
                ctrl.recalibrate_requested.connect(self.gesture_worker.recalibrate)
                ctrl.reset_zero_requested.connect(self.gesture_worker.reset_rz_zero)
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
                self.gesture_worker.clear_alerts_for_recover()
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

        def _on_terrain_scan_pose_requested(self) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            self.ros_bridge.publish_terrain_scan_pose_request()
            self._on_robot_status_received("MOVING", "지형 스캔 고정 포즈로 이동 요청")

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
            self.ros_bridge.publish_align_request(aim_deg, ball_xy_mm=ball_xy, surface_z_mm=surf_z)
            self._on_robot_status_received("MOVING", f"공 뒤 정렬 요청 ({aim_deg:.1f}°)")

        def _on_gesture_rz_for_ui(self, rz_val: float) -> None:
            val = float(rz_val)
            prev = self._last_gesture_rz_val
            self._last_gesture_rz_val = val
            if getattr(self, "turn_phase", "") != "AIMING" or getattr(self, "current_turn_type", "HUMAN") != "HUMAN":
                return
            # 모션 노드가 연결되어 /robot/aim_feedback을 송출 중이면 실제 로봇 Rz 피드백이 캐릭터 회전을 주도
            if (time.monotonic() - self._last_robot_aim_ts) < 0.6:
                return
            if prev is None:
                return
            delta = val - prev
            if abs(delta) < 1e-4:
                return
            # 제스처 LEFT(delta < 0)일 때 게임 조준각(aim_yaw_deg)이 + 방향(◀ 좌회전)으로 돌아가도록 부호 보정
            self.aim_yaw_deg = (float(getattr(self, "aim_yaw_deg", 0.0)) - delta) % 360.0
            self._aim_dirty = True

        def _on_robot_aim_received(self, rz_deg: float, aim_deg: float, _jogging: bool) -> None:
            self._robot_rz_deg = float(rz_deg)
            now = time.monotonic()
            self._last_robot_aim_ts = now
            if getattr(self, "turn_phase", "") != "AIMING" or getattr(self, "current_turn_type", "HUMAN") != "HUMAN":
                return
            held = getattr(self, "_held_actions", set())
            if ("aim_l" in held or "aim_r" in held) or (now - self._last_kb_aim_ts) < 0.35:
                return
            self._target_robot_aim_deg = float(aim_deg) % 360.0

        def _on_keyboard_aim_changed(self, aim_delta_deg: float) -> None:
            if getattr(self, "turn_phase", "") != "AIMING" or getattr(self, "current_turn_type", "HUMAN") != "HUMAN":
                return
            now = time.monotonic()
            self._last_kb_aim_ts = now
            self._virtual_kb_rz -= float(aim_delta_deg)
            if hasattr(self, "ros_bridge") and (now - self._last_kb_pub_ts) >= 0.05:
                self._last_kb_pub_ts = now
                self.ros_bridge.publish_gesture_rz(self._virtual_kb_rz)

        def _on_gesture_swing_for_ui(self, _swing_deg: float) -> None:
            if getattr(self, "turn_phase", "") == "AIMING" and getattr(self, "current_turn_type", "HUMAN") == "HUMAN":
                self._trigger_player_shot(from_ai=False, from_gesture=True)

        def _on_robot_status_received(self, state: str, message: str) -> None:
            self._robot_state = str(state or "IDLE").upper()
            if self._robot_state == "READY_FOR_GESTURE":
                self._robot_approach_ready = True
            if hasattr(self, "compact_gesture_bar"):
                self.compact_gesture_bar.set_robot_status(state, message)
            if hasattr(self, "gesture_window"):
                self.gesture_window.set_robot_status(state, message)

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

        def _on_phase_changed(self, new_phase: str) -> None:
            self._sync_gesture_lock()
            if new_phase == "HAZARD_HOLD":
                info = getattr(self, "_active_hazard_info", None) or {}
                reason = info.get("reason", "장애물 근처")
                rx, ry = info.get("drop_xy", self.locked_ball_xy_mm)
                msg = f"{reason}로 로봇 접근이 위험해요. 추천 위치 ({rx:.0f}, {ry:.0f})로 공을 옮겨주세요!"
                self._on_robot_status_received("SAFETY_BLOCK", f"{reason} 접근 대기")
                self._set_rokey_bubbles("error", msg, tag="⚠ 충돌 방지 대기")
                self.rokey_dashboard.append_log("안전 대기", msg)
            elif new_phase == "ROBOT_APPROACH":
                if getattr(self, "current_turn_type", "HUMAN") != "AI_BOT":
                    if self._align_requested_in_rolling:
                        self._align_requested_in_rolling = False
                    elif hasattr(self, "ros_bridge"):
                        gid = self._current_game_id()
                        self._publish_snapshot(gid, scan_trigger="ROBOT_APPROACH")
                        self._on_align_robot_to_ball()
            elif new_phase == "AIMING":
                self._target_robot_aim_deg = None
                self._aim_dirty = False
                self._announce_turn_if_changed()
            elif new_phase == "GAME_CLEAR":
                self._publish_current_state("FINISHED")

        def _on_player_shot_fired(self, aim_yaw_deg: float, from_ai: bool = False, from_gesture: bool = False) -> None:
            if not hasattr(self, "ros_bridge"):
                return
            if not from_ai and not from_gesture:
                # 키보드 S/ㄴ 또는 GUI 버튼 스윙 시에도 실제 로봇암 스윙 트리거
                self.ros_bridge.publish_gesture_swing(24.0)

        def _on_ball_settled_for_ros(self, new_ball_xy) -> None:
            self.ball_xy_mm = (float(new_ball_xy[0]), float(new_ball_xy[1]))
            self.ball_found = True
            self.ever_ball_found = True
            self.last_valid_ball_xy_mm = self.ball_xy_mm
            if not hasattr(self, "ros_bridge"):
                return
            gid = self._current_game_id()
            self._publish_snapshot(gid, scan_trigger="BALL_SETTLED")
            mode = getattr(self, "game_mode", "PRACTICE")
            next_is_human = (mode == "PRACTICE") or (
                mode == "AI_VS_HUMAN" and getattr(self, "current_turn_type", "HUMAN") == "AI_BOT"
            )
            cleared = (
                (mode == "AI_SOLO" and self.ai_target_stage > 4)
                or (mode == "PRACTICE" and self.next_target_stage > 4)
                or (mode == "AI_VS_HUMAN" and (self.next_target_stage > 4 or self.ai_target_stage > 4))
            )
            if next_is_human and not cleared:
                hazard = (
                    self._check_ball_hazard_and_recommend(
                        self.ball_xy_mm, getattr(self, "_prev_turn_ball_xy_mm", None)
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
                next_aim = self._suggest_aim_angle_to_next_target(self.ball_xy_mm)
                surf_z = self._surface_z_mm(self.ball_xy_mm[0], self.ball_xy_mm[1])
                self._robot_approach_ready = False
                self._align_requested_in_rolling = True
                self.ros_bridge.publish_align_request(next_aim, ball_xy_mm=self.ball_xy_mm, surface_z_mm=surf_z)
                self._on_robot_status_received("MOVING", f"리플레이 중 다음 공({self.ball_xy_mm[0]:.0f},{self.ball_xy_mm[1]:.0f})으로 이동 요청")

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
            self.ros_bridge.shot_command_received.connect(self._on_ros_shot_command)
            self.ros_bridge.sync_preview_received.connect(self._on_self_sync_preview)

        def _self_sync_key(self):
            if (self._is_closing or self._is_transitioning
                    or self.stack.currentWidget() is not self.play_page
                    or self.game_mode != "AI_SOLO" or self.current_turn_type != "AI_BOT"
                    or self.turn_phase != "AIMING"):
                return None
            gid = self._current_game_id()
            return (gid, int(self.turn_number)) if gid else None

        def _show_self_sync_preview(self, phase):
            text = "[모의 동기화] " + SYNC_TEXT[phase] + " · 실제 타격 없음"
            self.lbl_top_banner.setText(text)
            self.lbl_top_banner.show()
            self.rokey_dashboard.append_log("모의 로봇 상태", text)
            self._reposition_play_hud()

        def _on_self_sync_preview(self, raw):
            if os.environ.get("GATEBALL_SELF_SYNC_MOCK") != "1":
                return
            phase = self._self_sync_preview.receive(raw, self._self_sync_key(), time.time(), time.monotonic())
            if phase:
                self._show_self_sync_preview(phase)

        def _on_ros_shot_command(self, sender: str, player_id: str, aim_deg: float, power_percent: float) -> None:
            if sender != "AI_STRATEGY":
                return
            # Legacy command has no game/turn/shot identity or physical impact acknowledgement.
            if self.game_mode == "AI_SOLO":
                return
            self.apply_ai_shot_command(aim_deg, power_percent)
            self.rokey_dashboard.append_log(
                "AI 봇",
                f"[{player_id}] 조준 {aim_deg:.1f}° / 파워 {power_percent:.1f}% 타격 명령 발행",
            )
            self._bubble_reset_timer.stop()
            self._set_rokey_bubbles(
                "reply",
                f"로키 봇 타격 명령!\n조준 {aim_deg:.1f}° · 파워 {power_percent:.1f}%",
                tag="🤖 AI 전략 샷",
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

        def _on_bubble_agent_status(self, state: str, source: str, text: str, _game_id: str) -> None:
            if state == "SPEAKING":
                self._bubble_reset_timer.stop()
                if source == "STRATEGY_PREVIEW" and text and _game_id == self._current_game_id():  # AI_SOLO_COMMENTARY_STEP8
                    self._set_rokey_bubbles("reply", text, tag="AI 전략 미리보기")
                elif source == "EVENT_BRIEFING" and text:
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
            dlg = SettingsDialog(self.res_text, self.music_volume, self)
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
                btn_debug = QPushButton("디버깅창 숨기기" if hud.enabled else "디버깅창 보기", dlg)
                def toggle_debug():
                    hud.set_enabled(not hud.enabled)
                    dlg.reject()
                btn_debug.clicked.connect(toggle_debug)
                layout.insertWidget(max(0, layout.count() - 1), btn_debug)
                if os.environ.get("GATEBALL_SELF_SYNC_MOCK") == "1" and self.game_mode == "AI_SOLO" and hud.active():
                    btn_map = QPushButton("인식한 맵 PC용 저장", dlg)
                    btn_map.clicked.connect(hud.save_map)
                    layout.insertWidget(max(0, layout.count() - 1), btn_map)

            if dlg.exec_() == QDialog.Accepted:
                res_str, w, h, new_vol = dlg.selected_settings()
                self.res_text = res_str
                self.apply_window_size(w, h)
                self._apply_new_volume(new_vol)
                self._save_user_settings()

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
            return self.rokey_dashboard.game_id_input.text().strip() or self.rokey_dashboard.current_game_id

        def _start_new_game_session(self) -> str:
            self._session_seq += 1
            new_id = f"game_{time.strftime('%Y%m%d_%H%M%S')}_{self._session_seq:02d}"
            self.rokey_dashboard.current_game_id = new_id
            self.rokey_dashboard.game_id_input.setText(new_id)
            return new_id

        # AI_SOLO_FRESH_SCAN_STEP1
        def _fresh_ai_ball_xy(self):
            """Use only recent physical camera frames; never use the dummy or locked ball as a detection."""
            import math
            import cv2
            import numpy as np

            max_age = 0.5  # seconds since a successful local webcam read
            max_diff = 5.0  # provisional mm tolerance, to be validated on the real field
            half = float(self.size_mm) / 2.0
            now = time.monotonic()
            cameras = (self.cam, getattr(self, "cam2", None))
            if self.swap_webcams:
                cameras = cameras[::-1]
            corners = (self.pts, getattr(self, "pts2", []))
            dst = np.float32([[0, 0], [self.warp_size, 0],
                              [self.warp_size, self.warp_size], [0, self.warp_size]])
            detections = {}
            for i, (camera, pts) in enumerate(zip(cameras, corners)):
                sample = getattr(camera, "_fresh_bgr_sample", None)
                if sample is None or len(pts) != 4:
                    continue
                frame, received = sample
                if frame is None or not (0.0 <= now - received <= max_age):
                    continue
                try:
                    matrix = cv2.getPerspectiveTransform(np.float32(pts), dst)
                    if not np.isfinite(matrix).all() or abs(np.linalg.det(matrix)) < 1e-12:
                        continue
                    warped = cv2.warpPerspective(frame, matrix, (self.warp_size, self.warp_size),
                                                 flags=cv2.INTER_LINEAR)
                    if i == 0:
                        xy, found, px, *_ = self._detect_scene(warped, track_gates=False)
                    else:
                        # Preserve CAM2 debug state and do not update fusion offsets.
                        old_px = getattr(self, "_latest_b2_warp_px", None)
                        try:
                            xy, found, px = self._detect_ball_on_cam2(warped)
                        finally:
                            self._latest_b2_warp_px = old_px
                        if found:
                            ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
                            xy = (float(xy[0]) + ox, float(xy[1]) + oy)
                    if not found or px is None:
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
            if 0 in detections and 1 in detections and math.dist(detections[0], detections[1]) > max_diff:
                return None
            xy = detections[1] if 1 in detections else detections[0]
            # During aim, a moved ball must not silently replace the GUI's shot origin.
            if self.stack.currentWidget() is self.play_page and self.turn_phase == "AIMING":
                if math.dist(xy, self.locked_ball_xy_mm) > max_diff:
                    return None
            return xy

        def _publish_snapshot(self, game_id: str, scan_trigger: str = "TIMER") -> None:
            if not hasattr(self, "ros_bridge"):
                return
            gates = self.locked_gates_pose_mm if self.gates_locked else self.gates_pose_mm
            pole = self.locked_pole_xy_mm if self.gates_locked else self.goal_pole_xy_mm
            use_locked_ball = (
                hasattr(self, "play_page")
                and self.stack.currentWidget() is self.play_page
                and getattr(self, "turn_phase", "") != "WAIT_SETTLE"
            )
            if use_locked_ball:
                ball_xy = (
                    getattr(self, "roll_end_xy_mm", self.locked_ball_xy_mm)
                    if getattr(self, "turn_phase", "") == "BALL_ROLLING"
                    else self.locked_ball_xy_mm
                )
            else:
                ball_xy = self.ball_xy_mm
            ball_ok = True if use_locked_ball else self.ball_found
            if self.game_mode == "AI_SOLO":
                ball_xy = self._fresh_ai_ball_xy()
                ball_ok = ball_xy is not None
            surf_z = self._surface_z_mm(ball_xy[0], ball_xy[1]) if ball_ok else 0.0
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
            )
            now = time.monotonic()
            if (sig == self._last_state_sig and now - getattr(self, "_last_state_pub_ts", 0.0) < 1.0):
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
            )

        def _begin_play_session(self, trigger: str, msg_text: str) -> None:
            gid = self._start_new_game_session()
            self._last_state_sig = None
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
            self._publish_current_state("PLAYING")
            self.rokey_dashboard.append_log("시스템", f"새 경기 DB 세션 시작 ({self.game_mode}): {gid}")

        def toggle_turn_owner(self):
            super().toggle_turn_owner()
            if self.game_mode not in ("AI_VS_HUMAN", "AI_SOLO"):
                return
            self._sync_gesture_lock()
            self._announce_turn_if_changed()

        def enter_game_play_page(self):
            super().enter_game_play_page()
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
                and getattr(self, "current_turn_type", "HUMAN") == "HUMAN"
            ):
                now_ts = time.monotonic()
                held = getattr(self, "_held_actions", set())
                kb_busy = bool({"aim_l", "aim_r"} & held) or (now_ts - self._last_kb_aim_ts) < 0.35
                if self._target_robot_aim_deg is not None and not kb_busy:
                    diff = ((self._target_robot_aim_deg - float(self.aim_yaw_deg) + 180.0) % 360.0) - 180.0
                    if abs(diff) >= 0.05:
                        step = diff if abs(diff) < 0.25 else diff * 0.45
                        self.aim_yaw_deg = (float(self.aim_yaw_deg) + step) % 360.0
                        self._aim_dirty = True
                if self._aim_dirty and hasattr(self, "_sync_address_rig_and_guide"):
                    self._aim_dirty = False
                    self._sync_address_rig_and_guide()
                    self._apply_striking_perspective_camera()
            super()._on_timer()
            if hasattr(self, "_self_sync_preview") and os.environ.get("GATEBALL_SELF_SYNC_MOCK") == "1":
                phase = self._self_sync_preview.tick(self._self_sync_key(), time.monotonic())
                if phase:
                    self._show_self_sync_preview(phase)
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
            status = "FINISHED" if active_stage > 4 else ("PLAYING" if current_widget is self.play_page else "READY")
            self._publish_current_state(status)

        def eventFilter(self, obj, event):
            hud = getattr(self, "native_hud", None)
            chat = getattr(self, "self_chat_overlay", None)
            if event.type() in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride, QEvent.InputMethod, QEvent.Wheel):
                for panel in (hud, chat):
                    focus = QApplication.focusWidget()
                    if panel is not None and ((isinstance(obj, QWidget) and (obj is panel or panel.isAncestorOf(obj))) or (focus is not None and (focus is panel or panel.isAncestorOf(focus)))):
                        self._held_actions.clear()
                        return False
            # ROKEY 채팅 입력창에 포커스가 있을 때는 원본 게임의 S/Space/방향키 가로채기 우회
            if event.type() in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride, QEvent.InputMethod):
                if isinstance(QApplication.focusWidget(), QLineEdit):
                    return QMainWindow.eventFilter(self, obj, event)
            return super().eventFilter(obj, event)

        def closeEvent(self, event) -> None:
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
        choices=("auto", "game", "dashboard"),
        default="auto",
        help="auto: gameqt/game.py 우측 도킹 연동 우선, dashboard: 경량 대시보드 단독 실행",
    )
    args, qt_args = parser.parse_known_args()

    if "cv2" in os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", ""):
        os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _SYS_QT_PLUGINS or ""
    app = QApplication([sys.argv[0]] + qt_args)
    qss = _load_stylesheet()

    window = None
    if args.mode in ("auto", "game"):
        try:
            window = _launch_integrated_game_window(dock_stylesheet=qss)
        except Exception as exc:
            if args.mode == "game":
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
