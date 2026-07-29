#!/usr/bin/env python3
"""Freeze a fresh evidence-enabled two-factor PriorBench development gate."""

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
from scripts.build_structural_pmlb_reference import BUILD_CONTRACT as REFERENCE_CONTRACT
from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    PREDICTIVE_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
)
from scripts.prepare_priorbench_v5_bayesian_pilot import _write_public_context
from scripts.prepare_priorbench_v8_agent_pilot import (
    FEATURE_COUNT,
    GENERATORS,
    LABEL_NOISE_RATE,
    SPLIT_ROWS,
    _build_frames,
)
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v10_selection.v1"
PREPARATION_CONTRACT = "egab.priorbench_v10_preparation.v1"
OWNER_SUITE_CONTRACT = "egab.priorbench_v10_owner_suite.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v10_arm_suite.v1"
NAMESPACE = "priorbench-v10-structural-gate-20260728"
TASK_IDS = tuple(f"priorbench-posterior-rule-{index:02d}-v1" for index in range(29, 33))
EXPECTED_PROBABILITIES = {"P001": 0.733333333333, "P002": 0.2}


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
                split: _fixed_seed(NAMESPACE, task_id, split) for split in SPLIT_ROWS
            },
            "obfuscation_seed": _fixed_seed(NAMESPACE, task_id, "obfuscation"),
        }
        for task_id, generator in zip(TASK_IDS, GENERATORS, strict=True)
    ]


def _validate_reference(
    reference_root: Path,
) -> tuple[dict[str, float], dict[str, str]]:
    build_path = reference_root / "STRUCTURAL_REFERENCE_BUILD.json"
    reference_path = reference_root / "reference_class_cases.json"
    prior_path = reference_root / "predictive_prior.json"
    build = _load(build_path)
    reference = _load(reference_path)
    prior = _load(prior_path)
    if build.get("contract_version") != REFERENCE_CONTRACT or build.get("status") != (
        "frozen_structural_reference_ready_before_new_target_tasks"
    ):
        raise ValueError("invalid frozen structural reference build")
    if any(
        build.get(field) is not False
        for field in (
            "target_agent_calls_seen",
            "target_outcomes_seen",
            "treatment_outcomes_seen",
        )
    ):
        raise ValueError("structural reference is not outcome blind")
    errors = [
        *validate_reference_class_cases(reference),
        *validate_reference_class_predictive_prior(prior),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if build.get("reference_class_cases_sha256") != canonical_sha256(reference):
        raise ValueError("structural reference-case hash mismatch")
    if build.get("predictive_prior_sha256") != canonical_sha256(prior):
        raise ValueError("structural predictive-prior hash mismatch")
    if prior.get("reference_cases_sha256") != canonical_sha256(reference):
        raise ValueError("structural predictive prior is not bound to its cases")
    probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in prior["factors"]
    }
    if set(probabilities) != set(EXPECTED_PROBABILITIES):
        raise ValueError("V10 requires exactly P001 and P002")
    for factor_id, expected in EXPECTED_PROBABILITIES.items():
        if abs(probabilities[factor_id] - expected) > 1e-12:
            raise ValueError(f"V10 probability changed for {factor_id}")
    return probabilities, {
        "structural_reference_build_sha256": _sha256(build_path),
        "structural_reference_cases_sha256": _sha256(reference_path),
        "structural_predictive_prior_sha256": _sha256(prior_path),
    }


def _audit_matched_arms(
    *,
    task_root: Path,
    compiled_prior: dict[str, Any],
    manifests: dict[str, dict[str, object]],
) -> dict[str, object]:
    if any(
        row["contract_version"] != PREDICTIVE_ARM_CONTRACT for row in manifests.values()
    ):
        raise ValueError("V10 arms must use the complete evidence-enabled contract")
    probability_arms = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
    if any(not manifests[arm]["evidence_enabled"] for arm in probability_arms):
        raise ValueError("V10 probability arms must receive evidence")
    arm_root = task_root / "arms_v10"
    packet_hashes = {
        _sha256(arm_root / arm / "evidence_packet.json") for arm in probability_arms
    }
    if len(packet_hashes) != 1:
        raise ValueError("V10 probability arms do not share identical evidence")
    packets = _load(arm_root / "LITERATURE_PRIOR" / "evidence_packet.json")
    selected_ids = {str(row["query_id"]) for row in packets["results"]}
    factor_hits: dict[str, dict[str, list[str]]] = {}
    for factor in compiled_prior["factors"]:
        state_hits: dict[str, list[str]] = {}
        for state in ("true", "false"):
            state_ids = {
                str(row["evidence_id"])
                for row in factor["source_refs"]
                if row["state"] == state
            }
            hits = sorted(selected_ids & state_ids)
            if len(hits) != 1:
                raise ValueError(
                    "V10 compact packet must expose one excerpt per state for "
                    f"{factor['factor_id']}"
                )
            state_hits[state] = hits
        factor_hits[str(factor["factor_id"])] = state_hits
    if len(selected_ids) != 2 * len(factor_hits):
        raise ValueError(
            "V10 compact packet must contain two distinct excerpts per factor"
        )
    uniform = _load(arm_root / "UNIFORM_PRIOR" / "task_start_prior.json")
    literature = _load(arm_root / "LITERATURE_PRIOR" / "task_start_prior.json")
    if uniform["factor_text_sha256"] != literature["factor_text_sha256"]:
        raise ValueError("V10 probability arms changed factor wording")
    if [float(row["probability_true"]) for row in uniform["factors"]] != [0.5, 0.5]:
        raise ValueError("V10 uniform arm is not neutral")
    literature_probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in literature["factors"]
    }
    if literature_probabilities != EXPECTED_PROBABILITIES:
        raise ValueError("V10 literature arm changed structural probabilities")
    return {
        "evidence_packet_sha256": next(iter(packet_hashes)),
        "factor_evidence_ids": factor_hits,
        "factor_text_sha256": literature["factor_text_sha256"],
    }


