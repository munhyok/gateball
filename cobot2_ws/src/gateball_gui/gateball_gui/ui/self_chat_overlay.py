"""Play-page chat HUD. Reuses existing DashboardWidget and VoiceWorker."""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)


def chat_geometry(width, height, right, top, bottom, wanted, collapsed=False):
    right = min(width - 8, max(0, right))
    top = max(8, top)
    bottom = min(height - 8, bottom)
    available_w, available_h = right - 8, bottom - top
    if available_w < 240 or available_h < (38 if collapsed else 138):
        return None
    w = min(available_w, max(240, wanted[0]))
    h = 38 if collapsed else min(available_h, max(138, wanted[1]))
    return right - w, top, w, h


MIC_STATES = {
    "INTERRUPTING": "안내 중단 확인 중…",
    "QUEUED": "녹음 준비 중…",
    "MIC_IDLE": "대기 중",
    "LISTENING_WAKEWORD": "호출어 대기 중",
    "RECORDING": "녹음 중… 말씀해 주세요",
    "TRANSCRIBING": "음성 인식 중…",
}
AGENT_STATES = {
    "IDLE": "대기 중",
    "THINKING": "답변 생성 중…",
    "SPEAKING": "답변 중…",
    "ERROR": "응답 오류",
}


class _ResizeGrip(QLabel):
    def __init__(self, hud):
        super().__init__("↙ 크기 조절", hud)
        self.hud = hud
        self.origin = None
        self.setCursor(Qt.SizeBDiagCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(17)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.hud.clear_game_keys()
            self.origin = (event.globalPos(), self.hud.width(), self.hud.height())
            event.accept()

    def mouseMoveEvent(self, event):
        if self.origin and event.buttons() & Qt.LeftButton:
            p, w, h = self.origin
            delta = event.globalPos() - p
            self.hud.wanted = (max(240, w - delta.x()), max(176, h + delta.y()))
            self.hud.reposition()
            event.accept()

    def mouseReleaseEvent(self, event):
        self.origin = None
        event.accept()


class _ChatInput(QLineEdit):
    def __init__(self, hud):
        super().__init__(hud)
        self.hud = hud

    def focusInEvent(self, event):
        self.hud.clear_game_keys()
        super().focusInEvent(event)


class SelfChatOverlay(QFrame):
    """플레이 화면 우상단 반투명 ROKEY 채팅/음성 오버레이 HUD."""

    def __init__(self, owner):
        super().__init__(owner.play_viewer_wrap)
        self.owner = owner
        self.dashboard = owner.rokey_dashboard
        self.wanted = (300, 280)
        self.collapsed = False
        self.mic_state = "MIC_IDLE"
        self.agent_state = "IDLE"
        self.wake_keyword = "헬로 로키"
        self.pending = False
        self.game_id = None
        self.setObjectName("selfChatHud")
        self.setStyleSheet(
            """QFrame#selfChatHud {background:rgba(12,22,35,205); border:1px solid #71859b; border-radius:9px;}
            QLabel {color:#e8f1ff; background:transparent; border:none;}
            QPlainTextEdit {color:#edf5ff; background:rgba(8,16,28,100); border:0; font-size:12px;}
            QLineEdit {color:white; background:#18283a; border:1px solid #71859b; border-radius:5px; padding:4px;}
            QPushButton {color:white; background:#28597b; border:1px solid #71859b; border-radius:5px; padding:4px;}
            QPushButton:disabled {color:#a0a9b4; background:#303e4c;}"""
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)
        lay.setSizeConstraint(QLayout.SetNoConstraint)
        head = QHBoxLayout()
        head.addWidget(QLabel("ROKEY  |  AI 도우미", self), 1)
        self.toggle = QPushButton("−", self)
        self.toggle.setFocusPolicy(Qt.NoFocus)
        self.toggle.clicked.connect(self._toggle)
        head.addWidget(self.toggle)
        lay.addLayout(head)

        self.body = QFrame(self)
        self.body.setObjectName("selfChatBody")
        self.body.setStyleSheet("QFrame#selfChatBody {background:transparent; border:none;}")
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(3)
        self.log = QPlainTextEdit(self.body)
        self.log.setReadOnly(True)
        self.log.setFocusPolicy(Qt.NoFocus)
        self.log.document().setMaximumBlockCount(200)
        body.addWidget(self.log, 1)

        self.activity = QLabel("", self.body)
        self.activity.setWordWrap(True)
        body.addWidget(self.activity)

        row = QHBoxLayout()
        self.input = _ChatInput(self)
        self.input.setPlaceholderText("로키에게 질문…")
        self.input.setMaxLength(500)
        self.mic = QPushButton("🎙", self.body)
        self.mic.setToolTip("음성 질문")
        self.mic.setAccessibleName("마이크")
        self.send = QPushButton("전송", self.body)
        for btn in (self.mic, self.send):
            btn.setFocusPolicy(Qt.NoFocus)
        row.addWidget(self.input, 1)
        row.addWidget(self.mic)
        row.addWidget(self.send)
        body.addLayout(row)
        body.addWidget(_ResizeGrip(self))
        lay.addWidget(self.body, 1)

        self.input.returnPressed.connect(self._send)
        self.send.clicked.connect(self._send)
        self.mic.clicked.connect(self._mic)
        self.dashboard.chat_message_added.connect(self._log)
        owner.voice_worker.state_changed.connect(self._mic_state)
        owner.voice_worker.error_occurred.connect(self._error)
        if hasattr(owner.voice_worker, "wake_backend_changed"):
            owner.voice_worker.wake_backend_changed.connect(self._on_wake_backend)
        owner.ros_bridge.agent_status_received.connect(self._agent_state)
        owner.ros_bridge.agent_reply_received.connect(self._reply)
        owner.ros_bridge.ros_error.connect(self._error)
        owner.ros_bridge.game_state_received.connect(self._game_state)
        owner.stack.currentChanged.connect(self.reposition)

        self._request_timer = QTimer(self)
        self._request_timer.setSingleShot(True)
        self._request_timer.timeout.connect(self._timeout)
        self._mic_timer = QTimer(self)
        self._mic_timer.setSingleShot(True)
        self._mic_timer.timeout.connect(self._mic_timeout)
        self._refresh()
        self.hide()

    def clear_game_keys(self):
        actions = getattr(self.owner, "_held_actions", None)
        if actions is not None:
            actions.clear()

    def _on_wake_backend(self, label: str, _is_binary: bool):
        self.wake_keyword = label or "헬로 로키"
        self._refresh()

    def _toggle(self):
        self.clear_game_keys()
        self.collapsed = not self.collapsed
        self.toggle.setText("+" if self.collapsed else "−")
        self.body.setVisible(not self.collapsed)
        self.reposition()

    def reposition(self, *_):
        if self.owner.stack.currentWidget() is not self.owner.play_page:
            self.hide()
            return
        viewer = self.owner.play_viewer_wrap
        right = self.owner.minimap_frame.geometry().right() + 1
        top = self.owner.play_top_right_bar.geometry().bottom() + 10
        bottom = self.owner.minimap_frame.y() - 8
        geom = chat_geometry(viewer.width(), viewer.height(), right, top, bottom, self.wanted, self.collapsed)
        if geom is None and not self.collapsed:
            geom = chat_geometry(viewer.width(), viewer.height(), right, 48, bottom, self.wanted, False)
        if geom is None:
            self.hide()
            return
        self.setGeometry(*geom)
        self.show()
        self.raise_()
        if hasattr(self.owner, "loading_overlay") and self.owner.loading_overlay.isVisible():
            self.owner.loading_overlay.raise_()

    def _game_state(self, state):
        gid = state.get("game_id")
        if gid and gid != self.game_id:
            self.game_id = gid
            self.log.clear()
            self.input.clear()

    def _log(self, speaker, message):
        self.log.appendPlainText(f"{speaker} | {message}")

    def _refresh(self):
        if self.mic_state == "LISTENING_WAKEWORD":
            mic = f"{self.wake_keyword} 호출 대기 중"
        else:
            mic = MIC_STATES.get(self.mic_state, self.mic_state)
        agent = AGENT_STATES.get(self.agent_state, self.agent_state)
        self.activity.setText(f"마이크: {mic}\nAI: {agent}")
        busy = (
            self.pending
            or self.mic_state in ("INTERRUPTING", "RECORDING", "TRANSCRIBING", "QUEUED")
            or self.agent_state == "THINKING"
        )
        self.mic.setEnabled(not busy)
        self.send.setEnabled(not busy and self.agent_state != "SPEAKING")

    def _mic_state(self, state):
        self._mic_timer.stop()
        self.mic_state = state
        self._refresh()

    def _agent_state(self, state, source, text, game_id):
        if game_id and self.game_id and game_id != self.game_id:
            return
        self.agent_state = state
        self._refresh()

    def _reply(self, *_):
        self.pending = False
        self._request_timer.stop()
        self._refresh()

    def _error(self, *_):
        self._mic_timer.stop()
        if self.mic_state == "QUEUED":
            self.mic_state = "MIC_IDLE"
        self.pending = False
        self._request_timer.stop()
        self._refresh()

    def _mic_timeout(self):
        if self.mic_state == "QUEUED":
            self.mic_state = "MIC_IDLE"
            self._log("안내", "마이크 응답이 없습니다. 음성 대시보드를 확인하세요.")
            self._refresh()

    def _timeout(self):
        self.pending = False
        self._log("안내", "응답 대기 시간이 지났습니다. Agent 연결 상태를 확인하세요.")
        self._refresh()

    def _send(self):
        if not self.send.isEnabled():
            return
        text = self.input.text().strip()
        if not text:
            return
        gid = self.game_id or self.dashboard.game_id_input.text().strip()
        self.clear_game_keys()
        self.input.clear()
        self.dashboard.append_log("나(채팅)", text)
        self.pending = True
        self._request_timer.start(90000)
        self._refresh()
        self.dashboard.ask_requested.emit(text, gid, "TEXT")

    def _mic(self):
        if not self.mic.isEnabled():
            return
        self.clear_game_keys()
        self.mic_state = "QUEUED"
        self._mic_timer.start(10000)
        self._refresh()
        self.dashboard.ptt_clicked.emit()
