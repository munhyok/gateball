# M0609 미니 게이트볼 게임 시스템 (Mini Gateball System)

두산로보틱스 **M0609 협동로봇**, **RealSense RGB-D / 듀얼 웹캠 비전**, **PyQt5 + PyVista 3D 게임 UI**, **YOLO Seg 장애물 인식**, **MediaPipe 양손 제스처 제어**, **AI 음성 캐스터 '로키(ROKEY)'**, 그리고 **GPT-4o 기반 자율 대결 AI**가 통합된 ROS 2 기반 피지컬 아케이드 게이트볼 프로젝트입니다.

---

## 1. 주요 기능 (Key Features)

### 1) 비전 기반 현실-3D 시뮬레이션 좌표 매핑 (Real-to-Sim Mapping)
- **경기장 평면 호모그래피 & Depth 지형 스캔**: 초기 세팅 시 RealSense Depth(`VisionTerrainMixin`, `depth_roi.py`)로 경기장 매트의 3D 지형을 스캔·평탄화하고, 4점 호모그래피(`arena_corners_mm` ↔ `base_corners_mm`)로 현실 경기장(`450×450mm`)과 3D 게임 시뮬레이션을 동일 좌표계(`arena_mm`)로 매핑합니다.
- **듀얼캠(`CAM1` + `CAM2`) 공·게이트 검출**: 탑뷰(`CAM1`)와 측면 대각선 웹캠(`CAM2`, `Cam2BallDetector`)을 융합해 로봇 암에 의한 가려짐(Occlusion)과 조명 반사광 오인식을 줄이고, ROI 캐시 및 스파이크 필터(`TRACK_SPIKE_JUMP_MM`)로 안정적인 공 궤적을 추적합니다.
- **YOLO Seg 장애물 회피 매핑**: `best_seg.pt`(`plant_scan_core.py`, `swing_check_seg.py`)로 경기장 위 나무(`tree`)·암초(`rock`) 장애물을 세그멘테이션해 `450×450mm` 평면 마스크(`locked_plants.json`)로 투영하고, 3D 씬 배치 및 로봇 스윙·경로 가시선(LOS) 안전 검사에 반영합니다.

### 2) 양손 MediaPipe 제스처 & M0609 협동로봇 타격 제어
- **왼손 고정 조이스틱 Rz 조준**: 기준점 좌/우 이동으로 말렛 조준각(`Rz`)을 연속 제어하며, 중앙 데드존 또는 주먹 쥐기 시 즉시 정지(HOLD)합니다.
- **오른손 차징 & 3단계 Ry 진자 스윙**: 주먹 유지 시간(`0.5s ~ 2.2s`)으로 파워(5단계 레벨)를 충전하고 손을 펴면 `DR_TOOL` 기준 `백스윙 → Z 하강 → Ry 회전 타격`을 수행합니다.
- **안전/특이점 가드**: 관절(J3, J5, J6) 특이점, 작업 반경(`min_reach_mm ~ max_reach_mm`), 안전 다각형, 장애물 스윙 궤적 및 F/T 임팩트 피크(`get_tool_force()`)를 실시간 검증하며 `R` 키로 안전 홈 포즈(`home_joint`) 복귀를 지원합니다.

### 3) 자율 대결 AI (`AI_VS_HUMAN` / `AI_SOLO`) & MongoDB 동기화
- **거시 전략 + 결정론적 기하/물리 보정**: `ai_strategy_node`가 GPT-4o로 거시 전술(`PASS_GATE`, `SPARK_ATTACK`, `DEFENSIVE_POSITIONING`)을 결정하고, `trajectory_math.py`가 게이트 진입점, 장애물 우회 경로(LOS), 마찰 보정(`compute_friction_factor`) 기반 타격 각도와 파워를 산출합니다.
- **실시간 경기 기록**: `game_db_node`가 `/game/state`, `/vision/field_scan`, `/game/event`를 MongoDB 5대 컬렉션(`games`, `ai_decisions`, `field_scans`, `robot_logs`, `score_events`)에 비동기 적재합니다.

### 4) AI 음성 심판·캐스터 '로키(ROKEY)'
- **한국어 KWS & 노이즈 억제**: `sherpa-onnx` Zipformer 기반 한국어 호출어 **`"안녕하세요"`**를 1순위로 사용하며(미설치 시 `OpenWakeWord` `"헬로 로키"` 폴백), `AudioNoiseFilter`(HPF + 적응형 Wiener 억제)와 VAD + Whisper STT로 음성 질의를 인식합니다.
- **DB Tool Calling & 실시간 중계**: `gateball_agent_node`가 MongoDB 조회·기하 분석 도구를 호출해 답변하고, `/game/event` 경기 상황을 우선순위 큐 기반 Edge TTS로 중계합니다.
- **Barge-in & 연속 대화(Follow-up)**: 발화 중 `"로키 취소"` 또는 PTT/호출어 개입 시 32자리 hex 토큰 세션으로 안전하게 발화를 중단하며, AI 답변이 질문(`?`)으로 끝나면 호출어 없이 후속 발화를 자동 대기합니다.

