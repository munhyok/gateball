"""Flat-field virtual-only shot planning and deterministic power-to-distance model."""
import math
from strategy_math import (_solo_geometry, _solo_segment_distance, calculate_aim_and_distance,
                           distance_to_power, SOLO_POST_HALF_SPAN_MM, SOLO_POST_CLEAR_MM, SOLO_PARK_LIMIT_MM)
DEFAULT_GATES = {1: (-90.,20.,0.), 2:(10.,125.,-45.), 3:(115.,-30.,90.)}
DEFAULT_BALL = (-120.,-120.)
DEFAULT_POLE = (0.,0.)
MAX_TURNS = 30
MAX_RANGE = 500.


def xy(p):
    return dict(x=float(p[0]), y=float(p[1]))


def gates_doc(gates):
    return [dict(gate_number=i, x=x, y=y, angle_deg=a) for i,(x,y,a) in sorted(gates.items())]


def posts(gates):
    for x,y,a in gates.values():
        a=math.radians(a)
        for s in (-1,1):
            yield (x+s*SOLO_POST_HALF_SPAN_MM*math.cos(a), y+s*SOLO_POST_HALF_SPAN_MM*math.sin(a))


def path_safe(a,b,gates,pole,allow_pole=False):
    return (all(math.isfinite(v) and abs(v)<=SOLO_PARK_LIMIT_MM for p in (a,b) for v in p)
            and math.dist(a,b)>=4.5 and math.dist(a,b)<=MAX_RANGE+0.01
            and all(_solo_segment_distance(a,b,p)>SOLO_POST_CLEAR_MM for p in posts(gates))
            and (allow_pole or _solo_segment_distance(a,b,pole)>21.))


def parking(p,gates,pole):
    if max(map(abs,p))>SOLO_PARK_LIMIT_MM or math.dist(p,pole)<38: return False
    for x,y,a in gates.values():
        a=math.radians(a); dx=p[0]-x; dy=p[1]-y
        if abs(dx*math.cos(a)+dy*math.sin(a))<42 and abs(-dx*math.sin(a)+dy*math.cos(a))<36:
            return False
    return True


def simulated_end(ball, angle, power):
    if not all(math.isfinite(v) for v in (*ball,angle,power)) or not 15.<power<=100.:
        raise ValueError('invalid shot')
    # Inverse of the existing linear power model; flat surface, friction factor=1.
    distance=(power-15.)/85.*MAX_RANGE
    rad=math.radians(angle)
    return (ball[0]+distance*math.cos(rad),ball[1]+distance*math.sin(rad))


def plan_shot(ball,gates,stage,pole):
    if stage not in (1,2,3,4): return None
    gd=gates_doc(gates)
    def geometry(p): return _solo_geometry(xy(p),gd,stage,xy(pole),MAX_RANGE,1.)
    def convert(plan):
        aim,dist=calculate_aim_and_distance(xy(ball),plan['target'])
        power=distance_to_power(dist,friction_factor=1.,max_range_mm=MAX_RANGE)
        end=simulated_end(ball,aim,power)
        goal=stage==4 and plan['reason']=='goal_pole_preview'
        if not path_safe(ball,end,gates,pole,goal): return None
        if goal and math.dist(end,pole)>20.: return None
        return dict(angle=aim,power=power,distance=dist,end=end,reason=plan['reason'],stage=stage)
    original=geometry(ball)
    if original:
        shot=convert(original)
        if shot: return shot
    # The existing live planner has no pole detour. Add ONLY a virtual-mode
    # waypoint search, using the same planner to verify the next shot.
    if stage!=4: return None
    options=[]
    for x in range(-180,181,20):
        for y in range(-180,181,20):
            p=(float(x),float(y))
            if not parking(p,gates,pole) or not path_safe(ball,p,gates,pole): continue
            plan=dict(target=xy(p),reason='prepare_goal_entry')
            shot=convert(plan)
            if not shot or not parking(shot['end'],gates,pole): continue
            next_plan=geometry(shot['end'])
            if not next_plan: continue
            aim,dist=calculate_aim_and_distance(xy(shot['end']),next_plan['target'])
            end=simulated_end(shot['end'],aim,distance_to_power(dist))
            if math.dist(end,pole)>20. or not path_safe(shot['end'],end,gates,pole,True): continue
            options.append((math.dist(ball,shot['end'])+math.dist(shot['end'],end),shot))
    return min(options,key=lambda p:p[0])[1] if options else None
