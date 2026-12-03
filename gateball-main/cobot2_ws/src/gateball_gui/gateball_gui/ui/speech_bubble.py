"""골퍼 캐릭터 옆에 표시되는 로키(ROKEY) 음성 안내·답변 말풍선 위젯."""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QLabel, QVBoxLayout


_BUBBLE_STYLES = {
    "idle": (
        "QFrame#rokeyBubble { background-color: #ffffff; border: 2px solid #94a3b8; border-radius: 12px; }",
        "color: #475569; font-size: 11px; font-weight: bold;",
        "color: #0f172a; font-size: 13px; font-weight: bold;",
    ),
    "listening": (
        "QFrame#rokeyBubble { background-color: #ecfdf5; border: 2px solid #16a34a; border-radius: 12px; }",
        "color: #15803d; font-size: 11px; font-weight: bold;",
        "color: #14532d; font-size: 14px; font-weight: bold;",
    ),
    "thinking": (
        "QFrame#rokeyBubble { background-color: #eff6ff; border: 2px solid #2563eb; border-radius: 12px; }",
        "color: #1d4ed8; font-size: 11px; font-weight: bold;",
        "color: #1e3a8a; font-size: 13px; font-weight: bold;",
    ),
    "reply": (
        "QFrame#rokeyBubble { background-color: #fefce8; border: 2px solid #ca8a04; border-radius: 12px; }",
        "color: #a16207; font-size: 11px; font-weight: bold;",
        "color: #1f2937; font-size: 13px; font-weight: bold;",
    ),
    "error": (
        "QFrame#rokeyBubble { background-color: #fef2f2; border: 2px solid #dc2626; border-radius: 12px; }",
        "color: #b91c1c; font-size: 11px; font-weight: bold;",
        "color: #7f1d1d; font-size: 12px; font-weight: bold;",
    ),
}

_DEFAULT_TAGS = {
    "idle": "🎙 로키 대기 중",
    "listening": "🎙 듣고 있어요...",
    "thinking": "💭 생각하고 있어요...",
    "reply": "💬 로키 답변",
    "error": "⚠ 음성 안내",
}


class RokeySpeechBubble(QFrame):
    """골퍼 캐릭터 근처 또는 플레이 패널에 표시되는 말풍선 위젯."""

    def __init__(self, parent=None, max_width: int = 340, compact: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("rokeyBubble")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._compact = compact
        self.setMaximumWidth(max_width)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(3)

        self.lbl_tag = QLabel(_DEFAULT_TAGS["idle"], self)
        self.lbl_text = QLabel('"헬로우 로키"라고 불러주세요', self)
        self.lbl_text.setWordWrap(True)

        layout.addWidget(self.lbl_tag)
        layout.addWidget(self.lbl_text)

        self.set_state("idle", '"헬로우 로키"라고 불러주세요')

    def set_state(self, mode: str, text: str, tag: str = "") -> None:
        frame_css, tag_css, text_css = _BUBBLE_STYLES.get(mode, _BUBBLE_STYLES["idle"])
        self.setStyleSheet(frame_css)
        self.lbl_tag.setStyleSheet(f"border: none; background: transparent; {tag_css}")
        self.lbl_text.setStyleSheet(f"border: none; background: transparent; {text_css}")
        self.lbl_tag.setText(tag or _DEFAULT_TAGS.get(mode, _DEFAULT_TAGS["idle"]))
        self.lbl_text.setText(text)
        if not self._compact:
            self.adjustSize()
