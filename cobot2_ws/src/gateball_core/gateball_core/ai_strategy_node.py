"""자율 대결 AI 모드(Autonomous Opponent Mode) 전담 ROS 2 전략 노드."""

from __future__ import annotations

import json
import math
import os
import random
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import rclpy
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

from gateball_core.db.mongo_handler import GateballMongoHandler, _load_env_file, utc_now
from gateball_core.physics.trajectory_math import (
    calculate_aim_and_distance,
    check_line_of_sight,
    compute_friction_factor,
    compute_gate_approach_point,
    default_locked_plants_path,
    distance_to_power,
    find_detour_target,
    is_misshot,
    load_plant_obstacles,
    plan_gateball_geometry_target,
)
from gateball_msgs.msg import FieldScan, GameState, ShotCommand


AI_SYSTEM_PROMPT = (
    "당신은 450x450mm 미니 게이트볼 자율 대결 로봇 M0609의 전략 두뇌입니다. "
    "숫자(각도, 파워)는 계산하지 말고 거시 전술만 JSON으로 결정하세요.\n"
    '반드시 다음 JSON 스키마만 출력하세요: '
    '{"strategy": "PASS_GATE" | "SPARK_ATTACK" | "DEFENSIVE_POSITIONING", '
    '"target_object_id": "gate_1" | "gate_2" | "gate_3" | "goal_pole" | "opponent_ball", '
    '"tactical_intent": "한 문장 전술 이유", '
    '"confidence": 0.0~1.0, '
    '"voice_comment": "한국어 한 문장 멘트"}'
)

LIVE_SCAN_MAX_AGE_SEC = 1.5
LIVE_STATE_MAX_AGE_SEC = 3.0
LIVE_SCAN_MAX_CHANGE_MM = 8.0
SOLO_MAX_PLAN_ATTEMPTS = 5
SOLO_PLAN_RETRY_DELAY_SEC = 2.0
SOLO_SCAN_WAIT_LIMIT_SEC = 4.0
GATE_CROSSING_POWER_BOOST_PCT = 10.0


def _live_scan_payload(msg: FieldScan, received: float) -> Dict[str, Any]:
    """실시간 /vision/field_scan 메시지를 검증·디코딩합니다 (실패 시 빈 스캔 반환)."""
    stamp = float(msg.header.stamp.sec) + float(msg.header.stamp.nanosec) * 1e-9
    data: Dict[str, Any] = {
        "game_id": str(msg.game_id),
        "stamp": stamp,
        "received": received,
        "balls": [],
        "gates": [],
    }
    if msg.header.frame_id != "arena_mm":
        return data
    if not (
        len(msg.ball_ids) == len(msg.ball_positions) == len(msg.balls_in_bounds) == len(msg.ball_colors)
        and len(msg.ball_ids) in (1, 2)
    ):
        return data
    if not (len(msg.gate_numbers) == len(msg.gate_positions) == len(msg.gate_angles_deg)):
        return data
    if sorted(msg.gate_numbers) != [1, 2, 3]:
        return data
    for n, gp, a in zip(msg.gate_numbers, msg.gate_positions, msg.gate_angles_deg):
        x, y, angle = float(gp.x), float(gp.y), float(a)
        if not all(math.isfinite(v) for v in (x, y, angle)) or max(abs(x), abs(y)) > 225.0:
            return data
        data["gates"].append({"gate_number": int(n), "base_coords": {"x": x, "y": y}, "angle_deg": angle})
    for bid, bpos, binb, bcol in zip(msg.ball_ids, msg.ball_positions, msg.balls_in_bounds, msg.ball_colors):
        if bid not in ("b_white", "b_red", "b_orange") or not binb:
            continue
        xyz = tuple(float(v) for v in (bpos.x, bpos.y, bpos.z))
        if not all(math.isfinite(v) for v in xyz) or max(abs(xyz[0]), abs(xyz[1])) > 225.0:
            continue
        data["balls"].append(
            {
                "ball_id": str(bid),
                "color": str(bcol).upper(),
                "is_in_bounds": True,
                "base_coords": dict(zip(("x", "y", "z"), xyz)),
            }
        )
    return data


def _live_scan_valid(scan: Optional[Dict[str, Any]], gid: str, wall_now: float, mono_now: float) -> bool:
    return bool(
        scan
        and scan["game_id"] == gid
        and scan["balls"]
        and len(scan["gates"]) == 3
        and 0.0 <= mono_now - scan["received"] <= LIVE_SCAN_MAX_AGE_SEC
        and -0.2 <= wall_now - scan["stamp"] <= LIVE_SCAN_MAX_AGE_SEC
    )


def _live_scan_unchanged(before: Dict[str, Any], after: Dict[str, Any]) -> bool:
    a, b = (s["balls"][0]["base_coords"] for s in (before, after))
    if math.dist([a[k] for k in ("x", "y", "z")], [b[k] for k in ("x", "y", "z")]) > LIVE_SCAN_MAX_CHANGE_MM:
        return False
    gates_a = {g["gate_number"]: g for g in before["gates"]}
    gates_b = {g["gate_number"]: g for g in after["gates"]}
    if gates_a.keys() != gates_b.keys():
        return False
    for n, g in gates_a.items():
        other = gates_b[n]
        if math.dist(
            [g["base_coords"][k] for k in ("x", "y")],
            [other["base_coords"][k] for k in ("x", "y")],
        ) > LIVE_SCAN_MAX_CHANGE_MM:
            return False
        if abs((g["angle_deg"] - other["angle_deg"] + 180.0) % 360.0 - 180.0) > 3.0:
            return False
    return True


