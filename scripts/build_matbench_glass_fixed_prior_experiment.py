#!/usr/bin/env python3
"""Assemble the Matbench glass V8 fixed-prior public experiment."""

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

from scripts.build_matbench_glass_canary import TASK_ID
from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks
from scripts.run_fixed_prior_campaign import _prompt_template_sha256, _runner_code_sha256
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-matbench-glass-fixed-prior-terra-v8.1"
PUBLIC_PROMOTION_THRESHOLD = 0.01
FORMAL_AGENT_ROUNDS = 1
RANDOMIZATION_SEED = 20260719
PUBLIC_ARMS = (
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)
REPLICATE_IDS = ("1", "2", "3")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _tree_sha256(root: Path) -> str:
    rows = [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted(value for value in root.rglob("*") if value.is_file())
    ]
    encoded = json.dumps(
        rows, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build(
    *, output: Path, prior_root: Path, snapshot: Path, remote_experiment_root: str
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    frozen = snapshot.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not remote_experiment_root.startswith("/") or ".." in Path(
        remote_experiment_root
    ).parts:
        raise ValueError("remote experiment root must be an absolute safe path")

    prior_audit = _load(prior / "FREEZE_AUDIT.json")
    actionability = prior_audit.get("prior_actionability")
    if not isinstance(actionability, dict) or actionability.get("status") != "ready":
        raise ValueError("prior is not actionable")
    snapshot_manifest = _load(frozen / "build_manifest.json")
    if prior_audit.get("task_id") != TASK_ID or snapshot_manifest.get("task_id") != TASK_ID:
        raise ValueError("task identity mismatch")
    if snapshot_manifest.get("hidden_fold") != 4 or snapshot_manifest.get("public_fold") != 3:
        raise ValueError("formal Glass experiment requires hidden fold 4 and public fold 3")
    if snapshot_manifest.get("training_folds") != [0, 1, 2]:
        raise ValueError("formal Glass experiment requires training folds 0, 1, and 2")
    evaluator_hash = snapshot_manifest.get("evaluator_sha256")
    baseline = snapshot_manifest.get("baseline_metric")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("snapshot evaluator hash is invalid")
    if not isinstance(baseline, dict) or not isinstance(
        baseline.get("public"), (int, float)
    ):
        raise ValueError("snapshot public baseline is missing")
    if (frozen / "owner_eval" / "starter.py").read_bytes() != (
        frozen / "agent_seed" / "method.py"
    ).read_bytes():
        raise ValueError("agent starter does not match owner starter")

    workspace = root / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(frozen / "agent_seed", workspace)
    contract = _load(workspace / "task_contract.json")
    required = {
        "allowed_edit_surface": ["method.py"],
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "primary_metrics": ["roc_auc"],
        "secondary_metrics": ["average_precision"],
    }
    for key, expected in required.items():
        if contract.get(key) != expected:
            raise ValueError(f"workspace task contract mismatch: {key}")
    contract["round_budget"] = FORMAL_AGENT_ROUNDS
    contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD
    atomic_write_json(workspace / "task_contract.json", contract)
    with (workspace / "program.md").open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(
            "\nThis frozen treatment allows exactly one Agent research round. "
            "The public-selected method is hash-frozen before owner-only hidden "
            "evaluation.\n"
        )

    arm_root = root / "arms" / TASK_ID
    for arm in PUBLIC_ARMS:
        source = prior / "arms" / arm
        manifest = _load(source / "arm_manifest.json")
        if manifest.get("task_id") != TASK_ID or manifest.get("arm") != arm:
            raise ValueError(f"frozen arm mismatch: {arm}")
        shutil.copytree(source, arm_root / arm)

    block_rows = build_randomized_replicate_blocks(
        arms=PUBLIC_ARMS,
        replicate_ids=REPLICATE_IDS,
        randomization_seed=RANDOMIZATION_SEED,
    )
    atomic_write_json(
        root / "PUBLIC_DEVELOPMENT_PLAN.json",
        {
            "contract_version": "egab.fixed_prior_randomized_blocks.v1",
            "randomization_seed": RANDOMIZATION_SEED,
            "model_sampling_seed": None,
            "strictly_sequential": True,
            "rows": block_rows,
        },
    )
    execution = {
        "contract_version": "egab.fixed_prior_execution.v1",
        "protocol_id": PROTOCOL_ID,
        "task_ids": [TASK_ID],
        "arms": list(PUBLIC_ARMS),
        "baseline_metric": {TASK_ID: float(baseline["public"])},
        "evaluator_sha256": {TASK_ID: evaluator_hash},
        "evidence_snapshot_sha256": prior_audit["evidence_snapshot_sha256"],
        "execution_model": "gpt-5.6-terra",
        "execution_reasoning_effort": "medium",
        "runner_code_sha256": _runner_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "formal_rounds": FORMAL_AGENT_ROUNDS,
        "formal_phase": "development",
        "formal_replicate_ids": [1, 2, 3],
        "model_sampling_seed": None,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "public_promotion_threshold": PUBLIC_PROMOTION_THRESHOLD,
        "hidden_fold": 4,
        "public_fold": 3,
        "public_row_count": contract["split_counts"]["validation"],
        "hidden_row_count": contract["split_counts"]["test"],
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.fixed_prior_experiment_build.v1",
        "status": "ok",
        "task_id": TASK_ID,
        "protocol_id": PROTOCOL_ID,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_sha256": {arm: _tree_sha256(arm_root / arm) for arm in PUBLIC_ARMS},
        "block_plan_sha256": hashlib.sha256(
            (root / "PUBLIC_DEVELOPMENT_PLAN.json").read_bytes()
        ).hexdigest(),
        "evaluator_sha256": evaluator_hash,
        "evidence_snapshot_sha256": prior_audit["evidence_snapshot_sha256"],
        "runner_code_sha256": execution["runner_code_sha256"],
        "prompt_template_sha256": execution["prompt_template_sha256"],
        "starter_matches_owner": True,
        "hidden_evaluation_allowed": False,
        "round_budget": FORMAL_AGENT_ROUNDS,
        "cell_count": len(block_rows),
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
    print(
        json.dumps(
            build(
                output=args.output,
                prior_root=args.prior_root,
                snapshot=args.snapshot,
                remote_experiment_root=args.remote_experiment_root,
            ),
            ensure_ascii=True,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
