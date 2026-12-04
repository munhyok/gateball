"""6-turn 대화 메모리 및 유휴 시간 롤백 관리자."""

from __future__ import annotations

import threading
import time
from typing import Dict, List


class ConversationManager:
    """최근 max_turns 쌍을 유지하고 idle_timeout_sec 경과 시 문맥을 초기화합니다."""

    def __init__(self, max_turns: int = 6, idle_timeout_sec: float = 10.0) -> None:
        self.max_turns = max_turns
        self.idle_timeout_sec = idle_timeout_sec
        self._history: List[Dict[str, str]] = []
        self._last_interaction_ts: float = 0.0
        self._lock = threading.Lock()

    def _prune_if_expired_locked(self) -> bool:
        if (
            self.idle_timeout_sec > 0
            and self._history
            and (time.monotonic() - self._last_interaction_ts) > self.idle_timeout_sec
        ):
            self._history.clear()
            return True
        return False

    def get_messages(self) -> List[Dict[str, str]]:
        """만료 여부를 확인한 뒤 현재 대화 히스토리를 반환합니다."""
        with self._lock:
            self._prune_if_expired_locked()
            return [dict(msg) for msg in self._history]

    def append_turn(self, user_text: str, assistant_text: str) -> None:
        """사용자-어시스턴트 1턴을 추가하고 max_turns 이내로 유지합니다."""
        with self._lock:
            self._prune_if_expired_locked()
            self._history.append({"role": "user", "content": user_text})
            self._history.append({"role": "assistant", "content": assistant_text})
            max_messages = self.max_turns * 2
            if len(self._history) > max_messages:
                self._history = self._history[-max_messages:]
            self._last_interaction_ts = time.monotonic()

    def touch(self) -> None:
        """TTS 발화 완료 등 직전 상호작용 시각을 현재 시각으로 연장합니다."""
        with self._lock:
            if self._history:
                self._last_interaction_ts = time.monotonic()

    def reset(self) -> None:
        """대화 메모리를 즉시 초기화합니다."""
        with self._lock:
            self._history.clear()
            self._last_interaction_ts = 0.0
