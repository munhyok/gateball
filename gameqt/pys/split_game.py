#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
원클릭 자동 모듈 분할 스크립트 (split_game.py)
- game_monolith_backup.py 원본을 AST(구문 트리)로 분석하여 기능별 8개 모듈 + 새 game.py 로 안전하게 분리합니다.
- 이미 저장해 두신 game_config.py 의 설정값(공 속도, 스윙 시간, 카메라 각도 등)이 자동으로 연결됩니다.
"""

import ast
import os
import re
import shutil
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_PATH = os.path.join(BASE_DIR, "game_monolith_backup.py")
MAIN_PATH = os.path.join(BASE_DIR, "game.py")


def compact_blank_lines(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def extract_node_src(lines: list, node: ast.AST) -> str:
    start = node.decorator_list[0].lineno if getattr(node, "decorator_list", None) else node.lineno
    return "".join(lines[start - 1 : node.end_lineno])


def main():
    if not os.path.exists(BACKUP_PATH):
        if not os.path.exists(MAIN_PATH):
            print("[오류] game_monolith_backup.py 또는 game.py 파일을 찾을 수 없습니다.")
            sys.exit(1)
        shutil.copyfile(MAIN_PATH, BACKUP_PATH)
        print(f"[백업 완료] 원본을 {BACKUP_PATH} 로 복사했습니다.")

    with open(BACKUP_PATH, "r", encoding="utf-8") as f:
        src = f.read()

    if "TurnRulesMixin" in src and len(src.splitlines()) < 400:
        print("[중단] game_monolith_backup.py 가 원본이 아니라 이미 분할된 파일입니다!")
        sys.exit(1)

    lines = src.splitlines(keepends=True)
    tree = ast.parse(src)

    top_nodes = {}
    win_methods = {}
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            top_nodes[node.name] = node
            if node.name == "SandGolfGameWindow":
                for sub in node.body:
                    if isinstance(sub, ast.FunctionDef):
                        win_methods[sub.name] = sub

    # 1) assets_3d.py (~310줄): 게이트 1·2·3, 노란 중앙막대, 골프공 3D 메쉬 생성
    assets_names = [
        "_MeshBuilder", "_write_binary_ply", "_make_sweep_tube", "_make_lathe_profile",
        "_make_sharp_box", "_make_bevel_box", "_build_gate_42mm_ply",
        "_build_yellow_goal_pole_ply", "_build_white_golf_ball_ply", "ensure_latest_3d_assets",
    ]
    assets_body = "\n\n".join(extract_node_src(lines, top_nodes[n]) for n in assets_names)
    assets_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"3D 기물(게이트 1·2·3, 중앙 노란 막대, 골프공) 절차적 메쉬(.ply) 생성 모듈\"\"\"

import os
import numpy as np

ASSET_SPEC_VERSION = "v4_turn_golf_ball_stripe"


{assets_body}
"""

    # 2) papa64_rig.py (~325줄): Papa64 캐릭터 파츠 생성, 말렛 각도, 어드레스/스윙 모션
    papa_body = extract_node_src(lines, top_nodes["Papa64CharacterRig"])
    papa_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"Papa64 캐릭터 모델링, 말렛 각도, 어드레스 & 스윙 관절 애니메이션 전용 모듈\"\"\"

import os
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from assets_3d import _MeshBuilder, _make_lathe_profile, _make_sharp_box, _write_binary_ply

PAPA64_RIG_VERSION = "v3_n64_mallet_front_fixed"


{papa_body}
"""

    # 3) camera_dialogs.py (~210줄): VTK 인터랙터, C270 웹캠 + ROS2 뎁스 수신기, 설정 팝업
    cam_names = ["GameQtInteractor", "find_webcam_index", "HybridCameraReceiver", "SettingsDialog"]
    cam_body = "\n\n".join(extract_node_src(lines, top_nodes[n]) for n in cam_names)
    cam_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"카메라 수신기(C270 웹캠 + ROS2 RealSense Depth), 환경설정 다이얼로그, 전용 인터랙터\"\"\"

import os
import threading
import time
import cv2
import numpy as np
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSlider, QPushButton
)

try:
    import rclpy
    from sensor_msgs.msg import Image
    from cv_bridge import CvBridge
    HAS_ROS2 = True
except ImportError:
    rclpy = None
    HAS_ROS2 = False


{cam_body}
"""

    # 4) vision_terrain_mixin.py (~315줄): OpenCV 색상 인식(흰공/게이트/막대) & 뎁스 지형 추출
    vision_m_names = [
        "_build_dummy_frame", "_depth_to_colormap_bgr", "_contour_to_pose_mm",
        "_detect_scene", "_lock_current_gates", "_get_effective_depth_corners",
        "_mm_to_grid_rc", "_surface_z_mm", "save_floor_zero", "extract_terrain_only",
        "_run_terrain_extraction",
    ]
    vision_body = "\n".join(extract_node_src(lines, win_methods[m]) for m in vision_m_names)
    vision_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"OpenCV 색상/기물/흰공 탐지 및 리얼센스 지형 메쉬 추출 전담 모듈\"\"\"

