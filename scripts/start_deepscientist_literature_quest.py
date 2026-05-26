#!/usr/bin/env python3
"""Start a DeepScientist quest with a literature-first human-review bootstrap."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

VALID_PROFILES = {"auto", "minimal", "zotero", "mcp", "multi-hop", "figure"}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value or "evidence-guided-agent-briefing"


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def write_if_missing(path: Path, content: str, overwrite: bool = False) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def run_cmd(args: list[str], cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=str(cwd) if cwd else None, check=True)


def quest_id_from_root(quest_root: Path) -> str:
    quest_yaml = quest_root / "quest.yaml"
    text = read_text(quest_yaml)
    match = re.search(r"^quest_id:\s*['\"]?([^'\"\n]+)", text, re.M)
    if match:
        return match.group(1).strip()
    return quest_root.name


def ensure_quest_scaffold(quest_root: Path, quest_id: str, title: str, objective: str, overwrite_quest_yaml: bool) -> None:
    quest_root.mkdir(parents=True, exist_ok=True)
    for rel in ["artifacts", "handoffs", "literature/task-bootstrap"]:
        (quest_root / rel).mkdir(parents=True, exist_ok=True)
    index = quest_root / "artifacts" / "_index.jsonl"
    if not index.exists():
        index.write_text("", encoding="utf-8")
    quest_yaml = quest_root / "quest.yaml"
    content = f"""quest_id: {quest_id}
title: {title}
quest_root: {quest_root}
status: active
active_anchor: evidence-guided-agent-briefing
startup_contract:
  workspace_mode: literature_first_human_review
default_runner: codex
created_at: '{now()}'
updated_at: '{now()}'
initial_objective: {json.dumps(objective, ensure_ascii=False)}
"""
    write_if_missing(quest_yaml, content, overwrite=overwrite_quest_yaml)


def render_initial_status(task_slug: str, objective: str, decision: str, profile: str) -> str:
    return f"""# Literature Status

- Task slug: `{task_slug}`
- Search status: `not_started`
- Review status: `unreviewed`
- Agent context status: `missing`
- Current recommended next action: `human_review_task_framing_then_search_plan`
- Current recommended downstream anchor: `scout`
- Last updated artifact: `literature_status.md`
- Notes: Initialized by DeepScientist literature-first quest starter with profile `{profile}`.

## Initial objective

{objective}

## Initial decision to support

{decision}
"""


def render_initial_brief(objective: str, decision: str) -> str:
    return f"""# Literature Review Brief

This is the human-editable review surface. Fill it after search and triage; do not treat placeholders as evidence.

## Task objective

{objective}

## Decision to support

{decision}

## Search coverage

- Buckets searched: <pending>
- Anchor papers used: <pending>
- Citation chasing: <pending>
- Recency coverage: <pending>

## Topic clusters

- <cluster>: <what it contributes>

## Retained papers

- <paper>: <why it matters>

## Contradictions and limitations

- <point>

## Recommended route

- Baseline recommendation: <pending>
- Method direction: <pending>
- Avoid for now: <pending>

## Open questions for human review

- Confirm whether the task objective and decision target are correct.
- Add known must-read papers, datasets, or forbidden directions.

## Confidence

`low`
"""


def render_human_decisions() -> str:
    return """# Human Review Decisions

## Task framing edits

- <edit>: <reason>

## Known must-read papers or sources

- <paper/source>: <reason>

## Added constraints

- <constraint>

## Changed recommendations

- <old> -> <new>

## Unresolved disagreements

- <point>
"""


def render_start_handoff(quest_root: Path, task_root: Path, objective: str, decision: str, profile: str) -> str:
    return f"""# Literature-First Quest Start Handoff

- Quest root: `{quest_root}`
- Literature task root: `{task_root}`
- Startup profile: `{profile}`
- Initialized at: `{now()}`

## Objective

{objective}

## Decision to support

{decision}

## Human review checkpoint

Before broad experiment work, review and edit:

- `{task_root / 'literature_review_brief.md'}`
- `{task_root / 'human_review_decisions.md'}`
- `{task_root / 'search_plan.md'}`

## Recommended next commands

```bash
python3 {skill_root() / 'scripts' / 'recommend_execution_profile.py'} {task_root} --write --overwrite
python3 {skill_root() / 'scripts' / 'export_deepscientist_bundle.py'} {task_root} --quest-root {quest_root} --register --overwrite
```