### 5) 3D 게임 UI, 캐릭터 연출 & 시뮬레이션 모드
- **3종 3D 캐릭터**: 김사장(`papa64_rig.py`), 이경영(`boss_lee_rig.py`), 카리나(`karina_rig.py` `.glb` 스키닝 애니메이션 및 나이스샷 컷인 오버레이) 지원.
- **하드웨어 없는 테스트 모드**: `pc_sim.py` 기반 PC 시뮬레이션, `mock_test.launch.py`(대시보드 + 에이전트), `robot_dry_run:=true`를 지원합니다.

---

## 2. 프로젝트 구조 (Directory Structure)

```text
gateball/
├── gameqt/                                 # PyQt5 + PyVista 기반 3D 게이트볼 게임 클라이언트
│   ├── pys/
│   │   ├── game.py                         # 3D 게이트볼 단독 실행 메인 윈도우
│   │   ├── game_config.py                  # 공 물리, 수동 대기시간(3.0s), 카메라/안전 마진 상수
│   │   ├── lobby_ui_mixin.py               # 로비 화면 UI
│   │   ├── setup_page_mixin.py             # 경기장/카메라/게이트 설정 위저드
│   │   ├── setup_wizard_mixin.py           # 단계별 캘리브레이션 위저드
│   │   ├── play_scene_mixin.py             # 3D 플레이 씬 및 타격 연출
│   │   ├── play_loop_mixin.py              # 실시간 프레임/상태 루프 및 정지(Settle) 판정
│   │   ├── turn_rules_mixin.py             # 듀얼캠 융합, 궤적 필터링, 게이트/턴 규칙 판정
│   │   ├── vision_terrain_mixin.py         # RealSense Depth 지형 스캔 및 호모그래피 정합
│   │   ├── cam2_ball_detector.py           # CAM2 대각선 ROI 기반 고속 공·게이트 검출
│   │   ├── plant_scan_core.py / _mixin.py / _worker.py  # YOLO Seg 장애물 스캔/저장
│   │   ├── swing_check_seg.py              # 세그멘테이션 마스크 기반 스윙 경로 검증
│   │   ├── depth_roi.py                    # Depth ROI 워핑 및 노이즈 마스킹
│   │   ├── input_camera_mixin.py           # 키보드(한/영)·마우스 휠 입력 및 시점 제어
│   │   ├── camera_dialogs.py               # 웹캠/RealSense 수신 및 보정/디버그 다이얼로그
│   │   ├── assets_3d.py / ply_builder.py / scenery_3d.py  # 3D 메쉬/배경 로더
│   │   └── papa64_rig.py / boss_lee_rig.py / karina_rig.py  # 캐릭터 리깅/애니메이션
│   ├── models/best_seg.pt                  # YOLO 세그멘테이션 가중치(나무/암초)
│   ├── plys/                               # 공, 게이트, 골폴, 지형, 캐릭터 3D 모델(.ply)
│   ├── jsons/                              # 듀얼 카메라, 식물 장애물, 게임/게이트 잠금 설정 JSON
│   ├── npys/                               # 450mm 경기장 코너 및 호모그래피/아핀 행렬(.npy)
│   └── images/ / music/                    # UI 이미지 및 효과음/배경음악(.wav)
│
├── tests/                                  # pytest 단위/통합 테스트 스위트 (17개 파일)
│
└── cobot2_ws/                              # ROS 2 워크스페이스
    ├── docker-compose.yml                  # MongoDB 7 컨테이너 정의
    ├── .env                                # OpenAI API Key 및 MongoDB 접속 환경 변수
    └── src/
        ├── gateball_msgs/                  # ROS 2 커스텀 메시지·서비스·액션 인터페이스
        │   ├── msg/                        # GameState, FieldScan, ShotCommand, AgentStatus
        │   ├── srv/                        # AskAgent (+ Legacy: TriggerScan)
        │   └── action/                     # (+ Legacy: StrikeBall)
        │
        ├── gateball_core/                  # 백엔드 핵심 ROS 2 패키지
        │   ├── config/
        │   │   ├── field_config.yaml       # 450×450mm 좌표, M0609 캘리브레이션·TCP·안전 한계
        │   │   └── cyclonedds.xml          # CycloneDDS 다중 Participant 설정
        │   ├── launch/                     # gateball.launch.py, nodes.launch.py, mock_test.launch.py
        │   └── gateball_core/
        │       ├── game_db_node.py         # /game/state, /vision/field_scan, /game/event -> MongoDB
        │       ├── ai_strategy_node.py     # GPT-4o 전술 + 기하/마찰 보정 샷 + 턴 예약
        │       ├── motion_control_node.py  # M0609 제스처 조그·정렬·3단계 스윙 및 F/T 로그
        │       ├── self_motion_preflight.py# 오프라인 기하 안전 사전 검증 및 AI_SOLO 가드
        │       ├── db/
        │       │   ├── mongo_handler.py    # MongoDB 5대 컬렉션 CRUD 및 인덱스
        │       │   └── seed_mock_data.py   # 테스트용 Mock 데이터 시딩 스크립트
        │       └── physics/
        │           └── trajectory_math.py  # 조준각, LOS, 장애물 우회, 안전 다각형 계산
        │
        ├── gateball_agent/                 # AI 심판·캐스터 '로키(ROKEY)' ROS 2 패키지
        │   ├── launch/agent.launch.py
        │   └── gateball_agent/             # main.py, agent.py, tools.py, conversation.py, event_manager.py, tts.py
        │
        ├── gateball_gui/                   # 통합 PyQt5 GUI + 음성/제스처 + ROS 2 브리지 패키지
        │   ├── launch/gui.launch.py
        │   ├── resource/hello_rokey_8332_32.tflite  # OpenWakeWord 폴백 모델
        │   └── gateball_gui/
        │       ├── main_app.py             # 3D 게임창 + ROKEY 도킹/오버레이 + 제스처 창 통합
        │       ├── ros_bridge.py           # ROS 2 Spin & Depth 전용 스레드 분리 브리지
        │       ├── korean_wake.py          # sherpa-onnx 기반 한국어 호출어("안녕하세요") 감지기
        │       ├── voice_worker.py         # AudioNoiseFilter + KWS + VAD + Whisper STT 워커
        │       ├── gesture_worker.py       # 양손 MediaPipe 제스처 조이스틱/스윙 워커
        │       ├── hand_detector.py        # 제스처 감지 유틸리티
        │       ├── arena_calibration.py    # 경기장 4점 영점 보정 UI
        │       ├── pc_sim.py               # 하드웨어 없는 PC 시뮬레이션 모드
        │       └── ui/                     # 대시보드, 제스처 창, 자가대화 오버레이, 말풍선
        │
        ├── doosan-robot2/                  # 두산 협동로봇 ROS 2 드라이버·브링업(dsr_bringup2)
        ├── onrobot-ros2/                   # OnRobot RG2 그리퍼 드라이버 패키지
        └── cobot2/                         # 초기 프로젝트 베이스 패키지
```

