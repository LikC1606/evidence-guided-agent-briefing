#!/usr/bin/env python3
"""Build frozen anonymous PMLB tasks for the V14 predictive-state pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.local_evidence_store import build_local_evidence_store
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


PMLB_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
PMLB_REPO_URL = "https://github.com/EpistasisLab/pmlb"
PMLB_PAPER_URL = "https://doi.org/10.1186/s13040-017-0154-4"
DIAGNOSTIC_SEED = 20260724
DIAGNOSTIC_FOLDS = 5
DIAGNOSTIC_TREE_COUNT = 128
MATERIAL_AUC_GAIN = 0.05
REFERENCE_DATASETS = (
    "GAMETES_Epistasis_2_Way_20atts_0.1H_EDM_1_1",
    "GAMETES_Epistasis_2_Way_20atts_0.4H_EDM_1_1",
    "GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_50_EDM_2_001",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_75_EDM_2_001",
    "mofn_3_7_10",
    "monk1",
    "monk3",
    "parity5+5",
    "threeOf9",
)
SOURCE_SHA256 = {
    "GAMETES_Epistasis_2_Way_20atts_0.1H_EDM_1_1": "679309c8e1362d0d1fe175f3368995f2d560a31e7d51988a2efe3ea99c4bbf37",
    "GAMETES_Epistasis_2_Way_20atts_0.4H_EDM_1_1": "35aefd558529484575b142f122c5e2af2eb337025a9607e3df5ab60a57783e09",
    "GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1": "4a3c14c493429b459a6f760532828083d836b6de9c930d3d0befaa4353753f65",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_50_EDM_2_001": "5515c0467bd2a945027c09b73fdec8469d07feb6b0742242dfcc6a2bfc0dcc22",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_75_EDM_2_001": "a55638ba902c8afb52d5b006f2ac438c72dfcdd6325efe7488b125f7a9662989",
    "mofn_3_7_10": "86e18c1aa7247f824f7097219d75d29f8dcba3034bc89e1ee92c7778aa31bd9c",
    "monk1": "7486697a3be18ebaad546e5729db5d04326072cfa673436824aadc1b60b0fb7a",
    "monk2": "34fd665457403f66db49a4d012c59d7c387f99a35597c8f0f0e31d40ada255f8",
    "monk3": "085b4d7d6a1d69ddf52a093277b91b0d13dced7a37d98d281784b82eff42b2d9",
    "parity5+5": "3b201e85b9080716b4af02cbf662c8a73d190eba6eb1e75eac7d3d9e645ae893",
    "threeOf9": "1577e301436bbe13551966ddf2e6e9f5ace42bccfe60a1af387dc6700831fa8e",
    "xd6": "104e99890ea7e473e56d29c38452e79f173cbd5078cc30e1702eb45b42600585",
}


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    source_dataset: str
    split_seed: int
    obfuscation_seed: int
    expected_rows: int
    expected_features: int


TASKS = (
    TaskSpec(
        task_id="anon-discrete-c-v0",
        source_dataset="xd6",
        split_seed=202607251,
        obfuscation_seed=4127,
        expected_rows=973,
        expected_features=9,
    ),
    TaskSpec(
        task_id="anon-discrete-d-v0",
        source_dataset="monk2",
        split_seed=202607252,
        obfuscation_seed=9151,
        expected_rows=601,
        expected_features=6,
    ),
)


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.drop(columns=["row_id", "target"], errors="ignore")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    model = make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(max_iter=3000, random_state=0),
    )
    model.fit(_features(train), train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(_features(evaluate))[:, 1]
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = """# Anonymous Discrete Classification

Predict a binary target from a small set of anonymized discrete features. The
visible training labels, public endpoint, and hidden endpoint are disjoint.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is a finite score and higher means class
1. ROC-AUC is primary and average precision is secondary. The hypothesis and
Python program spaces are open; scikit-learn, NumPy, pandas, and SciPy are
available. Each evaluation must finish within 120 seconds.

