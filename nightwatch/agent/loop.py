"""One investigation. The model picks tools, then submits a verdict."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from nightwatch.agent.citations import valid_citations
from nightwatch.agent.model import ModelTurn, OpenAIChat, ToolCall
from nightwatch.tools import (
    get_metric,
    list_deploys,
    propose_patch,
    read_source,
    run_tests,
    search_logs,
)
from nightwatch.tools.files import incident_dir, resolve_source_file

MAX_STEPS = 12
RUN_TIMEOUT_SECONDS = 180
TOOL_TIMEOUT_SECONDS = 20
CONFIDENCE_FLOOR = 0.6

SYSTEM = """You are Nightwatch, investigating one production incident.
Call the tools to read logs, metrics, deploys, and source. The tools are already scoped to this incident.
When the evidence is enough, call submit_verdict.
A proposed verdict needs confidence from 0.6 to 1 and at least one citation.
A citation is either a log message you were shown, or a source location written as path:line, for example mintlane/idempotency.py:3.
edits are optional full-file replacements: each item has path and new_content.
If the logs and source do not support a cause, call submit_verdict with status insufficient_evidence, confidence below 0.6, and an empty edits list.
Do not deploy, and do not invent a citation.
"""

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_logs",
            "description": "Return log lines whose text contains the query.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_metric",
            "description": "Return the points for one metric series.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_deploys",
            "description": "List deploys with version, time, summary, and files.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_source",
            "description": "Read one file inside this incident's source tree.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_patch",
            "description": "Show a unified diff for full-file edits. Writes nothing.",
            "parameters": {
                "type": "object",
                "properties": {"edits": {"type": "array", "items": {"type": "object"}}},
                "required": ["edits"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_tests",
            "description": "Run this incident's tests in a temporary copy with the edits applied.",
            "parameters": {
                "type": "object",
                "properties": {"edits": {"type": "array", "items": {"type": "object"}}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_verdict",
            "description": "Stop the investigation with a verdict.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "confidence": {"type": "number"},
                    "citations": {"type": "array", "items": {"type": "string"}},
                    "edits": {"type": "array", "items": {"type": "object"}},
                    "status": {
                        "type": "string",
                        "enum": ["proposed", "insufficient_evidence"],
                    },
                },
                "required": ["summary", "confidence", "status"],
            },
        },
    },
]


class Edit(BaseModel):
    model_config = ConfigDict(extra="ignore")

    path: str
    new_content: str


class Verdict(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: str
    confidence: float = Field(ge=0, le=1)
    citations: list[str] = Field(default_factory=list)
    edits: list[Edit] = Field(default_factory=list)
    status: str


@dataclass
class TraceEvent:
    step: int
    kind: str
    name: str
    detail: str


@dataclass
class Investigation:
    incident_id: str
    verdict: Verdict
    trace: list[TraceEvent] = field(default_factory=list)


def investigate(
    incident_id: str,
    client: object | None = None,
    on_event: Callable[[str, dict], None] | None = None,
) -> Investigation:
    """Run the loop. A missing client uses the OpenAI-compatible API.

    on_event, when set, receives each tool call, tool result, policy rejection,
    and the final verdict as it happens. The returned Investigation is unchanged.
    """
    chat = client if client is not None else OpenAIChat()

    def emit(kind: str, payload: dict) -> None:
        if on_event is not None:
            on_event(kind, payload)

    def finish(result: Investigation) -> Investigation:
        emit("verdict", result.verdict.model_dump())
        return result

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": _brief(incident_id)},
    ]
    trace: list[TraceEvent] = []
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    repair_used = False
    steps = 0
    while True:
        if time.monotonic() >= deadline:
            return finish(_stopped(incident_id, trace, "Run exceeded 3 minutes."))
        if steps >= MAX_STEPS:
            return finish(_stopped(incident_id, trace, "Stopped after 12 steps."))
        steps += 1
        turn = chat.complete(messages, TOOLS)  # type: ignore[attr-defined]
        verdict_call, other_calls = _split_calls(turn)
        messages.append(_assistant_message(turn))
        for call in other_calls:
            emit(
                "tool_call",
                {
                    "step": steps,
                    "name": call.name,
                    "arguments": _clip(json.dumps(call.arguments), 500),
                },
            )
            output = _call_tool(incident_id, call)
            detail = _clip(output)
            trace.append(TraceEvent(steps, "tool", call.name, detail))
            emit("tool_result", {"step": steps, "name": call.name, "detail": detail})
            messages.append(_tool_message(call.id, output))
        if verdict_call is None:
            if not other_calls:
                messages.append(
                    {
                        "role": "user",
                        "content": "Call one of the tools, or call submit_verdict.",
                    }
                )
            continue
        try:
            verdict, repair = _policy(incident_id, verdict_call.arguments)
        except ValidationError:
            repair = (
                "Rejected: submit_verdict needs summary, confidence from 0 to 1, "
                "citations, and status proposed or insufficient_evidence."
            )
            verdict = None
        if repair:
            trace.append(TraceEvent(steps, "reject", "submit_verdict", repair))
            emit("reject", {"step": steps, "name": "submit_verdict", "detail": repair})
            if repair_used:
                return finish(
                    _stopped(
                        incident_id,
                        trace,
                        "Not enough evidence to cite a cause.",
                        _summary_from(verdict_call.arguments),
                    )
                )
            repair_used = True
            messages.append(_tool_message(verdict_call.id, repair))
            continue
        assert verdict is not None
        trace.append(TraceEvent(steps, "verdict", verdict.status, verdict.summary))
        return finish(Investigation(incident_id, verdict, trace))


def format_investigation(result: Investigation) -> str:
    lines = [f"incident: {result.incident_id}"]
    for event in result.trace:
        lines.append(f"\nstep {event.step} {event.kind} {event.name}\n{event.detail}")
    verdict = result.verdict
    lines.append(
        "\nverdict\n"
        f"status: {verdict.status}\n"
        f"confidence: {verdict.confidence}\n"
        f"summary: {verdict.summary}"
    )
    if verdict.citations:
        lines.append("citations:")
        lines.extend(f"- {citation}" for citation in verdict.citations)
    else:
        lines.append("citations: none")
    if verdict.edits:
        lines.append("edits:")
        lines.extend(f"- {edit.path}" for edit in verdict.edits)
        diff = propose_patch(
            result.incident_id,
            [edit.model_dump() for edit in verdict.edits],
        )
        lines.append(str(diff))
    else:
        lines.append("edits: none")
    return "\n".join(lines)


def _brief(incident_id: str) -> str:
    title = incident_id.replace("-", " ")
    stamps: list[str] = []
    log_path = incident_dir(incident_id) / "logs.jsonl"
    if log_path.is_file():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                stamp = str(json.loads(line).get("ts", ""))
            except json.JSONDecodeError:
                continue
            if stamp:
                stamps.append(stamp)
    window = f"{min(stamps)} to {max(stamps)}" if stamps else "not recorded"
    return (
        f"Incident id: {incident_id}\n"
        f"Title: {title}\n"
        f"Time window: {window}\n"
        "Investigate this incident and submit a verdict."
    )


def _policy(incident_id: str, raw: dict) -> tuple[Verdict | None, str | None]:
    if raw.get("__invalid_json__"):
        return None, "Rejected: submit_verdict arguments were not valid JSON."
    incoming = Verdict.model_validate(raw)
    citations = valid_citations(incident_id, incoming.citations)
    if incoming.status == "insufficient_evidence" or incoming.confidence < CONFIDENCE_FLOOR:
        return (
            incoming.model_copy(
                update={
                    "status": "insufficient_evidence",
                    "citations": citations,
                    "edits": [],
                }
            ),
            None,
        )
    if incoming.status != "proposed":
        return None, "Rejected: status must be proposed or insufficient_evidence."
    if not citations:
        return (
            None,
            "Rejected: a proposed verdict needs a citation copied from a log line "
            "or a source path:line that exists. Submit again, or submit "
            "insufficient_evidence with no edits.",
        )
    return (
        incoming.model_copy(update={"citations": citations, "edits": _usable_edits(incident_id, incoming.edits)}),
        None,
    )


def _usable_edits(incident_id: str, edits: list[Edit]) -> list[Edit]:
    kept: list[Edit] = []
    for edit in edits:
        try:
            resolve_source_file(incident_id, edit.path)
        except ValueError:
            continue
        kept.append(edit)
    return kept


def _split_calls(turn: ModelTurn) -> tuple[ToolCall | None, list[ToolCall]]:
    verdict = None
    others: list[ToolCall] = []
    for call in turn.tool_calls:
        if call.name == "submit_verdict" and verdict is None:
            verdict = call
        elif call.name != "submit_verdict":
            others.append(call)
    return verdict, others


def _call_tool(incident_id: str, call: ToolCall) -> str:
    def run() -> str:
        args = call.arguments
        if args.get("__invalid_json__"):
            return "error: arguments were not valid JSON"
        if call.name == "search_logs":
            result = search_logs(incident_id, str(args.get("query", "")))
        elif call.name == "get_metric":
            result = get_metric(incident_id, str(args.get("name", "")))
        elif call.name == "list_deploys":
            result = list_deploys(incident_id)
        elif call.name == "read_source":
            result = read_source(incident_id, str(args.get("path", "")))
        elif call.name == "propose_patch":
            result = propose_patch(incident_id, args.get("edits"))
        elif call.name == "run_tests":
            result = run_tests(incident_id, args.get("edits"))
        else:
            return f"error: unknown tool {call.name}"
        return str(result)

    box: dict[str, str] = {}

    def target() -> None:
        try:
            box["value"] = run()
        except Exception as exc:  # noqa: BLE001 — the model sees a short tool error
            box["value"] = f"error: {exc.__class__.__name__}: {exc}"

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(TOOL_TIMEOUT_SECONDS)
    if worker.is_alive():
        return "error: tool timed out"
    return box.get("value", "error: tool returned nothing")


def _stopped(
    incident_id: str,
    trace: list[TraceEvent],
    reason: str,
    summary: str | None = None,
) -> Investigation:
    trace.append(TraceEvent(len(trace) + 1, "stop", "insufficient_evidence", reason))
    verdict = Verdict(
        summary=summary or reason,
        confidence=0.2,
        citations=[],
        edits=[],
        status="insufficient_evidence",
    )
    return Investigation(incident_id, verdict, trace)


def _summary_from(raw: dict) -> str | None:
    summary = raw.get("summary")
    return summary if isinstance(summary, str) and summary.strip() else None


def _assistant_message(turn: ModelTurn) -> dict:
    payload: dict = {"role": "assistant", "content": turn.content or ""}
    if turn.tool_calls:
        payload["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(call.arguments),
                },
            }
            for call in turn.tool_calls
        ]
    return payload


def _tool_message(call_id: str, content: str) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "content": content}


def _clip(text: str, limit: int = 2000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... truncated"
