"""Virtual-only event records; never produce robot commands."""
import math

def decision(gid, turn, plan):
    if not isinstance(gid,str) or not gid.startswith('pc_') or type(turn) is not int or turn<1: raise ValueError('PC identity')
    for k in ('angle','power','distance'):
        if type(plan[k]) not in (float,int) or not math.isfinite(plan[k]):raise ValueError(k)
    if not -360<=plan['angle']<=360 or not 0<=plan['power']<=100 or plan['distance']<0:raise ValueError('shot range')
    for k in ('start','end'):
        if len(plan[k])!=2 or any(type(v) not in (float,int) or not math.isfinite(v) or abs(v)>225 for v in plan[k]):raise ValueError(k)
    if plan['stage'] not in (1,2,3,4) or plan['reason'] not in ('direct_gate_crossing','prepare_gate_entry','goal_pole_preview','prepare_goal_entry'):raise ValueError('reason/stage')
    return {'_id':f'{gid}:pc:{turn}','game_id':gid,'turn_number':turn,'player_id':'bot_m0609','data_kind':'PC_SIMULATION', 'board_context':{'target_gate_num':plan['stage']},'llm_output':{'model':'local_geometry','strategy':plan['reason']},'calculated_action':{'aim_deg':plan['angle'],'power_percent':plan['power'],'predicted_travel_dist_mm':plan['distance'],'is_reach_valid':None,'geometry_preview':{'preview_only':True,'strategy':plan['reason'],'reason':plan['reason'],'start_xy':list(plan['start']),'end_xy':list(plan['end'])}}}
