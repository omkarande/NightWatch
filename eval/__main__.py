"""Run the scorecard. A live run stays off unless NIGHTWATCH_LIVE_EVAL=1."""

from __future__ import annotations

import sys

from eval.runner import LiveEvalDisabled, format_report, score_all


def main() -> int:
    try:
        report = score_all()
    except LiveEvalDisabled as exc:
        print(exc, file=sys.stderr)
        return 2
    print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
