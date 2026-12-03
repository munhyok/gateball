"""Step 10-A: isolated preview supervisor; never starts a motion controller."""
import argparse
import ast
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from datetime import datetime

ROOT = Path.home() / 'gateball'
TOPICS = ('/agent/ask','/agent/command','/agent/status','/hri/shot_command',
          '/game/event','/game/state','/vision/field_scan','/gesture_rz','/gesture_swing',
          '/robot/align_request','/robot/status','/robot/aim_feedback','/recover_home',
          '/robot_busy','/gesture_warning','/singularity_alert')
GUI_MAP = {t: '/self_test' + t for t in TOPICS}
DB_MAP = {t: GUI_MAP[t] for t in ('/game/state','/game/event','/vision/field_scan')}
AI_MAP = {t: GUI_MAP[t] for t in ('/game/state','/vision/field_scan')}
AI_MAP['/hri/shot_command'] = '/self_test/strategy_preview'
AGENT_MAP = {t: GUI_MAP[t] for t in ('/game/state','/game/event','/agent/ask','/agent/command','/agent/status')}
NODES = {'gateball_db_node','ai_strategy_node','gateball_agent_node','gateball_self_sync_mock','gateball_gui_node','gateball_gui_depth_node'}
# Essential endpoints needed for preview. Node discovery is not an application-level ack.
PUB = {'/self_test/game/state': {'gateball_gui_node'}, '/self_test/vision/field_scan': {'gateball_gui_node'},
       '/self_test/strategy_preview': {'ai_strategy_node'}, '/self_test/strategy_commentary': {'ai_strategy_node'},
       '/self_test/agent/status': {'gateball_agent_node'}, '/self_test/robot_sync_preview': {'gateball_self_sync_mock'},
       '/self_test/hri/shot_command': {'gateball_gui_node'}, '/self_test/game/event': {'gateball_gui_node'},
       '/self_test/agent/command': {'gateball_gui_node'}}
SUB = {'/self_test/game/state': {'gateball_db_node','ai_strategy_node','gateball_agent_node','gateball_self_sync_mock','gateball_gui_node'},
       '/self_test/vision/field_scan': {'gateball_db_node','ai_strategy_node','gateball_gui_node'},
       '/self_test/strategy_commentary': {'gateball_agent_node','gateball_self_sync_mock'},
       '/self_test/robot_sync_preview': {'gateball_gui_node'}, '/self_test/agent/status': {'gateball_gui_node'},
       '/self_test/hri/shot_command': {'gateball_gui_node'}, '/self_test/game/event': {'gateball_db_node','gateball_agent_node'},
       '/self_test/agent/command': {'gateball_agent_node'}}
MOTION_TOPICS = ('/self_test/hri/shot_command','/self_test/gesture_rz','/self_test/gesture_swing','/self_test/robot/align_request','/self_test/recover_home','/self_test/strategy_preview','/self_test/robot_sync_preview')
MARKERS = {
 'gateball_gui/gateball_gui/main_app.py': ('AI_SOLO_FRESH_SCAN_STEP1','_last_state_pub_ts','AI_SOLO_CHAT_OVERLAY_STEP7A','AI_SOLO_COMMENTARY_STEP8','AI_SOLO_SYNC_STEP9A'),
 'gateball_gui/gateball_gui/voice_worker.py': ('AI_SOLO_KOREAN_WAKE_STEP7B',),
 'gateball_gui/gateball_gui/ros_bridge.py': ('AI_SOLO_SYNC_STEP9A','/self_test/robot_sync_preview'),
 'gateball_core/gateball_core/ai_strategy_node.py': ('AI_SOLO_LIVE_SCAN_STEP2','AI_SOLO_TURN_GUARD_STEP3','AI_SOLO_PLAN_RETRY_STEP4','AI_SOLO_GATE_GEOMETRY_STEP5','AI_SOLO_COMMENTARY_STEP8'),
 'gateball_core/gateball_core/motion_control_node.py': ('AI_SOLO_MOTION_GUARD_STEP9B',),
 'gateball_agent/gateball_agent/tools.py': ('AI_SOLO_AGENT_PREVIEW_STEP6',),
 'gateball_agent/gateball_agent/main.py': ('enable_strategy_preview','/self_test/strategy_commentary'),
 'gateball_gui/gateball_gui/self_sync_preview.py': ('IMPACT_MOCK','/self_test/robot_sync_preview'),
 'gateball_gui/gateball_gui/korean_wake.py': ('KoreanWakeDetector',),
 'gateball_gui/gateball_gui/ui/self_chat_overlay.py': ('SelfChatOverlay',),
 'gateball_core/gateball_core/self_motion_preflight.py': ('motion_authorized',),
}

