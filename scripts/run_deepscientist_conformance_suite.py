#!/usr/bin/env python3
"""Run a public-only DeepScientist artifact-conformance suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_deepscientist_conformance import (
    SUITE_CONTRACT,
    audit_conformance,
)
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    run_fixed_cell,
)
from scripts.run_task_belief_agent_round import StageInvocationResult
from scripts.task_prior_contracts import atomic_write_json


EVALUATOR_SHA256 = "0" * 64


def _public_only_validation(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    stage: str,
) -> StageInvocationResult:
    """Execute the public validity check and attach a non-efficacy placeholder."""
    if stage != "public-validation":
        raise ValueError("conformance validator only accepts public-validation")
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return StageInvocationResult(
            124,
            str(exc.stdout or ""),
            str(exc.stderr or ""),
            True,
        )
    if result.returncode != 0:
        return StageInvocationResult(
            result.returncode,
            result.stdout,
            result.stderr,
            False,
        )
    return StageInvocationResult(
        0,
        json.dumps(
            {
                "status": "ok",
                "submission_valid": True,
                "roc_auc": 0.0,
                "purpose": "execution_conformance_only",
            },
            ensure_ascii=True,
            sort_keys=True,
        ),
        result.stderr,
        False,
    )


def _run_public_only_agent(job: Any) -> dict[str, Any]:
    return run_fixed_prior_agent_round(job, validate=_public_only_validation)


def _public_only_no_score(plan: FixedPriorEvaluationPlan) -> dict[str, object]:
    """Freeze artifacts without invoking any owner or hidden evaluator."""
    return {
        "status": "ok",
        "purpose": "execution_conformance_only",
        "public_only": True,
        "hidden_evaluator_invocations": 0,
        "metric_key": plan.metric_key,
        "metric_value": 0.0,
        "evaluator_sha256": plan.evaluator_sha256,
    }


def run_suite(
    *,
    output: Path,
    workspace_seed: Path,
    arm_bundle: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    autoresearch_root: Path,
    task_id: str,
    cell_count: int,
    workers: int,
) -> dict[str, object]:
    if cell_count <= 0 or workers <= 0:
        raise ValueError("cell count and workers must be positive")
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    campaign_root = root / "campaign"
    resources = FixedPriorCampaignResources(
        campaign_root=campaign_root,
        workspace_seed=workspace_seed.expanduser().resolve(),
        arm_bundle=arm_bundle.expanduser().resolve(),
        codex_binary=codex_binary.expanduser().resolve(),
        execution_codex_home=execution_codex_home.expanduser().resolve(),
        python=python.expanduser().resolve(),
        deepscientist_src=deepscientist_src.expanduser().resolve(),
        deepscientist_home_root=root / "deepscientist_homes",
        deepscientist_home_template=deepscientist_home_template.expanduser().resolve(),
        autoresearch_root=autoresearch_root.expanduser().resolve(),
        remote_experiment_root="public-only-conformance-no-remote-evaluator",
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
    )
    cells = [
        FixedPriorCell(
            cell_id=f"deepscientist-conformance-{index + 1:03d}",
            task_id=task_id,
            framework="deepscientist",
            arm="LITERATURE_PRIOR",
            seed=index + 1,
            rounds=1,
            phase="development",
            allowed_edit_surface=("method.py",),
            metric_key="roc_auc",
            baseline_metric=0.0,
            evaluator_sha256=EVALUATOR_SHA256,
            counted=False,
        )
        for index in range(cell_count)
    ]
    manifest_rows: list[dict[str, str]] = []
    for cell in cells:
        digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
        round_root = campaign_root / f"cell-{digest}" / "rounds" / "round_001"
        manifest_rows.append(
            {
                "cell_id": cell.cell_id,
                "status_path": str(
                    (round_root / "fixed_prior_agent_round_status.json").relative_to(root)
                ),
                "artifact_root": str(round_root.relative_to(root)),
            }
        )
    manifest = {
        "contract_version": SUITE_CONTRACT,
        "status": "frozen_before_public_only_dry_runs",
        "framework": "deepscientist",
        "purpose": "execution_conformance_only_not_agent_efficacy",
        "public_only": True,
        "hidden_evaluator_invocations": 0,
        "task_id": task_id,
        "arm": "LITERATURE_PRIOR",
        "cell_count": len(cells),
        "cells": manifest_rows,
    }
    manifest_path = root / "DEEPSCIENTIST_CONFORMANCE_SUITE.json"
    atomic_write_json(manifest_path, manifest)

    statuses: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(workers, cell_count)) as executor:
        futures = {
            executor.submit(
                run_fixed_cell,
                cell,
                resources,
                agent=_run_public_only_agent,
                evaluate=_public_only_no_score,
            ): cell
            for cell in cells
        }
        for future in as_completed(futures):
            cell = futures[future]
            try:
                status = future.result()
            except Exception as exc:
                status = {
                    "cell_id": cell.cell_id,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            statuses.append(status)
            print(
                json.dumps(
                    {
                        "cell_id": cell.cell_id,
                        "status": status.get("status"),
                        "completed": len(statuses),
                        "total": len(cells),
                    },
                    ensure_ascii=True,
                    sort_keys=True,
                ),
                flush=True,
            )
    atomic_write_json(
        root / "DEEPSCIENTIST_CONFORMANCE_RUN_STATUS.json",
        {
            "status": "terminal",
            "cell_count": len(cells),
            "complete_count": sum(row.get("status") == "complete" for row in statuses),
            "failed_count": sum(row.get("status") != "complete" for row in statuses),
            "cells": sorted(statuses, key=lambda row: str(row.get("cell_id") or "")),
        },
    )
    gate = audit_conformance(manifest_path)
    atomic_write_json(root / "DEEPSCIENTIST_CONFORMANCE_GATE.json", gate)
    return gate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workspace-seed", type=Path, required=True)
    parser.add_argument("--arm-bundle", type=Path, required=True)
    parser.add_argument("--codex-binary", type=Path, required=True)
    parser.add_argument("--execution-codex-home", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--deepscientist-src", type=Path, required=True)
    parser.add_argument("--deepscientist-home-template", type=Path, required=True)
    parser.add_argument("--autoresearch-root", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--cell-count", type=int, default=20)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args(argv)
    gate = run_suite(
        output=args.output,
        workspace_seed=args.workspace_seed,
        arm_bundle=args.arm_bundle,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        deepscientist_src=args.deepscientist_src,
        deepscientist_home_template=args.deepscientist_home_template,
        autoresearch_root=args.autoresearch_root,
        task_id=args.task_id,
        cell_count=args.cell_count,
        workers=args.workers,
    )
    print(json.dumps(gate, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if gate["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
