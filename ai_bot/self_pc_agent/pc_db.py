"""Existing DB node plus PC-only records, isolated from actual games."""
import os
import rclpy
from gateball_core.game_db_node import GameDbSyncNode,utc_now
from pc_records import decision

class PCDB(GameDbSyncNode):
    def _process_event(self,db,payload):
        if db.db_name!='gateball_pc_test':raise RuntimeError('PC DB isolation required')
        gid=str(payload.get('game_id',''))
        if not gid.startswith('pc_') or payload.get('pc_simulation') is not True:return
        if payload.get('type')=='PC_PLAN':
            try: doc=decision(gid,payload['turn_number'],payload['plan'])
            except (KeyError,TypeError,ValueError):return
            self._ensure_game_document(db,gid,game_mode='AI_SOLO',player_id='bot_m0609')
            db.save_ai_decision(doc)
        elif payload.get('type')=='PC_RESULT':
            try:
                r=payload['result'];turn=r['turn'];start=r['start_stage'];end=r['stage'];gain=r['gain']
                if type(turn) is not int or turn<1 or not 1<=start<=end<=5 or gain!=sum(1 if n<4 else 2 for n in range(start,end)):return
                tid=f'turn_{turn:03d}';now=utc_now()
                self._ensure_game_document(db,gid,game_mode='AI_SOLO',player_id='bot_m0609')
                db.games.update_one({'_id':gid,'turns.turn_id':{'$ne':tid}},{'$push':{'turns':{'turn_id':tid,'turn_number':turn,'player_id':'bot_m0609','started_at':now,'ended_at':now,'shot_input':{'source':'PC_SIMULATION'},'outcome':'PC_SIMULATION','score_delta':gain,'pc_result':r}}})
                for n in range(start,end):
                    db.save_score_event({'_id':f'{gid}:{tid}:gate:{n}','game_id':gid,'turn_id':tid,'ball_id':'b_white','player_id':'bot_m0609','timestamp':now,'event_type':'GATE_PASS' if n<4 else 'GOAL_POLE','target_gate':n,'score_delta':1 if n<4 else 2,'judgement_reason':'PC_SIMULATION','bonus_turn_awarded':False})
            except (KeyError,TypeError,ValueError):return
        super()._process_event(db,payload)

if __name__=='__main__':
    if os.environ.get('MONGO_DB_NAME')!='gateball_pc_test' or os.environ.get('ROS_DOMAIN_ID')!='60':raise SystemExit('PC only')
    rclpy.init(); node=PCDB()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.shutdown(); node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
