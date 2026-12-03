"""PyQt5 QThread 기반 양손 제스처 인식 워커 (robot_motion/GUI.py 고정 조이스틱 + 특이점/바쁨 동기화)."""

from __future__ import annotations

import math
import os
import threading
import time
from typing import Optional

import cv2
from PyQt5.QtCore import QThread, pyqtSignal


SWAP_HANDS = False
MIN_HOLD_SEC = 0.5
MAX_HOLD_SEC = 2.2
SWING_REQ_TIMEOUT_SEC = 1.5
FIST_CONFIRM_FRAMES = 5
OPEN_CONFIRM_FRAMES = 4
FIST_DIST_RATIO = 0.85
MIN_SWING_DEG = 15.0
MAX_SWING_DEG = 35.0

DEADZONE_RADIUS = 0.050
MAX_JOY_RADIUS = 0.18
MIN_RZ_RATE = 4.0
MAX_RZ_RATE = 24.0
MAX_RZ_DEG = 150.0
INTERNAL_MAX_DEG = MAX_RZ_DEG
RZ_PUBLISH_HZ = 20.0
RZ_MAX_FRAME_GAP_SEC = 0.25
FIXED_ANCHOR_X = 0.26
FIXED_ANCHOR_Y = 0.52

# 기존 UI/호출부 호환용 상수 별칭
RZ_DEADZONE = DEADZONE_RADIUS
RZ_RATE_DEG_PER_SEC = MAX_RZ_RATE
CALIBRATION_FRAMES = 1


def find_gesture_camera_index(exclude_names=("C270", "RealSense", "Depth", "IR"), fallback_idx: int = 0) -> int:
    """C270 경기장 웹캠 및 RealSense를 제외한 내장/제스처용 카메라 인덱스를 탐색합니다."""
    override = os.getenv("GESTURE_CAMERA_INDEX")
    if override and override.isdigit():
        return int(override)
    if isinstance(exclude_names, str):
        exclude_names = (exclude_names, "RealSense", "Depth", "IR")
    v4l_root = "/sys/class/video4linux"
    if os.path.isdir(v4l_root):
        candidates = []
        for entry in sorted(os.listdir(v4l_root)):
            if not entry.startswith("video"):
                continue
            name_file = os.path.join(v4l_root, entry, "name")
            if not os.path.isfile(name_file):
                continue
            try:
                with open(name_file, "r", encoding="utf-8", errors="ignore") as f:
                    cam_name = f.read().strip()
                low = cam_name.lower()
                if any(ex.lower() in low for ex in exclude_names):
                    continue
                idx = int(entry.replace("video", ""))
                if any(p in low for p in ("true vision", "integrated", "facetime", "laptop", "built-in")):
                    candidates.insert(0, (idx, cam_name))
                else:
                    candidates.append((idx, cam_name))
            except Exception:
                continue
        # 실제 프레임이 읽히는 첫 번째 인덱스 반환 (메타데이터 노드 제외)
        for idx, _ in candidates:
            cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
            ok = False
            if cap.isOpened():
                ret, frm = cap.read()
                ok = bool(ret and frm is not None and frm.size > 0)
            cap.release()
            if ok:
                return idx
    return fallback_idx


