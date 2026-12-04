"""Hardware-free PC simulation mode compatible with main gameqt + ROS/ROKEY overlay."""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pyvista as pv
from PyQt5.QtWidgets import QMessageBox, QPushButton

DEFAULT_SIM_BALL: Tuple[float, float] = (-120.0, -120.0)
DEFAULT_SIM_GATES: Dict[int, Tuple[float, float, float]] = {
    1: (-90.0, 20.0, 0.0),
    2: (10.0, 125.0, -45.0),
    3: (115.0, -30.0, 90.0),
}
DEFAULT_SIM_POLE: Tuple[float, float] = (0.0, 0.0)
SIM_MAX_RANGE_MM = 500.0
SIM_MAX_TURNS = 30


class NoCamera:
    """Stub camera receiver for hardware-free PC simulation."""

    latest_bgr = None
    latest_depth = None
    webcam_idx = -1
    connected = False
    last_frame_monotonic = 0.0

    def __init__(self, *args, **kwargs) -> None:
        pass

    def poll_ros(self) -> None:
        pass

    def shutdown(self) -> None:
        pass

    def force_rescan(self) -> None:
        pass


def _import_geometry_planner():
    try:
        from gateball_core.physics.trajectory_math import (
            calculate_aim_and_distance,
            distance_to_power,
            load_plant_obstacles,
            plan_gateball_geometry_target,
        )
        return plan_gateball_geometry_target, calculate_aim_and_distance, distance_to_power, load_plant_obstacles
    except ImportError:
        core_pkg = Path(__file__).resolve().parents[2] / "gateball_core"
        if core_pkg.is_dir() and str(core_pkg) not in sys.path:
            sys.path.insert(0, str(core_pkg))
        from gateball_core.physics.trajectory_math import (
            calculate_aim_and_distance,
            distance_to_power,
            load_plant_obstacles,
            plan_gateball_geometry_target,
        )
        return plan_gateball_geometry_target, calculate_aim_and_distance, distance_to_power, load_plant_obstacles


def _load_saved_gates(gameqt_dir: Path) -> Tuple[Dict[int, Tuple[float, float, float]], Tuple[float, float]]:
    path = gameqt_dir / "jsons" / "locked_gates.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            raw_gates = data.get("gates") or {}
            gates = {
                int(k): (float(v[0]), float(v[1]), float(v[2]))
                for k, v in raw_gates.items()
                if isinstance(v, (list, tuple)) and len(v) >= 3
            }
            pole = data.get("pole")
            if set(gates) == {1, 2, 3} and isinstance(pole, (list, tuple)) and len(pole) >= 2:
                return gates, (float(pole[0]), float(pole[1]))
        except Exception:
            pass
    return dict(DEFAULT_SIM_GATES), DEFAULT_SIM_POLE


