#!/usr/bin/env python3
"""Unit tests for voice noise filtering, adaptive VAD, and Korean wakeword configuration."""

import ast
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
GUI_PKG_ROOT = ROOT / "cobot2_ws" / "src" / "gateball_gui"
if str(GUI_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(GUI_PKG_ROOT))

from gateball_gui import korean_wake  # noqa: E402
from gateball_gui.voice_worker import SAMPLE_RATE, AudioNoiseFilter, VoiceWorker  # noqa: E402


class VoiceNoiseFilterTests(unittest.TestCase):
    def test_voice_files_parse_cleanly(self):
        for rel in ("voice_worker.py", "korean_wake.py"):
            path = GUI_PKG_ROOT / "gateball_gui" / rel
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_hpf_removes_dc_and_low_freq_rumble_while_preserving_voice_band(self):
        nf = AudioNoiseFilter(sample_rate=SAMPLE_RATE, enabled=True, hpf_hz=85.0, kws_denoise=0.0)
        t = np.arange(SAMPLE_RATE // 2, dtype=np.float32) / SAMPLE_RATE  # 0.5 sec = 6.25 * 80ms
        rumble = 1200.0 + 4000.0 * np.sin(2.0 * np.pi * 35.0 * t)
        voice_tone = 3000.0 * np.sin(2.0 * np.pi * 600.0 * t)

        # Feed pure rumble across 80ms frames -> settle IIR transient
        out_rumble = []
        frame_len = 1280
        for i in range(0, len(rumble) // frame_len * frame_len, frame_len):
            pcm = np.rint(rumble[i : i + frame_len]).astype(np.int16)
            filtered = nf.process_wake_frame(pcm)
            self.assertEqual(len(filtered), frame_len)
            self.assertEqual(filtered.dtype, np.int16)
            out_rumble.append(filtered)
        steady_rumble = np.concatenate(out_rumble[-2:])
        self.assertLess(VoiceWorker._chunk_rms(steady_rumble), 450.0)
        self.assertLess(abs(float(np.mean(steady_rumble))), 50.0)

        # Now feed rumble + 600Hz tone
        nf.reset_stream(reset_noise_profile=True)
        mix = np.rint(rumble + voice_tone).astype(np.int16)
        out_mix = []
        for i in range(0, len(mix) // frame_len * frame_len, frame_len):
            out_mix.append(nf.process_wake_frame(mix[i : i + frame_len]))
        steady_mix = np.concatenate(out_mix[-2:])
        self.assertGreater(VoiceWorker._chunk_rms(steady_mix), 1600.0)

    def test_streaming_wiener_attenuates_stationary_noise_and_adapts_floor(self):
        rng = np.random.default_rng(42)
        nf = AudioNoiseFilter(sample_rate=SAMPLE_RATE, enabled=True, hpf_hz=85.0, kws_denoise=0.5)
        frame_len = 1280

        # Warm up ambient stationary noise (~600 RMS)
        noise_out = []
        for _ in range(12):
            noise = rng.normal(0.0, 600.0, size=frame_len).astype(np.int16)
            noise_out.append(nf.process_wake_frame(noise))
        noise_rms_after = VoiceWorker._chunk_rms(noise_out[-1])
        self.assertLess(noise_rms_after, 480.0)
        floor_est = nf.noise_floor_rms
        self.assertGreater(floor_est, 350.0)
        self.assertLess(floor_est, 900.0)

        # Feed louder voice-band signal over the same noise; noise_floor must not spike wildly
        t = np.arange(frame_len, dtype=np.float32) / SAMPLE_RATE
        speech_chunk = (4500.0 * np.sin(2.0 * np.pi * 750.0 * t) + rng.normal(0.0, 600.0, size=frame_len)).astype(
            np.int16
        )
        out_speech = nf.process_wake_frame(speech_chunk)
        self.assertEqual(len(out_speech), frame_len)
        self.assertGreater(VoiceWorker._chunk_rms(out_speech), 2000.0)
        self.assertLess(nf.noise_floor_rms, floor_est * 1.25)

    def test_vad_frame_length_and_snr_gate(self):
        nf = AudioNoiseFilter(sample_rate=SAMPLE_RATE, enabled=True, hpf_hz=85.0)
        vad_len = 320  # 20ms @ 16kHz
        rng = np.random.default_rng(7)
        ambient = rng.normal(0.0, 500.0, size=vad_len).astype(np.int16)
        cleaned = nf.process_vad_frame(ambient)
        self.assertEqual(len(cleaned), vad_len)
        self.assertEqual(cleaned.dtype, np.int16)

        class _AlwaysTrueVad:
            def is_speech(self, _buf, _sr):
                return True

        # Even if webrtcvad flags background noise as speech, SNR floor blocks onset
        self.assertFalse(
            VoiceWorker._is_speech(
                cleaned,
                _AlwaysTrueVad(),
                noise_floor_rms=500.0,
                snr_mult=1.5,
                started=False,
            )
        )
        # Clear voice above noise floor passes
        t = np.arange(vad_len, dtype=np.float32) / SAMPLE_RATE
        loud = (3500.0 * np.sin(2.0 * np.pi * 500.0 * t)).astype(np.int16)
        self.assertTrue(
            VoiceWorker._is_speech(
                loud,
                _AlwaysTrueVad(),
                noise_floor_rms=500.0,
                snr_mult=1.5,
                started=False,
            )
        )

    def test_enhance_stt_audio_improves_snr_and_preserves_shape(self):
        rng = np.random.default_rng(123)
        nf = AudioNoiseFilter(sample_rate=SAMPLE_RATE, enabled=True, hpf_hz=85.0, stt_denoise=0.7)
        noise_ref = rng.normal(0.0, 700.0, size=1600).astype(np.int16)
        t = np.arange(8000, dtype=np.float32) / SAMPLE_RATE
        utterance = (3200.0 * np.sin(2.0 * np.pi * 650.0 * t) + rng.normal(0.0, 700.0, size=8000)).astype(np.int16)
        enhanced = nf.enhance_stt_audio(utterance, noise_ref=noise_ref)
        self.assertEqual(len(enhanced), len(utterance))
        self.assertEqual(enhanced.dtype, np.int16)
        self.assertGreater(VoiceWorker._chunk_rms(enhanced), 1500.0)

    def test_korean_wake_env_tuning(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KOREAN_WAKE_THRESHOLD", None)
            os.environ.pop("KOREAN_WAKE_SCORE", None)
            self.assertAlmostEqual(korean_wake.get_threshold(), 0.28)
            self.assertAlmostEqual(korean_wake.get_keywords_score(), 1.4)

        with mock.patch.dict(os.environ, {"KOREAN_WAKE_THRESHOLD": "0.22", "KOREAN_WAKE_SCORE": "1.8"}):
            self.assertAlmostEqual(korean_wake.get_threshold(), 0.22)
            self.assertAlmostEqual(korean_wake.get_keywords_score(), 1.8)


if __name__ == "__main__":
    unittest.main()
