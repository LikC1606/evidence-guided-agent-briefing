#!/usr/bin/env python3
"""Freeze the three-replicate DeepScientist fresh-GNW experiment."""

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

from scripts.build_gnw_fresh_prior import ARMS, TASK_ID
from scripts.run_fixed_prior_campaign import (
    _campaign_code_sha256,
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-gnw-fresh-fixed-prior-v1"
REPLICATE_IDS = (1, 2, 3)
ROUNDS = 3
ARM_ORDERS = {
    1: ("NATIVE", "EVIDENCE_ONLY", "LITERATURE_PRIOR", "UNIFORM_PRIOR"),
    2: ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "NATIVE", "LITERATURE_PRIOR"),
    3: ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "EVIDENCE_ONLY", "NATIVE"),
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def rows() -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    order = 1
    for replicate_id in REPLICATE_IDS:
        for position, arm in enumerate(ARM_ORDERS[replicate_id], 1):
            result.append(
                {
                    "order": order,
                    "replicate_id": replicate_id,
                    "latin_position": position,
                    "framework": "deepscientist",
                    "arm": arm,
                    "rounds": ROUNDS,
                    "phase": "development",
                    "counted": True,
                }
            )
            order += 1
    return result


def build(
    *, benchmark: Path, prior: Path, protocol_path: Path, output: Path, remote_root: str
) -> dict[str, Any]:
    snapshot = benchmark.expanduser().resolve()
    prior_root = prior.expanduser().resolve()
    protocol_file = protocol_path.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not remote_root.startswith("/") or ".." in remote_root.split("/"):
        raise ValueError("remote experiment root must be an absolute safe path")
    snapshot_manifest = _load(snapshot / "build_manifest.json")
    prior_manifest = _load(prior_root / "build_manifest.json")
    protocol = _load(protocol_file)
    if snapshot_manifest.get("status") != "ready_for_prior_package":
        raise ValueError("fresh GNW snapshot is not ready")
    if prior_manifest.get("status") != "ready_for_deepscientist":
        raise ValueError("fresh GNW prior is not ready")
    if protocol.get("protocol_id") != PROTOCOL_ID:
        raise ValueError("fresh GNW protocol ID mismatch")
    if snapshot_manifest.get("hidden_cases_generated") is not False:
        raise ValueError("hidden GNW cases must remain ungenerated")

    workspace = root / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(snapshot / "agent_seed", workspace)
    for arm in ARMS:
        shutil.copytree(prior_root / "arms" / arm, root / "arms" / TASK_ID / arm)
    frozen_rows = rows()
    formal_protocol = {
        "contract_version": "egab.gnw_fresh_deepscientist_protocol.v1",
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_deepscientist_outcomes",
        "task_id": TASK_ID,
        "framework": "deepscientist",
        "replicate_ids": list(REPLICATE_IDS),
        "arms": list(ARMS),
        "rounds_per_cell": ROUNDS,
        "arm_order_design": "first_three_rows_of_prefrozen_balanced_latin_square",
        "primary_endpoint": "paired Literature minus Uniform round-1 candidate AUPRC",
        "persistence_endpoint": "paired normalized three-round best-so-far public AUPRC area difference",
        "normalized_area_definition": "mean_r((best_so_far_auprc_r-baseline_auprc)/(1-baseline_auprc))",
        "public_gate": protocol["gates"]["deepscientist_to_autoresearch"],
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "rows": frozen_rows,
    }
    atomic_write_json(root / "FORMAL_PROTOCOL.json", formal_protocol)
    execution = {
        "contract_version": "egab.fixed_prior_execution.v3",
        "protocol_id": PROTOCOL_ID,
        "task_ids": [TASK_ID],
        "frameworks": ["deepscientist"],
        "arms": list(ARMS),
        "baseline_metric": {TASK_ID: float(snapshot_manifest["baseline_metric"]["auprc"])},
        "evaluator_sha256": {TASK_ID: snapshot_manifest["evaluator_sha256"]},
        "execution_model": "gpt-5.6-terra",
        "execution_reasoning_effort": "medium",
        "codex_binary": "C:/Users/Administrator/.vscode/extensions/openai.chatgpt-26.5721.30844-win32-x64/bin/windows-x86_64/codex.exe",
        "execution_codex_home": "D:/My work/ds_runtime_codex_home_v16_har",
        "python": "D:/My work/DeepScientist-current/.venv/Scripts/python.exe",
        "deepscientist_src": "D:/My work/DeepScientist-current",
        "deepscientist_home_root": "D:/My work/.egab_ds_gnw_fresh_v1",
        "deepscientist_home_template": "D:/My work/ds_local_codex_home",
        "autoresearch_root": "D:/My work/external_benchmarks/autoresearch",
        "remote_experiment_root": remote_root.rstrip("/"),
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "formal_replicate_ids": list(REPLICATE_IDS),
        "formal_rounds": ROUNDS,
        "model_sampling_seed": None,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.gnw_fresh_deepscientist_build.v1",
        "status": "frozen_before_deepscientist_outcomes",
        "task_id": TASK_ID,
        "protocol_id": PROTOCOL_ID,
        "planned_cell_count": len(frozen_rows),
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_sha256": {
            arm: _tree_sha256(root / "arms" / TASK_ID / arm) for arm in ARMS
        },
        "snapshot_manifest_sha256": _sha256(snapshot / "build_manifest.json"),
        "prior_manifest_sha256": _sha256(prior_root / "build_manifest.json"),
        "scientific_protocol_sha256": _sha256(protocol_file),
        "formal_protocol_sha256": _sha256(root / "FORMAL_PROTOCOL.json"),
        "evaluator_sha256": snapshot_manifest["evaluator_sha256"],
        "hidden_evaluation_allowed": False,
    }
    atomic_write_json(root / "BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--prior", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--remote-root", required=True)
    args = parser.parse_args(argv)
    report = build(
        benchmark=args.benchmark,
        prior=args.prior,
        protocol_path=args.protocol,
        output=args.output,
        remote_root=args.remote_root,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