def create_sim_window(game_module: Any, base_window_cls: Optional[type] = None):
    """Build a hardware-free PC simulation window subclassing IntegratedGameWindow or SandGolfGameWindow."""
    BaseCls = base_window_cls or game_module.SandGolfGameWindow
    plan_geo, calc_aim, dist_to_pwr, load_plants = _import_geometry_planner()

    class SimGameWindow(BaseCls):
        """카메라·로봇 없이 최신 gameqt 3D 환경에서 AI_SOLO를 실행하는 PC 시뮬레이션 창."""

        def __init__(self) -> None:
            self._sim_shot: Optional[Dict[str, Any]] = None
            self._sim_aim_elapsed = 0.0
            self._sim_last_tick = time.monotonic()
            self._sim_plants: List[Dict[str, Any]] = []
            orig = (game_module.HybridCameraReceiver, game_module.SecondaryWebcamReceiver)
            game_module.HybridCameraReceiver = game_module.SecondaryWebcamReceiver = NoCamera
            try:
                super().__init__()
            finally:
                game_module.HybridCameraReceiver, game_module.SecondaryWebcamReceiver = orig

            self.setWindowTitle("M0609 Gateball · PC 시뮬레이션 모드 (카메라·로봇 미연결)")
            if hasattr(self, "btn_ai_solo"):
                self.btn_ai_solo.setText("🤖 AI SOLO (PC 시뮬레이션)")
            if hasattr(self, "btn_minimap_swap"):
                self.btn_minimap_swap.hide()
            if hasattr(self, "play_gesture_section"):
                self.play_gesture_section.hide()
            for btn in self.play_page.findChildren(QPushButton):
                if "재탐색" in btn.text() or "CAM" in btn.text():
                    btn.hide()

        def _poll_startup_terrain_scan_pose(self) -> None:
            if hasattr(self, "_startup_scan_timer"):
                self._startup_scan_timer.stop()

        def _on_terrain_scan_pose_requested(self) -> None:
            pass

        def _rescan_field_from_cameras(self, *args, **kwargs) -> bool:
            return False

        def _prepare_sim_scene(self) -> None:
            gameqt_root = Path(getattr(self, "jsons_dir", "")).parent
            gates, pole = _load_saved_gates(gameqt_root)
            self._sim_map = (DEFAULT_SIM_BALL, gates, pole)
            plants_path = gameqt_root / "jsons" / "locked_plants.json"
            self._sim_plants = load_plants(str(plants_path)) if plants_path.is_file() else []

        def enter_game_setup_page(self, *args) -> None:
            if getattr(self, "game_mode", "PRACTICE") != "AI_SOLO":
                QMessageBox.information(
                    self,
                    "PC 시뮬레이션 안내",
                    "PC 시뮬레이션 모드(--mode sim)는 AI SOLO 자동 경기 전용입니다.\n로비에서 AI SOLO를 선택해 주세요.",
                )
                return
            self._prepare_sim_scene()
            if (
                QMessageBox.question(
                    self,
                    "PC 시뮬레이션 시작",
                    f"가상 450×450mm 경기장(장애물 {len(self._sim_plants)}개)에서 AI SOLO 시뮬레이션을 시작할까요?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes,
                )
                == QMessageBox.Yes
            ):
                self.enter_game_play_page()

        def _start_game_from_voice(
            self,
            mode: str = "AI_SOLO",
            difficulty: str = "NORMAL",
            first_turn: str = "HUMAN",
            quick_start: bool = False,
        ) -> bool:
            if getattr(self, "_is_closing", False) or getattr(self, "_is_transitioning", False):
                return False
            if (
                hasattr(self, "stack")
                and hasattr(self, "play_page")
                and self.stack.currentWidget() is self.play_page
                and getattr(self, "turn_phase", "") != "GAME_CLEAR"
            ):
                if hasattr(self, "rokey_dashboard"):
                    self.rokey_dashboard.append_log("ROKEY 제어", "이미 PC 시뮬레이션이 진행 중입니다.")
                return False
            self.game_mode = "AI_SOLO"
            self._prepare_sim_scene()
            self.enter_game_play_page()
            if hasattr(self, "rokey_dashboard"):
                self.rokey_dashboard.append_log("ROKEY 제어", "음성 명령으로 AI SOLO PC 시뮬레이션을 시작했습니다.")
            return True

        def enter_game_play_page(self) -> bool:
            self.reset_game_progress()
            return True

        def reset_game_progress(self) -> None:
            if getattr(self, "_is_closing", False):
                return
            self._is_transitioning = True
            try:
                self._held_actions.clear()
                self._stop_all_animations()
                self._sim_shot = None
                ball, gates, pole = getattr(self, "_sim_map", (DEFAULT_SIM_BALL, dict(DEFAULT_SIM_GATES), DEFAULT_SIM_POLE))
                self.game_mode = "AI_SOLO"
                self.current_turn_type = "AI_BOT"
                self.turn_number = 1
                self.ai_target_stage = 1
                self.ai_score = 0
                self.ai_stroke_count = 0
                self.next_target_stage = 1
                self.score = 0
                self.stroke_count = 0
                self.locked_ball_xy_mm = self.ball_xy_mm = ball
                self._cur_display_ball_xy = ball
                self.locked_gates_pose_mm = dict(gates)
                self.gates_pose_mm = dict(gates)
                self.locked_pole_xy_mm = self.goal_pole_xy_mm = pole
                self.gates_locked = True
                self.ball_found = True
                self.ever_ball_found = True
                self._is_sim_rolling = False
                self._active_hazard_info = None
                self._prev_turn_ball_xy_mm = None
                self.ball_spin_deg = 0.0
                self.cam_zoom_scale = 1.0
                self.minimap_mode = "topview"
                self.height_grid = np.zeros((self.grid_res, self.grid_res), dtype=np.float32)
                self._terrain_mesh = pv.Plane(
                    center=(0, 0, 0), direction=(0, 0, 1), i_size=450, j_size=450, i_resolution=1, j_resolution=1
                )
                self._terrain_mesh.point_data["RGB"] = np.tile(
                    np.array([87, 137, 75], dtype=np.uint8), (self._terrain_mesh.n_points, 1)
                )
                self.terrain_ready = True
                self._init_live_trajectory(ball)
                self._update_rule_board_ui()
                self._play_scene_built = False
                self.stack.setCurrentWidget(self.play_page)
                self._rebuild_play_scene()
                self._enter_phase_aiming()
                self.play_page.setFocus()
                if hasattr(self, "_begin_play_session"):
                    self._begin_play_session("GAME_START", "PC AI SOLO 시뮬레이션을 시작합니다!")
            finally:
                self._is_transitioning = False
                self._sim_last_tick = time.monotonic()

        def _plan_sim_shot(self) -> Optional[Dict[str, Any]]:
            gates_doc = [
                {"gate_number": int(k), "x": float(v[0]), "y": float(v[1]), "angle_deg": float(v[2])}
                for k, v in sorted(self.locked_gates_pose_mm.items())
            ]
            bx, by = self.locked_ball_xy_mm
            px, py = self.locked_pole_xy_mm
            plan = plan_geo(
                robot_ball={"x": float(bx), "y": float(by)},
                gates=gates_doc,
                target_gate_num=int(self.ai_target_stage),
                goal_pole={"x": float(px), "y": float(py)},
                max_range=SIM_MAX_RANGE_MM,
                friction=1.0,
                plant_obstacles=self._sim_plants,
            )
            if plan is None:
                return None
            aim_deg, dist_mm = calc_aim({"x": float(bx), "y": float(by)}, plan["target"])
            power = dist_to_pwr(dist_mm, friction_factor=1.0, max_range_mm=SIM_MAX_RANGE_MM)
            if plan.get("reason") == "direct_gate_crossing":
                power = round(min(100.0, power + 10.0), 1)
            travel = (max(0.0, power - 15.0) / 85.0) * SIM_MAX_RANGE_MM
            rad = math.radians(aim_deg)
            end_xy = (float(bx) + travel * math.cos(rad), float(by) + travel * math.sin(rad))
            return {
                "angle": float(aim_deg),
                "power": float(power),
                "distance": float(dist_mm),
                "end": end_xy,
                "reason": str(plan.get("reason", "")),
                "stage": int(self.ai_target_stage),
            }

        def _enter_phase_robot_approach(self) -> None:
            # PC 시뮬레이션에는 실물 카메라/손 이동이 없으므로 위험 위치 대기를 건너뛰고 바로 조준으로 전환
            self._enter_phase_aiming()

        def _enter_phase_aiming(self) -> None:
            self._sim_shot = None
            self._sim_aim_elapsed = 0.0
            super()._enter_phase_aiming()
            if getattr(self, "ai_target_stage", 1) > 4:
                return
            self._sim_shot = self._plan_sim_shot()
            if self._sim_shot is None:
                self.turn_phase = "SIM_BLOCKED"
                self.lbl_top_banner.setText("PC AI 중단: 유효한 타격 경로가 없습니다.")
                self.lbl_top_banner.show()
                if hasattr(self, "_reposition_play_hud"):
                    self._reposition_play_hud()
                return
            self.aim_yaw_deg = self._sim_shot["angle"] % 360.0
            self._sync_address_rig_and_guide()
            self._apply_striking_perspective_camera()
            reasons = {
                "direct_gate_crossing": "게이트 통과",
                "prepare_gate_entry": "진입 위치 조정",
                "goal_pole_preview": "골스틱 타격",
                "prepare_goal_entry": "골스틱 우회 조정",
                "detour_plant_obstacle": "식물 장애물 우회",
            }
            r_txt = reasons.get(self._sim_shot["reason"], self._sim_shot["reason"])
            self.lbl_top_banner.setText(
                f'PC AI · {self.turn_number}턴 · {r_txt}\n각도 {self._sim_shot["angle"]:.1f}° / 파워 {self._sim_shot["power"]:.1f}%'
            )
            self.lbl_top_banner.show()
            if hasattr(self, "_reposition_play_hud"):
                self._reposition_play_hud()
            if hasattr(self, "rokey_dashboard"):
                self.rokey_dashboard.append_log(
                    "PC AI",
                    f'{self.turn_number}턴 {r_txt} · 각도 {self._sim_shot["angle"]:.1f}° / 파워 {self._sim_shot["power"]:.1f}%',
                )
            self.play_plotter.render()

        def _on_ros_shot_command(self, sender: str, player_id: str, aim_deg: float, power_percent: float) -> None:
            # PC 시뮬레이션 모드에서는 로컬 기하 플래너가 직접 샷을 실행하므로 외부 ROS 샷 무시
            return

        def _trigger_player_shot(self, from_ai: bool = False, from_gesture: bool = False) -> None:
            if from_ai is True and self._sim_shot is not None and self.turn_phase == "AIMING":
                super()._trigger_player_shot(from_ai=True, from_gesture=False)

        def _on_timer(self) -> None:
            if (
                getattr(self, "_is_closing", False)
                or getattr(self, "_is_transitioning", False)
                or self.stack.currentWidget() is not self.play_page
            ):
                return
            now = time.monotonic()
            dt = float(np.clip(now - self._sim_last_tick, 0.005, 0.1))
            self._sim_last_tick = now

            if self.turn_phase == "AIMING":
                self._sim_aim_elapsed += dt
                self.player_rig.step_animation(dt=dt)
                if self._sim_aim_elapsed >= 1.1 and self._sim_shot is not None:
                    self._trigger_player_shot(from_ai=True)
                self.play_plotter.render()
            elif self.turn_phase == "POST_SWING_WAIT":
                self.phase_timer_s += dt
                self.player_rig.step_animation(dt=dt)
                self.play_plotter.render()
                if self.phase_timer_s >= self.post_swing_delay_s and self._sim_shot is not None:
                    self._enter_phase_ball_rolling(self._sim_shot["end"], is_sim_shot=True)
                    return
            else:
                super()._on_timer()

            if self.turn_phase == "GAME_CLEAR":
                return
            if getattr(self, "ai_stroke_count", 0) >= SIM_MAX_TURNS and self.turn_phase == "AIMING":
                self.turn_phase = "SIM_BLOCKED"
                self.lbl_top_banner.setText("PC AI 종료: 최대 시뮬레이션 타수 도달")
                self.lbl_top_banner.show()
            if hasattr(self, "_update_play_minimap_ui"):
                self._update_play_minimap_ui(None, None)

    return SimGameWindow()
