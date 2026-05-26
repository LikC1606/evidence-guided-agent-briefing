#!/usr/bin/env python3
"""Small command dispatcher for Evidence-Guided Agent Briefing."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable

COMMANDS = {
    "brief": "scripts/run_default_briefing_pipeline.py",
    "validate": "scripts/validate_egab_contracts.py",
    "safety": "scripts/check_release_safety.py",
    "routes": "scripts/analyze_route_trajectory.py",
    "curate": "scripts/curate_valid_runs.py",
    "diagnose": "scripts/diagnose_egab_failures.py",
}


def command_path(name: str) -> Path:
    return ROOT / COMMANDS[name]


def run_script(name: str, args: list[str]) -> int:
    script = command_path(name)
    command = [PYTHON, str(script), *args]
    return subprocess.run(command, cwd=ROOT).returncode


def parse_init_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize an EGAB task directory.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--decision", required=True)
    parser.add_argument("--benchmark", default="")
    parser.add_argument("--metric", default="")
    parser.add_argument("--budget", default="")
    parser.add_argument("--task-regime", default="")
    parser.add_argument("--allowed-edit", action="append", default=[])
    parser.add_argument("--forbidden-edit", action="append", default=[])
    parser.add_argument("--success-rule", default="")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def init_task(argv: list[str]) -> int:
    args = parse_init_args(argv)
    task_root = args.task_root.expanduser().resolve()
    base_dir = task_root.parent
    slug = task_root.name
    if not slug or not all(char.islower() or char.isdigit() or char == "-" for char in slug):
        print("task_root basename must use lowercase letters, digits, and hyphens only", file=sys.stderr)
        return 2
    bootstrap = subprocess.run(
        ["bash", str(ROOT / "scripts" / "init_task_bootstrap.sh"), slug, str(base_dir)],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if bootstrap.returncode != 0:
        if bootstrap.stdout:
            print(bootstrap.stdout, end="")
        if bootstrap.stderr:
            print(bootstrap.stderr, end="", file=sys.stderr)
        return bootstrap.returncode
    task_context_path = task_root / "task_context.json"
    if task_context_path.exists() and not args.overwrite:
        context = read_json(task_context_path)
    else:
        context = {}
    context.update(
        {
            "schema_version": 1,
            "task_objective": args.objective,
            "decision": args.decision,
            "benchmark": args.benchmark,
            "metric": args.metric,
            "budget": args.budget,
            "task_regime": args.task_regime,
            "allowed_edits": args.allowed_edit,
            "forbidden_edits": args.forbidden_edit,
            "desired_brief_style": "compact executable route policy grounded in reviewed memo",
            "success_rule": args.success_rule,
        }
    )
    write_json(task_context_path, context)
    project_context_path = task_root / "project_context.md"
    if args.objective and project_context_path.is_file():
        text = project_context_path.read_text(encoding="utf-8")
        marker = "## Task objective\n\n"
        replacement = f"## Task objective\n\n- {args.objective}\n"
        if marker in text and "<what the downstream agent is trying to improve or decide>" in text:
            text = text.replace(
                "## Task objective\n\n- <what the downstream agent is trying to improve or decide>",
                replacement.rstrip(),
            )
            project_context_path.write_text(text, encoding="utf-8")
    payload = {
        "status": "initialized",
        "task_root": str(task_root),
        "task_context": str(task_context_path),
        "project_context": str(project_context_path),
        "memo_for_review": str(task_root / "memo_for_review.md"),
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def run_check(name: str, command: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    payload: dict[str, Any] = {
        "name": name,
        "command": command,
        "returncode": result.returncode,
        "status": "ok" if result.returncode == 0 else "failed",
    }
    if result.returncode != 0:
        payload["stderr"] = result.stderr[-4000:]
    return payload


def self_test() -> int:
    checks = [
        run_check("doctor", [PYTHON, str(ROOT / "egab.py"), "doctor"]),
        run_check(
            "minimal_example_validate",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "validate",
                "--policy-ir",
                "examples/minimal/task/policy_ir.json",
                "--route-summary",
                "examples/minimal/expected/route_trajectory_summary.json",
                "--valid-run-summary",
                "examples/minimal/expected/valid_run_summary.json",
                "--valid-run-csv",
                "examples/minimal/expected/main_valid_runs.csv",
                "--failure-diagnosis",
                "examples/minimal/expected/failure_diagnosis.json",
                "--experiment-protocol",
                "examples/minimal/expected/experiment_protocol.json",
            ],
        ),
        run_check("doc_links", [PYTHON, str(ROOT / "scripts" / "check_doc_links.py")]),
        run_check("repository_manifest", [PYTHON, str(ROOT / "scripts" / "check_repository_manifest.py")]),
        run_check("release_safety", [PYTHON, str(ROOT / "scripts" / "check_release_safety.py")]),
    ]
    status = "ok" if all(check["status"] == "ok" for check in checks) else "failed"
    print(json.dumps({"status": status, "checks": checks}, ensure_ascii=False, sort_keys=True))
    return 0 if status == "ok" else 1


def doctor() -> int:
    payload = {
        "status": "ok",
        "version": VERSION,
        "root": str(ROOT),
        "commands": {"init": "egab.py init", "self-test": "egab.py self-test", **COMMANDS},
        "missing_scripts": [
            script for script in COMMANDS.values() if not (ROOT / script).is_file()
        ],
    }
    if payload["missing_scripts"]:
        payload["status"] = "failed"
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="store_true", help="Print EGAB CLI version.")
    parser.add_argument("command", nargs="?", choices=["doctor", "self-test", "init", *COMMANDS])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"egab {VERSION}")
        return 0
    if args.command == "doctor":
        return doctor()
    if args.command == "init":
        return init_task(args.args)
    if args.command == "self-test":
        return self_test()
    if args.command in COMMANDS:
        return run_script(args.command, args.args)
    print("No command supplied. Run `egab.py --help`.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