import os
import cv2
import numpy as np
import pyvista as pv
import trimesh


class VisionTerrainMixin:
{vision_body}
"""

    # 5) lobby_ui_mixin.py (~360줄): 시작 로비 인트로 애니메이션, 사운드 재생, 윈도우 해상도/볼륨
    lobby_ui_names = [
        "_load_user_settings", "_save_user_settings", "_stop_current_audio_proc",
        "_play_wav_blocking", "_start_audio_sequence", "_apply_new_volume",
        "_stop_all_animations", "apply_window_size", "_load_lobby_pixmap",
        "_prebake_logo_frames", "_build_lobby_page", "_layout_lobby_widgets",
        "_play_lobby_intro_animation", "_start_logo_idle_motion", "_animate_logo_idle",
        "open_settings_dialog", "_back_to_lobby",
    ]
    lobby_ui_body = "\n".join(extract_node_src(lines, win_methods[m]) for m in lobby_ui_names)
    lobby_ui_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"시작 로비 화면, 인트로 애니메이션, 배경음/효과음 스레드, 환경설정 연동 모듈\"\"\"

import json
import os
import subprocess
import threading
import time
import cv2
import numpy as np

from PyQt5.QtCore import (
    Qt, QTimer, QPoint, QEasingCurve, QPropertyAnimation,
    QParallelAnimationGroup, QSequentialAnimationGroup,
)
from PyQt5.QtGui import QImage, QPixmap, QTransform
from PyQt5.QtWidgets import QWidget, QPushButton, QLabel, QDialog

from camera_dialogs import SettingsDialog


class LobbyUiMixin:
{lobby_ui_body}
"""

    # 6) setup_page_mixin.py (~360줄): 게임설정 페이지(4점 모서리 클릭, 기물 위치 확정, 미리보기)
    setup_names = [
        "_create_viewer_lock_button", "_style_viewer_lock_button", "_reposition_overlays",
        "toggle_setup_view_lock", "_build_game_setup_page", "toggle_calib_mode",
        "_apply_setup_character_pixmap", "_setup_char_anchor_pos", "_position_setup_character",
        "_play_setup_char_pop", "_trigger_setup_char_flip_to_papa3", "_step_setup_char_flip",
        "enter_game_setup_page", "_update_gate_lock_ui", "confirm_gate_positions",
        "unlock_gate_positions", "reset_corners", "_on_setup_cam_click", "_render_setup_preview",
    ]
    setup_body = "\n".join(extract_node_src(lines, win_methods[m]) for m in setup_names)
    setup_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"게임설정 화면(웹캠/뎁스 4점 지정, 기물 위치 확정, 3D 지형 미리보기) 전담 모듈\"\"\"

import os
import numpy as np

from PyQt5.QtCore import Qt, QTimer, QPoint, QEasingCurve, QPropertyAnimation
from PyQt5.QtGui import QPixmap, QTransform
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame
)

from camera_dialogs import GameQtInteractor


