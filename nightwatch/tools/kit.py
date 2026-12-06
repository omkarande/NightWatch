"""Allowlisted investigation tools. None of them raise to the caller."""

from __future__ import annotations

import difflib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from nightwatch.tools.files import (
    incident_dir,
    parse_edits,
    read_json,
    resolve_source_file,
)
from nightwatch.tools.result import ToolResult

_PYTEST_TIMEOUT_SECONDS = 20


def _guard(func: Callable[..., ToolResult]) -> Callable[..., ToolResult]:
    def wrapper(*args: object, **kwargs: object) -> ToolResult:
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 — tool boundary stays closed
            return ToolResult(False, f"{exc.__class__.__name__}: {exc}")

    return wrapper


@_guard
def search_logs(incident_id: str, query: str) -> ToolResult:
    if not isinstance(query, str) or query.strip() == "":
        raise ValueError("query is required")
    path = incident_dir(incident_id) / "logs.jsonl"
    if not path.is_file():
        raise ValueError("logs.jsonl is missing")
    needle = query.casefold()
    matched = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if needle in line.casefold()
    ]
    if not matched:
        return ToolResult(True, "no log lines matched")
    shown = matched[:30]
    body = "\n".join(shown)
    if len(matched) > len(shown):
        body += f"\n... {len(matched) - len(shown)} more lines"
    return ToolResult(True, body)


@_guard
def get_metric(incident_id: str, name: str) -> ToolResult:
    if not isinstance(name, str) or name.strip() == "":
        raise ValueError("metric name is required")
    payload = read_json(incident_dir(incident_id) / "metrics.json")
    series = payload.get("series", []) if isinstance(payload, dict) else []
    chosen = next(
        (item for item in series if isinstance(item, dict) and item.get("name") == name),
        None,
    )
    if chosen is None:
        raise ValueError(f"unknown metric: {name}")
    lines = [name]
    for point in chosen.get("points", []):
        if isinstance(point, dict):
            lines.append(f"{point.get('ts')} {point.get('value')}")
    return ToolResult(True, "\n".join(lines))


@_guard
def list_deploys(incident_id: str) -> ToolResult:
    payload = read_json(incident_dir(incident_id) / "deploys.json")
    deploys = payload.get("deploys", []) if isinstance(payload, dict) else []
    if not deploys:
        return ToolResult(True, "no deploys")
    lines: list[str] = []
    for deploy in deploys:
        if not isinstance(deploy, dict):
            continue
        lines.append(
            f"{deploy.get('version')} {deploy.get('at')} {deploy.get('summary')}"
        )
        for filename in deploy.get("files", []):
            lines.append(f"  {filename}")
    return ToolResult(True, "\n".join(lines))


@_guard
def read_source(incident_id: str, path: str) -> ToolResult:
    file_path = resolve_source_file(incident_id, path)
    return ToolResult(True, file_path.read_text(encoding="utf-8"))


@_guard
def propose_patch(incident_id: str, edits: list[dict] | None = None) -> ToolResult:
    parsed = parse_edits(edits)
    if not parsed:
        return ToolResult(True, "no changes")
    chunks: list[str] = []
    for relative, new_content in parsed:
        file_path = resolve_source_file(incident_id, relative)
        old = file_path.read_text(encoding="utf-8")
        diff = "".join(
            difflib.unified_diff(
                old.splitlines(keepends=True),
                new_content.splitlines(keepends=True),
                fromfile=f"a/{relative}",
                tofile=f"b/{relative}",
            )
        )
        chunks.append(diff if diff else f"{relative}: no changes")
    return ToolResult(True, "\n".join(chunks))


def _apply_edits(copy_source: Path, incident_id: str, edits: list[tuple[str, str]]) -> None:
    """Validate each path against the real source root, then write into the copy."""
    for relative, new_content in edits:
        resolve_source_file(incident_id, relative)
        destination = (copy_source / relative).resolve()
        if not destination.is_relative_to(copy_source.resolve()):
            raise ValueError("path is outside the incident source")
        destination.write_text(new_content, encoding="utf-8", newline="\n")


@_guard
def run_tests(incident_id: str, edits: list[dict] | None = None) -> ToolResult:
    parsed = parse_edits(edits)
    folder = incident_dir(incident_id)
    with tempfile.TemporaryDirectory(prefix="nightwatch-") as temp_name:
        copy = Path(temp_name) / incident_id
        shutil.copytree(
            folder,
            copy,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        )
        _apply_edits(copy / "source", incident_id, parsed)
        tests = copy / "tests"
        try:
            completed = subprocess.run(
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
                cwd=copy,
                text=True,
                capture_output=True,
                timeout=_PYTEST_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(False, "pytest timed out")
        output = f"{completed.stdout}{completed.stderr}".strip()
        if completed.returncode == 0:
            return ToolResult(True, f"{output}\nresult: passed")
        if completed.returncode == 1:
            return ToolResult(True, f"{output}\nresult: failed")
        return ToolResult(False, f"{output}\npytest exited {completed.returncode}")
