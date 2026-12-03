# M0609 미니 게이트볼 게임 시스템 (Mini Gateball System)

두산로보틱스 **M0609 협동로봇**, **RealSense RGB-D / 듀얼 웹캠 비전**, **PyQt5 + PyVista 3D 게임 UI**, **MediaPipe 양손 제스처 제어**, **AI 음성 캐스터 '로키(ROKEY)'**, 그리고 **GPT-4o 기반 자율 대결 AI**가 통합된 ROS 2 기반 피지컬 아케이드 게이트볼 프로젝트입니다.

---

## 1. 프로젝트 구조 (Directory Structure)

```text
gateball/
├── gameqt/                                 # PyQt5 + PyVista 기반 3D 게이트볼 게임 클라이언트
│   ├── pys/
│   │   ├── game.py                         # 3D 게이트볼 단독 실행 메인 윈도우 (SandGolfGameWindow)
│   │   ├── game_config.py                  # 공 물리 연출, 수동 대기시간, 카메라/조작, 안전 반경 설정
│   │   ├── lobby_ui_mixin.py               # 로비 화면 UI
│   │   ├── setup_page_mixin.py             # 경기장/카메라/게이트 설정 위저드
│   │   ├── play_scene_mixin.py             # 3D 플레이 씬 및 타격 연출
│   │   ├── turn_rules_mixin.py             # 게이트볼 턴/점수/규칙 판정
│   │   ├── vision_terrain_mixin.py         # RealSense/웹캠 기반 공 추적 및 3D 지형 스캔
│   │   ├── input_camera_mixin.py           # 키보드(한/영)·마우스 휠 입력 및 시점 카메라 제어
│   │   ├── camera_dialogs.py               # 웹캠/RealSense 수신 및 보정 다이얼로그
│   │   ├── assets_3d.py / scenery_3d.py    # 3D 메쉬/배경 로더
│   │   └── papa64_rig.py / goat_rig.py     # 캐릭터 및 관전 리깅 애니메이션
│   ├── plys/                               # 공, 게이트, 골폴, 지형, 캐릭터 3D 모델(.ply)
│   ├── jsons/                              # 듀얼 카메라, 게임 설정, 게이트 잠금 설정 JSON
│   ├── npys/                               # 450mm 경기장 코너 및 호모그래피 행렬(.npy)
│   ├── images/                             # 아이콘 및 UI 이미지
│   └── music/                              # 배경음악/효과음(.wav)
│
├── robot_motion/                           # 독립 실행형 제스처/모션 테스트 스크립트
│   ├── motion.py                           # M0609 TCP/특이점 보호/3단계 movel 스윙 제어 노드
│   └── GUI.py                              # 양손 MediaPipe 제스처 조이스틱 & 스윙 퍼블리셔 GUI
│
└── cobot2_ws/                              # ROS 2 워크스페이스
    ├── docker-compose.yml                  # MongoDB 7 컨테이너 정의
    ├── .env                                # OpenAI API Key 및 MongoDB 접속 환경 변수
    ├── m0609.md / m0609_readme.md          # 초기 시스템 설계 및 참고 문서
    └── src/
        ├── gateball_msgs/                  # ROS 2 커스텀 메시지·서비스·액션 인터페이스
        │   ├── msg/                        # GameState, FieldScan, ShotCommand, AgentStatus
        │   ├── srv/                        # AskAgent, TriggerScan
        │   └── action/                     # StrikeBall
        │
        ├── gateball_core/                  # 백엔드 핵심 ROS 2 패키지
        │   ├── config/
        │   │   ├── field_config.yaml       # 450x450mm 경기장 좌표, M0609 캘리브레이션·TCP·안전 한계
        │   │   └── cyclonedds.xml          # CycloneDDS 설정
        │   ├── launch/
        │   │   ├── gateball.launch.py      # 전체 시스템 통합 런치 (nodes + gui)
        │   │   ├── nodes.launch.py         # 백엔드 노드(DB, AI, 로봇, 에이전트, 센서/드라이버) 런치
        │   │   └── mock_test.launch.py     # 하드웨어 없이 에이전트+경량 대시보드 테스트 런치
        │   └── gateball_core/
        │       ├── game_db_node.py         # /game/state, /vision/field_scan, /game/event -> MongoDB 동기화
        │       ├── ai_strategy_node.py     # AI 턴 GPT-4o 거시 전술 + 기하/마찰 보정 샷 생성
        │       ├── motion_control_node.py  # M0609 제스처 조그·정렬·3단계 스윙 및 F/T 로그 제어
        │       ├── db/
        │       │   ├── mongo_handler.py    # MongoDB 5대 컬렉션 CRUD 및 인덱스 관리
        │       │   └── seed_mock_data.py   # 테스트용 Mock 데이터 시딩 스크립트
        │       └── physics/
        │           └── trajectory_math.py  # 조준각, 가시선(LOS), 파워, 안전 다각형 계산
        │
        ├── gateball_agent/                 # AI 심판·캐스터 '로키(ROKEY)' ROS 2 패키지
        │   ├── launch/agent.launch.py      # agent_node 단독 런치
        │   └── gateball_agent/
        │       ├── main.py                 # /agent/ask 서비스, /game/event 중계, TTS 우선순위 큐
        │       ├── agent.py                # GPT-4o + Tool Calling 오케스트레이터
        │       ├── tools.py                # MongoDB 경기 조회 및 기하/통계 분석 Tool 모음
        │       ├── conversation.py         # 6-turn 대화 메모리 및 유휴 롤백 관리
        │       ├── event_manager.py        # 경기 이벤트 문구 생성 및 큐 관리
        │       └── tts.py                  # Edge TTS 음성 합성 및 Barge-in 중단 지원 재생
        │
        ├── gateball_gui/                   # 통합 PyQt5 GUI + 음성/제스처 + ROS 2 브리지 패키지
        │   ├── launch/gui.launch.py        # gui_app 단독 런치
        │   ├── resource/
        │   │   └── hello_rokey_8332_32.tflite  # "헬로 로키" OpenWakeWord 모델
        │   └── gateball_gui/
        │       ├── main_app.py             # 3D 게임창 + 우측 ROKEY 도킹 패널 + 제스처 창 통합 실행
        │       ├── ros_bridge.py           # QThread 기반 ROS 2 토픽/서비스 브리지
        │       ├── voice_worker.py         # Wakeword + VAD + Whisper STT 워커
        │       ├── gesture_worker.py       # 양손 MediaPipe 제스처 조이스틱/스윙 워커
        │       ├── hand_detector.py        # 제스처 감지 유틸리티
        │       ├── arena_calibration.py    # 경기장 4점 영점 보정 UI
        │       └── ui/                     # 대시보드, 제스처 오버레이 창, 말풍선, QSS 스타일
        │
        ├── doosan-robot2/                  # 두산 협동로봇 ROS 2 드라이버·브링업(dsr_bringup2 등)
        ├── onrobot-ros2/                   # OnRobot RG2 그리퍼 제어 패키지
        └── cobot2/                         # 협동로봇 공통/유틸 패키지 모음
```

