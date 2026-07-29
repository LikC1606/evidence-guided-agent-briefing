#!/usr/bin/env python3
"""Run a resume-safe EGAB V15 multi-round campaign cell."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.egab_v15 import validate_benchmark_admission
from scripts.generate_predictive_prior_v15_arms import (
    V15_ARM_CONTRACT,
    validate_predictive_prior_v15_arm_manifest,
)
from scripts.run_fixed_prior_campaign import (
    AgentRunner,
    EvaluationRunner,
    FixedPriorCampaignResources,
    FixedPriorCell,
    evaluate_remote_round,
    run_fixed_cell,
)


PredictivePriorV15Cell = FixedPriorCell
PredictivePriorV15CampaignResources = FixedPriorCampaignResources


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def validate_v15_campaign_cell(
    cell: PredictivePriorV15Cell,
    resources: PredictivePriorV15CampaignResources,
) -> None:
    if cell.rounds < 3:
        raise ValueError("V15 efficacy cells require at least three rounds")
    bundle = resources.arm_bundle.expanduser().resolve()
    manifest = _load_object(bundle / "arm_manifest.json")
    if manifest.get("contract_version") != V15_ARM_CONTRACT:
        raise ValueError("V15 campaign requires an egab.predictive_prior_arm.v3 bundle")
    manifest_errors = validate_predictive_prior_v15_arm_manifest(manifest)
    if manifest_errors:
        raise ValueError("; ".join(manifest_errors))
    if manifest.get("task_id") != cell.task_id or manifest.get("arm") != cell.arm:
        raise ValueError("V15 campaign cell identity does not match its arm bundle")
    admission = _load_object(bundle / "benchmark_admission.json")
    admission_errors = validate_benchmark_admission(
        admission, task_root=resources.workspace_seed
    )
    if admission_errors or admission.get("status") != "admitted":
        raise ValueError("; ".join(admission_errors or ["V15 benchmark is not admitted"]))
    if int(admission.get("planned_rounds", 0)) < cell.rounds:
        raise ValueError("V15 cell exceeds the admitted round budget")


def run_predictive_prior_v15_cell(
    cell: PredictivePriorV15Cell,
    resources: PredictivePriorV15CampaignResources,
    *,
    agent: AgentRunner | None = None,
    evaluate: EvaluationRunner = evaluate_remote_round,
    max_new_rounds: int | None = None,
) -> dict[str, Any]:
    validate_v15_campaign_cell(cell, resources)
    return run_fixed_cell(
        cell,
        resources,
        agent=agent,
        evaluate=evaluate,
        max_new_rounds=max_new_rounds,
    )
