#!/usr/bin/env python3
"""Freeze outcome-blind held-out PriorBench v2 task selection."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_priorbench_v1_selection import (
    AEON_COMMIT,
    AEON_SOURCE_PATH,
    AEON_SOURCE_SHA256,
    _fixed_seed,
    _git_blob,
    _sha256_bytes,
    select_ucr_tasks,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.priorbench_v2_heldout_selection.v1"
DEVELOPMENT_SELECTION_CONTRACT = "egab.priorbench_v1_selection.v1"
TASK_COUNT_PER_FAMILY = 3
BOOLEAN_SPLIT_ROWS = {"train": 96, "public": 128, "hidden": 1024}
BOOLEAN_FEATURE_COUNT = 8
BOOLEAN_NOISE_RATE = 0.08
SELECTION_NAMESPACE = "priorbench-v2-heldout-20260726"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def build_boolean_selection() -> list[dict[str, Any]]:
    specifications = (
        ("interaction_parity3", "true"),
        ("interaction_multiplexer", "true"),
        ("additive_threshold", "false"),
    )
    rows: list[dict[str, Any]] = []
    for index, (generator_family, latent_state) in enumerate(specifications, start=1):
        task_id = f"priorbench-heldout-rule-{index:02d}-v1"
        rows.append(
            {
                "task_id": task_id,
                "family": "boolean_rule",
                "selection_key": _key(SELECTION_NAMESPACE, task_id, generator_family),
                "generator_family": generator_family,
                "latent_state": latent_state,
                "latent_state_agent_visible": False,
                "feature_count": BOOLEAN_FEATURE_COUNT,
                "label_noise_rate": BOOLEAN_NOISE_RATE,
                "split_rows": dict(BOOLEAN_SPLIT_ROWS),
                "split_seeds": {
                    split: _fixed_seed(SELECTION_NAMESPACE, task_id, split)
                    for split in BOOLEAN_SPLIT_ROWS
                },
                "obfuscation_seed": _fixed_seed(
                    SELECTION_NAMESPACE, task_id, "obfuscation"
                ),
                "target_outcomes_used": False,
                "hidden_labels_agent_visible": False,
                "source_identity_agent_visible": False,
                "owner_hidden_endpoint": "independent_generated_hidden_roc_auc",
            }
        )
    return rows


def freeze_selection(
    *,
    development_selection: Path,
    aeon_repository: Path,
    sktime_repository: Path,
    ucr_cache: Path,
    output: Path,
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    development_path = development_selection.expanduser().resolve()
    development = _load(development_path)
    if development.get("contract_version") != DEVELOPMENT_SELECTION_CONTRACT:
        raise ValueError("invalid development selection contract")
    development_ucr = {
        str(row["dataset"])
        for row in development["families"]["ucr"]["selected_tasks"]
    }
    development_pmlb = {
        str(row["dataset"])
        for row in development["families"]["pmlb"]["selected_tasks"]
    }
    aeon_source = _git_blob(
        aeon_repository.expanduser().resolve(), AEON_COMMIT, AEON_SOURCE_PATH
    )
    if _sha256_bytes(aeon_source) != AEON_SOURCE_SHA256:
        raise ValueError("Aeon frozen source hash mismatch")
    ucr_rows, ucr_audit = select_ucr_tasks(
        aeon_source=aeon_source,
        aeon_repository=aeon_repository,
        sktime_repository=sktime_repository,
        cache_root=ucr_cache,
        target_exclusions=development_ucr,
        selection_count=TASK_COUNT_PER_FAMILY,
        task_id_prefix="priorbench-heldout-sequence",
        selection_namespace=SELECTION_NAMESPACE,
    )
    if development_ucr & {str(row["dataset"]) for row in ucr_rows}:
        raise ValueError("held-out UCR selection overlaps development targets")
    boolean_rows = build_boolean_selection()
    prior_calibration = development.get("prior_calibration")
    if not isinstance(prior_calibration, dict):
        raise ValueError("development prior calibration is missing")
    task_ids = [
        *[str(row["task_id"]) for row in ucr_rows],
        *[str(row["task_id"]) for row in boolean_rows],
    ]
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_any_heldout_target_agent_call",
        "selection_namespace": SELECTION_NAMESPACE,
        "selection_rule": (
            "Exclude every development target, then choose the first three eligible "
            "UCR datasets by the pre-existing SHA256 order; use a frozen 2:1 "
            "non-additive/additive Boolean prior-predictive block."
        ),
        "development_selection_sha256": _sha256(development_path),
        "development_task_ids": list(development["task_ids"]),
        "development_ucr_datasets_excluded": sorted(development_ucr),
        "development_pmlb_datasets_excluded": sorted(development_pmlb),
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "treatment_outcomes_used_for_selection": False,
        "agent_mount_allowed": False,
        "prior_calibration": prior_calibration,
        "families": {
            "ucr": {
                "selected_tasks": ucr_rows,
                "candidate_audit": ucr_audit,
            },
            "boolean": {
                "selected_tasks": boolean_rows,
                "state_sampling": "fixed_stratified_prior_predictive_2_true_1_false",
            },
        },
        "task_ids": task_ids,
        "task_count": len(task_ids),
        "next_gate": "build_owner_packages_before_arm_or_agent_generation",
    }
    if len(task_ids) != 2 * TASK_COUNT_PER_FAMILY:
        raise ValueError("held-out selection must contain six tasks")
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development-selection", type=Path, required=True)
    parser.add_argument("--aeon-repository", type=Path, required=True)
    parser.add_argument("--sktime-repository", type=Path, required=True)
    parser.add_argument("--ucr-cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_selection(
        development_selection=args.development_selection,
        aeon_repository=args.aeon_repository,
        sktime_repository=args.sktime_repository,
        ucr_cache=args.ucr_cache,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
