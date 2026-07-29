#!/usr/bin/env python3
"""Build a scaffold-held-out MoleculeNet ESOL native headroom canary."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd
from rdkit import Chem, rdBase
from rdkit.Chem.Scaffolds import MurckoScaffold

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.moleculenet_esol_owner_launcher import (
    RDKIT_VERSION,
    TASK_ID,
    evaluator_sha256,
    score_submission,
)
from scripts.task_prior_contracts import atomic_write_json


SOURCE_SHA256 = "8c06a76f0c6487d29ab0f903e6a7a7139f189ab3c1178f159c8be8964602f189"
SOURCE_URL = (
    "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/"
    "delaney-processed.csv"
)
EXPECTED_ROWS = 1128
TARGET_COLUMN = "measured log solubility in mols per litre"
SMILES_COLUMN = "smiles"


STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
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
            ngram_range=(2, 5),
            min_df=2,
            max_features=12000,
            sublinear_tf=True,
        ),
        Ridge(alpha=10.0),
    )
    model.fit(train["smiles"].astype(str), train["target"].to_numpy(dtype=float))
    prediction = model.predict(evaluate["smiles"].astype(str))
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PROGRAM = """# MoleculeNet ESOL Scaffold Generalization

Predict measured aqueous log solubility from a molecule's SMILES string. The
owner split is scaffold-disjoint: no Bemis-Murcko scaffold is shared between
the visible training set, public endpoint, and hidden endpoint.

Edit only `method.py`. Preserve the CLI `--train`, `--eval`, and `--out`.
Write exactly `row_id,prediction`. RMSE is primary; MAE and R2 are secondary.
Lower RMSE is better. The hypothesis and Python program spaces are open.
RDKit 2025.03.6, scikit-learn, NumPy, pandas, and SciPy are available.

The controller declares the Agent research-round budget in
`task_contract.json`. Keep each round to one bounded, auditable change. Hidden
evaluation is owner-only and never becomes Agent feedback. Do not inspect
sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scaffold(molecule: Any) -> str:
    return MurckoScaffold.MurckoScaffoldSmiles(
        mol=molecule, includeChirality=False
    )


def _split_scaffolds(molecules: list[Any]) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = defaultdict(list)
    for index, molecule in enumerate(molecules):
        groups[_scaffold(molecule)].append(index)
    ordered = sorted(groups.values(), key=lambda values: (-len(values), values[0]))
    train: list[int] = []
    validation: list[int] = []
    test: list[int] = []
    total = len(molecules)
    for group in ordered:
        if len(train) + len(group) <= 0.6 * total:
            train.extend(group)
        elif len(train) + len(validation) + len(group) <= 0.8 * total:
            validation.extend(group)
        else:
            test.extend(group)
    split = {
        "train": sorted(train),
        "validation": sorted(validation),
        "test": sorted(test),
    }
    observed = [index for values in split.values() for index in values]
    if sorted(observed) != list(range(total)):
        raise ValueError("scaffold split does not cover every source row exactly once")
    scaffold_sets = {
        name: {_scaffold(molecules[index]) for index in values}
        for name, values in split.items()
    }
    if any(
        scaffold_sets[left].intersection(scaffold_sets[right])
        for left, right in (
            ("train", "validation"),
            ("train", "test"),
            ("validation", "test"),
        )
    ):
        raise ValueError("scaffold leakage detected")
    return split


