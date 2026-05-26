#!/usr/bin/env python3
"""Unified JSON API adapter for evidence-guided-agent-briefing frontend integrations."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def script_root() -> Path:
    return Path(__file__).resolve().parent


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"JSON file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON file: {path}: {exc}") from exc


def task_root_for(quest_root: Path, task_slug: str) -> Path:
    return quest_root / "literature" / "task-bootstrap" / task_slug


def run_quiet(args: list[str]) -> None:
    subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def envelope(command: str, status: str, quest_root: Path, payload: dict[str, Any] | None = None, error: str | None = None) -> dict[str, Any]:
    response: dict[str, Any] = {
        "schema_version": 1,
        "kind": "literature_frontend_api_response",
        "generated_at": now(),
        "command": command,
        "status": status,
        "quest_root": str(quest_root),
    }
    if payload is not None:
        response["payload"] = payload
    if error:
        response["error"] = error
    return response


def refresh_index(quest_root: Path, refresh: bool) -> Path:
    args = [sys.executable, str(script_root() / "generate_frontend_index.py"), str(quest_root), "--overwrite"]
    if refresh:
        args.append("--refresh")
    run_quiet(args)
    return quest_root / "frontend" / "literature_index.json"


def refresh_state(quest_root: Path, task_slug: str) -> Path:
    task_root = task_root_for(quest_root, task_slug)
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")
    run_quiet([
        sys.executable,
        str(script_root() / "generate_frontend_state.py"),
        str(task_root),
        "--quest-root",
        str(quest_root),
        "--overwrite",
    ])
    return task_root / "frontend" / "literature_ui_state.json"


def cmd_list(args: argparse.Namespace) -> dict[str, Any]:
    quest_root = args.quest_root.resolve()
    if not quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {quest_root}")
    path = refresh_index(quest_root, args.refresh)
    return envelope("list", "ok", quest_root, {"index_path": str(path), "index": read_json(path)})


def cmd_get(args: argparse.Namespace) -> dict[str, Any]:
    quest_root = args.quest_root.resolve()
    if not quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {quest_root}")
    state_path = refresh_state(quest_root, args.task_slug)
    if args.refresh_index:
        refresh_index(quest_root, False)
    return envelope(
        "get",
        "ok",
        quest_root,
        {
            "task_slug": args.task_slug,
            "state_path": str(state_path),
            "state": read_json(state_path),
        },
    )


def cmd_action(args: argparse.Namespace) -> dict[str, Any]:
    quest_root = args.quest_root.resolve()
    if not quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {quest_root}")
    task_root = task_root_for(quest_root, args.task_slug)
    if not task_root.is_dir() and args.action_id not in {"refresh_literature_index", "render_frontend_preview"}:
        raise SystemExit(f"task_root not found: {task_root}")
    command = [
        sys.executable,
        str(script_root() / "run_frontend_action.py"),
        str(quest_root),
        args.task_slug,
        args.action_id,
    ]
    if args.overwrite:
        command.append("--overwrite")
    run_quiet(command)
    result_path = task_root / "frontend" / "last_action_result.json" if task_root.is_dir() else quest_root / "frontend" / "last_action_result.json"
    index_path = quest_root / "frontend" / "literature_index.json"
    state_path = task_root / "frontend" / "literature_ui_state.json"
    payload = {
        "task_slug": args.task_slug,
        "action_id": args.action_id,
        "result_path": str(result_path),
        "result": read_json(result_path),
        "index_path": str(index_path),
        "index": read_json(index_path) if index_path.exists() else None,
    }
    if state_path.exists():
        payload["state_path"] = str(state_path)
        payload["state"] = read_json(state_path)
    return envelope("action", "ok", quest_root, payload)


def cmd_preview(args: argparse.Namespace) -> dict[str, Any]:
    quest_root = args.quest_root.resolve()
    if not quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {quest_root}")
    command = [sys.executable, str(script_root() / "render_frontend_preview.py"), str(quest_root), "--refresh", "--overwrite"]
    run_quiet(command)
    preview_path = quest_root / "frontend" / "literature_preview.html"
    index_path = quest_root / "frontend" / "literature_index.json"
    return envelope(
        "preview",
        "ok",
        quest_root,
        {
            "preview_path": str(preview_path),
            "preview_exists": preview_path.exists(),
            "index_path": str(index_path),
            "index": read_json(index_path),
        },
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    list_p = sub.add_parser("list", help="Refresh and return the quest-level literature index.")
    list_p.add_argument("quest_root", type=Path)
    list_p.add_argument("--refresh", action="store_true", help="Refresh each task state before returning the index.")
    list_p.set_defaults(func=cmd_list)

    get_p = sub.add_parser("get", help="Refresh and return one task-level frontend state.")
    get_p.add_argument("quest_root", type=Path)
    get_p.add_argument("task_slug")
    get_p.add_argument("--refresh-index", action="store_true")
    get_p.set_defaults(func=cmd_get)

    action_p = sub.add_parser("action", help="Run a frontend action and return the action result plus refreshed state/index.")
    action_p.add_argument("quest_root", type=Path)
    action_p.add_argument("task_slug")
    action_p.add_argument("action_id")
    action_p.add_argument("--overwrite", action="store_true")
    action_p.set_defaults(func=cmd_action)

    preview_p = sub.add_parser("preview", help="Render static HTML preview and return its path.")
    preview_p.add_argument("quest_root", type=Path)
    preview_p.add_argument("--overwrite", action="store_true", help="Accepted for consistency; preview is always refreshed.")
    preview_p.set_defaults(func=cmd_preview)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = args.func(args)
    except subprocess.CalledProcessError as exc:
        quest_root = getattr(args, "quest_root", Path(".")).resolve()
        stderr = exc.stderr.strip() if exc.stderr else str(exc)
        print(json.dumps(envelope(args.command, "error", quest_root, error=stderr), ensure_ascii=False, indent=2, sort_keys=True))
        return exc.returncode or 1
    except SystemExit as exc:
        if isinstance(exc.code, str):
            quest_root = getattr(args, "quest_root", Path(".")).resolve()
            print(json.dumps(envelope(args.command, "error", quest_root, error=exc.code), ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        raise
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
