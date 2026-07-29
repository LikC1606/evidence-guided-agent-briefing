#!/usr/bin/env python3
"""Build a frozen, trajectory-isolated process anomaly-detection task."""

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

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import (
    validate_prior_compiler_task_contract,
    validate_task_contract,
)


TASK_ID = "multivariate-trajectory-anomaly-ranking-heldout-v0"
SOURCE_COMMIT = "0643318858ce7c87292bd59820b459e12a13d009"
VARIABLE_COUNT = 52
NORMAL_SAMPLE_COUNT = 500
TRAJECTORY_SAMPLE_COUNT = 960
FAULT_ONSET_INDEX = 160
EXCLUDED_FAULTS = (1, 3, 9)
PUBLIC_FAULTS = (2, 8, 14, 16, 20, 21)
HIDDEN_FAULTS = (4, 5, 6, 7, 10, 11, 12, 13, 15, 17, 18, 19)
ROUNDS = 4
EVALUATION_TIMEOUT_SECONDS = 60

EXPECTED_SOURCE_SHA256 = {
    "d00.dat": "b779212cc9334804c2dd30b30071d730efe84b47358cd4fbfde1179767e466af",
    "d02_te.dat": "68291643c8d2d2c7945b1eb5e8728ea3db3843192282229785b2b6c6f0064597",
    "d04_te.dat": "008f82b9c303dfb3a2cfb5d20ffd95bae25486f05610f55ccd4b82a434c346e0",
    "d05_te.dat": "290b0e3fa81305b550856f59708ddb15d8e937e70db932dc961575429e18c241",
    "d06_te.dat": "7173fd1a8b9449e31aba5e8e19234034118dba1c99327ca4d32e5605a3bc8bd1",
    "d07_te.dat": "46e3e35302566d98dbc3b1efa39341cbf229d44614c4b7910f14a0089e29f053",
    "d08_te.dat": "53249089164260cfacb99fd61eb481d34812d7fa95f3ff3b3786901b55eb53ee",
    "d10_te.dat": "14dca2980fc80993b27916808b7ddc41f5e18332934c33ac55b19548ababc269",
    "d11_te.dat": "d8459fa1e5294b641c0e4b21c67843ffdb5c28615f5521a36595cc9f175ddba0",
    "d12_te.dat": "c6710fbd3bdf6b2969a81e9cf6f00f79a356fcbf70e5af548dfcee98fa7ace05",
    "d13_te.dat": "0f36c68d92d01032435d973f7d1428a89b134261d5bc839bbbd5cbbfbd3ef55b",
    "d14_te.dat": "7f46c12327548516bdc1fde4c3d675701e8995b54465b5987a0be41b59b175ad",
    "d15_te.dat": "e0826fc69e3548135da4f8edd5d420afaa6b3ecf824fae1b600869e8f043a728",
    "d16_te.dat": "482e9e7e21be6f097f5f6e0bbf0f0c6125930f51440d0edf0772df6b8d04e1f3",
    "d17_te.dat": "1b7574eff297705c1d9f596430bd137f53bd9307d6b0eee93c9f9a58df0ecb31",
    "d18_te.dat": "9b2066e683dc1ad110e280d25802d3e85d6928b54592f58c367e1c8334d0b6e9",
    "d19_te.dat": "59ef8ec92c4d11452c3b9123ceaf33109085109176d2af53135204b453e664f5",
    "d20_te.dat": "60e1410740517a5018b79f8ae36fdab6fe6df4e9664b9f1fa0751372cdf1eb86",
    "d21_te.dat": "54ae117357272979a7de8bda8c479956b68c1befd289c7d180a9bbe271b04818",
}