---

## 3. 노드 및 스레드 아키텍처 (Node & Thread Architecture)

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                   [Frontend Process] gateball_gui (gui_app)                 │
│  - PyQt5 Main Thread: 3D 게임(gameqt) + ROKEY 도킹/말풍선 + 제스처 오버레이 │
│  - RosBridgeThread:                                                         │
│      ├─ gateball_gui_node       (게임 상태/제스처/로봇/에이전트 토픽 & Ask) │
│      └─ gateball_gui_depth_node (RealSense Depth/CameraInfo 전용 비블로킹)  │
│  - VoiceWorker (QThread): AudioNoiseFilter -> KWS("안녕하세요") -> STT     │
│  - GestureWorker (QThread): MediaPipe 양손 추적 -> /gesture_rz, _swing      │
└───────────────────┬───────────────────────────────────────┬─────────────────┘
                    │ ROS 2 Topics / Service                │ /agent/ask, /agent/command
                    ▼                                       ▼
┌────────────────────────────────────────┐   ┌────────────────────────────────┐
│       [Backend] gateball_core          │   │  [Voice AI] gateball_agent     │
│  - gateball_db_node                    │   │  - gateball_agent_node         │
│  - ai_strategy_node                    │   │    (GPT-4o + DB Tool Calling)  │
│  - motion_control_node ──► dsr_bringup2│   │    (PriorityQueue + Edge TTS)  │
└───────────────────┬────────────────────┘   └──────────────┬─────────────────┘
                    │                                       │
                    └───────────────► MongoDB ◄─────────────┘
                                  (gateball_mongodb)
