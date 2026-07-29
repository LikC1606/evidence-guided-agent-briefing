#!/usr/bin/env python3
"""Freeze AutoResearch common-random-number strata for DREAM4 V14."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_predictive_v14_crn import (
    STRATUM_QUOTAS,
    select_crn_replicates,
)
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(*, suite_root: Path, output: Path) -> dict[str, Any]:
    suite = suite_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    manifest_path = suite / "SUITE_MANIFEST.json"
    manifest = _load(manifest_path)
    if (
        manifest.get("contract_version") != "egab.dream4_predictive_v14_suite.v1"
        or manifest.get("status") != "ready_for_crn_freeze"
    ):
        raise ValueError("DREAM4 V14 suite is not ready for CRN freeze")
    if manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("CRNs must be frozen before treatment outcomes")
    probability = float(manifest["literature_probability_true"])
    if not math.isclose(probability, 0.923076923077, abs_tol=1e-12):
        raise ValueError("unexpected frozen DREAM4 literature probability")
    task_ids = [str(value) for value in manifest["task_ids"]]
    rows: list[dict[str, Any]] = []
    maximum_scanned: dict[str, int] = {}
    prior_sha256: dict[str, str] = {}
    for task_id in task_ids:
        prior_path = suite / task_id / "predictive_prior_preview.json"
        prior = _load(prior_path)
        observed = float(prior["factors"][0]["probability_true"])
        if not math.isclose(observed, probability, abs_tol=1e-12):
            raise ValueError(f"DREAM4 task prior probability mismatch: {task_id}")
        selected, scanned = select_crn_replicates(
            task_id=task_id, literature_probability=probability
        )
        rows.extend(selected)
        maximum_scanned[task_id] = scanned
        prior_sha256[task_id] = _sha256(prior_path)
    report = {
        "contract_version": "egab.dream4_predictive_v14_crn.v1",
        "status": "frozen_before_treatment",
        "source_suite_manifest_sha256": _sha256(manifest_path),
        "source_prior_sha256": prior_sha256,
        "task_ids": task_ids,
        "development_task_id": str(manifest["development_task_id"]),
        "confirmatory_task_ids": [str(value) for value in manifest["confirmatory_task_ids"]],
        "framework": "autoresearch",
        "factor_id": "P001",
        "uniform_probability_true": 0.5,
        "literature_probability_true": probability,
        "selection_rule": (
            "For each frozen task, scan positive integer replicate IDs and retain the "
            "earliest draws that fill the predeclared causal-stratum quotas."
        ),
        "stratum_definitions": {
            "shared_true": "u < 0.5",
            "literature_only_true": "0.5 <= u < 0.923076923077",
            "shared_false": "u >= 0.923076923077",
        },
        "stratum_quotas_per_task": dict(STRATUM_QUOTAS),
        "replicates_per_task": sum(STRATUM_QUOTAS.values()),
        "maximum_replicate_id_scanned": maximum_scanned,
        "common_random_number_function": "egab.predictive_state.v1_sha256_uint64",
        "startup_seed_function": "sha256(task_id|framework|replicate_id)_uint64_mod_2^31",
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "rows": rows,
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = freeze(suite_root=args.suite_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