def prepare(*, reference_root: Path, launcher: Path, output: Path) -> dict[str, Any]:
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    probabilities, reference_provenance = _validate_reference(reference)

    destination.mkdir(parents=True)
    specs = task_specs()
    selection = {
        "contract_version": SELECTION_CONTRACT,
        "status": "frozen_before_owner_package_build_or_agent_calls",
        "namespace": NAMESPACE,
        "selection_rule": (
            "One fresh deterministic task from each pre-existing Boolean generator "
            "family; no target observation, outcome, or treatment result used."
        ),
        "selected_task_ids": [row["task_id"] for row in specs],
        "generator_families": [row["generator_family"] for row in specs],
        "experimental_role": "mechanism_resolution_development_gate",
        "reference_class_sampling_match": False,
        "confirmatory_effect_claim_allowed": False,
        "latent_state_used_for_generation": False,
        "target_metrics_seen": False,
        "treatment_outcomes_seen": False,
        "priorbench_v8_or_v9_task_ids_reused": False,
    }
    selection_path = destination / "PRIORBENCH_V10_SELECTION.json"
    atomic_write_json(selection_path, selection)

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
            reference_root=reference,
            expected_probability=probabilities["P001"],
            expected_probabilities=probabilities,
            source_manifest={
                "generator": "priorbench_v10_balanced_boolean_v1",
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
            output_root=task_root / "arms_v10",
            include_permuted=False,
            isolate_probability=False,
            balance_evidence_states=True,
        )
        arm_audit = _audit_matched_arms(
            task_root=task_root,
            compiled_prior=compiled_prior,
            manifests=manifests,
        )
        task_manifests.append(build)
        arm_rows.append(
            {
                "task_id": task_id,
                "generator_family": spec["generator_family"],
                "literature_probabilities": probabilities,
                "uniform_probabilities": {
                    factor_id: 0.5 for factor_id in probabilities
                },
                "matched_arm_audit": arm_audit,
                "arms": {
                    arm: {
                        "manifest_sha256": _sha256(
                            task_root / "arms_v10" / arm / "arm_manifest.json"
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
        "status": "owner_packages_frozen_before_campaign_or_agent_calls",
        "selection_sha256": _sha256(selection_path),
        "task_count": len(task_manifests),
        "tasks": task_manifests,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    arms = {
        "contract_version": ARM_SUITE_CONTRACT,
        "status": "matched_evidence_probability_arms_frozen_before_campaign",
        "task_count": len(arm_rows),
        "arms": list(MAIN_ARMS),
        "probability_arms_receive_identical_evidence_packet": True,
        "evidence_state_sampling": "one_true_and_one_false_per_factor",
        "factor_count": 2,
        "experimental_role": "mechanism_resolution_development_gate",
        "reference_class_sampling_match": False,
        "confirmatory_effect_claim_allowed": False,
        "candidate_set_supplied": False,
        "utility_bridge_supplied": False,
        "online_prior_update": False,
        "tasks": arm_rows,
    }
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE_V10.json", owner)
    atomic_write_json(destination / "ARM_SUITE_V10.json", arms)
    preparation = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "prepared_before_baseline_scoring_or_agent_calls",
        "pilot_task_ids": selection["selected_task_ids"],
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(destination / "OWNER_PACKAGE_SUITE_V10.json"),
        "arm_suite_sha256": _sha256(destination / "ARM_SUITE_V10.json"),
        "literature_probabilities": probabilities,
        "uniform_probabilities": {factor_id: 0.5 for factor_id in probabilities},
        "experimental_role": "mechanism_resolution_development_gate",
        "reference_class_sampling_match": False,
        "confirmatory_effect_claim_allowed": False,
        **reference_provenance,
        "target_metrics_computed": False,
        "target_agent_calls_seen": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V10_PREPARATION.json", preparation)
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
