"""Read-only, hardware-free commentary based on actual simulator events."""
import math
from collections import deque
from sim_engine import path_safe

REASONS = {
    'direct_gate_crossing': '목표 게이트를 통과하여 득점을 노립니다.',
    'prepare_gate_entry': '직접 통과가 어려워 다음 타격을 위한 진입 위치를 조정합니다.',
    'goal_pole_preview': '골스틱에 닿도록 타격합니다.',
    'prepare_goal_entry': '골스틱으로 향하는 직선 경로가 막혀 우회 위치를 먼저 노립니다.',
}
PHASES = {'AIMING':'조준', 'SWINGING':'스윙', 'POST_SWING_WAIT':'스윙 후 대기',
          'BALL_ROLLING':'공 이동', 'GAME_CLEAR':'완주', 'SIM_BLOCKED':'중단'}

def xy(p):
    return f'({float(p[0]):.2f}, {float(p[1]):.2f}) mm'

def target(stage):
    return f'{stage}번 게이트' if stage in (1,2,3) else '골스틱' if stage==4 else '완주'

def panel_geometry(w,h,coord_bottom,bar_bottom,minimap_y,minimap_right,
                   debug_size=None,debug_minimized=False):
    # Keep chat unchanged. Anchor debug to the left, reserve room for the game,
    # and clamp its visible dimensions without discarding the user's preference.
    width=min(330,max(220,int(w*.28)))
    top=max(54,coord_bottom+10,bar_bottom+10)
    right=min(w-12,minimap_right)
    chat_h=min(355,minimap_y-top-8)
    chat=(right-width,top,width,chat_h) if chat_h>=132 and right>=width+12 else None
    max_w=(chat[0] if chat else w-12)-12-48
    max_h=h-top-38
    min_h=42 if debug_minimized else 132
    if max_w<220 or max_h<min_h:
        return chat,None
    requested_w,requested_h=debug_size if debug_size is not None else (width,425)
    dw=min(max_w,max(220,int(requested_w)))
    dh=42 if debug_minimized else min(max_h,max(132,int(requested_h)))
    return chat,(12,top,dw,dh)