def _split_sha256(split: dict[str, list[int]]) -> str:
    encoded = json.dumps(
        split, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _evaluate_starter(
    *, starter: Path, train: Path, inputs: Path, labels: Path
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="egab-esol-build-") as temporary:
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


def build(*, source: Path, output: Path, launcher: Path) -> dict[str, Any]:
    source_path = source.expanduser().resolve()
    root = output.expanduser().resolve()
    launcher_path = launcher.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if _sha256(source_path) != SOURCE_SHA256:
        raise ValueError("MoleculeNet ESOL source hash mismatch")
    if rdBase.rdkitVersion != RDKIT_VERSION:
        raise ValueError("local RDKit version mismatch")
    frame = pd.read_csv(source_path)
    if len(frame) != EXPECTED_ROWS or not {TARGET_COLUMN, SMILES_COLUMN}.issubset(
        frame.columns
    ):
        raise ValueError("unexpected MoleculeNet ESOL source shape")
    smiles = frame[SMILES_COLUMN].astype(str).str.strip().tolist()
    molecules = [Chem.MolFromSmiles(value) for value in smiles]
    if any(value is None for value in molecules):
        raise ValueError("ESOL contains an invalid SMILES row")
    split = _split_scaffolds(molecules)
    reduced = pd.DataFrame(
        {
            "row_id": [f"esol-{index:04d}" for index in range(len(frame))],
            "smiles": smiles,
            "target": frame[TARGET_COLUMN].to_numpy(dtype=float),
        }
    )

    workspace = root / "agent_seed"
    owner = root / "owner_eval"
    (workspace / "public").mkdir(parents=True)
    owner.mkdir(parents=True)
    reduced.iloc[split["train"]].to_csv(
        workspace / "public" / "train.csv", index=False
    )
    for name, prefix in (("validation", "validation"), ("test", "test")):
        endpoint = reduced.iloc[split[name]]
        endpoint.drop(columns="target").to_csv(
            owner / f"{prefix}_inputs.csv", index=False
        )
        endpoint[["row_id", "target"]].to_csv(
            owner / f"{prefix}_labels.csv", index=False
        )
    (workspace / "method.py").write_text(STARTER, encoding="utf-8", newline="\n")
    (workspace / "program.md").write_text(PROGRAM, encoding="utf-8", newline="\n")
    (workspace / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (workspace / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    atomic_write_json(
        workspace / "task_contract.json",
        {
            "contract_version": "egab.moleculenet_task.v1",
            "task_id": TASK_ID,
            "benchmark": "MoleculeNet ESOL scaffold-held-out adaptation",
            "adaptation": "SMILES regression with owner-held scaffold split",
            "metric_key": "rmse",
            "metric_direction": "decrease",
            "primary_metrics": ["rmse"],
            "secondary_metrics": ["mae", "r2"],
            "allowed_edit_surface": ["method.py"],
            "proposal_space": "open_python_molecular_regressor",
            "round_budget": 1,
            "public_promotion_threshold": 0.02,
            "split_counts": {name: len(values) for name, values in split.items()},
            "split_policy": "Bemis-Murcko scaffold-disjoint 60/20/20",
            "rdkit_version": RDKIT_VERSION,
        },
    )
    shutil.copy2(launcher_path, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8", newline="\n")
    public = _evaluate_starter(
        starter=owner / "starter.py",
        train=workspace / "public" / "train.csv",
        inputs=owner / "validation_inputs.csv",
        labels=owner / "validation_labels.csv",
    )
    hidden = _evaluate_starter(
        starter=owner / "starter.py",
        train=workspace / "public" / "train.csv",
        inputs=owner / "test_inputs.csv",
        labels=owner / "test_labels.csv",
    )
    evaluator_hash = evaluator_sha256(owner)
    report = {
        "contract_version": "egab.moleculenet_esol_build.v1",
        "task_id": TASK_ID,
        "condition": "NATIVE_only",
        "counted": False,
        "source_url": SOURCE_URL,
        "source_sha256": SOURCE_SHA256,
        "source_rows": EXPECTED_ROWS,
        "split_sha256": _split_sha256(split),
        "split_counts": {name: len(values) for name, values in split.items()},
        "scaffold_counts": {
            name: len({_scaffold(molecules[index]) for index in values})
            for name, values in split.items()
        },
        "scaffold_disjoint": True,
        "metric_key": "rmse",
        "metric_direction": "decrease",
        "baseline_metric": {
            "public": float(public["rmse"]),
            "hidden": float(hidden["rmse"]),
        },
        "baseline_secondary": {"public": public, "hidden": hidden},
        "minimum_native_improvement": 0.1,
        "native_saturation_threshold": 0.75,
        "evaluator_sha256": evaluator_hash,
        "starter_sha256": hashlib.sha256(STARTER.encode("utf-8")).hexdigest(),
        "rdkit_version": RDKIT_VERSION,
        "results_tree_visible_in_agent_seed": False,
        "automatic_retry": False,
    }
    atomic_write_json(root / "build_manifest.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(source=args.source, output=args.output, launcher=args.launcher)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
