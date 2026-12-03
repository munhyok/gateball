"""Read-only integrated GUI HUD. No robot control, no score mutation."""
from __future__ import annotations

import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from gateball_gui.hud_logic import plan_message


class _Grip(QLabel):
    def __init__(self, panel):
        super().__init__("◢", panel)
        self.panel = panel
        self.start = None
        self.setFixedSize(22, 18)
        self.setCursor(Qt.SizeFDiagCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start = (e.globalPos(), self.panel.width(), self.panel.height())
            self.panel.owner._held_actions.clear()
            e.accept()

    def mouseMoveEvent(self, e):
        if self.start and e.buttons() & Qt.LeftButton:
            p, w, h = self.start
            d = e.globalPos() - p
            self.panel.wanted = (max(220, w + d.x()), max(132, h + d.y()))
            self.panel.reposition()
            e.accept()

    def mouseReleaseEvent(self, e):
        self.start = None
        e.accept()

    def hideEvent(self, e):
        self.start = None
        super().hideEvent(e)


class NativeHUD(QFrame):
    """플레이 화면 좌상단 읽기 전용 디버깅 HUD."""

    def __init__(self, owner):
        super().__init__(owner.play_viewer_wrap)
        self.owner = owner
        self.enabled = False
        self.collapsed = False
        self.wanted = (320, 400)
        self.key = None
        self.seen = None
        self.scan = None
        self.received = 0.0
        self.last_state = None
        self.last_phase = None

        self.setObjectName("nativeDebug")
        self.setStyleSheet(
            "QFrame#nativeDebug{background:rgba(12,22,35,205);border:1px solid #71859b;border-radius:9px;} "
            "QLabel{color:white;background:transparent;} "
            "QPlainTextEdit{color:#e8f1ff;background:rgba(8,16,28,90);border:0;} "
            "QPushButton{background:#28597b;color:white;padding:4px;border-radius:4px;}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSizeConstraint(QLayout.SetNoConstraint)

        head = QHBoxLayout()
        head.addWidget(QLabel("DEBUG | 경기 상태", self), 1)
        self.toggle = QPushButton("−", self)
        self.toggle.clicked.connect(self.minimize)
        head.addWidget(self.toggle)
        close = QPushButton("닫기", self)
        close.clicked.connect(lambda: self.set_enabled(False))
        head.addWidget(close)
        lay.addLayout(head)

        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        self.log = QPlainTextEdit(self)
        self.log.setReadOnly(True)
        self.log.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.log.document().setMaximumBlockCount(500)
        lay.addWidget(self.log, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.grip = _Grip(self)
        footer.addWidget(self.grip)
        lay.addLayout(footer)

        owner.stack.currentChanged.connect(self.reposition)
        owner.ros_bridge.field_scan_received.connect(self.on_scan)
        if hasattr(owner.ros_bridge, "strategy_preview_received"):
            owner.ros_bridge.strategy_preview_received.connect(self.on_plan)
        owner.rokey_dashboard.chat_message_added.connect(self.on_chat)
        owner.voice_worker.debug_log.connect(self.append)
        owner.ros_bridge.ros_error.connect(self.append)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)
        self.hide()

    def active(self) -> bool:
        return self.owner.stack.currentWidget() is self.owner.play_page

    def append(self, text) -> None:
        self.log.appendPlainText(time.strftime("%H:%M:%S") + " " + str(text)[:1000])

    def on_chat(self, speaker, text) -> None:
        self.append(f"{speaker}: {text}")

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        self.reposition()

    def minimize(self) -> None:
        self.collapsed = not self.collapsed
        self.toggle.setText("+" if self.collapsed else "−")
        self.status.setVisible(not self.collapsed)
        self.log.setVisible(not self.collapsed)
        self.grip.setVisible(not self.collapsed)
        self.reposition()

    def reposition(self, *_) -> None:
        o = self.owner
        if not self.enabled or not self.active():
            self.hide()
            return
        v = o.play_viewer_wrap
        chat = getattr(o, "self_chat_overlay", None)
        top = max(60, o.lbl_play_coord.geometry().bottom() + 8, o.play_top_right_bar.geometry().bottom() + 8)
        if hasattr(o, "play_gesture_section") and o.play_gesture_section.isVisible():
            top = max(top, o.play_gesture_section.geometry().bottom() + 8)
        right = chat.x() - 12 if (chat is not None and chat.isVisible()) else v.width() - 12
        w = min(self.wanted[0], right - 12)
        h = 40 if self.collapsed else min(self.wanted[1], v.height() - top - 35)
        if w < 220 or h < (40 if self.collapsed else 132):
            self.hide()
            return
        self.setGeometry(12, top, w, h)
        self.show()
        self.raise_()
        if hasattr(o, "loading_overlay") and o.loading_overlay.isVisible():
            o.loading_overlay.raise_()

    def on_scan(self, scan) -> None:
        if scan.get("game_id") == self.owner._current_game_id():
            self.scan = scan
            self.received = time.monotonic()

    def on_plan(self, raw) -> None:
        o = self.owner
        key_fn = getattr(o, "_self_sync_key", None)
        key = key_fn() if callable(key_fn) else None
        p = plan_message(raw, key, time.time())
        if p is None or p[0] == self.seen:
            return
        self.seen = p[0]
        o.rokey_dashboard.append_log("AI 계산", p[1])

    def tick(self) -> None:
        if not self.active():
            return
        o = self.owner
        gid = o._current_game_id()
        ai = o.current_turn_type == "AI_BOT"
        stage = o.ai_target_stage if ai else o.next_target_stage
        score = o.ai_score if ai else o.score
        key = (gid, int(o.turn_number), str(o.current_turn_type))
        if key != self.key:
            self.key = key
            self.last_state = None
            self.last_phase = None
            o.rokey_dashboard.append_log("경기", f'{o.turn_number}턴 · {"AI" if ai else "사용자"} 차례 · 현재 {score}/5점')
        s = (int(o.score), int(o.ai_score), int(o.next_target_stage), int(o.ai_target_stage))
        if s != self.last_state:
            self.last_state = s
            self.append(f"[SCORE] 사용자={s[0]} AI={s[1]} 목표={s[2]}/{s[3]}")
        phase = str(o.turn_phase)
        if phase != self.last_phase:
            self.last_phase = phase
            self.append("[PHASE] " + phase)
        balls = (
            (self.scan or {}).get("balls", [])
            if self.scan and self.scan.get("game_id") == gid and time.monotonic() - self.received <= 1.5
            else []
        )
        ball = next((b for b in balls if b.get("ball_id") == "b_white" and b.get("in_bounds")), None)
        if ball is None:
            ball = next((b for b in balls if b.get("in_bounds")), None)
        pos = f'({ball["x"]:.1f}, {ball["y"]:.1f}) mm' if ball else "미검출 / 대기"
        target = f"{stage}번 게이트" if stage in (1, 2, 3) else "골스틱" if stage == 4 else "완주"
        self.status.setText(
            f'{o.game_mode} · {o.turn_number}턴 · {"AI" if ai else "사용자"} 차례\n'
            f"공 좌표: {pos}\n"
            f"점수: {score}/5 · 목표: {target}\n"
            f"상태: {phase}"
        )
        self.reposition()
