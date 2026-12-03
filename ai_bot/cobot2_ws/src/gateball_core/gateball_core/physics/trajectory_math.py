"""미니 게이트볼 자율 대결 AI용 결정론적 2D 기하·충돌 및 Closed-loop 마찰 보정 모듈."""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np


DEFAULT_ARENA_CORNERS_MM: Tuple[Tuple[float, float], ...] = (
    (-225.0, 225.0),
    (225.0, 225.0),
    (225.0, -225.0),
    (-225.0, -225.0),
)
DEFAULT_BASE_CORNERS_MM: Tuple[Tuple[float, float], ...] = (
    (265.94, 231.94),   # P4 (좌상)
    (721.21, 226.43),   # P3 (우상)
    (721.10, -218.42),  # P2 (우하)
    (273.35, -223.65),  # P1 (좌하)
)
DEFAULT_SAFE_MAP_POLYGON: Tuple[Tuple[float, float], ...] = (
    (273.35, -223.65),  # P1 (좌하)
    (721.10, -218.42),  # P2 (우하)
    (721.21, 226.43),   # P3 (우상)
    (265.94, 231.94),   # P4 (좌상)
)


def _wrap_deg(angle_deg: float) -> float:
    return (float(angle_deg) + 180.0) % 360.0 - 180.0


def point_in_polygon(
    x: float,
    y: float,
    polygon: Sequence[Sequence[float]] = DEFAULT_SAFE_MAP_POLYGON,
) -> bool:
    """4개 꼭짓점 경계선 내부인지 Ray-Casting으로 판별합니다."""
    n = len(polygon)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = float(polygon[i][0]), float(polygon[i][1])
        xj, yj = float(polygon[j][0]), float(polygon[j][1])
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def check_swing_trajectory_safe(
    start_xy: Tuple[float, float],
    end_xy: Optional[Tuple[float, float]] = None,
    polygon: Sequence[Sequence[float]] = DEFAULT_SAFE_MAP_POLYGON,
    steps: int = 10,
) -> Tuple[bool, str]:
    """현재 위치와 스윙 예상 경로가 안전 다각형 내부에 있는지 검사합니다."""
    sx, sy = float(start_xy[0]), float(start_xy[1])
    ex, ey = (float(end_xy[0]), float(end_xy[1])) if end_xy is not None else (sx, sy)
    for s in range(steps + 1):
        ratio = s / float(max(1, steps))
        ix = sx + (ex - sx) * ratio
        iy = sy + (ey - sy) * ratio
        if not point_in_polygon(ix, iy, polygon):
            return False, f"스윙 경로 이탈 감지 (X={ix:.1f}, Y={iy:.1f})"
    return True, "OK"


def calc_inward_rz_for_xy(
    x: float,
    y: float,
    polygon: Sequence[Sequence[float]] = DEFAULT_SAFE_MAP_POLYGON,
    gripper_front_offset_deg: float = 0.0,
    rz_sign: float = -1.0,
) -> float:
    """어느 좌표 (x, y)에서도 미니맵 정중앙을 바라보는 ZYZ Rz 각도를 계산합니다."""
    cx = sum(float(p[0]) for p in polygon) / max(1, len(polygon))
    cy = sum(float(p[1]) for p in polygon) / max(1, len(polygon))
    toward_center_deg = math.degrees(math.atan2(cy - float(y), cx - float(x)))
    return round(_wrap_deg(float(rz_sign) * toward_center_deg + float(gripper_front_offset_deg)), 2)


def _compute_homography(
    src_pts: Sequence[Sequence[float]],
    dst_pts: Sequence[Sequence[float]],
) -> np.ndarray:
    """4점 대응쌍으로 3x3 평면 호모그래피 행렬을 계산합니다."""
    if len(src_pts) != 4 or len(dst_pts) != 4:
        raise ValueError("Homography requires exactly 4 point pairs.")
    A = []
    b = []
    for (x, y), (u, v) in zip(src_pts, dst_pts):
        A.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        b.append(u)
        A.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        b.append(v)
    h = np.linalg.solve(np.asarray(A, dtype=np.float64), np.asarray(b, dtype=np.float64))
    return np.array(
        [[h[0], h[1], h[2]], [h[3], h[4], h[5]], [h[6], h[7], 1.0]],
        dtype=np.float64,
    )


