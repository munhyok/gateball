"""Execute the existing GUI scoring function and virtual timer without Qt/ROS."""
import argparse, ast, math, pathlib, sys, unittest, types
import numpy as np
from sim_engine import *
from sim_journal import Journal
HERE=pathlib.Path(__file__).resolve().parent
parser=argparse.ArgumentParser(); parser.add_argument('--root',type=pathlib.Path,default=pathlib.Path.home()/'gateball'); args=parser.parse_args(); ROOT=args.root

def methods(path, names, ns):
    tree=ast.parse(path.read_text(encoding='utf-8'))
    selected=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in names]
    assert set(n.name for n in selected)==set(names) and len(selected)==len(names)
    module=ast.Module(body=selected,type_ignores=[])
    exec(compile(module,str(path),'exec'),ns)
    return {n:ns[n] for n in names}

rules=ROOT/'gameqt/pys/turn_rules_mixin.py'
ns={'np':np}
score=methods(rules,{'_check_gateball_segment'},ns)['_check_gateball_segment']
class Board:
    _check_gateball_segment=score
    def __init__(self):
        self.ai_score=0; self.ai_target_stage=1; self.locked_gates_pose_mm=dict(DEFAULT_GATES); self.locked_pole_xy_mm=DEFAULT_POLE
        self.pole_hit_radius_mm=16.; self.next_target_stage=1; self.score=0
    def _is_ai_turn(self): return True
    def _update_rule_board_ui(self): pass
    def _update_target_highlight_ring(self,**kw): pass

