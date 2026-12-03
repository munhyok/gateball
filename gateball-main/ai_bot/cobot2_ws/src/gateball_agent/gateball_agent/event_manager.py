"""/game/event JSON 페이로드를 음성 브리핑 문장으로 변환하고 중복을 방지하는 매니저."""

from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


EVENT_PRIORITY = {
    "ROBOT_ERROR": 0,
    "GAME_END": 1,
    "ONE_MINUTE_LEFT": 2,
    "GOAL_POLE": 2,
    "GATE_PASS": 3,
    "SPARK_TOUCH": 3,
    "OUT_OF_BOUNDS": 4,
    "GATE_FAIL": 5,
    "TURN_STARTED": 6,
}


@dataclass(order=True)
class BriefingTask:
    priority: int
    seq: int
    source: str = field(compare=False)
    text: str = field(compare=False)
    game_id: str = field(compare=False, default="")
    turn_number: int = field(compare=False, default=0)  # AI_SOLO_COMMENTARY_STEP8
    expires_at: float = field(compare=False, default=0.0)


class EventBriefingManager:
    """/game/event 메시지를 파싱해 중복 제거(최대 512개) 후 한국어 중계 멘트를 생성합니다."""

    def __init__(self) -> None:
        self._seq = 0
        self._seen: OrderedDict[str, None] = OrderedDict()

    def build_task(self, raw_json: str) -> Optional[BriefingTask]:
        try:
            payload: Dict[str, Any] = json.loads(raw_json)
        except json.JSONDecodeError:
            self._seq += 1
            clean = raw_json.strip()
            if not clean:
                return None
            return BriefingTask(priority=5, seq=self._seq, source="EVENT_BRIEFING", text=clean)

        event_id = payload.get("event_id")
        if isinstance(event_id, str) and event_id:
            if event_id in self._seen:
                return None
            self._seen[event_id] = None
            if len(self._seen) > 512:
                self._seen.popitem(last=False)

        self._seq += 1
        event_type = str(payload.get("type", "UNKNOWN")).upper()
        game_id = str(payload.get("game_id", ""))
        player_id = str(payload.get("player_id", "플레이어"))
        score_points = payload.get("score_points", 0)
        explicit_msg = str(payload.get("message", "")).strip()

        if explicit_msg:
            text = explicit_msg
        else:
            templates = {
                "TURN_STARTED": f"이제 {player_id}의 타격 차례입니다.",
                "GATE_PASS": (
                    f"축하합니다! {player_id}가 게이트를 통과해 {score_points}점을 획득했습니다!"
                    if isinstance(score_points, int) and score_points > 0
                    else f"축하합니다! {player_id}가 게이트를 통과했습니다!"
                ),
                "GATE_FAIL": "아쉽네요. 다음에는 타격 방향을 확인해 보세요.",
                "SPARK_TOUCH": f"{player_id}가 상대 공을 적중시켜 스파크 기회를 얻었습니다!",
                "OUT_OF_BOUNDS": "공이 경기장을 벗어났습니다.",
                "ONE_MINUTE_LEFT": "경기 시간이 1분 남았습니다.",
                "GOAL_POLE": f"{player_id}가 골폴을 명중시켰습니다!",
                "ROBOT_ERROR": "로봇에 문제가 발생했습니다. 담당자에게 확인해 주세요.",
                "GAME_END": "경기가 종료되었습니다. 최종 점수를 확인해 보세요.",
            }
            text = templates.get(event_type, f"경기 이벤트가 발생했습니다: {event_type}")

        priority = EVENT_PRIORITY.get(event_type, 5)
        return BriefingTask(
            priority=priority,
            seq=self._seq,
            source="EVENT_BRIEFING",
            text=text,
            game_id=game_id,
        )