The controller declares three research rounds in `task_contract.json`. Hidden
evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset_path(source_root: Path, dataset: str) -> Path:
    return source_root / "datasets" / dataset / f"{dataset}.tsv.gz"


def _validate_sources(source_root: Path) -> None:
    required = {*REFERENCE_DATASETS, *(spec.source_dataset for spec in TASKS)}
    if required != set(SOURCE_SHA256):
        raise ValueError("V14 source hash inventory is incomplete")
    for dataset in sorted(required):
        path = _dataset_path(source_root, dataset)
        if not path.is_file() or _sha256(path) != SOURCE_SHA256[dataset]:
            raise ValueError(f"PMLB source identity mismatch: {dataset}")


def _linear_model() -> Any:
    return make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(max_iter=3000, random_state=0),
    )


def _joint_model() -> Any:
    return make_pipeline(
        OneHotEncoder(handle_unknown="ignore", sparse_output=False),
        ExtraTreesClassifier(
            n_estimators=DIAGNOSTIC_TREE_COUNT,
            min_samples_leaf=2,
            max_features=1.0,
            n_jobs=-1,
            random_state=0,
        ),
    )


def _reference_diagnostic(frame: pd.DataFrame) -> dict[str, object]:
    features = frame.drop(columns=["target"])
    target = frame["target"].to_numpy(dtype=int)
    folds = StratifiedKFold(
        n_splits=DIAGNOSTIC_FOLDS, shuffle=True, random_state=DIAGNOSTIC_SEED
    )
    additive_prediction = cross_val_predict(
        _linear_model(), features, target, cv=folds, method="predict_proba", n_jobs=1
    )[:, 1]
    joint_prediction = cross_val_predict(
        _joint_model(), features, target, cv=folds, method="predict_proba", n_jobs=1
    )[:, 1]
    additive_auc = float(roc_auc_score(target, additive_prediction))
    joint_auc = float(roc_auc_score(target, joint_prediction))
    gain = joint_auc - additive_auc
    return {
        "protocol": "fixed_5fold_oof_onehot_additive_vs_joint_sensitive_v1",
        "fold_count": DIAGNOSTIC_FOLDS,
        "seed": DIAGNOSTIC_SEED,
        "metric": "roc_auc",
        "additive_probe": "onehot_logistic_regression",
        "joint_sensitive_probe": "onehot_extra_trees",
        "joint_sensitive_tree_count": DIAGNOSTIC_TREE_COUNT,
        "material_gain_threshold": MATERIAL_AUC_GAIN,
        "additive_auc": round(additive_auc, 12),
        "joint_sensitive_auc": round(joint_auc, 12),
        "joint_sensitive_gain": round(gain, 12),
        "state": "true" if gain >= MATERIAL_AUC_GAIN else "false",
    }