```

### 실행 노드 목록

| 패키지 | 노드명 (`name`) | 실행 파일 | 역할 |
| :--- | :--- | :--- | :--- |
| `gateball_core` | `gateball_db_node` | `game_db_node` | `/game/state`, `/vision/field_scan`, `/game/event` 구독 후 MongoDB 동기화 |
| `gateball_core` | `ai_strategy_node` | `ai_strategy_node` | AI 턴 감지, GPT-4o 전술 + `trajectory_math` 계산 후 `/hri/shot_command` 발행 |
| `gateball_core` | `motion_control_node` | `motion_control_node` | M0609 조그·정렬·3단계 스윙, 특이점/안전 구역 가드, F/T 로그 기록 |
| `gateball_agent` | `gateball_agent_node` | `agent_node` | `/agent/ask` 서비스 서빙, `/game/event` 중계, Barge-in 지원 TTS 워커 |
| `gateball_gui` | `gateball_gui_node` | `gui_app` | GUI ↔ 백엔드/에이전트 토픽·서비스 브리지 |
| `gateball_gui` | `gateball_gui_depth_node` | `gui_app` (내부 스레드) | RealSense Depth 및 `CameraInfo` 전용 수신 (제어 토픽 블로킹 방지) |
| 외부 드라이버 | `dsr_bringup2` / `realsense2_camera` | - | 두산 M0609 제어기 브링업 및 RealSense RGB-D 스트림 제공 |

---

## 4. ROS 2 인터페이스 명세 (Topics · Services · Actions)

### 4.1 토픽 (Topics)

| 영역 | 토픽명 | 타입 | Publisher → Subscriber | 설명 |
| :--- | :--- | :--- | :--- | :--- |
| **게임/비전** | `/game/state` | `gateball_msgs/msg/GameState` | `gui` → `db`, `ai`, `motion` | 게임 ID, 모드(`PRACTICE`/`AI_VS_HUMAN`/`AI_SOLO`), 상태, 턴, 점수, 난이도 |
| **게임/비전** | `/vision/field_scan` | `gateball_msgs/msg/FieldScan` | `gui` → `db`, `ai`, `motion` | 공/게이트 3D 좌표(`arena_mm`), 인바운드 여부, 게이트 각도 스냅샷 |
| **게임/비전** | `/game/event` | `std_msgs/msg/String` | `gui`, `ai` → `db`, `agent` | 게이트 통과, 골폴 명중, 샷 결과 등 JSON/문자열 이벤트 (DB 기록 + TTS 해설) |
| **게임/비전** | `/self_test/strategy_commentary` | `std_msgs/msg/String` | `ai` → `gui` | AI 자율 전략 결정 코멘터리 전달 |
| **로봇/제스처** | `/hri/shot_command` | `gateball_msgs/msg/ShotCommand` | `ai`, `gui` → `motion`, `gui` | 타격 각도(`aim_deg`), 파워(`power_percent`), 발신자 및 플레이어 ID |
| **로봇/제스처** | `/gesture_rz` | `std_msgs/msg/Float32` | `gui` → `motion` | 왼손 조이스틱 기반 목표 조준 오프셋 각도 |
| **로봇/제스처** | `/gesture_swing` | `std_msgs/msg/Float32` | `gui` → `motion` | 오른손 차징 완료 후 스윙 각도 명령 (`15° ~ 35°`) |
| **로봇/제스처** | `/robot/align_request` | `std_msgs/msg/String` | `gui` → `motion` | 공 뒤 정렬 또는 `TERRAIN_SCAN` 포즈 이동 요청 |
| **로봇/제스처** | `/target_xy` | `geometry_msgs/msg/Point` | 외부/테스트 → `motion` | 지정 베이스 좌표 이동 및 중앙 유도 정렬 요청 |
| **로봇/제스처** | `/recover_home` | `std_msgs/msg/Bool` | `gui` → `motion` | 특이점/충돌 경고 시 안전 홈 포즈(`home_joint`) 복귀 트리거 |
| **로봇 피드백** | `/robot/status` | `std_msgs/msg/String` | `motion` → `gui` | 로봇 상태(`IDLE`, `MOVING`, `ALIGNING`, `READY_FOR_GESTURE`, `BLOCKED`, `ERROR`) JSON |
| **로봇 피드백** | `/robot/aim_feedback` | `std_msgs/msg/String` | `motion` → `gui` | 실제 로봇 Yaw/게임 조준각(`aim_deg`), 조깅·정렬 완료 여부 동기화 JSON |
| **로봇 피드백** | `/robot/rz` | `std_msgs/msg/Float32` | `motion` → `gui` | 현재 로봇 베이스 XY 기준 말렛 Yaw 각도 |
| **로봇 피드백** | `/robot_busy` | `std_msgs/msg/Bool` | `motion` → `gui` | 로봇 모션 점유 상태 (GUI 제스처 입력 및 턴 정지 판정 홀드용) |
| **로봇 피드백** | `/gesture_warning`, `/singularity_alert` | `std_msgs/msg/String` | `motion` → `gui` | 작업반경 초과·식물 충돌 차단·관절 특이점 경고 메시지 |
| **AI 에이전트** | `/agent/status` | `gateball_msgs/msg/AgentStatus` | `agent` → `gui` | 에이전트 상태(`IDLE`, `THINKING`, `SPEAKING`, `ERROR`, `BARGE_ACK`) |
| **AI 에이전트** | `/agent/command` | `std_msgs/msg/String` | `gui` → `agent` | 제어 명령 (`BARGE_IN:<32hex>`, `CANCEL_TTS`, `RESET_MEMORY`, `SET_VOLUME:<0-100>`) |
| **AI 에이전트** | `/agent/ui_command` | `std_msgs/msg/String` | `agent` → `gui` | LLM Tool 호출 결과에 따른 UI 제어 명령 JSON |
| **센서(Depth)** | `/camera/.../depth/image_*`, `.../camera_info` | `sensor_msgs/Image`, `CameraInfo` | `realsense2_camera` → `gui_depth_node` | RealSense Depth 프레임 및 카메라 내부 파라미터 (`qos_profile_sensor_data`) |

### 4.2 서비스 (Services)

| 서비스명 | 타입 | Server ← Client | 설명 |
| :--- | :--- | :--- | :--- |
| `/agent/ask` | `gateball_msgs/srv/AskAgent` | `gateball_agent_node` ← `gui` | 사용자 음성(`VOICE:<token>`) 또는 텍스트 질의 처리 및 LLM 답변 반환 |

### 4.3 Legacy / Reserved 인터페이스 (`gateball_msgs`)
초기 설계 시 정의된 아래 인터페이스는 메시지 패키지에 보존되어 있으나, **제스처 제어의 실시간성 확보 및 AI/수동 타격 경로 통합·비동기 데드락 회피**를 위해 현행 시스템에서는 Topic 기반(`/hri/shot_command`, `/vision/field_scan`)으로 대체되어 사용되지 않습니다.
- `gateball_msgs/action/StrikeBall.action` *(Legacy/Unused)*
- `gateball_msgs/srv/TriggerScan.srv` *(Legacy/Unused)*

---

## 5. 안전 설계 및 좌표계 규약 (Safety & Coordinates)

- **좌표 변환**: 게임 좌표 `arena_mm` (`[-225, +225]`)는 [field_config.yaml](cobot2_ws/src/gateball_core/config/field_config.yaml)의 4모서리 실측(`base_corners_mm`)을 이용해 호모그래피 변환으로 로봇 베이스 `base_mm`에 매핑됩니다.
- **오프라인 & 런타임 가드**:
  - [self_motion_preflight.py](cobot2_ws/src/gateball_core/gateball_core/self_motion_preflight.py): 공 위치, 정렬 좌표, Z 하한(`z_min_limit_mm=250.0`), 작업 반경(`180~820mm`) 사전 검증.
  - `motion_control_node`: J3/J5/J6 특이점 임계치 감시, `expanded_safe_polygon` 경계 체크, `locked_plants.json` 장애물 스윙 궤적 차단.
  - `AI_SOLO` 가드: `GATEBALL_ALLOW_SOLO_MOTION=true`일 때만 실물 모션 허용(기본 차단).

---

## 6. 트러블슈팅 및 설계 의사결정 (Troubleshooting & Engineering Decisions)

### 1) PyQt5 × OpenCV Qt 플랫폼 플러그인 충돌 (`SIGABRT -6`)
- **문제**: `opencv-contrib-python`이 자체 번들 `cv2/qt/plugins` 경로로 `QT_QPA_PLATFORM_PLUGIN_PATH`를 덮어써, PyQt5(`xcb`) 창 실행 시 `SIGABRT(-6)`로 비정상 종료됨.
- **원인**: Qt 라이브러리 버전이 다른 OpenCV 내장 Qt 플러그인이 우선 로드됨.
- **해결**: [main_app.py](cobot2_ws/src/gateball_gui/gateball_gui/main_app.py) 최상단에서 `QLibraryInfo.location(QLibraryInfo.PluginsPath)`를 조회해 시스템 PyQt5 플러그인 경로로 강제 복원.

### 2) RealSense Depth 블로킹 완화, 고정 Z 높이 전환 및 조준 싱크 한계
- **문제**: ① 초기에는 RealSense Depth 기반 유동 타격 높이(`use_depth_surface_z`)를 시도했으나 센서 노이즈·오차로 타격 높이가 흔들렸고, ② 무거운 Depth 이미지 회전·EMA 콜백이 GUI ROS 스핀을 점유해 제스처 조준이 끊기는 현상이 발생함.
- **해결**:
  - 타격 Z 높이는 실측 고정값(`z_floor_base_mm: 335.0`, `use_depth_surface_z: false`)으로 고정해 타격 일관성을 확보하고, Depth 구독은 **초기 경기장 세팅 시 3D 지형 메쉬 스캔** 용도로 유지함.
  - [ros_bridge.py](cobot2_ws/src/gateball_gui/gateball_gui/ros_bridge.py)에서 `gateball_gui_depth_node`와 전용 스레드를 분리해 제어·조준 토픽 수신 블로킹을 제거함.
- **한계**: 스레드 분리로 끊김은 크게 줄었으나, 제스처 조준은 `dsr.jog` 속도 제어 가감속과 `/gesture_rz` → `/robot/aim_feedback` 토픽 왕복 지연을 거치는 비동기 폐루프 구조이므로 GUI 화살표와 실물 로봇 간 미세한 실시간 싱크 편차가 남아 있음.

### 3) 플랜지 기준 TCP(`tool_base_tcp`) 전환 및 짐벌락(`Ry=180°`) 해법
- **문제**: 말렛 끝(`z = 238.0mm`)을 TCP로 등록해 멀리서 조준 회전(`Rz`)이나 스윙을 수행하면, 말렛 끝을 기준으로 플랜지·손목이 `238mm` 반경으로 크게 공전하면서 관절 변위가 급증하고 J5 손목 특이점 및 작업 반경 한계에 빈번히 걸림.
- **해결**:
  - [field_config.yaml](cobot2_ws/src/gateball_core/config/field_config.yaml)에서 TCP를 **플랜지 기준 `[0, 0, 0]`(`tool_base_tcp`)**으로 두고 `DR_TOOL` 상대 `Ry` 진자 스윙(`_execute_3stage_movel_swing`)을 수행함. 플랜지가 회전축 피벗 역할만 하므로 관절 변위와 특이점을 최소화하고 원하는 스윙 각도를 안정적으로 구현함(말렛 길이 `238mm`는 `z_floor_base_mm`와 스윙 안전 반경 계산에 별도 반영).
  - `Ry=180°` 수직 하향 자세에서 발생하는 ZYZ 오일러(`Rx`/`Rz`) 짐벌락 모호성은 `_zyz_to_base_yaw_deg`([motion_control_node.py](cobot2_ws/src/gateball_core/gateball_core/motion_control_node.py))로 회전행렬 1열(툴 X축)을 베이스 XY 평면에 직접 투영해 해결함.

### 4) 탑뷰 가려짐(Occlusion) & 반사광 오인식 → 듀얼캠 융합 및 스파이크 필터
- **문제**: 단일 탑뷰 카메라(`CAM1`)는 로봇 암이 경기장 위로 진입하면 공을 가리고, 조명 반사광·게이트 프레임에서 공 오검출이 빈번히 발생함.
- **해결**: 측면 대각선 웹캠(`CAM2`, `Cam2BallDetector`)을 추가해 사전 캘리브레이션된 ROI/게이트 마진(`GATE_MARGIN=15`)으로 공을 추적·융합하고, `TRACK_SPIKE_JUMP_MM(26mm)` 기반 궤적 스파이크 필터링([turn_rules_mixin.py](gameqt/pys/turn_rules_mixin.py))을 적용함.

### 5) 턴 조기 전환 및 AI 중복 타격 사고 방지
- **문제**: 로봇이 타격 후 미처 복귀하기 전에 공 정지 판정이 내려져 다음 턴으로 넘어가거나, `/game/state` 재발행 시 AI가 동일 턴에 중복 샷/프롬프트를 처리하는 문제 발생.
- **해결**:
  - `play_loop_mixin.py`의 `WAIT_SETTLE` 단계에서 `/robot/status` 및 `/robot_busy`를 감시해 로봇 복귀 전까지 공 정지 판정을 홀드함.
  - `ai_strategy_node.py`는 MongoDB `WriteConcern(w="majority", j=True)` 기반 `ai_shot_dispatches` 턴 예약 + `LIVE_SCAN_MAX_AGE_SEC(1.5s)` 신선도 검증을 거치고, `motion_control_node.py`는 `_executed_ai_turns`로 이중 차단함.

### 6) 단일 호스트 다중 노드 DDS & ROS 2 Launch 스코프 이슈
- **문제**: 로컬 호스트 1대에 10여 개 이상의 ROS 2 Participant(`dsr_bringup2`, `realsense2_camera`, 백엔드·GUI 노드)와 대용량 Depth 토픽이 동시에 동작할 때 디스커버리 불안정 우려가 있었으며, `nodes.launch.py`에서 `GroupAction(scoped=True)` 사용 시 `dsr_bringup2`의 `OnProcessExit` 시점에 `LaunchConfiguration('name')`이 소멸하는 오류 발생.
- **해결**: [cyclonedds.xml](cobot2_ws/src/gateball_core/config/cyclonedds.xml)에 `MaxAutoParticipantIndex=256`을 적용(`use_cyclone_config` 옵션)하고, [nodes.launch.py](cobot2_ws/src/gateball_core/launch/nodes.launch.py)는 `GroupAction(scoped=False)`를 유지해 런치 컨텍스트 소멸을 방지함.

### 7) 한국어 웨이크워드 전환 & Barge-in 레이스 컨디션 방지
- **문제**: 실내 소음 환경에서 호출어 오검출이 잦았고, AI가 말하는 도중 사용자가 끼어들기(Barge-in)를 하면 이전 TTS 큐가 뒤늦게 재생되거나 만료된 음성 세션 응답이 섞이는 레이스 컨디션이 발생함.
- **해결**:
  - [korean_wake.py](cobot2_ws/src/gateball_gui/gateball_gui/korean_wake.py)의 `sherpa-onnx` 한국어 KWS(`"안녕하세요"`)를 1순위로 적용하고(`OpenWakeWord` `"헬로 로키"`는 폴백), `AudioNoiseFilter`로 저주파·배경 소음을 억제함.
  - [gateball_agent/main.py](cobot2_ws/src/gateball_agent/gateball_agent/main.py)에서 `BARGE_IN:<32hex token>` 세션 토큰으로 현재 발화·대기 큐를 즉시 드레인하고, 일치하는 `VOICE:<token>` 질의만 응답·발화하도록 동기화함.

---

## 7. 사전 준비, 실행 및 테스트 가이드 (Setup, Run & Tests)

### 7.1 필수 환경 & 변수 설정 (`cobot2_ws/.env`)
- **Ubuntu 24.04 + ROS 2** (`Python 3.12`), **Docker & Docker Compose** (MongoDB 7)
- **오디오 재생기 (TTS용)**: `ffplay` (`ffmpeg`), `mpg123`, `cvlc` 중 1개 이상

`cobot2_ws/.env` 파일에 아래 항목을 설정합니다 (`OPENAI_API_KEY`가 없으면 AI 전략/로키 에이전트는 Fallback 모드로 동작).
```env
OPENAI_API_KEY=sk-...

