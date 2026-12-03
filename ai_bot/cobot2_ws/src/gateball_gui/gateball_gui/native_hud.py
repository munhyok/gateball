"""Read-only integrated GUI HUD. No robot control, no score mutation."""
import time, json, os
from pathlib import Path
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QFrame,QLabel,QPushButton,QPlainTextEdit,QVBoxLayout,QHBoxLayout,QLayout,QSizePolicy,QMessageBox
from gateball_gui.hud_logic import plan_message,map_data

class Grip(QLabel):
    def __init__(self,panel):
        super().__init__('◢',panel); self.panel=panel; self.start=None; self.setFixedSize(22,18); self.setCursor(Qt.SizeFDiagCursor)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.start=(e.globalPos(),self.panel.width(),self.panel.height()); self.panel.owner._held_actions.clear(); e.accept()
    def mouseMoveEvent(self,e):
        if self.start and e.buttons()&Qt.LeftButton:
            p,w,h=self.start; d=e.globalPos()-p; self.panel.wanted=(max(220,w+d.x()),max(132,h+d.y())); self.panel.reposition(); e.accept()
    def mouseReleaseEvent(self,e): self.start=None; e.accept()
    def hideEvent(self,e): self.start=None; super().hideEvent(e)

class NativeHUD(QFrame):
    def __init__(self,owner):
        super().__init__(owner.play_viewer_wrap); self.owner=owner; self.enabled=False; self.collapsed=False; self.wanted=(320,400); self.key=None; self.seen=None; self.scan=None; self.received=0.; self.last_state=None; self.last_phase=None
        self.setObjectName('nativeDebug'); self.setStyleSheet('QFrame#nativeDebug{background:rgba(12,22,35,205);border:1px solid #71859b;border-radius:9px;} QLabel{color:white;background:transparent;} QPlainTextEdit{color:#e8f1ff;background:rgba(8,16,28,90);border:0;} QPushButton{background:#28597b;color:white;padding:4px;border-radius:4px;}')
        lay=QVBoxLayout(self); lay.setContentsMargins(8,6,8,6); lay.setSizeConstraint(QLayout.SetNoConstraint)
        head=QHBoxLayout(); head.addWidget(QLabel('DEBUG | 경기 상태',self),1); self.toggle=QPushButton('−',self); self.toggle.clicked.connect(self.minimize); head.addWidget(self.toggle); close=QPushButton('닫기',self); close.clicked.connect(lambda:self.set_enabled(False)); head.addWidget(close); lay.addLayout(head)
        self.status=QLabel('',self); self.status.setWordWrap(True); lay.addWidget(self.status)
        self.log=QPlainTextEdit(self); self.log.setReadOnly(True); self.log.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored); self.log.document().setMaximumBlockCount(500); lay.addWidget(self.log,1)
        footer=QHBoxLayout(); footer.addStretch(1); self.grip=Grip(self); footer.addWidget(self.grip); lay.addLayout(footer)
        owner.stack.currentChanged.connect(self.reposition); owner.ros_bridge.field_scan_received.connect(self.on_scan); owner.ros_bridge.strategy_preview_received.connect(self.on_plan); owner.rokey_dashboard.chat_message_added.connect(self.on_chat); owner.voice_worker.debug_log.connect(self.append); owner.ros_bridge.ros_error.connect(self.append)
        self.timer=QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(250); self.hide()
    def active(self):return self.owner.stack.currentWidget() is self.owner.play_page
    def append(self,text):self.log.appendPlainText(time.strftime('%H:%M:%S')+' '+str(text)[:1000])
    def on_chat(self,speaker,text):self.append(f'{speaker}: {text}')
    def set_enabled(self,enabled):self.enabled=bool(enabled); self.reposition()
    def minimize(self):
        self.collapsed=not self.collapsed; self.toggle.setText('+' if self.collapsed else '−'); self.status.setVisible(not self.collapsed); self.log.setVisible(not self.collapsed); self.grip.setVisible(not self.collapsed); self.reposition()
    def reposition(self,*_):
        o=self.owner
        if not self.enabled or not self.active():self.hide();return
        v=o.play_viewer_wrap; chat=o.self_chat_overlay
        top=max(60,o.lbl_play_coord.geometry().bottom()+8,o.play_top_right_bar.geometry().bottom()+8)
        if o.play_gesture_section.isVisible():top=max(top,o.play_gesture_section.geometry().bottom()+8)
        right=chat.x()-12 if chat.isVisible() else v.width()-12
        w=min(self.wanted[0],right-12); h=40 if self.collapsed else min(self.wanted[1],v.height()-top-35)
        if w<220 or h<(40 if self.collapsed else 132):self.hide();return
        self.setGeometry(12,top,w,h); self.show(); self.raise_()
        if o.loading_overlay.isVisible():o.loading_overlay.raise_()
    def on_scan(self,scan):
        if scan.get('game_id')==self.owner._current_game_id():self.scan=scan;self.received=time.monotonic()
    def on_plan(self,raw):
        o=self.owner
        p=plan_message(raw,o._self_sync_key(),time.time())
        if p is None or p[0]==self.seen:return
        self.seen=p[0]; o.rokey_dashboard.append_log('AI 계산',p[1])
    def tick(self):
        if not self.active():return
        o=self.owner; gid=o._current_game_id(); ai=o.current_turn_type=='AI_BOT'; stage=o.ai_target_stage if ai else o.next_target_stage; score=o.ai_score if ai else o.score
        key=(gid,int(o.turn_number),str(o.current_turn_type))
        if key!=self.key:
            self.key=key; self.last_state=None; self.last_phase=None
            o.rokey_dashboard.append_log('경기',f'{o.turn_number}턴 · {"AI" if ai else "사용자"} 차례 · 현재 {score}/5점')
        s=(int(o.score),int(o.ai_score),int(o.next_target_stage),int(o.ai_target_stage))
        if s!=self.last_state:
            self.last_state=s; self.append(f'[SCORE] 사용자={s[0]} AI={s[1]} 목표={s[2]}/{s[3]}')
        phase=str(o.turn_phase)
        if phase!=self.last_phase:self.last_phase=phase;self.append('[PHASE] '+phase)
        balls=(self.scan or {}).get('balls',[]) if self.scan and self.scan.get('game_id')==gid and time.monotonic()-self.received<=1.5 else []
        ball=next((b for b in balls if b.get('ball_id')=='b_white' and b.get('in_bounds')),None)
        pos=f'({ball["x"]:.1f}, {ball["y"]:.1f}) mm' if ball else '미검출 / 대기'
        target=f'{stage}번 게이트' if stage in (1,2,3) else '골스틱' if stage==4 else '완주'
        self.status.setText(f'{o.game_mode} · {o.turn_number}턴 · {"AI" if ai else "사용자"} 차례\n공 좌표: {pos}\n점수: {score}/5 · 목표: {target}\n상태: {phase}')
        if o.game_mode=='AI_SOLO':
            coord='공 위치: '+pos
            title=f'AI 차례 · {o.turn_number}턴 · {score}/5점 · {o.ai_stroke_count}타 · {target}'
            if o.lbl_play_coord.text()!=coord or o.lbl_score_title.text()!=title:
                o.lbl_play_coord.setText(coord); o.lbl_score_title.setText(title); o._reposition_play_hud()
        self.reposition()
    def save_map(self):
        o=self.owner
        try:
            if not self.active() or o.game_mode!='AI_SOLO' or o.turn_phase!='AIMING':raise ValueError('AI SOLO 조준 대기에서 저장하세요.')
            # Only the explicitly requested fresh rescan, never a disk fallback or dummy image.
            cam=o.cam2 if o.swap_webcams else o.cam
            sample=getattr(cam,'_fresh_bgr_sample',None)
            if sample is None or not 0<=time.monotonic()-sample[1]<=.5:raise ValueError('CAM1 최신 영상이 없습니다.')
            if not o.get_logical_cam_streams()[1]:raise ValueError("실제 CAM1 영상이 필요합니다.")
            o._rescan_field_from_cameras(scan_gates=True,render_scene=True)
            if set(o._latest_gates_px)!={1,2,3} or o._latest_pole_px is None:raise ValueError('현재 영상에서 게이트 3개와 골스틱을 모두 인식해야 합니다.')
            ball=o._fresh_ai_ball_xy()
            if ball is None:raise ValueError('현재 공 위치를 확인할 수 없습니다.')
            ball,gates,pole=map_data(ball,o.locked_gates_pose_mm,o.locked_pole_xy_mm)
            dest=Path.home()/'gateball/self_virtual_game/recognized_map.json'; tmp=dest.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(kind='CAMERA_MAP_FOR_PC_ONLY',court_mm=450,ball=ball,gates=gates,pole=pole,captured_at=time.time()),allow_nan=False),encoding='utf-8'); os.replace(tmp,dest)
            QMessageBox.information(o,'맵 저장 완료','공·게이트·골스틱 위치를 PC용으로 저장했습니다.\n카메라 모드를 종료하고 PC 모드에서 인식 맵을 선택하세요.\n지형 높이와 나무는 포함하지 않습니다.')
        except Exception as e:QMessageBox.warning(o,'맵 저장 실패',str(e))
