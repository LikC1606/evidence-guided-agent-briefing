#!/usr/bin/env python3
"""Generate a quest-level frontend index for evidence-guided-agent-briefing tasks."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def parse_quest_id(quest_root: Path) -> str:
    text = read_text(quest_root / "quest.yaml")
    for line in text.splitlines():
        if line.startswith("quest_id:"):
            return line.split(":", 1)[1].strip().strip("'\"")
    return quest_root.name


def rel(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


def task_dirs(quest_root: Path) -> list[Path]:
    base = quest_root / "literature" / "task-bootstrap"
    if not base.is_dir():
        return []
    candidates: list[Path] = []
    for path in sorted(base.iterdir()):
        if not path.is_dir():
            continue
        if (path / "literature_status.md").exists() or (path / "frontend" / "literature_ui_state.json").exists():
            candidates.append(path)
    return candidates


def refresh_state(task_root: Path, quest_root: Path) -> None:
    script = Path(__file__).resolve().parent / "generate_frontend_state.py"
    subprocess.run(
        [sys.executable, str(script), str(task_root), "--quest-root", str(quest_root), "--overwrite"],
        check=True,
    )


def task_summary(state: dict[str, Any], quest_root: Path) -> dict[str, Any]:
    state_path = Path(state["task_root"]) / "frontend" / "literature_ui_state.json"
    stale = state.get("freshness", {}).get("agent_context_stale")
    enabled_actions = [action.get("id") for action in state.get("actions", []) if action.get("enabled")]
    panes = state.get("panes", {})
    return {
        "task_slug": state.get("task_slug"),
        "task_root": rel(Path(state.get("task_root", "")), quest_root),
        "frontend_state": rel(state_path, quest_root),
        "status": state.get("status"),
        "profile": state.get("profile"),
        "recommended_next_skill": state.get("recommended_next_skill"),
        "agent_context_stale": stale,
        "review_brief": panes.get("review", {}).get("literature_review_brief", {}).get("path"),
        "agent_context": panes.get("agent", {}).get("agent_context", {}).get("path"),
        "counts": state.get("counts", {}),
        "enabled_actions": enabled_actions,
        "generated_at": state.get("generated_at"),
    }


def aggregate(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    by_status = Counter(task.get("status") or "unknown" for task in tasks)
    by_profile = Counter(task.get("profile") or "unknown" for task in tasks)
    stale_count = sum(1 for task in tasks if task.get("agent_context_stale"))
    ready_count = sum(1 for task in tasks if task.get("status") == "ready_for_downstream_stage")
    return {
        "task_count": len(tasks),
        "ready_for_downstream_stage": ready_count,
        "agent_context_stale": stale_count,
        "by_status": dict(sorted(by_status.items())),
        "by_profile": dict(sorted(by_profile.items())),
    }


def build_index(quest_root: Path, refresh: bool) -> dict[str, Any]:
    tasks: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for task_root in task_dirs(quest_root):
        if refresh:
            try:
                refresh_state(task_root, quest_root)
            except subprocess.CalledProcessError as exc:
                errors.append({"task_root": rel(task_root, quest_root), "error": f"refresh failed with exit {exc.returncode}"})
                continue
        state_path = task_root / "frontend" / "literature_ui_state.json"
        state = read_json(state_path)
        if state is None:
            errors.append({"task_root": rel(task_root, quest_root), "error": "missing or invalid frontend/literature_ui_state.json"})
            continue
        tasks.append(task_summary(state, quest_root))
    return {
        "schema_version": 1,
        "kind": "evidence_guided_agent_briefing_frontend_index",
        "generated_at": now(),
        "quest_root": str(quest_root),
        "quest_id": parse_quest_id(quest_root),
        "index_files": {
            "primary": "frontend/literature_index.json",
            "artifact_projection": "artifacts/literature_frontend_index.json",
        },
        "aggregate": aggregate(tasks),
        "tasks": tasks,
        "errors": errors,
        "frontend_contract": {
            "entrypoint": "frontend/literature_index.json",
            "task_state_file": "frontend/literature_ui_state.json",
            "source_of_truth": "Markdown and JSON artifacts under each literature task; this index is a render cache.",
        },
    }


def write_outputs(quest_root: Path, payload: dict[str, Any], output: Path | None, mirror_artifact: bool) -> list[Path]:
    rendered = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    paths = [output or quest_root / "frontend" / "literature_index.json"]
    if mirror_artifact:
        paths.append(quest_root / "artifacts" / "literature_frontend_index.json")
    written: list[Path] = []
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered, encoding="utf-8")
        written.append(path)
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quest_root", type=Path)
    parser.add_argument("--refresh", action="store_true", help="Refresh each task frontend state before building the index.")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--no-artifact-mirror", action="store_true", help="Do not mirror the index under artifacts/.")
    parser.add_argument("--stdout", action="store_true")
    parser.add_argument("--overwrite", action="store_true", help="Accepted for consistency; index is always refreshed.")
    args = parser.parse_args()

    if not args.quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {args.quest_root}")

    payload = build_index(args.quest_root.resolve(), args.refresh)
    written = write_outputs(args.quest_root.resolve(), payload, args.output, not args.no_artifact_mirror)
    for path in written:
        print(f"Wrote: {path}")
    if args.stdout:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
