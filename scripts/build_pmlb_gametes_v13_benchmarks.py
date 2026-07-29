#!/usr/bin/env python3
"""Build two anonymous, owner-held PMLB GAMETES V13 pilot tasks."""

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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.local_evidence_store import build_local_evidence_store
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256, score_submission
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


PMLB_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
PMLB_REPO_URL = "https://github.com/EpistasisLab/pmlb"
PMLB_PAPER_URL = "https://doi.org/10.1186/s13040-017-0154-4"
GAMETES_REPO_URL = "https://github.com/UrbsLab/GAMETES"
GAMETES_DOC_URL = "https://sourceforge.net/projects/gametes/"
GAMETES_HETEROGENEITY_SOURCE_URL = (
    "https://github.com/UrbsLab/GAMETES/blob/"
    "b64c2a55b534ea6ad7fbe03668ff26e4b4a8087b/"
    "src/org/epistasis/snpgen/simulator/SnpGenSimulator.java"
)
GENERATOR_QUOTE = (
    "GAMETES is designed to generate epistatic models which we refer to as "
    "pure and strict, that constitute the worst-case in terms of detecting "
    "disease associations, since such associations may only be observed if "
    "all n-loci are included in the disease model."
)
HETEROGENEITY_STATEMENT = (
    "GAMETES heterogeneous datasets combine separately generated model tables "
    "in one dataset: each instance receives signal from one constituent table "
    "and noise from the others according to fixed contribution fractions."
)
HETEROGENEITY_IMPLEMENTATION_QUOTE = (
    "If there are two tables, and Table 1 has a contribution-fraction of 0.3 "
    "and Table 2 has a contribution-fraction of 0.7, then for the first 0.3 "
    "of the instances we generate the columns corresponding to Table 1 "
    "according to Table 1's signal and the columns corresponding to Table 2 "
    "as noise; for the next 0.7 of the instances we generate noise for Table "
    "1 and signal for Table 2."
)
SOURCE_SHA256 = {
    "GAMETES_Epistasis_2_Way_1000atts_0.4H_EDM_1_EDM_1_1": "6374215d9c908c17b39585aec40a23dbd06c403379d86fba4fae6bdb50fbbd50",
    "GAMETES_Epistasis_2_Way_20atts_0.1H_EDM_1_1": "679309c8e1362d0d1fe175f3368995f2d560a31e7d51988a2efe3ea99c4bbf37",
    "GAMETES_Epistasis_2_Way_20atts_0.4H_EDM_1_1": "35aefd558529484575b142f122c5e2af2eb337025a9607e3df5ab60a57783e09",
    "GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1": "4a3c14c493429b459a6f760532828083d836b6de9c930d3d0befaa4353753f65",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_50_EDM_2_001": "5515c0467bd2a945027c09b73fdec8469d07feb6b0742242dfcc6a2bfc0dcc22",
    "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_75_EDM_2_001": "a55638ba902c8afb52d5b006f2ac438c72dfcdd6325efe7488b125f7a9662989",
}


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    source_dataset: str
    split_seed: int
    obfuscation_seed: int


TASKS = (
    TaskSpec(
        task_id="pmlb-anon-binary-a-v0",
        source_dataset="GAMETES_Epistasis_2_Way_20atts_0.1H_EDM_1_1",
        split_seed=202607241,
        obfuscation_seed=4127,
    ),
    TaskSpec(
        task_id="pmlb-anon-binary-b-v0",
        source_dataset="GAMETES_Epistasis_2_Way_20atts_0.4H_EDM_1_1",
        split_seed=202607242,
        obfuscation_seed=9151,
    ),
)


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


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
        StandardScaler(),
        LogisticRegression(max_iter=2000, random_state=0),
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


