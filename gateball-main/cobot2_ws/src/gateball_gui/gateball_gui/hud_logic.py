"""Pure validation helpers for display-only preview messages and captured-map files."""
from __future__ import annotations

import json
import math

REASONS = {
    "direct_gate_crossing": "게이트 통과",
    "prepare_gate_entry": "진입 위치 조정",
    "goal_pole_preview": "골스틱 타격",
}


def plan_message(raw, key, now):
    try:
        if not isinstance(raw, str) or len(raw) > 4096 or key is None:
            return None
        p = json.loads(raw)
        if (
            p["kind"] != "AI_SOLO_PREVIEW"
            or p["player_id"] != "bot_m0609"
            or (p["game_id"], p["turn_number"]) != key
            or type(p["turn_number"]) is not int
        ):
            return None
        a, b, t = (p[k] for k in ("aim_deg", "power_percent", "timestamp"))
        if not all(type(v) in (float, int) and math.isfinite(v) for v in (a, b, t)):
            return None
        if not (-360 <= a <= 360 and 0 <= b <= 100 and -1 <= now - t <= 12):
            return None
        return (key, t), f"{key[1]}턴 계획(미리보기): {REASONS[p['reason']]} · 각도 {a:.2f}° · 파워 {b:.1f}%"
    except (ValueError, TypeError, KeyError, OverflowError):
        return None


def map_data(ball, gates, pole):
    def point(p, n):
        if len(p) != n:
            raise ValueError("좌표 길이 오류")
        vals = tuple(float(x) for x in p)
        if not all(math.isfinite(x) for x in vals) or any(abs(x) > 225 for x in vals[:2]):
            raise ValueError("경기장 좌표 오류")
        return vals

    if set(gates) != {1, 2, 3}:
        raise ValueError("게이트 3개가 필요합니다")
    return point(ball, 2), {k: point(v, 3) for k, v in gates.items()}, point(pole, 2)


def read_map(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    if d.get("kind") != "CAMERA_MAP_FOR_PC_ONLY" or d.get("court_mm") != 450:
        raise ValueError("맵 형식 오류")
    return map_data(d["ball"], {int(k): v for k, v in d["gates"].items()}, d["pole"])
