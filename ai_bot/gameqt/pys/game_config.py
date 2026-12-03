#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[자주 고치는 수치 전용 설정 파일]
공 굴러가는 속도, 스윙 시간, 수동 이동 대기시간(5초), 카메라 각도 조절용
"""

# 1. 공 굴러가는 속도 & 물리 연출 (BALL_ROLLING 단계)
BALL_RADIUS_MM = 4.0
ROLL_BASE_SEC = 0.75          # 기본 굴러가는 시간 (작을수록 빠름)
ROLL_DIST_DIVISOR = 150.0     # 거리 비례 시간 계수 (클수록 빨리 굴러감)
ROLL_MIN_SEC = 0.90           # 최소 구름 시간(초)
ROLL_MAX_SEC = 2.30           # 최대 구름 시간(초)
ROLL_EASE_POWER = 2.4         # 감속 곡선 지수

# 2. 시나리오 단계별 대기 시간 & 5초 수동 이동 설정
ROBOT_APPROACH_SEC = 2.0      # 게임 시작 후 로봇암 이동 로딩창 시간(초)
POST_SWING_DELAY_SEC = 0.50   # 스윙 직후 로딩창 뜨기 전 대기 시간(0.5초)
MANUAL_MOVE_WAIT_SEC = 5.0    # 스윙 후 내가 손으로 공을 옮기는 시간(5.0초 카운트다운!)
SETTLE_REQUIRED_FRAMES = 8    # 5초 경과 후 공 정지 확인 프레임 수 (~0.3초면 즉시 출발!)
SETTLE_MOVE_MIN_MM = 8.0      # 이전 공 위치에서 최소 몇 mm 이상 움직였을 때 인정할지
SETTLE_JITTER_MAX_MM = 5.0    # 정지 판정 시 허용할 웹캠 좌표 떨림(mm)
SIM_SHOT_DIST_MM = 125.0      # Enter 가상 테스트 시 조준 방향으로 굴릴 거리(mm)

# 3. Papa64 캐릭터 크기 & 스윙 속도
PAPA_SCALE = 1.08
PAPA_SWING_DURATION_SEC = 0.62

# 4. 키보드 조작 감도 & 타격 시점(AIMING) 카메라 구도
AIM_TURN_SPEED_DEG = 72.0     # A / D 키 조준 회전 속도 (도/초)
CAM_ORBIT_SPEED_DEG = 85.0    # 좌/우 화살표 시점 회전 속도 (도/초)
CAM_ZOOM_SPEED = 1.1          # 상/하 화살표 줌 속도
CAM_ZOOM_MIN = 0.42           # 최대 확대 한계
CAM_ZOOM_MAX = 2.30           # 최대 축소 한계

STRIKE_CAM_BACK_MM = 108.0    # 타격 시점: 공 뒤쪽 카메라 거리(mm)
STRIKE_CAM_SIDE_MM = -8.5     # 타격 시점: 좌우 오프셋
STRIKE_CAM_HEIGHT_MM = 32.0   # 타격 시점: 공 기준 카메라 높이(mm)
STRIKE_LOOK_AHEAD_MM = 68.0   # 타격 시점: 공 너머 전방 시선 거리(mm)
STRIKE_FOV_DEG = 48.0         # 타격 시점: 카메라 화각(도)

# 5. 경기장 규격 & 로봇 안전 여유 반경 & 리눅스 X11 물리 스캔코드
COURT_SIZE_MM = 450.0
WARP_SIZE_PX = 480
TERRAIN_GRID_RES = 150
POLE_HIT_RADIUS_MM = 16.0
GATE_SAFE_HALF_WIDTH_MM = 36.0          # 게이트 좌우(바/기둥 방향) 로봇 말렛 안전 여유 반경(mm)
GATE_SAFE_HALF_DEPTH_MM = 30.0          # 게이트 기둥 앞뒤(법선 방향) 로봇 말렛 안전 여유 반경(mm)
GATE_PASS_CORRIDOR_HALF_WIDTH_MM = 13.0 # 공(반지름 4mm)이 양 기둥(±16mm) 사이를 통과 가능한 정면 통로 폭(mm)
GATE_BAR_HALF_DEPTH_MM = 10.0           # 게이트 상단 바 바로 아래 말렛 하강 간섭 두께(mm)
POLE_SAFE_RADIUS_MM = 32.0              # 골스틱 주변 로봇 안전 여유 반경(mm)
WALL_SAFE_MARGIN_MM = 22.0              # 경기장 외곽 벽면 여유 마진(mm)

SC_LEFT = 113
SC_RIGHT = 114
SC_UP = 111
SC_DOWN = 116
SC_A = 38
SC_D = 40
SC_S = 39
SC_SPACE = 65