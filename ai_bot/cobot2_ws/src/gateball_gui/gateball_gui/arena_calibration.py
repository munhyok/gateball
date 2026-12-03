"""경기장 4점 클릭 영점 보정(Perspective Homography) 헬퍼."""

from __future__ import annotations

from typing import List, Optional, Tuple

import cv2
import numpy as np


class ArenaCalibrator:
    """카메라 픽셀 4모서리와 경기장 실제 mm 좌표를 매핑합니다."""

    def __init__(self, width_mm: float = 2000.0, height_mm: float = 1500.0) -> None:
        self.width_mm = width_mm
        self.height_mm = height_mm
        self.corners_px: List[Tuple[int, int]] = []
        self.homography: Optional[np.ndarray] = None

    def add_corner(self, x: int, y: int) -> bool:
        if len(self.corners_px) >= 4:
            self.corners_px.clear()
            self.homography = None
        self.corners_px.append((int(x), int(y)))
        if len(self.corners_px) == 4:
            self._compute_homography()
            return True
        return False

    def _compute_homography(self) -> None:
        src = np.array(self.corners_px, dtype=np.float32)
        dst = np.array(
            [
                [0.0, 0.0],
                [self.width_mm, 0.0],
                [self.width_mm, self.height_mm],
                [0.0, self.height_mm],
            ],
            dtype=np.float32,
        )
        self.homography, _ = cv2.findHomography(src, dst)

    def pixel_to_arena_mm(self, px: float, py: float) -> Optional[Tuple[float, float]]:
        if self.homography is None:
            return None
        pt = np.array([[[px, py]]], dtype=np.float32)
        mapped = cv2.perspectiveTransform(pt, self.homography)[0][0]
        return float(mapped[0]), float(mapped[1])
