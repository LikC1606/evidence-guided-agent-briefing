#!/usr/bin/env python3
"""Run one owner-controlled task-prior evaluator outside the agent workspace."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


TASKS = {
    "opt-for-pinns-optimizer-selection",
    "miro-multishape-clustering",
    "walt-tool-routing",
}
PHASES = {"smoke", "confirmatory"}


@dataclass(frozen=True)
class EvaluatorLaunch:
    command: list[str]
    cwd: Path
    environment: dict[str, str]


def _inside(path: Path, root: Path, error: str) -> Path:
    resolved = path.expanduser().resolve()
    try:
        resolved.relative_to(root.expanduser().resolve())
    except ValueError as exc:
        raise ValueError(error) from exc
    return resolved


def _require_files(paths: list[Path]) -> None:
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise ValueError(f"evaluator input is missing: {missing}")


def build_evaluator_command(
    *,
    task_id: str,
    phase: str,
    experiment_root: Path,
    owner_evaluator_root: Path,
    workspace: Path,
    output_dir: Path,
) -> EvaluatorLaunch:
    if task_id not in TASKS:
        raise ValueError(f"unsupported task: {task_id}")
    if phase not in PHASES:
        raise ValueError(f"unsupported phase: {phase}")
    experiment = experiment_root.expanduser().resolve()
    owner = _inside(
        owner_evaluator_root,
        experiment / "snapshots",
        "owner evaluator must be inside experiment snapshots",
    )
    work = _inside(
        workspace,
        experiment / "jobs",
        "workspace must be inside experiment jobs",
    )
    output = _inside(
        output_dir,
        experiment / "results",
        "output directory must be inside experiment results",
    )
    scorer = owner / "scorer.py"
    environment: dict[str, str] = {}

    if task_id == "opt-for-pinns-optimizer-selection":
        cases = owner / ("cases/dev_cases.json" if phase == "smoke" else "private/hidden_cases.json")
        method = work / "method.py"
        repo = owner / "repo"
        _require_files([scorer, cases, method, repo / "src/models.py"])
        command = [
            sys.executable,
            str(scorer),
            "--method",
            str(method),
            "--cases",
            str(cases),
            "--out",
            str(output),
        ]
        environment["OPT_FOR_PINNS_REPO"] = str(repo)
    elif task_id == "miro-multishape-clustering":
        method = work / "repo/egab_miro_method.py"
        data = work / "repo/multishape/data/validation_data.csv"
        _require_files([scorer, method, data])
        command = [
            sys.executable,
            str(scorer),
            "--repo",
            str(work / "repo"),
            "--out",
            str(output),
        ]
    else:
        method = work / "repo/egab_walt_method.py"
        catalog = work / "repo/walt_tool_catalog.json"
        split_names = (
            ["dev_cases.json"]
            if phase == "smoke"
            else ["dev_cases.json", "hidden_paraphrase_cases.json", "stress_cases.json"]
        )
        _require_files([scorer, method, catalog, *(owner / "splits" / name for name in split_names)])
        command = [
            sys.executable,
            str(scorer),
            "--repo",
            str(work / "repo"),
            "--split",
            "dev" if phase == "smoke" else "all",
            "--out",
            str(output),
        ]
    return EvaluatorLaunch(command=command, cwd=owner, environment=environment)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True, choices=sorted(TASKS))
    parser.add_argument("--phase", required=True, choices=sorted(PHASES))
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    launch = build_evaluator_command(
        task_id=args.task_id,
        phase=args.phase,
        experiment_root=args.experiment_root,
        owner_evaluator_root=args.owner_evaluator_root,
        workspace=args.workspace,
        output_dir=args.output_dir,
    )
    environment = dict(os.environ)
    environment.update(launch.environment)
    completed = subprocess.run(launch.command, cwd=launch.cwd, env=environment, check=False)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
