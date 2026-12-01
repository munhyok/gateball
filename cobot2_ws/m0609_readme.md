# 🏑 M0609 미니 게이트볼 게임 시스템 (Mini Gateball Game System)

> **두산 M0609 협동로봇, 비전 기반 볼/게이트 추적, MediaPipe 비접촉 제스처 제어, 음성 AI 캐스터 '로키(ROKEY)', 그리고 GPT-4o 자율 대결 전략 엔진이 결합된 피지컬 아케이드 스포츠 시스템**

---

## 1. 프로젝트 개요 (Overview)

본 프로젝트는 두산로보틱스 M0609 협동로봇과 비전 센서, 인공지능 기술을 융합하여 구현한 인터랙티브 **미니 게이트볼 아케이드 게임**입니다. 
플레이어는 물리적 컨트롤러 없이 웹캠 앞 손동작만으로 조준과 타격 파워를 충전하여 협동로봇을 원격 구동할 수 있으며, 음성 비서의 실시간 경기 해설을 들으며 혼자서도 로봇 자율 대결 모드를 즐길 수 있습니다.

### 핵심 기능
* **비접촉 HRI 제스처 인터페이스:** 웹캠 + MediaPipe 기반 손끝 모음(Pinch) 시간 비례 게이지 충전 및 발사 제어
* **RealSense 3D 환경 인식:** RGB-D 카메라 기반 공 및 게이트의 3D 공간 좌표($X, Y, Z$) 추적 및 지면 왜곡 보정
* **정밀 피지컬 타격 액추에이터:** M0609 DRL 스크립트 실행 및 관절 F/T 센서(`get_tool_force()`) 기반 정타 임팩트 검증
* **음성 비서 & 심판 캐스터 '로키(ROKEY)':** OpenWakeWord, Whisper STT, GPT-4o Tool Calling, Edge TTS 기반의 경기 규칙·기록 안내 및 실시간 음성 브리핑
* **자율 대결 AI 모드:** GPT-4o 전략 추론과 순수 Python 기하학/삼각함수 엔진을 결합하여 환각 없이 최적의 샷($\theta$, 속도)을 자율 연산·실행

---

## 2. 전체 시스템 아키텍처 (Architecture)

시스템은 UI 렌더링 성능과 로봇 제어의 실시간성을 보장하기 위해 **Frontend(PyQt5 클라이언트)**와 **Backend(ROS 2 제어 백본 및 AI 프로세스)**로 명확히 분리되어 동작합니다.

```
┌────────────────────────────────────────────────────────┐
│             [Frontend] PyQt5 게임 대시보드              │
│  - 2D 영상 오버레이 & 3D 필드/점수판 렌더링 (60 FPS)       │
│  - MediaPipe 손끝 모음 제스처 타격 파워 충전           │
│  - QThread 기반 ROS 2 Spin & pyqtSignal 브리지          │
└───────────────────────────┬────────────────────────────┘
                            │ ROS 2 DDS
                            ▼
┌────────────────────────────────────────────────────────┐
│             [Backend] ROS 2 게이트볼 백본              │
│                                                        │
│  ┌────────────────────┐      ┌──────────────────────┐  │
│  │ game_manager_node  │◄────►│  ai_strategy_node    │  │
│  │ (규칙·턴·DB 스냅샷) │      │  (GPT-4o 전략 + 기하) │  │
│  └─────────┬──────────┘      └──────────┬───────────┘  │
│            │ Action                     │ Topic (/hri) │
│            ▼                            ▼              │
│  ┌────────────────────┐      ┌──────────────────────┐  │
│  │motion_control_node │      │ vision_manager_node  │  │
│  │ (M0609 DRL / 토크)  │      │(RealSense 3D 공/게이트)│  │
│  └────────────────────┘      └──────────────────────┘  │
└────────────┬─────────────────────────────▲─────────────┘
             │ /game/event                 │ MongoDB 쿼리
             ▼                             │
┌──────────────────────────────────────────┴─────────────┐
│          [AI Agent] 음성 캐스터 '로키 (ROKEY)'          │
│  - OpenWakeWord ("헬로 로키") 상시 감시                 │
│  - Whisper STT + GPT-4o 26개 Tool Calling (DB 읽기)     │
│  - /game/event 큐 기반 Edge TTS 음성 중계 (Barge-in 지원)│
└────────────────────────────────────────────────────────┘
```

---

## 3. 워크스페이스 디렉토리 구조 (Directory Structure)

