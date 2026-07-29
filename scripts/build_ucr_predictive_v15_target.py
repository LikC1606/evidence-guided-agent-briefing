#!/usr/bin/env python3
"""Build the frozen anonymous UCR V15 task and its training-only prior."""

from __future__ import annotations

import argparse
import copy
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

from scripts.build_priorbench_v1_tasks import (
    SEQUENCE_PROGRAM,
    SEQUENCE_STARTER,
    build_ucr_frames,
)
from scripts.build_pmlb_ordered_shape_prior import _ordered_features
from scripts.build_ucr_predictive_v15_reference import (
    CONTEXT,
    _cv_auc,
    _logistic,
)
from scripts.egab_v15 import (
    V15_VISIBLE_DATA_CONTRACT,
    build_v15_utility_bridge,
    compile_v15_reference_prior,
    condition_visible_task_posterior,
    validate_likelihood_calibration,
    validate_v15_posterior_audit,
    validate_v15_scope_audit,
    validate_v15_utility_bridge,
    validate_visible_task_observations,
)
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.reference_class_predictive_prior import (
    validate_reference_class_cases,
    validate_reference_evidence_bindings,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.ucr_predictive_v15_target_selection.v1"
QUEUE_SELECTION_CONTRACT = "egab.ucr_predictive_v15_target_queue.v1"
BUILD_CONTRACT = "egab.ucr_predictive_v15_target_build.v1"
TASK_CONTRACT = "egab.ucr_predictive_v15_task.v1"
PROFILE_CONTRACT = "egab.ucr_predictive_v15_training_profile.v1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _file_manifest(root: Path) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(value for value in root.rglob("*") if value.is_file())
    ]


def build_training_only_profile(train: pd.DataFrame) -> dict[str, Any]:
    """Compute only signals available in the agent-visible training CSV."""
    feature_columns = [column for column in train if column.startswith("f")]
    if not feature_columns or "target" not in train:
        raise ValueError("visible training frame is missing features or target")
    values = train[feature_columns].to_numpy(dtype=float)
    target = train["target"].to_numpy(dtype=int)
    if set(np.unique(target)) != {0, 1}:
        raise ValueError("visible training target must be binary")
    raw_cv = _cv_auc(_logistic(), values, target, seed=1515, maximum_splits=5)
    ordered_cv = _cv_auc(
        _logistic(),
        _ordered_features(values),
        target,
        seed=1515,
        maximum_splits=5,
    )
    ordered_gain = ordered_cv - raw_cv
    sample_ratio = float(len(values) / values.shape[1])
    return {
        "contract_version": PROFILE_CONTRACT,
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "input_scope": "agent_visible_training_rows_only",
        "official_public_labels_used": False,
        "official_test_labels_used": False,
        "training_rows": len(values),
        "sequence_length": values.shape[1],
        "factor_signals": {
            "P001": {
                "signal_protocol": (
                    "visible_train_stratified_cv_raw_additive_vs_"
                    "level_relative_ordered_summary_v1"
                ),
                "metric": "roc_auc",
                "baseline_cv_auc": round(raw_cv, 12),
                "factor_cv_auc": round(ordered_cv, 12),
                "signal_gain": round(ordered_gain, 12),
                "material_gain_threshold": 0.03,
                "signal_present": bool(ordered_gain >= 0.03),
            },
            "P003": {
                "signal_protocol": (
                    "visible_train_sample_to_coordinate_ratio_below_2_v1"
                ),
                "sample_to_coordinate_ratio": round(sample_ratio, 12),
                "reference_value": 2.0,
                "signal_present": bool(sample_ratio < 2.0),
            },
        },
    }


def _copy_evidence_package(reference_root: Path, agent_root: Path) -> None:
    source = reference_root / "prior_package"
    for name in ("evidence.json", "evidence_store.json"):
        shutil.copy2(source / name, agent_root / name)
    shutil.copytree(source / "sources", agent_root / "sources")
    store = _load(agent_root / "evidence_store.json")
    errors = validate_local_evidence_store(store, root=agent_root)
    if errors:
        raise ValueError("; ".join(errors))