def _state_signature(msg: GameState) -> Tuple[Any, ...]:
    return (
        str(msg.game_id).strip(),
        int(msg.turn_number),
        str(msg.game_mode).upper(),
        str(msg.status).upper(),
        str(msg.current_player_id),
        str(msg.current_player_type).upper(),
        int(msg.red_score),
        int(msg.white_score),
        int(msg.red_gate_progress),
        int(msg.white_gate_progress),
        (str(getattr(msg, "difficulty", "") or "NORMAL").strip().upper() or "NORMAL"),
    )


def _solo_dispatch_key(state: Dict[str, Any]) -> str:
    return f"{state['game_id']}:turn:{int(state['turn_number'])}"


def _solo_dispatch_collection(db: GateballMongoHandler):
    return db.db["ai_shot_dispatches"].with_options(
        write_concern=WriteConcern(w="majority", j=True, wtimeout=3000)
    )


def _reserve_solo_dispatch(db: GateballMongoHandler, state: Dict[str, Any]) -> bool:
    try:
        result = _solo_dispatch_collection(db).insert_one(
            {
                "_id": _solo_dispatch_key(state),
                "game_id": state["game_id"],
                "turn_number": int(state["turn_number"]),
                "player_id": state["current_player_id"],
                "status": "RESERVED",
                "reserved_at": utc_now(),
            }
        )
        return bool(result.acknowledged)
    except DuplicateKeyError:
        return False


def _record_solo_dispatch(db: GateballMongoHandler, state: Dict[str, Any], status: str) -> None:
    _solo_dispatch_collection(db).update_one(
        {"_id": _solo_dispatch_key(state), "status": "RESERVED"},
        {"$set": {"status": status, "updated_at": utc_now()}},
    )


