"""자율 대결 AI 모드(Autonomous Opponent Mode) 전담 ROS 2 전략 노드."""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import rclpy
from pymongo import DESCENDING
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node

from gateball_core.db.mongo_handler import GateballMongoHandler, _load_env_file, utc_now
from gateball_core.physics.trajectory_math import (
    calculate_aim_and_distance,
    check_line_of_sight,
    compute_friction_factor,
    compute_gate_approach_point,
    distance_to_power,
    is_misshot,
)
from gateball_msgs.msg import GameState, ShotCommand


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


class AIStrategyNode(Node):
    """GPT-4o 거시 전략 + trajectory_math 물리 엔진 + Closed-loop 마찰 보정 노드."""

    def __init__(self) -> None:
        super().__init__("ai_strategy_node")

        self.declare_parameter("model", "gpt-4o")
        self.declare_parameter("openai_timeout_sec", 10.0)
        self.declare_parameter("arena_max_range_mm", 500.0)

        self.model = str(self.get_parameter("model").value)
        self.openai_timeout_sec = float(self.get_parameter("openai_timeout_sec").value)
        self.arena_max_range_mm = float(self.get_parameter("arena_max_range_mm").value)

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
        self._is_thinking = False
        self._is_executing = False
        self._stop_event = threading.Event()
        self._handled_turns: Set[Tuple[str, int]] = set()
        self._retried_turns: Set[Tuple[str, int]] = set()

        self.cb_group = ReentrantCallbackGroup()
        self.shot_pub = self.create_publisher(ShotCommand, "/hri/shot_command", 10)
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

    def _on_game_state(self, msg: GameState) -> None:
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
            self._handled_turns.add((gid, turn_num))
            self._is_thinking = True

        snapshot = {
            "game_id": gid,
            "turn_number": turn_num,
            "current_player_id": (msg.current_player_id or "bot_m0609").strip() or "bot_m0609",
            "red_score": int(msg.red_score),
            "white_score": int(msg.white_score),
            "red_gate_progress": int(msg.red_gate_progress),
            "white_gate_progress": int(msg.white_gate_progress),
        }
        worker = threading.Thread(
            target=self._run_plan_and_strike,
            args=(snapshot,),
            daemon=True,
        )
        worker.start()

    def _run_plan_and_strike(self, state: Dict[str, Any]) -> None:
        try:
            self.plan_and_strike(state)
        except Exception as exc:
            self.get_logger().error(f"plan_and_strike failed: {exc}")
        finally:
            with self._state_lock:
                self._is_thinking = False
                self._is_executing = False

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
    ) -> Tuple[Dict[str, Any], float, float, float, str]:
        strategy = llm_out["strategy"]
        obstacles: List[Dict[str, Any]] = []
        if opponent_ball is not None and strategy != "SPARK_ATTACK":
            opp_coords = dict(opponent_ball.get("base_coords", opponent_ball))
            opp_coords["radius_mm"] = 4.0
            obstacles.append(opp_coords)

        for g in gates:
            if int(g.get("gate_number", -1)) == target_gate_num:
                continue
            gc = dict(g.get("base_coords", g))
            gc["radius_mm"] = 8.0
            obstacles.append(gc)

        if strategy == "SPARK_ATTACK" and opponent_ball is not None:
            target_pos = opponent_ball
        elif strategy == "DEFENSIVE_POSITIONING" and target_gate is not None:
            target_pos = compute_gate_approach_point(target_gate)
        else:
            strategy = "PASS_GATE"
            target_pos = target_gate if target_gate is not None else goal_pole

        if strategy == "PASS_GATE" and not check_line_of_sight(robot_ball, target_pos, obstacles):
            if opponent_ball is not None:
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
            friction_factor=friction_factor,
            max_range_mm=self.arena_max_range_mm,
        )
        return target_pos, aim_deg, dist_mm, power_pct, strategy

    def plan_and_strike(self, state: Dict[str, Any]) -> Optional[ShotCommand]:
        """최신 DB/스캔을 조회하고 전술·기하·마찰 보정을 거쳐 /hri/shot_command를 발행합니다."""
        gid = state["game_id"]
        turn_num = int(state["turn_number"])
        ai_player_id = state["current_player_id"]

        db = self._ensure_db()
        if db is None:
            return None

        game = db.get_game(gid)
        latest_scan = db.get_latest_field_scan(gid)
        if not latest_scan:
            self.get_logger().warning(f"No field_scan available for game_id={gid}")
            return None

        players = (game or {}).get("players", [])
        ai_player = next(
            (
                p for p in players
                if p.get("player_type") == "AI_BOT" or p.get("player_id") == ai_player_id
            ),
            None,
        )
        human_player = next((p for p in players if p is not ai_player), None)

        desired_ball_id = (ai_player or {}).get("ball_id", "b_red")
        balls = latest_scan.get("balls", [])
        robot_ball = next((b for b in balls if b.get("ball_id") == desired_ball_id), None)
        if robot_ball is None and balls:
            robot_ball = next((b for b in balls if b.get("ball_id") == "b_white"), balls[0])
        if robot_ball is None:
            self.get_logger().warning(f"No ball detected in latest field_scan for game_id={gid}")
            return None

        robot_ball_id = str(robot_ball.get("ball_id", desired_ball_id))
        opponent_ball = next((b for b in balls if b.get("ball_id") != robot_ball_id), None)

        target_gate_num = int(
            (ai_player or {}).get("gate_progress")
            or state.get("red_gate_progress")
            or 1
        )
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
            prev_shot_log is not None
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
        default_target_id = f"gate_{target_gate_num}" if target_gate_num <= 3 else "goal_pole"

        board_context = {
            "game_id": gid,
            "turn_number": turn_num,
            "robot_ball": robot_ball.get("base_coords", {}),
            "opponent_ball": opponent_ball.get("base_coords", {}) if opponent_ball else None,
            "target_gate_num": target_gate_num,
            "target_gate_pos": target_gate,
            "goal_pole": goal_pole.get("base_coords", {}),
            "score_gap": ai_score - human_score,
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
        else:
            llm_out = self._ask_llm_strategy(board_context)

        _, aim_deg, dist_mm, power_pct, final_strategy = self._select_target_and_math(
            robot_ball=robot_ball,
            opponent_ball=opponent_ball,
            target_gate=target_gate,
            goal_pole=goal_pole,
            gates=gates,
            target_gate_num=target_gate_num,
            llm_out=llm_out,
            friction_factor=friction_k,
        )
        llm_out["strategy"] = final_strategy

        decision_doc = {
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
                "is_reach_valid": True,
            },
        }
        db.save_ai_decision(decision_doc)

        with self._state_lock:
            self._is_executing = True

        cmd = ShotCommand()
        cmd.sender = "AI_STRATEGY"
        cmd.player_id = ai_player_id
        cmd.aim_deg = float(aim_deg)
        cmd.power_percent = float(power_pct)
        cmd.timestamp = time.time()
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
