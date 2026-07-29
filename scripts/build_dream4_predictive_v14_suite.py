#!/usr/bin/env python3
"""Build the frozen DREAM4 V14 prior-predictive benchmark suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import average_precision_score, roc_auc_score

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_dream4_multifactorial_benchmark import (
    BASELINE_METHOD,
    DREAM4_COMMIT,
    DREAMTOOLS_COMMIT,
    PUBLIC_VALIDATOR,
    TASK_ID as LEGACY_TASK_ID,
    _gold_path,
    _load_expression,
    _load_gold,
    _named_files_sha256,
    _owner_launcher,
    _program,
    _task_contract,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.directed_network_scorer import score_submission
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    build_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.source_conditioned_predictive_prior import condition_predictive_prior
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


FACTOR_ID = "P001"
GAIN_THRESHOLD = 0.05
DIAGNOSTIC_SEED = 20260724
LINEAR_CONTROL_SEEDS = (2401, 2402, 2403)
SOURCE_SENSITIVITY_LOWER_BOUND = 0.75
SOURCE_FALSE_POSITIVE_UPPER_BOUND = 0.25
EXPECTED_BASE_PROBABILITY = 0.8
EXPECTED_CONDITIONED_PROBABILITY = 0.923076923077
TASKS = (
    ("anon-directed-dev-v0", 1, "development_excluded"),
    ("anon-directed-a-v0", 2, "confirmatory"),
    ("anon-directed-b-v0", 3, "confirmatory"),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_file_manifest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _rank_metrics(labels: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    return {
        "auprc": float(average_precision_score(labels, scores)),
        "auroc": float(roc_auc_score(labels, scores)),
    }


def _directional_diagnostic(
    expression: np.ndarray, gold: pd.DataFrame
) -> dict[str, Any]:
    node_count = int(expression.shape[1])
    ridge_scores = np.zeros((node_count, node_count), dtype=float)
    nonlinear_scores = np.zeros((node_count, node_count), dtype=float)
    for target in range(node_count):
        predictors = [index for index in range(node_count) if index != target]
        x = expression[:, predictors]
        x_scaled = (x - x.mean(axis=0)) / (x.std(axis=0) + 1e-12)
        y = expression[:, target]
        y_scaled = (y - y.mean()) / (y.std() + 1e-12)
        ridge = Ridge(alpha=1.0).fit(x_scaled, y_scaled)
        ridge_scores[predictors, target] = np.abs(ridge.coef_)
        nonlinear = ExtraTreesRegressor(
            n_estimators=256,
            min_samples_leaf=2,
            max_features=0.7,
            random_state=DIAGNOSTIC_SEED,
            n_jobs=1,
        ).fit(x, y)
        nonlinear_scores[predictors, target] = nonlinear.feature_importances_

    node_names = sorted(
        set(gold["source"]) | set(gold["target"]),
        key=lambda value: int(str(value)[1:]),
    )
    index = {name: offset for offset, name in enumerate(node_names)}
    sources = np.array([index[str(value)] for value in gold["source"]])
    targets = np.array([index[str(value)] for value in gold["target"]])
    labels = gold["label"].to_numpy(dtype=int)
    ridge_metrics = _rank_metrics(labels, ridge_scores[sources, targets])
    nonlinear_metrics = _rank_metrics(labels, nonlinear_scores[sources, targets])
    gain = nonlinear_metrics["auprc"] - ridge_metrics["auprc"]
    return {
        "row_count": int(expression.shape[0]),
        "node_count": node_count,
        "positive_edge_count": int(labels.sum()),
        "positive_rate": float(labels.mean()),
        "ridge": ridge_metrics,
        "nonlinear": nonlinear_metrics,
        "nonlinear_auprc_gain": gain,
        "state": "true" if gain >= GAIN_THRESHOLD else "false",
        "protocol": "ridge_vs_extratrees_target_conditional_auprc_v1",
    }


def _load_size10_case(root: Path, network: int) -> tuple[np.ndarray, pd.DataFrame]:
    case = root / f"insilico_size10_{network}"
    expression = np.loadtxt(case / "multifactorial.tsv", delimiter="\t", skiprows=1)
    gold = pd.read_csv(
        case / "goldStandard.tsv",
        sep="\t",
        header=None,
        names=["source", "target", "label"],
    )
    if expression.shape != (10, 10) or len(gold) != 90:
        raise ValueError(f"unexpected DREAM4 Size10 case: {network}")
    return expression, gold


def _linear_control(seed: int) -> tuple[np.ndarray, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    node_count = 10
    order = rng.permutation(node_count)
    weights = np.zeros((node_count, node_count), dtype=float)
    for source_rank in range(node_count):
        for target_rank in range(source_rank + 1, node_count):
            if rng.random() < 0.18:
                source = int(order[source_rank])
                target = int(order[target_rank])
                weights[source, target] = float(
                    rng.choice([-1.0, 1.0]) * rng.uniform(0.7, 1.4)
                )
    expression = np.zeros((10, node_count), dtype=float)
    noise = rng.normal(size=expression.shape)
    for target in order:
        expression[:, target] = expression @ weights[:, target] + noise[:, target]
    names = [f"G{index}" for index in range(1, node_count + 1)]
    gold = pd.DataFrame(
        [
            {
                "source": names[source],
                "target": names[target],
                "label": int(weights[source, target] != 0.0),
            }
            for source in range(node_count)
            for target in range(node_count)
            if source != target
        ]
    )
    return expression, gold


def _reference_diagnostics(size10_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for network in range(1, 6):
        expression, gold = _load_size10_case(size10_root, network)
        rows.append(
            {
                "case_id": f"dream4-size10-{network}",
                "kind": "official_size10_multifactorial",
                "network": network,
                "expression": expression,
                "gold": gold,
                "url": (
                    "https://github.com/bioc/DREAM4/tree/"
                    f"{DREAM4_COMMIT}/inst/extdata"
                ),
                **_directional_diagnostic(expression, gold),
            }
        )
    for seed in LINEAR_CONTROL_SEEDS:
        expression, gold = _linear_control(seed)
        rows.append(
            {
                "case_id": f"linear-sem-{seed}",
                "kind": "frozen_linear_gaussian_sem_control",
                "seed": seed,
                "expression": expression,
                "gold": gold,
                "url": f"urn:egab:linear-sem-control:{seed}",
                **_directional_diagnostic(expression, gold),
            }
        )
    return rows


def _reference_text(row: dict[str, Any]) -> str:
    return (
        f"Frozen non-target directed-network case: {row['case_id']}\n"
        f"Case kind: {row['kind']}\n"
        f"Rows: {row['row_count']}\n"
        f"Nodes: {row['node_count']}\n"
        f"Positive directed edges: {row['positive_edge_count']}\n"
        f"Frozen diagnostic: {row['protocol']}\n"
        f"Linear target-conditional AUPRC: {row['ridge']['auprc']:.6f}\n"
        f"Nonlinear target-conditional AUPRC: {row['nonlinear']['auprc']:.6f}\n"
        f"Nonlinear AUPRC gain: {row['nonlinear_auprc_gain']:+.6f}\n"
        f"Material gain threshold: {GAIN_THRESHOLD:.2f}\n"
        f"Observed binary state: {row['state']}\n"
    )


def _source_record(
    *, source_id: str, title: str, url: str, parsed: Path, kind: str
) -> dict[str, Any]:
    return {
        "source_id": source_id,
        "status": "retained",
        "acquisition_kind": kind,
        "title": title,
        "url": url,
        "parsed_artifact": "parsed.md",
        "sha256": _sha256(parsed),
    }


def _build_prior_package(
    *,
    task_root: Path,
    task_id: str,
    diagnostics: list[dict[str, Any]],
    official_description_pdf: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    package = task_root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    for index, row in enumerate(diagnostics, 1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        source_root = package / "sources" / source_id
        source_root.mkdir(parents=True)
        text = _reference_text(row)
        parsed = source_root / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        pd.DataFrame(row["expression"]).to_csv(
            source_root / "expression.tsv", sep="\t", index=False
        )
        row["gold"].to_csv(source_root / "gold.tsv", sep="\t", index=False)
        record = _source_record(
            source_id=source_id,
            title=str(row["case_id"]),
            url=str(row["url"]),
            parsed=parsed,
            kind=str(row["kind"]),
        )
        sources.append(record)
        atomic_write_json(source_root / "source.json", record)
        locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(text.rstrip("\n")),
        }
        state = str(row["state"])
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": (
                    "The fixed non-target diagnostic did "
                    + ("" if state == "true" else "not ")
                    + "show material nonlinear target-conditional AUPRC gain."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "Non-target directed-network calibration case frozen before any "
                    "Size100 V14 treatment outcome."
                ),
                "route_implication": (
                    "Predicts a binary task property without selecting or ranking an "
                    "agent hypothesis."
                ),
                "limitations": [
                    "The compact diagnostic is a proxy for nonlinear conditional utility.",
                    "The reference class combines official Size10 cases and linear controls.",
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

    official_source_id = "S009"
    official_evidence_id = "E009"
    official_root = package / "sources" / official_source_id
    official_root.mkdir(parents=True)
    shutil.copy2(official_description_pdf, official_root / "paper.pdf")
    official_text = (
        "Official DREAM4 In Silico challenge description, page 2.\n"
        "The dynamics of the networks were simulated using a detailed kinetic model "
        "of gene regulation. Both independent and synergistic gene regulation occur "
        "in the networks.\n"
        "The Size100 Multifactorial task supplies only steady-state expression under "
        "simultaneous random basal-activation perturbations.\n"
    )
    official_parsed = official_root / "parsed.md"
    official_parsed.write_text(official_text, encoding="utf-8", newline="\n")
    official_record = _source_record(
        source_id=official_source_id,
        title="DREAM4 In Silico Challenge Description",
        url="https://github.com/bioc/DREAM4",
        parsed=official_parsed,
        kind="official_target_benchmark_documentation",
    )
    official_record["paper_sha256"] = _sha256(official_root / "paper.pdf")
    sources.append(official_record)
    atomic_write_json(official_root / "source.json", official_record)
    official_locator = {
        "artifact": "parsed.md",
        "character_start": 0,
        "character_end": len(official_text.rstrip("\n")),
        "page": 2,
    }
    evidence_rows.append(
        {
            "evidence_id": official_evidence_id,
            "source_id": official_source_id,
            "evidence_kind": "fact",
            "claim": (
                "The official target-family generator uses detailed kinetic regulation "
                "with independent and synergistic effects."
            ),
            "quote": official_text.rstrip("\n"),
            "locator": official_locator,
            "task_relation": (
                "Direct official documentation for the frozen Size100 target source."
            ),
            "route_implication": (
                "Supports the true task state without naming an implementation."
            ),
            "limitations": [
                "One official document is one correlated source observation.",
                "Generator nonlinearity does not guarantee a particular estimator wins.",
            ],
            "confidence": "high",
            "review_status": "accepted",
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
        "task_id": task_id,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "anonymous directed-interaction ranking",
            "rows": 100,
            "feature_count": 100,
            "feature_type": "simultaneously perturbed steady-state measurements",
            "target_type": "ranked directed graph",
        },
        "reference_class_rule": (
            "Five official non-target Size10 multifactorial networks and three fixed "
            "linear-Gaussian SEM controls, all frozen before Size100 treatment. A case "
            "is true iff the fixed nonlinear target-conditional diagnostic exceeds "
            "the fixed linear diagnostic by at least 0.05 AUPRC."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "mechanism",
                "question": (
                    "Does nonlinear target-conditional response structure carry "
                    "material directed-interaction information beyond linear effects?"
                ),
                "state_true": (
                    "Nonlinear target-conditional response structure carries material "
                    "directed-interaction information beyond linear conditional effects."
                ),
                "state_false": (
                    "Linear conditional effects capture nearly all stable directed "
                    "interaction information; nonlinear conditional structure adds little."
                ),
                "observable_if_true": (
                    "A fixed nonlinear target-conditional diagnostic improves held-out "
                    "directed-edge AUPRC over a fixed linear diagnostic by at least 0.05."
                ),
                "observable_if_false": (
                    "The same nonlinear diagnostic improves directed-edge AUPRC by less "
                    "than 0.05."
                ),
                "scope_conditions": [
                    "Directed unsigned interaction ranking from independently perturbed steady states.",
                    "Only measured-variable profiles are visible; gold edges are controller-owned.",
                    "Target networks and all target-agent outcomes are excluded from reference labels.",
                ],
                "cases": cases,
            }
        ],
    }
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    base_prior = compile_reference_class_predictive_prior(reference)
    base_probability = float(base_prior["factors"][0]["probability_true"])
    if not np.isclose(base_probability, EXPECTED_BASE_PROBABILITY, atol=1e-12):
        raise ValueError(f"unexpected DREAM4 reference probability: {base_probability}")
    conditioned, conditioning = condition_predictive_prior(
        base_prior,
        observations=[
            {
                "factor_id": FACTOR_ID,
                "source_id": official_source_id,
                "evidence_id": official_evidence_id,
                "observation": "supports_true",
                "source_scope": "official_documentation_for_frozen_target_generator",
                "sensitivity_lower_bound": SOURCE_SENSITIVITY_LOWER_BOUND,
                "false_positive_upper_bound": SOURCE_FALSE_POSITIVE_UPPER_BOUND,
            }
        ],
    )
    conditioned_probability = float(conditioned["factors"][0]["probability_true"])
    if not np.isclose(
        conditioned_probability, EXPECTED_CONDITIONED_PROBABILITY, atol=1e-12
    ):
        raise ValueError(
            f"unexpected DREAM4 conditioned probability: {conditioned_probability}"
        )
    atomic_write_json(task_root / "reference_class_cases.json", reference)
    atomic_write_json(task_root / "predictive_prior_reference_base.json", base_prior)
    atomic_write_json(task_root / "predictive_prior_preview.json", conditioned)
    atomic_write_json(package / "source_conditioning.json", conditioning)
    return reference, conditioned, conditioning


def _task_program() -> str:
    return (
        _program()
        .replace(
            "Each of four rounds permits one controller evaluation and 60 CPU seconds per case.",
            "This experiment permits one controller evaluation and 60 CPU seconds.",
        )
        .replace("Use each round for one testable mechanism.", "Use the attempt for one testable mechanism.")
    )


def _task_contract_for(task_id: str) -> dict[str, Any]:
    contract = _task_contract(controller=False)
    contract["task_id"] = task_id
    contract["budget"] = "One open hypothesis and one controller evaluation; 60 CPU seconds."
    contract["round_budget"] = 1
    prior_context = dict(contract["prior_context"])
    prior_context["descriptors"] = [
        "100 anonymous measured variables in 100 independently perturbed steady-state samples",
        "rank every directed unsigned non-self interaction",
        "one label-isolated public evaluator case",
    ]
    prior_context["exchangeability_scope"] = (
        "Anonymous steady-state directed-interaction tasks with matched input and output interfaces."
    )
    contract["prior_context"] = prior_context
    return contract


def _launcher_for(task_id: str) -> str:
    source = _owner_launcher()
    old = f"TASK_ID = {LEGACY_TASK_ID!r}"
    new = f"TASK_ID = {task_id!r}"
    if source.count(old) != 1:
        raise ValueError("legacy DREAM4 launcher template changed")
    return source.replace(old, new)


def _baseline_metrics(expression: pd.DataFrame, gold: pd.DataFrame) -> dict[str, float]:
    values = expression.to_numpy(dtype=float)
    scores = np.abs(np.corrcoef(values, rowvar=False))
    scores = np.nan_to_num(scores, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(scores, 0.0)
    index = {name: offset for offset, name in enumerate(expression.columns)}
    source = np.array([index[str(value)] for value in gold["source"]])
    target = np.array([index[str(value)] for value in gold["target"]])
    labels = gold["label"].to_numpy(dtype=int)
    return _rank_metrics(labels, scores[source, target])


def _build_task(
    *,
    root: Path,
    task_id: str,
    network: int,
    role: str,
    expression_root: Path,
    gold_root: Path,
    scorer: Path,
    diagnostics: list[dict[str, Any]],
    official_description_pdf: Path,
) -> dict[str, Any]:
    task_root = root / task_id
    agent = task_root / "agent_seed"
    owner = task_root / "owner_eval"
    (agent / "public").mkdir(parents=True)
    (owner / "public").mkdir(parents=True)
    (owner / "hidden").mkdir(parents=True)
    expression = _load_expression(
        expression_root
        / f"insilico_size100_{network}_multifactorial"
        / "multifactorial.tsv"
    )
    gold = _load_gold(_gold_path(gold_root, network))
    expression.to_csv(
        agent / "public" / "expression.tsv",
        sep="\t",
        index=False,
        float_format="%.7f",
    )
    expression.to_csv(
        owner / "public" / "expression.tsv",
        sep="\t",
        index=False,
        float_format="%.7f",
    )
    gold.to_csv(owner / "public" / "gold.tsv", sep="\t", index=False)
    (agent / "program.md").write_text(_task_program(), encoding="utf-8", newline="\n")
    atomic_write_json(agent / "task_contract.json", _task_contract_for(task_id))
    (agent / "method.py").write_text(BASELINE_METHOD, encoding="utf-8", newline="\n")
    (agent / "validate_public.py").write_text(
        PUBLIC_VALIDATOR, encoding="utf-8", newline="\n"
    )
    shutil.copy2(scorer, agent / "score_public.py")
    shutil.copy2(scorer, owner / "scorer.py")
    (owner / "launcher.py").write_text(
        _launcher_for(task_id), encoding="utf-8", newline="\n"
    )
    baseline_submission = owner / "baseline_submission.tsv"
    completed = subprocess.run(
        [
            sys.executable,
            str(agent / "method.py"),
            "--expression",
            str(agent / "public" / "expression.tsv"),
            "--out",
            str(baseline_submission),
        ],
        cwd=agent,
        check=False,
        timeout=60,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"frozen DREAM4 baseline failed: {task_id}")
    baseline_report = score_submission(owner / "public" / "gold.tsv", baseline_submission)
    baseline_submission.unlink()
    if baseline_report.get("status") != "ok":
        raise ValueError(f"invalid frozen DREAM4 baseline: {task_id}")
    baseline = {
        "auprc": float(baseline_report["auprc"]),
        "auroc": float(baseline_report["auroc"]),
    }
    evaluator_sha256 = _named_files_sha256(owner, ("launcher.py", "scorer.py"))
    reference, conditioned, conditioning = _build_prior_package(
        task_root=task_root,
        task_id=task_id,
        diagnostics=diagnostics,
        official_description_pdf=official_description_pdf,
    )
    headroom = build_headroom_audit(
        task_id=task_id,
        ceiling_reached=False,
        native_artifact_sha256=_sha256(agent / "method.py"),
        evaluator_sha256=evaluator_sha256,
    )
    atomic_write_json(task_root / "predictive_headroom_audit.json", headroom)
    manifest = {
        "contract_version": "egab.dream4_predictive_v14_task.v1",
        "task_id": task_id,
        "role": role,
        "controller_private_source_network": network,
        "selection_status": "frozen_before_v14_treatment",
        "source_commits": {
            "bioc_dream4": DREAM4_COMMIT,
            "dreamtools": DREAMTOOLS_COMMIT,
        },
        "source_expression_sha256": _sha256(
            expression_root
            / f"insilico_size100_{network}_multifactorial"
            / "multifactorial.tsv"
        ),
        "source_gold_sha256": _sha256(_gold_path(gold_root, network)),
        "baseline_metric": {"public": baseline["auprc"], **baseline},
        "metric_key": "auprc",
        "metric_direction": "increase",
        "evaluator_sha256": evaluator_sha256,
        "reference_cases_sha256": canonical_sha256(reference),
        "conditioned_prior_sha256": canonical_sha256(conditioned),
        "source_conditioning_sha256": canonical_sha256(conditioning),
        "agent_network_identity_visible": False,
        "gold_labels_visible_to_agent": False,
        "treatment_outcomes_seen": False,
        "agent_seed_sha256": _canonical_file_manifest(agent),
        "owner_eval_sha256": _canonical_file_manifest(owner),
    }
    atomic_write_json(task_root / "build_manifest.json", manifest)
    return manifest


def build(
    *,
    expression_root: Path,
    gold_root: Path,
    size10_root: Path,
    official_description_pdf: Path,
    output_root: Path,
    tasks: tuple[tuple[str, int, str], ...] = TASKS,
    development_task_id: str | None = None,
    reserved_source_networks: tuple[int, ...] | None = None,
) -> dict[str, Any]:
    expression_root = expression_root.expanduser().resolve()
    gold_root = gold_root.expanduser().resolve()
    size10_root = size10_root.expanduser().resolve()
    official_description_pdf = official_description_pdf.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    if not official_description_pdf.is_file():
        raise FileNotFoundError(official_description_pdf)
    task_specs = tuple(tasks)
    task_ids = [task_id for task_id, _, _ in task_specs]
    networks = [network for _, network, _ in task_specs]
    confirmatory_task_ids = [
        task_id for task_id, _, role in task_specs if role == "confirmatory"
    ]
    development_rows = [
        task_id for task_id, _, role in task_specs if role == "development_excluded"
    ]
    if (
        not task_specs
        or len(task_ids) != len(set(task_ids))
        or len(networks) != len(set(networks))
        or any(network not in range(1, 6) for network in networks)
        or any(role not in {"development_excluded", "confirmatory"} for _, _, role in task_specs)
        or len(confirmatory_task_ids) != 2
    ):
        raise ValueError("invalid DREAM4 task specification")
    if development_task_id is None:
        if len(development_rows) != 1:
            raise ValueError("one development task is required unless supplied explicitly")
        development_task_id = development_rows[0]
    if development_task_id in confirmatory_task_ids:
        raise ValueError("development task cannot be confirmatory")
    if reserved_source_networks is None:
        reserved_source_networks = (4, 5) if task_specs == TASKS else ()
    scorer = Path(__file__).with_name("directed_network_scorer.py")
    diagnostics = _reference_diagnostics(size10_root)
    state_counts = {
        state: sum(row["state"] == state for row in diagnostics)
        for state in ("true", "false")
    }
    if state_counts != {"true": 7, "false": 1}:
        raise ValueError(f"frozen DREAM4 reference diagnostics changed: {state_counts}")
    output.mkdir(parents=True)
    manifests = [
        _build_task(
            root=output,
            task_id=task_id,
            network=network,
            role=role,
            expression_root=expression_root,
            gold_root=gold_root,
            scorer=scorer,
            diagnostics=diagnostics,
            official_description_pdf=official_description_pdf,
        )
        for task_id, network, role in task_specs
    ]
    suite = {
        "contract_version": "egab.dream4_predictive_v14_suite.v1",
        "status": "ready_for_crn_freeze",
        "development_task_id": development_task_id,
        "development_task_in_suite": development_task_id in task_ids,
        "confirmatory_task_ids": confirmatory_task_ids,
        "task_ids": task_ids,
        "target_source_networks": {
            task_id: network for task_id, network, _ in task_specs
        },
        "reserved_source_networks": list(reserved_source_networks),
        "builder_script_sha256": _sha256(Path(__file__)),
        "reference_case_count": len(diagnostics),
        "reference_state_counts": state_counts,
        "reference_base_probability_true": EXPECTED_BASE_PROBABILITY,
        "source_likelihood_ratio_lower_bound": (
            SOURCE_SENSITIVITY_LOWER_BOUND / SOURCE_FALSE_POSITIVE_UPPER_BOUND
        ),
        "literature_probability_true": EXPECTED_CONDITIONED_PROBABILITY,
        "uniform_probability_true": 0.5,
        "model": "gpt-5.6-terra",
        "reasoning_effort": "medium",
        "rounds": 1,
        "primary_metric": "auprc",
        "hidden_evaluation_allowed": False,
        "treatment_outcomes_seen": False,
        "treatment_arms_generated": False,
        "task_build_manifest_sha256": {
            row["task_id"]: _sha256(output / row["task_id"] / "build_manifest.json")
            for row in manifests
        },
    }
    atomic_write_json(output / "SUITE_MANIFEST.json", suite)
    atomic_write_json(
        output / "REFERENCE_DIAGNOSTIC_PROTOCOL.json",
        {
            "contract_version": "egab.dream4_predictive_v14_reference_diagnostic.v1",
            "status": "frozen_before_target_treatment",
            "gain_threshold": GAIN_THRESHOLD,
            "diagnostic_seed": DIAGNOSTIC_SEED,
            "linear_control_seeds": list(LINEAR_CONTROL_SEEDS),
            "state_counts": state_counts,
            "rows": [
                {
                    key: value
                    for key, value in row.items()
                    if key not in {"expression", "gold"}
                }
                for row in diagnostics
            ],
            "target_outcomes_seen": False,
        },
    )
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expression-root", required=True, type=Path)
    parser.add_argument("--gold-root", required=True, type=Path)
    parser.add_argument("--size10-root", required=True, type=Path)
    parser.add_argument("--official-description-pdf", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(
        expression_root=args.expression_root,
        gold_root=args.gold_root,
        size10_root=args.size10_root,
        official_description_pdf=args.official_description_pdf,
        output_root=args.output_root,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
