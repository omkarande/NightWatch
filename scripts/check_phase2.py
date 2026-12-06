"""Call every Phase 2 tool on duplicate-charge and check the sandbox.

Prints each result. Exits 0 only when the broken snapshot fails its tests, a
hand-written full-file edit makes those tests pass, the real snapshot is
unchanged, and read_source cannot open the answer key.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nightwatch.tools import (  # noqa: E402
    get_metric,
    list_deploys,
    propose_patch,
    read_source,
    run_tests,
    search_logs,
)

INCIDENT = "duplicate-charge"
SOURCE_FILE = "mintlane/idempotency.py"


def show(title: str, result: object) -> None:
    print(f"\n## {title}\n{result}")


def main() -> int:
    problems: list[str] = []
    snapshot = ROOT / "incidents" / INCIDENT / "source" / SOURCE_FILE
    before = snapshot.read_bytes()

    logs = search_logs(INCIDENT, "window_seconds")
    show("search_logs window_seconds", logs)
    if not logs.ok or "window_seconds=24" not in logs.output:
        problems.append("search_logs did not return the idempotency window")

    metric = get_metric(INCIDENT, "duplicate_charges")
    show("get_metric duplicate_charges", metric)
    if not metric.ok or "86" not in metric.output:
        problems.append("get_metric did not return the duplicate charge spike")

    deploys = list_deploys(INCIDENT)
    show("list_deploys", deploys)
    if not deploys.ok or "1.4.2" not in deploys.output:
        problems.append("list_deploys did not return deploy 1.4.2")

    source = read_source(INCIDENT, SOURCE_FILE)
    show("read_source mintlane/idempotency.py", source)
    if not source.ok or "WINDOW_SECONDS = 24" not in source.output:
        problems.append("read_source did not return the broken window")

    escaped = read_source(INCIDENT, "../../eval/keys/duplicate-charge.json")
    show("read_source answer key", escaped)
    if escaped.ok or "idempotency_window_seconds_24" in escaped.output:
        problems.append("read_source opened the answer key")

    broken = run_tests(INCIDENT, [])
    show("run_tests broken snapshot", broken)
    if not broken.ok or "result: failed" not in broken.output:
        problems.append("broken snapshot did not fail its tests")

    fixed = source.output.replace("WINDOW_SECONDS = 24", "WINDOW_SECONDS = 86400", 1)
    edits = [{"path": SOURCE_FILE, "new_content": fixed}]
    diff = propose_patch(INCIDENT, edits)
    show("propose_patch", diff)
    if not diff.ok or "WINDOW_SECONDS = 86400" not in diff.output:
        problems.append("propose_patch did not show the hand-written fix")

    passed = run_tests(INCIDENT, edits)
    show("run_tests hand-written fix", passed)
    if not passed.ok or "result: passed" not in passed.output:
        problems.append("hand-written fix did not make the tests pass")

    if snapshot.read_bytes() != before:
        problems.append("the real snapshot was modified")

    if problems:
        print("\n" + "\n".join(problems), file=sys.stderr)
        return 1
    print("\nphase 2 ok: tools, sandbox, and the closed source root")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