```text
ws_gateball/
├── src/
│   │
│   ├── gateball_msgs/                  # [인터페이스] ROS 2 Custom Msg, Srv, Action
│   │   ├── action/
│   │   │   └── StrikeBall.action       # 로봇 타격 목표(x, y, θ, 파워) 및 결과
│   │   ├── msg/
│   │   │   ├── FieldScan.msg           # 공/게이트 3D 검출 좌표 리스트
│   │   │   ├── GameState.msg           # 현재 턴, 점수, 모드 상태
│   │   │   └── ShotCommand.msg         # 타격 각도 및 강도 명령
│   │   ├── srv/
│   │   │   └── TriggerScan.srv         # 강제 비전 스캔 요청 서비스
│   │   ├── CMakeLists.txt
│   │   └── package.xml
│   │
│   ├── gateball_gui/                   # [Frontend] PyQt5 대시보드 & 손인식
│   │   ├── gateball_gui/
│   │   │   ├── main_app.py             # PyQt 메인 윈도우 진입점
│   │   │   ├── ros_bridge.py           # QThread 기반 ROS 2 Node & pyqtSignal 처리
│   │   │   ├── hand_detector.py        # 웹캠 + MediaPipe 제스처 게이지 감지
│   │   │   ├── arena_calibration.py    # 4점 클릭 경기장 영점 보정 UI
│   │   │   └── ui/
│   │   │       ├── dashboard_view.py   # 2D/3D 경기장 화면 및 점수판 뷰
│   │   │       └── style.qss           # GUI 스타일시트
│   │   ├── launch/
│   │   │   └── gui.launch.py           # GUI 단독 실행 런치 파일
│   │   ├── package.xml
│   │   └── setup.py
│   │
│   ├── gateball_core/                  # [Backend] 게임 룰 판정, DB, 로봇 모션 제어
│   │   ├── gateball_core/
│   │   │   ├── game_manager_node.py    # 경기 규칙 판정, 턴 관리, MongoDB 연동
│   │   │   ├── motion_control_node.py  # M0609 타격 액션 서버 (DSR movel, 토크 피드백)
│   │   │   ├── vision_manager_node.py  # RealSense D435 + OpenCV 3D 좌표 추출
│   │   │   ├── ai_strategy_node.py     # AI 턴: GPT-4o 전략 추론 + Python 기하 계산
│   │   │   ├── db/
│   │   │   │   └── mongo_handler.py    # MongoDB 5대 컬렉션 트랜잭션 관리
│   │   │   └── physics/
│   │   │       └── trajectory_math.py  # 조준각(θ), 타격 파워, 장애물 충돌 기하 연산
│   │   ├── launch/
│   │   │   ├── core_backend.launch.py  # 백엔드 노드 통합 런치
│   │   │   └── mock_test.launch.py     # 하드웨어 없이 구동하는 시뮬레이션 런치
│   │   ├── config/
│   │   │   └── field_config.yaml       # 경기장 치수 및 게이트 기본 좌표 설정
│   │   ├── package.xml
│   │   └── setup.py
│   │
│   └── gateball_agent/                 # [Voice AI] 음성 비서 '로키' 패키지
│       ├── gateball_agent/
│       │   ├── main.py                 # 음성 에이전트 실행 루프
│       │   ├── agent.py                # GPT-4o 세션 및 Tool Calling 오케스트레이션
│       │   ├── tools.py                # 26개 Tool 함수 (MongoDB 읽기, Python 통계)
│       │   ├── event_manager.py        # /game/event 수신 ➔ 음성 브리핑 큐 적재
│       │   ├── conversation.py         # 6-turn 메모리 관리 및 10초 대기 롤백
│       │   ├── stt.py                  # OpenWakeWord + Whisper-1 STT
│       │   └── tts.py                  # Edge TTS 합성 및 재생 (Barge-in 지원)
│       ├── launch/
│       │   └── agent.launch.py         # 음성 에이전트 단독 런치
│       ├── package.xml
│       └── setup.py
│
├── .env                                # OPENAI_API_KEY, MONGO_URI 등 설정
└── README.md
```

---

## 4. ROS 2 통신 토폴로지 (Topic / Service / Action)

| 구분 | 통신 명칭 | 타입 | 송신(Pub/Client) | 수신(Sub/Server) | 설명 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Topic** | `/vision/field_scan` | `gateball_msgs/FieldScan` | `vision_manager_node` | `game_manager`, `gui_bridge` | 공/게이트 3D 위치 스캔 결과 스트리밍 |
| **Topic** | `/hri/shot_command` | `gateball_msgs/ShotCommand`| `gui_bridge` / `ai_strategy` | `game_manager_node` | 타격 조준 각도($\theta$) 및 파워(%) 명령 |
| **Topic** | `/game/state` | `gateball_msgs/GameState` | `game_manager_node` | `gui_bridge`, `ai_strategy` | 현재 턴, 점수판, 게임 모드 브로드캐스트 |
| **Topic** | `/game/event` | `std_msgs/String` (JSON) | `game_manager_node` | `ai_agent_bridge` | 득점, 턴 전환, 파울 등 7종 경기 이벤트 |
| **Action**| `/robot/strike_ball` | `gateball_msgs/StrikeBall` | `game_manager_node` | `motion_control_node` | M0609 타격 모션 수행 및 정타 토크 피드백 |
| **Service**| `/vision/trigger_scan`| `gateball_msgs/TriggerScan`| `game_manager_node` | `vision_manager_node` | 공 정지 후 경기장 스캔 동기화 트리거 |