---

## 2. 시스템 아키텍처 및 ROS 2 통신 구조

```text
┌──────────────────────────────────────────────────────────────────────┐
│                   [Frontend] gateball_gui (gui_app)                  │
│  - gameqt 기반 3D 게이트볼 게임 + 우측 ROKEY 채팅/음성 도킹 패널     │
│  - MediaPipe 양손 제스처 워커 + OpenWakeWord("헬로 로키") & Whisper  │
└──────────────────┬─────────────────────────────┬─────────────────────┘
                   │ ROS 2 Topics / Service      │ /agent/ask, /agent/command
                   ▼                             ▼
┌──────────────────────────────────┐   ┌───────────────────────────────┐
│     [Backend] gateball_core      │   │  [Voice AI] gateball_agent    │
│  - game_db_node (상태/이벤트 저장)│   │  - GPT-4o + DB Tool Calling   │
│  - ai_strategy_node (AI 턴 계산) │   │  - /game/event 실시간 해설    │
│  - motion_control_node (M0609)   │   │  - Edge TTS (Barge-in 중단)   │
└──────────────────┬───────────────┘   └───────────────┬───────────────┘
                   │                                   │
                   └──────────────► MongoDB ◄──────────┘
                         (cobot2_ws/docker-compose.yml)
```

### 주요 ROS 2 토픽 / 서비스

| 구분 | 이름 | 타입 | 설명 |
| :--- | :--- | :--- | :--- |
| Topic | `/game/state` | `gateball_msgs/msg/GameState` | 게임 ID, 모드, 상태, 턴 번호, 현재 플레이어, 점수/게이트 진행도 |
| Topic | `/vision/field_scan` | `gateball_msgs/msg/FieldScan` | 공·게이트 3D 좌표 및 인바운드 여부 스냅샷 |
| Topic | `/game/event` | `std_msgs/msg/String` | 게이트 통과, 골폴 명중, 스파크 등 경기 이벤트 (DB 기록 + TTS 중계) |
| Topic | `/hri/shot_command` | `gateball_msgs/msg/ShotCommand` | AI 전략 노드 또는 입력 기반 타격 각도·파워 명령 |
| Topic | `/gesture_rz`, `/gesture_swing` | `std_msgs/msg/Float32` | 제스처 왼손 Rz 조준 회전 및 오른손 스윙 각도 명령 |
| Topic | `/robot/align_request`, `/recover_home` | `String`, `Bool` | 공 뒤 정렬 요청 및 로봇 안전 홈 복귀 요청 |
| Topic | `/robot/status`, `/robot/aim_feedback`, `/robot_busy`, `/singularity_alert` | `String`, `Bool` | 로봇 동작 상태, 조준각 동기화, 바쁨/특이점 경고 |
| Topic | `/agent/status`, `/agent/command` | `AgentStatus`, `String` | 로키 에이전트 상태 및 제어(`CANCEL_TTS`, `RESET_MEMORY`) |
| Service | `/agent/ask` | `gateball_msgs/srv/AskAgent` | 사용자 음성/텍스트 질의 및 로키 AI 답변 반환 |

