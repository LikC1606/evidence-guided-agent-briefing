#!/usr/bin/env python3
"""Build a fresh four-task pilot from the frozen old-22 contextual prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import _file_manifest, _write_task
from scripts.contextual_metadata_prior import (
    condition_predictive_prior_on_metadata,
    metadata_context,
)
from scripts.freeze_pmlb_mixed_prospective_selection import (
    CONTRACT_VERSION as SELECTION_CONTRACT,
)
from scripts.freeze_pmlb_structural_loo_campaign import _score_baseline
from scripts.generate_predictive_prior_arms import generate_predictive_prior_v13_arms
from scripts.local_evidence_store import (
    build_local_evidence_store,
    validate_local_evidence_store,
)
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.pmlb_mixed_structural import build_anonymous_mixed_frames
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.run_fixed_prior_campaign import _execution_codex_config_sha256
from scripts.run_pmlb_mixed_action_canary import CANARY_CONTRACT
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


PACKAGE_CONTRACT = "egab.pmlb_mixed_prospective_pilot_package.v1"
REFERENCE_CONTRACT = "egab.pmlb_mixed_prospective_target_reference.v1"
CAMPAIGN_CONTRACT = "egab.pmlb_mixed_prospective_campaign.v1"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
STARTER_PROFILES = ("neutral", "additive")
P001_MIN_FEATURES = 4
P001_MAX_FEATURES = 50
PUBLIC_ROWS = 32
MINIMUM_HIDDEN_ROWS = 20

NEUTRAL_STARTER = """from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    prevalence = float(train["target"].mean())
    pd.DataFrame(
        {
            "row_id": evaluate["row_id"].to_numpy(),
            "prediction": [prevalence] * len(evaluate),
        }
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""


def render_additive_starter(feature_types: dict[str, str]) -> str:
    ordered = sorted(
        name
        for name, feature_type in feature_types.items()
        if feature_type in {"continuous", "ordinal"}
    )
    categorical = sorted(set(feature_types) - set(ordered))
    return f'''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ORDERED_FEATURES = {ordered!r}
CATEGORICAL_FEATURES = {categorical!r}


def build_model():
    transformers = []
    if ORDERED_FEATURES:
        transformers.append(
            (
                "ordered",
                make_pipeline(
                    SimpleImputer(strategy="median", add_indicator=True),
                    StandardScaler(),
                ),
                ORDERED_FEATURES,
            )
        )
    if CATEGORICAL_FEATURES:
        transformers.append(
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                CATEGORICAL_FEATURES,
            )
        )
    return make_pipeline(
        ColumnTransformer(transformers=transformers, remainder="drop"),
        LogisticRegression(C=1.0, max_iter=5000, random_state=0),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    feature_names = ORDERED_FEATURES + CATEGORICAL_FEATURES
    model = build_model()
    model.fit(train[feature_names], train["target"])
    prediction = model.predict_proba(evaluate[feature_names])[:, 1]
    pd.DataFrame(
        {{"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def validate_p001_target_scope(tasks: list[dict[str, Any]]) -> None:
    mismatches: list[str] = []
    for row in tasks:
        feature_types = row.get("feature_types")
        feature_count = len(feature_types) if isinstance(feature_types, dict) else 0
        if not P001_MIN_FEATURES <= feature_count <= P001_MAX_FEATURES:
            mismatches.append(f"{row.get('task_id')}:{feature_count}")
    if mismatches:
        raise ValueError(
            "prospective targets fall outside the frozen P001 feature-count scope: "
            + ", ".join(mismatches)
        )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _source_commit(source: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def contextual_reference_cases(
    selection: dict[str, Any], diagnostics: dict[str, Any]
) -> list[dict[str, Any]]:
    diagnostic_by_task = {
        str(row["task_id"]): row for row in diagnostics.get("diagnostics", [])
    }
    cases: list[dict[str, Any]] = []
    for index, row in enumerate(selection.get("tasks", []), start=1):
        task_id = str(row.get("task_id") or "")
        diagnostic = diagnostic_by_task.get(task_id)
        if not task_id or diagnostic is None:
            raise ValueError("old reference selection and diagnostics do not align")
        cases.append(
            {
                "source_id": f"S{index:03d}",
                "source_family": str(row["source_family"]),
                "state": str(diagnostic["P001"]["state"]),
                "context": metadata_context(dict(row["feature_type_counts"])),
            }
        )
    if len(cases) != 22:
        raise ValueError("prospective contextual reference must contain old 22 cases")
    return cases


def build_target_reference(
    *,
    reference_root: Path,
    output: Path,
    task_id: str,
    excluded_source_ids: set[str],
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    evidence = _load(reference_root / "prior_package" / "evidence.json")
    known = {str(row["source_id"]) for row in evidence["sources"]}
    if not excluded_source_ids <= known or excluded_source_ids == known:
        raise ValueError("target reference exclusions are invalid")
    retained_sources = [
        row
        for row in evidence["sources"]
        if str(row["source_id"]) not in excluded_source_ids
    ]
    retained_evidence = [
        row
        for row in evidence["evidence"]
        if str(row["source_id"]) not in excluded_source_ids
    ]
    package = destination / "prior_package"
    package.mkdir(parents=True)
    for row in retained_sources:
        source_id = str(row["source_id"])
        shutil.copytree(
            reference_root / "prior_package" / "sources" / source_id,
            package / "sources" / source_id,
        )
    filtered_evidence = {
        **evidence,
        "sources": retained_sources,
        "evidence": retained_evidence,
    }
    atomic_write_json(package / "evidence.json", filtered_evidence)
    store = build_local_evidence_store(package, filtered_evidence)
    atomic_write_json(package / "evidence_store.json", store)

    reference = _load(reference_root / "reference_class_cases.json")
    reference["task_id"] = task_id
    reference["reference_class_rule"] = (
        str(reference["reference_class_rule"])
        + " Any old source related to the target family is excluded before fitting."
    )
    reference["evidence_snapshot_sha256"] = canonical_sha256(filtered_evidence)
    for factor in reference["factors"]:
        factor["cases"] = [
            row
            for row in factor["cases"]
            if str(row["source_id"]) not in excluded_source_ids
        ]
        if {str(row["state"]) for row in factor["cases"]} != {"true", "false"}:
            raise ValueError("target reference lost binary state coverage")
    errors = validate_reference_class_cases(reference)
    errors.extend(validate_reference_evidence_bindings(reference, filtered_evidence))
    errors.extend(validate_local_evidence_store(store, root=package))
    if errors:
        raise ValueError("; ".join(errors))
    prior = compile_reference_class_predictive_prior(reference)
    prior_errors = validate_reference_class_predictive_prior(prior)
    if prior_errors or prior.get("prior_readiness") != "ready":
        raise ValueError("; ".join(prior_errors or ["target base prior abstained"]))
    atomic_write_json(destination / "reference_class_cases.json", reference)
    atomic_write_json(destination / "predictive_prior.json", prior)
    report = {
        "contract_version": REFERENCE_CONTRACT,
        "task_id": task_id,
        "excluded_source_ids": sorted(excluded_source_ids),
        "retained_source_count": len(retained_sources),
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(prior),
        "target_labels_used": False,
        "target_treatment_outcomes_used": False,
    }
    atomic_write_json(destination / "TARGET_REFERENCE.json", report)
    return report


def visible_feature_types(identity: dict[str, Any]) -> dict[str, str]:
    features = identity.get("features")
    if not isinstance(features, dict) or not features:
        raise ValueError("anonymous feature identity is missing")
    result: dict[str, str] = {}
    for name, row in features.items():
        if not isinstance(name, str) or not isinstance(row, dict):
            raise ValueError("anonymous feature identity is invalid")
        feature_type = row.get("feature_type")
        if feature_type not in {
            "binary",
            "categorical",
            "continuous",
            "nominal",
            "ordinal",
        }:
            raise ValueError("anonymous feature type is invalid")
        result[name] = str(feature_type)
    return dict(sorted(result.items()))


def _configure_task(
    task_root: Path,
    *,
    development_only: bool,
    anonymous_feature_types: dict[str, str],
    starter_profile: str,
) -> str:
    if starter_profile not in STARTER_PROFILES:
        raise ValueError(f"unsupported starter profile: {starter_profile}")
    agent = task_root / "agent_seed"
    owner = task_root / "owner_eval"
    source = (
        NEUTRAL_STARTER
        if starter_profile == "neutral"
        else render_additive_starter(anonymous_feature_types)
    )
    (agent / "method.py").write_text(source, encoding="utf-8", newline="\n")
    (owner / "starter.py").write_text(source, encoding="utf-8", newline="\n")
    starter_role = (
        "intercept_only_neutral_baseline"
        if starter_profile == "neutral"
        else "metadata_additive_logistic_incumbent"
    )
    contract = _load(agent / "task_contract.json")
    contract.update(
        {
            "proposal_action_required": True,
            "starter_role": starter_role,
            "starter_profile": starter_profile,
            "development_only": development_only,
            "public_rows": PUBLIC_ROWS,
            "minimum_hidden_rows": MINIMUM_HIDDEN_ROWS,
            "visible_feature_types": anonymous_feature_types,
            "visible_feature_metadata_uses_target_labels": False,
            "visible_feature_metadata_source_identity_revealed": False,
        }
    )
    atomic_write_json(agent / "task_contract.json", contract)
    return starter_role


def _condition_task_prior(
    task_root: Path,
    *,
    all_cases: list[dict[str, Any]],
    excluded_source_ids: set[str],
    target_context: dict[str, float],
) -> tuple[dict[str, Any], dict[str, Any]]:
    base = _load(task_root / "predictive_prior.json")
    retained_cases = [
        row for row in all_cases if row["source_id"] not in excluded_source_ids
    ]
    expected = {str(row["source_id"]) for row in base["factors"][0]["source_refs"]}
    if {str(row["source_id"]) for row in retained_cases} != expected:
        raise ValueError("contextual cases differ from filtered reference prior")
    conditioned, audit = condition_predictive_prior_on_metadata(
        base,
        cases=retained_cases,
        target_context=target_context,
    )
    shutil.copy2(task_root / "predictive_prior.json", task_root / "base_predictive_prior.json")
    atomic_write_json(task_root / "predictive_prior.json", conditioned)
    atomic_write_json(task_root / "contextual_metadata_prior_audit.json", audit)
    binding = _load(task_root / "prior_binding.json")
    factor_probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in conditioned["factors"]
    }
    binding.update(
        {
            "probability_true": conditioned["factors"][0]["probability_true"],
            "factor_probabilities": factor_probabilities,
            "predictive_prior_sha256": canonical_sha256(conditioned),
            "conditioning": "label_free_target_metadata_bayesian_logistic",
        }
    )
    atomic_write_json(task_root / "prior_binding.json", binding)
    return conditioned, audit


def prepare_pilot(
    *,
    source_root: Path,
    prospective_selection_path: Path,
    old_selection_path: Path,
    old_diagnostics_path: Path,
    old_reference_root: Path,
    source_campaign_path: Path,
    launcher: Path,
    output: Path,
    phase: str = "pilot",
    replicates: int = 1,
    starter_profile: str = "neutral",
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    prospective_path = prospective_selection_path.expanduser().resolve()
    old_selection_file = old_selection_path.expanduser().resolve()
    old_diagnostics_file = old_diagnostics_path.expanduser().resolve()
    reference_root = old_reference_root.expanduser().resolve()
    campaign_path = source_campaign_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if phase not in {"pilot", "confirmatory"}:
        raise ValueError("prospective phase must be pilot or confirmatory")
    if starter_profile not in STARTER_PROFILES:
        raise ValueError(f"unsupported starter profile: {starter_profile}")
    if phase != "pilot" and starter_profile != "neutral":
        raise ValueError("additive starter is development-only until separately frozen")
    expected_replicates = 1 if phase == "pilot" else 2
    if replicates != expected_replicates:
        raise ValueError(
            f"{phase} phase requires exactly {expected_replicates} replicate(s)"
        )
    selection = _load(prospective_path)
    if selection.get("contract_version") != SELECTION_CONTRACT or selection.get(
        "status"
    ) != "frozen_before_target_tables_diagnostics_or_agent_calls":
        raise ValueError("prospective selection is not frozen")
    if any(
        selection.get(field) is not False
        for field in (
            "dataset_tables_opened_for_selection",
            "target_structural_states_seen",
            "target_agent_calls_seen",
            "target_treatment_outcomes_seen",
            "prior_model_fitted_on_fresh_targets",
        )
    ):
        raise ValueError("prospective selection contains post-freeze information")
    if _source_commit(source) != selection["source_commit"]:
        raise ValueError("PMLB source commit changed")
    old_selection = _load(old_selection_file)
    old_diagnostics = _load(old_diagnostics_file)
    all_cases = contextual_reference_cases(old_selection, old_diagnostics)
    source_campaign = _load(campaign_path)
    phase_tasks = [row for row in selection["tasks"] if row["phase"] == phase]
    expected_task_count = int(selection[f"{phase}_task_count"])
    if len(phase_tasks) != expected_task_count:
        raise ValueError("prospective phase task count changed")
    validate_p001_target_scope(phase_tasks)

    destination.mkdir(parents=True)
    baseline_root = destination / "baseline_evaluations"
    baseline_root.mkdir()
    suite_tasks: list[dict[str, Any]] = []
    cells: list[dict[str, Any]] = []
    python = Path(str(source_campaign["python"])).resolve()
    neutral_hash = hashlib.sha256(NEUTRAL_STARTER.encode("utf-8")).hexdigest()
    development_only = phase == "pilot"
    for selected in phase_tasks:
        task_id = str(selected["task_id"])
        dataset = str(selected["dataset"])
        excluded_ids = {
            str(row["source_id"])
            for row in selected["excluded_reference_sources"]
        }
        target_reference = destination / "target_references" / task_id
        reference_report = build_target_reference(
            reference_root=reference_root,
            output=target_reference,
            task_id=task_id,
            excluded_source_ids=excluded_ids,
        )
        base_prior = _load(target_reference / "predictive_prior.json")
        data_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        if _sha256(data_path) != selected["dataset_file_sha256"]:
            raise ValueError(f"prospective target data changed: {dataset}")
        frame = pd.read_csv(data_path, sep="\t")
        train, public, hidden, identity = build_anonymous_mixed_frames(
            frame,
            {
                str(name): str(value)
                for name, value in selected["feature_types"].items()
            },
            task_id=task_id,
            public_rows=PUBLIC_ROWS,
            minimum_hidden_rows=MINIMUM_HIDDEN_ROWS,
        )
        build = _write_task(
            root=destination,
            launcher=launcher.expanduser().resolve(),
            selected=selected,
            family="anonymous_mixed_tabular",
            train=train,
            public_frame=public,
            hidden=hidden,
            identity=identity,
            reference_root=target_reference,
            expected_probability=float(base_prior["factors"][0]["probability_true"]),
            expected_probabilities={
                "P001": float(base_prior["factors"][0]["probability_true"])
            },
            source_manifest={
                "dataset": dataset,
                "dataset_sha256": selected["dataset_file_sha256"],
                "source_commit": selection["source_commit"],
                "canonical_source_family": selected["canonical_source_family"],
                "target_structural_state_used_for_prior": False,
                "target_treatment_outcomes_used_for_prior": False,
            },
        )
        task_root = destination / task_id
        starter_role = _configure_task(
            task_root,
            development_only=development_only,
            anonymous_feature_types=visible_feature_types(identity),
            starter_profile=starter_profile,
        )
        conditioned, audit = _condition_task_prior(
            task_root,
            all_cases=all_cases,
            excluded_source_ids=excluded_ids,
            target_context=metadata_context(dict(selected["feature_type_counts"])),
        )
        headroom = build_prospective_headroom_audit(
            task_id=task_id, evaluator_sha256=evaluator_sha256(task_root / "owner_eval")
        )
        atomic_write_json(task_root / "prospective_headroom_audit.json", headroom)
        manifests = generate_predictive_prior_v13_arms(
            package_root=task_root / "prior_package",
            reference_cases=_load(task_root / "reference_class_cases.json"),
            compiled_prior=conditioned,
            headroom_audit=headroom,
            output_root=task_root / "arms_loo",
            include_permuted=False,
            isolate_probability=False,
            balance_evidence_states=True,
            maximum_prior_bytes_per_factor=4096,
        )
        build.update(
            {
                "starter_sha256": _sha256(task_root / "agent_seed" / "method.py"),
                "evaluator_sha256": evaluator_sha256(task_root / "owner_eval"),
                "agent_seed_manifest": _file_manifest(task_root / "agent_seed"),
                "owner_eval_manifest": _file_manifest(task_root / "owner_eval"),
                "prospective_phase": phase,
                "proposal_action_required": True,
                "starter_profile": starter_profile,
                "neutral_starter": starter_profile == "neutral",
                "target_reference": reference_report,
                "contextual_metadata_prior_sha256": canonical_sha256(conditioned),
                "contextual_metadata_prior_audit_sha256": canonical_sha256(audit),
            }
        )
        atomic_write_json(task_root / "build_manifest.json", build)
        baseline = _score_baseline(
            task_root=task_root,
            task_id=task_id,
            python=python,
            output=baseline_root / task_id,
        )
        if starter_profile == "neutral" and baseline.get("roc_auc") != 0.5:
            raise ValueError(f"neutral baseline is not 0.5: {task_id}")
        baseline_metric = float(baseline["roc_auc"])
        suite_tasks.append(
            {
                "task_id": task_id,
                "source_family": selected["canonical_source_family"],
                "dataset_owner_only": dataset,
                "excluded_reference_source_ids": sorted(excluded_ids),
                "metadata_probability_true": conditioned["factors"][0][
                    "probability_true"
                ],
                "base_probability_true": audit["base_probability_true"],
                "split_counts": build["split_counts"],
                "baseline_metric": baseline_metric,
                "starter_sha256": build["starter_sha256"],
            }
        )
        for replicate_id in range(1, replicates + 1):
            for arm in ARMS:
                arm_root = task_root / "arms_loo" / arm
                manifest = manifests[arm]
                identity_key = (
                    f"{task_id}|{arm}|replicate-{replicate_id}|prospective-{phase}"
                )
                cells.append(
                    {
                        "cell_id": f"pmlb-prospective-{_key(identity_key)[:16]}",
                        "task_id": task_id,
                        "source_family": selected["canonical_source_family"],
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "rounds": 1,
                        "framework": "autoresearch",
                        "model": source_campaign["model"],
                        "reasoning_effort": source_campaign["reasoning_effort"],
                        "counted": True,
                        "agent_seed_path": f"{task_id}/agent_seed",
                        "owner_eval_path": f"{task_id}/owner_eval",
                        "arm_bundle_path": f"{task_id}/arms_loo/{arm}",
                        "baseline_metric": baseline_metric,
                        "evaluator_sha256": build["evaluator_sha256"],
                        "task_build_manifest_sha256": _sha256(
                            task_root / "build_manifest.json"
                        ),
                        "arm_manifest_sha256": _sha256(
                            arm_root / "arm_manifest.json"
                        ),
                        "evidence_packet_sha256": manifest[
                            "evidence_packet_sha256"
                        ],
                        "factor_probabilities": {
                            "P001": float(
                                conditioned["factors"][0]["probability_true"]
                            )
                        },
                        "proposal_action_required": True,
                        "starter_role": starter_role,
                        "starter_profile": starter_profile,
                        "starter_sha256": build["starter_sha256"],
                        "contextual_metadata_prior": True,
                        "execution_key": _key(
                            "prospective-execution", identity_key
                        ),
                    }
                )
    cells.sort(key=lambda row: str(row["execution_key"]))
    for index, row in enumerate(cells, start=1):
        row["execution_order"] = index

    code_root = Path(__file__).resolve().parent
    code_files = (
        "contextual_metadata_prior.py",
        "generate_predictive_prior_arms.py",
        "pmlb_mixed_structural.py",
        "prepare_pmlb_mixed_prospective_pilot.py",
        "run_fixed_prior_agent_round.py",
        "run_fixed_prior_campaign.py",
        "run_pmlb_mixed_loo_campaign.py",
        "run_pmlb_mixed_prospective_campaign.py",
    )
    report = {
        "contract_version": (
            CANARY_CONTRACT if development_only else CAMPAIGN_CONTRACT
        ),
        "package_contract_version": PACKAGE_CONTRACT,
        "status": (
            "frozen_development_only_before_agent_calls"
            if development_only
            else "frozen_confirmatory_before_agent_calls"
        ),
        "development_only": development_only,
        "paper_evidence": not development_only,
        "purpose": (
            "fresh_target_mechanism_and_effect_pilot"
            if development_only
            else "fresh_target_confirmatory_source_family_test"
        ),
        "phase": phase,
        "prospective_selection": str(prospective_path),
        "prospective_selection_sha256": _sha256(prospective_path),
        "old_reference_selection_sha256": _sha256(old_selection_file),
        "old_reference_diagnostics_sha256": _sha256(old_diagnostics_file),
        "old_reference_root": str(reference_root),
        "old_reference_only_fits_prior": True,
        "fresh_target_labels_used_to_fit_prior": False,
        "fresh_target_treatment_outcomes_seen": False,
        "source_campaign": str(campaign_path),
        "source_campaign_sha256": _sha256(campaign_path),
        "source_campaign_results_read_for_selection": False,
        "package_root": str(destination),
        "starter_profile": starter_profile,
        "neutral_starter_sha256": (
            neutral_hash if starter_profile == "neutral" else None
        ),
        "proposal_action_required": True,
        "candidate_set_used": False,
        "reranking_used": False,
        "utility_bridge_used": False,
        "online_prior_update": False,
        "contextual_metadata_prior": True,
        "contextual_metadata_features": [
            "log_feature_count",
            "categorical_fraction",
        ],
        "split_rule": {
            "train_rows": 96,
            "public_rows": PUBLIC_ROWS,
            "minimum_hidden_rows": MINIMUM_HIDDEN_ROWS,
        },
        "task_count": len(suite_tasks),
        "source_family_count": len(
            {str(row["source_family"]) for row in suite_tasks}
        ),
        "cell_count": len(cells),
        "arms": list(ARMS),
        "replicates_per_task_arm": replicates,
        "experimental_unit": "source_family",
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "statistical_test": (
            "one_sided_exact_paired_sign_flip_over_source_family_mean_deltas"
        ),
        "success_gate": {
            "minimum_source_family_macro_delta": 0.01,
            "maximum_one_sided_p_value": 0.05,
            "minimum_positive_source_family_count": 5,
        },
        "model": source_campaign["model"],
        "reasoning_effort": source_campaign["reasoning_effort"],
        "codex_binary": source_campaign["codex_binary"],
        "codex_binary_sha256": source_campaign["codex_binary_sha256"],
        "execution_codex_home": source_campaign["execution_codex_home"],
        "execution_codex_config_sha256": source_campaign[
            "execution_codex_config_sha256"
        ],
        "python": source_campaign["python"],
        "autoresearch_root": source_campaign["autoresearch_root"],
        "selected_tasks": suite_tasks,
        "source_code_sha256": {
            name: _sha256(code_root / name) for name in code_files
        },
        "cells": cells,
    }
    manifest_name = (
        "PMLB_MIXED_ACTION_CANARY.json"
        if development_only
        else "PMLB_MIXED_PROSPECTIVE_CAMPAIGN.json"
    )
    atomic_write_json(destination / manifest_name, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--prospective-selection", type=Path, required=True)
    parser.add_argument("--old-selection", type=Path, required=True)
    parser.add_argument("--old-diagnostics", type=Path, required=True)
    parser.add_argument("--old-reference-root", type=Path, required=True)
    parser.add_argument("--source-campaign", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--phase", choices=("pilot", "confirmatory"), default="pilot"
    )
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument(
        "--starter-profile", choices=STARTER_PROFILES, default="neutral"
    )
    args = parser.parse_args(argv)
    report = prepare_pilot(
        source_root=args.source_root,
        prospective_selection_path=args.prospective_selection,
        old_selection_path=args.old_selection,
        old_diagnostics_path=args.old_diagnostics,
        old_reference_root=args.old_reference_root,
        source_campaign_path=args.source_campaign,
        launcher=args.launcher,
        output=args.output,
        phase=args.phase,
        replicates=args.replicates,
        starter_profile=args.starter_profile,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
