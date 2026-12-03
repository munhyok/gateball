"""Pure functions from the existing AI_SOLO modules; virtual-only parking boundary differs."""
import math
from typing import Any, Dict, Tuple


SOLO_COURT_HALF_MM = 225.0

SOLO_BALL_R_MM = 4.0

SOLO_POST_HALF_SPAN_MM = 16.0

SOLO_POST_CLEAR_MM = 10.0

SOLO_MAX_ENTRY_DEG = 55.0

SOLO_EXIT_NORMAL_MM = 40.0

SOLO_PARK_LIMIT_MM = SOLO_COURT_HALF_MM - SOLO_BALL_R_MM  # ball in bounds, no wall clearance

def _solo_xy(obj):
    coords = obj.get('base_coords', obj)
    p = (float(coords['x']), float(coords['y']))
    if not all(math.isfinite(v) for v in p):
        raise ValueError('nonfinite coordinates')
    return p

def _solo_dot(a, b):
    return a[0]*b[0] + a[1]*b[1]

def _solo_sub(a, b):
    return a[0]-b[0], a[1]-b[1]

def _solo_segment_distance(a, b, p):
    v = _solo_sub(b, a)
    vv = _solo_dot(v, v)
    t = min(1., max(0., _solo_dot(_solo_sub(p,a),v)/vv)) if vv > 1e-9 else 0.
    return math.dist(p, (a[0]+t*v[0], a[1]+t*v[1]))

def _solo_geometry(robot_ball, gates, target_gate_num, goal_pole, max_range, friction):
    """Plan a flat 2D ball-center segment; never certifies robot reach or collisions."""
    try:
        b = _solo_xy(robot_ball)
        pole = _solo_xy(goal_pole)
        if not all(abs(x) <= SOLO_COURT_HALF_MM for x in pole):
            return None
        if max(abs(x) for x in b) > SOLO_COURT_HALF_MM-SOLO_BALL_R_MM:
            return None
        if not (math.isfinite(max_range) and max_range > 0 and math.isfinite(friction) and friction > 0):
            return None
        gmap = {}
        posts = []
        for gate in gates:
            n = int(gate['gate_number']); c = _solo_xy(gate)
            angle = float(gate['angle_deg'])
            if n in gmap or not math.isfinite(angle) or max(map(abs,c)) > SOLO_COURT_HALF_MM:
                return None
            rad = math.radians(angle)
            u = (math.cos(rad), math.sin(rad)); normal = (-u[1],u[0])
            gmap[n] = (c,u,normal)
            for s in (-1,1):
                posts.append((c[0]+s*SOLO_POST_HALF_SPAN_MM*u[0], c[1]+s*SOLO_POST_HALF_SPAN_MM*u[1]))
        if set(gmap) != {1,2,3}:
            return None
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return None

    def in_bounds(p, limit):
        return max(map(abs,p)) <= limit

    def segment_ok(a, end, allow_pole=False):
        dist = math.dist(a,end)
        if not 5.0 <= dist <= max_range/max(.5,min(2.,friction)):
            return False
        if not in_bounds(a,221.) or not in_bounds(end,221.):
            return False
        if any(_solo_segment_distance(a,end,p) <= SOLO_POST_CLEAR_MM for p in posts):
            return False
        return allow_pole or _solo_segment_distance(a,end,pole) > 21.0

    def parking_ok(p):
        if not in_bounds(p,SOLO_PARK_LIMIT_MM) or math.dist(p,pole) < 38.:
            return False
        for c,u,n in gmap.values():
            v = _solo_sub(p,c)
            # Match the existing GUI gate hazard region; extra margin at endpoints.
            if abs(_solo_dot(v,u)) < 42. and abs(_solo_dot(v,n)) < 36.:
                return False
        return True

    def result(end,strategy,reason):
        return {'target': {'x':end[0],'y':end[1]},'strategy':strategy,'reason':reason,
                'start_xy':list(b),'end_xy':list(end), 'preview_only':True,
                'pole_source':'DB snapshot; may be default center',
                'unverified':['robot_reach','mallet_swept_volume','terrain','unreported_obstacles','physical_power']}

    if target_gate_num == 4:
        # GUI scores contact within 20 mm of pole center. Preview the near-side point;
        # the DB pole coordinate is NOT a verified live observation.
        d = math.dist(b,pole)
        if d <= 24.:
            return None
        end = (pole[0]+19.*(b[0]-pole[0])/d,pole[1]+19.*(b[1]-pole[1])/d)
        if segment_ok(b,end,allow_pole=True):
            return result(end,'PASS_GATE','goal_pole_preview')
        return None
    if target_gate_num not in gmap:
        return None
    c,u,n = gmap[target_gate_num]

    def crossing(start):
        rel = _solo_sub(start,c)
        tang, norm = _solo_dot(rel,u), _solo_dot(rel,n)
        if abs(norm) < 12. or abs(tang)/abs(norm) > math.tan(math.radians(SOLO_MAX_ENTRY_DEG)):
            return None
        # Extend the line through gate center to clear its opposite side.
        scale = SOLO_EXIT_NORMAL_MM/abs(norm)
        end = (c[0]-rel[0]*scale,c[1]-rel[1]*scale)
        if parking_ok(end) and segment_ok(start,end):
            return end
        return None

    end = crossing(b)
    if end is not None:
        return result(end,'PASS_GATE','direct_gate_crossing')

    # Reposition on the current side, then a clear crossing can be planned next turn.
    # No chained physical commands; next turn must use a fresh scan.
    norm = _solo_dot(_solo_sub(b,c),n)
    if abs(norm) < 1e-6:
        return None
    side = 1. if norm > 0. else -1.
    candidates=[]
    for offset in (45.,60.,80.):
        for lateral in (0.,-12.,12.,-24.,24.):
            p = (c[0]+side*offset*n[0]+lateral*u[0], c[1]+side*offset*n[1]+lateral*u[1])
            if not parking_ok(p) or not segment_ok(b,p):
                continue
            next_end = crossing(p)
            if next_end is not None:
                candidates.append((math.dist(b,p)+math.dist(p,next_end),p))
    if not candidates:
        return None
    _,end = min(candidates,key=lambda item:item[0])
    return result(end,'DEFENSIVE_POSITIONING','prepare_gate_entry')

def _extract_xy(pos: Dict[str, Any]) -> Tuple[float, float]:
    """{x, y} 또는 {base_coords: {x, y}} 형태의 좌표 딕셔너리에서 (x, y)를 추출합니다."""
    if "base_coords" in pos and isinstance(pos["base_coords"], dict):
        coords = pos["base_coords"]
    else:
        coords = pos
    return float(coords.get("x", 0.0)), float(coords.get("y", 0.0))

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
