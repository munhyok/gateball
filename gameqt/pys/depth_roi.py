#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Depth ROI numerical helpers; no ROS, Qt or camera dependency.

Coordinates: pixels in cam.latest_depth (already rotated 180 degrees by
camera_dialogs.py). Depth unit: millimetres. A validity mask MUST accompany
warped depth: zero means missing data, not a measured floor height.
"""
from typing import Optional, Sequence, Tuple

import cv2
import numpy as np


def make_roi_mask(
    shape: Sequence[int], points: Sequence[Sequence[float]], erode_px: int = 2
) -> np.ndarray:
    """Return a boolean mask for a convex, ordered quadrilateral.

    Keep the vertex order TL, TR, BR, BL in the camera display. Do not silently
    reorder here: that could rotate the minimap when a vertex is dragged.
    """
    h, w = int(shape[0]), int(shape[1])
    q = np.asarray(points, dtype=np.float32)
    if h < 2 or w < 2 or q.shape != (4, 2) or not np.isfinite(q).all():
        raise ValueError("ROI에는 유효한 픽셀 좌표 (x, y) 4개가 필요합니다.")
    if np.any(q < 0) or np.any(q[:, 0] > w - 1) or np.any(q[:, 1] > h - 1):
        raise ValueError("ROI가 Depth 영상 범위를 벗어났습니다. 네 점을 다시 지정하세요.")
    contour = q.reshape(-1, 1, 2)
    if not cv2.isContourConvex(contour) or abs(cv2.contourArea(contour)) < 100.0:
        raise ValueError("ROI가 교차하거나 너무 작습니다. 좌상→우상→우하→좌하 순서로 지정하세요.")
    if np.min(np.linalg.norm(q - np.roll(q, 1, axis=0), axis=1)) < 2.0:
        raise ValueError("ROI 꼭짓점들이 너무 가깝습니다.")
    margin = int(erode_px)
    if margin < 0 or margin > 50:
        raise ValueError("erode_px는 0~50 범위여야 합니다.")
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.rint(q).astype(np.int32)], 255)
    if margin:
        kernel = np.ones((2 * margin + 1, 2 * margin + 1), dtype=np.uint8)
        mask = cv2.erode(mask, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)
    if np.count_nonzero(mask) < 64:
        raise ValueError("경계 제외 후 ROI가 너무 작습니다.")
    return mask > 0


def warp_depth_roi(
    depth_mm: np.ndarray,
    points: Sequence[Sequence[float]],
    output_size: int = 480,
    *,
    valid_min_mm: float = 220.0,
    valid_max_mm: float = 1450.0,
    erode_px: int = 2,
    min_valid_ratio: float = 0.30,
    dst_points: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Warp only valid ROI samples; return depth, validity, source ROI, ratio.

    Invalid output depth is 0.0 and validity is False. No whole-frame median
    or outside-ROI data is ever used. INTER_NEAREST avoids mixing depth across
    discontinuities; depth and its validity mask use the exact same mapping.
    """
    d = np.asarray(depth_mm, dtype=np.float32)
    n = int(output_size)
    if d.ndim != 2 or n < 2:
        raise ValueError("Depth는 2차원 배열, 출력 크기는 2 이상이어야 합니다.")
    if not (0.0 < valid_min_mm < valid_max_mm) or not (0.0 < min_valid_ratio <= 1.0):
        raise ValueError("Depth 유효 범위 또는 최소 유효 비율 설정이 잘못되었습니다.")
    roi = make_roi_mask(d.shape, points, erode_px)
    valid = roi & np.isfinite(d) & (d >= valid_min_mm) & (d <= valid_max_mm)
    count = int(np.count_nonzero(valid))
    ratio = count / float(np.count_nonzero(roi))
    if count < 64 or ratio < min_valid_ratio:
        raise ValueError(f"ROI 내부 유효 Depth 부족: {ratio:.1%} (최소 {min_valid_ratio:.0%})")
    src = np.asarray(points, dtype=np.float32)
    # Match this project's CAM1/CAM2 mapping (uses n, rather than n-1).
    dst = np.float32([[0, 0], [n, 0], [n, n], [0, n]]) if dst_points is None else np.asarray(dst_points, dtype=np.float32)
    if dst.shape != (4, 2) or not np.isfinite(dst).all():
        raise ValueError("출력 변환 좌표가 잘못되었습니다.")
    matrix = cv2.getPerspectiveTransform(src, dst)
    clean = np.where(valid, d, 0.0).astype(np.float32)
    warped = cv2.warpPerspective(clean, matrix, (n, n), flags=cv2.INTER_NEAREST,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    warped_valid = cv2.warpPerspective(valid.astype(np.uint8), matrix, (n, n),
                                       flags=cv2.INTER_NEAREST,
                                       borderMode=cv2.BORDER_CONSTANT, borderValue=0) > 0
    if np.count_nonzero(warped_valid) < 64:
        raise ValueError("변환된 ROI 내부의 유효 Depth가 부족합니다.")
    warped[~warped_valid] = 0.0
    return warped, warped_valid, roi, ratio


def masked_gaussian(values: np.ndarray, valid: np.ndarray, kernel_size: int) -> np.ndarray:
    """Normalized blur using only valid samples; missing output is estimated.

    Returned values at invalid positions are for rendering only. This function
    deliberately does not change the original measurement-validity mask.
    """
    v = np.asarray(values, dtype=np.float32)
    m = np.asarray(valid, dtype=bool)
    if v.ndim != 2 or v.shape != m.shape:
        raise ValueError("값과 유효 마스크의 크기가 일치해야 합니다.")
    m = m & np.isfinite(v)
    if not np.any(m):
        raise ValueError("유효 측정값이 없습니다.")
    k = int(kernel_size)
    if k < 1 or k % 2 != 1:
        raise ValueError("Gaussian 커널은 양의 홀수여야 합니다.")
    weights = cv2.GaussianBlur(m.astype(np.float32), (k, k), 0)
    numer = cv2.GaussianBlur(np.where(m, v, 0.0).astype(np.float32), (k, k), 0)
    out = np.full(v.shape, float(np.median(v[m])), dtype=np.float32)
    np.divide(numer, weights, out=out, where=weights > 1e-6)
    return out


def compute_roi_height(
    depth_mm: np.ndarray,
    valid: np.ndarray,
    floor_mm: Optional[np.ndarray] = None,
    floor_valid: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Preserve the game's relative-height model while excluding missing depth.

    Without a saved floor, the 72nd percentile INSIDE valid ROI is an estimated
    reference, NOT an absolute calibrated floor. Retains the game's 0..45 mm
    clipping and 1.8 mm dead band. Returns smoothed display height and original
    joint measurement-validity mask. Missing display samples are estimates.
    """
    d = np.asarray(depth_mm, dtype=np.float32)
    m = np.asarray(valid, dtype=bool).copy()
    if d.ndim != 2 or d.shape != m.shape:
        raise ValueError("Depth와 유효 마스크의 크기가 일치해야 합니다.")
    m &= np.isfinite(d) & (d > 0.0)
    if not np.any(m):
        raise ValueError("높이를 계산할 유효 Depth가 없습니다.")
    if floor_mm is None:
        base = np.full_like(d, float(np.percentile(d[m], 72.0)))
    else:
        base = np.asarray(floor_mm, dtype=np.float32)
        if base.shape != d.shape:
            raise ValueError("바닥 영점과 Depth 크기가 다릅니다. 영점을 다시 저장하세요.")
        m &= np.isfinite(base) & (base > 0.0)
        if floor_valid is not None:
            fm = np.asarray(floor_valid, dtype=bool)
            if fm.shape != d.shape:
                raise ValueError("바닥 영점의 유효 마스크 크기가 다릅니다.")
            m &= fm
    if not np.any(m):
        raise ValueError("현재 Depth와 바닥 영점에 공통 유효 픽셀이 없습니다.")
    h = np.zeros_like(d)
    h[m] = np.clip(base[m] - d[m], 0.0, 45.0)
    h[h < 1.8] = 0.0
    seed = masked_gaussian(h, m, 5)
    seed[m] = h[m]
    med = cv2.medianBlur(seed, 5)
    return masked_gaussian(med, m, 13), m
