#!/usr/bin/env python3
"""Build the six frozen PriorBench v1 owner-held task packages."""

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

from scripts.freeze_priorbench_v1_selection import _fixed_seed, _load_ts
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.priorbench_v1_selection.v1"
SUITE_CONTRACT = "egab.priorbench_v1_owner_packages.v1"
TASK_CONTRACT = "egab.priorbench_v1_task.v1"
BUILD_CONTRACT = "egab.priorbench_v1_task_build.v1"
EXPECTED_TASK_IDS = {
    *(f"priorbench-sequence-{index:02d}-v1" for index in range(1, 4)),
    *(f"priorbench-rule-{index:02d}-v1" for index in range(1, 4)),
}


SEQUENCE_STARTER = '''from __future__ import annotations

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


RULE_STARTER = '''from __future__ import annotations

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


SEQUENCE_PROGRAM = """# Anonymous Ordered Sequence Classification

Predict a binary target from one fixed-length numeric sequence per row. Feature
columns `f000`, `f001`, ... preserve sequence order. The visible training set,
public endpoint, and hidden endpoint are disjoint.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is finite and higher means class 1.
ROC-AUC is primary and average precision is secondary. The scientific
hypothesis and Python implementation spaces are open; scikit-learn, NumPy,
pandas, and SciPy are available. Each evaluation must finish within 120 seconds.

Hidden evaluation is owner-only and never becomes agent feedback. Do not
inspect sibling runs, historical results, owner files, or network sources.
"""