def _baseline(
    train: pd.DataFrame, inputs: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    features = [column for column in train if column.startswith("f")]
    model = _linear_model()
    model.fit(train[features], train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(inputs[features])[:, 1]
    target = labels["target"].to_numpy(dtype=int)
    return {
        "roc_auc": float(roc_auc_score(target, prediction)),
        "average_precision": float(average_precision_score(target, prediction)),
    }


def _build_reference_package(
    *,
    source_root: Path,
    root: Path,
    task_id: str,
    reference_diagnostics: dict[str, dict[str, object]],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    package = root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    for index, dataset in enumerate(REFERENCE_DATASETS, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        diagnostic = reference_diagnostics[dataset]
        state = str(diagnostic["state"])
        source_directory = package / "sources" / source_id
        source_directory.mkdir(parents=True, exist_ok=True)
        text = (
            f"Independent frozen reference case: {dataset}\n"
            f"PMLB source commit: {PMLB_COMMIT}\n"
            f"Dataset SHA256: {SOURCE_SHA256[dataset]}\n"
            "Eligibility: generated binary rule task with 500-2000 rows and "
            "5-20 discrete features.\n"
            f"Frozen diagnostic: {diagnostic['protocol']}.\n"
            f"Additive held-out ROC-AUC: {diagnostic['additive_auc']:.6f}.\n"
            "Joint-sensitive held-out ROC-AUC: "
            f"{diagnostic['joint_sensitive_auc']:.6f}.\n"
            f"Joint-sensitive gain: {diagnostic['joint_sensitive_gain']:+.6f}.\n"
            f"Material gain threshold: {MATERIAL_AUC_GAIN:.2f}.\n"
            f"Observed binary state: {state}.\n"
        )
        parsed = source_directory / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "independent_benchmark_diagnostic",
            "title": dataset,
            "url": f"{PMLB_REPO_URL}/tree/{PMLB_COMMIT}/datasets/{dataset}",
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(record)
        atomic_write_json(source_directory / "source.json", record)
        locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(text.rstrip("\n")),
        }
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": (
                    "A fixed out-of-fold diagnostic did"
                    + (" " if state == "true" else " not ")
                    + "find a material joint-sensitive AUC gain over the additive probe."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "Independent non-target generated discrete classification case "
                    "selected by the frozen V14 reference rule."
                ),
                "route_implication": (
                    "Predicts a binary task property without selecting or ranking an algorithm."
                ),
                "limitations": [
                    "The diagnostic is a finite-sample proxy for interaction headroom.",
                    "Several cases share a generator family and are not family-level replicates.",
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": f"RC-{index:03d}",
                "state": state,
                "source_id": source_id,
                "evidence_id": evidence_id,
                "context_match": True,
                "explicit_support": True,
                "locator": locator,
            }
        )
        diagnostics.append(
            {
                "source_id": source_id,
                "evidence_id": evidence_id,
                "dataset": dataset,
                "source_sha256": SOURCE_SHA256[dataset],
                **diagnostic,
            }
        )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": task_id,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "anonymous frozen discrete classification",
            "rows": "500-2000",
            "feature_count": "5-20",
            "feature_type": "discrete",
            "target_count": 2,
        },
        "reference_class_rule": (
            "All non-target PMLB generated binary rule tasks frozen before any V14 "
            "agent run with 500-2000 rows and 5-20 discrete features. A case is true "
            "iff the fixed five-fold joint-sensitive OOF ROC-AUC exceeds the additive "
            "OOF ROC-AUC by at least 0.05."
        ),
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": (
                    "Does the task have material predictive structure beyond additive "
                    "effects of individual discrete features?"
                ),
                "state_true": (
                    "Material non-additive joint structure is present beyond individual "
                    "discrete-feature effects."
                ),
                "state_false": (
                    "Additive individual-feature effects recover nearly all available "
                    "predictive structure."
                ),
                "observable_if_true": (
                    "A joint-sensitive diagnostic improves held-out ROC-AUC over a "
                    "one-hot additive diagnostic by at least 0.05."
                ),
                "observable_if_false": (
                    "A joint-sensitive diagnostic improves held-out ROC-AUC over a "
                    "one-hot additive diagnostic by less than 0.05."
                ),
                "scope_conditions": [
                    "Binary classification with 500-2000 rows and 5-20 discrete features.",
                    "Target datasets and all agent outcomes are excluded from reference labels.",
                ],
                "cases": cases,
            }
        ],
    }
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    compiled = compile_reference_class_predictive_prior(reference)
    if compiled["prior_readiness"] != "ready":
        raise ValueError("V14 empirical reference class did not produce an informative prior")
    protocol = {
        "contract_version": "egab.pmlb_v14_reference_diagnostic.v1",
        "frozen_before_agent_runs": True,
        "target_datasets_excluded": [spec.source_dataset for spec in TASKS],
        "treatment_outcomes_seen": False,
        "eligibility": {
            "task": "generated_binary_rule_classification",
            "minimum_rows": 500,
            "maximum_rows": 2000,
            "minimum_discrete_features": 5,
            "maximum_discrete_features": 20,
        },
        "state_rule": {
            "metric": "five_fold_out_of_fold_roc_auc_gain",
            "threshold": MATERIAL_AUC_GAIN,
            "inclusive": True,
        },
        "reference_datasets": list(REFERENCE_DATASETS),
        "diagnostics": diagnostics,
        "matched_true_count": compiled["factors"][0]["matched_true_count"],
        "matched_false_count": compiled["factors"][0]["matched_false_count"],
        "compiled_probability_true": compiled["factors"][0]["probability_true"],
    }
    atomic_write_json(root / "reference_class_cases.json", reference)
    atomic_write_json(root / "predictive_prior_preview.json", compiled)
    atomic_write_json(root / "reference_diagnostic_protocol.json", protocol)
    return reference, compiled, protocol


