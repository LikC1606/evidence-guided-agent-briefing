#!/usr/bin/env python3
"""Prepare fresh balanced tasks for the PriorBench-v9 agent replication."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import _file_manifest, _sha256, _write_task
from scripts.freeze_priorbench_v7_property_pilot import FREEZE_CONTRACT
from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    PREDICTIVE_ISOLATED_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
)
from scripts.prepare_priorbench_v5_bayesian_pilot import _write_public_context
from scripts.prepare_priorbench_v6_conflict_pilot import _neutral_reference
from scripts.prepare_priorbench_v8_agent_pilot import (
    FEATURE_COUNT,
    GENERATORS,
    LABEL_NOISE_RATE,
    SPLIT_ROWS,
    _build_frames,
    _fixed_seed,
)
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    validate_reference_class_predictive_prior,
)
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v9_selection.v1"
PREPARATION_CONTRACT = "egab.priorbench_v9_preparation.v1"
OWNER_SUITE_CONTRACT = "egab.priorbench_v9_owner_suite.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v9_arm_suite.v1"
PROPERTY_RESULT_CONTRACT = "egab.priorbench_v7_property_result.v1"
NAMESPACE = "priorbench-v9-agent-replication-20260728"
TASK_IDS = tuple(f"priorbench-posterior-rule-{index:02d}-v1" for index in range(25, 29))


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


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


def _validate_property_prior(
    *, reference_root: Path, property_freeze_root: Path, property_result_root: Path
) -> tuple[dict[str, Any], dict[str, str]]:
    source_prior_path = reference_root / "predictive_prior.json"
    property_prior_path = property_freeze_root / "predictive_prior.json"
    freeze_path = property_freeze_root / "PRIORBENCH_V7_FREEZE.json"
    result_path = property_result_root / "PRIORBENCH_V7_RESULT.json"
    source_prior = _load(source_prior_path)
    errors = validate_reference_class_predictive_prior(source_prior)
    if errors:
        raise ValueError("; ".join(errors))
    freeze = _load(freeze_path)
    result = _load(result_path)
    if freeze.get("contract_version") != FREEZE_CONTRACT:
        raise ValueError("invalid PriorBench-v7 property freeze")
    if result.get("contract_version") != PROPERTY_RESULT_CONTRACT or result.get(
        "decision"
    ) != "pass":
        raise ValueError("PriorBench-v7 property prior did not pass")
    if result.get("freeze_sha256") != _sha256(freeze_path):
        raise ValueError("PriorBench-v7 result is not bound to the property freeze")
    prior_sha256 = _sha256(source_prior_path)
    if prior_sha256 != _sha256(property_prior_path):
        raise ValueError("reference and property-pilot predictive priors differ")
    if freeze.get("literature_prior", {}).get("predictive_prior_sha256") != prior_sha256:
        raise ValueError("property freeze prior hash mismatch")
    if float(source_prior["factors"][0]["probability_true"]) != 0.733333333333:
        raise ValueError("V9 requires the frozen Beta(11,4) source probability")
    return source_prior, {
        "predictive_prior_sha256": prior_sha256,
        "property_freeze_sha256": _sha256(freeze_path),
        "property_result_sha256": _sha256(result_path),
    }


def prepare(
    *,
    reference_root: Path,
    property_freeze_root: Path,
    property_result_root: Path,
    launcher: Path,
    output: Path,
) -> dict[str, Any]:
    reference = reference_root.expanduser().resolve()
    property_freeze = property_freeze_root.expanduser().resolve()
    property_result = property_result_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_prior, property_provenance = _validate_property_prior(
        reference_root=reference,
        property_freeze_root=property_freeze,
        property_result_root=property_result,
    )
    probability_true = float(source_prior["factors"][0]["probability_true"])

    destination.mkdir(parents=True)
    specs = task_specs()
    selection = {
        "contract_version": SELECTION_CONTRACT,
        "status": "frozen_before_owner_package_build_or_agent_calls",
        "namespace": NAMESPACE,
        "selection_rule": (
            "One fresh deterministic task from each pre-existing Boolean generator "
            "family; no visible, public, hidden, V8, or treatment outcome used."
        ),
        "selected_task_ids": [row["task_id"] for row in specs],
        "generator_families": [row["generator_family"] for row in specs],
        "latent_state_used_for_generation": False,
        "target_metrics_seen": False,
        "treatment_outcomes_seen": False,
        "priorbench_v8_task_ids_reused": False,
    }
    selection_path = destination / "PRIORBENCH_V9_SELECTION.json"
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
                "generator": "priorbench_v9_balanced_boolean_v1",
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
            output_root=task_root / "arms_v9",
            include_permuted=False,
            isolate_probability=True,
        )
        if any(
            row["contract_version"] != PREDICTIVE_ISOLATED_ARM_CONTRACT
            for row in manifests.values()
        ):
            raise ValueError("V9 arm contract is not probability-isolated")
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
                            task_root / "arms_v9" / arm / "arm_manifest.json"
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
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE_V9.json", owner)
    atomic_write_json(destination / "ARM_SUITE_V9.json", arms)
    preparation = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "prepared_before_baseline_scoring_or_agent_calls",
        "pilot_task_ids": selection["selected_task_ids"],
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(destination / "OWNER_PACKAGE_SUITE_V9.json"),
        "arm_suite_sha256": _sha256(destination / "ARM_SUITE_V9.json"),
        "literature_probability_true": probability_true,
        "uniform_probability_true": 0.5,
        **property_provenance,
        "target_metrics_computed": False,
        "target_agent_calls_seen": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V9_PREPARATION.json", preparation)
    return preparation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--property-freeze-root", type=Path, required=True)
    parser.add_argument("--property-result-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare(
        reference_root=args.reference_root,
        property_freeze_root=args.property_freeze_root,
        property_result_root=args.property_result_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