def _prepare_frozen_prior(
    *, task_root: Path, agent_root: Path, reference_root: Path, task_id: str
) -> dict[str, Any]:
    reference = _load(reference_root / "reference_class_cases.json")
    reference["task_id"] = task_id
    reference["target_context"] = copy.deepcopy(CONTEXT)
    evidence = _load(agent_root / "evidence.json")
    errors = validate_reference_class_cases(reference)
    errors.extend(validate_reference_evidence_bindings(reference, evidence))
    if errors:
        raise ValueError("; ".join(errors))
    contexts = _load(reference_root / "case_contexts.json")
    families = _load(reference_root / "case_source_families.json")
    scope_schema = _load(reference_root / "scope_schema.json")
    matched, base_prior, scope_audit = compile_v15_reference_prior(
        reference,
        target_context=copy.deepcopy(CONTEXT),
        case_contexts=contexts,
        case_source_families={str(key): str(value) for key, value in families.items()},
        scope_schema=scope_schema,
    )
    if base_prior["prior_readiness"] != "ready":
        raise ValueError("V15 target base prior abstained")
    calibration = _load(reference_root / "likelihood_calibration.json")
    calibration_errors = validate_likelihood_calibration(calibration)
    if calibration_errors:
        raise ValueError("; ".join(calibration_errors))
    atomic_write_json(agent_root / "likelihood_calibration.json", calibration)
    profile_path = agent_root / "public_profile.json"
    profile = _load(profile_path)
    profile_hash = _sha256(profile_path)
    observations = {
        "contract_version": V15_VISIBLE_DATA_CONTRACT,
        "task_id": task_id,
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "calibration_artifact_path": "likelihood_calibration.json",
        "calibration_artifact_sha256": _sha256(
            agent_root / "likelihood_calibration.json"
        ),
        "observations": [
            {
                "factor_id": factor_id,
                "observation_id": f"OBS-{factor_id}",
                "value": (
                    "The frozen visible-training profile reports the calibrated "
                    f"binary signal for {factor_id}."
                ),
                "profile_field": f"factor_signals.{factor_id}.signal_present",
                "observed_value": bool(
                    profile["factor_signals"][factor_id]["signal_present"]
                ),
                "calibration_entry_id": f"CAL-{factor_id}",
                "evidence_path": "public_profile.json",
                "evidence_sha256": profile_hash,
                "rationale": (
                    "Computed from the agent-visible training rows before the "
                    "first attempt, without either owner-only endpoint."
                ),
            }
            for factor_id in ("P001", "P003")
        ],
    }
    observation_errors = validate_visible_task_observations(
        observations, task_root=agent_root
    )
    if observation_errors:
        raise ValueError("; ".join(observation_errors))
    posterior, posterior_audit = condition_visible_task_posterior(
        base_prior, observations, task_root=agent_root
    )
    bridge = build_v15_utility_bridge(
        posterior,
        [
            {
                "factor_id": "P001",
                "utility_if_true": (
                    "A hypothesis is informative when its claimed effect changes "
                    "under preservation versus disruption of coordinate order."
                ),
                "utility_if_false": (
                    "A hypothesis is informative when its claimed effect remains "
                    "stable under preservation versus disruption of coordinate order."
                ),
                "discriminating_observation": (
                    "The public response separates an order-preserving perturbation "
                    "from an order-disrupting control."
                ),
            },
            {
                "factor_id": "P003",
                "utility_if_true": (
                    "A hypothesis is informative when its claimed effect strengthens "
                    "as estimation variance is reduced."
                ),
                "utility_if_false": (
                    "A hypothesis is informative when its claimed effect persists as "
                    "estimation variance changes."
                ),
                "discriminating_observation": (
                    "The public response changes under matched perturbations that alter "
                    "estimation variance while preserving the visible representation."
                ),
            },
        ],
    )
    validation_errors = [
        *validate_reference_class_predictive_prior(base_prior),
        *validate_reference_class_predictive_prior(posterior),
        *validate_v15_scope_audit(scope_audit),
        *validate_v15_posterior_audit(posterior_audit, posterior=posterior),
        *validate_v15_utility_bridge(bridge, posterior=posterior),
    ]
    if validation_errors:
        raise ValueError("; ".join(validation_errors))
    artifacts = {
        "reference_class_cases.json": matched,
        "base_predictive_prior.json": base_prior,
        "scope_audit.json": scope_audit,
        "scope_schema.json": scope_schema,
        "visible_task_observations.json": observations,
        "task_posterior.json": posterior,
        "posterior_audit.json": posterior_audit,
        "factor_decision_bridge.json": bridge,
    }
    for name, payload in artifacts.items():
        atomic_write_json(task_root / name, payload)
    return {
        "base_prior_sha256": canonical_sha256(base_prior),
        "posterior_sha256": canonical_sha256(posterior),
        "scope_audit_sha256": canonical_sha256(scope_audit),
        "posterior_audit_sha256": canonical_sha256(posterior_audit),
        "visible_observations_sha256": canonical_sha256(observations),
        "decision_bridge_sha256": canonical_sha256(bridge),
        "informative_factor_ids": [
            row["factor_id"] for row in posterior["factors"] if row["informative"]
        ],
    }


