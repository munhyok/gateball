#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenCV 색상/기물/흰공 탐지 및 리얼센스 지형 메쉬 추출 전담 모듈"""

import os
import cv2
import numpy as np
import pyvista as pv
import trimesh


class VisionTerrainMixin:
    def _build_dummy_frame(self):
        bgr = np.full((480, 640, 3), (45, 95, 35), dtype=np.uint8)
        cv2.rectangle(bgr, (140, 60), (500, 420), (200, 200, 200), 2)
        cv2.rectangle(bgr, (195, 290), (235, 296), (35, 35, 220), -1)
        cv2.rectangle(bgr, (220, 130), (260, 136), (0, 115, 255), -1)
        cv2.rectangle(bgr, (400, 220), (406, 260), (220, 75, 25), -1)
        cv2.circle(bgr, (320, 240), 6, (0, 225, 255), -1)
        cv2.circle(bgr, (215, 350), 5, (250, 250, 250), -1)
        yy, xx = np.ogrid[:480, :640]
        depth = (720.0 - 18.0 * np.exp(-((xx - 320) ** 2 + (yy - 240) ** 2) / (2 * 70.0 ** 2))).astype(np.float32)
        return bgr, depth

    def _depth_to_colormap_bgr(self, depth_arr: np.ndarray) -> np.ndarray:
        h, w = depth_arr.shape[:2]
        valid = (depth_arr > 200.0) & (depth_arr < 1500.0)
        roi = depth_arr[h // 4 : (3 * h) // 4, w // 8 : (5 * w) // 8]
        roi_valid = (roi > 200.0) & (roi < 1500.0)
        med = (
            float(np.median(roi[roi_valid]))
            if np.any(roi_valid)
            else (float(np.median(depth_arr[valid])) if np.any(valid) else 700.0)
        )
        center = med if self._disp_d_center is None else (0.92 * self._disp_d_center + 0.08 * med)
        self._disp_d_center = center

        vmin, vmax = center - 35.0, center + 18.0
        smooth_d = cv2.GaussianBlur(np.clip(depth_arr, vmin, vmax), (5, 5), 0)
        cmap = cv2.applyColorMap(((vmax - smooth_d) / (vmax - vmin) * 255.0).astype(np.uint8), cv2.COLORMAP_TURBO)
        grad = cv2.magnitude(
            cv2.Sobel(smooth_d, cv2.CV_32F, 1, 0, ksize=3),
            cv2.Sobel(smooth_d, cv2.CV_32F, 0, 1, ksize=3),
        )
        edge_mask = (grad > 5.5) & valid
        cmap[edge_mask] = (0.45 * cmap[edge_mask].astype(np.float32) + 0.55 * 255.0).astype(np.uint8)
        cmap[~valid] = (25, 25, 25)
        return cmap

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

    def _detect_scene(self, warped_bgr: np.ndarray, track_gates: bool = True):
        hsv = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2HSV)
        lab = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2LAB)
        k_small = np.ones((3, 3), np.uint8)
        k_gate = np.ones((7, 7), np.uint8)
        grass_mask = cv2.inRange(hsv, np.array([34, 42, 15]), np.array([94, 255, 245]))
        border = 6

        def _pick_best_gate_contour(mask_img, min_area=18.0, max_area=4500.0, min_aspect=1.4):
            cnts, _ = cv2.findContours(mask_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            best_res, best_score = None, -1.0
            for c in cnts:
                area = cv2.contourArea(c)
                if area < min_area or area > max_area:
                    continue
                rw, rh = cv2.minAreaRect(c)[1]
                short_s, long_s = max(min(rw, rh), 1.0), max(rw, rh)
                aspect = long_s / short_s
                if aspect < min_aspect or long_s < 14.0:
                    continue
                score = area * min(aspect, 6.0)
                if score > best_score:
                    pose = self._contour_to_pose_mm(c)
                    if pose is not None:
                        best_score, best_res = score, pose
            return best_res

        if track_gates:
            gates_pose_mm, gates_px, gates_boxes = {}, {}, {}

            def _smooth_and_store(gid, res):
                if res is None:
                    if gid in self.gates_pose_mm:
                        gates_pose_mm[gid] = self.gates_pose_mm[gid]
                    return
                nx, ny, nyaw = res[0]
                if gid in self.gates_pose_mm:
                    px, py, pyaw = self.gates_pose_mm[gid]
                    nx, ny, nyaw = 0.7 * nx + 0.3 * px, 0.7 * ny + 0.3 * py, 0.7 * nyaw + 0.3 * pyaw
                gates_pose_mm[gid], gates_px[gid], gates_boxes[gid] = (float(nx), float(ny), float(nyaw)), res[1], res[2]

            white_pre = cv2.bitwise_and(
                cv2.inRange(hsv, np.array([0, 0, 185]), np.array([179, 75, 255])),
                cv2.bitwise_not(grass_mask),
            )
            temp_ball_px = None
            wp_cnts, _ = cv2.findContours(white_pre, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for wc in wp_cnts:
                wa = cv2.contourArea(wc)
                if 20.0 <= wa <= 450.0:
                    peri = cv2.arcLength(wc, True)
                    if peri > 0 and (4.0 * np.pi * wa / (peri * peri)) > 0.50:
                        wm = cv2.moments(wc)
                        if wm["m00"] > 0:
                            temp_ball_px = (wm["m10"] / wm["m00"], wm["m01"] / wm["m00"])
                            break

            fg_center = cv2.bitwise_and(
                cv2.bitwise_not(grass_mask),
                cv2.inRange(hsv, np.array([12, 55, 75]), np.array([38, 255, 255])),
            )
            fg_center = cv2.morphologyEx(cv2.morphologyEx(fg_center, cv2.MORPH_OPEN, k_small), cv2.MORPH_CLOSE, k_small)
            center_roi = np.zeros_like(fg_center)
            rad_px = int(round((75.0 / self.size_mm) * self.warp_size))
            cv2.circle(center_roi, (self.warp_size // 2, self.warp_size // 2), rad_px, 255, -1)
            fg_center = cv2.bitwise_and(fg_center, center_roi)
            if temp_ball_px is not None:
                cv2.circle(fg_center, (int(round(temp_ball_px[0])), int(round(temp_ball_px[1]))), 14, 0, -1)

            c_cnts, _ = cv2.findContours(fg_center, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            best_pole_xy, best_pole_px, best_pole_score = None, None, -1e9
            for cnt in c_cnts:
                area = cv2.contourArea(cnt)
                if area < 3.0 or area > 280.0:
                    continue
                rw, rh = cv2.minAreaRect(cnt)[1]
                if (max(rw, rh) / max(min(rw, rh), 1.0)) > 2.6 or max(rw, rh) > 24.0:
                    continue
                m = cv2.moments(cnt)
                if m["m00"] <= 0:
                    continue
                cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
                x_mm = (cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)
                y_mm = (self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm
                score = 120.0 - float(np.hypot(x_mm, y_mm)) + 0.25 * area
                if score > best_pole_score:
                    best_pole_score, best_pole_xy, best_pole_px = score, (float(x_mm), float(y_mm)), (float(cx), float(cy))

            if best_pole_xy is not None:
                if self.goal_pole_detected:
                    self.goal_pole_xy_mm = (
                        0.7 * best_pole_xy[0] + 0.3 * self.goal_pole_xy_mm[0],
                        0.7 * best_pole_xy[1] + 0.3 * self.goal_pole_xy_mm[1],
                    )
                else:
                    self.goal_pole_xy_mm = best_pole_xy
                self.goal_pole_detected = True
                self._latest_pole_px = best_pole_px
            elif not self.goal_pole_detected:
                self.goal_pole_xy_mm = (0.0, 0.0)
                self._latest_pole_px = None

            pole_cut = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
            if self._latest_pole_px is not None:
                cv2.circle(pole_cut, (int(round(self._latest_pole_px[0])), int(round(self._latest_pole_px[1]))), 13, 255, -1)

            red_lo = cv2.inRange(hsv, np.array([0, 65, 50]), np.array([8, 255, 255]))
            red_hi = cv2.inRange(hsv, np.array([165, 60, 50]), np.array([179, 255, 255]))
            red_mask = cv2.bitwise_and(red_lo | red_hi, cv2.bitwise_not(grass_mask | pole_cut))
            red_mask[:border, :] = red_mask[-border:, :] = red_mask[:, :border] = red_mask[:, -border:] = 0
            red_mask = cv2.morphologyEx(cv2.dilate(red_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(1, _pick_best_gate_contour(red_mask, 18.0, min_aspect=1.4))

            g1_cut = np.zeros_like(pole_cut)
            if 1 in gates_boxes and gates_boxes[1] is not None:
                cv2.fillPoly(g1_cut, [np.round(gates_boxes[1]).astype(np.int32)], 255)
                g1_cut = cv2.dilate(g1_cut, k_gate, iterations=1)

            orange_mask = cv2.bitwise_and(
                cv2.inRange(hsv, np.array([8, 65, 70]), np.array([36, 255, 255])),
                cv2.bitwise_not(grass_mask | pole_cut | g1_cut),
            )
            orange_mask[:border, :] = orange_mask[-border:, :] = orange_mask[:, :border] = orange_mask[:, -border:] = 0
            orange_mask = cv2.morphologyEx(cv2.dilate(orange_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(2, _pick_best_gate_contour(orange_mask, 18.0, min_aspect=1.6))

            blue_mask = cv2.bitwise_and(
                cv2.inRange(hsv, np.array([88, 45, 55]), np.array([136, 255, 255])),
                cv2.bitwise_not(grass_mask | pole_cut),
            )
            blue_mask[:border, :] = blue_mask[-border:, :] = blue_mask[:, :border] = blue_mask[:, -border:] = 0
            blue_mask = cv2.morphologyEx(cv2.dilate(blue_mask, k_small, iterations=1), cv2.MORPH_CLOSE, k_gate, iterations=2)
            _smooth_and_store(3, _pick_best_gate_contour(blue_mask, 18.0, min_aspect=1.4))

            gate_exclude = pole_cut.copy()
            for box_pts in gates_boxes.values():
                if box_pts is not None:
                    cv2.fillPoly(gate_exclude, [np.round(box_pts).astype(np.int32)], 255)
            gate_exclude = cv2.dilate(gate_exclude, k_gate, iterations=1)

            self._latest_gates_px, self._latest_gates_boxes = gates_px, gates_boxes
            pole_px = self._latest_pole_px
        else:
            gates_pose_mm = self.locked_gates_pose_mm
            gates_px = self.locked_gates_px
            gates_boxes = self.locked_gates_boxes
            pole_px = self.locked_pole_px
            gate_exclude = self._locked_gate_exclude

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

        ball_xy, ball_px, ball_found, best_ball_score = self.ball_xy_mm, None, False, 0.0
        w_cnts, _ = cv2.findContours(white_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in w_cnts:
            area = cv2.contourArea(cnt)
            if area < 4.0 or area > 480.0:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 0:
                continue
            circ = 4.0 * np.pi * area / (peri * peri)
            if circ < 0.32:
                continue
            score = area * (circ ** 1.5)
            if score > best_ball_score:
                m = cv2.moments(cnt)
                if m["m00"] > 0:
                    best_ball_score = score
                    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
                    ball_xy = (
                        float((cx / self.warp_size) * self.size_mm - (self.size_mm / 2.0)),
                        float((self.size_mm / 2.0) - (cy / self.warp_size) * self.size_mm),
                    )
                    ball_px, ball_found = (float(cx), float(cy)), True

        return ball_xy, ball_found, ball_px, gates_pose_mm, gates_px, gates_boxes, pole_px

    def _save_locked_gates_to_disk(self):
        try:
            import json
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
            import json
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
                self.goal_pole_detected = True
                return True
        except Exception:
            pass
        return False

    def _lock_current_gates(self):
        self.locked_gates_pose_mm = dict(self.gates_pose_mm)
        self.locked_gates_px = dict(self._latest_gates_px)
        self.locked_gates_boxes = {k: v.copy() for k, v in self._latest_gates_boxes.items() if v is not None}
        if self.goal_pole_detected and self._latest_pole_px is not None:
            self.locked_pole_xy_mm, self.locked_pole_px = self.goal_pole_xy_mm, self._latest_pole_px
        else:
            self.locked_pole_xy_mm, self.locked_pole_px = (0.0, 0.0), (self.warp_size / 2.0, self.warp_size / 2.0)

        excl = np.zeros((self.warp_size, self.warp_size), dtype=np.uint8)
        for box_pts in self.locked_gates_boxes.values():
            cv2.fillPoly(excl, [np.round(box_pts).astype(np.int32)], 255)
        if self.locked_pole_px is not None:
            cv2.circle(excl, (int(round(self.locked_pole_px[0])), int(round(self.locked_pole_px[1]))), 9, 255, -1)
        self._locked_gate_exclude = cv2.dilate(excl, np.ones((5, 5), np.uint8), iterations=1)
        self._save_locked_gates_to_disk()

    def _get_effective_depth_corners(self, bgr_shape, depth_shape):
        if len(self.depth_pts) == 4:
            return np.array(self.depth_pts, dtype=np.float32)
        if len(self.pts) == 4:
            bh, bw = bgr_shape[:2]
            dh, dw = depth_shape[:2]
            rx, ry = dw / float(max(bw, 1)), dh / float(max(bh, 1))
            return np.array([[p[0] * rx, p[1] * ry] for p in self.pts], dtype=np.float32)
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

    def save_floor_zero(self):
        if self.latest_warped_depth is None:
            self.lbl_setup_status.setText("먼저 뎁스 화면 모서리 4점을 지정해 주세요!")
            return
        med = float(np.median(self.latest_warped_depth))
        cleaned = np.where(np.abs(self.latest_warped_depth - med) < 30.0, self.latest_warped_depth, med)
        self.floor_mm = cv2.GaussianBlur(cleaned, (15, 15), 0)
        np.save(self.floor_path, self.floor_mm)
        self.lbl_setup_status.setText("1단계: 빈 바닥 영점 저장 완료! 잔디만 깔고 '맵 굴곡 렌더링 추출'을 누르세요.")

    def _load_saved_terrain_ply(self) -> bool:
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
        if self.latest_warped_depth is None:
            if not show_in_setup and self._load_saved_terrain_ply():
                return
            Z = np.zeros((self.grid_res, self.grid_res), dtype=np.float32)
        else:
            if self.floor_mm is None:
                self.floor_mm = np.full_like(self.latest_warped_depth, float(np.median(self.latest_warped_depth)))
            h_mm = np.clip(self.floor_mm - self.latest_warped_depth, 0.0, 120.0).astype(np.float32)
            h_mm[h_mm < 2.0] = 0.0
            blurred = cv2.GaussianBlur(cv2.medianBlur(h_mm, 5), (15, 15), 0)
            Z = cv2.resize(blurred, (self.grid_res, self.grid_res), interpolation=cv2.INTER_LINEAR)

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
        if self.latest_warped_depth is not None or not os.path.exists(self.terrain_ply_path):
            mesh_tm.export(self.terrain_ply_path)
            self._terrain_mesh = pv.read(self.terrain_ply_path)
        else:
            self._terrain_mesh = pv.wrap(mesh_tm)
        self.terrain_ready = True
        self._play_scene_built = False
        if show_in_setup:
            self._render_setup_preview()
            self.lbl_setup_status.setText(f"1단계 굴곡 추출 완료 (최대 {Z.max():.1f}mm)! 이제 게이트와 공을 올리고 시작하세요.")