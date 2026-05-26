#!/usr/bin/env python3
"""Create an artifact-first DeepScientist route request from a ready literature task."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from literature_status_utils import agent_context_status, review_status

ALLOWED_SKILLS = {"scout", "baseline", "idea", "experiment", "write", "review", "figure-polish", "finalize"}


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
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def write_json(path: Path, payload: dict[str, Any], overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise SystemExit(f"Refusing to overwrite existing file: {path} (use --overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, content: str, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise SystemExit(f"Refusing to overwrite existing file: {path} (use --overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def stable_route_id(task_slug: str, next_skill: str) -> str:
    digest = hashlib.sha1(f"{task_slug}:{next_skill}".encode("utf-8")).hexdigest()[:8]
    return f"literature-route-{digest}"


def parse_recommended_skill(task_root: Path) -> str | None:
    for path in [task_root / "deepscientist" / "ds_handoff.md", task_root / "deepscientist" / "ds_next_actions.md"]:
        text = read_text(path)
        for pattern in [r"Recommended next skill:\s*`([^`]+)`", r"Recommended skill:\s*`([^`]+)`"]:
            match = re.search(pattern, text)
            if match:
                return match.group(1).strip()
    return None


def parse_reason(task_root: Path, gates: dict[str, Any] | None = None) -> str:
    default = "Ready reviewed literature context is available for downstream DeepScientist routing."
    candidates: list[str] = []
    text = read_text(task_root / "deepscientist" / "ds_handoff.md")
    match = re.search(r"Recommended next action:\s*(.+)", text)
    if match:
        candidates.append(match.group(1).strip())
    text = read_text(task_root / "deepscientist" / "ds_next_actions.md")
    match = re.search(r"^-\s*Reason:\s*(.+)", text, re.M)
    if match:
        candidates.append(match.group(1).strip())
    ready = bool(gates and gates.get("agent_context_ready") and gates.get("frontend_ready"))
    for candidate in candidates:
        lowered = candidate.lower()
        if ready and ("not ready" in lowered or "blocked" in lowered):
            continue
        return candidate
    return default


def agent_context_ready(task_root: Path) -> tuple[bool, str]:
    context = read_text(task_root / "agent_context.md")
    manifest = read_json(task_root / "agent_context.compile_manifest.json")
    if not context.strip():
        return False, "agent_context.md is missing or empty"
    if "Downstream use: `blocked_until_reviewed`" in context:
        return False, "agent_context.md is blocked until review is marked ready and placeholders are removed"
    downstream_use = manifest.get("downstream_use")
    if downstream_use and downstream_use not in {"ready", "ready_with_unreviewed_override"}:
        return False, f"compile manifest downstream_use is {downstream_use!r}"
    status_text = read_text(task_root / "literature_status.md")
    if review_status(status_text) == "reviewed" or agent_context_status(status_text) == "ready":
        return True, "literature status and agent context are downstream-ready"
    if "Downstream use: `ready`" in context or downstream_use in {"ready", "ready_with_unreviewed_override"}:
        return True, "agent_context.md is marked downstream-ready"
    return False, "agent_context.md does not declare downstream-ready use"


def frontend_ready(task_root: Path) -> tuple[bool, str]:
    state = read_json(task_root / "frontend" / "literature_ui_state.json")
    if not state:
        return False, "frontend/literature_ui_state.json is missing or invalid"
    if state.get("status") != "ready_for_downstream_stage":
        manifest = read_json(task_root / "agent_context.compile_manifest.json")
        if state.get("status") == "agent_context_ready" and manifest.get("downstream_use") == "ready_with_unreviewed_override":
            return True, "frontend state has explicit unreviewed downstream override"
        return False, f"frontend status is {state.get('status')!r}, expected 'ready_for_downstream_stage'"
    freshness = state.get("freshness", {})
    if freshness.get("agent_context_stale"):
        return False, f"agent context is stale: {freshness.get('reason', 'unknown reason')}"
    return True, "frontend state is ready_for_downstream_stage"


def quality_gates(task_root: Path) -> dict[str, Any]:
    context_ok, context_reason = agent_context_ready(task_root)
    frontend_ok, frontend_reason = frontend_ready(task_root)
    return {
        "agent_context_ready": context_ok,
        "agent_context_reason": context_reason,
        "frontend_ready": frontend_ok,
        "frontend_reason": frontend_reason,
        "has_deepscientist_handoff": (task_root / "deepscientist" / "ds_handoff.md").exists(),
        "has_review_brief": (task_root / "literature_review_brief.md").exists(),
        "has_human_decisions": (task_root / "human_review_decisions.md").exists(),
    }


def route_payload(quest_root: Path, task_root: Path, next_skill: str, reason: str) -> dict[str, Any]:
    task_slug = task_root.name
    route_id = stable_route_id(task_slug, next_skill)
    return {
        "schema_version": 1,
        "kind": "literature_downstream_route_request",
        "route_id": route_id,
        "created_at": now(),
        "status": "pending_user_or_runtime_acceptance",
        "quest_root": str(quest_root),
        "task_slug": task_slug,
        "task_root": str(task_root),
        "recommended_next_skill": next_skill,
        "reason": reason,
        "quality_gates": quality_gates(task_root),
        "inputs": {
            "agent_context": str(task_root / "agent_context.md"),
            "literature_review_brief": str(task_root / "literature_review_brief.md"),
            "human_review_decisions": str(task_root / "human_review_decisions.md"),
            "deepscientist_handoff": str(task_root / "deepscientist" / "ds_handoff.md"),
            "frontend_state": str(task_root / "frontend" / "literature_ui_state.json"),
        },
        "outputs": {
            "route_request": str(task_root / "deepscientist" / "ds_route_request.json"),
            "quest_handoff": str(quest_root / "handoffs" / f"literature-route-{task_slug}-to-{next_skill}.md"),
            "artifact_record": str(quest_root / "artifacts" / "literature_routes" / f"{route_id}.json"),
        },
        "runtime_mutation": {
            "performed": False,
            "note": "This request intentionally does not mutate .ds/runtime_state.json or .ds/research_state.json.",
        },
    }


def render_handoff(payload: dict[str, Any]) -> str:
    gates = payload["quality_gates"]
    lines = [
        "# Literature Downstream Route Request",
        "",
        f"- Route ID: `{payload['route_id']}`",
        f"- Status: `{payload['status']}`",
        f"- Task slug: `{payload['task_slug']}`",
        f"- Recommended next skill: `{payload['recommended_next_skill']}`",
        f"- Created at: `{payload['created_at']}`",
        "",
        "## Reason",
        "",
        payload["reason"],
        "",
        "## Quality gates",
        "",
    ]
    for key, value in gates.items():
        lines.append(f"- {key}: `{value}`")
    lines.extend([
        "",
        "## Inputs for downstream agent",
        "",
        f"1. Read `{payload['inputs']['agent_context']}` first.",
        f"2. Inspect `{payload['inputs']['literature_review_brief']}` for nuance.",
        f"3. Inspect `{payload['inputs']['human_review_decisions']}` for human overrides.",
        f"4. Use `{payload['inputs']['deepscientist_handoff']}` for compact routing summary.",
        "",
        "## Runtime guardrail",
        "",
        "This file is a route request only. It does not switch DeepScientist runtime state by itself.",
    ])
    return "\n".join(lines) + "\n"


def update_index(index_path: Path, record: dict[str, Any], overwrite: bool) -> None:
    rows: list[Any] = []
    if index_path.exists():
        for line in index_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                rows.append(line)
                continue
            if row.get("artifact_id") == record["artifact_id"]:
                if overwrite:
                    continue
                raise SystemExit(f"Route already indexed: {record['artifact_id']} (use --overwrite)")
            rows.append(row)
    rows.append(record)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            if isinstance(row, str):
                handle.write(row.rstrip() + "\n")
            else:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def refresh_frontend(quest_root: Path, task_root: Path) -> None:
    script_dir = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(script_dir / "generate_frontend_state.py"), str(task_root), "--quest-root", str(quest_root), "--overwrite"], check=True)
    subprocess.run([sys.executable, str(script_dir / "generate_frontend_index.py"), str(quest_root), "--overwrite"], check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quest_root", type=Path)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--next-skill", choices=sorted(ALLOWED_SKILLS), default=None)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--stdout", action="store_true")
    args = parser.parse_args()

    quest_root = args.quest_root.resolve()
    task_root = args.task_root.resolve()
    if not quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {quest_root}")
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")

    gates = quality_gates(task_root)
    failures = []
    if not gates["agent_context_ready"]:
        failures.append(gates["agent_context_reason"])
    if not gates["frontend_ready"]:
        failures.append(gates["frontend_reason"])
    if failures:
        raise SystemExit("Route blocked: " + "; ".join(failures))

    next_skill = args.next_skill or parse_recommended_skill(task_root) or "scout"
    if next_skill not in ALLOWED_SKILLS:
        raise SystemExit(f"Unsupported recommended skill: {next_skill}")
    payload = route_payload(quest_root, task_root, next_skill, parse_reason(task_root, gates))
    route_path = task_root / "deepscientist" / "ds_route_request.json"
    handoff_path = quest_root / "handoffs" / f"literature-route-{task_root.name}-to-{next_skill}.md"
    artifact_path = quest_root / "artifacts" / "literature_routes" / f"{payload['route_id']}.json"
    write_json(route_path, payload, args.overwrite)
    write_text(handoff_path, render_handoff(payload), args.overwrite)
    write_json(artifact_path, payload, args.overwrite)
    update_index(
        quest_root / "artifacts" / "_index.jsonl",
        {
            "artifact_id": payload["route_id"],
            "kind": payload["kind"],
            "path": str(artifact_path),
            "quest_id": read_json(task_root / "frontend" / "literature_ui_state.json").get("quest_id"),
            "status": payload["status"],
            "summary": f"Route literature task {task_root.name} to {next_skill}.",
            "updated_at": payload["created_at"],
        },
        args.overwrite,
    )
    refresh_frontend(quest_root, task_root)
    print(f"Wrote: {route_path}")
    print(f"Wrote: {handoff_path}")
    print(f"Wrote: {artifact_path}")
    if args.stdout:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
