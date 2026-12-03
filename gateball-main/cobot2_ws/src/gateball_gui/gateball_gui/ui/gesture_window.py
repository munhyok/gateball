"""양손 제스처 모션 제어 보조 창 (robot_motion/GUI.py 통합용)."""

from __future__ import annotations

import cv2
from PyQt5 import QtCore, QtGui, QtWidgets

from gateball_gui.gesture_worker import (
    DEADZONE_RADIUS,
    MAX_HOLD_SEC,
    MAX_RZ_DEG,
    MAX_RZ_RATE,
    MIN_HOLD_SEC,
    MIN_RZ_RATE,
)


GESTURE_STYLE = """
QWidget { background: #101827; color: #E5EDF7; font-size: 13px; }
QFrame#panel { background: #172336; border: 1px solid #2A3A51; border-radius: 12px; }
QFrame#alertBanner { background: #450A0A; border: 2px solid #EF4444; border-radius: 10px; }
QLabel { background: transparent; border: none; }
QLabel#heading { font-size: 22px; font-weight: 700; }
QLabel#section { font-size: 15px; font-weight: 700; color: #F1F5F9; }
QLabel#muted { color: #A4B3C7; font-size: 12px; }
QLabel#alertText { color: #FECACA; font-size: 13px; font-weight: 700; }
QLabel#angle { font-size: 34px; font-weight: 700; color: #F8FAFC; }
QLabel#video { background: #080D16; border: 1px solid #29374C; border-radius: 8px; }
QPushButton { background: #21334B; border: 1px solid #3A526E; border-radius: 8px; padding: 9px 12px; font-weight: 600; color: #E5EDF7; }
QPushButton:hover { background: #2C4460; }
QPushButton:pressed { background: #1A293D; }
QPushButton#primary { background: #1D4ED8; border-color: #3B82F6; color: white; }
QPushButton#primary:hover { background: #2563EB; }
QPushButton#danger { background: #B91C1C; border-color: #EF4444; color: white; }
QPushButton#danger:hover { background: #DC2626; }
QPushButton#alignBtn { background: #0F766E; border-color: #14B8A6; color: white; }
QPushButton#alignBtn:hover { background: #0D9488; }
QProgressBar { background: #0E1726; border: 1px solid #304258; border-radius: 5px; height: 10px; text-align: center; }
QProgressBar::chunk { background: #F0AE55; border-radius: 4px; }
"""


def _make_label(text: str = "", name: str | None = None, wrap: bool = False) -> QtWidgets.QLabel:
    w = QtWidgets.QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def update_cam_label(label: QtWidgets.QLabel, frame) -> None:
    """QLabel 크기에 맞게 OpenCV BGR 프레임을 축소 렌더링합니다."""
    if frame is None:
        label.clear()
        label.setText("제스처 캠 대기 중…\n(내장 웹캠 연결 확인)")
        return
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, _ = rgb.shape
    image = QtGui.QImage(rgb.data, w, h, rgb.strides[0], QtGui.QImage.Format_RGB888).copy()
    pm = QtGui.QPixmap.fromImage(image).scaled(
        label.contentsRect().size(),
        QtCore.Qt.KeepAspectRatio,
        QtCore.Qt.SmoothTransformation,
    )
    label.setPixmap(pm)


def _status_text(label: QtWidgets.QLabel, text: str, color: str) -> None:
    label.setText(text)
    label.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 13px;")


def _make_panel():
    frame = QtWidgets.QFrame()
    frame.setObjectName("panel")
    layout = QtWidgets.QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(6)
    return frame, layout


class VideoLabel(QtWidgets.QLabel):
    def __init__(self) -> None:
        super().__init__("카메라 연결 대기 중")
        self.setObjectName("video")
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.setMinimumSize(440, 280)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self._pixmap = None

    def set_frame(self, frame) -> None:
        if frame is None:
            self._pixmap = None
            self.clear()
            self.setText("카메라 영상을 읽을 수 없습니다.\n내장 웹캠 연결을 확인하세요.")
            return
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, _ = rgb.shape
        image = QtGui.QImage(rgb.data, w, h, rgb.strides[0], QtGui.QImage.Format_RGB888).copy()
        self._pixmap = QtGui.QPixmap.fromImage(image)
        self._rescale()

    def _rescale(self) -> None:
        if self._pixmap is not None:
            self.setPixmap(
                self._pixmap.scaled(
                    self.contentsRect().size(),
                    QtCore.Qt.KeepAspectRatio,
                    QtCore.Qt.SmoothTransformation,
                )
            )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._rescale()


