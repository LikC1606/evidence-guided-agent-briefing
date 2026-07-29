#!/usr/bin/env python3
"""Build the Glass V9 soft-prior experiment from a generic EGAB prior package."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Sequence

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_matbench_glass_canary import TASK_ID
from scripts.fixed_task_prior import (
    factor_text_sha256,
    prior_actionability_diagnostics,
    validate_task_start_prior,
)
from scripts.freeze_task_prior import verify_task_prior
from scripts.generate_fixed_prior_arms import ALL_ARMS, ARM_CONTRACT
from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks
from scripts.run_fixed_prior_campaign import (
    _campaign_code_sha256,
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-matbench-glass-soft-prior-v9"
FORMAL_ARMS = ALL_ARMS
FORMAL_FRAMEWORKS = ("deepscientist", "autoresearch")
FORMAL_REPLICATE_IDS = ("1", "2", "3", "4", "5")
ALLOWED_ROUND_BUDGETS = (1, 3)
PUBLIC_PROMOTION_THRESHOLD = 0.01
RANDOMIZATION_SEED = 20260723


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


def _normalized_unique(values: Sequence[str], *, field: str) -> tuple[str, ...]:
    normalized = tuple(str(value).strip() for value in values)
    if not normalized or not all(normalized) or len(normalized) != len(set(normalized)):
        raise ValueError(f"{field} must contain unique non-empty values")
    return normalized


def _validate_probability_arms(arm_root: Path) -> dict[str, bool]:
    manifests = {
        arm: _load(arm_root / arm / "arm_manifest.json") for arm in FORMAL_ARMS
    }
    priors = {
        arm: _load(arm_root / arm / "task_start_prior.json")
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    for prior in priors.values():
        errors = validate_task_start_prior(prior)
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
        for arm in FORMAL_ARMS
        if arm != "NATIVE"
    }
    audit = {
        "shared_evidence_hash": len(evidence_hashes) == 1 and None not in evidence_hashes,
        "identical_factor_text": len(
            {factor_text_sha256(prior) for prior in priors.values()}
        )
        == 1,
        "uniform_is_half": all(
            row["probability_true"] == 0.5
            for row in priors["UNIFORM_PRIOR"]["factors"]
        ),
        "permuted_preserves_multiset": sorted(permuted_values)
        == sorted(literature_values),
        "permuted_changes_assignment": permuted_values != literature_values,
        "literature_is_actionable": prior_actionability_diagnostics(
            priors["LITERATURE_PRIOR"]
        )["status"]
        == "ready",
        "proposal_space_open": all(
            manifest.get("proposal_space") == "open"
            for manifest in manifests.values()
        ),
        "online_update_disabled": all(
            manifest.get("online_prior_update") is False
            for manifest in manifests.values()
        ),
    }
    if not all(audit.values()):
        raise ValueError(f"probability arm audit failed: {audit}")
    return audit


def _validate_generic_prior(
    prior: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, bool]]:
    verification = verify_task_prior(prior)
    if verification.get("status") != "ok":
        raise ValueError("generic task-prior package verification failed")
    latent = _load(prior / "latent_prior.json")
    if latent.get("task_id") != TASK_ID or latent.get("hypothesis_space") != "open":
        raise ValueError("generic prior task or hypothesis-space mismatch")
    robustness = _load(prior / "prior_robustness.json")
    if (
        robustness.get("task_id") != TASK_ID
        or robustness.get("decision_policy") != "soft_full_vector_no_global_map"
        or robustness.get("status") != "ready"
    ):
        raise ValueError("generic prior did not pass source robustness")
    candidates = json.loads(
        (prior / "search" / "candidates.json").read_text(encoding="utf-8")
    )
    retrieval_log = [
        line
        for line in (prior / "search" / "retrieval_log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    if not isinstance(candidates, list) or not candidates or not retrieval_log:
        raise ValueError("formal V9 prior requires a non-empty real retrieval trace")
    for line in retrieval_log:
        if not isinstance(json.loads(line), dict):
            raise ValueError("retrieval log rows must be JSON objects")

    arm_root = prior / "arm_artifacts"
    for arm in FORMAL_ARMS:
        manifest = _load(arm_root / arm / "arm_manifest.json")
        if (
            manifest.get("contract_version") != ARM_CONTRACT
            or manifest.get("task_id") != TASK_ID
            or manifest.get("arm") != arm
            or manifest.get("proposal_space") != "open"
        ):
            raise ValueError(f"generic V9 arm mismatch: {arm}")
    arm_audit = _validate_probability_arms(arm_root)
    literature = _load(arm_root / "LITERATURE_PRIOR" / "task_start_prior.json")
    errors = validate_task_start_prior(literature)
    if errors:
        raise ValueError("; ".join(errors))
    if literature.get("prior_readiness") != "ready":
        raise ValueError("formal V9 treatment requires at least two robust factors")
    return robustness, literature, arm_audit


def build(
    *,
    output: Path,
    prior_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
    rounds: int = 3,
    replicate_ids: Sequence[str] = FORMAL_REPLICATE_IDS,
    frameworks: Sequence[str] = FORMAL_FRAMEWORKS,
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    frozen = snapshot.expanduser().resolve()
    replicates = _normalized_unique(replicate_ids, field="replicate_ids")
    selected_frameworks = _normalized_unique(frameworks, field="frameworks")
    if root.exists():
        raise FileExistsError(root)
    if rounds not in ALLOWED_ROUND_BUDGETS:
        raise ValueError("V9 round budget must be 1 or 3")
    if not all(value.isdecimal() and int(value) >= 0 for value in replicates):
        raise ValueError("V9 replicate IDs must be non-negative integers")
    if not set(selected_frameworks) <= set(FORMAL_FRAMEWORKS):
        raise ValueError("unsupported V9 framework")
    if not remote_experiment_root.startswith("/") or ".." in Path(
        remote_experiment_root
    ).parts:
        raise ValueError("remote experiment root must be an absolute safe path")

    robustness, literature, arm_audit = _validate_generic_prior(prior)
    snapshot_manifest = _load(frozen / "build_manifest.json")
    if snapshot_manifest.get("task_id") != TASK_ID:
        raise ValueError("snapshot task identity mismatch")
    if snapshot_manifest.get("hidden_fold") != 4 or snapshot_manifest.get("public_fold") != 3:
        raise ValueError("formal Glass V9 requires hidden fold 4 and public fold 3")
    if snapshot_manifest.get("training_folds") != [0, 1, 2]:
        raise ValueError("formal Glass V9 requires training folds 0, 1, and 2")
    evaluator_hash = snapshot_manifest.get("evaluator_sha256")
    baseline = snapshot_manifest.get("baseline_metric")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("snapshot evaluator hash is invalid")
    if not isinstance(baseline, dict) or not isinstance(baseline.get("public"), (int, float)):
        raise ValueError("snapshot public baseline is missing")
    if (frozen / "owner_eval" / "starter.py").read_bytes() != (
        frozen / "agent_seed" / "method.py"
    ).read_bytes():
        raise ValueError("agent starter does not match owner starter")

    workspace = root / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(frozen / "agent_seed", workspace)
    contract = _load(workspace / "task_contract.json")
    contract["round_budget"] = rounds
    contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD
    atomic_write_json(workspace / "task_contract.json", contract)
    with (workspace / "program.md").open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(
            f"\nThis frozen V9 treatment allows exactly {rounds} Agent research "
            "round(s). The public-selected endpoint is hash-frozen before "
            "owner-only hidden evaluation.\n"
        )

    arm_root = root / "arms" / TASK_ID
    for arm in FORMAL_ARMS:
        shutil.copytree(prior / "arm_artifacts" / arm, arm_root / arm)

    block_rows: list[dict[str, object]] = []
    order = 0
    for framework_index, framework in enumerate(selected_frameworks):
        framework_rows = build_randomized_replicate_blocks(
            arms=FORMAL_ARMS,
            replicate_ids=replicates,
            randomization_seed=RANDOMIZATION_SEED + framework_index,
        )
        for row in framework_rows:
            order += 1
            block_rows.append({"order": order, "framework": framework, **row})
    atomic_write_json(
        root / "PUBLIC_DEVELOPMENT_PLAN.json",
        {
            "contract_version": "egab.fixed_prior_randomized_blocks.v2",
            "randomization_seed": RANDOMIZATION_SEED,
            "model_sampling_seed": None,
            "strictly_sequential": True,
            "paired_within_framework_and_replicate": True,
            "rows": block_rows,
        },
    )

    execution = {
        "contract_version": "egab.fixed_prior_execution.v2",
        "protocol_id": PROTOCOL_ID,
        "task_ids": [TASK_ID],
        "frameworks": list(selected_frameworks),
        "arms": list(FORMAL_ARMS),
        "baseline_metric": {TASK_ID: float(baseline["public"])},
        "evaluator_sha256": {TASK_ID: evaluator_hash},
        "evidence_snapshot_sha256": literature["evidence_snapshot_sha256"],
        "prior_source_robustness": "leave_one_source_out",
        "prior_use_policy": "soft_full_vector_no_global_map",
        "execution_model": "gpt-5.6-terra",
        "execution_reasoning_effort": "medium",
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "formal_rounds": rounds,
        "formal_phase": "development",
        "formal_replicate_ids": [int(value) for value in replicates],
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
        "contract_version": "egab.fixed_prior_experiment_build.v2",
        "status": "ok",
        "task_id": TASK_ID,
        "protocol_id": PROTOCOL_ID,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_sha256": {arm: _tree_sha256(arm_root / arm) for arm in FORMAL_ARMS},
        "block_plan_sha256": hashlib.sha256(
            (root / "PUBLIC_DEVELOPMENT_PLAN.json").read_bytes()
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
        "round_budget": rounds,
        "replicate_count": len(replicates),
        "framework_count": len(selected_frameworks),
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
    parser.add_argument("--rounds", type=int, choices=ALLOWED_ROUND_BUDGETS, default=3)
    parser.add_argument("--replicate-ids", nargs="+", default=FORMAL_REPLICATE_IDS)
    parser.add_argument("--frameworks", nargs="+", default=FORMAL_FRAMEWORKS)
    args = parser.parse_args(argv)
    report = build(
        output=args.output,
        prior_root=args.prior_root,
        snapshot=args.snapshot,
        remote_experiment_root=args.remote_experiment_root,
        rounds=args.rounds,
        replicate_ids=args.replicate_ids,
        frameworks=args.frameworks,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
