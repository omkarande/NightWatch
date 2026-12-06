"""Model turns. The live client talks to any OpenAI-compatible chat API."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class ModelTurn:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


def load_dotenv() -> None:
    """Load KEY=VALUE pairs from .env without overriding real environment variables."""
    path = ROOT / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def api_key() -> str:
    load_dotenv()
    return (
        os.environ.get("LLM_API_KEY")
        or os.environ.get("GROQ_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    )


class ScriptedChat:
    """Returns prepared turns. Used to force the loop down a path without a model."""

    def __init__(self, turns: list[ModelTurn]) -> None:
        self._turns = turns
        self._index = 0

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        del messages, tools
        if self._index >= len(self._turns):
            return ModelTurn(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="scripted-stop",
                        name="submit_verdict",
                        arguments={
                            "summary": "No further evidence.",
                            "confidence": 0.2,
                            "citations": [],
                            "edits": [],
                            "status": "insufficient_evidence",
                        },
                    )
                ],
            )
        turn = self._turns[self._index]
        self._index += 1
        return turn


class OpenAIChat:
    def __init__(self) -> None:
        key = api_key()
        if not key:
            raise RuntimeError(
                "Set LLM_API_KEY. LLM_BASE_URL defaults to Groq and LLM_MODEL "
                f"defaults to {DEFAULT_MODEL}."
            )
        if os.environ.get("LLM_API_KEY") or os.environ.get("GROQ_API_KEY"):
            base_url = os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL)
            model = os.environ.get("LLM_MODEL", DEFAULT_MODEL)
        else:
            base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
            model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
        from openai import OpenAI

        self.model = model
        self._client = OpenAI(api_key=key, base_url=base_url, timeout=60)

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        response = self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=0.1,
            max_tokens=4096,
        )
        message = response.choices[0].message
        calls: list[ToolCall] = []
        for call in message.tool_calls or []:
            raw = call.function.arguments or "{}"
            try:
                arguments = json.loads(raw)
            except json.JSONDecodeError:
                arguments = {"__invalid_json__": raw}
            if not isinstance(arguments, dict):
                arguments = {"__invalid_json__": raw}
            calls.append(ToolCall(id=call.id, name=call.function.name, arguments=arguments))
        return ModelTurn(content=message.content, tool_calls=calls)