def build_target(
    *,
    selection_path: Path,
    cache_root: Path,
    reference_root: Path,
    launcher: Path,
    output: Path,
    target_index: int | None = None,
) -> dict[str, Any]:
    selection_file = selection_path.expanduser().resolve()
    selection = _load(selection_file)
    selection_contract = selection.get("contract_version")
    if selection_contract == SELECTION_CONTRACT:
        if target_index not in {None, 1}:
            raise ValueError("single-target selection only supports target index 1")
        if selection.get("status") != "frozen_before_target_factor_profile_or_agent_call":
            raise ValueError("V15 UCR target was not frozen before profiling")
        post_freeze_fields = (
            "target_profile_computed",
            "target_outcomes_seen",
            "treatment_outcomes_seen",
        )
        selected = selection.get("selected_target")
    elif selection_contract == QUEUE_SELECTION_CONTRACT:
        if selection.get("status") != "frozen_before_any_queue_target_profile_or_agent_call":
            raise ValueError("V15 UCR queue was not frozen before profiling")
        post_freeze_fields = (
            "target_profiles_computed",
            "target_outcomes_seen",
            "treatment_outcomes_seen",
        )
        targets = selection.get("selected_targets")
        if not isinstance(targets, list) or target_index is None:
            raise ValueError("V15 UCR queue requires a target index")
        if not 1 <= target_index <= len(targets):
            raise ValueError("V15 UCR queue target index is out of range")
        selected = targets[target_index - 1]
    else:
        raise ValueError("invalid V15 UCR target selection contract")
    if any(selection.get(field) is not False for field in post_freeze_fields):
        raise ValueError("V15 UCR target selection contains post-freeze information")
    if not isinstance(selected, dict):
        raise ValueError("V15 UCR target selection is missing its target")
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    dataset = str(selected["dataset"])
    cache = cache_root.expanduser().resolve() / dataset
    train_path = cache / f"{dataset}_TRAIN.ts"
    test_path = cache / f"{dataset}_TEST.ts"
    if _sha256(train_path) != selected["train_sha256"]:
        raise ValueError("frozen target TRAIN hash mismatch")
    if _sha256(test_path) != selected["test_sha256"]:
        raise ValueError("frozen target TEST hash mismatch")
    train, public, hidden, identity = build_ucr_frames(
        train_content=train_path.read_bytes(),
        test_content=test_path.read_bytes(),
        selected=selected,
    )
    task_id = str(selected["task_id"])
    owner = destination / "owner_eval"
    agent = destination / "agent_seed"
    (agent / "public").mkdir(parents=True)
    owner.mkdir(parents=True)
    features = [column for column in train if column.startswith("f")]
    train.to_csv(agent / "public" / "train.csv", index=False)
    public[["row_id", *features]].to_csv(owner / "validation_inputs.csv", index=False)
    public[["row_id", "target"]].to_csv(owner / "validation_labels.csv", index=False)
    hidden[["row_id", *features]].to_csv(owner / "test_inputs.csv", index=False)
    hidden[["row_id", "target"]].to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher.expanduser().resolve(), owner / "launcher.py")
    (owner / "starter.py").write_text(SEQUENCE_STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "dataset": dataset,
            "zenodo_record_id": selected["zenodo_record_id"],
            "train_sha256": selected["train_sha256"],
            "test_sha256": selected["test_sha256"],
            **identity,
            "source_identity_agent_visible": False,
        },
    )
    (agent / "method.py").write_text(SEQUENCE_STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(
        SEQUENCE_PROGRAM.replace(
            "Each evaluation must finish within 120 seconds.",
            "Each evaluation must finish within 120 seconds. The frozen efficacy budget is three rounds.",
        ),
        encoding="utf-8",
        newline="\n",
    )
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    split_counts = {"train": len(train), "public": len(public), "hidden": len(hidden)}
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": TASK_CONTRACT,
            "task_id": task_id,
            "benchmark": "anonymous owner-held ordered-sequence classification",
            "family": "ucr_sequence",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "round_budget": 3,
            "proposal_space": "open_python_binary_classifier",
            "evaluation_timeout_seconds": 120,
            "split_counts": split_counts,
            "hidden_metric_agent_visible": False,
        },
    )
    _copy_evidence_package(reference_root.expanduser().resolve(), agent)
    profile = build_training_only_profile(train)
    atomic_write_json(agent / "public_profile.json", profile)
    prior_binding = _prepare_frozen_prior(
        task_root=destination,
        agent_root=agent,
        reference_root=reference_root.expanduser().resolve(),
        task_id=task_id,
    )
    manifest = {
        "contract_version": BUILD_CONTRACT,
        "status": "frozen_prior_before_public_or_hidden_evaluation",
        "task_id": task_id,
        "selection_manifest": str(selection_file),
        "selection_manifest_sha256": _sha256(selection_file),
        "selection_key": selected["selection_key"],
        "source_identity_agent_visible": False,
        "official_test_labels_used_for_profile": False,
        "official_public_labels_used_for_profile": False,
        "target_agent_calls_seen": False,
        "public_metrics_computed": False,
        "hidden_metrics_computed": False,
        "split_counts": split_counts,
        "training_profile_sha256": canonical_sha256(profile),
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "prior_binding": prior_binding,
        "agent_seed_manifest": _file_manifest(agent),
        "owner_eval_manifest": _file_manifest(owner),
    }
    atomic_write_json(destination / "BUILD_MANIFEST.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-index", type=int)
    args = parser.parse_args(argv)
    manifest = build_target(
        selection_path=args.selection,
        cache_root=args.cache_root,
        reference_root=args.reference_root,
        launcher=args.launcher,
        output=args.output,
        target_index=args.target_index,
    )
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "task_id": manifest["task_id"],
                "factor_ids": manifest["prior_binding"]["informative_factor_ids"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
