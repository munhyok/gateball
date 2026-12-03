#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""경기장 기물(.ply) 준비 및 검증 모듈(메쉬 생성 로직은 ply_builder.py로 분리)"""

import os
from ply_builder import ASSET_SPEC_VERSION, build_court_plys


def ensure_latest_3d_assets(base_dir: str):
    stamp_path = os.path.join(base_dir, ".asset_spec_version")
    required = ["gate_1.ply", "gate_2.ply", "gate_3.ply", "goal_pole.ply", "ball_white.ply", "ball_orange.ply"]
    if os.path.exists(stamp_path) and all(os.path.exists(os.path.join(base_dir, f)) for f in required):
        try:
            with open(stamp_path, "r", encoding="utf-8") as fp:
                if fp.read().strip() == ASSET_SPEC_VERSION:
                    return
        except Exception:
            pass
    build_court_plys(base_dir)