"""GPT-4o + Tool Calling 기반 ROKEY 음성 캐스터/비서 코어."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from gateball_agent.conversation import ConversationManager
from gateball_agent.tools import GateballToolRegistry


SYSTEM_PROMPT = (
    "당신은 두산 M0609 협동로봇 미니 게이트볼 게임의 공식 AI 심판이자 캐스터 '로키(ROKEY)'입니다. "
    "항상 한국어로 친절하고 생동감 있게 2~3문장 이내로 답변하세요. "
    "점수, 턴 기록, 공 위치, 로봇 F/T 충격량 등 사실 정보는 반드시 제공된 Tool을 호출해 확인한 값만 말하고 추측하지 마세요."
)


def _load_openai_key() -> str:
    env_key = os.getenv("OPENAI_API_KEY", "").strip()
    if env_key:
        return env_key

    # workspace/.env 탐색
    for parent in Path(__file__).resolve().parents:
        candidate = parent / ".env"
        if candidate.is_file():
            try:
                from dotenv import load_dotenv

                load_dotenv(candidate, override=False)
                break
            except ImportError:
                with candidate.open("r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("OPENAI_API_KEY="):
                            val = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if val:
                                os.environ.setdefault("OPENAI_API_KEY", val)
                            break
                break
    return os.getenv("OPENAI_API_KEY", "").strip()


class RokeyAgent:
    """ROS 2 노드에서 호출되는 LLM + MongoDB Tool 오케스트레이터."""

    def __init__(
        self,
        model: str = "gpt-4o",
        max_turns: int = 6,
        idle_timeout_sec: float = 10.0,
        tools: Optional[GateballToolRegistry] = None,
    ) -> None:
        self.model = model
        self.conversation = ConversationManager(
            max_turns=max_turns,
            idle_timeout_sec=idle_timeout_sec,
        )
        self.tools = tools or GateballToolRegistry()
        self.api_key = _load_openai_key()
        self._client = None

        if self.api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=self.api_key)
            except Exception as exc:
                print(f"[RokeyAgent] OpenAI 클라이언트 초기화 실패: {exc}")

    def ask(self, user_text: str, game_id: str = "") -> str:
        """사용자 질문에 대해 Tool Calling을 거쳐 한국어 응답을 생성합니다."""
        clean_text = (user_text or "").strip()
        if not clean_text:
            return "질문 내용을 말씀해 주세요."

        if self._client is None:
            reply = self._fallback_reply(clean_text, game_id or None)
            self.conversation.append_turn(clean_text, reply)
            return reply

        messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        if game_id:
            messages.append(
                {
                    "role": "system",
                    "content": f"현재 활성 game_id는 '{game_id}'입니다. Tool 호출 시 참고하세요.",
                }
            )
        messages.extend(self.conversation.get_messages())
        messages.append({"role": "user", "content": clean_text})

        tool_schemas = self.tools.get_openai_schemas()

        for _ in range(5):
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tool_schemas,
                tool_choice="auto",
                temperature=0.4,
            )
            msg = completion.choices[0].message
            if not msg.tool_calls:
                reply = (msg.content or "").strip() or "요청을 처리했습니다."
                self.conversation.append_turn(clean_text, reply)
                return reply

            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                }
            )

            for tc in msg.tool_calls:
                tool_result = self.tools.dispatch(tc.function.name, tc.function.arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_result,
                    }
                )

        reply = "경기 데이터를 확인하는 데 시간이 오래 걸렸습니다. 다시 질문해 주세요."
        self.conversation.append_turn(clean_text, reply)
        return reply

    def _fallback_reply(self, user_text: str, game_id: Optional[str]) -> str:
        """OPENAI_API_KEY가 없을 때도 MongoDB 실데이터로 기본 응답을 제공합니다."""
        lowered = user_text.lower()
        if any(k in lowered for k in ("점수", "스코어", "상태", "누가", "몇 대", "몇대")):
            data = json.loads(self.tools.get_current_game_status(game_id))
            if "error" in data:
                return f"[로컬 응답] {data['error']}"
            players = ", ".join(
                f"{p.get('name')}({p.get('team')}): {p.get('current_score')}점 / {p.get('gate_progress')}번 게이트 목표"
                for p in data.get("players", [])
            )
            return f"[로컬 응답] 경기 {data.get('game_id')} ({data.get('status')}): {players}"

        if any(k in lowered for k in ("충격", "힘", "토크", "로봇", "정타")):
            stats = json.loads(self.tools.get_robot_impact_stats(game_id))
            if "error" in stats:
                return f"[로컬 응답] {stats['error']}"
            return (
                f"[로컬 응답] 총 타격 {stats['total_strikes']}회 중 정타 {stats['confirmed_hits']}회, "
                f"최대 충격력 {stats['max_peak_force_n']}N 입니다."
            )

        if any(k in lowered for k in ("규칙", "룰", "스파크")):
            rule = json.loads(self.tools.get_gateball_rules("spark" if "스파크" in lowered else "general"))
            return f"[로컬 응답] {rule['rule']}"

        return (
            "[로컬 응답] OPENAI_API_KEY가 설정되지 않아 기본 DB 조회 모드로 동작 중입니다. "
            "점수, 로봇 충격량, 규칙에 대해 물어보시면 바로 확인해 드립니다."
        )
