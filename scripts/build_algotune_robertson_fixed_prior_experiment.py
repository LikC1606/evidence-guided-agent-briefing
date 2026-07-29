#!/usr/bin/env python3
"""Assemble the frozen Robertson prior, starter, and Terra execution contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_algotune_robertson_fixed_prior import TASK_ID
from scripts.generate_fixed_prior_arms import ALL_ARMS
from scripts.run_fixed_prior_campaign import (
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-robertson-fixed-prior-terra-v7"
EXECUTION_MODEL = "gpt-5.6-terra"
EXECUTION_REASONING_EFFORT = "medium"


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _tree_sha256(root: Path) -> str:
    records = []
    for path in sorted(value for value in root.rglob("*") if value.is_file()):
        records.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    encoded = json.dumps(
        records, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build(
    *,
    output: Path,
    prior_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    frozen_snapshot = snapshot.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not remote_experiment_root.startswith("/") or ".." in Path(
        remote_experiment_root
    ).parts:
        raise ValueError("remote experiment root must be an absolute safe path")

    prior_audit = _load_json(prior / "FREEZE_AUDIT.json")
    actionability = prior_audit.get("prior_actionability")
    if not isinstance(actionability, dict) or actionability.get("status") != "ready":
        reasons = actionability.get("reasons", []) if isinstance(actionability, dict) else []
        raise ValueError(
            "prior is not actionable for a probability-effect experiment: "
            + ", ".join(str(value) for value in reasons)
        )
    snapshot_manifest = _load_json(frozen_snapshot / "build_manifest.json")
    if prior_audit.get("task_id") != TASK_ID:
        raise ValueError("prior task ID mismatch")
    if snapshot_manifest.get("task_id") != TASK_ID:
        raise ValueError("snapshot task ID mismatch")
    evaluator_hash = snapshot_manifest.get("evaluator_sha256")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("snapshot evaluator hash is invalid")
    if (
        frozen_snapshot / "owner_eval" / "starter.py"
    ).read_bytes() != (frozen_snapshot / "agent_seed" / "solver.py").read_bytes():
        raise ValueError("agent starter does not match owner starter")

    workspace = root / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(frozen_snapshot / "agent_seed", workspace)
    contract = _load_json(workspace / "task_contract.json")
    required_contract = {
        "task_id": TASK_ID,
        "allowed_edit_surface": ["solver.py"],
        "metric_key": "mean_speedup",
        "metric_direction": "increase",
        "primary_metrics": ["mean_speedup"],
    }
    for key, expected in required_contract.items():
        if contract.get(key) != expected:
            raise ValueError(f"workspace task contract mismatch: {key}")

    arm_root = root / "arms" / TASK_ID
    for arm in ALL_ARMS:
        source = prior / "arms" / arm
        manifest = _load_json(source / "arm_manifest.json")
        if manifest.get("task_id") != TASK_ID or manifest.get("arm") != arm:
            raise ValueError(f"frozen arm mismatch: {arm}")
        shutil.copytree(source, arm_root / arm)

    execution = {
        "contract_version": "egab.fixed_prior_execution.v1",
        "protocol_id": PROTOCOL_ID,
        "task_ids": [TASK_ID],
        "arms": list(ALL_ARMS),
        "baseline_metric": {TASK_ID: 1.0},
        "evaluator_sha256": {TASK_ID: evaluator_hash},
        "evidence_snapshot_sha256": prior_audit["evidence_snapshot_sha256"],
        "execution_model": EXECUTION_MODEL,
        "execution_reasoning_effort": EXECUTION_REASONING_EFFORT,
        "runner_code_sha256": _runner_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "formal_rounds": 2,
        "formal_phase": "confirmatory",
        "formal_replicate_id": 20260719,
        "model_sampling_seed": None,
        "automatic_retry": False,
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.fixed_prior_experiment_build.v1",
        "status": "ok",
        "task_id": TASK_ID,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_sha256": {arm: _tree_sha256(arm_root / arm) for arm in ALL_ARMS},
        "evaluator_sha256": evaluator_hash,
        "evidence_snapshot_sha256": prior_audit["evidence_snapshot_sha256"],
        "runner_code_sha256": execution["runner_code_sha256"],
        "prompt_template_sha256": execution["prompt_template_sha256"],
        "starter_matches_owner": True,
    }
    atomic_write_json(root / "BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--prior-root", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--remote-experiment-root", required=True)
    args = parser.parse_args(argv)
    report = build(
        output=args.output,
        prior_root=args.prior_root,
        snapshot=args.snapshot,
        remote_experiment_root=args.remote_experiment_root,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
