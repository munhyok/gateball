"""The existing virtual game + the real Agent's chat, microphone and TTS path."""
import os,sys,time,uuid
from pathlib import Path
from runner import GUI_MAP,ros_args
ROOT=Path.home()/'gateball'
if os.environ.get('GATEBALL_PC_AGENT')!='1' or os.environ.get('ROS_DOMAIN_ID')!='60':raise SystemExit('PC supervisor required')
import rclpy
# Load native GUI first to preserve Qt plugin handling.
from gateball_gui.main_app import _wire_voice_and_ros
from gateball_gui.ui.dashboard_view import DashboardWidget
from gateball_gui.ui.self_chat_overlay import SelfChatOverlay
from gateball_gui.ros_bridge import RosBridgeThread
from gateball_gui.voice_worker import VoiceWorker
from PyQt5.QtWidgets import QApplication,QDockWidget,QWidget,QMessageBox,QDialog,QPushButton
from PyQt5.QtCore import Qt,QEvent
sys.path.insert(0,str(ROOT/'self_virtual_game'))
from virtual_game import VirtualGame, SettingsDialog

class SilentLocalSpeech:
    # All audio must go through Agent's cancellable TTS; no second speaker process.
    enabled=True
    def __init__(self,owner):self.owner=owner
    def add(self,*_):pass
    def tick(self):pass
    def stop(self):self.owner.ros_bridge.send_agent_command('CANCEL_TTS')

