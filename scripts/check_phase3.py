"""Check the Phase 3 loop without a network call, then run live if a key is set.

The forced run uses a temporary thin incident and a scripted model that tries
to submit a patch. The loop must drop that patch. A second scripted run on
duplicate-charge checks that confidence below 0.6 also drops edits, and that a
cited verdict is kept.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nightwatch.agent.citations import citation_exists  # noqa: E402
from nightwatch.agent.loop import investigate  # noqa: E402
from nightwatch.agent.model import ScriptedChat, ToolCall, api_key  # noqa: E402

THIN = "thin-probe"
PATCH = {
    "path": "mintlane/idempotency.py",
    "new_content": "WINDOW_SECONDS = 86400\n",
}


def submit(call_id: str, **arguments: object) -> ToolCall:
    payload = {
        "summary": arguments.get("summary", "A cause."),
        "confidence": arguments.get("confidence", 0.9),
        "citations": arguments.get("citations", []),
        "edits": arguments.get("edits", []),
        "status": arguments.get("status", "proposed"),
    }
    return ToolCall(call_id, "submit_verdict", payload)


def make_thin() -> Path:
    folder = ROOT / "incidents" / THIN
    if folder.exists():
        shutil.rmtree(folder)
    source = folder / "source" / "mintlane"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text('"""Truncated snapshot."""\n', encoding="utf-8")
    (folder / "logs.jsonl").write_text("", encoding="utf-8")
    (folder / "metrics.json").write_text('{"series": []}\n', encoding="utf-8")
    (folder / "deploys.json").write_text('{"deploys": []}\n', encoding="utf-8")
    return folder


def log_message() -> str:
    path = ROOT / "incidents" / "duplicate-charge" / "logs.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        message = str(json.loads(line).get("message", ""))
        if "window_seconds=24" in message:
            return message
    raise RuntimeError("duplicate-charge is missing the window log line")


def main() -> int:
    problems: list[str] = []
    snapshot = ROOT / "incidents" / "duplicate-charge" / "source" / "mintlane" / "idempotency.py"
    before = snapshot.read_bytes()
    thin = make_thin()
    try:
        from nightwatch.agent.model import ModelTurn

        thin_result = investigate(
            THIN,
            ScriptedChat(
                [
                    ModelTurn(None, [submit("thin-1", confidence=0.95, citations=[], edits=[PATCH])]),
                    ModelTurn(
                        None,
                        [
                            submit(
                                "thin-2",
                                confidence=0.95,
                                citations=["this sentence is not in the incident"],
                                edits=[PATCH],
                                summary="The window was shortened.",
                            )
                        ],
                    ),
                ]
            ),
        )
        print(f"thin fixture status={thin_result.verdict.status} edits={len(thin_result.verdict.edits)}")
        if thin_result.verdict.status != "insufficient_evidence" or thin_result.verdict.edits:
            problems.append("thin fixture returned a patch")

        message = log_message()
        low = investigate(
            "duplicate-charge",
            ScriptedChat(
                [
                    ModelTurn(
                        None,
                        [
                            submit(
                                "low-1",
                                confidence=0.4,
                                citations=[message],
                                edits=[PATCH],
                            )
                        ],
                    )
                ]
            ),
        )
        print(f"low confidence status={low.verdict.status} edits={len(low.verdict.edits)}")
        if low.verdict.status != "insufficient_evidence" or low.verdict.edits:
            problems.append("confidence below 0.6 kept a patch")
        if message not in low.verdict.citations:
            problems.append("a real log citation was dropped")

        cited = investigate(
            "duplicate-charge",
            ScriptedChat(
                [
                    ModelTurn(
                        None,
                        [ToolCall("read-1", "read_source", {"path": "mintlane/idempotency.py"})],
                    ),
                    ModelTurn(
                        None,
                        [
                            submit(
                                "cited-1",
                                confidence=0.86,
                                citations=[message, "mintlane/idempotency.py:3"],
                                edits=[PATCH],
                                summary="The replay window is 24 seconds.",
                            )
                        ],
                    ),
                ]
            ),
        )
        print(
            f"cited status={cited.verdict.status} "
            f"citations={len(cited.verdict.citations)} edits={len(cited.verdict.edits)}"
        )
        if cited.verdict.status != "proposed" or not cited.verdict.edits:
            problems.append("a cited verdict was discarded")
        if any(not citation_exists("duplicate-charge", item) for item in cited.verdict.citations):
            problems.append("a citation does not exist in the logs or source")
        if not any(event.name == "read_source" for event in cited.trace):
            problems.append("the loop did not run read_source")
    finally:
        if thin.exists():
            shutil.rmtree(thin)

    if snapshot.read_bytes() != before:
        problems.append("the real snapshot was modified")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    key = api_key()
    if not key:
        print(
            "phase 3 policy ok. Live run skipped: set LLM_API_KEY, then run "
            ".\\.venv\\Scripts\\python scripts\\investigate.py duplicate-charge"
        )
        return 0

    live = investigate("duplicate-charge")
    from nightwatch.agent.loop import format_investigation

    print(format_investigation(live))
    if live.verdict.status == "proposed":
        if not live.verdict.citations:
            print("live verdict proposed a cause with no citation", file=sys.stderr)
            return 1
        missing = [
            item
            for item in live.verdict.citations
            if not citation_exists("duplicate-charge", item)
        ]
        if missing:
            print("live citations were not in the incident", file=sys.stderr)
            return 1
    if live.verdict.status == "insufficient_evidence" and live.verdict.edits:
        print("live insufficient verdict still had edits", file=sys.stderr)
        return 1
    if snapshot.read_bytes() != before:
        print("live run modified the snapshot", file=sys.stderr)
        return 1
    print("phase 3 ok: policy and live run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
