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
from scipy.signal import resample_poly


SAMPLE_RATE = 16000
WAKEWORD_FRAME_MS = 80
STT_FRAME_MS = 20
WAKEWORD_MODEL_FILENAME = "hello_rokey_8332_32.tflite"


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
        self._ptt_requested.set()

    def acknowledge_interrupt(self, token: str) -> bool:
        with self._barge_lock:
            if token and token == self._barge_token:
                self._agent_speaking.clear()
                self._barge_ack.set()
                return True
        return False

    def _capture_with_interrupt(self, sd_mod) -> None:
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
            sent = bool(self._record_and_transcribe(sd_mod, token))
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
    def _is_speech(audio_16k: np.ndarray, vad_obj) -> bool:
        if vad_obj is not None:
            return bool(vad_obj.is_speech(audio_16k.tobytes(), SAMPLE_RATE))
        return VoiceWorker._chunk_rms(audio_16k) > 350.0

    def _record_vad(self, sd_mod) -> Optional[np.ndarray]:
        try:
            import webrtcvad

            vad = webrtcvad.Vad(2)
            vad_mode = "webrtcvad(2)"
        except ImportError:
            vad = None
            vad_mode = "RMS(>350)"

        pre = deque(maxlen=300 // STT_FRAME_MS)
        frames = []
        started = False
        voiced_count = 0
        quiet_frames = 0
        max_rms = 0.0
        last_telem_ts = 0.0
        deadline = time.monotonic() + self.wait_sec
        max_frames = int(self.max_record_sec * 1000 / STT_FRAME_MS)
        stop_quiet_frames = int(self.silence_sec * 1000 / STT_FRAME_MS)

        self.debug_log.emit(f"녹음 대기 시작 (VAD={vad_mode}, 제한={self.max_record_sec:.1f}s)")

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
                        f"음성 시작 타임아웃 ({self.wait_sec:.1f}s, max_rms={max_rms:.0f})"
                    )
                    return None
                chunk = self._read_16k(stream, STT_FRAME_MS)
                if chunk is None:
                    continue
                rms = self._chunk_rms(chunk)
                if rms > max_rms:
                    max_rms = rms
                now = time.monotonic()
                if now - last_telem_ts >= 0.08:
                    last_telem_ts = now
                    peak = self._update_peak_conf(0.0, now)
                    self.audio_telemetry.emit(self._downsample_wave(chunk), min(1.0, rms / 4000.0), 0.0, peak)

                speech = self._is_speech(chunk, vad)
                if not started:
                    pre.append((chunk, speech))
                    if sum(flag for _, flag in pre) >= 5:
                        started = True
                        frames = [c for c, _ in pre]
                        voiced_count = sum(flag for _, flag in pre)
                        self.debug_log.emit(f"발화 시작 감지 (RMS={rms:.0f})")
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
            f"녹음 완료: {duration_ms}ms, voiced={voiced_count} frames, max_rms={max_rms:.0f}"
        )
        return np.concatenate(frames)

    def _record_and_transcribe(self, sd_mod, token: str = "") -> bool:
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
        audio = self._record_vad(sd_mod)
        if self._agent_speaking.is_set():
            audio = None
        if audio is None:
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
                    self._conf_history.clear()
                    try:
                        self._mic_rate = self._negotiate_rate(sd)
                    except Exception as exc:
                        self.error_occurred.emit(f"선택한 마이크 초기화 실패: {exc}")

                if self._ptt_requested.is_set():
                    self._ptt_requested.clear()
                    if stream is not None:
                        stream.stop()
                        stream.close()
                        stream = None
                    if ko_detector is not None:
                        ko_detector.reset()
                    if oww_model is not None:
                        oww_model.reset()
                    self._conf_history.clear()
                    self._capture_with_interrupt(sd)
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
                            self.debug_log.emit(
                                f"마이크 입력 스트림 시작 (device={dev if dev is not None else 'default'}, {self._mic_rate}Hz)"
                            )
                        except Exception as exc:
                            self.error_occurred.emit(f"마이크 스트림 열기 실패: {exc}")
                            self._wakeword_enabled.clear()
                            self.state_changed.emit("MIC_IDLE")
                            continue

                    chunk = self._read_16k(stream, WAKEWORD_FRAME_MS)
                    if chunk is None:
                        if ko_detector is not None:
                            ko_detector.reset()
                        if oww_model is not None:
                            oww_model.reset()
                        self.debug_log.emit("오디오 버퍼 오버플로우 발생 - 모델 리셋")
                        continue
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
