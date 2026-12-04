"""M0609 미니 게이트볼 PyQt5 메인 대시보드 위젯."""

from __future__ import annotations

import time
from html import escape
from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class WaveformWidget(QWidget):
    """실시간 마이크 입력 오디오 파형을 그리는 경량 PyQt5 위젯."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._samples: List[float] = []
        self._rms_norm: float = 0.0
        self._wake_conf: float = 0.0
        self.setMinimumHeight(44)
        self.setMaximumHeight(54)

    def set_audio(self, samples: List[float], rms_norm: float, wake_conf: float) -> None:
        self._samples = samples or []
        self._rms_norm = float(rms_norm)
        self._wake_conf = float(wake_conf)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        mid_y = h / 2.0

        # 배경 및 테두리
        painter.fillRect(0, 0, w, h, QColor("#090d14"))
        painter.setPen(QPen(QColor("#243044"), 1))
        painter.drawRect(0, 0, max(0, w - 1), max(0, h - 1))

        # 중앙 기준선
        painter.setPen(QPen(QColor("#1e293b"), 1, Qt.DashLine))
        painter.drawLine(2, int(mid_y), max(2, w - 2), int(mid_y))

        if not self._samples:
            painter.setPen(QColor("#64748b"))
            painter.drawText(self.rect(), Qt.AlignCenter, "마이크 대기 중 ('헬로 로키 감시' 또는 PTT)")
            return

        if self._wake_conf >= 0.30:
            wave_color = QColor("#4ade80")
        elif self._wake_conf >= 0.12 or self._rms_norm >= 0.65:
            wave_color = QColor("#facc15")
        else:
            wave_color = QColor("#38bdf8")

        n = len(self._samples)
        pad_x = 4.0
        usable_w = max(1.0, w - 2 * pad_x)
        amp_scale = max(4.0, (h / 2.0) - 4.0)
        bar_w = max(2.0, (usable_w / max(1, n)) * 0.65)

        painter.setPen(Qt.NoPen)
        painter.setBrush(wave_color)
        for i, val in enumerate(self._samples):
            cx = pad_x + (i + 0.5) * (usable_w / n)
            mag = max(0.04, min(1.0, abs(float(val))))
            bar_h = mag * amp_scale * 2.0
            painter.drawRoundedRect(
                int(round(cx - bar_w / 2.0)),
                int(round(mid_y - bar_h / 2.0)),
                max(2, int(round(bar_w))),
                max(2, int(round(bar_h))),
                1.0,
                1.0,
            )


class DashboardWidget(QWidget):
    """경기 상태/필드 뷰와 ROKEY 음성·채팅 패널을 통합한 대시보드 위젯."""

    ask_requested = pyqtSignal(str, str, str)  # text, game_id, source
    chat_message_added = pyqtSignal(str, str)
    wakeword_toggled = pyqtSignal(bool)
    ptt_clicked = pyqtSignal()
    cancel_tts_clicked = pyqtSignal()
    reset_memory_clicked = pyqtSignal()
    mic_device_selected = pyqtSignal(object)  # Optional[int]
    mic_refresh_requested = pyqtSignal()

    def __init__(self, parent=None, compact: bool = False) -> None:
        super().__init__(parent)
        self.compact = compact
        self.current_game_id = f"game_{time.strftime('%Y%m%d_%H%M%S')}_00"
        self._wake_label = "헬로 로키"
        self._wake_binary = False
        self._build_ui()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        if self.compact:
            root_layout.setContentsMargins(8, 8, 8, 8)
            root_layout.setSpacing(6)

        # 상단 점수판 / 경기 메타 바
        self.game_info_label = QLabel(f"Game: {self.current_game_id} | Status: READY")
        self.score_label = QLabel("RED 0 : 0 WHITE")
        self.score_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffd166;")
        self.turn_label = QLabel("Turn: -")

        if self.compact:
            header_box = QVBoxLayout()
            header_box.setSpacing(2)
            self.game_info_label.setWordWrap(True)
            score_row = QHBoxLayout()
            score_row.addWidget(self.score_label)
            score_row.addWidget(self.turn_label, alignment=Qt.AlignRight)
            header_box.addWidget(self.game_info_label)
            header_box.addLayout(score_row)
            root_layout.addLayout(header_box)
        else:
            header = QHBoxLayout()
            header.addWidget(self.game_info_label, stretch=2)
            header.addWidget(self.score_label, stretch=1, alignment=Qt.AlignCenter)
            header.addWidget(self.turn_label, stretch=1, alignment=Qt.AlignRight)
            root_layout.addLayout(header)

        # 경기장 & 비전 스냅샷 요약 위젯
        field_box = QGroupBox("경기장 3D 스냅샷 (/vision/field_scan)")
        field_layout = QVBoxLayout(field_box)
        self.field_view = QTextEdit()
        self.field_view.setReadOnly(True)
        self.field_view.setPlaceholderText(
            "ROS 2 /game/state 및 /vision/field_scan 토픽 대기 중...\n"
            "(게임 매니저 노드 없이도 ROKEY AI 질의가 가능합니다.)"
        )
        field_layout.addWidget(self.field_view)

        # ROKEY 음성 + 텍스트 채팅 통합 패널
        agent_box = QGroupBox("AI 캐스터 & 심판 '로키(ROKEY)'")
        agent_layout = QVBoxLayout(agent_box)

        status_row = QHBoxLayout()
        self.mic_state_label = QLabel("MIC: IDLE")
        self.mic_state_label.setObjectName("statusBadge")
        self.agent_state_label = QLabel("AGENT: IDLE")
        self.agent_state_label.setObjectName("statusBadge")
        status_row.addWidget(self.mic_state_label)
        status_row.addWidget(self.agent_state_label)
        status_row.addStretch(1)
        agent_layout.addLayout(status_row)

        mic_row = QHBoxLayout()
        mic_row.setSpacing(6)
        mic_row.addWidget(QLabel("마이크:"))
        self.mic_combo = QComboBox()
        self.mic_combo.currentIndexChanged.connect(self._on_mic_combo_changed)
        self.mic_refresh_btn = QPushButton("↻")
        self.mic_refresh_btn.setFixedWidth(32)
        self.mic_refresh_btn.setToolTip("입력 마이크 목록 새로고침")
        self.mic_refresh_btn.clicked.connect(self.mic_refresh_requested.emit)
        mic_row.addWidget(self.mic_combo, stretch=1)
        mic_row.addWidget(self.mic_refresh_btn)
        agent_layout.addLayout(mic_row)

        self.waveform_widget = WaveformWidget(self)
        agent_layout.addWidget(self.waveform_widget)

        telem_row = QHBoxLayout()
        telem_row.setSpacing(6)
        self.wake_closeness_bar = QProgressBar()
        self.wake_closeness_bar.setObjectName("micLevelBar")
        self.wake_closeness_bar.setRange(0, 100)
        self.wake_closeness_bar.setValue(0)
        self.wake_closeness_bar.setTextVisible(False)
        self.wake_closeness_bar.setFixedHeight(8)
        self.wake_closeness_bar.setFixedWidth(72 if self.compact else 110)
        self.wake_score_label = QLabel("로키 유사도: 0.000 | 최고: 0.000 / 0.30 (0%)")
        self.wake_score_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        telem_row.addWidget(self.wake_closeness_bar)
        telem_row.addWidget(self.wake_score_label, stretch=1)
        agent_layout.addLayout(telem_row)

        self.wakeword_btn = QPushButton("헬로 로키 감시")
        self.wakeword_btn.setCheckable(True)
        self.wakeword_btn.toggled.connect(self.wakeword_toggled.emit)

        self.ptt_btn = QPushButton("말하기 (PTT)")
        self.ptt_btn.clicked.connect(self.ptt_clicked.emit)

        self.cancel_btn = QPushButton("말 끊기")
        self.cancel_btn.clicked.connect(self.cancel_tts_clicked.emit)

        self.reset_btn = QPushButton("문맥 초기화")
        self.reset_btn.clicked.connect(self.reset_memory_clicked.emit)

        if self.compact:
            btn_grid = QGridLayout()
            btn_grid.setSpacing(6)
            btn_grid.addWidget(self.wakeword_btn, 0, 0)
            btn_grid.addWidget(self.ptt_btn, 0, 1)
            btn_grid.addWidget(self.cancel_btn, 1, 0)
            btn_grid.addWidget(self.reset_btn, 1, 1)
            agent_layout.addLayout(btn_grid)
        else:
            btn_row = QHBoxLayout()
            btn_row.addWidget(self.wakeword_btn)
            btn_row.addWidget(self.ptt_btn)
            btn_row.addWidget(self.cancel_btn)
            btn_row.addWidget(self.reset_btn)
            agent_layout.addLayout(btn_row)

        self.chat_log = QTextEdit()
        self.chat_log.setReadOnly(True)
        agent_layout.addWidget(self.chat_log, stretch=2)

        debug_hdr = QHBoxLayout()
        self.debug_toggle_btn = QPushButton("음성 디버그 로그 ▼")
        self.debug_toggle_btn.setCheckable(True)
        self.debug_toggle_btn.setChecked(True)
        self.debug_toggle_btn.toggled.connect(self._toggle_debug_view)
        self.debug_clear_btn = QPushButton("지우기")
        self.debug_clear_btn.setFixedWidth(64)
        self.debug_clear_btn.clicked.connect(lambda: self.debug_log_view.clear())
        debug_hdr.addWidget(self.debug_toggle_btn, stretch=1)
        debug_hdr.addWidget(self.debug_clear_btn)
        agent_layout.addLayout(debug_hdr)

        self.debug_log_view = QTextEdit()
        self.debug_log_view.setObjectName("debugLogView")
        self.debug_log_view.setReadOnly(True)
        self.debug_log_view.document().setMaximumBlockCount(200)
        self.debug_log_view.setFixedHeight(110 if self.compact else 125)
        self.debug_log_view.setPlaceholderText("마이크 입력, 웨이크워드 점수, VAD/STT 상태가 여기에 표시됩니다.")
        agent_layout.addWidget(self.debug_log_view)

        input_row = QHBoxLayout()
        self.game_id_input = QLineEdit(self.current_game_id)
        self.game_id_input.setFixedWidth(120 if self.compact else 160)
        self.game_id_input.setPlaceholderText("game_id (선택)")
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("로키에게 질문 입력 (예: 현재 점수 몇 대 몇이야?)")
        self.text_input.returnPressed.connect(self._submit_text)
        self.send_btn = QPushButton("전송")
        self.send_btn.clicked.connect(self._submit_text)

        if self.compact:
            id_row = QHBoxLayout()
            id_row.addWidget(QLabel("Game ID:"))
            id_row.addWidget(self.game_id_input, stretch=1)
            agent_layout.addLayout(id_row)
            input_row.addWidget(self.text_input, stretch=1)
            input_row.addWidget(self.send_btn)
        else:
            input_row.addWidget(self.game_id_input)
            input_row.addWidget(self.text_input, stretch=1)
            input_row.addWidget(self.send_btn)
        agent_layout.addLayout(input_row)

        if self.compact:
            tabs = QTabWidget()
            tabs.addTab(agent_box, "🎙 로키 음성/채팅")
            tabs.addTab(field_box, "📡 ROS 필드 상태")
            root_layout.addWidget(tabs, stretch=1)
        else:
            body = QHBoxLayout()
            body.addWidget(field_box, stretch=1)
            body.addWidget(agent_box, stretch=1)
            root_layout.addLayout(body, stretch=1)

    def _submit_text(self) -> None:
        text = self.text_input.text().strip()
        if not text:
            return
        self.text_input.clear()
        game_id = self.game_id_input.text().strip()
        self.append_log("나(채팅)", text)
        self.ask_requested.emit(text, game_id, "TEXT")

    def append_log(self, speaker: str, message: str) -> None:
        self.chat_log.append(f"<b>[{escape(str(speaker))}]</b> {escape(str(message))}")
        self.chat_message_added.emit(str(speaker), str(message))

    def set_wake_mode(self, label: str, is_binary: bool) -> None:
        self._wake_label = label or "헬로 로키"
        self._wake_binary = bool(is_binary)
        self.wakeword_btn.setText(f"{self._wake_label} 감시")
        if self._wake_binary:
            self.wake_score_label.setText("호출어 감지 대기")
        else:
            self.wake_score_label.setText("로키 유사도: 0.000 | 최고: 0.000 / 0.30 (0%)")

    def _toggle_debug_view(self, checked: bool) -> None:
        self.debug_log_view.setVisible(checked)
        self.debug_toggle_btn.setText("음성 디버그 로그 ▼" if checked else "음성 디버그 로그 ▶")

    def set_mic_devices(
        self,
        devices: List[Tuple[Optional[int], str]],
        current_device: Any = None,
    ) -> None:
        self.mic_combo.blockSignals(True)
        self.mic_combo.clear()
        select_idx = 0
        for i, (dev_id, label) in enumerate(devices):
            self.mic_combo.addItem(label, dev_id)
            if dev_id == current_device:
                select_idx = i
        self.mic_combo.setCurrentIndex(select_idx)
        self.mic_combo.blockSignals(False)

    def _on_mic_combo_changed(self, idx: int) -> None:
        if idx < 0:
            return
        dev_id = self.mic_combo.itemData(idx)
        self.mic_device_selected.emit(dev_id)

    def append_debug_log(self, message: str) -> None:
        ts = time.strftime("%H:%M:%S")
        self.debug_log_view.append(f"[{ts}] {message}")

    def update_audio_telemetry(
        self,
        samples: object,
        level_norm: float,
        wake_conf: float,
        peak_conf: float = 0.0,
    ) -> None:
        sample_list = list(samples) if samples else []
        self.waveform_widget.set_audio(sample_list, level_norm, max(wake_conf, peak_conf))

        ref_conf = max(float(wake_conf), float(peak_conf))
        if self._wake_binary:
            detected = ref_conf >= 1.0
            self.wake_closeness_bar.setValue(100 if detected else 0)
            self.wake_score_label.setText("최근 호출어 감지" if detected else "호출어 감지 대기")
            self.wake_score_label.setStyleSheet("color: #4ade80; font-weight: bold;" if detected else "")
            return

        closeness_pct = max(0, min(100, int(round((ref_conf / 0.30) * 100.0))))
        self.wake_closeness_bar.setValue(closeness_pct)
        self.wake_score_label.setText(
            f"로키: {wake_conf:.3f} | 최고: {peak_conf:.3f} / 0.30 ({closeness_pct}%)"
        )
        if ref_conf >= 0.30:
            self.wake_score_label.setStyleSheet("color: #4ade80; font-weight: bold;")
        elif ref_conf >= 0.12:
            self.wake_score_label.setStyleSheet("color: #facc15; font-weight: bold;")
        else:
            self.wake_score_label.setStyleSheet("")

    def set_mic_state(self, state: str) -> None:
        self.mic_state_label.setText(f"MIC: {state}")

    def set_agent_status(self, state: str, source: str, text: str, game_id: str) -> None:
        self.agent_state_label.setText(f"AGENT: {state}")
        if source == "EVENT_BRIEFING" and state == "SPEAKING":
            self.append_log("로키(중계)", text)
        elif source == "SYSTEM" and text:
            self.append_log("시스템", text)

    def update_game_state(self, state: Dict[str, Any]) -> None:
        if state.get("game_id"):
            self.current_game_id = state["game_id"]
            self.game_id_input.setText(self.current_game_id)
        self.game_info_label.setText(
            f"Game: {state.get('game_id')} | Mode: {state.get('game_mode')} | Status: {state.get('status')}"
        )
        self.score_label.setText(
            f"RED {state.get('red_score', 0)} (G{state.get('red_gate_progress', 1)}) : "
            f"{state.get('white_score', 0)} (G{state.get('white_gate_progress', 1)}) WHITE"
        )
        self.turn_label.setText(
            f"Turn #{state.get('turn_number', 0)} ({state.get('current_player_id', '-')})"
        )

    def update_field_scan(self, scan: Dict[str, Any]) -> None:
        lines = [f"game_id: {scan.get('game_id')}"]
        lines.append("\n[Balls]")
        for b in scan.get("balls", []):
            lines.append(
                f" - {b['ball_id']} ({b['color']}): x={b['x']:.1f}, y={b['y']:.1f}, z={b['z']:.1f}, in_bounds={b['in_bounds']}"
            )
        lines.append("\n[Gates]")
        for g in scan.get("gates", []):
            lines.append(
                f" - Gate {g['gate_number']}: x={g['x']:.1f}, y={g['y']:.1f}, angle={g['angle_deg']:.1f}°"
            )
        self.field_view.setPlainText("\n".join(lines))
