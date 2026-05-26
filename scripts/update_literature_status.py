#!/usr/bin/env python3

from __future__ import annotations

import argparse
from pathlib import Path

from literature_status_utils import agent_context_status, review_status


VALID_VALUES = {
    "status": {"not_started", "search_in_progress", "triage_in_progress", "brief_ready", "ready"},
    "review_status": {"unreviewed", "in_review", "reviewed"},
    "agent_context_freshness": {"stale", "fresh", "blocked_draft"},
    "agent_context_status": {"missing", "blocked_draft", "ready"},
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def replace_field(text: str, field: str, value: str) -> str:
    replacement = f"- {field}: `{value}`"
    lines = text.splitlines()
    pattern = f"- {field}:"
    for index, line in enumerate(lines):
        if line.strip().lower().startswith(pattern.lower()):
            lines[index] = replacement
            return "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    if not text.endswith("\n"):
        text += "\n"
    return text + replacement + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Update the literature_status.md contract fields.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--status", choices=sorted(VALID_VALUES["status"]))
    parser.add_argument("--review-status", choices=sorted(VALID_VALUES["review_status"]))
    parser.add_argument("--agent-context-status", choices=sorted(VALID_VALUES["agent_context_status"]))
    parser.add_argument("--agent-context-freshness", choices=sorted(VALID_VALUES["agent_context_freshness"]))
    parser.add_argument("--notes", default=None)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    path = args.task_root / "literature_status.md"
    text = read_text(path)
    if not text:
        text = "# Literature Status\n"

    if args.status:
        text = replace_field(text, "Status", args.status)
    if args.review_status:
        text = replace_field(text, "Review status", args.review_status)
    if args.agent_context_status:
        text = replace_field(text, "Agent context status", args.agent_context_status)
    if args.agent_context_freshness:
        text = replace_field(text, "Agent context freshness", args.agent_context_freshness)
    if args.notes is not None:
        text = replace_field(text, "Notes", args.notes)

    if args.review_status is None and review_status(text) == "unknown":
        text = replace_field(text, "Review status", "unreviewed")
    if args.agent_context_status is None and agent_context_status(text) == "unknown":
        text = replace_field(text, "Agent context status", "missing")

    path.write_text(text, encoding="utf-8")
    print(f"Wrote: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
