# 자율 대결 AI 모드 (`trajectory_math.py` & `ai_strategy_node.py`) 구현 계획

기존 ROS 2 인터페이스([GameState.msg](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_msgs/msg/GameState.msg), [ShotCommand.msg](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_msgs/msg/ShotCommand.msg))와 MongoDB 스키마([mongo_handler.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/db/mongo_handler.py), [seed_mock_data.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/db/seed_mock_data.py)), 그리고 `gameqt`의 `450×450mm` 경기장 규격에 맞춰 자율 대결 AI 백엔드를 구현합니다.

---

## 1. 아키텍처 및 데이터 흐름

```mermaid
flowchart LR
    GS["/game/state (GameState)"] -->|"current_player_type == AI_BOT"| AI["ai_strategy_node"]
    DB["MongoDB (gateball)"] <-->|"GateballMongoHandler"| AI
    AI -->|"board_context"| GPT["GPT-4o (JSON Strategy)"]
    GPT -->|"PASS_GATE / SPARK_ATTACK / DEFENSIVE_POSITIONING"| TM["trajectory_math.py"]
    AI -->|"prev ai_decisions + robot_logs + field_scans"| TM
    TM -->|"aim_deg, power_percent, predicted_travel_dist_mm"| AI
    AI -->|"save_ai_decision()"| DB
    AI -->|"ShotCommand"| PUB["/hri/shot_command"]
```

---

## 2. 주요 교정 사항 (기존 코드베이스 정합성)

| 항목 | 기존 프롬프트 초안 | 교정 적용안 |
| :--- | :--- | :--- |
| **ROS 2 메시지 타입** | `std_msgs/String` JSON | [GameState.msg](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_msgs/msg/GameState.msg) 구독, [ShotCommand.msg](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_msgs/msg/ShotCommand.msg) 발행 (기존 `ros_bridge`, `game_db_node`와 호환) |
| **MongoDB 연결** | `gateball_db` 별도 `pymongo` | [GateballMongoHandler](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/db/mongo_handler.py) 재사용 (`.env`의 `MONGO_DB_NAME=gateball`, `MONGO_URI` 사용) |
| **마찰 보정 $d_{\text{plan}}$** | `robot_logs`에서 조회 | 직전 `ai_decisions.calculated_action.predicted_travel_dist_mm` 조회 + `robot_logs.impact_metrics` 검증 |
| **0 나눗셈/오차 방어** | 단순 $d_{\text{plan}} / d_{\text{actual}}$ | `contact_confirmed == True` 및 $d_{\text{actual}} \ge 15.0\text{ mm}$일 때만 $k \in [0.7, 1.5]$ 갱신, 외에는 `1.0` 폴백 |
| **미스샷 재타격** | 12N 미만 & $\le 5\text{mm}$ 재타격 | `_retried_turns` 세트로 턴당 최대 1회 재타격 제한 (무한 루프 방지) |
| **경기장 규격** | `2000×1500mm` 가정 | `450×450mm` (`ball_radius=4.0`, `gate_width=42.0`) 기본값 + 파라미터화 |

---

## 3. 생성 및 수정 대상 파일

### [NEW] [trajectory_math.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/physics/trajectory_math.py)
순수 Python 삼각함수·벡터 기하 엔진 및 Closed-loop 마찰 보정 모듈:
* `calculate_aim_and_distance(ball_pos: dict, target_pos: dict) -> tuple[float, float]`
  * `base_coords` 또는 `{x, y}` 딕셔너리를 받아 `math.atan2(dy, dx)` 기준 각도(`deg`) 및 유클리드 거리(`mm`) 반환.
* `compute_gate_approach_point(gate_pos: dict, offset_mm: float = 55.0) -> dict`
  * 게이트 중심과 각도(`angle_deg`)를 바탕으로 정면 진입 대기 지점(`DEFENSIVE_POSITIONING` / 우회 포지셔닝 타깃) 산출.
* `check_line_of_sight(ball_pos: dict, target_pos: dict, obstacles: list, clearance_mm: float = 10.0) -> bool`
  * 출발점–목표점 선분과 장애물(상대 공, 게이트 기둥 등 `{x, y, radius}`) 사이의 점-선분 최단 거리로 경로 간섭 판정.
* `compute_friction_factor(prev_shot_log: dict, prev_scan_before: dict, prev_scan_after: dict, prev_decision: dict | None = None, ball_id: str = "b_white") -> float`
  * 직전 `ai_decisions`(또는 `prev_shot_log`)의 계획 거리($d_{\text{plan}}$)와 전/후 `field_scans`의 동일 `ball_id` 실제 이동 거리($d_{\text{actual}}$) 비율을 `[0.7, 1.5]`로 클램핑하여 반환.
  * `is_misshot(prev_shot_log: dict, prev_scan_before: dict, prev_scan_after: dict, ball_id: str = "b_white") -> bool` 헬퍼 포함 (`peak_force_n < 12.0` 및 이동 변위 $\le 5.0\text{ mm}$ 판정).
* `distance_to_power(distance_mm: float, friction_factor: float = 1.0, max_range_mm: float = 500.0) -> float`
  * 보정 거리($d \times k$)를 `0.0 ~ 100.0%` 타격 파워로 변환.

### [NEW] [ai_strategy_node.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/ai_strategy_node.py)
ROS 2 자율 대결 전략 노드 (`Node("ai_strategy_node")`):
* **Executor & Lock**: `MultiThreadedExecutor` + `ReentrantCallbackGroup` + `threading.Lock` (`_is_thinking`, `_is_executing`)으로 LLM API 대기 중 ROS 콜백 블로킹 및 중복 트리거 차단.
* **구독**: `/game/state` (`gateball_msgs/msg/GameState`)
  * `status`가 `IN_PROGRESS`/`PLAYING`이고 `current_player_type == "AI_BOT"`(또는 `current_player_id`가 `AI_BOT`/`bot_m0609`)일 때 비동기 워커 스레드에서 `plan_and_strike()` 실행.
