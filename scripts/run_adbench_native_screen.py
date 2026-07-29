#!/usr/bin/env python3
"""Prepare and run one public-only ADBench NATIVE headroom screen."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_fixed_prior_arms import ARM_CONTRACT
from scripts.run_fixed_prior_agent_round import (
    FIXED_PRIOR_EXECUTION_MODEL,
    FIXED_PRIOR_REASONING_EFFORT,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


PUBLIC_PROMOTION_THRESHOLD = 0.01


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def prepare_native_screen(
    *, output: Path, snapshot: Path, task_id: str, protocol_id: str, attempt: int = 1
) -> dict[str, Any]:
    if attempt < 1:
        raise ValueError("native screen attempt must be positive")
    root = output.expanduser().resolve()
    frozen = snapshot.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    build = _load(frozen / "build_manifest.json")
    if build.get("task_id") != task_id:
        raise ValueError("ADBench snapshot task mismatch")
    baseline = build.get("baseline_metric")
    evaluator_hash = build.get("evaluator_sha256")
    if not isinstance(baseline, dict) or not isinstance(
        baseline.get("public"), (int, float)
    ):
        raise ValueError("ADBench public baseline is missing")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("ADBench evaluator hash is invalid")
    metric_key = str(build.get("metric_key", "average_precision"))
    metric_direction = str(build.get("metric_direction", "increase"))
    if metric_direction not in {"increase", "decrease"}:
        raise ValueError("native screen metric direction is invalid")
    saturation_threshold = build.get(
        "native_ceiling_threshold"
        if metric_direction == "increase"
        else "native_saturation_threshold"
    )
    if not isinstance(saturation_threshold, (int, float)):
        raise ValueError("native screen saturation threshold is missing")
    if not (frozen / "agent_seed" / "method.py").is_file():
        raise ValueError("ADBench agent seed is incomplete")

    workspace = root / "tasks" / task_id / "workspace_seed"
    shutil.copytree(frozen / "agent_seed", workspace)
    contract = _load(workspace / "task_contract.json")
    if contract.get("task_id") != task_id:
        raise ValueError("ADBench task contract mismatch")
    contract["round_budget"] = 1
    contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD
    atomic_write_json(workspace / "task_contract.json", contract)
    with (workspace / "program.md").open(
        "a", encoding="utf-8", newline="\n"
    ) as stream:
        stream.write(
            "\nThis frozen headroom screen allows exactly one Agent research round. "
            "No evidence packet or task-start prior is available. Hidden evaluation "
            "is disabled during screening.\n"
        )

    arm = root / "arms" / task_id / "NATIVE"
    atomic_write_json(
        arm / "arm_manifest.json",
        {
            "contract_version": ARM_CONTRACT,
            "task_id": task_id,
            "arm": "NATIVE",
            "evidence_enabled": False,
            "prior_enabled": False,
            "prior_timing": "none",
            "probability_mode": "none",
            "evidence_packet_sha256": None,
            "factor_text_sha256": None,
            "prior_actionability": None,
            "proposal_space": "open",
            "online_prior_update": False,
            "model_calls_per_round": 1,
            "files": [],
        },
    )
    screen = {
        "contract_version": "egab.native_public_screen.v1",
        "protocol_id": protocol_id,
        "task_id": task_id,
        "framework": "autoresearch",
        "arm": "NATIVE",
        "rounds": 1,
        "attempt": attempt,
        "metric_key": metric_key,
        "metric_direction": metric_direction,
        "baseline_public_metric": float(baseline["public"]),
        "evaluator_sha256": evaluator_hash,
        "minimum_improvement": float(build.get("minimum_native_improvement", 0.02)),
        "saturation_threshold": float(saturation_threshold),
        "model": FIXED_PRIOR_EXECUTION_MODEL,
        "reasoning_effort": FIXED_PRIOR_REASONING_EFFORT,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
    }
    atomic_write_json(root / "SCREEN_CONTRACT.json", screen)
    return screen


def run_native_screen(
    *,
    screen_root: Path,
    remote_experiment_root: str,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    deepscientist_home_root: Path,
    autoresearch_root: Path,
) -> dict[str, Any]:
    root = screen_root.expanduser().resolve()
    screen = _load(root / "SCREEN_CONTRACT.json")
    if screen.get("hidden_evaluation_allowed") is not False:
        raise ValueError("native screen must remain public-only")
    task_id = str(screen["task_id"])
    protocol_id = str(screen["protocol_id"])
    attempt = int(screen.get("attempt", 1))
    if attempt < 1:
        raise ValueError("native screen attempt must be positive")
    cell = FixedPriorCell(
        cell_id=(
            f"{protocol_id}|development|counted=false|{task_id}|autoresearch|"
            f"NATIVE|replicate_id=1|rounds=1|attempt={attempt}"
        ),
        task_id=task_id,
        framework="autoresearch",
        arm="NATIVE",
        seed=1,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key=str(screen["metric_key"]),
        baseline_metric=float(screen["baseline_public_metric"]),
        evaluator_sha256=str(screen["evaluator_sha256"]),
        counted=False,
    )
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / task_id / "workspace_seed",
        arm_bundle=root / "arms" / task_id / "NATIVE",
        codex_binary=codex_binary,
        execution_codex_home=execution_codex_home,
        python=python,
        deepscientist_src=deepscientist_src,
        deepscientist_home_root=deepscientist_home_root,
        deepscientist_home_template=deepscientist_home_template,
        autoresearch_root=autoresearch_root,
        remote_experiment_root=remote_experiment_root,
        remote_job_namespace=root.parent.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    return run_fixed_cell(cell, resources)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--snapshot", type=Path, required=True)
    prepare.add_argument("--task-id", required=True)
    prepare.add_argument("--protocol-id", required=True)
    prepare.add_argument("--attempt", type=int, default=1)
    run = commands.add_parser("run")
    run.add_argument("--screen-root", type=Path, required=True)
    run.add_argument("--remote-experiment-root", required=True)
    run.add_argument("--codex-binary", type=Path, required=True)
    run.add_argument("--execution-codex-home", type=Path, required=True)
    run.add_argument("--python", type=Path, required=True)
    run.add_argument("--deepscientist-src", type=Path, required=True)
    run.add_argument("--deepscientist-home-template", type=Path, required=True)
    run.add_argument("--deepscientist-home-root", type=Path, required=True)
    run.add_argument("--autoresearch-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare_native_screen(
            output=args.output,
            snapshot=args.snapshot,
            task_id=args.task_id,
            protocol_id=args.protocol_id,
            attempt=args.attempt,
        )
    else:
        report = run_native_screen(
            screen_root=args.screen_root,
            remote_experiment_root=args.remote_experiment_root,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            deepscientist_src=args.deepscientist_src,
            deepscientist_home_template=args.deepscientist_home_template,
            deepscientist_home_root=args.deepscientist_home_root,
            autoresearch_root=args.autoresearch_root,
        )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report.get("status", "ok") in {"ok", "complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