class Journal:
    def __init__(self): self.reset()
    def reset(self):
        self.chat=deque(maxlen=200); self.debug=deque(maxlen=300)
        self.latest=None; self.last_result=None; self.phase='AIMING'; self.score=0; self.strokes=0
        self.block_reason=None
        self.chat.append('로키 | 가상 경기를 시작합니다. 현재 전략과 각도, 파워, 결과를 안내합니다.')
        self.debug.append('[INIT] PC ONLY | 평면 마찰계수 1.0 | 벽 여유 0mm / 공 경계 유지 | 실제 로봇/카메라/ROS/API 미사용')
    def planned(self,turn,ball,gates,pole,shot):
        s=dict(shot); s['start']=tuple(ball); s['end']=tuple(shot['end']); s['turn']=turn
        s['safe']=path_safe(ball,s['end'],gates,pole,s['reason']=='goal_pole_preview')
        self.latest=s; self.phase='AIMING'
        self.chat.append(f'로키 | {turn}타 · {target(s["stage"])}\n{REASONS.get(s["reason"],s["reason"])}\n각도 {s["angle"]:.2f}° / 파워 {s["power"]:.1f}% / 목표 거리 {s["distance"]:.2f} mm')
        self.debug.append(f'[PLAN] turn={turn} stage={s["stage"]} reason={s["reason"]}\nstart={xy(ball)}\nangle={s["angle"]:.2f}° power={s["power"]:.1f}%\nrequested={s["distance"]:.2f} mm\nmodel_end={xy(s["end"])}\nmodel_range={math.dist(ball,s["end"]):.2f} mm\ngeometry_check={"PASS" if s["safe"] else "FAIL"} (가상 모델)')
    def transition(self,phase,turn,strokes):
        self.phase=phase; self.strokes=strokes
        self.debug.append(f'[PHASE] turn={turn} strokes={strokes} {phase}')
    def settled(self,turn,start,end,old_score,score,stage,strokes):
        gain=score-old_score; self.score=score; self.strokes=strokes
        error=math.dist(end,self.latest['end']) if self.latest and self.latest['turn']==turn else None
        self.last_result=dict(turn=turn,start=tuple(start),end=tuple(end),gain=gain,score=score,stage=stage,error=error)
        result=f'{gain}점 획득' if gain>0 else '득점 없음 (위치 조정 또는 미득점)'
        if gain>0:
            before=self.latest['stage'] if self.latest and self.latest['turn']==turn else None
            if before is not None:
                passed=[f'{n}번 게이트 통과' if n<4 else '골스틱 명중' for n in range(before,min(stage,5))]
                if passed: result+=' · '+', '.join(passed)
        self.chat.append(f'로키 | {turn}타 결과: {result}. 현재 {score}/5점. 다음 목표: {target(stage)}. 공 정지 좌표 {xy(end)}.')
        self.debug.append(f'[RESULT] turn={turn} end={xy(end)}\ntravel={math.dist(start,end):.2f} mm\nmodel_end_error={f"{error:.3f} mm" if error is not None else "N/A"} (시뮬레이션 내부 비교)\nscore={old_score}->{score} next_stage={stage}')
    def finish(self,strokes):
        self.phase='GAME_CLEAR'; self.strokes=strokes
        self.chat.append(f'로키 | 5점 완주했습니다! 총 {strokes}타입니다.')
        self.debug.append(f'[CLEAR] score=5/5 strokes={strokes}')
    def blocked(self,reason):
        if self.phase=='SIM_BLOCKED' and self.block_reason==reason: return
        self.phase='SIM_BLOCKED'; self.block_reason=reason
        self.chat.append(f'로키 | 경기 중단: {reason}')
        self.debug.append(f'[ERROR] {reason}')
    def answer(self,text):
        text=text.strip()[:500]
        if not text: return
        self.chat.append('나 | '+text)
        q=text.lower(); s=self.latest; r=self.last_result
        if any(x in q for x in ('결과','지난','직전','방금','오차','성공','실패')):
            a=(f'{r["turn"]}타 결과: {r["gain"]}점 획득, 누적 {r["score"]}/5점, 정지 좌표 {xy(r["end"])}.' if r else '아직 완료된 타격이 없습니다.')
            if r and '오차' in q: a+=f' 가상 계산 종점과 비교한 오차는 {r["error"]:.3f} mm입니다.' if r['error'] is not None else ' 비교 데이터가 없습니다.'
        elif any(x in q for x in ('점수','몇 점','몇점','몇 타','몇타','타수','완주','상태')):
            a=f'현재 {self.score}/5점, {self.strokes}타, 상태: {PHASES.get(self.phase,self.phase)}.'
            if self.block_reason: a+=' 중단 이유: '+self.block_reason
        elif any(x in q for x in ('전략','왜','이유','방향','각도','파워','세기','거리','목표','좌표','어떻게','장애물','경로','칠','치','계산')):
            a=(f'{s["turn"]}타 계획: {target(s["stage"])}. {REASONS.get(s["reason"],s["reason"])} 각도 {s["angle"]:.2f}°, 파워 {s["power"]:.1f}%, 목표 거리 {s["distance"]:.2f} mm, 예상 종점 {xy(s["end"])}.' if s else '아직 계산된 계획이 없습니다.')
            if self.phase in ('GAME_CLEAR','SIM_BLOCKED'): a='마지막 계산 기록입니다. '+a
        else: a='PC 시뮬레이션에서는 저장된 전략, 이유, 각도, 파워, 점수, 직전 결과를 질문할 수 있습니다. 자유 대화용 GPT는 연결하지 않았습니다.'
        self.chat.append('로키 | '+a)
