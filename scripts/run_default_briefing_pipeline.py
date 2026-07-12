#!/usr/bin/env python3
"""Run the default evidence-guided briefing pipeline for a task directory."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from literature_status_utils import review_status as parse_review_status
from platform_tools import find_bash


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"


def run(command: list[str], dry_run: bool) -> int:
    print("+ " + " ".join(command))
    if dry_run:
        return 0
    completed = subprocess.run(command, text=True)
    return completed.returncode


def task_slug_from_root(task_root: Path) -> str:
    return task_root.name


def ensure_initialized(task_root: Path, dry_run: bool) -> int:
    if task_root.exists() and (task_root / "storm").is_dir():
        return 0
    bash = find_bash()
    if bash is None:
        print("Unable to initialize task: bash is not installed.", file=sys.stderr)
        return 127
    return run([bash, str(SCRIPTS / "init_task_bootstrap.sh"), task_slug_from_root(task_root), str(task_root.parent)], dry_run)


def memo_path(task_root: Path, explicit: str) -> Path | None:
    candidates = [task_root / explicit, task_root / "reviewed_memo_v2.md", task_root / "memo_for_review.md"]
    for path in candidates:
        if path.is_file() and path.read_text(encoding="utf-8", errors="replace").strip():
            return path
    return None


def review_status(task_root: Path) -> str:
    literature_status = task_root / "literature_status.md"
    if literature_status.is_file():
        return parse_review_status(literature_status.read_text(encoding="utf-8", errors="replace"))
    decisions = task_root / "human_review_decisions.md"
    if decisions.is_file():
        text = decisions.read_text(encoding="utf-8", errors="replace").lower()
        if "review status: reviewed" in text or "status: reviewed" in text:
            return "reviewed"
    return "unknown"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--provider", default="full", choices=["openalex", "crossref", "arxiv", "semantic-scholar", "github", "both", "all", "full", "dry-run"])
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--per-query", type=int, default=8)
    parser.add_argument("--mailto", default="")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--reviewed-memo", default="reviewed_memo_v2.md")
    parser.add_argument("--allow-unreviewed-brief", action="store_true", help="Compile agent_brief from memo_for_review/reviewed_memo even when not externally reviewed.")
    parser.add_argument("--skip-search", action="store_true")
    parser.add_argument("--skip-nonpaper", action="store_true")
    parser.add_argument("--skip-card-drafts", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--task-prior", action="store_true", help="Run the task-local soft-prior pipeline.")
    parser.add_argument("--task-contract", type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--compiler-replay-dir", type=Path)
    parser.add_argument("--codex-home", type=Path)
    parser.add_argument("--codex-binary", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    task_root = args.task_root.expanduser().resolve()
    project_root = args.project_root.expanduser().resolve()
    py = sys.executable
    overwrite_flag = ["--overwrite"] if args.overwrite else []

    if args.task_prior:
        if args.task_contract is None:
            raise SystemExit("--task-contract is required with --task-prior")
        command = [
            py,
            str(SCRIPTS / "run_task_prior_pipeline.py"),
            "--task-contract",
            str(args.task_contract),
            "--output",
            str(task_root),
            "--provider",
            args.provider,
            *overwrite_flag,
        ]
        if args.candidates is not None:
            command.extend(["--candidates", str(args.candidates)])
        if args.compiler_replay_dir is not None:
            command.extend(["--compiler-replay-dir", str(args.compiler_replay_dir)])
        if args.codex_home is not None:
            command.extend(["--codex-home", str(args.codex_home)])
        if args.codex_binary is not None:
            command.extend(["--codex-binary", str(args.codex_binary)])
        return run(command, args.dry_run)

    steps: list[tuple[str, list[str], bool]] = [
        ("initialize", [], True),
        ("extract_project_context", [py, str(SCRIPTS / "extract_project_context.py"), str(task_root), "--project-root", str(project_root), *overwrite_flag], True),
        ("compile_project_context_to_storm", [py, str(SCRIPTS / "compile_project_context_to_storm.py"), str(task_root), *overwrite_flag], True),
        ("compile_storm_to_search_plan", [py, str(SCRIPTS / "compile_storm_to_search_plan.py"), str(task_root), *overwrite_flag], True),
    ]
    if not args.skip_search:
        steps.append(
            (
                "run_search_plan",
                [
                    py,
                    str(SCRIPTS / "run_search_plan.py"),
                    str(task_root),
                    "--provider",
                    args.provider,
                    "--rounds",
                    str(args.rounds),
                    "--per-query",
                    str(args.per_query),
                    "--timeout",
                    str(args.timeout),
                    "--repair-low-quality",
                    "--overwrite-log",
                    *(["--mailto", args.mailto] if args.mailto else []),
                ],
                True,
            )
        )
    if not args.skip_nonpaper:
        steps.append(("collect_nonpaper_sources", [py, str(SCRIPTS / "collect_nonpaper_sources.py"), str(task_root), *overwrite_flag], False))
    if not args.skip_card_drafts:
        steps.append(("draft_evidence_cards", [py, str(SCRIPTS / "draft_evidence_cards_from_retrieval.py"), str(task_root), *overwrite_flag], True))
    steps.append(("cleanup_legacy_compat_paths", [py, str(SCRIPTS / "cleanup_legacy_compat_paths.py"), str(task_root)], False))

    status: dict[str, object] = {"task_root": str(task_root), "steps": []}
    init_code = ensure_initialized(task_root, args.dry_run)
    status["steps"].append({"name": "initialize", "returncode": init_code})
    if init_code != 0:
        return init_code
    for name, command, required in steps[1:]:
        code = run(command, args.dry_run)
        status["steps"].append({"name": name, "returncode": code, "required": required})
        if code != 0 and required:
            (task_root / "pipeline_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return code

    selected_memo = memo_path(task_root, args.reviewed_memo)
    current_review_status = review_status(task_root)
    can_compile_brief = args.allow_unreviewed_brief or current_review_status == "reviewed"
    if selected_memo and can_compile_brief:
        code = run([py, str(SCRIPTS / "compile_reviewed_memo_to_brief.py"), str(task_root), "--memo", selected_memo.name, *overwrite_flag], args.dry_run)
        status["steps"].append({"name": "compile_agent_brief", "returncode": code, "memo": selected_memo.name, "review_status": current_review_status})
        if code != 0:
            return code
        verify_code = run([py, str(SCRIPTS / "verify_policy_ir_artifacts.py"), str(task_root)], args.dry_run)
        status["steps"].append({"name": "verify_policy_ir_artifacts", "returncode": verify_code})
        if verify_code != 0:
            (task_root / "pipeline_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            return verify_code
    else:
        status["steps"].append(
            {
                "name": "compile_agent_brief",
                "returncode": "skipped",
                "reason": "review gate not satisfied; mark literature_status.md as reviewed or pass --allow-unreviewed-brief for explicit GPT-proxy/user-approved handoff",
                "review_status": current_review_status,
            }
        )

    task_root.mkdir(parents=True, exist_ok=True)
    (task_root / "pipeline_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {task_root / 'pipeline_status.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