class Tests(unittest.TestCase):
    def test_default_full_game(self):
        b=Board(); ball=DEFAULT_BALL; history=[]
        while b.ai_target_stage<=4 and len(history)<MAX_TURNS:
            old=b.ai_target_stage
            shot=plan_shot(ball,b.locked_gates_pose_mm,old,b.locked_pole_xy_mm); self.assertIsNotNone(shot)
            self.assertEqual(shot['end'],simulated_end(ball,shot['angle'],shot['power']))
            b._check_gateball_segment(ball,shot['end']); ball=shot['end']; history.append((shot['reason'],b.ai_score))
        self.assertEqual(b.ai_score,5); self.assertEqual(b.ai_target_stage,5)
        self.assertEqual(history,[('direct_gate_crossing',1),('direct_gate_crossing',2),('prepare_gate_entry',2),('direct_gate_crossing',3),('prepare_goal_entry',3),('goal_pole_preview',5)])
        print('HEADLESS MATCH:',history,flush=True)
    def test_gate_post_collision(self): self.assertFalse(path_safe((-74,-30),(-74,70),DEFAULT_GATES,DEFAULT_POLE))
    def test_out_of_bounds(self): self.assertFalse(path_safe((150,150),(250,150),DEFAULT_GATES,DEFAULT_POLE))
    def test_edge_parking_no_wall(self):
        self.assertTrue(parking((218.,180.),DEFAULT_GATES,DEFAULT_POLE))
        self.assertFalse(parking((222.,180.),DEFAULT_GATES,DEFAULT_POLE))
    def test_edge_gate_crossing(self):
        gates={1:(0.,175.,0.),2:(-120.,0.,0.),3:(120.,0.,0.)}
        shot=plan_shot((0.,130.),gates,1,DEFAULT_POLE)
        self.assertIsNotNone(shot)
        self.assertEqual(shot['reason'],'direct_gate_crossing')
        self.assertGreater(shot['end'][1],199.)
        self.assertLessEqual(shot['end'][1],221.)
    def test_wall_free_keeps_obstacles(self):
        self.assertFalse(parking((0.,10.),DEFAULT_GATES,DEFAULT_POLE))
        self.assertFalse(parking((-90.,20.),DEFAULT_GATES,DEFAULT_POLE))
        self.assertTrue(path_safe((201.,150.),(220.,150.),DEFAULT_GATES,DEFAULT_POLE))
    def test_pole_obstruction(self): self.assertFalse(path_safe((-50,0),(50,0),DEFAULT_GATES,DEFAULT_POLE))
    def test_wrong_stage(self): self.assertIsNone(plan_shot(DEFAULT_BALL,DEFAULT_GATES,5,DEFAULT_POLE))
    def test_missing_gate(self): self.assertIsNone(plan_shot(DEFAULT_BALL,{1:DEFAULT_GATES[1]},1,DEFAULT_POLE))
    def test_invalid_power(self):
        for p in (0,15,101,float('nan')):
            with self.assertRaises(ValueError): simulated_end(DEFAULT_BALL,0,p)
    def test_score_not_assigned_by_plan(self):
        b=Board(); b._check_gateball_segment((-120,-120),(-110,-100)); self.assertEqual(b.ai_score,0)
    def test_goal_not_before_gates(self):
        b=Board(); b._check_gateball_segment((0,-50),(0,0)); self.assertEqual(b.ai_score,0)
    def test_goal_detour(self):
        shot=plan_shot((155.,-51.3),DEFAULT_GATES,4,DEFAULT_POLE)
        self.assertEqual(shot['reason'],'prepare_goal_entry'); self.assertGreater(math.dist(shot['end'],DEFAULT_POLE),38)
    def test_source_planner_matches(self):
        from install import check_sources
        check_sources(ROOT)
    def test_virtual_no_ros_calls(self):
        tree=ast.parse((HERE/'virtual_game.py').read_text()); calls={n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertFalse(calls & {'create_node','create_publisher','create_subscription','publish','VideoCapture','init_ros','plan_and_strike'})
    def test_timer_executes_whole_game(self):
        cfg=types.SimpleNamespace(ROLL_EASE_POWER=2.4,ROLL_BASE_SEC=.75,ROLL_DIST_DIVISOR=150.,ROLL_MIN_SEC=.9,ROLL_MAX_SEC=2.3)
        v=methods(HERE/'virtual_game.py',{'_sim_tick','_record_result','_record_clear','_record_phase'},{'np':np,'cfg':cfg,'MAX_TURNS':MAX_TURNS})
        r=methods(rules,{'_trigger_player_shot','_enter_phase_ball_rolling','_sample_roll_path','_init_live_trajectory'},{'np':np,'cfg':cfg})
        class Widget:
            def __getattr__(self,n): return lambda *a,**k:None
        class Rig(Widget):
            def step_animation(self,**kw): return True
        class Fake(Board):
            _sim_tick=v['_sim_tick']; _record_result=v['_record_result']; _record_clear=v['_record_clear']; _record_phase=v['_record_phase']; _trigger_player_shot=r['_trigger_player_shot']; _enter_phase_ball_rolling=r['_enter_phase_ball_rolling']; _sample_roll_path=r['_sample_roll_path']; _init_live_trajectory=r['_init_live_trajectory']
            def __init__(self):
                super().__init__(); self._journal=Journal(); self.turn_number=1; self.ai_stroke_count=0; self.locked_ball_xy_mm=DEFAULT_BALL; self.ball_spin_deg=0.; self.ball_radius=4.; self._held_actions=set(); self._swing_phase=0.; self.papa_swing_duration=.62; self.post_swing_delay_s=.5
                self.player_rig=Rig(); self.play_plotter=Widget(); self.lbl_top_banner=Widget(); self.loading_overlay=Widget(); self._enter_phase_aiming()
            def __getattr__(self,n):
                if n in ('_on_player_shot_fired','_on_ball_settled_for_ros','_on_gate_progressed','_on_phase_changed'): raise AttributeError(n)
                return lambda *a,**kw:None
            def _enter_phase_aiming(self):
                self._shot=plan_shot(self.locked_ball_xy_mm,DEFAULT_GATES,self.ai_target_stage,DEFAULT_POLE); self.assert_plan(); self._journal.planned(self.turn_number,self.locked_ball_xy_mm,DEFAULT_GATES,DEFAULT_POLE,self._shot); self.aim_yaw_deg=self._shot['angle']; self._aim_elapsed=0.; self.turn_phase='AIMING'
            def assert_plan(self): assert self._shot
            def _stop_sim(self,reason): raise AssertionError(reason)
        f=Fake()
        for _ in range(2000):
            f._sim_tick(.04)
            if f.turn_phase=='GAME_CLEAR': break
        self.assertEqual(f.turn_phase,'GAME_CLEAR'); self.assertEqual(f.ai_score,5); self.assertEqual(f.ai_stroke_count,6)
        self.assertEqual(f._journal.score,5); self.assertEqual(f._journal.phase,'GAME_CLEAR'); self.assertEqual(sum(x.startswith('[RESULT]') for x in f._journal.debug),6); self.assertEqual(sum(x.startswith('[PLAN]') for x in f._journal.debug),6)

if __name__=='__main__': unittest.main(argv=[sys.argv[0]],verbosity=2)
