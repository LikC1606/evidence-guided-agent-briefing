#!/usr/bin/env python3
"""Score frozen PriorBench starters only after the campaign is frozen."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


CAMPAIGN_CONTRACT = "egab.priorbench_v1_campaign.v1"
CAMPAIGN_CONTRACTS = {
    CAMPAIGN_CONTRACT,
    "egab.priorbench_v2_campaign.v1",
    "egab.priorbench_v2_heldout_campaign.v1",
}
OWNER_SUITE_CONTRACT = "egab.priorbench_v1_owner_packages.v1"
BASELINE_CONTRACT = "egab.priorbench_v1_frozen_baselines.v1"


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _score(
    *,
    python: Path,
    task_id: str,
    package_root: Path,
    phase: str,
    output: Path,
) -> dict[str, Any]:
    task = package_root / task_id
    owner = task / "owner_eval"
    workspace = task / "agent_seed"
    command = [
        str(python),
        str(owner / "launcher.py"),
        "--task-id",
        task_id,
        "--phase",
        phase,
        "--experiment-root",
        str(package_root),
        "--owner-evaluator-root",
        str(owner),
        "--workspace",
        str(workspace),
        "--output-dir",
        str(output),
    ]
    completed = subprocess.run(
        command,
        cwd=workspace,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
        timeout=180,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"baseline launcher failed for {task_id}/{phase}: "
            f"{completed.stderr[-500:]}"
        )
    metrics = _load_json(output / "metrics.json")
    if metrics.get("status") != "ok" or metrics.get("submission_valid") is not True:
        raise ValueError(f"frozen starter is invalid for {task_id}/{phase}")
    return metrics


def score_baselines(
    *, campaign_path: Path, python: Path, output: Path
) -> dict[str, Any]:
    campaign_file = campaign_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    campaign = _load_json(campaign_file)
    if campaign.get("contract_version") not in CAMPAIGN_CONTRACTS:
        raise ValueError("invalid PriorBench campaign")
    if campaign.get("status") != "frozen_before_first_priorbench_agent_call":
        raise ValueError("PriorBench campaign is not frozen")
    if campaign.get("target_agent_calls_seen") is not False:
        raise ValueError("baseline scoring must precede target agent calls")
    package_root = Path(str(campaign["package_root"])).resolve()
    owner_path = package_root / "OWNER_PACKAGE_SUITE.json"
    owner = _load_json(owner_path)
    if owner.get("contract_version") != OWNER_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench owner package suite")
    if _sha256(owner_path) != campaign["owner_package_suite_sha256"]:
        raise ValueError("PriorBench owner package suite changed after campaign freeze")
    destination.mkdir(parents=True)
    rows: list[dict[str, Any]] = []
    builds = {str(row["task_id"]): row for row in owner["tasks"]}
    for task_id in campaign["task_ids"]:
        task_id = str(task_id)
        build = builds[task_id]
        public = _score(
            python=python.expanduser().resolve(),
            task_id=task_id,
            package_root=package_root,
            phase="smoke",
            output=destination / task_id / "public",
        )
        hidden = _score(
            python=python.expanduser().resolve(),
            task_id=task_id,
            package_root=package_root,
            phase="confirmatory",
            output=destination / task_id / "hidden",
        )
        if {
            str(public["evaluator_sha256"]),
            str(hidden["evaluator_sha256"]),
        } != {str(build["evaluator_sha256"])}:
            raise ValueError(f"PriorBench evaluator changed: {task_id}")
        rows.append(
            {
                "task_id": task_id,
                "family": build["family"],
                "starter_sha256": build["starter_sha256"],
                "evaluator_sha256": build["evaluator_sha256"],
                "public": {
                    "roc_auc": public["roc_auc"],
                    "average_precision": public["average_precision"],
                    "row_count": public["row_count"],
                },
                "hidden": {
                    "roc_auc": hidden["roc_auc"],
                    "average_precision": hidden["average_precision"],
                    "row_count": hidden["row_count"],
                },
            }
        )
    report = {
        "contract_version": BASELINE_CONTRACT,
        "campaign_contract_version": campaign["contract_version"],
        "status": "sealed_after_campaign_freeze_before_agent_calls",
        "campaign_manifest_sha256": _sha256(campaign_file),
        "campaign_manifest_target_metrics_computed": False,
        "baseline_scoring_timing": "after_cell_freeze_before_agent_calls",
        "used_for_task_or_cell_selection": False,
        "used_for_invalid_candidate_itt_fallback": True,
        "target_agent_calls_seen": False,
        "task_count": len(rows),
        "tasks": rows,
        "next_gate": "freeze_execution_contract",
    }
    atomic_write_json(destination / "PRIORBENCH_BASELINES.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = score_baselines(
        campaign_path=args.campaign, python=args.python, output=args.output
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
