"""미니 게이트볼 자율 대결 AI용 결정론적 2D 기하·충돌 및 Closed-loop 마찰 보정 모듈."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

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


def point_to_segment_distance(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> float:
    """점 (px, py)와 선분 (ax, ay)-(bx, by) 사이의 최단 거리를 반환합니다."""
    vx, vy = float(bx) - float(ax), float(by) - float(ay)
    seg_len_sq = vx * vx + vy * vy
    if seg_len_sq <= 1e-12:
        return math.hypot(float(px) - float(ax), float(py) - float(ay))
    t = max(0.0, min(1.0, ((float(px) - float(ax)) * vx + (float(py) - float(ay)) * vy) / seg_len_sq))
    cx = float(ax) + t * vx
    cy = float(ay) + t * vy
    return math.hypot(float(px) - cx, float(py) - cy)


def point_to_polygon_distance(
    x: float,
    y: float,
    polygon: Sequence[Sequence[float]],
) -> float:
    """점 (x, y)가 다각형 내부이면 0.0, 외부이면 변까지의 최단 거리를 반환합니다."""
    n = len(polygon)
    if n == 0:
        return 1e9
    if n < 3:
        return min(math.hypot(float(x) - float(p[0]), float(y) - float(p[1])) for p in polygon)
    if point_in_polygon(x, y, polygon):
        return 0.0
    min_d = 1e9
    j = n - 1
    for i in range(n):
        d = point_to_segment_distance(
            x, y,
            float(polygon[j][0]), float(polygon[j][1]),
            float(polygon[i][0]), float(polygon[i][1]),
        )
        if d < min_d:
            min_d = d
        j = i
    return min_d


def _segments_intersect(
    ax: float, ay: float, bx: float, by: float,
    cx: float, cy: float, dx: float, dy: float,
) -> bool:
    """두 2D 선분 AB와 CD의 교차 여부를 판정합니다."""
    def _ccw(p1x: float, p1y: float, p2x: float, p2y: float, p3x: float, p3y: float) -> float:
        return (p2x - p1x) * (p3y - p1y) - (p2y - p1y) * (p3x - p1x)

    if max(ax, bx) < min(cx, dx) - 1e-9 or max(cx, dx) < min(ax, bx) - 1e-9:
        return False
    if max(ay, by) < min(cy, dy) - 1e-9 or max(cy, dy) < min(ay, by) - 1e-9:
        return False
    d1 = _ccw(ax, ay, bx, by, cx, cy)
    d2 = _ccw(ax, ay, bx, by, dx, dy)
    d3 = _ccw(cx, cy, dx, dy, ax, ay)
    d4 = _ccw(cx, cy, dx, dy, bx, by)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return True
    if abs(d1) <= 1e-9 and point_to_segment_distance(cx, cy, ax, ay, bx, by) <= 1e-9:
        return True
    if abs(d2) <= 1e-9 and point_to_segment_distance(dx, dy, ax, ay, bx, by) <= 1e-9:
        return True
    if abs(d3) <= 1e-9 and point_to_segment_distance(ax, ay, cx, cy, dx, dy) <= 1e-9:
        return True
    if abs(d4) <= 1e-9 and point_to_segment_distance(bx, by, cx, cy, dx, dy) <= 1e-9:
        return True
    return False


def segment_to_polygon_distance(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    polygon: Sequence[Sequence[float]],
) -> float:
    """선분 AB와 다각형 사이의 최단 거리를 반환합니다 (교차/내부 포함 시 0.0)."""
    n = len(polygon)
    if n < 3:
        return min(
            [point_to_segment_distance(float(p[0]), float(p[1]), ax, ay, bx, by) for p in polygon],
            default=1e9,
        )
    if point_in_polygon(ax, ay, polygon) or point_in_polygon(bx, by, polygon):
        return 0.0
    min_d = min(point_to_polygon_distance(ax, ay, polygon), point_to_polygon_distance(bx, by, polygon))
    j = n - 1
    for i in range(n):
        px1, py1 = float(polygon[j][0]), float(polygon[j][1])
        px2, py2 = float(polygon[i][0]), float(polygon[i][1])
        if _segments_intersect(ax, ay, bx, by, px1, py1, px2, py2):
            return 0.0
        for d in (
            point_to_segment_distance(px1, py1, ax, ay, bx, by),
            point_to_segment_distance(px2, py2, ax, ay, bx, by),
        ):
            if d < min_d:
                min_d = d
        j = i
    return min_d


def default_locked_plants_path() -> str:
    """워크스페이스 기본 gameqt/jsons/locked_plants.json 경로를 탐색합니다."""
    here = os.path.abspath(__file__)
    cur = os.path.dirname(here)
    for _ in range(6):
        cand = os.path.join(cur, "gameqt", "jsons", "locked_plants.json")
        if os.path.isfile(cand):
            return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return "/home/ubuntu/gateball/gameqt/jsons/locked_plants.json"


def load_plant_obstacles(json_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """locked_plants.json에서 확정된 나무·암초 장애물 목록을 로드합니다."""
    path = (json_path or "").strip() or default_locked_plants_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fp:
            payload = json.load(fp)
    except Exception:
        return []
    out: List[Dict[str, Any]] = []
    for obj in payload.get("objects", []) or []:
        if not isinstance(obj, dict):
            continue
        centroid = obj.get("centroid_mm")
        if not isinstance(centroid, (list, tuple)) or len(centroid) < 2:
            continue
        cx, cy = float(centroid[0]), float(centroid[1])
        poly = obj.get("polygon_mm") or []
        poly_clean = [
            [float(p[0]), float(p[1])]
            for p in poly
            if isinstance(p, (list, tuple)) and len(p) >= 2
        ]
        if poly_clean:
            eff_r = max(
                10.0,
                max(math.hypot(p[0] - cx, p[1] - cy) for p in poly_clean),
            )
        else:
            eff_r = 14.0
        out.append(
            {
                "id": str(obj.get("id", "")),
                "name": str(obj.get("name", "")),
                "name_ko": str(obj.get("name_ko", obj.get("name", "장애물"))),
                "x": cx,
                "y": cy,
                "radius_mm": round(eff_r, 2),
                "polygon_mm": poly_clean,
                "display_height_mm": float(obj.get("display_height_mm", 30.0)),
            }
        )
    return out


def check_arena_plants_clearance(
    arena_x_mm: float,
    arena_y_mm: float,
    plant_obstacles: Sequence[Dict[str, Any]],
    tree_margin_mm: float = 28.0,
    rock_margin_mm: float = 22.0,
    default_margin_mm: float = 24.0,
) -> Tuple[bool, str]:
    """경기장 좌표 (arena_x_mm, arena_y_mm)가 식물·암초 안전 여유 거리 밖인지 검사합니다."""
    for obs in plant_obstacles:
        name = str(obs.get("name", "")).lower()
        margin = tree_margin_mm if name == "tree" else (rock_margin_mm if name == "rock" else default_margin_mm)
        poly = obs.get("polygon_mm") or []
        if len(poly) >= 3:
            dist = point_to_polygon_distance(arena_x_mm, arena_y_mm, poly)
        else:
            ox, oy = _extract_xy(obs)
            dist = max(0.0, math.hypot(arena_x_mm - ox, arena_y_mm - oy) - float(obs.get("radius_mm", 12.0)))
        if dist < margin:
            label = str(obs.get("name_ko") or name or "장애물")
            oid = str(obs.get("id") or "").strip()
            tag = f"{label}({oid})" if oid else label
            return False, f"{tag} 안전 여유 거리 침범 ({dist:.1f}mm < {margin:.0f}mm)"
    return True, "OK"


def check_swing_plants_safe(
    ball_arena_xy: Tuple[float, float],
    aim_deg: float,
    back_mm: float,
    through_mm: float,
    plant_obstacles: Sequence[Dict[str, Any]],
    clearance_mm: float = 20.0,
) -> Tuple[bool, str]:
    """공 중심 기준 로봇 3단계 직선 스윙 구간(후퇴~팔로스루)이 식물·암초와 충돌하지 않는지 검사합니다."""
    if not plant_obstacles:
        return True, "OK"
    bx, by = float(ball_arena_xy[0]), float(ball_arena_xy[1])
    rad = math.radians(float(aim_deg))
    ux, uy = math.cos(rad), math.sin(rad)
    sx, sy = bx - float(back_mm) * ux, by - float(back_mm) * uy
    ex, ey = bx + float(through_mm) * ux, by + float(through_mm) * uy
    for obs in plant_obstacles:
        poly = obs.get("polygon_mm") or []
        if len(poly) >= 3:
            dist = segment_to_polygon_distance(sx, sy, ex, ey, poly)
        else:
            ox, oy = _extract_xy(obs)
            dist = max(0.0, point_to_segment_distance(ox, oy, sx, sy, ex, ey) - float(obs.get("radius_mm", 12.0)))
        if dist < float(clearance_mm):
            label = str(obs.get("name_ko") or obs.get("name") or "장애물")
            oid = str(obs.get("id") or "").strip()
            tag = f"{label}({oid})" if oid else label
            return False, f"스윙 궤적이 {tag}와 충돌 위험 ({dist:.1f}mm)"
    return True, "OK"


def check_line_of_sight(
    ball_pos: Dict[str, Any],
    target_pos: Dict[str, Any],
    obstacles: Sequence[Dict[str, Any]],
    clearance_mm: float = 10.0,
) -> bool:
    """출발점과 목표점 사이의 직선 경로에 장애물(원형 또는 다각형) 간섭이 없으면 True를 반환합니다."""
    ax, ay = _extract_xy(ball_pos)
    bx, by = _extract_xy(target_pos)
    vx, vy = bx - ax, by - ay
    seg_len_sq = vx * vx + vy * vy
    if seg_len_sq <= 1e-6:
        return True

    for obs in obstacles:
        poly = obs.get("polygon_mm") or []
        if len(poly) >= 3:
            d_start = point_to_polygon_distance(ax, ay, poly)
            if d_start < float(clearance_mm):
                # 출발 공이 이미 장애물 여유 경계 안쪽에 있으면, 장애물에서 멀어지는 탈출 경로는 허용
                dist = segment_to_polygon_distance(ax + 0.12 * vx, ay + 0.12 * vy, bx, by, poly)
                if dist < d_start:
                    return False
                continue
            dist = segment_to_polygon_distance(ax, ay, bx, by, poly)
            if dist < float(clearance_mm):
                return False
            continue
        ox, oy = _extract_xy(obs)
        obs_radius = float(obs.get("radius_mm", obs.get("radius", 12.5)))
        t = ((ox - ax) * vx + (oy - ay) * vy) / seg_len_sq
        t_clamped = max(0.0, min(1.0, t))
        if t_clamped <= 0.01 or t_clamped >= 0.99:
            continue
        cx = ax + t_clamped * vx
        cy = ay + t_clamped * vy
        dist = math.hypot(ox - cx, oy - cy)
        if dist < (obs_radius + clearance_mm):
            return False
    return True


def find_detour_target(
    ball_pos: Dict[str, Any],
    target_pos: Dict[str, Any],
    obstacles: Sequence[Dict[str, Any]],
    clearance_mm: float = 14.0,
    arena_limit_mm: float = 200.0,
) -> Optional[Dict[str, float]]:
    """직선 경로가 장애물에 막혔을 때 우회 가능한 안전 중간 목표 지점({x, y})을 탐색합니다."""
    ax, ay = _extract_xy(ball_pos)
    bx, by = _extract_xy(target_pos)
    dx, dy = bx - ax, by - ay
    dist_bt = math.hypot(dx, dy)
    if dist_bt <= 1e-3:
        return None
    ux, uy = dx / dist_bt, dy / dist_bt
    nx, ny = -uy, ux

    candidates: List[Tuple[float, float]] = []
    for frac in (0.35, 0.5, 0.65):
        mx, my = ax + dx * frac, ay + dy * frac
        for side in (-1.0, 1.0):
            for off in (35.0, 55.0, 80.0, 105.0, 130.0):
                candidates.append((mx + side * off * nx, my + side * off * ny))

    for obs in obstacles:
        ox, oy = _extract_xy(obs)
        eff_r = float(obs.get("radius_mm", 14.0)) + float(clearance_mm) + 14.0
        for side in (-1.0, 1.0):
            candidates.append((ox + side * eff_r * nx, oy + side * eff_r * ny))

    best_two_leg = None
    best_two_score = 1e9
    best_one_leg = None
    best_one_score = 1e9

    for cx, cy in candidates:
        if abs(cx) > arena_limit_mm or abs(cy) > arena_limit_mm:
            continue
        if math.hypot(cx - ax, cy - ay) < 18.0:
            continue
        pt_dict = {"x": cx, "y": cy}
        safe_pt = True
        for obs in obstacles:
            poly = obs.get("polygon_mm") or []
            if len(poly) >= 3:
                if point_to_polygon_distance(cx, cy, poly) < float(clearance_mm):
                    safe_pt = False
                    break
            else:
                ox, oy = _extract_xy(obs)
                if math.hypot(cx - ox, cy - oy) < float(obs.get("radius_mm", 12.5)) + float(clearance_mm):
                    safe_pt = False
                    break
        if not safe_pt:
            continue
        if not check_line_of_sight(ball_pos, pt_dict, obstacles, clearance_mm=clearance_mm):
            continue

        d1 = math.hypot(cx - ax, cy - ay)
        d2 = math.hypot(bx - cx, by - cy)
        if check_line_of_sight(pt_dict, target_pos, obstacles, clearance_mm=clearance_mm):
            score = d1 + d2
            if score < best_two_score:
                best_two_score = score
                best_two_leg = {"x": round(cx, 2), "y": round(cy, 2)}
        else:
            score = d2 + 0.35 * d1
            if score < best_one_score:
                best_one_score = score
                best_one_leg = {"x": round(cx, 2), "y": round(cy, 2)}

    return best_two_leg if best_two_leg is not None else best_one_leg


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


SOLO_COURT_HALF_MM = 225.0
SOLO_BALL_R_MM = 4.0
SOLO_POST_HALF_SPAN_MM = 16.0
SOLO_POST_CLEAR_MM = 10.0
SOLO_MAX_ENTRY_DEG = 55.0
SOLO_EXIT_NORMAL_MM = 40.0
SOLO_PARK_LIMIT_MM = 199.0


def _solo_dot(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _solo_sub(a: Tuple[float, float], b: Tuple[float, float]) -> Tuple[float, float]:
    return a[0] - b[0], a[1] - b[1]


def plan_gateball_geometry_target(
    robot_ball: Dict[str, Any],
    gates: Sequence[Dict[str, Any]],
    target_gate_num: int,
    goal_pole: Dict[str, Any],
    max_range: float,
    friction: float,
    plant_obstacles: Optional[Sequence[Dict[str, Any]]] = None,
    opponent_ball: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """게이트 기둥/진입각/골스틱/식물 장애물을 함께 고려해 2D 목표 좌표와 전략을 계획합니다."""
    plants = list(plant_obstacles or [])
    extra_obstacles = list(plants)
    if opponent_ball is not None:
        try:
            ox, oy = _extract_xy(opponent_ball)
            if math.isfinite(ox) and math.isfinite(oy):
                extra_obstacles.append({"x": ox, "y": oy, "radius_mm": 12.5})
        except (TypeError, ValueError):
            pass

    try:
        b = _extract_xy(robot_ball)
        pole = _extract_xy(goal_pole)
        if not (all(math.isfinite(v) for v in (*b, *pole)) and all(abs(x) <= SOLO_COURT_HALF_MM for x in pole)):
            return None
        if max(abs(x) for x in b) > SOLO_COURT_HALF_MM - SOLO_BALL_R_MM:
            return None
        if not (math.isfinite(max_range) and max_range > 0 and math.isfinite(friction) and friction > 0):
            return None
        gmap: Dict[int, Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]] = {}
        posts: List[Tuple[float, float]] = []
        for gate in gates:
            n = int(gate["gate_number"])
            c = _extract_xy(gate)
            angle = float(gate["angle_deg"])
            if (
                n in gmap
                or not all(math.isfinite(v) for v in (*c, angle))
                or max(map(abs, c)) > SOLO_COURT_HALF_MM
            ):
                return None
            rad = math.radians(angle)
            u = (math.cos(rad), math.sin(rad))
            normal = (-u[1], u[0])
            gmap[n] = (c, u, normal)
            for s in (-1.0, 1.0):
                posts.append((c[0] + s * SOLO_POST_HALF_SPAN_MM * u[0], c[1] + s * SOLO_POST_HALF_SPAN_MM * u[1]))
        if set(gmap) != {1, 2, 3}:
            return None
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return None

    def in_bounds(p: Tuple[float, float], limit: float) -> bool:
        return max(map(abs, p)) <= limit

    def segment_ok(a: Tuple[float, float], end: Tuple[float, float], allow_pole: bool = False) -> bool:
        dist = math.dist(a, end)
        if not 5.0 <= dist <= max_range / max(0.5, min(2.0, friction)):
            return False
        if not in_bounds(a, 221.0) or not in_bounds(end, 221.0):
            return False
        if any(point_to_segment_distance(p[0], p[1], a[0], a[1], end[0], end[1]) <= SOLO_POST_CLEAR_MM for p in posts):
            return False
        if not allow_pole and point_to_segment_distance(pole[0], pole[1], a[0], a[1], end[0], end[1]) <= 21.0:
            return False
        if extra_obstacles:
            if not check_line_of_sight({"x": a[0], "y": a[1]}, {"x": end[0], "y": end[1]}, extra_obstacles, clearance_mm=12.0):
                return False
        return True

    def parking_ok(p: Tuple[float, float]) -> bool:
        if not in_bounds(p, SOLO_PARK_LIMIT_MM) or math.dist(p, pole) < 38.0:
            return False
        for c, u, n in gmap.values():
            v = _solo_sub(p, c)
            if abs(_solo_dot(v, u)) < 42.0 and abs(_solo_dot(v, n)) < 36.0:
                return False
        if plants and not check_arena_plants_clearance(p[0], p[1], plants)[0]:
            return False
        if opponent_ball is not None:
            try:
                ox, oy = _extract_xy(opponent_ball)
                if math.dist(p, (ox, oy)) < 24.0:
                    return False
            except (TypeError, ValueError):
                pass
        return True

    def result(end: Tuple[float, float], strategy: str, reason: str) -> Dict[str, Any]:
        return {
            "target": {"x": round(end[0], 2), "y": round(end[1], 2)},
            "strategy": strategy,
            "reason": reason,
            "start_xy": [round(b[0], 2), round(b[1], 2)],
            "end_xy": [round(end[0], 2), round(end[1], 2)],
            "preview_only": True,
        }

    if target_gate_num == 4:
        d = math.dist(b, pole)
        if d <= 24.0:
            return None
        end = (pole[0] + 19.0 * (b[0] - pole[0]) / d, pole[1] + 19.0 * (b[1] - pole[1]) / d)
        if segment_ok(b, end, allow_pole=True):
            return result(end, "PASS_GATE", "goal_pole_preview")
        # 직선 경로가 막힌 경우 2-hop 골스틱 우회 경유지 탐색
        options = []
        for gx in range(-180, 181, 20):
            for gy in range(-180, 181, 20):
                p = (float(gx), float(gy))
                if not parking_ok(p) or not segment_ok(b, p):
                    continue
                dp = math.dist(p, pole)
                if dp <= 24.0:
                    continue
                pole_near = (pole[0] + 19.0 * (p[0] - pole[0]) / dp, pole[1] + 19.0 * (p[1] - pole[1]) / dp)
                if segment_ok(p, pole_near, allow_pole=True):
                    options.append((math.dist(b, p) + math.dist(p, pole_near), p))
        if options:
            _, best_p = min(options, key=lambda item: item[0])
            return result(best_p, "DEFENSIVE_POSITIONING", "prepare_goal_entry")
        return None

    if target_gate_num not in gmap:
        return None
    c, u, n = gmap[target_gate_num]

    def crossing(start: Tuple[float, float]) -> Optional[Tuple[float, float]]:
        rel = _solo_sub(start, c)
        tang, norm = _solo_dot(rel, u), _solo_dot(rel, n)
        if abs(norm) < 12.0 or abs(tang) / abs(norm) > math.tan(math.radians(SOLO_MAX_ENTRY_DEG)):
            return None
        scale = SOLO_EXIT_NORMAL_MM / abs(norm)
        end = (c[0] - rel[0] * scale, c[1] - rel[1] * scale)
        if parking_ok(end) and segment_ok(start, end):
            return end
        return None

    end = crossing(b)
    if end is not None:
        return result(end, "PASS_GATE", "direct_gate_crossing")

    norm = _solo_dot(_solo_sub(b, c), n)
    side = 1.0 if norm >= 0.0 else -1.0
    candidates = []
    for s in (side, -side):
        for offset in (45.0, 60.0, 80.0, 100.0):
            for lateral in (0.0, -12.0, 12.0, -24.0, 24.0, -36.0, 36.0):
                p = (c[0] + s * offset * n[0] + lateral * u[0], c[1] + s * offset * n[1] + lateral * u[1])
                if not parking_ok(p) or not segment_ok(b, p):
                    continue
                next_end = crossing(p)
                if next_end is not None:
                    candidates.append((math.dist(b, p) + math.dist(p, next_end), p))
        if candidates:
            break
    if candidates:
        _, best_end = min(candidates, key=lambda item: item[0])
        return result(best_end, "DEFENSIVE_POSITIONING", "prepare_gate_entry")

    # 식물/암초 장애물로 게이트 진입 후보까지도 직선 경로가 막혔을 때 우회 지점 탐색
    if extra_obstacles:
        gate_target = {"x": c[0], "y": c[1]}
        detour_obs = list(extra_obstacles) + [{"x": pole[0], "y": pole[1], "radius_mm": 26.0}]
        for clr in (30.0, 22.0, 14.0):
            detour = find_detour_target(
                {"x": b[0], "y": b[1]},
                gate_target,
                detour_obs,
                clearance_mm=clr,
                arena_limit_mm=SOLO_PARK_LIMIT_MM,
            )
            if detour is not None:
                dp = (float(detour["x"]), float(detour["y"]))
                if parking_ok(dp) and segment_ok(b, dp):
                    return result(dp, "DEFENSIVE_POSITIONING", "detour_plant_obstacle")
    return None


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