def _obfuscate(
    frame: pd.DataFrame, *, seed: int
) -> tuple[pd.DataFrame, dict[str, Any]]:
    original_features = [column for column in frame if column != "target"]
    generator = np.random.default_rng(seed)
    source_row_order = generator.permutation(len(frame))
    source_feature_order = [
        original_features[index] for index in generator.permutation(len(original_features))
    ]
    ordered = frame.iloc[source_row_order][source_feature_order].reset_index(drop=True)
    transformed = pd.DataFrame()
    feature_mapping: dict[str, str] = {}
    value_mapping: dict[str, dict[str, int]] = {}
    for index, source_feature in enumerate(source_feature_order):
        anonymous_feature = f"f{index:03d}"
        values = sorted(ordered[source_feature].drop_duplicates().tolist())
        codes = generator.permutation(len(values)).tolist()
        mapping = {value: int(code) for value, code in zip(values, codes, strict=True)}
        transformed[anonymous_feature] = ordered[source_feature].map(mapping).astype(int)
        feature_mapping[anonymous_feature] = source_feature
        value_mapping[anonymous_feature] = {
            str(value): mapping[value] for value in values
        }
    transformed.insert(0, "row_id", [f"r{index:06d}" for index in range(len(frame))])
    transformed["target"] = frame.iloc[source_row_order]["target"].to_numpy(dtype=int)
    identity = {
        "source_row_order": source_row_order.tolist(),
        "feature_mapping": feature_mapping,
        "value_mapping": value_mapping,
    }
    return transformed, identity


