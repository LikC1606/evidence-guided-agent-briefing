#!/usr/bin/env python3
"""Build a frozen, label-isolated DREAM4 multifactorial network task."""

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


TASK_ID = "directed-network-ranking-heldout-v0"
DREAM4_COMMIT = "d901bd60f4c621ad2df0244931c60a9f3780fed8"
DREAMTOOLS_COMMIT = "250bf595f64a7508d3e98f31e5d28acf65e0f6e6"
NODE_COUNT = 100
SAMPLE_COUNT = 100
EXCLUDED_NETWORK = 1
PUBLIC_NETWORK = 2
HIDDEN_NETWORKS = (3, 4, 5)
ROUNDS = 4
EVALUATION_TIMEOUT_SECONDS = 60

EXPECTED_SOURCE_SHA256 = {
    "expression_1": "23703270cb04f338111677e9b528f88f6529a087a33b14b55011e777bcef39de",
    "gold_1": "727876e2834bc95f72ead1de7d3784b885178097fa1d09b5c5c0eb259632f1d7",
    "expression_2": "02ca49e489adad743e95df31c60798fc91b6f8077bb245aff98c0efd5f2c3591",
    "gold_2": "bfb44c2248f5de8b88efd6a1b2fa4c35e9f336d2e485232985412518679f0802",
    "expression_3": "e1318dc99453b8dac8466f1c9cbb92a5e65dfc95de7f877c9bcabb3497419fe8",
    "gold_3": "0a725606bab0d2b4b9f5cfa5012a7d55f83eee16016d299ae63a24cdc199a12f",
    "expression_4": "629a0ee7c5e519ada4b6954123aa090ec418a4681462f346503a4b0345660a7d",
    "gold_4": "36ba5de0bb50b1f482e8e255a57ad2daa0396ebdb731b68a1ffe58b081ef3a24",
    "expression_5": "5f350c9156f02a6982d37aa8efb853d1e8ec44af92a9956349ef2517f0018c7a",
    "gold_5": "7788bce6c64a25b1097616f7fed8475dc7942e88ad12ed12f3e9d5f46a8d4b74",
}


