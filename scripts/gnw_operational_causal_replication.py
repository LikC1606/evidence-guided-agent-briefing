#!/usr/bin/env python3
"""Freeze and analyze the clean GNW operational-prior causal replication."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import shlex
import shutil
import statistics
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import run_fixed_prior_campaign as fixed_campaign
from scripts import run_fixed_prior_agent_round as fixed_agent
from scripts import task_prior_remote_controller as remote_controller
from scripts.build_gnw_fresh_prior import FACTOR_ID, TASK_ID
from scripts.deploy_heldout_remote_snapshot import deploy as deploy_remote_snapshot
from scripts.evidence_use_contracts import OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT
from scripts.gnw_fresh_multiround import _runtime_source
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.source_bundle_binding import validate_source_bundle_binding
from scripts.startup_belief import _predictive_draw
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-gnw-operational-causal-v1"
TASK_PROTOCOL_ID = "egab-gnw-fresh-operational-causal-task-v1"
ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
FRAMEWORKS = ("deepscientist", "autoresearch")
ROUNDS = 2
INFRASTRUCTURE_CAPACITY_RETRY_BUDGET = 3
INFRASTRUCTURE_CAPACITY_RETRY_BACKOFF_SECONDS = 30.0
MINIMUM_MEAN_EFFECT = 0.01
MINIMUM_SIGN_CONSISTENCY = 0.75
REMOTE_EXPERIMENT_ROOT = (
    "/workspace/air/egab_runs/gnw_operational_causal_v1_20260731"
)
EXECUTION_CONTRACT = "egab.gnw_operational_causal_execution.v1"
EXECUTION_NAME = "GNW_OPERATIONAL_CAUSAL_EXECUTION.json"
BUILD_NAME = "GNW_OPERATIONAL_CAUSAL_BUILD.json"
DEPLOYMENT_NAME = "REMOTE_DEPLOYMENT.json"
PREFLIGHT_NAME = "REMOTE_ENVIRONMENT_PREFLIGHT.json"
DS_SOURCE_CONTRACT = "DEEPSCIENTIST_STATE_V2_CONTRACT.json"
AR_SOURCE_CONTRACT = "AUTORESEARCH_STATE_V2_REPLICATION_CONTRACT.json"
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}
ARM_ORDERS = (
    ARMS,
    ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR", "NATIVE"),
    ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "NATIVE", "EVIDENCE_ONLY"),
    ("LITERATURE_PRIOR", "NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR"),
)


def execution_scope(output_root: Path) -> tuple[str, str, str]:
    destination = output_root.expanduser().resolve()
    execution_id = destination.name
    if re.fullmatch(r"[A-Za-z0-9._-]+", execution_id) is None:
        raise ValueError("operational causal execution ID is unsafe")
    execution_digest = hashlib.sha256(str(destination).encode("utf-8")).hexdigest()
    remote_job_namespace = (
        f"{PROTOCOL_ID}-execution-"
        f"{execution_digest[:16]}"
    )
    return execution_id, remote_job_namespace, execution_digest[:12]


def operational_runtime_source(
    root: Path, contract_name: str, framework: str
) -> dict[str, Any]:
    source = _runtime_source(root, contract_name, framework)
    contract = _load(root / contract_name)
    expected = {
        "fixed_prior_agent_round_sha256": _sha256(Path(fixed_agent.__file__)),
        "open_proposal_skill_sha256": fixed_agent.OPEN_PROPOSAL_SKILL_SHA256,
        "frozen_implementation_skill_sha256": (
            fixed_agent.FROZEN_IMPLEMENTATION_SKILL_SHA256
        ),
    }
    mismatches = [
        key for key, value in expected.items() if contract.get(key) != value
    ]
    if mismatches:
        raise ValueError(
            "operational causal runtime contract is stale: "
            + ", ".join(mismatches)
        )
    return {**source, **expected}
CONTRASTS = {
    "retrieval_value": ("EVIDENCE_ONLY", "NATIVE"),
    "neutral_prior_interface": ("UNIFORM_PRIOR", "EVIDENCE_ONLY"),
    "source_grounded_prior": ("LITERATURE_PRIOR", "UNIFORM_PRIOR"),
    "full_egab": ("LITERATURE_PRIOR", "NATIVE"),
}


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


def _collect_consumed_seeds(records: list[Path]) -> set[int]:
    consumed: set[int] = set()
    for path in records:
        payload = _load(path.expanduser().resolve())
        rows = payload.get("formal_cases", payload.get("cases", []))
        if not isinstance(rows, list):
            raise ValueError(f"consumed seed record has no case rows: {path}")
        for row in rows:
            if isinstance(row, dict) and "random_seed" in row:
                consumed.add(int(row["random_seed"]))
    return consumed


def freeze_fresh_task_protocol(
    *,
    source_protocol_path: Path,
    reserve_plan_path: Path,
    consumed_seed_records: list[Path],
    output: Path,
) -> dict[str, Any]:
    """Select a new target before generation without reopening completed v3."""
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_path = source_protocol_path.expanduser().resolve()
    reserve_path = reserve_plan_path.expanduser().resolve()
    source = _load(source_path)
    reserve = _load(reserve_path)
    if (
        source.get("contract_version") != "egab.gnw_fresh_fixed_prior_protocol.v1"
        or source.get("status")
        != "scientific_protocol_frozen_before_formal_target_generation"
    ):
        raise ValueError("invalid source GNW scientific protocol")
    slots = reserve.get("case_slots")
    if not isinstance(slots, list) or len(slots) < 2:
        raise ValueError("GNW reserve plan must contain at least two slots")
    consumed = _collect_consumed_seeds(consumed_seed_records)
    selected: list[dict[str, object]] = []
    for slot, case_id, role in (
        (slots[0], "case-001", "excluded_feasibility"),
        (slots[1], "case-002", "public_development"),
    ):
        if not isinstance(slot, dict) or not isinstance(slot.get("reserve_random_seeds"), list):
            raise ValueError("GNW reserve slot is invalid")
        candidates = [
            int(value)
            for value in slot["reserve_random_seeds"]
            if int(value) not in consumed
        ]
        if not candidates:
            raise ValueError(f"GNW reserve slot is exhausted: {slot.get('case_id')}")
        seed = candidates[0]
        consumed.add(seed)
        selected.append(
            {
                "case_id": case_id,
                "role": role,
                "source_network": str(slot["source_network"]),
                "random_seed": seed,
            }
        )
    protocol = copy.deepcopy(source)
    protocol["protocol_id"] = TASK_PROTOCOL_ID
    protocol["formal_cases"] = selected
    protocol["arms"] = list(ARMS)
    protocol["agent_protocol"]["framework_order"] = list(FRAMEWORKS)
    protocol["agent_protocol"]["replicates_per_framework"] = sum(
        STRATUM_QUOTAS.values()
    )
    protocol["agent_protocol"]["rounds_per_cell"] = ROUNDS
    protocol["frozen_at_local_date"] = "2026-07-31"
    protocol["research_question"] = (
        "On a newly generated GNW target, what causal contribution comes from "
        "downloaded evidence, a neutral prior interface, and a source-grounded "
        "operational prior during two rounds of open scientific search?"
    )
    protocol["endpoints"] = {
        "primary": "two-round accepted-incumbent public AUPRC mean",
        "retrieval": "paired Evidence Only minus Native trajectory utility",
        "neutral_prior_interface": (
            "paired Uniform Prior minus Evidence Only trajectory utility"
        ),
        "source_grounded_prior": (
            "paired Literature Prior minus Uniform Prior trajectory utility"
        ),
        "full_system": "paired Literature Prior minus Native trajectory utility",
    }
    protocol["gates"] = {
        "minimum_mean_effect": MINIMUM_MEAN_EFFECT,
        "minimum_sign_consistency": MINIMUM_SIGN_CONSISTENCY,
        "minimum_replicates_per_framework": sum(STRATUM_QUOTAS.values()),
        "must_pass_independently_in_each_framework": True,
        "deepscientist_to_autoresearch": (
            "Run AutoResearch only if the complete DeepScientist causal gate passes."
        ),
    }
    protocol["stopping_rules"] = [
        "No target replacement, factor rewrite, threshold change, or automatic retry after any treatment outcome.",
        "A failed DeepScientist gate stops AutoResearch and is reported as a negative result.",
        "The excluded feasibility case cannot enter efficacy analysis.",
    ]
    protocol["claim_boundary"] = (
        "The protocol identifies task-start evidence and prior effects on one fresh "
        "GNW public target. It does not establish cross-benchmark generality."
    )
    protocol.pop("prompt_fidelity_gate", None)
    protocol["fresh_causal_selection"] = {
        "status": "frozen_before_target_generation",
        "selection_uses_target_outcomes": False,
        "selection_uses_treatment_outcomes": False,
        "consumed_seed_records": [str(path.expanduser().resolve()) for path in consumed_seed_records],
        "source_protocol_sha256": _sha256(source_path),
        "reserve_plan_sha256": _sha256(reserve_path),
        "selected_cases": selected,
    }
    atomic_write_json(destination, protocol)
    return protocol


def stratum_probabilities(literature_probability: float) -> dict[str, float]:
    if not 0.5 < literature_probability < 1.0:
        raise ValueError("literature probability must be in (0.5, 1)")
    return {
        "shared_true": 0.5,
        "literature_only_true": literature_probability - 0.5,
        "shared_false": 1.0 - literature_probability,
    }


def select_replicates(
    *, framework: str, literature_probability: float, excluded: set[int] | None = None
) -> list[dict[str, object]]:
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    excluded_ids = excluded or set()
    counts = {name: 0 for name in STRATUM_QUOTAS}
    selected: list[dict[str, object]] = []
    for replicate_id in range(1, 100_001):
        if replicate_id in excluded_ids:
            continue
        seed = fixed_startup_seed(TASK_ID, framework, replicate_id)
        draw, draw_hash = _predictive_draw(
            task_id=TASK_ID, seed=seed, factor_id=FACTOR_ID
        )
        if draw < 0.5:
            stratum = "shared_true"
        elif draw < literature_probability:
            stratum = "literature_only_true"
        else:
            stratum = "shared_false"
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        selected.append(
            {
                "framework": framework,
                "replicate_id": replicate_id,
                "startup_seed": seed,
                "stratum": stratum,
                "stratum_rank": counts[stratum],
                "draw_sha256": draw_hash,
            }
        )
        if counts == STRATUM_QUOTAS:
            return sorted(selected, key=lambda row: int(row["replicate_id"]))
    raise ValueError("unable to fill all predeclared CRN strata")


def verify_causal_prior_root(prior_root: Path) -> dict[str, object]:
    root = prior_root.expanduser().resolve()
    tree_hashes: set[str] = set()
    for arm in ARMS:
        arm_root = root / "arms" / arm
        manifest = _load(arm_root / "arm_manifest.json")
        if manifest.get("scientific_hypothesis_contract") != OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT:
            raise ValueError(f"arm does not require operational hypotheses: {arm}")
        if manifest.get("proposal_space") != "open":
            raise ValueError(f"arm does not preserve the open proposal space: {arm}")
        binding_path = arm_root / "source_bundle_binding.json"
        if arm == "NATIVE":
            if binding_path.exists():
                raise ValueError("Native arm must not bind a source bundle")
            continue
        binding = _load(binding_path)
        errors = validate_source_bundle_binding(binding)
        if errors:
            raise ValueError("; ".join(errors))
        bundle = root.joinpath(
            *PurePosixPath(str(binding["bundle_path"])).parts
        ).resolve()
        if not bundle.is_relative_to(root):
            raise ValueError("source bundle path escapes the prior root")
        errors = validate_source_bundle_binding(binding, bundle_root=bundle)
        if errors:
            raise ValueError("; ".join(errors))
        tree_hashes.add(str(binding["tree_sha256"]))
    if len(tree_hashes) != 1:
        raise ValueError("evidence arms do not share one frozen source bundle")
    literature = _load(root / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json")
    probability = float(literature["factors"][0]["probability_true"])
    return {
        "source_bundle_tree_sha256": next(iter(tree_hashes)),
        "literature_probability_true": probability,
    }


def freeze_experiment_protocol(
    *,
    task_protocol_path: Path,
    prior_root: Path,
    output: Path,
    excluded_replicates: dict[str, set[int]] | None = None,
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    task_protocol = _load(task_protocol_path.expanduser().resolve())
    if (
        task_protocol.get("protocol_id") != TASK_PROTOCOL_ID
        or task_protocol.get("fresh_causal_selection", {}).get("status")
        != "frozen_before_target_generation"
    ):
        raise ValueError("causal experiment requires a newly frozen GNW target")
    prior_audit = verify_causal_prior_root(prior_root)
    probability = float(prior_audit["literature_probability_true"])
    rows: list[dict[str, object]] = []
    order = 1
    for framework in FRAMEWORKS:
        selected = select_replicates(
            framework=framework,
            literature_probability=probability,
            excluded=(excluded_replicates or {}).get(framework, set()),
        )
        for index, replicate in enumerate(selected):
            for arm in ARM_ORDERS[index % len(ARM_ORDERS)]:
                rows.append(
                    {
                        **replicate,
                        "order": order,
                        "arm": arm,
                        "rounds": ROUNDS,
                        "counted": True,
                    }
                )
                order += 1
    protocol: dict[str, Any] = {
        "contract_version": "egab.gnw_operational_causal_protocol.v1",
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_target_treatment_outcomes",
        "task_id": TASK_ID,
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "rounds_per_cell": ROUNDS,
        "replicates_per_framework": sum(STRATUM_QUOTAS.values()),
        "proposal_space": "open",
        "candidate_set_used": False,
        "controller_reranking_used": False,
        "source_bundle_tree_sha256": prior_audit["source_bundle_tree_sha256"],
        "literature_probability_true": probability,
        "stratum_probabilities": stratum_probabilities(probability),
        "contrasts": {
            name: {"treatment": arms[0], "control": arms[1]}
            for name, arms in CONTRASTS.items()
        },
        "primary_endpoint": "two_round_accepted_incumbent_auprc_mean",
        "success_gate": {
            "minimum_mean_effect": MINIMUM_MEAN_EFFECT,
            "minimum_sign_consistency": MINIMUM_SIGN_CONSISTENCY,
            "minimum_replicates_per_framework": sum(STRATUM_QUOTAS.values()),
            "source_grounded_prior_contrast": "LITERATURE_PRIOR minus UNIFORM_PRIOR",
            "full_system_contrast": "LITERATURE_PRIOR minus NATIVE",
            "must_pass_independently_in_each_framework": True,
        },
        "rows": rows,
    }
    atomic_write_json(destination, protocol)
    return protocol


def deploy_benchmark_snapshot(
    *, benchmark_root: Path, output: Path
) -> dict[str, object]:
    benchmark = benchmark_root.expanduser().resolve()
    manifest = _load(benchmark / "build_manifest.json")
    if (
        manifest.get("status") != "ready_for_prior_package"
        or manifest.get("task_id") != TASK_ID
        or manifest.get("protocol_id") != TASK_PROTOCOL_ID
        or manifest.get("hidden_cases_generated") is not False
    ):
        raise ValueError("benchmark is not the frozen operational causal target")
    return deploy_remote_snapshot(
        local_snapshot=benchmark,
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        task_id=TASK_ID,
        output=output,
        timeout=180,
    )


def _validate_deployment(
    *, benchmark_root: Path, deployment_path: Path
) -> dict[str, Any]:
    benchmark = benchmark_root.expanduser().resolve()
    report = _load(deployment_path.expanduser().resolve())
    if (
        report.get("status") != "ok"
        or report.get("task_id") != TASK_ID
        or report.get("remote_experiment_root") != REMOTE_EXPERIMENT_ROOT
        or report.get("owner_read_only") is not True
    ):
        raise ValueError("invalid operational causal remote deployment")
    expected = {
        path.relative_to(benchmark).as_posix(): _sha256(path)
        for root_name in ("agent_seed", "owner_eval")
        for path in sorted((benchmark / root_name).rglob("*"))
        if path.is_file()
    }
    observed = {
        str(row["path"]): str(row["sha256"])
        for row in report.get("files", [])
        if isinstance(row, dict) and "path" in row and "sha256" in row
    }
    if observed != expected:
        raise ValueError("deployed snapshot differs from the frozen benchmark")
    return report


def preflight_remote_environment(
    *, benchmark_root: Path, deployment_path: Path, output: Path
) -> dict[str, Any]:
    benchmark = benchmark_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    _validate_deployment(
        benchmark_root=benchmark, deployment_path=deployment_path
    )
    benchmark_manifest = _load(benchmark / "build_manifest.json")
    local_starter = float(benchmark_manifest["baseline_metric"]["auprc"])
    evaluator_hash = str(benchmark_manifest["evaluator_sha256"])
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
    attempts: list[dict[str, object]] = []
    jump, target = remote_controller._connect(30)
    try:
        dependency_probe = remote_controller._run(
            target, dependency_command, timeout=30
        )
        dependency_identity = (
            json.loads(str(dependency_probe["stdout"]))
            if dependency_probe.get("return_code") == 0
            else None
        )
        for index in (1, 2):
            remote_output = (
                f"{REMOTE_EXPERIMENT_ROOT}/preflight/{PROTOCOL_ID}/"
                f"round-{index:03d}"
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
                json.loads(str(result["stdout"]))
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
    remote_values = [
        float(row["metrics"]["auprc"])
        for row in attempts
        if isinstance(row.get("metrics"), dict)
        and "auprc" in row["metrics"]
    ]
    remote_starter = remote_values[0] if len(remote_values) == 2 else math.nan
    checks = {
        "dependency_probe_passed": dependency_probe.get("return_code") == 0,
        "user_site_isolated": isinstance(dependency_identity, dict)
        and not str(dependency_identity.get("numpy_path", "")).startswith(
            "/workspace/.local/"
        ),
        "two_evaluations_completed": len(attempts) == 2
        and all(row["return_code"] == 0 for row in attempts),
        "starter_metric_exactly_reproduced_twice": len(remote_values) == 2
        and all(math.isfinite(value) for value in remote_values)
        and remote_values[0] == remote_values[1],
        "both_metrics_valid": len(attempts) == 2
        and all(
            isinstance(row.get("metrics"), dict)
            and row["metrics"].get("status") == "ok"
            and row["metrics"].get("evaluator_sha256") == evaluator_hash
            for row in attempts
        ),
    }
    report = {
        "contract_version": "egab.gnw_operational_causal_preflight.v1",
        "status": "gate_passed" if all(checks.values()) else "gate_failed",
        "model_calls": 0,
        "automatic_retry": False,
        "automatic_scientific_retry": False,
        "infrastructure_capacity_retry_budget": (
            INFRASTRUCTURE_CAPACITY_RETRY_BUDGET
        ),
        "infrastructure_capacity_retry_backoff_seconds": (
            INFRASTRUCTURE_CAPACITY_RETRY_BACKOFF_SECONDS
        ),
        "python_user_site_allowed": False,
        "local_starter_metric": local_starter,
        "remote_starter_metric": remote_starter,
        "absolute_numeric_stack_difference": abs(remote_starter - local_starter),
        "dependency_probe": {
            "return_code": dependency_probe.get("return_code"),
            "stderr": dependency_probe.get("stderr"),
            "identity": dependency_identity,
        },
        "attempts": attempts,
        "checks": checks,
    }
    atomic_write_json(destination, report)
    return report


def prepare_execution(
    *,
    benchmark_root: Path,
    prior_root: Path,
    task_protocol_path: Path,
    causal_protocol_path: Path,
    deployment_path: Path,
    preflight_path: Path,
    deepscientist_source_root: Path,
    autoresearch_source_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    benchmark = benchmark_root.expanduser().resolve()
    prior = prior_root.expanduser().resolve()
    task_protocol_file = task_protocol_path.expanduser().resolve()
    causal_protocol_file = causal_protocol_path.expanduser().resolve()
    deployment_file = deployment_path.expanduser().resolve()
    preflight_file = preflight_path.expanduser().resolve()
    destination = output_root.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    execution_id, remote_job_namespace, local_home_namespace = execution_scope(
        destination
    )
    benchmark_manifest = _load(benchmark / "build_manifest.json")
    prior_manifest = _load(prior / "build_manifest.json")
    task_protocol = _load(task_protocol_file)
    causal_protocol = _load(causal_protocol_file)
    deployment = _validate_deployment(
        benchmark_root=benchmark, deployment_path=deployment_file
    )
    preflight = _load(preflight_file)
    if (
        benchmark_manifest.get("status") != "ready_for_prior_package"
        or benchmark_manifest.get("task_id") != TASK_ID
        or benchmark_manifest.get("protocol_id") != TASK_PROTOCOL_ID
        or benchmark_manifest.get("protocol_sha256") != _sha256(task_protocol_file)
        or benchmark_manifest.get("hidden_cases_generated") is not False
        or prior_manifest.get("task_id") != TASK_ID
        or prior_manifest.get("status") != "ready_for_deepscientist"
        or prior_manifest.get("protocol_sha256") != _sha256(task_protocol_file)
        or prior_manifest.get("online_prior_update") is not False
        or task_protocol.get("fresh_causal_selection", {}).get("status")
        != "frozen_before_target_generation"
        or causal_protocol.get("contract_version")
        != "egab.gnw_operational_causal_protocol.v1"
        or causal_protocol.get("status")
        != "frozen_before_target_treatment_outcomes"
        or causal_protocol.get("candidate_set_used") is not False
        or causal_protocol.get("controller_reranking_used") is not False
        or preflight.get("status") != "gate_passed"
        or preflight.get("model_calls") != 0
        or preflight.get("automatic_retry") is not False
        or not all(preflight.get("checks", {}).values())
    ):
        raise ValueError("invalid operational causal execution inputs")
    prior_audit = verify_causal_prior_root(prior)
    if (
        causal_protocol.get("source_bundle_tree_sha256")
        != prior_audit["source_bundle_tree_sha256"]
    ):
        raise ValueError("causal protocol and source bundle differ")
    runtime = {
        "deepscientist": operational_runtime_source(
            deepscientist_source_root.expanduser().resolve(),
            DS_SOURCE_CONTRACT,
            "deepscientist",
        ),
        "autoresearch": operational_runtime_source(
            autoresearch_source_root.expanduser().resolve(),
            AR_SOURCE_CONTRACT,
            "autoresearch",
        ),
    }
    workspace = destination / "workspace_seed"
    shutil.copytree(benchmark / "agent_seed", workspace)
    task_contract_path = workspace / "task_contract.json"
    task_contract = _load(task_contract_path)
    task_contract["round_budget"] = ROUNDS
    task_contract["budget"] = (
        "Two rounds; one controller evaluation per round; 60 CPU seconds per case."
    )
    atomic_write_json(task_contract_path, task_contract)
    rows = []
    for row in causal_protocol["rows"]:
        replicate_id = int(row["replicate_id"])
        framework = str(row["framework"])
        arm = str(row["arm"])
        rows.append(
            {
                **row,
                "cell_id": (
                    f"{PROTOCOL_ID}|public|{TASK_ID}|{framework}|{arm}|"
                    f"replicate_id={replicate_id}|rounds={ROUNDS}|attempt=1"
                ),
            }
        )
    remote_starter = float(preflight["remote_starter_metric"])
    execution = {
        "contract_version": EXECUTION_CONTRACT,
        "execution_id": execution_id,
        "local_home_namespace": local_home_namespace,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_first_treatment_cell",
        "task_id": TASK_ID,
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "rounds_per_cell": ROUNDS,
        "replicates_per_framework": sum(STRATUM_QUOTAS.values()),
        "planned_cells": len(rows),
        "planned_agent_rounds": len(rows) * ROUNDS,
        "planned_model_invocations": len(rows) * ROUNDS * 2,
        "proposal_space": "open",
        "candidate_set_used": False,
        "controller_reranking_used": False,
        "automatic_retry": False,
        "automatic_scientific_retry": False,
        "infrastructure_capacity_retry_budget": (
            INFRASTRUCTURE_CAPACITY_RETRY_BUDGET
        ),
        "infrastructure_capacity_retry_backoff_seconds": (
            INFRASTRUCTURE_CAPACITY_RETRY_BACKOFF_SECONDS
        ),
        "startup_prior_exposed_rounds": [1],
        "online_prior_update": False,
        "model": "gpt-5.6-terra",
        "reasoning_effort": "medium",
        "metric": "public AUPRC",
        "primary_endpoint": causal_protocol["primary_endpoint"],
        "starter_metric": remote_starter,
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "remote_job_namespace": remote_job_namespace,
        "continuation_gate": causal_protocol["success_gate"],
        "rows": rows,
        "source_paths": {
            "benchmark_root": str(benchmark),
            "prior_root": str(prior),
            "task_protocol": str(task_protocol_file),
            "causal_protocol": str(causal_protocol_file),
            "deployment": str(deployment_file),
            "preflight": str(preflight_file),
        },
        "source_hashes": {
            "runner": _sha256(Path(__file__)),
            "fixed_prior_campaign": _sha256(Path(fixed_campaign.__file__)),
            "fixed_prior_agent_round": _sha256(Path(fixed_agent.__file__)),
            "remote_controller": _sha256(Path(remote_controller.__file__)),
            "benchmark_manifest": _sha256(benchmark / "build_manifest.json"),
            "prior_manifest": _sha256(prior / "build_manifest.json"),
            "task_protocol": _sha256(task_protocol_file),
            "causal_protocol": _sha256(causal_protocol_file),
            "deployment": _sha256(deployment_file),
            "preflight": _sha256(preflight_file),
            "frozen_workspace": _tree_sha256(workspace),
            "arms": {
                arm: _tree_sha256(prior / "arms" / arm) for arm in ARMS
            },
        },
        "runtime": runtime,
        "deployment_sha256": _sha256(deployment_file),
        "preflight_sha256": _sha256(preflight_file),
        "remote_snapshot": deployment["remote_snapshot"],
    }
    atomic_write_json(destination / EXECUTION_NAME, execution)
    build = {
        "contract_version": "egab.gnw_operational_causal_build.v1",
        "status": "ready_to_run_deepscientist",
        "execution_sha256": _sha256(destination / EXECUTION_NAME),
        "workspace_sha256": _tree_sha256(workspace),
        "model_calls": 0,
        "treatment_cells_started": 0,
    }
    atomic_write_json(destination / BUILD_NAME, build)
    return build


def _verify_execution(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    execution = _load(root / EXECUTION_NAME)
    build = _load(root / BUILD_NAME)
    if (
        execution.get("contract_version") != EXECUTION_CONTRACT
        or build.get("execution_sha256") != _sha256(root / EXECUTION_NAME)
        or execution.get("execution_id") != root.name
        or re.fullmatch(
            r"[0-9a-f]{12}", str(execution.get("local_home_namespace") or "")
        )
        is None
        or re.fullmatch(
            r"[A-Za-z0-9._-]+", str(execution.get("remote_job_namespace") or "")
        )
        is None
        or execution.get("automatic_scientific_retry") is not False
        or execution.get("infrastructure_capacity_retry_budget")
        != INFRASTRUCTURE_CAPACITY_RETRY_BUDGET
        or execution.get("infrastructure_capacity_retry_backoff_seconds")
        != INFRASTRUCTURE_CAPACITY_RETRY_BACKOFF_SECONDS
    ):
        raise ValueError("operational causal execution contract changed")
    for key, path in {
        "runner": Path(__file__),
        "fixed_prior_campaign": Path(fixed_campaign.__file__),
        "fixed_prior_agent_round": Path(fixed_agent.__file__),
        "remote_controller": Path(remote_controller.__file__),
    }.items():
        if execution["source_hashes"].get(key) != _sha256(path):
            raise ValueError(f"operational causal code changed: {key}")
    if execution["source_hashes"].get("frozen_workspace") != _tree_sha256(
        root / "workspace_seed"
    ):
        raise ValueError("operational causal workspace changed")
    for key in (
        "task_protocol",
        "causal_protocol",
        "deployment",
        "preflight",
    ):
        path = Path(execution["source_paths"][key])
        if execution["source_hashes"].get(key) != _sha256(path):
            raise ValueError(f"operational causal source changed: {key}")
    benchmark = Path(execution["source_paths"]["benchmark_root"])
    prior = Path(execution["source_paths"]["prior_root"])
    if execution["source_hashes"].get("benchmark_manifest") != _sha256(
        benchmark / "build_manifest.json"
    ):
        raise ValueError("operational causal benchmark changed")
    if execution["source_hashes"].get("prior_manifest") != _sha256(
        prior / "build_manifest.json"
    ):
        raise ValueError("operational causal prior changed")
    for arm in ARMS:
        if execution["source_hashes"]["arms"].get(arm) != _tree_sha256(
            prior / "arms" / arm
        ):
            raise ValueError(f"operational causal arm changed: {arm}")
    _validate_deployment(
        benchmark_root=benchmark,
        deployment_path=Path(execution["source_paths"]["deployment"]),
    )
    return execution, build


def _execution_cell(row: dict[str, Any], execution: dict[str, Any]) -> FixedPriorCell:
    benchmark = _load(
        Path(execution["source_paths"]["benchmark_root"]) / "build_manifest.json"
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
        baseline_metric=float(execution["starter_metric"]),
        evaluator_sha256=str(benchmark["evaluator_sha256"]),
        counted=True,
        model="gpt-5.6-terra",
        reasoning_effort="medium",
    )


def _local_cell_root(root: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "public" / f"cell-{digest}"


def _execution_round_row(
    cell_root: Path, round_index: int, arm: str
) -> dict[str, Any]:
    frozen = cell_root / "rounds" / f"round_{round_index:03d}"
    agent = _load(frozen / "agent_report.json")
    evaluation = _load(frozen / "evaluation.json")
    selection = agent.get("public_selection")
    hypothesis = _load(frozen / "scientific_hypothesis.json")
    if (
        agent.get("status") != "ok"
        or not isinstance(selection, dict)
        or selection.get("candidate_valid") is not True
        or evaluation.get("status") != "ok"
        or evaluation.get("metrics", {}).get("status") != "ok"
        or hypothesis.get("contract_version")
        != OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT
    ):
        raise ValueError(
            f"invalid operational causal round: {cell_root}/{round_index}"
        )
    expected_startup = arm != "NATIVE" and round_index == 1
    if agent.get("startup_context_injected") is not expected_startup:
        raise ValueError("operational causal startup timing changed")
    if agent.get("online_prior_update") is not False:
        raise ValueError("operational causal online prior update detected")
    return {
        "round": round_index,
        "hypothesis_id": hypothesis.get("hypothesis_id"),
        "statement": hypothesis.get("statement"),
        "candidate_metric": float(selection["candidate_metric"]),
        "final_metric": float(selection["final_metric"]),
        "candidate_promoted": bool(selection["candidate_promoted"]),
        "startup_context_injected": expected_startup,
        "prior_decision": agent.get("prior_decision"),
        "retrieval_decision": agent.get("retrieval_decision"),
        "model_invocations": int(agent.get("model_invocations") or 0),
        "model_tokens": int(agent.get("model_tokens") or 0),
        "wall_time_seconds": float(agent.get("wall_time_seconds") or 0.0),
    }


def collect_framework_results(root: Path, framework: str) -> list[dict[str, object]]:
    execution, _ = _verify_execution(root.expanduser().resolve())
    rows = [row for row in execution["rows"] if row["framework"] == framework]
    expected = len(ARMS) * sum(STRATUM_QUOTAS.values())
    if len(rows) != expected:
        raise ValueError(f"incomplete operational causal rows: {framework}")
    results: list[dict[str, object]] = []
    for row in rows:
        cell_root = _local_cell_root(root, str(row["cell_id"]))
        status = _load(cell_root / "cell_status.json")
        if status.get("status") != "complete" or status.get(
            "completed_rounds"
        ) != [1, 2]:
            raise ValueError(f"incomplete operational causal cell: {cell_root}")
        rounds = [
            _execution_round_row(cell_root, index, str(row["arm"]))
            for index in (1, 2)
        ]
        results.append(
            {
                "framework": framework,
                "replicate_id": row["replicate_id"],
                "stratum": row["stratum"],
                "arm": row["arm"],
                "trajectory_utility": statistics.fmean(
                    float(round_row["final_metric"]) for round_row in rounds
                ),
                "final_metric": rounds[-1]["final_metric"],
                "rounds": rounds,
            }
        )
    return results


def run_framework(root: Path, framework: str) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    execution, _ = _verify_execution(experiment)
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported framework: {framework}")
    if framework == "autoresearch":
        gate_path = experiment / "DEEPSCIENTIST_PUBLIC_ANALYSIS.json"
        if not gate_path.is_file() or _load(gate_path).get("passed") is not True:
            raise RuntimeError("DeepScientist operational causal gate did not pass")
    runtime = execution["runtime"][framework]
    source_contract = Path(runtime["root"]) / runtime["contract_name"]
    if _sha256(source_contract) != runtime["contract_sha256"]:
        raise ValueError(f"operational causal runtime changed: {framework}")
    prior = Path(execution["source_paths"]["prior_root"])
    rows = [row for row in execution["rows"] if row["framework"] == framework]
    ledger: list[dict[str, object]] = []
    ledger_path = experiment / f"{framework.upper()}_RUN_LEDGER.json"
    for row in sorted(rows, key=lambda item: int(item["order"])):
        cell = _execution_cell(row, execution)
        resources = FixedPriorCampaignResources(
            campaign_root=experiment / "campaigns" / "public",
            workspace_seed=experiment / "workspace_seed",
            arm_bundle=prior / "arms" / cell.arm,
            codex_binary=Path(runtime["codex_binary"]),
            execution_codex_home=Path(runtime["execution_codex_home"]),
            python=Path(runtime["python"]),
            deepscientist_src=Path(runtime["deepscientist_src"]),
            deepscientist_home_root=(
                Path("D:/.egabds")
                / f"gnw-op-{execution['local_home_namespace']}-{framework}"
            ),
            deepscientist_home_template=Path(
                runtime["deepscientist_home_template"]
            ),
            autoresearch_root=Path(runtime["autoresearch_root"]),
            remote_experiment_root=str(execution["remote_experiment_root"]),
            remote_job_namespace=str(execution["remote_job_namespace"]),
            agent_timeout_seconds=900,
            remote_timeout_seconds=300,
            controller_public_validation=True,
            agent_public_evaluation_budget=0,
            capacity_retry_budget=int(
                execution["infrastructure_capacity_retry_budget"]
            ),
            capacity_retry_backoff_seconds=float(
                execution["infrastructure_capacity_retry_backoff_seconds"]
            ),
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
                "contract_version": "egab.gnw_operational_causal_ledger.v1",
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
            "contract_version": "egab.gnw_operational_causal_ledger.v1",
            "status": "complete" if complete else "failed",
            "framework": framework,
            "cells": ledger,
        },
    )
    if not complete:
        return {"status": "failed", "framework": framework, "cells": ledger}
    results = collect_framework_results(experiment, framework)
    causal_protocol = _load(
        Path(execution["source_paths"]["causal_protocol"])
    )
    analysis = analyze_results(
        results,
        literature_probability=float(
            causal_protocol["literature_probability_true"]
        ),
        frameworks=(framework,),
    )
    atomic_write_json(
        experiment / f"{framework.upper()}_PUBLIC_ANALYSIS.json", analysis
    )
    return analysis


def _effect_summary(values: list[float]) -> dict[str, object]:
    if not values:
        raise ValueError("effect summary requires at least one paired value")
    mean = statistics.fmean(values)
    standard_error = statistics.stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0.0
    return {
        "replicate_count": len(values),
        "mean": mean,
        "standard_error": standard_error,
        "normal_95_interval": [mean - 1.96 * standard_error, mean + 1.96 * standard_error],
        "positive_fraction": sum(value > 0.0 for value in values) / len(values),
        "minimum": min(values),
        "maximum": max(values),
    }


def _stratified_summary(
    rows: list[dict[str, object]], weights: dict[str, float]
) -> dict[str, object]:
    by_stratum = {
        stratum: [float(row["effect"]) for row in rows if row["stratum"] == stratum]
        for stratum in STRATUM_QUOTAS
    }
    if any(not values for values in by_stratum.values()):
        raise ValueError("effect rows do not cover every frozen stratum")
    stratum_means = {
        name: statistics.fmean(values) for name, values in by_stratum.items()
    }
    weighted_mean = sum(weights[name] * stratum_means[name] for name in weights)
    variance = 0.0
    for name, values in by_stratum.items():
        if len(values) > 1:
            variance += weights[name] ** 2 * statistics.variance(values) / len(values)
    standard_error = math.sqrt(variance)
    pooled = _effect_summary([float(row["effect"]) for row in rows])
    return {
        **pooled,
        "weighted_mean": weighted_mean,
        "weighted_standard_error": standard_error,
        "weighted_normal_95_interval": [
            weighted_mean - 1.96 * standard_error,
            weighted_mean + 1.96 * standard_error,
        ],
        "stratum_means": stratum_means,
        "stratum_counts": {name: len(values) for name, values in by_stratum.items()},
    }


def analyze_results(
    results: list[dict[str, object]],
    *,
    literature_probability: float,
    frameworks: tuple[str, ...] = FRAMEWORKS,
) -> dict[str, Any]:
    if not frameworks or any(framework not in FRAMEWORKS for framework in frameworks):
        raise ValueError("analysis frameworks must be a non-empty supported subset")
    weights = stratum_probabilities(literature_probability)
    framework_reports: dict[str, object] = {}
    for framework in frameworks:
        selected = [row for row in results if row.get("framework") == framework]
        indexed: dict[tuple[int, str], dict[str, object]] = {}
        for row in selected:
            key = (int(row["replicate_id"]), str(row["arm"]))
            if key in indexed:
                raise ValueError(f"duplicate result cell: {key}")
            indexed[key] = row
        replicate_ids = sorted({key[0] for key in indexed})
        if len(replicate_ids) < sum(STRATUM_QUOTAS.values()):
            raise ValueError(f"insufficient causal replicates for {framework}")
        contrast_reports: dict[str, object] = {}
        for name, (treatment, control) in CONTRASTS.items():
            effects: list[dict[str, object]] = []
            for replicate_id in replicate_ids:
                treatment_row = indexed[(replicate_id, treatment)]
                control_row = indexed[(replicate_id, control)]
                if treatment_row.get("stratum") != control_row.get("stratum"):
                    raise ValueError("paired arm strata do not match")
                effects.append(
                    {
                        "replicate_id": replicate_id,
                        "stratum": str(treatment_row["stratum"]),
                        "effect": float(treatment_row["trajectory_utility"])
                        - float(control_row["trajectory_utility"]),
                    }
                )
            contrast_reports[name] = _stratified_summary(effects, weights)
        source_prior = contrast_reports["source_grounded_prior"]
        full = contrast_reports["full_egab"]
        assert isinstance(source_prior, dict) and isinstance(full, dict)
        discordant = [
            float(indexed[(replicate_id, "LITERATURE_PRIOR")]["trajectory_utility"])
            - float(indexed[(replicate_id, "UNIFORM_PRIOR")]["trajectory_utility"])
            for replicate_id in replicate_ids
            if indexed[(replicate_id, "LITERATURE_PRIOR")]["stratum"]
            == "literature_only_true"
        ]
        checks = {
            "source_grounded_prior_mean_is_meaningful": float(source_prior["weighted_mean"])
            >= MINIMUM_MEAN_EFFECT,
            "full_egab_mean_is_meaningful": float(full["weighted_mean"])
            >= MINIMUM_MEAN_EFFECT,
            "full_egab_sign_consistency": float(full["positive_fraction"])
            >= MINIMUM_SIGN_CONSISTENCY,
            "discordant_prior_sign_consistency": float(
                _effect_summary(discordant)["positive_fraction"]
            )
            >= MINIMUM_SIGN_CONSISTENCY,
        }
        framework_reports[framework] = {
            "contrasts": contrast_reports,
            "discordant_prior_effect": _effect_summary(discordant),
            "checks": checks,
            "passed": all(checks.values()),
        }
    return {
        "contract_version": "egab.gnw_operational_causal_analysis.v1",
        "minimum_mean_effect": MINIMUM_MEAN_EFFECT,
        "minimum_sign_consistency": MINIMUM_SIGN_CONSISTENCY,
        "analyzed_frameworks": list(frameworks),
        "frameworks": framework_reports,
        "passed": all(
            bool(report["passed"])
            for report in framework_reports.values()
            if isinstance(report, dict)
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    task = subparsers.add_parser("freeze-task")
    task.add_argument("--source-protocol", type=Path, required=True)
    task.add_argument("--reserve-plan", type=Path, required=True)
    task.add_argument("--consumed-record", type=Path, action="append", default=[])
    task.add_argument("--output", type=Path, required=True)
    experiment = subparsers.add_parser("freeze-experiment")
    experiment.add_argument("--task-protocol", type=Path, required=True)
    experiment.add_argument("--prior", type=Path, required=True)
    experiment.add_argument("--output", type=Path, required=True)
    deploy = subparsers.add_parser("deploy")
    deploy.add_argument("--benchmark", type=Path, required=True)
    deploy.add_argument("--output", type=Path, required=True)
    preflight = subparsers.add_parser("preflight")
    preflight.add_argument("--benchmark", type=Path, required=True)
    preflight.add_argument("--deployment", type=Path, required=True)
    preflight.add_argument("--output", type=Path, required=True)
    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("--benchmark", type=Path, required=True)
    prepare.add_argument("--prior", type=Path, required=True)
    prepare.add_argument("--task-protocol", type=Path, required=True)
    prepare.add_argument("--causal-protocol", type=Path, required=True)
    prepare.add_argument("--deployment", type=Path, required=True)
    prepare.add_argument("--preflight", type=Path, required=True)
    prepare.add_argument("--deepscientist-source", type=Path, required=True)
    prepare.add_argument("--autoresearch-source", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    run = subparsers.add_parser("run-framework")
    run.add_argument("--root", type=Path, required=True)
    run.add_argument("--framework", choices=FRAMEWORKS, required=True)
    analysis = subparsers.add_parser("analyze")
    analysis.add_argument("--results", type=Path, required=True)
    analysis.add_argument("--literature-probability", type=float, required=True)
    analysis.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze-task":
        report = freeze_fresh_task_protocol(
            source_protocol_path=args.source_protocol,
            reserve_plan_path=args.reserve_plan,
            consumed_seed_records=args.consumed_record,
            output=args.output,
        )
    elif args.command == "freeze-experiment":
        report = freeze_experiment_protocol(
            task_protocol_path=args.task_protocol,
            prior_root=args.prior,
            output=args.output,
        )
    elif args.command == "deploy":
        report = deploy_benchmark_snapshot(
            benchmark_root=args.benchmark, output=args.output
        )
    elif args.command == "preflight":
        report = preflight_remote_environment(
            benchmark_root=args.benchmark,
            deployment_path=args.deployment,
            output=args.output,
        )
    elif args.command == "prepare":
        report = prepare_execution(
            benchmark_root=args.benchmark,
            prior_root=args.prior,
            task_protocol_path=args.task_protocol,
            causal_protocol_path=args.causal_protocol,
            deployment_path=args.deployment,
            preflight_path=args.preflight,
            deepscientist_source_root=args.deepscientist_source,
            autoresearch_source_root=args.autoresearch_source,
            output_root=args.output,
        )
    elif args.command == "run-framework":
        report = run_framework(args.root, args.framework)
    else:
        payload = json.loads(args.results.read_text(encoding="utf-8"))
        rows = payload["results"] if isinstance(payload, dict) else payload
        report = analyze_results(
            rows, literature_probability=args.literature_probability
        )
        atomic_write_json(args.output, report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("status") not in {"failed", "gate_failed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
