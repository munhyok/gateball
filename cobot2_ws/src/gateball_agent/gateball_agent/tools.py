"""MongoDB 조회 및 기하·전략 분석 기반 ROKEY Agent Tool 모음 (m0609.md 스키마 + 원본 26종 기능 통합)."""

from __future__ import annotations

import json
import math
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

from pymongo import DESCENDING


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return str(obj)


def _to_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=_json_default)


def _finite(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


class GateballToolRegistry:
    """GateballMongoHandler 기반의 읽기 전용 경기 조회·분석 도구 레지스트리."""

    def __init__(
        self,
        mongo_handler: Optional[Any] = None,
        default_player_id: str = "player_1",
        on_ui_command: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        self._mongo = mongo_handler
        self._last_error: Optional[str] = None
        self.default_player_id = default_player_id
        self._on_ui_command = on_ui_command

    def _get_db(self) -> Optional[Any]:
        if self._mongo is not None:
            return self._mongo
        try:
            from gateball_core.db.mongo_handler import GateballMongoHandler

            self._mongo = GateballMongoHandler(auto_ensure_indexes=False)
            self._last_error = None
            return self._mongo
        except Exception as exc:
            self._last_error = str(exc)
            return None

    def _resolve_game_id(self, db: Any, game_id: Optional[str]) -> Optional[str]:
        if game_id:
            return game_id
        active = db.get_latest_active_game()
        if active:
            return str(active["_id"])
        latest = db.games.find_one({}, sort=[("created_at", DESCENDING)])
        return str(latest["_id"]) if latest else None

    @staticmethod
    def _find_player(game: Dict[str, Any], player_id: str) -> Optional[Dict[str, Any]]:
        for p in game.get("players", []):
            if p.get("player_id") == player_id:
                return p
        players = game.get("players", [])
        return players[0] if players else None

    @staticmethod
    def _find_opponent(game: Dict[str, Any], player_id: str) -> Optional[Dict[str, Any]]:
        for p in game.get("players", []):
            if p.get("player_id") != player_id:
                return p
        return None

    # ------------------------------------------------------------------
    # 기본 조회 도구 (m0609.md 5대 컬렉션 기반)
    # ------------------------------------------------------------------
    def get_current_game_status(self, game_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        game = db.get_game(target_id)
        if not game:
            return _to_json({"error": f"게임을 찾을 수 없습니다: {target_id}"})
        return _to_json({
            "game_id": game["_id"],
            "game_mode": game.get("game_mode"),
            "status": game.get("status"),
            "created_at": game.get("created_at"),
            "finished_at": game.get("finished_at"),
            "turn_count": len(game.get("turns", [])),
            "players": game.get("players", []),
        })

    def get_recent_turns(self, game_id: Optional[str] = None, limit: int = 5) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        game = db.get_game(target_id)
        if not game:
            return _to_json({"error": f"게임을 찾을 수 없습니다: {target_id}"})
        turns = game.get("turns", [])
        return _to_json({"game_id": target_id, "turns": turns[-max(1, limit):]})

    def get_latest_field_scan(self, game_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        scan = db.get_latest_field_scan(target_id)
        if not scan:
            return _to_json({"error": f"비전 스캔 기록이 없습니다: {target_id}"})
        return _to_json(scan)

    def get_score_events(
        self,
        game_id: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 10,
    ) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        events = db.get_score_events(target_id, event_type=event_type, limit=limit)
        return _to_json({"game_id": target_id, "events": events})

    def get_ai_decisions(self, game_id: Optional[str] = None, limit: int = 5) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        decisions = db.get_ai_decisions(target_id)
        return _to_json({"game_id": target_id, "decisions": decisions[-max(1, limit):]})

    def get_robot_impact_stats(self, game_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        logs = db.get_robot_logs(target_id)
        forces = [
            log.get("impact_metrics", {}).get("peak_force_n", 0.0)
            for log in logs
            if _finite(log.get("impact_metrics", {}).get("peak_force_n"))
        ]
        confirmed = sum(
            1 for log in logs if log.get("impact_metrics", {}).get("contact_confirmed")
        )
        return _to_json({
            "game_id": target_id,
            "total_strikes": len(logs),
            "confirmed_hits": confirmed,
            "missed_swings": len(logs) - confirmed,
            "max_peak_force_n": max(forces) if forces else 0.0,
            "avg_peak_force_n": round(sum(forces) / len(forces), 2) if forces else 0.0,
            "note": "최근 로그 통계이며 실시간 안전 상태를 보장하지 않습니다.",
        })

    # ------------------------------------------------------------------
    # 기하/전술/선수 분석 도구 (원본 game_features.py 기능 통합)
    # ------------------------------------------------------------------
    def _compute_ball_to_next_gate(self, db: Any, game_id: str, player_id: str) -> Dict[str, Any]:
        game = db.get_game(game_id)
        if not game:
            return {"error": f"게임을 찾을 수 없습니다: {game_id}"}
        scan = db.get_latest_field_scan(game_id)
        if not scan:
            return {"error": f"비전 스캔 기록이 없습니다: {game_id}"}
        player = self._find_player(game, player_id)
        if not player:
            return {"error": f"플레이어 정보 없음: {player_id}"}

        ball_id = player.get("ball_id")
        target_gate_num = player.get("gate_progress", 1)
        ball = next((b for b in scan.get("balls", []) if b.get("ball_id") == ball_id), None)
        if not ball:
            return {"error": f"공 좌표 없음: {ball_id}"}

        bx = ball.get("base_coords", {}).get("x")
        by = ball.get("base_coords", {}).get("y")
        if not (_finite(bx) and _finite(by)):
            return {"error": "공 좌표가 유효하지 않습니다."}

        if target_gate_num <= 3:
            gate = next(
                (g for g in scan.get("gates", []) if g.get("gate_number") == target_gate_num),
                None,
            )
            if not gate:
                return {"error": f"{target_gate_num}번 게이트 좌표 없음"}
            tx = gate.get("base_coords", {}).get("x")
            ty = gate.get("base_coords", {}).get("y")
            target_label = f"{target_gate_num}번 게이트"
        else:
            pole = scan.get("goal_pole", {})
            tx = pole.get("base_coords", {}).get("x")
            ty = pole.get("base_coords", {}).get("y")
            target_label = "중앙 골폴"

        if not (_finite(tx) and _finite(ty)):
            return {"error": "목표 좌표가 유효하지 않습니다."}

        dx = float(tx) - float(bx)
        dy = float(ty) - float(by)
        dist_mm = math.hypot(dx, dy)
        angle_deg = math.degrees(math.atan2(dy, dx))
        return {
            "game_id": game_id,
            "player_id": player_id,
            "target": target_label,
            "ball_xy_mm": {"x": bx, "y": by},
            "target_xy_mm": {"x": tx, "y": ty},
            "distance_mm": round(dist_mm, 1),
            "aim_angle_deg": round(angle_deg, 1),
            "coordinate_frame": "+X=0도, +Y=90도 수학 좌표 기준 (mm)",
        }

    def calculate_distance(self, game_id: Optional[str] = None, player_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        return _to_json(self._compute_ball_to_next_gate(db, target_id, player_id or self.default_player_id))

    def get_strategy_preview(
        self,
        game_id: Optional[str] = None,
        turn_number: Optional[int] = None,
    ) -> str:
        """AI_SOLO 턴의 저장된 2D 기하 전략 및 발행 상태를 조회합니다."""
        db = self._get_db()
        if db is None:
            return _to_json({"error": "MongoDB 연결 불가"})
        gid = self._resolve_game_id(db, game_id)
        game = db.get_game(gid) if gid else None
        if not game or game.get("game_mode") != "AI_SOLO":
            return _to_json({"error": "AI_SOLO 경기 기록이 없습니다."})
        if turn_number is not None and (type(turn_number) is not int or turn_number < 1):
            return _to_json({"error": "턴 번호가 유효하지 않습니다."})
        query: Dict[str, Any] = {"game_id": gid, "player_id": "bot_m0609"}
        if turn_number is not None:
            query["turn_number"] = turn_number
        doc = db.ai_decisions.find_one(
            query, sort=[("turn_number", DESCENDING), ("timestamp", DESCENDING)]
        )
        if not doc:
            return _to_json({"error": "저장된 AI 전략이 없습니다.", "game_id": gid})
        action = doc.get("calculated_action") or {}
        geometry = action.get("geometry_preview") or {}
        if geometry.get("preview_only") is not True:
            return _to_json(
                {
                    "error": "AI_SOLO 경로 계산 기록이 없습니다.",
                    "game_id": gid,
                    "turn_number": doc.get("turn_number"),
                }
            )
        turn = doc.get("turn_number")
        if type(turn) is not int or turn < 1:
            return _to_json({"error": "저장된 턴 정보가 유효하지 않습니다."})
        reservation = db.db["ai_shot_dispatches"].find_one({"_id": f"{gid}:turn:{turn}"}) or {}
        dispatch_status = reservation.get("status", "UNKNOWN")
        llm = doc.get("llm_output") or {}

        def _point(value: Any) -> Optional[List[float]]:
            if isinstance(value, (list, tuple)) and len(value) == 2 and all(_finite(v) for v in value):
                return [float(value[0]), float(value[1])]
            return None

        start = _point(geometry.get("start_xy"))
        end = _point(geometry.get("end_xy"))
        aim = action.get("aim_deg")
        power = action.get("power_percent")
        distance = action.get("predicted_travel_dist_mm")
        if (
            start is None
            or end is None
            or not all(_finite(v) for v in (aim, power, distance))
            or not 0 <= float(power) <= 100
            or float(distance) < 0
        ):
            return _to_json({"error": "저장된 경로 수치가 유효하지 않습니다."})
        reason = geometry.get("reason")
        explanations = {
            "direct_gate_crossing": "게이트 중심을 지나 반대편으로 이동하는 경로입니다.",
            "prepare_gate_entry": "직접 통과 대신 다음 턴의 진입 위치를 확보하는 경로입니다.",
            "goal_pole_preview": "골스틱 접촉 예상 경로입니다.",
            "prepare_goal_entry": "골스틱 직선 경로 장애물을 피해 우회 진입 위치를 확보하는 경로입니다.",
            "detour_plant_obstacle": "식물/암초 장애물을 피해 우회 안전 지점으로 이동하는 경로입니다.",
        }
        return _to_json(
            {
                "game_id": gid,
                "turn_number": turn,
                "player_id": "bot_m0609",
                "recorded_at": doc.get("timestamp"),
                "game_status": game.get("status"),
                "strategy": geometry.get("strategy"),
                "reason": reason,
                "explanation": explanations.get(reason, "저장된 2D 기하 경로입니다."),
                "requested_strategy": llm.get("requested_strategy"),
                "target_gate_num": (doc.get("board_context") or {}).get("target_gate_num"),
                "start_xy_mm": start,
                "end_xy_mm": end,
                "aim_deg": aim,
                "power_percent": power,
                "predicted_travel_dist_mm": distance,
                "dispatch_status": dispatch_status,
                "is_reach_valid": action.get("is_reach_valid"),
            }
        )

    def recommend_shot(self, game_id: Optional[str] = None, player_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        game = db.get_game(target_id)
        if game and game.get("game_mode") == "AI_SOLO":
            if player_id not in (None, "bot_m0609"):
                return _to_json({"error": "AI_SOLO 플레이어는 bot_m0609입니다."})
            return self.get_strategy_preview(target_id)
        geom = self._compute_ball_to_next_gate(db, target_id, player_id or self.default_player_id)
        if "error" in geom:
            return _to_json(geom)
        dist = geom["distance_mm"]
        # 거리 비례 경험적 파워 추천 (15% ~ 90%)
        rec_power = round(min(90.0, max(18.0, dist * 0.12 + 20.0)), 1)
        geom["recommended_power_percent"] = rec_power
        geom["note"] = "로봇/바닥 마찰 보정 전 기하 기반 참고치입니다."
        return _to_json(geom)

    def _player_stats(self, game: Dict[str, Any], player: Dict[str, Any]) -> Dict[str, Any]:
        pid = player.get("player_id")
        turns = [t for t in game.get("turns", []) if t.get("player_id") == pid]
        outcomes = Counter(t.get("outcome", "UNKNOWN") for t in turns)
        powers = [
            t.get("shot_input", {}).get("power_percent")
            for t in turns
            if _finite(t.get("shot_input", {}).get("power_percent"))
        ]
        return {
            "player_id": pid,
            "name": player.get("name"),
            "team": player.get("team"),
            "player_type": player.get("player_type"),
            "current_score": player.get("current_score", 0),
            "gate_progress": player.get("gate_progress", 1),
            "turn_count": len(turns),
            "outcomes": dict(outcomes),
            "avg_power_percent": round(sum(powers) / len(powers), 1) if powers else None,
        }

    def analyze_players(self, game_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        game = db.get_game(target_id)
        if not game:
            return _to_json({"error": f"게임을 찾을 수 없습니다: {target_id}"})
        return _to_json({
            "game_id": target_id,
            "status": game.get("status"),
            "players_analysis": [self._player_stats(game, p) for p in game.get("players", [])],
        })

    def analyze_shot_failure(self, game_id: Optional[str] = None) -> str:
        db = self._get_db()
        if db is None:
            return _to_json({"error": f"MongoDB 연결 불가: {self._last_error}"})
        target_id = self._resolve_game_id(db, game_id)
        if not target_id:
            return _to_json({"error": "저장된 게임 데이터가 없습니다."})
        game = db.get_game(target_id)
        if not game:
            return _to_json({"error": f"게임을 찾을 수 없습니다: {target_id}"})

        failed_turns = [
            t for t in game.get("turns", []) if t.get("outcome") in ("MISS", "FOUL", "OUT_OF_BOUNDS")
        ]
        missed_logs = [
            log for log in db.get_robot_logs(target_id)
            if not log.get("impact_metrics", {}).get("contact_confirmed", True)
        ]
        return _to_json({
            "game_id": target_id,
            "failed_turns": failed_turns[-3:],
            "missed_swing_logs": missed_logs[-3:],
        })

    def get_gateball_rules(self, topic: str = "general") -> str:
        rules = {
            "general": (
                "미니 게이트볼은 1번→2번→3번 게이트를 순차 통과(각 1점)한 뒤 "
                "중앙 골폴을 맞히면 2점을 획득하는 경기입니다."
            ),
            "spark": (
                "상대 공을 직접 맞히면(SPARK_TOUCH) 보너스 턴(스파크 타격 권한) 1회를 얻습니다."
            ),
            "impact": (
                "두산 M0609 로봇은 get_tool_force() 외력 센싱을 사용하며 "
                "12.0N 이상 충격이 감지될 때 정타로 인정됩니다."
            ),
        }
        return _to_json({"topic": topic, "rule": rules.get(topic, rules["general"])})

    def get_help(self) -> str:
        return _to_json({
            "message": (
                "현재 점수, 턴 기록, 공/게이트 위치, 다음 게이트 거리·추천 각도/파워, "
                "플레이어/로봇 F/T 충격량 통계, AI 전략 결정, 경기 규칙 안내 및 음성 게임 시작 제어를 지원합니다."
            )
        })

    @staticmethod
    def _normalize_game_mode(mode: Optional[str]) -> str:
        raw = str(mode or "PRACTICE").strip().upper()
        aliases = {
            "PRACTICE": "PRACTICE",
            "SOLO_HUMAN": "PRACTICE",
            "HUMAN": "PRACTICE",
            "연습": "PRACTICE",
            "연습모드": "PRACTICE",
            "AI_VS_HUMAN": "AI_VS_HUMAN",
            "AI_HUMAN": "AI_VS_HUMAN",
            "DUAL": "AI_VS_HUMAN",
            "VS": "AI_VS_HUMAN",
            "대결": "AI_VS_HUMAN",
            "AI대결": "AI_VS_HUMAN",
            "AI_SOLO": "AI_SOLO",
            "SOLO": "AI_SOLO",
            "AI": "AI_SOLO",
            "AI솔로": "AI_SOLO",
            "시뮬레이션": "AI_SOLO",
        }
        return aliases.get(raw, "PRACTICE")

    def start_game(
        self,
        mode: str = "PRACTICE",
        difficulty: str = "NORMAL",
        first_turn: str = "HUMAN",
        quick_start: bool = False,
    ) -> str:
        """GUI에 게임 시작(로비 -> 설정/바로 시작) UI 제어 명령을 발행합니다."""
        mode_norm = self._normalize_game_mode(mode)
        diff_raw = str(difficulty or "NORMAL").strip().upper()
        diff_norm = diff_raw if diff_raw in ("EASY", "NORMAL", "HARD") else "NORMAL"
        first_raw = str(first_turn or "HUMAN").strip().upper()
        first_norm = "AI_BOT" if first_raw in ("AI_BOT", "AI", "BOT", "ROBOT") else "HUMAN"
        payload: Dict[str, Any] = {
            "game_mode": mode_norm,
            "difficulty": diff_norm,
            "first_turn": first_norm,
            "quick_start": bool(quick_start),
        }
        if self._on_ui_command is None:
            return _to_json({
                "ok": False,
                "dispatched": False,
                "error": "UI 명령 채널(on_ui_command)이 연결되지 않았습니다.",
                **payload,
            })
        try:
            self._on_ui_command("START_GAME", payload)
        except Exception as exc:
            return _to_json({
                "ok": False,
                "dispatched": False,
                "error": f"UI 시작 명령 전송 실패: {exc}",
                **payload,
            })
        return _to_json({
            "ok": True,
            "dispatched": True,
            "action": "START_GAME",
            **payload,
            "message": "GUI에 게임 시작 명령을 전달했습니다.",
        })

    def get_openai_schemas(self) -> List[Dict[str, Any]]:
        """GPT-4o Chat Completions용 tools 스키마를 반환합니다."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "get_current_game_status",
                    "description": "현재 진행 중이거나 지정된 경기의 점수, 게이트 진행도, 참가자 상태를 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string", "description": "조회할 게임 ID (생략 시 최신 활성 게임)"}
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_recent_turns",
                    "description": "최근 턴 기록(타격 각도, 파워, 결과)을 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string"},
                            "limit": {"type": "integer", "default": 5},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_latest_field_scan",
                    "description": "가장 최근 RealSense 3D 경기장 스캔(공 위치, 게이트 좌표)을 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {"game_id": {"type": "string"}},
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_score_events",
                    "description": "게이트 통과, 스파크 타격, 아웃, 골폴 등 공식 판정 이벤트를 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string"},
                            "event_type": {"type": "string"},
                            "limit": {"type": "integer", "default": 10},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_ai_decisions",
                    "description": "로키 봇의 전략 추론과 파이썬 기하 엔진 계산 결과를 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string"},
                            "limit": {"type": "integer", "default": 5},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_robot_impact_stats",
                    "description": "M0609 로봇의 타격 횟수, 정타율, F/T 센서 최대 충격량(N) 통계를 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {"game_id": {"type": "string"}},
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "calculate_distance",
                    "description": "특정 플레이어 공에서 다음 목표 게이트(또는 골폴)까지의 거리(mm)와 각도를 계산합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string"},
                            "player_id": {"type": "string"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_strategy_preview",
                    "description": "AI_SOLO의 저장된 2D 경로, 전략 선택 이유, 각도/파워 및 발행 상태를 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string"},
                            "turn_number": {"type": "integer", "minimum": 1},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "recommend_shot",
                    "description": "AI_SOLO에서는 저장된 기하 전략을 우선 조회하고, 다른 모드는 다음 게이트 공략을 위한 기하 기반 추천 조준 각도(deg)와 타격 파워(%)를 계산합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "game_id": {"type": "string"},
                            "player_id": {"type": "string"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "analyze_players",
                    "description": "사용자 및 상대(AI 봇)의 점수, 게이트 진행도, 턴 결과 통계를 분석합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {"game_id": {"type": "string"}},
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "analyze_shot_failure",
                    "description": "최근 미스/파울 턴 및 헛스윙(F/T 12N 미만) 로봇 로그를 분석합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {"game_id": {"type": "string"}},
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_gateball_rules",
                    "description": "미니 게이트볼 경기 규칙(general, spark, impact)을 조회합니다.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "topic": {
                                "type": "string",
                                "enum": ["general", "spark", "impact"],
                            }
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_help",
                    "description": "인사 또는 로키가 지원하는 기능 목록을 안내합니다.",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "start_game",
                    "description": (
                        "사용자가 게임/경기 시작 또는 모드 실행을 요청할 때 GUI에서 게임을 시작합니다. "
                        "별도 언급이 없으면 PRACTICE 모드로 시작합니다."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "mode": {
                                "type": "string",
                                "enum": ["PRACTICE", "AI_VS_HUMAN", "AI_SOLO"],
                                "description": "PRACTICE(연습/싱글), AI_VS_HUMAN(AI 대결), AI_SOLO(AI 단독 자동경기/시뮬)",
                            },
                            "difficulty": {
                                "type": "string",
                                "enum": ["EASY", "NORMAL", "HARD"],
                                "description": "AI_VS_HUMAN 난이도 (기본 NORMAL)",
                            },
                            "first_turn": {
                                "type": "string",
                                "enum": ["HUMAN", "AI_BOT"],
                                "description": "AI_VS_HUMAN 선공 주체 (기본 HUMAN)",
                            },
                            "quick_start": {
                                "type": "boolean",
                                "description": "'바로 시작', '이전 세팅으로 시작' 등 빠른 시작 요청 시 true",
                            },
                        },
                    },
                },
            },
        ]

    def dispatch(self, name: str, arguments_json: str) -> str:
        """Tool 이름과 JSON 인자로 함수를 실행하고 JSON 문자열을 반환합니다."""
        handlers: Dict[str, Callable[..., str]] = {
            "get_current_game_status": self.get_current_game_status,
            "get_recent_turns": self.get_recent_turns,
            "get_latest_field_scan": self.get_latest_field_scan,
            "get_score_events": self.get_score_events,
            "get_ai_decisions": self.get_ai_decisions,
            "get_robot_impact_stats": self.get_robot_impact_stats,
            "calculate_distance": self.calculate_distance,
            "get_strategy_preview": self.get_strategy_preview,
            "recommend_shot": self.recommend_shot,
            "analyze_players": self.analyze_players,
            "analyze_shot_failure": self.analyze_shot_failure,
            "get_gateball_rules": self.get_gateball_rules,
            "get_help": self.get_help,
            "start_game": self.start_game,
        }
        fn = handlers.get(name)
        if fn is None:
            return _to_json({"error": f"Unknown tool: {name}"})
        try:
            kwargs = json.loads(arguments_json) if arguments_json else {}
            return fn(**kwargs)
        except Exception as exc:
            return _to_json({"error": f"Tool execution failed ({name}): {exc}"})