MONGO_INITDB_ROOT_USERNAME=gateball
MONGO_INITDB_ROOT_PASSWORD=gateball_pw
MONGO_DB_NAME=gateball
MONGO_PORT=27017
MONGO_URI=mongodb://gateball:gateball_pw@localhost:27017/gateball?authSource=admin
```
- 선택 환경 변수: `EDGE_TTS_VOICE` (기본 `ko-KR-SunHiNeural`), `EDGE_TTS_RATE` (기본 `+15%`), `GESTURE_CAMERA_INDEX`, `KOREAN_WAKE_THRESHOLD` (기본 `0.28`), `GATEBALL_ALLOW_SOLO_MOTION` (기본 `false`)

### 7.2 사전 준비 및 빌드
1. **MongoDB 실행**:
   ```bash
   cd /home/ubuntu/gateball/cobot2_ws
   docker compose up -d
   # (선택) 테스트용 Mock 데이터 적재
   python3 /home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/db/seed_mock_data.py --reset
   ```
2. **한국어 호출어 모델 사전 준비 (최초 1회, 선택)**:
   ```bash
   python3 /home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/korean_wake.py --prepare-only
   ```
3. **ROS 2 워크스페이스 빌드**:
   ```bash
   cd /home/ubuntu/gateball/cobot2_ws
   colcon build --symlink-install
   source install/setup.bash
   ```

### 7.3 실행 방법 (How to Run)
- **통합 실행 (기본: 로봇 드라이버 OFF)**:
  ```bash
  ros2 launch gateball_core gateball.launch.py
  ```
- **실물 M0609 + RealSense 연동 실행**:
  ```bash
  ros2 launch gateball_core gateball.launch.py \
    use_robot:=true use_robot_bringup:=true robot_mode:=real robot_host:=192.168.1.100
  ```
- **가상 로봇(`virtual`) 연동 실행**:
  ```bash
  ros2 launch gateball_core gateball.launch.py \
    use_robot:=true use_robot_bringup:=true robot_mode:=virtual robot_host:=127.0.0.1
  ```
- **드라이런(Dry-run) 테스트**:
  ```bash
  ros2 launch gateball_core gateball.launch.py \
    use_realsense:=false use_robot:=true robot_dry_run:=true use_robot_bringup:=false
  ```
- **하드웨어 없는 경량 대시보드 + ROKEY 테스트**:
  ```bash
  ros2 launch gateball_core mock_test.launch.py
  ```
- **컴포넌트별 개별 실행**:
  ```bash
  ros2 launch gateball_core nodes.launch.py use_robot:=false use_robot_bringup:=false
  ros2 launch gateball_gui gui.launch.py mode:=auto
  ros2 launch gateball_agent agent.launch.py enable_tts:=true
  ```
- **3D 게임 단독 실행 (ROS 2 패널 제외)**:
  ```bash
  python3 /home/ubuntu/gateball/gameqt/pys/game.py
  ```

### 7.4 주요 런치 인자 요약 (`gateball.launch.py`)

| 인자명 | 기본값 | 설명 |
| :--- | :--- | :--- |
| `use_cyclone_config` | `true` | `gateball_core/config/cyclonedds.xml` 적용 여부 |
| `use_realsense` | `true` | `realsense2_camera` 런치 포함 여부 |
| `use_db` | `true` | `game_db_node` (MongoDB 동기화) 실행 여부 |
| `use_ai` | `true` | `ai_strategy_node` (AI 턴 전략 노드) 실행 여부 |
| `use_robot` | `false` | `motion_control_node` 실행 여부 (`nodes.launch.py` 직접 실행 시 기본 `true`) |
| `robot_dry_run` | `false` | 실제 로봇 명령 전송 없이 모션 로직만 시뮬레이션 |
| `use_robot_bringup` | `false` | `dsr_bringup2` 실행 여부 (`nodes.launch.py` 직접 실행 시 기본 `true`) |
| `robot_mode` / `robot_host` | `real` / `''` | `real`(기본 `192.168.1.100`) 또는 `virtual`(기본 `127.0.0.1`) |
| `use_agent` / `llm_model` | `true` / `gpt-4o` | 로키 AI 에이전트 실행 여부 및 OpenAI 모델명 |
| `enable_tts` / `tts_voice` | `true` / `ko-KR-SunHiNeural` | Edge TTS 음성 출력 활성화 및 목소리 설정 |
| `use_gui` / `mode` | `true` / `auto` | GUI 실행 여부 및 모드(`auto`: 3D게임+도킹, `game`: 통합강제, `dashboard`: 경량 패널) |

### 7.5 테스트 및 오프라인 안전 검증
- **전체 단위/통합 테스트 실행 (`tests/` 17종)**:
  ```bash
  cd /home/ubuntu/gateball
  pytest tests/
  ```
- **오프라인 로봇 기하 안전 사전 검증 (`self_motion_preflight.py`)**:
  ```bash
  python3 -m gateball_core.self_motion_preflight \
    --config /home/ubuntu/gateball/cobot2_ws/src/gateball_core/config/field_config.yaml \
    --ball 0 0 --aim 0
  ```

---

## 8. 조작 방법 및 주요 설정 파일

- **키보드 / 마우스 (`input_camera_mixin.py`)**: `A`/`D`(한글 `ㅁ`/`ㅇ`) 조준 회전, `S`/`Space`(한글 `ㄴ`) 타격, `Enter` 가상 샷, 방향키/`+`/`-`/휠 카메라 제어
- **양손 제스처 (`gesture_worker.py`)**: 왼손 조이스틱으로 `Rz` 조준, 오른손 주먹 `0.5s~2.2s` 홀드 후 손 펴기로 5단계 스윙, `R` 키로 안전 홈 복귀
- **음성 비서 ROKEY**: `"안녕하세요"` 호출 (폴백 `"헬로 로키"`) 또는 PTT 버튼, 발화 중단 시 `"로키 취소"` 발화
- **주요 설정 파일**:
  - 경기장/로봇 캘리브레이션: [field_config.yaml](cobot2_ws/src/gateball_core/config/field_config.yaml)
  - 3D 게임 물리/대기시간 (`MANUAL_MOVE_WAIT_SEC = 3.0` 등): [game_config.py](gameqt/pys/game_config.py)
  - CycloneDDS 프로파일: [cyclonedds.xml](cobot2_ws/src/gateball_core/config/cyclonedds.xml)