def source_check(root):
    src = root/'cobot2_ws/src'
    for rel, markers in MARKERS.items():
        path = src/rel
        body = path.read_text(encoding='utf-8')
        compile(body,str(path),'exec')
        for m in markers:
            if m not in body: raise RuntimeError(f'Previous patch missing: {rel}: {m}')
    for name in ('game.py','game_config.py','camera_dialogs.py'):
        p = root/'gameqt/pys'/name
        body=p.read_text(encoding='utf-8'); compile(body, str(p), 'exec')
        if name in ('game.py','camera_dialogs.py') and 'AI_SOLO_FRESH_SCAN_STEP1' not in body:
            raise RuntimeError('Missing fresh-camera patch: '+name)
    # Verify the actual ROS bridge's literal endpoints are covered, not merely listed in docs.
    for rel,mapping in [('gateball_gui/gateball_gui/ros_bridge.py',GUI_MAP),('gateball_core/gateball_core/game_db_node.py',DB_MAP),('gateball_core/gateball_core/ai_strategy_node.py',AI_MAP),('gateball_agent/gateball_agent/main.py',AGENT_MAP)]:
        tree=ast.parse((src/rel).read_text(encoding='utf-8'))
        endpoints=set()
        for call in ast.walk(tree):
            if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr in ('create_publisher','create_subscription','create_client','create_service') and len(call.args)>=2:
                x=call.args[1]
                if isinstance(x,ast.Constant) and isinstance(x.value,str): endpoints.add(x.value)
        unknown=endpoints-set(mapping)-{'/self_test/strategy_commentary','/self_test/robot_sync_preview'}
        if unknown: raise RuntimeError(f'Unmapped source endpoints: {rel}: {sorted(unknown)}')
    print('Previous patches and literal ROS endpoints: OK',flush=True)

def ros_args(mapping):
    return ['--ros-args'] + [x for k,v in mapping.items() for x in ('-r',f'{k}:={v}')]

def commands(root, gui, agent):
    ws=root/'cobot2_ws'; install=ws/'install_self'
    def entry(pkg,name): return str(install/pkg/'lib'/pkg/name)
    return [
        ('db',[agent,entry('gateball_core','game_db_node'),*ros_args(DB_MAP)]),
        ('strategy',[agent,entry('gateball_core','ai_strategy_node'),*ros_args(AI_MAP)]),
        ('agent',[agent,entry('gateball_agent','agent_node'),*ros_args(AGENT_MAP),'-p','enable_strategy_preview:=true','-p','enable_tts:=true']),
        ('mock',[gui,'-m','gateball_gui.self_sync_preview']),
        ('gui',[gui,str(Path(__file__).resolve().parent/'gui_entry.py')]),
    ]

