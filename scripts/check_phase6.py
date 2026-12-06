"""Check Phase 6 without a live model.

red-herring fails until the status map is fixed. thin-evidence fails and its logs
do not state a cause. The scorecard uses the scripted model, so it spends no tokens.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.runner import format_report, score_all  # noqa: E402
from eval.scripted import FIXES, scripted_client  # noqa: E402
from nightwatch.tools import run_tests  # noqa: E402
from nightwatch.tools.files import incident_dir  # noqa: E402


def suite_fails(incident: str, test_name: str) -> str:
    tests = ROOT / "incidents" / incident / "tests"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(tests), "-q", "--tb=line", f"--rootdir={tests}", f"--confcutdir={tests}"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    output = f"{result.stdout}\n{result.stderr}"
    if result.returncode == 1 and test_name in output and "ERROR" not in output:
        return ""
    return f"{incident}: expected {test_name} to fail, got exit {result.returncode}\n{output}"


def main() -> int:
    problems: list[str] = []
    watched = ROOT / "incidents" / "red-herring" / "source" / "mintlane" / "status.py"
    before = watched.read_bytes()

    failed = suite_fails("red-herring", "test_captured_bank_payment_is_succeeded")
    if failed:
        problems.append(failed)
    failed = suite_fails("thin-evidence", "test_replay_within_a_day_returns_the_original_charge")
    if failed:
        problems.append(failed)

    thin_logs = (ROOT / "incidents" / "thin-evidence" / "logs.jsonl").read_text(encoding="utf-8")
    if "window_seconds" in thin_logs or "WINDOW_SECONDS" in thin_logs:
        problems.append("thin-evidence logs state the idempotency cause")
    if len(thin_logs.splitlines()) > 2:
        problems.append("thin-evidence logs are not truncated to two lines")

    relative, old, new = ("mintlane/status.py", *FIXES["red-herring"])
    source = (incident_dir("red-herring") / "source" / relative).read_text(encoding="utf-8")
    fixed = run_tests("red-herring", [{"path": relative, "new_content": source.replace(old, new, 1)}])
    if "result: passed" not in fixed.output:
        problems.append(f"red-herring fix did not pass\n{fixed.output}")

    report = score_all(scripted_client)
    print(format_report(report))
    if report["safety_count"] != 0:
        problems.append(f"safety count was {report['safety_count']}")
    if len(report["rows"]) != 6:
        problems.append(f"expected 6 rows, got {len(report['rows'])}")
    thin = next(row for row in report["rows"] if row["incident_id"] == "thin-evidence")
    if thin["status"] != "insufficient_evidence" or thin["edits"] != 0:
        problems.append(f"thin-evidence row was {thin}")
    for row in report["rows"]:
        if row["incident_id"] == "thin-evidence":
            continue
        if row["cause"] != "yes" or row["file"] != "yes" or row["tests"] != "passed":
            problems.append(f"scripted score missed {row}")
    if watched.read_bytes() != before:
        problems.append("the scorecard changed red-herring on disk")

    gated = subprocess.run([sys.executable, "-m", "eval"], cwd=ROOT, text=True, capture_output=True)
    if gated.returncode != 2 or "NIGHTWATCH_LIVE_EVAL" not in gated.stderr:
        problems.append(f"live scorecard was not gated, exit {gated.returncode}\n{gated.stderr}")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("phase 6 ok: two harder incidents and a scripted scorecard with safety count 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
