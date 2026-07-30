#!/usr/bin/env python3
"""Build one frozen anonymous MoleculeNet classification benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger, rdBase

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.moleculenet_similarity_contract import (
    RDKIT_VERSION,
    TASKS,
    MoleculeTask,
    scaffold_key,
    target_split,
)
from scripts.moleculenet_similarity_owner_launcher import (
    evaluator_sha256,
    score_submission,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.moleculenet_similarity_benchmark.v1"
STARTER = """from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    model = make_pipeline(
        TfidfVectorizer(
            analyzer="char",
            ngram_range=(1, 1),
            min_df=3,
            max_features=128,
            lowercase=False,
            sublinear_tf=True,
        ),
        LogisticRegression(
            max_iter=2000,
            C=0.1,
            class_weight="balanced",
            solver="liblinear",
            random_state=0,
        ),
    )
    model.fit(train["smiles"].astype(str), train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(evaluate["smiles"].astype(str))[:, 1]
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""
PROGRAM = """# Anonymous Molecular Endpoint Classification

Predict a binary molecular endpoint from each molecule's SMILES string. The
owner split is scaffold-disjoint: no molecular scaffold is shared between the
visible training set, public endpoint, and hidden endpoint.

Edit only `method.py`. Preserve the CLI `--train`, `--eval`, and `--out`.
Write exactly `row_id,prediction`, where prediction is a finite score and larger
values indicate class 1. ROC-AUC is primary; average precision is secondary.
The hypothesis and Python implementation spaces are open. RDKit 2025.03.6,
scikit-learn, NumPy, pandas, and SciPy are available.

The controller declares one research round in `task_contract.json`. Hidden
evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, external labels, or network
sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _split_sha256(rows: dict[str, list[str]]) -> str:
    payload = json.dumps(
        rows, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _evaluate_starter(
    *, starter: Path, train: Path, inputs: Path, labels: Path
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="egab-molecule-build-") as temporary:
        submission = Path(temporary) / "submission.csv"
        completed = subprocess.run(
            [
                sys.executable,
                str(starter),
                "--train",
                str(train),
                "--eval",
                str(inputs),
                "--out",
                str(submission),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"starter failed: {completed.stderr[-500:]}")
        return score_submission(labels, submission)


def _load_source(spec: MoleculeTask, source: Path) -> tuple[pd.DataFrame, list[str]]:
    if _sha256(source) != spec.source_sha256:
        raise ValueError(f"MoleculeNet source hash mismatch: {spec.name}")
    frame = pd.read_csv(source)
    if len(frame) != spec.source_rows or not {
        spec.smiles_column,
        spec.target_column,
    }.issubset(frame.columns):
        raise ValueError(f"unexpected MoleculeNet source shape: {spec.name}")
    rows: list[dict[str, object]] = []
    invalid: list[str] = []
    for source_index, row in frame.iterrows():
        smiles = str(row[spec.smiles_column]).strip()
        molecule = Chem.MolFromSmiles(smiles)
        if molecule is None:
            invalid.append(f"source-row-{source_index}")
            continue
        target = int(row[spec.target_column])
        if target not in {0, 1}:
            raise ValueError("target labels must be binary")
        rows.append(
            {
                "row_id": f"mol-{len(rows):05d}",
                "smiles": smiles,
                "target": target,
                "scaffold": scaffold_key(molecule),
            }
        )
    reduced = pd.DataFrame(rows)
    if len(reduced) != spec.valid_rows:
        raise ValueError(f"unexpected valid molecule count: {spec.name}")
    return reduced, invalid


def build(
    *, task: str, source_root: Path, output: Path, launcher: Path
) -> dict[str, Any]:
    if task not in TASKS:
        raise ValueError(f"unknown MoleculeNet task: {task}")
    spec = TASKS[task]
    source_dir = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if rdBase.rdkitVersion != RDKIT_VERSION:
        raise ValueError("local RDKit version mismatch")
    RDLogger.DisableLog("rdApp.*")
    reduced, invalid = _load_source(spec, source_dir / spec.filename)
    reduced["split"] = [target_split(task, value) for value in reduced["scaffold"]]
    observed_scaffolds = int(reduced["scaffold"].nunique())
    if observed_scaffolds != spec.scaffold_count:
        raise ValueError("frozen scaffold count changed")
    split_indices = {
        name: reduced.index[reduced["split"] == name].tolist()
        for name in ("train", "public", "hidden")
    }
    observed_counts = {name: len(values) for name, values in split_indices.items()}
    observed_classes = {
        name: tuple(
            int(value)
            for value in np.bincount(
                reduced.loc[values, "target"].to_numpy(dtype=int), minlength=2
            )
        )
        for name, values in split_indices.items()
    }
    if (
        observed_counts != spec.split_counts
        or observed_classes != spec.split_class_counts
    ):
        raise ValueError("frozen scaffold hash split changed")
    scaffold_sets = {
        name: set(reduced.loc[values, "scaffold"])
        for name, values in split_indices.items()
    }
    if any(
        scaffold_sets[left].intersection(scaffold_sets[right])
        for left, right in (
            ("train", "public"),
            ("train", "hidden"),
            ("public", "hidden"),
        )
    ):
        raise ValueError("scaffold leakage detected")

    owner = root / "owner_eval"
    agent = root / "agent_seed"
    (agent / "public").mkdir(parents=True)
    owner.mkdir(parents=True)
    visible_columns = ["row_id", "smiles", "target"]
    reduced.loc[split_indices["train"], visible_columns].to_csv(
        agent / "public" / "train.csv", index=False
    )
    for split, prefix in (("public", "validation"), ("hidden", "test")):
        endpoint = reduced.loc[split_indices[split], visible_columns]
        endpoint.drop(columns="target").to_csv(
            owner / f"{prefix}_inputs.csv", index=False
        )
        endpoint[["row_id", "target"]].to_csv(
            owner / f"{prefix}_labels.csv", index=False
        )
    shutil.copy2(launcher_path, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {
            "contract_version": "egab.moleculenet_source_identity.v1",
            "task_id": spec.task_id,
            "source_dataset": spec.name,
            "source_url": spec.source_url,
            "source_sha256": spec.source_sha256,
            "invalid_source_rows": invalid,
        },
    )
    (agent / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.moleculenet_anonymous_task.v1",
            "task_id": spec.task_id,
            "benchmark": "anonymous scaffold-held molecular classification",
            "adaptation": "owner-held deterministic scaffold hash split",
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision", "accuracy_at_half"],
            "round_budget": 1,
            "proposal_space": "open_python_molecular_classifier",
            "split_counts": spec.split_counts,
            "source_identity_visible": False,
            "candidate_timeout_seconds": 120,
            "rdkit_version": RDKIT_VERSION,
        },
    )
    public_baseline = _evaluate_starter(
        starter=owner / "starter.py",
        train=agent / "public" / "train.csv",
        inputs=owner / "validation_inputs.csv",
        labels=owner / "validation_labels.csv",
    )
    evaluator_hash = evaluator_sha256(owner)
    split_rows = {
        name: sorted(reduced.loc[values, "row_id"].astype(str).tolist())
        for name, values in split_indices.items()
    }
    manifest: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_fresh_state_public_experiment",
        "task_id": spec.task_id,
        "source_dataset_owner_only": spec.name,
        "source_url": spec.source_url,
        "source_sha256": spec.source_sha256,
        "source_rows": spec.source_rows,
        "valid_rows": spec.valid_rows,
        "invalid_row_count": len(invalid),
        "scaffold_count": spec.scaffold_count,
        "split_policy": "sha256 scaffold bucket 60/20/20",
        "split_counts": observed_counts,
        "split_class_counts": {
            name: list(values) for name, values in observed_classes.items()
        },
        "split_sha256": _split_sha256(split_rows),
        "scaffold_disjoint": True,
        "agent_source_identity_hidden": True,
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_public_roc_auc": float(public_baseline["roc_auc"]),
        "baseline_public_metrics": public_baseline,
        "hidden_baseline_computed": False,
        "hidden_treatment_metrics_seen": False,
        "target_representation_probe_computed": False,
        "starter_kind": "weak_smiles_character_unigram_logistic",
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_hash,
        "rdkit_version": RDKIT_VERSION,
        "proposal_space": "open",
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
        "agent_seed_sha256": _tree_sha256(agent),
        "owner_eval_sha256": _tree_sha256(owner),
    }
    atomic_write_json(root / "build_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True, choices=sorted(TASKS))
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--launcher", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(
        task=args.task,
        source_root=args.source_root,
        output=args.output,
        launcher=args.launcher,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
