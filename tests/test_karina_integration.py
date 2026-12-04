#!/usr/bin/env python3
"""Integration tests for Karina 3D/2D graphic assets merged with current game features."""

import ast
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QLibraryInfo  # noqa: E402
from PyQt5.QtWidgets import QApplication, QWidget  # noqa: E402

_sys_qt_plugins = QLibraryInfo.location(QLibraryInfo.PluginsPath)
if _sys_qt_plugins:
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _sys_qt_plugins

ROOT = Path(__file__).resolve().parents[1]
GAMEQT_DIR = ROOT / "gameqt"
PYS_DIR = GAMEQT_DIR / "pys"
if str(PYS_DIR) not in sys.path:
    sys.path.insert(0, str(PYS_DIR))

from karina_rig import KarinaCharacterRig, NiceShotCutInOverlay, resolve_karina_glb_dir  # noqa: E402
from lobby_ui_mixin import ChristmasLobbyWidget, LobbyUiMixin  # noqa: E402
from turn_rules_mixin import TurnRulesMixin  # noqa: E402


class KarinaIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._app = QApplication.instance() or QApplication([])

    def test_merged_files_parse_cleanly(self):
        for fname in (
            "karina_rig.py",
            "game.py",
            "lobby_ui_mixin.py",
            "setup_page_mixin.py",
            "play_scene_mixin.py",
            "turn_rules_mixin.py",
        ):
            p = PYS_DIR / fname
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p))

    def test_required_graphic_and_audio_assets_present(self):
        for glb in ("ka_happy.glb", "ka_hello.glb", "ka_swing.glb", "ka_twerk.glb", "pick_ka_move_ninza.glb"):
            self.assertTrue((ROOT / glb).is_file(), f"Missing GLB asset: {glb}")
        for img in (
            "papa.png",
            "boss_lee.png",
            "boss_lee2.png",
            "boss_lee3.png",
            "sanka.png",
            "sanka2.png",
            "sanka3.png",
            "ingame_sanka.png",
            "ingame_sanka1.png",
            "logo_sanka-.png",
            "ingame_logo.png",
            "ingame_logo1.png",
            "ingame_logo2.png",
        ):
            self.assertTrue((GAMEQT_DIR / "images" / img).is_file(), f"Missing image asset: {img}")
        for wav in ("karina.wav", "output.wav"):
            self.assertTrue((GAMEQT_DIR / "music" / wav).is_file(), f"Missing music asset: {wav}")

    def test_karina_rig_loads_glbs_and_runs_animation_states(self):
        resolved = resolve_karina_glb_dir(str(GAMEQT_DIR))
        self.assertEqual(resolved, ROOT)

        rig = KarinaCharacterRig(str(GAMEQT_DIR), scale=1.08)
        self.assertIsNotNone(rig.base_clip)
        self.assertIn("hello", rig.clips)
        self.assertIn("swing", rig.clips)
        self.assertIn("happy", rig.clips)
        self.assertIn("pick", rig.clips)
        self.assertTrue(len(rig.meshes) > 0)

        rig.place_for_address((0.0, 0.0), 0.0, lambda _x, _y: 0.0)
        rig.trigger_swing()
        self.assertEqual(rig.state, "swing")
        rig.step_animation(dt=0.2, swing_duration_s=0.6)
        rig.trigger_celebration(prefer_twerk=True, duration_s=1.5)
        self.assertEqual(rig.state, "celebrate")
        rig.step_animation(dt=0.1)

    def test_nice_shot_cutin_and_christmas_lobby_widget(self):
        host = QWidget()
        host.resize(960, 600)
        host.show()
        cutin = NiceShotCutInOverlay(host, str(GAMEQT_DIR / "images"))
        cutin.show_cutin("gate", is_karina=True)
        self.assertFalse(cutin.isHidden())
        self.assertTrue(cutin.isVisible())
        self.assertFalse(cutin.lbl_char.isHidden())
        self.assertFalse(cutin.lbl_logo.isHidden())
        cutin.show_cutin("pole", is_karina=False)
        self.assertTrue(cutin.lbl_char.isHidden())
        cutin.show_cutin("power", is_karina=False, char_key="lee")
        self.assertFalse(cutin.lbl_char.isHidden())
        self.assertFalse(cutin.lbl_logo.isHidden())
        cutin.show_cutin("miss", is_karina=False, char_key="lee")
        self.assertFalse(cutin.lbl_char.isHidden())
        self.assertFalse(cutin.lbl_logo.isHidden())
        cutin.hide()
        cutin.show_cutin("miss", is_karina=True, char_key="karina")
        self.assertTrue(cutin.isHidden())
        cutin._hold_timer.stop()
        cutin._fade_anim.stop()
        host.close()

        lobby = ChristmasLobbyWidget()
        lobby.set_christmas_mode(True)
        self.assertTrue(lobby._xmas_enabled)
        lobby.stop_snow()

    def test_merged_sources_preserve_recent_features_alongside_karina(self):
        lobby_src = (PYS_DIR / "lobby_ui_mixin.py").read_text(encoding="utf-8")
        self.assertIn("ChristmasLobbyWidget", lobby_src)
        self.assertIn('"karina"', lobby_src)
        self.assertIn("보라공", lobby_src)
        self.assertIn("_calibration_commit_pending = False", lobby_src)

        setup_src = (PYS_DIR / "setup_page_mixin.py").read_text(encoding="utf-8")
        self.assertIn('("① 경계", "② 보조캠", "③ 지형", "④ 게이트", "⑤ 식물·암초", "⑥ 공 확인")', setup_src)
        self.assertIn("_refresh_setup_character_pixmaps", setup_src)

        play_scene_src = (PYS_DIR / "play_scene_mixin.py").read_text(encoding="utf-8")
        self.assertIn("NiceShotCutInOverlay", play_scene_src)
        self.assertIn("trigger_nice_shot_cutin", play_scene_src)
        self.assertIn("#9333ea", play_scene_src)

        turn_src = (PYS_DIR / "turn_rules_mixin.py").read_text(encoding="utf-8")
        self.assertIn("POWER_SHOT_CUTIN_DIST_MM", turn_src)
        self.assertIn("trigger_nice_shot_cutin", turn_src)
        self.assertIn("TRACK_SPIKE_JUMP_MM", turn_src)
        self.assertIn("in_rock_interior", turn_src)
        self.assertIn("_commit_completed_calibration", turn_src)

    def test_turn_rules_triggers_cutin_on_gate_pass_and_power_shot(self):
        class _CutinHarness(TurnRulesMixin):
            def __init__(self):
                self.game_mode = "PRACTICE"
                self.current_turn_type = "HUMAN"
                self.next_target_stage = 1
                self.ai_target_stage = 1
                self.score = 0
                self.ai_score = 0
                self.pole_hit_radius_mm = 16.0
                self.locked_pole_xy_mm = (0.0, 0.0)
                self.locked_gates_pose_mm = {1: (0.0, 40.0, 0.0)}
                self.locked_ball_xy_mm = (0.0, 0.0)
                self.cutins = []

            def _update_rule_board_ui(self):
                pass

            def _update_target_highlight_ring(self, render_now=False):
                pass

            def trigger_nice_shot_cutin(self, event_kind="gate"):
                self.cutins.append(event_kind)

        h = _CutinHarness()
        h._check_gateball_segment((0.0, 20.0), (0.0, 60.0), render_ring=False)
        self.assertEqual(h.score, 1)
        self.assertEqual(h.cutins, ["gate"])

    def test_character_shot_sfx_plays_on_human_and_ai_shots(self):
        class _FakeRig:
            state = "address"

            def set_visibility(self, _v):
                pass

            def trigger_swing(self):
                pass

        class _FakePlotter:
            def render(self):
                pass

        class _FakeBanner:
            def hide(self):
                pass

            def setText(self, _t):
                pass

            def show(self):
                pass

        class _ShotSfxHarness(TurnRulesMixin):
            def __init__(self, char_key):
                self.selected_character = char_key
                self.game_mode = "AI_VS_HUMAN"
                self.current_turn_type = "HUMAN"
                self.turn_phase = "AIMING"
                self.phase_timer_s = 0.0
                self._aim_scan_accum_s = 0.0
                self.cam_orbit_offset_deg = 0.0
                self.aim_yaw_deg = 0.0
                self.locked_ball_xy_mm = (0.0, 0.0)
                self.ai_locked_ball_xy_mm = (100.0, 0.0)
                self.stroke_count = 0
                self.ai_stroke_count = 0
                self._held_actions = set()
                self.player_rig = _FakeRig()
                self.play_plotter = _FakePlotter()
                self.loading_overlay = _FakeBanner()
                self.lbl_top_banner = _FakeBanner()
                self.sfx_calls = []

            def _suggest_aim_angle_to_next_target(self, _xy):
                return 0.0

            def _set_play_ctrl_visible(self, _v):
                pass

            def _sync_address_rig_and_guide(self):
                pass

            def _apply_striking_perspective_camera(self):
                pass

            def _update_phase_status_ui(self):
                pass

            def _init_live_trajectory(self, _xy):
                pass

            def _set_aim_guide_visible(self, _v):
                pass

            def _update_rule_board_ui(self):
                pass

            def _play_sfx_nonblocking(self, wav_filename: str, vol_boost=None, wav_gain=None):
                self.sfx_calls.append(wav_filename)

        # karina: 조준 진입 시에는 무음, 사람 샷 및 AI 샷 모두에서 karina.wav 재생
        hk = _ShotSfxHarness("karina")
        hk._enter_phase_aiming()
        self.assertEqual(hk.sfx_calls, [])
        hk._trigger_player_shot(from_ai=False)
        hk.turn_phase = "AIMING"
        hk.current_turn_type = "AI_BOT"
        hk._trigger_player_shot(from_ai=True)
        self.assertEqual(hk.sfx_calls, ["karina.wav", "karina.wav"])

        # lee: 사람/AI 조준 진입 시 mymood.wav, 사람/AI 샷 시 youngcha.wav 재생
        hl = _ShotSfxHarness("lee")
        hl._enter_phase_aiming()
        hl._trigger_player_shot(from_ai=False)
        hl.current_turn_type = "AI_BOT"
        hl._enter_phase_aiming()
        hl._trigger_player_shot(from_ai=True)
        self.assertEqual(hl.sfx_calls, ["mymood.wav", "youngcha.wav", "mymood.wav", "youngcha.wav"])

        # kim: 음성 없음
        hkim = _ShotSfxHarness("kim")
        hkim._trigger_player_shot(from_ai=False)
        hkim.turn_phase = "AIMING"
        hkim.current_turn_type = "AI_BOT"
        hkim._trigger_player_shot(from_ai=True)
        self.assertEqual(hkim.sfx_calls, [])

    def test_sfx_boost_presets_and_ffplay_stdin_devnull(self):
        self.assertIn("mymood.wav", LobbyUiMixin.SFX_BOOST_PRESETS)
        self.assertIn("karina.wav", LobbyUiMixin.SFX_BOOST_PRESETS)
        self.assertIn("youngcha.wav", LobbyUiMixin.SFX_BOOST_PRESETS)
        self.assertGreater(LobbyUiMixin.SFX_BOOST_PRESETS["mymood.wav"][0], 1.0)
        self.assertGreater(LobbyUiMixin.SFX_BOOST_PRESETS["mymood.wav"][1], 1.0)
        self.assertGreater(LobbyUiMixin.SFX_BOOST_PRESETS["karina.wav"][1], 1.0)
        self.assertGreater(LobbyUiMixin.SFX_BOOST_PRESETS["youngcha.wav"][1], 1.0)

        class _AudioHarness(LobbyUiMixin):
            def __init__(self, music_dir):
                self.music_dir = music_dir
                self.music_volume = 50
                self._is_closing = False
                self._sfx_proc = None

        import wave
        import numpy as np

        with tempfile.TemporaryDirectory() as tmpdir:
            src_wav = Path(tmpdir) / "karina.wav"
            samples = (np.sin(np.linspace(0, 20 * np.pi, 1600)) * 5000).astype(np.int16)
            with wave.open(str(src_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(samples.tobytes())

            h = _AudioHarness(tmpdir)
            popens = []

            def _fake_popen(cmd, **kwargs):
                popens.append((cmd, kwargs))
                if cmd[0] == "paplay":
                    raise FileNotFoundError("paplay missing")
                m = mock.MagicMock()
                m.poll.return_value = None
                return m

            with mock.patch("lobby_ui_mixin.subprocess.Popen", side_effect=_fake_popen):
                h._play_sfx_nonblocking("karina.wav")

            self.assertEqual(len(popens), 2)
            ff_cmd, ff_kwargs = popens[1]
            self.assertEqual(ff_cmd[0], "ffplay")
            self.assertNotIn("-nostdin", ff_cmd)
            self.assertEqual(ff_kwargs.get("stdin"), subprocess.DEVNULL)
            boosted = Path(tmpdir) / "karina_boost_200.wav"
            self.assertTrue(boosted.exists())
            with wave.open(str(boosted), "rb") as bwf:
                b_samples = np.frombuffer(bwf.readframes(bwf.getnframes()), dtype=np.int16)
            self.assertGreater(int(np.max(np.abs(b_samples))), 5000)

            # _resolve_music_dir fallback resolves valid gameqt/music even if music_dir was stale
            h_bad = _AudioHarness("/nonexistent_music_dir_12345")
            resolved = Path(h_bad._resolve_music_dir())
            self.assertEqual(resolved, GAMEQT_DIR / "music")

            # _play_wav_blocking falls back to aplay if ffplay exits non-zero
            bgm_popens = []

            def _fake_bgm_popen(cmd, **kwargs):
                bgm_popens.append(cmd)
                if cmd[0] == "paplay":
                    raise FileNotFoundError("paplay missing")
                m = mock.MagicMock()
                m.poll.return_value = 0 if cmd[0] == "aplay" else 1
                m.returncode = 0 if cmd[0] == "aplay" else 1
                return m

            h._audio_restart_flag = False
            h._audio_proc = None
            with mock.patch("lobby_ui_mixin.subprocess.Popen", side_effect=_fake_bgm_popen):
                h._play_wav_blocking(str(src_wav))
            self.assertEqual([c[0] for c in bgm_popens], ["paplay", "ffplay", "aplay"])

    def test_lee_miss_cutin_and_lobby_asset_preserved_alongside_recent_features(self):
        lobby_src = (PYS_DIR / "lobby_ui_mixin.py").read_text(encoding="utf-8")
        self.assertIn("_lee_lobby_pm", lobby_src)
        self.assertIn("보라공", lobby_src)
        self.assertIn("_calibration_commit_pending = False", lobby_src)

        turn_src = (PYS_DIR / "turn_rules_mixin.py").read_text(encoding="utf-8")
        self.assertIn("TRACK_SPIKE_JUMP_MM", turn_src)
        self.assertIn("_play_character_shot_sfx", turn_src)
        self.assertIn('self.trigger_nice_shot_cutin("miss")', turn_src)

    def test_split_audio_settings_bgm_sfx_tts(self):
        import json
        from camera_dialogs import SettingsDialog

        dlg = SettingsDialog("1280x720", 25, sfx_volume=60, tts_volume=90)
        self.assertEqual(dlg.sld_vol.value(), 25)
        self.assertEqual(dlg.sld_sfx_vol.value(), 60)
        self.assertEqual(dlg.sld_tts_vol.value(), 90)
        dlg.sld_vol.setValue(0)
        dlg.sld_sfx_vol.setValue(75)
        dlg.sld_tts_vol.setValue(40)
        self.assertEqual(dlg.lbl_vol_val.text(), "음소거 (0%)")
        self.assertEqual(dlg.lbl_sfx_vol_val.text(), "75%")
        self.assertEqual(dlg.lbl_tts_vol_val.text(), "40%")
        self.assertEqual(
            dlg.selected_audio_settings(),
            {"bgm_volume": 0, "sfx_volume": 75, "tts_volume": 40},
        )
        dlg.close()

        class _AudioSplitHarness(LobbyUiMixin):
            def __init__(self, tmpdir):
                self.settings_path = str(Path(tmpdir) / "game_settings.json")
                self.music_dir = tmpdir
                self.res_text = "1280x720"
                self.music_volume = 70
                self.sfx_volume = 70
                self.tts_volume = 85
                self._is_closing = False
                self._sfx_proc = None
                self._audio_proc = None
                self._audio_thread = None
                self._audio_restart_flag = False
                self._intro_done = True
                self.synced_tts = []

            def _sync_agent_tts_volume(self):
                self.synced_tts.append(self.tts_volume)

            def _start_audio_sequence(self):
                pass

        import wave
        import numpy as np

        with tempfile.TemporaryDirectory() as tmpdir:
            src_wav = Path(tmpdir) / "karina.wav"
            samples = (np.sin(np.linspace(0, 10 * np.pi, 800)) * 5000).astype(np.int16)
            with wave.open(str(src_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(samples.tobytes())

            h = _AudioSplitHarness(tmpdir)
            h._apply_audio_settings(bgm_volume=0, sfx_volume=80, tts_volume=55)
            h._save_user_settings()
            self.assertEqual(h.music_volume, 0)
            self.assertEqual(h.sfx_volume, 80)
            self.assertEqual(h.tts_volume, 55)
            self.assertEqual(h.synced_tts, [55])

            saved = json.loads(Path(h.settings_path).read_text(encoding="utf-8"))
            self.assertEqual(saved["bgm_volume"], 0)
            self.assertEqual(saved["sfx_volume"], 80)
            self.assertEqual(saved["tts_volume"], 55)

            # BGM이 0%여도 SFX가 > 0이면 효과음 재생, SFX가 0%면 무음
            sfx_popens = []

            def _fake_sfx_popen(cmd, **kwargs):
                sfx_popens.append(cmd)
                if cmd[0] == "paplay":
                    raise FileNotFoundError("no paplay")
                m = mock.MagicMock()
                m.poll.return_value = None
                return m

            with mock.patch("lobby_ui_mixin.subprocess.Popen", side_effect=_fake_sfx_popen):
                h._play_sfx_nonblocking("karina.wav")
            self.assertEqual(len(sfx_popens), 2)
            self.assertEqual(sfx_popens[1][0], "ffplay")

            sfx_popens.clear()
            h._apply_audio_settings(bgm_volume=50, sfx_volume=0, tts_volume=35)
            with mock.patch("lobby_ui_mixin.subprocess.Popen", side_effect=_fake_sfx_popen):
                h._play_sfx_nonblocking("karina.wav")
            self.assertEqual(sfx_popens, [])

            h2 = _AudioSplitHarness(tmpdir)
            h2._load_user_settings()
            self.assertEqual(h2.music_volume, 0)
            self.assertEqual(h2.sfx_volume, 80)
            self.assertEqual(h2.tts_volume, 55)

        agent_pkg = str(ROOT / "cobot2_ws" / "src" / "gateball_agent")
        if agent_pkg not in sys.path:
            sys.path.insert(0, agent_pkg)
        from gateball_agent.tts import TTSManager

        with mock.patch("gateball_agent.tts.shutil.which", side_effect=lambda name: "/usr/bin/ffplay" if name == "ffplay" else None):
            tts = TTSManager(volume=42)
        self.assertEqual(tts.volume, 42)
        cmd = tts._build_player_cmd("/tmp/sample.mp3")
        self.assertIn("-volume", cmd)
        self.assertEqual(cmd[cmd.index("-volume") + 1], "42")
        tts.set_volume(0)
        self.assertEqual(tts.volume, 0)
        self.assertTrue(tts.speak("테스트 발화"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