BASELINE_METHOD = '''from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def infer_scores(expression: pd.DataFrame) -> np.ndarray:
    values = expression.to_numpy(dtype=float)
    scores = np.abs(np.corrcoef(values, rowvar=False))
    scores = np.nan_to_num(scores, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(scores, 0.0)
    return scores


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expression", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    expression = pd.read_csv(args.expression, sep="\\t")
    scores = infer_scores(expression)
    nodes = list(expression.columns)
    rows = [
        {"source": source, "target": target, "score": float(scores[i, j])}
        for i, source in enumerate(nodes)
        for j, target in enumerate(nodes)
        if i != j
    ]
    pd.DataFrame(rows, columns=["source", "target", "score"]).to_csv(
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
    expression_path = root / "public" / "expression.tsv"
    submission_path = root / "submission.public-validation.tsv"
    status_path = root / "public_validation_status.json"
    completed = subprocess.run(
        [
            sys.executable,
            "method.py",
            "--expression",
            str(expression_path),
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
        nodes = list(pd.read_csv(expression_path, sep="\\t", nrows=0).columns)
        submission = pd.read_csv(submission_path, sep="\\t")
        if list(submission.columns) != ["source", "target", "score"]:
            raise ValueError("submission columns are invalid")
        expected = {(source, target) for source in nodes for target in nodes if source != target}
        observed = set(zip(submission["source"].astype(str), submission["target"].astype(str)))
        scores = pd.to_numeric(submission["score"], errors="raise")
        if len(submission) != len(expected) or observed != expected:
            raise ValueError("submission edge coverage is invalid")
        if not scores.map(math.isfinite).all():
            raise ValueError("submission scores must be finite")
        status = {"status": "format_ok", "edge_count": len(submission), "metric_revealed": False}
    except Exception as exc:
        status = {"status": "invalid_submission", "reason": str(exc), "metric_revealed": False}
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


def _expression_path(root: Path, network: int) -> Path:
    return (
        root
        / f"insilico_size100_{network}_multifactorial"
        / "multifactorial.tsv"
    )


def _gold_path(root: Path, network: int) -> Path:
    return root / f"DREAM4_GoldStandard_InSilico_Size100_multifactorial_{network}.tsv"


def _verify_sources(expression_root: Path, gold_root: Path) -> dict[str, str]:
    observed: dict[str, str] = {}
    for network in range(1, 6):
        observed[f"expression_{network}"] = _sha256(
            _expression_path(expression_root, network)
        )
        observed[f"gold_{network}"] = _sha256(_gold_path(gold_root, network))
    mismatches = {
        key: {"expected": expected, "observed": observed.get(key)}
        for key, expected in EXPECTED_SOURCE_SHA256.items()
        if observed.get(key) != expected
    }
    if mismatches:
        raise ValueError(f"DREAM4 source hash mismatch: {mismatches}")
    return observed


def _node_names() -> list[str]:
    return [f"X{index:03d}" for index in range(1, NODE_COUNT + 1)]


def _load_expression(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, sep="\t")
    expected_columns = [f"G{index}" for index in range(1, NODE_COUNT + 1)]
    if list(frame.columns) != expected_columns:
        raise ValueError(f"unexpected DREAM4 expression columns: {path}")
    if frame.shape != (SAMPLE_COUNT, NODE_COUNT):
        raise ValueError(f"unexpected DREAM4 expression shape: {path}")
    values = frame.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"non-finite DREAM4 expression value: {path}")
    frame.columns = _node_names()
    return frame


def _load_gold(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, sep="\t", header=None, names=["source", "target", "label"])
    expected_nodes = {f"G{index}" for index in range(1, NODE_COUNT + 1)}
    if len(frame) != NODE_COUNT * (NODE_COUNT - 1):
        raise ValueError(f"unexpected DREAM4 gold edge count: {path}")
    if set(frame["source"]) != expected_nodes or set(frame["target"]) != expected_nodes:
        raise ValueError(f"unexpected DREAM4 gold nodes: {path}")
    pairs = set(zip(frame["source"], frame["target"]))
    if len(pairs) != len(frame) or any(source == target for source, target in pairs):
        raise ValueError(f"invalid DREAM4 directed edge set: {path}")
    labels = pd.to_numeric(frame["label"], errors="raise")
    if not labels.isin([0, 1]).all() or labels.nunique() != 2:
        raise ValueError(f"invalid DREAM4 gold labels: {path}")
    mapping = {f"G{index}": f"X{index:03d}" for index in range(1, NODE_COUNT + 1)}
    frame["source"] = frame["source"].map(mapping)
    frame["target"] = frame["target"].map(mapping)
    frame["label"] = labels.astype(int)
    return frame


def _write_case(expression: pd.DataFrame, gold: pd.DataFrame, root: Path) -> None:
    root.mkdir(parents=True)
    expression.to_csv(root / "expression.tsv", sep="\t", index=False, float_format="%.7f")
    gold.to_csv(root / "gold.tsv", sep="\t", index=False)


def _program() -> str:
    return '''# Directed Interaction Ranking

Infer a directed, unsigned interaction ranking among 100 measured variables from 100 independently perturbed steady-state observations.

## Contract

- Edit only `method.py`.
- Keep the CLI `--expression` and `--out` interface.
- Write a tab-separated file with exactly `source,target,score` columns.
- Cover every directed non-self pair exactly once with a finite confidence score.
- The hypothesis space is open: the controller supplies no method menu or candidate set.
- Controller feedback reports AUPRC and AUROC; higher AUPRC is primary.
- Hidden cases and all gold interaction labels are controller-owned.
- Each of four rounds permits one controller evaluation and 60 CPU seconds per case.