* **발행**: `/hri/shot_command` (`gateball_msgs/msg/ShotCommand`, `sender="AI_STRATEGY"`).
* **실행 파이프라인 (`plan_and_strike`)**:
  1. `GateballMongoHandler`로 최신 `games`, `field_scans`, 직전 `ai_decisions`, `robot_logs` 조회.
  2. 직전 AI 샷이 미스샷(`is_misshot == True`)이고 해당 턴 재시도 이력이 없으면 1회 재타격(`MISS_RETRY`).
  3. 보드 컨텍스트를 구성해 OpenAI `gpt-4o` (`response_format={"type": "json_object"}`, 타임아웃 지정) 호출 → `PASS_GATE` / `SPARK_ATTACK` / `DEFENSIVE_POSITIONING` 중 선택.
  4. `check_line_of_sight()` 검증: 직선 경로가 막혔을 경우 장애물(상대 공) 견제(`SPARK_ATTACK`) 또는 게이트 앞 포지셔닝(`DEFENSIVE_POSITIONING`)으로 자동 보정.
  5. `compute_friction_factor()`로 마찰 계수 $k$ 산출 후 `calculate_aim_and_distance()` + `distance_to_power()`로 최종 `(aim_deg, power_percent)` 계산.
  6. `ai_decisions` 컬렉션에 `board_context`, `llm_output`, `calculated_action` 저장 (`save_ai_decision()`).
  7. `/hri/shot_command` 발행.
  8. OpenAI API 오류/타임아웃/키 미설정 시 다음 목표 게이트(또는 골폴) 기준 결정론적 직선 샷으로 Fallback.

### [MODIFY] [setup.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/setup.py) & [gateball.launch.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/launch/gateball.launch.py)
* `setup.py`의 `console_scripts`에 `ai_strategy_node = gateball_core.ai_strategy_node:main` 추가.
* `gateball.launch.py`에 `use_ai` 인자(기본값 `'true'`) 및 `ai_strategy_node` 실행 항목 추가.

### [MODIFY] GAMEQT AI 대결 선택 UI & 턴 연동 ([gameqt/game.py](file:///home/ubuntu/gateball/gameqt/game.py), [main_app.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/main_app.py), [ros_bridge.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/ros_bridge.py), [game_db_node.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/game_db_node.py))
* **로비 화면 (`lobby_page`)**:
  * 기존 `"연습모드"` 버튼 옆에 **`"🤖 AI 대결"`** 버튼을 나란히 배치 (`PRACTICE` vs `AI_VS_HUMAN` 모드 선택 후 설정 화면 진입).
* **게임 설정 화면 (`setup_page`)**:
  * 우측 상단에 **경기 모드 & AI 옵션 바** 추가:
    * 모드 전환: `연습모드 (PRACTICE)` / `AI 대결 (AI_VS_HUMAN)`
    * AI 옵션(`AI_VS_HUMAN`일 때 활성화): **선공 선택**(`사람 선공` / `AI 선공`), **난이도**(`EASY` / `NORMAL` / `HARD`)
* **게임 플레이 화면 (`play_page`)**:
  * `AI_VS_HUMAN` 모드 전용 **대결 스코어·턴 상태 바** 표시 (`👤 도전자` vs `🤖 로키 봇`, 현재 턴 하이라이트).
  * **`"턴 넘기기 (AI 차례로)"`** / **`"사람 턴으로"`** 제어 버튼을 제공해, 사람이 샷을 마친 뒤 AI 턴(`current_player_type="AI_BOT"`)을 트리거하고 `ai_strategy_node`가 `/hri/shot_command`를 발행하도록 연결.
  * `RosBridgeThread`가 `/hri/shot_command` (`sender == "AI_STRATEGY"`)를 구독해 수신 시 말풍선·플레이 화면에 AI 추천 각도/파워(`aim_deg`, `power_percent`) 및 전략 안내를 표시하고 3D 캐릭터 스윙 연출 실행.
* **DB 동기화 (`game_db_node.py`)**:
  * `game_mode == "AI_VS_HUMAN"`일 때 `games.players`에 `player_1`(`HUMAN`, `b_white`)과 `bot_m0609`(`AI_BOT`, `b_red` 또는 공유 공 매핑) 양쪽을 생성·갱신하도록 확장.

---

## 4. 검증 계획

1. **문법 및 정적 검증**
   * `python3 -m py_compile`로 신규·수정 파일 전체 문법 확인.
2. **기하 엔진(`trajectory_math.py`) 단위 테스트**
   * 각도/거리(`0°`, `90°`, `-135°`), 장애물 충돌 판정(`check_line_of_sight` True/False), 마찰 계수 클램핑(`[0.7, 1.5]`), 미스샷(`peak_force_n < 12.0` & $\le 5\text{mm}$) 및 0 나눗셈 안전 폴백(`1.0`) 검증.
3. **`ai_strategy_node` 통합 시뮬레이션 테스트**
   * 인메모리 Mock DB(`games`, `field_scans`, `ai_decisions`, `robot_logs`) + Mock OpenAI 응답 / API 실패 Fallback 두 시나리오로 `GameState(current_player_type="AI_BOT")` 입력 → `ai_decisions` 저장 및 `ShotCommand` 발행 검증.
