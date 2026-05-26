from __future__ import annotations

import re
from pathlib import Path


STATUS_FIELD_RE = re.compile(r"^-\s*(?P<field>[A-Za-z][A-Za-z ]+):\s*`?(?P<value>[^`]+?)`?\s*$", re.M)


def parse_literature_status(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for match in STATUS_FIELD_RE.finditer(text):
        field = match.group("field").strip().lower()
        value = match.group("value").strip().lower()
        fields[field] = value
    return fields


def review_status(text: str) -> str:
    fields = parse_literature_status(text)
    value = fields.get("review status")
    if value:
        return value
    return "unknown"


def agent_context_status(text: str) -> str:
    fields = parse_literature_status(text)
    value = fields.get("agent context status")
    if value:
        return value
    return "unknown"


def canonical_review_path(task_root: Path) -> Path:
    for name in ["reviewed_memo_v2.md", "memo_for_review.md", "literature_review_brief.md"]:
        path = task_root / name
        if path.is_file() and path.stat().st_size > 0:
            return path
    return task_root / "memo_for_review.md"
