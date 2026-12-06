"""A citation counts only when it appears in this incident's logs or source."""

from __future__ import annotations

import json
import re

from nightwatch.tools.files import incident_dir, resolve_source_file

_FILE_LINE = re.compile(r"^(.+):(\d+)$")
_MIN_LOG_CITATION = 8


def citation_exists(incident_id: str, citation: str) -> bool:
    text = citation.strip()
    if not text:
        return False
    if _matches_log(incident_id, text):
        return True
    return _matches_source_line(incident_id, text)


def valid_citations(incident_id: str, citations: list[str]) -> list[str]:
    kept: list[str] = []
    for citation in citations:
        if isinstance(citation, str) and citation_exists(incident_id, citation):
            cleaned = citation.strip()
            if cleaned not in kept:
                kept.append(cleaned)
    return kept


def _matches_log(incident_id: str, text: str) -> bool:
    if len(text) < _MIN_LOG_CITATION:
        return False
    path = incident_dir(incident_id) / "logs.jsonl"
    if not path.is_file():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        if text in line:
            return True
        try:
            message = str(json.loads(line).get("message", ""))
        except json.JSONDecodeError:
            continue
        if text in message:
            return True
    return False


def _matches_source_line(incident_id: str, text: str) -> bool:
    matched = _FILE_LINE.fullmatch(text.replace("\\", "/"))
    if matched is None:
        return False
    relative, line_number = matched.group(1), int(matched.group(2))
    try:
        file_path = resolve_source_file(incident_id, relative)
    except ValueError:
        return False
    lines = file_path.read_text(encoding="utf-8").splitlines()
    return 1 <= line_number <= len(lines)