---

## 5. MongoDB 5대 컬렉션 데이터베이스 설계

실시간 제어 성능 저하를 방지하기 위해 30~60Hz의 원시 스트림을 저장하지 않고, **샷 전/후(Settled) 시점의 스냅샷과 핵심 이벤트만 선별 적재**합니다.

```
[ games ] ─────────────────────────┐ (1:N)
   │                               │
   ├─ 1:N ─► [ field_scans ]       ├─ 1:N ─► [ score_events ]
   │                               │
   └─ 1:N ─► [ ai_decisions ] ─────┴─ 1:1 ─► [ robot_logs ]
```

1. **`games`:** 경기 모드(`PVP`, `AI_VS_HUMAN`), 참가자 프로필, 턴 진행 및 세션 메타데이터
2. **`field_scans`:** 턴 시작 전 및 공 정지 후의 공/게이트 3D 좌표 스냅샷, 4점 캘리브레이션 프로필
3. **`ai_decisions`:** 로봇 턴 시 GPT-4o 전략 추론 문맥(`board_context`, `llm_output`) 및 Python 기하 엔진 산출 파라미터 기록
4. **`robot_logs`:** M0609 실제 이동 궤적, 스윙 속도, `get_tool_force()` 피크 충격력 실측치
5. **`score_events`:** 게이트 통과, 상대 공 스파크 타격, 골폴 명중 이벤트 로그

---

## 6. 게임 실행 루프 (Game Lifecycle)

### [Human Turn] 사람 플레이어
1. **턴 개시:** 로키의 턴 시작 안내 ➔ 웹캠 MediaPipe 활성화
2. **조준 & 충전:** 손바닥 펼침으로 조준 ➔ 왼손 끝 모으기(Pinch) 유지 시간으로 파워(0~100%) 충전 ➔ 손 펼침으로 릴리즈
3. **타격 실행:** GUI에서 `/hri/shot_command` 발행 ➔ 로봇 팔 스윙 ➔ 토크 센싱으로 타격 확인
4. **결과 판정:** 공 정지 후 비전 스캔 ➔ 점수 갱신 및 DB 저장 ➔ 로봇 AI 턴으로 전환

### [AI Opponent Turn] 자율 대결 턴
1. **판세 파악:** `ai_strategy_node`가 `/game/state`를 통해 공/게이트 최신 좌표 수신
2. **전략 추론 (LLM):** GPT-4o에 프롬프트를 전송하여 전술 의사결정 도출 (`PASS_GATE` vs `SPARK_ATTACK`)
3. **결정론적 물리 계산 (Python):** Python 기하 엔진이 환각 없이 목표 지향 2D 벡터, 조준각($\theta$), 선속도 환산
4. **샷 명령:** 사람과 동일한 `/hri/shot_command` 토픽 발행 ➔ M0609 타격 실행
5. **사후 분석 및 음성 브리핑:** 타격 결과 분석 후 로키가 음성으로 판세 해설 ➔ 사람 턴으로 인계

---

## 7. 빌드 및 실행 가이드 (Quick Start)

### 사전 요구사항
* Ubuntu 24.04 LTS / ROS 2 Jazzy (또는 Ubuntu 22.04 / Humble)
* Python 3.10+, PyQt5, OpenCV, MediaPipe, Motorcortex/DSR-ROBOT2
* MongoDB v6.0+

### 빌드
```bash
cd ~/ws_gateball
# 인터페이스 패키지 우선 빌드
colcon build --packages-select gateball_msgs
source install/setup.bash

# 전체 패키지 빌드
colcon build --symlink-install
source install/setup.bash
```

### 실행

```bash
# 터미널 1: 백엔드 코어 (비전, 게임매니저, 로봇 제어, 전략 노드)
ros2 launch gateball_core core_backend.launch.py

# 터미널 2: 음성 비서 에이전트 '로키'
ros2 launch gateball_agent agent.launch.py

# 터미널 3: PyQt5 게임 대시보드 & 손인식 GUI
ros2 launch gateball_gui gui.launch.py
```

> **단독/가상 테스트:** 로봇 및 카메라 하드웨어 없이 GUI와 음성 대화만 테스트하려면 `ros2 launch gateball_core mock_test.launch.py`를 실행하세요.