---

## 3. 사전 준비 및 환경 설정

### 3.1 필수 소프트웨어
- **Ubuntu 24.04 + ROS 2** (`Python 3.12` 환경 기준 빌드)
- **Docker & Docker Compose** (MongoDB 7 컨테이너 실행용)
- **Python 주요 의존성**: `PyQt5`, `pyvista`, `pyvistaqt`, `opencv-python`, `mediapipe`, `numpy`, `pyyaml`, `pymongo`, `openai`, `edge-tts`, `sounddevice`, `scipy`, `openwakeword` (또는 `ai_edge_litert`)
- **오디오 재생기 (TTS용)**: `ffplay` (`ffmpeg`), `mpg123`, `cvlc` 중 1개 이상 설치 필요

### 3.2 환경 변수 설정 (`cobot2_ws/.env`)
`cobot2_ws/.env` 파일에 아래 항목이 설정되어 있어야 합니다. (`OPENAI_API_KEY`가 없으면 AI 전략/로키 에이전트는 Fallback 모드로 동작합니다.)

```env
OPENAI_API_KEY=sk-...

MONGO_INITDB_ROOT_USERNAME=gateball
MONGO_INITDB_ROOT_PASSWORD=gateball_pw
MONGO_DB_NAME=gateball
MONGO_PORT=27017
MONGO_URI=mongodb://gateball:gateball_pw@localhost:27017/gateball?authSource=admin
```

- 추가 선택 환경 변수:
  - `EDGE_TTS_VOICE` (기본: `ko-KR-SunHiNeural`), `EDGE_TTS_RATE` (기본: `+15%`)
  - `GESTURE_CAMERA_INDEX`: 제스처 인식에 사용할 특정 카메라 인덱스 지정

### 3.3 MongoDB 실행
```bash
cd /home/ubuntu/gateball/cobot2_ws
docker compose up -d
```

필요 시 테스트용 Mock 데이터를 적재할 수 있습니다:
```bash
python3 /home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/db/seed_mock_data.py --reset
```

### 3.4 ROS 2 워크스페이스 빌드
```bash
cd /home/ubuntu/gateball/cobot2_ws
# 사용 중인 ROS 2 환경 setup.bash를 먼저 source 하세요
colcon build --symlink-install
source install/setup.bash
```

---

## 4. 실행 방법 (How to Run)

모든 ROS 2 실행 전에는 워크스페이스 환경을 로드해야 합니다.
```bash
cd /home/ubuntu/gateball/cobot2_ws
source install/setup.bash
```

### 방법 A. 통합 실행 (`gateball.launch.py`) — 기본 권장
백엔드(`nodes.launch.py`)와 통합 GUI(`gui.launch.py`)를 한 번에 실행합니다.

1. **기본 실행 (로봇 드라이버 비활성화, AI/DB/에이전트/GUI 활성화)**
   ```bash
   ros2 launch gateball_core gateball.launch.py
   ```
   > 기본 인자: `use_realsense:=true`, `use_db:=true`, `use_ai:=true`, `use_agent:=true`, `use_gui:=true`, `use_robot:=false`, `use_robot_bringup:=false`, `mode:=auto`

2. **실제 두산 M0609 로봇 + RealSense 연동 실행**
   ```bash
   ros2 launch gateball_core gateball.launch.py \
     use_robot:=true \
     use_robot_bringup:=true \
     robot_mode:=real \
     robot_host:=192.168.1.100
   ```

3. **가상 로봇 에뮬레이터(`virtual`) 연동 실행**
   ```bash
   ros2 launch gateball_core gateball.launch.py \
     use_robot:=true \
     use_robot_bringup:=true \
     robot_mode:=virtual \
     robot_host:=127.0.0.1
   ```

4. **로봇 드라이버 없이 모션 로직 드라이런(Dry-run) 테스트**
   ```bash
   ros2 launch gateball_core gateball.launch.py \
     use_realsense:=false \
     use_robot:=true \
     robot_dry_run:=true \
     use_robot_bringup:=false
   ```