def preflight(root, gui, agent):
    source_check(root)
    for name,cmd in commands(root,gui,agent):
        if not Path(cmd[0]).is_file(): raise RuntimeError(f'Missing Python: {cmd[0]}')
        if name in ('db','strategy','agent','gui') and not Path(cmd[1]).is_file(): raise RuntimeError(f'Missing entry: {cmd[1]}')
    # Verify loaded package prefixes and installed patched modules (not just source files).
    code = '''import importlib, importlib.util, os, pathlib, sys
from ament_index_python.packages import get_package_prefix
root=pathlib.Path(sys.argv[1]); ws=root/'cobot2_ws'; kind=sys.argv[2]
for p in ('gateball_msgs','gateball_core','gateball_agent','gateball_gui'):
    if pathlib.Path(get_package_prefix(p)).resolve() != (ws/'install_self'/p).resolve():
        raise RuntimeError('Unexpected overlay: '+p)
from gateball_msgs.msg import FieldScan, GameState, ShotCommand, AgentStatus
from gateball_msgs.srv import AskAgent
for cls in (FieldScan,GameState,ShotCommand,AgentStatus,AskAgent):
    cls.__class__.__import_type_support__()
    if cls.__class__._TYPE_SUPPORT is None: raise RuntimeError('Missing ROS type support: '+cls.__name__)
mods = ('rclpy','pymongo','openai','dotenv','numpy','yaml','gateball_core.ai_strategy_node','gateball_agent.main') if kind=='agent' else ('rclpy','PyQt5.QtWidgets','cv2','pyvista','pyvistaqt','numpy','scipy','sounddevice','openai','gateball_gui.main_app','gateball_gui.self_sync_preview')
for mod in mods: importlib.import_module(mod)
for mod, marker in ((('gateball_core.ai_strategy_node','AI_SOLO_COMMENTARY_STEP8'),('gateball_agent.tools','AI_SOLO_AGENT_PREVIEW_STEP6')) if kind=='agent' else (('gateball_gui.main_app','AI_SOLO_SYNC_STEP9A'),('gateball_gui.ros_bridge','/self_test/robot_sync_preview'),('gateball_gui.voice_worker','AI_SOLO_KOREAN_WAKE_STEP7B'))):
    path=pathlib.Path(importlib.util.find_spec(mod).origin).resolve()
    if not path.is_relative_to(ws.resolve()) or marker not in path.read_text(encoding='utf-8'): raise RuntimeError('Stale installed module: '+mod)
if kind=='gui':
    from gateball_gui.main_app import _find_original_gui_dir
    if _find_original_gui_dir().resolve() != (root/'gameqt/pys').resolve(): raise RuntimeError('Wrong gameqt path')
    from gateball_gui.korean_wake import find_models
    try:
        find_models(); print('Wake model files: found')
    except FileNotFoundError:
        print('Wake model files: not found (manual mic fallback; prepare later)')
    for optional in ('sherpa_onnx','sentencepiece'):
        print(optional+': '+('found' if importlib.util.find_spec(optional) else 'not found'))
else:
    print('edge_tts: '+('found' if importlib.util.find_spec('edge_tts') else 'not found (TTS not verified)'))
modules = ('gateball_core.ai_strategy_node','gateball_core.game_db_node','gateball_core.motion_control_node','gateball_core.self_motion_preflight','gateball_agent.main','gateball_agent.tools','gateball_agent.event_manager') if kind=='agent' else ('gateball_gui.main_app','gateball_gui.ros_bridge','gateball_gui.voice_worker','gateball_gui.korean_wake','gateball_gui.self_sync_preview','gateball_gui.ui.dashboard_view','gateball_gui.ui.self_chat_overlay')
for mod in modules:
    pkg=mod.split('.')[0]; source=ws/'src'/pkg/('/'.join(mod.split('.'))+'.py')
    installed=pathlib.Path(importlib.util.find_spec(mod).origin).resolve()
    if not installed.is_relative_to(ws.resolve()) or installed.read_bytes()!=source.read_bytes():
        raise RuntimeError('Installed source mismatch; rebuild: '+mod)
print(kind+' imports and overlays: OK')'''
    for python,kind in [(agent,'agent'),(gui,'gui')]:
        subprocess.run([python,'-c',code,str(root),kind],check=True,timeout=60,cwd=root/'cobot2_ws')
    from dotenv import dotenv_values
    key=os.environ.get('OPENAI_API_KEY','').strip()
    if not key:
        for path in (root/'.env', Path.home()/'ws_cobot_pjt/ws_dsr/src/gateball_agent/.env'):
            key=(dotenv_values(path).get('OPENAI_API_KEY') or '').strip() if path.is_file() else ''
            if key: break
    if not key: raise RuntimeError('No OPENAI_API_KEY in environment, ~/gateball/.env or original Agent .env')
    print('API key present (not printed; no API call)',flush=True)
    return key