class LeftJoystickController:
    """고정 중앙 기준점 기준 왼손 비례 Rz 조이스틱 제어기 (주먹 쥐면 즉시 정지)."""

    def __init__(self) -> None:
        self.angle = 0.0
        self.anchor_x = FIXED_ANCHOR_X
        self.anchor_y = FIXED_ANCHOR_Y
        self.mode = "HOLD"  # HOLD / RZ / LOCKED_FIST / LOCKED_WAIT / NO_HAND
        self.direction = 0
        self.speed_ratio = 0.0
        self.last_time: Optional[float] = None
        self.pending_dt = 0.0
        self.dwell_sec = 0.0
        self.need_rz_stop_pub = False

    def recenter(self, hx: Optional[float], hy: Optional[float]) -> None:
        if hx is not None and hy is not None:
            self.anchor_x = max(0.12, min(0.42, float(hx)))
            self.anchor_y = max(0.20, min(0.80, float(hy)))

    def _reset_timers(self, was_rz: bool = False) -> None:
        if was_rz or self.mode == "RZ":
            self.need_rz_stop_pub = True
        self.direction = 0
        self.speed_ratio = 0.0
        self.last_time = None
        self.pending_dt = 0.0
        self.dwell_sec = 0.0

    def lock_and_stop(self, reason: str = "LOCKED_WAIT") -> Optional[float]:
        was_rz = self.mode == "RZ" and self.direction != 0
        self._reset_timers(was_rz=was_rz)
        self.mode = reason
        if self.need_rz_stop_pub:
            self.need_rz_stop_pub = False
            return self.angle
        return None

    def update(
        self,
        left_x: Optional[float],
        left_y: Optional[float],
        gesture_mode: str,
        now: float,
    ) -> Optional[float]:
        if left_x is None or left_y is None:
            was_rz = self.mode == "RZ" and self.direction != 0
            self._reset_timers(was_rz=was_rz)
            self.mode = "NO_HAND"
            rz_out = self.angle if self.need_rz_stop_pub else None
            self.need_rz_stop_pub = False
            return rz_out

        if gesture_mode == "FIST":
            was_rz = self.mode == "RZ" and self.direction != 0
            self._reset_timers(was_rz=was_rz)
            self.mode = "HOLD"
            rz_out = self.angle if self.need_rz_stop_pub else None
            self.need_rz_stop_pub = False
            return rz_out

        dx = float(left_x) - self.anchor_x
        abs_dx = abs(dx)
        if abs_dx <= DEADZONE_RADIUS:
            was_rz = self.mode == "RZ" and self.direction != 0
            self._reset_timers(was_rz=was_rz)
            self.mode = "HOLD"
            rz_out = self.angle if self.need_rz_stop_pub else None
            self.need_rz_stop_pub = False
            return rz_out

        direction = -1 if dx < 0 else 1
        ratio = min(1.0, (abs_dx - DEADZONE_RADIUS) / max(1e-6, MAX_JOY_RADIUS - DEADZONE_RADIUS))

        if (
            self.mode != "RZ"
            or self.direction != direction
            or self.last_time is None
            or now < self.last_time
            or now - self.last_time > RZ_MAX_FRAME_GAP_SEC
        ):
            self.mode = "RZ"
            self.direction = direction
            self.speed_ratio = ratio
            self.last_time = now
            self.pending_dt = 0.0
            self.dwell_sec = 0.0
            return None

        dt = now - self.last_time
        self.last_time = now
        self.pending_dt += dt
        self.dwell_sec += dt
        self.speed_ratio = ratio

        if self.pending_dt + 1e-9 < 1.0 / RZ_PUBLISH_HZ:
            return None

        step_dt = self.pending_dt
        self.pending_dt = 0.0
        rate = MIN_RZ_RATE + (MAX_RZ_RATE - MIN_RZ_RATE) * ratio
        new_angle = self.angle + direction * rate * step_dt
        new_angle = round(max(-MAX_RZ_DEG, min(MAX_RZ_DEG, new_angle)), 4)
        if abs(new_angle - self.angle) < 1e-6:
            return None
        self.angle = new_angle
        return self.angle


