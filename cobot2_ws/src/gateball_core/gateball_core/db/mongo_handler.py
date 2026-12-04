"""
MongoDB 핸들러 모듈 (m0609.md 섹션 4 명세 기반).

5대 컬렉션(games, ai_decisions, field_scans, robot_logs, score_events) 연결,
인덱스 생성 및 스냅샷/이벤트 CRUD 기능을 제공합니다.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.database import Database


def _load_env_file(env_path: Optional[Path] = None) -> None:
    """python-dotenv가 있으면 사용하고, 없으면 .env 파일을 직접 파싱합니다."""
    candidates = []
    if env_path is not None:
        candidates.append(env_path)
    for parent in Path(__file__).resolve().parents:
        candidates.append(parent / ".env")
        candidates.append(parent / "cobot2_ws" / ".env")
    candidates.append(Path.cwd() / ".env")
    candidates.append(Path("/home/ubuntu/gateball/cobot2_ws/.env"))

    chosen = next((c for c in candidates if c.is_file()), None)
    if chosen is None:
        return

    try:
        from dotenv import load_dotenv

        load_dotenv(chosen, override=False)
        return
    except ImportError:
        pass

    with chosen.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def utc_now() -> datetime:
    """현재 UTC 시각을 반환합니다."""
    return datetime.now(timezone.utc)


class GateballMongoHandler:
    """M0609 미니 게이트볼 시스템용 MongoDB 트랜잭션/스냅샷 핸들러."""

    COLLECTION_NAMES = (
        "games",
        "ai_decisions",
        "field_scans",
        "robot_logs",
        "score_events",
    )

    def __init__(
        self,
        uri: Optional[str] = None,
        db_name: Optional[str] = None,
        env_path: Optional[Path] = None,
        auto_ensure_indexes: bool = True,
        server_selection_timeout_ms: int = 5000,
    ) -> None:
        _load_env_file(env_path)

        self.uri = uri or os.getenv(
            "MONGO_URI",
            "mongodb://gateball:gateball_pw@localhost:27017/gateball?authSource=admin",
        )
        self.db_name = db_name or os.getenv("MONGO_DB_NAME", "gateball")

        self.client: MongoClient = MongoClient(
            self.uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
        )
        self.db: Database = self.client[self.db_name]

        self.games: Collection = self.db["games"]
        self.ai_decisions: Collection = self.db["ai_decisions"]
        self.field_scans: Collection = self.db["field_scans"]
        self.robot_logs: Collection = self.db["robot_logs"]
        self.score_events: Collection = self.db["score_events"]

        self.ping()
        if auto_ensure_indexes:
            self.ensure_indexes()

    def ping(self) -> Dict[str, Any]:
        """MongoDB 서버 연결 상태를 확인합니다."""
        return self.client.admin.command("ping")

    def close(self) -> None:
        """MongoDB 클라이언트를 종료합니다."""
        self.client.close()

    def __enter__(self) -> "GateballMongoHandler":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def ensure_indexes(self) -> None:
        """m0609.md 4.6절 권장 인덱스를 5대 컬렉션에 생성합니다."""
        self.games.create_index(
            [("status", ASCENDING), ("created_at", DESCENDING)],
            name="idx_games_status_created_at",
        )
        self.field_scans.create_index(
            [("game_id", ASCENDING), ("scanned_at", DESCENDING)],
            name="idx_field_scans_game_scanned_at",
        )
        self.ai_decisions.create_index(
            [("game_id", ASCENDING), ("turn_number", ASCENDING)],
            unique=True,
            name="uniq_ai_decisions_game_turn",
        )
        self.robot_logs.create_index(
            [("game_id", ASCENDING), ("turn_id", ASCENDING)],
            name="idx_robot_logs_game_turn",
        )
        self.score_events.create_index(
            [
                ("game_id", ASCENDING),
                ("event_type", ASCENDING),
                ("timestamp", DESCENDING),
            ],
            name="idx_score_events_game_type_ts",
        )

    # ------------------------------------------------------------------
    # 1. games Collection
    # ------------------------------------------------------------------
    def create_game(self, game_doc: Dict[str, Any]) -> str:
        """신규 게임 문서를 삽입하고 _id를 반환합니다."""
        doc = dict(game_doc)
        doc.setdefault("created_at", utc_now())
        doc.setdefault("finished_at", None)
        doc.setdefault("turns", [])
        result = self.games.insert_one(doc)
        return str(result.inserted_id)

    def get_game(self, game_id: str) -> Optional[Dict[str, Any]]:
        """game_id로 게임 문서를 조회합니다."""
        return self.games.find_one({"_id": game_id})

    def get_latest_active_game(self) -> Optional[Dict[str, Any]]:
        """가장 최근 진행 중(IN_PROGRESS)인 게임을 반환합니다."""
        return self.games.find_one(
            {"status": "IN_PROGRESS"},
            sort=[("created_at", DESCENDING)],
        )

    def append_turn(self, game_id: str, turn_doc: Dict[str, Any]) -> bool:
        """게임의 turns 배열에 새 턴 기록을 추가합니다."""
        res = self.games.update_one(
            {"_id": game_id},
            {"$push": {"turns": turn_doc}},
        )
        return res.modified_count > 0

    def update_player_progress(
        self,
        game_id: str,
        player_id: str,
        current_score: int,
        gate_progress: int,
    ) -> bool:
        """특정 플레이어의 점수 및 목표 게이트 진행도를 갱신합니다."""
        res = self.games.update_one(
            {"_id": game_id, "players.player_id": player_id},
            {
                "$set": {
                    "players.$.current_score": current_score,
                    "players.$.gate_progress": gate_progress,
                }
            },
        )
        return res.modified_count > 0

    def update_game_status(
        self,
        game_id: str,
        status: str,
        finished_at: Optional[datetime] = None,
    ) -> bool:
        """게임 상태(READY/IN_PROGRESS/COMPLETED/PAUSED)를 갱신합니다."""
        update_fields: Dict[str, Any] = {"status": status}
        if status == "COMPLETED":
            update_fields["finished_at"] = finished_at or utc_now()
        elif finished_at is not None:
            update_fields["finished_at"] = finished_at

        res = self.games.update_one({"_id": game_id}, {"$set": update_fields})
        return res.modified_count > 0

    # ------------------------------------------------------------------
    # 2. ai_decisions Collection
    # ------------------------------------------------------------------
    def save_ai_decision(self, decision_doc: Dict[str, Any]) -> str:
        """AI 턴 의사결정 및 기하 계산 이력을 저장(또는 갱신)합니다."""
        doc = dict(decision_doc)
        doc.setdefault("timestamp", utc_now())
        gid = doc.get("game_id")
        tnum = doc.get("turn_number")
        if gid is not None and tnum is not None:
            orig_id = doc.pop("_id", f"dec_{gid}_t{tnum}")
            self.ai_decisions.update_one(
                {"game_id": gid, "turn_number": tnum},
                {"$set": doc, "$setOnInsert": {"_id": orig_id}},
                upsert=True,
            )
            existing = self.ai_decisions.find_one(
                {"game_id": gid, "turn_number": tnum}, {"_id": 1}
            )
            return str(existing["_id"]) if existing else str(orig_id)
        self.ai_decisions.replace_one({"_id": doc["_id"]}, doc, upsert=True)
        return str(doc["_id"])

    def link_decision_execution(
        self,
        decision_id: str,
        robot_log_id: str,
        contact_confirmed: bool,
        peak_force_n: float,
        actual_outcome: str,
    ) -> bool:
        """AI 의사결정 문서에 로봇 실행 결과(execution_link)를 연결합니다."""
        res = self.ai_decisions.update_one(
            {"_id": decision_id},
            {
                "$set": {
                    "execution_link": {
                        "robot_log_id": robot_log_id,
                        "contact_confirmed": contact_confirmed,
                        "peak_force_n": peak_force_n,
                        "actual_outcome": actual_outcome,
                    }
                }
            },
        )
        return res.modified_count > 0

    def get_ai_decisions(self, game_id: str) -> List[Dict[str, Any]]:
        """특정 게임의 AI 의사결정 이력을 턴 번호 순으로 반환합니다."""
        return list(
            self.ai_decisions.find({"game_id": game_id}).sort("turn_number", ASCENDING)
        )

    # ------------------------------------------------------------------
    # 3. field_scans Collection
    # ------------------------------------------------------------------
    def save_field_scan(self, scan_doc: Dict[str, Any]) -> str:
        """3D 비전 스냅샷을 저장합니다."""
        doc = dict(scan_doc)
        doc.setdefault("scanned_at", utc_now())
        self.field_scans.replace_one({"_id": doc["_id"]}, doc, upsert=True)
        return str(doc["_id"])

    def get_latest_field_scan(self, game_id: str) -> Optional[Dict[str, Any]]:
        """특정 게임의 가장 최근 비전 스냅샷을 조회합니다."""
        return self.field_scans.find_one(
            {"game_id": game_id},
            sort=[("scanned_at", DESCENDING)],
        )

    # ------------------------------------------------------------------
    # 4. robot_logs Collection
    # ------------------------------------------------------------------
    def save_robot_log(self, robot_log_doc: Dict[str, Any]) -> str:
        """M0609 로봇 제어 및 F/T 충격량 로그를 저장합니다."""
        doc = dict(robot_log_doc)
        doc.setdefault("timestamp", utc_now())
        self.robot_logs.replace_one({"_id": doc["_id"]}, doc, upsert=True)
        return str(doc["_id"])

    def get_robot_logs(self, game_id: str) -> List[Dict[str, Any]]:
        """특정 게임의 로봇 실행 로그를 조회합니다."""
        return list(
            self.robot_logs.find({"game_id": game_id}).sort("timestamp", ASCENDING)
        )

    # ------------------------------------------------------------------
    # 5. score_events Collection
    # ------------------------------------------------------------------
    def save_score_event(self, event_doc: Dict[str, Any]) -> str:
        """공식 경기 판정 이벤트를 저장합니다."""
        doc = dict(event_doc)
        doc.setdefault("timestamp", utc_now())
        self.score_events.replace_one({"_id": doc["_id"]}, doc, upsert=True)
        return str(doc["_id"])

    def get_score_events(
        self,
        game_id: str,
        event_type: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """특정 게임의 판정 이벤트를 최신순으로 조회합니다."""
        query: Dict[str, Any] = {"game_id": game_id}
        if event_type is not None:
            query["event_type"] = event_type
        return list(
            self.score_events.find(query)
            .sort("timestamp", DESCENDING)
            .limit(limit)
        )

    # ------------------------------------------------------------------
    # 유틸리티 / 통계
    # ------------------------------------------------------------------
    def get_collection_counts(self) -> Dict[str, int]:
        """5대 컬렉션별 문서 개수를 반환합니다."""
        return {
            name: self.db[name].count_documents({})
            for name in self.COLLECTION_NAMES
        }
