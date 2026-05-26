#!/usr/bin/env python3
"""Run a evidence-guided-agent-briefing frontend action and refresh UI projections."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SUPPORTED_ACTIONS = {
    "refresh_task_state",
    "refresh_literature_index",
    "render_frontend_preview",
    "export_deepscientist_bundle",
    "route_downstream",
    "compile_agent_context",
    "open_review_brief",
    "open_mcp_plan",
    "open_multihop_plan",
    "open_zotero_plan",
    "open_figure_handoff",
    "open_agent_context",
}

OPEN_ACTION_FILES = {
    "open_review_brief": "memo_for_review.md",
    "open_mcp_plan": "mcp_sources/mcp_source_plan.md",
    "open_multihop_plan": "multi_hop/gear_retrieval_plan.md",
    "open_zotero_plan": "zotero_library/beaver_query_plan.md",
    "open_figure_handoff": "human_figures/papervizagent_handoff.md",
    "open_agent_context": "agent_context.md",
}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def script_root() -> Path:
    return Path(__file__).resolve().parent


def run(args: list[str]) -> None:
    completed = subprocess.run(args, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or f"command failed with exit {completed.returncode}").strip()
        raise SystemExit(message)
    if completed.stdout:
        print(completed.stdout, end="")


def task_root_for(quest_root: Path, task_slug: str) -> Path:
    return quest_root / "literature" / "task-bootstrap" / task_slug


def refresh_task_state(quest_root: Path, task_root: Path) -> None:
    run([
        sys.executable,
        str(script_root() / "generate_frontend_state.py"),
        str(task_root),
        "--quest-root",
        str(quest_root),
        "--overwrite",
    ])


def refresh_index(quest_root: Path, refresh_tasks: bool = False) -> None:
    args = [sys.executable, str(script_root() / "generate_frontend_index.py"), str(quest_root), "--overwrite"]
    if refresh_tasks:
        args.append("--refresh")
    run(args)


def render_preview(quest_root: Path) -> Path:
    output = quest_root / "frontend" / "literature_preview.html"
    run([sys.executable, str(script_root() / "render_frontend_preview.py"), str(quest_root), "--refresh", "--overwrite"])
    return output


def export_bundle(quest_root: Path, task_root: Path, overwrite: bool) -> None:
    args = [
        sys.executable,
        str(script_root() / "export_deepscientist_bundle.py"),
        str(task_root),
        "--quest-root",
        str(quest_root),
        "--register",
    ]
    if overwrite:
        args.append("--overwrite")
    run(args)


def compile_agent_context(quest_root: Path, task_root: Path, overwrite: bool) -> None:
    args = [
        sys.executable,
        str(script_root() / "compile_agent_context.py"),
        str(task_root),
        "--quest-root",
        str(quest_root),
    ]
    if overwrite:
        args.append("--overwrite")
    run(args)


def route_downstream(quest_root: Path, task_root: Path, overwrite: bool) -> None:
    args = [
        sys.executable,
        str(script_root() / "route_downstream.py"),
        str(quest_root),
        str(task_root),
    ]
    if overwrite:
        args.append("--overwrite")
    run(args)


def open_file_result(task_root: Path, action_id: str) -> dict[str, Any]:
    rel_path = OPEN_ACTION_FILES[action_id]
    path = task_root / rel_path
    return {
        "kind": "open_file",
        "path": str(path),
        "relative_path": rel_path,
        "exists": path.exists(),
        "editable": action_id == "open_review_brief",
    }


def build_result(
    quest_root: Path,
    task_root: Path,
    task_slug: str,
    action_id: str,
    status: str,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "kind": "literature_frontend_action_result",
        "generated_at": now(),
        "action_id": action_id,
        "status": status,
        "quest_root": str(quest_root),
        "task_slug": task_slug,
        "task_root": str(task_root),
        "frontend_index": str(quest_root / "frontend" / "literature_index.json"),
        "frontend_state": str(task_root / "frontend" / "literature_ui_state.json"),
        "detail": detail or {},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quest_root", type=Path)
    parser.add_argument("task_slug")
    parser.add_argument("action_id", choices=sorted(SUPPORTED_ACTIONS))
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--stdout", action="store_true", help="Print result JSON to stdout in addition to writing it.")
    args = parser.parse_args()

    quest_root = args.quest_root.resolve()
    if not quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {quest_root}")
    task_root = task_root_for(quest_root, args.task_slug)
    if args.action_id not in {"refresh_literature_index", "render_frontend_preview"} and not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")

    detail: dict[str, Any] | None = None
    if args.action_id == "refresh_task_state":
        refresh_task_state(quest_root, task_root)
        refresh_index(quest_root)
    elif args.action_id == "refresh_literature_index":
        refresh_index(quest_root, refresh_tasks=True)
    elif args.action_id == "render_frontend_preview":
        detail = {"preview": str(render_preview(quest_root))}
    elif args.action_id == "export_deepscientist_bundle":
        export_bundle(quest_root, task_root, args.overwrite)
    elif args.action_id == "compile_agent_context":
        compile_agent_context(quest_root, task_root, args.overwrite)
    elif args.action_id == "route_downstream":
        route_downstream(quest_root, task_root, args.overwrite)
    elif args.action_id in OPEN_ACTION_FILES:
        detail = open_file_result(task_root, args.action_id)
    else:
        raise SystemExit(f"unsupported action: {args.action_id}")

    if args.action_id in OPEN_ACTION_FILES:
        refresh_task_state(quest_root, task_root)
        refresh_index(quest_root)
    elif args.action_id != "refresh_literature_index":
        if task_root.is_dir():
            refresh_task_state(quest_root, task_root)
        refresh_index(quest_root)

    result = build_result(quest_root, task_root, args.task_slug, args.action_id, "ok", detail)
    result_path = task_root / "frontend" / "last_action_result.json" if task_root.is_dir() else quest_root / "frontend" / "last_action_result.json"
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {result_path}")
    if args.stdout:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
