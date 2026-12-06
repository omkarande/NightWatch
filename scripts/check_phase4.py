"""Check the Phase 4 API without a live model.

A scripted model reads one source file and submits a cited verdict. The stream
must include that tool call, its result, and the verdict. An approve call must
append one audit line and leave the incident snapshot untouched.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from nightwatch.agent.model import ModelTurn, ScriptedChat, ToolCall  # noqa: E402
from nightwatch.api.app import create_app  # noqa: E402

PATCH = {
    "path": "mintlane/idempotency.py",
    "new_content": "WINDOW_SECONDS = 86400\n",
}


def log_message() -> str:
    path = ROOT / "incidents" / "duplicate-charge" / "logs.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        message = str(json.loads(line).get("message", ""))
        if "window_seconds=24" in message:
            return message
    raise RuntimeError("duplicate-charge is missing the window log line")


def scripted_client() -> ScriptedChat:
    message = log_message()
    return ScriptedChat(
        [
            ModelTurn(
                None,
                [ToolCall("read-1", "read_source", {"path": "mintlane/idempotency.py"})],
            ),
            ModelTurn(
                None,
                [
                    ToolCall(
                        "cited-1",
                        "submit_verdict",
                        {
                            "summary": "The replay window is 24 seconds.",
                            "confidence": 0.86,
                            "citations": [message, "mintlane/idempotency.py:3"],
                            "edits": [PATCH],
                            "status": "proposed",
                        },
                    )
                ],
            ),
        ]
    )


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        kind = "message"
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                kind = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = line.split(":", 1)[1].strip()
        if data:
            events.append((kind, json.loads(data)))
    return events


def main() -> int:
    problems: list[str] = []
    snapshot = ROOT / "incidents" / "duplicate-charge" / "source" / "mintlane" / "idempotency.py"
    before = snapshot.read_bytes()
    with tempfile.TemporaryDirectory() as temp:
        audit_path = Path(temp) / "audit.jsonl"
        app = create_app(audit_path=audit_path, client_factory=scripted_client)
        client = TestClient(app)

        listed = client.get("/incidents", headers={"Origin": "http://localhost:5173"})
        if listed.status_code != 200:
            problems.append(f"GET /incidents returned {listed.status_code}")
        else:
            rows = listed.json()
            duplicate = next((row for row in rows if row["id"] == "duplicate-charge"), None)
            if duplicate is None:
                problems.append("incident list is missing duplicate-charge")
            elif duplicate["status"] != "open" or duplicate["title"] != "Duplicate Charge":
                problems.append(f"unexpected list row: {duplicate}")
            allow = listed.headers.get("access-control-allow-origin")
            if allow != "http://localhost:5173":
                problems.append(f"CORS origin was {allow}")

        missing = client.post("/incidents/does-not-exist/decision", json={"decision": "approve"})
        if missing.status_code != 404:
            problems.append(f"unknown incident returned {missing.status_code}")

        with client.stream("POST", "/incidents/duplicate-charge/investigate") as response:
            if response.status_code != 200:
                problems.append(f"investigate returned {response.status_code}")
            body = "".join(response.iter_text())
        events = parse_sse(body)
        kinds = [kind for kind, _payload in events]
        if "tool_call" not in kinds or "tool_result" not in kinds or "verdict" not in kinds:
            problems.append(f"stream events were {kinds}")
        verdict = next((payload for kind, payload in events if kind == "verdict"), None)
        if verdict is None or verdict.get("status") != "proposed" or not verdict.get("diff"):
            problems.append(f"verdict event was {verdict}")
        if snapshot.read_bytes() != before:
            problems.append("investigate changed the snapshot")

        approved = client.post(
            "/incidents/duplicate-charge/decision",
            json={"decision": "approve", "note": "tests passed in the sandbox"},
        )
        if approved.status_code != 200:
            problems.append(f"approve returned {approved.status_code}")
        audit = client.get("/audit")
        lines = audit.json() if audit.status_code == 200 else []
        if len(lines) != 1 or lines[0].get("decision") != "approve":
            problems.append(f"audit was {lines}")
        if not audit_path.is_file() or "approve" not in audit_path.read_text(encoding="utf-8"):
            problems.append("audit file was not written")
        again = client.get("/incidents").json()
        duplicate = next(row for row in again if row["id"] == "duplicate-charge")
        if duplicate["status"] != "approved":
            problems.append(f"status after approve was {duplicate['status']}")

        bad = client.post(
            "/incidents/duplicate-charge/decision",
            json={"decision": "ship"},
        )
        if bad.status_code != 422:
            problems.append(f"bad decision returned {bad.status_code}")
        if snapshot.read_bytes() != before:
            problems.append("decision changed the snapshot")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("phase 4 ok: incidents, the investigation stream, and the audit log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
