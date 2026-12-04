#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""메인 타이머(_on_timer), 무클릭 세팅 뷰어(3D 뎁스 HUD & HERE! 게이지 & 식물 스캔), 인게임 턴 루프 및 LoL 미니맵 모듈"""

import time
import cv2
import numpy as np
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PyQt5.QtWidgets import QDialog

import game_config as cfg


class PlayLoopMixin:
    # =========================================================================
    # 1. 꼭짓점 저역통과 스무딩 & 점선/HUD 유틸리티
    # =========================================================================
    def _smooth_quad_points(self, prev_pts, raw_pts, alpha: float = 0.12, deadzone_px: float = 1.3):
        raw_arr = np.asarray(raw_pts, dtype=np.float32).reshape(4, 2)
        if prev_pts is None or len(prev_pts) != 4:
            return raw_arr.tolist(), 0.0

        prev_arr = np.asarray(prev_pts, dtype=np.float32).reshape(4, 2)
        diff = np.linalg.norm(raw_arr - prev_arr, axis=1)
        max_shift = float(np.max(diff))
        if max_shift < deadzone_px:
            return prev_arr.tolist(), max_shift

        blended = (1.0 - alpha) * prev_arr + alpha * raw_arr
        return blended.tolist(), max_shift

    @staticmethod
    def _draw_dashed_polyline(img: np.ndarray, pts: np.ndarray, color, thickness: int = 2, dash_len: int = 12):
        q = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
        n = len(q)
        for i in range(n):
            p1, p2 = q[i], q[(i + 1) % n]
            seg_vec = p2 - p1
            seg_len = float(np.linalg.norm(seg_vec))
            if seg_len < 1.0:
                continue
            u = seg_vec / seg_len
            d = 0.0
            draw_on = True
            while d < seg_len:
                d_next = min(d + dash_len, seg_len)
                if draw_on:
                    a = tuple(np.round(p1 + u * d).astype(np.int32))
                    b = tuple(np.round(p1 + u * d_next).astype(np.int32))
                    cv2.line(img, a, b, color, thickness, cv2.LINE_AA)
                draw_on = not draw_on
                d = d_next

    @staticmethod
    def _to_qpixmap_with_hud(vis_bgr: np.ndarray, hud_items: list) -> QPixmap:
        rgb = cv2.cvtColor(vis_bgr, cv2.COLOR_BGR2RGB)
        h, w = vis_bgr.shape[:2]
        qimg = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg)
        if hud_items:
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.TextAntialiasing, True)
            for x, y, text, hex_col, pt_size, bold in hud_items:
                font = QFont("Sans Serif", pt_size)
                font.setBold(bold)
                painter.setFont(font)
                painter.setPen(QColor(hex_col))
                painter.drawText(x, y, text)
            painter.end()
        return pix

    # =========================================================================
    # 2. 세팅 위저드 카메라 타일 렌더러 (HERE! 노란 원 + 초록 진행 게이지 원호 지원)
    # =========================================================================
    def _render_single_cam_tile(
        self,
        bgr,
        out_w: int,
        out_h: int,
        corners: list,
        M_mat,
        ball_px,
        is_play: bool,
        draw_gates: bool,
        g_boxes_map: dict,
        pole_px,
        fb_warp_pts: list = None,
        target_guide_mm=None,
        target_prog: float = 0.0,
        corner_col=(0, 0, 255),
        poly_col=(0, 255, 0),
        highlight_border_col=None,
        ai_ball_px=None,
    ):
        if bgr is None:
            tile = np.full((out_h, out_w, 3), (28, 32, 42), dtype=np.uint8)
            cv2.putText(
                tile,
                "NO SIGNAL (CAM2)",
                (max(10, out_w // 2 - 85), out_h // 2 - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (100, 120, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                tile,
                "Click to Rescan USB",
                (max(10, out_w // 2 - 85), out_h // 2 + 22),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.44,
                (180, 195, 215),
                1,
                cv2.LINE_AA,
            )
            return tile

        tile = cv2.resize(bgr, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
        sx = out_w / float(max(bgr.shape[1], 1))
        sy = out_h / float(max(bgr.shape[0], 1))

        for i, pt in enumerate(corners):
            px, py = int(round(pt[0] * sx)), int(round(pt[1] * sy))
            cv2.circle(tile, (px, py), 6, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(tile, (px, py), 5, corner_col, -1, cv2.LINE_AA)
            cv2.putText(tile, str(i + 1), (px + 8, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(tile, str(i + 1), (px + 8, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 255, 255), 2, cv2.LINE_AA)

        if len(corners) == 4 and M_mat is not None:
            s_pts = np.array([[int(round(p[0] * sx)), int(round(p[1] * sy))] for p in corners], dtype=np.int32)
            cv2.polylines(tile, [s_pts], True, poly_col, 2, cv2.LINE_AA)
            try:
                M_inv = np.linalg.inv(M_mat)
            except np.linalg.LinAlgError:
                M_inv = None

            if M_inv is not None:
                # STEP 6: 노란색 HERE! 타깃 원 + 초록색 카운트다운 게이지 원호(Arc)
                if target_guide_mm is not None:
                    tx_mm, ty_mm = float(target_guide_mm[0]), float(target_guide_mm[1])
                    tw_x = ((tx_mm + self.size_mm / 2.0) / self.size_mm) * self.warp_size
                    tw_y = ((self.size_mm / 2.0 - ty_mm) / self.size_mm) * self.warp_size
                    orig_t = cv2.perspectiveTransform(np.array([[[tw_x, tw_y]]], dtype=np.float32), M_inv)[0][0]
                    gx_p, gy_p = int(round(orig_t[0] * sx)), int(round(orig_t[1] * sy))
                    pulse_r = int(24 + 4 * np.sin(getattr(self, "_swing_phase", 0.0) * 3.0))

                    over = tile.copy()
                    cv2.circle(over, (gx_p, gy_p), pulse_r, (0, 235, 255), -1)
                    cv2.addWeighted(over, 0.22, tile, 0.78, 0, tile)
                    cv2.circle(tile, (gx_p, gy_p), pulse_r, (0, 240, 255), 2, cv2.LINE_AA)
                    cv2.circle(tile, (gx_p, gy_p), 5, (0, 255, 255), -1, cv2.LINE_AA)

                    if target_prog > 0.01:
                        end_ang = int(round(360.0 * float(np.clip(target_prog, 0.0, 1.0))))
                        cv2.ellipse(
                            tile,
                            (gx_p, gy_p),
                            (pulse_r + 6, pulse_r + 6),
                            -90,
                            0,
                            end_ang,
                            (60, 255, 110),
                            4,
                            cv2.LINE_AA,
                        )

                    lbl_here = f"HERE! {int(target_prog * 100)}%" if target_prog > 0.02 else "HERE!"
                    lx_t = int(np.clip(gx_p - 28, 6, max(6, out_w - 110)))
                    ly_t = max(22, gy_p - pulse_r - 8)
                    cv2.putText(tile, lbl_here, (lx_t, ly_t), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(tile, lbl_here, (lx_t, ly_t), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (0, 255, 255), 2, cv2.LINE_AA)

                if fb_warp_pts:
                    for idx_f, (u2, v2) in enumerate(fb_warp_pts):
                        orig_f = cv2.perspectiveTransform(np.array([[[u2, v2]]], dtype=np.float32), M_inv)[0][0]
                        fx, fy = int(round(orig_f[0] * sx)), int(round(orig_f[1] * sy))
                        cv2.drawMarker(tile, (fx, fy), (255, 220, 0), cv2.MARKER_CROSS, 11, 2)
                        cv2.putText(tile, f"#{idx_f + 1}", (fx + 5, fy - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 240, 120), 1, cv2.LINE_AA)

                if draw_gates:
                    gate_bgr_map = {1: (60, 60, 255), 2: (0, 145, 255), 3: (255, 120, 40)}
                    for gid, box_pts in g_boxes_map.items():
                        if box_pts is None:
                            continue
                        is_cur_target = is_play and (self.next_target_stage == gid)
                        b_col = (0, 255, 255) if is_cur_target else gate_bgr_map.get(gid, (80, 255, 80))
                        orig_box = cv2.perspectiveTransform(box_pts.reshape(-1, 1, 2).astype(np.float32), M_inv).reshape(-1, 2)
                        orig_box_s = np.column_stack([orig_box[:, 0] * sx, orig_box[:, 1] * sy]).astype(np.int32)
                        cv2.polylines(tile, [orig_box_s], True, b_col, 2, cv2.LINE_AA)
                        gx_i, gy_i = int(orig_box_s[:, 0].mean()), int(orig_box_s[:, 1].min()) - 4
                        cv2.putText(tile, f"G{gid}", (gx_i - 10, max(14, gy_i)), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 0, 0), 3, cv2.LINE_AA)
                        cv2.putText(tile, f"G{gid}", (gx_i - 10, max(14, gy_i)), cv2.FONT_HERSHEY_SIMPLEX, 0.50, b_col, 2, cv2.LINE_AA)

                    draw_pole_px = pole_px if pole_px is not None else (self.warp_size / 2.0, self.warp_size / 2.0)
                    orig_pole = cv2.perspectiveTransform(np.array([[[draw_pole_px[0], draw_pole_px[1]]]], dtype=np.float32), M_inv)[0][0]
                    p_ix, p_iy = int(round(orig_pole[0] * sx)), int(round(orig_pole[1] * sy))
                    cv2.circle(tile, (p_ix, p_iy), 7, (0, 215, 255), 2, cv2.LINE_AA)
                    cv2.putText(tile, "goalstick", (p_ix + 8, p_iy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(tile, "goalstick", (p_ix + 8, p_iy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (0, 230, 255), 1, cv2.LINE_AA)

                if ball_px is not None:
                    orig_pt = cv2.perspectiveTransform(np.array([[[ball_px[0], ball_px[1]]]], dtype=np.float32), M_inv)[0][0]
                    b_ix, b_iy = int(round(orig_pt[0] * sx)), int(round(orig_pt[1] * sy))
                    cv2.circle(tile, (b_ix, b_iy), 10, (0, 255, 80), 2, cv2.LINE_AA)
                    cv2.putText(tile, "ball", (b_ix + 10, b_iy - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(tile, "ball", (b_ix + 10, b_iy - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 80), 2, cv2.LINE_AA)
                if ai_ball_px is not None:
                    orig_ai = cv2.perspectiveTransform(np.array([[[ai_ball_px[0], ai_ball_px[1]]]], dtype=np.float32), M_inv)[0][0]
                    a_ix, a_iy = int(round(orig_ai[0] * sx)), int(round(orig_ai[1] * sy))
                    cv2.circle(tile, (a_ix, a_iy), 10, (0, 140, 255), 2, cv2.LINE_AA)
                    cv2.putText(tile, "AI", (a_ix + 10, a_iy - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(tile, "AI", (a_ix + 10, a_iy - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 165, 255), 2, cv2.LINE_AA)

        if highlight_border_col is not None:
            cv2.rectangle(tile, (1, 1), (out_w - 2, out_h - 2), highlight_border_col, 2)

        return tile

    # =========================================================================
    # 3. 우측 하단 롤(LoL) 스타일 미니맵 렌더러 (전술 탑뷰 <-> 실제 CAM1/CAM2 + 식물 오버레이 + 드롭 가이드)
    # =========================================================================
    def _update_play_minimap_ui(self, bgr1, M_bgr1):
        if not hasattr(self, "lbl_minimap") or not self.minimap_frame.isVisible():
            return

        sz = getattr(self, "MINIMAP_SIZE_PX", 210)
        pad = 14
        inner = sz - 2 * pad
        is_dual = getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN"
        is_ai_now = is_dual and getattr(self, "current_turn_type", "HUMAN") == "AI_BOT"
        active_fallback = self._active_ball_xy() if hasattr(self, "_active_ball_xy") else self.locked_ball_xy_mm
        bx, by = getattr(self, "_cur_display_ball_xy", active_fallback)
        wx, wy = (bx, by) if not is_ai_now else getattr(self, "locked_ball_xy_mm", (-120.0, -120.0))
        ox_ai, oy_ai = (bx, by) if is_ai_now else getattr(self, "ai_locked_ball_xy_mm", (120.0, -120.0))

        def mm_to_px(x_mm: float, y_mm: float):
            u = int(round(pad + ((x_mm + self.size_mm / 2.0) / self.size_mm) * inner))
            v = int(round(pad + ((self.size_mm / 2.0 - y_mm) / self.size_mm) * inner))
            return int(np.clip(u, 2, sz - 3)), int(np.clip(v, 2, sz - 3))

        mode = getattr(self, "minimap_mode", "topview")
        if mode == "cam2":
            _, _, _, bgr2_live, real2_live, _ = self.get_logical_cam_streams()
            pts2_cur = getattr(self, "pts2", [])
            canvas = np.full((sz, sz, 3), (20, 28, 38), dtype=np.uint8)
            if real2_live and bgr2_live is not None:
                h2, w2 = bgr2_live.shape[:2]
                sc2 = sz / float(max(w2, h2, 1))
                rw2, rh2 = max(1, int(round(w2 * sc2))), max(1, int(round(h2 * sc2)))
                x_off2, y_off2 = (sz - rw2) // 2, (sz - rh2) // 2
                resized2 = cv2.resize(bgr2_live, (rw2, rh2), interpolation=cv2.INTER_LINEAR)
                canvas[y_off2 : y_off2 + rh2, x_off2 : x_off2 + rw2] = resized2

                M_bgr2_inv = None
                if len(pts2_cur) == 4:
                    try:
                        M_bgr2_cur = cv2.getPerspectiveTransform(
                            np.array(pts2_cur, dtype=np.float32),
                            np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]]),
                        )
                        M_bgr2_inv = np.linalg.inv(M_bgr2_cur)
                    except Exception:
                        M_bgr2_inv = None

                def _cam2_warp_to_canvas(u2_px: float, v2_px: float):
                    if M_bgr2_inv is None:
                        return None
                    orig = cv2.perspectiveTransform(
                        np.array([[[float(u2_px), float(v2_px)]]], dtype=np.float32), M_bgr2_inv
                    )[0][0]
                    return (
                        int(np.clip(round(x_off2 + float(orig[0]) * sc2), 4, sz - 5)),
                        int(np.clip(round(y_off2 + float(orig[1]) * sc2), 4, sz - 5)),
                    )

                def _mm_to_cam2_canvas(x_mm: float, y_mm: float):
                    H_mat = getattr(self, "H_cam2_to_mm", None)
                    if H_mat is not None:
                        try:
                            H_inv = np.linalg.inv(H_mat)
                            uv = cv2.perspectiveTransform(
                                np.array([[[float(x_mm), float(y_mm)]]], dtype=np.float32), H_inv
                            )[0][0]
                            return _cam2_warp_to_canvas(float(uv[0]), float(uv[1]))
                        except Exception:
                            pass
                    u2_lin = ((float(x_mm) + self.size_mm / 2.0) / self.size_mm) * self.warp_size
                    v2_lin = ((self.size_mm / 2.0 - float(y_mm)) / self.size_mm) * self.warp_size
                    return _cam2_warp_to_canvas(u2_lin, v2_lin)

                b2_warp = getattr(self, "_latest_b2_warp_px", None)
                ball_pt = (
                    _cam2_warp_to_canvas(b2_warp[0], b2_warp[1])
                    if (getattr(self, "ball2_found", False) and b2_warp is not None)
                    else _mm_to_cam2_canvas(bx, by)
                )
                if ball_pt is not None:
                    cv2.circle(canvas, ball_pt, 7, (0, 255, 110), 2, cv2.LINE_AA)
                    if self.turn_phase == "HAZARD_HOLD" and getattr(self, "_active_hazard_info", None):
                        rx_m, ry_m = self._active_hazard_info["drop_xy"]
                        drop_pt = _mm_to_cam2_canvas(rx_m, ry_m)
                        if drop_pt is not None:
                            cv2.arrowedLine(canvas, ball_pt, drop_pt, (238, 211, 34), 2, cv2.LINE_AA, tipLength=0.25)
                            cv2.circle(canvas, drop_pt, 7, (238, 211, 34), 2, cv2.LINE_AA)
                if is_dual:
                    opp_pt = _mm_to_cam2_canvas(wx, wy) if is_ai_now else _mm_to_cam2_canvas(ox_ai, oy_ai)
                    if opp_pt is not None:
                        cv2.circle(canvas, opp_pt, 6, (252, 252, 255) if is_ai_now else (0, 145, 255), 2, cv2.LINE_AA)

            overlay = canvas.copy()
            cv2.rectangle(overlay, (0, 0), (88, 24), (10, 16, 28), -1)
            cv2.addWeighted(overlay, 0.68, canvas, 0.32, 0, canvas)
            self.lbl_minimap.setPixmap(self._to_qpixmap_with_hud(canvas, [(7, 16, "CAM2(원본)", "#FDE047", 8, True)]))
            return

        if mode == "cam1":
            M_show = M_bgr1
            bgr_show = bgr1
            tag_txt = "실제 CAM1"
            tag_col = "#86EFAC"

            if M_show is not None and bgr_show is not None:
                canvas = cv2.warpPerspective(bgr_show, M_show, (sz, sz), flags=cv2.INTER_LINEAR)
            elif bgr_show is not None:
                h, w = bgr_show.shape[:2]
                side = min(h, w)
                y0, x0 = (h - side) // 2, (w - side) // 2
                canvas = cv2.resize(bgr_show[y0 : y0 + side, x0 : x0 + side], (sz, sz), interpolation=cv2.INTER_LINEAR)
            else:
                canvas = np.full((sz, sz, 3), (20, 28, 38), dtype=np.uint8)

            if M_show is not None:
                cu = int(round(((bx + self.size_mm / 2.0) / self.size_mm) * sz))
                cv_y = int(round(((self.size_mm / 2.0 - by) / self.size_mm) * sz))
                cv2.circle(canvas, (int(np.clip(cu, 4, sz - 5)), int(np.clip(cv_y, 4, sz - 5))), 7, (0, 255, 110), 2, cv2.LINE_AA)
                if is_dual:
                    opp_x, opp_y = (wx, wy) if is_ai_now else (ox_ai, oy_ai)
                    ou = int(np.clip(round(((opp_x + self.size_mm / 2.0) / self.size_mm) * sz), 4, sz - 5))
                    ov = int(np.clip(round(((self.size_mm / 2.0 - opp_y) / self.size_mm) * sz), 4, sz - 5))
                    cv2.circle(canvas, (ou, ov), 6, (252, 252, 255) if is_ai_now else (0, 145, 255), 2, cv2.LINE_AA)
                if self.turn_phase == "HAZARD_HOLD" and getattr(self, "_active_hazard_info", None):
                    rx_m, ry_m = self._active_hazard_info["drop_xy"]
                    du = int(np.clip(round(((rx_m + self.size_mm / 2.0) / self.size_mm) * sz), 5, sz - 6))
                    dv = int(np.clip(round(((self.size_mm / 2.0 - ry_m) / self.size_mm) * sz), 5, sz - 6))
                    cv2.arrowedLine(
                        canvas,
                        (int(np.clip(cu, 4, sz - 5)), int(np.clip(cv_y, 4, sz - 5))),
                        (du, dv),
                        (238, 211, 34),
                        2,
                        cv2.LINE_AA,
                        tipLength=0.25,
                    )
                    cv2.circle(canvas, (du, dv), 7, (238, 211, 34), 2, cv2.LINE_AA)

            overlay = canvas.copy()
            cv2.rectangle(overlay, (0, 0), (88, 24), (10, 16, 28), -1)
            cv2.addWeighted(overlay, 0.68, canvas, 0.32, 0, canvas)
            self.lbl_minimap.setPixmap(self._to_qpixmap_with_hud(canvas, [(7, 16, tag_txt, tag_col, 8, True)]))
            return

        canvas = np.full((sz, sz, 3), (24, 48, 32), dtype=np.uint8)
        cv2.rectangle(canvas, (pad, pad), (sz - pad, sz - pad), (38, 86, 46), -1)
        for k in range(1, 4):
            g_pos = pad + int(round(inner * (k / 4.0)))
            cv2.line(canvas, (g_pos, pad), (g_pos, sz - pad), (48, 102, 56), 1)
            cv2.line(canvas, (pad, g_pos), (sz - pad, g_pos), (48, 102, 56), 1)
        cv2.rectangle(canvas, (pad, pad), (sz - pad, sz - pad), (195, 225, 90), 1)
        self._draw_plant_minimap(canvas, mm_to_px)

        traj = getattr(self, "_traj_points_mm", [])
        if len(traj) >= 2:
            t_pts = np.array([mm_to_px(tx, ty) for (tx, ty) in traj], dtype=np.int32)
            cv2.polylines(canvas, [t_pts], False, (180, 235, 255), 1, cv2.LINE_AA)

        b_px, b_py = mm_to_px(bx, by)
        if self.turn_phase == "AIMING":
            aim_rad = np.deg2rad(self.aim_yaw_deg)
            a_px, a_py = mm_to_px(bx + 95.0 * float(np.cos(aim_rad)), by + 95.0 * float(np.sin(aim_rad)))
            cv2.arrowedLine(canvas, (b_px, b_py), (a_px, a_py), (90, 235, 255), 2, cv2.LINE_AA, tipLength=0.22)

        gate_cols = {1: (75, 75, 255), 2: (30, 155, 255), 3: (255, 145, 55)}
        active_stage = self._active_target_stage() if hasattr(self, "_active_target_stage") else self.next_target_stage
        pulse_r = int(11 + 2.5 * np.sin(getattr(self, "_swing_phase", 0.0) * 3.2))
        for gid in (1, 2, 3):
            if gid not in self.locked_gates_pose_mm:
                continue
            gx, gy, gyaw = self.locked_gates_pose_mm[gid]
            gu, gv = mm_to_px(gx, gy)
            if active_stage == gid:
                cv2.circle(canvas, (gu, gv), pulse_r, (0, 240, 255), 1, cv2.LINE_AA)
            rad = np.deg2rad(gyaw)
            dx = int(round(8.5 * np.cos(rad)))
            dy = int(round(-8.5 * np.sin(rad)))
            col = gate_cols[gid]
            cv2.line(canvas, (gu - dx, gv - dy), (gu + dx, gv + dy), (15, 20, 28), 5, cv2.LINE_AA)
            cv2.line(canvas, (gu - dx, gv - dy), (gu + dx, gv + dy), col, 3, cv2.LINE_AA)
            cv2.putText(canvas, str(gid), (gu + 5, gv - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (245, 250, 255), 1, cv2.LINE_AA)

        px_mm, py_mm = self.locked_pole_xy_mm
        pu, pv_y = mm_to_px(px_mm, py_mm)
        if active_stage == 4:
            cv2.circle(canvas, (pu, pv_y), pulse_r, (0, 240, 255), 1, cv2.LINE_AA)
        cv2.circle(canvas, (pu, pv_y), 5, (15, 20, 28), -1, cv2.LINE_AA)
        cv2.circle(canvas, (pu, pv_y), 3, (0, 225, 255), -1, cv2.LINE_AA)

        if is_dual:
            w_px, w_py = mm_to_px(wx, wy)
            a_px_m, a_py_m = mm_to_px(ox_ai, oy_ai)
            cv2.circle(canvas, (w_px, w_py), 6, (15, 23, 42), -1, cv2.LINE_AA)
            cv2.circle(canvas, (w_px, w_py), 4, (252, 252, 255), -1, cv2.LINE_AA)
            cv2.circle(canvas, (a_px_m, a_py_m), 6, (15, 23, 42), -1, cv2.LINE_AA)
            cv2.circle(canvas, (a_px_m, a_py_m), 4, (0, 140, 255), -1, cv2.LINE_AA)
            act_px, act_py = (a_px_m, a_py_m) if is_ai_now else (w_px, w_py)
            cv2.circle(canvas, (act_px, act_py), 7, (0, 255, 120), 1, cv2.LINE_AA)
        else:
            cv2.circle(canvas, (b_px, b_py), 6, (15, 23, 42), -1, cv2.LINE_AA)
            cv2.circle(canvas, (b_px, b_py), 4, (252, 252, 255), -1, cv2.LINE_AA)
            cv2.circle(canvas, (b_px, b_py), 1, (60, 60, 235), -1, cv2.LINE_AA)

        if self.turn_phase == "HAZARD_HOLD" and getattr(self, "_active_hazard_info", None):
            rx_m, ry_m = self._active_hazard_info["drop_xy"]
            d_px, d_py = mm_to_px(rx_m, ry_m)
            cv2.arrowedLine(canvas, (b_px, b_py), (d_px, d_py), (238, 211, 34), 2, cv2.LINE_AA, tipLength=0.24)
            cv2.circle(canvas, (d_px, d_py), pulse_r, (238, 211, 34), 2, cv2.LINE_AA)
            cv2.putText(canvas, "DROP", (max(4, d_px - 14), max(14, d_py - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (255, 245, 160), 1, cv2.LINE_AA)

        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, 0), (68, 22), (10, 16, 28), -1)
        cv2.addWeighted(overlay, 0.62, canvas, 0.38, 0, canvas)
        self.lbl_minimap.setPixmap(self._to_qpixmap_with_hud(canvas, [(7, 15, "맵 탑뷰", "#FDE047", 8, True)]))

    # =========================================================================
    # 4. 세팅 페이지 틱 (무클릭 자동 검출 + 엄격 뎁스 검증 + ④ 식물 스캔 프리뷰)
    # =========================================================================
    def _tick_setup_page(self, dt: float, now: float, bgr1, real1: bool, real2: bool, bgr2, real_depth, depth_disp, dst_warp):
        cfg_d = getattr(self, "DEPTH_COURT_CFG", {})
        alpha = float(cfg_d.get("smooth_alpha", 0.18))
        deadzone = float(cfg_d.get("jitter_deadzone_px", 1.8))
        reset_px = float(cfg_d.get("jitter_reset_px", 12.0))

        wiz_step = getattr(self, "setup_wizard_step", "cam1_corners")

        # 1) STEP 1: CAM1 잔디 4모서리 자동 검출 및 스무딩
        cam1_ok = False
        if wiz_step == "cam1_corners" and not getattr(self, "pts_confirmed", False) and not getattr(self, "_cam1_manual_override", False):
            if real1 and bgr1 is not None:
                raw_c1, _ = self.detect_grass_court_auto(bgr1)
                if raw_c1 is not None and len(raw_c1) == 4:
                    prev_c1 = getattr(self, "_cam1_smooth_pts", None)
                    sm_c1, shift_c1 = self._smooth_quad_points(prev_c1, raw_c1, alpha=alpha, deadzone_px=deadzone)
                    self._cam1_smooth_pts = sm_c1
                    self.pts = sm_c1
                    cam1_ok = True
                    if shift_c1 > reset_px:
                        self._auto_cam1_hold = max(0.0, getattr(self, "_auto_cam1_hold", 0.0) - dt * 2.0)
                else:
                    self._cam1_smooth_pts = None
                    self.pts = []
        else:
            cam1_ok = len(self.pts) == 4

        # 2) STEP 2: 리얼센스 실제 뎁스 6단계 Hard-Gate 엄격 검증 (수동 미세조정 중에는 고정 유지)
        d_ok = False
        d_msg = ""
        if wiz_step == "depth_corners" and not getattr(self, "depth_pts_confirmed", False) and not getattr(self, "_depth_manual_override", False):
            if real_depth is None:
                d_ok = False
                d_msg = "리얼센스 ROS2 뎁스 토픽 수신 대기 중..."
                self._last_depth_valid = False
                self._last_depth_msg = d_msg
                self._last_depth_diag = {"sides_mm": [0.0, 0.0, 0.0, 0.0], "tilt_deg": 0.0, "mode": "NO_ROS"}
                self.depth_pts = []
                self._last_depth_fail_quad = None
            else:
                d_ok, d_quad, d_msg, d_diag = self.validate_depth_court_strict(real_depth)
                self._last_depth_valid = bool(d_ok)
                self._last_depth_msg = str(d_msg)
                self._last_depth_diag = d_diag

                if d_ok and d_quad is not None and len(d_quad) == 4:
                    self._last_depth_fail_quad = None
                    prev_d = getattr(self, "_depth_smooth_pts", None)
                    sm_d, shift_d = self._smooth_quad_points(prev_d, d_quad, alpha=alpha, deadzone_px=deadzone)
                    self._depth_smooth_pts = sm_d
                    self.depth_pts = sm_d
                    if shift_d > reset_px:
                        self._auto_depth_hold = 0.0
                    if now - getattr(self, "_last_depth_log_t", 0.0) > 0.6:
                        self._last_depth_log_t = now
                        print(f"[DEPTH PASS] {d_msg} | mode={d_diag.get('mode')}", flush=True)
                else:
                    self._depth_smooth_pts = None
                    self.depth_pts = []
                    self._last_depth_fail_quad = d_quad
                    if now - getattr(self, "_last_depth_log_t", 0.0) > 1.0:
                        self._last_depth_log_t = now
                        print(f"[DEPTH REJECT] {d_msg}", flush=True)
        else:
            d_ok = len(self.depth_pts) == 4
            d_msg = getattr(self, "_last_depth_msg", "확정 완료")

        # 3) STEP 5: 보조캠(CAM2) 대각선·측면 잔디 실시간 자동 검출 + CAM1 방향 동기화
        cam2_ok = False
        cam2_conf = 0.0
        cam2_msg = ""
        if wiz_step == "cam2_corners":
            if getattr(self, "_cam2_manual_override", False):
                cam2_ok = len(self.pts2) == 4
                cam2_conf = 1.0 if cam2_ok else 0.0
                cam2_msg = "수동 보정 모드"
            elif real2 and bgr2 is not None and hasattr(self, "detect_cam2_grass_auto"):
                raw_c2, c2_conf, c2_m = self.detect_cam2_grass_auto(bgr2)
                cam2_conf = float(c2_conf)
                cam2_msg = str(c2_m)
                if raw_c2 is not None and len(raw_c2) == 4:
                    prev_c2 = getattr(self, "_cam2_smooth_pts", None)
                    sm_c2, shift_c2 = self._smooth_quad_points(prev_c2, raw_c2, alpha=0.16, deadzone_px=1.6)
                    self._cam2_smooth_pts = sm_c2
                    self.pts2 = sm_c2
                    cam2_ok = True
                    if shift_c2 > 10.0:
                        self._auto_cam2_hold = max(0.0, getattr(self, "_auto_cam2_hold", 0.0) - dt * 2.5)
                else:
                    self._cam2_smooth_pts = None
                    self.pts2 = []
        else:
            cam2_ok = len(self.pts2) == 4
            cam2_conf = 1.0 if cam2_ok else 0.0

        # 네 점 내부의 실제 유효 Depth만 ROI 워프 (전체 화면 중앙값 보간 금지)
        if (
            wiz_step == "depth_corners"
            and getattr(self, "_pending_default_depth_roi", False)
            and real_depth is not None
            and hasattr(self, "_init_default_or_saved_depth_roi")
        ):
            self._init_default_or_saved_depth_roi(real_depth)
            self._depth_terrain_dirty = True
        roi_ok = self._update_depth_roi_warp(real_depth, dst_warp)
        if wiz_step == "depth_corners" and getattr(self, "_depth_manual_override", False):
            d_ok = roi_ok
            d_msg = getattr(self, "_depth_roi_status", "")
            self._last_depth_valid = roi_ok
            self._last_depth_msg = d_msg
        if roi_ok and getattr(self, "_depth_terrain_dirty", False) and getattr(self, "_drag_corner_idx", None) is None:
            self._depth_terrain_dirty = False
            if hasattr(self, "_run_terrain_extraction"):
                self._run_terrain_extraction(show_in_setup=True)

        M_bgr1 = (
            cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
            if len(self.pts) == 4
            else None
        )
        M_bgr2 = (
            cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)
            if (real2 and bgr2 is not None and len(self.pts2) == 4)
            else None
        )

        # 3) CAM1 & CAM2 워프 영상에서 게이트·골스틱·공 인식
        b1_px, b2_px, pole_px = None, None, None
        g_boxes_map = {}
        c1_found, c1_xy = False, self.ball_xy_mm
        prev_gate_keys = set(self.gates_pose_mm.keys())

        if M_bgr1 is not None and bgr1 is not None:
            track_g = (not self.gates_locked) and (wiz_step in ("gates", "cam1_corners"))
            if track_g or not self.gates_locked or not hasattr(self, "_detect_ball_on_cam1"):
                self.latest_warped_bgr = cv2.warpPerspective(
                    bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR
                )
                c1_xy, c1_found, b1_px, g_pose_map, _, g_boxes_map, pole_px = self._detect_scene(
                    self.latest_warped_bgr, track_gates=track_g
                )
            else:
                c1_xy, c1_found, b1_px, _, _, _ = self._detect_ball_on_cam1(
                    bgr1=bgr1, M_bgr1=M_bgr1, use_local_first=False
                )
            self.ball_xy_mm, self.ball_found = c1_xy, c1_found
            if c1_found:
                self.ever_ball_found = True
                self.last_valid_ball_xy_mm = (float(c1_xy[0]), float(c1_xy[1]))
            if track_g:
                self.gates_pose_mm = g_pose_map
                if wiz_step == "gates" and set(g_pose_map.keys()) != prev_gate_keys:
                    self._render_setup_preview()
            elif self.gates_locked:
                g_boxes_map = self.locked_gates_boxes
                pole_px = self.locked_pole_px

        c2_found, c2_xy = False, self.ball2_xy_mm
        if M_bgr2 is not None and bgr2 is not None:
            c2_xy, c2_found, b2_px = self._detect_ball_on_cam2(
                bgr2=bgr2, M_bgr2=M_bgr2, use_local_first=False
            )
            self.ball2_xy_mm, self.ball2_found = c2_xy, c2_found
        else:
            self.ball2_found = False
            self._latest_b2_warp_px = None
            self._last_cam2_ball_raw_px = None

        self._fuse_dual_cameras(c1_found, c1_xy, c2_found, c2_xy, check_jump=False)
        if getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN" and hasattr(self, "_sync_ai_orange_from_latest"):
            o_ok, o_xy, _ = self._sync_ai_orange_from_latest(check_jump=False)
            if o_ok:
                self.ai_ever_ball_found = True
                self.ai_last_valid_ball_xy_mm = (float(o_xy[0]), float(o_xy[1]))
                self.ai_locked_ball_xy_mm = (float(o_xy[0]), float(o_xy[1]))

        # 4) 무클릭 자동 전환 타이머 판정 (plants 단계는 내부적으로 자동 제외됨)
        if hasattr(self, "tick_wizard_automation"):
            self.tick_wizard_automation(
                dt,
                cam1_ok=cam1_ok,
                depth_ok=d_ok,
                depth_msg=d_msg,
                cam2_ok=cam2_ok,
                cam2_conf=cam2_conf,
                cam2_msg=cam2_msg,
            )

        # 스텝이 방금 바뀌었으면 최신 스텝 기준으로 화면 렌더링
        wiz_step = getattr(self, "setup_wizard_step", "cam1_corners")

        if self.setup_viewer_wrap.isVisible() and not self.setup_view_locked:
            yaw_off = self._iso_swing_amp_deg * float(np.sin(self._swing_phase))
            self._set_tilted_top_camera(self.setup_plotter, yaw_offset_deg=yaw_off)
            self.setup_plotter.render()

        # 5) 좌측 세팅 카메라 뷰어(lbl_setup_cam) 렌더링
        out_w = max(320, self.lbl_setup_cam.width())
        out_h = max(240, self.lbl_setup_cam.height())
        fb_pts_u2v2 = [(p["u2"], p["v2"]) for p in getattr(self, "cam2_fb_pairs", [])]
        hud = []

        if wiz_step in ("depth_corners", "terrain_verify"):
            d_cmap = self._depth_to_colormap_bgr(depth_disp)
            roi_display = getattr(self, "_depth_roi_source_mask", None)
            if roi_display is not None and roi_display.shape == d_cmap.shape[:2]:
                d_cmap = d_cmap.copy()
                d_cmap[~roi_display] = (0.22 * d_cmap[~roi_display]).astype(np.uint8)
            vis = cv2.resize(d_cmap, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
            sx_d = out_w / float(max(depth_disp.shape[1], 1))
            sy_d = out_h / float(max(depth_disp.shape[0], 1))

            if len(self.depth_pts) == 4:
                s_pts = np.array([[int(round(p[0] * sx_d)), int(round(p[1] * sy_d))] for p in self.depth_pts], dtype=np.int32)
                cv2.polylines(vis, [s_pts], True, (0, 255, 100), 3, cv2.LINE_AA)
                for i, (px, py) in enumerate(s_pts):
                    cv2.circle(vis, (int(px), int(py)), 6, (0, 255, 255), -1, cv2.LINE_AA)
                    cv2.putText(vis, f"{i + 1}", (int(px) + 8, int(py) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(vis, f"{i + 1}", (int(px) + 8, int(py) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2, cv2.LINE_AA)
            else:
                # 1~3점 수동 클릭 진행 중에도 클릭한 점을 화면에 표시
                for i, (px, py) in enumerate(self.depth_pts):
                    qx, qy = int(round(px * sx_d)), int(round(py * sy_d))
                    cv2.circle(vis, (qx, qy), 6, (0, 255, 255), -1, cv2.LINE_AA)
                    cv2.putText(vis, str(i + 1), (qx + 8, qy - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
                fail_q = getattr(self, "_last_depth_fail_quad", None)
                if fail_q is not None and len(fail_q) == 4:
                    fq_s = np.array([[p[0] * sx_d, p[1] * sy_d] for p in fail_q], dtype=np.float32)
                    self._draw_dashed_polyline(vis, fq_s, (0, 70, 255), thickness=2, dash_len=12)

            diag = getattr(self, "_last_depth_diag", {})
            sides = diag.get("sides_mm", [0.0, 0.0, 0.0, 0.0])
            w_mm = 0.5 * (sides[0] + sides[2]) if len(sides) == 4 else 0.0
            h_mm = 0.5 * (sides[1] + sides[3]) if len(sides) == 4 else 0.0
            tilt_d = diag.get("tilt_deg", 0.0)
            hold_d = float(getattr(self, "_auto_depth_hold", 0.0))
            need_d = float(getattr(self, "AUTO_DEPTH_HOLD_SEC", 1.5))

            cv2.rectangle(vis, (0, 0), (out_w, 42), (15, 23, 42), -1)
            if hold_d > 0.01 and need_d > 0:
                bw = int(out_w * min(1.0, hold_d / need_d))
                cv2.rectangle(vis, (0, 38), (bw, 42), (40, 240, 120), -1)

            pass_ok = bool(getattr(self, "_last_depth_valid", False)) or (wiz_step == "terrain_verify")
            hdr_col = "#86EFAC" if pass_ok else "#FCA5A5"
            hdr_txt = (
                f"📡 뎁스 실측: {w_mm:.0f}×{h_mm:.0f}mm (기울기 {tilt_d:.1f}°) | {d_msg}"
                if real_depth is not None
                else "📡 리얼센스 ROS2 뎁스 연결 대기 중..."
            )
            if getattr(self, "_depth_manual_override", False):
                hdr_txt = f"Depth ROI {len(self.depth_pts)}/4 | {getattr(self, '_depth_roi_status', '')}"
            hud = [(12, 26, hdr_txt, hdr_col, 10, True)]
            if len(self.depth_pts) == 4 and (
                getattr(self, "_depth_manual_override", False) or getattr(self, "_drag_corner_idx", None) is not None
            ):
                sel_i = int(getattr(self, "_selected_corner_idx", 0)) % 4
                self._draw_corner_selection_and_loupe(vis, d_cmap, self.depth_pts, sel_i, out_w, out_h)

        elif wiz_step == "plants":
            vis = self._render_plant_scan_camera(bgr1, out_w, out_h)
            hdr = (
                "식물·암초 결과 — 촬영 시점의 고정된 탑뷰"
                if getattr(self, "_plant_preview_bgr", None) is not None
                else "CAM1 식물·암초 인식 — 손/로봇을 치우고 배치를 유지하세요"
            )
            hud = [(12, 23, hdr, "#86EFAC", 10, True)]

        elif wiz_step == "cam2_corners":
            hold_c2 = float(getattr(self, "_auto_cam2_hold", 0.0))
            need_c2 = float(getattr(self, "AUTO_CAM2_HOLD_SEC", 2.2))
            c2_pass = len(self.pts2) == 4 and (
                getattr(self, "_cam2_manual_override", False) or cam2_conf >= getattr(self, "AUTO_CAM2_MIN_CONF", 0.78)
            )
            vis = self._render_single_cam_tile(
                bgr2 if real2 else None,
                out_w,
                out_h,
                self.pts2,
                M_bgr2,
                b2_px,
                False,
                False,
                {},
                None,
                fb_warp_pts=fb_pts_u2v2,
                corner_col=(0, 180, 255),
                poly_col=(60, 255, 110) if c2_pass else (0, 165, 255),
            )
            cv2.rectangle(vis, (0, 0), (out_w, 42), (15, 23, 42), -1)
            if hold_c2 > 0.01 and need_c2 > 0:
                bw2 = int(out_w * min(1.0, hold_c2 / need_c2))
                cv2.rectangle(vis, (0, 38), (bw2, 42), (40, 240, 120), -1)

            mode_lbl = (
                "수동 보정 중 (모서리 클릭 이동 / 우클릭 자동재개)"
                if getattr(self, "_cam2_manual_override", False)
                else f"{cam2_msg} · 안정화 {hold_c2:.1f}/{need_c2:.1f}s"
            )
            hud = [(12, 26, f"🎥 보조캠 실시간 정렬 ({len(self.pts2)}/4점) — {mode_lbl}", "#86EFAC" if c2_pass else "#FDE047", 10, True)]
            if real2 and bgr2 is not None and len(self.pts2) == 4 and (
                getattr(self, "_cam2_manual_override", False) or getattr(self, "_drag_corner_idx", None) is not None
            ):
                sel_i = int(getattr(self, "_selected_corner_idx", 0)) % 4
                self._draw_corner_selection_and_loupe(vis, bgr2, self.pts2, sel_i, out_w, out_h)

        elif wiz_step == "ball_5pts":
            t_info = self.get_current_ball_target_info() if hasattr(self, "get_current_ball_target_info") else None
            guide_mm = t_info[1] if (t_info is not None and t_info[0] != "START") else None
            t_prog = float(t_info[2]) if t_info is not None else 0.0
            is_tee_wait = t_info is not None and t_info[0] == "START"
            show_ai_ball = is_tee_wait and getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN"
            ai_b1_px = getattr(self, "_latest_c1_orange_px", None) if (show_ai_ball and getattr(self, "_latest_c1_orange_found", False)) else None
            ai_b2_px = getattr(self, "_latest_c2_orange_px", None) if (show_ai_ball and getattr(self, "_latest_c2_orange_found", False)) else None

            if real2 and len(self.pts2) == 4:
                vis = np.full((out_h, out_w, 3), (15, 23, 42), dtype=np.uint8)
                half_w = out_w // 2
                tile_h = max(180, out_h - 44)
                t1 = self._render_single_cam_tile(
                    bgr1,
                    half_w - 4,
                    tile_h,
                    self.pts,
                    M_bgr1,
                    b1_px,
                    False,
                    True,
                    g_boxes_map,
                    pole_px,
                    target_guide_mm=guide_mm,
                    target_prog=t_prog,
                    corner_col=(0, 0, 255),
                    poly_col=(0, 255, 0),
                    highlight_border_col=(0, 230, 110) if self.ball_found else (70, 85, 110),
                    ai_ball_px=ai_b1_px,
                )
                t2 = self._render_single_cam_tile(
                    bgr2,
                    half_w - 4,
                    tile_h,
                    self.pts2,
                    M_bgr2,
                    b2_px,
                    False,
                    False,
                    {},
                    None,
                    fb_warp_pts=fb_pts_u2v2,
                    corner_col=(0, 180, 255),
                    poly_col=(60, 235, 140),
                    highlight_border_col=(0, 220, 255) if self.ball2_found else (70, 85, 110),
                    ai_ball_px=ai_b2_px,
                )
                vis[38 : 38 + tile_h, 2 : 2 + (half_w - 4)] = t1
                vis[38 : 38 + tile_h, half_w + 2 : half_w + 2 + (half_w - 4)] = t2
                c1_ok = "🟢 확인됨" if self.ball_found else "⚪ 찾는 중..."
                c2_ok = "🟢 보조동기화" if self.ball2_found else "⚪ 보조대기"
                if show_ai_ball:
                    ai_ok = "🟠 AI공OK" if (getattr(self, "ai_ball_found", False) or getattr(self, "ai_ball2_found", False)) else "🟠 AI공대기"
                    left_hdr = f"⛳ 2공 시작 대기 ({int(t_prog * 100)}%): 흰공 {c1_ok} · {ai_ok}"
                else:
                    left_hdr = (
                        f"⛳ 시작 위치 대기 중 ({int(t_prog * 100)}%): {c1_ok}"
                        if is_tee_wait
                        else f"🎯 노란 HERE! 원에 공 놓기 ({min(self.ball_calib_idx + 1, 5)}/5): {c1_ok}"
                    )
                hud = [
                    (12, 25, left_hdr, "#86EFAC", 10, True),
                    (half_w + 12, 25, f"🎥 {c2_ok} ({len(fb_pts_u2v2)}/5) · [클릭 시 모서리 재수정]", "#FDE047", 10, True),
                ]
            else:
                vis = self._render_single_cam_tile(
                    bgr1,
                    out_w,
                    out_h,
                    self.pts,
                    M_bgr1,
                    b1_px,
                    False,
                    True,
                    g_boxes_map,
                    pole_px,
                    target_guide_mm=guide_mm,
                    target_prog=t_prog,
                    ai_ball_px=ai_b1_px,
                )
                cv2.rectangle(vis, (0, 0), (out_w, 38), (15, 23, 42), -1)
                if is_tee_wait and t_prog > 0.01:
                    cv2.rectangle(vis, (0, 34), (int(out_w * min(1.0, t_prog)), 38), (40, 240, 120), -1)
                if show_ai_ball:
                    ai_ok = "🟣 확인" if getattr(self, "ai_ball_found", False) else "🟣 대기"
                    hdr_ball = f"⛳ 흰공(나) + 보라공(AI {ai_ok})을 시작 위치에 놓으세요! ({int(t_prog * 100)}%)"
                else:
                    hdr_ball = (
                        f"⛳ 시작(티샷) 위치에 공을 놓으면 자동 시작됩니다! ({int(t_prog * 100)}%)"
                        if is_tee_wait
                        else f"🎯 노란색 HERE! 원 안에 공을 올려두세요 ({min(self.ball_calib_idx + 1, 5)}/5 · {int(t_prog * 100)}%)"
                    )
                hud = [(12, 24, hdr_ball, "#86EFAC", 10, True)]

        else:
            draw_g = wiz_step == "gates"
            vis = self._render_single_cam_tile(
                bgr1,
                out_w,
                out_h,
                self.pts,
                M_bgr1,
                b1_px if draw_g else None,
                False,
                draw_g,
                g_boxes_map,
                pole_px,
                corner_col=(0, 0, 255),
                poly_col=(0, 255, 0),
            )
            cv2.rectangle(vis, (0, 0), (out_w, 38), (15, 23, 42), -1)
            if wiz_step == "cam1_corners":
                hold_c1 = float(getattr(self, "_auto_cam1_hold", 0.0))
                need_c1 = float(getattr(self, "AUTO_CAM1_HOLD_SEC", 1.2))
                if hold_c1 > 0.01 and not getattr(self, "_cam1_manual_override", False):
                    cv2.rectangle(vis, (0, 34), (int(out_w * min(1.0, hold_c1 / need_c1)), 38), (40, 240, 120), -1)
                if getattr(self, "_cam1_manual_override", False):
                    hdr_t = "🎥 CAM1 수동 미세조정 (드래그 / 방향키 ±1px / 1~4 선택 / 우클릭 자동재개)"
                else:
                    hdr_t = f"🎥 CAM1 잔디 경기장 외곽 자동 인식 ({len(self.pts)}/4점 · 안정화 {hold_c1:.1f}/{need_c1:.1f}s)"
            else:
                hold_g = float(getattr(self, "_auto_gates_hold", 0.0))
                need_g = float(getattr(self, "AUTO_GATES_HOLD_SEC", 1.2))
                if hold_g > 0.01:
                    cv2.rectangle(vis, (0, 34), (int(out_w * min(1.0, hold_g / need_g)), 38), (40, 240, 120), -1)
                hdr_t = f"⛳ 게이트 자동 인식: {len(self.gates_pose_mm)}/3개 (빨강1 · 주황2 · 파랑3)"
            hud = [(12, 24, hdr_t, "#86EFAC", 10, True)]
            if wiz_step == "cam1_corners" and bgr1 is not None and len(self.pts) == 4 and (
                getattr(self, "_cam1_manual_override", False) or getattr(self, "_drag_corner_idx", None) is not None
            ):
                sel_i = int(getattr(self, "_selected_corner_idx", 0)) % 4
                self._draw_corner_selection_and_loupe(vis, bgr1, self.pts, sel_i, out_w, out_h)

        self.lbl_setup_cam.setPixmap(self._to_qpixmap_with_hud(vis, hud))
        if not self._setup_flip_timer.isActive():
            self._position_setup_character()

    @staticmethod
    def _draw_corner_selection_and_loupe(vis: np.ndarray, src_bgr: np.ndarray, pts_list: list, sel_idx: int, out_w: int, out_h: int) -> None:
        """선택된 모서리를 강조 표시하고 우하단에 3배 확대 돋보기(십자선+좌표)를 그립니다."""
        if src_bgr is None or len(pts_list) != 4:
            return
        sh, sw = src_bgr.shape[:2]
        if sh <= 0 or sw <= 0:
            return
        idx = int(sel_idx) % 4
        cx, cy = float(pts_list[idx][0]), float(pts_list[idx][1])
        sx = out_w / float(sw)
        sy = out_h / float(sh)
        vx, vy = int(round(cx * sx)), int(round(cy * sy))
        cv2.circle(vis, (vx, vy), 13, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.circle(vis, (vx, vy), 10, (0, 255, 255), 2, cv2.LINE_AA)

        loupe = 128
        if out_w < loupe + 24 or out_h < loupe + 64:
            return
        half_patch = 21  # 43x43 px -> 3배 확대
        ix, iy = int(round(cx)), int(round(cy))
        pad = half_patch + 2
        padded = cv2.copyMakeBorder(src_bgr, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(15, 23, 42))
        px0, py0 = ix + pad - half_patch, iy + pad - half_patch
        patch = padded[py0 : py0 + 2 * half_patch + 1, px0 : px0 + 2 * half_patch + 1]
        if patch.size == 0:
            return
        zoomed = cv2.resize(patch, (loupe, loupe), interpolation=cv2.INTER_NEAREST)
        mid = loupe // 2
        cv2.line(zoomed, (mid, 0), (mid, loupe - 1), (0, 255, 255), 1)
        cv2.line(zoomed, (0, mid), (loupe - 1, mid), (0, 255, 255), 1)
        cv2.circle(zoomed, (mid, mid), 6, (0, 0, 255), 1, cv2.LINE_AA)

        x0 = out_w - loupe - 10
        y0 = out_h - loupe - 10
        vis[y0 : y0 + loupe, x0 : x0 + loupe] = zoomed
        cv2.rectangle(vis, (x0, y0), (x0 + loupe, y0 + loupe), (56, 189, 248), 2)
        cv2.rectangle(vis, (x0, y0 - 20), (x0 + loupe, y0), (15, 23, 42), -1)
        cv2.putText(
            vis,
            f"#{idx + 1} ({cx:.0f},{cy:.0f})",
            (x0 + 6, y0 - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (253, 224, 71),
            1,
            cv2.LINE_AA,
        )

    # =========================================================================
    # 5. 본 게임 플레이 페이지 틱 (HAZARD_HOLD / AI 모드 / 듀얼캠 독립 점프 게이트 보존)
    # =========================================================================
    def _show_match_result_dialog(self):
        if getattr(self, "_is_closing", False) or getattr(self, "_result_dialog_shown", False):
            return
        if getattr(self, "game_mode", "PRACTICE") != "AI_VS_HUMAN":
            return
        self._result_dialog_shown = True
        try:
            from lobby_ui_mixin import MatchResultDialog
        except Exception:
            return
        dlg = MatchResultDialog(
            human_score=int(getattr(self, "score", 0)),
            ai_score=int(getattr(self, "ai_score", 0)),
            human_strokes=int(getattr(self, "stroke_count", 0)),
            ai_strokes=int(getattr(self, "ai_stroke_count", 0)),
            difficulty=str(getattr(self, "ai_difficulty", "NORMAL")),
            human_cleared=int(getattr(self, "next_target_stage", 1)) > 4,
            ai_cleared=int(getattr(self, "ai_target_stage", 1)) > 4,
            parent=self,
        )
        if dlg.exec_() == QDialog.Accepted:
            act = getattr(dlg, "action_choice", "LOBBY")
            if act == "RETRY":
                self.reset_game_progress()
            elif act == "CHANGE_DIFF":
                if hasattr(self, "open_ai_match_setup_dialog") and self.open_ai_match_setup_dialog():
                    self.reset_game_progress()
            else:
                if hasattr(self, "_back_to_lobby"):
                    self._back_to_lobby()

    def _tick_play_page(self, dt: float, bgr1, bgr2, M_bgr1, M_bgr2):
        tracking_open = self.turn_phase in ("SWINGING", "POST_SWING_WAIT", "WAIT_SETTLE", "HAZARD_HOLD")
        is_dual = self._is_dual_ball_mode() if hasattr(self, "_is_dual_ball_mode") else (getattr(self, "game_mode", "PRACTICE") == "AI_VS_HUMAN")
        is_ai_now = is_dual and (self._is_ai_turn() if hasattr(self, "_is_ai_turn") else False)
        active_xy = self._active_ball_xy() if hasattr(self, "_active_ball_xy") else self.locked_ball_xy_mm
        c1_found, c1_xy = False, self.ball_xy_mm
        c2_found, c2_xy = False, self.ball2_xy_mm

        if tracking_open:
            use_jump_gate = (
                self.turn_phase != "HAZARD_HOLD"
                and not (self.turn_phase == "WAIT_SETTLE" and self.phase_timer_s >= getattr(cfg, "MANUAL_MOVE_WAIT_SEC", 3.0))
            )
            if hasattr(self, "_detect_ball_for_play"):
                fused_ok, fused_xy, _ = self._detect_ball_for_play(
                    bgr1, bgr2, M_bgr1, M_bgr2, check_jump=use_jump_gate, use_local_first=True
                )
            else:
                if M_bgr1 is not None and bgr1 is not None:
                    self.latest_warped_bgr = cv2.warpPerspective(bgr1, M_bgr1, (self.warp_size, self.warp_size), flags=cv2.INTER_LINEAR)
                    c1_xy, c1_found, _, _, _, _, _ = self._detect_scene(self.latest_warped_bgr, track_gates=False)
                if M_bgr2 is not None and bgr2 is not None:
                    c2_xy, c2_found, _ = self._detect_ball_on_cam2(
                        bgr2=bgr2, M_bgr2=M_bgr2, use_local_first=True
                    )
                self.ball_found, self.ball_xy_mm = c1_found, c1_xy
                self.ball2_found, self.ball2_xy_mm = c2_found, c2_xy
                if is_ai_now and hasattr(self, "_sync_ai_orange_from_latest"):
                    fused_ok, fused_xy, _ = self._sync_ai_orange_from_latest(check_jump=use_jump_gate)
                else:
                    if is_dual and hasattr(self, "_sync_ai_orange_from_latest"):
                        self._sync_ai_orange_from_latest(check_jump=False)
                    fused_ok, fused_xy, _ = self._fuse_dual_cameras(c1_found, c1_xy, c2_found, c2_xy, check_jump=use_jump_gate)
            if self.turn_phase != "HAZARD_HOLD":
                self._step_live_trajectory(fused_ok, fused_xy)
            if fused_ok:
                self._update_ball_pos_hud(fused_xy)
        else:
            fused_ok, fused_xy = False, active_xy

        if hasattr(self, "_scenery") and self._scenery is not None:
            self._scenery.step(dt=dt)

        if self.turn_phase == "HAZARD_HOLD":
            if fused_ok:
                self._cur_display_ball_xy = (float(fused_xy[0]), float(fused_xy[1]))
                spin_val = getattr(self, "ai_ball_spin_deg", 0.0) if is_ai_now else self.ball_spin_deg
                if hasattr(self, "_set_active_ball_actor_pose"):
                    self._set_active_ball_actor_pose(fused_xy[0], fused_xy[1], roll_deg=spin_val)
                else:
                    self._set_ball_actor_pose(fused_xy[0], fused_xy[1], roll_deg=spin_val)
                active_hazard = getattr(self, "_active_hazard_info", None) or {}
                is_safe_now, _ = self._is_point_safe_for_robot(fused_xy[0], fused_xy[1])
                if is_safe_now and active_hazard.get("robot_blocked") and active_hazard.get("blocked_xy") is not None:
                    b_xy = active_hazard["blocked_xy"]
                    if float(np.hypot(fused_xy[0] - float(b_xy[0]), fused_xy[1] - float(b_xy[1]))) < 25.0:
                        is_safe_now = False
                if is_safe_now:
                    cand_xy = getattr(self, "_hazard_cand_xy", fused_xy)
                    jitter = float(np.hypot(fused_xy[0] - cand_xy[0], fused_xy[1] - cand_xy[1]))
                    if jitter <= getattr(cfg, "SETTLE_JITTER_MAX_MM", 5.0) * 1.5:
                        self._hazard_safe_streak = getattr(self, "_hazard_safe_streak", 0) + 1
                        self._hazard_cand_xy = (
                            0.70 * cand_xy[0] + 0.30 * fused_xy[0],
                            0.70 * cand_xy[1] + 0.30 * fused_xy[1],
                        )
                    else:
                        self._hazard_cand_xy = fused_xy
                        self._hazard_safe_streak = 1

                    if self._hazard_safe_streak >= 8:
                        new_safe_xy = (
                            float(self._hazard_cand_xy[0]),
                            float(self._hazard_cand_xy[1]),
                        )
                        if hasattr(self, "_set_active_ball_xy"):
                            self._set_active_ball_xy(new_safe_xy)
                        else:
                            self.locked_ball_xy_mm = new_safe_xy
                            self.ball_xy_mm = new_safe_xy
                            self.ball_found = True
                            self.ever_ball_found = True
                            self.last_valid_ball_xy_mm = new_safe_xy
                        self._cur_display_ball_xy = new_safe_xy
                        if hasattr(self, "_set_active_ball_actor_pose"):
                            self._set_active_ball_actor_pose(new_safe_xy[0], new_safe_xy[1], roll_deg=spin_val)
                        else:
                            self._set_ball_actor_pose(new_safe_xy[0], new_safe_xy[1], roll_deg=spin_val)
                        self._update_ball_pos_hud(new_safe_xy)
                        self._enter_phase_robot_approach()
                else:
                    self._hazard_safe_streak = 0
                    self._hazard_cand_xy = fused_xy
            self.play_plotter.render()

        elif self.turn_phase == "WAIT_SETTLE":
            self.phase_timer_s += dt
            wait_limit = getattr(cfg, "MANUAL_MOVE_WAIT_SEC", 3.0)
            robot_state = str(getattr(self, "_robot_state", "IDLE")).upper()
            robot_busy = robot_state in ("MOVING", "ALIGNING", "SWINGING", "STRIKING", "EXECUTING") and self.phase_timer_s < 15.0
            robot_done = bool(getattr(self, "_robot_shot_done", False))
            remain_s = max(0.0, wait_limit - self.phase_timer_s)
            ev_note = getattr(self, "_traj_event_log", "")
            if robot_busy:
                self._settle_still_count = 0
                self.lbl_loading_title.setText("🤖 로봇 타격 완료 대기 중...")
                self.lbl_loading_desc.setText("로봇이 타격 후 위로 올라오면 공 위치를 확인합니다")
                self.lbl_loading_desc.show()
            elif remain_s > 0.0:
                self.lbl_loading_title.setText(f"⛳ 샷 진행 중... ({remain_s:.1f}초)")
                self.lbl_loading_desc.setText(ev_note)
                self.lbl_loading_desc.setVisible(bool(ev_note))
                if fused_ok:
                    self._settle_Candidate_xy = fused_xy
            else:
                self.lbl_loading_title.setText("⛳ 공 정지 위치 확인 중...")
                if fused_ok:
                    move_dist = float(np.hypot(fused_xy[0] - active_xy[0], fused_xy[1] - active_xy[1]))
                    if move_dist >= cfg.SETTLE_MOVE_MIN_MM or len(self._traj_points_mm) >= 3 or robot_done:
                        self._settle_moved_away = True
                    if self._settle_moved_away:
                        if float(np.hypot(fused_xy[0] - self._settle_Candidate_xy[0], fused_xy[1] - self._settle_Candidate_xy[1])) <= cfg.SETTLE_JITTER_MAX_MM:
                            self._settle_still_count += 1
                            self._settle_Candidate_xy = (0.70 * self._settle_Candidate_xy[0] + 0.30 * fused_xy[0], 0.70 * self._settle_Candidate_xy[1] + 0.30 * fused_xy[1])
                        else:
                            self._settle_Candidate_xy = fused_xy
                            self._settle_still_count = 1
                        if self._settle_still_count >= self.settle_required_frames:
                            if is_dual and hasattr(self, "_refresh_opponent_ball_after_shot"):
                                if self._refresh_opponent_ball_after_shot() and not getattr(self, "_traj_event_log", ""):
                                    self._traj_event_log = "💥 상대 공 충돌 이동 감지!"
                            self._enter_phase_ball_rolling(self._settle_Candidate_xy, is_sim_shot=False)
                    else:
                        self.lbl_loading_desc.setText("공이 이동하면 자동으로 이어집니다")
                        self.lbl_loading_desc.show()
                else:
                    self.lbl_loading_desc.setText("공 위치를 찾고 있습니다...")
                    self.lbl_loading_desc.show()
            self.play_plotter.render()

        elif self.turn_phase == "ROBOT_APPROACH":
            self.phase_timer_s += dt
            self.play_plotter.render()
            approach_done = (
                self._should_finish_robot_approach()
                if hasattr(self, "_should_finish_robot_approach")
                else (self.phase_timer_s >= self.robot_approach_duration_s)
            )
            if approach_done:
                self._enter_phase_aiming()

        elif self.turn_phase == "AIMING":
            changed = False
            is_human = getattr(self, "current_turn_type", "HUMAN") == "HUMAN"
            if is_human and "aim_l" in self._held_actions:
                delta = cfg.AIM_TURN_SPEED_DEG * dt
                self.aim_yaw_deg = (self.aim_yaw_deg + delta) % 360.0
                if hasattr(self, "_on_keyboard_aim_changed"):
                    self._on_keyboard_aim_changed(delta)
                changed = True
            if is_human and "aim_r" in self._held_actions:
                delta = -cfg.AIM_TURN_SPEED_DEG * dt
                self.aim_yaw_deg = (self.aim_yaw_deg + delta) % 360.0
                if hasattr(self, "_on_keyboard_aim_changed"):
                    self._on_keyboard_aim_changed(delta)
                changed = True
            if "cam_l" in self._held_actions:
                self.cam_orbit_offset_deg = float(np.clip(self.cam_orbit_offset_deg + cfg.CAM_ORBIT_SPEED_DEG * dt, -165.0, 165.0))
                changed = True
            if "cam_r" in self._held_actions:
                self.cam_orbit_offset_deg = float(np.clip(self.cam_orbit_offset_deg - cfg.CAM_ORBIT_SPEED_DEG * dt, -165.0, 165.0))
                changed = True
            if "zoom_in" in self._held_actions:
                self.cam_zoom_scale = float(np.clip(self.cam_zoom_scale * (1.0 - cfg.CAM_ZOOM_SPEED * dt), cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX))
                changed = True
            if "zoom_out" in self._held_actions:
                self.cam_zoom_scale = float(np.clip(self.cam_zoom_scale * (1.0 + cfg.CAM_ZOOM_SPEED * dt), cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX))
                changed = True

            self._aim_scan_accum_s = getattr(self, "_aim_scan_accum_s", 0.0) + dt
            if self._aim_scan_accum_s >= getattr(self, "AIMING_RESCAN_INTERVAL_S", 1.0):
                self._aim_scan_accum_s = 0.0
                if hasattr(self, "_probe_current_ball_from_cams"):
                    p_ok, p_xy, _ = self._probe_current_ball_from_cams(bgr1, bgr2, M_bgr1, M_bgr2)
                    if p_ok and hasattr(self, "_sync_aiming_ball_position"):
                        if self._sync_aiming_ball_position(p_xy):
                            changed = True
                    elif not p_ok:
                        self._aim_reacquire_streak = 0

            self.player_rig.step_animation(dt=dt)
            if changed:
                self._sync_address_rig_and_guide()
                self._apply_striking_perspective_camera()
            self._update_phase_status_ui()
            self.play_plotter.render()

        elif self.turn_phase == "SWINGING":
            finished = self.player_rig.step_animation(dt=dt, swing_duration_s=self.papa_swing_duration)
            self.play_plotter.render()
            if finished:
                self.turn_phase = "POST_SWING_WAIT"
                self.phase_timer_s = 0.0
                self._update_phase_status_ui()

        elif self.turn_phase == "POST_SWING_WAIT":
            self.phase_timer_s += dt
            self.player_rig.step_animation(dt=dt)
            self.play_plotter.render()
            if self.phase_timer_s >= self.post_swing_delay_s:
                self._enter_phase_wait_settle()

        elif self.turn_phase == "BALL_ROLLING":
            prev_u = self.roll_progress
            self.roll_progress = min(1.0, self.roll_progress + dt / max(self.roll_duration_s, 0.3))
            ease_prev = 1.0 - (1.0 - prev_u) ** cfg.ROLL_EASE_POWER
            ease_curr = 1.0 - (1.0 - self.roll_progress) ** cfg.ROLL_EASE_POWER
            px0, py0, _ = self._sample_roll_path(ease_prev)
            cur_x, cur_y, move_yaw = self._sample_roll_path(ease_curr)

            seg_d = float(np.hypot(cur_x - px0, cur_y - py0))
            if is_ai_now:
                self.ai_ball_spin_deg = (getattr(self, "ai_ball_spin_deg", 0.0) + np.rad2deg(seg_d / self.ball_radius)) % 360.0
                spin_val = self.ai_ball_spin_deg
            else:
                self.ball_spin_deg = (self.ball_spin_deg + np.rad2deg(seg_d / self.ball_radius)) % 360.0
                spin_val = self.ball_spin_deg
            if hasattr(self, "_set_active_ball_actor_pose"):
                self._set_active_ball_actor_pose(cur_x, cur_y, roll_deg=spin_val, move_yaw_deg=move_yaw)
            else:
                self._set_ball_actor_pose(cur_x, cur_y, roll_deg=spin_val, move_yaw_deg=move_yaw)
            self._update_ball_pos_hud((cur_x, cur_y))
            if getattr(self, "_is_sim_rolling", False):
                self._check_gateball_segment((px0, py0), (cur_x, cur_y), render_ring=False)

            self._apply_ball_rolling_camera(cur_x, cur_y)
            self.play_plotter.render()

            if self.roll_progress >= 1.0:
                if hasattr(self, "_set_active_ball_xy"):
                    self._set_active_ball_xy(self.roll_end_xy_mm)
                else:
                    self.locked_ball_xy_mm = self.roll_end_xy_mm
                end_xy = self._active_ball_xy() if hasattr(self, "_active_ball_xy") else self.locked_ball_xy_mm
                if hasattr(self, "_set_active_ball_actor_pose"):
                    self._set_active_ball_actor_pose(end_xy[0], end_xy[1], roll_deg=spin_val)
                else:
                    self._set_ball_actor_pose(end_xy[0], end_xy[1], roll_deg=spin_val)
                self._update_ball_pos_hud(end_xy)
                mode = getattr(self, "game_mode", "PRACTICE")
                cleared = (
                    (mode == "AI_SOLO" and self.ai_target_stage > 4)
                    or (mode == "PRACTICE" and self.next_target_stage > 4)
                    or (mode == "AI_VS_HUMAN" and (self.next_target_stage > 4 or self.ai_target_stage > 4))
                )
                if cleared:
                    self.turn_phase = "GAME_CLEAR"
                    self._set_play_ctrl_visible(False)
                    if mode == "AI_VS_HUMAN":
                        win_txt = f"🏆 경기 종료! 나 {self.score}점 vs AI {self.ai_score}점"
                    elif mode == "AI_SOLO":
                        win_txt = f"🏆 AI 단독 완주 성공! ({self.ai_score}점 · {self.ai_stroke_count}타)"
                    else:
                        win_txt = "🏆 축하합니다! 모든 게이트와 골스틱 완주 성공!"
                    self.lbl_top_banner.setText(win_txt)
                    self.lbl_top_banner.show()
                    if hasattr(self, "_reposition_play_hud"):
                        self._reposition_play_hud()
                    self._set_tilted_top_camera(self.play_plotter, yaw_offset_deg=0.0)
                    self.play_plotter.render()
                    if hasattr(self, "_on_phase_changed"):
                        self._on_phase_changed("GAME_CLEAR")
                    if mode == "AI_VS_HUMAN":
                        QTimer.singleShot(300, self._show_match_result_dialog)
                elif mode == "AI_VS_HUMAN":
                    self.turn_number += 1
                    self.current_turn_type = "AI_BOT" if self.current_turn_type == "HUMAN" else "HUMAN"
                    self._update_rule_board_ui()
                    self._update_target_highlight_ring(render_now=False)
                    self._enter_phase_robot_approach()
                elif mode == "AI_SOLO":
                    self.turn_number += 1
                    self.current_turn_type = "AI_BOT"
                    self._update_rule_board_ui()
                    self._update_target_highlight_ring(render_now=False)
                    self._enter_phase_robot_approach()
                elif hasattr(self, "_on_phase_changed"):
                    self._enter_phase_robot_approach()
                else:
                    self._enter_phase_aiming()

        elif self.turn_phase == "GAME_CLEAR":
            self.play_plotter.render()

        M_mini = (
            cv2.getPerspectiveTransform(
                np.array(self.pts, dtype=np.float32),
                np.float32([[0, 0], [self.MINIMAP_SIZE_PX, 0], [self.MINIMAP_SIZE_PX, self.MINIMAP_SIZE_PX], [0, self.MINIMAP_SIZE_PX]]),
            )
            if len(self.pts) == 4
            else None
        )
        self._update_play_minimap_ui(bgr1, M_mini)

    # =========================================================================
    # 6. 메인 루프 (_on_timer: game.py QTimer 직결)
    # =========================================================================
    def _on_timer(self):
        if getattr(self, "_is_closing", False) or getattr(self, "_is_transitioning", False):
            return

        now = time.monotonic()
        last_t = getattr(self, "_last_tick_time", None)
        dt = float(np.clip((now - last_t) if last_t is not None else 0.04, 0.01, 0.15))
        self._last_tick_time = now

        self.cam.poll_ros()
        current_widget = self.stack.currentWidget()
        if current_widget not in (self.setup_page, self.play_page):
            if hasattr(self, "_is_cam2_debug_visible") and self._is_cam2_debug_visible():
                _, _, _, bgr2_l, real2_l, _ = self.get_logical_cam_streams()
                self._tick_cam2_debug_window(bgr2_l if real2_l else None, None)
            return

        bgr1, real1, _, bgr2, real2, _ = self.get_logical_cam_streams()
        real_depth = self.cam.latest_depth
        depth_disp = real_depth if real_depth is not None else self._dummy_depth
        dst_warp = np.float32([[0, 0], [self.warp_size, 0], [self.warp_size, self.warp_size], [0, self.warp_size]])

        self._swing_phase += 0.045

        M_bgr2 = None
        if current_widget is self.setup_page:
            self._tick_setup_page(dt, now, bgr1, real1, real2, bgr2, real_depth, depth_disp, dst_warp)
        elif current_widget is self.play_page and self._play_scene_built:
            M_bgr1 = (
                cv2.getPerspectiveTransform(np.array(self.pts, dtype=np.float32), dst_warp)
                if len(self.pts) == 4
                else None
            )
            M_bgr2 = (
                cv2.getPerspectiveTransform(np.array(self.pts2, dtype=np.float32), dst_warp)
                if (real2 and bgr2 is not None and len(self.pts2) == 4)
                else None
            )
            self._tick_play_page(dt, bgr1, bgr2, M_bgr1, M_bgr2)

        if hasattr(self, "_is_cam2_debug_visible") and self._is_cam2_debug_visible():
            self._tick_cam2_debug_window(bgr2 if real2 else None, M_bgr2)
