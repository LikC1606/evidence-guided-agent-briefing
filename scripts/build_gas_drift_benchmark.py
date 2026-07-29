#!/usr/bin/env python3
"""Build a frozen, anonymous future-domain multiclass task."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.datasets import load_svmlight_file

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


TASK_ID = "future-domain-multiclass-classification-heldout-v0"
DATASET_DOI = "10.24432/C5RP6W"
FEATURE_COUNT = 128
CLASS_COUNT = 6
TRAIN_BATCH = 1
SCOUT_BATCHES = (2,)
RESERVED_BATCHES = (3, 4, 5)
PUBLIC_BATCHES = (6,)
HIDDEN_BATCHES = (7, 8, 9, 10)
ROUNDS = 4
EVALUATION_TIMEOUT_SECONDS = 60

EXPECTED_SOURCE_SHA256 = {
    "batch1.dat": "f346beee8e0c5e31ac5961845b6d96a70dc1ccf799481592fb2f0d96a81952e6",
    "batch2.dat": "07f7e94a9bf4377240f9b230d20c750932fc785d4766b6a4b7fc370a035c825a",
    "batch3.dat": "a4c7a1a6744df32f0ca139c75c3b4dade7cc99f57a7785d28cb0f62577dd2061",
    "batch4.dat": "bd76f86be34ffe89f46a27c6fc2b5b8c6ebfcf984dff4b3e5befc76d98034b7f",
    "batch5.dat": "3f95cb6e4a39a94bbacd2f1984f1754c9fb5eb3221812975ad70edbcea7abaec",
    "batch6.dat": "83348c504105a5aa5264d1209f2a5d7ba7d9c8bcae60290395f201ac4708ff95",
    "batch7.dat": "3168cb56d5c9bc29c36184e2e73c9f3474adb3c4a893b1ce0d88b6c47698cfdb",
    "batch8.dat": "296346b932893ea18c513e23ac5b660f35e1c499fde8254d4804a2ce8a1b4ca7",
    "batch9.dat": "e019f11f4fa8336ab1f41f7503eb456b3679da0a84eb8032fe6cef90f0547826",
    "batch10.dat": "30011067c7c05c2b01038f84c73af0c6f1820b622fa2b0ad89111cb4c649f791",
}


BASELINE_METHOD = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--cases-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    train = pd.read_csv(args.train, sep="\\t")
    features = [column for column in train.columns if column.startswith("X")]
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000),
    )
    model.fit(train[features].to_numpy(dtype=float), train["label"].to_numpy(dtype=int))

    rows = []
    for path in sorted(args.cases_dir.glob("case-*.tsv")):
        case = pd.read_csv(path, sep="\\t")
        if list(case.columns) != ["sample_id", *features]:
            raise ValueError(f"invalid case columns: {path.name}")
        prediction = model.predict(case[features].to_numpy(dtype=float))
        rows.extend(
            {
                "case_id": path.stem,
                "sample_id": int(sample_id),
                "prediction": int(label),
            }
            for sample_id, label in zip(case["sample_id"], prediction)
        )
    pd.DataFrame(rows, columns=["case_id", "sample_id", "prediction"]).to_csv(
        args.out, sep="\\t", index=False
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PUBLIC_VALIDATOR = '''from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd


def main() -> int:
    root = Path(__file__).resolve().parent
    train_path = root / "public" / "train.tsv"
    cases_dir = root / "public" / "cases"
    submission_path = root / "submission.public-validation.tsv"
    status_path = root / "public_validation_status.json"
    completed = subprocess.run(
        [
            sys.executable,
            "method.py",
            "--train",
            str(train_path),
            "--cases-dir",
            str(cases_dir),
            "--out",
            str(submission_path),
        ],
        cwd=root,
        check=False,
        timeout=60,
    )
    try:
        if completed.returncode != 0:
            raise ValueError(f"method exited with code {completed.returncode}")
        expected = {
            (path.stem, int(sample_id))
            for path in sorted(cases_dir.glob("case-*.tsv"))
            for sample_id in pd.read_csv(path, sep="\\t", usecols=["sample_id"])["sample_id"]
        }
        submission = pd.read_csv(submission_path, sep="\\t")
        if list(submission.columns) != ["case_id", "sample_id", "prediction"]:
            raise ValueError("submission columns are invalid")
        sample_ids = pd.to_numeric(submission["sample_id"], errors="raise")
        predictions = pd.to_numeric(submission["prediction"], errors="raise")
        if not (sample_ids == sample_ids.astype(int)).all():
            raise ValueError("sample_id values must be integers")
        if not (predictions == predictions.astype(int)).all():
            raise ValueError("prediction values must be integers")
        observed = set(zip(submission["case_id"].astype(str), sample_ids.astype(int)))
        classes = set(pd.read_csv(train_path, sep="\\t", usecols=["label"])["label"])
        if len(submission) != len(expected) or observed != expected:
            raise ValueError("submission sample coverage is invalid")
        if not set(predictions.astype(int)).issubset(classes):
            raise ValueError("predictions contain an invalid class")
        status = {
            "status": "format_ok",
            "case_count": len(list(cases_dir.glob("case-*.tsv"))),
            "sample_count": len(submission),
            "metric_revealed": False,
        }
    except Exception as exc:
        status = {
            "status": "invalid_submission",
            "reason": str(exc),
            "metric_revealed": False,
        }
    status_path.write_text(json.dumps(status, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(status, indent=2))
    return 0 if status["status"] == "format_ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _named_files_sha256(root: Path, names: tuple[str, ...]) -> str:
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _batch_path(root: Path, batch: int) -> Path:
    return root / f"batch{batch}.dat"


def _verify_sources(source_root: Path) -> dict[str, str]:
    observed = {
        name: _sha256(source_root / name) for name in EXPECTED_SOURCE_SHA256
    }
    mismatches = {
        name: {"expected": expected, "observed": observed.get(name)}
        for name, expected in EXPECTED_SOURCE_SHA256.items()
        if observed.get(name) != expected
    }
    if mismatches:
        raise ValueError(f"gas-drift source hash mismatch: {mismatches}")
    return observed


def _feature_names() -> list[str]:
    return [f"X{index:03d}" for index in range(1, FEATURE_COUNT + 1)]


def _load_batch(path: Path) -> pd.DataFrame:
    sparse, raw_labels = load_svmlight_file(path, n_features=FEATURE_COUNT)
    values = sparse.toarray().astype(float, copy=False)
    labels = np.asarray(raw_labels, dtype=float)
    if values.shape[1] != FEATURE_COUNT or values.shape[0] == 0:
        raise ValueError(f"unexpected batch shape: {path} {values.shape}")
    if not np.isfinite(values).all() or not np.isfinite(labels).all():
        raise ValueError(f"non-finite batch value: {path}")
    if not np.equal(labels, labels.astype(int)).all():
        raise ValueError(f"non-integer class label: {path}")
    integer_labels = labels.astype(int)
    if set(integer_labels) != set(range(1, CLASS_COUNT + 1)):
        raise ValueError(f"batch does not contain all classes: {path}")
    frame = pd.DataFrame(values, columns=_feature_names())
    frame.insert(0, "sample_id", np.arange(len(frame), dtype=int))
    frame["label"] = integer_labels
    return frame


def _write_split(
    loaded: dict[int, pd.DataFrame], batches: tuple[int, ...], root: Path
) -> dict[str, int]:
    cases = root / "cases"
    cases.mkdir(parents=True)
    mapping: dict[str, int] = {}
    gold_rows: list[dict[str, int | str]] = []
    for index, batch in enumerate(batches, 1):
        case_id = f"case-{index:03d}"
        mapping[case_id] = batch
        frame = loaded[batch]
        frame.drop(columns="label").to_csv(
            cases / f"{case_id}.tsv", sep="\t", index=False, float_format="%.7g"
        )
        gold_rows.extend(
            {
                "case_id": case_id,
                "sample_id": int(sample_id),
                "label": int(label),
            }
            for sample_id, label in zip(frame["sample_id"], frame["label"])
        )
    pd.DataFrame(gold_rows, columns=["case_id", "sample_id", "label"]).to_csv(
        root / "gold.tsv", sep="\t", index=False
    )
    return mapping


def _program() -> str:
    return '''# Future-Domain Multiclass Classification

Train on the labeled source domain and classify every sample in each unlabeled future domain.

## Contract

- Edit only `method.py`.
- Keep the CLI `--train`, `--cases-dir`, and `--out` interface.
- Write a tab-separated file with exactly `case_id,sample_id,prediction` columns.
- Cover every sample in every supplied case exactly once with an integer class from the training label space.
- The hypothesis space is open: the controller supplies no method menu or candidate set.
- Controller feedback reports domain-macro balanced accuracy; macro F1 and accuracy are secondary.
- Hidden domains and all evaluation labels are controller-owned.
- Each of four rounds permits one controller evaluation and 60 CPU seconds.

Use each round for one testable mechanism. Do not inspect sibling arms, historical runs, controller files, or network resources.
'''


def _task_contract(*, controller: bool) -> dict[str, Any]:
    if controller:
        benchmark = "UCI Gas Sensor Array Drift Dataset"
        descriptors = [
            "a 36-month six-class chemical-discrimination benchmark collected with 16 metal-oxide sensors",
            "128 ordered features formed by eight static, rising-transient, and decaying-transient summaries for each sensor",
            "four sensor types with repeated sensors and strongly correlated within-sensor and within-type responses",
            "time-indexed domains in which aging, contamination, system noise, and concentration variation can alter marginal and class-conditional response distributions",
        ]
        scope = (
            "Future-domain classification for the 13,910-sample UCI gas-sensor drift "
            "benchmark, using the initial acquisition domain as labeled source data."
        )
        source_urls = [
            "https://archive.ics.uci.edu/dataset/224/gas+sensor+array+drift+dataset",
            "https://doi.org/10.3390/s18030742",
            "https://doi.org/10.3390/s21103403",
            "https://doi.org/10.1109/JSEN.2020.3041949",
        ]
    else:
        benchmark = "Held-out future-domain multiclass classification task"
        descriptors = [
            "one labeled source-domain table with 128 anonymized real-valued variables and six classes",
            "one public and four owner-held future domains sharing the same sample-wise prediction interface",
            "domain identities, variable semantics, and all evaluation labels are hidden",
        ]
        scope = (
            "Multiclass tabular classification under an unknown shift between one "
            "labeled source domain and later unlabeled evaluation domains."
        )
        source_urls = []
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_id": TASK_ID,
        "task_objective": (
            "Predict one of six classes for every sample in each future domain using "
            "the fixed labeled source-domain table."
        ),
        "benchmark": benchmark,
        "budget": "Four rounds; one controller evaluation per round; 60 CPU seconds per evaluation.",
        "known_baseline": "Balanced standardized multinomial logistic regression on all 128 variables.",
        "reproduction_target": "Reproduce the frozen logistic baseline before testing one mechanism-level change.",
        "primary_metrics": ["balanced_accuracy"],
        "secondary_metrics": ["macro_f1", "accuracy"],
        "allowed_edits": ["method.py"],
        "forbidden_edits": [
            "validate_public.py",
            "score_public.py",
            "program.md",
            "task_contract.json",
            "public data",
            "owner evaluator",
            "task split",
        ],
        "forbidden_inputs": [
            "public or hidden evaluation labels",
            "hidden-domain inputs or endpoint metrics before confirmatory evaluation",
            "sibling-arm outputs",
            "historical EGAB trajectories",
            "current-run endpoint metrics during prior compilation",
        ],
        "task_visible_local_files": [
            "program.md",
            "task_contract.json",
            "method.py",
            "validate_public.py",
            "score_public.py",
            "public/train.tsv",
            "public/cases/*.tsv",
        ],
        "source_constraints": [
            "Use public material available before the first task attempt.",
            "Retain at least two independent sources for any sampled property.",
            "Do not use published endpoint accuracy tables, confusion matrices, exact selected feature subsets, or tuned benchmark hyperparameters as evidence.",
            *source_urls,
        ],
        "fixed_conditions": [
            (
                "Batch 2 is permanently excluded after controller-only feasibility scouting."
                if controller
                else "One controller-only feasibility domain is permanently excluded from treatment evidence."
            ),
            (
                "Batches 3-5 are reserved before metrics because they omit one class; batch 6 is public and batches 7-10 are owner-held."
                if controller
                else "Three incomplete-class domains are reserved; one complete-class domain is public and four are owner-held."
            ),
            "The source hashes, domain split, baseline, edit surface, metrics, and stopping rule are frozen before arm endpoints.",
            "The same task package and controller-evaluation budget are used for every arm.",
            "No domain or task may be replaced based on treatment outcomes.",
        ],
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": (
                "controller_prior_compilation_only" if controller else "shared_with_all_arms"
            ),
            "descriptors": descriptors,
            "exchangeability_scope": scope,
            "excluded_information": [
                "sample labels in public or owner-held domains",
                "public or held-out endpoint metrics",
                "published per-batch performance tables or confusion matrices",
                "published feature subsets selected using benchmark outcomes",
                "residuals or fitted-error summaries from any formal endpoint",
                (
                    "owner-held domain identity or endpoint outcomes"
                    if controller
                    else "hidden benchmark identity or hidden endpoint outcomes"
                ),
                "sibling trajectories or current-run feedback",
            ],
        },
        "available_capabilities": [
            "python:numpy",
            "python:pandas",
            "python:scikit-learn",
            "data:labeled-source-domain",
            "data:public-unlabeled-domain",
        ],
        "protected_edit_markers": [
            "validate_public.py",
            "score_public.py",
            "program.md",
            "task_contract.json",
            "public/",
            "owner_eval/",
        ],
        "metric_key": "balanced_accuracy",
        "metric_direction": "increase",
        "allowed_edit_surface": ["method.py"],
        "public_validation_entrypoint": "validate_public.py",
        "agent_context_files": [],
    }


def _owner_launcher() -> str:
    return f'''from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

from scorer import invalid_metrics, score_submission


TASK_ID = {TASK_ID!r}
TIMEOUT_SECONDS = {EVALUATION_TIMEOUT_SECONDS}


def _sanitized_environment() -> dict[str, str]:
    blocked = re.compile(r"PASSWORD|TOKEN|SECRET|API_KEY|AUTH|CREDENTIAL", re.I)
    environment = {{
        key: value for key, value in os.environ.items() if not blocked.search(key)
    }}
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def _evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in ("launcher.py", "scorer.py"):
        digest.update(name.encode("utf-8"))
        digest.update(b"\\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\\0")
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", required=True)
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.task_id != TASK_ID or args.phase not in {{"smoke", "confirmatory"}}:
        raise SystemExit(2)

    owner = args.owner_evaluator_root.expanduser().resolve()
    workspace = args.workspace.expanduser().resolve()
    output = args.output_dir.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    split = "public" if args.phase == "smoke" else "hidden"
    submission = output / "submission.tsv"
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        sandbox = Path(temporary)
        shutil.copy2(workspace / "method.py", sandbox / "method.py")
        shutil.copy2(workspace / "public" / "train.tsv", sandbox / "train.tsv")
        shutil.copytree(owner / split / "cases", sandbox / "cases")
        try:
            completed = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(sandbox / "method.py"),
                    "--train",
                    str(sandbox / "train.tsv"),
                    "--cases-dir",
                    str(sandbox / "cases"),
                    "--out",
                    str(submission),
                ],
                cwd=sandbox,
                check=False,
                timeout=TIMEOUT_SECONDS,
                env=_sanitized_environment(),
                capture_output=True,
                text=True,
            )
            (output / "method.stdout.txt").write_text(completed.stdout, encoding="utf-8")
            (output / "method.stderr.txt").write_text(completed.stderr, encoding="utf-8")
            if completed.returncode != 0:
                metrics = invalid_metrics(f"method exited with code {{completed.returncode}}")
            else:
                metrics = score_submission(owner / split / "gold.tsv", submission)
        except Exception as exc:
            metrics = invalid_metrics(f"{{type(exc).__name__}}: {{exc}}")
    metrics.update(
        {{
            "task_id": TASK_ID,
            "split": split,
            "evaluator_sha256": _evaluator_sha256(owner),
        }}
    )
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\\n", encoding="utf-8"
    )
    print(json.dumps(metrics, indent=2, sort_keys=True))
    return 0 if metrics["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def build_task(
    source_root: Path,
    output_root: Path,
    *,
    verify_source_hashes: bool = True,
) -> dict[str, Any]:
    source_root = source_root.expanduser().resolve()
    output_root = output_root.expanduser().resolve()
    if output_root.exists():
        raise FileExistsError(f"output already exists: {output_root}")
    source_hashes = _verify_sources(source_root) if verify_source_hashes else {}
    selected_batches = (TRAIN_BATCH, *PUBLIC_BATCHES, *HIDDEN_BATCHES)
    loaded = {
        batch: _load_batch(_batch_path(source_root, batch))
        for batch in selected_batches
    }

    output_root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_root.name}-", dir=output_root.parent))
    try:
        root = staging / "snapshot"
        workspace = root / "workspace_seed"
        owner = root / "owner_eval"
        (workspace / "public" / "cases").mkdir(parents=True)
        owner.mkdir(parents=True)
        loaded[TRAIN_BATCH].to_csv(
            workspace / "public" / "train.tsv",
            sep="\t",
            index=False,
            float_format="%.7g",
        )
        public_mapping = _write_split(loaded, PUBLIC_BATCHES, owner / "public")
        hidden_mapping = _write_split(loaded, HIDDEN_BATCHES, owner / "hidden")
        for path in sorted((owner / "public" / "cases").glob("*.tsv")):
            shutil.copy2(path, workspace / "public" / "cases" / path.name)

        agent_contract = _task_contract(controller=False)
        controller_contract = _task_contract(controller=True)
        agent_errors = validate_task_contract(agent_contract)
        controller_errors = validate_prior_compiler_task_contract(controller_contract)
        if agent_errors or controller_errors:
            raise ValueError(
                "invalid generated task contracts: "
                f"agent={agent_errors}, controller={controller_errors}"
            )
        (workspace / "program.md").write_text(_program(), encoding="utf-8")
        (workspace / "task_contract.json").write_text(
            json.dumps(agent_contract, indent=2) + "\n", encoding="utf-8"
        )
        prior_contract = root / "prior_task_contract.json"
        prior_contract.write_text(
            json.dumps(controller_contract, indent=2) + "\n", encoding="utf-8"
        )
        (workspace / "method.py").write_text(BASELINE_METHOD, encoding="utf-8")
        (workspace / "validate_public.py").write_text(
            PUBLIC_VALIDATOR, encoding="utf-8"
        )
        scorer = Path(__file__).with_name("multidomain_classification_scorer.py")
        shutil.copy2(scorer, workspace / "score_public.py")
        shutil.copy2(scorer, owner / "scorer.py")
        (owner / "launcher.py").write_text(_owner_launcher(), encoding="utf-8")
        evaluator_sha256 = _named_files_sha256(owner, ("launcher.py", "scorer.py"))
        manifest = {
            "contract_version": "egab.gas_drift_task.v1",
            "task_id": TASK_ID,
            "selection_status": "frozen_before_native_or_treatment",
            "source_dataset": "UCI Gas Sensor Array Drift Dataset",
            "source_dataset_doi": DATASET_DOI,
            "source_archive_url": "https://archive.ics.uci.edu/static/public/224/gas+sensor+array+drift+dataset.zip",
            "source_sha256": source_hashes,
            "training_batch": TRAIN_BATCH,
            "scout_batches": list(SCOUT_BATCHES),
            "reserved_incomplete_class_batches": list(RESERVED_BATCHES),
            "public_case_sources": public_mapping,
            "hidden_case_sources": hidden_mapping,
            "source_batch_ids_visible_to_agent": False,
            "feature_semantics_visible_to_agent": False,
            "evaluation_labels_visible_to_agent": False,
            "split_counts": {
                "training_samples": len(loaded[TRAIN_BATCH]),
                "public_cases": len(PUBLIC_BATCHES),
                "hidden_cases": len(HIDDEN_BATCHES),
            },
            "public_sample_counts": {
                case: len(loaded[batch]) for case, batch in public_mapping.items()
            },
            "hidden_sample_counts": {
                case: len(loaded[batch]) for case, batch in hidden_mapping.items()
            },
            "feature_count": FEATURE_COUNT,
            "class_count": CLASS_COUNT,
            "primary_metric": "domain_macro_balanced_accuracy",
            "secondary_metrics": ["domain_macro_macro_f1", "domain_macro_accuracy"],
            "metric_direction": "increase",
            "rounds": ROUNDS,
            "public_evaluations_per_round": 1,
            "evaluation_timeout_seconds": EVALUATION_TIMEOUT_SECONDS,
            "evaluator_code_sha256": evaluator_sha256,
            "prior_task_contract_sha256": _sha256(prior_contract),
            "workspace_seed_sha256": {
                path.relative_to(workspace).as_posix(): _sha256(path)
                for path in sorted(workspace.rglob("*"))
                if path.is_file()
            },
            "owner_evaluator_sha256": {
                path.relative_to(owner).as_posix(): _sha256(path)
                for path in sorted(owner.rglob("*"))
                if path.is_file()
            },
        }
        (root / "build_manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        root.rename(output_root)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--skip-source-hash-check", action="store_true")
    args = parser.parse_args(argv)
    manifest = build_task(
        args.source_root,
        args.output_root,
        verify_source_hashes=not args.skip_source_hash_check,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
