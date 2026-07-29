#!/usr/bin/env python3
"""Run one EGAB V15 open-space predictive-prior round."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.generate_predictive_prior_v15_arms import (
    V15_ARM_CONTRACT,
    validate_predictive_prior_v15_arm_manifest,
)
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_task_belief_agent_round import (
    StageInvoker,
    TaskBeliefAgentRound,
    invoke_subprocess,
)


def _v15_manifest(bundle: Path) -> dict[str, Any]:
    path = bundle.expanduser().resolve() / "arm_manifest.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("contract_version") != V15_ARM_CONTRACT:
        raise ValueError("V15 runner requires an egab.predictive_prior_arm.v3 bundle")
    errors = validate_predictive_prior_v15_arm_manifest(payload)
    if errors:
        raise ValueError("; ".join(errors))
    return payload


def run_predictive_prior_v15_agent_round(
    job: TaskBeliefAgentRound,
    *,
    invoke: StageInvoker = invoke_subprocess,
    validate: StageInvoker = invoke_subprocess,
    stage_cooldown_seconds: float = 0.0,
) -> dict[str, Any]:
    manifest = _v15_manifest(job.treatment_bundle)
    if manifest.get("task_id") != job.task_id or manifest.get("arm") != job.arm:
        raise ValueError("V15 job identity does not match its frozen arm bundle")
    return run_fixed_prior_agent_round(
        job,
        invoke=invoke,
        validate=validate,
        stage_cooldown_seconds=stage_cooldown_seconds,
    )
