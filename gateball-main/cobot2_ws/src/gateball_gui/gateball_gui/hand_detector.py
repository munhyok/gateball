"""MediaPipe 기반 손끝 모음(Pinch) 파워 게이지 보조 모듈."""

from __future__ import annotations

import math
import time
from typing import Optional, Tuple


class HandGestureGauge:
    """엄지-검지 Pinch 유지 시간에 비례해 타격 파워(0~100%)를 계산합니다."""

    def __init__(self, max_charge_sec: float = 3.0, pinch_threshold: float = 0.05) -> None:
        self.max_charge_sec = max_charge_sec
        self.pinch_threshold = pinch_threshold
        self._charge_start_ts: Optional[float] = None
        self._mp_hands = None

        try:
            import mediapipe as mp

            self._mp_hands = mp.solutions.hands.Hands(
                max_num_hands=1,
                min_detection_confidence=0.6,
                min_tracking_confidence=0.6,
            )
        except Exception:
            self._mp_hands = None

    @property
    def is_available(self) -> bool:
        return self._mp_hands is not None

    def update_pinch(self, thumb_xy: Tuple[float, float], index_xy: Tuple[float, float]) -> Tuple[bool, float]:
        dist = math.hypot(thumb_xy[0] - index_xy[0], thumb_xy[1] - index_xy[1])
        is_pinching = dist < self.pinch_threshold
        now = time.monotonic()

        if is_pinching:
            if self._charge_start_ts is None:
                self._charge_start_ts = now
            elapsed = now - self._charge_start_ts
            power = min(100.0, (elapsed / self.max_charge_sec) * 100.0)
            return True, round(power, 1)

        if self._charge_start_ts is not None:
            elapsed = now - self._charge_start_ts
            power = min(100.0, (elapsed / self.max_charge_sec) * 100.0)
            self._charge_start_ts = None
            return False, round(power, 1)

        return False, 0.0