def _build_task(
    *,
    source_root: Path,
    output: Path,
    launcher: Path,
    spec: TaskSpec,
    reference_diagnostics: dict[str, dict[str, object]],
) -> dict[str, Any]:
    root = output / spec.task_id
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    source_path = _dataset_path(source_root, spec.source_dataset)
    frame = pd.read_csv(source_path, sep="\t")
    if frame.shape != (spec.expected_rows, spec.expected_features + 1):
        raise ValueError(f"unexpected PMLB target shape: {spec.source_dataset}")
    if sorted(frame["target"].unique().tolist()) != [0, 1]:
        raise ValueError(f"unexpected PMLB binary target: {spec.source_dataset}")
    anonymous, identity = _obfuscate(frame, seed=spec.obfuscation_seed)
    indices = np.arange(len(anonymous))
    train_idx, remainder = train_test_split(
        indices,
        test_size=0.4,
        random_state=spec.split_seed,
        stratify=anonymous["target"],
    )
    validation_idx, test_idx = train_test_split(
        remainder,
        test_size=0.5,
        random_state=spec.split_seed,
        stratify=anonymous.iloc[remainder]["target"],
    )
    train = anonymous.iloc[train_idx].sort_values("row_id").reset_index(drop=True)
    validation = anonymous.iloc[validation_idx].sort_values("row_id").reset_index(drop=True)
    test = anonymous.iloc[test_idx].sort_values("row_id").reset_index(drop=True)
    feature_columns = [column for column in anonymous if column.startswith("f")]
    train.to_csv(public / "train.csv", index=False)
    validation[["row_id", *feature_columns]].to_csv(
        owner / "validation_inputs.csv", index=False
    )
    validation[["row_id", "target"]].to_csv(
        owner / "validation_labels.csv", index=False
    )
    test[["row_id", *feature_columns]].to_csv(owner / "test_inputs.csv", index=False)
    test[["row_id", "target"]].to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "source_dataset": spec.source_dataset,
            "source_commit": PMLB_COMMIT,
            "source_sha256": SOURCE_SHA256[spec.source_dataset],
            **identity,
        },
    )
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    split_counts = {
        "train": len(train), "validation": len(validation), "test": len(test)
    }
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.anonymous_discrete_task.v1",
            "task_id": spec.task_id,
            "benchmark": "anonymous owner-held discrete classification",
            "adaptation": "owner-held stratified 60/20/20 split with anonymized rows, columns, and values",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "round_budget": 3,
            "proposal_space": "open_python_binary_classifier",
            "split_counts": split_counts,
        },
    )
    public_baseline = _baseline(
        train,
        validation[["row_id", *feature_columns]],
        validation[["row_id", "target"]],
    )
    hidden_baseline = _baseline(
        train,
        test[["row_id", *feature_columns]],
        test[["row_id", "target"]],
    )
    reference, compiled, protocol = _build_reference_package(
        source_root=source_root,
        root=root,
        task_id=spec.task_id,
        reference_diagnostics=reference_diagnostics,
    )
    manifest = {
        "contract_version": "egab.pmlb_predictive_v14_build.v1",
        "task_id": spec.task_id,
        "condition": "NATIVE_screen_only",
        "counted": False,
        "source_commit": PMLB_COMMIT,
        "source_dataset": spec.source_dataset,
        "source_sha256": SOURCE_SHA256[spec.source_dataset],
        "source_urls": {
            "pmlb_repository": PMLB_REPO_URL,
            "pmlb_paper": PMLB_PAPER_URL,
        },
        "agent_source_identity_hidden": True,
        "row_feature_value_obfuscation": True,
        "split_seed": spec.split_seed,
        "obfuscation_seed": spec.obfuscation_seed,
        "split_counts": split_counts,
        "class_counts": {
            "train": train["target"].value_counts().sort_index().to_dict(),
            "validation": validation["target"].value_counts().sort_index().to_dict(),
            "test": test["target"].value_counts().sort_index().to_dict(),
        },
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_metric": {
            "public": public_baseline["roc_auc"],
            "hidden": hidden_baseline["roc_auc"],
        },
        "baseline_secondary": {"public": public_baseline, "hidden": hidden_baseline},
        "minimum_native_improvement": 0.02,
        "native_ceiling_threshold": 0.97,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "reference_diagnostic_protocol_sha256": canonical_sha256(protocol),
        "reference_case_count": len(reference["factors"][0]["cases"]),
        "reference_true_count": compiled["factors"][0]["matched_true_count"],
        "reference_false_count": compiled["factors"][0]["matched_false_count"],
        "reference_prior_probability": compiled["factors"][0]["probability_true"],
        "reference_loo_direction_stable": compiled["factors"][0][
            "leave_one_source_out"
        ]["direction_stable"],
        "treatment_arms_generated": False,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
    }
    atomic_write_json(root / "build_manifest.json", manifest)
    return manifest


def build_suite(*, source_root: Path, output: Path, launcher: Path) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    _validate_sources(source)
    root.mkdir(parents=True)
    reference_diagnostics = {
        dataset: _reference_diagnostic(
            pd.read_csv(_dataset_path(source, dataset), sep="\t")
        )
        for dataset in REFERENCE_DATASETS
    }
    manifests = [
        _build_task(
            source_root=source,
            output=root,
            launcher=launcher_path,
            spec=spec,
            reference_diagnostics=reference_diagnostics,
        )
        for spec in TASKS
    ]
    suite = {
        "contract_version": "egab.pmlb_predictive_v14_suite.v1",
        "status": "ready_for_native_headroom",
        "task_ids": [spec.task_id for spec in TASKS],
        "source_commit": PMLB_COMMIT,
        "reference_diagnostic_frozen": True,
        "reference_prior_probability": manifests[0]["reference_prior_probability"],
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "tasks": manifests,
    }
    if len({row["reference_prior_probability"] for row in manifests}) != 1:
        raise ValueError("V14 tasks must share one frozen reference distribution")
    atomic_write_json(root / "SUITE_MANIFEST.json", suite)
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_suite(
        source_root=args.source_root, output=args.output, launcher=args.launcher
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