class AngleGauge(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.angle = 0.0
        self.setMinimumHeight(56)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def set_angle(self, angle: float) -> None:
        if self.angle != angle:
            self.angle = angle
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        x0, x1 = 20.0, self.width() - 20.0
        mid = (x0 + x1) / 2.0
        y = 20.0
        painter.setPen(QtGui.QPen(QtGui.QColor("#35465D"), 6, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        painter.drawLine(QtCore.QPointF(x0, y), QtCore.QPointF(x1, y))
        clamped_angle = max(-MAX_RZ_DEG, min(MAX_RZ_DEG, self.angle))
        marker = mid + (x1 - x0) * clamped_angle / (2.0 * MAX_RZ_DEG)
        color = "#60A5FA" if self.angle < 0 else "#FBBF24" if self.angle > 0 else "#4ADE80"
        painter.setPen(QtGui.QPen(QtGui.QColor(color), 6, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        painter.drawLine(QtCore.QPointF(mid, y), QtCore.QPointF(marker, y))
        painter.setPen(QtGui.QPen(QtGui.QColor("#94A3B8"), 1))
        painter.drawLine(QtCore.QPointF(mid, y - 10), QtCore.QPointF(mid, y + 10))
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor(color))
        painter.drawEllipse(QtCore.QPointF(marker, y), 7.5, 7.5)
        painter.setPen(QtGui.QColor("#A4B3C7"))
        for x, txt in ((x0, f"-{MAX_RZ_DEG:g}°"), (mid, "0°"), (x1, f"+{MAX_RZ_DEG:g}°")):
            painter.drawText(QtCore.QRectF(x - 28, 33, 56, 20), QtCore.Qt.AlignCenter, txt)


class GestureControlWindow(QtWidgets.QMainWindow):
    """게임 시작 시 함께 열리는 양손 제스처 & 로봇 정렬 제어 창."""

    recalibrate_requested = QtCore.pyqtSignal()
    reset_zero_requested = QtCore.pyqtSignal()
    align_to_ball_requested = QtCore.pyqtSignal()
    recover_home_requested = QtCore.pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Dual Hand | M0609 제스처 모션 제어")
        self.resize(1080, 740)
        self.setMinimumSize(860, 620)
        self.setStyleSheet(GESTURE_STYLE)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        header = QtWidgets.QHBoxLayout()
        headings = QtWidgets.QVBoxLayout()
        headings.setSpacing(2)
        headings.addWidget(_make_label("양손 제스처 모션 제어", "heading"))
        headings.addWidget(
            _make_label("ROS 2 · 왼손 고정 조이스틱 Rz / 오른손 3단계 직선 스윙 / R키 안전 홈 복귀", "muted")
        )
        header.addLayout(headings, 1)
        self.camera_status = _make_label("● 카메라 대기")
        self.robot_status = _make_label("● 로봇: 대기")
        _status_text(self.robot_status, "● 로봇: 대기", "#93C5FD")
        header.addWidget(self.camera_status)
        header.addSpacing(12)
        header.addWidget(self.robot_status)
        root.addLayout(header)

        self.alert_banner = QtWidgets.QFrame()
        self.alert_banner.setObjectName("alertBanner")
        alert_layout = QtWidgets.QHBoxLayout(self.alert_banner)
        alert_layout.setContentsMargins(12, 8, 12, 8)
        self.alert_label = _make_label("", "alertText", True)
        alert_layout.addWidget(self.alert_label, 1)
        banner_recover_btn = QtWidgets.QPushButton("안전 홈 복귀 (R)")
        banner_recover_btn.setObjectName("danger")
        banner_recover_btn.clicked.connect(self.recover_home_requested.emit)
        alert_layout.addWidget(banner_recover_btn)
        self.alert_banner.hide()
        root.addWidget(self.alert_banner)

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(12)
        camera_panel, camera_layout = _make_panel()
        camera_header = QtWidgets.QHBoxLayout()
        camera_header.addWidget(_make_label("카메라 · 실시간 손 인식", "section"), 1)
        self.calib_status = _make_label("● 고정 조이스틱 활성", "muted")
        _status_text(self.calib_status, "● 고정 조이스틱 활성", "#4ADE80")
        camera_header.addWidget(self.calib_status)
        camera_layout.addLayout(camera_header)
        self.video = VideoLabel()
        camera_layout.addWidget(self.video, 1)
        self.help_label = _make_label(
            f"왼손 중앙(±{DEADZONE_RADIUS*100:.1f}%) 또는 주먹: 정지 · 좌/우: {MIN_RZ_RATE:.0f}~{MAX_RZ_RATE:.0f}°/s 비례 조그 · R/C/Z",
            "muted",
            True,
        )
        camera_layout.addWidget(self.help_label)
        body.addWidget(camera_panel, 7)

        side = QtWidgets.QVBoxLayout()
        side.setSpacing(10)

        left_panel, left_layout = _make_panel()
        left_layout.addWidget(_make_label("01  왼손 | Rz 비례 조그 제어", "section"))
        self.left_state = _make_label("● 대기 중")
        _status_text(self.left_state, "● 대기 중", "#4ADE80")
        left_layout.addWidget(self.left_state)
        self.rz_value = _make_label("0.0°", "angle")
        left_layout.addWidget(self.rz_value)
        self.gauge = AngleGauge()
        left_layout.addWidget(self.gauge)
        self.left_dwell = _make_label("조그 비례 속도 0% · 편손/주먹 정지", "muted")
        left_layout.addWidget(self.left_dwell)
        side.addWidget(left_panel)

        right_panel, right_layout = _make_panel()
        right_layout.addWidget(_make_label("02  오른손 | 3단계 직선 스윙", "section"))
        self.right_state = _make_label("오른손 인식 대기")
        right_layout.addWidget(self.right_state)
        self.right_hold = _make_label(f"주먹 유지 0.00 / {MAX_HOLD_SEC:.2f}초", "muted")
        right_layout.addWidget(self.right_hold)
        self.charge_bar = QtWidgets.QProgressBar()
        self.charge_bar.setRange(0, 100)
        self.charge_bar.setTextVisible(False)
        right_layout.addWidget(self.charge_bar)
        self.preview_label = _make_label("예상 스윙  —", "muted")
        right_layout.addWidget(self.preview_label)
        self.last_swing = _make_label("최근 스윙  —")
        right_layout.addWidget(self.last_swing)
        self.right_event = _make_label("아직 발행된 스윙 없음", "muted", True)
        right_layout.addWidget(self.right_event)
        side.addWidget(right_panel)

        ctrl_panel, ctrl_layout = _make_panel()
        ctrl_layout.addWidget(_make_label("로봇 정렬 및 복구", "section"))
        align_btn = QtWidgets.QPushButton("🤖 공 뒤로 로봇 정렬")
        align_btn.setObjectName("alignBtn")
        align_btn.clicked.connect(self.align_to_ball_requested.emit)
        ctrl_layout.addWidget(align_btn)

        recover_btn = QtWidgets.QPushButton("안전 홈 복귀 (R)")
        recover_btn.setObjectName("danger")
        recover_btn.clicked.connect(self.recover_home_requested.emit)
        ctrl_layout.addWidget(recover_btn)

        recal_btn = QtWidgets.QPushButton("조이스틱 중심 현위치 재설정 (C)")
        recal_btn.setObjectName("primary")
        recal_btn.clicked.connect(self.recalibrate_requested.emit)
        ctrl_layout.addWidget(recal_btn)

        zero_btn = QtWidgets.QPushButton("Rz 기준값 0° 초기화 (Z)")
        zero_btn.clicked.connect(self.reset_zero_requested.emit)
        ctrl_layout.addWidget(zero_btn)
        side.addWidget(ctrl_panel)
        side.addStretch(1)

        body.addLayout(side, 3)
        root.addLayout(body, 1)

        self.recover_shortcut = QtWidgets.QShortcut(QtGui.QKeySequence("R"), self)
        self.recover_shortcut.activated.connect(self.recover_home_requested.emit)
        self.recal_shortcut = QtWidgets.QShortcut(QtGui.QKeySequence("C"), self)
        self.recal_shortcut.activated.connect(self.recalibrate_requested.emit)
        self.zero_shortcut = QtWidgets.QShortcut(QtGui.QKeySequence("Z"), self)
        self.zero_shortcut.activated.connect(self.reset_zero_requested.emit)

    def set_robot_status(self, state: str, message: str) -> None:
        color_map = {
            "IDLE": "#93C5FD",
            "ALIGNING": "#FBBF24",
            "READY_FOR_GESTURE": "#4ADE80",
            "SWINGING": "#38BDF8",
            "DONE": "#4ADE80",
            "SAFETY_BLOCK": "#F87171",
            "ERROR": "#FCA5A5",
        }
        _status_text(self.robot_status, f"● 로봇: {state} ({message})", color_map.get(state, "#E5EDF7"))

    def update_view(self, frame, data: dict) -> None:
        self.video.set_frame(frame)
        if data.get("camera_ok"):
            _status_text(self.camera_status, "● 카메라 연결", "#4ADE80")
        else:
            _status_text(self.camera_status, "● 카메라 읽기 실패", "#FCA5A5")

        sing_alert = str(data.get("singularity_alert", "") or "")
        safe_warn = str(data.get("safety_warning", "") or "")
        if sing_alert:
            self.alert_label.setText(f"⚠ 특이점/안전 정지: {sing_alert} (R키로 안전 홈 복귀)")
            self.alert_banner.show()
        elif safe_warn:
            self.alert_label.setText(f"⚠ 안전 경고: {safe_warn}")
            self.alert_banner.show()
        else:
            self.alert_banner.hide()

        if data.get("locked"):
            _status_text(self.calib_status, "🔒 AI 턴 제스처 잠금", "#FBBF24")
            self.help_label.setText("AI 턴 실행 중에는 안전을 위해 사람 손 제스처 입력이 잠깁니다.")
        elif data.get("in_robot_wait"):
            _status_text(self.calib_status, "● 로봇 모션/복귀 대기", "#38BDF8")
            self.help_label.setText("로봇 이동 또는 3단계 직선 스윙이 끝날 때까지 대기하세요.")
        else:
            _status_text(self.calib_status, "● 고정 조이스틱 활성", "#4ADE80")
            self.help_label.setText(
                f"왼손 중앙(±{DEADZONE_RADIUS*100:.1f}%) 또는 주먹: 정지 · 좌/우: {MIN_RZ_RATE:.0f}~{MAX_RZ_RATE:.0f}°/s 비례 조그 · R/C/Z"
            )

        mode = data.get("left_mode", "HOLD")
        direction = int(data.get("left_dir", 0))
        speed_ratio = float(data.get("speed_ratio", 0.0))
        left_gesture = str(data.get("left_gesture", "NONE"))

        if data.get("locked"):
            text, color = ("🔒 AI 턴 잠금 중", "#FBBF24")
        elif mode == "LOCKED_WAIT":
            text, color = ("● 로봇 동작 중 (왼손 잠금)", "#38BDF8")
        elif mode == "LOCKED_FIST":
            text, color = ("● 오른손 스윙 충전 중 (잠금)", "#FBBF24")
        elif mode == "NO_HAND":
            text, color = ("● 왼손 미검출 · 정지", "#A4B3C7")
        elif mode == "HOLD" and left_gesture == "FIST":
            text, color = ("● 왼손 주먹 정지", "#4ADE80")
        elif mode == "HOLD":
            text, color = ("● 중앙 정지 영역", "#4ADE80")
        elif mode == "RZ" and direction < 0:
            rate = MIN_RZ_RATE + (MAX_RZ_RATE - MIN_RZ_RATE) * speed_ratio
            text, color = (f"← Rz 좌회전 ({rate:.0f}°/s)", "#60A5FA")
        elif mode == "RZ" and direction > 0:
            rate = MIN_RZ_RATE + (MAX_RZ_RATE - MIN_RZ_RATE) * speed_ratio
            text, color = (f"Rz 우회전 ({rate:.0f}°/s) →", "#FBBF24")
        else:
            text, color = ("● 대기", "#A4B3C7")
        _status_text(self.left_state, text, color)

        ang = float(data.get("left_angle", 0.0))
        self.rz_value.setText(f"{ang:+.1f}°" if ang else "0.0°")
        self.gauge.set_angle(ang)
        self.left_dwell.setText(
            f"조그 비례 속도 {speed_ratio * 100:.0f}% · 유지 {float(data.get('left_dwell', 0.0)):.2f}초"
        )

        hold = float(data.get("right_hold", 0.0))
        in_wait = bool(data.get("in_robot_wait", False))
        if data.get("locked"):
            _status_text(self.right_state, "🔒 AI 턴 실행 중 (잠금)", "#FBBF24")
        elif in_wait:
            _status_text(self.right_state, "● 로봇 타격/복귀 대기 중", "#38BDF8")
        elif not data.get("right_detected"):
            _status_text(self.right_state, "● 오른손 미검출", "#A4B3C7")
        elif data.get("right_closed") and hold < MIN_HOLD_SEC:
            _status_text(self.right_state, "● 주먹 유지 중", "#FBBF24")
        elif data.get("right_closed"):
            _status_text(self.right_state, "● 펼침 감지 시 3단계 스윙 실행", "#FBBF24")
        else:
            _status_text(self.right_state, "● 대기 · 주먹을 쥐세요", "#4ADE80")

        self.right_hold.setText(f"주먹 유지 {hold:.2f} / {MAX_HOLD_SEC:.2f}초")
        self.charge_bar.setValue(int(max(0.0, min(1.0, hold / MAX_HOLD_SEC)) * 100))
        preview = data.get("right_preview")
        self.preview_label.setText("예상 스윙  —" if preview is None else f"예상 스윙  {preview:.1f}°")
        last = data.get("last_swing")
        self.last_swing.setText("최근 스윙  —" if last is None else f"최근 스윙  {last:.1f}°")
        self.right_event.setText(str(data.get("right_event", "")))


class CompactGestureControlBar(QtWidgets.QFrame):
    """플레이 화면 좌측 패널에 통합되는 컴팩트 제스처·로봇 제어 바."""

    recalibrate_requested = QtCore.pyqtSignal()
    reset_zero_requested = QtCore.pyqtSignal()
    align_to_ball_requested = QtCore.pyqtSignal()
    recover_home_requested = QtCore.pyqtSignal()
    popout_requested = QtCore.pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("compactGestureBar")
        self.setStyleSheet("""
            QFrame#compactGestureBar {
                background-color: #101827; border: 1px solid #2A3A51;
                border-radius: 6px; padding: 4px;
            }
            QFrame#compactGestureBar QLabel { color: #E5EDF7; font-size: 11px; border: none; background: transparent; }
            QFrame#compactGestureBar QPushButton {
                background: #21334B; border: 1px solid #3A526E; border-radius: 4px;
                padding: 3px 6px; font-size: 11px; font-weight: bold; color: #E5EDF7;
            }
            QFrame#compactGestureBar QPushButton:hover { background: #2C4460; }
            QFrame#compactGestureBar QPushButton#alignCompact { background: #0F766E; border-color: #14B8A6; }
            QFrame#compactGestureBar QPushButton#alignCompact:hover { background: #0D9488; }
            QFrame#compactGestureBar QPushButton#recoverCompact { background: #991B1B; border-color: #EF4444; }
            QFrame#compactGestureBar QPushButton#recoverCompact:hover { background: #B91C1C; }
            QFrame#compactGestureBar QProgressBar {
                background: #0E1726; border: 1px solid #304258; border-radius: 4px; height: 8px;
            }
            QFrame#compactGestureBar QProgressBar::chunk { background: #F0AE55; border-radius: 3px; }
        """)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(4)
        self.lbl_robot = QtWidgets.QLabel("● 로봇: 대기")
        self.lbl_robot.setStyleSheet("color: #93C5FD; font-weight: bold;")
        top.addWidget(self.lbl_robot, 1)

        btn_align = QtWidgets.QPushButton("🤖 정렬")
        btn_align.setObjectName("alignCompact")
        btn_align.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_align.clicked.connect(self.align_to_ball_requested.emit)

        btn_recover = QtWidgets.QPushButton("홈(R)")
        btn_recover.setObjectName("recoverCompact")
        btn_recover.setToolTip("안전 홈 자세 복귀 (R)")
        btn_recover.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_recover.clicked.connect(self.recover_home_requested.emit)

        btn_recal = QtWidgets.QPushButton("중심")
        btn_recal.setToolTip("현재 왼손 위치를 조이스틱 중심으로 재설정 (C)")
        btn_recal.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_recal.clicked.connect(self.recalibrate_requested.emit)

        btn_zero = QtWidgets.QPushButton("0°")
        btn_zero.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_zero.clicked.connect(self.reset_zero_requested.emit)

        btn_pop = QtWidgets.QPushButton("↗")
        btn_pop.setToolTip("제스처 상세 창 크게 보기")
        btn_pop.setFixedWidth(26)
        btn_pop.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_pop.clicked.connect(self.popout_requested.emit)

        top.addWidget(btn_align)
        top.addWidget(btn_recover)
        top.addWidget(btn_recal)
        top.addWidget(btn_zero)
        top.addWidget(btn_pop)
        layout.addLayout(top)

        mid = QtWidgets.QHBoxLayout()
        mid.setSpacing(6)
        self.lbl_rz = QtWidgets.QLabel("Rz: 0.0°")
        self.lbl_rz.setFixedWidth(64)
        self.lbl_rz.setStyleSheet("font-weight: bold; color: #F8FAFC;")
        self.lbl_power = QtWidgets.QLabel("파워: 0%")
        self.lbl_power.setFixedWidth(64)
        self.charge_bar = QtWidgets.QProgressBar()
        self.charge_bar.setRange(0, 100)
        self.charge_bar.setTextVisible(False)
        self.lbl_info = QtWidgets.QLabel("고정 조이스틱")
        mid.addWidget(self.lbl_rz)
        mid.addWidget(self.lbl_power)
        mid.addWidget(self.charge_bar, 1)
        mid.addWidget(self.lbl_info)
        layout.addLayout(mid)

    def set_robot_status(self, state: str, message: str) -> None:
        color_map = {
            "IDLE": "#93C5FD",
            "WAITING_ROBOT": "#FBBF24",
            "ALIGNING": "#FBBF24",
            "READY_FOR_GESTURE": "#4ADE80",
            "SWINGING": "#38BDF8",
            "DONE": "#4ADE80",
            "SAFETY_BLOCK": "#F87171",
            "ERROR": "#FCA5A5",
        }
        short_msg = message if len(message) <= 24 else f"{message[:22]}…"
        self.lbl_robot.setText(f"● {state}: {short_msg}")
        self.lbl_robot.setStyleSheet(f"color: {color_map.get(state, '#E5EDF7')}; font-weight: bold; font-size: 11px;")

    def update_state(self, data: dict) -> None:
        ang = float(data.get("left_angle", 0.0))
        self.lbl_rz.setText(f"Rz: {ang:+.1f}°" if ang else "Rz: 0.0°")
        hold = float(data.get("right_hold", 0.0))
        pct = int(max(0.0, min(1.0, hold / MAX_HOLD_SEC)) * 100)
        self.charge_bar.setValue(pct)
        preview = data.get("right_preview")
        self.lbl_power.setText(f"스윙: {preview:.0f}°" if preview is not None else f"파워: {pct}%")

        if data.get("singularity_alert"):
            self.lbl_info.setText("⚠ 특이점(R 복귀)")
            self.lbl_info.setStyleSheet("color: #F87171; font-weight: bold;")
        elif data.get("safety_warning"):
            self.lbl_info.setText("⚠ 구역 이탈 차단")
            self.lbl_info.setStyleSheet("color: #F87171; font-weight: bold;")
        elif data.get("locked"):
            self.lbl_info.setText("🔒 AI 턴 잠금")
            self.lbl_info.setStyleSheet("color: #FBBF24; font-weight: bold;")
        elif data.get("in_robot_wait"):
            self.lbl_info.setText("🤖 로봇 동작 대기")
            self.lbl_info.setStyleSheet("color: #38BDF8; font-weight: bold;")
        elif not data.get("camera_ok"):
            self.lbl_info.setText("캠 대기")
            self.lbl_info.setStyleSheet("color: #FCA5A5;")
        elif data.get("left_mode") == "HOLD" and data.get("left_gesture") == "FIST":
            self.lbl_info.setText("✊ 주먹 정지")
            self.lbl_info.setStyleSheet("color: #4ADE80;")
        else:
            self.lbl_info.setText(str(data.get("left_state", "HOLD")))
            self.lbl_info.setStyleSheet("color: #4ADE80;")
