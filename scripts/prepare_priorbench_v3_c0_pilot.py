#!/usr/bin/env python3
"""Freeze two C0-conditioned PriorBench tasks and their four startup arms."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import (
    SUITE_CONTRACT as OWNER_SUITE_CONTRACT,
    _file_manifest,
    _sha256,
    _write_task,
)
from scripts.build_priorbench_v2_heldout_tasks import build_boolean_frames
from scripts.condition_task_prior import INPUT_CONTRACT, condition_task_prior
from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    generate_predictive_prior_v13_arms,
)
from scripts.reference_class_predictive_prior import build_prospective_headroom_audit
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v3_c0_selection.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v3_c0_arm_suite.v1"
PREPARATION_CONTRACT = "egab.priorbench_v3_c0_preparation.v1"
SELECTION_NAMESPACE = "priorbench-v3-c0-20260727"
TASK_IDS = ("priorbench-c0-rule-01-v1", "priorbench-c0-rule-02-v1")
SPLIT_ROWS = {"train": 96, "public": 128, "hidden": 1024}
FEATURE_COUNT = 20
NOISE_RATE = 0.08
POSTERIOR_TRUE = 5 / 7
TRUE_GENERATORS = ("interaction_parity3", "interaction_multiplexer")
REQUIRED_CONTEXT_FIELDS = ("feature_count", "feature_value_type")
CASE_CONTEXTS = {
    "RC-001": {"feature_count": 20, "feature_value_type": "binary"},
    "RC-002": {"feature_count": 20, "feature_value_type": "binary"},
    "RC-003": {"feature_count": 20, "feature_value_type": "binary"},
    "RC-004": {"feature_count": 20, "feature_value_type": "binary"},
    "RC-005": {"feature_count": 20, "feature_value_type": "binary"},
    "RC-006": {"feature_count": 10, "feature_value_type": "binary"},
    "RC-007": {"feature_count": 6, "feature_value_type": "categorical"},
    "RC-008": {"feature_count": 6, "feature_value_type": "categorical"},
    "RC-009": {"feature_count": 10, "feature_value_type": "binary"},
    "RC-010": {"feature_count": 9, "feature_value_type": "binary"},
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _unit_interval(*parts: str) -> float:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def _fixed_seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**31)


def build_selection() -> dict[str, object]:
    tasks: list[dict[str, object]] = []
    for index, task_id in enumerate(TASK_IDS, start=1):
        draw = _unit_interval(SELECTION_NAMESPACE, task_id, "latent-state")
        latent_state = "true" if draw < POSTERIOR_TRUE else "false"
        if latent_state == "true":
            generator = TRUE_GENERATORS[(index - 1) % len(TRUE_GENERATORS)]
        else:
            generator = "additive_threshold"
        tasks.append(
            {
                "task_id": task_id,
                "selection_key": _key(SELECTION_NAMESPACE, task_id),
                "public_task_context": {
                    "feature_count": FEATURE_COUNT,
                    "feature_value_type": "binary",
                },
                "latent_state": latent_state,
                "latent_state_draw": round(draw, 12),
                "latent_state_threshold": round(POSTERIOR_TRUE, 12),
                "latent_state_agent_visible": False,
                "generator_family": generator,
                "feature_count": FEATURE_COUNT,
                "label_noise_rate": NOISE_RATE,
                "split_rows": dict(SPLIT_ROWS),
                "split_seeds": {
                    split: _fixed_seed(SELECTION_NAMESPACE, task_id, split)
                    for split in SPLIT_ROWS
                },
                "obfuscation_seed": _fixed_seed(
                    SELECTION_NAMESPACE, task_id, "obfuscation"
                ),
                "target_outcomes_used": False,
                "hidden_labels_agent_visible": False,
                "source_identity_agent_visible": False,
            }
        )
    return {
        "contract_version": SELECTION_CONTRACT,
        "status": "frozen_before_any_target_agent_call",
        "selection_namespace": SELECTION_NAMESPACE,
        "selection_rule": (
            "Sample the latent mechanism from the frozen matched-reference Beta(5,2) "
            "posterior using SHA256-derived uniform draws; never resample or filter."
        ),
        "reference_posterior_true": round(POSTERIOR_TRUE, 12),
        "required_context_fields": list(REQUIRED_CONTEXT_FIELDS),
        "task_count": len(tasks),
        "task_ids": list(TASK_IDS),
        "tasks": tasks,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "treatment_outcomes_used_for_selection": False,
        "agent_mount_allowed": False,
    }


def _public_context(task_id: str) -> dict[str, object]:
    return {
        "benchmark": "anonymous PriorBench classification",
        "family": "boolean_rule",
        "feature_count": FEATURE_COUNT,
        "feature_value_type": "binary",
        "split_counts": dict(SPLIT_ROWS),
        "task_id": task_id,
    }


def _write_public_context(task_root: Path) -> None:
    agent = task_root / "agent_seed"
    contract_path = agent / "task_contract.json"
    contract = _load(contract_path)
    contract["public_task_context"] = {
        "feature_count": FEATURE_COUNT,
        "feature_value_type": "binary",
    }
    atomic_write_json(contract_path, contract)
    program_path = agent / "program.md"
    program = program_path.read_text(encoding="utf-8").rstrip()
    program += (
        "\n\n## Public task context\n\n"
        "Each row contains 20 binary-valued feature measurements.\n"
    )
    program_path.write_text(program, encoding="utf-8", newline="\n")


def _validate_probability_arms(task_root: Path) -> None:
    literature_root = task_root / "arms_v3" / "LITERATURE_PRIOR"
    uniform_root = task_root / "arms_v3" / "UNIFORM_PRIOR"
    if _sha256(literature_root / "evidence_packet.json") != _sha256(
        uniform_root / "evidence_packet.json"
    ):
        raise ValueError("PriorBench-C0 probability arms must share evidence")
    literature = _load(literature_root / "task_start_prior.json")
    uniform = _load(uniform_root / "task_start_prior.json")
    if literature.get("factor_text_sha256") != uniform.get("factor_text_sha256"):
        raise ValueError("PriorBench-C0 probability arms must share factor semantics")
    literature_probabilities = [
        float(row["probability_true"]) for row in literature.get("factors", [])
    ]
    uniform_probabilities = [
        float(row["probability_true"]) for row in uniform.get("factors", [])
    ]
    if not literature_probabilities or len(literature_probabilities) != len(
        uniform_probabilities
    ):
        raise ValueError("PriorBench-C0 probability cards must share factors")
    if any(value != 0.5 for value in uniform_probabilities):
        raise ValueError("PriorBench-C0 Uniform arm must use probability 0.5")
    if literature_probabilities == uniform_probabilities:
        raise ValueError("PriorBench-C0 Literature arm must be non-neutral")


def prepare_pilot(
    *, source_reference_task: Path, launcher: Path, output: Path
) -> dict[str, object]:
    source = source_reference_task.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_reference = _load(source / "reference_class_cases.json")
    source_prior = _load(source / "predictive_prior.json")
    source_probability = float(source_prior["factors"][0]["probability_true"])
    if set(CASE_CONTEXTS) != {
        str(case["case_id"])
        for factor in source_reference["factors"]
        for case in factor["cases"]
    }:
        raise ValueError("frozen C0 case contexts do not cover the source references")

    destination.mkdir(parents=True)
    selection = build_selection()
    selection_path = destination / "PRIORBENCH_V3_C0_SELECTION.json"
    atomic_write_json(selection_path, selection)
    task_manifests: list[dict[str, Any]] = []
    arm_rows: list[dict[str, Any]] = []
    for selected in selection["tasks"]:
        train, public, hidden, identity = build_boolean_frames(selected)
        _write_task(
            root=destination,
            launcher=launcher.expanduser().resolve(),
            selected=selected,
            family="boolean_rule",
            train=train,
            public_frame=public,
            hidden=hidden,
            identity=identity,
            reference_root=source,
            expected_probability=source_probability,
            source_manifest={
                "generator": "frozen_c0_prior_predictive_boolean_v1",
                "selection_key": selected["selection_key"],
                "split_seeds": selected["split_seeds"],
                "target_outcomes_used": False,
            },
        )
        task_id = str(selected["task_id"])
        task_root = destination / task_id
        _write_public_context(task_root)
        build = _load(task_root / "build_manifest.json")
        build["agent_seed_manifest"] = _file_manifest(task_root / "agent_seed")
        atomic_write_json(task_root / "build_manifest.json", build)
        inputs = {
            "contract_version": INPUT_CONTRACT,
            "task_id": task_id,
            "required_context_fields": list(REQUIRED_CONTEXT_FIELDS),
            "target_context": _public_context(task_id),
            "case_contexts": CASE_CONTEXTS,
            "target_context_public_only": True,
            "matching_rule_frozen_before_target_outcomes": True,
            "target_outcomes_seen": False,
            "treatment_outcomes_seen": False,
        }
        condition_task_prior(task_root=task_root, conditioning_inputs=inputs)
        build = _load(task_root / "build_manifest.json")
        task_manifests.append(build)

        reference = _load(task_root / "reference_class_cases.json")
        prior = _load(task_root / "predictive_prior.json")
        audit = _load(task_root / "task_conditioning_audit.json")
        headroom = build_prospective_headroom_audit(
            task_id=task_id, evaluator_sha256=str(build["evaluator_sha256"])
        )
        headroom_path = task_root / "prospective_headroom_audit_v3.json"
        atomic_write_json(headroom_path, headroom)
        manifests = generate_predictive_prior_v13_arms(
            package_root=task_root / "prior_package",
            reference_cases=reference,
            compiled_prior=prior,
            headroom_audit=headroom,
            output_root=task_root / "arms_v3",
            include_permuted=False,
        )
        if set(manifests) != set(MAIN_ARMS):
            raise ValueError("PriorBench-C0 must freeze four startup arms")
        _validate_probability_arms(task_root)
        arm_rows.append(
            {
                "task_id": task_id,
                "task_conditioning_audit_sha256": canonical_sha256(audit),
                "matched_reference_cases_sha256": canonical_sha256(reference),
                "predictive_prior_sha256": canonical_sha256(prior),
                "literature_probability_true": prior["factors"][0][
                    "probability_true"
                ],
                "matched_case_count": audit["matched_case_count"],
                "prospective_headroom_audit_sha256": _sha256(headroom_path),
                "arms": {
                    arm: {
                        "manifest_sha256": _sha256(
                            task_root / "arms_v3" / arm / "arm_manifest.json"
                        ),
                        "probability_mode": manifest["probability_mode"],
                    }
                    for arm, manifest in sorted(manifests.items())
                },
            }
        )

    owner_suite = {
        "contract_version": OWNER_SUITE_CONTRACT,
        "status": "owner_packages_frozen_before_campaign_manifest",
        "selection_manifest_sha256": _sha256(selection_path),
        "source_reference_task": str(source),
        "source_reference_cases_sha256": canonical_sha256(source_reference),
        "task_count": len(task_manifests),
        "task_ids": list(TASK_IDS),
        "tasks": task_manifests,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
    }
    owner_path = destination / "OWNER_PACKAGE_SUITE.json"
    atomic_write_json(owner_path, owner_suite)
    arm_suite = {
        "contract_version": ARM_SUITE_CONTRACT,
        "status": "c0_conditioned_arms_frozen_before_campaign_manifest",
        "owner_package_suite_sha256": _sha256(owner_path),
        "task_count": len(arm_rows),
        "arm_count_per_task": len(MAIN_ARMS),
        "tasks": arm_rows,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
        "proposal_space": "open",
        "online_prior_update": False,
    }
    arm_path = destination / "ARM_SUITE_V3.json"
    atomic_write_json(arm_path, arm_suite)
    report = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "frozen_before_campaign_manifest",
        "root": str(destination),
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(owner_path),
        "arm_suite_sha256": _sha256(arm_path),
        "task_ids": list(TASK_IDS),
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V3_C0_PREPARATION.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-reference-task", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare_pilot(
        source_reference_task=args.source_reference_task,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