Use each round for one testable mechanism. Do not inspect sibling arms, historical runs, controller files, or network resources.
'''


def _task_contract(*, controller: bool) -> dict[str, Any]:
    if controller:
        benchmark = "DREAM4 InSilico Size100 Multifactorial gene-regulatory network challenge"
        descriptors = [
            "five 100-node GeneNetWeaver networks extracted from E. coli and yeast transcriptional regulatory networks",
            "steady-state noisy mRNA measurements under simultaneous random basal-activation perturbations",
            "directed unsigned topologies generated by detailed kinetic regulation with independent and synergistic effects",
            "cycle-enriched networks without self-interactions, hidden protein states, stochastic dynamics, and mixed normal-lognormal measurement noise",
        ]
        scope = (
            "DREAM4 Size100 Multifactorial networks generated by GeneNetWeaver from "
            "biological transcriptional subnetworks under the documented kinetic and noise model."
        )
        source_urls = [
            "https://github.com/bioc/DREAM4",
            "https://github.com/dreamtools/dreamtools/tree/master/dreamtools/dream4/D4C2",
            "https://github.com/tschaffter/genenetweaver",
            "https://doi.org/10.1093/bioinformatics/btr373",
            "https://doi.org/10.1038/nmeth.2016",
        ]
    else:
        benchmark = "Held-out multivariate directed-interaction ranking task"
        descriptors = [
            "100 measured variables observed in 100 independently perturbed steady-state samples",
            "rank all directed unsigned interactions while excluding self-interactions",
            "one public case and three owner-held cases share the same data interface",
        ]
        scope = (
            "Multivariate steady-state interaction-ranking tasks with matched measured "
            "variables, perturbation profiles, and directed hidden graphs."
        )
        source_urls = []
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_id": TASK_ID,
        "task_objective": (
            "Infer a ranked directed interaction graph from independently perturbed "
            "steady-state multivariate observations."
        ),
        "benchmark": benchmark,
        "budget": "Four rounds; one controller evaluation per round; 60 CPU seconds per case.",
        "known_baseline": "Absolute Pearson association assigned symmetrically to directed pairs.",
        "reproduction_target": "Reproduce the frozen association baseline before testing one mechanism-level change.",
        "primary_metrics": ["auprc"],
        "secondary_metrics": ["auroc"],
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
            "public or hidden gold interaction labels",
            "hidden case inputs or endpoint metrics",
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
            "public/expression.tsv",
        ],
        "source_constraints": [
            "Use public material available before the first task attempt.",
            "Retain at least two independent sources for any sampled property.",
            *source_urls,
        ],
        "fixed_conditions": [
            (
                "Network 1 is permanently excluded after controller-only feasibility scouting."
                if controller
                else "One controller-only feasibility case is permanently excluded from treatment evidence."
            ),
            "The data hashes, split, baseline, edit surface, metric, and stopping rule are frozen before arm endpoints.",
            "The same task package and controller-evaluation budget are used for every arm.",
            "No task may be replaced based on treatment outcomes.",
        ],
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": (
                "controller_prior_compilation_only" if controller else "shared_with_all_arms"
            ),
            "descriptors": descriptors,
            "exchangeability_scope": scope,
            "excluded_information": [
                "gold interaction labels or target edges",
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
            "data:public-expression-matrix",
        ],
        "protected_edit_markers": [
            "validate_public.py",
            "score_public.py",
            "program.md",
            "task_contract.json",
            "public/",
            "owner_eval/",
        ],
        "metric_key": "auprc",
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
    return {{key: value for key, value in os.environ.items() if not blocked.search(key)}}


def _evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in ("launcher.py", "scorer.py"):
        digest.update(name.encode("utf-8"))
        digest.update(b"\\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\\0")
    return digest.hexdigest()


def _cases(owner: Path, phase: str) -> list[tuple[str, Path]]:
    if phase == "smoke":
        return [("public-001", owner / "public")]
    return [
        (f"hidden-{{index:03d}}", path)
        for index, path in enumerate(sorted((owner / "hidden").iterdir()), 1)
        if path.is_dir()
    ]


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
    output = args.output_dir.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for case_id, case_root in _cases(owner, args.phase):
        submission = output / f"{{case_id}}.tsv"
        with tempfile.TemporaryDirectory(dir=output) as temporary:
            sandbox = Path(temporary)
            method = sandbox / "method.py"
            expression = sandbox / "expression.tsv"
            shutil.copy2(args.workspace / "method.py", method)
            shutil.copy2(case_root / "expression.tsv", expression)
            try:
                completed = subprocess.run(
                    [
                        sys.executable,
                        str(method),
                        "--expression",
                        str(expression),
                        "--out",
                        str(submission),
                    ],
                    cwd=sandbox,
                    check=False,
                    timeout=TIMEOUT_SECONDS,
                    env=_sanitized_environment(),
                )
                if completed.returncode != 0:
                    metrics = invalid_metrics(f"method exited with code {{completed.returncode}}")
                else:
                    metrics = score_submission(case_root / "gold.tsv", submission)
            except Exception as exc:
                metrics = invalid_metrics(f"{{type(exc).__name__}}: {{exc}}")
        rows.append({{"case_id": case_id, **metrics}})
    valid = [row for row in rows if row.get("status") == "ok"]
    if len(valid) == len(rows) and rows:
        metrics = {{
            "status": "ok",
            "auprc": sum(float(row["auprc"]) for row in valid) / len(valid),
            "auroc": sum(float(row["auroc"]) for row in valid) / len(valid),
            "case_count": len(rows),
            "valid_case_count": len(valid),
            "invalid_case_count": 0,
            "per_case": rows,
        }}
    else:
        metrics = {{
            **invalid_metrics("one or more owner cases failed"),
            "case_count": len(rows),
            "valid_case_count": len(valid),
            "invalid_case_count": len(rows) - len(valid),
            "per_case": rows,
        }}
    metrics.update(
        {{
            "task_id": TASK_ID,
            "split": "public" if args.phase == "smoke" else "hidden",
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
    expression_root: Path,
    gold_root: Path,
    output_root: Path,
    *,
    verify_source_hashes: bool = True,
) -> dict[str, Any]:
    expression_root = expression_root.expanduser().resolve()
    gold_root = gold_root.expanduser().resolve()
    output_root = output_root.expanduser().resolve()
    if output_root.exists():
        raise FileExistsError(f"output already exists: {output_root}")
    source_hashes = (
        _verify_sources(expression_root, gold_root) if verify_source_hashes else {}
    )
    loaded = {
        network: (
            _load_expression(_expression_path(expression_root, network)),
            _load_gold(_gold_path(gold_root, network)),
        )
        for network in range(1, 6)
    }
    output_root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_root.name}-", dir=output_root.parent))
    try:
        root = staging / "snapshot"
        workspace = root / "workspace_seed"
        owner = root / "owner_eval"
        (workspace / "public").mkdir(parents=True)
        (owner / "hidden").mkdir(parents=True)
        public_expression, public_gold = loaded[PUBLIC_NETWORK]
        public_expression.to_csv(
            workspace / "public" / "expression.tsv",
            sep="\t",
            index=False,
            float_format="%.7f",
        )
        _write_case(public_expression, public_gold, owner / "public")
        for case_index, network in enumerate(HIDDEN_NETWORKS, 1):
            _write_case(*loaded[network], owner / "hidden" / f"case-{case_index:03d}")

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
        scorer = Path(__file__).with_name("directed_network_scorer.py")
        shutil.copy2(scorer, workspace / "score_public.py")
        shutil.copy2(scorer, owner / "scorer.py")
        (owner / "launcher.py").write_text(_owner_launcher(), encoding="utf-8")
        evaluator_sha256 = _named_files_sha256(owner, ("launcher.py", "scorer.py"))
        manifest = {
            "contract_version": "egab.dream4_multifactorial_task.v1",
            "task_id": TASK_ID,
            "selection_status": "frozen_before_native_or_treatment",
            "source_commits": {
                "bioc_dream4": DREAM4_COMMIT,
                "dreamtools": DREAMTOOLS_COMMIT,
            },
            "source_sha256": source_hashes,
            "excluded_network": EXCLUDED_NETWORK,
            "public_network": PUBLIC_NETWORK,
            "hidden_networks": list(HIDDEN_NETWORKS),
            "agent_network_ids_visible": False,
            "gold_labels_visible_to_agent": False,
            "split_counts": {"public_cases": 1, "hidden_cases": len(HIDDEN_NETWORKS)},
            "node_count": NODE_COUNT,
            "sample_count_per_case": SAMPLE_COUNT,
            "primary_metric": "auprc",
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
    parser.add_argument("--expression-root", type=Path, required=True)
    parser.add_argument("--gold-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--skip-source-hash-check", action="store_true")
    args = parser.parse_args(argv)
    manifest = build_task(
        args.expression_root,
        args.gold_root,
        args.output_root,
        verify_source_hashes=not args.skip_source_hash_check,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
