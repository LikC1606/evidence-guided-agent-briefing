#!/usr/bin/env python3
"""Generate an artifact-first frontend state projection for evidence-guided-agent-briefing."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from literature_status_utils import agent_context_status, canonical_review_path, review_status


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def is_nonempty(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0


def is_placeholder(path: Path) -> bool:
    text = read_text(path).strip()
    if not text:
        return True
    markers = [
        "<pending>",
        "<one sentence>",
        "<paper>",
        "<reason>",
        "<constraint>",
        "<optional>",
        "<route>",
        "<step>",
    ]
    if not any(marker in text for marker in markers):
        return False
    concrete_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
        and not line.strip().startswith("#")
        and "<" not in line
        and ">" not in line
        and not line.strip().startswith("This is the human-editable review surface")
    ]
    return len(concrete_lines) < 4


def blocked_agent_context(path: Path) -> bool:
    if path.name != "agent_context.md":
        return False
    text = read_text(path)
    return "Downstream use: `blocked_until_reviewed`" in text


def usable(path: Path) -> bool:
    return is_nonempty(path) and not is_placeholder(path) and not blocked_agent_context(path)


def rel(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


def file_ref(path: Path, task_root: Path) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "path": rel(path, task_root),
        "exists": path.exists(),
    }
    if path.exists():
        stat = path.stat()
        payload.update(
            {
                "size_bytes": stat.st_size,
                "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).replace(microsecond=0).isoformat(),
                "placeholder": is_placeholder(path) if path.is_file() else False,
            }
        )
    return payload


def infer_quest_root(task_root: Path) -> Path | None:
    parts = task_root.resolve().parts
    for idx in range(len(parts) - 2):
        if parts[idx] == "literature" and parts[idx + 1] == "task-bootstrap":
            return Path(*parts[:idx])
    return None


def parse_quest_id(quest_root: Path | None) -> str | None:
    if not quest_root:
        return None
    quest_yaml = quest_root / "quest.yaml"
    text = read_text(quest_yaml)
    match = re.search(r"^quest_id:\s*['\"]?([^'\"\n]+)", text, re.M)
    if match:
        return match.group(1).strip()
    return quest_root.name


def parse_backtick_field(text: str, field_names: list[str]) -> str | None:
    for name in field_names:
        pattern = rf"^-\s*{re.escape(name)}:\s*`([^`]+)`"
        match = re.search(pattern, text, re.M | re.I)
        if match:
            return match.group(1).strip()
    return None


def parse_profile(task_root: Path) -> str:
    profile_text = read_text(task_root / "literature_status_profile.md")
    match = re.search(r"Recommended profile:\s*`([^`]+)`", profile_text)
    if match:
        return match.group(1).strip()
    status_text = read_text(task_root / "literature_status.md")
    match = re.search(r"profile\s+`([^`]+)`", status_text, re.I)
    if match:
        return match.group(1).strip()
    return "unknown"


def parse_next_skill(task_root: Path) -> str | None:
    for path in [task_root / "deepscientist" / "ds_handoff.md", task_root / "deepscientist" / "ds_next_actions.md"]:
        text = read_text(path)
        match = re.search(r"Recommended next skill:\s*`([^`]+)`", text)
        if match:
            return match.group(1).strip()
        match = re.search(r"Recommended skill:\s*`([^`]+)`", text)
        if match:
            return match.group(1).strip()
    return None


def freshness(task_root: Path) -> dict[str, Any]:
    context = task_root / "agent_context.md"
    review_inputs = [canonical_review_path(task_root), task_root / "human_review_decisions.md"]
    if blocked_agent_context(context):
        return {"agent_context_stale": True, "reason": "agent_context.md is blocked until review is marked ready and placeholders are removed"}
    if not usable(context):
        return {"agent_context_stale": True, "reason": "agent_context.md is missing or still placeholder"}
    context_mtime = context.stat().st_mtime
    newer = [rel(path, task_root) for path in review_inputs if path.exists() and path.stat().st_mtime > context_mtime]
    if newer:
        return {"agent_context_stale": True, "reason": "review artifacts are newer than agent_context.md", "newer_inputs": newer}
    return {"agent_context_stale": False, "reason": "agent_context.md is newer than review artifacts"}


def infer_status(task_root: Path) -> str:
    status_text = read_text(task_root / "literature_status.md")
    review_status_value = review_status(status_text)
    agent_context_status_value = agent_context_status(status_text)
    fresh = freshness(task_root)
    if usable(task_root / "agent_context.md") and not fresh["agent_context_stale"]:
        manifest = read_json(task_root / "agent_context.compile_manifest.json")
        if manifest.get("downstream_use") == "ready_with_unreviewed_override":
            return "ready_for_downstream_stage"
        if review_status_value == "reviewed" or agent_context_status_value == "ready":
            return "ready_for_downstream_stage"
        return "agent_context_ready"
    if review_status_value == "in_review":
        return "under_human_review"
    if is_nonempty(canonical_review_path(task_root)):
        return "human_brief_ready"
    if is_nonempty(task_root / "search_plan.md"):
        return "search_in_progress"
    return "not_started"


def action(enabled: bool, action_id: str, label: str, command_hint: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"id": action_id, "label": label, "enabled": enabled}
    if command_hint:
        payload["command_hint"] = command_hint
    return payload


def actions(task_root: Path, quest_root: Path | None, status: str) -> list[dict[str, Any]]:
    script_root = Path(__file__).resolve().parent
    export_cmd = f"python3 {script_root / 'export_deepscientist_bundle.py'} {task_root} --overwrite"
    index_cmd = None
    if quest_root:
        export_cmd += f" --quest-root {quest_root} --register"
        index_cmd = f"python3 {script_root / 'generate_frontend_index.py'} {quest_root} --refresh --overwrite"
    compile_hint = f"python3 {script_root / 'compile_agent_context.py'} {task_root} --overwrite"
    route_hint = f"python3 {script_root / 'route_downstream.py'} {quest_root} {task_root} --overwrite" if quest_root else None
    actions_list = [
        action(True, "refresh_task_state", "Refresh Task State", f"python3 {script_root / 'generate_frontend_state.py'} {task_root} --overwrite"),
        action(bool(quest_root), "render_frontend_preview", "Render Frontend Preview", f"python3 {script_root / 'render_frontend_preview.py'} {quest_root} --refresh --overwrite" if quest_root else None),
        action(is_nonempty(task_root / "search_plan.md"), "run_search_pass", "Run Search Pass", f"python3 {script_root / 'run_search_plan.py'} {task_root}"),
        action(is_nonempty(task_root / "mcp_sources" / "mcp_source_plan.md"), "open_mcp_plan", "Open MCP Source Plan"),
        action(is_nonempty(task_root / "multi_hop" / "gear_retrieval_plan.md"), "open_multihop_plan", "Open Multi-hop Plan"),
        action(is_nonempty(task_root / "zotero_library" / "beaver_query_plan.md"), "open_zotero_plan", "Open Zotero Query Plan"),
        action(is_nonempty(task_root / "human_figures" / "papervizagent_handoff.md"), "open_figure_handoff", "Open Figure Handoff"),
        action(is_nonempty(canonical_review_path(task_root)), "open_review_brief", "Open Review Brief"),
        action(is_nonempty(task_root / "human_review_decisions.md"), "save_human_decisions", "Save Human Decisions"),
        action(status in {"human_brief_ready", "under_human_review", "agent_context_ready"}, "compile_agent_context", "Compile Agent Context", compile_hint),
        action(is_nonempty(canonical_review_path(task_root)), "export_deepscientist_bundle", "Export DeepScientist Bundle", export_cmd),
        action(status == "ready_for_downstream_stage", "route_downstream", "Route to Next DeepScientist Skill", route_hint),
    ]
    if index_cmd:
        actions_list.append(action(True, "refresh_literature_index", "Refresh Literature Index", index_cmd))
    return actions_list


def pane_files(task_root: Path) -> dict[str, dict[str, dict[str, Any]]]:
    panes = {
        "search": {
            "search_plan": task_root / "search_plan.md",
            "search_log": task_root / "search_log.md",
            "paper_map": task_root / "paper_map.md",
            "shortlist": task_root / "shortlist.md",
            "retrieval_candidates": task_root / "retrieval" / "candidates.md",
            "mcp_source_plan": task_root / "mcp_sources" / "mcp_source_plan.md",
            "mcp_results": task_root / "mcp_sources" / "mcp_results.md",
            "beaver_query_plan": task_root / "zotero_library" / "beaver_query_plan.md",
            "gear_retrieval_plan": task_root / "multi_hop" / "gear_retrieval_plan.md",
        },
        "review": {
            "review_memo": canonical_review_path(task_root),
            "legacy_literature_review_brief": task_root / "literature_review_brief.md",
            "human_review_decisions": task_root / "human_review_decisions.md",
            "paper_notes_dir": task_root / "paper_notes",
            "source_docs_dir": task_root / "source_docs",
            "parsed_docs_dir": task_root / "parsed_docs",
        },
        "agent": {
            "agent_brief": task_root / "agent_brief.md",
            "agent_brief_v2": task_root / "agent_brief_v2.md",
            "agent_context": task_root / "agent_context.md",
            "literature_status": task_root / "literature_status.md",
            "profile_recommendation": task_root / "literature_status_profile.md",
            "deepscientist_handoff": task_root / "deepscientist" / "ds_handoff.md",
            "deepscientist_next_actions": task_root / "deepscientist" / "ds_next_actions.md",
            "deepscientist_start_manifest": task_root / "deepscientist" / "ds_start_manifest.json",
            "deepscientist_route_request": task_root / "deepscientist" / "ds_route_request.json",
            "agent_context_compile_manifest": task_root / "agent_context.compile_manifest.json",
        },
        "figures": {
            "figure_intents": task_root / "human_figures" / "figure_intents.md",
            "papervizagent_handoff": task_root / "human_figures" / "papervizagent_handoff.md",
            "figure_status": task_root / "human_figures" / "figure_status.md",
        },
    }
    return {
        pane: {name: file_ref(path, task_root) for name, path in files.items()}
        for pane, files in panes.items()
    }


def artifact_counts(task_root: Path) -> dict[str, int]:
    def count(pattern: str) -> int:
        return len([path for path in task_root.glob(pattern) if path.is_file()])

    return {
        "source_docs": count("source_docs/*"),
        "parsed_docs": count("parsed_docs/*"),
        "paper_notes": count("paper_notes/*.md"),
        "figure_candidates": count("human_figures/candidates/*"),
        "figure_finals": count("human_figures/final/*"),
    }


def build_state(task_root: Path, quest_root: Path | None) -> dict[str, Any]:
    quest_root = quest_root or infer_quest_root(task_root)
    status_text = read_text(task_root / "literature_status.md")
    status = infer_status(task_root)
    return {
        "schema_version": 1,
        "kind": "evidence_guided_agent_briefing_frontend_state",
        "generated_at": now(),
        "task_slug": task_root.name,
        "task_root": str(task_root),
        "quest_root": str(quest_root) if quest_root else None,
        "quest_id": parse_quest_id(quest_root),
        "status": status,
        "search_status": parse_backtick_field(status_text, ["Search status", "Status"]),
        "review_status": parse_backtick_field(status_text, ["Review status"]),
        "agent_context_status": parse_backtick_field(status_text, ["Agent context status", "Agent context freshness"]),
        "profile": parse_profile(task_root),
        "recommended_next_skill": parse_next_skill(task_root),
        "freshness": freshness(task_root),
        "counts": artifact_counts(task_root),
        "panes": pane_files(task_root),
        "actions": actions(task_root, quest_root, status),
        "source_of_truth": [
            "literature_review_brief.md",
            "human_review_decisions.md",
            "agent_brief.md",
            "agent_context.md",
            "deepscientist/ds_handoff.md",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--quest-root", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--stdout", action="store_true", help="Print JSON to stdout in addition to writing it.")
    parser.add_argument("--overwrite", action="store_true", help="Accepted for consistency; frontend state is always refreshed.")
    args = parser.parse_args()

    if not args.task_root.is_dir():
        raise SystemExit(f"task_root not found: {args.task_root}")
    if args.quest_root and not args.quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {args.quest_root}")

    output = args.output or args.task_root / "frontend" / "literature_ui_state.json"
    state = build_state(args.task_root, args.quest_root)
    rendered = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"Wrote: {output}")
    if args.stdout:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
