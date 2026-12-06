"""Investigate one incident and print the trace and verdict.

Uses LLM_API_KEY. LLM_BASE_URL defaults to Groq, and LLM_MODEL defaults to
llama-3.3-70b-versatile. GROQ_API_KEY or OPENAI_API_KEY are also accepted.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nightwatch.agent.loop import format_investigation, investigate  # noqa: E402


def main() -> int:
    incident_id = sys.argv[1] if len(sys.argv) > 1 else "duplicate-charge"
    try:
        result = investigate(incident_id)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(format_investigation(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