class GestureWorker(QThread):
    """내장 웹캠 + MediaPipe 양손 제스처 인식을 PyQt 메인 스레드와 격리해 실행합니다."""

    frame_ready = pyqtSignal(object, dict)
    rz_changed = pyqtSignal(float)
    rz_changed_epoch = pyqtSignal(float, int)
    swing_triggered = pyqtSignal(float)
    error_occurred = pyqtSignal(str)

    def __init__(self, camera_index: Optional[int] = None, parent=None) -> None:
        super().__init__(parent)
        self._camera_index = camera_index
        self._stop_event = threading.Event()
        self._locked_event = threading.Event()
        self._recal_requested = threading.Event()
        self._zero_requested = threading.Event()
        self._zero_silent_requested = threading.Event()
        self._recover_reset_requested = threading.Event()
        self._state_lock = threading.Lock()
        self._rz_epoch = 0

        self.left = LeftJoystickController()
        self.last_left_norm_xy: tuple[Optional[float], Optional[float]] = (None, None)
        self.right_closed = False
        self.closed_streak = 0
        self.open_streak = 0
        self.closed_start_time = 0.0
        self.swing_pending_until = 0.0
        self.robot_busy = False
        self.last_swing_deg: Optional[float] = None
        self.last_right_event = "아직 발행된 스윙 없음"
        self.safety_warning_text = ""
        self.safety_warning_until = 0.0
        self.singularity_alert_text = ""
        self.singularity_alert_until = 0.0

    def set_safety_warning(self, message: str) -> None:
        """모션 노드 구역 이탈 경고 수신 시 스윙 대기를 풀고 경고 배너를 띄웁니다."""
        self.swing_pending_until = 0.0
        self.last_right_event = message
        self.safety_warning_text = message
        self.safety_warning_until = time.time() + 4.5

    def set_robot_busy(self, busy: bool) -> None:
        """로봇 모션 노드의 /robot_busy 상태를 반영합니다."""
        self.robot_busy = bool(busy)
        if self.robot_busy:
            self.swing_pending_until = 0.0

    def set_singularity_alert(self, message: str) -> None:
        """로봇 특이점/작업반경 경고 수신 시 배너 및 적색 테두리를 표시하거나 해제합니다."""
        txt = str(message or "").strip()
        if not txt:
            self.singularity_alert_text = ""
            self.singularity_alert_until = 0.0
            return
        self.singularity_alert_text = txt
        self.singularity_alert_until = time.time() + 6.0

    def clear_alerts_for_recover(self) -> int:
        """안전 홈 복귀(R) 시 Rz 각도와 경고 상태를 초기화합니다."""
        with self._state_lock:
            self._rz_epoch += 1
            self.left.angle = 0.0
            self.left._reset_timers(was_rz=False)
            self.left.need_rz_stop_pub = False
            self.left.mode = "HOLD"
            epoch = self._rz_epoch
        self._recover_reset_requested.set()
        self.singularity_alert_text = ""
        self.singularity_alert_until = 0.0
        self.safety_warning_text = ""
        self.safety_warning_until = 0.0
        return epoch

    def set_locked(self, locked: bool) -> None:
        """AI 턴 등 사람 제스처 입력을 차단할 때 True로 설정합니다."""
        if locked:
            self._locked_event.set()
            with self._state_lock:
                stop_val = self.left.lock_and_stop("LOCKED_WAIT")
                epoch = self._rz_epoch
            if stop_val is not None:
                self._emit_rz(float(stop_val), epoch)
        else:
            self._locked_event.clear()

    def is_locked(self) -> bool:
        return self._locked_event.is_set()

    def is_robot_waiting(self, now: Optional[float] = None) -> bool:
        cur = time.time() if now is None else now
        return bool(self.robot_busy or (cur < self.swing_pending_until))

    def recalibrate(self) -> None:
        self._recal_requested.set()

    def current_rz_epoch(self) -> int:
        with self._state_lock:
            return int(self._rz_epoch)

    def _emit_rz(self, angle_deg: float, epoch: int) -> None:
        self.rz_changed.emit(float(angle_deg))
        self.rz_changed_epoch.emit(float(angle_deg), int(epoch))

    def reset_rz_zero(self, emit_signal: bool = True) -> int:
        with self._state_lock:
            self._rz_epoch += 1
            self.left.angle = 0.0
            self.left._reset_timers(was_rz=False)
            self.left.need_rz_stop_pub = False
            self.left.mode = "HOLD"
            epoch = self._rz_epoch
        if emit_signal:
            self._zero_requested.set()
        else:
            self._zero_silent_requested.set()
        return epoch

    def stop(self) -> None:
        self._stop_event.set()

    @staticmethod
    def _dist2d(p1, p2) -> float:
        return math.hypot(p1.x - p2.x, p1.y - p2.y)

    @classmethod
    def is_strict_fist(cls, lm) -> bool:
        wrist = lm[0]
        tips = [8, 12, 16, 20]
        pips = [6, 10, 14, 18]
        folded = 0
        for tip, pip in zip(tips, pips):
            if cls._dist2d(wrist, lm[tip]) < cls._dist2d(wrist, lm[pip]) * FIST_DIST_RATIO:
                folded += 1
        return folded == 4

    @classmethod
    def classify_left_gesture(cls, lm) -> str:
        wrist = lm[0]
        idx_open = cls._dist2d(wrist, lm[8]) > cls._dist2d(wrist, lm[6]) * 1.12
        mid_open = cls._dist2d(wrist, lm[12]) > cls._dist2d(wrist, lm[10]) * 1.12
        rng_open = cls._dist2d(wrist, lm[16]) > cls._dist2d(wrist, lm[14]) * 1.12
        pnk_open = cls._dist2d(wrist, lm[20]) > cls._dist2d(wrist, lm[18]) * 1.12
        return "FIST" if sum((idx_open, mid_open, rng_open, pnk_open)) == 0 else "OPEN"

    def _draw_left_guides(self, frame, left_xy, has_singularity: bool) -> None:
        h, w = frame.shape[:2]
        now = time.time()
        if has_singularity:
            cv2.rectangle(frame, (2, 2), (w - 3, h - 3), (30, 30, 235), 6)
            cv2.rectangle(frame, (0, 0), (w - 1, 46), (25, 25, 210), -1)
            cv2.putText(
                frame,
                f"SINGULARITY ALERT: {self.singularity_alert_text[:48]}",
                (14, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.56,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
        elif now < self.safety_warning_until:
            cv2.rectangle(frame, (0, 0), (w - 1, 42), (20, 20, 200), -1)
            cv2.putText(
                frame,
                "SAFETY BLOCK: OUT OF SAFE MAP ZONE!",
                (14, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

        ax = int(round(self.left.anchor_x * w))
        ay = int(round(self.left.anchor_y * h))
        dz_px = int(round(DEADZONE_RADIUS * w))
        max_px = int(round(MAX_JOY_RADIUS * w))
        mid_px = int(w * 0.5)

        for yy in range(55, h - 20, 24):
            cv2.line(frame, (mid_px, yy), (mid_px, yy + 10), (110, 125, 145), 1, cv2.LINE_AA)

        left_active = self.left.mode == "RZ" and self.left.direction < 0
        right_active = self.left.mode == "RZ" and self.left.direction > 0
        left_bar_col = (255, 190, 60) if left_active else (100, 120, 145)
        right_bar_col = (255, 190, 60) if right_active else (100, 120, 145)

        cv2.line(frame, (ax - max_px, ay), (ax - dz_px, ay), left_bar_col, 3 if left_active else 2, cv2.LINE_AA)
        cv2.line(frame, (ax + dz_px, ay), (ax + max_px, ay), right_bar_col, 3 if right_active else 2, cv2.LINE_AA)
        cv2.line(frame, (ax - max_px, ay - 10), (ax - max_px, ay + 10), left_bar_col, 2, cv2.LINE_AA)
        cv2.line(frame, (ax + max_px, ay - 10), (ax + max_px, ay + 10), right_bar_col, 2, cv2.LINE_AA)

        center_col = (90, 220, 130) if self.left.mode == "HOLD" else (140, 160, 180)
        cv2.circle(frame, (ax, ay), dz_px, center_col, 2, cv2.LINE_AA)
        cv2.line(frame, (ax - 8, ay), (ax + 8, ay), center_col, 2, cv2.LINE_AA)
        cv2.line(frame, (ax, ay - 8), (ax, ay + 8), center_col, 2, cv2.LINE_AA)

        cv2.putText(frame, "< LEFT", (max(4, ax - max_px - 6), ay - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.48, left_bar_col, 2, cv2.LINE_AA)
        cv2.putText(frame, "CENTER", (ax - 30, min(h - 8, ay + dz_px + 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, center_col, 1, cv2.LINE_AA)
        cv2.putText(frame, "RIGHT >", (ax + dz_px + 8, ay - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.48, right_bar_col, 2, cv2.LINE_AA)

        top_y = 54 if (has_singularity or now < self.safety_warning_until) else 14
        if self.left.mode == "RZ":
            dir_str = "LEFT" if self.left.direction < 0 else "RIGHT"
            badge_bg = (180, 110, 30)
            badge_txt = f"Rz {dir_str} ({self.left.angle:+.1f} deg)"
        elif self.left.mode in ("LOCKED_FIST", "LOCKED_WAIT"):
            badge_bg = (30, 90, 180)
            badge_txt = "Rz LOCKED (BUSY)"
        else:
            badge_bg = (45, 110, 65)
            badge_txt = f"Rz HOLD ({self.left.angle:+.1f} deg)"

        cv2.rectangle(frame, (14, top_y), (340, top_y + 32), badge_bg, -1)
        cv2.putText(frame, badge_txt, (22, top_y + 21), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 2, cv2.LINE_AA)

        if left_xy is not None:
            cx, cy = left_xy
            pt_color = (90, 200, 255) if self.left.mode == "RZ" else (110, 240, 130)
            cv2.line(frame, (ax, ay), (cx, ay), pt_color, 3, cv2.LINE_AA)
            cv2.line(frame, (cx, ay), (cx, cy), (140, 150, 165), 1, cv2.LINE_AA)
            cv2.circle(frame, (cx, cy), 9, pt_color, -1, cv2.LINE_AA)

    def _left_state_label(self) -> str:
        if self.left.mode == "RZ":
            return "LEFT" if self.left.direction < 0 else "RIGHT"
        return self.left.mode

    def _emit_view(
        self,
        frame,
        right_detected: bool,
        left_detected: bool,
        hold_sec: float,
        preview_deg,
        in_robot_wait: bool,
        left_gesture: str,
    ) -> None:
        now = time.time()
        has_sing = now < self.singularity_alert_until
        self.frame_ready.emit(
            frame,
            {
                "camera_ok": frame is not None,
                "locked": self._locked_event.is_set(),
                "right_detected": right_detected,
                "left_detected": left_detected,
                "right_closed": self.right_closed,
                "right_hold": hold_sec,
                "right_preview": preview_deg,
                "in_robot_wait": in_robot_wait,
                "right_cooldown": max(0.0, self.swing_pending_until - now) if in_robot_wait else 0.0,
                "last_swing": self.last_swing_deg,
                "right_event": self.last_right_event,
                "safety_warning": self.safety_warning_text if now < self.safety_warning_until else "",
                "singularity_alert": self.singularity_alert_text if has_sing else "",
                "left_state": self._left_state_label(),
                "left_mode": self.left.mode,
                "left_dir": self.left.direction,
                "speed_ratio": self.left.speed_ratio,
                "left_gesture": left_gesture,
                "left_angle": self.left.angle,
                "left_dwell": self.left.dwell_sec,
                "left_calibrated": True,
                "left_samples": 1,
            },
        )

    def run(self) -> None:
        self._stop_event.clear()
        try:
            import mediapipe as mp

            if not hasattr(mp, "solutions"):
                raise RuntimeError(
                    f"mediapipe {getattr(mp, '__version__', '?')}에는 mp.solutions가 없습니다. "
                    "pip install --user --break-system-packages 'numpy<2' 'opencv-contrib-python<4.12' 'mediapipe==0.10.21' 실행 필요"
                )
            hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=0.75,
                min_tracking_confidence=0.75,
            )
            mp_draw = mp.solutions.drawing_utils
        except Exception as exc:
            self.error_occurred.emit(f"MediaPipe 로드 실패: {exc}")
            return

        cam_idx = self._camera_index if self._camera_index is not None else find_gesture_camera_index()

        def _open_cam():
            c = cv2.VideoCapture(cam_idx, cv2.CAP_V4L2)
            if not c.isOpened():
                c.release()
                c = cv2.VideoCapture(cam_idx)
            if c.isOpened():
                c.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            return c

        cap = _open_cam()
        fail_streak = 0

        try:
            while not self._stop_event.is_set():
                if self._recover_reset_requested.is_set():
                    self._recover_reset_requested.clear()
                    with self._state_lock:
                        self.left.angle = 0.0
                        self.left._reset_timers(was_rz=False)
                        self.left.need_rz_stop_pub = False
                        self.left.mode = "HOLD"

                if self._recal_requested.is_set():
                    self._recal_requested.clear()
                    hx, hy = self.last_left_norm_xy
                    with self._state_lock:
                        self.left.recenter(hx, hy)

                if self._zero_requested.is_set() or self._zero_silent_requested.is_set():
                    emit_zero = self._zero_requested.is_set()
                    self._zero_requested.clear()
                    self._zero_silent_requested.clear()
                    with self._state_lock:
                        self.left.angle = 0.0
                        self.left._reset_timers(was_rz=False)
                        self.left.need_rz_stop_pub = False
                        self.left.mode = "HOLD"
                        epoch = self._rz_epoch
                    if emit_zero:
                        self._emit_rz(0.0, epoch)

                now = time.time()
                locked = self._locked_event.is_set()
                in_robot_wait = locked or self.is_robot_waiting(now)
                has_singularity = now < self.singularity_alert_until

                ret, frame = cap.read() if cap.isOpened() else (False, None)
                if not ret or frame is None:
                    fail_streak += 1
                    with self._state_lock:
                        rz_stop = self.left.update(None, None, "NONE", time.monotonic())
                        epoch = self._rz_epoch
                    if rz_stop is not None and not locked:
                        self._emit_rz(float(rz_stop), epoch)
                    self._emit_view(None, False, False, 0.0, None, in_robot_wait, "NONE")
                    if fail_streak >= 20:
                        fail_streak = 0
                        try:
                            cap.release()
                        except Exception:
                            pass
                        time.sleep(0.15)
                        cam_idx = self._camera_index if self._camera_index is not None else find_gesture_camera_index()
                        cap = _open_cam()
                    else:
                        time.sleep(0.05)
                    continue

                fail_streak = 0
                try:
                    frame = cv2.flip(frame, 1)
                    h, w, _ = frame.shape
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    results = hands.process(rgb)
                except Exception as exc:
                    self.error_occurred.emit(f"제스처 프레임 처리 오류: {exc}")
                    time.sleep(0.05)
                    continue

                right_detected = False
                left_detected = False
                left_x = left_y = None
                left_xy = None
                left_gesture = "NONE"
                hold_view = 0.0
                preview_view = None

                if results.multi_hand_landmarks and results.multi_handedness:
                    for hand_lm, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                        label = handedness.classification[0].label
                        if SWAP_HANDS:
                            label = "Left" if label == "Right" else "Right"

                        mp_draw.draw_landmarks(frame, hand_lm, mp.solutions.hands.HAND_CONNECTIONS)
                        lm = hand_lm.landmark
                        cx, cy = int(lm[9].x * w), int(lm[9].y * h)

                        if label == "Right":
                            right_detected = True
                            if not locked:
                                raw_fist = self.is_strict_fist(lm)
                                if raw_fist:
                                    self.closed_streak += 1
                                    self.open_streak = 0
                                else:
                                    self.open_streak += 1
                                    self.closed_streak = 0

                                if not self.right_closed and self.closed_streak >= FIST_CONFIRM_FRAMES:
                                    self.right_closed = True
                                    self.closed_start_time = now
                                elif self.right_closed and self.open_streak >= OPEN_CONFIRM_FRAMES:
                                    self.right_closed = False
                                    hold_sec = now - self.closed_start_time
                                    if hold_sec >= MIN_HOLD_SEC and not in_robot_wait:
                                        ratio = min(max((hold_sec - MIN_HOLD_SEC) / (MAX_HOLD_SEC - MIN_HOLD_SEC), 0.0), 1.0)
                                        swing_deg = MIN_SWING_DEG + ratio * (MAX_SWING_DEG - MIN_SWING_DEG)
                                        self.swing_triggered.emit(float(swing_deg))
                                        self.swing_pending_until = now + SWING_REQ_TIMEOUT_SEC
                                        in_robot_wait = True
                                        self.last_swing_deg = swing_deg
                                        self.last_right_event = f"스윙 실행: {swing_deg:.1f}° ({hold_sec:.2f}초)"
                                    else:
                                        self.last_right_event = f"취소됨 ({hold_sec:.2f}초 / 대기중)"

                            if locked:
                                status_txt = "LOCKED (AI TURN)"
                                color = (0, 165, 255)
                            elif in_robot_wait:
                                status_txt = "ROBOT RETURNING..."
                                color = (0, 200, 255)
                            elif self.right_closed:
                                hold_sec = now - self.closed_start_time
                                hold_view = hold_sec
                                if hold_sec < MIN_HOLD_SEC:
                                    status_txt = f"CHARGING ({hold_sec:.2f}s)"
                                    color = (180, 180, 180)
                                else:
                                    ratio = min(max((hold_sec - MIN_HOLD_SEC) / (MAX_HOLD_SEC - MIN_HOLD_SEC), 0.0), 1.0)
                                    preview_deg = MIN_SWING_DEG + ratio * (MAX_SWING_DEG - MIN_SWING_DEG)
                                    preview_view = preview_deg
                                    status_txt = f"READY: {preview_deg:.1f} deg ({hold_sec:.2f}s)"
                                    color = (0, 165, 255)
                            else:
                                status_txt = "SWING READY"
                                color = (0, 255, 0)

                            cv2.putText(frame, status_txt, (cx - 60, cy - 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

                        elif label == "Left":
                            left_detected = True
                            left_x = lm[9].x
                            left_y = lm[9].y
                            left_xy = (cx, cy)
                            left_gesture = self.classify_left_gesture(lm)

                self.last_left_norm_xy = (left_x, left_y)

                if not right_detected or locked:
                    self.right_closed = False
                    self.closed_streak = 0
                    self.open_streak = 0

                if in_robot_wait:
                    with self._state_lock:
                        rz_stop = self.left.lock_and_stop("LOCKED_WAIT")
                        epoch = self._rz_epoch
                    if rz_stop is not None and not locked:
                        self._emit_rz(float(rz_stop), epoch)
                elif self.right_closed:
                    with self._state_lock:
                        rz_stop = self.left.lock_and_stop("LOCKED_FIST")
                        epoch = self._rz_epoch
                    if rz_stop is not None:
                        self._emit_rz(float(rz_stop), epoch)
                else:
                    with self._state_lock:
                        rz_target = self.left.update(left_x, left_y, left_gesture, time.monotonic())
                        epoch = self._rz_epoch
                    if rz_target is not None:
                        self._emit_rz(float(rz_target), epoch)

                self._draw_left_guides(frame, left_xy, has_singularity)
                self._emit_view(frame, right_detected, left_detected, hold_view, preview_view, in_robot_wait, left_gesture)
                time.sleep(0.03)
        finally:
            try:
                cap.release()
            except Exception:
                pass
            try:
                hands.close()
            except Exception:
                pass
