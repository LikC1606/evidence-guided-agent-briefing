#!/usr/bin/env python3
"""Prepare fresh balanced tasks for the PriorBench-v8 agent pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import _file_manifest, _sha256, _write_task
from scripts.build_priorbench_v2_heldout_tasks import _boolean_target
from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    PREDICTIVE_ISOLATED_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
)
from scripts.prepare_priorbench_v5_bayesian_pilot import _write_public_context
from scripts.prepare_priorbench_v6_conflict_pilot import _neutral_reference
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v8_selection.v1"
PREPARATION_CONTRACT = "egab.priorbench_v8_preparation.v1"
OWNER_SUITE_CONTRACT = "egab.priorbench_v8_owner_suite.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v8_arm_suite.v1"
NAMESPACE = "priorbench-v8-agent-20260728"
TASK_IDS = tuple(f"priorbench-posterior-rule-{index:02d}-v1" for index in range(21, 25))
GENERATORS = (
    "interaction_xor2",
    "interaction_parity3",
    "interaction_multiplexer",
    "additive_threshold",
)
SPLIT_ROWS = {"train": 96, "public": 128, "hidden": 1024}
FEATURE_COUNT = 20
LABEL_NOISE_RATE = 0.08


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _fixed_seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**31)


def task_specs() -> list[dict[str, Any]]:
    return [
        {
            "task_id": task_id,
            "selection_key": hashlib.sha256(
                f"{NAMESPACE}|{task_id}".encode("utf-8")
            ).hexdigest(),
            "generator_family": generator,
            "feature_count": FEATURE_COUNT,
            "label_noise_rate": LABEL_NOISE_RATE,
            "split_rows": dict(SPLIT_ROWS),
            "split_seeds": {
                split: _fixed_seed(NAMESPACE, task_id, split)
                for split in SPLIT_ROWS
            },
            "obfuscation_seed": _fixed_seed(NAMESPACE, task_id, "obfuscation"),
        }
        for task_id, generator in zip(TASK_IDS, GENERATORS, strict=True)
    ]


def _build_frames(
    spec: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    obfuscator = np.random.default_rng(int(spec["obfuscation_seed"]))
    permutation = obfuscator.permutation(FEATURE_COUNT)
    flips = obfuscator.integers(0, 2, size=FEATURE_COUNT, dtype=np.int64)
    prefixes = {"train": "tr", "public": "pu", "hidden": "hi"}

    def generate(split: str) -> pd.DataFrame:
        rows = int(spec["split_rows"][split])
        generator = np.random.default_rng(int(spec["split_seeds"][split]))
        latent = generator.integers(
            0, 2, size=(rows, FEATURE_COUNT), dtype=np.int64
        )
        target = _boolean_target(latent, str(spec["generator_family"])).astype(int)
        noise = generator.random(rows) < LABEL_NOISE_RATE
        target = np.bitwise_xor(target, noise.astype(int))
        observed = np.bitwise_xor(latent[:, permutation], flips)
        frame = pd.DataFrame(
            observed,
            columns=[f"f{feature:03d}" for feature in range(FEATURE_COUNT)],
        )
        frame.insert(
            0,
            "row_id",
            [f"{prefixes[split]}{row:06d}" for row in range(rows)],
        )
        frame["target"] = target
        if set(frame["target"]) != {0, 1}:
            raise ValueError(f"task split lacks both classes: {spec['task_id']}/{split}")
        return frame

    identity = {
        "generator_family": spec["generator_family"],
        "feature_permutation": permutation.tolist(),
        "feature_flips": flips.tolist(),
        "label_noise_rate": LABEL_NOISE_RATE,
        "latent_property_state_assigned": False,
    }
    return generate("train"), generate("public"), generate("hidden"), identity


def prepare(*, reference_root: Path, launcher: Path, output: Path) -> dict[str, Any]:
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_prior = _load(reference / "predictive_prior.json")
    errors = validate_reference_class_predictive_prior(source_prior)
    if errors:
        raise ValueError("; ".join(errors))
    probability_true = float(source_prior["factors"][0]["probability_true"])
    if probability_true != 0.733333333333:
        raise ValueError("V8 requires the frozen Beta(11,4) source probability")

    destination.mkdir(parents=True)
    specs = task_specs()
    selection = {
        "contract_version": SELECTION_CONTRACT,
        "status": "frozen_before_owner_package_build_or_agent_calls",
        "namespace": NAMESPACE,
        "selection_rule": (
            "One fresh deterministic task from each pre-existing Boolean generator "
            "family; no visible, public, hidden, or treatment outcome used."
        ),
        "selected_task_ids": [row["task_id"] for row in specs],
        "generator_families": [row["generator_family"] for row in specs],
        "latent_state_used_for_generation": False,
        "target_metrics_seen": False,
        "treatment_outcomes_seen": False,
    }
    selection_path = destination / "PRIORBENCH_V8_SELECTION.json"
    atomic_write_json(selection_path, selection)

    neutral_root = destination / "reference_compile"
    _neutral_reference(reference, neutral_root)
    task_manifests: list[dict[str, Any]] = []
    arm_rows: list[dict[str, Any]] = []
    for spec in specs:
        train, public, hidden, identity = _build_frames(spec)
        task_id = str(spec["task_id"])
        build = _write_task(
            root=destination,
            launcher=launcher.expanduser().resolve(),
            selected=spec,
            family="anonymous_discrete",
            train=train,
            public_frame=public,
            hidden=hidden,
            identity=identity,
            reference_root=neutral_root,
            expected_probability=probability_true,
            source_manifest={
                "generator": "priorbench_v8_balanced_boolean_v1",
                "generator_family": spec["generator_family"],
                "selection_key": spec["selection_key"],
                "split_seeds": spec["split_seeds"],
                "target_outcomes_used": False,
            },
        )
        task_root = destination / task_id
        _write_public_context(task_root)
        agent = task_root / "agent_seed"
        build["agent_seed_manifest"] = _file_manifest(agent)
        atomic_write_json(task_root / "build_manifest.json", build)
        reference_cases = _load(task_root / "reference_class_cases.json")
        compiled_prior = _load(task_root / "predictive_prior.json")
        headroom = build_prospective_headroom_audit(
            task_id=task_id, evaluator_sha256=str(build["evaluator_sha256"])
        )
        atomic_write_json(task_root / "prospective_headroom_audit.json", headroom)
        manifests = generate_predictive_prior_v13_arms(
            package_root=task_root / "prior_package",
            reference_cases=reference_cases,
            compiled_prior=compiled_prior,
            headroom_audit=headroom,
            output_root=task_root / "arms_v8",
            include_permuted=False,
            isolate_probability=True,
        )
        if any(
            row["contract_version"] != PREDICTIVE_ISOLATED_ARM_CONTRACT
            for row in manifests.values()
        ):
            raise ValueError("V8 arm contract is not probability-isolated")
        task_manifests.append(build)
        arm_rows.append(
            {
                "task_id": task_id,
                "generator_family": spec["generator_family"],
                "literature_probability_true": probability_true,
                "uniform_probability_true": 0.5,
                "factor_text_sha256": compiled_prior["factor_text_sha256"],
                "arms": {
                    arm: {
                        "manifest_sha256": _sha256(
                            task_root / "arms_v8" / arm / "arm_manifest.json"
                        ),
                        "evidence_enabled": manifest["evidence_enabled"],
                        "prior_enabled": manifest["prior_enabled"],
                    }
                    for arm, manifest in manifests.items()
                },
            }
        )

    owner = {
        "contract_version": OWNER_SUITE_CONTRACT,
        "status": "owner_packages_frozen_before_campaign_manifest",
        "selection_sha256": _sha256(selection_path),
        "task_count": len(task_manifests),
        "tasks": task_manifests,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    arms = {
        "contract_version": ARM_SUITE_CONTRACT,
        "status": "isolated_base_probability_arms_frozen_before_campaign",
        "task_count": len(arm_rows),
        "arms": list(MAIN_ARMS),
        "probability_arms_receive_evidence_packet": False,
        "candidate_set_supplied": False,
        "utility_bridge_supplied": False,
        "online_prior_update": False,
        "tasks": arm_rows,
    }
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE_V8.json", owner)
    atomic_write_json(destination / "ARM_SUITE_V8.json", arms)
    preparation = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "prepared_before_baseline_scoring_or_agent_calls",
        "pilot_task_ids": selection["selected_task_ids"],
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(destination / "OWNER_PACKAGE_SUITE_V8.json"),
        "arm_suite_sha256": _sha256(destination / "ARM_SUITE_V8.json"),
        "literature_probability_true": probability_true,
        "uniform_probability_true": 0.5,
        "target_metrics_computed": False,
        "target_agent_calls_seen": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V8_PREPARATION.json", preparation)
    return preparation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare(
        reference_root=args.reference_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
