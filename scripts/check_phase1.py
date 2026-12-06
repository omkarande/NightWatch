"""Run the Phase 1 incident suites.

Each suite encodes the behavior Mintlane should have had. The snapshot is the
broken production code, so a correct Phase 1 tree fails every suite with an
assertion, and does not error while collecting tests.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INCIDENTS = (
    ("duplicate-charge", "test_replay_within_a_day_returns_the_original_charge"),
    ("webhook-storm", "test_backoff_keeps_retries_inside_the_pool"),
    ("wrong-total", "test_tax_is_applied_to_the_total"),
    ("bank-timeout", "test_capture_accepts_normal_bank_latency"),
)


def clear_bytecode(incident: str) -> None:
    """Drop cached bytecode so a same-size edit cannot hide the broken source."""
    folder = ROOT / "incidents" / incident
    for cache in folder.rglob("__pycache__"):
        shutil.rmtree(cache)


def run_suite(incident: str) -> subprocess.CompletedProcess[str]:
    clear_bytecode(incident)
    tests = ROOT / "incidents" / incident / "tests"
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(tests),
            "-q",
            "--tb=line",
            f"--rootdir={tests}",
            f"--confcutdir={tests}",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def main() -> int:
    problems: list[str] = []
    for incident, test_name in INCIDENTS:
        result = run_suite(incident)
        output = f"{result.stdout}\n{result.stderr}"
        if result.returncode == 0:
            problems.append(f"{incident}: tests passed; the snapshot is not broken")
            continue
        if result.returncode != 1 or "ERROR" in output or test_name not in output:
            problems.append(
                f"{incident}: expected assertion failure in {test_name}, "
                f"got exit {result.returncode}\n{output}"
            )
            continue
        print(f"{incident}: failing as expected ({test_name})")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("phase 1 ok: four broken snapshots fail their behavior tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
