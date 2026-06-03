#!/usr/bin/env python3
"""Generate a shell launch plan from an EGAB benchmark run matrix."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.benchmark_launch_plan.v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--command-template")
    parser.add_argument("--preset", choices=["mlagentbench"])
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--device", default="0")
    parser.add_argument("--agent-type", default="ResearchAgent")
    parser.add_argument("--agent-max-steps", default="50")
    parser.add_argument("--llm-name", default="gpt-4-0125-preview")
    parser.add_argument("--fast-llm-name", default="gpt-3.5-turbo")
    parser.add_argument("--edit-script-llm-name", default="")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def load_matrix(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("matrix must be a JSON object")
    return payload


def format_command(template: str, run: dict[str, Any]) -> str:
    egab_mount_dir = run.get("egab_mount_dir", "")
    egab_mount_arg = f"--egab-mount-dir {shlex.quote(egab_mount_dir)}" if egab_mount_dir else ""
    return template.format(
        benchmark=run["benchmark"],
        benchmark_sh=shlex.quote(run["benchmark"]),
        task=run["task"],
        task_sh=shlex.quote(run["task"]),
        seed=run["seed"],
        arm=run["arm"],
        arm_sh=shlex.quote(run["arm"]),
        workspace=run["workspace"],
        workspace_sh=shlex.quote(run["workspace"]),
        budget=run["budget"],
        budget_sh=shlex.quote(run["budget"]),
        model_backend=run["model_backend"],
        model_backend_sh=shlex.quote(run["model_backend"]),
        agent=run.get("agent", ""),
        agent_sh=shlex.quote(run.get("agent", "")),
        egab_mount_dir=egab_mount_dir,
        egab_mount_dir_sh=shlex.quote(egab_mount_dir) if egab_mount_dir else "",
        egab_mount_arg=egab_mount_arg,
        run_id=run["run_id"],
        run_id_sh=shlex.quote(run["run_id"]),
    )


def build_mlagentbench_template(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    if args.repo_root is None:
        raise ValueError("--repo-root is required when --preset mlagentbench is used")
    repo_root = args.repo_root.expanduser().resolve()
    edit_script_llm_name = args.edit_script_llm_name or args.llm_name
    command_template = (
        f"cd {shlex.quote(str(repo_root))} && "
        "python -u -m MLAgentBench.runner "
        f"--python {shlex.quote(args.python)} "
        "--task {task_sh} "
        f"--device {shlex.quote(str(args.device))} "
        "--log-dir {workspace_sh}/mlagentbench_logs "
        "--work-dir {workspace_sh}/mlagentbench_workspace "
        f"--agent-type {shlex.quote(args.agent_type)} "
        f"--agent-max-steps {shlex.quote(str(args.agent_max_steps))} "
        f"--llm-name {shlex.quote(args.llm_name)} "
        f"--edit-script-llm-name {shlex.quote(edit_script_llm_name)} "
        f"--fast-llm-name {shlex.quote(args.fast_llm_name)} "
        "{egab_mount_arg} "
        "> {workspace_sh}/mlagentbench_runner.log 2>&1"
    )
    return command_template, {"preset": "mlagentbench", "repo_root": str(repo_root)}


def resolve_command_template(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    if args.command_template:
        return args.command_template, {"preset": args.preset or "custom"}
    if args.preset == "mlagentbench":
        return build_mlagentbench_template(args)
    raise ValueError("provide --command-template or use --preset mlagentbench with --repo-root")


def build_plan(matrix: dict[str, Any], command_template: str, metadata: dict[str, Any]) -> dict[str, Any]:
    runs = []
    for run in matrix["runs"]:
        command = format_command(command_template, run)
        runs.append(
            {
                **run,
                "command": command,
            }
        )
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "matrix_path": matrix.get("matrix_path", ""),
        "benchmark": matrix["matched_factors"]["benchmark"],
        "task": matrix["matched_factors"]["task"],
        "seed_set": matrix["matched_factors"]["seed_set"],
        "budget": matrix["matched_factors"]["budget"],
        "command_template": command_template,
        "run_count": len(runs),
        "runs": runs,
        **metadata,
    }


def write_shell(path: Path, plan: dict[str, Any]) -> None:
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        f"# benchmark: {plan['benchmark']}",
        f"# task: {plan['task']}",
        f"# budget: {plan['budget']}",
        "",
    ]
    for run in plan["runs"]:
        lines.extend(
            [
                f'echo "Running {run["run_id"]}"',
                run["command"],
                "",
            ]
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o755)


def write_markdown(path: Path, plan: dict[str, Any]) -> None:
    lines = [
        "# EGAB Benchmark Launch Plan",
        "",
        f"- Benchmark: {plan['benchmark']}",
        f"- Task: {plan['task']}",
        f"- Seeds: {', '.join(str(seed) for seed in plan['seed_set'])}",
        f"- Budget: {plan['budget']}",
        "",
        "| run_id | arm | seed | command |",
        "|---|---|---:|---|",
    ]
    for run in plan["runs"]:
        lines.append(f"| {run['run_id']} | {run['arm']} | {run['seed']} | `{run['command']}` |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    matrix_path = args.matrix.expanduser().resolve()
    if not matrix_path.is_file():
        raise SystemExit(f"matrix not found: {matrix_path}")
    matrix = load_matrix(matrix_path)
    matrix["matrix_path"] = str(matrix_path)
    try:
        command_template, metadata = resolve_command_template(args)
        plan = build_plan(matrix, command_template, metadata)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    json_path = output_dir / "benchmark_launch_plan.json"
    shell_path = output_dir / "benchmark_launch_plan.sh"
    markdown_path = output_dir / "benchmark_launch_plan.md"
    if not args.overwrite:
        for path in [json_path, shell_path, markdown_path]:
            if path.exists():
                raise SystemExit(f"output already exists: {path}")
    json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_shell(shell_path, plan)
    write_markdown(markdown_path, plan)
    print(
        json.dumps(
            {
                "status": "ok",
                "launch_plan_json": str(json_path),
                "launch_plan_sh": str(shell_path),
                "launch_plan_md": str(markdown_path),
                "run_count": plan["run_count"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