class SetupPageMixin:
{setup_body}
"""

    # 7) play_scene_mixin.py (~370줄): 플레이 화면 UI 위젯, 로딩창 오버레이, 3D 경기장/공/기물 배치
    scene_m_names = [
        "_make_hold_btn", "_build_game_play_page", "_show_loading_overlay",
        "_set_aim_guide_visible", "_sync_address_rig_and_guide",
        "_add_pole_to_plotter", "_update_target_highlight_ring",
        "_set_ball_actor_pose", "_rebuild_play_scene",
    ]
    scene_body = "\n".join(extract_node_src(lines, win_methods[m]) for m in scene_m_names)
    scene_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"플레이 화면 UI 레이아웃, 로딩창 오버레이, PyVista 3D 경기장/기물/공 액터 모듈\"\"\"

import os
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame
)

from camera_dialogs import GameQtInteractor


class PlaySceneMixin:
{scene_body}
"""

    # 8) input_camera_mixin.py (~230줄): 키보드/한글입력기/마우스휠 조작 & 타격시점/구름시점 카메라
    input_cam_names = [
        "_map_key_to_action", "eventFilter", "_set_tilted_top_camera",
        "_apply_striking_perspective_camera", "_apply_ball_rolling_camera",
    ]
    input_cam_body = "\n".join(extract_node_src(lines, win_methods[m]) for m in input_cam_names)
    input_cam_body = input_cam_body.replace("cam_back = 108.0 * zs", "cam_back = cfg.STRIKE_CAM_BACK_MM * zs")
    input_cam_body = input_cam_body.replace("cam_side = -8.5 * zs", "cam_side = cfg.STRIKE_CAM_SIDE_MM * zs")
    input_cam_body = input_cam_body.replace("cam_z = bz + 32.0 * zs", "cam_z = bz + cfg.STRIKE_CAM_HEIGHT_MM * zs")
    input_cam_body = input_cam_body.replace("look_ahead = 68.0", "look_ahead = cfg.STRIKE_LOOK_AHEAD_MM")
    input_cam_body = input_cam_body.replace("view_angle = 48.0", "view_angle = cfg.STRIKE_FOV_DEG")
    input_cam_body = input_cam_body.replace("0.42, 2.30", "cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX")

    input_cam_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"키보드(한/영 무관)·마우스 휠 입력 필터 및 3인칭 타격 시점/구름 중계 카메라 제어 모듈\"\"\"

import numpy as np
from pyvistaqt import QtInteractor

from PyQt5.QtCore import Qt, QEvent
from PyQt5.QtWidgets import QApplication

import game_config as cfg