def mongo(start):
    from pymongo import MongoClient
    # Only reuse the named local development container. No creation or database deletion.
    raw=subprocess.check_output(['docker','inspect','gateball-mongodb'],text=True,timeout=15)
    info=json.loads(raw)[0]
    binds=info['HostConfig']['PortBindings'].get('27017/tcp') or []
    if not binds or any(b.get('HostIp')!='127.0.0.1' or b.get('HostPort')!='27017' for b in binds):
        raise RuntimeError('MongoDB container must bind only 127.0.0.1:27017')
    if not info['State']['Running']:
        if not start:
            print('MongoDB container stopped; --run will start it',flush=True); return
        subprocess.run(['docker','start','gateball-mongodb'],check=True,timeout=30,stdout=subprocess.DEVNULL)
    end=time.monotonic()+25
    while True:
        try:
            with MongoClient('mongodb://127.0.0.1:27017',serverSelectionTimeoutMS=1500) as client: client.admin.command('ping')
            print('MongoDB ping: OK',flush=True); return
        except Exception:
            if time.monotonic()>=end: raise RuntimeError('MongoDB ping failed')
            time.sleep(.5)

def graph_names(node):
    return [name for name,namespace in node.get_node_names_and_namespaces() if namespace=='/']

def graph_ready(node, phase):
    names=graph_names(node)
    if any(n in NODES and ns!='/' for n,ns in node.get_node_names_and_namespaces()): raise RuntimeError('Unexpected project node namespace')
    expected=NODES-{'gateball_gui_node','gateball_gui_depth_node'} if phase=='backend' else NODES
    if any(names.count(n)>1 for n in NODES): raise RuntimeError('Duplicate project node')
    if not expected.issubset(names): return False
    for topic, required in PUB.items():
        actual={x.node_name for x in node.get_publishers_info_by_topic(topic)}
        if actual-required: raise RuntimeError(f'Unexpected publisher on {topic}: {actual-required}')
        if not (required&expected).issubset(actual): return False
    for topic,required in SUB.items():
        actual={x.node_name for x in node.get_subscriptions_info_by_topic(topic)}
        if not (required&expected).issubset(actual): return False
    for topic in MOTION_TOPICS:
        allowed_pub=PUB.get(topic,{'gateball_gui_node'})
        publishers={x.node_name for x in node.get_publishers_info_by_topic(topic)}
        if publishers-allowed_pub: raise RuntimeError(f'Unexpected command publisher on {topic}: {publishers-allowed_pub}')
        actual={x.node_name for x in node.get_subscriptions_info_by_topic(topic)}
        # Only GUI sees legacy test ShotCommand/mock status. Preview observer CLI is allowed.
        allowed=SUB.get(topic,set())
        if any(n not in allowed and not n.startswith('_ros2cli') for n in actual):
            raise RuntimeError(f'Unexpected command subscriber on {topic}: {actual-allowed}')
    for topic in TOPICS:
        if topic=='/agent/ask': continue
        endpoints=node.get_publishers_info_by_topic(topic)+node.get_subscriptions_info_by_topic(topic)
        if any(x.node_name in NODES for x in endpoints): raise RuntimeError(f'Unisolated project endpoint: {topic}')
    services={name for name,_ in node.get_service_names_and_types_by_node('gateball_agent_node','/')}
    if '/agent/ask' in services: raise RuntimeError('Unisolated Agent service')
    if '/self_test/agent/ask' not in services: return False
    if phase=='gui':
        clients={name for name,_ in node.get_client_names_and_types_by_node('gateball_gui_node','/')}
        if '/agent/ask' in clients: raise RuntimeError('Unisolated GUI service client')
        if '/self_test/agent/ask' not in clients: return False
    return True

def stop_all(children):
    # Each child starts a separate process group; only those groups are signalled.
    # Check the whole group even if its original process has already exited.
    def group_alive(p):
        p.poll()  # reap the leader if it has exited
        try: os.killpg(p.pid,0); return True
        except ProcessLookupError: return False
    for sig,wait in ((signal.SIGINT,4),(signal.SIGTERM,3),(signal.SIGKILL,1)):
        for _,p,_ in reversed(children):
            if group_alive(p):
                try: os.killpg(p.pid,sig)
                except ProcessLookupError: pass
        end=time.monotonic()+wait
        while any(group_alive(p) for _,p,_ in children) and time.monotonic()<end: time.sleep(.1)
    for _,p,f in children:
        try: p.wait(timeout=1)
        except subprocess.TimeoutExpired: pass
        f.close()

