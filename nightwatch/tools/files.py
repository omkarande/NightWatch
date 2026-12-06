"""Locate one incident and keep source reads inside its snapshot."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INCIDENTS = ROOT / "incidents"
_INCIDENT_ID = re.compile(r"[a-z0-9-]+")


def list_incident_ids() -> list[str]:
    """Incident folders that contain a source snapshot, in id order."""
    if not INCIDENTS.is_dir():
        return []
    found: list[str] = []
    for path in sorted(INCIDENTS.iterdir()):
        if not path.is_dir() or _INCIDENT_ID.fullmatch(path.name) is None:
            continue
        if (path / "source").is_dir():
            found.append(path.name)
    return found


def incident_dir(incident_id: str) -> Path:
    if not isinstance(incident_id, str) or _INCIDENT_ID.fullmatch(incident_id) is None:
        raise ValueError("unknown incident")
    folder = (INCIDENTS / incident_id).resolve()
    if not folder.is_relative_to(INCIDENTS.resolve()) or not folder.is_dir():
        raise ValueError("unknown incident")
    return folder


def source_root(incident_id: str) -> Path:
    root = (incident_dir(incident_id) / "source").resolve()
    if not root.is_dir():
        raise ValueError("incident has no source tree")
    return root


def resolve_source_file(incident_id: str, relative: str) -> Path:
    """Return a file inside the incident source tree, or raise ValueError."""
    if not isinstance(relative, str) or relative.strip() == "":
        raise ValueError("path is required")
    if Path(relative).is_absolute() or any(part == ".." for part in Path(relative).parts):
        raise ValueError("path is outside the incident source")
    root = source_root(incident_id)
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("path is outside the incident source")
    if not candidate.is_file():
        raise ValueError("file not found")
    return candidate


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"{path.name} is missing") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} is not valid json") from exc


def parse_edits(edits: object) -> list[tuple[str, str]]:
    if edits is None:
        return []
    if not isinstance(edits, list):
        raise ValueError("edits must be a list")
    parsed: list[tuple[str, str]] = []
    for item in edits:
        if not isinstance(item, dict):
            raise ValueError("each edit must include path and new_content")
        path = item.get("path")
        content = item.get("new_content")
        if not isinstance(path, str) or not isinstance(content, str):
            raise ValueError("each edit must include path and new_content")
        parsed.append((path, content))
    return parsed
