#!/usr/bin/env python3
"""Freeze public-selected methods before any owner-only hidden evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(*, public_root: Path, output: Path) -> dict[str, Any]:
    public = public_root.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    execution = _load(public / "execution_manifest.json")
    analysis = _load(public / "PUBLIC_GATE_ANALYSIS.json")
    block_plan = _load(public / "PUBLIC_DEVELOPMENT_PLAN.json")
    if analysis.get("decision") != "pass_to_frozen_owner_only_hidden_evaluation":
        raise ValueError("public gate did not authorize hidden evaluation")
    if execution.get("hidden_evaluation_allowed") is not False:
        raise ValueError("public execution manifest hidden boundary changed")
    task_ids = execution.get("task_ids")
    if not isinstance(task_ids, list) or len(task_ids) != 1:
        raise ValueError("exactly one frozen task is required")
    task_id = str(task_ids[0])
    task_contract = _load(
        public / "tasks" / task_id / "workspace_seed" / "task_contract.json"
    )
    metric_key = task_contract.get("metric_key")
    if not isinstance(metric_key, str) or not metric_key:
        raise ValueError("frozen task metric key is missing")
    evaluator_map = execution.get("evaluator_sha256")
    if not isinstance(evaluator_map, dict) or task_id not in evaluator_map:
        raise ValueError("frozen evaluator hash is missing")
    rounds = execution.get("formal_rounds")
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1:
        raise ValueError("frozen execution round budget is invalid")
    declared_frameworks = execution.get("frameworks")
    frameworks = (
        [str(value) for value in declared_frameworks]
        if isinstance(declared_frameworks, list) and declared_frameworks
        else ["deepscientist"]
    )
    protocol = str(execution.get("protocol_id") or "")
    campaign = public / "campaigns" / "development"
    cells: dict[
        tuple[str, str, str], tuple[Path, dict[str, Any], dict[str, Any]]
    ] = {}
    for directory in campaign.iterdir():
        status_path = directory / "cell_status.json"
        agent_path = directory / "workspace" / "fixed_prior_agent_round_status.json"
        if not status_path.is_file() or not agent_path.is_file():
            continue
        status = _load(status_path)
        if protocol and not str(status.get("cell_id") or "").startswith(protocol + "|"):
            continue
        agent = _load(agent_path)
        key = (
            str(status.get("framework")),
            str(status.get("arm")),
            str(status.get("replicate_id")),
        )
        if key in cells:
            raise ValueError(f"duplicate public cell: {key}")
        cells[key] = (directory, status, agent)

    rows: list[dict[str, Any]] = []
    for order, block in enumerate(block_plan.get("rows", []), start=1):
        if not isinstance(block, dict):
            raise ValueError("public block rows must be objects")
        framework = str(block.get("framework") or frameworks[0])
        arm = str(block.get("arm"))
        replicate = str(block.get("replicate_id"))
        key = (framework, arm, replicate)
        if key not in cells:
            raise ValueError(f"missing public cell: {key}")
        directory, status, agent = cells[key]
        if status.get("status") != "complete" or status.get("completed_rounds") != list(
            range(1, rounds + 1)
        ):
            raise ValueError(f"public cell is incomplete: {key}")
        selection = agent.get("public_selection")
        if not isinstance(selection, dict):
            raise ValueError(f"public selection is missing: {key}")
        final_hashes = selection.get("final_edit_sha256")
        if not isinstance(final_hashes, dict) or not isinstance(
            final_hashes.get("method.py"), str
        ):
            raise ValueError(f"final method hash is missing: {key}")
        source = directory / "workspace" / "method.py"
        observed_hash = _sha256(source)
        if observed_hash != final_hashes["method.py"]:
            raise ValueError(f"final method hash mismatch: {key}")
        frozen = root / "methods"
        if len(frameworks) > 1:
            frozen /= framework
        frozen = frozen / arm / f"replicate-{replicate}"
        frozen.mkdir(parents=True)
        shutil.copy2(source, frozen / "method.py")
        row = {
                "order": order,
                "framework": framework,
                "arm": arm,
                "replicate_id": replicate,
                "model_sampling_seed": None,
                "source_cell_id": status["cell_id"],
                "source_cell_root": str(directory),
                "public_candidate_metric": selection.get("candidate_metric"),
                "public_final_metric": selection.get("final_metric"),
                "candidate_promoted": selection.get("candidate_promoted"),
                "candidate_valid": agent.get("status") == "ok",
                "method_sha256": observed_hash,
                "local_workspace": str(frozen),
                "round_budget": rounds,
                "hidden_job_id": (
                    f"hidden-{framework}-r{replicate}-"
                    f"{arm.lower().replace('_', '-')}"
                ),
            }
        if metric_key == "average_precision":
            row["public_candidate_ap"] = selection.get("candidate_metric")
            row["public_final_ap"] = selection.get("final_metric")
        rows.append(row)
    expected_count = len(block_plan.get("rows", []))
    if not rows or len(rows) != expected_count or len(cells) != expected_count:
        raise ValueError("hidden freeze requires one unique public cell per block row")
    plan = {
        "contract_version": "egab.fixed_prior_hidden_freeze.v1",
        "status": "frozen",
        "task_id": task_id,
        "source_public_root": str(public),
        "source_protocol_id": execution.get("protocol_id"),
        "frameworks": frameworks,
        "arms": execution.get("arms"),
        "replicate_ids": execution.get("formal_replicate_ids"),
        "round_budget": rounds,
        "evaluator_sha256": evaluator_map[task_id],
        "remote_experiment_root": execution.get("remote_experiment_root"),
        "metric_key": metric_key,
        "model_calls_allowed": False,
        "automatic_retry": False,
        "row_count": len(rows),
        "rows": rows,
    }
    (root / "HIDDEN_CONFIRMATORY_PLAN.json").write_text(
        json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(public_root=args.public_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