RULE_PROGRAM = """# Anonymous Binary Rule Classification

Predict a binary target from a small set of anonymized binary features. The
visible training set and the independently generated public and hidden
endpoints are separate draws from the same frozen task.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is finite and higher means class 1.
ROC-AUC is primary and average precision is secondary. The scientific
hypothesis and Python implementation spaces are open; scikit-learn, NumPy,
pandas, and SciPy are available. Each evaluation must finish within 120 seconds.

Hidden evaluation is owner-only and never becomes agent feedback. Do not
inspect sibling runs, historical results, owner files, or network sources.
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _file_manifest(root: Path) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(value for value in root.rglob("*") if value.is_file())
    ]


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _anonymous_frame(
    values: np.ndarray,
    labels: list[str],
    *,
    class_mapping: dict[str, int],
    prefix: str,
) -> pd.DataFrame:
    columns = [f"f{index:03d}" for index in range(values.shape[1])]
    frame = pd.DataFrame(values, columns=columns)
    frame.insert(0, "row_id", [f"{prefix}{index:06d}" for index in range(len(frame))])
    frame["target"] = [class_mapping[label] for label in labels]
    return frame


def build_ucr_frames(
    *, train_content: bytes, test_content: bytes, selected: dict[str, Any]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    name = str(selected["dataset"])
    train_x, train_labels, _ = _load_ts(
        train_content, source_name=f"{name}_TRAIN.ts"
    )
    test_x, test_labels, _ = _load_ts(
        test_content, source_name=f"{name}_TEST.ts"
    )
    classes = sorted(set(train_labels) | set(test_labels))
    if len(classes) != 2:
        raise ValueError(f"PriorBench UCR target is not binary: {name}")
    class_mapping = {label: index for index, label in enumerate(classes)}
    partition = selected.get("official_train_partition")
    if not isinstance(partition, dict):
        raise ValueError(f"frozen UCR partition is missing: {name}")
    train_indices = [int(value) for value in partition.get("train", [])]
    public_indices = [int(value) for value in partition.get("public", [])]
    if sorted([*train_indices, *public_indices]) != list(range(len(train_x))):
        raise ValueError(f"frozen UCR partition is not exhaustive: {name}")
    if set(train_indices) & set(public_indices):
        raise ValueError(f"frozen UCR partition overlaps: {name}")
    train = _anonymous_frame(
        train_x[train_indices],
        [train_labels[index] for index in train_indices],
        class_mapping=class_mapping,
        prefix="tr",
    )
    public = _anonymous_frame(
        train_x[public_indices],
        [train_labels[index] for index in public_indices],
        class_mapping=class_mapping,
        prefix="pu",
    )
    hidden = _anonymous_frame(
        test_x,
        test_labels,
        class_mapping=class_mapping,
        prefix="hi",
    )
    identity = {
        "class_mapping": class_mapping,
        "official_train_partition": copy.deepcopy(partition),
    }
    return train, public, hidden, identity


def build_pmlb_frames(
    *, truth_table: pd.DataFrame, selected: dict[str, Any]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    features = [column for column in truth_table if column != "target"]
    if not features or not truth_table[features].isin([0, 1]).all().all():
        raise ValueError("PriorBench PMLB features must be binary")
    if set(truth_table["target"].unique()) != {0, 1}:
        raise ValueError("PriorBench PMLB target must be binary")
    grouped = truth_table.groupby(features, dropna=False)["target"].nunique()
    if int((grouped > 1).sum()):
        raise ValueError("PriorBench PMLB truth table has conflicting labels")
    canonical = (
        truth_table.drop_duplicates(features)
        .sort_values(features)
        .reset_index(drop=True)
    )
    if len(canonical) != 2 ** len(features):
        raise ValueError("PriorBench PMLB truth table is incomplete")
    task_id = str(selected["task_id"])
    obfuscation_seed = _fixed_seed("priorbench-v1", task_id, "obfuscation")
    obfuscator = np.random.default_rng(obfuscation_seed)
    source_feature_order = [
        features[index] for index in obfuscator.permutation(len(features))
    ]
    value_flips = {
        feature: int(value)
        for feature, value in zip(
            source_feature_order,
            obfuscator.integers(0, 2, size=len(features)),
            strict=True,
        )
    }

    def generate(split: str) -> pd.DataFrame:
        rows = int(selected["split_rows"][split])
        seed = int(selected["split_seeds"][split])
        generator = np.random.default_rng(seed)
        sampled = canonical.iloc[
            generator.integers(0, len(canonical), size=rows)
        ].reset_index(drop=True)
        anonymous = pd.DataFrame()
        for index, source_feature in enumerate(source_feature_order):
            anonymous[f"f{index:03d}"] = (
                sampled[source_feature].astype(int) ^ value_flips[source_feature]
            )
        prefixes = {"train": "tr", "public": "pu", "hidden": "hi"}
        anonymous.insert(
            0,
            "row_id",
            [f"{prefixes[split]}{index:06d}" for index in range(rows)],
        )
        anonymous["target"] = sampled["target"].to_numpy(dtype=int)
        return anonymous

    identity = {
        "obfuscation_seed": obfuscation_seed,
        "feature_mapping": {
            f"f{index:03d}": feature
            for index, feature in enumerate(source_feature_order)
        },
        "value_flips": value_flips,
    }
    return generate("train"), generate("public"), generate("hidden"), identity


def _copy_reference_prior(
    *,
    reference_root: Path,
    task_root: Path,
    task_id: str,
    family: str,
    expected_probability: float,
    expected_probabilities: dict[str, float] | None,
    split_counts: dict[str, int],
) -> dict[str, Any]:
    source_package = reference_root / "prior_package"
    package = task_root / "prior_package"
    shutil.copytree(
        source_package,
        package,
        ignore=shutil.ignore_patterns("source_conditioning.json"),
    )
    reference = _load_json(reference_root / "reference_class_cases.json")
    reference["task_id"] = task_id
    if family == "ucr_sequence":
        factor = reference["factors"][0]
        factor["state_true"] = (
            "Treat the coordinates as one ordered sequence: level-relative global "
            "excursion shape, including relative extrema, is class-relevant."
        )
        factor["state_false"] = (
            "Treat the coordinates as an ordinary numeric vector: adjacency and "
            "level-relative excursion summaries are not reliably class-relevant."
        )
    reference["target_context"] = {
        "benchmark": "anonymous PriorBench classification",
        "family": family,
        "split_counts": split_counts,
        "target_count": 2,
    }
    errors = validate_reference_class_cases(reference)
    evidence = _load_json(package / "evidence.json")
    errors.extend(validate_reference_evidence_bindings(reference, evidence))
    if errors:
        raise ValueError("; ".join(errors))
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    factor_probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in compiled["factors"]
    }
    if compiled["probability_model"] != "beta_binomial_reference_class":
        raise ValueError("PriorBench prior must not use target source conditioning")
    if abs(float(factor["probability_true"]) - expected_probability) > 1e-12:
        raise ValueError("PriorBench compiled prior differs from frozen calibration")
    if expected_probabilities is not None:
        if set(factor_probabilities) != set(expected_probabilities):
            raise ValueError("PriorBench compiled factor set differs from frozen calibration")
        for factor_id, expected in expected_probabilities.items():
            if abs(factor_probabilities[factor_id] - float(expected)) > 1e-12:
                raise ValueError(
                    f"PriorBench compiled factor {factor_id} differs from frozen calibration"
                )
    atomic_write_json(task_root / "reference_class_cases.json", reference)
    atomic_write_json(task_root / "predictive_prior.json", compiled)
    binding = {
        "task_id": task_id,
        "family": family,
        "probability_true": factor["probability_true"],
        "factor_probabilities": factor_probabilities,
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(compiled),
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_outcomes_used": False,
    }
    atomic_write_json(task_root / "prior_binding.json", binding)
    return binding


def _write_task(
    *,
    root: Path,
    launcher: Path,
    selected: dict[str, Any],
    family: str,
    train: pd.DataFrame,
    public_frame: pd.DataFrame,
    hidden: pd.DataFrame,
    identity: dict[str, Any],
    reference_root: Path,
    expected_probability: float,
    source_manifest: dict[str, Any],
    expected_probabilities: dict[str, float] | None = None,
) -> dict[str, Any]:
    task_id = str(selected["task_id"])
    task_root = root / task_id
    owner = task_root / "owner_eval"
    agent = task_root / "agent_seed"
    public = agent / "public"
    owner.mkdir(parents=True)
    public.mkdir(parents=True)
    feature_columns = [column for column in train if column.startswith("f")]
    train.to_csv(public / "train.csv", index=False)
    public_frame[["row_id", *feature_columns]].to_csv(
        owner / "validation_inputs.csv", index=False
    )
    public_frame[["row_id", "target"]].to_csv(
        owner / "validation_labels.csv", index=False
    )
    hidden[["row_id", *feature_columns]].to_csv(
        owner / "test_inputs.csv", index=False
    )
    hidden[["row_id", "target"]].to_csv(
        owner / "test_labels.csv", index=False
    )
    starter = SEQUENCE_STARTER if family == "ucr_sequence" else RULE_STARTER
    program = SEQUENCE_PROGRAM if family == "ucr_sequence" else RULE_PROGRAM
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(starter, encoding="utf-8", newline="\n")
    atomic_write_json(
        owner / "source_identity.json",
        {**source_manifest, **identity, "source_identity_agent_visible": False},
    )
    (agent / "method.py").write_text(starter, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(program, encoding="utf-8", newline="\n")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Rounds\n", encoding="utf-8")
    split_counts = {
        "train": len(train),
        "public": len(public_frame),
        "hidden": len(hidden),
    }
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": TASK_CONTRACT,
            "task_id": task_id,
            "benchmark": "anonymous PriorBench owner-held classification",
            "family": family,
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
            "metric_direction": "increase",
            "primary_metrics": ["roc_auc"],
            "secondary_metrics": ["average_precision"],
            "main_round_budget": 1,
            "maximum_persistence_round_budget": 3,
            "proposal_space": "open_python_binary_classifier",
            "evaluation_timeout_seconds": 120,
            "split_counts": split_counts,
            "hidden_metric_agent_visible": False,
        },
    )
    prior_binding = _copy_reference_prior(
        reference_root=reference_root,
        task_root=task_root,
        task_id=task_id,
        family=family,
        expected_probability=expected_probability,
        expected_probabilities=expected_probabilities,
        split_counts=split_counts,
    )
    manifest = {
        "contract_version": BUILD_CONTRACT,
        "task_id": task_id,
        "family": family,
        "selection_key": selected["selection_key"],
        "source": source_manifest,
        "source_identity_agent_visible": False,
        "hidden_labels_agent_visible": False,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "split_counts": split_counts,
        "split_class_counts_owner_only": {
            split: frame["target"].value_counts().sort_index().to_dict()
            for split, frame in (
                ("train", train),
                ("public", public_frame),
                ("hidden", hidden),
            )
        },
        "starter_sha256": _sha256(agent / "method.py"),
        "evaluator_sha256": evaluator_sha256(owner),
        "agent_seed_manifest": _file_manifest(agent),
        "owner_eval_manifest": _file_manifest(owner),
        "prior_binding": prior_binding,
    }
    atomic_write_json(task_root / "build_manifest.json", manifest)
    return manifest


def build_priorbench_tasks(
    *,
    selection_path: Path,
    ucr_cache: Path,
    pmlb_repository: Path,
    ucr_reference_root: Path,
    pmlb_reference_root: Path,
    launcher: Path,
    output: Path,
) -> dict[str, Any]:
    selection_file = selection_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    selection = _load_json(selection_file)
    if selection.get("contract_version") != SELECTION_CONTRACT:
        raise ValueError("invalid PriorBench selection contract")
    if selection.get("status") != "frozen_before_any_priorbench_agent_call":
        raise ValueError("PriorBench selection is not frozen")
    if any(
        selection.get(field) is not False
        for field in (
            "target_agent_calls_seen",
            "native_outcomes_seen",
            "treatment_outcomes_seen",
        )
    ):
        raise ValueError("PriorBench selection is not outcome blind")
    if set(str(value) for value in selection.get("task_ids", [])) != EXPECTED_TASK_IDS:
        raise ValueError("PriorBench selection does not contain the six frozen tasks")
    destination.mkdir(parents=True)
    manifests: list[dict[str, Any]] = []
    for selected in selection["families"]["ucr"]["selected_tasks"]:
        dataset = str(selected["dataset"])
        cache = ucr_cache.expanduser().resolve() / dataset
        train_path = cache / f"{dataset}_TRAIN.ts"
        test_path = cache / f"{dataset}_TEST.ts"
        if _sha256(train_path) != selected["train_sha256"]:
            raise ValueError(f"UCR TRAIN hash mismatch: {dataset}")
        if _sha256(test_path) != selected["test_sha256"]:
            raise ValueError(f"UCR TEST hash mismatch: {dataset}")
        train, public, hidden, identity = build_ucr_frames(
            train_content=train_path.read_bytes(),
            test_content=test_path.read_bytes(),
            selected=selected,
        )
        manifests.append(
            _write_task(
                root=destination,
                launcher=launcher.expanduser().resolve(),
                selected=selected,
                family="ucr_sequence",
                train=train,
                public_frame=public,
                hidden=hidden,
                identity=identity,
                reference_root=ucr_reference_root.expanduser().resolve(),
                expected_probability=float(
                    selection["prior_calibration"]["ucr"]["probability_true"]
                ),
                source_manifest={
                    "dataset": dataset,
                    "zenodo_record_id": selected["zenodo_record_id"],
                    "train_sha256": selected["train_sha256"],
                    "test_sha256": selected["test_sha256"],
                },
            )
        )
    for selected in selection["families"]["pmlb"]["selected_tasks"]:
        dataset = str(selected["dataset"])
        source_path = (
            pmlb_repository.expanduser().resolve()
            / "datasets"
            / dataset
            / f"{dataset}.tsv.gz"
        )
        if _sha256(source_path) != selected["source_sha256"]:
            raise ValueError(f"PMLB source hash mismatch: {dataset}")
        train, public, hidden, identity = build_pmlb_frames(
            truth_table=pd.read_csv(source_path, sep="\t"),
            selected=selected,
        )
        manifests.append(
            _write_task(
                root=destination,
                launcher=launcher.expanduser().resolve(),
                selected=selected,
                family="pmlb_rule",
                train=train,
                public_frame=public,
                hidden=hidden,
                identity=identity,
                reference_root=pmlb_reference_root.expanduser().resolve(),
                expected_probability=float(
                    selection["prior_calibration"]["pmlb"]["probability_true"]
                ),
                source_manifest={
                    "dataset": dataset,
                    "source_commit": selection["source_locks"]["pmlb_commit"],
                    "source_sha256": selected["source_sha256"],
                    "split_seeds": selected["split_seeds"],
                    "generator": selected["generator"],
                },
            )
        )
    suite = {
        "contract_version": SUITE_CONTRACT,
        "status": "owner_packages_frozen_before_crn_manifest",
        "selection_manifest": str(selection_file),
        "selection_manifest_sha256": _sha256(selection_file),
        "task_count": len(manifests),
        "task_ids": [str(row["task_id"]) for row in manifests],
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
        "tasks": manifests,
        "next_gate": "freeze_192_cell_crn_manifest",
    }
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE.json", suite)
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--ucr-cache", type=Path, required=True)
    parser.add_argument("--pmlb-repository", type=Path, required=True)
    parser.add_argument("--ucr-reference-root", type=Path, required=True)
    parser.add_argument("--pmlb-reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    suite = build_priorbench_tasks(
        selection_path=args.selection,
        ucr_cache=args.ucr_cache,
        pmlb_repository=args.pmlb_repository,
        ucr_reference_root=args.ucr_reference_root,
        pmlb_reference_root=args.pmlb_reference_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(suite, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
