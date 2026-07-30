#!/usr/bin/env python3
"""Prepare, run, and analyze the compact Salinas multi-round bridge."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shlex
import shutil
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.hyperspectral_spatial_contract import (
    FACTOR_ID,
    LITERATURE_PROBABILITY_TRUE,
    predictive_stratum,
)
from scripts import run_fixed_prior_campaign as fixed_campaign
from scripts import task_prior_remote_controller as remote_controller
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.run_hyperspectral_spatial_state_campaign import _predictive_draw
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "anon-hyperspectral-scene-b-v1"
PROTOCOL_ID = "egab-hyperspectral-salinas-multiround-bridge-v2"
SUPERSEDED_PROTOCOL_ID = "egab-hyperspectral-salinas-multiround-bridge-v1"
PROTOCOL_NAME = "MULTIROUND_BRIDGE_PROTOCOL.json"
BUILD_NAME = "MULTIROUND_BRIDGE_BUILD.json"
PREFLIGHT_NAME = "REMOTE_ENVIRONMENT_PREFLIGHT.json"
ARMS = ("NATIVE", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
FRAMEWORKS = ("deepscientist", "autoresearch")
ROUNDS = 2
REPLICATES = 2
TARGET_DELTA = 0.01
PUBLIC_CONTRACT_NAME = "HYPERSPECTRAL_SPATIAL_STATE_CAMPAIGN_CONTRACT.json"
PUBLIC_ANALYSIS_NAME = "HYPERSPECTRAL_SPATIAL_STATE_PUBLIC_ANALYSIS.json"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def select_fresh_discordant_replicates(
    *,
    framework: str,
    public_contract: dict[str, Any],
    additional_used: tuple[int, ...] = (),
) -> list[dict[str, Any]]:
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    used = {
        int(row["replicate_id"])
        for row in public_contract.get("rows", [])
        if row.get("framework") == framework and row.get("task_id") == TASK_ID
    }
    if len(used) != 6:
        raise ValueError(f"expected six frozen Salinas public pairs: {framework}")
    used.update(int(value) for value in additional_used)
    selected = []
    for replicate_id in range(1, 10_001):
        if replicate_id in used:
            continue
        startup_seed = fixed_startup_seed(TASK_ID, framework, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=TASK_ID, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = predictive_stratum(draw, LITERATURE_PROBABILITY_TRUE)
        if stratum != "literature_only_true":
            continue
        selected.append(
            {
                "framework": framework,
                "replicate_id": replicate_id,
                "startup_seed": startup_seed,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "stratum": stratum,
                "selection_rank": len(selected) + 1,
            }
        )
        if len(selected) == REPLICATES:
            return selected
    raise ValueError(f"unable to select fresh discordant pairs: {framework}")


def _validate_public_source(root: Path, framework: str) -> dict[str, Any]:
    contract = _load(root / PUBLIC_CONTRACT_NAME)
    analysis = _load(root / PUBLIC_ANALYSIS_NAME)
    if (
        contract.get("framework") != framework
        or contract.get("status") != "frozen_before_public_agent_execution"
        or contract.get("model") != "gpt-5.6-terra"
        or contract.get("reasoning_effort") != "medium"
        or analysis.get("framework") != framework
        or analysis.get("status") != "public_gate_passed"
        or analysis.get("public_gate", {}).get("passed") is not True
        or analysis.get("all_candidates_valid") is not True
        or analysis.get("all_audits_passed") is not True
    ):
        raise ValueError(f"invalid prior Salinas public source: {framework}")
    task = contract.get("tasks", {}).get(TASK_ID)
    if not isinstance(task, dict):
        raise ValueError(f"Salinas task is missing: {framework}")
    return contract


def _source_record(root: Path, contract: dict[str, Any]) -> dict[str, Any]:
    return {
        "root": str(root),
        "contract_sha256": _sha256(root / PUBLIC_CONTRACT_NAME),
        "analysis_sha256": _sha256(root / PUBLIC_ANALYSIS_NAME),
        "remote_experiment_root": contract["remote_experiment_root"],
        "codex_binary": contract["codex_binary"],
        "execution_codex_home": contract["execution_codex_home"],
        "python": contract["python"],
        "deepscientist_src": contract["deepscientist_src"],
        "deepscientist_home_template": contract["deepscientist_home_template"],
        "autoresearch_root": contract["autoresearch_root"],
    }


def prepare(
    *,
    benchmark_root: Path,
    prior_root: Path,
    deepscientist_public_root: Path,
    autoresearch_public_root: Path,
    superseded_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    benchmark = benchmark_root.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    destination = output_root.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    benchmark_manifest = _load(benchmark / "build_manifest.json")
    prior_manifest = _load(prior / "build_manifest.json")
    if (
        benchmark_manifest.get("task_id") != TASK_ID
        or benchmark_manifest.get("status")
        != "ready_for_additive_state_public_experiment"
        or prior_manifest.get("task_id") != TASK_ID
        or prior_manifest.get("status") != "ready_for_frozen_public_experiment"
        or prior_manifest.get("online_prior_update") is not False
    ):
        raise ValueError("Salinas benchmark or prior source is invalid")
    for arm in ARMS:
        if not (prior / "arms" / arm / "arm_manifest.json").is_file():
            raise ValueError(f"missing frozen Salinas arm: {arm}")

    public_roots = {
        "deepscientist": deepscientist_public_root.expanduser().resolve(),
        "autoresearch": autoresearch_public_root.expanduser().resolve(),
    }
    public_contracts = {
        framework: _validate_public_source(public_roots[framework], framework)
        for framework in FRAMEWORKS
    }
    superseded = superseded_root.expanduser().resolve()
    superseded_protocol = _load(superseded / PROTOCOL_NAME)
    superseded_build = _load(superseded / BUILD_NAME)
    superseded_ledger = _load(superseded / "DEEPSCIENTIST_RUN_LEDGER.json")
    if (
        superseded_protocol.get("protocol_id") != SUPERSEDED_PROTOCOL_ID
        or superseded_build.get("status") != "ready"
        or superseded_ledger.get("status") != "failed"
        or (superseded / "DEEPSCIENTIST_PUBLIC_ANALYSIS.json").exists()
        or (superseded / "AUTORESEARCH_RUN_LEDGER.json").exists()
    ):
        raise ValueError("invalid superseded Salinas multi-round block")
    excluded = {
        framework: tuple(
            sorted(
                {
                    int(row["replicate_id"])
                    for row in superseded_protocol.get("rows", [])
                    if row.get("framework") == framework
                }
            )
        )
        for framework in FRAMEWORKS
    }
    if any(len(values) != REPLICATES for values in excluded.values()):
        raise ValueError("superseded replicate set is incomplete")
    selected = {
        framework: select_fresh_discordant_replicates(
            framework=framework,
            public_contract=public_contracts[framework],
            additional_used=excluded[framework],
        )
        for framework in FRAMEWORKS
    }

    workspace = destination / "workspace_seed"
    shutil.copytree(benchmark / "agent_seed", workspace)
    task_contract_path = workspace / "task_contract.json"
    task_contract = _load(task_contract_path)
    if task_contract.get("round_budget") != 1:
        raise ValueError("source Salinas workspace no longer has one round")
    task_contract["round_budget"] = ROUNDS
    atomic_write_json(task_contract_path, task_contract)
    program_path = workspace / "program.md"
    program = program_path.read_text(encoding="utf-8")
    source_sentence = (
        "The controller declares one research round in `task_contract.json`."
    )
    target_sentence = (
        "The controller declares two research rounds in `task_contract.json`."
    )
    if program.count(source_sentence) != 1:
        raise ValueError("unexpected Salinas program round declaration")
    program_path.write_text(
        program.replace(source_sentence, target_sentence),
        encoding="utf-8",
        newline="\n",
    )

    rows = []
    order = 1
    arm_orders = (
        ("NATIVE", "UNIFORM_PRIOR", "LITERATURE_PRIOR"),
        ("LITERATURE_PRIOR", "NATIVE", "UNIFORM_PRIOR"),
    )
    for framework in FRAMEWORKS:
        for replicate, arm_order in zip(selected[framework], arm_orders):
            replicate_id = int(replicate["replicate_id"])
            for arm in arm_order:
                cell_id = (
                    f"{PROTOCOL_ID}|public|{TASK_ID}|{framework}|{arm}|"
                    f"replicate_id={replicate_id}|rounds={ROUNDS}|attempt=1"
                )
                rows.append(
                    {
                        **replicate,
                        "order": order,
                        "cell_id": cell_id,
                        "arm": arm,
                        "rounds": ROUNDS,
                        "phase": "development",
                    }
                )
                order += 1

    protocol = {
        "contract_version": "egab.hyperspectral_salinas_multiround_bridge.v2",
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_remote_environment_preflight",
        "research_question": (
            "On a previously positive task, does a frozen literature-derived "
            "startup state improve two-round public search trajectories over "
            "matched Native and Uniform controls?"
        ),
        "evidence_role": "selected_positive_task_mechanism_to_trajectory_bridge",
        "task_selection_outcome_informed": True,
        "new_task_generality_claim_allowed": False,
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "rounds_per_cell": ROUNDS,
        "replicates_per_framework": REPLICATES,
        "planned_cells": len(rows),
        "planned_agent_rounds": len(rows) * ROUNDS,
        "task_id": TASK_ID,
        "metric": "public balanced accuracy",
        "metric_direction": "increase",
        "starter_metric": float(
            benchmark_manifest["baseline_public_balanced_accuracy"]
        ),
        "target_metric": float(
            benchmark_manifest["baseline_public_balanced_accuracy"] + TARGET_DELTA
        ),
        "primary_endpoint": (
            "mean over replicates of two-round best-so-far AUC Literature minus control"
        ),
        "secondary_endpoints": [
            "round-2 best public balanced accuracy",
            "rounds to the frozen starter-plus-0.01 target",
            "raw candidate balanced accuracy by round",
        ],
        "startup_prior_exposed_rounds": [1],
        "online_prior_update": False,
        "proposal_space": "open",
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "remote_python_user_site_allowed": False,
        "deepscientist_continuation_gate": {
            "all_six_cells_complete_and_valid": True,
            "mean_literature_minus_uniform_auc_strictly_positive": True,
            "mean_literature_minus_native_auc_strictly_positive": True,
            "one_shot_startup_context_audit_passed": True,
            "decision_if_passed": "continue_once_to_autoresearch",
            "decision_if_failed": "stop_and_report",
        },
        "final_gate": {
            "both_framework_continuation_gates_pass": True,
            "formal_significance_claim_allowed": False,
        },
        "fresh_discordant_selection_rule": (
            "For each framework, exclude the six prior public Salinas replicate IDs, "
            "exclude every replicate frozen in the failed v1 infrastructure block, "
            "then scan positive IDs and freeze the first two whose private common "
            "draw is in [0.5, 5/7). Selection uses no v2 task outcome."
        ),
        "supersedes": {
            "root": str(superseded),
            "protocol_id": SUPERSEDED_PROTOCOL_ID,
            "reason": "shared_user_site_numpy_was_transiently_incomplete",
            "protocol_sha256": _sha256(superseded / PROTOCOL_NAME),
            "build_sha256": _sha256(superseded / BUILD_NAME),
            "failed_ledger_sha256": _sha256(
                superseded / "DEEPSCIENTIST_RUN_LEDGER.json"
            ),
            "excluded_replicates": excluded,
        },
        "rows": rows,
        "source_paths": {
            "benchmark_root": str(benchmark),
            "prior_root": str(prior),
        },
        "source_hashes": {
            "bridge_script": _sha256(Path(__file__)),
            "fixed_prior_campaign": _sha256(Path(fixed_campaign.__file__)),
            "remote_controller": _sha256(Path(remote_controller.__file__)),
            "benchmark_manifest": _sha256(benchmark / "build_manifest.json"),
            "prior_manifest": _sha256(prior / "build_manifest.json"),
            "source_workspace": _tree_sha256(benchmark / "agent_seed"),
            "frozen_workspace": _tree_sha256(workspace),
            "arms": {
                arm: _tree_sha256(prior / "arms" / arm) for arm in ARMS
            },
        },
        "runtime": {
            framework: _source_record(
                public_roots[framework], public_contracts[framework]
            )
            for framework in FRAMEWORKS
        },
    }
    atomic_write_json(destination / PROTOCOL_NAME, protocol)
    build = {
        "contract_version": "egab.hyperspectral_salinas_multiround_build.v2",
        "status": "awaiting_remote_environment_preflight",
        "protocol_sha256": _sha256(destination / PROTOCOL_NAME),
        "workspace_sha256": _tree_sha256(workspace),
        "selected_replicates": selected,
        "hidden_evaluation_performed": False,
    }
    atomic_write_json(destination / BUILD_NAME, build)
    return build


def _verify_frozen_package(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    protocol = _load(root / PROTOCOL_NAME)
    build = _load(root / BUILD_NAME)
    if build.get("protocol_sha256") != _sha256(root / PROTOCOL_NAME):
        raise ValueError("multi-round protocol changed after freeze")
    expected_code = {
        "bridge_script": Path(__file__),
        "fixed_prior_campaign": Path(fixed_campaign.__file__),
        "remote_controller": Path(remote_controller.__file__),
    }
    for key, path in expected_code.items():
        if protocol["source_hashes"].get(key) != _sha256(path):
            raise ValueError(f"multi-round code changed after freeze: {key}")
    if protocol["source_hashes"].get("frozen_workspace") != _tree_sha256(
        root / "workspace_seed"
    ):
        raise ValueError("multi-round workspace changed after freeze")
    prior_root = Path(protocol["source_paths"]["prior_root"])
    for arm in ARMS:
        if protocol["source_hashes"]["arms"].get(arm) != _tree_sha256(
            prior_root / "arms" / arm
        ):
            raise ValueError(f"multi-round arm changed after freeze: {arm}")
    return protocol, build


def preflight(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    protocol, build = _verify_frozen_package(experiment)
    output_path = experiment / PREFLIGHT_NAME
    if output_path.exists():
        raise FileExistsError(output_path)
    if build.get("status") != "awaiting_remote_environment_preflight":
        raise ValueError("unexpected multi-round build state")
    runtime = protocol["runtime"]["deepscientist"]
    remote_root = str(runtime["remote_experiment_root"]).rstrip("/")
    snapshot = f"{remote_root}/snapshots/{TASK_ID}"
    owner = f"{snapshot}/owner_eval"
    workspace = f"{snapshot}/agent_seed"
    dependency_code = (
        "import json,numpy,pandas,sklearn;"
        "print(json.dumps({'numpy_version':numpy.__version__,"
        "'numpy_path':numpy.__file__,'pandas_version':pandas.__version__,"
        "'sklearn_version':sklearn.__version__},sort_keys=True))"
    )
    dependency_command = (
        "cd /tmp && PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 python3 -c "
        + shlex.quote(dependency_code)
    )
    attempts = []
    jump, target = remote_controller._connect(30)
    try:
        dependency_probe = remote_controller._run(
            target, dependency_command, timeout=30
        )
        dependency_identity = (
            json.loads(dependency_probe["stdout"])
            if dependency_probe.get("return_code") == 0
            else None
        )
        for index in (1, 2):
            remote_output = (
                f"{remote_root}/preflight/{PROTOCOL_ID}/round-{index:03d}"
            )
            arguments = [
                "python3",
                f"{owner}/launcher.py",
                "--task-id",
                TASK_ID,
                "--phase",
                "smoke",
                "--experiment-root",
                remote_root,
                "--owner-evaluator-root",
                owner,
                "--workspace",
                workspace,
                "--output-dir",
                remote_output,
            ]
            command = "\n".join(
                [
                    "set -eu",
                    f"test ! -e {shlex.quote(remote_output)}",
                    " ".join(
                        [
                            "PYTHONNOUSERSITE=1",
                            "PYTHONDONTWRITEBYTECODE=1",
                            "OMP_NUM_THREADS=1",
                            "OPENBLAS_NUM_THREADS=1",
                            "MKL_NUM_THREADS=1",
                            "NUMEXPR_NUM_THREADS=1",
                            *(shlex.quote(value) for value in arguments),
                        ]
                    ),
                    f"cat {shlex.quote(remote_output + '/metrics.json')}",
                ]
            )
            result = remote_controller._run(target, command, timeout=300)
            metrics = (
                json.loads(result["stdout"])
                if result.get("return_code") == 0
                else None
            )
            attempts.append(
                {
                    "attempt": index,
                    "return_code": result.get("return_code"),
                    "stderr": result.get("stderr"),
                    "remote_output": remote_output,
                    "metrics": metrics,
                }
            )
            if result.get("return_code") != 0:
                break
    finally:
        target.close()
        jump.close()
    expected_metric = float(protocol["starter_metric"])
    checks = {
        "dependency_probe_passed": dependency_probe.get("return_code") == 0,
        "user_site_isolated": isinstance(dependency_identity, dict)
        and not str(dependency_identity.get("numpy_path", "")).startswith(
            "/workspace/.local/"
        ),
        "two_evaluations_completed": len(attempts) == 2
        and all(row["return_code"] == 0 for row in attempts),
        "starter_metric_exactly_reproduced_twice": len(attempts) == 2
        and all(
            isinstance(row["metrics"], dict)
            and float(row["metrics"].get("balanced_accuracy", math.nan))
            == expected_metric
            for row in attempts
        ),
    }
    evaluator_hash = str(
        _load(Path(protocol["source_paths"]["benchmark_root"]) / "build_manifest.json")[
            "evaluator_sha256"
        ]
    )
    checks["both_metrics_valid"] = len(attempts) == 2 and all(
        isinstance(row["metrics"], dict)
        and row["metrics"].get("status") == "ok"
        and row["metrics"].get("submission_valid") is True
        and row["metrics"].get("evaluator_sha256") == evaluator_hash
        for row in attempts
    )
    report = {
        "contract_version": "egab.hyperspectral_salinas_remote_preflight.v1",
        "status": "gate_passed" if all(checks.values()) else "gate_failed",
        "model_calls": 0,
        "automatic_retry": False,
        "hidden_evaluation_performed": False,
        "python_user_site_allowed": False,
        "expected_starter_metric": expected_metric,
        "dependency_probe": {
            "return_code": dependency_probe.get("return_code"),
            "stderr": dependency_probe.get("stderr"),
            "identity": dependency_identity,
        },
        "attempts": attempts,
        "checks": checks,
    }
    atomic_write_json(output_path, report)
    return report


def _cell(row: dict[str, Any], protocol: dict[str, Any]) -> FixedPriorCell:
    return FixedPriorCell(
        cell_id=str(row["cell_id"]),
        task_id=TASK_ID,
        framework=str(row["framework"]),
        arm=str(row["arm"]),
        seed=int(row["replicate_id"]),
        rounds=ROUNDS,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="balanced_accuracy",
        baseline_metric=float(protocol["starter_metric"]),
        evaluator_sha256=str(
            _load(
                Path(protocol["source_paths"]["benchmark_root"])
                / "build_manifest.json"
            )["evaluator_sha256"]
        ),
        counted=True,
        model="gpt-5.6-terra",
        reasoning_effort="medium",
    )


def _cell_root(root: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "public" / f"cell-{digest}"


def _round_row(cell_root: Path, round_index: int, arm: str) -> dict[str, Any]:
    frozen = cell_root / "rounds" / f"round_{round_index:03d}"
    agent = _load(frozen / "agent_report.json")
    evaluation = _load(frozen / "evaluation.json")
    selection = agent.get("public_selection")
    if (
        agent.get("status") != "ok"
        or not isinstance(selection, dict)
        or selection.get("candidate_valid") is not True
        or evaluation.get("status") != "ok"
        or evaluation.get("metrics", {}).get("status") != "ok"
    ):
        raise ValueError(f"invalid round artifacts: {cell_root}/{round_index}")
    expected_startup = arm != "NATIVE" and round_index == 1
    if agent.get("startup_context_injected") is not expected_startup:
        raise ValueError(f"startup context timing changed: {cell_root}/{round_index}")
    if agent.get("online_prior_update") is not False:
        raise ValueError(f"online prior update detected: {cell_root}/{round_index}")
    return {
        "round": round_index,
        "candidate_metric": float(selection["candidate_metric"]),
        "final_metric": float(selection["final_metric"]),
        "candidate_promoted": bool(selection["candidate_promoted"]),
        "startup_context_injected": expected_startup,
        "prior_decision": agent.get("prior_decision"),
        "startup_sampled_true_ids": agent.get("startup_sampled_true_ids", []),
        "startup_sampled_false_ids": agent.get("startup_sampled_false_ids", []),
        "model_invocations": int(agent.get("model_invocations") or 0),
        "model_tokens": int(agent.get("model_tokens") or 0),
        "wall_time_seconds": float(agent.get("wall_time_seconds") or 0.0),
    }


def analyze_framework(root: Path, framework: str) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    protocol = _load(experiment / PROTOCOL_NAME)
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    rows = [row for row in protocol["rows"] if row["framework"] == framework]
    if len(rows) != len(ARMS) * REPLICATES:
        raise ValueError(f"incomplete frozen framework rows: {framework}")
    cells = []
    for row in sorted(rows, key=lambda item: int(item["order"])):
        cell_root = _cell_root(experiment, str(row["cell_id"]))
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") != "complete"
            or status.get("completed_rounds") != [1, 2]
        ):
            raise ValueError(f"incomplete counted cell: {cell_root}")
        round_rows = [
            _round_row(cell_root, index, str(row["arm"])) for index in (1, 2)
        ]
        best_auc = statistics.fmean(item["final_metric"] for item in round_rows)
        target_round = next(
            (
                item["round"]
                for item in round_rows
                if item["final_metric"] >= float(protocol["target_metric"])
            ),
            ROUNDS + 1,
        )
        cells.append(
            {
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "stratum": row["stratum"],
                "two_round_best_so_far_auc": best_auc,
                "final_metric": round_rows[-1]["final_metric"],
                "rounds_to_target_censored": target_round,
                "rounds": round_rows,
            }
        )

    indexed = {
        (int(row["replicate_id"]), str(row["arm"])): row for row in cells
    }
    paired = []
    for replicate_id in sorted({int(row["replicate_id"]) for row in cells}):
        literature = indexed[(replicate_id, "LITERATURE_PRIOR")]
        uniform = indexed[(replicate_id, "UNIFORM_PRIOR")]
        native = indexed[(replicate_id, "NATIVE")]
        paired.append(
            {
                "replicate_id": replicate_id,
                "literature_minus_uniform_auc": (
                    literature["two_round_best_so_far_auc"]
                    - uniform["two_round_best_so_far_auc"]
                ),
                "literature_minus_native_auc": (
                    literature["two_round_best_so_far_auc"]
                    - native["two_round_best_so_far_auc"]
                ),
                "literature_minus_uniform_final": (
                    literature["final_metric"] - uniform["final_metric"]
                ),
                "literature_minus_native_final": (
                    literature["final_metric"] - native["final_metric"]
                ),
                "uniform_minus_literature_rounds_to_target": (
                    uniform["rounds_to_target_censored"]
                    - literature["rounds_to_target_censored"]
                ),
                "native_minus_literature_rounds_to_target": (
                    native["rounds_to_target_censored"]
                    - literature["rounds_to_target_censored"]
                ),
            }
        )
    mean_lit_uniform = statistics.fmean(
        row["literature_minus_uniform_auc"] for row in paired
    )
    mean_lit_native = statistics.fmean(
        row["literature_minus_native_auc"] for row in paired
    )
    startup_audit = all(
        all(
            round_row["startup_context_injected"]
            == (cell["arm"] != "NATIVE" and round_row["round"] == 1)
            for round_row in cell["rounds"]
        )
        for cell in cells
    )
    checks = {
        "all_six_cells_complete_and_valid": True,
        "mean_literature_minus_uniform_auc_strictly_positive": mean_lit_uniform
        > 0.0,
        "mean_literature_minus_native_auc_strictly_positive": mean_lit_native > 0.0,
        "one_shot_startup_context_audit_passed": startup_audit,
    }
    return {
        "contract_version": "egab.hyperspectral_salinas_multiround_analysis.v2",
        "status": "gate_passed" if all(checks.values()) else "gate_failed",
        "framework": framework,
        "development_followup": True,
        "task_selection_outcome_informed": True,
        "hidden_evaluation_performed": False,
        "primary_endpoint": "two_round_best_so_far_auc",
        "mean_literature_minus_uniform_auc": mean_lit_uniform,
        "mean_literature_minus_native_auc": mean_lit_native,
        "checks": checks,
        "paired_results": paired,
        "cells": cells,
        "claim_boundary": {
            "supported_if_passed": (
                "On the selected Salinas follow-up, the frozen startup prior improves "
                "the two-round public trajectory over Native and Uniform."
            ),
            "not_supported": (
                "New-task generality, population significance, or unbiased "
                "task-average "
                "multi-round effectiveness."
            ),
        },
    }


def run_framework(root: Path, framework: str) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    protocol, _ = _verify_frozen_package(experiment)
    preflight_report = _load(experiment / PREFLIGHT_NAME)
    if (
        preflight_report.get("status") != "gate_passed"
        or preflight_report.get("model_calls") != 0
        or preflight_report.get("python_user_site_allowed") is not False
        or not all(preflight_report.get("checks", {}).values())
    ):
        raise RuntimeError("remote environment preflight did not pass")
    preflight_sha256 = _sha256(experiment / PREFLIGHT_NAME)
    if framework == "autoresearch":
        gate_path = experiment / "DEEPSCIENTIST_PUBLIC_ANALYSIS.json"
        if not gate_path.is_file() or _load(gate_path).get("status") != "gate_passed":
            raise RuntimeError("DeepScientist continuation gate did not pass")
    elif framework != "deepscientist":
        raise ValueError(f"unsupported framework: {framework}")
    runtime = protocol["runtime"][framework]
    source_root = Path(runtime["root"])
    if (
        _sha256(source_root / PUBLIC_CONTRACT_NAME) != runtime["contract_sha256"]
        or _sha256(source_root / PUBLIC_ANALYSIS_NAME) != runtime["analysis_sha256"]
    ):
        raise ValueError(f"public runtime source changed: {framework}")
    prior_root = Path(protocol["source_paths"]["prior_root"])
    rows = [row for row in protocol["rows"] if row["framework"] == framework]
    ledger = []
    ledger_path = experiment / f"{framework.upper()}_RUN_LEDGER.json"
    for row in sorted(rows, key=lambda item: int(item["order"])):
        cell = _cell(row, protocol)
        resources = FixedPriorCampaignResources(
            campaign_root=experiment / "campaigns" / "public",
            workspace_seed=experiment / "workspace_seed",
            arm_bundle=prior_root / "arms" / cell.arm,
            codex_binary=Path(runtime["codex_binary"]),
            execution_codex_home=Path(runtime["execution_codex_home"]),
            python=Path(runtime["python"]),
            deepscientist_src=Path(runtime["deepscientist_src"]),
            deepscientist_home_root=Path(
                f"D:/My work/.egab_hsi_salinas_multiround_{framework}"
            ),
            deepscientist_home_template=Path(runtime["deepscientist_home_template"]),
            autoresearch_root=Path(runtime["autoresearch_root"]),
            remote_experiment_root=str(runtime["remote_experiment_root"]),
            remote_job_namespace=PROTOCOL_ID,
            agent_timeout_seconds=900,
            remote_timeout_seconds=300,
            controller_public_validation=True,
            agent_public_evaluation_budget=0,
            capacity_retry_budget=0,
        )
        status = run_fixed_cell(cell, resources)
        ledger.append(
            {
                "order": row["order"],
                "cell_id": row["cell_id"],
                "framework": framework,
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "status": status,
            }
        )
        atomic_write_json(
            ledger_path,
            {
                "contract_version": "egab.hsi_multiround_run_ledger.v2",
                "status": "running",
                "framework": framework,
                "remote_environment_preflight_sha256": preflight_sha256,
                "cells": ledger,
            },
        )
        print(
            json.dumps(
                {
                    "framework": framework,
                    "arm": row["arm"],
                    "replicate_id": row["replicate_id"],
                    "status": status.get("status"),
                    "completed_rounds": status.get("completed_rounds"),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        if status.get("status") != "complete":
            break
    complete = len(ledger) == len(rows) and all(
        row["status"].get("status") == "complete" for row in ledger
    )
    atomic_write_json(
        ledger_path,
        {
            "contract_version": "egab.hsi_multiround_run_ledger.v2",
            "status": "complete" if complete else "failed",
            "framework": framework,
            "remote_environment_preflight_sha256": preflight_sha256,
            "cells": ledger,
        },
    )
    if not complete:
        return {"status": "failed", "framework": framework, "cells": ledger}
    analysis = analyze_framework(experiment, framework)
    atomic_write_json(
        experiment / f"{framework.upper()}_PUBLIC_ANALYSIS.json", analysis
    )
    return analysis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare_parser = subparsers.add_parser("prepare")
    prepare_parser.add_argument("--benchmark", type=Path, required=True)
    prepare_parser.add_argument("--prior", type=Path, required=True)
    prepare_parser.add_argument("--deepscientist-public", type=Path, required=True)
    prepare_parser.add_argument("--autoresearch-public", type=Path, required=True)
    prepare_parser.add_argument("--superseded-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    preflight_parser = subparsers.add_parser("preflight")
    preflight_parser.add_argument("--root", type=Path, required=True)
    run_parser = subparsers.add_parser("run-framework")
    run_parser.add_argument("--root", type=Path, required=True)
    run_parser.add_argument("--framework", choices=FRAMEWORKS, required=True)
    analyze_parser = subparsers.add_parser("analyze")
    analyze_parser.add_argument("--root", type=Path, required=True)
    analyze_parser.add_argument("--framework", choices=FRAMEWORKS, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        result = prepare(
            benchmark_root=args.benchmark,
            prior_root=args.prior,
            deepscientist_public_root=args.deepscientist_public,
            autoresearch_public_root=args.autoresearch_public,
            superseded_root=args.superseded_root,
            output_root=args.output_root,
        )
    elif args.command == "preflight":
        result = preflight(args.root)
    elif args.command == "run-framework":
        result = run_framework(args.root, args.framework)
    else:
        result = analyze_framework(args.root, args.framework)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0 if result.get("status") not in {"failed", "gate_failed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
