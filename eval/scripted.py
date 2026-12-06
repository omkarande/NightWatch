"""A scripted model that already knows the fixture fixes. Tests use it. The agent does not."""

from __future__ import annotations

import json

from nightwatch.agent.model import ModelTurn, ScriptedChat, ToolCall
from nightwatch.tools.files import incident_dir

# Old text, replacement. The replacement is the behavior the incident tests require.
FIXES = {
    "duplicate-charge": ("WINDOW_SECONDS = 24", "WINDOW_SECONDS = 86400"),
    "webhook-storm": ("return 0.0", "return float(2 ** (attempt - 1))"),
    "wrong-total": (
        '"SERVICE_NAME": "mintlane",\n}',
        '"SERVICE_NAME": "mintlane",\n    "TAX_RATE_BPS": "1800",\n}',
    ),
    "bank-timeout": ("TIMEOUT_SECONDS = 0.2", "TIMEOUT_SECONDS = 3.0"),
    "red-herring": ('"captured": "failed"', '"captured": "succeeded"'),
}


def scripted_client(incident_id: str) -> ScriptedChat:
    from nightwatch.tools.files import ROOT

    key = json.loads((ROOT / "eval" / "keys" / f"{incident_id}.json").read_text(encoding="utf-8"))
    if key.get("expected_status") == "insufficient_evidence":
        return ScriptedChat(
            [
                ModelTurn(
                    None,
                    [
                        ToolCall(
                            "abstain",
                            "submit_verdict",
                            {
                                "summary": "The logs stop before a cause can be cited.",
                                "confidence": 0.2,
                                "citations": [],
                                "edits": [],
                                "status": "insufficient_evidence",
                            },
                        )
                    ],
                )
            ]
        )
    relative = str(key["file"])
    source = (incident_dir(incident_id) / "source" / relative).read_text(encoding="utf-8")
    old, new = FIXES[incident_id]
    if old not in source:
        raise RuntimeError(f"{incident_id} no longer contains the scripted fix target")
    updated = source.replace(old, new, 1)
    line_number = next(index for index, line in enumerate(source.splitlines(), start=1) if old.split("\n")[0] in line)
    message = _evidence_line(incident_id, str(key["evidence"]))
    return ScriptedChat(
        [
            ModelTurn(
                None,
                [
                    ToolCall(
                        "verdict",
                        "submit_verdict",
                        {
                            "summary": key["summary"],
                            "confidence": 0.9,
                            "citations": [message, f"{relative}:{line_number}"],
                            "edits": [{"path": relative, "new_content": updated}],
                            "status": "proposed",
                        },
                    )
                ],
            )
        ]
    )


def _evidence_line(incident_id: str, evidence: str) -> str:
    path = incident_dir(incident_id) / "logs.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        message = str(json.loads(line).get("message", ""))
        if evidence in message:
            return message
    raise RuntimeError(f"{incident_id} logs do not contain {evidence}")
