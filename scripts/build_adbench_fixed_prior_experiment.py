#!/usr/bin/env python3
"""Build a frozen public-only ADBench continuous-prior experiment."""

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

from scripts.fixed_task_prior import (
    factor_text_sha256,
    prior_actionability_diagnostics,
    validate_task_start_prior,
)
from scripts.generate_fixed_prior_arms import ALL_ARMS, ARM_CONTRACT
from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks
from scripts.run_fixed_prior_campaign import (
    _campaign_code_sha256,
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


PUBLIC_PROMOTION_THRESHOLD = 0.01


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


def _validate_prior(
    prior: Path, *, task_id: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, bool]]:
    freeze = _load(prior / "FREEZE_AUDIT.json")
    robustness = _load(prior / "PRIOR_SOURCE_ROBUSTNESS.json")
    if (
        freeze.get("task_id") != task_id
        or freeze.get("treatment_status") != "blocked_until_explicit_launch"
    ):
        raise ValueError("ADBench prior is not frozen and actionable")
    if robustness.get("task_id") != task_id or robustness.get("status") != "ready":
        raise ValueError("ADBench prior did not pass source robustness")
    if len(robustness.get("robust_factor_ids", [])) < 2:
        raise ValueError("ADBench prior has fewer than two robust factors")
    candidates = json.loads(
        (prior / "package" / "search" / "candidates.json").read_text(
            encoding="utf-8"
        )
    )
    retrieval = [
        json.loads(line)
        for line in (prior / "package" / "search" / "retrieval_log.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    if not isinstance(candidates, list) or not candidates or not retrieval:
        raise ValueError("ADBench prior requires a non-empty retrieval trace")

    arm_root = prior / "arms"
    manifests = {arm: _load(arm_root / arm / "arm_manifest.json") for arm in ALL_ARMS}
    priors = {
        arm: _load(arm_root / arm / "task_start_prior.json")
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    for arm, manifest in manifests.items():
        if (
            manifest.get("contract_version") != ARM_CONTRACT
            or manifest.get("task_id") != task_id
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
        "literature_is_actionable": prior_actionability_diagnostics(
            priors["LITERATURE_PRIOR"]
        )["status"]
        == "ready",
        "literature_crosses_neutral": min(literature_values)
        < 0.5
        < max(literature_values),
        "proposal_space_open": all(
            manifest.get("proposal_space") == "open" for manifest in manifests.values()
        ),
        "online_update_disabled": all(
            manifest.get("online_prior_update") is False
            for manifest in manifests.values()
        ),
    }
    if not all(audit.values()):
        raise ValueError(f"ADBench probability arm audit failed: {audit}")
    return robustness, priors["LITERATURE_PRIOR"], audit


def build(
    *,
    output: Path,
    prior_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
    task_id: str,
    protocol_id: str,
    replicate_ids: tuple[str, ...],
    randomization_seed: int,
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
    if not replicate_ids or len(set(replicate_ids)) != len(replicate_ids):
        raise ValueError("replicate IDs must be non-empty and unique")
    robustness, literature, arm_audit = _validate_prior(prior, task_id=task_id)
    snapshot_manifest = _load(frozen / "build_manifest.json")
    if snapshot_manifest.get("task_id") != task_id:
        raise ValueError("ADBench snapshot task mismatch")
    evaluator_hash = snapshot_manifest.get("evaluator_sha256")
    baseline = snapshot_manifest.get("baseline_metric")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("ADBench evaluator hash is invalid")
    if not isinstance(baseline, dict) or not isinstance(
        baseline.get("public"), (int, float)
    ):
        raise ValueError("ADBench public baseline is missing")
    if (frozen / "owner_eval" / "starter.py").read_bytes() != (
        frozen / "agent_seed" / "method.py"
    ).read_bytes():
        raise ValueError("ADBench starter mismatch")

    workspace = root / "tasks" / task_id / "workspace_seed"
    shutil.copytree(frozen / "agent_seed", workspace)
    contract = _load(workspace / "task_contract.json")
    contract["round_budget"] = 1
    contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD
    atomic_write_json(workspace / "task_contract.json", contract)
    with (workspace / "program.md").open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(
            "\nThis frozen canary allows exactly one Agent research round. "
            "Only the owner-held public endpoint is used; hidden evaluation is disabled.\n"
        )

    arm_root = root / "arms" / task_id
    for arm in ALL_ARMS:
        shutil.copytree(prior / "arms" / arm, arm_root / arm)
    rows = build_randomized_replicate_blocks(
        arms=ALL_ARMS,
        replicate_ids=replicate_ids,
        randomization_seed=randomization_seed,
    )
    block_rows = [
        {"order": index, "framework": "autoresearch", **row}
        for index, row in enumerate(rows, start=1)
    ]
    atomic_write_json(
        root / "PUBLIC_DEVELOPMENT_PLAN.json",
        {
            "contract_version": "egab.fixed_prior_randomized_blocks.v2",
            "randomization_seed": randomization_seed,
            "model_sampling_seed": None,
            "strictly_sequential": True,
            "paired_within_framework_and_replicate": True,
            "rows": block_rows,
        },
    )
    execution = {
        "contract_version": "egab.fixed_prior_execution.v3",
        "protocol_id": protocol_id,
        "task_ids": [task_id],
        "frameworks": ["autoresearch"],
        "arms": list(ALL_ARMS),
        "baseline_metric": {task_id: float(baseline["public"])},
        "evaluator_sha256": {task_id: evaluator_hash},
        "evidence_snapshot_sha256": literature["evidence_snapshot_sha256"],
        "prior_source_robustness": "leave_one_source_out",
        "prior_use_policy": "continuous_expected_utility_open_proposal_space",
        "execution_model": "gpt-5.6-terra",
        "execution_reasoning_effort": "medium",
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "formal_rounds": 1,
        "formal_phase": "development",
        "formal_replicate_ids": [int(value) for value in replicate_ids],
        "model_sampling_seed": None,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "public_promotion_threshold": PUBLIC_PROMOTION_THRESHOLD,
        "public_row_count": contract["split_counts"]["validation"],
        "hidden_row_count": contract["split_counts"]["test"],
        "continuation_controls": ["NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR"],
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.fixed_prior_experiment_build.v3",
        "status": "ok",
        "task_id": task_id,
        "protocol_id": protocol_id,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_sha256": {arm: _tree_sha256(arm_root / arm) for arm in ALL_ARMS},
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
        "round_budget": 1,
        "replicate_count": len(replicate_ids),
        "framework_count": 1,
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
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--protocol-id", required=True)
    parser.add_argument("--replicate-id", action="append", required=True)
    parser.add_argument("--randomization-seed", type=int, required=True)
    args = parser.parse_args(argv)
    report = build(
        output=args.output,
        prior_root=args.prior_root,
        snapshot=args.snapshot,
        remote_experiment_root=args.remote_experiment_root,
        task_id=args.task_id,
        protocol_id=args.protocol_id,
        replicate_ids=tuple(args.replicate_id),
        randomization_seed=args.randomization_seed,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
