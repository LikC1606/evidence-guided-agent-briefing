#!/usr/bin/env python3
"""Freeze UCI HAR V14 common-random-number replicates before treatment."""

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
    FACTOR_ID,
    FRAMEWORK,
    STRATUM_QUOTAS,
    UNIFORM_PROBABILITY,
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


def freeze(*, suite_root: Path, output: Path) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    suite_path = suite / "SUITE_MANIFEST.json"
    decision_path = suite / "NATIVE_HEADROOM_DECISION.json"
    prior_build_path = suite / "HAR_SOURCE_CONDITIONED_PRIOR_BUILD.json"
    manifest = _load(suite_path)
    decision = _load(decision_path)
    prior_build = _load(prior_build_path)
    if manifest.get("status") != "ready_for_native_headroom":
        raise ValueError("HAR suite is not frozen and ready")
    if manifest.get("treatment_arms_generated") is not False:
        raise ValueError("CRN freeze must precede arm generation")
    if manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("CRN freeze must precede treatment outcomes")
    if (
        decision.get("status") != "admitted"
        or decision.get("treatment_generation_allowed") is not True
        or decision.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("Native admission does not allow treatment")
    if (
        prior_build.get("status") != "ready"
        or prior_build.get("treatment_arms_generated") is not False
        or prior_build.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("source-conditioned prior is not treatment-blind and ready")
    task_ids = [str(value) for value in manifest.get("task_ids", [])]
    if task_ids != [str(value) for value in prior_build.get("task_ids", [])]:
        raise ValueError("prior tasks do not match suite")
    probability = float(prior_build["conditioned_probability_true"])
    if not UNIFORM_PROBABILITY < probability < 1.0:
        raise ValueError("literature probability must exceed uniform and remain below one")

    rows: list[dict[str, object]] = []
    maximum_scanned: dict[str, int] = {}
    prior_hashes: dict[str, str] = {}
    for task_id in task_ids:
        prior_path = suite / task_id / "predictive_prior_preview.json"
        prior = _load(prior_path)
        factors = prior.get("factors")
        if (
            prior.get("prior_readiness") != "ready"
            or not isinstance(factors, list)
            or len(factors) != 1
            or factors[0].get("factor_id") != FACTOR_ID
            or not math.isclose(
                float(factors[0]["probability_true"]), probability, abs_tol=1e-12
            )
        ):
            raise ValueError(f"task prior does not match frozen probability: {task_id}")
        task_rows, scanned = select_crn_replicates(
            task_id=task_id, literature_probability=probability
        )
        rows.extend(task_rows)
        maximum_scanned[task_id] = scanned
        prior_hashes[task_id] = _sha256(prior_path)
    report: dict[str, object] = {
        "contract_version": "egab.uci_har_predictive_v14_crn.v1",
        "status": "frozen_before_treatment",
        "source_suite_manifest_sha256": _sha256(suite_path),
        "source_native_decision_sha256": _sha256(decision_path),
        "source_conditioned_prior_build_sha256": _sha256(prior_build_path),
        "source_prior_sha256": prior_hashes,
        "task_ids": task_ids,
        "framework": FRAMEWORK,
        "factor_id": FACTOR_ID,
        "uniform_probability_true": UNIFORM_PROBABILITY,
        "literature_probability_true": probability,
        "selection_rule": (
            "For each frozen task, scan positive replicate IDs and retain the "
            "earliest draws that fill all predeclared strata."
        ),
        "stratum_definitions": {
            "shared_true": "u < 0.5",
            "literature_only_true": "0.5 <= u < q_literature",
            "shared_false": "u >= q_literature",
        },
        "stratum_quotas_per_task": STRATUM_QUOTAS,
        "replicates_per_task": sum(STRATUM_QUOTAS.values()),
        "maximum_replicate_id_scanned": maximum_scanned,
        "common_random_number_function": "egab.predictive_state.v1_sha256_uint64",
        "startup_seed_function": (
            "sha256(task_id|framework|replicate_id)_uint64_mod_2^31"
        ),
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "agent_mount_allowed": False,
        "rows": rows,
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(suite_root=args.suite_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