### 방법 B. 경량 Mock 테스트 실행 (`mock_test.launch.py`)
RealSense·M0609 하드웨어 없이 **로키 AI 에이전트 + 경량 대시보드**만 실행합니다.
```bash
ros2 launch gateball_core mock_test.launch.py
```
- 인자: `mode:=dashboard` (기본값), `enable_tts:=true`

### 방법 C. 컴포넌트별 개별 실행
각 노드를 별도 터미널에서 나누어 실행할 때 사용합니다.
```bash
# 1) 백엔드 노드만 실행 (기본값은 use_robot:=true, use_robot_bringup:=true)
ros2 launch gateball_core nodes.launch.py use_robot:=false use_robot_bringup:=false

# 2) GUI만 실행 (mode: auto | game | dashboard)
ros2 launch gateball_gui gui.launch.py mode:=auto

# 3) 로키 음성 에이전트만 실행
ros2 launch gateball_agent agent.launch.py enable_tts:=true
```

### 방법 D. 3D 게이트볼 게임 단독 실행 (ROS 2 통합 패널 제외)
`gameqt` 단독으로 3D 게이트볼 게임만 실행할 수 있습니다.
```bash
python3 /home/ubuntu/gateball/gameqt/pys/game.py
```

### 방법 E. 제스처/로봇 모션 독립 스크립트 실행 (`robot_motion/`)
통합 GUI 없이 제스처 퍼블리셔와 모션 노드만 단독 테스트할 때 사용합니다.
```bash
# 터미널 1: 로봇 모션 제어 스크립트
python3 /home/ubuntu/gateball/robot_motion/motion.py

# 터미널 2: 양손 제스처 컨트롤러 GUI
python3 /home/ubuntu/gateball/robot_motion/GUI.py
```

---

## 5. 주요 런치 인자 요약 (`gateball.launch.py`)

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

---

## 6. 조작 및 사용 방법

### 6.1 게임 내 키보드 / 마우스 조작 (`input_camera_mixin.py`)
- **`A` / `D`** (한글 입력기 `ㅁ` / `ㅇ` 포함): 타격 조준 방향 좌/우 회전
- **`S` 또는 `Space`** (한글 `ㄴ` 포함): 스윙(타격) 실행
- **`Enter`**: 가상 테스트 샷 실행 (조준 방향으로 시뮬레이션)
- **`←` / `→`**: 3D 시점 카메라 좌/우 궤도 회전
- **`↑` / `↓`, `+` / `-`, 마우스 휠**: 카메라 확대 / 축소

### 6.2 양손 제스처 제어 (`gesture_worker.py`, `robot_motion/GUI.py`)
- **왼손 (고정 중앙 조이스틱)**: 화면 왼손 기준점 중심으로 좌/우 이동 시 로봇 말렛 `Rz` 조준각 회전, 중앙 데드존 또는 주먹 쥐기 시 즉시 정지(HOLD)
- **오른손 (차징 & 스윙)**: 주먹을 `0.5s ~ 2.2s` 동안 쥐어 스윙 파워(15°~35°)를 충전한 뒤 손을 펴면 3단계 직선 스윙(후퇴 → Z 하강 → 타격) 실행
- **`R` 키**: 특이점/충돌 경고 시 안전 홈 포즈(`HOME_JOINT`) 복귀

### 6.3 AI 음성 비서 '로키(ROKEY)'
- **음성 호출**: 마이크 활성화 후 **`"헬로 로키"`** 웨이크워드로 호출하거나 GUI의 **PTT(Push-to-Talk)** 버튼 사용
- **텍스트 질의**: 우측 도킹 패널(또는 대시보드) 채팅창에서 현재 점수, 턴 기록, 공 위치, 추천 전략 등 질의
- **발화 중단 (Barge-in)**: 말하기 중 `"로키 취소"` 발화 또는 `TTS 중단` 버튼 클릭 시 즉시 중단

---

## 7. 주요 설정 파일

- **경기장 및 로봇 캘리브레이션**: [field_config.yaml](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/config/field_config.yaml)
  - `field`: 450×450mm 경기장 치수, 게이트 1~3 및 골폴 좌표
  - `robot_calibration`: M0609 베이스 4모서리 실측 좌표, `gateball_tcp` (`[0, 0, 238.0, 0, 0, 0]`), 안전 Z 높이(`z_floor_base_mm`, `z_min_limit_mm`), 스윙 파라미터, 관절/특이점 임계값
- **3D 게임 물리/카메라/대기시간 설정**: [game_config.py](file:///home/ubuntu/gateball/gameqt/pys/game_config.py)
  - 공 구름 감속 계수, 수동 이동 대기시간(`MANUAL_MOVE_WAIT_SEC = 5.0`), 타격 시점 카메라 파라미터
- **CycloneDDS 설정**: [cyclonedds.xml](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/config/cyclonedds.xml)
