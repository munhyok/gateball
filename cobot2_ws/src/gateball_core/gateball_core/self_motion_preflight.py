"""Phase 3 motion preflight & offline geometry guard for M0609."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Optional, Tuple


def legacy_context(msg: Any) -> Tuple[str, int, str, str, str, str]:
    return (
        str(getattr(msg, "game_id", "") or "").strip(),
        int(getattr(msg, "turn_number", 0) or 0),
        str(getattr(msg, "game_mode", "") or "").strip().upper(),
        str(getattr(msg, "status", "") or "").strip().upper(),
        str(getattr(msg, "current_player_type", "") or "").strip().upper(),
        str(getattr(msg, "current_player_id", "") or "").strip(),
    )


def legacy_allowed(
    context: Optional[Tuple[str, int, str, str, str, str]],
    received: float,
    now: float,
    allow_solo: bool = False,
    max_age_sec: float = 3.5,
) -> bool:
    if not context or not context[0] or context[1] <= 0:
        return False
    allowed_modes = ("AI_VS_HUMAN", "AI_SOLO") if allow_solo else ("AI_VS_HUMAN",)
    return bool(
        context[2] in allowed_modes
        and context[3] in ("PLAYING", "IN_PROGRESS")
        and context[4] == "AI_BOT"
        and bool(context[5])
        and 0.0 <= (now - received) <= max_age_sec
    )


def _finite(v: Any) -> bool:
    return type(v) in (float, int) and math.isfinite(v)


def report(ball_xy, aim_deg: float, surface_z: float, calib: dict) -> dict:
    from gateball_core.physics.trajectory_math import compute_robot_align_pose, point_in_polygon

    result = {
        "mode": "OFFLINE_GEOMETRY_ONLY",
        "motion_authorized": False,
        "geometry_ok": False,
        "checks": {},
        "unverified": [
            "live TCP/tool and calibration",
            "joint IK and singularities along path",
            "robot links and mallet swept volume",
            "wall/gate/terrain collisions",
            "fresh real ball and controller feedback",
            "physical impact and safe return",
        ],
    }
    try:
        if len(ball_xy) != 2 or not all(_finite(v) for v in (*ball_xy, aim_deg, surface_z)):
            raise ValueError("invalid input")
        if not -360 <= aim_deg <= 360 or surface_z < 0:
            raise ValueError("invalid angle or surface height")
        for name in ("arena_corners_mm", "base_corners_mm"):
            poly = calib[name]
            if len(poly) != 4 or any(len(p) != 2 or not all(_finite(v) for v in p) for p in poly):
                raise ValueError("invalid " + name)
        for name in (
            "min_reach_mm",
            "max_reach_mm",
            "z_floor_base_mm",
            "z_safe_clearance_mm",
            "z_min_limit_mm",
            "z_surface_max_mm",
            "back_offset_mm",
            "base_rx_deg",
            "base_ry_deg",
            "base_rz_zero_deg",
            "rz_sign",
        ):
            if not _finite(calib[name]):
                raise ValueError("invalid " + name)
        if not 0 <= calib["min_reach_mm"] < calib["max_reach_mm"] or not 0 <= surface_z <= calib["z_surface_max_mm"]:
            raise ValueError("invalid reach limits or surface height")
        if calib["z_safe_clearance_mm"] <= 0 or calib["z_min_limit_mm"] < 0:
            raise ValueError("invalid Z limits")
        off = calib["mallet_tcp_offset_mm"]
        if len(off) != 2 or not all(_finite(v) for v in off):
            raise ValueError("invalid TCP offset")
        if not point_in_polygon(*ball_xy, calib["arena_corners_mm"]):
            raise ValueError("ball outside arena")
        plan = compute_robot_align_pose(tuple(ball_xy), aim_deg, surface_z_mm=surface_z, calib=calib)
        if not all(
            _finite(v)
            for v in (*plan["ball_base_xy"], *plan["strike_pose"], *plan["approach_pose"], plan["reach_mm"])
        ):
            raise ValueError("nonfinite result")
        result["plan"] = plan
        result["checks"] = {
            "nominal_reach": bool(plan["is_reach_valid"]),
            "ball_in_base_polygon": point_in_polygon(*plan["ball_base_xy"], calib["base_corners_mm"]),
            "alignment_in_base_polygon": point_in_polygon(*plan["align_xy"], calib["base_corners_mm"]),
            "nominal_z": plan["z_safe"] > plan["z_strike"] >= calib["z_min_limit_mm"],
        }
        result["geometry_ok"] = all(result["checks"].values())
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> None:
    import yaml

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--ball", nargs=2, type=float, required=True)
    ap.add_argument("--aim", type=float, required=True)
    ap.add_argument("--surface-z", type=float, required=True)
    args = ap.parse_args()
    data = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    print(
        json.dumps(
            report(args.ball, args.aim, args.surface_z, data["robot_calibration"]),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
