#!/usr/bin/env python3
"""Build the frozen staged C-MAPSS FD002 fixed-prior development experiment."""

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

from scripts.build_cmapss_fd002_benchmark import TASK_ID
from scripts.fixed_task_prior import factor_text_sha256, validate_task_start_prior
from scripts.generate_fixed_prior_arms import ALL_ARMS, ARM_CONTRACT
from scripts.run_fixed_prior_campaign import (
    _campaign_code_sha256,
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-cmapss-fd002-fixed-prior-v13"
PUBLIC_PROMOTION_THRESHOLD = 0.01
CANARY_ROUNDS = 2
PILOT_ROUNDS = 2
FRAMEWORK = "deepscientist"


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


def _validate_prior(prior: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    freeze = _load(prior / "FREEZE_AUDIT.json")
    robustness = _load(prior / "PRIOR_SOURCE_ROBUSTNESS.json")
    if (
        freeze.get("task_id") != TASK_ID
        or freeze.get("status") != "frozen_before_agent_canary"
        or freeze.get("counted") is not False
    ):
        raise ValueError("C-MAPSS FD002 prior is not frozen before the agent canary")
    if robustness.get("task_id") != TASK_ID or robustness.get("status") != "ready":
        raise ValueError("C-MAPSS FD002 prior did not pass source robustness")
    if set(robustness.get("robust_factor_ids", [])) != {
        "P_regime_baseline_shift",
        "P_healthy_stage_plateau",
    }:
        raise ValueError("C-MAPSS FD002 robust factor set changed")

    arm_root = prior / "arms"
    manifests = {
        arm: _load(arm_root / arm / "arm_manifest.json") for arm in ALL_ARMS
    }
    priors = {
        arm: _load(arm_root / arm / "task_start_prior.json")
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    for arm, manifest in manifests.items():
        if (
            manifest.get("contract_version") != ARM_CONTRACT
            or manifest.get("task_id") != TASK_ID
            or manifest.get("arm") != arm
        ):
            raise ValueError(f"invalid frozen arm: {arm}")
    for value in priors.values():
        errors = validate_task_start_prior(value)
        if errors:
            raise ValueError("; ".join(errors))
    literature_values = [
        row["probability_true"] for row in priors["LITERATURE_PRIOR"]["factors"]
    ]
    permuted_values = [
        row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]
    ]
    evidence_hashes = {
        manifests[arm].get("evidence_packet_sha256")
        for arm in ALL_ARMS
        if arm != "NATIVE"
    }
    audit = {
        "shared_evidence_hash": len(evidence_hashes) == 1 and None not in evidence_hashes,
        "identical_factor_text": len(
            {factor_text_sha256(value) for value in priors.values()}
        )
        == 1,
        "uniform_is_half": all(
            row["probability_true"] == 0.5
            for row in priors["UNIFORM_PRIOR"]["factors"]
        ),
        "permuted_preserves_multiset": sorted(permuted_values)
        == sorted(literature_values),
        "permuted_changes_assignment": permuted_values != literature_values,
        "proposal_space_open": all(
            manifest.get("proposal_space") == "open" for manifest in manifests.values()
        ),
        "online_update_disabled": all(
            manifest.get("online_prior_update") is False
            for manifest in manifests.values()
        ),
    }
    if not all(audit.values()):
        raise ValueError(f"C-MAPSS FD002 arm audit failed: {audit}")
    return robustness, audit


def _protocol_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = [
        {
            "order": 1,
            "stage": "native_wiring_canary",
            "framework": FRAMEWORK,
            "arm": "NATIVE",
            "replicate_id": 0,
            "rounds": CANARY_ROUNDS,
            "phase": "smoke",
            "counted": False,
        }
    ]
    for order, arm in enumerate(
        (
            "NATIVE",
            "EVIDENCE_ONLY",
            "UNIFORM_PRIOR",
            "LITERATURE_PRIOR",
            "PERMUTED_PRIOR",
        ),
        start=2,
    ):
        rows.append(
            {
                "order": order,
                "stage": "matched_development_pilot",
                "framework": FRAMEWORK,
                "arm": arm,
                "replicate_id": 1,
                "rounds": PILOT_ROUNDS,
                "phase": "development",
                "counted": True,
            }
        )
    return rows


def build(
    *,
    output: Path,
    prior_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    frozen = snapshot.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not remote_experiment_root.startswith("/") or ".." in remote_experiment_root.split("/"):
        raise ValueError("remote experiment root must be an absolute safe path")
    robustness, arm_audit = _validate_prior(prior)
    snapshot_manifest = _load(frozen / "build_manifest.json")
    if snapshot_manifest.get("task_id") != TASK_ID:
        raise ValueError("C-MAPSS FD002 snapshot task mismatch")
    evaluator_hash = snapshot_manifest.get("evaluator_sha256")
    baseline = snapshot_manifest.get("baseline_metric")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("C-MAPSS FD002 evaluator hash is invalid")
    if not isinstance(baseline, dict) or not isinstance(
        baseline.get("public"), (int, float)
    ):
        raise ValueError("C-MAPSS FD002 public baseline is missing")
    if (frozen / "owner_eval" / "starter.py").read_bytes() != (
        frozen / "agent_seed" / "method.py"
    ).read_bytes():
        raise ValueError("C-MAPSS FD002 starter mismatch")

    workspace = root / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(frozen / "agent_seed", workspace)
    contract = _load(workspace / "task_contract.json")
    contract["round_budget"] = PILOT_ROUNDS
    contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD
    atomic_write_json(workspace / "task_contract.json", contract)

    arm_root = root / "arms" / TASK_ID
    for arm in ALL_ARMS:
        shutil.copytree(prior / "arms" / arm, arm_root / arm)
    rows = _protocol_rows()
    atomic_write_json(
        root / "DEVELOPMENT_PROTOCOL.json",
        {
            "contract_version": "egab.cmapss_fd002_development_protocol.v1",
            "protocol_id": PROTOCOL_ID,
            "research_question": (
                "Does a one-shot source-grounded startup prior lower public RMSE under an "
                "otherwise matched open-hypothesis DeepScientist campaign?"
            ),
            "null_hypothesis": (
                "LITERATURE_PRIOR has no lower best public RMSE than matched Native, "
                "Evidence-only, Uniform, and Permuted controls."
            ),
            "alternative_hypothesis": (
                "LITERATURE_PRIOR lowers best public RMSE and the gain is not reproduced "
                "by evidence access or mismatched probability assignment alone."
            ),
            "primary_endpoint": "best public RMSE after the frozen round budget",
            "secondary_endpoints": [
                "public MAE",
                "public NASA asymmetric score",
                "valid submission rate",
                "prior-use trace validity",
                "wall time and model-call count",
            ],
            "minimum_effect": {
                "absolute_public_rmse": 0.25,
                "relative_public_rmse_percent": 0.9,
            },
            "canary_gate": [
                "cell status is complete",
                "one valid remote public evaluation exists",
                "evaluator SHA256 matches the frozen owner evaluator",
                "no hidden endpoint is evaluated",
            ],
            "pilot_success_gate": [
                "Literature best RMSE is lower than Native, Evidence-only, and Uniform",
                "Literature improvement over starter is at least 0.25 RMSE",
                "Permuted does not reproduce the full Literature improvement",
                "The used evidence trace cites an exact frozen excerpt",
            ],
            "abandonment_gate": [
                "Literature is not better than both Evidence-only and Uniform",
                "candidate validity is below 80 percent",
                "the proposed mechanism ignores both frozen factors",
            ],
            "hidden_evaluation_allowed": False,
            "fd004_reserved_for_confirmation": True,
            "strictly_sequential": True,
            "rows": rows,
        },
    )
    literature = _load(
        prior / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json"
    )
    execution = {
        "contract_version": "egab.fixed_prior_execution.v3",
        "protocol_id": PROTOCOL_ID,
        "task_ids": [TASK_ID],
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": list(ALL_ARMS),
        "baseline_metric": {TASK_ID: float(baseline["public"])},
        "evaluator_sha256": {TASK_ID: evaluator_hash},
        "evidence_snapshot_sha256": literature["evidence_snapshot_sha256"],
        "prior_source_robustness": "leave_one_source_out",
        "prior_use_policy": "one_shot_open_hypothesis_generation",
        "execution_model": "gpt-5.6-terra",
        "execution_reasoning_effort": "medium",
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "formal_rounds": PILOT_ROUNDS,
        "formal_phase": "development",
        "formal_replicate_ids": [1],
        "model_sampling_seed": None,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "public_promotion_threshold": PUBLIC_PROMOTION_THRESHOLD,
        "public_row_count": contract["split_counts"]["public_sequences"],
        "hidden_row_count": contract["split_counts"]["hidden_sequences"],
        "continuation_controls": ["NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR"],
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.cmapss_fd002_experiment_build.v1",
        "status": "ok",
        "task_id": TASK_ID,
        "protocol_id": PROTOCOL_ID,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_sha256": {arm: _tree_sha256(arm_root / arm) for arm in ALL_ARMS},
        "protocol_sha256": hashlib.sha256(
            (root / "DEVELOPMENT_PROTOCOL.json").read_bytes()
        ).hexdigest(),
        "evaluator_sha256": evaluator_hash,
        "evidence_snapshot_sha256": literature["evidence_snapshot_sha256"],
        "robust_factor_count": len(robustness["robust_factor_ids"]),
        "probability_arm_audit": arm_audit,
        "runner_code_sha256": execution["runner_code_sha256"],
        "campaign_code_sha256": execution["campaign_code_sha256"],
        "prompt_template_sha256": execution["prompt_template_sha256"],
        "starter_matches_owner": True,
        "hidden_evaluation_allowed": False,
        "canary_rounds": CANARY_ROUNDS,
        "pilot_rounds": PILOT_ROUNDS,
        "planned_cell_count": len(rows),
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
