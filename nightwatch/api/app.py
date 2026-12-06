"""HTTP API for the incident list, the investigation stream, and the audit log."""

from __future__ import annotations

import json
import queue
import threading
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from nightwatch.agent.loop import investigate
from nightwatch.tools import propose_patch
from nightwatch.tools.files import ROOT, incident_dir, list_incident_ids

VITE_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
_AUDIT_LOCK = threading.Lock()


class DecisionIn(BaseModel):
    decision: str
    note: str = Field(default="", max_length=2000)


def default_audit_path() -> Path:
    return ROOT / "data" / "audit.jsonl"


def create_app(
    audit_path: Path | None = None,
    client_factory: Callable[[], object] | None = None,
    score_client_factory: Callable[[str], object] | None = None,
) -> FastAPI:
    """Build the API. Tests pass a temp audit file and a scripted model factory."""
    path = audit_path if audit_path is not None else default_audit_path()
    app = FastAPI(title="Nightwatch")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=VITE_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.state.audit_path = path
    app.state.client_factory = client_factory
    app.state.score_client_factory = score_client_factory

    @app.get("/incidents")
    def incidents() -> list[dict]:
        rows = read_audit(app.state.audit_path)
        return [
            {
                "id": incident_id,
                "title": incident_id.replace("-", " ").title(),
                "status": _status(rows, incident_id),
            }
            for incident_id in list_incident_ids()
        ]

    @app.post("/incidents/{incident_id}/investigate")
    def investigate_incident(incident_id: str) -> StreamingResponse:
        _require_incident(incident_id)
        return StreamingResponse(
            _stream(incident_id, app.state.client_factory),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    @app.post("/incidents/{incident_id}/decision")
    def decision(incident_id: str, body: DecisionIn) -> dict:
        _require_incident(incident_id)
        if body.decision not in {"approve", "reject"}:
            raise HTTPException(status_code=422, detail="decision must be approve or reject")
        record = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "incident_id": incident_id,
            "decision": body.decision,
            "note": body.note,
        }
        append_audit(app.state.audit_path, record)
        return record

    @app.get("/audit")
    def audit() -> list[dict]:
        return read_audit(app.state.audit_path)

    @app.get("/scorecard")
    def scorecard() -> dict:
        from eval.runner import LiveEvalDisabled, score_all

        try:
            return score_all(app.state.score_client_factory)
        except LiveEvalDisabled as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return app


def read_audit(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def append_audit(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _AUDIT_LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)


def _require_incident(incident_id: str) -> None:
    try:
        incident_dir(incident_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="unknown incident") from exc


def _status(rows: list[dict], incident_id: str) -> str:
    status = "open"
    for row in rows:
        if row.get("incident_id") != incident_id:
            continue
        if row.get("decision") == "approve":
            status = "approved"
        elif row.get("decision") == "reject":
            status = "rejected"
    return status


def _stream(
    incident_id: str,
    client_factory: Callable[[], object] | None,
) -> Iterator[str]:
    events: queue.Queue[tuple[str, dict] | None] = queue.Queue()

    def on_event(kind: str, payload: dict) -> None:
        if kind == "verdict":
            payload = _with_diff(incident_id, payload)
        events.put((kind, payload))

    def worker() -> None:
        try:
            client = client_factory() if client_factory is not None else None
            investigate(incident_id, client, on_event=on_event)
        except Exception as exc:  # noqa: BLE001 — the stream reports the failure
            events.put(("error", {"message": f"{exc.__class__.__name__}: {exc}"}))
        finally:
            events.put(None)

    threading.Thread(target=worker, daemon=True).start()
    while True:
        item = events.get()
        if item is None:
            break
        kind, payload = item
        yield f"event: {kind}\ndata: {json.dumps(payload)}\n\n"


def _with_diff(incident_id: str, payload: dict) -> dict:
    edits = payload.get("edits") or []
    diff = ""
    if edits:
        result = propose_patch(incident_id, edits)
        diff = result.output if result.ok else ""
    return {**payload, "diff": diff}


app = create_app()
