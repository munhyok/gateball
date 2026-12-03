"""Install only a new standalone PC simulator directory; never patch project files."""
import argparse, ast, pathlib, shutil, sys
from datetime import datetime
HERE=pathlib.Path(__file__).resolve().parent
NAMES=('strategy_math.py','sim_engine.py','virtual_game.py','test_offline.py','install.py','run.sh','README.md','sim_hud.py','sim_journal.py','test_hud.py','test_ui.py','hud_logic.py','pc_speech.py')

def check_sources(root):
    core=root/'cobot2_ws/src/gateball_core/gateball_core'
    paths=[core/'ai_strategy_node.py',core/'physics/trajectory_math.py']
    def defs(path):
        out={}
        for n in ast.parse(path.read_text(encoding='utf-8')).body:
            if isinstance(n,ast.FunctionDef): out[n.name]=ast.dump(n,include_attributes=False)
            elif isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name): out[n.targets[0].id]=ast.dump(n,include_attributes=False)
        return out
    actual={}
    for p in paths: actual.update(defs(p))
    virtual = defs(HERE/'strategy_math.py')
    wall_free = ast.dump(ast.parse("SOLO_PARK_LIMIT_MM = SOLO_COURT_HALF_MM - SOLO_BALL_R_MM").body[0],include_attributes=False)
    if virtual.get("SOLO_PARK_LIMIT_MM") != wall_free: raise RuntimeError("Unexpected virtual boundary setting")
    # The sole intended difference from the live planner is the parking margin.
    virtual["SOLO_PARK_LIMIT_MM"] = ast.dump(ast.parse("SOLO_PARK_LIMIT_MM = 199.0").body[0],include_attributes=False)
    for name,expected in virtual.items():
        if actual.get(name)!=expected: raise RuntimeError('AI strategy source differs: '+name)
    for name in ('game.py','turn_rules_mixin.py','play_scene_mixin.py','game_config.py','papa64_rig.py'):
        p=root/'gameqt/pys'/name; compile(p.read_text(encoding='utf-8'),str(p),'exec')
    print('Existing AI geometry and power functions: MATCH (virtual-only wall margin removed)',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=pathlib.Path,default=pathlib.Path.home()/'gateball'); p.add_argument('--check',action='store_true'); a=p.parse_args(); root=a.root.resolve()
    check_sources(root)
    for n in NAMES:
        if not (HERE/n).is_file(): raise SystemExit('Missing file: '+n)
        if n.endswith('.py'): compile((HERE/n).read_text(encoding='utf-8'),n,'exec')
    if a.check: print('CHECK OK — no files changed'); sys.exit(0)
    dest=root/'self_virtual_game'
    if dest.resolve()==HERE: raise SystemExit('Run installer from the extracted Downloads directory')
    if dest.exists():
        backup=root.parent/'gateball_backups'/('self_virtual_game_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        backup.parent.mkdir(parents=True,exist_ok=True); shutil.copytree(dest,backup); print('Backup:',backup)
    dest.mkdir(exist_ok=True)
    for n in NAMES: shutil.copy2(HERE/n,dest/n)
    print('Installed:',dest,'— original project untouched. No robot/ROS/camera started.')
