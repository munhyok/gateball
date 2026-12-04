#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CAM1/Depth/CAM2(측면 대각선) 경기장 RANSAC 자동 인식, 게이트 기반 CAM2 방향 동기화, ROS2 CameraInfo 3D 검증 및 지형 평탄화 모듈"""

from collections import deque
import json
import os
import time
import cv2
import numpy as np
import pyvista as pv
import trimesh

from depth_roi import warp_depth_roi, masked_gaussian, compute_roi_height

try:
    from sensor_msgs.msg import CameraInfo

    HAS_CAM_INFO = True
except ImportError:
    CameraInfo = None
    HAS_CAM_INFO = False


class VisionTerrainMixin:
    DEPTH_COURT_CFG = {
        "depth_manual_roi": True,
        "depth_roi_erode_px": 2,
        "depth_default_roi_640": [[150.0, 70.0], [490.0, 70.0], [490.0, 410.0], [150.0, 410.0]],
        "depth_auto_expand_px": 6.0,
        "valid_min_mm": 220.0,
        "valid_max_mm": 1450.0,
        "min_valid_pixel_ratio": 0.30,
        "max_camera_tilt_deg": 32.0,
        "max_plane_residual_mm": 12.0,
        "mat_rise_min_mm": 2.2,
        "mat_rise_max_mm": 135.0,
        "frame_margin_px": 2,
        "max_floor_intrusion": 0.24,
        "edge_step_min_mm": 1.8,
        "edge_inlier_min_ratio": 0.50,
        "court_real_mm": 450.0,
        "side_tol_mm": 120.0,
        "max_aspect_ratio": 1.42,
        "corner_angle_min_deg": 60.0,
        "corner_angle_max_deg": 120.0,
        "default_fx_640": 386.0,
        "default_fy_640": 386.0,
        "lock_hold_sec": 1.5,
        "jitter_deadzone_px": 1.8,
        "jitter_reset_px": 12.0,
        "smooth_alpha": 0.18,
        "median_window": 5,
        "terrain_spike_cut_mm": 15.0,
    }

    def _build_dummy_frame(self):
        bgr = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
        cv2.rectangle(bgr, (140, 60), (500, 420), (200, 200, 200), 2)
        cv2.rectangle(bgr, (195, 290), (235, 296), (35, 35, 220), -1)
        cv2.rectangle(bgr, (220, 130), (260, 136), (0, 115, 255), -1)
        cv2.rectangle(bgr, (400, 220), (406, 260), (220, 75, 25), -1)
        cv2.circle(bgr, (320, 240), 6, (0, 225, 255), -1)
        cv2.circle(bgr, (215, 350), 5, (250, 250, 250), -1)
        yy, xx = np.mgrid[0:480, 0:640].astype(np.float32)
        depth = np.full((480, 640), 712.0, dtype=np.float32)
        depth[70:410, 150:490] = 700.0 - 6.0 * np.exp(
            -((xx[70:410, 150:490] - 320.0) ** 2 + (yy[70:410, 150:490] - 240.0) ** 2) / (2.0 * 75.0 ** 2)
        )
        return bgr, depth.astype(np.float32)

    def _get_default_depth_roi_pts(self, width: int, height: int) -> list:
        """640x480 기준 기본 Depth ROI 4점을 현재 Depth 해상도에 맞게 스케일링해 반환합니다."""
        w = max(int(width), 16)
        h = max(int(height), 16)
        base = self.DEPTH_COURT_CFG.get(
            "depth_default_roi_640",
            [[150.0, 70.0], [490.0, 70.0], [490.0, 410.0], [150.0, 410.0]],
        )
        sx = float(w) / 640.0
        sy = float(h) / 480.0
        pts = np.asarray(base, dtype=np.float32).reshape(4, 2).copy()
        pts[:, 0] = np.clip(pts[:, 0] * sx, 0.0, float(w - 1))
        pts[:, 1] = np.clip(pts[:, 1] * sy, 0.0, float(h - 1))
        return pts.tolist()

    def _depth_to_colormap_bgr(self, depth_arr: np.ndarray, draw_edges: bool = True) -> np.ndarray:
        h, w = depth_arr.shape[:2]
        valid = (depth_arr > 200.0) & (depth_arr < 1500.0)
        src_roi_mask = getattr(self, "_depth_roi_source_mask", None)
        if src_roi_mask is not None and src_roi_mask.shape == (h, w) and np.any(valid & src_roi_mask):
            med = float(np.median(depth_arr[valid & src_roi_mask]))
        else:
            roi = depth_arr[h // 4 : (3 * h) // 4, w // 4 : (3 * w) // 4]
            roi_valid = (roi > 200.0) & (roi < 1500.0)
            med = (
                float(np.median(roi[roi_valid]))
                if np.any(roi_valid)
                else (float(np.median(depth_arr[valid])) if np.any(valid) else 700.0)
            )
        center = med if getattr(self, "_disp_d_center", None) is None else (0.92 * self._disp_d_center + 0.08 * med)
        self._disp_d_center = center

        vmin, vmax = center - 35.0, center + 18.0
        smooth_d = cv2.GaussianBlur(np.clip(depth_arr, vmin, vmax), (5, 5), 0)
        cmap = cv2.applyColorMap(((vmax - smooth_d) / (vmax - vmin) * 255.0).astype(np.uint8), cv2.COLORMAP_TURBO)
        if draw_edges:
            grad = cv2.magnitude(
                cv2.Sobel(smooth_d, cv2.CV_32F, 1, 0, ksize=3),
                cv2.Sobel(smooth_d, cv2.CV_32F, 0, 1, ksize=3),
            )
            edge_mask = (grad > 5.5) & valid
            cmap[edge_mask] = (0.45 * cmap[edge_mask].astype(np.float32) + 0.55 * 255.0).astype(np.uint8)
        cmap[~valid] = (25, 25, 25)
        return cmap

    @staticmethod
    def _order_quad_cw(pts4: np.ndarray) -> list:
        """마름모/대각선 시점에서도 절대 꼬이지 않는 중심각(atan2) 기반 시계방향 정렬"""
        p = np.asarray(pts4, dtype=np.float32).reshape(4, 2)
        cx, cy = float(np.mean(p[:, 0])), float(np.mean(p[:, 1]))
        angles = np.arctan2(p[:, 1] - cy, p[:, 0] - cx)
        order = np.argsort(angles)  # 이미지 좌표계(Y 아래)에서 각도 오름차순 = 시계방향(CW)!
        cw = p[order]
        # 좌상단(-3*pi/4 방향)에 가장 가까운 꼭짓점을 0번 시작점으로 회전
        tl_scores = cw[:, 0] * 0.85 + cw[:, 1] * 1.15
        start_idx = int(np.argmin(tl_scores))
        cw = np.roll(cw, -start_idx, axis=0)
        return cw.tolist()

    @staticmethod
    def _line_intersect(p1, p2, p3, p4):
        x1, y1 = float(p1[0]), float(p1[1])
        x2, y2 = float(p2[0]), float(p2[1])
        x3, y3 = float(p3[0]), float(p3[1])
        x4, y4 = float(p4[0]), float(p4[1])
        denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(denom) < 1e-6:
            return None
        px = ((x1 * y2 - y1 * x2) * (x3 - x4) - (x1 - x2) * (x3 * y4 - y3 * x4)) / denom
        py = ((x1 * y2 - y1 * x2) * (y3 - y4) - (y1 - y2) * (x3 * y4 - y3 * x4)) / denom
        return np.array([px, py], dtype=np.float32)

    @staticmethod
    def _quad_angles_deg(quad: np.ndarray) -> list:
        q = np.asarray(quad, dtype=np.float32).reshape(4, 2)
        angles = []
        for i in range(4):
            v1 = q[(i - 1) % 4] - q[i]
            v2 = q[(i + 1) % 4] - q[i]
            n1, n2 = float(np.linalg.norm(v1)), float(np.linalg.norm(v2))
            if n1 < 1e-4 or n2 < 1e-4:
                return [0.0, 0.0, 0.0, 0.0]
            cos_th = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
            angles.append(float(np.rad2deg(np.arccos(cos_th))))
        return angles

    def _fit_quad_ransac_edges(self, solid_mask: np.ndarray, oblique_view: bool = False):
        """CHAIN_APPROX_NONE 전체 경계 점 + 4변 초기 가이드 + RANSAC 직선 피팅 (대각선 마름모 뷰 완벽 지원)"""
        cnts, _ = cv2.findContours(solid_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not cnts:
            return None, 0.0
        c_dense = max(cnts, key=cv2.contourArea)
        pts = c_dense.reshape(-1, 2).astype(np.float32)
        if len(pts) < 80:
            return None, 0.0

        hull = cv2.convexHull(c_dense)
        peri = cv2.arcLength(hull, True)

        # 대각선 원근 사다리꼴일 때는 approxPolyDP 4점 가이드를 우선 사용해 빗변 기울기를 정확히 따라감
        init_box = None
        for eps in (0.020, 0.028, 0.038, 0.050):
            approx = cv2.approxPolyDP(hull, eps * peri, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                cand = np.array(self._order_quad_cw(approx.reshape(4, 2)), dtype=np.float32)
                s_lens = [float(np.linalg.norm(cand[(k + 1) % 4] - cand[k])) for k in range(4)]
                if min(s_lens) >= 40.0:
                    init_box = cand
                    break

        if init_box is None:
            rect = cv2.minAreaRect(hull)
            if min(rect[1]) < 45.0:
                return None, 0.0
            init_box = np.array(self._order_quad_cw(cv2.boxPoints(rect)), dtype=np.float32)

        fitted_lines = []
        inlier_ratios = []
        rng = np.random.default_rng(42)
        band_tol = 22.0 if oblique_view else 18.0
        trim_r = 0.12 if oblique_view else 0.14

        for i in range(4):
            p_a = init_box[i]
            p_b = init_box[(i + 1) % 4]
            seg = p_b - p_a
            seg_len = float(np.linalg.norm(seg))
            if seg_len < 35.0:
                return None, 0.0
            u_dir = seg / seg_len
            n_dir = np.array([-u_dir[1], u_dir[0]], dtype=np.float32)

            rel = pts - p_a
            proj_u = rel @ u_dir
            proj_n = np.abs(rel @ n_dir)

            band_mask = (proj_u >= trim_r * seg_len) & (proj_u <= (1.0 - trim_r) * seg_len) & (proj_n <= band_tol)
            edge_pts = pts[band_mask]
            if len(edge_pts) < 16:
                band_mask = (proj_u >= 0.06 * seg_len) & (proj_u <= 0.94 * seg_len) & (proj_n <= band_tol * 1.4)
                edge_pts = pts[band_mask]
            if len(edge_pts) < 10:
                return None, 0.0

            n_ep = len(edge_pts)
            best_inliers = None
            best_cnt = -1
            for _ in range(55):
                idx2 = rng.choice(n_ep, size=2, replace=False)
                pt1, pt2 = edge_pts[idx2[0]], edge_pts[idx2[1]]
                dv = pt2 - pt1
                dl = float(np.linalg.norm(dv))
                if dl < 12.0:
                    continue
                dv /= dl
                if abs(float(np.dot(dv, u_dir))) < 0.86:
                    continue
                dists = np.abs((edge_pts[:, 0] - pt1[0]) * (-dv[1]) + (edge_pts[:, 1] - pt1[1]) * dv[0])
                inl = dists <= 3.5
                cnt_inl = int(np.count_nonzero(inl))
                if cnt_inl > best_cnt:
                    best_cnt = cnt_inl
                    best_inliers = inl

            refine_pts = edge_pts[best_inliers] if (best_inliers is not None and best_cnt >= 8) else edge_pts
            vx, vy, x0, y0 = cv2.fitLine(refine_pts.reshape(-1, 1, 2), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
            vx, vy, x0, y0 = float(vx), float(vy), float(x0), float(y0)

            all_dists = np.abs((edge_pts[:, 0] - x0) * (-vy) + (edge_pts[:, 1] - y0) * vx)
            inlier_ratios.append(float(np.mean(all_dists <= 4.5)))

            la = np.array([x0 - 500.0 * vx, y0 - 500.0 * vy], dtype=np.float32)
            lb = np.array([x0 + 500.0 * vx, y0 + 500.0 * vy], dtype=np.float32)
            fitted_lines.append((la, lb))

        tl = self._line_intersect(*fitted_lines[0], *fitted_lines[3])
        tr = self._line_intersect(*fitted_lines[0], *fitted_lines[1])
        br = self._line_intersect(*fitted_lines[2], *fitted_lines[1])
        bl = self._line_intersect(*fitted_lines[2], *fitted_lines[3])
        if any(p is None for p in (tl, tr, br, bl)):
            return None, 0.0

        quad = np.array([tl, tr, br, bl], dtype=np.float32)
        if not cv2.isContourConvex(quad.reshape(-1, 1, 2)):
            return None, 0.0

        return np.array(self._order_quad_cw(quad), dtype=np.float32), float(np.mean(inlier_ratios))

    # =========================================================================
    # STEP 1: CAM1 상단 컬러 잔디 자동 검출
    # =========================================================================
    def detect_grass_court_auto(self, bgr: np.ndarray):
        if bgr is None or bgr.size == 0:
            return None, 0.0
        h, w = bgr.shape[:2]
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

        grass = cv2.inRange(hsv, np.array([38, 52, 28]), np.array([90, 255, 232]))
        bright_bg = cv2.inRange(hsv, np.array([0, 0, 180]), np.array([179, 65, 255]))
        grass = cv2.bitwise_and(grass, cv2.bitwise_not(bright_bg))

        grass_clean = cv2.erode(
            cv2.morphologyEx(grass, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8), iterations=1),
            np.ones((3, 3), np.uint8),
            iterations=1,
        )
        cnts, _ = cv2.findContours(grass_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            return None, 0.0

        best_quad, best_score = None, 0.0
        frame_area = float(h * w)
        for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:3]:
            if cv2.contourArea(c) < frame_area * 0.12:
                continue
            solid = np.zeros((h, w), dtype=np.uint8)
            cv2.drawContours(solid, [cv2.convexHull(c)], -1, 255, -1)
            quad, _ = self._fit_quad_ransac_edges(solid, oblique_view=False)
            if quad is None:
                continue

            if cv2.contourArea(quad.astype(np.float32)) < frame_area * 0.10:
                continue

            q_mask = np.zeros((h, w), dtype=np.uint8)
            cv2.fillPoly(q_mask, [np.round(quad).astype(np.int32)], 255)
            purity = float(np.count_nonzero(cv2.bitwise_and(grass_clean, q_mask))) / float(max(np.count_nonzero(q_mask), 1))
            if purity < 0.78:
                continue

            sides = [float(np.linalg.norm(quad[(i + 1) % 4] - quad[i])) for i in range(4)]
            if min(sides) < 40.0:
                continue
            h_ratio = max(sides[0], sides[2]) / max(min(sides[0], sides[2]), 1.0)
            v_ratio = max(sides[1], sides[3]) / max(min(sides[1], sides[3]), 1.0)
            if h_ratio > 1.55 or v_ratio > 1.55:
                continue

            score = purity * 0.72 + max(0.0, 1.0 - max(h_ratio - 1.0, v_ratio - 1.0) * 1.1) * 0.28
            if score > best_score:
                best_score = score
                best_quad = quad.tolist()

        return (best_quad, float(np.clip(best_score, 0.0, 1.0))) if best_quad is not None else (None, 0.0)

    # =========================================================================
    # STEP 5(보조캠): 대각선·측면 잔디 자동 검출 + CAM1 게이트 기준 방향 자동 동기화
    # =========================================================================
    def _align_cam2_quad_to_cam1_gates(self, bgr2: np.ndarray, quad4: np.ndarray) -> np.ndarray:
        """보조캠이 90도/180도/270도 옆에서 보고 있어도 CAM1에 잠긴 게이트(빨·주·파) 위치와 일치하도록 4점 순서를 자동 회전"""
        ref_gates = getattr(self, "locked_gates_pose_mm", None) or getattr(self, "gates_pose_mm", {})
        if len(ref_gates) < 2 or bgr2 is None:
            return quad4

        sz = 240
        dst_sq = np.float32([[0, 0], [sz - 1, 0], [sz - 1, sz - 1], [0, sz - 1]])
        M0 = cv2.getPerspectiveTransform(quad4.astype(np.float32), dst_sq)
        warped = cv2.warpPerspective(bgr2, M0, (sz, sz))
        hsv = cv2.cvtColor(warped, cv2.COLOR_BGR2HSV)
        grass_m = cv2.inRange(hsv, np.array([34, 42, 15]), np.array([94, 255, 245]))
        pole_m = cv2.inRange(hsv, np.array([20, 100, 75]), np.array([38, 255, 255]))
        not_grass = cv2.bitwise_not(grass_m)

        pink_m = cv2.bitwise_and(cv2.inRange(hsv, np.array([147, 65, 50]), np.array([169, 255, 255])), not_grass)
        orange_m = cv2.bitwise_and(
            cv2.inRange(hsv, np.array([8, 65, 70]), np.array([36, 255, 255])),
            cv2.bitwise_and(not_grass, cv2.bitwise_not(pole_m)),
        )
        red_raw = (
            cv2.inRange(hsv, np.array([0, 65, 50]), np.array([8, 255, 255]))
            | cv2.inRange(hsv, np.array([165, 60, 50]), np.array([179, 255, 255]))
        )
        red_m = cv2.bitwise_and(red_raw, cv2.bitwise_and(not_grass, cv2.bitwise_not(pink_m)))
        blue_m = cv2.bitwise_and(cv2.inRange(hsv, np.array([100, 65, 55]), np.array([125, 255, 255])), not_grass)

        def _pick_gate_uv(m_img):
            m_clean = cv2.morphologyEx(m_img, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
            cnts, _ = cv2.findContours(m_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts:
                return None
            bar_choices = []
            for c in cnts:
                a = cv2.contourArea(c)
                if a < 10.0:
                    continue
                rect = cv2.minAreaRect(c)
                l, s = sorted(rect[1], reverse=True)
                if l >= 8.0 and (l / max(s, 1.0)) >= 1.45:
                    bar_choices.append((a * min(l / max(s, 1.0), 6.0), c))
            if bar_choices:
                c_best = max(bar_choices, key=lambda item: item[0])[1]
            else:
                c_best = max(cnts, key=cv2.contourArea)
                if cv2.contourArea(c_best) < 10.0:
                    return None
            mm = cv2.moments(c_best)
            if mm["m00"] <= 0:
                return None
            nx = (mm["m10"] / mm["m00"]) / (sz * 0.5) - 1.0
            ny = 1.0 - (mm["m01"] / mm["m00"]) / (sz * 0.5)
            return (nx, ny)

        obs_uv = {}
        if 1 in ref_gates:
            uv1 = _pick_gate_uv(red_m)
            if uv1 is not None:
                obs_uv[1] = uv1
        if 2 in ref_gates:
            uv2 = _pick_gate_uv(pink_m) or _pick_gate_uv(orange_m)
            if uv2 is not None:
                obs_uv[2] = uv2
        if 3 in ref_gates:
            uv3 = _pick_gate_uv(blue_m)
            if uv3 is not None:
                obs_uv[3] = uv3

        if len(obs_uv) < 2:
            return quad4

        best_shift = 0
        best_err = 1e9
        half_mm = self.size_mm * 0.5
        for shift in range(4):
            err_sum = 0.0
            for gid, (ux, uy) in obs_uv.items():
                if shift == 0:
                    rx, ry = ux, uy
                elif shift == 1:
                    rx, ry = -uy, ux
                elif shift == 2:
                    rx, ry = -ux, -uy
                else:
                    rx, ry = uy, -ux
                tx = float(ref_gates[gid][0]) / half_mm
                ty = float(ref_gates[gid][1]) / half_mm
                err_sum += float(np.hypot(rx - tx, ry - ty))
            if err_sum < best_err:
                best_err = err_sum
                best_shift = shift

        if best_shift != 0 and (best_err / len(obs_uv)) < 0.55:
            return np.roll(quad4, -best_shift, axis=0)
        return quad4

    def _ensure_cam2_pts2_aligned_with_gates(self, bgr2: np.ndarray, force: bool = False, save_disk: bool = True) -> bool:
        """저장된 pts2가 게이트 배치와 90°/180° 어긋난 경우 자동 회전 보정 (H_cam2_to_mm 미보정 시)."""
        if not force and getattr(self, "_cam2_pts2_auto_aligned", False):
            return False
        if getattr(self, "H_cam2_to_mm", None) is not None:
            self._cam2_pts2_auto_aligned = True
            return False
        pts2 = getattr(self, "pts2", None)
        if bgr2 is None or pts2 is None or len(pts2) != 4:
            return False
        ref_gates = getattr(self, "locked_gates_pose_mm", None) or getattr(self, "gates_pose_mm", {})
        if len(ref_gates) < 2:
            return False

        self._cam2_pts2_auto_aligned = True
        cur = np.asarray(pts2, dtype=np.float32).reshape(4, 2)
        aligned = self._align_cam2_quad_to_cam1_gates(bgr2, cur)
        if float(np.max(np.linalg.norm(aligned - cur, axis=1))) <= 5.0:
            return False

        self.pts2 = aligned.tolist()
        if (
            save_disk
            and not bool(getattr(self, "_calibration_commit_pending", False))
            and hasattr(self, "corners2_path")
            and self.corners2_path
        ):
            try:
                np.save(self.corners2_path, np.array(self.pts2, dtype=np.float32))
            except Exception:
                pass
        if hasattr(self, "_invalidate_cam2_detector"):
            self._invalidate_cam2_detector()
        dash = getattr(self, "cam2_debug_dashboard", None)
        if dash is not None:
            dash.append_log("CAM2 모서리 방향 자동 보정 (게이트 기준 회전 동기화)")
        return True

    def detect_cam2_grass_auto(self, bgr2: np.ndarray):
        """측면/대각선 보조캠 전용 초록 잔디 매트 4꼭짓점 자동 검출 + 신뢰도 점수(0~1) 반환"""
        if bgr2 is None or bgr2.size == 0:
            return None, 0.0, "보조캠 영상 대기 중"

        h, w = bgr2.shape[:2]
        hsv = cv2.cvtColor(bgr2, cv2.COLOR_BGR2HSV)
        b_ch = bgr2[:, :, 0].astype(np.int16)
        g_ch = bgr2[:, :, 1].astype(np.int16)
        r_ch = bgr2[:, :, 2].astype(np.int16)

        mask_hsv = cv2.inRange(hsv, np.array([33, 38, 22]), np.array([92, 255, 238]))
        mask_dom = ((g_ch - r_ch >= 8) & (g_ch - b_ch >= 6)).astype(np.uint8) * 255
        raw = cv2.bitwise_and(mask_hsv, mask_dom)

        k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        clean = cv2.morphologyEx(raw, cv2.MORPH_OPEN, k_open, iterations=1)
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, k_close, iterations=1)

        cnts, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            return None, 0.0, "잔디 매트 영역 탐색 중..."

        c_main = max(cnts, key=cv2.contourArea)
        frame_area = float(h * w)
        if cv2.contourArea(c_main) < frame_area * 0.10:
            return None, 0.0, "잔디 매트 면적이 너무 작습니다"

        solid = np.zeros((h, w), dtype=np.uint8)
        cv2.drawContours(solid, [c_main], -1, 255, -1)
        solid = cv2.morphologyEx(solid, cv2.MORPH_CLOSE, np.ones((19, 19), np.uint8), iterations=1)

        quad, inlier_ratio = self._fit_quad_ransac_edges(solid, oblique_view=True)
        if quad is None:
            return None, 0.0, "측면 4변 직선 피팅 중..."

        if inlier_ratio < 0.58:
            return quad.tolist(), float(inlier_ratio * 0.6), f"테두리 직선성 확인 중 ({inlier_ratio*100:.0f}%)"

        if (
            np.any(quad[:, 0] < -12)
            or np.any(quad[:, 0] > w + 12)
            or np.any(quad[:, 1] < -12)
            or np.any(quad[:, 1] > h + 12)
        ):
            return None, 0.0, "보조캠 화각 안에 네 모서리가 들어오게 해주세요"

        quad[:, 0] = np.clip(quad[:, 0], 1.0, float(w - 2))
        quad[:, 1] = np.clip(quad[:, 1], 1.0, float(h - 2))

        angles = self._quad_angles_deg(quad)
        if min(angles) < 32.0 or max(angles) > 152.0:
            return None, 0.0, f"마름모 내각 범위 초과 ({min(angles):.0f}°~{max(angles):.0f}°)"

        sides = [float(np.linalg.norm(quad[(i + 1) % 4] - quad[i])) for i in range(4)]
        if min(sides) < 55.0:
            return None, 0.0, "변 길이가 너무 짧습니다"

        opp1 = max(sides[0], sides[2]) / max(min(sides[0], sides[2]), 1.0)
        opp2 = max(sides[1], sides[3]) / max(min(sides[1], sides[3]), 1.0)
        if opp1 > 2.65 or opp2 > 2.65:
            return None, 0.0, "원근 비대칭 과다"

        q_mask = np.zeros((h, w), dtype=np.uint8)
        cv2.fillPoly(q_mask, [np.round(quad).astype(np.int32)], 255)
        q_area = max(np.count_nonzero(q_mask), 1)
        purity = float(np.count_nonzero(cv2.bitwise_and(solid, q_mask))) / float(q_area)
        if purity < 0.76:
            return quad.tolist(), float(purity * 0.7), f"사각형 내부 잔디 비율 부족 ({purity*100:.0f}%)"

        quad = self._align_cam2_quad_to_cam1_gates(bgr2, quad)

        hist2 = getattr(self, "_cam2_quad_history", None)
        if hist2 is None:
            hist2 = deque(maxlen=5)
            self._cam2_quad_history = hist2
        if len(hist2) > 0 and float(np.max(np.linalg.norm(quad - hist2[-1], axis=1))) > 28.0:
            hist2.clear()
        hist2.append(quad.copy())
        stable_q2 = np.median(np.stack(list(hist2), axis=0), axis=0).astype(np.float32)

        conf = float(np.clip(purity * 0.55 + inlier_ratio * 0.45, 0.0, 1.0))
        return stable_q2.tolist(), conf, f"신뢰도 {conf*100:.0f}% (직선 {inlier_ratio*100:.0f}%)"

    # =========================================================================
    # STEP 2: 순수 컬러맵 OpenCV 메인 검출 + 기울기 보정 뎁스 행렬 검증 + ROS2 CameraInfo
    # =========================================================================
    def _ensure_depth_cam_info_subs(self):
        if getattr(self, "_cam_info_sub_ready", False):
            return
        self._cam_info_sub_ready = True
        if not hasattr(self, "_depth_cam_info_map") or self._depth_cam_info_map is None:
            self._depth_cam_info_map = {}
        if not HAS_CAM_INFO or CameraInfo is None:
            return
        node = getattr(getattr(self, "cam", None), "node", None)
        if node is None:
            # _use_external_ros_depth=True 인 통합 GUI에서는 RosBridgeThread가 _on_depth_cam_info를 직접 전달
            return

        self._cam_info_subs = []
        for itopic in (
            "/camera/camera/depth/camera_info",
            "/camera/depth/camera_info",
            "/camera/camera/aligned_depth_to_color/camera_info",
            "/camera/aligned_depth_to_color/camera_info",
        ):
            prefix = itopic.rsplit("/", 1)[0]
            try:
                self._cam_info_subs.append(
                    node.create_subscription(CameraInfo, itopic, lambda msg, p=prefix: self._on_depth_cam_info(msg, p), 5)
                )
            except Exception:
                pass

    def _on_depth_cam_info(self, msg, prefix: str):
        try:
            dmap = getattr(self, "_depth_cam_info_map", None)
            if dmap is None:
                dmap = {}
                self._depth_cam_info_map = dmap
            norm_prefix = prefix.rsplit("/", 1)[0] if prefix.endswith("/camera_info") else prefix
            k = list(msg.k)
            if len(k) >= 6 and float(k[0]) > 50.0 and float(k[4]) > 50.0:
                dmap[norm_prefix] = (
                    float(k[0]), float(k[4]), float(k[2]), float(k[5]), int(msg.width), int(msg.height)
                )
        except Exception:
            pass

    def _get_depth_intrinsics(self, dw: int, dh: int):
        self._ensure_depth_cam_info_subs()
        cfg_d = self.DEPTH_COURT_CFG
        active_topic = getattr(getattr(self, "cam", None), "_active_depth_topic", None) or ""
        prefix = active_topic.rsplit("/", 1)[0] if "/" in active_topic else ""
        info_map = getattr(self, "_depth_cam_info_map", {})
        info = info_map.get(prefix) or (next(iter(info_map.values())) if info_map else None)

        if info is not None:
            fx0, fy0, cx0, cy0, iw, ih = info
            sx, sy = float(dw) / float(max(iw, 1)), float(dh) / float(max(ih, 1))
            return fx0 * sx, fy0 * sy, float(dw - 1) - (cx0 * sx), float(dh - 1) - (cy0 * sy)

        sx, sy = float(dw) / 640.0, float(dh) / 480.0
        if "aligned_depth_to_color" in active_topic:
            return 608.0 * sx, 608.0 * sy, float(dw) * 0.5, float(dh) * 0.5
        return cfg_d["default_fx_640"] * sx, cfg_d["default_fy_640"] * sy, float(dw) * 0.5, float(dh) * 0.5

    def _extract_opencv_cmap_mat_mask(self, d_f32: np.ndarray, valid: np.ndarray) -> np.ndarray:
        cmap_pure = self._depth_to_colormap_bgr(d_f32, draw_edges=False)
        hsv = cv2.cvtColor(cmap_pure, cv2.COLOR_BGR2HSV)
        b_ch = cmap_pure[:, :, 0].astype(np.int16)
        g_ch = cmap_pure[:, :, 1].astype(np.int16)

        mask_hsv = cv2.inRange(hsv, np.array([36, 58, 85]), np.array([91, 255, 255]))
        mask_gb = (g_ch >= (b_ch - 15)).astype(np.uint8) * 255
        raw = cv2.bitwise_and(cv2.bitwise_and(mask_hsv, mask_gb), valid.astype(np.uint8) * 255)

        k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
        opened = cv2.morphologyEx(raw, cv2.MORPH_OPEN, k_open, iterations=1)
        return cv2.morphologyEx(opened, cv2.MORPH_CLOSE, k_close, iterations=1)

    def _fit_floor_plane_mm(self, d_f32: np.ndarray, valid: np.ndarray, exclude_mask: np.ndarray = None):
        dh, dw = d_f32.shape[:2]
        floor_cand = valid.copy()
        if exclude_mask is not None and np.any(exclude_mask > 0):
            dil = cv2.dilate(exclude_mask, np.ones((17, 17), np.uint8), iterations=1)
            if np.count_nonzero(valid & (dil == 0)) >= 500:
                floor_cand = valid & (dil == 0)

        ys, xs = np.where(floor_cand)
        if len(xs) < 500:
            return None, "유효한 바닥 뎁스 픽셀이 부족합니다"

        step = max(1, len(xs) // 5000)
        xf = xs[::step].astype(np.float32)
        yf = ys[::step].astype(np.float32)
        zf = d_f32[ys[::step], xs[::step]].astype(np.float32)

        if exclude_mask is None or not np.any(exclude_mask > 0):
            z_lo = float(np.percentile(zf, 35.0))
            keep = zf >= z_lo
            if np.count_nonzero(keep) >= 250:
                xf, yf, zf = xf[keep], yf[keep], zf[keep]

        coeffs = None
        for _ in range(4):
            if len(xf) < 120:
                break
            A = np.column_stack([xf, yf, np.ones_like(xf)])
            coeffs, _, _, _ = np.linalg.lstsq(A, zf, rcond=None)
            pred = coeffs[0] * xf + coeffs[1] * yf + coeffs[2]
            inliers = np.abs(zf - pred) < 10.0
            if np.count_nonzero(inliers) < 120:
                break
            xf, yf, zf = xf[inliers], yf[inliers], zf[inliers]

        if coeffs is None:
            return None, "바닥 기준면 계산 실패"

        a, b, c = float(coeffs[0]), float(coeffs[1]), float(coeffs[2])
        res_med = float(np.median(np.abs(zf - (a * xf + b * yf + c))))
        fx, fy, _, _ = self._get_depth_intrinsics(dw, dh)
        z_mid = max(a * (dw * 0.5) + b * (dh * 0.5) + c, 250.0)
        tilt_deg = float(np.rad2deg(np.arctan(np.hypot(a * fx / z_mid, b * fy / z_mid))))

        yy, xx = np.mgrid[0:dh, 0:dw].astype(np.float32)
        plane_mm = (a * xx + b * yy + c).astype(np.float32)
        return (plane_mm, tilt_deg, res_med), ""

    def _measure_quad_3d_sides_mm(self, quad: np.ndarray, d_f32: np.ndarray, plane_mm: np.ndarray, valid: np.ndarray):
        dh, dw = d_f32.shape[:2]
        fx, fy, cx, cy = self._get_depth_intrinsics(dw, dh)
        pts_3d = []
        for u, v in quad:
            ui = int(np.clip(round(float(u)), 0, dw - 1))
            vi = int(np.clip(round(float(v)), 0, dh - 1))
            patch_d = d_f32[max(0, vi - 8) : min(dh, vi + 9), max(0, ui - 8) : min(dw, ui + 9)]
            patch_v = valid[max(0, vi - 8) : min(dh, vi + 9), max(0, ui - 8) : min(dw, ui + 9)]
            z_mm = float(np.median(patch_d[patch_v])) if np.any(patch_v) else float(plane_mm[vi, ui] - 8.0)
            pts_3d.append(np.array([(float(u) - cx) * z_mm / fx, (float(v) - cy) * z_mm / fy, z_mm], dtype=np.float32))
        return [float(np.linalg.norm(pts_3d[(i + 1) % 4] - pts_3d[i])) for i in range(4)]

    def validate_depth_court_strict(self, depth_arr: np.ndarray):
        cfg_d = self.DEPTH_COURT_CFG
        diag = {"sides_mm": [0.0, 0.0, 0.0, 0.0], "tilt_deg": 0.0, "step_mm": 0.0, "mode": "NONE"}

        if depth_arr is None or depth_arr.size == 0:
            return False, None, "리얼센스 뎁스(ROS2) 신호 수신 대기 중...", diag

        d_f32 = np.asarray(depth_arr, dtype=np.float32)
        dh, dw = d_f32.shape[:2]
        valid = (d_f32 >= cfg_d["valid_min_mm"]) & (d_f32 <= cfg_d["valid_max_mm"])

        valid_ratio = float(np.count_nonzero(valid)) / float(max(dh * dw, 1))
        if valid_ratio < cfg_d["min_valid_pixel_ratio"]:
            return False, None, f"뎁스 유효 화면 부족 ({valid_ratio*100:.0f}%)", diag

        mask_cmap = self._extract_opencv_cmap_mat_mask(d_f32, valid)
        plane_res, err_msg = self._fit_floor_plane_mm(d_f32, valid, exclude_mask=mask_cmap)
        if plane_res is None:
            return False, None, err_msg, diag

        plane_mm, tilt_deg, res_med = plane_res
        diag["tilt_deg"] = tilt_deg
        if tilt_deg > cfg_d["max_camera_tilt_deg"]:
            return False, None, f"카메라 과도 기울기 ({tilt_deg:.1f}°)", diag
        if res_med > cfg_d["max_plane_residual_mm"]:
            return False, None, f"바닥 기준면 불균일 ({res_med:.1f}mm)", diag

        elev_smooth = cv2.GaussianBlur(
            np.where(valid, plane_mm - d_f32, 0.0).astype(np.float32), (5, 5), 0
        )
        mask_mm = (
            valid & (elev_smooth >= cfg_d["mat_rise_min_mm"]) & (elev_smooth <= cfg_d["mat_rise_max_mm"])
        ).astype(np.uint8) * 255
        mask_mm = cv2.morphologyEx(mask_mm, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8), iterations=1)
        mask_mm = cv2.morphologyEx(mask_mm, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8), iterations=1)

        margin = int(cfg_d["frame_margin_px"])
        reject_reason = "파란 바닥 위 초록 매트 탐색 중..."
        best_fail_quad = None

        for mode_tag, src_mask in (("CMAP_OPENCV", mask_cmap), ("MM_ELEV", mask_mm)):
            cnts, _ = cv2.findContours(src_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts:
                continue

            for c_raw in sorted(cnts, key=cv2.contourArea, reverse=True)[:2]:
                if cv2.contourArea(c_raw) < float(dh * dw) * 0.05:
                    continue

                solid = np.zeros((dh, dw), dtype=np.uint8)
                cv2.drawContours(solid, [c_raw], -1, 255, -1)
                solid = cv2.morphologyEx(solid, cv2.MORPH_CLOSE, np.ones((13, 13), np.uint8), iterations=1)

                quad, inlier_ratio = self._fit_quad_ransac_edges(solid, oblique_view=False)
                if quad is None:
                    reject_reason = "매트 외곽 4변 직선 추출 대기 중"
                    continue

                best_fail_quad = quad

                if inlier_ratio < cfg_d["edge_inlier_min_ratio"]:
                    reject_reason = f"테두리 직선성 확인 중 ({inlier_ratio*100:.0f}%)"
                    continue

                if (
                    np.any(quad[:, 0] < margin)
                    or np.any(quad[:, 0] > dw - 1 - margin)
                    or np.any(quad[:, 1] < margin)
                    or np.any(quad[:, 1] > dh - 1 - margin)
                ):
                    reject_reason = "경기장 모서리가 화면 끝에 닿았습니다"
                    continue

                angles = self._quad_angles_deg(quad)
                if min(angles) < cfg_d["corner_angle_min_deg"] or max(angles) > cfg_d["corner_angle_max_deg"]:
                    reject_reason = f"사각형 각도 틀어짐 ({min(angles):.0f}°~{max(angles):.0f}°)"
                    continue

                q_mask = np.zeros((dh, dw), dtype=np.uint8)
                cv2.fillPoly(q_mask, [np.round(quad).astype(np.int32)], 255)
                q_area = max(np.count_nonzero(q_mask), 1)
                if q_area > int(dh * dw * 0.72):
                    reject_reason = "검출 영역 과대 (바닥 합체 차단)"
                    continue

                inside_valid = (q_mask > 0) & valid
                if np.count_nonzero(inside_valid) < int(q_area * 0.35):
                    reject_reason = "매트 내부 유효 뎁스 부족"
                    continue

                floor_like = inside_valid & (elev_smooth < 2.2)
                floor_intrusion = float(np.count_nonzero(floor_like)) / float(np.count_nonzero(inside_valid))
                if floor_intrusion > cfg_d["max_floor_intrusion"]:
                    reject_reason = f"내부 맨바닥 침범 ({floor_intrusion*100:.0f}%)"
                    continue

                eroded = cv2.erode(q_mask, np.ones((11, 11), np.uint8), iterations=1)
                dilated = cv2.dilate(q_mask, np.ones((17, 17), np.uint8), iterations=1)
                in_ring = (q_mask > 0) & (eroded == 0) & valid
                out_ring = (dilated > 0) & (q_mask == 0) & valid & (elev_smooth < 25.0)

                step_mm = float(np.median(elev_smooth[inside_valid]))
                if np.count_nonzero(in_ring) > 30 and np.count_nonzero(out_ring) > 30:
                    step_mm = float(np.median(elev_smooth[in_ring]) - np.median(elev_smooth[out_ring]))
                if step_mm < cfg_d["edge_step_min_mm"]:
                    reject_reason = f"매트 높이 단차 미약 ({step_mm:.1f}mm)"
                    continue

                sides_mm = self._measure_quad_3d_sides_mm(quad, d_f32, plane_mm, valid)
                diag["sides_mm"] = sides_mm
                diag["step_mm"] = step_mm
                diag["mode"] = mode_tag

                min_s, max_s = min(sides_mm), max(sides_mm)
                target_mm, tol_mm = cfg_d["court_real_mm"], cfg_d["side_tol_mm"]
                if min_s < (target_mm - tol_mm) or max_s > (target_mm + tol_mm):
                    reject_reason = f"3D 치수 확인 ({min_s:.0f}~{max_s:.0f}mm)"
                    continue

                w_avg = 0.5 * (sides_mm[0] + sides_mm[2])
                h_avg = 0.5 * (sides_mm[1] + sides_mm[3])
                if max(w_avg, h_avg) / max(min(w_avg, h_avg), 1.0) > cfg_d["max_aspect_ratio"]:
                    reject_reason = "정사각형 비율 벗어남"
                    continue

                hist = getattr(self, "_depth_quad_history", None)
                if hist is None:
                    hist = deque(maxlen=int(cfg_d.get("median_window", 5)))
                    self._depth_quad_history = hist
                if len(hist) > 0 and float(np.max(np.linalg.norm(quad - hist[-1], axis=1))) > 25.0:
                    hist.clear()
                hist.append(quad.copy())
                stable_quad = np.median(np.stack(list(hist), axis=0), axis=0).astype(np.float32)
                expand_px = float(cfg_d.get("depth_auto_expand_px", 0.0) or 0.0)
                if expand_px > 0.0:
                    stable_quad = self._expand_quad_px(stable_quad, expand_px, dw, dh)

                ok_msg = f"검증 통과 ({w_avg:.0f}×{h_avg:.0f}mm, 단차 {step_mm:.1f}mm, 직선 {inlier_ratio*100:.0f}%)"
                return True, stable_quad, ok_msg, diag

        if hasattr(self, "_depth_quad_history"):
            self._depth_quad_history.clear()
        return False, best_fail_quad, reject_reason, diag

    @staticmethod
    def _expand_quad_px(quad: np.ndarray, expand_px: float, width: int, height: int) -> np.ndarray:
        """검출된 사각형 각 변을 바깥쪽으로 expand_px 만큼 넉넉히 확장합니다."""
        q = np.asarray(quad, dtype=np.float32).copy()
        if q.shape != (4, 2) or expand_px <= 0.0:
            return q
        center = np.mean(q, axis=0)
        vecs = q - center
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms > 1e-3, norms, 1.0)
        q_out = q + (vecs / norms) * (float(expand_px) * 1.4142135)
        q_out[:, 0] = np.clip(q_out[:, 0], 0.0, float(max(width - 1, 1)))
        q_out[:, 1] = np.clip(q_out[:, 1], 0.0, float(max(height - 1, 1)))
        return q_out.astype(np.float32)

    def auto_detect_depth_court_corners(self, depth_arr: np.ndarray, bgr_shape=None):
        ok, quad, _, _ = self.validate_depth_court_strict(depth_arr)
        return quad if ok else None

    # =========================================================================
    # 골스틱 / 게이트 / 공 인식 및 주변 지형 평탄화
    # =========================================================================
    def _detect_goalstick_from_depth(self):
        d_warp = getattr(self, "latest_warped_depth", None)
        if d_warp is None or d_warp.size == 0:
            return None

        d_f32 = np.asarray(d_warp, dtype=np.float32)
        valid = np.isfinite(d_f32) & (d_f32 > 200.0) & (d_f32 < 1500.0)
        roi_valid = getattr(self, "latest_warped_depth_valid_mask", None)
        if roi_valid is not None and roi_valid.shape == d_f32.shape:
            valid &= roi_valid
        if not np.any(valid):
            return None

        floor_ref = (
            self.floor_mm
            if getattr(self, "floor_mm", None) is not None and self.floor_mm.shape == d_f32.shape
            else None
        )
        if floor_ref is not None:
            floor_valid = getattr(self, "_floor_valid_mask", None)
            if floor_valid is not None and floor_valid.shape == d_f32.shape:
                valid &= floor_valid
            if not np.any(valid):
                return None
            rise = np.where(valid, np.asarray(floor_ref, dtype=np.float32) - d_f32, 0.0).astype(np.float32)
        else:
            med_val = float(np.median(d_f32[valid]))
            filled = np.where(valid, d_f32, med_val).astype(np.float32)
            d_min, d_max = float(np.min(filled)), float(np.max(filled))
            span = max(d_max - d_min, 1.0)
            filled_u8 = np.clip(((filled - d_min) / span) * 255.0, 0, 255).astype(np.uint8)
            bg_f32 = d_min + (cv2.medianBlur(filled_u8, 25).astype(np.float32) / 255.0) * span
            rise = np.where(valid, bg_f32 - d_f32, 0.0).astype(np.float32)

        rise = masked_gaussian(rise, valid, 5)
        h, w = rise.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        x_mm_grid = (xx / float(max(w - 1, 1))) * self.size_mm - (self.size_mm / 2.0)
        y_mm_grid = (self.size_mm / 2.0) - (yy / float(max(h - 1, 1))) * self.size_mm

        mask = valid & (rise >= 6.0) & (np.hypot(x_mm_grid, y_mm_grid) <= 125.0)
        if not np.any(mask):
            mask = valid & (rise >= 5.0)
        if not np.any(mask):
            return None

        peak_val = float(np.max(rise[mask]))
        if peak_val < 5.0:
            return None

        cnts, _ = cv2.findContours(
            ((rise >= peak_val * 0.65) & mask).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        best_pt, best_score = None, -1e9
        for c in cnts:
            area = cv2.contourArea(c)
            if 1.0 <= area <= 400.0:
                m = cv2.moments(c)
                if m["m00"] > 0:
                    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
                    x_mm = (cx / float(max(w - 1, 1))) * self.size_mm - (self.size_mm / 2.0)
                    y_mm = (self.size_mm / 2.0) - (cy / float(max(h - 1, 1))) * self.size_mm
                    score = peak_val * 2.0 - 0.15 * float(np.hypot(x_mm, y_mm)) + 0.1 * area
                    if score > best_score:
                        best_score = score
                        best_pt = ((float(x_mm), float(y_mm)), (float(cx), float(cy)))
        return best_pt

    def _contour_to_pose_mm(self, cnt):
        m = cv2.moments(cnt)
        if m["m00"] <= 0:
            return None
        cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
        x_mm = (cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)
        y_mm = (self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm
        rect = cv2.minAreaRect(cnt)
        (w_px, h_px), angle_deg = rect[1], rect[2]
        if w_px < h_px:
            angle_deg += 90.0
        return (float(x_mm), float(y_mm), -float(angle_deg)), (float(cx), float(cy)), cv2.boxPoints(rect)

    def _mm_to_warp_px(self, x_mm: float, y_mm: float):
        u = ((float(x_mm) + self.size_mm / 2.0) / self.size_mm) * self.warp_size
        v = ((self.size_mm / 2.0 - float(y_mm)) / self.size_mm) * self.warp_size
        return (u, v)

    def _cam2_pole_px_in_warp(self, pole_xy):
        px_mm, py_mm = float(pole_xy[0]), float(pole_xy[1])
        H_mat = getattr(self, "H_cam2_to_mm", None)
        if H_mat is not None:
            try:
                H_inv = np.linalg.inv(H_mat)
                uv = cv2.perspectiveTransform(
                    np.array([[[px_mm, py_mm]]], dtype=np.float32), H_inv
                )[0][0]
                return (float(uv[0]), float(uv[1]))
            except Exception:
                pass
        ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
        return self._mm_to_warp_px(px_mm - float(ox), py_mm - float(oy))

    def _detect_scene(self, warped_bgr: np.ndarray, track_gates: bool = True):
        is_cam2_call = bool(getattr(self, "_in_cam2_detect", False)) or (
            warped_bgr is getattr(self, "latest_warped_bgr2", None)
        )
        hsv = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2HSV)
        lab = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2LAB)
        k_small = np.ones((3, 3), np.uint8)
        k_gate = np.ones((7, 7), np.uint8)
        grass_mask = cv2.inRange(hsv, np.array([34, 42, 15]), np.array([94, 255, 245]))
        border = 6

        def _pick_best_gate_contour(mask_img, min_area=20.0, max_area=4500.0, min_aspect=1.45):
            cnts, _ = cv2.findContours(mask_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            best_res, best_score = None, -1.0
            for c in cnts:
                area = cv2.contourArea(c)
                if area < min_area or area > max_area:
                    continue
                rw, rh = cv2.minAreaRect(c)[1]
                long_s, short_s = max(rw, rh), max(min(rw, rh), 1.0)
                aspect = long_s / short_s
                if aspect < min_aspect or long_s < 15.0:
                    continue
                score = area * min(aspect, 6.0)
                if score > best_score:
                    pose = self._contour_to_pose_mm(c)
                    if pose is not None:
                        best_score, best_res = score, pose
            return best_res

        if track_gates:
            gates_pose_mm, gates_px, gates_boxes = {}, {}, {}
            miss_map = getattr(self, "_gate_miss_streak", {})

            def _smooth_and_store(gid, res):
                if res is None:
                    m_cnt = miss_map.get(gid, 0) + 1
                    miss_map[gid] = m_cnt
                    if gid in self.gates_pose_mm and m_cnt <= 3:
                        gates_pose_mm[gid] = self.gates_pose_mm[gid]
                        gates_px[gid] = self._latest_gates_px.get(gid)
                        gates_boxes[gid] = self._latest_gates_boxes.get(gid)
                    return
                miss_map[gid] = 0
                nx, ny, nyaw = res[0]
                if gid in self.gates_pose_mm:
                    px, py, pyaw = self.gates_pose_mm[gid]
                    nx, ny, nyaw = 0.7 * nx + 0.3 * px, 0.7 * ny + 0.3 * py, 0.7 * nyaw + 0.3 * pyaw
                gates_pose_mm[gid], gates_px[gid], gates_boxes[gid] = (float(nx), float(ny), float(nyaw)), res[1], res[2]

            self._gate_miss_streak = miss_map

            # 골스틱: 노란색 사각형/마름모 프리즘 우선 탐지 (원형 오검출 배제), 미검출 시 Depth 폴백
            white_cand_prelim = cv2.bitwise_and(
                cv2.bitwise_or(
                    cv2.inRange(hsv, np.array([0, 0, 175]), np.array([179, 88, 255])),
                    cv2.inRange(lab, np.array([185, 114, 114]), np.array([255, 144, 146])),
                ),
                cv2.bitwise_not(grass_mask),
            )
            fg_center = cv2.bitwise_and(
                cv2.bitwise_not(grass_mask),
                cv2.inRange(hsv, np.array([12, 55, 75]), np.array([38, 255, 255])),
            )
            fg_center = cv2.morphologyEx(cv2.morphologyEx(fg_center, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
            center_roi = np.zeros_like(fg_center)
            cv2.circle(center_roi, (self.warp_size // 2, self.warp_size // 2), int(round((85.0 / self.size_mm) * self.warp_size)), 255, -1)
            fg_center = cv2.bitwise_and(fg_center, center_roi)
            c_cnts, _ = cv2.findContours(fg_center, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            best_p_score, best_pole_xy, best_pole_px, best_pole_cnt = -1e9, None, None, None
            for cnt in c_cnts:
                area = cv2.contourArea(cnt)
                if not (12.0 <= area <= 650.0):
                    continue
                rw, rh = cv2.minAreaRect(cnt)[1]
                max_s, min_s = max(rw, rh), max(min(rw, rh), 1.0)
                aspect = max_s / min_s
                if aspect > 2.8 or max_s > 42.0:
                    continue
                extent = area / max(rw * rh, 1.0)
                if extent < 0.50:
                    continue
                hull_a = max(cv2.contourArea(cv2.convexHull(cnt)), 1.0)
                if (area / hull_a) < 0.72:
                    continue
                peri = cv2.arcLength(cnt, True)
                if peri <= 0.0:
                    continue
                circ = 4.0 * np.pi * area / (peri * peri)
                v_cnt = len(cv2.approxPolyDP(cnt, 0.035 * peri, True))
                # 순수 원형/둥근 반사광 배제, 4꼭짓점 마름모·사각형 우선 선택
                if v_cnt >= 7 and circ >= 0.80:
                    continue
                m = cv2.moments(cnt)
                if m["m00"] <= 0:
                    continue
                cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
                x_mm = (cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)
                y_mm = (self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm
                poly_bonus = 40.0 if v_cnt == 4 else (15.0 if v_cnt == 5 else 0.0)
                sc = poly_bonus + (120.0 - float(np.hypot(x_mm, y_mm))) + 0.15 * area + 20.0 * extent
                if sc > best_p_score:
                    best_p_score = sc
                    best_pole_xy = (float(x_mm), float(y_mm))
                    best_pole_px = (float(cx), float(cy))
                    best_pole_cnt = cnt

            if best_pole_xy is not None:
                self._latest_pole_visual = True
            else:
                self._latest_pole_visual = False
                d_pole = self._detect_goalstick_from_depth()
                if d_pole is not None:
                    best_pole_xy, best_pole_px = d_pole

            if best_pole_xy is not None:
                self.goal_pole_xy_mm = (
                    (0.7 * best_pole_xy[0] + 0.3 * self.goal_pole_xy_mm[0], 0.7 * best_pole_xy[1] + 0.3 * self.goal_pole_xy_mm[1])
                    if self.goal_pole_detected
                    else best_pole_xy
                )
                self.goal_pole_detected = True
                self._latest_pole_px = best_pole_px
            elif not self.goal_pole_detected:
                self.goal_pole_xy_mm = (0.0, 0.0)
                self._latest_pole_px = None

            pole_cut = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
            if best_pole_cnt is not None:
                cv2.drawContours(pole_cut, [best_pole_cnt], -1, 255, -1)
                touch_roi = cv2.dilate(pole_cut, np.ones((7, 7), np.uint8), iterations=1)
                cap_cnts, _ = cv2.findContours(white_cand_prelim, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for wc in cap_cnts:
                    if cv2.contourArea(wc) > 320.0:
                        continue
                    wc_mask = np.zeros_like(pole_cut)
                    cv2.drawContours(wc_mask, [wc], -1, 255, -1)
                    if np.any(cv2.bitwise_and(wc_mask, touch_roi)):
                        pole_cut = cv2.bitwise_or(pole_cut, wc_mask)
                pole_cut = cv2.dilate(pole_cut, np.ones((5, 5), np.uint8), iterations=1)
            if self._latest_pole_px is not None:
                cv2.circle(pole_cut, (int(round(self._latest_pole_px[0])), int(round(self._latest_pole_px[1]))), 13, 255, -1)
            self._latest_pole_mask = pole_cut.copy() if np.any(pole_cut) else None

            red_lo = cv2.inRange(hsv, np.array([0, 65, 50]), np.array([8, 255, 255]))
            red_hi = cv2.inRange(hsv, np.array([165, 60, 50]), np.array([179, 255, 255]))
            red_mask = cv2.bitwise_and(red_lo | red_hi, cv2.bitwise_not(grass_mask | pole_cut))
            red_mask[:border, :] = red_mask[-border:, :] = red_mask[:, :border] = red_mask[:, -border:] = 0
            red_mask = cv2.morphologyEx(cv2.dilate(red_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(1, _pick_best_gate_contour(red_mask, 20.0, min_aspect=1.45))

            g1_cut = np.zeros_like(pole_cut)
            if 1 in gates_boxes and gates_boxes[1] is not None:
                cv2.fillPoly(g1_cut, [np.round(gates_boxes[1]).astype(np.int32)], 255)
                g1_cut = cv2.dilate(g1_cut, k_gate, iterations=1)

            pink_hsv = cv2.inRange(hsv, np.array([147, 35, 85]), np.array([169, 255, 255]))
            pink_lab = cv2.inRange(lab, np.array([90, 144, 90]), np.array([238, 205, 130]))
            pink_mask = cv2.bitwise_and(
                pink_hsv | pink_lab,
                cv2.bitwise_not(grass_mask | pole_cut | g1_cut),
            )
            pink_mask[:border, :] = pink_mask[-border:, :] = pink_mask[:, :border] = pink_mask[:, -border:] = 0
            pink_mask = cv2.morphologyEx(cv2.dilate(pink_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            g2_res = _pick_best_gate_contour(pink_mask, 20.0, min_aspect=1.55)
            if g2_res is None:
                orange_mask = cv2.bitwise_and(
                    cv2.inRange(hsv, np.array([8, 65, 70]), np.array([36, 255, 255])),
                    cv2.bitwise_not(grass_mask | pole_cut | g1_cut),
                )
                orange_mask[:border, :] = orange_mask[-border:, :] = orange_mask[:, :border] = orange_mask[:, -border:] = 0
                orange_mask = cv2.morphologyEx(cv2.dilate(orange_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
                g2_res = _pick_best_gate_contour(orange_mask, 20.0, min_aspect=1.55)
            _smooth_and_store(2, g2_res)

            blue_mask = cv2.bitwise_and(
                cv2.inRange(hsv, np.array([88, 45, 55]), np.array([125, 255, 255])),
                cv2.bitwise_not(grass_mask | pole_cut),
            )
            blue_mask[:border, :] = blue_mask[-border:, :] = blue_mask[:, :border] = blue_mask[:, -border:] = 0
            blue_mask = cv2.morphologyEx(cv2.dilate(blue_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(3, _pick_best_gate_contour(blue_mask, 20.0, min_aspect=1.45))

            gate_exclude = pole_cut.copy()
            for box_pts in gates_boxes.values():
                if box_pts is not None:
                    cv2.fillPoly(gate_exclude, [np.round(box_pts).astype(np.int32)], 255)
            # 게이트 표면에 맞닿은 흰색 조명 반사 띠(예: 핑크 게이트 상단)도 공 후보에서 제외
            glare_mask = np.zeros_like(gate_exclude)
            if 2 in gates_boxes and gates_boxes[2] is not None:
                g2_roi = np.zeros_like(gate_exclude)
                cv2.fillPoly(g2_roi, [np.round(gates_boxes[2]).astype(np.int32)], 255)
                g2_touch = cv2.dilate(g2_roi, np.ones((9, 9), np.uint8), iterations=1)
                g_wcnts, _ = cv2.findContours(white_cand_prelim, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for wc in g_wcnts:
                    wc_area = cv2.contourArea(wc)
                    if wc_area < 8.0 or wc_area > 1200.0:
                        continue
                    wc_mask = np.zeros_like(gate_exclude)
                    cv2.drawContours(wc_mask, [wc], -1, 255, -1)
                    if not np.any(cv2.bitwise_and(wc_mask, g2_touch)):
                        continue
                    rw, rh = cv2.minAreaRect(wc)[1]
                    aspect = max(rw, rh) / max(min(rw, rh), 1.0)
                    peri_w = max(cv2.arcLength(wc, True), 1e-6)
                    circ_w = 4.0 * np.pi * wc_area / (peri_w * peri_w)
                    # 원형 공은 보존하고 길쭉하거나 큰 조명 반사 띠만 제외
                    if aspect >= 1.7 or wc_area >= 220.0 or circ_w < 0.55:
                        glare_mask = cv2.bitwise_or(glare_mask, wc_mask)
            self._latest_gate_glare_mask = glare_mask.copy() if np.any(glare_mask) else None
            if np.any(glare_mask):
                gate_exclude = cv2.bitwise_or(gate_exclude, glare_mask)
            gate_exclude = cv2.dilate(gate_exclude, k_gate, iterations=1)

            self._latest_gates_px, self._latest_gates_boxes = gates_px, gates_boxes
            pole_px = self._latest_pole_px
        else:
            gates_pose_mm = self.locked_gates_pose_mm
            gates_px = self.locked_gates_px
            gates_boxes = self.locked_gates_boxes
            pole_px = self.locked_pole_px
            gate_exclude = None if is_cam2_call else self._locked_gate_exclude

        white_hsv = cv2.inRange(hsv, np.array([0, 0, 175]), np.array([179, 88, 255]))
        white_lab = cv2.inRange(lab, np.array([185, 114, 114]), np.array([255, 144, 146]))
        white_raw = cv2.bitwise_and(cv2.bitwise_or(white_hsv, white_lab), cv2.bitwise_not(grass_mask))

        raw_cnts, _ = cv2.findContours(white_raw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        big_exclude = np.zeros_like(white_raw)
        for rc in raw_cnts:
            if cv2.contourArea(rc) > 520.0:
                cv2.drawContours(big_exclude, [rc], -1, 255, -1)
        white_mask = (
            cv2.bitwise_and(white_raw, cv2.bitwise_not(cv2.dilate(big_exclude, k_gate, iterations=2)))
            if np.any(big_exclude)
            else white_raw
        )
        white_mask = cv2.morphologyEx(cv2.morphologyEx(white_mask, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
        white_mask[:border, :] = white_mask[-border:, :] = white_mask[:, :border] = white_mask[:, -border:] = 0
        if gate_exclude is not None:
            white_mask = cv2.bitwise_and(white_mask, cv2.bitwise_not(gate_exclude))

        pole_known = (not track_gates) and bool(
            getattr(self, "gates_locked", False)
            or getattr(self, "goal_pole_detected", False)
            or getattr(self, "locked_pole_px", None) is not None
        )
        pole_xy = tuple(
            getattr(self, "locked_pole_xy_mm", None) or getattr(self, "goal_pole_xy_mm", (0.0, 0.0))
        )
        if pole_known:
            pole_cut_ball = np.zeros_like(white_mask)
            if is_cam2_call:
                p2_u, p2_v = self._cam2_pole_px_in_warp(pole_xy)
                cv2.circle(pole_cut_ball, (int(round(p2_u)), int(round(p2_v))), 15, 255, -1)
                cached_p2 = getattr(self, "_cam2_pole_px", None)
                if cached_p2 is not None:
                    cv2.circle(pole_cut_ball, (int(round(cached_p2[0])), int(round(cached_p2[1]))), 13, 255, -1)
            elif gate_exclude is None:
                p1_px = getattr(self, "locked_pole_px", None) or self._mm_to_warp_px(pole_xy[0], pole_xy[1])
                cv2.circle(pole_cut_ball, (int(round(p1_px[0])), int(round(p1_px[1]))), 14, 255, -1)
            white_mask = cv2.bitwise_and(white_mask, cv2.bitwise_not(pole_cut_ball))

        ball_xy, ball_px, ball_found, best_ball_score = self.ball_xy_mm, None, False, 0.0
        best_raw_conf, best_area = 0.0, 0.0
        ref_area_attr = "_ball_ref_area_c2" if is_cam2_call else "_ball_ref_area_c1"
        ref_area = float(getattr(self, ref_area_attr, 0.0) or 0.0)
        in_active_tracking = (not track_gates) and bool(getattr(self, "ever_ball_found", False))
        phase = str(getattr(self, "turn_phase", ""))
        prior_xy = getattr(self, "locked_ball_xy_mm", self.ball_xy_mm)
        prior_far_from_pole = (
            float(np.hypot(float(prior_xy[0]) - float(pole_xy[0]), float(prior_xy[1]) - float(pole_xy[1]))) >= 48.0
        ) if pole_known else False
        min_conf = (0.36 if is_cam2_call else 0.44) if in_active_tracking else 0.25

        w_cnts, _ = cv2.findContours(white_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in w_cnts:
            area = cv2.contourArea(cnt)
            if area < 4.0 or area > 480.0:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 0:
                continue
            circ = 4.0 * np.pi * area / (peri * peri)
            if circ < (0.26 if is_cam2_call else 0.32):
                continue
            m = cv2.moments(cnt)
            if m["m00"] <= 0:
                continue
            cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
            cand_x = float((cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0))
            cand_y = float((self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm)

            if pole_known:
                if is_cam2_call:
                    H_mat = getattr(self, "H_cam2_to_mm", None)
                    if H_mat is not None:
                        try:
                            mapped = cv2.perspectiveTransform(
                                np.array([[[float(cx), float(cy)]]], dtype=np.float32), H_mat
                            )[0][0]
                            ax, ay = float(mapped[0]), float(mapped[1])
                        except Exception:
                            ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
                            ax, ay = cand_x + float(ox), cand_y + float(oy)
                    else:
                        ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
                        ax, ay = cand_x + float(ox), cand_y + float(oy)
                else:
                    if getattr(self, "ball_calib_done", False) and hasattr(self, "apply_ball_calibration_mm"):
                        ax, ay = self.apply_ball_calibration_mm((cand_x, cand_y))
                    else:
                        ax, ay = cand_x, cand_y
                pole_dist = float(np.hypot(ax - float(pole_xy[0]), ay - float(pole_xy[1])))
                if pole_dist < (16.0 if is_cam2_call else 12.0):
                    continue
                if prior_far_from_pole and phase in ("AIMING", "ROBOT_APPROACH") and pole_dist <= 40.0:
                    if is_cam2_call:
                        self._cam2_pole_px = (float(cx), float(cy))
                    continue

            circ_score = float(np.clip((circ - 0.28) / 0.57, 0.0, 1.0))
            if ref_area >= 12.0:
                ratio = area / ref_area
                area_score = float(np.clip(1.0 - abs(ratio - 1.0) / 1.2, 0.05, 1.0))
            elif 22.0 <= area <= 280.0:
                area_score = 1.0
            elif area < 22.0:
                area_score = float(np.clip(area / 22.0, 0.1, 1.0))
            else:
                area_score = float(np.clip(1.0 - (area - 280.0) / 220.0, 0.1, 1.0))

            bx0, by0, bw, bh = cv2.boundingRect(cnt)
            roi_s = float(np.mean(hsv[by0 : by0 + bh, bx0 : bx0 + bw, 1]))
            roi_l = float(np.mean(lab[by0 : by0 + bh, bx0 : bx0 + bw, 0]))
            color_score = float(np.clip(0.5 * (1.0 - roi_s / 140.0) + 0.5 * ((roi_l - 150.0) / 95.0), 0.1, 1.0))
            raw_conf = 0.50 * circ_score + 0.35 * area_score + 0.15 * color_score

            cand_conf = raw_conf
            if in_active_tracking and phase in ("AIMING", "ROBOT_APPROACH"):
                dist_mm = float(np.hypot(cand_x - float(prior_xy[0]), cand_y - float(prior_xy[1])))
                if dist_mm <= 25.0:
                    cand_conf = min(1.0, raw_conf + 0.08 * (1.0 - dist_mm / 25.0))
                elif raw_conf < 0.68:
                    continue
                else:
                    cand_conf = raw_conf * 0.80

            if cand_conf < min_conf:
                continue
            score = cand_conf * (0.7 + 0.3 * min(area / 60.0, 2.0))
            if score > best_ball_score:
                best_ball_score = score
                best_raw_conf = raw_conf
                best_area = area
                ball_xy = (cand_x, cand_y)
                ball_px, ball_found = (float(cx), float(cy)), True

        conf_attr = "_last_ball_conf_c2" if is_cam2_call else "_last_ball_conf_c1"
        setattr(self, conf_attr, float(best_raw_conf) if ball_found else 0.0)
        if ball_found:
            if best_raw_conf >= 0.62 and best_area >= 15.0:
                new_ref = (0.85 * ref_area + 0.15 * best_area) if ref_area >= 12.0 else best_area
                setattr(self, ref_area_attr, float(new_ref))
            prev_c = float(getattr(self, "_ball_confidence", 0.0) or 0.0)
            self._ball_confidence = max(float(best_raw_conf), 0.80 * prev_c + 0.20 * float(best_raw_conf))
            self._ball_last_seen_ts = time.monotonic()

        if not is_cam2_call:
            self._raw_c1_ball_xy_mm = ball_xy
            if ball_found and getattr(self, "ball_calib_done", False) and hasattr(self, "apply_ball_calibration_mm"):
                ball_xy = self.apply_ball_calibration_mm(ball_xy)

        if getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN":
            self._detect_orange_ball_in_warped(
                hsv=hsv,
                lab=lab,
                grass_mask=grass_mask,
                gate_exclude=gate_exclude,
                pole_known=pole_known,
                pole_xy=pole_xy,
                white_ball_px=ball_px if ball_found else None,
                is_cam2_call=is_cam2_call,
                track_gates=track_gates,
            )
        else:
            if is_cam2_call:
                self._latest_c2_orange_found = False
                self._latest_c2_orange_px = None
            else:
                self._latest_c1_orange_found = False
                self._latest_c1_orange_px = None

        return ball_xy, ball_found, ball_px, gates_pose_mm, gates_px, gates_boxes, pole_px

    def _detect_orange_ball_in_warped(
        self,
        hsv: np.ndarray,
        lab: np.ndarray,
        grass_mask: np.ndarray,
        gate_exclude,
        pole_known: bool,
        pole_xy,
        white_ball_px,
        is_cam2_call: bool,
        track_gates: bool,
    ):
        """AI 대결 모드용 AI 공(기본 보라색, 선택 시 주황/하늘 지원) 검출 (게이트·골스틱·흰공 제외)"""
        k_small = np.ones((3, 3), np.uint8)
        border = 6
        color_mode = str(getattr(self, "cam2_ai_color_mode", "PURPLE") or "PURPLE").strip().upper()
        if color_mode in ("BOTH", "PURPLE_CYAN", "TEST_BOTH", "TEST_3", "COMPARE3", "ALL_TEST", "ALL"):
            color_mode = "PURPLE"
        if color_mode == "ORANGE":
            c_hsv = cv2.inRange(hsv, np.array([3, 95, 85]), np.array([22, 255, 255]))
            c_lab = cv2.inRange(lab, np.array([65, 138, 135]), np.array([245, 210, 220]))
            orange_mask = cv2.bitwise_and(c_hsv & c_lab, cv2.bitwise_not(grass_mask))
        elif color_mode == "CYAN":
            c_hsv = cv2.inRange(hsv, np.array([90, 75, 130]), np.array([104, 255, 255]))
            c_lab = cv2.inRange(lab, np.array([120, 85, 65]), np.array([250, 126, 118]))
            orange_mask = c_hsv & c_lab
        elif color_mode == "BROWN":
            c_hsv = cv2.inRange(hsv, np.array([4, 55, 35]), np.array([24, 220, 175]))
            c_lab = cv2.inRange(lab, np.array([35, 132, 136]), np.array([180, 185, 185]))
            orange_mask = cv2.bitwise_and(c_hsv & c_lab, cv2.bitwise_not(grass_mask))
        else:
            c_hsv = cv2.inRange(hsv, np.array([124, 60, 55]), np.array([148, 255, 255]))
            c_lab = cv2.inRange(lab, np.array([45, 138, 40]), np.array([235, 225, 118]))
            orange_mask = cv2.bitwise_and(c_hsv & c_lab, cv2.bitwise_not(grass_mask))
        orange_mask = cv2.morphologyEx(cv2.morphologyEx(orange_mask, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
        orange_mask[:border, :] = orange_mask[-border:, :] = orange_mask[:, :border] = orange_mask[:, -border:] = 0
        if gate_exclude is not None:
            orange_mask = cv2.bitwise_and(orange_mask, cv2.bitwise_not(gate_exclude))
        if white_ball_px is not None:
            cv2.circle(orange_mask, (int(round(white_ball_px[0])), int(round(white_ball_px[1]))), 10, 0, -1)

        if pole_known:
            pole_cut_ball = np.zeros_like(orange_mask)
            if is_cam2_call:
                p2_u, p2_v = self._cam2_pole_px_in_warp(pole_xy)
                cv2.circle(pole_cut_ball, (int(round(p2_u)), int(round(p2_v))), 15, 255, -1)
            elif gate_exclude is None:
                p1_px = getattr(self, "locked_pole_px", None) or self._mm_to_warp_px(pole_xy[0], pole_xy[1])
                cv2.circle(pole_cut_ball, (int(round(p1_px[0])), int(round(p1_px[1]))), 14, 255, -1)
            orange_mask = cv2.bitwise_and(orange_mask, cv2.bitwise_not(pole_cut_ball))

        prior_xy = getattr(self, "ai_locked_ball_xy_mm", getattr(self, "ai_ball_xy_mm", (120.0, -120.0)))
        in_active_tracking = (not track_gates) and bool(getattr(self, "ai_ever_ball_found", False))
        phase = str(getattr(self, "turn_phase", ""))
        min_conf = (0.34 if is_cam2_call else 0.42) if in_active_tracking else 0.25

        best_xy, best_px, best_found, best_score, best_conf = prior_xy, None, False, 0.0, 0.0
        cnts, _ = cv2.findContours(orange_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in cnts:
            area = cv2.contourArea(cnt)
            if area < 4.0 or area > 420.0:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 0:
                continue
            circ = 4.0 * np.pi * area / (peri * peri)
            if circ < (0.28 if is_cam2_call else 0.34):
                continue
            rw, rh = cv2.minAreaRect(cnt)[1]
            aspect = max(rw, rh) / max(min(rw, rh), 1.0)
            if aspect > 1.55:
                continue
            m = cv2.moments(cnt)
            if m["m00"] <= 0:
                continue
            cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
            cand_x = float((cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0))
            cand_y = float((self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm)

            if pole_known:
                if is_cam2_call:
                    H_mat = getattr(self, "H_cam2_to_mm", None)
                    if H_mat is not None:
                        try:
                            mapped = cv2.perspectiveTransform(
                                np.array([[[float(cx), float(cy)]]], dtype=np.float32), H_mat
                            )[0][0]
                            ax, ay = float(mapped[0]), float(mapped[1])
                        except Exception:
                            ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
                            ax, ay = cand_x + float(ox), cand_y + float(oy)
                    else:
                        ox, oy = getattr(self, "_cam2_offset_mm", (0.0, 0.0))
                        ax, ay = cand_x + float(ox), cand_y + float(oy)
                else:
                    if getattr(self, "ball_calib_done", False) and hasattr(self, "apply_ball_calibration_mm"):
                        ax, ay = self.apply_ball_calibration_mm((cand_x, cand_y))
                    else:
                        ax, ay = cand_x, cand_y
                if float(np.hypot(ax - float(pole_xy[0]), ay - float(pole_xy[1]))) < (16.0 if is_cam2_call else 14.0):
                    continue

            circ_score = float(np.clip((circ - 0.28) / 0.57, 0.0, 1.0))
            area_score = 1.0 if (18.0 <= area <= 260.0) else float(np.clip(area / 18.0 if area < 18.0 else 1.0 - (area - 260.0) / 180.0, 0.1, 1.0))
            bx0, by0, bw, bh = cv2.boundingRect(cnt)
            roi_s = float(np.mean(hsv[by0 : by0 + bh, bx0 : bx0 + bw, 1]))
            color_score = float(np.clip(roi_s / 180.0, 0.1, 1.0))
            raw_conf = 0.50 * circ_score + 0.30 * area_score + 0.20 * color_score

            cand_conf = raw_conf
            if in_active_tracking and phase in ("AIMING", "ROBOT_APPROACH"):
                dist_mm = float(np.hypot(cand_x - float(prior_xy[0]), cand_y - float(prior_xy[1])))
                if dist_mm <= 25.0:
                    cand_conf = min(1.0, raw_conf + 0.08 * (1.0 - dist_mm / 25.0))
                elif raw_conf < 0.65:
                    continue
                else:
                    cand_conf = raw_conf * 0.80

            if cand_conf < min_conf:
                continue
            score = cand_conf * (0.7 + 0.3 * min(area / 60.0, 2.0))
            if score > best_score:
                best_score = score
                best_conf = raw_conf
                best_xy = (cand_x, cand_y)
                best_px = (float(cx), float(cy))
                best_found = True

        if is_cam2_call:
            self._latest_c2_orange_xy = best_xy
            self._latest_c2_orange_found = best_found
            self._latest_c2_orange_px = best_px
            self._last_ai_ball_conf_c2 = float(best_conf) if best_found else 0.0
        else:
            if best_found and getattr(self, "ball_calib_done", False) and hasattr(self, "apply_ball_calibration_mm"):
                best_xy = self.apply_ball_calibration_mm(best_xy)
            self._latest_c1_orange_xy = best_xy
            self._latest_c1_orange_found = best_found
            self._latest_c1_orange_px = best_px
            self._last_ai_ball_conf_c1 = float(best_conf) if best_found else 0.0

    def _save_locked_gates_to_disk(self):
        try:
            path = os.path.join(self.jsons_dir, "locked_gates.json")
            payload = {
                "gates": {str(k): [float(v[0]), float(v[1]), float(v[2])] for k, v in self.locked_gates_pose_mm.items()},
                "pole": [float(self.locked_pole_xy_mm[0]), float(self.locked_pole_xy_mm[1])],
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception:
            pass

    def _load_locked_gates_from_disk(self) -> bool:
        try:
            path = os.path.join(self.jsons_dir, "locked_gates.json")
            if not os.path.exists(path):
                return False
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            gates = {int(k): tuple(float(x) for x in v) for k, v in payload.get("gates", {}).items()}
            pole = tuple(float(x) for x in payload.get("pole", [0.0, 0.0]))
            if gates:
                self.gates_pose_mm = gates
                self.locked_gates_pose_mm = dict(gates)
                self.goal_pole_xy_mm = pole
                self.locked_pole_xy_mm = pole
                self.locked_pole_px = self._mm_to_warp_px(pole[0], pole[1])
                self.goal_pole_detected = True
                self._cam2_pole_px = None
                self._cam2_gates_dirty = True
                excl = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
                cv2.circle(
                    excl,
                    (int(round(self.locked_pole_px[0])), int(round(self.locked_pole_px[1]))),
                    13,
                    255,
                    -1,
                )
                self._locked_gate_exclude = cv2.dilate(excl, np.ones((5, 5), np.uint8), iterations=1)
                return True
        except Exception:
            pass
        return False

    def _lock_current_gates(self):
        self.locked_gates_pose_mm = dict(self.gates_pose_mm)
        self.locked_gates_px = dict(self._latest_gates_px)
        self.locked_gates_boxes = {k: v.copy() for k, v in self._latest_gates_boxes.items() if v is not None}

        if getattr(self, "_latest_pole_visual", False) and self.goal_pole_detected and self._latest_pole_px is not None:
            self.locked_pole_xy_mm, self.locked_pole_px = self.goal_pole_xy_mm, self._latest_pole_px
        else:
            d_pole = self._detect_goalstick_from_depth()
            if d_pole is not None:
                self.locked_pole_xy_mm, self.locked_pole_px = d_pole
            elif self.goal_pole_detected and self._latest_pole_px is not None:
                self.locked_pole_xy_mm, self.locked_pole_px = self.goal_pole_xy_mm, self._latest_pole_px
            else:
                self.locked_pole_xy_mm, self.locked_pole_px = (0.0, 0.0), (self.warp_size / 2.0, self.warp_size / 2.0)

        self._cam2_pole_px = None
        self._cam1_gates_dirty = True
        self._cam2_gates_dirty = True
        excl = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
        for box_pts in self.locked_gates_boxes.values():
            cv2.fillPoly(excl, [np.round(box_pts).astype(np.int32)], 255)
        latest_pole_mask = getattr(self, "_latest_pole_mask", None)
        if latest_pole_mask is not None and latest_pole_mask.shape == excl.shape:
            excl = cv2.bitwise_or(excl, latest_pole_mask)
        latest_glare_mask = getattr(self, "_latest_gate_glare_mask", None)
        if latest_glare_mask is not None and latest_glare_mask.shape == excl.shape:
            excl = cv2.bitwise_or(excl, latest_glare_mask)
        if self.locked_pole_px is not None:
            cv2.circle(excl, (int(round(self.locked_pole_px[0])), int(round(self.locked_pole_px[1]))), 13, 255, -1)
        self._locked_gate_exclude = cv2.dilate(excl, np.ones((5, 5), np.uint8), iterations=1)
        if not bool(getattr(self, "_calibration_commit_pending", False)):
            self._save_locked_gates_to_disk()

    def _update_depth_roi_warp(self, depth_arr, dst_points=None) -> bool:
        """Setup/Play 공통 진입점: 4점 ROI 내부 유효 Depth만 INTER_NEAREST로 워프하고 외부 영향을 차단합니다."""
        self._last_depth_roi_ok = False
        try:
            if depth_arr is None:
                raise ValueError("리얼센스 Depth 수신 대기 중입니다.")
            raw_pts = getattr(self, "depth_pts", [])
            if len(raw_pts) != 4:
                raise ValueError(f"Depth 화면에서 경기장 네 모서리를 지정하세요 ({len(raw_pts)}/4).")
            dh_arr, dw_arr = np.asarray(depth_arr).shape[:2]
            pts_arr = np.asarray(raw_pts, dtype=np.float32).copy()
            pts_arr[:, 0] = np.clip(pts_arr[:, 0], 0.0, float(max(dw_arr - 1, 1)))
            pts_arr[:, 1] = np.clip(pts_arr[:, 1], 0.0, float(max(dh_arr - 1, 1)))
            cfg_d = self.DEPTH_COURT_CFG
            warped, valid, source_roi, ratio = warp_depth_roi(
                depth_arr,
                pts_arr,
                self.warp_size,
                valid_min_mm=float(cfg_d["valid_min_mm"]),
                valid_max_mm=float(cfg_d["valid_max_mm"]),
                erode_px=int(cfg_d.get("depth_roi_erode_px", 2)),
                min_valid_ratio=float(cfg_d.get("min_valid_pixel_ratio", 0.30)),
                dst_points=dst_points,
            )
            signature = json.dumps(
                {
                    "version": 1,
                    "points": np.round(np.asarray(pts_arr, dtype=float), 6).tolist(),
                    "depth_shape": [int(dh_arr), int(dw_arr)],
                    "warp_size": int(self.warp_size),
                    "erode_px": int(cfg_d.get("depth_roi_erode_px", 2)),
                    "depth_range": [float(cfg_d["valid_min_mm"]), float(cfg_d["valid_max_mm"])],
                    "topic": str(getattr(getattr(self, "cam", None), "_active_depth_topic", "") or ""),
                },
                sort_keys=True,
            )
            prev_sig = getattr(self, "_depth_roi_signature", None)
            if signature != prev_sig:
                self._depth_roi_signature = signature
                preserve_loaded = bool(
                    prev_sig is None
                    and getattr(self, "_preserve_loaded_terrain_once", False)
                    and getattr(self, "terrain_ready", False)
                    and getattr(self, "_terrain_mesh", None) is not None
                )
                self._preserve_loaded_terrain_once = False
                self.floor_mm = None
                self._floor_valid_mask = None
                floor_meta = self.floor_path + ".roi.npz"
                if os.path.exists(floor_meta):
                    try:
                        with np.load(floor_meta, allow_pickle=False) as stored:
                            floor = np.asarray(stored["floor_mm"], dtype=np.float32)
                            floor_valid = np.asarray(stored["valid"], dtype=bool)
                            if (
                                str(stored["signature"].item()) == signature
                                and floor.shape == warped.shape
                                and floor_valid.shape == warped.shape
                                and np.any(floor_valid)
                                and np.isfinite(floor[floor_valid]).all()
                            ):
                                self.floor_mm = floor.copy()
                                self._floor_valid_mask = floor_valid.copy()
                    except (OSError, ValueError, KeyError) as exc:
                        print(f"[Depth ROI] 저장 영점 메타데이터를 사용하지 않습니다: {exc}", flush=True)
                if not preserve_loaded:
                    self.terrain_ready = False
                    self._terrain_mesh = None
                    self._play_scene_built = False
                    self._roi_requires_rescan = True
                    self._depth_terrain_dirty = True
                    if self.floor_mm is None:
                        print("[Depth ROI] ROI/해상도/토픽 변경: 기존 영점 미사용. 필요 시 빈 바닥 영점을 다시 저장하세요.", flush=True)
                else:
                    self._roi_requires_rescan = False
                    self._depth_terrain_dirty = False
            self.latest_warped_depth = warped
            self.latest_warped_depth_valid_mask = valid
            self._depth_roi_source_mask = source_roi
            self._last_depth_roi_ok = True
            self._depth_roi_status = f"ROI 내부 유효 Depth {ratio:.1%}"
            return True
        except (ValueError, TypeError, cv2.error) as exc:
            self.latest_warped_depth = None
            self.latest_warped_depth_valid_mask = None
            self.height_grid_valid_mask = None
            self._depth_roi_source_mask = None
            self._depth_roi_status = str(exc)
            self._roi_requires_rescan = True
            self._depth_terrain_dirty = True
            self.terrain_ready = False
            return False

    def _get_effective_depth_corners(self, bgr_shape=None, depth_shape=None):
        """절대 CAM1(self.pts)로 폴백하지 않고 검증 완료된 self.depth_pts만 반환"""
        if len(self.depth_pts) == 4:
            return np.array(self.depth_pts, dtype=np.float32)
        return None

    def _mm_to_grid_rc(self, x_mm: float, y_mm: float):
        col = int(np.clip(((x_mm + self.size_mm / 2.0) / self.size_mm) * (self.grid_res - 1), 0, self.grid_res - 1))
        row = int(np.clip(((self.size_mm / 2.0 - y_mm) / self.size_mm) * (self.grid_res - 1), 0, self.grid_res - 1))
        return row, col

    def _surface_z_mm(self, x_mm: float, y_mm: float) -> float:
        if self.height_grid is None:
            return 0.0
        r, c = self._mm_to_grid_rc(x_mm, y_mm)
        return float(self.height_grid[r, c])

    def _flatten_props_in_height_grid(self, z_grid: np.ndarray):
        """게이트·골스틱·공·확정 식물 자리 및 비정상 스파이크(뿔)를 주변 잔디 높이로 매끈하게 보간"""
        h, w = z_grid.shape[:2]
        prop_mask = np.zeros((h, w), dtype=np.uint8)

        def _mark_mm(x_mm: float, y_mm: float, rad_mm: float):
            r, c = self._mm_to_grid_rc(x_mm, y_mm)
            rad_px = max(3, int(round((rad_mm / self.size_mm) * w)))
            cv2.circle(prop_mask, (c, r), rad_px, 255, -1)

        for _, pose in (self.locked_gates_pose_mm or self.gates_pose_mm).items():
            _mark_mm(pose[0], pose[1], 28.0)
        if self.goal_pole_detected or self.locked_pole_xy_mm != (0.0, 0.0):
            px, py = self.locked_pole_xy_mm if self.locked_pole_xy_mm != (0.0, 0.0) else self.goal_pole_xy_mm
            _mark_mm(px, py, 18.0)
        if self.ball_found or self.ever_ball_found:
            bx, by = self.ball_xy_mm if self.ball_found else self.last_valid_ball_xy_mm
            _mark_mm(bx, by, 16.0)
        for obj in getattr(self, "locked_plants", []) or []:
            poly_mm = obj.get("polygon_mm")
            if poly_mm:
                pts_rc = np.array([[self._mm_to_grid_rc(p[0], p[1])[1], self._mm_to_grid_rc(p[0], p[1])[0]] for p in poly_mm], dtype=np.int32)
                if len(pts_rc) >= 3:
                    cv2.fillPoly(prop_mask, [pts_rc], 255)
                    continue
            center = obj.get("center_mm")
            if center and len(center) >= 2:
                _mark_mm(center[0], center[1], max(float(obj.get("radius_mm", 20.0)), 16.0))

        med_base = float(np.median(z_grid))
        spike_cut = self.DEPTH_COURT_CFG["terrain_spike_cut_mm"]
        spike_mask = ((z_grid - med_base) > spike_cut).astype(np.uint8) * 255
        if np.any(spike_mask):
            spike_mask = cv2.dilate(spike_mask, np.ones((5, 5), np.uint8), iterations=1)
            prop_mask = cv2.bitwise_or(prop_mask, spike_mask)

        border_px = max(2, int(round(0.025 * w)))
        edge_band = np.zeros((h, w), dtype=np.uint8)
        edge_band[:border_px, :] = edge_band[-border_px:, :] = edge_band[:, :border_px] = edge_band[:, -border_px:] = 255
        edge_spikes = ((edge_band > 0) & (np.abs(z_grid - med_base) > 8.0)).astype(np.uint8) * 255
        prop_mask = cv2.bitwise_or(prop_mask, edge_spikes)

        if not np.any(prop_mask):
            return cv2.GaussianBlur(z_grid, (5, 5), 0)

        z_min, z_max = float(np.min(z_grid)), float(np.max(z_grid))
        span = max(z_max - z_min, 1.0)
        if span < 1.5:
            out = z_grid.copy()
            out[prop_mask > 0] = med_base
            return out

        z_u8 = np.clip(((z_grid - z_min) / span) * 255.0, 0, 255).astype(np.uint8)
        inpainted_u8 = cv2.inpaint(z_u8, prop_mask, 5, cv2.INPAINT_TELEA)
        out = z_min + (inpainted_u8.astype(np.float32) / 255.0) * span
        return cv2.GaussianBlur(out, (5, 5), 0)

    def save_floor_zero(self):
        raw = getattr(getattr(self, "cam", None), "latest_depth", None)
        if raw is not None:
            self._update_depth_roi_warp(raw)
        valid = getattr(self, "latest_warped_depth_valid_mask", None)
        if self.latest_warped_depth is None or valid is None or not np.any(valid):
            if hasattr(self, "lbl_setup_status"):
                self.lbl_setup_status.setText("ROI 내부의 유효 Depth가 먼저 필요합니다!")
            return False
        self.floor_mm = masked_gaussian(self.latest_warped_depth, valid, 15)
        self._floor_valid_mask = valid.copy()
        if bool(getattr(self, "_calibration_commit_pending", False)):
            self._pending_floor_zero = (
                self.floor_mm.copy(),
                valid.copy(),
                self._depth_roi_signature,
            )
            if hasattr(self, "lbl_setup_status"):
                self.lbl_setup_status.setText("ROI 내부 빈 바닥 영점 임시 적용 완료 (보정 완료 시 저장)")
            return True
        np.save(self.floor_path, self.floor_mm)
        np.savez_compressed(
            self.floor_path + ".roi.npz",
            floor_mm=self.floor_mm,
            valid=valid,
            signature=np.array(self._depth_roi_signature),
        )
        if hasattr(self, "lbl_setup_status"):
            self.lbl_setup_status.setText("ROI 내부 빈 바닥 영점 저장 완료!")
        return True

    def _load_saved_terrain_ply(self) -> bool:
        if getattr(self, "_roi_requires_rescan", False):
            return False
        if not os.path.exists(self.terrain_ply_path):
            return False
        try:
            mesh = pv.read(self.terrain_ply_path)
            pts_z = np.asarray(mesh.points[:, 2], dtype=np.float32)
            if pts_z.size == self.grid_res * self.grid_res:
                self._terrain_mesh = mesh
                self.height_grid = pts_z.reshape(self.grid_res, self.grid_res)
                self.terrain_ready = True
                return True
        except Exception as exc:
            print(f"[Terrain] 저장된 지형 PLY 로드 실패: {exc}", flush=True)
        return False

    def extract_terrain_only(self):
        self._run_terrain_extraction(show_in_setup=True)

    def _run_terrain_extraction(self, show_in_setup: bool = True):
        if self.latest_warped_depth is None and getattr(self, "_roi_requires_rescan", False):
            self.terrain_ready = False
            if hasattr(self, "lbl_setup_status"):
                self.lbl_setup_status.setText(getattr(self, "_depth_roi_status", "ROI를 다시 지정하세요."))
            return False
        if self.latest_warped_depth is None:
            if not show_in_setup and self._load_saved_terrain_ply():
                return
            Z = np.zeros((self.grid_res, self.grid_res), dtype=np.float32)
        else:
            d_w = np.asarray(self.latest_warped_depth, dtype=np.float32)
            valid = getattr(self, "latest_warped_depth_valid_mask", None)
            if valid is None:
                valid = (
                    np.isfinite(d_w)
                    & (d_w >= self.DEPTH_COURT_CFG["valid_min_mm"])
                    & (d_w <= self.DEPTH_COURT_CFG["valid_max_mm"])
                )
            try:
                blurred, measured = compute_roi_height(
                    d_w,
                    valid,
                    getattr(self, "floor_mm", None),
                    getattr(self, "_floor_valid_mask", None),
                )
            except ValueError as exc:
                self.terrain_ready = False
                self._depth_roi_status = str(exc)
                if hasattr(self, "lbl_setup_status"):
                    self.lbl_setup_status.setText(str(exc))
                return False
            Z = cv2.resize(blurred, (self.grid_res, self.grid_res), interpolation=cv2.INTER_LINEAR)
            coverage = cv2.resize(measured.astype(np.float32), (self.grid_res, self.grid_res), interpolation=cv2.INTER_AREA)
            self.height_grid_valid_mask = coverage >= 0.999

        Z = self._flatten_props_in_height_grid(Z)
        self.height_grid = Z
        lin = np.linspace(-self.size_mm / 2.0, self.size_mm / 2.0, self.grid_res)
        X, Y = np.meshgrid(lin, -lin)
        vertices = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])

        if self.latest_warped_bgr is not None:
            resized_bgr = cv2.resize(self.latest_warped_bgr, (self.grid_res, self.grid_res), interpolation=cv2.INTER_LINEAR)
            rgb_grid = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2RGB)
        else:
            shade = np.clip(72 + Z * 2.2, 50, 210).astype(np.uint8)
            rgb_grid = np.dstack([shade // 2, shade, shade // 2])

        alpha_col = np.full((self.grid_res * self.grid_res, 1), 255, dtype=np.uint8)
        vertex_colors = np.hstack([rgb_grid.reshape(-1, 3), alpha_col])
        idx = np.arange(self.grid_res * self.grid_res).reshape(self.grid_res, self.grid_res)
        faces = np.vstack([
            np.column_stack([idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[:-1, 1:].ravel()]),
            np.column_stack([idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()]),
        ])
        mesh_tm = trimesh.Trimesh(vertices=vertices, faces=faces, vertex_colors=vertex_colors, process=True)
        if bool(getattr(self, "_calibration_commit_pending", False)):
            if self.latest_warped_depth is not None or not os.path.exists(self.terrain_ply_path):
                self._pending_terrain_tm = mesh_tm
            self._terrain_mesh = pv.wrap(mesh_tm)
        elif self.latest_warped_depth is not None or not os.path.exists(self.terrain_ply_path):
            mesh_tm.export(self.terrain_ply_path)
            self._terrain_mesh = pv.read(self.terrain_ply_path)
        else:
            self._terrain_mesh = pv.wrap(mesh_tm)

        self.terrain_ready = True
        self._roi_requires_rescan = False
        self._play_scene_built = False
        if show_in_setup:
            self._render_setup_preview()
        return True