class AIStrategyNode(Node):
    """GPT-4o 거시 전략 + trajectory_math 물리 엔진 + Closed-loop 마찰 보정 노드."""

    def __init__(self) -> None:
        super().__init__("ai_strategy_node")

        self.declare_parameter("model", "gpt-4o")
        self.declare_parameter("openai_timeout_sec", 10.0)
        self.declare_parameter("arena_max_range_mm", 500.0)
        self.declare_parameter("locked_plants_path", default_locked_plants_path())
        self.declare_parameter("allow_live_solo_shot", True)
        self.declare_parameter("solo_require_fresh_scan", True)

        self.model = str(self.get_parameter("model").value)
        self.openai_timeout_sec = float(self.get_parameter("openai_timeout_sec").value)
        self.arena_max_range_mm = float(self.get_parameter("arena_max_range_mm").value)
        self.locked_plants_path = str(self.get_parameter("locked_plants_path").value or "").strip()
        self.allow_live_solo_shot = bool(self.get_parameter("allow_live_solo_shot").value)
        self.solo_require_fresh_scan = bool(self.get_parameter("solo_require_fresh_scan").value)

        _load_env_file()
        self._openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        self._openai_client = None
        if self._openai_key:
            try:
                from openai import OpenAI

                self._openai_client = OpenAI(
                    api_key=self._openai_key,
                    timeout=self.openai_timeout_sec,
                )
            except Exception as exc:
                self.get_logger().warning(f"OpenAI client init failed (fallback mode): {exc}")

        self._db: Optional[GateballMongoHandler] = None
        self._state_lock = threading.Lock()
        self._live_scan: Optional[Dict[str, Any]] = None
        self._active_state_sig: Optional[Tuple[Any, ...]] = None
        self._active_state_received = 0.0
        self._is_thinking = False
        self._is_executing = False
        self._stop_event = threading.Event()
        self._handled_turns: Set[Tuple[str, int]] = set()
        self._solo_planning: Dict[Tuple[str, int], Dict[str, Any]] = {}
        self._retried_turns: Set[Tuple[str, int]] = set()

        self.cb_group = ReentrantCallbackGroup()
        self.shot_pub = self.create_publisher(ShotCommand, "/hri/shot_command", 10)
        self.event_pub = self.create_publisher(String, "/game/event", 10)
        self.preview_commentary_pub = self.create_publisher(String, "/self_test/strategy_commentary", 10)
        self.scan_sub = self.create_subscription(
            FieldScan,
            "/vision/field_scan",
            self._on_live_scan,
            10,
            callback_group=self.cb_group,
        )
        self.state_sub = self.create_subscription(
            GameState,
            "/game/state",
            self._on_game_state,
            10,
            callback_group=self.cb_group,
        )

        self.get_logger().info(
            f"AIStrategyNode initialized (model={self.model}, llm={'ON' if self._openai_client else 'FALLBACK'})."
        )

    def _ensure_db(self) -> Optional[GateballMongoHandler]:
        if self._db is not None:
            return self._db
        try:
            self._db = GateballMongoHandler(
                auto_ensure_indexes=False,
                server_selection_timeout_ms=2000,
            )
            return self._db
        except Exception as exc:
            self.get_logger().warning(f"MongoDB unavailable in AIStrategyNode: {exc}")
            self._db = None
            return None

    @staticmethod
    def _is_ai_turn(msg: GameState) -> bool:
        status = (msg.status or "").strip().upper()
        if status not in ("IN_PROGRESS", "PLAYING"):
            return False
        p_type = (msg.current_player_type or "").strip().upper()
        p_id = (msg.current_player_id or "").strip()
        return p_type == "AI_BOT" or p_id in ("AI_BOT", "bot_m0609")

    def _on_live_scan(self, msg: FieldScan) -> None:
        received = time.monotonic()
        try:
            scan = _live_scan_payload(msg, received)
        except (ValueError, TypeError, AttributeError, OverflowError):
            scan = None
        with self._state_lock:
            self._live_scan = scan

    def _fresh_solo_scan_locked(self, state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if self._active_state_sig != state["state_sig"] or self._stop_event.is_set():
            return None
        now = time.monotonic()
        if not 0.0 <= now - self._active_state_received <= LIVE_STATE_MAX_AGE_SEC:
            return None
        scan = self._live_scan
        if not _live_scan_valid(scan, state["game_id"], time.time(), now):
            return None
        return scan

    def _on_game_state(self, msg: GameState) -> None:
        sig = _state_signature(msg)
        with self._state_lock:
            self._active_state_sig = sig
            self._active_state_received = time.monotonic()
        if not self._is_ai_turn(msg):
            return
        gid = (msg.game_id or "").strip()
        turn_num = int(msg.turn_number)
        if not gid:
            return

        with self._state_lock:
            if self._is_thinking or self._is_executing:
                return
            if (gid, turn_num) in self._handled_turns:
                return
            if sig[2] == "AI_SOLO" and self.solo_require_fresh_scan:
                if self._active_state_sig != sig or self._stop_event.is_set():
                    return
                key = (gid, turn_num)
                now = time.monotonic()
                entry = self._solo_planning.setdefault(
                    key, {"attempts": 0, "next_at": now, "wait_since": None}
                )
                if now < entry["next_at"]:
                    return
                if self._fresh_solo_scan_locked({"game_id": gid, "state_sig": sig}) is None:
                    if entry["wait_since"] is None:
                        entry["wait_since"] = now
                        self.get_logger().warning(
                            f"[AI_SOLO_PLAN] WAIT_SCAN game={gid} turn={turn_num} attempt={entry['attempts'] + 1}/{SOLO_MAX_PLAN_ATTEMPTS}"
                        )
                    elif now - entry["wait_since"] >= SOLO_SCAN_WAIT_LIMIT_SEC:
                        entry["attempts"] += 1
                        if entry["attempts"] < SOLO_MAX_PLAN_ATTEMPTS:
                            entry["wait_since"] = None
                            entry["next_at"] = now + SOLO_PLAN_RETRY_DELAY_SEC
                            self.get_logger().warning(
                                f"[AI_SOLO_PLAN] RETRY_WAIT game={gid} turn={turn_num} attempt={entry['attempts']}/{SOLO_MAX_PLAN_ATTEMPTS} reason=scan_timeout"
                            )
                        else:
                            self._handled_turns.add(key)
                            self.get_logger().error(
                                f"[AI_SOLO_PLAN] ABORTED game={gid} turn={turn_num} reason=scan_timeout attempts={entry['attempts']}"
                            )
                            self._publish_solo_abort_event(gid, turn_num, "scan_timeout")
                    return
                entry["wait_since"] = None
                entry["attempts"] += 1
                self.get_logger().info(
                    f"[AI_SOLO_PLAN] PLANNING game={gid} turn={turn_num} attempt={entry['attempts']}/{SOLO_MAX_PLAN_ATTEMPTS}"
                )
            self._handled_turns.add((gid, turn_num))
            self._is_thinking = True

        snapshot = {
            "game_mode": sig[2],
            "state_sig": sig,
            "game_id": gid,
            "turn_number": turn_num,
            "current_player_id": (msg.current_player_id or "bot_m0609").strip() or "bot_m0609",
            "red_score": int(msg.red_score),
            "white_score": int(msg.white_score),
            "red_gate_progress": int(msg.red_gate_progress),
            "white_gate_progress": int(msg.white_gate_progress),
            "difficulty": sig[10],
        }
        worker = threading.Thread(
            target=self._run_plan_and_strike,
            args=(snapshot,),
            daemon=True,
        )
        worker.start()

    def _run_plan_and_strike(self, state: Dict[str, Any]) -> None:
        solo = state.get("game_mode") == "AI_SOLO"
        key = (state["game_id"], int(state["turn_number"]))
        state.pop("_pre_dispatch_retry", None)
        result = None
        failed = False
        try:
            result = self.plan_and_strike(state)
        except Exception as exc:
            failed = True
            self.get_logger().error(f"plan_and_strike failed: {exc}")
        finally:
            with self._state_lock:
                self._is_thinking = False
                self._is_executing = False
                if solo:
                    entry = self._solo_planning.get(key)
                    reason = state.pop("_pre_dispatch_retry", None)
                    if result is not None and not failed:
                        self.get_logger().info(f"[AI_SOLO_PLAN] PUBLISHED game={key[0]} turn={key[1]}")
                    elif (
                        not failed
                        and reason
                        and entry is not None
                        and entry["attempts"] < SOLO_MAX_PLAN_ATTEMPTS
                        and self._active_state_sig == state["state_sig"]
                        and not self._stop_event.is_set()
                    ):
                        entry["next_at"] = time.monotonic() + SOLO_PLAN_RETRY_DELAY_SEC
                        entry["wait_since"] = None
                        self._handled_turns.discard(key)
                        self.get_logger().warning(
                            f"[AI_SOLO_PLAN] RETRY_WAIT game={key[0]} turn={key[1]} reason={reason}"
                        )
                    else:
                        why = "exception_or_uncertain" if failed else (reason or "terminal_or_reserved")
                        self.get_logger().warning(
                            f"[AI_SOLO_PLAN] BLOCKED game={key[0]} turn={key[1]} reason={why}"
                        )
                        if entry is not None and entry["attempts"] >= SOLO_MAX_PLAN_ATTEMPTS:
                            self._publish_solo_abort_event(key[0], key[1], str(why))

    def _publish_solo_abort_event(self, gid: str, turn_num: int, reason: str) -> None:
        pub = getattr(self, "event_pub", None)
        if pub is None or not rclpy.ok():
            return
        payload = {
            "event_id": f"solo_abort_{gid}_t{int(turn_num)}",
            "type": "GAME_END",
            "reason": str(reason),
            "game_id": str(gid),
            "turn_number": int(turn_num),
            "player_id": "bot_m0609",
            "message": f"공 스캔 {SOLO_MAX_PLAN_ATTEMPTS}회 재시도 실패로 AI 경기를 종료합니다.",
        }
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        pub.publish(msg)

    @staticmethod
    def _pre_dispatch_retry(state: Dict[str, Any], reason: str) -> None:
        if state.get("game_mode") == "AI_SOLO":
            state["_pre_dispatch_retry"] = reason
        return None

    def _ask_llm_strategy(self, board_context: Dict[str, Any]) -> Dict[str, Any]:
        default_target = board_context.get("default_target_id", "gate_1")
        fallback = {
            "model": "deterministic_fallback",
            "strategy": "PASS_GATE",
            "target_object_id": default_target,
            "tactical_intent": "기본 직선 경로로 목표 게이트/골폴을 공략합니다.",
            "confidence": 0.75,
            "voice_comment": "목표 지점을 향해 안정적으로 타격하겠습니다.",
        }
        if self._openai_client is None:
            return fallback

        try:
            completion = self._openai_client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                temperature=0.2,
                messages=[
                    {"role": "system", "content": AI_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": json.dumps(board_context, ensure_ascii=False),
                    },
                ],
            )
            raw = (completion.choices[0].message.content or "{}").strip()
            parsed = json.loads(raw)
            strategy = str(parsed.get("strategy", "PASS_GATE")).upper()
            if strategy not in ("PASS_GATE", "SPARK_ATTACK", "DEFENSIVE_POSITIONING"):
                strategy = "PASS_GATE"
            return {
                "model": self.model,
                "strategy": strategy,
                "target_object_id": str(parsed.get("target_object_id") or default_target),
                "tactical_intent": str(parsed.get("tactical_intent") or fallback["tactical_intent"]),
                "confidence": float(parsed.get("confidence", 0.8)),
                "voice_comment": str(parsed.get("voice_comment") or fallback["voice_comment"]),
            }
        except Exception as exc:
            self.get_logger().warning(f"GPT-4o call failed -> fallback shot: {exc}")
            return fallback

    def _select_target_and_math(
        self,
        robot_ball: Dict[str, Any],
        opponent_ball: Optional[Dict[str, Any]],
        target_gate: Optional[Dict[str, Any]],
        goal_pole: Dict[str, Any],
        gates: List[Dict[str, Any]],
        target_gate_num: int,
        llm_out: Dict[str, Any],
        friction_factor: float,
        plant_obstacles: Optional[List[Dict[str, Any]]] = None,
        solo: bool = False,
        difficulty: str = "NORMAL",
        score_gap: int = 0,
        human_gate_progress: int = 1,
    ) -> Optional[Tuple[Dict[str, Any], float, float, float, str]]:
        diff = str(difficulty or "NORMAL").strip().upper()
        if diff not in ("EASY", "NORMAL", "HARD"):
            diff = "NORMAL"

        if solo:
            plan = plan_gateball_geometry_target(
                robot_ball=robot_ball,
                gates=gates,
                target_gate_num=target_gate_num,
                goal_pole=goal_pole,
                max_range=self.arena_max_range_mm,
                friction=friction_factor,
                plant_obstacles=plant_obstacles,
                opponent_ball=opponent_ball,
            )
            if plan is None:
                return None
            aim_deg, dist_mm = calculate_aim_and_distance(robot_ball, plan["target"])
            power_pct = distance_to_power(
                dist_mm,
                friction_factor=friction_factor,
                max_range_mm=self.arena_max_range_mm,
            )
            if plan.get("reason") == "direct_gate_crossing":
                power_pct = round(min(100.0, power_pct + GATE_CROSSING_POWER_BOOST_PCT), 1)
            llm_out["requested_strategy"] = llm_out.get("strategy")
            llm_out["requested_target_object_id"] = llm_out.get("target_object_id")
            llm_out["requested_tactical_intent"] = llm_out.get("tactical_intent")
            llm_out["requested_voice_comment"] = llm_out.get("voice_comment")
            llm_out["target_object_id"] = (
                f"gate_{target_gate_num}" if target_gate_num <= 3 else "goal_pole"
            )
            explanations = {
                "direct_gate_crossing": "게이트 중심을 지나 반대편까지 이동하는 경로를 계산했습니다.",
                "prepare_gate_entry": "직접 통과 경로가 어려워 진입 위치를 먼저 조정하는 경로를 계산했습니다.",
                "goal_pole_preview": "골스틱 접촉 예상 경로를 계산했습니다.",
                "prepare_goal_entry": "골스틱 직선 경로 장애물을 피해 우회 진입 위치를 계산했습니다.",
                "detour_plant_obstacle": "식물/암초 장애물을 피해 우회 안전 지점으로 이동하는 경로를 계산했습니다.",
            }
            explanation = explanations.get(plan["reason"], "기하 기반 안전 경로를 계산했습니다.")
            llm_out["tactical_intent"] = explanation
            llm_out["voice_comment"] = explanation
            return plan, aim_deg, dist_mm, power_pct, plan["strategy"]

        # ---- AI_VS_HUMAN 난이도별(EASY / NORMAL / HARD) 전술 & 정밀도 분기 ----
        if diff == "EASY":
            target_pos = target_gate if target_gate is not None else goal_pole
            aim_deg, dist_mm = calculate_aim_and_distance(robot_ball, target_pos)
            err = random.uniform(6.0, 10.0) * random.choice((-1.0, 1.0))
            aim_deg = round((aim_deg + err + 180.0) % 360.0 - 180.0, 2)
            base_pwr = distance_to_power(dist_mm, friction_factor=1.0, max_range_mm=self.arena_max_range_mm)
            power_pct = round(max(15.0, min(90.0, base_pwr + random.uniform(-12.0, 12.0))), 1)
            llm_out["tactical_intent"] = "난이도(하): 목표 게이트 방향 단순 직선 조준"
            llm_out["voice_comment"] = "일단 목표 쪽으로 가볍게 쳐볼게요!"
            return target_pos, aim_deg, dist_mm, power_pct, "PASS_GATE"

        obstacles: List[Dict[str, Any]] = []
        for g in gates:
            if int(g.get("gate_number", -1)) == target_gate_num:
                continue
            gc = dict(g.get("base_coords", g))
            gc["radius_mm"] = 8.0
            obstacles.append(gc)
        if plant_obstacles:
            obstacles.extend(plant_obstacles)

        # HARD 난이도: 불리하거나 상대가 막판(3게이트 이상)이면 스파크 견제(상대 공 밀어내기) 적극 평가
        if diff == "HARD" and opponent_ball is not None:
            opp_aim, opp_dist = calculate_aim_and_distance(robot_ball, opponent_ball)
            should_spark = (
                llm_out.get("strategy") == "SPARK_ATTACK"
                or score_gap < 0
                or int(human_gate_progress) >= 3
            )
            if (
                should_spark
                and 18.0 <= opp_dist <= self.arena_max_range_mm * 0.85
                and check_line_of_sight(robot_ball, opponent_ball, obstacles, clearance_mm=10.0)
            ):
                pwr = distance_to_power(opp_dist, friction_factor=friction_factor, max_range_mm=self.arena_max_range_mm)
                pwr = round(min(100.0, pwr + 15.0), 1)
                llm_out["tactical_intent"] = "난이도(상): 상대 흰공을 밀어내어 진로를 방해합니다."
                llm_out["voice_comment"] = "상대 흰공을 밀어내고 주도권을 가져오겠습니다!"
                return opponent_ball, opp_aim, opp_dist, pwr, "SPARK_ATTACK"

        eff_k = friction_factor if diff == "HARD" else round(0.5 + 0.5 * float(friction_factor), 3)
        geo_plan = plan_gateball_geometry_target(
            robot_ball=robot_ball,
            gates=gates,
            target_gate_num=target_gate_num,
            goal_pole=goal_pole,
            max_range=self.arena_max_range_mm,
            friction=eff_k,
            plant_obstacles=plant_obstacles,
            opponent_ball=opponent_ball,
        )
        if geo_plan is not None:
            aim_deg, dist_mm = calculate_aim_and_distance(robot_ball, geo_plan["target"])
            power_pct = distance_to_power(
                dist_mm,
                friction_factor=eff_k,
                max_range_mm=self.arena_max_range_mm,
            )
            if geo_plan.get("reason") == "direct_gate_crossing":
                boost = GATE_CROSSING_POWER_BOOST_PCT if diff == "HARD" else 5.0
                power_pct = round(min(100.0, power_pct + boost), 1)
            if diff == "NORMAL":
                aim_deg = round((aim_deg + random.uniform(-3.0, 3.0) + 180.0) % 360.0 - 180.0, 2)
                power_pct = round(max(15.0, min(100.0, power_pct + random.uniform(-5.0, 5.0))), 1)
                llm_out["voice_comment"] = "안정적인 각도로 코스를 공략하겠습니다."
            else:
                llm_out["voice_comment"] = llm_out.get("voice_comment") or "경사와 장애물까지 계산해 정밀 타격합니다!"
            return geo_plan, aim_deg, dist_mm, power_pct, geo_plan["strategy"]

        # 기하 플래너가 경로를 못 찾았을 때의 폴백 (기존 장애물 우회 + 스파크)
        strategy = llm_out["strategy"]
        if opponent_ball is not None and strategy != "SPARK_ATTACK":
            opp_coords = dict(opponent_ball.get("base_coords", opponent_ball))
            opp_coords["radius_mm"] = 12.5
            obstacles.append(opp_coords)

        if strategy == "SPARK_ATTACK" and opponent_ball is not None:
            target_pos = opponent_ball
        elif strategy == "DEFENSIVE_POSITIONING" and target_gate is not None:
            target_pos = compute_gate_approach_point(target_gate)
        else:
            strategy = "PASS_GATE"
            target_pos = target_gate if target_gate is not None else goal_pole

        if strategy == "PASS_GATE" and not check_line_of_sight(robot_ball, target_pos, obstacles):
            detour_pt = find_detour_target(robot_ball, target_pos, obstacles, clearance_mm=14.0)
            if detour_pt is not None:
                strategy = "DEFENSIVE_POSITIONING"
                target_pos = detour_pt
                llm_out["tactical_intent"] = "식물/암초/기물 경로 간섭 감지 -> 우회 안전 지점으로 포지셔닝"
            elif opponent_ball is not None:
                strategy = "SPARK_ATTACK"
                target_pos = opponent_ball
                llm_out["tactical_intent"] = "경로 상 상대 공 간섭 감지 -> 스파크 견제로 전환"
            elif target_gate is not None:
                strategy = "DEFENSIVE_POSITIONING"
                target_pos = compute_gate_approach_point(target_gate)
                llm_out["tactical_intent"] = "직선 경로 간섭 감지 -> 게이트 정면 진입 위치로 보정"

        aim_deg, dist_mm = calculate_aim_and_distance(robot_ball, target_pos)
        power_pct = distance_to_power(
            dist_mm,
            friction_factor=eff_k,
            max_range_mm=self.arena_max_range_mm,
        )
        if strategy == "PASS_GATE" and target_pos is target_gate:
            power_pct = round(min(100.0, power_pct + (GATE_CROSSING_POWER_BOOST_PCT if diff == "HARD" else 5.0)), 1)
        if diff == "NORMAL":
            aim_deg = round((aim_deg + random.uniform(-3.0, 3.0) + 180.0) % 360.0 - 180.0, 2)
            power_pct = round(max(15.0, min(100.0, power_pct + random.uniform(-5.0, 5.0))), 1)
        return target_pos, aim_deg, dist_mm, power_pct, strategy

    def _publish_preview_commentary(self, state: Dict[str, Any], plan: Dict[str, Any], cmd: ShotCommand) -> None:
        try:
            if self.shot_pub.topic_name != "/self_test/strategy_preview":
                return
            reason = plan.get("reason")
            if reason not in (
                "direct_gate_crossing",
                "prepare_gate_entry",
                "goal_pole_preview",
                "prepare_goal_entry",
                "detour_plant_obstacle",
            ):
                return
            payload = {
                "kind": "AI_SOLO_PREVIEW",
                "game_id": state["game_id"],
                "turn_number": int(state["turn_number"]),
                "player_id": state["current_player_id"],
                "reason": reason,
                "aim_deg": float(cmd.aim_deg),
                "power_percent": float(cmd.power_percent),
                "timestamp": float(cmd.timestamp),
            }
            msg = String()
            msg.data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
            self.preview_commentary_pub.publish(msg)
        except Exception as exc:
            self.get_logger().warning(f"Preview commentary unavailable: {type(exc).__name__}")

    def _note_dispatch_status(self, db: GateballMongoHandler, state: Dict[str, Any], status: str) -> None:
        try:
            _record_solo_dispatch(db, state, status)
        except Exception as exc:
            self.get_logger().error(f"AI_SOLO dispatch status write failed; reservation retained: {exc}")

    def plan_and_strike(self, state: Dict[str, Any]) -> Optional[ShotCommand]:
        """최신 DB/스캔을 조회하고 전술·기하·마찰 보정을 거쳐 /hri/shot_command를 발행합니다."""
        gid = state["game_id"]
        turn_num = int(state["turn_number"])
        ai_player_id = state["current_player_id"]

        db = self._ensure_db()
        if db is None:
            return self._pre_dispatch_retry(state, "db_unavailable")

        solo = state.get("game_mode") == "AI_SOLO"
        preview_mode = self.shot_pub.topic_name == "/self_test/strategy_preview"
        if solo:
            if not preview_mode and not self.allow_live_solo_shot:
                self.get_logger().error("AI_SOLO live shot disabled (allow_live_solo_shot=False); no shot")
                return None
            if _solo_dispatch_collection(db).find_one({"_id": _solo_dispatch_key(state)}, {"_id": 1}):
                self.get_logger().warning("AI_SOLO: turn already reserved; no duplicate shot")
                return None

        game = db.get_game(gid)
        latest_scan = db.get_latest_field_scan(gid)
        if not latest_scan:
            self.get_logger().warning(f"No field_scan available for game_id={gid}")
            return self._pre_dispatch_retry(state, "db_scan_not_ready")

        live_before = None
        if solo and self.solo_require_fresh_scan:
            with self._state_lock:
                live_before = self._fresh_solo_scan_locked(state)
            if live_before is None:
                self.get_logger().warning("AI_SOLO: no fresh valid live scan; shot withheld")
                return self._pre_dispatch_retry(state, "live_scan_not_ready")
            latest_scan = dict(latest_scan, balls=live_before["balls"], gates=live_before["gates"])
        elif not solo:
            with self._state_lock:
                live_vs = self._fresh_solo_scan_locked(state)
            if live_vs is not None:
                latest_scan = dict(latest_scan, balls=live_vs["balls"], gates=live_vs["gates"])

        players = (game or {}).get("players", [])
        ai_player = next(
            (
                p for p in players
                if p.get("player_type") == "AI_BOT" or p.get("player_id") == ai_player_id
            ),
            None,
        )
        human_player = next((p for p in players if p is not ai_player), None)
        difficulty = (
            str(state.get("difficulty") or (ai_player or {}).get("ai_settings", {}).get("difficulty") or "NORMAL")
            .strip()
            .upper()
        )
        if difficulty not in ("EASY", "NORMAL", "HARD"):
            difficulty = "NORMAL"

        desired_ball_id = (ai_player or {}).get("ball_id", "b_red")
        balls = latest_scan.get("balls", [])
        robot_ball = next(
            (b for b in balls if b.get("ball_id") in (desired_ball_id, "b_orange") and b.get("ball_id") != "b_white"),
            None,
        )
        if robot_ball is None:
            robot_ball = next((b for b in balls if b.get("ball_id") == desired_ball_id), None)
        if robot_ball is None and balls:
            robot_ball = next((b for b in balls if b.get("ball_id") == "b_white"), balls[0])
        if robot_ball is None:
            self.get_logger().warning(f"No ball detected in latest field_scan for game_id={gid}")
            return None

        robot_ball_id = str(robot_ball.get("ball_id", desired_ball_id))
        opponent_ball = next((b for b in balls if b.get("ball_id") != robot_ball_id), None)

        target_gate_num = int(
            state.get("red_gate_progress")
            or (ai_player or {}).get("gate_progress")
            or 1
        )
        if solo:
            target_gate_num = int(state["red_gate_progress"])
            if target_gate_num not in (1, 2, 3, 4):
                return None
        gates = latest_scan.get("gates", [])
        target_gate = next(
            (g for g in gates if int(g.get("gate_number", -1)) == target_gate_num),
            None,
        )
        goal_pole = latest_scan.get("goal_pole", {"base_coords": {"x": 0.0, "y": 0.0}})

        # 직전 AI 턴의 결정/로봇 로그/스캔 대조 (Closed-loop 보정 & 미스샷 판정)
        prev_decisions = db.get_ai_decisions(gid)
        prev_decision = prev_decisions[-1] if prev_decisions else None
        prev_logs = db.get_robot_logs(gid)
        prev_shot_log = prev_logs[-1] if prev_logs else None
        recent_scans = list(
            db.field_scans.find({"game_id": gid}).sort("scanned_at", DESCENDING).limit(2)
        )
        prev_scan_after = recent_scans[0] if len(recent_scans) >= 1 else latest_scan
        prev_scan_before = recent_scans[1] if len(recent_scans) >= 2 else None

        retry_key = (gid, turn_num - 1)
        misshot_retry = False
        if (
            (solo or difficulty == "HARD")
            and prev_shot_log is not None
            and retry_key not in self._retried_turns
            and is_misshot(prev_shot_log, prev_scan_before, prev_scan_after, ball_id=robot_ball_id)
        ):
            self._retried_turns.add(retry_key)
            misshot_retry = True

        friction_k = compute_friction_factor(
            prev_shot_log=prev_shot_log,
            prev_scan_before=prev_scan_before,
            prev_scan_after=prev_scan_after,
            prev_decision=prev_decision,
            ball_id=robot_ball_id,
        )

        ai_score = int((ai_player or {}).get("current_score", state.get("red_score", 0)))
        human_score = int((human_player or {}).get("current_score", state.get("white_score", 0)))
        human_gate_prog = int(state.get("white_gate_progress") or (human_player or {}).get("gate_progress") or 1)
        default_target_id = f"gate_{target_gate_num}" if target_gate_num <= 3 else "goal_pole"
        plant_obstacles = load_plant_obstacles(self.locked_plants_path)

        board_context = {
            "game_id": gid,
            "turn_number": turn_num,
            "difficulty": difficulty,
            "robot_ball": robot_ball.get("base_coords", {}),
            "opponent_ball": opponent_ball.get("base_coords", {}) if opponent_ball else None,
            "target_gate_num": target_gate_num,
            "target_gate_pos": target_gate,
            "goal_pole": goal_pole.get("base_coords", {}),
            "plant_obstacles": [
                {
                    "id": o["id"],
                    "name": o["name"],
                    "x": round(o["x"], 1),
                    "y": round(o["y"], 1),
                    "radius_mm": o["radius_mm"],
                }
                for o in plant_obstacles
            ],
            "score_gap": ai_score - human_score,
            "human_gate_progress": human_gate_prog,
            "friction_factor": friction_k,
            "misshot_retry": misshot_retry,
            "default_target_id": default_target_id,
        }

        if misshot_retry:
            llm_out = {
                "model": "misshot_retry",
                "strategy": "PASS_GATE",
                "target_object_id": default_target_id,
                "tactical_intent": "직전 샷 F/T 충격량(<12N) 및 이동 부족(<=5mm)으로 1회 재타격 수행",
                "confidence": 1.0,
                "voice_comment": "방금 샷이 빗나가서 한 번 더 정확히 노려보겠습니다!",
            }
        elif solo or difficulty == "HARD":
            llm_out = self._ask_llm_strategy(board_context)
        else:
            llm_out = {
                "model": f"deterministic_{difficulty.lower()}",
                "strategy": "PASS_GATE",
                "target_object_id": default_target_id,
                "tactical_intent": f"난이도({difficulty}) 기반 전략",
                "confidence": 0.85,
                "voice_comment": "목표 지점을 향해 안정적으로 타격하겠습니다.",
            }

        selected = self._select_target_and_math(
            robot_ball=robot_ball,
            opponent_ball=opponent_ball,
            target_gate=target_gate,
            goal_pole=goal_pole,
            gates=gates,
            target_gate_num=target_gate_num,
            llm_out=llm_out,
            friction_factor=friction_k,
            plant_obstacles=plant_obstacles,
            solo=solo,
            difficulty=difficulty,
            score_gap=(ai_score - human_score),
            human_gate_progress=human_gate_prog,
        )
        if selected is None:
            self.get_logger().warning("[AI_SOLO_GEOMETRY] no feasible 2D route; no command")
            return self._pre_dispatch_retry(state, "no_geometry_route")
        target_plan, aim_deg, dist_mm, power_pct, final_strategy = selected
        llm_out["strategy"] = final_strategy

        decision_doc: Dict[str, Any] = {
            "_id": f"dec_{gid}_t{turn_num}",
            "game_id": gid,
            "turn_number": turn_num,
            "player_id": ai_player_id,
            "timestamp": utc_now(),
            "board_context": board_context,
            "llm_output": llm_out,
            "calculated_action": {
                "aim_deg": aim_deg,
                "power_percent": power_pct,
                "friction_factor": friction_k,
                "predicted_travel_dist_mm": dist_mm,
                "is_reach_valid": None if preview_mode else True,
            },
        }
        if solo:
            if live_before is not None:
                decision_doc["live_scan_stamp"] = live_before["stamp"]
            decision_doc["calculated_action"]["geometry_preview"] = target_plan
        else:
            db.save_ai_decision(decision_doc)

        cmd = ShotCommand()
        cmd.sender = "AI_STRATEGY"
        cmd.player_id = ai_player_id
        cmd.aim_deg = float(aim_deg)
        cmd.power_percent = float(power_pct)
        cmd.timestamp = time.time()

        if solo:
            if self.solo_require_fresh_scan and live_before is not None:
                with self._state_lock:
                    live_after = self._fresh_solo_scan_locked(state)
                    if live_after is None or not _live_scan_unchanged(live_before, live_after):
                        self.get_logger().warning("AI_SOLO: scan/state changed during planning; shot withheld")
                        return self._pre_dispatch_retry(state, "scan_changed_before_reservation")

            state.pop("_pre_dispatch_retry", None)
            if not _reserve_solo_dispatch(db, state):
                self.get_logger().warning("AI_SOLO: reservation refused; shot withheld")
                return None

            valid = True
            try:
                db.save_ai_decision(decision_doc)
                with self._state_lock:
                    if self.solo_require_fresh_scan and live_before is not None:
                        live_after = self._fresh_solo_scan_locked(state)
                        valid = live_after is not None and _live_scan_unchanged(live_before, live_after)
                    if valid:
                        cmd.timestamp = time.time()
                        self._is_executing = True
                        self.shot_pub.publish(cmd)
            except Exception:
                self._note_dispatch_status(db, state, "UNCERTAIN")
                raise
            if not valid:
                self._note_dispatch_status(db, state, "WITHHELD")
                self.get_logger().warning("AI_SOLO: scan/state changed after reservation; shot withheld")
                return None
            self._note_dispatch_status(db, state, "PUBLISHED")
            if preview_mode:
                self._publish_preview_commentary(state, target_plan, cmd)
        else:
            with self._state_lock:
                self._is_executing = True
            self.shot_pub.publish(cmd)

        self.get_logger().info(
            f"[AI_STRATEGY] game={gid} turn={turn_num} strategy={final_strategy} "
            f"aim={aim_deg:.1f}° power={power_pct:.1f}% k={friction_k:.2f}"
        )
        return cmd

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._db is not None:
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None


def main(args=None) -> None:
    rclpy.init(args=args)
    node = AIStrategyNode()
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
