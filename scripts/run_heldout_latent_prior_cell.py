"""Launch one frozen held-out latent-prior cell through the local Codex stack."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from scripts.run_latent_prior_campaign import (
    LatentPriorCampaignResources,
    LatentPriorCell,
    run_cell,
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def build_cell_and_resources(
    *,
    experiment_root: Path,
    task_id: str,
    framework: str,
    arm: str,
    seed: int,
    rounds: int,
    phase: str,
    counted: bool,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_root: Path,
    deepscientist_home_template: Path,
    autoresearch_root: Path,
    remote_experiment_root: str | None,
    agent_timeout_seconds: int,
    remote_timeout_seconds: int,
    attempt: int,
) -> tuple[LatentPriorCell, LatentPriorCampaignResources]:
    root = experiment_root.expanduser().resolve()
    execution = _load_json(root / "execution_manifest.json")
    task_ids = execution.get("task_ids")
    if not isinstance(task_ids, list) or task_id not in task_ids:
        raise ValueError(f"task is not frozen in the execution manifest: {task_id}")
    frozen_arms = execution.get("arms")
    if not isinstance(frozen_arms, list) or arm not in frozen_arms:
        raise ValueError(f"arm is not frozen in the execution manifest: {arm}")

    contract = _load_json(root / "tasks" / task_id / "workspace_seed" / "task_contract.json")
    allowed = contract.get("allowed_edit_surface")
    if not isinstance(allowed, list) or not all(isinstance(value, str) for value in allowed):
        raise ValueError("task contract requires allowed_edit_surface")
    metric_key = contract.get("metric_key")
    if not isinstance(metric_key, str) or not metric_key:
        raise ValueError("task contract requires metric_key")
    baseline = execution.get("baseline_rmse")
    evaluator = execution.get("evaluator_sha256")
    if not isinstance(baseline, dict) or task_id not in baseline:
        raise ValueError("execution manifest is missing the task baseline")
    if not isinstance(evaluator, dict) or task_id not in evaluator:
        raise ValueError("execution manifest is missing the evaluator hash")

    if attempt < 1:
        raise ValueError("attempt must be positive")
    cell_id = (
        f"{phase}|counted={str(counted).lower()}|{task_id}|{framework}|"
        f"{arm}|seed={seed}|rounds={rounds}|attempt={attempt}"
    )
    cell = LatentPriorCell(
        cell_id=cell_id,
        task_id=task_id,
        framework=framework,
        arm=arm,
        seed=seed,
        rounds=rounds,
        phase=phase,
        allowed_edit_surface=tuple(allowed),
        metric_key=metric_key,
        baseline_metric=float(baseline[task_id]),
        evaluator_sha256=str(evaluator[task_id]),
        counted=counted,
    )
    resources = LatentPriorCampaignResources(
        campaign_root=root / "campaigns" / phase,
        workspace_seed=root / "tasks" / task_id / "workspace_seed",
        arm_bundle=root / "arms" / task_id / arm,
        codex_binary=codex_binary.expanduser().resolve(),
        execution_codex_home=execution_codex_home.expanduser().resolve(),
        python=python.expanduser().resolve(),
        deepscientist_src=deepscientist_src.expanduser().resolve(),
        deepscientist_home_root=deepscientist_home_root.expanduser().resolve(),
        deepscientist_home_template=deepscientist_home_template.expanduser().resolve(),
        autoresearch_root=autoresearch_root.expanduser().resolve(),
        remote_experiment_root=(
            remote_experiment_root
            or str(execution.get("remote_experiment_root") or "")
        ),
        agent_timeout_seconds=agent_timeout_seconds,
        remote_timeout_seconds=remote_timeout_seconds,
    )
    if not resources.remote_experiment_root.startswith("/"):
        raise ValueError("remote experiment root must be absolute")
    return cell, resources


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--framework", required=True, choices=["deepscientist", "autoresearch"])
    parser.add_argument("--arm", required=True, choices=["NATIVE", "UNWEIGHTED", "CORRECT", "PERMUTED"])
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--phase", choices=["smoke", "confirmatory"], default="smoke")
    parser.add_argument("--counted", action="store_true")
    parser.add_argument("--codex-binary", required=True, type=Path)
    parser.add_argument("--execution-codex-home", required=True, type=Path)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--deepscientist-src", required=True, type=Path)
    parser.add_argument("--deepscientist-home-root", required=True, type=Path)
    parser.add_argument("--deepscientist-home-template", required=True, type=Path)
    parser.add_argument("--autoresearch-root", required=True, type=Path)
    parser.add_argument("--remote-experiment-root")
    parser.add_argument("--agent-timeout-seconds", type=int, default=900)
    parser.add_argument("--remote-timeout-seconds", type=int, default=180)
    parser.add_argument("--max-new-rounds", type=int)
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cell, resources = build_cell_and_resources(
        experiment_root=args.experiment_root,
        task_id=args.task_id,
        framework=args.framework,
        arm=args.arm,
        seed=args.seed,
        rounds=args.rounds,
        phase=args.phase,
        counted=args.counted,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        deepscientist_src=args.deepscientist_src,
        deepscientist_home_root=args.deepscientist_home_root,
        deepscientist_home_template=args.deepscientist_home_template,
        autoresearch_root=args.autoresearch_root,
        remote_experiment_root=args.remote_experiment_root,
        agent_timeout_seconds=args.agent_timeout_seconds,
        remote_timeout_seconds=args.remote_timeout_seconds,
        attempt=args.attempt,
    )
    if args.dry_run:
        print(
            json.dumps(
                {"status": "dry_run", "cell": asdict(cell), "resources": asdict(resources)},
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )
        return 0
    report = run_cell(cell, resources, max_new_rounds=args.max_new_rounds)
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if report.get("status") in {"running", "complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
