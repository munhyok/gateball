"""
m0609.md 섹션 4 명세 기반 MongoDB Mock 데이터 시딩 스크립트.

사용법:
  python3 seed_mock_data.py
  python3 seed_mock_data.py --reset
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any, Dict, List

from mongo_handler import GateballMongoHandler


def _dt(iso_str: str) -> datetime:
    return datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def build_mock_dataset() -> Dict[str, List[Dict[str, Any]]]:
    """m0609.md 5대 컬렉션 스키마에 맞춘 일관된 Mock 데이터를 생성합니다."""

    # ------------------------------------------------------------------
    # 1. games (진행 중 1건 + 완료 1건)
    # ------------------------------------------------------------------
    games = [
        {
            "_id": "game_20261127_101",
            "game_mode": "AI_VS_HUMAN",
            "status": "IN_PROGRESS",
            "created_at": _dt("2026-11-27T14:10:00.000Z"),
            "finished_at": None,
            "field_config": {
                "dimensions_mm": [2000, 1500],
                "gate_width_mm": 220.0,
                "max_turns": 30,
            },
            "players": [
                {
                    "player_id": "player_1",
                    "name": "도전자",
                    "player_type": "HUMAN",
                    "team": "RED",
                    "ball_id": "b_red",
                    "current_score": 1,
                    "gate_progress": 2,
                },
                {
                    "player_id": "bot_m0609",
                    "name": "로키 봇",
                    "player_type": "AI_BOT",
                    "team": "WHITE",
                    "ball_id": "b_white",
                    "current_score": 1,
                    "gate_progress": 2,
                    "ai_settings": {
                        "difficulty": "NORMAL",
                        "tactic_profile": "BALANCED",
                    },
                },
            ],
            "turns": [
                {
                    "turn_id": "turn_001",
                    "turn_number": 1,
                    "player_id": "player_1",
                    "started_at": _dt("2026-11-27T14:10:15.000Z"),
                    "ended_at": _dt("2026-11-27T14:10:45.000Z"),
                    "pre_scan_id": "scan_2001",
                    "post_scan_id": "scan_2002",
                    "shot_input": {
                        "source": "GESTURE",
                        "aim_angle_deg": 14.2,
                        "power_percent": 55.0,
                        "charge_duration_sec": 1.65,
                    },
                    "outcome": "GATE_PASS",
                    "score_delta": 1,
                },
                {
                    "turn_id": "turn_002",
                    "turn_number": 2,
                    "player_id": "bot_m0609",
                    "started_at": _dt("2026-11-27T14:10:46.000Z"),
                    "ended_at": _dt("2026-11-27T14:11:20.000Z"),
                    "decision_id": "dec_20261127_001",
                    "pre_scan_id": "scan_2002",
                    "post_scan_id": "scan_2003",
                    "shot_input": {
                        "source": "AI_ALGORITHM",
                        "aim_angle_deg": -34.5,
                        "power_percent": 62.0,
                    },
                    "outcome": "SPARK_TOUCH",
                    "score_delta": 0,
                },
                {
                    "turn_id": "turn_003",
                    "turn_number": 3,
                    "player_id": "bot_m0609",
                    "started_at": _dt("2026-11-27T14:11:22.000Z"),
                    "ended_at": _dt("2026-11-27T14:11:50.000Z"),
                    "decision_id": "dec_20261127_002",
                    "pre_scan_id": "scan_2003",
                    "post_scan_id": "scan_2004",
                    "shot_input": {
                        "source": "AI_ALGORITHM",
                        "aim_angle_deg": -151.0,
                        "power_percent": 48.0,
                    },
                    "outcome": "GATE_PASS",
                    "score_delta": 1,
                },
            ],
        },
        {
            "_id": "game_20261127_100",
            "game_mode": "AI_VS_HUMAN",
            "status": "COMPLETED",
            "created_at": _dt("2026-11-27T13:30:00.000Z"),
            "finished_at": _dt("2026-11-27T13:42:10.000Z"),
            "field_config": {
                "dimensions_mm": [2000, 1500],
                "gate_width_mm": 220.0,
                "max_turns": 30,
            },
            "players": [
                {
                    "player_id": "player_1",
                    "name": "도전자",
                    "player_type": "HUMAN",
                    "team": "RED",
                    "ball_id": "b_red",
                    "current_score": 5,
                    "gate_progress": 4,
                },
                {
                    "player_id": "bot_m0609",
                    "name": "로키 봇",
                    "player_type": "AI_BOT",
                    "team": "WHITE",
                    "ball_id": "b_white",
                    "current_score": 2,
                    "gate_progress": 3,
                    "ai_settings": {
                        "difficulty": "EASY",
                        "tactic_profile": "DEFENSIVE",
                    },
                },
            ],
            "turns": [
                {
                    "turn_id": "turn_100_001",
                    "turn_number": 1,
                    "player_id": "player_1",
                    "started_at": _dt("2026-11-27T13:30:20.000Z"),
                    "ended_at": _dt("2026-11-27T13:30:55.000Z"),
                    "pre_scan_id": "scan_1001",
                    "post_scan_id": "scan_1002",
                    "shot_input": {
                        "source": "GESTURE",
                        "aim_angle_deg": 18.0,
                        "power_percent": 78.0,
                        "charge_duration_sec": 2.34,
                    },
                    "outcome": "FOUL",
                    "score_delta": 0,
                },
                {
                    "turn_id": "turn_100_002",
                    "turn_number": 2,
                    "player_id": "bot_m0609",
                    "started_at": _dt("2026-11-27T13:31:00.000Z"),
                    "ended_at": _dt("2026-11-27T13:31:35.000Z"),
                    "decision_id": "dec_20261127_000",
                    "pre_scan_id": "scan_1002",
                    "post_scan_id": "scan_1003",
                    "shot_input": {
                        "source": "AI_ALGORITHM",
                        "aim_angle_deg": -148.0,
                        "power_percent": 35.0,
                    },
                    "outcome": "MISS",
                    "score_delta": 0,
                },
                {
                    "turn_id": "turn_100_003",
                    "turn_number": 3,
                    "player_id": "player_1",
                    "started_at": _dt("2026-11-27T13:41:30.000Z"),
                    "ended_at": _dt("2026-11-27T13:42:10.000Z"),
                    "pre_scan_id": "scan_1003",
                    "post_scan_id": "scan_1004",
                    "shot_input": {
                        "source": "MANUAL_GUI",
                        "aim_angle_deg": 0.5,
                        "power_percent": 50.0,
                    },
                    "outcome": "GOAL_POLE",
                    "score_delta": 2,
                },
            ],
        },
    ]

    # ------------------------------------------------------------------
    # 2. field_scans
    # ------------------------------------------------------------------
    calibration_default = {
        "corners_px": [[120, 80], [520, 85], [515, 470], [125, 465]],
        "plane_zero_offset_mm": 10.5,
        "max_surface_distortion_mm": 83.2,
    }
    gates_default = [
        {"gate_number": 1, "base_coords": {"x": -98.0, "y": 67.0}, "angle_deg": -153.0},
        {"gate_number": 2, "base_coords": {"x": 44.0, "y": -71.0}, "angle_deg": -124.0},
        {"gate_number": 3, "base_coords": {"x": -84.0, "y": -76.0}, "angle_deg": -165.0},
    ]
    goal_pole_default = {"base_coords": {"x": 0.0, "y": 0.0}, "radius_mm": 15.0}

    field_scans = [
        {
            "_id": "scan_2001",
            "game_id": "game_20261127_101",
            "scanned_at": _dt("2026-11-27T14:10:15.000Z"),
            "scan_trigger": "PRE_SHOT",
            "calibration_profile": calibration_default,
            "balls": [
                {
                    "ball_id": "b_red",
                    "color": "RED",
                    "base_coords": {"x": -120.0, "y": 95.0, "z": 10.7},
                    "is_in_bounds": True,
                    "gate_progress": 1,
                },
                {
                    "ball_id": "b_white",
                    "color": "WHITE",
                    "base_coords": {"x": 10.5, "y": 97.1, "z": 10.9},
                    "is_in_bounds": True,
                    "gate_progress": 1,
                },
            ],
            "gates": gates_default,
            "goal_pole": goal_pole_default,
        },
        {
            "_id": "scan_2002",
            "game_id": "game_20261127_101",
            "scanned_at": _dt("2026-11-27T14:10:46.000Z"),
            "scan_trigger": "POST_SHOT_SETTLED",
            "calibration_profile": calibration_default,
            "balls": [
                {
                    "ball_id": "b_red",
                    "color": "RED",
                    "base_coords": {"x": -45.0, "y": 120.0, "z": 10.8},
                    "is_in_bounds": True,
                    "gate_progress": 2,
                },
                {
                    "ball_id": "b_white",
                    "color": "WHITE",
                    "base_coords": {"x": 10.5, "y": 97.1, "z": 10.9},
                    "is_in_bounds": True,
                    "gate_progress": 1,
                },
            ],
            "gates": gates_default,
            "goal_pole": goal_pole_default,
        },
        {
            "_id": "scan_2003",
            "game_id": "game_20261127_101",
            "scanned_at": _dt("2026-11-27T14:11:20.000Z"),
            "scan_trigger": "POST_SHOT_SETTLED",
            "calibration_profile": calibration_default,
            "balls": [
                {
                    "ball_id": "b_red",
                    "color": "RED",
                    "base_coords": {"x": -185.0, "y": 162.0, "z": 10.6},
                    "is_in_bounds": True,
                    "gate_progress": 2,
                },
                {
                    "ball_id": "b_white",
                    "color": "WHITE",
                    "base_coords": {"x": -52.0, "y": 92.0, "z": 10.9},
                    "is_in_bounds": True,
                    "gate_progress": 1,
                },
            ],
            "gates": gates_default,
            "goal_pole": goal_pole_default,
        },
        {
            "_id": "scan_2004",
            "game_id": "game_20261127_101",
            "scanned_at": _dt("2026-11-27T14:11:50.000Z"),
            "scan_trigger": "POST_SHOT_SETTLED",
            "calibration_profile": calibration_default,
            "balls": [
                {
                    "ball_id": "b_red",
                    "color": "RED",
                    "base_coords": {"x": -185.0, "y": 162.0, "z": 10.6},
                    "is_in_bounds": True,
                    "gate_progress": 2,
                },
                {
                    "ball_id": "b_white",
                    "color": "WHITE",
                    "base_coords": {"x": -125.0, "y": 38.0, "z": 10.8},
                    "is_in_bounds": True,
                    "gate_progress": 2,
                },
            ],
            "gates": gates_default,
            "goal_pole": goal_pole_default,
        },
        {
            "_id": "scan_1002",
            "game_id": "game_20261127_100",
            "scanned_at": _dt("2026-11-27T13:30:55.000Z"),
            "scan_trigger": "POST_SHOT_SETTLED",
            "calibration_profile": calibration_default,
            "balls": [
                {
                    "ball_id": "b_red",
                    "color": "RED",
                    "base_coords": {"x": 310.0, "y": 210.0, "z": 10.2},
                    "is_in_bounds": False,
                    "gate_progress": 1,
                },
                {
                    "ball_id": "b_white",
                    "color": "WHITE",
                    "base_coords": {"x": 15.0, "y": 82.0, "z": 10.8},
                    "is_in_bounds": True,
                    "gate_progress": 1,
                },
            ],
            "gates": gates_default,
            "goal_pole": goal_pole_default,
        },
    ]

    # ------------------------------------------------------------------
    # 3. ai_decisions
    # ------------------------------------------------------------------
    ai_decisions = [
        {
            "_id": "dec_20261127_001",
            "game_id": "game_20261127_101",
            "turn_number": 2,
            "player_id": "bot_m0609",
            "timestamp": _dt("2026-11-27T14:10:50.120Z"),
            "board_context": {
                "robot_ball": {"x": 10.5, "y": 97.1, "z": 10.9},
                "opponent_ball": {"x": -45.0, "y": 120.0, "z": 10.8},
                "target_gate_num": 1,
                "target_gate_pos": {"x": -98.0, "y": 67.0, "angle_deg": -153.0},
                "score_gap": -1,
            },
            "llm_output": {
                "model": "gpt-4o",
                "strategy": "SPARK_ATTACK",
                "target_object_id": "b_red",
                "tactical_intent": "상대 빨간 공이 게이트 앞 통과 궤적을 선점하고 있어, 먼저 충돌시켜 외곽으로 방출",
                "confidence": 0.91,
                "voice_comment": "게이트 앞을 잘 막고 계시네요? 공부터 밀어내겠습니다!",
            },
            "calculated_action": {
                "aim_deg": -34.5,
                "power_percent": 62.0,
                "planned_velocity_mmps": 435.0,
                "predicted_travel_dist_mm": 1250.0,
                "is_reach_valid": True,
            },
            "execution_link": {
                "robot_log_id": "rlog_20261127_002",
                "contact_confirmed": True,
                "peak_force_n": 14.8,
                "actual_outcome": "SPARK_TOUCH",
            },
        },
        {
            "_id": "dec_20261127_002",
            "game_id": "game_20261127_101",
            "turn_number": 3,
            "player_id": "bot_m0609",
            "timestamp": _dt("2026-11-27T14:11:25.400Z"),
            "board_context": {
                "robot_ball": {"x": -52.0, "y": 92.0, "z": 10.9},
                "opponent_ball": {"x": -185.0, "y": 162.0, "z": 10.6},
                "target_gate_num": 1,
                "target_gate_pos": {"x": -98.0, "y": 67.0, "angle_deg": -153.0},
                "score_gap": -1,
            },
            "llm_output": {
                "model": "gpt-4o",
                "strategy": "PASS_GATE",
                "target_object_id": "gate_1",
                "tactical_intent": "스파크 타격 보너스 턴으로 1번 게이트 정면 통과 각도가 열려 있음",
                "confidence": 0.95,
                "voice_comment": "보너스 기회로 1번 게이트를 바로 통과하겠습니다!",
            },
            "calculated_action": {
                "aim_deg": -151.0,
                "power_percent": 48.0,
                "planned_velocity_mmps": 340.0,
                "predicted_travel_dist_mm": 780.0,
                "is_reach_valid": True,
            },
            "execution_link": {
                "robot_log_id": "rlog_20261127_003",
                "contact_confirmed": True,
                "peak_force_n": 13.4,
                "actual_outcome": "GATE_PASS",
            },
        },
        {
            "_id": "dec_20261127_000",
            "game_id": "game_20261127_100",
            "turn_number": 2,
            "player_id": "bot_m0609",
            "timestamp": _dt("2026-11-27T13:31:04.000Z"),
            "board_context": {
                "robot_ball": {"x": 15.0, "y": 82.0, "z": 10.8},
                "opponent_ball": {"x": 310.0, "y": 210.0, "z": 10.2},
                "target_gate_num": 1,
                "target_gate_pos": {"x": -98.0, "y": 67.0, "angle_deg": -153.0},
                "score_gap": 0,
            },
            "llm_output": {
                "model": "gpt-4o",
                "strategy": "POSITIONING",
                "target_object_id": "gate_1",
                "tactical_intent": "상대 공이 아웃되어 무리하지 않고 1번 게이트 앞 안전 위치 선점",
                "confidence": 0.84,
                "voice_comment": "상대가 아웃된 틈을 타 게이트 앞으로 접근합니다.",
            },
            "calculated_action": {
                "aim_deg": -148.0,
                "power_percent": 35.0,
                "planned_velocity_mmps": 250.0,
                "predicted_travel_dist_mm": 420.0,
                "is_reach_valid": True,
            },
            "execution_link": {
                "robot_log_id": "rlog_20261127_000",
                "contact_confirmed": False,
                "peak_force_n": 2.1,
                "actual_outcome": "MISS",
            },
        },
    ]

    # ------------------------------------------------------------------
    # 4. robot_logs
    # ------------------------------------------------------------------
    robot_logs = [
        {
            "_id": "rlog_20261127_001",
            "game_id": "game_20261127_101",
            "turn_id": "turn_001",
            "timestamp": _dt("2026-11-27T14:10:28.500Z"),
            "motion_parameters": {
                "target_aim_deg": 14.2,
                "commanded_power_percent": 55.0,
                "target_linear_velocity_mmps": 385.0,
                "target_acceleration_mmps2": 770.0,
            },
            "kinematics": {
                "tcp_impact_pose": [-115.0, 92.0, 42.0, 0.0, 90.0, 14.2],
                "joint_angles_deg": [22.4, -14.1, 82.0, 0.0, 112.1, 14.2],
            },
            "impact_metrics": {
                "peak_force_n": 13.9,
                "threshold_n": 12.0,
                "contact_confirmed": True,
            },
            "execution_status": "SUCCESS",
            "error_msg": None,
        },
        {
            "_id": "rlog_20261127_002",
            "game_id": "game_20261127_101",
            "turn_id": "turn_002",
            "timestamp": _dt("2026-11-27T14:11:05.340Z"),
            "motion_parameters": {
                "target_aim_deg": -34.5,
                "commanded_power_percent": 62.0,
                "target_linear_velocity_mmps": 435.0,
                "target_acceleration_mmps2": 870.0,
            },
            "kinematics": {
                "tcp_impact_pose": [-30.2, 85.0, 42.0, 0.0, 90.0, -34.5],
                "joint_angles_deg": [15.2, -10.4, 78.5, 0.0, 101.9, -34.5],
            },
            "impact_metrics": {
                "peak_force_n": 14.8,
                "threshold_n": 12.0,
                "contact_confirmed": True,
            },
            "execution_status": "SUCCESS",
            "error_msg": None,
        },
        {
            "_id": "rlog_20261127_003",
            "game_id": "game_20261127_101",
            "turn_id": "turn_003",
            "timestamp": _dt("2026-11-27T14:11:36.210Z"),
            "motion_parameters": {
                "target_aim_deg": -151.0,
                "commanded_power_percent": 48.0,
                "target_linear_velocity_mmps": 340.0,
                "target_acceleration_mmps2": 680.0,
            },
            "kinematics": {
                "tcp_impact_pose": [-50.0, 90.0, 42.0, 0.0, 90.0, -151.0],
                "joint_angles_deg": [11.8, -12.3, 80.1, 0.0, 108.4, -151.0],
            },
            "impact_metrics": {
                "peak_force_n": 13.4,
                "threshold_n": 12.0,
                "contact_confirmed": True,
            },
            "execution_status": "SUCCESS",
            "error_msg": None,
        },
        {
            "_id": "rlog_20261127_000",
            "game_id": "game_20261127_100",
            "turn_id": "turn_100_002",
            "timestamp": _dt("2026-11-27T13:31:18.900Z"),
            "motion_parameters": {
                "target_aim_deg": -148.0,
                "commanded_power_percent": 35.0,
                "target_linear_velocity_mmps": 250.0,
                "target_acceleration_mmps2": 500.0,
            },
            "kinematics": {
                "tcp_impact_pose": [15.0, 82.0, 42.0, 0.0, 90.0, -148.0],
                "joint_angles_deg": [8.5, -9.2, 77.4, 0.0, 102.0, -148.0],
            },
            "impact_metrics": {
                "peak_force_n": 2.1,
                "threshold_n": 12.0,
                "contact_confirmed": False,
            },
            "execution_status": "MISSED_SWING",
            "error_msg": "F/T peak force below 12.0N threshold",
        },
    ]

    # ------------------------------------------------------------------
    # 5. score_events
    # ------------------------------------------------------------------
    score_events = [
        {
            "_id": "sev_20261127_041",
            "game_id": "game_20261127_101",
            "turn_id": "turn_001",
            "ball_id": "b_red",
            "player_id": "player_1",
            "timestamp": _dt("2026-11-27T14:10:44.000Z"),
            "event_type": "GATE_PASS",
            "target_gate": 1,
            "score_delta": 1,
            "bonus_turn_awarded": False,
            "affected_opponent_ball": None,
            "judgement_reason": "적색 공이 1번 게이트를 정방향으로 통과하여 1점 획득.",
            "referee_voice_briefing": "도전자님이 1번 게이트를 깔끔하게 통과해 1점을 선취했습니다!",
        },
        {
            "_id": "sev_20261127_042",
            "game_id": "game_20261127_101",
            "turn_id": "turn_002",
            "ball_id": "b_white",
            "player_id": "bot_m0609",
            "timestamp": _dt("2026-11-27T14:11:15.000Z"),
            "event_type": "SPARK_TOUCH",
            "target_gate": None,
            "score_delta": 0,
            "bonus_turn_awarded": True,
            "affected_opponent_ball": "b_red",
            "judgement_reason": "백색 공이 적색 상대 공과 직접 접촉 성공. 스파크 타격 권한 1회 부여.",
            "referee_voice_briefing": "로봇이 상대 공을 정확히 타격했습니다! 스파크 타격 기회를 얻습니다.",
        },
        {
            "_id": "sev_20261127_043",
            "game_id": "game_20261127_101",
            "turn_id": "turn_003",
            "ball_id": "b_white",
            "player_id": "bot_m0609",
            "timestamp": _dt("2026-11-27T14:11:48.000Z"),
            "event_type": "GATE_PASS",
            "target_gate": 1,
            "score_delta": 1,
            "bonus_turn_awarded": False,
            "affected_opponent_ball": None,
            "judgement_reason": "백색 공이 1번 게이트를 통과하여 1점 획득. 동점 기록.",
            "referee_voice_briefing": "로키 봇도 1번 게이트를 통과하며 1대 1 동점을 만듭니다!",
        },
        {
            "_id": "sev_20261127_031",
            "game_id": "game_20261127_100",
            "turn_id": "turn_100_001",
            "ball_id": "b_red",
            "player_id": "player_1",
            "timestamp": _dt("2026-11-27T13:30:54.000Z"),
            "event_type": "OUT_OF_BOUNDS",
            "target_gate": None,
            "score_delta": 0,
            "bonus_turn_awarded": False,
            "affected_opponent_ball": None,
            "judgement_reason": "적색 공이 경기장 외곽 경계선을 벗어나 아웃 판정.",
            "referee_voice_briefing": "아쉽습니다, 파워가 강해 공이 경기장 밖으로 나갔습니다.",
        },
        {
            "_id": "sev_20261127_039",
            "game_id": "game_20261127_100",
            "turn_id": "turn_100_003",
            "ball_id": "b_red",
            "player_id": "player_1",
            "timestamp": _dt("2026-11-27T13:42:08.000Z"),
            "event_type": "GOAL_POLE",
            "target_gate": None,
            "score_delta": 2,
            "bonus_turn_awarded": False,
            "affected_opponent_ball": None,
            "judgement_reason": "적색 공이 1~3번 게이트 통과 후 중앙 골폴에 명중하여 2점 획득 및 경기 종료.",
            "referee_voice_briefing": "골폴 명중! 도전자님이 5대 2로 경기를 마무리합니다!",
        },
    ]

    return {
        "games": games,
        "field_scans": field_scans,
        "ai_decisions": ai_decisions,
        "robot_logs": robot_logs,
        "score_events": score_events,
    }


def seed_database(handler: GateballMongoHandler, reset: bool = False) -> Dict[str, int]:
    """5대 컬렉션에 Mock 데이터를 적재하고 컬렉션별 총 문서 수를 반환합니다."""
    dataset = build_mock_dataset()

    if reset:
        for name in handler.COLLECTION_NAMES:
            handler.db[name].delete_many({})

    for name, docs in dataset.items():
        col = handler.db[name]
        for doc in docs:
            col.replace_one({"_id": doc["_id"]}, doc, upsert=True)

    return handler.get_collection_counts()


def main() -> None:
    parser = argparse.ArgumentParser(description="Gateball MongoDB Mock 데이터 시딩")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="기존 컬렉션 문서를 모두 삭제한 뒤 Mock 데이터를 다시 삽입",
    )
    args = parser.parse_args()

    with GateballMongoHandler() as handler:
        counts = seed_database(handler, reset=args.reset)
        print(f"[INFO] DB '{handler.db_name}' Mock 데이터 적재 완료:")
        for name, count in counts.items():
            print(f"  - {name}: {count}건")


if __name__ == "__main__":
    main()