def arena_to_robot_xy(
    arena_x_mm: float,
    arena_y_mm: float,
    arena_corners_mm: Sequence[Sequence[float]] = DEFAULT_ARENA_CORNERS_MM,
    base_corners_mm: Sequence[Sequence[float]] = DEFAULT_BASE_CORNERS_MM,
) -> Tuple[float, float]:
    """gameqt 경기장 2D 좌표(mm)를 4점 호모그래피로 M0609 베이스 (X, Y) 좌표로 변환합니다."""
    H = _compute_homography(arena_corners_mm, base_corners_mm)
    vec = H @ np.array([float(arena_x_mm), float(arena_y_mm), 1.0], dtype=np.float64)
    w = vec[2] if abs(vec[2]) > 1e-9 else 1.0
    return round(float(vec[0] / w), 2), round(float(vec[1] / w), 2)


def compute_robot_align_pose(
    ball_arena_xy: Tuple[float, float],
    aim_deg: float,
    surface_z_mm: float = 0.0,
    calib: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """공 위치와 조준각, RealSense 지형 높이(surface_z_mm)를 반영해 로봇 정렬/타격 포즈를 산출합니다."""
    cfg = calib or {}
    arena_corners = cfg.get("arena_corners_mm", DEFAULT_ARENA_CORNERS_MM)
    base_corners = cfg.get("base_corners_mm", DEFAULT_BASE_CORNERS_MM)

    ax, ay = float(ball_arena_xy[0]), float(ball_arena_xy[1])
    bx, by = arena_to_robot_xy(ax, ay, arena_corners, base_corners)

    # 경기장 조준 방향의 로컬 단위벡터를 베이스 좌표계로 투영
    aim_rad = math.radians(float(aim_deg))
    ahead_bx, ahead_by = arena_to_robot_xy(
        ax + 10.0 * math.cos(aim_rad),
        ay + 10.0 * math.sin(aim_rad),
        arena_corners,
        base_corners,
    )
    dx, dy = ahead_bx - bx, ahead_by - by
    norm = math.hypot(dx, dy)
    if norm <= 1e-6:
        ux, uy = math.cos(aim_rad), math.sin(aim_rad)
    else:
        ux, uy = dx / norm, dy / norm
    base_aim_deg = math.degrees(math.atan2(uy, ux))

    back_offset = float(cfg.get("back_offset_mm", 45.0))
    tcp_off = cfg.get("mallet_tcp_offset_mm", [0.0, 0.0])
    tcp_x, tcp_y = float(tcp_off[0]), float(tcp_off[1])

    base_aim_rad = math.radians(base_aim_deg)
    rot_tcp_x = tcp_x * math.cos(base_aim_rad) - tcp_y * math.sin(base_aim_rad)
    rot_tcp_y = tcp_x * math.sin(base_aim_rad) + tcp_y * math.cos(base_aim_rad)

    align_x = round(bx - back_offset * ux - rot_tcp_x, 2)
    align_y = round(by - back_offset * uy - rot_tcp_y, 2)

    z_floor_base = float(cfg.get("z_floor_base_mm", 46.0))
    z_safe_clear = float(cfg.get("z_safe_clearance_mm", 80.0))
    z_min_limit = float(cfg.get("z_min_limit_mm", 40.0))
    z_surf_max = float(cfg.get("z_surface_max_mm", 80.0))

    clamped_surf_z = max(0.0, min(z_surf_max, float(surface_z_mm)))
    z_strike = round(max(z_min_limit, z_floor_base + clamped_surf_z), 2)
    z_safe = round(z_strike + z_safe_clear, 2)

    rx = float(cfg.get("base_rx_deg", 0.0))
    ry = float(cfg.get("base_ry_deg", 180.0))
    rz_zero = float(cfg.get("base_rz_zero_deg", 0.0))
    rz_sign = float(cfg.get("rz_sign", -1.0))
    target_rz = round(_wrap_deg(rz_zero + rz_sign * base_aim_deg), 2)

    reach_mm = math.hypot(align_x, align_y)
    min_reach = float(cfg.get("min_reach_mm", 180.0))
    max_reach = float(cfg.get("max_reach_mm", 780.0))
    is_reach_valid = min_reach <= reach_mm <= max_reach

    return {
        "ball_base_xy": (bx, by),
        "align_xy": (align_x, align_y),
        "base_aim_deg": round(base_aim_deg, 2),
        "surface_z_mm": round(clamped_surf_z, 2),
        "z_strike": z_strike,
        "z_safe": z_safe,
        "approach_pose": [align_x, align_y, z_safe, rx, ry, target_rz],
        "strike_pose": [align_x, align_y, z_strike, rx, ry, target_rz],
        "reach_mm": round(reach_mm, 2),
        "is_reach_valid": is_reach_valid,
    }


def _extract_xy(pos: Dict[str, Any]) -> Tuple[float, float]:
    """{x, y} 또는 {base_coords: {x, y}} 형태의 좌표 딕셔너리에서 (x, y)를 추출합니다."""
    if "base_coords" in pos and isinstance(pos["base_coords"], dict):
        coords = pos["base_coords"]
    else:
        coords = pos
    return float(coords.get("x", 0.0)), float(coords.get("y", 0.0))


def _find_ball_xy(scan: Optional[Dict[str, Any]], ball_id: str) -> Optional[Tuple[float, float]]:
    """FieldScan 문서에서 특정 ball_id의 (x, y) 좌표를 조회합니다."""
    if not scan:
        return None
    balls = scan.get("balls", [])
    if not balls:
        return None
    for b in balls:
        if b.get("ball_id") == ball_id:
            return _extract_xy(b)
    if len(balls) == 1:
        return _extract_xy(balls[0])
    return None


def calculate_aim_and_distance(
    ball_pos: Dict[str, Any],
    target_pos: Dict[str, Any],
) -> Tuple[float, float]:
    """2D 평면상 조준 각도(math.atan2 기준 degree)와 유클리드 거리(mm)를 반환합니다."""
    bx, by = _extract_xy(ball_pos)
    tx, ty = _extract_xy(target_pos)
    dx = tx - bx
    dy = ty - by
    distance_mm = math.hypot(dx, dy)
    aim_deg = math.degrees(math.atan2(dy, dx))
    return round(aim_deg, 2), round(distance_mm, 2)


def compute_gate_approach_point(
    gate_pos: Dict[str, Any],
    offset_mm: float = 55.0,
    arena_limit_mm: float = 205.0,
) -> Dict[str, float]:
    """게이트 정면 진입 방향의 직전 포지셔닝 목표 좌표({x, y})를 계산합니다."""
    gx, gy = _extract_xy(gate_pos)
    angle_rad = math.radians(float(gate_pos.get("angle_deg", 0.0)))
    ax = max(-arena_limit_mm, min(arena_limit_mm, gx - offset_mm * math.cos(angle_rad)))
    ay = max(-arena_limit_mm, min(arena_limit_mm, gy - offset_mm * math.sin(angle_rad)))
    return {"x": round(ax, 2), "y": round(ay, 2)}


def check_line_of_sight(
    ball_pos: Dict[str, Any],
    target_pos: Dict[str, Any],
    obstacles: Sequence[Dict[str, Any]],
    clearance_mm: float = 10.0,
) -> bool:
    """출발점과 목표점 사이의 직선 경로에 장애물(원형) 간섭이 없으면 True를 반환합니다."""
    ax, ay = _extract_xy(ball_pos)
    bx, by = _extract_xy(target_pos)
    vx, vy = bx - ax, by - ay
    seg_len_sq = vx * vx + vy * vy
    if seg_len_sq <= 1e-6:
        return True

    for obs in obstacles:
        ox, oy = _extract_xy(obs)
        obs_radius = float(obs.get("radius_mm", obs.get("radius", 4.0)))
        t = ((ox - ax) * vx + (oy - ay) * vy) / seg_len_sq
        t_clamped = max(0.0, min(1.0, t))
        # 출발 공 바로 위나 목표 중심 자체에 겹친 경우는 무시
        if t_clamped <= 0.01 or t_clamped >= 0.99:
            continue
        cx = ax + t_clamped * vx
        cy = ay + t_clamped * vy
        dist = math.hypot(ox - cx, oy - cy)
        if dist < (obs_radius + clearance_mm):
            return False
    return True


def is_misshot(
    prev_shot_log: Optional[Dict[str, Any]],
    prev_scan_before: Optional[Dict[str, Any]],
    prev_scan_after: Optional[Dict[str, Any]],
    ball_id: str = "b_white",
    force_threshold_n: float = 12.0,
    min_move_mm: float = 5.0,
) -> bool:
    """F/T 충격량(<12N)과 공 실제 이동 변위(<=5mm)를 바탕으로 헛스윙/미스샷 여부를 판정합니다."""
    if not prev_shot_log:
        return False

    metrics = prev_shot_log.get("impact_metrics", {})
    peak_force = metrics.get("peak_force_n")
    contact_confirmed = metrics.get("contact_confirmed")

    low_force = (
        isinstance(peak_force, (int, float)) and float(peak_force) < force_threshold_n
    ) or (contact_confirmed is False)
    if not low_force:
        return False

    p_before = _find_ball_xy(prev_scan_before, ball_id)
    p_after = _find_ball_xy(prev_scan_after, ball_id)
    if p_before is None or p_after is None:
        return contact_confirmed is False

    actual_move = math.hypot(p_after[0] - p_before[0], p_after[1] - p_before[1])
    return actual_move <= min_move_mm


def compute_friction_factor(
    prev_shot_log: Optional[Dict[str, Any]],
    prev_scan_before: Optional[Dict[str, Any]],
    prev_scan_after: Optional[Dict[str, Any]],
    prev_decision: Optional[Dict[str, Any]] = None,
    ball_id: str = "b_white",
    min_actual_dist_mm: float = 15.0,
    min_factor: float = 0.7,
    max_factor: float = 1.5,
) -> float:
    """직전 계획 거리(d_plan) 대비 실제 공 변위(d_actual)로 잔디 마찰 보정 계수 k를 산출합니다."""
    if prev_shot_log:
        metrics = prev_shot_log.get("impact_metrics", {})
        if metrics.get("contact_confirmed") is False:
            return 1.0
        peak_force = metrics.get("peak_force_n")
        if isinstance(peak_force, (int, float)) and float(peak_force) < 12.0:
            return 1.0

    d_plan = None
    if prev_decision:
        d_plan = prev_decision.get("calculated_action", {}).get("predicted_travel_dist_mm")
    if d_plan is None and prev_shot_log:
        d_plan = prev_shot_log.get("predicted_travel_dist_mm")
    if not isinstance(d_plan, (int, float)) or float(d_plan) <= 0.0:
        return 1.0

    p_before = _find_ball_xy(prev_scan_before, ball_id)
    p_after = _find_ball_xy(prev_scan_after, ball_id)
    if p_before is None or p_after is None:
        return 1.0

    d_actual = math.hypot(p_after[0] - p_before[0], p_after[1] - p_before[1])
    if d_actual < min_actual_dist_mm:
        return 1.0

    raw_k = float(d_plan) / d_actual
    return round(max(min_factor, min(max_factor, raw_k)), 3)


def distance_to_power(
    distance_mm: float,
    friction_factor: float = 1.0,
    max_range_mm: float = 500.0,
    min_power: float = 15.0,
    max_power: float = 100.0,
) -> float:
    """마찰 계수(k)가 반영된 목표 거리를 로봇 타격 파워(0.0 ~ 100.0%)로 환산합니다."""
    dist = max(0.0, float(distance_mm))
    if dist <= 0.5:
        return 0.0
    k = max(0.5, min(2.0, float(friction_factor)))
    effective_dist = dist * k
    ratio = min(1.0, effective_dist / max(1.0, float(max_range_mm)))
    power = min_power + ratio * (max_power - min_power)
    return round(max(0.0, min(100.0, power)), 1)
