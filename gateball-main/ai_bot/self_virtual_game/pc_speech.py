"""Optional PC commentary, isolated from ROS and microphone. One child at a time."""
import os,signal,subprocess,sys,time,shutil
from collections import deque
from pathlib import Path
class Speech:
    def __init__(self,root,report):
        self.root=root;self.report=report;self.pending=deque(maxlen=4);self.proc=None;self.started=0.;self.enabled=True;self.last=None
    def add(self,text):
        if not self.enabled or not text.startswith('로키 |') or text==self.last:return
        self.last=text;self.pending.append(text.split('|',1)[1].strip()[:500])
    def stop(self):
        self.pending.clear();self.last=None
        if self.proc is not None:
            if self.proc.poll() is None:
                try:os.killpg(self.proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
            try:self.proc.wait(timeout=.1)
            except subprocess.TimeoutExpired:pass
            self.proc=None
    def tick(self):
        if self.proc is not None:
            rc=self.proc.poll()
            if rc is None and time.monotonic()-self.started<25:return
            if rc is None:self.stop();self.report('[TTS] 시간 초과');return
            self.proc=None
            if rc!=0:self.report('[TTS] 음성 출력 실패 (텍스트 안내 유지)');self.pending.clear();self.enabled=False;return
        if not self.enabled or not self.pending:return
        py=Path.home()/'gateball/.venvs/gateball_agent/bin/python';tts=self.root/'cobot2_ws/src/gateball_agent/gateball_agent/tts.py'
        if not py.is_file() or not tts.is_file() or not any(shutil.which(x) for x in ('ffplay','mpg123','cvlc')):
            self.report('[TTS] Agent 환경 또는 음성 플레이어 없음');self.enabled=False;self.pending.clear();return
        try:
            self.proc=subprocess.Popen([str(py),str(Path(__file__).resolve()),'--speak',str(tts),self.pending.popleft()],start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);self.started=time.monotonic()
        except OSError:self.enabled=False;self.pending.clear();self.report('[TTS] 실행 실패')
if __name__=='__main__':
    if len(sys.argv)!=4 or sys.argv[1]!='--speak':sys.exit(2)
    import runpy,edge_tts
    manager=runpy.run_path(sys.argv[2])['TTSManager']()
    sys.exit(0 if manager._player_cmd and manager.speak(sys.argv[3],cache=False) else 1)