PROGRAM = """# Anonymous Categorical Classification

Predict a balanced binary target from 20 anonymized categorical features. The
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
    for dataset, expected in SOURCE_SHA256.items():
        path = _dataset_path(source_root, dataset)
        if not path.is_file() or _sha256(path) != expected:
            raise ValueError(f"PMLB reference source identity mismatch: {dataset}")


def _baseline(
    train: pd.DataFrame, inputs: pd.DataFrame, labels: pd.DataFrame
) -> dict[str, float]:
    features = [column for column in train if column.startswith("f")]
    model = make_pipeline(
        StandardScaler(), LogisticRegression(max_iter=2000, random_state=0)
    )
    model.fit(train[features], train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(inputs[features])[:, 1]
    target = labels["target"].to_numpy(dtype=int)
    return {
        "roc_auc": float(roc_auc_score(target, prediction)),
        "average_precision": float(average_precision_score(target, prediction)),
    }


def _build_reference_package(
    *, root: Path, spec: TaskSpec
) -> tuple[dict[str, Any], dict[str, Any]]:
    package = root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    references = [name for name in sorted(SOURCE_SHA256) if name != spec.source_dataset]
    for index, dataset in enumerate(references, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        source_root = package / "sources" / source_id
        source_root.mkdir(parents=True, exist_ok=True)
        text = (
            f"Independent PMLB reference instance: {dataset}\n"
            f"PMLB commit: {PMLB_COMMIT}\n"
            f"Dataset SHA256: {SOURCE_SHA256[dataset]}\n"
            f"GAMETES documentation excerpt: {GENERATOR_QUOTE}\n"
        )
        is_heterogeneous = dataset.startswith("GAMETES_Heterogeneity_")
        if is_heterogeneous:
            text += (
                f"GAMETES heterogeneity mechanism: {HETEROGENEITY_STATEMENT}\n"
                "GAMETES implementation excerpt: "
                f"{HETEROGENEITY_IMPLEMENTATION_QUOTE}\n"
                "GAMETES implementation source: "
                f"{GAMETES_HETEROGENEITY_SOURCE_URL}\n"
            )
        parsed = source_root / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "independent_benchmark_instance",
            "title": dataset,
            "url": f"{PMLB_REPO_URL}/tree/{PMLB_COMMIT}/datasets/{dataset}",
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(record)
        atomic_write_json(source_root / "source.json", record)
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
                    "The independent reference instance is a heterogeneous "
                    "GAMETES dataset whose constituent model tables contribute "
                    "signal to disjoint instance fractions."
                    if is_heterogeneous
                    else "The independent reference instance uses an epistatic "
                    "multi-locus generator."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": "Same frozen PMLB GAMETES classification family.",
                "route_implication": "Predicts a task property without naming an algorithm.",
                "limitations": [
                    "The reference class predicts family-level mechanism presence, not the target feature identities."
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": f"RC-{index:03d}",
                "state": "true",
                "source_id": source_id,
                "evidence_id": evidence_id,
                "context_match": True,
                "explicit_support": True,
                "locator": locator,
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
        "task_id": spec.task_id,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "PMLB v1.0",
            "family": "independent generated balanced categorical tasks",
            "feature_count": 20,
            "feature_cardinality": 3,
        },
        "reference_class_rule": (
            "All non-target PMLB GAMETES instances frozen at the source commit; "
            "each generated dataset is one independent case."
        ),
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": (
                    "Is class signal dominated by joint multi-feature effects with "
                    "weak single-feature marginals?"
                ),
                "state_true": (
                    "Joint multi-feature effects dominate and individual features "
                    "carry weak marginal signal."
                ),
                "state_false": (
                    "Individual or additive feature effects explain most class signal."
                ),
                "observable_if_true": (
                    "Single-feature and additive diagnostics remain near chance while "
                    "joint-effect diagnostics improve held-out discrimination."
                ),
                "observable_if_false": (
                    "Single-feature or additive diagnostics recover most held-out "
                    "discrimination and joint effects add little."
                ),
                "scope_conditions": [
                    "Balanced categorical classification from the same frozen generated family."
                ],
                "cases": cases,
            }
        ],
    }
    compiled = compile_reference_class_predictive_prior(reference)
    if compiled["prior_readiness"] != "ready":
        raise ValueError("PMLB reference class did not produce an informative prior")
    atomic_write_json(root / "reference_class_cases.json", reference)
    atomic_write_json(root / "predictive_prior_preview.json", compiled)
    return reference, compiled


def _build_task(
    *, source_root: Path, output: Path, launcher: Path, spec: TaskSpec
) -> dict[str, Any]:
    root = output / spec.task_id
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    source_path = _dataset_path(source_root, spec.source_dataset)
    frame = pd.read_csv(source_path, sep="\t")
    if frame.shape != (1600, 21) or tuple(frame["target"].value_counts().sort_index()) != (
        800,
        800,
    ):
        raise ValueError("unexpected PMLB target shape or balance")
    original_features = [column for column in frame if column != "target"]
    rng = np.random.default_rng(spec.obfuscation_seed)
    ordered = [original_features[index] for index in rng.permutation(len(original_features))]
    renamed = frame[ordered].rename(
        columns={column: f"f{index:03d}" for index, column in enumerate(ordered)}
    )
    renamed.insert(0, "row_id", [f"r{index:04d}" for index in range(len(frame))])
    renamed["target"] = frame["target"].to_numpy(dtype=int)
    indices = np.arange(len(renamed))
    train_idx, remainder = train_test_split(
        indices,
        test_size=0.4,
        random_state=spec.split_seed,
        stratify=renamed["target"],
    )
    validation_idx, test_idx = train_test_split(
        remainder,
        test_size=0.5,
        random_state=spec.split_seed,
        stratify=renamed.iloc[remainder]["target"],
    )
    train = renamed.iloc[train_idx].sort_values("row_id").reset_index(drop=True)
    validation = renamed.iloc[validation_idx].sort_values("row_id").reset_index(drop=True)
    test = renamed.iloc[test_idx].sort_values("row_id").reset_index(drop=True)
    feature_columns = [column for column in renamed if column.startswith("f")]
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
            "source_sha256": SOURCE_SHA256[spec.source_dataset],
            "feature_permutation": ordered,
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
            "task_id": spec.task_id,
            "benchmark": "PMLB v1.0 anonymous categorical classification",
            "adaptation": "owner-held stratified 60/20/20 split with anonymized columns",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "round_budget": 3,
            "proposal_space": "open_python_binary_classifier",
            "split_counts": {"train": 960, "validation": 320, "test": 320},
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
    reference, compiled = _build_reference_package(root=root, spec=spec)
    manifest = {
        "contract_version": "egab.pmlb_gametes_v13_build.v1",
        "task_id": spec.task_id,
        "condition": "NATIVE_screen_only",
        "counted": False,
        "source_commit": PMLB_COMMIT,
        "source_dataset": spec.source_dataset,
        "source_sha256": SOURCE_SHA256[spec.source_dataset],
        "source_urls": {
            "pmlb_repository": PMLB_REPO_URL,
            "pmlb_paper": PMLB_PAPER_URL,
            "gametes_repository": GAMETES_REPO_URL,
            "gametes_documentation": GAMETES_DOC_URL,
        },
        "agent_source_identity_hidden": True,
        "split_seed": spec.split_seed,
        "obfuscation_seed": spec.obfuscation_seed,
        "split_counts": {"train": 960, "validation": 320, "test": 320},
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_metric": {
            "public": public_baseline["roc_auc"],
            "hidden": hidden_baseline["roc_auc"],
        },
        "baseline_secondary": {"public": public_baseline, "hidden": hidden_baseline},
        "minimum_native_improvement": 0.02,
        "native_ceiling_threshold": 0.95,
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "reference_case_count": len(reference["factors"][0]["cases"]),
        "reference_prior_probability": compiled["factors"][0]["probability_true"],
        "reference_loo_direction_stable": compiled["factors"][0][
            "leave_one_source_out"
        ]["direction_stable"],
        "treatment_arms_generated": False,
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
    manifests = [
        _build_task(source_root=source, output=root, launcher=launcher_path, spec=spec)
        for spec in TASKS
    ]
    suite = {
        "contract_version": "egab.pmlb_gametes_v13_suite.v1",
        "status": "ready_for_native_headroom",
        "task_ids": [spec.task_id for spec in TASKS],
        "source_commit": PMLB_COMMIT,
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "tasks": manifests,
    }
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