After the human review surface is accepted, continue with the selected profile-specific retrieval or with DeepScientist `scout`.
"""


def profile_args(profile: str) -> list[str]:
    return {
        "auto": [],
        "minimal": ["--minimal"],
        "zotero": ["--zotero"],
        "mcp": ["--mcp"],
        "multi-hop": ["--multi-hop"],
        "figure": ["--figure"],
    }[profile]


def maybe_generate_profile_artifacts(task_root: Path, profile: str) -> None:
    root = skill_root()
    if profile == "zotero":
        run_cmd([sys.executable, str(root / "scripts" / "generate_beaver_query_plan.py"), str(task_root), "--overwrite"])
    elif profile == "mcp":
        run_cmd([sys.executable, str(root / "scripts" / "generate_mcp_source_plan.py"), str(task_root), "--overwrite"])
    elif profile == "multi-hop":
        run_cmd([sys.executable, str(root / "scripts" / "generate_gear_retrieval_plan.py"), str(task_root), "--overwrite"])
    elif profile == "figure":
        run_cmd([sys.executable, str(root / "scripts" / "generate_papervizagent_handoff.py"), str(task_root), "--overwrite"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quest-root", type=Path, required=True)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--decision", default="Choose the literature-backed first route for DeepScientist.")
    parser.add_argument("--task-slug", default="")
    parser.add_argument("--quest-id", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--profile", choices=sorted(VALID_PROFILES), default="auto")
    parser.add_argument("--register", action="store_true", help="Register compact evidence_guided_agent_briefing artifact in the quest.")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--overwrite-quest-yaml", action="store_true")
    args = parser.parse_args()

    quest_root = args.quest_root.resolve()
    quest_id = args.quest_id or (quest_id_from_root(quest_root) if (quest_root / "quest.yaml").exists() else slugify(quest_root.name))
    task_slug = args.task_slug or slugify(args.objective)[:80].strip("-") or "evidence-guided-agent-briefing"
    title = args.title or f"Literature-first DeepScientist quest: {task_slug}"

    ensure_quest_scaffold(quest_root, quest_id, title, args.objective, args.overwrite_quest_yaml)

    base_dir = quest_root / "literature" / "task-bootstrap"
    run_cmd([str(skill_root() / "scripts" / "init_task_bootstrap.sh"), task_slug, str(base_dir)])
    task_root = base_dir / task_slug

    write_if_missing(task_root / "literature_status.md", render_initial_status(task_slug, args.objective, args.decision, args.profile), overwrite=args.overwrite)
    write_if_missing(task_root / "literature_review_brief.md", render_initial_brief(args.objective, args.decision), overwrite=args.overwrite)
    write_if_missing(task_root / "human_review_decisions.md", render_human_decisions(), overwrite=args.overwrite)
    write_if_missing(quest_root / "handoffs" / f"literature-first-{task_slug}.md", render_start_handoff(quest_root, task_root, args.objective, args.decision, args.profile), overwrite=args.overwrite)

    run_cmd([sys.executable, str(skill_root() / "scripts" / "recommend_execution_profile.py"), str(task_root), *profile_args(args.profile), "--write", "--overwrite"])
    maybe_generate_profile_artifacts(task_root, args.profile)

    export_cmd = [sys.executable, str(skill_root() / "scripts" / "export_deepscientist_bundle.py"), str(task_root), "--quest-root", str(quest_root), "--overwrite"]
    if args.register:
        export_cmd.append("--register")
    run_cmd(export_cmd)

    print(f"Quest root: {quest_root}")
    print(f"Literature task root: {task_root}")
    print(f"Startup handoff: {quest_root / 'handoffs' / f'literature-first-{task_slug}.md'}")
    print(f"Review next: {task_root / 'literature_review_brief.md'}")
    print(f"Human decisions: {task_root / 'human_review_decisions.md'}")
    summary = {
        "quest_root": str(quest_root),
        "quest_id": quest_id,
        "task_slug": task_slug,
        "task_root": str(task_root),
        "startup_handoff": str(quest_root / "handoffs" / f"literature-first-{task_slug}.md"),
        "review_brief": str(task_root / "literature_review_brief.md"),
        "human_decisions": str(task_root / "human_review_decisions.md"),
        "deepscientist_handoff": str(task_root / "deepscientist" / "ds_handoff.md"),
        "registered": bool(args.register),
        "profile": args.profile,
    }
    summary_path = task_root / "deepscientist" / "ds_start_manifest.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    frontend_cmd = [
        sys.executable,
        str(skill_root() / "scripts" / "generate_frontend_state.py"),
        str(task_root),
        "--quest-root",
        str(quest_root),
        "--overwrite",
    ]
    run_cmd(frontend_cmd)
    frontend_index_cmd = [
        sys.executable,
        str(skill_root() / "scripts" / "generate_frontend_index.py"),
        str(quest_root),
        "--overwrite",
    ]
    run_cmd(frontend_index_cmd)
    print(f"DeepScientist handoff: {task_root / 'deepscientist' / 'ds_handoff.md'}")
    print(f"Start manifest: {summary_path}")
    print(f"Frontend state: {task_root / 'frontend' / 'literature_ui_state.json'}")
    print(f"Frontend index: {quest_root / 'frontend' / 'literature_index.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
