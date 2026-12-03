# 로봇 제어(`robot_motion`) & 제스처 UI 통합 구현 계획

[robot_motion/GUI.py](file:///home/ubuntu/gateball/robot_motion/GUI.py)의 양손 제스처 UI를 `gateball_gui` 동일 프로세스 내 보조 창으로 통합하고, [robot_motion/motion.py](file:///home/ubuntu/gateball/robot_motion/motion.py)의 두산 M0609 제어 로직을 `gateball_core`로 이관하여 **임의 공 좌표 `(X, Y)` 이동·정렬·타격 및 `robot_logs` Closed-loop 피드백**까지 연결합니다.

---

## 1. 전체 통합 아키텍처

```mermaid
flowchart TB
    subgraph GUI["gateball_gui (단일 PyQt5 프로세스)"]
        GAME["IntegratedGameWindow (gameqt)"]
        GEST_W["GestureWorker (QThread · 내장 웹캠/MediaPipe)"]
        GEST_UI["GestureControlWindow (게임 시작 시 자동 표시)"]
        BRIDGE["RosBridgeThread (gateball_gui_node)"]
        GAME -->|"게임 시작/종료"| GEST_UI
        GAME -->|"AI_BOT 턴 잠금(Lock)"| GEST_W
        GEST_W -->|"frame/state"| GEST_UI
        GEST_W -->|"/gesture_rz, /gesture_swing"| BRIDGE
    end

    subgraph CORE["gateball_core (ROS 2 백엔드)"]
        AI["ai_strategy_node"]
        DB["game_db_node"]
        MOTION["motion_control_node (DR_init / DSR_ROBOT2)"]
        TM["trajectory_math (arena ↔ base 변환)"]
        AI -->|"/hri/shot_command"| MOTION
        MOTION -->|"get_tool_force() → robot_logs"| MONGO[("MongoDB")]
        AI <-->|"Closed-loop 보정"| MONGO
    end

    BRIDGE <-->|"/game/state, /vision/field_scan, /robot/*"| CORE
```

---

## 2. 단계별 구현 상세

### A. 제스처 UI 동일 프로세스 통합 (`gateball_gui`)

1. **[NEW] `cobot2_ws/src/gateball_gui/gateball_gui/gesture_worker.py`**
   * [robot_motion/GUI.py](file:///home/ubuntu/gateball/robot_motion/GUI.py)의 `LeftDwellController` 및 MediaPipe `Hands` 인식을 독립 `QThread`(`GestureWorker`)로 분리해 메인 3D 렌더링 스레드(PyVista/VTK) 블로킹을 방지합니다.
   * `rclpy.init()` / `SingleThreadedExecutor`를 제거하고 PyQt 시그널(`frame_ready`, `rz_changed`, `swing_triggered`, `error_occurred`)만 발생시킵니다.
   * 카메라 자동 탐색: `"C270"` 장치를 제외한 내장 웹캠(기본 `/dev/video0`)을 자동으로 선택합니다.
   * `set_locked(bool)` 메서드로 `AI_BOT` 턴 중 `/gesture_rz`, `/gesture_swing` 발행을 즉시 차단합니다.

2. **[NEW] `cobot2_ws/src/gateball_gui/gateball_gui/ui/gesture_window.py`**
   * [robot_motion/GUI.py](file:///home/ubuntu/gateball/robot_motion/GUI.py)의 `MainWindow`, `VideoLabel`, `AngleGauge`를 재사용 가능한 보조 `QMainWindow`(`GestureControlWindow`)로 분리합니다.
   * 사람 턴 중 로봇을 현재 공 뒤로 이동시키는 **`"🤖 공 뒤로 로봇 정렬"`** 버튼과 `AI_BOT` 턴 잠금 상태 배너를 추가합니다.

3. **[MODIFY] [ros_bridge.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/ros_bridge.py) & [main_app.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/main_app.py)**
   * `RosBridgeThread`에 `/gesture_rz` (`std_msgs/Float32`), `/gesture_swing` (`std_msgs/Float32`), `/robot/align_request` (`std_msgs/String` JSON) 퍼블리셔와 `/robot/status` (`std_msgs/String` JSON) 서브스크라이버를 추가합니다.
   * `IntegratedGameWindow`:
     * `"게임 시작!"` (`enter_game_play_page()`) 호출 시 `GestureControlWindow`를 열고 `GestureWorker`를 시작합니다.
     * `"게임설정으로 돌아가기"` / `"← 시작화면"` / 창 종료(`closeEvent`) 시 `GestureWorker`와 창을 안전하게 정지·닫기 처리합니다.
     * `toggle_turn_owner()` 및 턴 상태에 따라 `gesture_worker.set_locked(current_turn_type == "AI_BOT")`를 자동 전환합니다.

---

### B. 임의 공 좌표 `(X, Y)` 이동·정렬·타격 (`gateball_core`)

1. **[MODIFY] [field_config.yaml](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/config/field_config.yaml)**
   * `450×450mm` 실물 규격 및 실측 `P1~P4` 4점 기반 캘리브레이션 섹션(`robot_calibration`) 추가:
     * `arena_corners_mm`: `[[-225, 225], [225, 225], [225, -225], [-225, -225]]` (`좌상, 우상, 우하, 좌하`)
     * `base_corners_mm`: `[[265.94, 231.94], [721.21, 226.43], [721.10, -218.42], [273.35, -223.65]]` (`P4=좌상, P3=우상, P2=우하, P1=좌하`)
     * `z_floor_base_mm`: `120.0` (빈 바닥 기준 말렛 타격 Z 오프셋 — 현장 기준 Z 1회 입력)
     * `z_safe_clearance_mm`: `100.0`, `z_min_limit_mm`: `80.0`, `z_surface_max_mm`: `80.0`
     * `back_offset_mm`: `45.0` (공 중심 뒤쪽 말렛 정렬 이격 거리)
     * `mallet_tcp_offset_mm`: `[0.0, 0.0]`
     * `park_posx`: `[350.0, 0.0, 320.0, 0.0, 180.0, 0.0]` (타격 후 카메라 시야 밖 대기 포즈)
     * `min_reach_mm`: `180.0`, `max_reach_mm`: `780.0` (실측 코너 최대 반경 ~756mm 반영)

2. **[MODIFY] [trajectory_math.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/gateball_core/physics/trajectory_math.py)**
   * `arena_to_robot_xy(arena_x_mm, arena_y_mm, arena_corners_mm, base_corners_mm) -> tuple[float, float]`: `P1~P4` 4점 호모그래피(2D 투시 변환)로 `gameqt` 공 좌표를 M0609 베이스 `(X, Y)`로 정밀 변환합니다.
   * `compute_robot_align_pose(ball_arena_xy, aim_deg, surface_z_mm, calib) -> dict`:
     * 조준 방향 `aim_deg`의 역방향으로 `back_offset_mm`만큼 물러난 공 뒤쪽 타격 정렬 좌표 `(align_x, align_y)` 및 목표 `target_rz` 계산.
     * **RealSense 지형 높이(`surface_z_mm`) 반영 동적 Z**: `gameqt`의 `height_grid`(`_surface_z_mm(x, y)`)에서 추출한 지면 상대 높이 `surface_z_mm` (`[0, z_surface_max_mm]` 클램핑)를 더해 `z_strike = max(z_min_limit_mm, z_floor_base_mm + surface_z_mm)` 및 `z_safe = z_strike + z_safe_clearance_mm` 산출.
     * 작업 반경(`min_reach_mm <= r <= max_reach_mm`) 및 안전 여부(`is_reach_valid`) 반환.

3. **[MODIFY] [main_app.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/main_app.py) & [ros_bridge.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_gui/gateball_gui/ros_bridge.py) (RealSense 지형 Z 발행 연동)**
   * `IntegratedGameWindow._publish_snapshot()`에서 `self._surface_z_mm(bx, by)` 값을 계산해 `/vision/field_scan` (`FieldScan.ball_positions[0].z`)에 실어 보냅니다.
   * 이를 통해 1단계 굴곡 추출(`height_grid`) 결과만 있으면 공이 언덕 위/골짜기 어디에 있든 로봇이 바닥 높이에 맞춰 충돌·헛스윙 없이 타격 높이를 자동 조절합니다.

4. **[NEW] `cobot2_ws/src/gateball_core/gateball_core/motion_control_node.py`**
   * [robot_motion/motion.py](file:///home/ubuntu/gateball/robot_motion/motion.py)의 `DR_init` + `dsr_control_node` + `GestureSubNode` 이중 노드 패턴을 기반으로 확장합니다.
   * **구독 토픽**: `/vision/field_scan`, `/game/state`, `/gesture_rz`, `/gesture_swing`, `/hri/shot_command`, `/robot/align_request`.
   * **발행 토픽**: `/robot/status` (`std_msgs/String` JSON — `IDLE`, `ALIGNING`, `READY_FOR_GESTURE`, `SWINGING`, `PARKING`, `ERROR`).
   * **동작 시퀀스**:
     * **AI 턴 (`/hri/shot_command`, `sender == "AI_STRATEGY"`)**:
       1. `compute_robot_align_pose()`로 공 뒤쪽 좌표 및 작업 반경 검증.
       2. **Approach**: `(align_x, align_y, z_safe, rx, ry, target_rz)`로 상공 이동 + `Rz` 먼저 회전 (하강 전 회전으로 주변 기물 충돌 방지).
       3. **Descend**: `(align_x, align_y, z_strike, ...)` 수직 하강.
       4. **Swing + F/T 센싱**: `power_percent`를 `swing_deg` (`15° ~ 35°`) 및 속도로 환산해 스윙하고 `dsr.get_tool_force()` 피크 충격량(N) 측정.
       5. **Retract + DB 저장**: `z_safe` 상승 후 `park_posx`로 복귀(비전 시야 확보)하고 `GateballMongoHandler.save_robot_log()`에 로그 저장.
     * **사람 턴**:
       * `/robot/align_request` 수신 시 공 뒤 `(align_x, align_y, z_strike)`로 정렬(현재 위치를 `anchor_pose`로 갱신) → 이후 기존 [motion.py](file:///home/ubuntu/gateball/robot_motion/motion.py)와 동일하게 `/gesture_rz` 연속 조그(`±45°` 제한, `0.25s` 타임아웃) 및 `/gesture_swing` 스윙 실행.
   * **`dry_run` 파라미터 지원**: `dry_run:=true`이거나 `DSR_ROBOT2` 브링업이 없을 때 안전하게 가상 모션 로그/DB 기록만 수행할 수 있도록 지원합니다.

5. **[MODIFY] [setup.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/setup.py), [package.xml](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/package.xml), [gateball.launch.py](file:///home/ubuntu/gateball/cobot2_ws/src/gateball_core/launch/gateball.launch.py)**
   * `setup.py`에 `motion_control_node = gateball_core.motion_control_node:main` 추가.
   * `gateball.launch.py`에 `use_robot` (기본 `'false'`, 실물 로봇 `dsr_bringup2` 연결 시 `use_robot:=true`) 및 `robot_dry_run` 인자 추가.

---

## 3. 검증 계획

1. **문법 및 정적 확인**: 신규·수정 전체 파일 `python3 -m py_compile` 검증.
2. **좌표 변환/정렬 기하 테스트**: `arena_to_robot_xy()`, `compute_robot_align_pose()`의 회전 방향, 공 뒤쪽 오프셋, 작업 반경 초과 거부(`is_reach_valid=False`) 검증.
3. **제스처 UI 통합 오프스크린 테스트**: `IntegratedGameWindow.enter_game_play_page()` 호출 시 `GestureControlWindow` 자동 표시, `AI_BOT` 턴 전환 시 `GestureWorker` 잠금 상태 전환, 종료 시 클린업 확인.
4. **`MotionControlNode` Dry-run 파이프라인 테스트**: `FieldScan` + `ShotCommand` 입력 시 `Approach → Descend → Swing → Park` 시퀀스 실행 및 `robot_logs` 저장 검증.
