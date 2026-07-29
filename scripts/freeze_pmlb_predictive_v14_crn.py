#!/usr/bin/env python3
"""Freeze V14 common-random-number replicates before treatment generation."""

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

from scripts.run_fixed_prior_campaign import fixed_startup_seed
from scripts.startup_belief import _predictive_draw
from scripts.task_prior_contracts import atomic_write_json


CRN_CONTRACT = "egab.pmlb_predictive_v14_crn.v1"
SUITE_CONTRACT = "egab.pmlb_predictive_v14_suite.v1"
ORDERED_SUITE_CONTRACT = "egab.pmlb_ordered_shape_candidate_suite.v1"
FRAMEWORK = "autoresearch"
FACTOR_ID = "P001"
UNIFORM_PROBABILITY = 0.5
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}
MAXIMUM_REPLICATE_ID = 100_000


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stratum(draw: float, literature_probability: float) -> str:
    if draw < UNIFORM_PROBABILITY:
        return "shared_true"
    if draw < literature_probability:
        return "literature_only_true"
    return "shared_false"


def select_crn_replicates(
    *, task_id: str, literature_probability: float
) -> tuple[list[dict[str, object]], int]:
    if not UNIFORM_PROBABILITY < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    selected: list[dict[str, object]] = []
    counts = {name: 0 for name in STRATUM_QUOTAS}
    for replicate_id in range(1, MAXIMUM_REPLICATE_ID + 1):
        startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = _stratum(draw, literature_probability)
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        selected.append(
            {
                "task_id": task_id,
                "framework": FRAMEWORK,
                "replicate_id": replicate_id,
                "startup_seed": startup_seed,
                "factor_id": FACTOR_ID,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "stratum": stratum,
                "stratum_rank": counts[stratum],
            }
        )
        if counts == STRATUM_QUOTAS:
            selected.sort(key=lambda row: int(row["replicate_id"]))
            return selected, replicate_id
    raise ValueError("unable to satisfy V14 CRN quotas within the frozen search range")


def freeze(*, suite_root: Path, output: Path) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    suite_manifest = _load(suite_manifest_path)
    suite_contract = suite_manifest.get("contract_version")
    if suite_contract not in {SUITE_CONTRACT, ORDERED_SUITE_CONTRACT}:
        raise ValueError("not a V14 PMLB predictive benchmark suite")
    if suite_manifest.get("status") != "ready_for_native_headroom":
        raise ValueError("V14 suite is not ready for CRN freeze")
    if suite_manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("CRN freeze must precede treatment outcomes")
    if suite_manifest.get("treatment_arms_generated") is not False:
        raise ValueError("CRN freeze must precede treatment generation")
    conditioned_build_path = suite / "ORDERED_SOURCE_CONDITIONED_PRIOR_BUILD.json"
    conditioned_build: dict[str, Any] | None = None
    if suite_contract == ORDERED_SUITE_CONTRACT:
        headroom = _load(suite / "NATIVE_HEADROOM_DECISION.json")
        if (
            headroom.get("status") != "admitted"
            or headroom.get("treatment_generation_allowed") is not True
            or headroom.get("treatment_outcomes_seen") is not False
        ):
            raise ValueError("ordered-shape suite did not pass frozen Native headroom")
        conditioned_build = _load(conditioned_build_path)
        if (
            conditioned_build.get("status") != "ready"
            or conditioned_build.get("treatment_arms_generated") is not False
            or conditioned_build.get("treatment_outcomes_seen") is not False
        ):
            raise ValueError("ordered-shape source-conditioned prior is not frozen")
    task_ids = suite_manifest.get("task_ids")
    if not isinstance(task_ids, list) or len(task_ids) != 2:
        raise ValueError("V14 CRN protocol requires exactly two frozen tasks")

    rows: list[dict[str, object]] = []
    prior_hashes: dict[str, str] = {}
    maximum_scanned: dict[str, int] = {}
    literature_probabilities: dict[str, float] = {}
    for task_id_value in task_ids:
        task_id = str(task_id_value)
        prior_path = suite / task_id / "predictive_prior_preview.json"
        prior = _load(prior_path)
        factors = prior.get("factors")
        if (
            prior.get("prior_readiness") != "ready"
            or not isinstance(factors, list)
            or len(factors) != 1
            or not isinstance(factors[0], dict)
            or factors[0].get("factor_id") != FACTOR_ID
        ):
            raise ValueError(f"V14 task has no single ready predictive factor: {task_id}")
        probability = factors[0].get("probability_true")
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise ValueError(f"V14 literature probability is invalid: {task_id}")
        literature_probability = float(probability)
        task_rows, scanned = select_crn_replicates(
            task_id=task_id, literature_probability=literature_probability
        )
        rows.extend(task_rows)
        maximum_scanned[task_id] = scanned
        literature_probabilities[task_id] = literature_probability
        prior_hashes[task_id] = _sha256(prior_path)

    if len(set(literature_probabilities.values())) != 1:
        raise ValueError("V14 tasks do not share one literature sampling distribution")
    probability = next(iter(literature_probabilities.values()))
    declared_probability = (
        suite_manifest.get("reference_prior_probability")
        if conditioned_build is None
        else conditioned_build.get("conditioned_probability_true")
    )
    if not math.isclose(float(declared_probability), probability, abs_tol=1e-12):
        raise ValueError("suite and task literature probabilities disagree")
    manifest: dict[str, object] = {
        "contract_version": CRN_CONTRACT,
        "status": "frozen_before_treatment",
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_conditioned_prior_build_sha256": (
            _sha256(conditioned_build_path) if conditioned_build is not None else None
        ),
        "source_prior_sha256": prior_hashes,
        "task_ids": [str(value) for value in task_ids],
        "framework": FRAMEWORK,
        "factor_id": FACTOR_ID,
        "uniform_probability_true": UNIFORM_PROBABILITY,
        "literature_probability_true": probability,
        "selection_rule": (
            "For each frozen task, scan positive integer replicate IDs from 1 and "
            "retain the earliest draws that fill all predeclared strata."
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
        "startup_seed_function": "sha256(task_id|framework|replicate_id)_uint64_mod_2^31",
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "agent_mount_allowed": False,
        "rows": rows,
    }
    atomic_write_json(destination, manifest)
    return manifest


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
