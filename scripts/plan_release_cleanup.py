#!/usr/bin/env python3
"""Build a dry-run cleanup plan for release cleanliness findings."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(ROOT))

from scripts.check_release_cleanliness import DEFAULT_MAX_FILE_BYTES, RECOMMENDED_ACTIONS, scan_release_cleanliness


def cleanup_target(path: str, reason: str) -> str:
    if reason == "ignored_release_path":
        if path.startswith("literature/task-bootstrap/"):
            return "literature/task-bootstrap"
        return path.split("/", 1)[0]
    return path


def cleanup_command(target: str, reason: str) -> str:
    quoted_target = shlex.quote(target)
    if reason == "ignored_release_path":
        return f"rm -rf -- {quoted_target}"
    if reason == "archive_file":
        return f"rm -f -- {quoted_target}"
    raise ValueError(f"no safe cleanup command for reason: {reason}")


def cleanup_description(reason: str) -> str:
    if reason == "ignored_release_path":
        return "Remove generated release output from the working tree."
    if reason == "archive_file":
        return "Remove generated archive from the release tree."
    raise ValueError(f"no cleanup description for reason: {reason}")


def build_cleanup_plan(root: Path, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES) -> dict[str, Any]:
    scan = scan_release_cleanliness(root, max_file_bytes=max_file_bytes)
    safe_commands: list[dict[str, str]] = []
    manual_review: list[dict[str, str]] = []
    seen_safe: set[tuple[str, str]] = set()
    seen_manual: set[tuple[str, str]] = set()

    for item in scan["findings"]:
        target = cleanup_target(item["path"], item["reason"])
        key = (target, item["reason"])
        if item["reason"] in {"ignored_release_path", "archive_file"}:
            if key in seen_safe:
                continue
            seen_safe.add(key)
            safe_commands.append(
                {
                    "target": target,
                    "reason": item["reason"],
                    "command": cleanup_command(target, item["reason"]),
                    "description": cleanup_description(item["reason"]),
                }
            )
            continue
        if key in seen_manual:
            continue
        seen_manual.add(key)
        manual_review.append(
            {
                "target": target,
                "reason": item["reason"],
                "recommended_action": RECOMMENDED_ACTIONS[item["reason"]],
            }
        )

    return {
        "status": scan["status"],
        "dry_run": True,
        "finding_count": scan["finding_count"],
        "safe_commands": sorted(safe_commands, key=lambda command: (command["target"], command["reason"])),
        "manual_review": sorted(manual_review, key=lambda item: (item["target"], item["reason"])),
    }


def render_cleanup_plan_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Release Cleanup Plan",
        "",
        f"**Status:** `{payload['status']}`",
        f"**Finding count:** `{payload['finding_count']}`",
        "",
        "This is a dry-run plan. It does not delete files.",
        "",
        "## Safe Commands",
    ]
    safe_commands = payload.get("safe_commands", [])
    if safe_commands:
        for item in safe_commands:
            lines.extend(
                [
                    "",
                    f"- `{item['target']}` ({item['reason']}): {item['description']}",
                    f"  - Command: `{item['command']}`",
                ]
            )
    else:
        lines.append("")
        lines.append("- None.")
    lines.append("")
    lines.append("## Manual Review")
    manual_review = payload.get("manual_review", [])
    if manual_review:
        for item in manual_review:
            lines.append(f"- `{item['target']}` ({item['reason']}): {item['recommended_action']}")
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_cleanup_plan(args.root, args.max_file_bytes)
    if args.format == "markdown":
        print(render_cleanup_plan_markdown(payload))
    else:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
