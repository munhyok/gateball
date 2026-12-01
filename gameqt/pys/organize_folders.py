#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
원클릭 폴더 정리 & 내부 경로 자동 패치 스크립트 (organize_folders.py)
실행 즉시 현재 폴더(~/Pictures/gate)를 아래 6개 폴더로 깔끔하게 정리하고 모든 코드 경로를 자동 연결합니다:
  - pys/    : game.py 를 포함한 모든 .py 코드 파일
  - plys/   : 모든 .ply 3D 모델 및 버전 스탬프(.asset_spec_version, .papa64_version)
  - npys/   : 모든 .npy 캘리브레이션/바닥 영점 파일
  - jsons/  : 모든 .json 환경설정 파일
  - images/ : 모든 .png / .jpg 이미지 파일
  - music/  : 모든 .wav 사운드 파일
"""

import ast
import os
import shutil
import subprocess
import sys

# 스크립트를 루트(~/Pictures/gate)에 두고 실행하든 pys/ 안에 두고 실행하든 루트 경로 자동 인식
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(_SCRIPT_DIR) if os.path.basename(_SCRIPT_DIR) == "pys" else _SCRIPT_DIR

SUBDIRS = {
    "pys": os.path.join(ROOT_DIR, "pys"),
    "plys": os.path.join(ROOT_DIR, "plys"),
    "npys": os.path.join(ROOT_DIR, "npys"),
    "jsons": os.path.join(ROOT_DIR, "jsons"),
    "images": os.path.join(ROOT_DIR, "images"),
    "music": os.path.join(ROOT_DIR, "music"),
}


def main():
    # 0) 만약 아직 split_game.py 를 실행하기 전이라면 먼저 모듈 분할 자동 수행
    split_py = os.path.join(ROOT_DIR, "split_game.py")
    if (
        os.path.exists(split_py)
        and not os.path.exists(os.path.join(ROOT_DIR, "turn_rules_mixin.py"))
        and not os.path.exists(os.path.join(SUBDIRS["pys"], "turn_rules_mixin.py"))
    ):
        print("[사전 작업] split_game.py 를 먼저 실행해 모듈을 분리합니다...")
        subprocess.run([sys.executable, split_py], check=True)

    # 1) 6개 폴더 생성
    for d in SUBDIRS.values():
        os.makedirs(d, exist_ok=True)

    # 2) 루트 폴더의 파일들을 확장자별 폴더로 이동 (모든 .py -> pys/ 포함!)
    moved_counts = {k: 0 for k in SUBDIRS}
    self_name = os.path.basename(__file__)

    for fname in list(os.listdir(ROOT_DIR)):
        src_p = os.path.join(ROOT_DIR, fname)
        if not os.path.isfile(src_p):
            continue

        lower = fname.lower()
        key = None
        if fname in (".asset_spec_version", ".papa64_version") or lower.endswith(".ply"):
            key = "plys"
        elif lower.endswith(".npy"):
            key = "npys"
        elif lower.endswith(".json"):
            key = "jsons"
        elif lower.endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif")):
            key = "images"
        elif lower.endswith((".wav", ".mp3", ".ogg")):
            key = "music"
        elif lower.endswith(".py") and fname != self_name:
            key = "pys"

        if key is not None:
            shutil.move(src_p, os.path.join(SUBDIRS[key], fname))
            moved_counts[key] += 1

    # 3) pys/lobby_ui_mixin.py 경로 패치 (images/, music/ 폴더 연결)
    lobby_p = os.path.join(SUBDIRS["pys"], "lobby_ui_mixin.py")
    if not os.path.exists(lobby_p):
        raise FileNotFoundError("pys/lobby_ui_mixin.py 파일을 찾을 수 없습니다. 먼저 split_game.py 가 실행되었는지 확인하세요.")

    with open(lobby_p, "r", encoding="utf-8") as f:
        l_code = f.read()

    l_code = l_code.replace(
        'intro_path = os.path.join(self.base_dir, "intro.wav")',
        'intro_path = os.path.join(self.music_dir, "intro.wav")',
    )
    l_code = l_code.replace(
        'bgm_path = os.path.join(self.base_dir, "bgm_main.wav")',
        'bgm_path = os.path.join(self.music_dir, "bgm_main.wav")',
    )
    l_code = l_code.replace(
        "path = os.path.join(self.base_dir, filename)",
        "path = os.path.join(self.images_dir, filename)",
    )
    ast.parse(l_code, filename="lobby_ui_mixin.py")
    with open(lobby_p, "w", encoding="utf-8") as f:
        f.write(l_code)

    # 4) pys/game.py 경로 패치 (pys, plys, npys, jsons, images, music 폴더 자동 인식)
    game_p = os.path.join(SUBDIRS["pys"], "game.py")
    with open(game_p, "r", encoding="utf-8") as f:
        g_code = f.read()

    old_header = "import os\nimport sys"
    new_header = (
        "import os\nimport sys\n\n"
        "_HERE_DIR = os.path.dirname(os.path.abspath(__file__))\n"
        "if _HERE_DIR not in sys.path:\n"
        "    sys.path.insert(0, _HERE_DIR)"
    )
    if "_HERE_DIR" not in g_code:
        g_code = g_code.replace(old_header, new_header, 1)

    old_paths_block = """        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.settings_path = os.path.join(self.base_dir, "game_settings.json")
        self.corners_path = os.path.join(self.base_dir, "corners_webcam_450mm.npy")
        self.depth_corners_path = os.path.join(self.base_dir, "corners_depth_450mm.npy")
        self.floor_path = os.path.join(self.base_dir, "floor_450mm.npy")
        self.terrain_ply_path = os.path.join(self.base_dir, "golf_terrain_map.ply")

        ensure_latest_3d_assets(self.base_dir)"""

    new_paths_block = """        _here = os.path.dirname(os.path.abspath(__file__))
        self.base_dir = os.path.dirname(_here) if os.path.basename(_here) == "pys" else _here

        self.pys_dir = os.path.join(self.base_dir, "pys")
        self.plys_dir = os.path.join(self.base_dir, "plys")
        self.npys_dir = os.path.join(self.base_dir, "npys")
        self.jsons_dir = os.path.join(self.base_dir, "jsons")
        self.images_dir = os.path.join(self.base_dir, "images")
        self.music_dir = os.path.join(self.base_dir, "music")
        for _d in (self.pys_dir, self.plys_dir, self.npys_dir, self.jsons_dir, self.images_dir, self.music_dir):
            os.makedirs(_d, exist_ok=True)

        self.settings_path = os.path.join(self.jsons_dir, "game_settings.json")
        self.corners_path = os.path.join(self.npys_dir, "corners_webcam_450mm.npy")
        self.depth_corners_path = os.path.join(self.npys_dir, "corners_depth_450mm.npy")
        self.floor_path = os.path.join(self.npys_dir, "floor_450mm.npy")
        self.terrain_ply_path = os.path.join(self.plys_dir, "golf_terrain_map.ply")

        ensure_latest_3d_assets(self.plys_dir)"""

    if "self.plys_dir" not in g_code:
        g_code = g_code.replace(old_paths_block, new_paths_block, 1)

    g_code = g_code.replace(
        "self.player_rig = Papa64CharacterRig(self.base_dir, scale=self.papa_scale)",
        "self.player_rig = Papa64CharacterRig(self.plys_dir, scale=self.papa_scale)",
    )
    g_code = g_code.replace(
        'g_path = os.path.join(self.base_dir, f"gate_{gid}.ply")',
        'g_path = os.path.join(self.plys_dir, f"gate_{gid}.ply")',
    )
    g_code = g_code.replace(
        'pole_path = os.path.join(self.base_dir, "goal_pole.ply")',
        'pole_path = os.path.join(self.plys_dir, "goal_pole.ply")',
    )
    g_code = g_code.replace(
        'ball_path = os.path.join(self.base_dir, "ball_white.ply")',
        'ball_path = os.path.join(self.plys_dir, "ball_white.ply")',
    )

    ast.parse(g_code, filename="game.py")
    with open(game_p, "w", encoding="utf-8") as f:
        f.write(g_code)

    # 마지막으로 이 정리 스크립트 자신도 pys/ 폴더 안으로 이동해서 루트 폴더 깔끔하게 마감!
    self_src = os.path.abspath(__file__)
    if os.path.dirname(self_src) == ROOT_DIR:
        shutil.move(self_src, os.path.join(SUBDIRS["pys"], self_name))
        moved_counts["pys"] += 1

    # __pycache__ 가 루트에 남아있다면 정리
    pycache_root = os.path.join(ROOT_DIR, "__pycache__")
    if os.path.isdir(pycache_root):
        shutil.rmtree(pycache_root, ignore_errors=True)

    print("=" * 62)
    print("✨ 6개 폴더 자동 분류 및 코드 내부 경로 패치 완료!")
    for k, cnt in moved_counts.items():
        print(f"  📁 {k + '/':<10} : {cnt}개 파일 이동됨")
    print("=" * 62)
    print("이제 실행하실 때는 아래 명령어로 실행하세요:")
    print("  👉 python3 pys/game.py")
    print("     (또는 cd pys 하신 뒤 python3 game.py 도 동일하게 작동합니다!)")


if __name__ == "__main__":
    main()
