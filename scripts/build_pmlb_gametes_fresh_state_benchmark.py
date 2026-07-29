#!/usr/bin/env python3
"""Build one anonymous PMLB GAMETES task for fresh sampled-state development."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_pmlb_gametes_v13_benchmarks import (
    PMLB_COMMIT,
    PMLB_PAPER_URL,
    PMLB_REPO_URL,
    PROGRAM as V13_PROGRAM,
    STARTER,
    _baseline,
)
from scripts.build_pmlb_predictive_v14_benchmarks import (
    REFERENCE_DATASETS,
    SOURCE_SHA256,
    _obfuscate,
    _reference_diagnostic,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "pmlb-anon-discrete-g-v1"
FACTOR_ID = "P001"
TARGET_DATASET = "GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1"
SPLIT_SEED = 202607301
OBFUSCATION_SEED = 7301
MATERIAL_AUC_GAIN = 0.02
EXPECTED_ROWS = 1600
EXPECTED_FEATURES = 20
REFERENCE_SET = tuple(name for name in REFERENCE_DATASETS if name != TARGET_DATASET)
EXPECTED_TRUE_COUNT = 7
EXPECTED_FALSE_COUNT = 2
EXPECTED_LITERATURE_PROBABILITY = 8 / 11
CONTRACT_VERSION = "egab.pmlb_gametes_fresh_state_benchmark.v1"
PROGRAM = V13_PROGRAM.replace("three research rounds", "one research round")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset_path(source_root: Path, dataset: str) -> Path:
    return source_root / "datasets" / dataset / f"{dataset}.tsv.gz"


def _validate_sources(source_root: Path) -> None:
    for dataset in (*REFERENCE_SET, TARGET_DATASET):
        path = _dataset_path(source_root, dataset)
        expected = SOURCE_SHA256[dataset]
        if not path.is_file() or _sha256(path) != expected:
            raise ValueError(f"PMLB source identity mismatch: {dataset}")


def _reference_package(
    *, source_root: Path, task_root: Path
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    package = task_root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    for index, dataset in enumerate(REFERENCE_SET, start=1):
        frame = pd.read_csv(_dataset_path(source_root, dataset), sep="\t")
        diagnostic = _reference_diagnostic(frame)
        gain = float(diagnostic["joint_sensitive_gain"])
        state = "true" if gain >= MATERIAL_AUC_GAIN else "false"
        diagnostic = {
            **diagnostic,
            "material_gain_threshold": MATERIAL_AUC_GAIN,
            "state": state,
        }
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        source_dir = package / "sources" / source_id
        source_dir.mkdir(parents=True, exist_ok=True)
        text = (
            f"Independent frozen PMLB reference case: {dataset}\n"
            f"PMLB source commit: {PMLB_COMMIT}\n"
            f"Dataset SHA256: {SOURCE_SHA256[dataset]}\n"
            "Eligibility: generated binary rule task with 500-2000 rows and "
            "5-20 discrete features.\n"
            f"Frozen diagnostic: {diagnostic['protocol']}.\n"
            f"Additive held-out ROC-AUC: {diagnostic['additive_auc']:.6f}.\n"
            "Joint-sensitive held-out ROC-AUC: "
            f"{diagnostic['joint_sensitive_auc']:.6f}.\n"
            f"Joint-sensitive gain: {gain:+.6f}.\n"
            f"Material gain threshold: {MATERIAL_AUC_GAIN:.2f}.\n"
            f"Observed binary state: {state}.\n"
        )
        parsed = source_dir / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        source = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "independent_benchmark_diagnostic",
            "title": dataset,
            "url": f"{PMLB_REPO_URL}/tree/{PMLB_COMMIT}/datasets/{dataset}",
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(source)
        atomic_write_json(source_dir / "source.json", source)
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
                    "A frozen out-of-fold diagnostic "
                    + ("found" if state == "true" else "did not find")
                    + " material predictive structure beyond additive effects."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "Independent non-target generated discrete classification case "
                    "selected by the frozen reference rule."
                ),
                "route_implication": (
                    "Predicts a binary task property without naming, selecting, or "
                    "ranking an algorithm."
                ),
                "limitations": [
                    "The diagnostic is a finite-sample proxy for non-additive headroom.",
                    "Several cases share a generator family and are not independent domains.",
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
        "task_id": TASK_ID,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "anonymous frozen discrete classification",
            "rows": 1600,
            "feature_count": 20,
            "feature_type": "discrete",
            "target_count": 2,
        },
        "reference_class_rule": (
            "All non-target PMLB generated binary rule tasks frozen before this "
            "agent run with 500-2000 rows and 5-20 discrete features. A case is true "
            "iff fixed five-fold joint-sensitive OOF ROC-AUC exceeds additive OOF "
            "ROC-AUC by at least 0.02."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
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
                    "A joint-sensitive diagnostic improves held-out ROC-AUC over an "
                    "additive diagnostic by at least 0.02."
                ),
                "observable_if_false": (
                    "A joint-sensitive diagnostic improves held-out ROC-AUC over an "
                    "additive diagnostic by less than 0.02."
                ),
                "scope_conditions": [
                    "Binary classification with 500-2000 rows and 5-20 discrete features.",
                    "The target and all treatment outcomes are excluded from reference labels.",
                ],
                "cases": cases,
            }
        ],
    }
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    if (
        compiled["prior_readiness"] != "ready"
        or factor["matched_true_count"] != EXPECTED_TRUE_COUNT
        or factor["matched_false_count"] != EXPECTED_FALSE_COUNT
        or abs(float(factor["probability_true"]) - EXPECTED_LITERATURE_PROBABILITY)
        > 1e-12
        or factor["leave_one_source_out"]["direction_stable"] is not True
    ):
        raise ValueError("fresh GAMETES reference class failed the frozen prior gate")
    protocol = {
        "contract_version": "egab.pmlb_gametes_reference_diagnostic.v1",
        "status": "frozen_before_target_agent_calls",
        "target_dataset_excluded": TARGET_DATASET,
        "target_diagnostic_computed_by_this_build": False,
        "treatment_outcomes_seen": False,
        "reference_datasets": list(REFERENCE_SET),
        "diagnostic_seed": diagnostics[0]["seed"],
        "state_threshold": MATERIAL_AUC_GAIN,
        "true_count": EXPECTED_TRUE_COUNT,
        "false_count": EXPECTED_FALSE_COUNT,
        "compiled_probability_true": EXPECTED_LITERATURE_PROBABILITY,
        "diagnostics": diagnostics,
    }
    atomic_write_json(task_root / "reference_class_cases.json", reference)
    atomic_write_json(task_root / "predictive_prior_preview.json", compiled)
    atomic_write_json(task_root / "reference_diagnostic_protocol.json", protocol)
    return reference, compiled, protocol


def build(*, source_root: Path, output: Path, launcher: Path) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    _validate_sources(source)
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    frame = pd.read_csv(_dataset_path(source, TARGET_DATASET), sep="\t")
    if frame.shape != (EXPECTED_ROWS, EXPECTED_FEATURES + 1):
        raise ValueError("unexpected target shape")
    if tuple(frame["target"].value_counts().sort_index()) != (800, 800):
        raise ValueError("unexpected target balance")
    anonymous, identity = _obfuscate(frame, seed=OBFUSCATION_SEED)
    indices = np.arange(len(anonymous))
    train_idx, remainder = train_test_split(
        indices,
        test_size=0.4,
        random_state=SPLIT_SEED,
        stratify=anonymous["target"],
    )
    validation_idx, test_idx = train_test_split(
        remainder,
        test_size=0.5,
        random_state=SPLIT_SEED,
        stratify=anonymous.iloc[remainder]["target"],
    )
    train = anonymous.iloc[train_idx].sort_values("row_id").reset_index(drop=True)
    validation = (
        anonymous.iloc[validation_idx].sort_values("row_id").reset_index(drop=True)
    )
    test = anonymous.iloc[test_idx].sort_values("row_id").reset_index(drop=True)
    features = [column for column in anonymous if column.startswith("f")]
    train.to_csv(public / "train.csv", index=False)
    validation[["row_id", *features]].to_csv(
        owner / "validation_inputs.csv", index=False
    )
    validation[["row_id", "target"]].to_csv(
        owner / "validation_labels.csv", index=False
    )
    test[["row_id", *features]].to_csv(owner / "test_inputs.csv", index=False)
    test[["row_id", "target"]].to_csv(owner / "test_labels.csv", index=False)
    shutil.copy2(launcher_path, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "source_dataset": TARGET_DATASET,
            "source_commit": PMLB_COMMIT,
            "source_sha256": SOURCE_SHA256[TARGET_DATASET],
            **identity,
        },
    )
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.pmlb_anonymous_task.v1",
            "task_id": TASK_ID,
            "benchmark": "anonymous owner-held discrete classification",
            "adaptation": (
                "owner-held stratified 60/20/20 split with anonymized rows, "
                "columns, and values"
            ),
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "round_budget": 1,
            "proposal_space": "open_python_binary_classifier",
            "split_counts": {"train": 960, "validation": 320, "test": 320},
        },
    )
    public_baseline = _baseline(
        train,
        validation[["row_id", *features]],
        validation[["row_id", "target"]],
    )
    reference, compiled, protocol = _reference_package(
        source_root=source, task_root=root
    )
    evaluator_hash = evaluator_sha256(owner)
    headroom = build_prospective_headroom_audit(
        task_id=TASK_ID, evaluator_sha256=evaluator_hash
    )
    atomic_write_json(root / "predictive_headroom_audit.json", headroom)
    manifest: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_fresh_state_public_development",
        "task_id": TASK_ID,
        "factor_id": FACTOR_ID,
        "source_commit": PMLB_COMMIT,
        "source_dataset": TARGET_DATASET,
        "source_sha256": SOURCE_SHA256[TARGET_DATASET],
        "source_urls": {
            "pmlb_repository": PMLB_REPO_URL,
            "pmlb_paper": PMLB_PAPER_URL,
        },
        "agent_source_identity_hidden": True,
        "target_excluded_from_reference_cases": True,
        "target_diagnostic_computed_by_this_build": False,
        "split_seed": SPLIT_SEED,
        "obfuscation_seed": OBFUSCATION_SEED,
        "split_counts": {"train": 960, "validation": 320, "test": 320},
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_public_roc_auc": public_baseline["roc_auc"],
        "baseline_public_average_precision": public_baseline["average_precision"],
        "hidden_baseline_computed": False,
        "hidden_treatment_metrics_seen": False,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_hash,
        "reference_diagnostic_protocol_sha256": canonical_sha256(protocol),
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(compiled),
        "reference_true_count": EXPECTED_TRUE_COUNT,
        "reference_false_count": EXPECTED_FALSE_COUNT,
        "literature_probability_true": EXPECTED_LITERATURE_PROBABILITY,
        "reference_loo_direction_stable": True,
        "proposal_space": "open",
        "treatment_arms_generated": False,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
    }
    atomic_write_json(root / "build_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--launcher", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(
        source_root=args.source_root, output=args.output, launcher=args.launcher
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
