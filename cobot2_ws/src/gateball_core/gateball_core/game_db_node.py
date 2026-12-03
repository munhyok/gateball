"""ROS 2 토픽(/game/state, /vision/field_scan, /game/event)을 구독해 MongoDB에 동기화하는 노드."""

from __future__ import annotations

import json
import math
import queue
import threading
import time
import uuid
from typing import Any, Dict, Optional, Tuple

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from gateball_msgs.msg import FieldScan, GameState
from gateball_core.db.mongo_handler import GateballMongoHandler, utc_now


def _normalize_status(raw_status: str) -> str:
    upper = (raw_status or "").strip().upper()
    if upper in ("PLAYING", "IN_PROGRESS"):
        return "IN_PROGRESS"
    if upper in ("FINISHED", "COMPLETED"):
        return "COMPLETED"
    if upper in ("PAUSED", "ABORTED"):
        return upper
    return "READY"


class GameDbSyncNode(Node):
    """GUI/비전/게임 이벤트를 비동기 워커 큐로 받아 MongoDB 5대 컬렉션에 적재합니다."""

    def __init__(self) -> None:
        super().__init__("gateball_db_node")

        self.declare_parameter("scan_min_move_mm", 5.0)
        self.declare_parameter("scan_min_interval_sec", 2.0)

        self.scan_min_move_mm = float(self.get_parameter("scan_min_move_mm").value)
        self.scan_min_interval_sec = float(self.get_parameter("scan_min_interval_sec").value)

        self._task_queue: queue.Queue[Optional[Tuple[str, Any]]] = queue.Queue(maxsize=256)
        self._stop_event = threading.Event()
        self._db: Optional[GateballMongoHandler] = None
        self._last_db_retry_ts = 0.0

        # 최신 상태 캐시 (DB 워커 스레드에서만 접근)
        self._active_game_id: Optional[str] = None
        self._created_games: set[str] = set()
        self._turn_counters: Dict[str, int] = {}
        self._last_scan_payload: Dict[str, Dict[str, Any]] = {}
        self._last_saved_ball_xy: Dict[str, Tuple[float, float]] = {}
        self._last_saved_scan_ts: Dict[str, float] = {}
        self._goal_poles: Dict[str, Dict[str, float]] = {}

        self.create_subscription(GameState, "/game/state", self._on_game_state, 10)
        self.create_subscription(FieldScan, "/vision/field_scan", self._on_field_scan, 10)
        self.create_subscription(String, "/game/event", self._on_game_event, 10)

        self._worker = threading.Thread(target=self._run_worker, daemon=True)
        self._worker.start()

        self.get_logger().info(
            "GameDbSyncNode initialized (/game/state, /vision/field_scan, /game/event -> MongoDB)."
        )

    def _enqueue(self, kind: str, payload: Any) -> None:
        try:
            self._task_queue.put_nowait((kind, payload))
        except queue.Full:
            # 큐가 가득 차면 오래된 scan 등을 덮어쓰기 위해 드롭 경고만 출력
            self.get_logger().warning(f"DB sync queue full, dropping {kind}")

    def _on_game_state(self, msg: GameState) -> None:
        self._enqueue(
            "STATE",
            {
                "game_id": (msg.game_id or "").strip(),
                "game_mode": (msg.game_mode or "PRACTICE").strip(),
                "status": _normalize_status(msg.status),
                "turn_number": int(msg.turn_number),
                "current_player_id": (msg.current_player_id or "player_1").strip(),
                "current_player_type": (msg.current_player_type or "HUMAN").strip(),
                "red_score": int(msg.red_score),
                "red_gate_progress": int(msg.red_gate_progress),
                "white_score": int(msg.white_score),
                "white_gate_progress": int(msg.white_gate_progress),
                "difficulty": (getattr(msg, "difficulty", "") or "NORMAL").strip().upper() or "NORMAL",
            },
        )

    def _on_field_scan(self, msg: FieldScan) -> None:
        gid = (msg.game_id or "").strip()
        if not gid:
            return

        balls = []
        for idx, bid in enumerate(msg.ball_ids):
            pos = msg.ball_positions[idx] if idx < len(msg.ball_positions) else None
            color = msg.ball_colors[idx] if idx < len(msg.ball_colors) else "WHITE"
            in_bounds = bool(msg.balls_in_bounds[idx]) if idx < len(msg.balls_in_bounds) else True
            norm_bid = "b_white" if bid in ("white_ball", "b_white") else bid
            balls.append(
                {
                    "ball_id": norm_bid,
                    "color": str(color).upper(),
                    "base_coords": {
                        "x": round(float(pos.x), 2) if pos else 0.0,
                        "y": round(float(pos.y), 2) if pos else 0.0,
                        "z": round(float(pos.z), 2) if pos else 4.0,
                    },
                    "is_in_bounds": in_bounds,
                    "gate_progress": 1,
                }
            )

        gates = []
        for idx, gnum in enumerate(msg.gate_numbers):
            pos = msg.gate_positions[idx] if idx < len(msg.gate_positions) else None
            ang = msg.gate_angles_deg[idx] if idx < len(msg.gate_angles_deg) else 0.0
            gates.append(
                {
                    "gate_number": int(gnum),
                    "base_coords": {
                        "x": round(float(pos.x), 2) if pos else 0.0,
                        "y": round(float(pos.y), 2) if pos else 0.0,
                    },
                    "angle_deg": round(float(ang), 2),
                }
            )

        self._enqueue(
            "SCAN",
            {
                "game_id": gid,
                "scan_trigger": (msg.scan_trigger or "TIMER").strip(),
                "balls": balls,
                "gates": gates,
            },
        )

    def _on_game_event(self, msg: String) -> None:
        raw = (msg.data or "").strip()
        if not raw:
            return
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return
        if isinstance(payload, dict):
            self._enqueue("EVENT", payload)

    def _ensure_db(self) -> Optional[GateballMongoHandler]:
        if self._db is not None:
            return self._db
        now = time.monotonic()
        if now - self._last_db_retry_ts < 5.0:
            return None
        self._last_db_retry_ts = now
        try:
            self._db = GateballMongoHandler(
                auto_ensure_indexes=True,
                server_selection_timeout_ms=2000,
            )
            self.get_logger().info(f"MongoDB connected: db={self._db.db_name}")
            return self._db
        except Exception as exc:
            self.get_logger().warning(f"MongoDB connection unavailable (will retry): {exc}")
            self._db = None
            return None

    def _ensure_game_document(
        self,
        db: GateballMongoHandler,
        game_id: str,
        game_mode: str = "PRACTICE",
        player_id: str = "player_1",
        score: int = 0,
        gate_progress: int = 1,
        red_score: int = 0,
        red_gate_progress: int = 1,
        difficulty: str = "NORMAL",
    ) -> bool:
        if not game_id:
            return False
        if game_id in self._created_games:
            return True

        existing = db.get_game(game_id)
        if existing is not None:
            self._created_games.add(game_id)
            self._active_game_id = game_id
            return True

        # 이전 IN_PROGRESS 게임들은 종료 처리해 최신 활성 게임이 겹치지 않게 유지
        db.games.update_many(
            {"status": "IN_PROGRESS", "_id": {"$ne": game_id}},
            {"$set": {"status": "COMPLETED", "finished_at": utc_now()}},
        )

        mode_upper = (game_mode or "PRACTICE").upper()
        if mode_upper == "AI_SOLO":
            players = [
                {
                    "player_id": "bot_m0609",
                    "name": "로키 봇 (단독 테스트)",
                    "player_type": "AI_BOT",
                    "team": "WHITE",
                    "ball_id": "b_white",
                    "current_score": int(red_score),
                    "gate_progress": int(red_gate_progress),
                    "ai_settings": {
                        "difficulty": (difficulty or "NORMAL").upper(),
                        "tactic_profile": "BALANCED",
                    },
                }
            ]
        else:
            players = [
                {
                    "player_id": "player_1" if mode_upper == "AI_VS_HUMAN" else (player_id or "player_1"),
                    "name": "도전자",
                    "player_type": "HUMAN",
                    "team": "WHITE",
                    "ball_id": "b_white",
                    "current_score": int(score),
                    "gate_progress": int(gate_progress),
                }
            ]
            if mode_upper == "AI_VS_HUMAN":
                players.append(
                    {
                        "player_id": "bot_m0609",
                        "name": "로키 봇",
                        "player_type": "AI_BOT",
                        "team": "RED",
                        "ball_id": "b_red",
                        "current_score": int(red_score),
                        "gate_progress": int(red_gate_progress),
                        "ai_settings": {
                            "difficulty": (difficulty or "NORMAL").upper(),
                            "tactic_profile": "BALANCED",
                        },
                    }
                )

        db.create_game(
            {
                "_id": game_id,
                "game_mode": game_mode or "PRACTICE",
                "status": "IN_PROGRESS",
                "field_config": {
                    "dimensions_mm": [450, 450],
                    "gate_width_mm": 42.0,
                    "max_turns": 30,
                },
                "players": players,
                "turns": [],
            }
        )
        self._created_games.add(game_id)
        self._active_game_id = game_id
        self._turn_counters.setdefault(game_id, 0)
        self.get_logger().info(f"Created MongoDB game document: {game_id}")

        cached_scan = self._last_scan_payload.get(game_id)
        if cached_scan is not None:
            self._save_scan_doc(db, cached_scan, force_trigger="GAME_START")
        return True

    def _save_scan_doc(
        self,
        db: GateballMongoHandler,
        scan: Dict[str, Any],
        force_trigger: Optional[str] = None,
    ) -> None:
        gid = scan["game_id"]
        pole_xy = self._goal_poles.get(gid, {"x": 0.0, "y": 0.0})
        scan_id = f"scan_{gid}_{int(time.time() * 1000)}"
        doc = {
            "_id": scan_id,
            "game_id": gid,
            "scanned_at": utc_now(),
            "scan_trigger": force_trigger or scan.get("scan_trigger", "TIMER"),
            "balls": scan.get("balls", []),
            "gates": scan.get("gates", []),
            "goal_pole": {
                "base_coords": {"x": float(pole_xy.get("x", 0.0)), "y": float(pole_xy.get("y", 0.0))},
                "radius_mm": 15.0,
            },
        }
        db.save_field_scan(doc)
        self._last_saved_scan_ts[gid] = time.monotonic()
        balls = scan.get("balls", [])
        if balls:
            bc = balls[0].get("base_coords", {})
            self._last_saved_ball_xy[gid] = (float(bc.get("x", 0.0)), float(bc.get("y", 0.0)))

    def _process_state(self, db: GateballMongoHandler, data: Dict[str, Any]) -> None:
        gid = data["game_id"]
        status = data["status"]
        if not gid or status == "READY":
            return

        created_now = gid not in self._created_games and db.get_game(gid) is None
        self._ensure_game_document(
            db,
            gid,
            game_mode=data["game_mode"],
            player_id=data["current_player_id"],
            score=data["white_score"],
            gate_progress=data["white_gate_progress"],
            red_score=data.get("red_score", 0),
            red_gate_progress=data.get("red_gate_progress", 1),
            difficulty=data.get("difficulty", "NORMAL"),
        )
        if not created_now:
            mode_upper = (data.get("game_mode") or "").upper()
            if mode_upper == "AI_SOLO":
                db.update_player_progress(
                    gid,
                    "bot_m0609",
                    current_score=data.get("red_score", 0),
                    gate_progress=data.get("red_gate_progress", 1),
                )
            else:
                db.update_player_progress(
                    gid,
                    "player_1",
                    current_score=data["white_score"],
                    gate_progress=data["white_gate_progress"],
                )
                if mode_upper == "AI_VS_HUMAN":
                    db.update_player_progress(
                        gid,
                        "bot_m0609",
                        current_score=data.get("red_score", 0),
                        gate_progress=data.get("red_gate_progress", 1),
                    )
            db.update_game_status(gid, status)

    def _process_scan(self, db: GateballMongoHandler, scan: Dict[str, Any]) -> None:
        gid = scan["game_id"]
        self._last_scan_payload[gid] = scan

        # 아직 게임 시작 전(setup_page)이면 캐시만 해두고 DB에는 적재하지 않음
        if gid not in self._created_games:
            if db.get_game(gid) is None:
                return
            self._created_games.add(gid)

        trigger = scan.get("scan_trigger", "TIMER")
        now = time.monotonic()
        last_ts = self._last_saved_scan_ts.get(gid, 0.0)
        balls = scan.get("balls", [])

        if trigger != "TIMER" or last_ts == 0.0:
            self._save_scan_doc(db, scan)
            return

        if now - last_ts < self.scan_min_interval_sec:
            return

        if balls:
            bc = balls[0].get("base_coords", {})
            curr_xy = (float(bc.get("x", 0.0)), float(bc.get("y", 0.0)))
            prev_xy = self._last_saved_ball_xy.get(gid)
            if prev_xy is not None:
                dist = math.hypot(curr_xy[0] - prev_xy[0], curr_xy[1] - prev_xy[1])
                if dist < self.scan_min_move_mm:
                    return

        self._save_scan_doc(db, scan)

    def _process_event(self, db: GateballMongoHandler, payload: Dict[str, Any]) -> None:
        gid = str(payload.get("game_id", "")).strip() or (self._active_game_id or "")
        if not gid:
            return

        event_type = str(payload.get("type", "UNKNOWN")).upper()
        player_id = str(payload.get("player_id", "player_1")).strip() or "player_1"
        score_points = int(payload.get("score_points", 0) or 0)
        message = str(payload.get("message", "")).strip()

        pole = payload.get("goal_pole")
        if isinstance(pole, dict) and "x" in pole and "y" in pole:
            self._goal_poles[gid] = {"x": float(pole["x"]), "y": float(pole["y"])}

        self._ensure_game_document(db, gid, player_id=player_id)

        if event_type in ("GATE_PASS", "GOAL_POLE", "SPARK_TOUCH", "OUT_OF_BOUNDS", "GATE_FAIL"):
            turn_num = self._turn_counters.get(gid, 0) + 1
            self._turn_counters[gid] = turn_num
            turn_id = f"turn_{turn_num:03d}"
            event_id = str(payload.get("event_id") or f"sev_{uuid.uuid4().hex[:8]}")
            target_gate = payload.get("target_gate")

            db.save_score_event(
                {
                    "_id": event_id,
                    "game_id": gid,
                    "turn_id": turn_id,
                    "ball_id": "b_white",
                    "player_id": player_id,
                    "timestamp": utc_now(),
                    "event_type": event_type,
                    "target_gate": int(target_gate) if target_gate is not None else None,
                    "score_delta": score_points,
                    "bonus_turn_awarded": event_type == "SPARK_TOUCH",
                    "affected_opponent_ball": None,
                    "judgement_reason": message or f"{event_type} 판정",
                    "referee_voice_briefing": message,
                }
            )
            db.append_turn(
                gid,
                {
                    "turn_id": turn_id,
                    "turn_number": turn_num,
                    "player_id": player_id,
                    "started_at": utc_now(),
                    "ended_at": utc_now(),
                    "shot_input": {"source": "GAMEQT_PLAY"},
                    "outcome": event_type,
                    "score_delta": score_points,
                },
            )
            if event_type == "GOAL_POLE":
                db.update_game_status(gid, "COMPLETED")

            cached_scan = self._last_scan_payload.get(gid)
            if cached_scan is not None:
                self._save_scan_doc(db, cached_scan, force_trigger=f"POST_{event_type}")

    def _run_worker(self) -> None:
        while not self._stop_event.is_set():
            try:
                item = self._task_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                self._task_queue.task_done()
                break

            kind, payload = item
            try:
                db = self._ensure_db()
                if db is None:
                    continue
                if kind == "STATE":
                    self._process_state(db, payload)
                elif kind == "SCAN":
                    self._process_scan(db, payload)
                elif kind == "EVENT":
                    self._process_event(db, payload)
            except Exception as exc:
                self.get_logger().error(f"DB sync error ({kind}): {exc}")
                # 연결 끊김 등 발생 시 다음 요청에 재연결 시도
                try:
                    if self._db is not None:
                        self._db.close()
                except Exception:
                    pass
                self._db = None
            finally:
                self._task_queue.task_done()

    def shutdown(self) -> None:
        self._stop_event.set()
        try:
            self._task_queue.put_nowait(None)
        except queue.Full:
            pass
        self._worker.join(timeout=2.0)
        if self._db is not None:
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None


def main(args=None) -> None:
    rclpy.init(args=args)
    node = GameDbSyncNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
