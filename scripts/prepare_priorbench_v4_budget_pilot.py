#!/usr/bin/env python3
"""Freeze four budget-matched PriorBench tasks and four startup arms."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_budget_matched_pmlb_reference import (
    BUILD_CONTRACT as REFERENCE_BUILD_CONTRACT,
    CONTEXT,
    CONTEXT_FIELDS,
)
from scripts.build_priorbench_v1_tasks import (
    SUITE_CONTRACT as OWNER_SUITE_CONTRACT,
    _file_manifest,
    _sha256,
    _write_task,
)
from scripts.build_priorbench_v2_heldout_tasks import build_boolean_frames
from scripts.condition_task_prior import SCOPED_INPUT_CONTRACT, condition_task_prior
from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    generate_predictive_prior_v13_arms,
)
from scripts.reference_class_predictive_prior import build_prospective_headroom_audit
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v4_budget_selection.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v4_budget_arm_suite.v1"
PREPARATION_CONTRACT = "egab.priorbench_v4_budget_preparation.v1"
SELECTION_NAMESPACE = "priorbench-v4-budget-20260727"
TASK_IDS = tuple(f"priorbench-budget-rule-{index:02d}-v1" for index in range(1, 5))
SPLIT_ROWS = {"train": 96, "public": 128, "hidden": 1024}
FEATURE_COUNT = 20
NOISE_RATE = 0.08
TRUE_GENERATORS = ("interaction_xor2", "interaction_multiplexer")
FALSE_GENERATORS = ("interaction_parity3", "additive_threshold")
GENERIC_PROGRAM = """# Anonymous Discrete Classification

Predict a binary target from anonymized discrete measurements. The visible
training set and the independently generated public and hidden endpoints are
separate draws from the same frozen task.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is finite and higher means class 1.
ROC-AUC is primary and average precision is secondary. The scientific
hypothesis and Python implementation spaces are open; scikit-learn, NumPy,
pandas, and SciPy are available. Each evaluation must finish within 120 seconds.

Hidden evaluation is owner-only and never becomes agent feedback. Do not
inspect sibling runs, historical results, owner files, or network sources.

## Public task context

