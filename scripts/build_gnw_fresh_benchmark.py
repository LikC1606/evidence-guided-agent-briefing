#!/usr/bin/env python3
"""Generate the frozen public fresh GeneNetWeaver benchmark cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_dream4_multifactorial_benchmark import (
    BASELINE_METHOD,
    PUBLIC_VALIDATOR,
)
from scripts.directed_network_scorer import score_submission
from scripts.gnw_fresh_owner_launcher import evaluator_sha256


TASK_ID = "anon-directed-network-gnw-fresh-v1"
PROTOCOL_CONTRACT = "egab.gnw_fresh_fixed_prior_protocol.v1"
NODE_COUNT = 100
SAMPLE_COUNT = 100
PUBLIC_CASES = ("case-001", "case-002")
SOURCE_FILENAMES = {
    "ecoli": "ecoli_transcriptional_network_regulonDB_6_7.tsv",
    "yeast": "yeast_transcriptional_network_Balaji2006.tsv",
}


PROGRAM = """# Directed Interaction Ranking

Infer a directed, unsigned interaction ranking among 100 measured variables from 100 independently perturbed steady-state observations.

## Contract

- Edit only `method.py`.
- Keep the CLI `--expression` and `--out` interface.
- Write a tab-separated file with exactly `source,target,score` columns.
- Cover every directed non-self pair exactly once with a finite confidence score.
- The hypothesis space is open: the controller supplies no method menu or candidate set.
- Controller feedback reports AUPRC and AUROC; higher AUPRC is primary.
- Gold interaction labels and the benchmark identity are controller-owned.
- Each round permits one controller evaluation and 60 CPU seconds.

