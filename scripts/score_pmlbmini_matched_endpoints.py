#!/usr/bin/env python3
"""Freeze valid PMLBmini incumbents and score one matched outer-test endpoint."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from argparse import Namespace
from pathlib import Path
from typing import Any

try:
    from scripts.pmlbmini_deepscientist_adapter import object_hash, score_endpoint
except ModuleNotFoundError:
    from pmlbmini_deepscientist_adapter import object_hash, score_endpoint


SUMMARY_VERSION = "egab.pmlbmini_matched_endpoint_summary.v1"
DEFAULT_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_arm(pilot_root: Path, arm: str) -> dict[str, Any]:
    run_root = pilot_root / "runs" / arm
    outcome_path = run_root / "normalized" / "outcome_result.json"
    audit_path = run_root / "normalized" / "post_run_audit.json"
    outcome = read_json(outcome_path)
    audit = read_json(audit_path)
    errors: list[str] = []
    if audit.get("status") != "ok":
        errors.append(f"{arm} post-run audit is not ok")
    if outcome.get("valid") is not True:
        errors.append(f"{arm} normalized outcome is not valid")
    if outcome.get("arm") != arm:
        errors.append(f"{arm} normalized outcome arm mismatch")
    candidate = outcome.get("best_candidate")
    if not isinstance(candidate, dict) or not candidate:
        errors.append(f"{arm} normalized outcome lacks best_candidate")
    # Protocol-aware evaluation-count gate. Legacy protocol requires exactly three
    # public evaluations. The unified protocol treats max_evaluator_records as an
    # upper bound: a valid run needs at least a baseline and at most the cap.
    contract_path = pilot_root / "search_task" / "evaluation_contract.json"
    max_evaluations = 3
    if contract_path.is_file():
        try:
            max_evaluations = int(read_json(contract_path).get("max_evaluations") or 0) or 3
        except (OSError, ValueError):
            max_evaluations = 3
    count = int(outcome.get("evaluation_count") or 0)
    if max_evaluations == 3:
        if count != 3:
            errors.append(f"{arm} legacy protocol: expected exactly three public evaluations, got {count}")
    else:
        if count < 1 or count > max_evaluations:
            errors.append(
                f"{arm} unified protocol: evaluation_count {count} outside [1, {max_evaluations}]"
            )
    return {
        "arm": arm,
        "run_root": run_root,
        "outcome_path": outcome_path,
        "audit_path": audit_path,
        "outcome": outcome,
        "audit": audit,
        "candidate": candidate,
        "errors": errors,
    }


def score_matched_endpoints(pilot_root: Path, arms: list[str]) -> dict[str, Any]:
    pilot_root = pilot_root.expanduser().resolve()
    search_task = pilot_root / "search_task"
    endpoint_root = pilot_root / "sealed_endpoint"
    arm_rows = [validate_arm(pilot_root, arm) for arm in arms]
    errors = [error for row in arm_rows for error in row["errors"]]
    if errors:
        raise ValueError("matched endpoint gate failed: " + "; ".join(errors))

    endpoint_result_root = pilot_root / "endpoint_results"
    existing = [endpoint_result_root / f"{arm}.json" for arm in arms if (endpoint_result_root / f"{arm}.json").exists()]
    if existing:
        raise FileExistsError(
            "endpoint already opened for this matched block: " + ", ".join(str(path) for path in existing)
        )

    frozen_root = pilot_root / "frozen_incumbents"
    frozen_rows: list[dict[str, Any]] = []
    for row in arm_rows:
        arm = row["arm"]
        config_path = frozen_root / f"{arm}.json"
        write_json(config_path, row["candidate"])
        frozen_rows.append(
            {
                "arm": arm,
                "config_path": str(config_path),
                "config_hash": object_hash(row["candidate"]),
                "normalized_outcome": str(row["outcome_path"]),
                "normalized_outcome_sha256": sha256_file(row["outcome_path"]),
                "post_run_audit": str(row["audit_path"]),
                "post_run_audit_sha256": sha256_file(row["audit_path"]),
                "public_best_roc_auc": row["outcome"]["best_score"],
            }
        )
    freeze_manifest = {
        "contract_version": "egab.pmlbmini_frozen_incumbents.v1",
        "arms": frozen_rows,
        "all_post_run_audits_ok": True,
        "endpoint_open_authorized": True,
    }
    write_json(frozen_root / "manifest.json", freeze_manifest)

    endpoints: list[dict[str, Any]] = []
    for row in frozen_rows:
        result_path = endpoint_result_root / f"{row['arm']}.json"
        result = score_endpoint(
            Namespace(
                task_root=search_task,
                endpoint_root=endpoint_root,
                incumbent=Path(row["config_path"]),
                arm=row["arm"],
                output=result_path,
            )
        )
        endpoints.append(
            {
                "arm": row["arm"],
                "candidate_hash": row["config_hash"],
                "public_best_roc_auc": row["public_best_roc_auc"],
                "outer_test_roc_auc": result["outer_test_roc_auc"],
                "outer_train_roc_auc": result["outer_train_roc_auc"],
                "generalization_gap": result["outer_train_roc_auc"] - result["outer_test_roc_auc"],
                "endpoint_result": str(result_path),
                "endpoint_result_sha256": sha256_file(result_path),
            }
        )
    by_arm = {row["arm"]: row for row in endpoints}
    treatment = by_arm.get("VERIFIED_POLICY_BRIEF")
    comparisons = []
    if treatment:
        for control in ["NO_BRIEF", "FREE_TEXT_BRIEF"]:
            if control not in by_arm:
                continue
            comparisons.append(
                {
                    "comparison": f"VERIFIED_POLICY_BRIEF - {control}",
                    "public_delta": treatment["public_best_roc_auc"] - by_arm[control]["public_best_roc_auc"],
                    "outer_test_delta": treatment["outer_test_roc_auc"] - by_arm[control]["outer_test_roc_auc"],
                }
            )
    summary = {
        "contract_version": SUMMARY_VERSION,
        "status": "ok",
        "dataset_id": read_json(search_task / "task_context.json")["dataset_id"],
        "outer_fold": read_json(search_task / "task_context.json")["outer_fold"],
        "split_hash": read_json(search_task / "split_manifest.json")["split_hash"],
        "arms": endpoints,
        "comparisons": comparisons,
        "claim_boundary": "One dataset, one outer fold, and one agent seed is an engineering pilot, not confirmatory evidence.",
    }
    write_json(pilot_root / "matched_endpoint_summary.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-root", type=Path, required=True)
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    args = parser.parse_args(argv)
    arms = [item.strip().upper() for item in args.arms.split(",") if item.strip()]
    try:
        summary = score_matched_endpoints(args.pilot_root, arms)
    except (FileExistsError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
