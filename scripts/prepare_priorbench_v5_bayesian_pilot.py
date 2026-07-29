#!/usr/bin/env python3
"""Freeze new PB5 tasks and shared-likelihood Bayesian startup arms."""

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
    SUITE_CONTRACT as OWNER_SUITE_CONTRACT,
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
    generate_bayesian_prior_arms,
)
from scripts.priorbench_v5_bayes import (
    build_visible_observations,
    condition_shared_likelihood,
)
from scripts.reference_class_predictive_prior import (
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v5_selection.v1"
PREPARATION_CONTRACT = "egab.priorbench_v5_preparation.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v5_arm_suite.v1"
SELECTION_NAMESPACE = "priorbench-v5-20260728"
TASK_IDS = tuple(f"priorbench-posterior-rule-{index:02d}-v1" for index in range(1, 5))
PILOT_TASK_IDS = (TASK_IDS[0], TASK_IDS[1])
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
GENERIC_PROGRAM = """# Anonymous Discrete Classification

Predict a binary target from anonymized binary measurements. The visible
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

The task provides 96 labeled rows with 20 binary-valued features in a low-noise
label regime.
"""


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


def _generator(task_id: str, state: str) -> str:
    pool = TRUE_GENERATORS if state == "true" else FALSE_GENERATORS
    return pool[_fixed_seed(SELECTION_NAMESPACE, task_id, "generator") % len(pool)]


def build_selection(probability_true: float) -> dict[str, Any]:
    tasks: list[dict[str, object]] = []
    for task_id in TASK_IDS:
        draw = _unit_interval(SELECTION_NAMESPACE, task_id, "latent-state")
        state = "true" if draw < probability_true else "false"
        tasks.append(
            {
                "task_id": task_id,
                "selection_key": _key(SELECTION_NAMESPACE, task_id),
                "public_task_context": dict(PUBLIC_CONTEXT),
                "latent_state": state,
                "latent_state_draw": round(draw, 12),
                "latent_state_threshold": round(probability_true, 12),
                "latent_state_agent_visible": False,
                "generator_family": _generator(task_id, state),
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
        "status": "frozen_before_target_visible_diagnostics_or_agent_calls",
        "selection_namespace": SELECTION_NAMESPACE,
        "selection_rule": (
            "Four states are sampled once from the frozen literature Beta posterior "
            "mean using SHA256 draws; no target is resampled or filtered."
        ),
        "reference_probability_true": round(probability_true, 12),
        "task_count": len(tasks),
        "task_ids": list(TASK_IDS),
        "pilot_task_ids": list(PILOT_TASK_IDS),
        "tasks": tasks,
        "target_visible_diagnostics_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }


def _visible_profile(train_path: Path, task_id: str) -> dict[str, Any]:
    frame = pd.read_csv(train_path)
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
        "contract_version": "egab.priorbench_v5_public_profile.v1",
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


def _write_public_context(task_root: Path) -> None:
    agent = task_root / "agent_seed"
    contract = _load(agent / "task_contract.json")
    contract["family"] = "anonymous_discrete"
    contract["public_task_context"] = dict(PUBLIC_CONTEXT)
    atomic_write_json(agent / "task_contract.json", contract)
    (agent / "program.md").write_text(GENERIC_PROGRAM, encoding="utf-8", newline="\n")


def prepare_pilot(*, reference_root: Path, launcher: Path, output: Path) -> dict[str, Any]:
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    reference_build = _load(reference / "V5_REFERENCE_CALIBRATION.json")
    if reference_build.get("contract_version") != REFERENCE_BUILD_CONTRACT:
        raise ValueError("invalid PriorBench-v5 reference build")
    if reference_build.get("status") != "frozen_before_new_target_profiles_or_agent_calls":
        raise ValueError("PriorBench-v5 reference was not frozen prospectively")
    source_prior = _load(reference / "predictive_prior.json")
    prior_errors = validate_reference_class_predictive_prior(source_prior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))
    probability_true = float(source_prior["factors"][0]["probability_true"])
    destination.mkdir(parents=True)
    selection = build_selection(probability_true)
    selection_path = destination / "PRIORBENCH_V5_SELECTION.json"
    atomic_write_json(selection_path, selection)
    calibration_source = reference / "likelihood_calibration.json"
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
            reference_root=reference,
            expected_probability=probability_true,
            source_manifest={
                "generator": "frozen_priorbench_v5_prior_predictive_v1",
                "selection_key": selected["selection_key"],
                "split_seeds": selected["split_seeds"],
                "target_outcomes_used": False,
            },
        )
        task_id = str(selected["task_id"])
        task_root = destination / task_id
        agent = task_root / "agent_seed"
        _write_public_context(task_root)
        shutil.copy2(calibration_source, agent / "likelihood_calibration.json")
        profile = _visible_profile(agent / "public" / "train.csv", task_id)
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
        matched_reference = _load(task_root / "reference_class_cases.json")
        for name, payload in (
            ("visible_task_observations.json", observations),
            ("literature_posterior.json", literature),
            ("uniform_posterior.json", uniform),
            ("bayesian_update_audit.json", update_audit),
        ):
            atomic_write_json(task_root / name, payload)
        manifests = generate_bayesian_prior_arms(
            package_root=task_root / "prior_package",
            reference_cases=matched_reference,
            literature_posterior=literature,
            uniform_posterior=uniform,
            bayesian_update_audit=update_audit,
            output_root=task_root / "arms_v5",
        )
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
                "signal_present": profile["factor_signals"]["P001"][
                    "signal_present"
                ],
                "literature_posterior_probability_true": literature["factors"][0][
                    "probability_true"
                ],
                "uniform_posterior_probability_true": uniform["factors"][0][
                    "probability_true"
                ],
                "bayesian_update_audit_sha256": canonical_sha256(update_audit),
                "arms": {
                    arm: {
                        "manifest_sha256": _sha256(
                            task_root / "arms_v5" / arm / "arm_manifest.json"
                        ),
                        "probability_mode": manifest["probability_mode"],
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
        "task_ids": list(TASK_IDS),
        "tasks": task_manifests,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
    }
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE.json", owner)
    arms = {
        "contract_version": ARM_SUITE_CONTRACT,
        "status": "shared_likelihood_arms_frozen_before_campaign_manifest",
        "task_count": len(arm_rows),
        "arm_count_per_task": len(V5_ARMS),
        "tasks": arm_rows,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "proposal_space": "open",
        "online_prior_update": False,
        "candidate_set_supplied": False,
        "utility_bridge_supplied": False,
    }
    atomic_write_json(destination / "ARM_SUITE_V5.json", arms)
    report = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "frozen_before_campaign_manifest",
        "root": str(destination),
        "reference_build_sha256": _sha256(
            reference / "V5_REFERENCE_CALIBRATION.json"
        ),
        "selection_sha256": _sha256(selection_path),
        "owner_suite_sha256": _sha256(destination / "OWNER_PACKAGE_SUITE.json"),
        "arm_suite_sha256": _sha256(destination / "ARM_SUITE_V5.json"),
        "task_ids": list(TASK_IDS),
        "pilot_task_ids": list(PILOT_TASK_IDS),
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(destination / "PRIORBENCH_V5_PREPARATION.json", report)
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
