"""순수 Python 기하학 연산 및 Closed-loop 잔디 마찰 보정 패키지."""

from gateball_core.physics.trajectory_math import (
    arena_to_robot_xy,
    calc_inward_rz_for_xy,
    calculate_aim_and_distance,
    check_line_of_sight,
    check_swing_trajectory_safe,
    compute_friction_factor,
    compute_gate_approach_point,
    compute_robot_align_pose,
    distance_to_power,
    is_misshot,
    point_in_polygon,
)

__all__ = [
    "arena_to_robot_xy",
    "calc_inward_rz_for_xy",
    "calculate_aim_and_distance",
    "check_line_of_sight",
    "check_swing_trajectory_safe",
    "compute_friction_factor",
    "compute_gate_approach_point",
    "compute_robot_align_pose",
    "distance_to_power",
    "is_misshot",
    "point_in_polygon",
]