class InputCameraMixin:
{input_cam_body}
"""

    # 9) turn_rules_mixin.py (~450줄): 7단계 턴 시나리오 전환, 공 정지/구름 물리 루프, 게이트볼 점수 판정
    turn_names = [
        "_suggest_aim_angle_to_next_target", "_enter_phase_robot_approach",
        "_enter_phase_aiming", "_trigger_player_shot", "_enter_phase_wait_settle",
        "_simulate_manual_ball_move", "_enter_phase_ball_rolling",
        "_update_phase_status_ui", "reset_game_progress", "_update_rule_board_ui",
        "_check_gateball_segment", "enter_game_play_page", "_on_timer",
    ]
    turn_body = "\n".join(extract_node_src(lines, win_methods[m]) for m in turn_names)
    turn_body = turn_body.replace(
        "self.roll_duration_s = float(np.clip(0.75 + dist / 150.0, 0.9, 2.3))",
        "self.roll_duration_s = float(np.clip(cfg.ROLL_BASE_SEC + dist / cfg.ROLL_DIST_DIVISOR, cfg.ROLL_MIN_SEC, cfg.ROLL_MAX_SEC))",
    )
    turn_body = re.sub(
        r"ease_prev = 1\.0 - \(1\.0 - prev_u\) \*\* 2\.4\s+ease_curr = 1\.0 - \(1\.0 - self\.roll_progress\) \*\* 2\.4",
        "ease_prev = 1.0 - (1.0 - prev_u) ** cfg.ROLL_EASE_POWER\n                ease_curr = 1.0 - (1.0 - self.roll_progress) ** cfg.ROLL_EASE_POWER",
        turn_body,
    )
    turn_body = turn_body.replace("125.0 * np.cos(rad)", "cfg.SIM_SHOT_DIST_MM * np.cos(rad)")
    turn_body = turn_body.replace("125.0 * np.sin(rad)", "cfg.SIM_SHOT_DIST_MM * np.sin(rad)")
    turn_body = turn_body.replace("72.0 * dt", "cfg.AIM_TURN_SPEED_DEG * dt")
    turn_body = turn_body.replace("85.0 * dt", "cfg.CAM_ORBIT_SPEED_DEG * dt")
    turn_body = turn_body.replace("1.1 * dt", "cfg.CAM_ZOOM_SPEED * dt")
    turn_body = turn_body.replace("0.42, 2.30", "cfg.CAM_ZOOM_MIN, cfg.CAM_ZOOM_MAX")
    turn_body = turn_body.replace("dist_from_old >= 10.0", "dist_from_old >= cfg.SETTLE_MOVE_MIN_MM")
    turn_body = turn_body.replace("step_jitter <= 3.8", "step_jitter <= cfg.SETTLE_JITTER_MAX_MM")

    turn_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"7단계 턴제 시나리오 전환, 공 정지 탐색(WAIT_SETTLE), 공 굴러가기 모션, 게이트볼 득점 규칙 모듈\"\"\"

import cv2
import numpy as np

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QImage, QPixmap

import game_config as cfg


class TurnRulesMixin:
{turn_body}
"""

    # 10) game.py (~230줄): 메인 실행 입구 파일
    init_body = extract_node_src(lines, win_methods["__init__"])
    init_body = init_body.replace("self.robot_approach_duration_s = 2.0", "self.robot_approach_duration_s = cfg.ROBOT_APPROACH_SEC")
    init_body = init_body.replace("self.post_swing_delay_s = 0.50", "self.post_swing_delay_s = cfg.POST_SWING_DELAY_SEC")
    init_body = init_body.replace("self.settle_required_frames = 18", "self.settle_required_frames = cfg.SETTLE_REQUIRED_FRAMES")
    init_body = init_body.replace("self.papa_scale = 1.08", "self.papa_scale = cfg.PAPA_SCALE")
    init_body = init_body.replace("self.papa_swing_duration = 0.62", "self.papa_swing_duration = cfg.PAPA_SWING_DURATION_SEC")
    init_body = init_body.replace("self.ball_radius = 4.0", "self.ball_radius = cfg.BALL_RADIUS_MM")
    init_body = init_body.replace("self.pole_hit_radius_mm = 16.0", "self.pole_hit_radius_mm = cfg.POLE_HIT_RADIUS_MM")

    close_body = extract_node_src(lines, win_methods["closeEvent"])

    main_game_code = f"""#!/usr/bin/env python3
# -*- coding: utf-8 -*-
\"\"\"3D 턴제 게이트볼 메인 실행 파일 (모듈 분리 버전)\"\"\"

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")

import numpy as np
import pyvista as pv
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QMainWindow, QStackedWidget

import game_config as cfg
from assets_3d import ensure_latest_3d_assets
from papa64_rig import Papa64CharacterRig
from camera_dialogs import HybridCameraReceiver, HAS_ROS2, rclpy
from vision_terrain_mixin import VisionTerrainMixin
from lobby_ui_mixin import LobbyUiMixin
from setup_page_mixin import SetupPageMixin
from play_scene_mixin import PlaySceneMixin
from input_camera_mixin import InputCameraMixin
from turn_rules_mixin import TurnRulesMixin


class SandGolfGameWindow(
    LobbyUiMixin,
    SetupPageMixin,
    VisionTerrainMixin,
    PlaySceneMixin,
    InputCameraMixin,
    TurnRulesMixin,
    QMainWindow,
):
    SC_LEFT = cfg.SC_LEFT
    SC_RIGHT = cfg.SC_RIGHT
    SC_A = cfg.SC_A
    SC_D = cfg.SC_D
    SC_S = cfg.SC_S

{init_body}
{close_body}


def main():
    app = QApplication(sys.argv)
    win = SandGolfGameWindow()
    win.show()
    ret = app.exec_()
    if HAS_ROS2 and rclpy is not None and rclpy.ok():
        try:
            rclpy.shutdown()
        except Exception:
            pass
    sys.exit(ret)


if __name__ == "__main__":
    main()
"""

    outputs = {
        "assets_3d.py": assets_code,
        "papa64_rig.py": papa_code,
        "camera_dialogs.py": cam_code,
        "vision_terrain_mixin.py": vision_code,
        "lobby_ui_mixin.py": lobby_ui_code,
        "setup_page_mixin.py": setup_code,
        "play_scene_mixin.py": scene_code,
        "input_camera_mixin.py": input_cam_code,
        "turn_rules_mixin.py": turn_code,
        "game.py": main_game_code,
    }

    # SandGolfGameWindow의 모든 메서드 누락 여부 자동 검증
    covered_methods = set(
        vision_m_names + lobby_ui_names + setup_names + scene_m_names
        + input_cam_names + turn_names + ["__init__", "closeEvent"]
    )
    missing = set(win_methods.keys()) - covered_methods
    if missing:
        raise RuntimeError(f"누락된 메서드가 있습니다: {missing}")

    print("=" * 60)
    for fname, content in outputs.items():
        clean_code = compact_blank_lines(content)
        ast.parse(clean_code, filename=fname)
        out_p = os.path.join(BASE_DIR, fname)
        with open(out_p, "w", encoding="utf-8") as fp:
            fp.write(clean_code)
        print(f"  ✔ {fname:<24} 생성 완료 ({len(clean_code.splitlines()):3d} 줄)")
    print("=" * 60)
    print("분할 및 메서드 전수 검증 100% 완료! 이제 'python3 game.py' 로 실행하세요.")


if __name__ == "__main__":
    main()
