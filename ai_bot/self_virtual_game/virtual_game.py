"""Separate offline launcher for the original 3D character game. No ROS nodes."""
import os
import sys
import time
from pathlib import Path
import traceback
from sim_engine import DEFAULT_BALL, DEFAULT_GATES, DEFAULT_POLE, MAX_TURNS, plan_shot

ROOT=Path.home()/'gateball'
sys.path.insert(0,str(ROOT/'gameqt/pys'))
import game
import game_config as cfg
import numpy as np
import pyvista as pv
from PyQt5.QtCore import QTimer, QEvent
from PyQt5.QtWidgets import QApplication, QPushButton, QDialog, QMessageBox, QInputDialog
from camera_dialogs import SettingsDialog
from sim_journal import Journal
from sim_hud import SimulationHUD
from hud_logic import read_map
from pc_speech import Speech  # AI_SOLO_ENTRY_STEP15


class NoCamera:
    latest_bgr=None
    latest_depth=None
    webcam_idx=-1
    def __init__(self,*args,**kwargs): pass
    def poll_ros(self): pass
    def shutdown(self): pass
    def force_rescan(self): pass


class VirtualGame(game.SandGolfGameWindow):
    def __init__(self):
        # Only replace the constructor references inside this process; no physical
        # device or ROS node is started, and no original source is edited.
        self._hud=None
        self._settings_open=False
        self._journal=Journal()
        self._map=(DEFAULT_BALL,dict(DEFAULT_GATES),DEFAULT_POLE)
        self._speech=Speech(ROOT,self._speech_error)
        self._shot=None
        self._aim_elapsed=0.
        self._last_tick=time.monotonic()
        orig=(game.HybridCameraReceiver,game.SecondaryWebcamReceiver)
        game.HybridCameraReceiver=game.SecondaryWebcamReceiver=NoCamera
        try:
            super().__init__()
        finally:
            game.HybridCameraReceiver,game.SecondaryWebcamReceiver=orig
        self.setWindowTitle('AI SOLO — PC 시뮬레이션 (로봇 미연결)')
        for btn in self.play_page.findChildren(QPushButton):
            if '재탐색' in btn.text() or 'CAM' in btn.text(): btn.hide()
        self.btn_minimap_swap.hide()
        self.play_gesture_section.hide()
        self._hud=SimulationHUD(self,self._journal)
        self._reposition_play_hud()
        # Start at the original lobby. No automatic game start.
        self.btn_ai_solo.setText("AI SOLO · PC 경기")

    def _reposition_play_hud(self):
        super()._reposition_play_hud()
        if getattr(self,'_hud',None) is not None: self._hud.reposition()

    def eventFilter(self,obj,event):
        hud=getattr(self,'_hud',None)
        if hud is not None and event.type() in (QEvent.Wheel,QEvent.InputMethod,QEvent.ShortcutOverride,QEvent.KeyPress,QEvent.KeyRelease):
            if hud.owns(obj) or hud.owns(QApplication.focusWidget()):
                self._held_actions.clear()
                return False  # let chat typing and scrolling reach the original widget
        return super().eventFilter(obj,event)

    def open_settings_dialog(self):
        if self._settings_open: return
        self._settings_open=True; self._held_actions.clear()
        try:
            dlg=SettingsDialog(self.res_text,self.music_volume,self)
            button=QPushButton('디버깅창 숨기기' if self._hud.debug_enabled else '디버깅창 보기',dlg)
            def toggle():
                self._hud.set_debug(not self._hud.debug_enabled)
                button.setText('디버깅창 숨기기' if self._hud.debug_enabled else '디버깅창 보기')
                dlg.accept()  # close settings to reveal the panel; no other settings applied
            toggled=[False]
            def toggle_only():
                toggled[0]=True; toggle()
            dlg.layout().insertWidget(dlg.layout().count()-1,button)
            button.clicked.connect(toggle_only)
            voice=QPushButton('음성 안내 끄기' if self._speech.enabled else '음성 안내 켜기',dlg)
            def toggle_voice():
                self._speech.enabled=not self._speech.enabled
                if not self._speech.enabled:self._speech.stop()
                toggled[0]=True; dlg.accept()
            voice.clicked.connect(toggle_voice); dlg.layout().insertWidget(dlg.layout().count()-1,voice)
            if dlg.exec_()==QDialog.Accepted and not toggled[0]:
                res,w,h,vol=dlg.selected_settings()
                self.res_text=res; self.apply_window_size(w,h); self.music_volume=vol
                # PC-only settings are not written to the original game's JSON.
        finally:
            self._settings_open=False; self._last_tick=time.monotonic(); self._reposition_play_hud()

    def _journal_refresh(self):
        if getattr(self,'_hud',None) is not None: self._hud.refresh()
        if self._journal.chat:self._speech.add(self._journal.chat[-1])

    def _speech_error(self,text):
        self._journal.debug.append(text)
        if self._hud is not None:self._hud.refresh()

    def _record_phase(self):
        self._journal.transition(self.turn_phase,self.turn_number,self.ai_stroke_count)
        self._journal_refresh()

    def _record_result(self,old_score):
        self._journal.settled(self.turn_number,self.roll_start_xy_mm,self.roll_end_xy_mm,old_score,self.ai_score,self.ai_target_stage,self.ai_stroke_count)
        self._journal_refresh()

    def _record_clear(self):
        self._journal.finish(self.ai_stroke_count); self._journal_refresh()

    def _play_lobby_intro_animation(self):
        super()._play_lobby_intro_animation()
    def _start_audio_sequence(self): pass
    def _rescan_field_from_cameras(self,*args,**kwargs): return False
    def toggle_minimap_mode(self): self.minimap_mode='topview'
    def _back_to_lobby(self):
        self._speech.stop(); self._shot=None; super()._back_to_lobby(); self._reposition_play_hud()
    def enter_game_setup_page(self):
        if self.game_mode!='AI_SOLO':
            QMessageBox.information(self,'카메라 경기','연습게임과 AI 대결은 기본 실행(카메라 모드)에서 선택하세요. PC 모드는 AI SOLO 전용입니다.')
            return
        saved=ROOT/'self_virtual_game/recognized_map.json'
        options=['기본 가상 맵']+(['카메라에서 저장한 인식 맵'] if saved.is_file() else [])
        choice,ok=QInputDialog.getItem(self,'PC 맵 선택','경기장을 선택하세요 (평지 시뮬레이션)',options,0,False)
        if not ok:return
        try:self._map=read_map(saved) if choice!=options[0] else (DEFAULT_BALL,dict(DEFAULT_GATES),DEFAULT_POLE)
        except Exception as exc:QMessageBox.warning(self,'맵 오류',str(exc));return
        if QMessageBox.question(self,'경기 시작','선택한 맵에서 AI SOLO 경기를 시작할까요?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.enter_game_play_page()
    def enter_game_play_page(self): self.reset_game_progress()
    def closeEvent(self,event):
        self._speech.stop(); super().closeEvent(event)
    def _simulate_manual_ball_move(self): pass

    def reset_game_progress(self):
        if self._is_closing: return
        self._is_transitioning=True
        try:
            self._held_actions.clear()
            self._stop_all_animations()
            self._shot=None
            self._speech.stop(); self._journal.reset(); self._journal_refresh()
            ball,gates,pole=self._map
            self.game_mode='AI_SOLO'; self.current_turn_type='AI_BOT'
            self.turn_number=1; self.ai_target_stage=1; self.ai_score=0; self.ai_stroke_count=0
            self.next_target_stage=1; self.score=0; self.stroke_count=0
            self.locked_ball_xy_mm=self.ball_xy_mm=ball
            self._cur_display_ball_xy=ball
            self.locked_gates_pose_mm=dict(gates); self.gates_pose_mm=dict(gates)
            self.locked_pole_xy_mm=self.goal_pole_xy_mm=pole
            self.gates_locked=True; self.ball_found=True; self.ever_ball_found=True
            self._is_sim_rolling=False; self._active_hazard_info=None
            self._prev_turn_ball_xy_mm=None; self.ball_spin_deg=0.; self.cam_zoom_scale=1.
            self.minimap_mode='topview'
            self.height_grid=np.zeros((self.grid_res,self.grid_res),dtype=np.float32)
            self._terrain_mesh=pv.Plane(center=(0,0,0),direction=(0,0,1),i_size=450,j_size=450,i_resolution=1,j_resolution=1)
            self._terrain_mesh.point_data['RGB']=np.tile(np.array([87,137,75],dtype=np.uint8),(self._terrain_mesh.n_points,1))
            self.terrain_ready=True
            self._init_live_trajectory(ball)
            self._update_rule_board_ui()
            self._play_scene_built=False
            self.stack.setCurrentWidget(self.play_page)
            self._rebuild_play_scene()
            self._enter_phase_aiming()
            self.play_page.setFocus()
            print('SIM START: flat 450mm field, no hardware',flush=True)
        except Exception as exc:
            traceback.print_exc(); self._stop_sim(str(exc))
        finally:
            self._is_transitioning=False; self._last_tick=time.monotonic()

    def _enter_phase_aiming(self):
        self._shot=None; self._aim_elapsed=0.
        super()._enter_phase_aiming()
        self._shot=plan_shot(self.locked_ball_xy_mm,self.locked_gates_pose_mm,self.ai_target_stage,self.locked_pole_xy_mm)
        if self._shot is None: self._stop_sim('유효한 타격 경로 없음'); return
        self._journal.planned(self.turn_number,self.locked_ball_xy_mm,self.locked_gates_pose_mm,self.locked_pole_xy_mm,self._shot)
        self._journal_refresh()
        self.aim_yaw_deg=self._shot['angle']%360.
        self._sync_address_rig_and_guide(); self._apply_striking_perspective_camera()
        reason={'direct_gate_crossing':'게이트 통과','prepare_gate_entry':'게이트 진입 위치 조정','goal_pole_preview':'골스틱 타격','prepare_goal_entry':'골스틱 우회 위치 조정'}[self._shot['reason']]
        self.lbl_top_banner.setText(f'PC AI · {self.turn_number}턴 · {reason}\n각도 {self._shot["angle"]:.2f}° / 파워 {self._shot["power"]:.1f}%')
        self.lbl_top_banner.show(); self._reposition_play_hud(); self.play_plotter.render()
        print(f'SIM PLAN turn={self.turn_number} stage={self.ai_target_stage} ball={self.locked_ball_xy_mm} {self._shot}',flush=True)

    def _trigger_player_shot(self,from_ai=False,from_gesture=False):
        # Only our timer can launch a planned shot. Manual/gesture input is ignored.
        if from_ai is True and self._shot is not None and self.turn_phase=='AIMING':
            super()._trigger_player_shot(from_ai=True,from_gesture=False)
            self._record_phase()

    def _stop_sim(self,reason):
        self.turn_phase='SIM_BLOCKED'; self._shot=None
        self._journal.blocked(reason); self._journal_refresh()
        self._set_play_ctrl_visible(False)
        self.lbl_top_banner.setText('PC AI 중단: '+reason); self.lbl_top_banner.show(); self._reposition_play_hud()
        print('SIM BLOCKED:',reason,flush=True)

    def _on_timer(self):
        if self._is_closing or self._is_transitioning or self._settings_open or self.stack.currentWidget() is not self.play_page: return
        now=time.monotonic(); dt=max(0.001,min(0.1,now-self._last_tick)); self._last_tick=now
        try:
            self._speech.tick()
            self._sim_tick(dt)
            self._update_play_minimap_ui(None,None)
        except Exception as exc:
            traceback.print_exc(); self._stop_sim(str(exc))

    def _sim_tick(self,dt):
        self._swing_phase+=dt
        if self.turn_phase=='AIMING':
            self._aim_elapsed+=dt
            self.player_rig.step_animation(dt=dt)
            if self._aim_elapsed>=1.2 and self._shot is not None: self._trigger_player_shot(from_ai=True)
        elif self.turn_phase=='SWINGING':
            if self.player_rig.step_animation(dt=dt,swing_duration_s=self.papa_swing_duration):
                self.turn_phase='POST_SWING_WAIT'; self.phase_timer_s=0.
                self._record_phase()
        elif self.turn_phase=='POST_SWING_WAIT':
            self.phase_timer_s+=dt
            if self.phase_timer_s>=self.post_swing_delay_s:
                if not self._shot: self._stop_sim('타격 계획 누락'); return
                self._enter_phase_ball_rolling(self._shot['end'],is_sim_shot=True)
                self._traj_points_mm=[self.roll_start_xy_mm]
                self._record_phase()
        elif self.turn_phase=='BALL_ROLLING':
            prev=self.roll_progress
            self.roll_progress=min(1.,prev+dt/max(self.roll_duration_s,.3))
            a=1.-(1.-prev)**cfg.ROLL_EASE_POWER; b=1.-(1.-self.roll_progress)**cfg.ROLL_EASE_POWER
            px,py,_=self._sample_roll_path(a); x,y,yaw=self._sample_roll_path(b)
            self.ball_spin_deg=(self.ball_spin_deg+np.rad2deg(np.hypot(x-px,y-py)/self.ball_radius))%360.
            self._set_ball_actor_pose(x,y,roll_deg=self.ball_spin_deg,move_yaw_deg=yaw)
            self._update_ball_pos_hud((x,y)); self._traj_points_mm.append((x,y))
            self._apply_ball_rolling_camera(x,y)
            if self.roll_progress>=1.:
                # Score the actual simulated segment, not the chosen target.
                old_score=self.ai_score
                self._check_gateball_segment(self.roll_start_xy_mm,self.roll_end_xy_mm,render_ring=False)
                self.locked_ball_xy_mm=self.ball_xy_mm=self.roll_end_xy_mm
                self._set_ball_actor_pose(*self.locked_ball_xy_mm,roll_deg=self.ball_spin_deg)
                self._update_ball_pos_hud(self.locked_ball_xy_mm)
                self._record_result(old_score)
                print(f'SIM RESULT turn={self.turn_number} ball={self.locked_ball_xy_mm} score={self.ai_score}/5 next={self.ai_target_stage}',flush=True)
                if self.ai_target_stage==5 and self.ai_score==5:
                    self.turn_phase='GAME_CLEAR'; self._shot=None
                    self._record_clear()
                    self.lbl_top_banner.setText(f'🏆 PC AI 완주! 5/5점 · {self.ai_stroke_count}타'); self.lbl_top_banner.show()
                    self._reposition_play_hud(); self._set_tilted_top_camera(self.play_plotter)
                    print(f'SIM CLEAR score=5 strokes={self.ai_stroke_count}',flush=True)
                elif self.ai_stroke_count>=MAX_TURNS: self._stop_sim('최대 타격 횟수 초과')
                else:
                    self.turn_number+=1; self._update_rule_board_ui(); self._enter_phase_aiming()
        self.play_plotter.render()


def main():
    if not (ROOT/'gameqt/pys/game.py').is_file(): raise SystemExit('Missing original game')
    app=QApplication(['gateball-virtual']); win=VirtualGame(); win.show(); return app.exec_()

if __name__=='__main__': sys.exit(main())