class PCGame(VirtualGame):
    def __init__(self):
        self.pc_gid=None;self._last_pub=0.;self.self_chat_overlay=None
        super().__init__()
        self._speech.stop()
        self.rokey_dock=QDockWidget('ROKEY AI 음성 대시보드',self)
        self.rokey_dashboard=DashboardWidget(self.rokey_dock,compact=True)
        self.rokey_dock.setWidget(self.rokey_dashboard);self.addDockWidget(Qt.RightDockWidgetArea,self.rokey_dock);self.rokey_dock.hide()
        self.ros_bridge=RosBridgeThread(self,depth_callback=None)
        self.voice_worker=VoiceWorker(parent=self)
        _wire_voice_and_ros(self.rokey_dashboard,self.ros_bridge,self.voice_worker)
        self._speech=SilentLocalSpeech(self)
        self.self_chat_overlay=SelfChatOverlay(self)
        self.rokey_dashboard.chat_message_added.connect(self._debug_chat)
        self.voice_worker.debug_log.connect(self._debug_voice)
        self.ros_bridge.ros_error.connect(self._debug_voice)
        self.ros_bridge.start();self.voice_worker.start();self.rokey_dashboard.wakeword_btn.setChecked(True)
        self.setWindowTitle('AI SOLO · PC / 실제 Agent 연결 (로봇·카메라 미사용)')
    def _debug_chat(self,speaker,text):
        self._journal.debug.append(f'[AGENT] {speaker}: {text}');self._hud.refresh()
    def _debug_voice(self,text):
        self._journal.debug.append('[VOICE/ROS] '+str(text));self._hud.refresh()
    def _reposition_play_hud(self):
        super()._reposition_play_hud()
        if getattr(self,'self_chat_overlay',None) is not None:
            self._hud.chat.hide();self.self_chat_overlay.reposition()
    def _journal_refresh(self):
        super()._journal_refresh()
        if getattr(self,'self_chat_overlay',None) is not None:self._hud.chat.hide()
    def eventFilter(self,obj,event):
        panel=getattr(self,'self_chat_overlay',None);dock=getattr(self,'rokey_dock',None)
        if event.type() in (QEvent.KeyPress,QEvent.KeyRelease,QEvent.ShortcutOverride,QEvent.InputMethod,QEvent.Wheel):
            for p in (panel,dock):
                focus=QApplication.focusWidget()
                if p is not None and any(isinstance(w,QWidget) and (w is p or p.isAncestorOf(w)) for w in (obj,focus)):
                    self._held_actions.clear();return False
        return super().eventFilter(obj,event)
    def enter_game_setup_page(self):
        client=self.ros_bridge._ask_client
        if client is None or not client.service_is_ready() or self.ros_bridge._state_pub is None or self.ros_bridge._state_pub.get_subscription_count()<2 or self.ros_bridge._event_pub.get_subscription_count()<2:
            QMessageBox.information(self,'연결 대기','Agent 및 DB 연결이 완료된 후 게임을 선택하세요.');return
        return super().enter_game_setup_page()
    def reset_game_progress(self):
        if self.pc_gid:self._publish_pc('FINISHED' if self.turn_phase=='GAME_CLEAR' else 'ABORTED')
        self.pc_gid='pc_'+uuid.uuid4().hex;self._last_pub=0.
        self.rokey_dashboard.current_game_id=self.pc_gid;self.rokey_dashboard.game_id_input.setText(self.pc_gid)
        self.self_chat_overlay.game_id=self.pc_gid;self.self_chat_overlay.log.clear()
        super().reset_game_progress()
    def _publish_pc(self,status=None):
        if not self.pc_gid:return
        status=status or ('FINISHED' if self.turn_phase=='GAME_CLEAR' else 'ABORTED' if self.turn_phase=='SIM_BLOCKED' else 'PLAYING')
        self.ros_bridge.publish_game_state(self.pc_gid,status,int(self.turn_number),int(self.score),int(self.next_target_stage),'bot_m0609','AI_BOT','AI_SOLO',int(self.ai_score),int(self.ai_target_stage))
        self.ros_bridge.publish_field_scan(self.pc_gid,self.locked_ball_xy_mm,True,self.locked_gates_pose_mm,self.locked_pole_xy_mm,'PC_SIMULATION',0.)
    def _pc_event(self,kind,message,**extra):
        if not self.pc_gid:return
        # Persist events even if commentary muted; empty message is still interpreted by Agent,
        # so mute via a separate explicit event flag handled by PC Agent.
        self.rokey_dashboard.append_log('AI 경기',message)
        self.ros_bridge.publish_game_event(kind,self.pc_gid,'bot_m0609',score_points=extra.pop('score_points',0),message=message,extra={'pc_simulation':True,'speak':self._speech.enabled,**extra})
    def _enter_phase_aiming(self):
        super()._enter_phase_aiming()
        if self.pc_gid and self._shot is not None:
            self._publish_pc();p=dict(self._journal.latest);x,y=self.locked_pole_xy_mm
            self._pc_event('PC_PLAN',self._journal.chat[-1].split('|',1)[-1].strip(),turn_number=int(self.turn_number),plan=p,goal_pole={'x':float(x),'y':float(y)})
    def _record_result(self,old_score):
        super()._record_result(old_score);self._publish_pc('FINISHED' if self.ai_score==5 else 'PLAYING')
        result=dict(self._journal.last_result);result['start_stage']=self._journal.latest['stage']
        self._pc_event('PC_RESULT',self._journal.chat[-1].split('|',1)[-1].strip(),result=result)
    def _record_clear(self):
        super()._record_clear();self._publish_pc('FINISHED')
    def _stop_sim(self,reason):
        super()._stop_sim(reason)
        if self.pc_gid:self._publish_pc('ABORTED');self._pc_event('PC_BLOCKED','가상 경기 중단: '+str(reason))
    def _on_timer(self):
        super()._on_timer()
        if self.pc_gid and not self._is_closing and self.stack.currentWidget() is self.play_page and time.monotonic()-self._last_pub>=.5:
            self._last_pub=time.monotonic();self._publish_pc()
    def _back_to_lobby(self):
        if self.pc_gid:self._publish_pc('FINISHED' if self.turn_phase=='GAME_CLEAR' else 'ABORTED');self.pc_gid=None
        super()._back_to_lobby()
    def open_settings_dialog(self):
        if self._settings_open:return
        self._settings_open=True;self._held_actions.clear()
        try:
            dlg=SettingsDialog(self.res_text,self.music_volume,self);toggled=[False]
            def button(label,fn):
                b=QPushButton(label,dlg)
                def clicked():
                    toggled[0]=True;fn();dlg.accept()
                b.clicked.connect(clicked);dlg.layout().insertWidget(dlg.layout().count()-1,b)
            button('디버깅창 숨기기' if self._hud.debug_enabled else '디버깅창 보기',lambda:self._hud.set_debug(not self._hud.debug_enabled))
            def voice():
                self._speech.enabled=not self._speech.enabled
                if not self._speech.enabled:self._speech.stop()
            button('경기 음성 안내 끄기' if self._speech.enabled else '경기 음성 안내 켜기',voice)
            button('음성 대시보드 열기/닫기',lambda:self.rokey_dock.setVisible(not self.rokey_dock.isVisible()))
            if dlg.exec_()==QDialog.Accepted and not toggled[0]:
                res,w,h,vol=dlg.selected_settings();self.res_text=res;self.apply_window_size(w,h);self.music_volume=vol
        finally:
            self._settings_open=False;self._last_tick=time.monotonic();self._reposition_play_hud()
    def closeEvent(self,event):
        if self.pc_gid:self._publish_pc('FINISHED' if self.turn_phase=='GAME_CLEAR' else 'ABORTED');self.pc_gid=None
        self.voice_worker.stop();self.voice_worker.wait(2500)
        self._speech.stop();super().closeEvent(event)
        self.ros_bridge.stop();self.ros_bridge.wait(2500)

if __name__=='__main__':
    rclpy.init(args=['pc_game',*ros_args(GUI_MAP)])
    app=QApplication(['gateball-pc-agent']);win=PCGame();win.show()
    try:code=app.exec_()
    finally:
        if rclpy.ok():rclpy.shutdown()
    sys.exit(code)
