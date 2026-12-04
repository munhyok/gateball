"""PyQt5 QThread 기반 단일 마이크 소유 음성 인식 워커 (Wakeword + VAD + Whisper STT)."""

from __future__ import annotations

import io
import math
import os
import sys
import threading
import time
import types
import uuid
import wave
from collections import deque
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal
from scipy.signal import butter, resample_poly, sosfilt, sosfilt_zi


SAMPLE_RATE = 16000
WAKEWORD_FRAME_MS = 80
STT_FRAME_MS = 20
WAKEWORD_MODEL_FILENAME = "hello_rokey_8332_32.tflite"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _env_float(name: str, default: float, min_val: float, max_val: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        val = float(raw)
        if math.isfinite(val):
            return max(min_val, min(max_val, val))
    except ValueError:
        pass
    return default


class AudioNoiseFilter:
    """실시간 마이크 스트림용 HPF(저주파 제거) + 적응형 노이즈 플로어/위너 노이즈 억제기."""

    _STFT_N = 256
    _STFT_H = 128

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        enabled: Optional[bool] = None,
        hpf_hz: Optional[float] = None,
        kws_denoise: Optional[float] = None,
        stt_denoise: Optional[float] = None,
    ) -> None:
        self.sample_rate = int(sample_rate)
        self.enabled = _env_bool("VOICE_NOISE_FILTER", True) if enabled is None else bool(enabled)
        self.hpf_hz = _env_float("VOICE_HPF_HZ", 85.0, 0.0, 400.0) if hpf_hz is None else float(hpf_hz)
        self.kws_denoise = (
            _env_float("VOICE_KWS_DENOISE", 0.35, 0.0, 0.85) if kws_denoise is None else float(kws_denoise)
        )
        self.stt_denoise = (
            _env_float("VOICE_STT_DENOISE", 0.65, 0.0, 0.9) if stt_denoise is None else float(stt_denoise)
        )

        self._hpf_sos = (
            butter(4, self.hpf_hz, btype="highpass", fs=self.sample_rate, output="sos")
            if self.enabled and self.hpf_hz > 0.0
            else None
        )
        self._hpf_zi = self._init_hpf_zi()
        self._vad_hpf_zi = self._init_hpf_zi()

        n = self._STFT_N
        periodic_hann = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n, dtype=np.float32) / n)
        self._win = np.sqrt(periodic_hann).astype(np.float32)

        self._noise_floor_rms = 180.0
        self._noise_frames_seen = 0
        self._noise_psd: Optional[np.ndarray] = None
        self._stft_prev_in = np.zeros(self._STFT_H, dtype=np.float32)
        self._stft_overlap = np.zeros(self._STFT_H, dtype=np.float32)

    def _init_hpf_zi(self) -> Optional[np.ndarray]:
        if self._hpf_sos is None:
            return None
        return np.zeros_like(sosfilt_zi(self._hpf_sos), dtype=np.float64)

    @property
    def noise_floor_rms(self) -> float:
        return float(self._noise_floor_rms)

    def reset_stream(self, reset_noise_profile: bool = False) -> None:
        """오디오 스트림 재시작 시 필터/STFT 상태를 초기화합니다."""
        self._hpf_zi = self._init_hpf_zi()
        self._vad_hpf_zi = self._init_hpf_zi()
        self._stft_prev_in.fill(0.0)
        self._stft_overlap.fill(0.0)
        if reset_noise_profile:
            self._noise_floor_rms = 180.0
            self._noise_frames_seen = 0
            self._noise_psd = None

    def _apply_hpf(self, x: np.ndarray, use_vad_state: bool = False) -> np.ndarray:
        if not self.enabled or self._hpf_sos is None or len(x) == 0:
            return x
        zi = self._vad_hpf_zi if use_vad_state else self._hpf_zi
        y, next_zi = sosfilt(self._hpf_sos, x.astype(np.float64, copy=False), zi=zi)
        if use_vad_state:
            self._vad_hpf_zi = next_zi
        else:
            self._hpf_zi = next_zi
        return y.astype(np.float32, copy=False)

    def _update_noise_floor(self, rms: float) -> None:
        if not math.isfinite(rms) or rms <= 0.0:
            return
        if self._noise_frames_seen < 6:
            # 초기 수 프레임으로 실내 기본 소음 바닥을 빠르게 파악
            if self._noise_frames_seen == 0:
                self._noise_floor_rms = rms
            else:
                self._noise_floor_rms = 0.7 * self._noise_floor_rms + 0.3 * min(rms, self._noise_floor_rms * 2.0)
            self._noise_frames_seen += 1
        elif rms <= self._noise_floor_rms * 1.15:
            self._noise_floor_rms = 0.94 * self._noise_floor_rms + 0.06 * rms
        elif rms <= self._noise_floor_rms * 1.9:
            self._noise_floor_rms = 0.97 * self._noise_floor_rms + 0.03 * rms
        else:
            # 발화 중에는 노이즈 바닥이 튀어오르지 않도록 아주 느리게만 추적
            self._noise_floor_rms = 0.998 * self._noise_floor_rms + 0.002 * rms
        self._noise_floor_rms = float(max(30.0, min(3500.0, self._noise_floor_rms)))

    def _streaming_wiener(self, x: np.ndarray, strength: float, ref_rms: float) -> np.ndarray:
        h = self._STFT_H
        n = self._STFT_N
        length = len(x)
        if length == 0 or (length % h) != 0:
            return x

        sig = np.concatenate([self._stft_prev_in, x])
        out = np.empty(length, dtype=np.float32)
        floor_gain = float(max(0.35, 1.0 - 0.75 * strength))
        beta = float(max(0.15, 0.9 * strength))
        quiet_limit = max(60.0, ref_rms * 1.75)

        for pos in range(0, length, h):
            frame = sig[pos : pos + n]
            frame_rms = float(np.sqrt(np.mean(frame * frame)))
            spec = np.fft.rfft(frame * self._win)
            psd = (spec.real * spec.real + spec.imag * spec.imag).astype(np.float32)

            if self._noise_psd is None:
                self._noise_psd = psd.copy()
                gain = np.ones_like(psd)
            else:
                if frame_rms <= quiet_limit:
                    self._noise_psd = 0.90 * self._noise_psd + 0.10 * psd
                else:
                    self._noise_psd = 0.997 * self._noise_psd + 0.003 * psd
                snr = np.maximum(psd / np.maximum(self._noise_psd, 1e-6) - 1.0, 0.0)
                wiener = snr / (snr + beta)
                gain = np.clip(wiener, floor_gain, 1.0)

            synth = np.fft.irfft(spec * gain, n=n).astype(np.float32) * self._win
            out[pos : pos + h] = synth[:h] + self._stft_overlap
            self._stft_overlap = synth[h:].copy()

        self._stft_prev_in = sig[length:].copy()
        return out

    def process_wake_frame(self, audio_16k: np.ndarray) -> np.ndarray:
        """웨이크워드 검출용 프레임에 HPF 및 선택적 경량 노이즈 억제를 적용합니다."""
        arr = np.asarray(audio_16k, dtype=np.int16)
        if not self.enabled or len(arr) == 0:
            return arr
        x = self._apply_hpf(arr.astype(np.float32), use_vad_state=False)
        rms = float(np.sqrt(np.mean(x * x)))
        self._update_noise_floor(rms)
        if self.kws_denoise > 0.0:
            x = self._streaming_wiener(x, self.kws_denoise, self._noise_floor_rms)
        return np.ascontiguousarray(np.clip(np.rint(x), -32768, 32767).astype(np.int16))

    def process_vad_frame(self, audio_16k: np.ndarray) -> np.ndarray:
        """VAD/녹음용 20ms 프레임에 HPF(지연 0) 적용 및 노이즈 바닥을 갱신합니다."""
        arr = np.asarray(audio_16k, dtype=np.int16)
        if not self.enabled or len(arr) == 0:
            return arr
        x = self._apply_hpf(arr.astype(np.float32), use_vad_state=True)
        rms = float(np.sqrt(np.mean(x * x)))
        self._update_noise_floor(rms)
        return np.ascontiguousarray(np.clip(np.rint(x), -32768, 32767).astype(np.int16))

    def enhance_stt_audio(
        self,
        audio_16k: np.ndarray,
        noise_ref: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Whisper 전송 전 전체 발화에 정상 배경소음 위너 억제와 안전 레벨 보정을 적용합니다."""
        arr = np.asarray(audio_16k, dtype=np.int16)
        if not self.enabled or self.stt_denoise <= 0.0 or len(arr) < self._STFT_N:
            return arr

        x = arr.astype(np.float32)
        n = self._STFT_N
        h = self._STFT_H

        # 발화 직전 무음 프레임 또는 하위 20% 저에너지 프레임으로 배경 소음 스펙트럼 추정
        noise_psd: Optional[np.ndarray] = None
        if noise_ref is not None and len(noise_ref) >= n:
            nr = np.asarray(noise_ref, dtype=np.float32)
            psds = []
            for pos in range(0, len(nr) - n + 1, h):
                sp = np.fft.rfft(nr[pos : pos + n] * self._win)
                psds.append(sp.real * sp.real + sp.imag * sp.imag)
            if psds:
                noise_psd = np.median(np.vstack(psds), axis=0).astype(np.float32)

        if noise_psd is None:
            psds = []
            energies = []
            for pos in range(0, len(x) - n + 1, h):
                fr = x[pos : pos + n]
                sp = np.fft.rfft(fr * self._win)
                psds.append(sp.real * sp.real + sp.imag * sp.imag)
                energies.append(float(np.mean(fr * fr)))
            if psds:
                psd_mat = np.vstack(psds)
                k = max(1, int(math.ceil(len(energies) * 0.2)))
                quiet_idx = np.argsort(energies)[:k]
                noise_psd = np.median(psd_mat[quiet_idx], axis=0).astype(np.float32)

        if noise_psd is None:
            return arr

        padded_len = int(math.ceil(len(x) / h) * h) + n
        sig = np.zeros(padded_len, dtype=np.float32)
        sig[h : h + len(x)] = x
        out = np.zeros(padded_len, dtype=np.float32)

        floor_gain = float(max(0.18, 1.0 - 0.88 * self.stt_denoise))
        beta = float(max(0.25, 1.4 * self.stt_denoise))
        noise_psd_safe = np.maximum(noise_psd, 1e-6)

        for pos in range(0, padded_len - n + 1, h):
            spec = np.fft.rfft(sig[pos : pos + n] * self._win)
            psd = spec.real * spec.real + spec.imag * spec.imag
            snr = np.maximum(psd / noise_psd_safe - 1.0, 0.0)
            gain = np.clip(snr / (snr + beta), floor_gain, 1.0)
            out[pos : pos + n] += np.fft.irfft(spec * gain, n=n).astype(np.float32) * self._win

        cleaned = out[h : h + len(x)]
        # 작은 발화만 부드럽게 증폭(과도한 노이즈 증폭 방지용 max_gain=3.0)
        peak = float(np.max(np.abs(cleaned))) if len(cleaned) else 0.0
        if 400.0 < peak < 14000.0:
            cleaned = cleaned * min(3.0, 14000.0 / peak)
        return np.ascontiguousarray(np.clip(np.rint(cleaned), -32768, 32767).astype(np.int16))


def list_input_devices() -> List[Tuple[Optional[int], str]]:
    """사용 가능한 입력 마이크 장치 목록 [(device_idx_or_None, label), ...]을 반환합니다."""
    devices: List[Tuple[Optional[int], str]] = []
    try:
        import sounddevice as sd

        all_devs = sd.query_devices()
        default_in = None
        try:
            default_in = sd.default.device[0]
        except Exception:
            default_in = None

        default_label = "시스템 기본 마이크"
        if isinstance(default_in, int) and 0 <= default_in < len(all_devs):
            d_info = all_devs[default_in]
            if int(d_info.get("max_input_channels", 0)) > 0:
                default_label = f"시스템 기본 ([{default_in}] {d_info.get('name', 'default')})"
        devices.append((None, default_label))

        for idx, info in enumerate(all_devs):
            ch = int(info.get("max_input_channels", 0))
            if ch <= 0:
                continue
            name = str(info.get("name", f"Device {idx}"))
            sr = int(round(float(info.get("default_samplerate", 16000))))
            tag = " ★기본" if idx == default_in else ""
            devices.append((idx, f"[{idx}] {name} ({ch}ch, {sr}Hz){tag}"))
    except Exception as exc:
        devices.append((None, f"기본 마이크 (목록 조회 실패: {exc})"))
    return devices


def _prepare_tflite_runtime() -> None:
    """Python 3.12 환경에서 openwakeword가 ai_edge_litert를 쓰도록 shim을 연결합니다."""
    try:
        import tflite_runtime.interpreter  # noqa: F401
    except ImportError:
        try:
            from ai_edge_litert import interpreter

            pkg = types.ModuleType("tflite_runtime")
            pkg.__path__ = []
            pkg.interpreter = interpreter
            sys.modules["tflite_runtime"] = pkg
            sys.modules["tflite_runtime.interpreter"] = interpreter
        except ImportError:
            pass


def _load_openai_key() -> str:
    env_key = os.getenv("OPENAI_API_KEY", "").strip()
    if env_key:
        return env_key
    candidates = []
    for parent in Path(__file__).resolve().parents:
        candidates.append(parent / ".env")
        candidates.append(parent / "cobot2_ws" / ".env")
    candidates.append(Path.cwd() / ".env")
    candidates.append(Path.cwd() / "cobot2_ws" / ".env")
    candidates.append(Path("/home/ubuntu/gateball/cobot2_ws/.env"))

    seen = set()
    for candidate in candidates:
        if candidate in seen or not candidate.is_file():
            continue
        seen.add(candidate)
        try:
            from dotenv import load_dotenv

            load_dotenv(candidate, override=False)
        except ImportError:
            with candidate.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("OPENAI_API_KEY="):
                        val = line.split("=", 1)[1].strip().strip('"').strip("'")
                        if val:
                            os.environ.setdefault("OPENAI_API_KEY", val)
                        break
        env_key = os.getenv("OPENAI_API_KEY", "").strip()
        if env_key:
            return env_key
    return os.getenv("OPENAI_API_KEY", "").strip()


def _find_wakeword_model() -> Optional[str]:
    candidates = []
    try:
        from ament_index_python.packages import get_package_share_directory

        for pkg in ("gateball_gui", "voice_processing", "pick_and_place_voice"):
            try:
                pkg_dir = Path(get_package_share_directory(pkg))
                candidates.append(pkg_dir / "resource" / WAKEWORD_MODEL_FILENAME)
            except Exception:
                pass
    except ImportError:
        pass

    for parent in Path(__file__).resolve().parents:
        if (parent / "src").is_dir():
            candidates.append(parent / "src" / "gateball_gui" / "resource" / WAKEWORD_MODEL_FILENAME)
            candidates.append(
                parent / "gateball_agent" / "gateball_agent" / "gateball_agent" / "models" / WAKEWORD_MODEL_FILENAME
            )
            break

    for path in candidates:
        if path.is_file():
            return str(path)
    return None


class VoiceWorker(QThread):
    """Wakeword 감시 및 VAD 기반 Whisper STT를 PyQt 메인 스레드와 격리해 실행합니다."""

    state_changed = pyqtSignal(str)
    wakeword_detected = pyqtSignal()
    interrupt_requested = pyqtSignal(str)
    interrupt_finished = pyqtSignal(str)
    voice_question_ready = pyqtSignal(str, str)
    wake_backend_changed = pyqtSignal(str, bool)  # (wake_label, is_binary)
    transcript_ready = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    debug_log = pyqtSignal(str)
    audio_telemetry = pyqtSignal(object, float, float, float)  # (wave_pts, rms_norm, wake_conf, peak_conf)

    def __init__(
        self,
        wait_sec: float = 3.0,
        max_record_sec: float = 5.0,
        silence_sec: float = 0.45,
        wake_threshold: float = 0.3,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.wait_sec = wait_sec
        self.max_record_sec = max_record_sec
        self.silence_sec = silence_sec
        self.wake_threshold = wake_threshold

        self._stop_event = threading.Event()
        self._wakeword_enabled = threading.Event()
        self._wake_detector_ready = threading.Event()
        self._ptt_requested = threading.Event()
        self._followup_requested = threading.Event()
        self._followup_wait_sec = max(float(wait_sec), 4.5)
        self._agent_speaking = threading.Event()
        self._barge_lock = threading.Lock()
        self._barge_ack = threading.Event()
        self._barge_token = ""
        self._wake_label = "헬로 로키"
        self._device_changed = threading.Event()

        self._device_lock = threading.Lock()
        self._device = self._resolve_override_device()
        self._mic_rate = SAMPLE_RATE
        self._conf_history: deque[Tuple[float, float]] = deque()
        self._noise_filter = AudioNoiseFilter(sample_rate=SAMPLE_RATE)

    @staticmethod
    def _resolve_override_device():
        override = os.getenv("VOICE_MIC_DEVICE")
        if override:
            return int(override) if override.isdigit() else override
        return None

    def set_input_device(self, device) -> None:
        """실행 중 입력 마이크 장치를 변경합니다."""
        with self._device_lock:
            self._device = device
        self._device_changed.set()
        self.debug_log.emit(f"마이크 변경 요청: {device if device is not None else '시스템 기본'}")

    def set_wakeword_enabled(self, enabled: bool) -> None:
        if enabled:
            self._wakeword_enabled.set()
            self.state_changed.emit(
                "LISTENING_WAKEWORD" if self._wake_detector_ready.is_set() else "MIC_IDLE"
            )
            self.debug_log.emit(f"웨이크워드('{self._wake_label}') 감시 활성화")
        else:
            self._wakeword_enabled.clear()
            self.state_changed.emit("MIC_IDLE")
            self._conf_history.clear()
            self.audio_telemetry.emit([], 0.0, 0.0, 0.0)
            self.debug_log.emit("웨이크워드 감시 비활성화")

    def set_agent_speaking(self, speaking: bool) -> None:
        if speaking:
            self._agent_speaking.set()
        else:
            self._agent_speaking.clear()

    def trigger_ptt(self) -> None:
        """GUI 마이크 버튼 클릭 시 1회 음성 녹음 및 STT를 요청합니다."""
        self.debug_log.emit("PTT(말하기) 버튼 요청됨")
        self._followup_requested.clear()
        self._ptt_requested.set()

    def trigger_followup(self, wait_sec: Optional[float] = None) -> None:
        """AI가 질문('?')으로 답변한 뒤 호출어 없이 후속 사용자 음성을 1회 자동 대기합니다."""
        if not self.isRunning() or self._stop_event.is_set() or self._agent_speaking.is_set():
            return
        self._followup_wait_sec = float(wait_sec) if wait_sec is not None else max(float(self.wait_sec), 4.5)
        self.debug_log.emit(f"AI 질문 후속 응답 자동 대기 시작 (대기={self._followup_wait_sec:.1f}s)")
        self._followup_requested.set()

    def acknowledge_interrupt(self, token: str) -> bool:
        with self._barge_lock:
            if token and token == self._barge_token:
                self._agent_speaking.clear()
                self._barge_ack.set()
                return True
        return False

    def _capture_with_interrupt(
        self,
        sd_mod,
        silent_on_no_speech: bool = False,
        wait_sec_override: Optional[float] = None,
    ) -> None:
        token = uuid.uuid4().hex.upper()
        with self._barge_lock:
            self._barge_token = token
            self._barge_ack.clear()
        self.state_changed.emit("INTERRUPTING")
        self.interrupt_requested.emit(token)
        sent = False
        try:
            deadline = time.monotonic() + 3.0
            while not self._stop_event.is_set() and time.monotonic() < deadline:
                if self._barge_ack.wait(0.05):
                    break
            if not self._barge_ack.is_set() or self._stop_event.is_set():
                self.error_occurred.emit("음성 중단 확인 실패: Agent 연결을 확인해 주세요.")
                return
            if self._stop_event.wait(0.15):
                return
            sent = bool(
                self._record_and_transcribe(
                    sd_mod,
                    token,
                    silent_on_no_speech=silent_on_no_speech,
                    wait_sec_override=wait_sec_override,
                )
            )
        except Exception as exc:
            self.error_occurred.emit(f"음성 입력 오류: {exc}")
        finally:
            if not sent:
                self.interrupt_finished.emit(token)
            with self._barge_lock:
                self._barge_token = ""
                self._barge_ack.clear()
            if not self._stop_event.is_set():
                self.state_changed.emit(
                    "LISTENING_WAKEWORD"
                    if self._wakeword_enabled.is_set() and self._wake_detector_ready.is_set()
                    else "MIC_IDLE"
                )

    def stop(self) -> None:
        self._stop_event.set()
        self._wakeword_enabled.clear()
        self._ptt_requested.clear()
        self._followup_requested.clear()

    def _current_device(self):
        with self._device_lock:
            return self._device

    def _negotiate_rate(self, sd_mod) -> int:
        dev = self._current_device()
        info = sd_mod.query_devices(dev, kind="input")
        default_rate = int(round(info["default_samplerate"]))
        dev_name = info.get("name", str(dev if dev is not None else "default"))
        for rate in dict.fromkeys([16000, default_rate, 48000, 44100, 32000]):
            if rate % 50:
                continue
            try:
                sd_mod.check_input_settings(
                    device=dev, channels=1, dtype="int16", samplerate=rate
                )
                self.debug_log.emit(f"마이크 초기화: '{dev_name}' ({rate}Hz)")
                return rate
            except Exception:
                continue
        self.debug_log.emit(f"마이크 초기화(기본값): '{dev_name}' (16000Hz)")
        return 16000

    def _read_16k(self, stream, ms: int) -> Optional[np.ndarray]:
        raw, overflow = stream.read(self._mic_rate * ms // 1000)
        if overflow:
            return None
        audio = np.frombuffer(raw, dtype=np.int16)
        if self._mic_rate != SAMPLE_RATE:
            d = math.gcd(self._mic_rate, SAMPLE_RATE)
            resampled = resample_poly(audio.astype(np.float32), SAMPLE_RATE // d, self._mic_rate // d)
            audio = np.clip(np.rint(resampled), -32768, 32767).astype(np.int16)
        return np.ascontiguousarray(audio)

    @staticmethod
    def _chunk_rms(audio_16k: np.ndarray) -> float:
        return float(np.sqrt(np.mean(audio_16k.astype(np.float32) ** 2)))

    @staticmethod
    def _downsample_wave(audio_16k: np.ndarray, bins: int = 48) -> List[float]:
        if len(audio_16k) == 0:
            return []
        norm = np.clip(audio_16k.astype(np.float32) / 6000.0, -1.0, 1.0)
        chunks = np.array_split(norm, bins)
        pts: List[float] = []
        for seg in chunks:
            if len(seg) == 0:
                pts.append(0.0)
            else:
                idx = int(np.argmax(np.abs(seg)))
                pts.append(round(float(seg[idx]), 3))
        return pts

    def _update_peak_conf(self, conf: float, now: float, window_sec: float = 3.0) -> float:
        self._conf_history.append((now, conf))
        cutoff = now - window_sec
        while self._conf_history and self._conf_history[0][0] < cutoff:
            self._conf_history.popleft()
        return max((c for _, c in self._conf_history), default=0.0)

    @staticmethod
    def _is_speech(
        audio_16k: np.ndarray,
        vad_obj,
        noise_floor_rms: float = 180.0,
        snr_mult: float = 1.5,
        started: bool = False,
    ) -> bool:
        rms = VoiceWorker._chunk_rms(audio_16k)
        onset_floor = max(240.0, noise_floor_rms * snr_mult)
        cont_floor = max(170.0, noise_floor_rms * max(1.15, snr_mult * 0.8))
        thresh = cont_floor if started else onset_floor
        if vad_obj is not None:
            vad_ok = bool(vad_obj.is_speech(audio_16k.tobytes(), SAMPLE_RATE))
            if started:
                return (vad_ok and rms >= cont_floor) or (rms >= onset_floor * 1.25)
            return vad_ok and rms >= onset_floor
        return rms >= max(320.0, thresh)

    def _record_vad(self, sd_mod, wait_sec_override: Optional[float] = None) -> Optional[np.ndarray]:
        vad_aggr = int(_env_float("VOICE_VAD_MODE", 3.0, 0.0, 3.0))
        snr_mult = _env_float("VOICE_VAD_SNR_MULT", 1.5, 1.0, 4.0)
        wait_limit = float(wait_sec_override) if wait_sec_override is not None else float(self.wait_sec)
        try:
            import webrtcvad

            vad = webrtcvad.Vad(vad_aggr)
            vad_mode = f"webrtcvad({vad_aggr})"
        except ImportError:
            vad = None
            vad_mode = "RMS"

        self._noise_filter.reset_stream(reset_noise_profile=False)
        pre = deque(maxlen=300 // STT_FRAME_MS)
        frames = []
        noise_frames = []
        started = False
        voiced_count = 0
        quiet_frames = 0
        max_rms = 0.0
        last_telem_ts = 0.0
        deadline = time.monotonic() + wait_limit
        max_frames = int(self.max_record_sec * 1000 / STT_FRAME_MS)
        stop_quiet_frames = int(self.silence_sec * 1000 / STT_FRAME_MS)

        self.debug_log.emit(
            f"녹음 대기 시작 (VAD={vad_mode}, noise_floor={self._noise_filter.noise_floor_rms:.0f}, "
            f"HPF={self._noise_filter.hpf_hz:.0f}Hz, 대기={wait_limit:.1f}s, 제한={self.max_record_sec:.1f}s)"
        )

        with sd_mod.RawInputStream(
            device=self._current_device(),
            samplerate=self._mic_rate,
            channels=1,
            dtype="int16",
            blocksize=self._mic_rate * STT_FRAME_MS // 1000,
        ) as stream:
            while not self._stop_event.is_set():
                if not started and time.monotonic() >= deadline:
                    self.debug_log.emit(
                        f"음성 시작 타임아웃 ({wait_limit:.1f}s, max_rms={max_rms:.0f}, "
                        f"noise_floor={self._noise_filter.noise_floor_rms:.0f})"
                    )
                    return None
                raw_chunk = self._read_16k(stream, STT_FRAME_MS)
                if raw_chunk is None:
                    continue
                chunk = self._noise_filter.process_vad_frame(raw_chunk)
                rms = self._chunk_rms(chunk)
                if rms > max_rms:
                    max_rms = rms
                now = time.monotonic()
                if now - last_telem_ts >= 0.08:
                    last_telem_ts = now
                    peak = self._update_peak_conf(0.0, now)
                    self.audio_telemetry.emit(self._downsample_wave(chunk), min(1.0, rms / 4000.0), 0.0, peak)

                speech = self._is_speech(
                    chunk,
                    vad,
                    noise_floor_rms=self._noise_filter.noise_floor_rms,
                    snr_mult=snr_mult,
                    started=started,
                )
                if not started:
                    pre.append((chunk, speech))
                    if not speech:
                        noise_frames.append(chunk)
                        if len(noise_frames) > 25:
                            noise_frames.pop(0)
                    if sum(flag for _, flag in pre) >= 5:
                        started = True
                        frames = [c for c, _ in pre]
                        voiced_count = sum(flag for _, flag in pre)
                        self.debug_log.emit(
                            f"발화 시작 감지 (RMS={rms:.0f}, noise_floor={self._noise_filter.noise_floor_rms:.0f})"
                        )
                    continue

                frames.append(chunk)
                if speech:
                    voiced_count += 1
                    quiet_frames = 0
                else:
                    quiet_frames += 1

                if len(frames) >= max_frames or quiet_frames >= stop_quiet_frames:
                    break

        if not started or voiced_count < 8 or not frames:
            self.debug_log.emit(
                f"유효 발화 부족 (started={started}, voiced={voiced_count}/8, max_rms={max_rms:.0f})"
            )
            return None

        duration_ms = len(frames) * STT_FRAME_MS
        self.debug_log.emit(
            f"녹음 완료: {duration_ms}ms, voiced={voiced_count} frames, max_rms={max_rms:.0f}, "
            f"noise_floor={self._noise_filter.noise_floor_rms:.0f}"
        )
        raw_audio = np.concatenate(frames)
        noise_ref = np.concatenate(noise_frames) if noise_frames else None
        return self._noise_filter.enhance_stt_audio(raw_audio, noise_ref=noise_ref)

    def _record_and_transcribe(
        self,
        sd_mod,
        token: str = "",
        silent_on_no_speech: bool = False,
        wait_sec_override: Optional[float] = None,
    ) -> bool:
        api_key = _load_openai_key()
        if not api_key:
            self.error_occurred.emit("OPENAI_API_KEY가 .env에 설정되지 않아 STT를 실행할 수 없습니다.")
            self.state_changed.emit("MIC_IDLE")
            return False

        if self._agent_speaking.is_set():
            self.error_occurred.emit("음성 안내가 끝난 뒤 다시 말씀해 주세요.")
            self.state_changed.emit("MIC_IDLE")
            return False

        self.state_changed.emit("RECORDING")
        audio = self._record_vad(sd_mod, wait_sec_override=wait_sec_override)
        if self._agent_speaking.is_set():
            audio = None
        if audio is None:
            if silent_on_no_speech:
                self.debug_log.emit("후속 음성 입력 없음 — 호출어 대기 상태로 복귀")
            else:
                self.error_occurred.emit("음성이 감지되지 않았습니다.")
            next_state = (
                "LISTENING_WAKEWORD"
                if self._wakeword_enabled.is_set() and self._wake_detector_ready.is_set()
                else "MIC_IDLE"
            )
            self.state_changed.emit(next_state)
            return False

        self.state_changed.emit("TRANSCRIBING")
        try:
            from openai import OpenAI

            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(audio.astype("<i2", copy=False).tobytes())

            wav_bytes = buf.getvalue()
            stt_model = os.getenv("OPENAI_STT_MODEL", "whisper-1")
            self.debug_log.emit(f"STT 요청 전송 ({stt_model}, {len(wav_bytes)} bytes)")
            t0 = time.monotonic()

            client = OpenAI(api_key=api_key, timeout=30, max_retries=0)
            transcript = client.audio.transcriptions.create(
                model=stt_model,
                file=("question.wav", wav_bytes, "audio/wav"),
                language="ko",
                prompt=(
                    "게이트볼, 로키, 헬로 로키, 안녕하세요, 청팀, 홍팀, "
                    "게이트, 골 폴, 타격, 점수, 승률, "
                    "취소, 로키 취소, 경기 종료, 경기 재개"
                ),
            )
            elapsed = time.monotonic() - t0
            text = (transcript.text or "").strip()
            self.debug_log.emit(f"STT 응답 ({elapsed:.2f}s): {text!r}")
            if text:
                self.transcript_ready.emit(text)
                self.voice_question_ready.emit(text, token)
                return True
            else:
                self.error_occurred.emit("인식된 음성이 비어 있습니다.")
                return False
        except Exception as exc:
            self.error_occurred.emit(f"Whisper STT 오류: {exc}")
            return False
        finally:
            next_state = (
                "LISTENING_WAKEWORD"
                if self._wakeword_enabled.is_set() and self._wake_detector_ready.is_set()
                else "MIC_IDLE"
            )
            self.state_changed.emit(next_state)

    def _init_wake_detector(self):
        """환경에 따라 한국어 호출어('안녕하세요') 또는 OpenWakeWord('헬로 로키')를 초기화합니다."""
        backend = os.getenv("GATEBALL_WAKEWORD_BACKEND", "auto").strip().lower()
        self._wake_detector_ready.clear()

        if backend in ("auto", "ko"):
            try:
                from gateball_gui.korean_wake import KEYWORD, KoreanWakeDetector

                ko_detector = KoreanWakeDetector()
                self._wake_label = KEYWORD
                self._wake_detector_ready.set()
                self.wake_backend_changed.emit(KEYWORD, True)
                self.debug_log.emit(f"한국어 호출어 모델 로드 완료: '{KEYWORD}'")
                return ko_detector, None, None
            except Exception as exc:
                self.debug_log.emit(f"한국어 호출어 미사용(폴백 시도): {exc}")
                if backend == "ko":
                    self.wake_backend_changed.emit("호출어 미사용(PTT)", False)
                    return None, None, None

        model_path = _find_wakeword_model()
        if model_path:
            try:
                _prepare_tflite_runtime()
                from openwakeword.model import Model

                oww_model = Model(wakeword_models=[model_path], inference_framework="tflite")
                oww_key = Path(model_path).stem
                self._wake_label = "헬로 로키"
                self._wake_detector_ready.set()
                self.wake_backend_changed.emit("헬로 로키", False)
                self.debug_log.emit(
                    f"웨이크워드 모델 로드 완료: {Path(model_path).name} (임계값={self.wake_threshold:.2f})"
                )
                return None, oww_model, oww_key
            except Exception as exc:
                self.error_occurred.emit(f"OpenWakeWord 초기화 실패(PTT만 사용): {exc}")
        else:
            self.debug_log.emit(f"웨이크워드 모델 미발견({WAKEWORD_MODEL_FILENAME}) - PTT만 사용")

        self._wake_label = "호출어 미사용(PTT)"
        self.wake_backend_changed.emit(self._wake_label, False)
        return None, None, None

    def run(self) -> None:
        try:
            import sounddevice as sd

            self._mic_rate = self._negotiate_rate(sd)
        except Exception as exc:
            self.error_occurred.emit(f"마이크 초기화 실패: {exc}")
            return

        ko_detector, oww_model, oww_key = self._init_wake_detector()
        if self._wakeword_enabled.is_set():
            self.state_changed.emit(
                "LISTENING_WAKEWORD" if self._wake_detector_ready.is_set() else "MIC_IDLE"
            )

        stream = None
        last_telem_ts = 0.0
        last_cand_log_ts = 0.0
        try:
            while not self._stop_event.is_set():
                if self._device_changed.is_set():
                    self._device_changed.clear()
                    if stream is not None:
                        try:
                            stream.stop()
                            stream.close()
                        except Exception:
                            pass
                        stream = None
                    if ko_detector is not None:
                        ko_detector.reset()
                    if oww_model is not None:
                        oww_model.reset()
                    self._noise_filter.reset_stream(reset_noise_profile=True)
                    self._conf_history.clear()
                    try:
                        self._mic_rate = self._negotiate_rate(sd)
                    except Exception as exc:
                        self.error_occurred.emit(f"선택한 마이크 초기화 실패: {exc}")

                if self._ptt_requested.is_set() or self._followup_requested.is_set():
                    is_followup = not self._ptt_requested.is_set()
                    self._ptt_requested.clear()
                    self._followup_requested.clear()
                    if stream is not None:
                        stream.stop()
                        stream.close()
                        stream = None
                    if ko_detector is not None:
                        ko_detector.reset()
                    if oww_model is not None:
                        oww_model.reset()
                    self._noise_filter.reset_stream(reset_noise_profile=False)
                    self._conf_history.clear()
                    self._capture_with_interrupt(
                        sd,
                        silent_on_no_speech=is_followup,
                        wait_sec_override=(self._followup_wait_sec if is_followup else None),
                    )
                    continue

                detector_ready = (ko_detector is not None) or (oww_model is not None)
                if self._wakeword_enabled.is_set() and detector_ready:
                    if stream is None:
                        try:
                            dev = self._current_device()
                            stream = sd.RawInputStream(
                                device=dev,
                                samplerate=self._mic_rate,
                                channels=1,
                                dtype="int16",
                                blocksize=self._mic_rate * WAKEWORD_FRAME_MS // 1000,
                            )
                            stream.start()
                            self._noise_filter.reset_stream(reset_noise_profile=False)
                            self.debug_log.emit(
                                f"마이크 입력 스트림 시작 (device={dev if dev is not None else 'default'}, {self._mic_rate}Hz, "
                                f"노이즈필터={'ON' if self._noise_filter.enabled else 'OFF'})"
                            )
                        except Exception as exc:
                            self.error_occurred.emit(f"마이크 스트림 열기 실패: {exc}")
                            self._wakeword_enabled.clear()
                            self.state_changed.emit("MIC_IDLE")
                            continue

                    raw_chunk = self._read_16k(stream, WAKEWORD_FRAME_MS)
                    if raw_chunk is None:
                        if ko_detector is not None:
                            ko_detector.reset()
                        if oww_model is not None:
                            oww_model.reset()
                        self._noise_filter.reset_stream(reset_noise_profile=False)
                        self.debug_log.emit("오디오 버퍼 오버플로우 발생 - 모델 리셋")
                        continue
                    chunk = self._noise_filter.process_wake_frame(raw_chunk)
                    rms = self._chunk_rms(chunk)
                    now = time.monotonic()

                    detected = False
                    if ko_detector is not None:
                        try:
                            detected = ko_detector.feed(chunk)
                        except Exception as exc:
                            ko_detector = None
                            self._wake_detector_ready.clear()
                            self.error_occurred.emit(f"호출어 감지 오류 (마이크 버튼 사용 가능): {exc}")
                            self.state_changed.emit("MIC_IDLE")
                            continue
                        confidence = 1.0 if detected else 0.0
                    else:
                        confidence = float(oww_model.predict(chunk).get(oww_key, 0.0))
                        detected = confidence >= self.wake_threshold

                    peak_conf = self._update_peak_conf(confidence, now, window_sec=3.0)
                    if now - last_telem_ts >= 0.08:
                        last_telem_ts = now
                        self.audio_telemetry.emit(
                            self._downsample_wave(chunk),
                            min(1.0, rms / 4000.0),
                            confidence,
                            peak_conf,
                        )

                    if oww_model is not None and 0.08 <= confidence < self.wake_threshold and (now - last_cand_log_ts >= 0.5):
                        last_cand_log_ts = now
                        self.debug_log.emit(
                            f"웨이크워드 유사도={confidence:.3f} (임계값 {self.wake_threshold:.2f} 미만, RMS={rms:.0f})"
                        )

                    if (
                        detected
                        and self._wakeword_enabled.is_set()
                        and not self._stop_event.is_set()
                        and not self._device_changed.is_set()
                        and not self._ptt_requested.is_set()
                    ):
                        self.debug_log.emit(
                            f"호출어 감지({self._wake_label})! score={confidence:.3f}, RMS={rms:.0f}"
                        )
                        stream.stop()
                        stream.close()
                        stream = None
                        if ko_detector is not None:
                            ko_detector.reset()
                        if oww_model is not None:
                            oww_model.reset()
                        self.wakeword_detected.emit()
                        self._capture_with_interrupt(sd)
                else:
                    if stream is not None:
                        stream.stop()
                        stream.close()
                        stream = None
                        if ko_detector is not None:
                            ko_detector.reset()
                        if oww_model is not None:
                            oww_model.reset()
                        self._conf_history.clear()
                    time.sleep(0.05)
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
