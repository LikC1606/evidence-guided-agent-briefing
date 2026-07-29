#!/usr/bin/env python3
"""Build a frozen n=96 PMLB reference class for discrete classification."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import REFERENCE_CASES_CONTRACT
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import compile_task_conditioned_prior
from scripts.task_prior_contracts import atomic_write_json


PMLB_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
PMLB_URL = "https://github.com/EpistasisLab/pmlb"
BUILD_CONTRACT = "egab.budget_matched_pmlb_reference.v1"
REFERENCE_TASK_ID = "pmlb-discrete-n96-reference-v1"
TRAIN_ROWS = 96
TEST_ROWS = 1024
DIAGNOSTIC_SEEDS = tuple(202607270 + index for index in range(5))
GAIN_THRESHOLD = 0.01
CONTEXT = {
    "task_type": "binary_classification",
    "feature_value_type": "discrete",
    "feature_count_regime": "5_to_20",
    "train_size_regime": "n96",
}
CONTEXT_FIELDS = tuple(CONTEXT)
EXPECTED_DATASETS = (
    "GAMETES_Epistasis_2_Way_20atts_0.1H_EDM_1_1",
    "GAMETES_Epistasis_2_Way_20atts_0.4H_EDM_1_1",
    "GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_50_EDM_2_001",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_75_EDM_2_001",
    "breast_cancer_wisconsin_original",
    "monk1",
    "monk2",
    "monk3",
    "parity5+5",
    "threeOf9",
    "tic_tac_toe",
    "xd6",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _metadata(path: Path) -> dict[str, str]:
    rows = pd.read_csv(path, sep="\t").to_dict(orient="records")
    if len(rows) != 1:
        raise ValueError(f"one metadata row required: {path}")
    return {str(key): str(value) for key, value in rows[0].items()}


def is_eligible(metadata: dict[str, str]) -> bool:
    return (
        metadata.get("task") == "classification"
        and float(metadata.get("n_classes", "nan")) == 2.0
        and 500 <= int(metadata.get("n_instances", -1)) <= 2000
        and 5 <= int(metadata.get("n_features", -1)) <= 20
        and int(metadata.get("n_continuous_features", -1)) == 0
        and float(metadata.get("imbalance", "inf")) <= 0.2
    )


def source_group(dataset: str) -> str:
    if dataset.startswith("GAMETES_"):
        return "pmlb-gametes"
    if dataset.startswith("monk"):
        return "pmlb-monk"
    return f"pmlb-{dataset}"


def _eligible_datasets(source: Path) -> list[tuple[str, dict[str, str]]]:
    rows: list[tuple[str, dict[str, str]]] = []
    for root in sorted(path for path in (source / "datasets").iterdir() if path.is_dir()):
        summary = root / "summary_stats.tsv"
        data = root / f"{root.name}.tsv.gz"
        if not summary.is_file() or not data.is_file():
            continue
        metadata = _metadata(summary)
        if is_eligible(metadata):
            rows.append((root.name, metadata))
    names = {name for name, _ in rows}
    if names != set(EXPECTED_DATASETS):
        raise ValueError("PMLB eligibility set differs from the frozen reference rule")
    return sorted(rows, key=lambda row: row[0].casefold())


def _diagnose(path: Path) -> dict[str, object]:
    frame = pd.read_csv(path, sep="\t")
    features = frame.drop(columns=["target"])
    target = frame["target"].to_numpy(dtype=int)
    gains: list[float] = []
    additive_values: list[float] = []
    joint_values: list[float] = []
    for index, seed in enumerate(DIAGNOSTIC_SEEDS):
        train_index, test_index = train_test_split(
            np.arange(len(frame)),
            train_size=TRAIN_ROWS,
            test_size=min(TEST_ROWS, len(frame) - TRAIN_ROWS),
            stratify=target,
            random_state=seed,
        )
        additive = make_pipeline(
            OneHotEncoder(handle_unknown="ignore"),
            LogisticRegression(max_iter=5000, C=1.0, random_state=0),
        )
        joint = ExtraTreesClassifier(
            n_estimators=600,
            max_depth=6,
            min_samples_leaf=2,
            max_features=1.0,
            class_weight="balanced",
            random_state=index,
            n_jobs=-1,
        )
        additive.fit(features.iloc[train_index], target[train_index])
        joint.fit(features.iloc[train_index], target[train_index])
        additive_auc = float(
            roc_auc_score(
                target[test_index],
                additive.predict_proba(features.iloc[test_index])[:, 1],
            )
        )
        joint_auc = float(
            roc_auc_score(
                target[test_index],
                joint.predict_proba(features.iloc[test_index])[:, 1],
            )
        )
        additive_values.append(additive_auc)
        joint_values.append(joint_auc)
        gains.append(joint_auc - additive_auc)
    gain_mean = float(np.mean(gains))
    return {
        "diagnostic_contract": "fixed_n96_additive_vs_bounded_joint_v1",
        "train_rows": TRAIN_ROWS,
        "replicate_seeds": list(DIAGNOSTIC_SEEDS),
        "additive_auc_mean": round(float(np.mean(additive_values)), 12),
        "joint_auc_mean": round(float(np.mean(joint_values)), 12),
        "gain_mean": round(gain_mean, 12),
        "gain_standard_deviation": round(float(np.std(gains, ddof=1)), 12),
        "gain_threshold": GAIN_THRESHOLD,
        "state": "true" if gain_mean >= GAIN_THRESHOLD else "false",
    }


def _verify_commit(source: Path) -> None:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    if completed.stdout.strip() != PMLB_COMMIT:
        raise ValueError("PMLB source commit differs from the frozen reference commit")


def build_reference(*, source_root: Path, output: Path) -> dict[str, object]:
    source = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    _verify_commit(source)
    eligible = _eligible_datasets(source)
    package = root / "prior_package"
    package.mkdir(parents=True)

    sources: list[dict[str, object]] = []
    evidence_rows: list[dict[str, object]] = []
    cases: list[dict[str, object]] = []
    contexts: dict[str, dict[str, object]] = {}
    groups: dict[str, str] = {}
    diagnostics: list[dict[str, object]] = []
    for index, (dataset, metadata) in enumerate(eligible, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        case_id = f"RC-{index:03d}"
        dataset_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        diagnostic = _diagnose(dataset_path)
        diagnostic_row = {
            "case_id": case_id,
            "dataset": dataset,
            "dataset_sha256": _sha256(dataset_path),
            "source_group": source_group(dataset),
            **diagnostic,
        }
        diagnostics.append(diagnostic_row)
        text = (
            f"Frozen PMLB reference case: {dataset}\n"
            f"PMLB source commit: {PMLB_COMMIT}\n"
            f"Dataset SHA256: {diagnostic_row['dataset_sha256']}\n"
            "Eligibility: binary classification, 500-2000 rows, 5-20 "
            "discrete features, no continuous features, imbalance <= 0.2.\n"
            "Budget-matched diagnostic: five fixed 96-row stratified training "
            "subsamples; additive one-hot logistic scoring versus a bounded "
            "joint-sensitive probe.\n"
            f"Additive mean ROC-AUC: {diagnostic['additive_auc_mean']:.6f}.\n"
            f"Joint-sensitive mean ROC-AUC: {diagnostic['joint_auc_mean']:.6f}.\n"
            f"Mean gain: {diagnostic['gain_mean']:+.6f}.\n"
            f"Material gain threshold: {GAIN_THRESHOLD:.2f}.\n"
            f"Observed binary state: {diagnostic['state']}.\n"
        )
        source_root_out = package / "sources" / source_id
        source_root_out.mkdir(parents=True)
        parsed = source_root_out / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        source_record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "frozen_external_benchmark_case",
            "title": dataset,
            "url": f"{PMLB_URL}/tree/{PMLB_COMMIT}/datasets/{dataset}",
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        atomic_write_json(source_root_out / "source.json", source_record)
        sources.append(source_record)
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
                    "A prospectively fixed, budget-matched joint-sensitive "
                    f"diagnostic produced state {diagnostic['state']}."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": "Same frozen public n/p and discrete-classification regime.",
                "route_implication": "Predicts learnable task structure without prescribing an algorithm.",
                "limitations": [
                    "The diagnostic state does not identify a target algorithm or feature subset."
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": case_id,
                "state": diagnostic["state"],
                "source_id": source_id,
                "evidence_id": evidence_id,
                "context_match": True,
                "explicit_support": True,
                "locator": locator,
            }
        )
        contexts[case_id] = dict(CONTEXT)
        groups[case_id] = source_group(dataset)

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
        "task_id": REFERENCE_TASK_ID,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": dict(CONTEXT),
        "reference_class_rule": (
            "All PMLB cases at the frozen commit satisfying the public metadata "
            "rule. State is true iff the fixed n=96 bounded joint diagnostic "
            "improves mean held-out ROC-AUC by at least 0.01."
        ),
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": (
                    "At a 96-label budget, is task-relevant joint structure "
                    "learnable enough to improve ROC-AUC over additive scoring?"
                ),
                "state_true": (
                    "A bounded joint-sensitive diagnostic improves mean held-out "
                    "ROC-AUC by at least 0.01."
                ),
                "state_false": (
                    "Additive scoring is competitive, or available joint structure "
                    "is not learnable at the 96-label budget."
                ),
                "observable_if_true": (
                    "A fixed bounded joint-sensitive probe gains at least 0.01 "
                    "mean held-out ROC-AUC over additive scoring."
                ),
                "observable_if_false": (
                    "The same probe gains less than 0.01 mean held-out ROC-AUC "
                    "over additive scoring."
                ),
                "scope_conditions": [
                    "Binary classification with 5-20 discrete features and 96 training labels.",
                    "Reference labels use five fixed subsamples and no target outcomes.",
                ],
                "cases": cases,
            }
        ],
    }
    matched, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts=contexts,
        required_context_fields=list(CONTEXT_FIELDS),
        factor_scope_context_fields={"P001": list(CONTEXT_FIELDS)},
        case_source_groups=groups,
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    if audit["status"] != "admitted":
        raise ValueError("budget-matched PMLB reference did not pass admission")
    atomic_write_json(root / "reference_class_cases.json", matched)
    atomic_write_json(root / "predictive_prior.json", prior)
    atomic_write_json(root / "task_conditioning_audit.json", audit)
    report = {
        "contract_version": BUILD_CONTRACT,
        "status": "frozen_reference_ready_before_new_target_tasks",
        "source_commit": PMLB_COMMIT,
        "eligibility_rule": (
            "binary classification; 500-2000 rows; 5-20 features; no continuous "
            "features; imbalance <= 0.2"
        ),
        "diagnostic_contract": "fixed_n96_additive_vs_bounded_joint_v1",
        "gain_threshold": GAIN_THRESHOLD,
        "case_count": len(cases),
        "true_count": sum(row["state"] == "true" for row in cases),
        "false_count": sum(row["state"] == "false" for row in cases),
        "source_group_count": len(set(groups.values())),
        "probability_true": prior["factors"][0]["probability_true"],
        "leave_one_source_out_brier": audit["factor_admission"][0][
            "leave_one_source_out_brier"
        ],
        "uniform_brier": audit["factor_admission"][0]["uniform_brier"],
        "context": dict(CONTEXT),
        "factor_scope_context_fields": {"P001": list(CONTEXT_FIELDS)},
        "case_source_groups": groups,
        "diagnostics": diagnostics,
        "reference_class_cases_sha256": canonical_sha256(matched),
        "predictive_prior_sha256": canonical_sha256(prior),
        "task_conditioning_audit_sha256": canonical_sha256(audit),
        "target_agent_calls_seen": False,
        "target_outcomes_seen": False,
    }
    atomic_write_json(root / "BUDGET_MATCHED_REFERENCE_BUILD.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_reference(source_root=args.source_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