Use one falsifiable mechanism per round. Do not inspect sibling arms, historical runs, controller files, or network resources.
"""


SETTINGS_KEYS = (
    "ssKnockouts",
    "ssKnockdowns",
    "ssMultifactorial",
    "ssDREAM4TimeSeries",
    "ssDualKnockouts",
    "tsKnockouts",
    "tsKnockdowns",
    "tsMultifactorial",
    "tsDREAM4TimeSeries",
    "tsDualKnockouts",
    "simulateODE",
    "simulateSDE",
    "addNormalNoise",
    "addLognormalNoise",
    "addMicroarrayNoise",
    "normalizeAfterAddingNoise",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _load_protocol(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("contract_version") != PROTOCOL_CONTRACT:
        raise ValueError("unexpected GNW protocol contract")
    if payload.get("status") != "scientific_protocol_frozen_before_formal_target_generation":
        raise ValueError("GNW protocol is not frozen")
    return payload


def _case_contract(protocol: dict[str, Any], case_id: str) -> dict[str, Any]:
    rows = [row for row in protocol["formal_cases"] if row["case_id"] == case_id]
    if len(rows) != 1:
        raise ValueError(f"unknown GNW case: {case_id}")
    if case_id not in PUBLIC_CASES:
        raise ValueError(f"hidden GNW case is locked: {case_id}")
    return rows[0]


def render_settings(
    template: str, *, random_seed: int, overrides: dict[str, int]
) -> str:
    expected = {"randomSeed", *SETTINGS_KEYS}
    if set(overrides) != set(SETTINGS_KEYS):
        missing = sorted(set(SETTINGS_KEYS) - set(overrides))
        extra = sorted(set(overrides) - set(SETTINGS_KEYS))
        raise ValueError(f"settings override mismatch: missing={missing}, extra={extra}")
    values = {"randomSeed": random_seed, **overrides}
    rendered = template
    for key in expected:
        pattern = re.compile(rf"(?m)^(\s*{re.escape(key)}\s*=\s*)[^\r\n]*$")
        rendered, count = pattern.subn(rf"\g<1>{int(values[key])}", rendered)
        if count != 1:
            raise ValueError(f"expected one settings key {key}, found {count}")
    return rendered


def _verify_assets(
    protocol: dict[str, Any], *, gnw_root: Path, java: Path
) -> dict[str, Path]:
    generator = protocol["generator"]
    jar = gnw_root / "gnw-3.1b.jar"
    settings = gnw_root / "src" / "ch" / "epfl" / "lis" / "gnw" / "rsc" / "settings.txt"
    sources = gnw_root / "src" / "ch" / "epfl" / "lis" / "networks"
    paths = {
        "jar": jar,
        "settings": settings,
        "ecoli": sources / SOURCE_FILENAMES["ecoli"],
        "yeast": sources / SOURCE_FILENAMES["yeast"],
        "java": java,
    }
    for name, path in paths.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing GNW {name}: {path}")
    expected = {
        "jar": generator["jar_sha256"],
        "settings": generator["settings_template_sha256"],
        "ecoli": generator["ecoli_source_sha256"],
        "yeast": generator["yeast_source_sha256"],
    }
    for name, digest in expected.items():
        observed = _sha256(paths[name])
        if observed != digest:
            raise ValueError(f"GNW {name} hash mismatch: {observed}")
    return paths


def _run(command: list[str], *, cwd: Path, log_root: Path, stage: str) -> None:
    completed = subprocess.run(
        command,
        cwd=cwd,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    (log_root / f"{stage}.command.json").write_text(
        json.dumps(command, indent=2) + "\n", encoding="utf-8"
    )
    (log_root / f"{stage}.stdout.log").write_text(
        completed.stdout, encoding="utf-8"
    )
    (log_root / f"{stage}.stderr.log").write_text(
        completed.stderr, encoding="utf-8"
    )
    if completed.returncode != 0:
        raise RuntimeError(f"GNW {stage} exited with code {completed.returncode}")


def _single_path(root: Path, pattern: str) -> Path:
    paths = sorted(root.glob(pattern))
    if len(paths) != 1:
        raise ValueError(f"expected one {pattern} under {root}, found {len(paths)}")
    return paths[0]


def _noisy_mrna_multifactorial_path(root: Path) -> Path:
    paths = [
        path
        for path in sorted(root.glob("*_multifactorial.tsv"))
        if "_nonoise_" not in path.name
        and "_noexpnoise_" not in path.name
        and "_proteins_" not in path.name
    ]
    if len(paths) != 1:
        raise ValueError(
            f"expected one noisy mRNA multifactorial output under {root}, "
            f"found {len(paths)}"
        )
    return paths[0]


def _load_generated_case(simulate: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    expression_path = _noisy_mrna_multifactorial_path(simulate)
    gold_path = _single_path(simulate, "*_goldstandard.tsv")
    expression = pd.read_csv(expression_path, sep="\t")
    if expression.shape != (SAMPLE_COUNT, NODE_COUNT):
        raise ValueError(f"unexpected GNW expression shape: {expression.shape}")
    if expression.columns.duplicated().any() or not np.isfinite(
        expression.to_numpy(dtype=float)
    ).all():
        raise ValueError("invalid GNW expression matrix")
    original_nodes = [str(value) for value in expression.columns]
    anonymous_nodes = [f"X{index:03d}" for index in range(1, NODE_COUNT + 1)]
    mapping = dict(zip(original_nodes, anonymous_nodes, strict=True))

    raw = pd.read_csv(
        gold_path, sep="\t", header=None, names=["source", "target", "label"]
    )
    raw["source"] = raw["source"].astype(str)
    raw["target"] = raw["target"].astype(str)
    raw["label"] = pd.to_numeric(raw["label"], errors="raise").astype(int)
    if not raw["label"].isin([-1, 0, 1]).all():
        raise ValueError("GNW gold labels are invalid")
    if not set(raw["source"]).issubset(mapping) or not set(raw["target"]).issubset(mapping):
        raise ValueError("GNW expression and gold nodes disagree")
    if raw[["source", "target"]].duplicated().any():
        raise ValueError("GNW gold contains duplicate edges")
    positive = {
        (source, target)
        for source, target, label in raw.itertuples(index=False, name=None)
        if int(label) != 0 and source != target
    }
    complete = pd.DataFrame(
        [
            {
                "source": mapping[source],
                "target": mapping[target],
                "label": int((source, target) in positive),
            }
            for source in original_nodes
            for target in original_nodes
            if source != target
        ],
        columns=["source", "target", "label"],
    )
    expression.columns = anonymous_nodes
    if len(complete) != NODE_COUNT * (NODE_COUNT - 1) or complete["label"].nunique() != 2:
        raise ValueError("GNW complete gold contract failed")
    return expression, complete, mapping


def _baseline_submission(expression: pd.DataFrame) -> pd.DataFrame:
    scores = np.abs(np.corrcoef(expression.to_numpy(dtype=float), rowvar=False))
    scores = np.nan_to_num(scores, nan=0.0, posinf=0.0, neginf=0.0)
    nodes = list(expression.columns)
    return pd.DataFrame(
        [
            {"source": source, "target": target, "score": float(scores[i, j])}
            for i, source in enumerate(nodes)
            for j, target in enumerate(nodes)
            if i != j
        ],
        columns=["source", "target", "score"],
    )


def _source_regulator_count(source: Path, selected_nodes: set[str]) -> int:
    edges = pd.read_csv(source, sep="\t", header=None, usecols=[0, 1])
    regulators = set(edges.iloc[:, 0].astype(str))
    return len(selected_nodes & regulators)


def _generate_case(
    *, case: dict[str, Any], protocol: dict[str, Any], assets: dict[str, Path], root: Path
) -> dict[str, Any]:
    case_id = str(case["case_id"])
    case_root = root / "raw" / case_id
    extract = case_root / "extract"
    simulate = case_root / "simulate"
    extract.mkdir(parents=True)
    simulate.mkdir(parents=True)
    settings_path = case_root / "settings.txt"
    settings_text = render_settings(
        assets["settings"].read_text(encoding="utf-8"),
        random_seed=int(case["random_seed"]),
        overrides={
            key: int(value)
            for key, value in protocol["generator"]["settings_overrides"].items()
        },
    )
    settings_path.write_text(settings_text, encoding="utf-8")
    java = str(assets["java"])
    jar = str(assets["jar"])
    source = str(assets[str(case["source_network"])])
    extract_command = [
        java,
        "-jar",
        jar,
        "--extract",
        "-c",
        str(settings_path),
        "--input-net",
        source,
        "--input-net-format=0",
        "--network-name",
        case_id,
        "--random-seed",
        "--rat-selection=10",
        "--subnet-size=100",
        "--num-subnets=1",
        "--min-num-regulators=20",
        "--output-net-format=4",
        "--output-path",
        str(extract),
    ]
    _run(extract_command, cwd=extract, log_root=case_root, stage="extract")
    model = _single_path(extract, "*.xml")
    simulate_command = [
        java,
        "-jar",
        jar,
        "--simulate",
        "-c",
        str(settings_path),
        "--input-net",
        str(model),
        "--input-net-format=4",
        "--output-path",
        str(simulate),
    ]
    _run(simulate_command, cwd=simulate, log_root=case_root, stage="simulate")
    expression, gold, mapping = _load_generated_case(simulate)
    internal_regulators = int(gold.loc[gold["label"] == 1, "source"].nunique())
    source_regulators = _source_regulator_count(Path(source), set(mapping))
    if source_regulators < 20:
        raise ValueError(
            f"{case_id} has only {source_regulators} source-network regulators"
        )
    return {
        "case_id": case_id,
        "role": case["role"],
        "source_network": case["source_network"],
        "random_seed": int(case["random_seed"]),
        "settings_sha256": _sha256(settings_path),
        "model_sha256": _sha256(model),
        "expression": expression,
        "gold": gold,
        "mapping": mapping,
        "positive_edge_count": int(gold["label"].sum()),
        "source_regulator_count": source_regulators,
        "internal_edge_regulator_count": internal_regulators,
        "raw_sha256": _tree_sha256(case_root),
    }


def _task_contract() -> dict[str, Any]:
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_id": TASK_ID,
        "task_objective": "Infer a ranked directed interaction graph from independently perturbed steady-state multivariate observations.",
        "benchmark": "Anonymous held-out directed-interaction ranking task",
        "budget": "Three rounds; one controller evaluation per round; 60 CPU seconds per case.",
        "known_baseline": "Absolute Pearson association assigned symmetrically to directed pairs.",
        "reproduction_target": "Reproduce the frozen association baseline before testing one mechanism-level change.",
        "primary_metrics": ["auprc"],
        "secondary_metrics": ["auroc"],
        "metric_key": "auprc",
        "metric_direction": "increase",
        "allowed_edits": ["method.py"],
        "allowed_edit_surface": ["method.py"],
        "forbidden_edits": [
            "validate_public.py",
            "program.md",
            "task_contract.json",
            "public data",
            "owner evaluator",
        ],
        "forbidden_inputs": [
            "gold interaction labels",
            "benchmark identity or source network",
            "sibling-arm outputs",
            "historical EGAB trajectories",
        ],
        "proposal_space": "open_python_directed_network_inference",
        "candidate_timeout_seconds": 60,
        "round_budget": 3,
        "public_validation_entrypoint": "validate_public.py",
        "agent_context_files": [],
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": "shared_with_all_arms",
            "descriptors": [
                "100 anonymous measured variables",
                "100 independently perturbed steady-state samples",
                "complete directed unsigned non-self interaction ranking",
            ],
            "exchangeability_scope": "Anonymous steady-state directed-interaction tasks with the same input and output contract.",
            "excluded_information": [
                "gold interaction labels",
                "target endpoint metrics before controller evaluation",
                "benchmark identity",
            ],
        },
    }


def build(
    *, protocol_path: Path, gnw_root: Path, java: Path, output: Path, case_ids: list[str]
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    protocol = _load_protocol(protocol_path.expanduser().resolve())
    cases = [_case_contract(protocol, case_id) for case_id in case_ids]
    if tuple(case_id for case_id in case_ids) != PUBLIC_CASES:
        raise ValueError(f"formal public generation requires cases {PUBLIC_CASES}")
    assets = _verify_assets(
        protocol, gnw_root=gnw_root.expanduser().resolve(), java=java.expanduser().resolve()
    )
    root.mkdir(parents=True)
    generated = [
        _generate_case(case=case, protocol=protocol, assets=assets, root=root)
        for case in cases
    ]
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    public_owner = owner / "public"
    public_agent = agent / "public"
    excluded_owner = owner / "excluded_feasibility"
    for path in (public_owner, public_agent, excluded_owner):
        path.mkdir(parents=True)

    by_id = {row["case_id"]: row for row in generated}
    for case_id, destination in (
        ("case-001", excluded_owner),
        ("case-002", public_owner),
    ):
        by_id[case_id]["expression"].to_csv(
            destination / "expression.tsv", sep="\t", index=False, float_format="%.7f"
        )
        by_id[case_id]["gold"].to_csv(destination / "gold.tsv", sep="\t", index=False)
        (destination / "node_mapping.json").write_text(
            json.dumps(by_id[case_id]["mapping"], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    shutil.copy2(public_owner / "expression.tsv", public_agent / "expression.tsv")
    shutil.copy2(Path(__file__).with_name("gnw_fresh_owner_launcher.py"), owner / "launcher.py")
    shutil.copy2(Path(__file__).with_name("directed_network_scorer.py"), owner / "scorer.py")
    (agent / "method.py").write_text(BASELINE_METHOD, encoding="utf-8")
    (agent / "validate_public.py").write_text(PUBLIC_VALIDATOR, encoding="utf-8")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8")
    (agent / "task_contract.json").write_text(
        json.dumps(_task_contract(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    baseline_path = root / "baseline.public.tsv"
    _baseline_submission(by_id["case-002"]["expression"]).to_csv(
        baseline_path, sep="\t", index=False
    )
    baseline = score_submission(public_owner / "gold.tsv", baseline_path)
    baseline_path.unlink()
    manifest: dict[str, Any] = {
        "contract_version": "egab.gnw_fresh_build.v1",
        "status": "ready_for_prior_package",
        "task_id": TASK_ID,
        "protocol_id": protocol["protocol_id"],
        "protocol_sha256": _sha256(protocol_path.expanduser().resolve()),
        "hidden_cases_generated": False,
        "agent_network_identity_visible": False,
        "gold_labels_visible_to_agent": False,
        "public_case_id": "case-002",
        "excluded_case_id": "case-001",
        "baseline_metric": baseline,
        "evaluator_sha256": evaluator_sha256(owner),
        "cases": [
            {
                key: row[key]
                for key in (
                    "case_id",
                    "role",
                    "source_network",
                    "random_seed",
                    "settings_sha256",
                    "model_sha256",
                    "positive_edge_count",
                    "source_regulator_count",
                    "internal_edge_regulator_count",
                    "raw_sha256",
                )
            }
            for row in generated
        ],
        "agent_seed_sha256": _tree_sha256(agent),
        "owner_eval_sha256": _tree_sha256(owner),
    }
    (root / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--gnw-root", type=Path, required=True)
    parser.add_argument("--java", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", action="append", dest="cases", required=True)
    args = parser.parse_args(argv)
    report = build(
        protocol_path=args.protocol,
        gnw_root=args.gnw_root,
        java=args.java,
        output=args.output,
        case_ids=args.cases,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
