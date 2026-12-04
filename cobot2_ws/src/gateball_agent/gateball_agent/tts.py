"""Edge TTS 합성(캐싱 지원) 및 Barge-in 중단 지원 오디오 재생기."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Dict, Optional


class TTSManager:
    """Edge TTS로 음성을 생성하고 외부 플레이어로 재생하며 즉시 중단을 지원합니다."""

    def __init__(
        self,
        voice: str = "ko-KR-SunHiNeural",
        rate: str = "+15%",
        volume: int = 85,
    ) -> None:
        self.voice = os.getenv("EDGE_TTS_VOICE", voice)
        self.rate = os.getenv("EDGE_TTS_RATE", rate)
        env_vol = os.getenv("EDGE_TTS_VOLUME", "").strip()
        init_vol = int(float(env_vol)) if env_vol else int(volume)
        self.volume: int = max(0, min(100, init_vol))
        self._proc_lock = threading.Lock()
        self._current_proc: Optional[subprocess.Popen] = None
        self._cancel_flag = threading.Event()
        self._cache: Dict[str, bytes] = {}
        self._player_cmd = self._detect_player()

    def set_volume(self, volume: int) -> int:
        vol = max(0, min(100, int(volume)))
        self.volume = vol
        if vol <= 0:
            self.stop()
        return vol

    def _build_player_cmd(self, audio_path: str) -> Optional[list]:
        if self._player_cmd is None:
            return None
        cmd = list(self._player_cmd)
        prog = os.path.basename(cmd[0])
        if prog == "ffplay":
            cmd.extend(["-volume", str(self.volume)])
        elif prog == "mpg123":
            scale = int(round(32768 * (self.volume / 100.0)))
            cmd.extend(["-f", str(scale)])
        cmd.append(audio_path)
        return cmd

    @staticmethod
    def _detect_player() -> Optional[list]:
        if shutil.which("ffplay"):
            return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error"]
        if shutil.which("mpg123"):
            return ["mpg123", "-q"]
        if shutil.which("cvlc"):
            return ["cvlc", "--play-and-exit", "--intf", "dummy"]
        return None

    def stop(self) -> None:
        """현재 생성 또는 재생 중인 TTS를 즉시 중단합니다 (Barge-in)."""
        self._cancel_flag.set()
        with self._proc_lock:
            if self._current_proc is not None and self._current_proc.poll() is None:
                self._current_proc.terminate()
                try:
                    self._current_proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    self._current_proc.kill()
                    self._current_proc.wait(timeout=0.5)
            self._current_proc = None

    def speak(
        self,
        text: str,
        cache: bool = True,
        cancel_event: Optional[threading.Event] = None,
    ) -> bool:
        """주어진 텍스트를 한국어 음성으로 합성·재생합니다. 중단 시 False를 반환합니다."""
        clean_text = (text or "").strip()
        if not clean_text or self.volume <= 0:
            return True

        self._cancel_flag.clear()

        def cancelled() -> bool:
            return self._cancel_flag.is_set() or (
                cancel_event is not None and cancel_event.is_set()
            )

        if cancelled():
            return False
        try:
            import edge_tts
        except ImportError:
            print(f"[TTS-FALLBACK] {clean_text}", flush=True)
            return True

        if self._player_cmd is None:
            print(f"[TTS-NO-PLAYER] {clean_text}", flush=True)
            return True

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = tmp.name

            cached_bytes = self._cache.get(clean_text)
            if cached_bytes is not None:
                with open(tmp_path, "wb") as f:
                    f.write(cached_bytes)
            else:
                ok = asyncio.run(self._synthesize(edge_tts, clean_text, tmp_path, cancelled))
                if not ok or cancelled():
                    return False
                if cache and len(self._cache) < 64:
                    with open(tmp_path, "rb") as f:
                        self._cache[clean_text] = f.read()

            if cancelled():
                return False

            with self._proc_lock:
                if cancelled() or self.volume <= 0:
                    return False
                play_cmd = self._build_player_cmd(tmp_path)
                if play_cmd is None:
                    return True
                self._current_proc = subprocess.Popen(
                    play_cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                proc = self._current_proc

            while proc.poll() is None:
                if cancelled():
                    self.stop()
                    return False
                time.sleep(0.02)

            with self._proc_lock:
                if self._current_proc is proc:
                    self._current_proc = None
            return proc.returncode == 0
        except Exception as exc:
            print(f"[TTS-ERROR] {exc} | text={clean_text}", flush=True)
            return False
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    async def _synthesize(
        self,
        edge_tts_mod,
        text: str,
        output_path: str,
        cancelled=None,
    ) -> bool:
        communicator = edge_tts_mod.Communicate(text=text, voice=self.voice, rate=self.rate)
        task = asyncio.create_task(communicator.save(output_path))
        try:
            while not task.done():
                if (cancelled or self._cancel_flag.is_set)():
                    task.cancel()
                    return False
                await asyncio.wait({task}, timeout=0.05)
            await task
            return True
        except Exception:
            if not task.done():
                task.cancel()
            raise
