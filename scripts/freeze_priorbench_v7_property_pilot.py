#!/usr/bin/env python3
"""Freeze a balanced, outcome-blind property pilot for PriorBench-v7."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import _file_manifest, _sha256
from scripts.build_priorbench_v2_heldout_tasks import _boolean_target
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


FREEZE_CONTRACT = "egab.priorbench_v7_property_freeze.v1"
TASK_CONTRACT = "egab.priorbench_v7_property_task.v1"
NAMESPACE = "priorbench-v7-property-20260728"
GENERATORS = (
    "interaction_xor2",
    "interaction_parity3",
    "interaction_multiplexer",
    "additive_threshold",
)
TASKS_PER_GENERATOR = 8
DATASET_ROWS = 1600
FEATURE_COUNT = 20
LABEL_NOISE_RATE = 0.08
MIN_BRIER_IMPROVEMENT = 0.02


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _fixed_seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**31)


def task_specs() -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    index = 0
    for replicate in range(1, TASKS_PER_GENERATOR + 1):
        for generator in GENERATORS:
            index += 1
            task_id = f"priorbench-property-v7-{index:03d}"
            specs.append(
                {
                    "task_id": task_id,
                    "generator_family": generator,
                    "generator_replicate": replicate,
                    "dataset_seed": _fixed_seed(NAMESPACE, task_id, "dataset"),
                    "obfuscation_seed": _fixed_seed(
                        NAMESPACE, task_id, "obfuscation"
                    ),
                }
            )
    return specs


def _build_frame(spec: dict[str, Any]) -> pd.DataFrame:
    generator = np.random.default_rng(int(spec["dataset_seed"]))
    latent = generator.integers(
        0, 2, size=(DATASET_ROWS, FEATURE_COUNT), dtype=np.int64
    )
    target = _boolean_target(latent, str(spec["generator_family"])).astype(int)
    noise = generator.random(DATASET_ROWS) < LABEL_NOISE_RATE
    target = np.bitwise_xor(target, noise.astype(int))
    obfuscator = np.random.default_rng(int(spec["obfuscation_seed"]))
    permutation = obfuscator.permutation(FEATURE_COUNT)
    flips = obfuscator.integers(0, 2, size=FEATURE_COUNT, dtype=np.int64)
    observed = np.bitwise_xor(latent[:, permutation], flips)
    frame = pd.DataFrame(
        observed, columns=[f"f{feature:03d}" for feature in range(FEATURE_COUNT)]
    )
    frame.insert(
        0, "row_id", [f"row{row:06d}" for row in range(DATASET_ROWS)]
    )
    frame["target"] = target
    if set(frame["target"]) != {0, 1}:
        raise ValueError(f"task lacks both target classes: {spec['task_id']}")
    return frame


def freeze(*, reference_root: Path, output: Path) -> dict[str, Any]:
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    prior = _load(reference / "predictive_prior.json")
    reference_build = _load(reference / "V5_REFERENCE_CALIBRATION.json")
    factors = prior.get("factors")
    if not isinstance(factors, list) or len(factors) != 1:
        raise ValueError("V7 requires exactly one frozen reference factor")
    factor = factors[0]
    if factor.get("posterior_alpha") != 11.0 or factor.get("posterior_beta") != 4.0:
        raise ValueError("V7 requires the frozen Beta(11,4) source prior")
    literature_probability = float(factor["probability_true"])
    if reference_build.get("status") != (
        "frozen_before_new_target_profiles_or_agent_calls"
    ):
        raise ValueError("reference build is not frozen")

    destination.mkdir(parents=True)
    task_rows: list[dict[str, Any]] = []
    for spec in task_specs():
        task_root = destination / str(spec["task_id"])
        task_root.mkdir()
        frame = _build_frame(spec)
        frame.to_csv(task_root / "owner_data.csv", index=False, lineterminator="\n")
        identity = {
            "contract_version": TASK_CONTRACT,
            **spec,
            "dataset_rows": DATASET_ROWS,
            "feature_count": FEATURE_COUNT,
            "label_noise_rate": LABEL_NOISE_RATE,
            "latent_property_state_assigned": False,
            "target_metrics_computed": False,
        }
        atomic_write_json(task_root / "task_manifest.json", identity)
        task_rows.append(
            {
                "task_id": spec["task_id"],
                "generator_family": spec["generator_family"],
                "generator_replicate": spec["generator_replicate"],
                "task_manifest_sha256": canonical_sha256(identity),
                "file_manifest": _file_manifest(task_root),
            }
        )

    shutil.copy2(reference / "predictive_prior.json", destination / "predictive_prior.json")
    freeze_payload = {
        "contract_version": FREEZE_CONTRACT,
        "status": "frozen_before_property_scoring",
        "purpose": "property_prior_mechanism_pilot_not_external_generalization",
        "namespace": NAMESPACE,
        "task_population_rule": (
            "Full balanced factorial over the four Boolean generator families already "
            "defined before the V6 result, with eight fresh deterministic datasets per "
            "family and no outcome-based task selection."
        ),
        "task_count": len(task_rows),
        "generator_families": list(GENERATORS),
        "tasks_per_generator": TASKS_PER_GENERATOR,
        "dataset_rows": DATASET_ROWS,
        "feature_count": FEATURE_COUNT,
        "label_noise_rate": LABEL_NOISE_RATE,
        "latent_state_used_for_generation": False,
        "generator_to_property_label_mapping_used": False,
        "property_state_computed": False,
        "target_metrics_computed": False,
        "agent_calls_seen": False,
        "property_definition": (
            "Mean hidden ROC-AUC gain of the exact bounded joint probe over the "
            "additive scorer across five frozen n=96 splits is at least 0.01."
        ),
        "literature_prior": {
            "distribution": "Beta(11,4)",
            "probability_true": literature_probability,
            "predictive_prior_sha256": _sha256(reference / "predictive_prior.json"),
            "reference_build_sha256": _sha256(
                reference / "V5_REFERENCE_CALIBRATION.json"
            ),
        },
        "uniform_control": {
            "distribution": "Beta(1,1)",
            "probability_true": 0.5,
        },
        "primary_endpoint": "mean_brier_score_over_empirically_measured_states",
        "secondary_endpoint": "mean_log_loss_over_empirically_measured_states",
        "gate": {
            "all_tasks_valid": True,
            "both_property_states_observed": True,
            "minimum_literature_brier_improvement": MIN_BRIER_IMPROVEMENT,
            "literature_log_loss_improvement_positive": True,
        },
        "tasks": task_rows,
    }
    atomic_write_json(destination / "PRIORBENCH_V7_FREEZE.json", freeze_payload)
    return freeze_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(reference_root=args.reference_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