The task provides 96 labeled rows with 20 binary-valued features.
"""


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


def _generator(task_id: str, state: str) -> str:
    pool = TRUE_GENERATORS if state == "true" else FALSE_GENERATORS
    index = _fixed_seed(SELECTION_NAMESPACE, task_id, "generator") % len(pool)
    return pool[index]


def build_selection(*, probability_true: float) -> dict[str, object]:
    if not 0.5 < probability_true < 1.0:
        raise ValueError("budget-matched prior must be informative and nondegenerate")
    tasks: list[dict[str, object]] = []
    for task_id in TASK_IDS:
        draw = _unit_interval(SELECTION_NAMESPACE, task_id, "latent-state")
        latent_state = "true" if draw < probability_true else "false"
        tasks.append(
            {
                "task_id": task_id,
                "selection_key": _key(SELECTION_NAMESPACE, task_id),
                "public_task_context": dict(CONTEXT),
                "latent_state": latent_state,
                "latent_state_draw": round(draw, 12),
                "latent_state_threshold": round(probability_true, 12),
                "latent_state_agent_visible": False,
                "generator_family": _generator(task_id, latent_state),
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
            "Sample the budget-matched learnability state from the frozen "
            "PMLB Beta-Binomial posterior using SHA256-derived draws; never "
            "resample, filter, or tune generators after outcomes."
        ),
        "reference_posterior_true": round(probability_true, 12),
        "required_context_fields": list(CONTEXT_FIELDS),
        "task_count": len(tasks),
        "task_ids": list(TASK_IDS),
        "tasks": tasks,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "treatment_outcomes_used_for_selection": False,
        "agent_mount_allowed": False,
    }


def _write_public_context(task_root: Path) -> None:
    agent = task_root / "agent_seed"
    contract_path = agent / "task_contract.json"
    contract = _load(contract_path)
    contract["family"] = "anonymous_discrete"
    contract["public_task_context"] = dict(CONTEXT)
    atomic_write_json(contract_path, contract)
    (agent / "program.md").write_text(GENERIC_PROGRAM, encoding="utf-8", newline="\n")


def _validate_probability_arms(task_root: Path) -> None:
    literature_root = task_root / "arms_v4" / "LITERATURE_PRIOR"
    uniform_root = task_root / "arms_v4" / "UNIFORM_PRIOR"
    if _sha256(literature_root / "evidence_packet.json") != _sha256(
        uniform_root / "evidence_packet.json"
    ):
        raise ValueError("PB4 probability arms must share evidence")
    literature = _load(literature_root / "task_start_prior.json")
    uniform = _load(uniform_root / "task_start_prior.json")
    if literature.get("factor_text_sha256") != uniform.get("factor_text_sha256"):
        raise ValueError("PB4 probability arms must share factor semantics")
    literature_values = [
        float(row["probability_true"]) for row in literature.get("factors", [])
    ]
    uniform_values = [
        float(row["probability_true"]) for row in uniform.get("factors", [])
    ]
    if not literature_values or len(literature_values) != len(uniform_values):
        raise ValueError("PB4 probability arms must share nonempty factors")
    if any(value != 0.5 for value in uniform_values):
        raise ValueError("PB4 Uniform arm must use probability 0.5")
    if literature_values == uniform_values:
        raise ValueError("PB4 Literature arm must differ from Uniform")


def prepare_pilot(*, reference_root: Path, launcher: Path, output: Path) -> dict[str, object]:
    reference_source = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    reference_build = _load(reference_source / "BUDGET_MATCHED_REFERENCE_BUILD.json")
    source_reference = _load(reference_source / "reference_class_cases.json")
    source_prior = _load(reference_source / "predictive_prior.json")
    if reference_build.get("contract_version") != REFERENCE_BUILD_CONTRACT:
        raise ValueError("invalid budget-matched reference build")
    if reference_build.get("status") != "frozen_reference_ready_before_new_target_tasks":
        raise ValueError("budget-matched reference is not frozen")
    if reference_build.get("target_outcomes_seen") is not False:
        raise ValueError("budget-matched reference used target outcomes")
    probability_true = float(source_prior["factors"][0]["probability_true"])
    case_ids = {
        str(case["case_id"])
        for factor in source_reference["factors"]
        for case in factor["cases"]
    }
    source_groups = {
        str(key): str(value)
        for key, value in reference_build["case_source_groups"].items()
    }
    if set(source_groups) != case_ids:
        raise ValueError("reference source groups do not cover all cases")
    case_contexts = {case_id: dict(CONTEXT) for case_id in sorted(case_ids)}

    destination.mkdir(parents=True)
    selection = build_selection(probability_true=probability_true)
    selection_path = destination / "PRIORBENCH_V4_BUDGET_SELECTION.json"
    atomic_write_json(selection_path, selection)
    task_manifests: list[dict[str, Any]] = []
    arm_rows: list[dict[str, Any]] = []
    for selected in selection["tasks"]:
        train, public, hidden, identity = build_boolean_frames(selected)
        _write_task(
            root=destination,
            launcher=launcher.expanduser().resolve(),
            selected=selected,
            family="anonymous_discrete",
            train=train,
            public_frame=public,
            hidden=hidden,
            identity=identity,
            reference_root=reference_source,
            expected_probability=probability_true,
            source_manifest={
                "generator": "frozen_budget_matched_prior_predictive_v1",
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
            "contract_version": SCOPED_INPUT_CONTRACT,
            "task_id": task_id,
            "required_context_fields": list(CONTEXT_FIELDS),
            "factor_scope_context_fields": {"P001": list(CONTEXT_FIELDS)},
            "case_source_groups": source_groups,
            "target_context": dict(CONTEXT),
            "case_contexts": case_contexts,
            "target_context_public_only": True,
            "matching_rule_frozen_before_target_outcomes": True,
            "target_outcomes_seen": False,
            "treatment_outcomes_seen": False,
        }
        binding = condition_task_prior(task_root=task_root, conditioning_inputs=inputs)
        if binding["status"] != "admitted_before_target_agent_calls":
            raise ValueError("PB4 task prior unexpectedly abstained")
        build = _load(task_root / "build_manifest.json")
        task_manifests.append(build)

        reference = _load(task_root / "reference_class_cases.json")
        prior = _load(task_root / "predictive_prior.json")
        audit = _load(task_root / "task_conditioning_audit.json")
        headroom = build_prospective_headroom_audit(
            task_id=task_id, evaluator_sha256=str(build["evaluator_sha256"])
        )
        headroom_path = task_root / "prospective_headroom_audit_v4.json"
        atomic_write_json(headroom_path, headroom)
        manifests = generate_predictive_prior_v13_arms(
            package_root=task_root / "prior_package",
            reference_cases=reference,
            compiled_prior=prior,
            headroom_audit=headroom,
            output_root=task_root / "arms_v4",
            include_permuted=False,
        )
        if set(manifests) != set(MAIN_ARMS):
            raise ValueError("PB4 must freeze four startup arms")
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
                            task_root / "arms_v4" / arm / "arm_manifest.json"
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
        "source_reference_root": str(reference_source),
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
        "status": "budget_conditioned_arms_frozen_before_campaign_manifest",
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
    arm_path = destination / "ARM_SUITE_V4.json"
    atomic_write_json(arm_path, arm_suite)
    report = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "frozen_before_campaign_manifest",
        "root": str(destination),
        "reference_build_sha256": _sha256(
            reference_source / "BUDGET_MATCHED_REFERENCE_BUILD.json"
        ),
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(owner_path),
        "arm_suite_sha256": _sha256(arm_path),
        "task_ids": list(TASK_IDS),
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V4_BUDGET_PREPARATION.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare_pilot(
        reference_root=args.reference_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
