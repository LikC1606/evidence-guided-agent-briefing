#!/usr/bin/env python3
"""Freeze fresh conflict tasks for the PriorBench-v6 probability-isolation pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import (
    _file_manifest,
    _sha256,
    _write_task,
)
from scripts.build_priorbench_v2_heldout_tasks import build_boolean_frames
from scripts.build_priorbench_v5_reference import (
    BUILD_CONTRACT as REFERENCE_BUILD_CONTRACT,
    CV_SEED,
    SIGNAL_THRESHOLD,
)
from scripts.generate_bayesian_prior_arms import (
    V5_ARMS,
    V6_ARM_CONTRACT,
    generate_bayesian_prior_arms,
)
from scripts.prepare_priorbench_v5_bayesian_pilot import _write_public_context
from scripts.priorbench_v5_bayes import (
    STRUCTURE_PROPERTY_TEXT,
    build_visible_observations,
    condition_shared_likelihood,
)
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v6_conflict_selection.v1"
PREPARATION_CONTRACT = "egab.priorbench_v6_preparation.v1"
OWNER_SUITE_CONTRACT = "egab.priorbench_v6_owner_suite.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v6_arm_suite.v1"
SELECTION_NAMESPACE = "priorbench-v6-conflict-20260728"
CANDIDATE_INDICES = tuple(range(5, 69))
TASK_COUNT = 4
SPLIT_ROWS = {"train": 96, "public": 128, "hidden": 1024}
FEATURE_COUNT = 20
NOISE_RATE = 0.08
TRUE_GENERATORS = ("interaction_xor2", "interaction_multiplexer")
FALSE_GENERATORS = ("interaction_parity3", "additive_threshold")
PUBLIC_CONTEXT = {
    "task_type": "binary_classification",
    "feature_value_type": "binary_discrete",
    "feature_count": FEATURE_COUNT,
    "train_size": SPLIT_ROWS["train"],
    "label_noise_regime": "low_0_to_0_1",
}


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _fixed_seed(*parts: str) -> int:
    return int.from_bytes(
        hashlib.sha256("|".join(parts).encode("utf-8")).digest()[:8], "big"
    ) % (2**31)


def _unit_interval(*parts: str) -> float:
    return int.from_bytes(
        hashlib.sha256("|".join(parts).encode("utf-8")).digest()[:8], "big"
    ) / 2**64


def _candidate(index: int, probability_true: float) -> dict[str, Any]:
    task_id = f"priorbench-posterior-rule-{index:02d}-v1"
    draw = _unit_interval(SELECTION_NAMESPACE, task_id, "latent-state")
    state = "true" if draw < probability_true else "false"
    pool = TRUE_GENERATORS if state == "true" else FALSE_GENERATORS
    generator = pool[
        _fixed_seed(SELECTION_NAMESPACE, task_id, "generator") % len(pool)
    ]
    return {
        "task_id": task_id,
        "selection_key": _key(SELECTION_NAMESPACE, task_id),
        "public_task_context": dict(PUBLIC_CONTEXT),
        "latent_state": state,
        "latent_state_draw": round(draw, 12),
        "latent_state_threshold": round(probability_true, 12),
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


def _visible_profile(frame: pd.DataFrame, task_id: str) -> dict[str, Any]:
    features = frame.drop(columns=["row_id", "target"])
    target = frame["target"].to_numpy(dtype=int)
    folds = StratifiedKFold(n_splits=4, shuffle=True, random_state=CV_SEED)
    additive = make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(max_iter=5000, C=1.0, random_state=0),
    )
    joint = ExtraTreesClassifier(
        n_estimators=300,
        max_depth=6,
        min_samples_leaf=2,
        max_features=1.0,
        class_weight="balanced",
        random_state=0,
        n_jobs=-1,
    )
    additive_prediction = cross_val_predict(
        additive, features, target, cv=folds, method="predict_proba", n_jobs=1
    )[:, 1]
    joint_prediction = cross_val_predict(
        joint, features, target, cv=folds, method="predict_proba", n_jobs=1
    )[:, 1]
    additive_auc = float(roc_auc_score(target, additive_prediction))
    joint_auc = float(roc_auc_score(target, joint_prediction))
    gain = joint_auc - additive_auc
    return {
        "contract_version": "egab.priorbench_v6_public_profile.v1",
        "task_id": task_id,
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "public_task_context": dict(PUBLIC_CONTEXT),
        "factor_signals": {
            "P001": {
                "diagnostic": "fixed_4fold_oof_additive_vs_bounded_joint_v1",
                "additive_oof_roc_auc": round(additive_auc, 12),
                "joint_oof_roc_auc": round(joint_auc, 12),
                "gain": round(gain, 12),
                "threshold": SIGNAL_THRESHOLD,
                "signal_present": gain >= SIGNAL_THRESHOLD,
            }
        },
        "public_or_hidden_endpoint_used": False,
    }


def _neutral_reference(reference_root: Path, destination: Path) -> dict[str, Any]:
    destination.mkdir()
    shutil.copytree(reference_root / "prior_package", destination / "prior_package")
    reference = _load(reference_root / "reference_class_cases.json")
    if len(reference.get("factors", [])) != 1:
        raise ValueError("PriorBench-v6 requires exactly one reference factor")
    reference["factors"][0].update(STRUCTURE_PROPERTY_TEXT)
    errors = validate_reference_class_cases(reference)
    if errors:
        raise ValueError("; ".join(errors))
    prior = compile_reference_class_predictive_prior(reference)
    prior_errors = validate_reference_class_predictive_prior(prior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))
    atomic_write_json(destination / "reference_class_cases.json", reference)
    atomic_write_json(destination / "predictive_prior.json", prior)
    shutil.copy2(
        reference_root / "likelihood_calibration.json",
        destination / "likelihood_calibration.json",
    )
    return prior


def prepare(*, reference_root: Path, launcher: Path, output: Path) -> dict[str, Any]:
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    reference_build = _load(reference / "V5_REFERENCE_CALIBRATION.json")
    if reference_build.get("contract_version") != REFERENCE_BUILD_CONTRACT:
        raise ValueError("invalid frozen reference calibration")
    source_prior = _load(reference / "predictive_prior.json")
    source_errors = validate_reference_class_predictive_prior(source_prior)
    if source_errors:
        raise ValueError("; ".join(source_errors))
    probability_true = float(source_prior["factors"][0]["probability_true"])

    selected: list[tuple[dict[str, Any], pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any], dict[str, Any]]] = []
    candidate_audit: list[dict[str, Any]] = []
    for index in CANDIDATE_INDICES:
        spec = _candidate(index, probability_true)
        train, public, hidden, identity = build_boolean_frames(spec)
        profile = _visible_profile(train, str(spec["task_id"]))
        eligible = profile["factor_signals"]["P001"]["signal_present"] is False
        chosen = eligible and len(selected) < TASK_COUNT
        candidate_audit.append(
            {
                "task_id": spec["task_id"],
                "visible_signal_present": not eligible,
                "visible_profile_sha256": canonical_sha256(profile),
                "selected": chosen,
                "selection_used_hidden_or_public_endpoint": False,
                "selection_used_latent_state_or_generator": False,
            }
        )
        if chosen:
            selected.append((spec, train, public, hidden, identity, profile))
        if len(selected) == TASK_COUNT:
            break
    if len(selected) != TASK_COUNT:
        raise ValueError("not enough prospectively eligible conflict tasks")

    destination.mkdir(parents=True)
    selection = {
        "contract_version": SELECTION_CONTRACT,
        "status": "frozen_before_owner_package_build_or_agent_calls",
        "selection_namespace": SELECTION_NAMESPACE,
        "selection_rule": (
            "first_four_candidates_with_negative_fixed_visible_training_signal"
        ),
        "candidate_index_start": CANDIDATE_INDICES[0],
        "candidate_index_stop": CANDIDATE_INDICES[-1],
        "candidate_count_considered": len(candidate_audit),
        "selected_task_ids": [str(row[0]["task_id"]) for row in selected],
        "candidate_audit": candidate_audit,
        "target_public_or_hidden_metrics_seen": False,
        "latent_state_or_generator_used_for_selection": False,
        "treatment_outcomes_seen": False,
    }
    selection_path = destination / "PRIORBENCH_V6_SELECTION.json"
    atomic_write_json(selection_path, selection)

    neutral_root = destination / "reference_compile"
    neutral_prior = _neutral_reference(reference, neutral_root)
    if float(neutral_prior["factors"][0]["probability_true"]) != probability_true:
        raise ValueError("mechanism-neutral projection changed the source probability")
    calibration = neutral_root / "likelihood_calibration.json"
    task_manifests: list[dict[str, Any]] = []
    arm_rows: list[dict[str, Any]] = []
    for spec, train, public, hidden, identity, frozen_profile in selected:
        task_id = str(spec["task_id"])
        _write_task(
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
                "generator": "frozen_priorbench_v6_conflict_prior_predictive_v1",
                "selection_key": spec["selection_key"],
                "split_seeds": spec["split_seeds"],
                "target_outcomes_used": False,
            },
        )
        task_root = destination / task_id
        agent = task_root / "agent_seed"
        _write_public_context(task_root)
        shutil.copy2(calibration, agent / "likelihood_calibration.json")
        profile = _visible_profile(pd.read_csv(agent / "public" / "train.csv"), task_id)
        if canonical_sha256(profile) != canonical_sha256(frozen_profile):
            raise ValueError("selected visible profile changed during package build")
        profile_path = agent / "public_profile.json"
        atomic_write_json(profile_path, profile)
        observations = build_visible_observations(
            task_id=task_id,
            profile_path=profile_path,
            calibration_path=agent / "likelihood_calibration.json",
        )
        literature_base = _load(task_root / "predictive_prior.json")
        literature, uniform, update_audit = condition_shared_likelihood(
            literature_base_prior=literature_base,
            observations=observations,
            task_root=agent,
        )
        for name, payload in (
            ("visible_task_observations.json", observations),
            ("literature_posterior.json", literature),
            ("uniform_posterior.json", uniform),
            ("bayesian_update_audit.json", update_audit),
        ):
            atomic_write_json(task_root / name, payload)
        reference_cases = _load(task_root / "reference_class_cases.json")
        manifests = generate_bayesian_prior_arms(
            package_root=task_root / "prior_package",
            reference_cases=reference_cases,
            literature_posterior=literature,
            uniform_posterior=uniform,
            bayesian_update_audit=update_audit,
            output_root=task_root / "arms_v6",
            isolate_probability=True,
        )
        if any(row["contract_version"] != V6_ARM_CONTRACT for row in manifests.values()):
            raise ValueError("PriorBench-v6 arm contract was not isolated")
        build = _load(task_root / "build_manifest.json")
        build["agent_seed_manifest"] = _file_manifest(agent)
        build["public_profile_computed"] = True
        build["target_metrics_computed"] = False
        build["bayesian_update_audit_sha256"] = canonical_sha256(update_audit)
        atomic_write_json(task_root / "build_manifest.json", build)
        task_manifests.append(build)
        arm_rows.append(
            {
                "task_id": task_id,
                "signal_present": False,
                "literature_posterior_probability_true": literature["factors"][0]["probability_true"],
                "uniform_posterior_probability_true": uniform["factors"][0]["probability_true"],
                "factor_text_sha256": literature["factor_text_sha256"],
                "bayesian_update_audit_sha256": canonical_sha256(update_audit),
                "arms": {
                    arm: {
                        "manifest_sha256": _sha256(
                            task_root / "arms_v6" / arm / "arm_manifest.json"
                        ),
                        "probability_mode": manifest["probability_mode"],
                        "evidence_enabled": manifest["evidence_enabled"],
                    }
                    for arm, manifest in manifests.items()
                },
            }
        )

    owner = {
        "contract_version": OWNER_SUITE_CONTRACT,
        "status": "owner_packages_frozen_before_campaign_manifest",
        "selection_manifest_sha256": _sha256(selection_path),
        "task_count": len(task_manifests),
        "task_ids": [str(row["task_id"]) for row in task_manifests],
        "tasks": task_manifests,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
    }
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE_V6.json", owner)
    arms = {
        "contract_version": ARM_SUITE_CONTRACT,
        "status": "isolated_probability_arms_frozen_before_campaign_manifest",
        "task_count": len(arm_rows),
        "arm_count_per_task": len(V5_ARMS),
        "tasks": arm_rows,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "proposal_space": "open",
        "online_prior_update": False,
        "candidate_set_supplied": False,
        "utility_bridge_supplied": False,
        "probability_arms_receive_evidence_packet": False,
    }
    atomic_write_json(destination / "ARM_SUITE_V6.json", arms)
    report = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "frozen_before_campaign_manifest",
        "root": str(destination),
        "reference_build_sha256": _sha256(reference / "V5_REFERENCE_CALIBRATION.json"),
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(destination / "OWNER_PACKAGE_SUITE_V6.json"),
        "arm_suite_sha256": _sha256(destination / "ARM_SUITE_V6.json"),
        "pilot_task_ids": owner["task_ids"],
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V6_PREPARATION.json", report)
    return report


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