def run(root,gui,agent,key):
    import rclpy
    from rclpy.signals import SignalHandlerOptions
    children=[]; node=None
    logdir=root/'self_preview_logs'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    logdir.mkdir(mode=0o700,parents=True)
    env=os.environ.copy(); env.update(OPENAI_API_KEY=key,MONGO_URI='mongodb://127.0.0.1:27017',MONGO_DB_NAME='gateball_self_test',GATEBALL_SELF_SYNC_MOCK='1',QT_QPA_PLATFORM='xcb',PYTHONUNBUFFERED='1')
    print('Logs:',logdir,flush=True)
    def launch(name,cmd):
        f=(logdir/(name+'.log')).open('x'); os.chmod(f.name,0o600)
        try: p=subprocess.Popen(cmd,cwd=root/'cobot2_ws',env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        except BaseException: f.close(); raise
        children.append((name,p,f)); print('Started',name,flush=True)
    def alive():
        for name,p,_ in children:
            code=p.poll()
            if code is not None: raise RuntimeError(f'{name} exited ({code}); see {logdir/name}.log')
    def ready(phase):
        until=time.monotonic()+60
        while time.monotonic()<until:
            alive(); rclpy.spin_once(node,timeout_sec=.2)
            if graph_ready(node,phase): return
        raise RuntimeError(f'{phase} readiness timeout; inspect logs')
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO)
    try:
        node=rclpy.create_node('self_preview_supervisor',enable_rosout=False,start_parameter_services=False)
        until=time.monotonic()+3
        while time.monotonic()<until: rclpy.spin_once(node,timeout_sec=.2)
        existing=[(n,ns) for n,ns in node.get_node_names_and_namespaces() if n!='self_preview_supervisor' and not n.startswith('_ros2cli_daemon')]
        if existing: raise RuntimeError(f'Existing ROS nodes in domain 60; stop them before preview: {existing}')
        if any(t.startswith('/self_test/') for t,_ in node.get_topic_names_and_types()): raise RuntimeError('Existing preview topic; stop old test nodes')
        specs=commands(root,gui,agent)
        for name,cmd in specs[:-1]: launch(name,cmd)
        ready('backend'); print('Backend ROS endpoints ready',flush=True)
        launch(*specs[-1]); ready('gui')
        print('PREVIEW READY — start a NEW AI_SOLO game. No motion/score advancement. Ctrl+C to stop.',flush=True)
        missing_since=None
        while True:
            # Closing the GUI normally shuts down the rest of this session.
            if children[-1][1].poll()==0: return
            alive(); rclpy.spin_once(node,timeout_sec=.3)
            if graph_ready(node,'gui'): missing_since=None
            else:
                missing_since=missing_since or time.monotonic()
                if time.monotonic()-missing_since>5: raise RuntimeError('Preview endpoints disappeared')
    finally:
        stop_all(children)
        if node is not None: node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()
        print('Preview child processes stopped. MongoDB left running.',flush=True)

def main():
    p=argparse.ArgumentParser(); g=p.add_mutually_exclusive_group(required=True); g.add_argument('--check',action='store_true'); g.add_argument('--run',action='store_true'); args=p.parse_args()
    os.umask(0o077)
    if os.environ.get('ROS_DOMAIN_ID')!='60': raise RuntimeError('ROS_DOMAIN_ID must be 60')
    gui=str(Path.home()/'gateball/.venvs/gateball_gui/bin/python'); agent=str(Path.home()/'gateball/.venvs/gateball_agent/bin/python')
    with (ROOT/'.self_preview.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('Another preview runner is active')
        key=preflight(ROOT,gui,agent); mongo(args.run)
        if args.check: print('CHECK OK — no GUI, ROS node, robot, API call or microphone started'); return
        run(ROOT,gui,agent,key)

if __name__=='__main__':
    try:
        signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
        main()
    except KeyboardInterrupt: print('Stopped by user.'); sys.exit(0)
    except Exception as exc: print('PREVIEW ERROR:',exc,file=sys.stderr); sys.exit(1)