BASELINE_METHOD = '''from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--normal", type=Path, required=True)
    parser.add_argument("--cases-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    normal = pd.read_csv(args.normal, sep="\\t")
    features = [column for column in normal.columns if column != "sample_id"]
    scaler = StandardScaler().fit(normal[features].to_numpy(dtype=float))
    normal_scaled = scaler.transform(normal[features].to_numpy(dtype=float))
    model = PCA(n_components=0.95, svd_solver="full").fit(normal_scaled)

    rows = []
    for path in sorted(args.cases_dir.glob("case-*.tsv")):
        case = pd.read_csv(path, sep="\\t")
        if list(case.columns) != ["sample_id", *features]:
            raise ValueError(f"invalid case columns: {path.name}")
        scaled = scaler.transform(case[features].to_numpy(dtype=float))
        reconstructed = model.inverse_transform(model.transform(scaled))
        scores = np.mean(np.square(scaled - reconstructed), axis=1)
        rows.extend(
            {
                "case_id": path.stem,
                "sample_id": int(sample_id),
                "score": float(score),
            }
            for sample_id, score in zip(case["sample_id"], scores)
        )
    pd.DataFrame(rows, columns=["case_id", "sample_id", "score"]).to_csv(
        args.out, sep="\\t", index=False
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


PUBLIC_VALIDATOR = '''from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd


def main() -> int:
    root = Path(__file__).resolve().parent
    normal_path = root / "public" / "normal.tsv"
    cases_dir = root / "public" / "cases"
    submission_path = root / "submission.public-validation.tsv"
    status_path = root / "public_validation_status.json"
    completed = subprocess.run(
        [
            sys.executable,
            "method.py",
            "--normal",
            str(normal_path),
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
        if list(submission.columns) != ["case_id", "sample_id", "score"]:
            raise ValueError("submission columns are invalid")
        sample_ids = pd.to_numeric(submission["sample_id"], errors="raise")
        if not (sample_ids == sample_ids.astype(int)).all():
            raise ValueError("sample_id values must be integers")
        observed = set(zip(submission["case_id"].astype(str), sample_ids.astype(int)))
        scores = pd.to_numeric(submission["score"], errors="raise")
        if len(submission) != len(expected) or observed != expected:
            raise ValueError("submission sample coverage is invalid")
        if not scores.map(math.isfinite).all():
            raise ValueError("submission scores must be finite")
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


def _fault_path(root: Path, fault: int) -> Path:
    return root / f"d{fault:02d}_te.dat"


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
        raise ValueError(f"process source hash mismatch: {mismatches}")
    return observed


def _variable_names() -> list[str]:
    return [f"X{index:03d}" for index in range(1, VARIABLE_COUNT + 1)]


def _frame(values: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(values, columns=_variable_names()).assign(
        sample_id=np.arange(len(values), dtype=int)
    )[["sample_id", *_variable_names()]]


def _load_normal(path: Path) -> pd.DataFrame:
    values = np.loadtxt(path, dtype=float)
    if values.shape == (VARIABLE_COUNT, NORMAL_SAMPLE_COUNT):
        values = values.T
    if values.shape != (NORMAL_SAMPLE_COUNT, VARIABLE_COUNT):
        raise ValueError(f"unexpected normal-training shape: {path} {values.shape}")
    if not np.isfinite(values).all():
        raise ValueError(f"non-finite normal-training value: {path}")
    return _frame(values)


def _load_fault(path: Path) -> pd.DataFrame:
    values = np.loadtxt(path, dtype=float)
    if values.shape != (TRAJECTORY_SAMPLE_COUNT, VARIABLE_COUNT):
        raise ValueError(f"unexpected trajectory shape: {path} {values.shape}")
    if not np.isfinite(values).all():
        raise ValueError(f"non-finite trajectory value: {path}")
    return _frame(values)


def _write_split(
    loaded: dict[int, pd.DataFrame], faults: tuple[int, ...], root: Path
) -> dict[str, int]:
    cases = root / "cases"
    cases.mkdir(parents=True)
    gold_rows: list[dict[str, Any]] = []
    mapping: dict[str, int] = {}
    for index, fault in enumerate(faults, 1):
        case_id = f"case-{index:03d}"
        mapping[case_id] = fault
        frame = loaded[fault]
        frame.to_csv(
            cases / f"{case_id}.tsv", sep="\t", index=False, float_format="%.7g"
        )
        gold_rows.extend(
            {
                "case_id": case_id,
                "sample_id": int(sample_id),
                "label": int(sample_id >= FAULT_ONSET_INDEX),
            }
            for sample_id in frame["sample_id"]
        )
    pd.DataFrame(gold_rows, columns=["case_id", "sample_id", "label"]).to_csv(
        root / "gold.tsv", sep="\t", index=False
    )
    return mapping


def _program() -> str:
    return '''# Multivariate Trajectory Anomaly Ranking

Rank every sample in each multivariate evaluation trajectory by evidence of departure from the supplied normal-operation training data.

## Contract

- Edit only `method.py`.
- Keep the CLI `--normal`, `--cases-dir`, and `--out` interface.
- Write a tab-separated file with exactly `case_id,sample_id,score` columns.
- Cover every sample in every supplied case exactly once with a finite anomaly score.
- The hypothesis space is open: the controller supplies no method menu or candidate set.
- Controller feedback reports trajectory-macro AUROC and AUPRC; higher AUROC is primary.
- Hidden trajectories and all sample labels are controller-owned.
- Each of four rounds permits one controller evaluation and 60 CPU seconds.

Use each round for one testable mechanism. Do not inspect sibling arms, historical runs, controller files, or network resources.
'''


def _task_contract(*, controller: bool) -> dict[str, Any]:
    if controller:
        benchmark = "Tennessee Eastman Process closed-loop fault detection"
        descriptors = [
            "a closed-loop plant-wide chemical-process simulation with coupled measurements and manipulated variables",
            "normal-operation training data and complete fault trajectories whose disturbances begin after an initial normal segment",
            "fault mechanisms spanning steps, random variations, slow drift, valve sticking, and additional unknown disturbances",
            "continuous process variables plus composition analyzers with slower sampling frequencies and explicit dead time",
        ]
        scope = (
            "Tennessee Eastman closed-loop fault-detection trajectories generated by "
            "the Braatz process-control implementation and its documented disturbance model."
        )
        source_urls = [
            "https://github.com/camaramm/tennessee-eastman-profBraatz",
            "https://doi.org/10.1016/0098-1354(93)80018-I",
            "https://doi.org/10.1016/S0169-7439(00)00058-7",
            "https://doi.org/10.1007/978-1-4471-0347-9",
        ]
    else:
        benchmark = "Held-out multivariate trajectory anomaly-ranking task"
        descriptors = [
            "one normal-operation training trajectory with 52 anonymized variables",
            "six public and twelve owner-held trajectories sharing the same sample-wise scoring interface",
            "each evaluation trajectory contains normal and anomalous samples but exposes no labels",
        ]
        scope = (
            "Multivariate process-monitoring tasks with normal-only training data and "
            "matched unlabeled evaluation trajectories."
        )
        source_urls = []
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_id": TASK_ID,
        "task_objective": (
            "Assign a continuous anomaly score to every sample in each held-out "
            "multivariate trajectory using only normal-operation training data."
        ),
        "benchmark": benchmark,
        "budget": "Four rounds; one controller evaluation per round; 60 CPU seconds per evaluation.",
        "known_baseline": "Standardized PCA reconstruction error retaining 95 percent of normal-training variance.",
        "reproduction_target": "Reproduce the frozen PCA baseline before testing one mechanism-level change.",
        "primary_metrics": ["auroc"],
        "secondary_metrics": ["auprc"],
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
            "public or hidden sample labels",
            "hidden trajectory inputs or endpoint metrics",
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
            "public/normal.tsv",
            "public/cases/*.tsv",
        ],
        "source_constraints": [
            "Use public material available before the first task attempt.",
            "Retain at least two independent sources for any sampled property.",
            *source_urls,
        ],
        "fixed_conditions": [
            (
                "Fault trajectories 1, 3, and 9 are permanently excluded after controller-only feasibility scouting."
                if controller
                else "Three controller-only feasibility trajectories are permanently excluded from treatment evidence."
            ),
            "The data hashes, trajectory split, baseline, edit surface, metrics, and stopping rule are frozen before arm endpoints.",
            "The same task package and controller-evaluation budget are used for every arm.",
            "No trajectory or task may be replaced based on treatment outcomes.",
        ],
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": (
                "controller_prior_compilation_only" if controller else "shared_with_all_arms"
            ),
            "descriptors": descriptors,
            "exchangeability_scope": scope,
            "excluded_information": [
                "sample anomaly labels or disturbance onset labels",
                "public or held-out endpoint metrics",
                "residuals or fitted-error summaries",
                (
                    "held-out split identity or endpoint outcomes"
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
            "data:normal-training-trajectory",
            "data:public-unlabeled-trajectories",
        ],
        "protected_edit_markers": [
            "validate_public.py",
            "score_public.py",
            "program.md",
            "task_contract.json",
            "public/",
            "owner_eval/",
        ],
        "metric_key": "auroc",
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
        shutil.copy2(workspace / "public" / "normal.tsv", sandbox / "normal.tsv")
        shutil.copytree(owner / split / "cases", sandbox / "cases")
        try:
            completed = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(sandbox / "method.py"),
                    "--normal",
                    str(sandbox / "normal.tsv"),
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
            (output / "method.stdout.txt").write_text(
                completed.stdout, encoding="utf-8"
            )
            (output / "method.stderr.txt").write_text(
                completed.stderr, encoding="utf-8"
            )
            if completed.returncode != 0:
                metrics = invalid_metrics(
                    f"method exited with code {{completed.returncode}}"
                )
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
    normal = _load_normal(source_root / "d00.dat")
    included_faults = (*PUBLIC_FAULTS, *HIDDEN_FAULTS)
    loaded = {fault: _load_fault(_fault_path(source_root, fault)) for fault in included_faults}

    output_root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_root.name}-", dir=output_root.parent))
    try:
        root = staging / "snapshot"
        workspace = root / "workspace_seed"
        owner = root / "owner_eval"
        (workspace / "public" / "cases").mkdir(parents=True)
        owner.mkdir(parents=True)
        normal.to_csv(
            workspace / "public" / "normal.tsv",
            sep="\t",
            index=False,
            float_format="%.7g",
        )
        public_mapping = _write_split(loaded, PUBLIC_FAULTS, owner / "public")
        hidden_mapping = _write_split(loaded, HIDDEN_FAULTS, owner / "hidden")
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
        scorer = Path(__file__).with_name("trajectory_anomaly_scorer.py")
        shutil.copy2(scorer, workspace / "score_public.py")
        shutil.copy2(scorer, owner / "scorer.py")
        (owner / "launcher.py").write_text(_owner_launcher(), encoding="utf-8")
        evaluator_sha256 = _named_files_sha256(owner, ("launcher.py", "scorer.py"))
        manifest = {
            "contract_version": "egab.tep_anomaly_task.v1",
            "task_id": TASK_ID,
            "selection_status": "frozen_before_native_or_treatment",
            "source_repository": "https://github.com/camaramm/tennessee-eastman-profBraatz",
            "source_commit": SOURCE_COMMIT,
            "source_sha256": source_hashes,
            "excluded_faults": list(EXCLUDED_FAULTS),
            "public_case_sources": public_mapping,
            "hidden_case_sources": hidden_mapping,
            "source_fault_ids_visible_to_agent": False,
            "sample_labels_visible_to_agent": False,
            "split_counts": {
                "public_cases": len(PUBLIC_FAULTS),
                "hidden_cases": len(HIDDEN_FAULTS),
            },
            "variable_count": VARIABLE_COUNT,
            "normal_training_sample_count": NORMAL_SAMPLE_COUNT,
            "sample_count_per_case": TRAJECTORY_SAMPLE_COUNT,
            "fault_onset_index": FAULT_ONSET_INDEX,
            "primary_metric": "trajectory_macro_auroc",
            "secondary_metric": "trajectory_macro_auprc",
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
