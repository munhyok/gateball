"""GUI entry for isolated preview only. Do not use for real motion."""
import os
import sys
from pathlib import Path
from runner import GUI_MAP, ros_args

if __name__ == '__main__':
    if os.environ.get('ROS_DOMAIN_ID')!='60' or os.environ.get('GATEBALL_SELF_SYNC_MOCK')!='1':
        raise SystemExit('Preview environment required')
    import rclpy
    sys.path.insert(0,str(Path.home()/'gateball/gameqt/pys'))
    import game_config
    # Match earlier isolated GUI test; no on-disk change, no real robot connection.
    game_config.WALL_SAFE_MARGIN_MM=0.0
    rclpy.init(args=['gateball_preview_gui',*ros_args(GUI_MAP)])
    sys.argv=[sys.argv[0],'--mode','game']
    from gateball_gui.main_app import main
    main()
