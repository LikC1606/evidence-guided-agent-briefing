#!/usr/bin/env python3
"""Freeze, run, and analyze a fresh-GNW two-round prior experiment."""

from __future__ import annotations

import argparse
import copy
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

from scripts import run_fixed_prior_campaign as fixed_campaign
from scripts import task_prior_remote_controller as remote_controller
from scripts.build_gnw_fresh_prior import (
    EXPECTED_LITERATURE_PROBABILITY,
    FACTOR_ID,
    TASK_ID,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.startup_belief import _predictive_draw
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-gnw-fresh-multiround-v3"
SUPERSEDED_PROTOCOL_ID = "egab-gnw-fresh-multiround-v2"
TASK_PROTOCOL_ID = "egab-gnw-fresh-multiround-task-v1"
REMOTE_EXPERIMENT_ROOT = "/workspace/air/egab_runs/gnw_fresh_multiround_v3_20260731"
TASK_PROTOCOL_NAME = "GNW_FRESH_MULTIROUND_TASK_PROTOCOL.json"
PROTOCOL_NAME = "GNW_FRESH_MULTIROUND_PROTOCOL.json"
BUILD_NAME = "GNW_FRESH_MULTIROUND_BUILD.json"
DEPLOYMENT_NAME = "REMOTE_DEPLOYMENT.json"
PREFLIGHT_NAME = "REMOTE_ENVIRONMENT_PREFLIGHT.json"
DS_SOURCE_CONTRACT = "DEEPSCIENTIST_STATE_V2_CONTRACT.json"
AR_SOURCE_CONTRACT = "AUTORESEARCH_STATE_V2_REPLICATION_CONTRACT.json"
ARMS = ("NATIVE", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
FRAMEWORKS = ("deepscientist", "autoresearch")
ROUNDS = 2
REPLICATES = 2
TARGET_DELTA = 0.01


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


def _first_unused_reserve(
    slot: dict[str, Any], *, used_seeds: set[int]
) -> tuple[int, int]:
    seeds = slot.get("reserve_random_seeds")
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("GNW reserve slot has no seeds")
    for index, value in enumerate(seeds, start=1):
        seed = int(value)
        if seed not in used_seeds:
            return index, seed
    raise ValueError(f"all GNW reserves are consumed: {slot.get('case_id')}")


def freeze_task_protocol(
    *,
    source_protocol_path: Path,
    hidden_plan_path: Path,
    hidden_manifest_path: Path,
    output: Path,
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_path = source_protocol_path.expanduser().resolve()
    plan_path = hidden_plan_path.expanduser().resolve()
    manifest_path = hidden_manifest_path.expanduser().resolve()
    source = _load(source_path)
    plan = _load(plan_path)
    manifest = _load(manifest_path)
    if (
        source.get("contract_version") != "egab.gnw_fresh_fixed_prior_protocol.v1"
        or source.get("status")
        != "scientific_protocol_frozen_before_formal_target_generation"
        or plan.get("contract_version") != "egab.gnw_fresh_state_hidden_plan.v2"
        or manifest.get("contract_version") != "egab.gnw_fresh_hidden_build.v2"
        or manifest.get("metrics_computed") is not False
        or manifest.get("model_calls") != 0
    ):
        raise ValueError("invalid frozen GNW source protocol or reserve record")
    slots = plan.get("case_slots")
    cases = manifest.get("cases")
    if not isinstance(slots, list) or len(slots) != 3:
        raise ValueError("GNW hidden reserve plan changed")
    if not isinstance(cases, list) or len(cases) != 3:
        raise ValueError("GNW hidden manifest changed")
    used_seeds = {int(row["random_seed"]) for row in cases}
    selected = []
    for source_slot, case_id, role in (
        (slots[0], "case-001", "excluded_feasibility"),
        (slots[1], "case-002", "public_development"),
    ):
        reserve_index, seed = _first_unused_reserve(source_slot, used_seeds=used_seeds)
        selected.append(
            {
                "case_id": case_id,
                "role": role,
                "source_network": str(source_slot["source_network"]),
                "random_seed": seed,
                "source_reserve_slot": str(source_slot["case_id"]),
                "source_reserve_index": reserve_index,
            }
        )
        used_seeds.add(seed)

    protocol = copy.deepcopy(source)
    protocol["protocol_id"] = TASK_PROTOCOL_ID
    protocol["formal_cases"] = [
        {key: row[key] for key in ("case_id", "role", "source_network", "random_seed")}
        for row in selected
    ]
    protocol["arms"] = list(ARMS)
    protocol["agent_protocol"]["framework_order"] = list(FRAMEWORKS)
    protocol["agent_protocol"]["replicates_per_framework"] = REPLICATES
    protocol["agent_protocol"]["rounds_per_cell"] = ROUNDS
    protocol["endpoints"] = {
        "primary": (
            "mean accepted-incumbent AUPRC over two rounds, Literature minus "
            "Uniform and Literature minus Native"
        ),
        "secondary": [
            "round-2 accepted incumbent AUPRC",
            "rounds to starter-plus-0.01 AUPRC",
            "raw candidate AUPRC by round",
        ],
    }
    protocol["gates"] = {
        "deepscientist_to_autoresearch": [
            "all six cells and twelve rounds complete and valid",
            "mean Literature-minus-Uniform accepted-incumbent AUC is positive",
            "mean Literature-minus-Native accepted-incumbent AUC is positive",
            "startup prior is exposed only in round one",
        ],
        "final_success": ["the same gate passes independently in both frameworks"],
    }
    protocol["fresh_multiround_selection"] = {
        "status": "frozen_before_target_generation",
        "selection_rule": (
            "Use the first reserve seed in each selected yeast/ecoli slot that "
            "was not generated by the frozen GNW hidden-confirmatory build."
        ),
        "selection_inputs_exclude_target_outcomes": True,
        "selected_cases": selected,
        "source_protocol_sha256": _sha256(source_path),
        "hidden_plan_sha256": _sha256(plan_path),
        "hidden_manifest_sha256": _sha256(manifest_path),
        "previously_generated_seeds": sorted(int(row["random_seed"]) for row in cases),
    }
    atomic_write_json(destination, protocol)
    return protocol


def _stratum(draw: float) -> str:
    if draw < 0.5:
        return "shared_true"
    if draw < EXPECTED_LITERATURE_PROBABILITY:
        return "literature_only_true"
    return "shared_false"


def select_fresh_discordant_replicates(
    *, framework: str, used_replicates: set[int]
) -> list[dict[str, Any]]:
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    selected = []
    for replicate_id in range(1, 100_001):
        if replicate_id in used_replicates:
            continue
        startup_seed = fixed_startup_seed(TASK_ID, framework, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=TASK_ID, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = _stratum(draw)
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
    raise ValueError(f"unable to select fresh GNW discordant pairs: {framework}")


def _runtime_source(root: Path, contract_name: str, framework: str) -> dict[str, Any]:
    contract_path = root / contract_name
    contract = _load(contract_path)
    if (
        contract.get("model") != "gpt-5.6-terra"
        or contract.get("reasoning_effort") != "medium"
        or not isinstance(contract.get("rows"), list)
        or {str(row.get("framework")) for row in contract["rows"]} != {framework}
    ):
        raise ValueError(f"invalid GNW runtime source: {framework}")
    return {
        "root": str(root),
        "contract_name": contract_name,
        "contract_sha256": _sha256(contract_path),
        "used_replicates": sorted(
            {int(row["replicate_id"]) for row in contract["rows"]}
        ),
        "codex_binary": contract["codex_binary"],
        "execution_codex_home": contract["execution_codex_home"],
        "python": contract["python"],
        "deepscientist_src": contract["deepscientist_src"],
        "deepscientist_home_template": contract["deepscientist_home_template"],
        "autoresearch_root": contract["autoresearch_root"],
    }


def _starter_calibration(
    failed_preflight: dict[str, Any],
    *,
    expected_local_starter: float,
    expected_evaluator_sha256: str,
) -> float:
    checks = failed_preflight.get("checks")
    attempts = failed_preflight.get("attempts")
    if (
        failed_preflight.get("contract_version")
        != "egab.gnw_fresh_multiround_preflight.v1"
        or failed_preflight.get("status") != "gate_failed"
        or failed_preflight.get("model_calls") != 0
        or failed_preflight.get("automatic_retry") is not False
        or failed_preflight.get("python_user_site_allowed") is not False
        or not math.isclose(
            float(failed_preflight.get("expected_starter_metric", math.nan)),
            expected_local_starter,
            rel_tol=0.0,
            abs_tol=1e-15,
        )
        or not isinstance(checks, dict)
        or checks.get("starter_metric_exactly_reproduced_twice") is not False
        or any(
            checks.get(name) is not True
            for name in (
                "dependency_probe_passed",
                "user_site_isolated",
                "two_evaluations_completed",
                "both_metrics_valid",
            )
        )
        or not isinstance(attempts, list)
        or len(attempts) != 2
        or any(not isinstance(row, dict) for row in attempts)
    ):
        raise ValueError("superseded preflight is not a baseline-only mismatch")
    metrics = [row.get("metrics") for row in attempts]
    if any(
        not isinstance(attempt, dict)
        or attempt.get("attempt") != index
        or attempt.get("return_code") != 0
        or not isinstance(metric, dict)
        or metric.get("status") != "ok"
        or metric.get("task_id") != TASK_ID
        or metric.get("evaluator_sha256") != expected_evaluator_sha256
        for index, (attempt, metric) in enumerate(zip(attempts, metrics), start=1)
    ):
        raise ValueError("superseded preflight lacks two valid starter metrics")
    values = [float(row["auprc"]) for row in metrics]
    if (
        not all(math.isfinite(value) for value in values)
        or values[0] != values[1]
        or math.isclose(values[0], expected_local_starter, rel_tol=0.0, abs_tol=1e-15)
    ):
        raise ValueError("remote starter calibration is not deterministic")
    return values[0]


def prepare(
    *,
    benchmark_root: Path,
    prior_root: Path,
    task_protocol_path: Path,
    deepscientist_source_root: Path,
    autoresearch_source_root: Path,
    superseded_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    benchmark = benchmark_root.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    task_protocol_file = task_protocol_path.expanduser().resolve()
    destination = output_root.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    benchmark_manifest = _load(benchmark / "build_manifest.json")
    prior_manifest = _load(prior / "build_manifest.json")
    task_protocol = _load(task_protocol_file)
    if (
        benchmark_manifest.get("status") != "ready_for_prior_package"
        or benchmark_manifest.get("task_id") != TASK_ID
        or benchmark_manifest.get("protocol_id") != TASK_PROTOCOL_ID
        or benchmark_manifest.get("protocol_sha256") != _sha256(task_protocol_file)
        or benchmark_manifest.get("hidden_cases_generated") is not False
        or prior_manifest.get("task_id") != TASK_ID
        or prior_manifest.get("status") != "ready_for_public_development_repair"
        or prior_manifest.get("online_prior_update") is not False
        or task_protocol.get("fresh_multiround_selection", {}).get("status")
        != "frozen_before_target_generation"
    ):
        raise ValueError("invalid fresh-GNW benchmark, prior, or task protocol")
    for arm in ARMS:
        if not (prior / "arms" / arm / "arm_manifest.json").is_file():
            raise ValueError(f"missing frozen GNW arm: {arm}")

    runtime = {
        "deepscientist": _runtime_source(
            deepscientist_source_root.expanduser().resolve(),
            DS_SOURCE_CONTRACT,
            "deepscientist",
        ),
        "autoresearch": _runtime_source(
            autoresearch_source_root.expanduser().resolve(),
            AR_SOURCE_CONTRACT,
            "autoresearch",
        ),
    }
    local_starter = float(benchmark_manifest["baseline_metric"]["auprc"])
    evaluator_sha256 = str(benchmark_manifest["evaluator_sha256"])
    superseded = superseded_root.expanduser().resolve()
    superseded_protocol = _load(superseded / PROTOCOL_NAME)
    superseded_build = _load(superseded / BUILD_NAME)
    superseded_deployment = _load(superseded / DEPLOYMENT_NAME)
    superseded_preflight = _load(superseded / PREFLIGHT_NAME)
    if (
        superseded_protocol.get("protocol_id") != SUPERSEDED_PROTOCOL_ID
        or superseded_build.get("status") != "awaiting_remote_deployment"
        or superseded_build.get("model_calls") != 0
        or superseded_deployment.get("status") != "ok"
        or (superseded / "DEEPSCIENTIST_RUN_LEDGER.json").exists()
        or (superseded / "AUTORESEARCH_RUN_LEDGER.json").exists()
    ):
        raise ValueError("invalid superseded fresh-GNW preflight block")
    calibrated_starter = _starter_calibration(
        superseded_preflight,
        expected_local_starter=local_starter,
        expected_evaluator_sha256=evaluator_sha256,
    )
    superseded_replicates = {
        framework: {
            int(row["replicate_id"])
            for row in superseded_protocol["rows"]
            if row["framework"] == framework
        }
        for framework in FRAMEWORKS
    }
    selected = {
        framework: select_fresh_discordant_replicates(
            framework=framework,
            used_replicates=(
                set(runtime[framework]["used_replicates"])
                | superseded_replicates[framework]
            ),
        )
        for framework in FRAMEWORKS
    }

    workspace = destination / "workspace_seed"
    shutil.copytree(benchmark / "agent_seed", workspace)
    task_contract_path = workspace / "task_contract.json"
    task_contract = _load(task_contract_path)
    task_contract["round_budget"] = ROUNDS
    task_contract[
        "budget"
    ] = "Two rounds; one controller evaluation per round; 60 CPU seconds per case."
    atomic_write_json(task_contract_path, task_contract)

    rows = []
    order = 1
    arm_orders = (
        ("NATIVE", "UNIFORM_PRIOR", "LITERATURE_PRIOR"),
        ("LITERATURE_PRIOR", "NATIVE", "UNIFORM_PRIOR"),
    )
    for framework in FRAMEWORKS:
        for replicate, arm_order in zip(selected[framework], arm_orders, strict=True):
            for arm in arm_order:
                replicate_id = int(replicate["replicate_id"])
                rows.append(
                    {
                        **replicate,
                        "order": order,
                        "cell_id": (
                            f"{PROTOCOL_ID}|public|{TASK_ID}|{framework}|{arm}|"
                            f"replicate_id={replicate_id}|rounds={ROUNDS}|attempt=1"
                        ),
                        "arm": arm,
                        "rounds": ROUNDS,
                    }
                )
                order += 1

    baseline = calibrated_starter
    protocol = {
        "contract_version": "egab.gnw_fresh_multiround.v1",
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_remote_deployment",
        "research_question": (
            "On an outcome-unseen fresh GNW network, does a literature-derived "
            "startup state improve two-round open research trajectories over "
            "matched Native and Uniform controls?"
        ),
        "evidence_role": "prospective_fresh_target_multiround_block",
        "benchmark_family_selected_after_prior_gnw_results": True,
        "target_treatment_outcomes_seen_before_freeze": False,
        "starter_baseline_seen_before_freeze": True,
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "rounds_per_cell": ROUNDS,
        "replicates_per_framework": REPLICATES,
        "planned_cells": len(rows),
        "planned_agent_rounds": len(rows) * ROUNDS,
        "planned_model_invocations": len(rows) * ROUNDS * 2,
        "task_id": TASK_ID,
        "metric": "public AUPRC",
        "metric_direction": "increase",
        "starter_metric": baseline,
        "target_metric": baseline + TARGET_DELTA,
        "primary_endpoint": "two_round_accepted_incumbent_auc",
        "startup_prior_exposed_rounds": [1],
        "online_prior_update": False,
        "proposal_space": "open",
        "candidate_set_used": False,
        "controller_reranking_used": False,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "remote_python_user_site_allowed": False,
        "continuation_gate": {
            "all_six_cells_and_twelve_rounds_complete_and_valid": True,
            "mean_literature_minus_uniform_auc_strictly_positive": True,
            "mean_literature_minus_native_auc_strictly_positive": True,
            "one_shot_startup_context_audit_passed": True,
            "decision_if_deepscientist_passes": "continue_once_to_autoresearch",
            "decision_if_deepscientist_fails": "stop_and_report",
        },
        "fresh_discordant_selection_rule": (
            "Within each framework exclude every prior GNW sampled-state replicate "
            "ID and every ID frozen in the superseded zero-model v2 block, then "
            "freeze the first two remaining IDs whose private common draw is in "
            "[0.5, 12/13). No new target outcome enters this selection."
        ),
        "supersedes": {
            "root": str(superseded),
            "protocol_id": SUPERSEDED_PROTOCOL_ID,
            "reason": "local_and_remote_numeric_stacks_produced_distinct_starter_scores",
            "model_calls": 0,
            "treatment_cells_started": 0,
            "protocol_sha256": _sha256(superseded / PROTOCOL_NAME),
            "build_sha256": _sha256(superseded / BUILD_NAME),
            "deployment_sha256": _sha256(superseded / DEPLOYMENT_NAME),
            "preflight_sha256": _sha256(superseded / PREFLIGHT_NAME),
            "excluded_replicates": {
                framework: sorted(values)
                for framework, values in superseded_replicates.items()
            },
        },
        "starter_calibration": {
            "status": "frozen_from_two_deterministic_zero_model_remote_replays",
            "local_builder_auprc": local_starter,
            "remote_execution_auprc": calibrated_starter,
            "absolute_difference": abs(calibrated_starter - local_starter),
            "source_preflight_sha256": _sha256(superseded / PREFLIGHT_NAME),
            "source_preflight_model_calls": 0,
            "source_preflight_treatment_cells": 0,
            "remote_dependency_identity": superseded_preflight["dependency_probe"][
                "identity"
            ],
        },
        "rows": rows,
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "source_paths": {
            "benchmark_root": str(benchmark),
            "prior_root": str(prior),
            "task_protocol": str(task_protocol_file),
        },
        "source_hashes": {
            "runner": _sha256(Path(__file__)),
            "fixed_prior_campaign": _sha256(Path(fixed_campaign.__file__)),
            "remote_controller": _sha256(Path(remote_controller.__file__)),
            "benchmark_manifest": _sha256(benchmark / "build_manifest.json"),
            "prior_manifest": _sha256(prior / "build_manifest.json"),
            "task_protocol": _sha256(task_protocol_file),
            "frozen_workspace": _tree_sha256(workspace),
            "arms": {arm: _tree_sha256(prior / "arms" / arm) for arm in ARMS},
        },
        "runtime": runtime,
    }
    atomic_write_json(destination / PROTOCOL_NAME, protocol)
    build = {
        "contract_version": "egab.gnw_fresh_multiround_build.v1",
        "status": "awaiting_remote_deployment",
        "protocol_sha256": _sha256(destination / PROTOCOL_NAME),
        "workspace_sha256": _tree_sha256(workspace),
        "selected_replicates": selected,
        "target_treatment_outcomes_seen_before_freeze": False,
        "starter_baseline_seen_before_freeze": True,
        "model_calls": 0,
    }
    atomic_write_json(destination / BUILD_NAME, build)
    return build


def _verify_frozen(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    protocol = _load(root / PROTOCOL_NAME)
    build = _load(root / BUILD_NAME)
    if build.get("protocol_sha256") != _sha256(root / PROTOCOL_NAME):
        raise ValueError("fresh-GNW multi-round protocol changed after freeze")
    for key, path in {
        "runner": Path(__file__),
        "fixed_prior_campaign": Path(fixed_campaign.__file__),
        "remote_controller": Path(remote_controller.__file__),
    }.items():
        if protocol["source_hashes"].get(key) != _sha256(path):
            raise ValueError(f"fresh-GNW multi-round code changed: {key}")
    if protocol["source_hashes"].get("frozen_workspace") != _tree_sha256(
        root / "workspace_seed"
    ):
        raise ValueError("fresh-GNW multi-round workspace changed")
    prior = Path(protocol["source_paths"]["prior_root"])
    for arm in ARMS:
        if protocol["source_hashes"]["arms"].get(arm) != _tree_sha256(
            prior / "arms" / arm
        ):
            raise ValueError(f"fresh-GNW multi-round arm changed: {arm}")
    return protocol, build


def _validate_deployment(root: Path, protocol: dict[str, Any]) -> dict[str, Any]:
    report = _load(root / DEPLOYMENT_NAME)
    if (
        report.get("status") != "ok"
        or report.get("task_id") != TASK_ID
        or report.get("remote_experiment_root") != REMOTE_EXPERIMENT_ROOT
        or report.get("owner_read_only") is not True
    ):
        raise ValueError("fresh-GNW remote deployment is invalid")
    benchmark = Path(protocol["source_paths"]["benchmark_root"])
    expected = {
        path.relative_to(benchmark).as_posix(): _sha256(path)
        for root_name in ("agent_seed", "owner_eval")
        for path in sorted((benchmark / root_name).rglob("*"))
        if path.is_file()
    }
    observed = {str(row["path"]): str(row["sha256"]) for row in report["files"]}
    if observed != expected:
        raise ValueError("fresh-GNW deployed snapshot differs from local benchmark")
    return report


def preflight(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    protocol, build = _verify_frozen(experiment)
    if build.get("status") != "awaiting_remote_deployment":
        raise ValueError("unexpected fresh-GNW multi-round build state")
    _validate_deployment(experiment, protocol)
    output = experiment / PREFLIGHT_NAME
    if output.exists():
        raise FileExistsError(output)
    snapshot = f"{REMOTE_EXPERIMENT_ROOT}/snapshots/{TASK_ID}"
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
                f"{REMOTE_EXPERIMENT_ROOT}/preflight/{PROTOCOL_ID}/round-{index:03d}"
            )
            arguments = [
                "python3",
                f"{owner}/launcher.py",
                "--task-id",
                TASK_ID,
                "--phase",
                "smoke",
                "--experiment-root",
                REMOTE_EXPERIMENT_ROOT,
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
                ]
            )
            result = remote_controller._run(target, command, timeout=300)
            metrics = (
                json.loads(result["stdout"]) if result.get("return_code") == 0 else None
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
    evaluator_hash = str(
        _load(Path(protocol["source_paths"]["benchmark_root"]) / "build_manifest.json")[
            "evaluator_sha256"
        ]
    )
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
            and math.isclose(
                float(row["metrics"].get("auprc", math.nan)),
                expected_metric,
                rel_tol=0.0,
                abs_tol=1e-15,
            )
            for row in attempts
        ),
        "both_metrics_valid": len(attempts) == 2
        and all(
            isinstance(row["metrics"], dict)
            and row["metrics"].get("status") == "ok"
            and row["metrics"].get("evaluator_sha256") == evaluator_hash
            for row in attempts
        ),
    }
    report = {
        "contract_version": "egab.gnw_fresh_multiround_preflight.v1",
        "status": "gate_passed" if all(checks.values()) else "gate_failed",
        "model_calls": 0,
        "automatic_retry": False,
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
    atomic_write_json(output, report)
    return report


def _cell(row: dict[str, Any], protocol: dict[str, Any]) -> FixedPriorCell:
    benchmark = _load(
        Path(protocol["source_paths"]["benchmark_root"]) / "build_manifest.json"
    )
    return FixedPriorCell(
        cell_id=str(row["cell_id"]),
        task_id=TASK_ID,
        framework=str(row["framework"]),
        arm=str(row["arm"]),
        seed=int(row["replicate_id"]),
        rounds=ROUNDS,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="auprc",
        baseline_metric=float(protocol["starter_metric"]),
        evaluator_sha256=str(benchmark["evaluator_sha256"]),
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
        raise ValueError(f"invalid GNW round artifacts: {cell_root}/{round_index}")
    expected_startup = arm != "NATIVE" and round_index == 1
    if agent.get("startup_context_injected") is not expected_startup:
        raise ValueError(f"GNW startup timing changed: {cell_root}/{round_index}")
    if agent.get("online_prior_update") is not False:
        raise ValueError(f"GNW online prior update detected: {cell_root}/{round_index}")
    hypothesis = _load(frozen / "scientific_hypothesis.json")
    return {
        "round": round_index,
        "hypothesis_id": hypothesis.get("hypothesis_id"),
        "statement": hypothesis.get("statement"),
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
    protocol, _ = _verify_frozen(experiment)
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    rows = [row for row in protocol["rows"] if row["framework"] == framework]
    if len(rows) != len(ARMS) * REPLICATES:
        raise ValueError(f"incomplete fresh-GNW rows: {framework}")
    cells = []
    for row in sorted(rows, key=lambda item: int(item["order"])):
        cell_root = _cell_root(experiment, str(row["cell_id"]))
        status = _load(cell_root / "cell_status.json")
        if status.get("status") != "complete" or status.get("completed_rounds") != [
            1,
            2,
        ]:
            raise ValueError(f"incomplete fresh-GNW cell: {cell_root}")
        rounds = [_round_row(cell_root, index, str(row["arm"])) for index in (1, 2)]
        accepted_auc = statistics.fmean(item["final_metric"] for item in rounds)
        target_round = next(
            (
                item["round"]
                for item in rounds
                if item["final_metric"] >= float(protocol["target_metric"])
            ),
            ROUNDS + 1,
        )
        cells.append(
            {
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "stratum": row["stratum"],
                "two_round_accepted_incumbent_auc": accepted_auc,
                "final_metric": rounds[-1]["final_metric"],
                "rounds_to_target_censored": target_round,
                "rounds": rounds,
            }
        )
    indexed = {(int(row["replicate_id"]), str(row["arm"])): row for row in cells}
    pairs = []
    for replicate_id in sorted({int(row["replicate_id"]) for row in cells}):
        literature = indexed[(replicate_id, "LITERATURE_PRIOR")]
        uniform = indexed[(replicate_id, "UNIFORM_PRIOR")]
        native = indexed[(replicate_id, "NATIVE")]
        pairs.append(
            {
                "replicate_id": replicate_id,
                "literature_minus_uniform_auc": (
                    literature["two_round_accepted_incumbent_auc"]
                    - uniform["two_round_accepted_incumbent_auc"]
                ),
                "literature_minus_native_auc": (
                    literature["two_round_accepted_incumbent_auc"]
                    - native["two_round_accepted_incumbent_auc"]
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
    mean_lu = statistics.fmean(row["literature_minus_uniform_auc"] for row in pairs)
    mean_ln = statistics.fmean(row["literature_minus_native_auc"] for row in pairs)
    startup_audit = all(
        all(
            round_row["startup_context_injected"]
            == (cell["arm"] != "NATIVE" and round_row["round"] == 1)
            for round_row in cell["rounds"]
        )
        for cell in cells
    )
    checks = {
        "all_six_cells_and_twelve_rounds_complete_and_valid": True,
        "mean_literature_minus_uniform_auc_strictly_positive": mean_lu > 0.0,
        "mean_literature_minus_native_auc_strictly_positive": mean_ln > 0.0,
        "one_shot_startup_context_audit_passed": startup_audit,
    }
    return {
        "contract_version": "egab.gnw_fresh_multiround_analysis.v1",
        "status": "gate_passed" if all(checks.values()) else "gate_failed",
        "framework": framework,
        "prospective_fresh_target": True,
        "benchmark_family_selected_after_prior_positive_results": True,
        "hidden_evaluation_performed": False,
        "primary_endpoint": "two_round_accepted_incumbent_auc",
        "mean_literature_minus_uniform_auc": mean_lu,
        "mean_literature_minus_native_auc": mean_ln,
        "checks": checks,
        "paired_results": pairs,
        "cells": cells,
        "claim_boundary": {
            "supported_if_passed": (
                "Within the previously selected GNW family, the frozen startup prior "
                "improves a prospectively generated fresh target's two-round public "
                "trajectory over Native and Uniform in this framework."
            ),
            "not_supported": (
                "Unbiased cross-benchmark generality, population significance, or "
                "universal multi-round effectiveness."
            ),
        },
    }


def run_framework(root: Path, framework: str) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    protocol, _ = _verify_frozen(experiment)
    _validate_deployment(experiment, protocol)
    preflight_report = _load(experiment / PREFLIGHT_NAME)
    if (
        preflight_report.get("status") != "gate_passed"
        or preflight_report.get("model_calls") != 0
        or preflight_report.get("python_user_site_allowed") is not False
        or not all(preflight_report.get("checks", {}).values())
    ):
        raise RuntimeError("fresh-GNW remote preflight did not pass")
    if framework == "autoresearch":
        gate = experiment / "DEEPSCIENTIST_PUBLIC_ANALYSIS.json"
        if not gate.is_file() or _load(gate).get("status") != "gate_passed":
            raise RuntimeError("DeepScientist fresh-GNW continuation gate did not pass")
    elif framework != "deepscientist":
        raise ValueError(f"unsupported framework: {framework}")
    runtime = protocol["runtime"][framework]
    source_contract = Path(runtime["root"]) / runtime["contract_name"]
    if _sha256(source_contract) != runtime["contract_sha256"]:
        raise ValueError(f"GNW runtime source changed: {framework}")
    prior = Path(protocol["source_paths"]["prior_root"])
    rows = [row for row in protocol["rows"] if row["framework"] == framework]
    ledger = []
    ledger_path = experiment / f"{framework.upper()}_RUN_LEDGER.json"
    for row in sorted(rows, key=lambda item: int(item["order"])):
        cell = _cell(row, protocol)
        resources = FixedPriorCampaignResources(
            campaign_root=experiment / "campaigns" / "public",
            workspace_seed=experiment / "workspace_seed",
            arm_bundle=prior / "arms" / cell.arm,
            codex_binary=Path(runtime["codex_binary"]),
            execution_codex_home=Path(runtime["execution_codex_home"]),
            python=Path(runtime["python"]),
            deepscientist_src=Path(runtime["deepscientist_src"]),
            deepscientist_home_root=Path(
                f"D:/My work/.egab_gnw_fresh_multiround_{framework}"
            ),
            deepscientist_home_template=Path(runtime["deepscientist_home_template"]),
            autoresearch_root=Path(runtime["autoresearch_root"]),
            remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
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
                "contract_version": "egab.gnw_fresh_multiround_ledger.v1",
                "status": "running",
                "framework": framework,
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
            "contract_version": "egab.gnw_fresh_multiround_ledger.v1",
            "status": "complete" if complete else "failed",
            "framework": framework,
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
    freeze_parser = subparsers.add_parser("freeze-task-protocol")
    freeze_parser.add_argument("--source-protocol", type=Path, required=True)
    freeze_parser.add_argument("--hidden-plan", type=Path, required=True)
    freeze_parser.add_argument("--hidden-manifest", type=Path, required=True)
    freeze_parser.add_argument("--output", type=Path, required=True)
    prepare_parser = subparsers.add_parser("prepare")
    prepare_parser.add_argument("--benchmark", type=Path, required=True)
    prepare_parser.add_argument("--prior", type=Path, required=True)
    prepare_parser.add_argument("--task-protocol", type=Path, required=True)
    prepare_parser.add_argument("--deepscientist-source", type=Path, required=True)
    prepare_parser.add_argument("--autoresearch-source", type=Path, required=True)
    prepare_parser.add_argument("--superseded-root", type=Path, required=True)
    prepare_parser.add_argument("--output", type=Path, required=True)
    preflight_parser = subparsers.add_parser("preflight")
    preflight_parser.add_argument("--root", type=Path, required=True)
    run_parser = subparsers.add_parser("run-framework")
    run_parser.add_argument("--root", type=Path, required=True)
    run_parser.add_argument("--framework", choices=FRAMEWORKS, required=True)
    analyze_parser = subparsers.add_parser("analyze")
    analyze_parser.add_argument("--root", type=Path, required=True)
    analyze_parser.add_argument("--framework", choices=FRAMEWORKS, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze-task-protocol":
        result = freeze_task_protocol(
            source_protocol_path=args.source_protocol,
            hidden_plan_path=args.hidden_plan,
            hidden_manifest_path=args.hidden_manifest,
            output=args.output,
        )
    elif args.command == "prepare":
        result = prepare(
            benchmark_root=args.benchmark,
            prior_root=args.prior,
            task_protocol_path=args.task_protocol,
            deepscientist_source_root=args.deepscientist_source,
            autoresearch_source_root=args.autoresearch_source,
            superseded_root=args.superseded_root,
            output_root=args.output,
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
