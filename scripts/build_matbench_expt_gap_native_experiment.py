#!/usr/bin/env python3
"""Assemble the frozen Matbench expt_gap NATIVE-only v7 headroom run."""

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

from scripts.build_matbench_expt_gap_canary import TASK_ID
from scripts.generate_fixed_prior_arms import ARM_CONTRACT
from scripts.run_fixed_prior_campaign import _prompt_template_sha256, _runner_code_sha256
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-matbench-expt-gap-native-terra-v7"
FORMAL_ROUNDS = 2
PUBLIC_PROMOTION_THRESHOLD_EV = 0.01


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
    *, output: Path, snapshot: Path, remote_experiment_root: str
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    frozen = snapshot.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not remote_experiment_root.startswith("/") or ".." in Path(
        remote_experiment_root
    ).parts:
        raise ValueError("remote experiment root must be an absolute safe path")
    manifest = _load(frozen / "build_manifest.json")
    if manifest.get("task_id") != TASK_ID or manifest.get("condition") != "NATIVE_only":
        raise ValueError("snapshot is not the frozen expt_gap native canary")
    evaluator_hash = manifest.get("evaluator_sha256")
    baseline = manifest.get("baseline_metric")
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
    if contract.get("round_budget") != FORMAL_ROUNDS:
        raise ValueError("native canary round budget changed")
    contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD_EV
    atomic_write_json(workspace / "task_contract.json", contract)

    arm = root / "arms" / TASK_ID / "NATIVE"
    arm.mkdir(parents=True)
    atomic_write_json(
        arm / "arm_manifest.json",
        {
            "contract_version": ARM_CONTRACT,
            "task_id": TASK_ID,
            "arm": "NATIVE",
            "proposal_space": "open",
            "prior_enabled": False,
            "evidence_enabled": False,
            "probability_mode": "none",
            "prior_timing": "none",
            "online_prior_update": False,
            "model_calls_per_round": 1,
            "prior_actionability": None,
            "evidence_packet_sha256": None,
            "factor_text_sha256": None,
            "files": [],
        },
    )
    execution = {
        "contract_version": "egab.fixed_prior_execution.v1",
        "protocol_id": PROTOCOL_ID,
        "task_ids": [TASK_ID],
        "arms": ["NATIVE"],
        "baseline_metric": {TASK_ID: float(baseline["public"])},
        "evaluator_sha256": {TASK_ID: evaluator_hash},
        "execution_model": "gpt-5.6-terra",
        "execution_reasoning_effort": "medium",
        "runner_code_sha256": _runner_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "formal_rounds": FORMAL_ROUNDS,
        "formal_phase": "confirmatory",
        "formal_replicate_id": 1,
        "model_sampling_seed": None,
        "automatic_retry": False,
        "hidden_evaluation_allowed": True,
        "public_promotion_threshold": PUBLIC_PROMOTION_THRESHOLD_EV,
        "hidden_fold": manifest.get("hidden_fold"),
        "public_fold": manifest.get("public_fold"),
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.native_headroom_experiment_build.v1",
        "status": "ok",
        "task_id": TASK_ID,
        "protocol_id": PROTOCOL_ID,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "native_arm_sha256": _tree_sha256(arm),
        "evaluator_sha256": evaluator_hash,
        "runner_code_sha256": execution["runner_code_sha256"],
        "prompt_template_sha256": execution["prompt_template_sha256"],
        "starter_matches_owner": True,
        "round_budget": FORMAL_ROUNDS,
        "hidden_fold": manifest.get("hidden_fold"),
        "public_fold": manifest.get("public_fold"),
    }
    atomic_write_json(root / "BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--remote-experiment-root", required=True)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            build(
                output=args.output,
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
