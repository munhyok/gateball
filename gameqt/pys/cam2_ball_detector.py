#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Raw CAM2(대각선/측면) ROI 기반 고속 공·게이트 검출 모듈 (test2.py 실시간 통합판)"""

import time
import cv2
import numpy as np


class Cam2BallDetector:
    """원본 CAM2 영상에서 캘리브레이션된 ROI/게이트 캐시를 재사용해 실시간 공을 검출한다."""

    MIN_R = 2
    MAX_R = 9
    NORMAL_P1 = 120
    NORMAL_P2 = 10
    PARTIAL_P1 = 80
    PARTIAL_P2 = 5
    S_MAX = 52
    V_MIN = 125
    MIN_CONTRAST = 24
    GATE_MARGIN = 15
    BBOX_PAD_PX = 6

    AI_COLOR_SPECS = {
        "ORANGE": {
            "label": "ORANGE",
            "hsv_lo": [3, 80, 75],
            "hsv_hi": [22, 255, 255],
            "h_eval_min": 2.0,
            "h_eval_max": 22.0,
            "s_eval_min": 75.0,
            "bgr": (0, 140, 255),
        },
        "PURPLE": {
            "label": "PURPLE",
            "hsv_lo": [124, 60, 55],
            "hsv_hi": [148, 255, 255],
            "h_eval_min": 122.0,
            "h_eval_max": 150.0,
            "s_eval_min": 55.0,
            "bgr": (235, 80, 210),
        },
        "CYAN": {
            "label": "CYAN",
            "hsv_lo": [90, 75, 130],
            "hsv_hi": [104, 255, 255],
            "h_eval_min": 89.0,
            "h_eval_max": 106.0,
            "s_eval_min": 70.0,
            "bgr": (255, 220, 40),
        },
        "BROWN": {
            "label": "BROWN",
            "hsv_lo": [4, 55, 35],
            "hsv_hi": [24, 220, 175],
            "h_eval_min": 2.0,
            "h_eval_max": 25.0,
            "s_eval_min": 45.0,
            "bgr": (50, 105, 175),
        },
    }

    @classmethod
    def resolve_ai_colors(cls, ai_color_mode: str = "PURPLE") -> tuple[str, ...]:
        mode = str(ai_color_mode or "PURPLE").strip().upper()
        if mode in ("BOTH", "PURPLE_CYAN", "TEST_BOTH"):
            return ("PURPLE", "CYAN")
        if mode in ("TEST_3", "COMPARE3", "ALL_TEST"):
            return ("PURPLE", "CYAN", "BROWN")
        if mode == "ALL":
            return ("ORANGE", "PURPLE", "CYAN", "BROWN")
        if mode in cls.AI_COLOR_SPECS:
            return (mode,)
        return ("PURPLE",)

    def __init__(self):
        self._cache_sig = None
        self._bbox = None  # (rx0, ry0, rw, rh)
        self._roi_crop = None
        self._gates_crop = []
        self._occ_crop = None
        self._near_crop = None
        self._near_regions = []
        self._grass_ref_sig = None
        self._geom_cache = {}

    def invalidate(self):
        """캐시된 ROI 및 게이트 가림/근접 마스크를 초기화한다."""
        self._cache_sig = None
        self._bbox = None
        self._roi_crop = None
        self._gates_crop = []
        self._occ_crop = None
        self._near_crop = None
        self._near_regions = []

    @staticmethod
    def _band(hsv_img: np.ndarray, lo, hi) -> np.ndarray:
        return cv2.inRange(hsv_img, np.asarray(lo, dtype=np.uint8), np.asarray(hi, dtype=np.uint8))

    @classmethod
    def detect_gates_in_roi(cls, hsv_crop: np.ndarray, roi_crop: np.ndarray):
        """크롭된 ROI HSV 영상에서 게이트 박스, 실제 픽셀 가림 마스크(occ), 근접 탐색 영역(near)을 추출한다."""
        grass = cls._band(hsv_crop, [34, 42, 15], [94, 255, 245])
        pole = cls._band(hsv_crop, [20, 100, 75], [38, 255, 255])
        red = cls._band(hsv_crop, [0, 65, 50], [8, 255, 255]) | cls._band(
            hsv_crop, [165, 60, 50], [179, 255, 255]
        )
        orange = cls._band(hsv_crop, [8, 65, 70], [36, 255, 255]) & ~pole
        pink = cls._band(hsv_crop, [147, 65, 50], [169, 255, 255])
        blue = cls._band(hsv_crop, [100, 65, 55], [126, 255, 255])

        masks = {
            "PINK": pink,
            "RED": red & ~pink,
            "BLUE": blue,
        }
        gates = []
        occ = np.zeros_like(roi_crop)
        near = np.zeros_like(roi_crop)
        k_close = np.ones((3, 3), np.uint8)
        rh, rw = roi_crop.shape[:2]

        def _pick_gate(mask_img):
            raw = mask_img & roi_crop & ~grass
            clean = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, k_close)
            cnts, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            choices = []
            for c in cnts:
                area = cv2.contourArea(c)
                rect = cv2.minAreaRect(c)
                long_s, short_s = sorted(rect[1], reverse=True)
                if 20.0 <= area <= 4500.0 and long_s >= 11.0 and (long_s / max(short_s, 1.0)) >= 1.45:
                    choices.append((area * min(long_s / max(short_s, 1.0), 6.0), c, rect, raw))
            return max(choices, key=lambda item: item[0]) if choices else None

        picked = {}
        for name, mask in masks.items():
            res_g = _pick_gate(mask)
            if res_g is not None:
                picked[name] = res_g
        if "RED" not in picked:
            res_or = _pick_gate((red | orange) & ~pink)
            if res_or is not None:
                picked["RED_ORANGE"] = res_or

        for name, (_, c, rect, raw) in picked.items():
            box = np.rint(cv2.boxPoints(rect)).astype(np.int32)
            support = np.zeros_like(roi_crop)
            cv2.drawContours(support, [c], -1, 255, -1)
            occ |= raw & support

            x, y, w, h = cv2.boundingRect(c)
            cv2.rectangle(
                near,
                (max(0, x - cls.GATE_MARGIN), max(0, y - cls.GATE_MARGIN)),
                (min(rw - 1, x + w + cls.GATE_MARGIN), min(rh - 1, y + h + cls.GATE_MARGIN)),
                255,
                -1,
            )
            gates.append((name, box))

        near_roi = near & roi_crop
        near_cnts, _ = cv2.findContours(near_roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        near_regions = [cv2.boundingRect(c) for c in near_cnts]
        return gates, occ, near_roi, near_regions

    def prepare(self, bgr2: np.ndarray, pts2, force_gates: bool = False) -> bool:
        """pts2 외접 바운딩 박스, ROI 마스크, 게이트 캐시(occ/near)를 준비한다."""
        if bgr2 is None or bgr2.size == 0 or pts2 is None or len(pts2) != 4:
            return False

        img_h, img_w = bgr2.shape[:2]
        pts_arr = np.asarray(pts2, dtype=np.float32).reshape(4, 2)
        pts_int = np.round(pts_arr).astype(np.int32)
        sig = (img_w, img_h, tuple(pts_int.ravel().tolist()))

        roi_changed = sig != self._cache_sig or self._roi_crop is None or self._bbox is None
        if roi_changed:
            x0, y0, w, h = cv2.boundingRect(pts_int)
            pad = self.BBOX_PAD_PX
            rx0 = max(0, x0 - pad)
            ry0 = max(0, y0 - pad)
            rx1 = min(img_w, x0 + w + pad)
            ry1 = min(img_h, y0 + h + pad)
            rw, rh = rx1 - rx0, ry1 - ry0
            if rw < 16 or rh < 16:
                self.invalidate()
                return False

            roi_crop = np.zeros((rh, rw), dtype=np.uint8)
            shifted_pts = pts_int - np.array([[rx0, ry0]], dtype=np.int32)
            cv2.fillPoly(roi_crop, [shifted_pts], 255)
            if cv2.countNonZero(roi_crop) < 100:
                self.invalidate()
                return False

            self._cache_sig = sig
            self._bbox = (rx0, ry0, rw, rh)
            self._roi_crop = roi_crop
            force_gates = True

        if force_gates or self._occ_crop is None or self._near_crop is None:
            rx0, ry0, rw, rh = self._bbox
            crop = bgr2[ry0 : ry0 + rh, rx0 : rx0 + rw]
            hsv_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            gates, occ, near_roi, near_regions = self.detect_gates_in_roi(hsv_crop, self._roi_crop)
            self._gates_crop = gates
            self._occ_crop = occ
            self._near_crop = near_roi
            self._near_regions = near_regions

        return True

    @staticmethod
    def _green_suppressed(crop: np.ndarray, gray: np.ndarray, s_u8: np.ndarray) -> np.ndarray:
        """잔디 초록 채널 및 고채도 영역을 억제한 그레이 영상(uint8)을 계산한다."""
        b16 = crop[:, :, 0].astype(np.int16)
        g16 = crop[:, :, 1].astype(np.int16)
        r16 = crop[:, :, 2].astype(np.int16)
        green_excess = np.maximum(g16 - ((b16 + r16) >> 1), 0)
        enh16 = gray.astype(np.int16) - ((green_excess * 3) >> 1) - (s_u8.astype(np.int16) >> 1)
        return np.clip(enh16, 0, 255).astype(np.uint8)

    @staticmethod
    def _score_to_conf(ratio: float, contrast: float, sat: float, ring_white: float) -> float:
        conf = (
            0.45 * float(ratio)
            + 0.35 * min(float(contrast), 100.0) / 100.0
            + 0.20 * (1.0 - float(sat) / 255.0)
            - 0.25 * float(ring_white)
        )
        return float(np.clip(conf, 0.0, 1.0))

    def _get_disk_ring_masks(self, fx: float, fy: float, r: float):
        """중심 소수부(0.5px 단위)와 반지름(0.5px 단위) 기준으로 disk/ring 마스크를 캐싱한다."""
        key = (round(fx * 2.0), round(fy * 2.0), round(r * 2.0))
        cached = self._geom_cache.get(key)
        if cached is not None:
            return cached
        qfx = key[0] * 0.5
        qfy = key[1] * 0.5
        qr = max(1.0, key[2] * 0.5)
        pad = int(2 * qr + 4)
        span = 2 * pad + 1
        yy, xx = np.ogrid[0:span, 0:span]
        d = (xx - (pad + qfx)) ** 2 + (yy - (pad + qfy)) ** 2
        disk = d <= max(1.0, 0.85 * qr) ** 2
        ring = (d >= (qr * 1.35 + 1.0) ** 2) & (d <= (qr * 2.0 + 2.0) ** 2)
        near_gate = d <= (qr + 3.0) ** 2
        res = (pad, int(disk.sum()), disk, ring, near_gate)
        if len(self._geom_cache) < 512:
            self._geom_cache[key] = res
        return res

    def _evaluate_candidate(
        self,
        x: float,
        y: float,
        r: float,
        partial: bool,
        source_idx: int,
        gray: np.ndarray,
        s_u8: np.ndarray,
        white_mask: np.ndarray,
        roi_crop: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
    ):
        h, w = gray.shape
        ix, iy = int(x), int(y)
        if not (0 <= ix < w and 0 <= iy < h and roi_crop[iy, ix]):
            return None
        if partial and not near_crop[iy, ix]:
            return None

        pad, disk_total, disk_tpl, ring_tpl, near_gate_tpl = self._get_disk_ring_masks(x - ix, y - iy, r)
        x0 = ix - pad
        x1 = ix + pad + 1
        y0 = iy - pad
        y1 = iy + pad + 1
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            tx0 = max(0, -x0)
            ty0 = max(0, -y0)
            tx1 = (2 * pad + 1) - max(0, x1 - w)
            ty1 = (2 * pad + 1) - max(0, y1 - h)
            x0 = max(0, x0)
            y0 = max(0, y0)
            x1 = min(w, x1)
            y1 = min(h, y1)
            disk = disk_tpl[ty0:ty1, tx0:tx1]
            ring_base = ring_tpl[ty0:ty1, tx0:tx1]
            near_gate = near_gate_tpl[ty0:ty1, tx0:tx1]
            disk_area = max(1, int(disk.sum()))
        else:
            disk = disk_tpl
            ring_base = ring_tpl
            near_gate = near_gate_tpl
            disk_area = max(1, disk_total)

        rr = roi_crop[y0:y1, x0:x1] > 0
        oo = occ_crop[y0:y1, x0:x1] > 0
        vis = disk & rr & (~oo if partial else True)
        n = int(np.count_nonzero(vis))
        frac = n / disk_area
        if n < 5 or frac < (0.25 if partial else 0.90):
            return None

        ww = white_mask[y0:y1, x0:x1]
        ratio = float(np.count_nonzero(ww & vis)) / float(n)
        if ratio < (0.60 if partial else 0.70):
            return None

        if partial and not np.any(oo & near_gate):
            return None

        ring = ring_base & rr & ~oo
        ring_n = int(np.count_nonzero(ring))
        if ring_n < 8:
            return None

        ring_white = float(np.count_nonzero(ww & ring)) / float(ring_n)
        if ring_white > 0.35:
            return None

        ss = s_u8[y0:y1, x0:x1]
        sat = float(np.median(ss[vis]))
        if sat > 50.0:
            return None

        gr = gray[y0:y1, x0:x1]
        contrast = float(np.median(gr[vis]) - np.median(gr[ring]))
        if contrast < self.MIN_CONTRAST:
            return None

        score = ratio + min(contrast, 120.0) / 120.0 + 0.25 * (1.0 - sat / 255.0) - 0.5 * ring_white
        conf = self._score_to_conf(ratio, contrast, sat, ring_white)
        return {
            "x": float(x),
            "y": float(y),
            "r": float(r),
            "ratio": ratio,
            "contrast": contrast,
            "sat": sat,
            "ring_white": ring_white,
            "score": float(score),
            "conf": conf,
            "visible": float(frac),
            "mode": "PARTIAL" if partial else "NORMAL",
            "source": source_idx,
        }

    def _run_hough_regions(
        self,
        sources,
        regions,
        partial: bool,
        gray: np.ndarray,
        s_u8: np.ndarray,
        white_mask: np.ndarray,
        roi_crop: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
        debug_circles=None,
    ):
        passed = []
        rh, rw = gray.shape
        p1 = self.PARTIAL_P1 if partial else self.NORMAL_P1
        p2 = self.PARTIAL_P2 if partial else self.NORMAL_P2
        min_dist = 3 if partial else 5

        for si, src in enumerate(sources):
            for x0, y0, w, h in regions:
                if min(w, h) < 5:
                    continue
                circles = cv2.HoughCircles(
                    src[y0 : y0 + h, x0 : x0 + w],
                    cv2.HOUGH_GRADIENT,
                    1,
                    min_dist,
                    param1=p1,
                    param2=p2,
                    minRadius=self.MIN_R,
                    maxRadius=self.MAX_R,
                )
                if circles is None:
                    continue
                for cx, cy, cr in circles[0]:
                    gx = float(cx + x0)
                    gy = float(cy + y0)
                    gr = float(cr)
                    ix, iy = int(gx), int(gy)
                    if not (0 <= ix < rw and 0 <= iy < rh and roi_crop[iy, ix]):
                        continue
                    if partial and not near_crop[iy, ix]:
                        continue
                    if debug_circles is not None:
                        debug_circles.append((gx, gy, gr, partial))
                    # 중심 주변에 흰 픽셀이 하나도 없으면 np.ogrid 정밀 평가를 건너뜀
                    ri = max(1, int(np.ceil(gr))) if partial else 1
                    if not np.any(
                        white_mask[max(0, iy - ri) : min(rh, iy + ri + 1), max(0, ix - ri) : min(rw, ix + ri + 1)]
                    ):
                        continue
                    cand = self._evaluate_candidate(
                        gx, gy, gr, partial, si, gray, s_u8, white_mask, roi_crop, occ_crop, near_crop
                    )
                    if cand is not None:
                        passed.append(cand)
            if not partial and passed and max(item["conf"] for item in passed) >= 0.78:
                break

        passed.sort(key=lambda item: item["score"], reverse=True)
        return passed

    def _evaluate_ai_color_candidate(
        self,
        x: float,
        y: float,
        r: float,
        partial: bool,
        color_enh: np.ndarray,
        h_u8: np.ndarray,
        s_u8: np.ndarray,
        color_bool: np.ndarray,
        roi_crop: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
        spec: dict,
    ):
        h, w = color_enh.shape
        ix, iy = int(x), int(y)
        if not (0 <= ix < w and 0 <= iy < h and roi_crop[iy, ix]):
            return None
        if partial and not near_crop[iy, ix]:
            return None

        pad, disk_total, disk_tpl, ring_tpl, near_gate_tpl = self._get_disk_ring_masks(x - ix, y - iy, r)
        x0, x1 = ix - pad, ix + pad + 1
        y0, y1 = iy - pad, iy + pad + 1
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            tx0, ty0 = max(0, -x0), max(0, -y0)
            tx1 = (2 * pad + 1) - max(0, x1 - w)
            ty1 = (2 * pad + 1) - max(0, y1 - h)
            x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
            disk = disk_tpl[ty0:ty1, tx0:tx1]
            ring_base = ring_tpl[ty0:ty1, tx0:tx1]
            near_gate = near_gate_tpl[ty0:ty1, tx0:tx1]
            disk_area = max(1, int(disk.sum()))
        else:
            disk, ring_base, near_gate = disk_tpl, ring_tpl, near_gate_tpl
            disk_area = max(1, disk_total)

        rr = roi_crop[y0:y1, x0:x1] > 0
        oo = occ_crop[y0:y1, x0:x1] > 0
        vis = disk & rr & (~oo if partial else True)
        n = int(np.count_nonzero(vis))
        frac = n / disk_area
        if n < 5 or frac < (0.25 if partial else 0.85):
            return None

        cm = color_bool[y0:y1, x0:x1]
        ratio = float(np.count_nonzero(cm & vis)) / float(n)
        if ratio < (0.42 if partial else 0.50):
            return None

        if partial and not np.any(oo & near_gate):
            return None

        ring = ring_base & rr & ~oo
        ring_n = int(np.count_nonzero(ring))
        if ring_n < 8:
            return None
        ring_color = float(np.count_nonzero(cm & ring)) / float(ring_n)
        if ring_color > 0.35:
            return None

        sat = float(np.median(s_u8[y0:y1, x0:x1][vis]))
        hue = float(np.median(h_u8[y0:y1, x0:x1][vis]))
        if sat < float(spec["s_eval_min"]) or not (float(spec["h_eval_min"]) <= hue <= float(spec["h_eval_max"])):
            return None

        enh_p = color_enh[y0:y1, x0:x1]
        contrast = float(np.median(enh_p[vis]) - np.median(enh_p[ring]))
        if contrast < 20.0:
            return None

        score = ratio + min(contrast, 120.0) / 120.0 + 0.25 * min(sat / 255.0, 1.0) - 0.5 * ring_color
        conf = float(
            np.clip(
                0.45 * ratio + 0.35 * min(contrast, 100.0) / 100.0 + 0.20 * min(sat / 220.0, 1.0) - 0.25 * ring_color,
                0.0,
                1.0,
            )
        )
        return {
            "x": float(x),
            "y": float(y),
            "r": float(r),
            "color": spec["label"],
            "hue": hue,
            "ratio": ratio,
            "contrast": contrast,
            "sat": sat,
            "score": float(score),
            "conf": conf,
            "mode": "PARTIAL" if partial else "NORMAL",
        }

    def _evaluate_orange_candidate(
        self,
        x: float,
        y: float,
        r: float,
        partial: bool,
        orange_enh: np.ndarray,
        h_u8: np.ndarray,
        s_u8: np.ndarray,
        orange_bool: np.ndarray,
        roi_crop: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
    ):
        return self._evaluate_ai_color_candidate(
            x,
            y,
            r,
            partial,
            orange_enh,
            h_u8,
            s_u8,
            orange_bool,
            roi_crop,
            occ_crop,
            near_crop,
            self.AI_COLOR_SPECS["ORANGE"],
        )

    def _build_ai_color_features(
        self,
        color_name: str,
        crop: np.ndarray,
        hsv_crop: np.ndarray,
        grass: np.ndarray,
        occ_crop: np.ndarray,
        pole: np.ndarray,
        roi_crop: np.ndarray,
        white_ball_crop=None,
    ):
        spec = self.AI_COLOR_SPECS[color_name]
        raw = self._band(hsv_crop, spec["hsv_lo"], spec["hsv_hi"])
        b16 = crop[:, :, 0].astype(np.int16)
        g16 = crop[:, :, 1].astype(np.int16)
        r16 = crop[:, :, 2].astype(np.int16)
        if color_name == "PURPLE":
            grass_cut = grass
            score_16 = np.minimum(b16 - g16, r16 - g16)
        elif color_name == "CYAN":
            # 초록 잔디(G >= B) 완전히 제외하고 진짜 하늘색(B > G, H>=90, V>=130)만 통과
            grass_cut = g16 >= b16
            score_16 = np.minimum(b16 - r16, (b16 - g16) + 35)
        elif color_name == "BROWN":
            grass_cut = grass
            # 갈색은 R이 B보다 높고 밝기(V<=175)가 중간 이하인 영역
            score_16 = np.where(np.maximum(np.maximum(b16, g16), r16) <= 185, r16 - b16, 0)
        else:
            grass_cut = grass
            score_16 = np.minimum(r16 - b16, (g16 - b16) << 1)

        mask = raw & roi_crop & ~grass_cut & ~occ_crop & ~pole
        if white_ball_crop is not None:
            cv2.circle(mask, (int(round(white_ball_crop[0])), int(round(white_ball_crop[1]))), 9, 0, -1)
        enh = cv2.GaussianBlur(np.clip(score_16, 0, 255).astype(np.uint8), (3, 3), 0.8)
        return mask, enh, spec

    def _detect_single_ai_color_in_crop(
        self,
        color_name: str,
        crop: np.ndarray,
        hsv_crop: np.ndarray,
        grass: np.ndarray,
        pole: np.ndarray,
        roi_crop: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
        near_regions: list,
        white_ball_crop=None,
    ):
        mask, color_enh, spec = self._build_ai_color_features(
            color_name, crop, hsv_crop, grass, occ_crop, pole, roi_crop, white_ball_crop=white_ball_crop
        )
        color_bool = mask > 0
        rh, rw = roi_crop.shape[:2]
        h_u8 = hsv_crop[:, :, 0]
        s_u8 = hsv_crop[:, :, 1]

        def _hough_color(regions, partial: bool):
            hits = []
            p1 = 70 if partial else 100
            p2 = 5 if partial else 9
            min_dist = 3 if partial else 5
            for x0, y0, w, h in regions:
                if min(w, h) < 5:
                    continue
                circles = cv2.HoughCircles(
                    color_enh[y0 : y0 + h, x0 : x0 + w],
                    cv2.HOUGH_GRADIENT,
                    1,
                    min_dist,
                    param1=p1,
                    param2=p2,
                    minRadius=self.MIN_R,
                    maxRadius=self.MAX_R,
                )
                if circles is None:
                    continue
                for cx, cy, cr in circles[0]:
                    gx, gy, gr = float(cx + x0), float(cy + y0), float(cr)
                    ix, iy = int(gx), int(gy)
                    if not (0 <= ix < rw and 0 <= iy < rh and roi_crop[iy, ix]):
                        continue
                    if partial and not near_crop[iy, ix]:
                        continue
                    if white_ball_crop is not None and float(np.hypot(gx - white_ball_crop[0], gy - white_ball_crop[1])) < 8.0:
                        continue
                    ri = max(1, int(np.ceil(gr))) if partial else 1
                    if not np.any(
                        color_bool[max(0, iy - ri) : min(rh, iy + ri + 1), max(0, ix - ri) : min(rw, ix + ri + 1)]
                    ):
                        continue
                    cand = self._evaluate_ai_color_candidate(
                        gx, gy, gr, partial, color_enh, h_u8, s_u8, color_bool, roi_crop, occ_crop, near_crop, spec
                    )
                    if cand is not None:
                        hits.append(cand)
            hits.sort(key=lambda item: item["score"], reverse=True)
            return hits

        cands = _hough_color([(0, 0, rw, rh)], False)
        if not cands and near_regions:
            cands = _hough_color(near_regions, True)
        if cands:
            return cands, mask

        k_small = np.ones((3, 3), np.uint8)
        clean_m = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
        cnts, _ = cv2.findContours(clean_m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in cnts:
            area = cv2.contourArea(cnt)
            if area < 4.0 or area > 420.0:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 0.0:
                continue
            circ = 4.0 * np.pi * area / (peri * peri)
            if circ < 0.28:
                continue
            rw_r, rh_r = cv2.minAreaRect(cnt)[1]
            aspect = max(rw_r, rh_r) / max(min(rw_r, rh_r), 1.0)
            if aspect > 1.55:
                continue
            m = cv2.moments(cnt)
            if m["m00"] <= 0.0:
                continue
            cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
            bx0, by0, bw, bh = cv2.boundingRect(cnt)
            roi_s = float(np.mean(s_u8[by0 : by0 + bh, bx0 : bx0 + bw]))
            roi_h = float(np.median(h_u8[by0 : by0 + bh, bx0 : bx0 + bw]))
            circ_score = float(np.clip((circ - 0.28) / 0.57, 0.0, 1.0))
            area_score = 1.0 if (15.0 <= area <= 260.0) else float(np.clip(area / 15.0, 0.1, 1.0))
            color_score = float(np.clip(roi_s / 180.0, 0.1, 1.0))
            conf = float(0.50 * circ_score + 0.30 * area_score + 0.20 * color_score)
            if conf < 0.25:
                continue
            score = conf * (0.7 + 0.3 * min(area / 60.0, 2.0))
            cands.append(
                {
                    "x": float(cx),
                    "y": float(cy),
                    "r": max(2.0, float(np.sqrt(area / np.pi))),
                    "color": spec["label"],
                    "hue": roi_h,
                    "sat": roi_s,
                    "conf": conf,
                    "score": float(score),
                    "mode": "CONTOUR",
                }
            )

        cands.sort(key=lambda item: item["score"], reverse=True)
        return cands, mask

    def _detect_orange_in_crop(
        self,
        crop: np.ndarray,
        hsv_crop: np.ndarray,
        roi_crop: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
        near_regions: list,
        white_ball_crop=None,
        ai_color_mode: str = "PURPLE",
        return_mask_view: bool = False,
    ):
        """AI 대결/색상 테스트용(주황·보라·하늘) 공 검출."""
        grass = self._band(hsv_crop, [34, 42, 15], [94, 255, 245])
        pole = self._band(hsv_crop, [23, 80, 70], [40, 255, 255])
        colors = self.resolve_ai_colors(ai_color_mode)

        all_cands = []
        mask_bgr = np.zeros((*roi_crop.shape[:2], 3), dtype=np.uint8) if return_mask_view else None
        for cname in colors:
            cands, mask = self._detect_single_ai_color_in_crop(
                cname,
                crop,
                hsv_crop,
                grass,
                pole,
                roi_crop,
                occ_crop,
                near_crop,
                near_regions,
                white_ball_crop=white_ball_crop,
            )
            all_cands.extend(cands)
            if mask_bgr is not None:
                mask_bgr[mask > 0] = self.AI_COLOR_SPECS[cname]["bgr"]

        all_cands.sort(key=lambda item: item["score"], reverse=True)
        if return_mask_view:
            return all_cands, mask_bgr
        return all_cands

    def _prep_patch(self, patch_bgr: np.ndarray, patch_roi: np.ndarray):
        hsv_p = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
        gray_p = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2GRAY)
        s_p = hsv_p[:, :, 1]
        v_p = hsv_p[:, :, 2]
        enh_p = self._green_suppressed(patch_bgr, gray_p, s_p)
        sources = [
            cv2.GaussianBlur(gray_p, (3, 3), 0.8),
            cv2.GaussianBlur(enh_p, (3, 3), 0.8),
        ]
        white_p = (s_p <= self.S_MAX) & (v_p >= self.V_MIN) & (patch_roi > 0)
        return hsv_p, gray_p, s_p, white_p, sources, enh_p

    def build_final_view(self, gates_bgr: np.ndarray, chosen_raw_cand=None, orange_raw_cands=None) -> np.ndarray:
        """최종 채택된 후보(원본 좌표계) 기준으로 09 Final 이미지를 생성한다."""
        final_bgr = gates_bgr.copy()
        rx0, ry0 = (self._bbox[0], self._bbox[1]) if self._bbox is not None else (0, 0)
        if chosen_raw_cand is not None:
            bx = round(float(chosen_raw_cand["x"]) - rx0)
            by = round(float(chosen_raw_cand["y"]) - ry0)
            br = max(1, round(float(chosen_raw_cand["r"])))
            col = (0, 255, 255) if chosen_raw_cand.get("mode") == "PARTIAL" else (0, 255, 0)
            cv2.circle(final_bgr, (bx, by), br, col, 1)
            cv2.drawMarker(final_bgr, (bx, by), (0, 0, 255), cv2.MARKER_CROSS, 6, 1)
            cv2.putText(
                final_bgr,
                f"{chosen_raw_cand['mode']} ({chosen_raw_cand['conf']:.2f})",
                (bx + 8, by + 10),
                0,
                0.42,
                col,
                1,
            )
        else:
            cv2.putText(final_bgr, "NOT FOUND", (12, 22), 0, 0.58, (0, 0, 255), 2)

        seen_colors = set()
        for oc in (orange_raw_cands or []):
            cname = str(oc.get("color", "ORANGE") or "ORANGE").upper()
            if cname in seen_colors:
                continue
            seen_colors.add(cname)
            ox = round(float(oc["x"]) - rx0)
            oy = round(float(oc["y"]) - ry0)
            spec = self.AI_COLOR_SPECS.get(cname, self.AI_COLOR_SPECS["ORANGE"])
            bgr_col = spec["bgr"]
            cv2.circle(final_bgr, (ox, oy), max(5, round(float(oc.get("r", 6.0)))), bgr_col, 2)
            tag = "AI" if cname == "ORANGE" else cname[:1]
            hue_val = oc.get("hue")
            lbl = f"{tag} {float(oc.get('conf', 0.0)):.2f}" + (f" H{hue_val:.0f}" if hue_val is not None else "")
            cv2.putText(final_bgr, lbl, (ox + 7, oy - 4), 0, 0.38, bgr_col, 1)
        return final_bgr

    def _build_debug_views(
        self,
        crop: np.ndarray,
        roi_crop: np.ndarray,
        enh_crop: np.ndarray,
        sources,
        white_mask: np.ndarray,
        occ_crop: np.ndarray,
        near_crop: np.ndarray,
        debug_circles: list,
        best_crop_cand,
        orange_crop_cands: list,
        ai_mask_bgr: np.ndarray | None = None,
    ) -> dict:
        """test2.py와 동일한 9단계 디버그 뷰(BGR)를 생성한다."""
        roi_bgr = cv2.bitwise_and(crop, crop, mask=roi_crop)
        gates_bgr = roi_bgr.copy()
        for name, box in self._gates_crop:
            cv2.polylines(gates_bgr, [box], True, (0, 255, 255), 1)
            cv2.putText(gates_bgr, name, tuple(box[0]), 0, 0.4, (0, 255, 255), 1)

        enh_bgr = cv2.cvtColor(enh_crop & roi_crop, cv2.COLOR_GRAY2BGR)
        canny_u8 = cv2.Canny(sources[1], self.NORMAL_P1 // 2, self.NORMAL_P1) & roi_crop
        canny_bgr = cv2.cvtColor(canny_u8, cv2.COLOR_GRAY2BGR)

        hough_bgr = roi_bgr.copy()
        for hx, hy, hr, is_p in debug_circles:
            col = (0, 255, 255) if is_p else (0, 255, 0)
            cv2.circle(hough_bgr, (round(hx), round(hy)), max(1, round(hr)), col, 1)

        white_bgr = cv2.cvtColor(white_mask.astype(np.uint8) * 255, cv2.COLOR_GRAY2BGR)
        occ_bgr = cv2.cvtColor(occ_crop, cv2.COLOR_GRAY2BGR)
        near_bgr = cv2.cvtColor(near_crop, cv2.COLOR_GRAY2BGR)

        rx0, ry0 = (self._bbox[0], self._bbox[1]) if self._bbox is not None else (0, 0)
        best_raw = (
            dict(best_crop_cand, x=best_crop_cand["x"] + rx0, y=best_crop_cand["y"] + ry0)
            if best_crop_cand is not None
            else None
        )
        orange_raw = [dict(oc, x=oc["x"] + rx0, y=oc["y"] + ry0) for oc in orange_crop_cands]
        final_bgr = self.build_final_view(gates_bgr, best_raw, orange_raw)

        views = {
            "01 ROI": roi_bgr,
            "02 Gates": gates_bgr,
            "03 Green suppression": enh_bgr,
            "04 Canny": canny_bgr,
            "05 Hough candidates": hough_bgr,
            "06 White mask": white_bgr,
            "07 Gate occlusion": occ_bgr,
            "08 Gate search": near_bgr,
            "09 Final": final_bgr,
        }
        if ai_mask_bgr is not None:
            views["10 AI Color Mask"] = ai_mask_bgr
        return views

    def detect(
        self,
        bgr2: np.ndarray,
        pts2,
        prior_raw_px=None,
        refresh_gates: bool = False,
        detect_orange: bool = False,
        include_debug_views: bool = False,
        ai_color_mode: str = "PURPLE",
    ):
        """원본 CAM2 프레임에서 공 후보(원본 좌표계) 리스트를 반환한다."""
        t0 = time.perf_counter()
        if not self.prepare(bgr2, pts2, force_gates=refresh_gates):
            return {
                "candidates": [],
                "orange_candidates": [],
                "gates_count": 0,
                "debug_views": {},
                "elapsed_ms": 0.0,
            }

        rx0, ry0, rw, rh = self._bbox
        roi_crop = self._roi_crop
        occ_crop = self._occ_crop
        near_crop = self._near_crop
        near_regions = self._near_regions

        passed = []
        # 직전 좌표가 있으면 주변 ±60px 패치만 전처리/Hough 실행 (고신뢰 시 전체 크롭 생략)
        if prior_raw_px is not None and not detect_orange and not include_debug_views:
            px_c = float(prior_raw_px[0]) - rx0
            py_c = float(prior_raw_px[1]) - ry0
            if 0.0 <= px_c < rw and 0.0 <= py_c < rh:
                half = 60
                lx0 = max(0, int(round(px_c)) - half)
                ly0 = max(0, int(round(py_c)) - half)
                lx1 = min(rw, int(round(px_c)) + half)
                ly1 = min(rh, int(round(py_c)) + half)
                if (lx1 - lx0) >= 16 and (ly1 - ly0) >= 16:
                    sub_bgr = bgr2[ry0 + ly0 : ry0 + ly1, rx0 + lx0 : rx0 + lx1]
                    sub_roi = roi_crop[ly0:ly1, lx0:lx1]
                    sub_occ = occ_crop[ly0:ly1, lx0:lx1]
                    sub_near = near_crop[ly0:ly1, lx0:lx1]
                    _, sub_gray, sub_s, sub_white, sub_srcs, _ = self._prep_patch(sub_bgr, sub_roi)
                    local_passed = self._run_hough_regions(
                        sub_srcs,
                        [(0, 0, lx1 - lx0, ly1 - ly0)],
                        False,
                        sub_gray,
                        sub_s,
                        sub_white,
                        sub_roi,
                        sub_occ,
                        sub_near,
                    )
                    if local_passed and local_passed[0]["conf"] >= 0.65:
                        for cand in local_passed:
                            cand["x"] += float(rx0 + lx0)
                            cand["y"] += float(ry0 + ly0)
                        return {
                            "candidates": local_passed,
                            "orange_candidates": [],
                            "gates_count": len(self._gates_crop),
                            "debug_views": {},
                            "elapsed_ms": (time.perf_counter() - t0) * 1000.0,
                        }

        crop = bgr2[ry0 : ry0 + rh, rx0 : rx0 + rw]
        hsv_crop, gray, s_u8, white_mask, sources, enh_crop = self._prep_patch(crop, roi_crop)
        debug_circles = [] if include_debug_views else None

        normal = self._run_hough_regions(
            sources,
            [(0, 0, rw, rh)],
            False,
            gray,
            s_u8,
            white_mask,
            roi_crop,
            occ_crop,
            near_crop,
            debug_circles=debug_circles,
        )
        if normal:
            passed = normal
        elif near_regions:
            passed = self._run_hough_regions(
                sources,
                near_regions,
                True,
                gray,
                s_u8,
                white_mask,
                roi_crop,
                occ_crop,
                near_crop,
                debug_circles=debug_circles,
            )

        orange_cands = []
        ai_mask_bgr = None
        if detect_orange:
            w_crop = (passed[0]["x"], passed[0]["y"]) if passed else None
            res_ai = self._detect_orange_in_crop(
                crop,
                hsv_crop,
                roi_crop,
                occ_crop,
                near_crop,
                near_regions,
                white_ball_crop=w_crop,
                ai_color_mode=ai_color_mode,
                return_mask_view=include_debug_views,
            )
            if include_debug_views:
                orange_cands, ai_mask_bgr = res_ai
            else:
                orange_cands = res_ai

        debug_views = {}
        if include_debug_views:
            debug_views = self._build_debug_views(
                crop=crop,
                roi_crop=roi_crop,
                enh_crop=enh_crop,
                sources=sources,
                white_mask=white_mask,
                occ_crop=occ_crop,
                near_crop=near_crop,
                debug_circles=debug_circles or [],
                best_crop_cand=passed[0] if passed else None,
                orange_crop_cands=orange_cands,
                ai_mask_bgr=ai_mask_bgr,
            )

        for oc in orange_cands:
            oc["x"] += float(rx0)
            oc["y"] += float(ry0)

        for cand in passed:
            cand["x"] += float(rx0)
            cand["y"] += float(ry0)

        return {
            "candidates": passed,
            "orange_candidates": orange_cands,
            "gates_count": len(self._gates_crop),
            "debug_views": debug_views,
            "elapsed_ms": (time.perf_counter() - t0) * 1000.0,
        }
