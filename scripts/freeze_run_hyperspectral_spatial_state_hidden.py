#!/usr/bin/env python3
"""Freeze, run, and analyze the zero-model-call Hyperspectral hidden block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_hyperspectral_spatial_state_campaign import (
    classify_method_route,
    weighted_effect,
)
from scripts.hyperspectral_spatial_contract import ARMS, STRATUM_QUOTAS, TASKS
from scripts.run_hyperspectral_spatial_state_campaign import (
    ANALYSIS_NAME,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    FRAMEWORKS,
    TASK_ORDER,
    _cell,
    _cell_root,
    _load,
    _sha256,
)
from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


PLAN_NAME = "HYPERSPECTRAL_SPATIAL_HIDDEN_PLAN.json"
EXECUTION_NAME = "HYPERSPECTRAL_SPATIAL_HIDDEN_EXECUTION.json"
ANALYSIS_OUTPUT_NAME = "HYPERSPECTRAL_SPATIAL_HIDDEN_ANALYSIS.json"
PLAN_CONTRACT = "egab.hyperspectral_spatial_hidden_plan.v1"
SCRIPT_PATHS = {
    "hidden_runner": Path(__file__),
    "public_runner": Path(__file__).with_name(
        "run_hyperspectral_spatial_state_campaign.py"
    ),
    "public_analyzer": Path(__file__).with_name(
        "analyze_hyperspectral_spatial_state_campaign.py"
    ),
}


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _validate_source(
    root: Path, framework: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    contract = _load(root / CONTRACT_NAME)
    analysis = _load(root / ANALYSIS_NAME)
    hybrid_rate = analysis.get("mechanism_audit", {}).get(
        "literature_only_true_hybrid_rate"
    )
    expected_cells = len(TASK_ORDER) * 2 * sum(STRATUM_QUOTAS.values())
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("framework") != framework
        or contract.get("task_names") != list(TASK_ORDER)
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("online_prior_update") is not False
        or contract.get("proposal_space") != "open"
        or contract.get("automatic_retry") is not False
        or contract.get("outcome_based_task_replacement_allowed") is not False
        or not isinstance(contract.get("rows"), list)
        or len(contract["rows"]) != expected_cells
        or analysis.get("status") != "public_gate_passed"
        or analysis.get("framework") != framework
        or analysis.get("public_gate", {}).get("passed") is not True
        or analysis.get("all_candidates_valid") is not True
        or analysis.get("all_audits_passed") is not True
        or analysis.get("hidden_metrics_used") is not False
        or analysis.get("mechanism_audit", {}).get(
            "literature_only_true_candidates_preserve_central_spectrum"
        )
        is not True
        or not isinstance(hybrid_rate, (int, float))
        or isinstance(hybrid_rate, bool)
        or not math.isfinite(float(hybrid_rate))
        or float(hybrid_rate) < 0.5
    ):
        raise ValueError(f"{framework} public source is not eligible for hidden freeze")
    return contract, analysis


def _freeze_framework(
    *,
    source_root: Path,
    framework: str,
    contract: dict[str, Any],
    destination: Path,
) -> list[dict[str, Any]]:
    frozen_rows: list[dict[str, Any]] = []
    for row in contract["rows"]:
        cell = _cell(row, contract)
        cell_root = _cell_root(source_root, cell)
        status_path = cell_root / "cell_status.json"
        report_path = cell_root / "rounds" / "round_001" / "agent_report.json"
        source_method = (
            cell_root / "rounds" / "round_001" / "candidate_edit_surface" / "method.py"
        )
        status = _load(status_path)
        report = _load(report_path)
        selection = report.get("public_selection")
        if (
            status.get("status") != "complete"
            or status.get("counted") is not True
            or status.get("automatic_retry") is not False
            or status.get("completed_rounds") != [1]
            or not isinstance(selection, dict)
            or selection.get("candidate_valid") is not True
        ):
            raise ValueError(f"source cell is not a valid frozen method: {cell_root}")
        expected_hashes = selection.get("candidate_edit_sha256")
        if not isinstance(expected_hashes, dict):
            raise ValueError(f"public candidate method hash is missing: {cell_root}")
        observed_hash = _sha256(source_method)
        if observed_hash != expected_hashes.get("method.py"):
            raise ValueError(f"public candidate method changed: {cell_root}")
        mechanism = classify_method_route(source_method)
        if mechanism["source_valid"] is not True:
            raise ValueError(f"public candidate mechanism audit failed: {cell_root}")
        if (
            row["arm"] == "LITERATURE_PRIOR"
            and row["stratum"] == "literature_only_true"
            and mechanism["uses_central_spectrum"] is not True
        ):
            raise ValueError(f"literature-only candidate dropped central spectra: {cell_root}")
        task_name = str(row["task_name"])
        arm = str(row["arm"])
        replicate_id = int(row["replicate_id"])
        frozen = (
            destination
            / "methods"
            / task_name
            / framework
            / arm
            / f"replicate-{replicate_id}"
        )
        frozen.mkdir(parents=True)
        shutil.copy2(source_method, frozen / "method.py")
        frozen_rows.append(
            {
                "task_name": task_name,
                "task_id": row["task_id"],
                "framework": framework,
                "source_order": int(row["order"]),
                "arm": arm,
                "replicate_id": replicate_id,
                "pair_id": row["pair_id"],
                "stratum": row["stratum"],
                "natural_stratum_probability": row["natural_stratum_probability"],
                "source_cell_id": status["cell_id"],
                "source_cell_status_sha256": _sha256(status_path),
                "source_agent_report_sha256": _sha256(report_path),
                "public_raw_candidate_balanced_accuracy": float(
                    selection["candidate_metric"]
                ),
                "mechanism": mechanism,
                "method_sha256": observed_hash,
                "local_workspace": str(frozen),
                "hidden_job_id": (
                    f"hidden-{task_name}-{framework}-r{replicate_id}-"
                    f"{arm.lower().replace('_', '-')}"
                ),
            }
        )
    return frozen_rows


def freeze(
    *,
    autoresearch_root: Path,
    deepscientist_root: Path,
    remote_experiment_root: str,
    output: Path,
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not remote_experiment_root.startswith(
        "/"
    ) or ".." in remote_experiment_root.split("/"):
        raise ValueError("remote root must be an absolute safe path")
    sources = {
        "autoresearch": autoresearch_root.expanduser().resolve(),
        "deepscientist": deepscientist_root.expanduser().resolve(),
    }
    destination.mkdir(parents=True)
    contracts: dict[str, dict[str, Any]] = {}
    source_artifacts: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for framework in FRAMEWORKS:
        root = sources[framework]
        contract, analysis = _validate_source(root, framework)
        contracts[framework] = contract
        source_artifacts[framework] = {
            "root": str(root),
            "contract_sha256": _sha256(root / CONTRACT_NAME),
            "analysis_sha256": _sha256(root / ANALYSIS_NAME),
            "public_family_effect": analysis[
                "family_weighted_raw_candidate_balanced_accuracy_delta"
            ],
        }
        rows.extend(
            _freeze_framework(
                source_root=root,
                framework=framework,
                contract=contract,
                destination=destination,
            )
        )
    reference = contracts["autoresearch"]
    compared = contracts["deepscientist"]
    for task_id in reference["task_ids"]:
        for key in ("evaluator_sha256", "benchmark_manifest_sha256"):
            if reference["tasks"][task_id][key] != compared["tasks"][task_id][key]:
                raise ValueError(f"cross-framework task mismatch: {task_id}/{key}")
    for key in (
        "task_names",
        "task_ids",
        "arms",
        "factor_id",
        "uniform_probability_true",
        "literature_probability_true",
        "estimator",
    ):
        if reference.get(key) != compared.get(key):
            raise ValueError(f"cross-framework source mismatch: {key}")
    expected_rows = len(FRAMEWORKS) * len(TASK_ORDER) * 2 * sum(STRATUM_QUOTAS.values())
    if (
        len(rows) != expected_rows
        or len({row["hidden_job_id"] for row in rows}) != expected_rows
    ):
        raise ValueError("hidden freeze did not collect exactly 48 unique methods")
    plan = {
        "contract_version": PLAN_CONTRACT,
        "status": "frozen_after_both_public_gates_before_hidden_execution",
        "frameworks": list(FRAMEWORKS),
        "task_names": list(TASK_ORDER),
        "task_ids": reference["task_ids"],
        "arms": list(ARMS),
        "remote_experiment_root": remote_experiment_root.rstrip("/"),
        "model_calls_allowed": False,
        "automatic_retry": False,
        "selective_rerun_allowed": False,
        "outcome_based_task_replacement_allowed": False,
        "method_selection": (
            "round_001 candidate_edit_surface/method.py verified against "
            "public_selection.candidate_edit_sha256"
        ),
        "mechanism_selection": (
            "Static representation audit copied from each public raw candidate; "
            "hidden execution cannot alter route classification."
        ),
        "row_count": len(rows),
        "estimator": reference["estimator"],
        "tasks": {
            task_id: {
                "task_name": reference["tasks"][task_id]["task_name"],
                "evaluator_sha256": reference["tasks"][task_id]["evaluator_sha256"],
                "benchmark_manifest_sha256": reference["tasks"][task_id][
                    "benchmark_manifest_sha256"
                ],
            }
            for task_id in reference["task_ids"]
        },
        "source_artifacts": source_artifacts,
        "script_sha256": {name: _sha256(path) for name, path in SCRIPT_PATHS.items()},
        "methods_sha256": _tree_sha256(destination / "methods"),
        "rows": rows,
    }
    atomic_write_json(destination / PLAN_NAME, plan)
    return plan


def _validate_scripts(plan: dict[str, Any]) -> None:
    expected = plan.get("script_sha256")
    if not isinstance(expected, dict) or set(expected) != set(SCRIPT_PATHS):
        raise ValueError("hidden script hashes are incomplete")
    for name, path in SCRIPT_PATHS.items():
        if _sha256(path) != expected[name]:
            raise ValueError(f"frozen hidden script changed: {name}")


def _validate_deployment(
    *,
    task_name: str,
    benchmark_root: Path,
    deployment_path: Path,
    plan: dict[str, Any],
) -> None:
    task = TASKS[task_name]
    task_plan = plan["tasks"][task.task_id]
    manifest_path = benchmark_root / "build_manifest.json"
    manifest = _load(manifest_path)
    deployment = _load(deployment_path)
    if (
        _sha256(manifest_path) != task_plan["benchmark_manifest_sha256"]
        or manifest.get("task_id") != task.task_id
        or manifest.get("evaluator_sha256") != task_plan["evaluator_sha256"]
        or manifest.get("hidden_baseline_computed") is not False
        or manifest.get("hidden_treatment_metrics_seen") is not False
    ):
        raise ValueError(f"hidden benchmark changed: {task_name}")
    if (
        deployment.get("status") != "ok"
        or deployment.get("task_id") != task.task_id
        or deployment.get("remote_experiment_root") != plan["remote_experiment_root"]
        or deployment.get("owner_read_only") is not True
    ):
        raise ValueError(f"remote deployment changed: {task_name}")
    expected_files = {
        f"owner_eval/{key}": value
        for key, value in manifest["owner_eval_sha256"].items()
    }
    expected_files.update(
        {
            f"agent_seed/{key}": value
            for key, value in manifest["agent_seed_sha256"].items()
        }
    )
    observed_files = {
        str(row["path"]): str(row["sha256"])
        for row in deployment.get("files", [])
        if isinstance(row, dict)
    }
    if observed_files != expected_files:
        raise ValueError(f"deployed snapshot hashes changed: {task_name}")


def run(
    *,
    plan_path: Path,
    benchmark_roots: dict[str, Path],
    deployment_paths: dict[str, Path],
    output: Path,
    timeout: int = 300,
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    plan_file = plan_path.expanduser().resolve()
    plan_root = plan_file.parent
    plan = _load(plan_file)
    expected_rows = len(FRAMEWORKS) * len(TASK_ORDER) * 2 * sum(STRATUM_QUOTAS.values())
    if (
        plan.get("contract_version") != PLAN_CONTRACT
        or plan.get("status")
        != "frozen_after_both_public_gates_before_hidden_execution"
        or plan.get("model_calls_allowed") is not False
        or plan.get("automatic_retry") is not False
        or plan.get("selective_rerun_allowed") is not False
        or plan.get("row_count") != expected_rows
    ):
        raise ValueError("hidden plan is not executable")
    _validate_scripts(plan)
    if _tree_sha256(plan_root / "methods") != plan["methods_sha256"]:
        raise ValueError("frozen hidden methods changed")
    if set(benchmark_roots) != set(TASK_ORDER) or set(deployment_paths) != set(
        TASK_ORDER
    ):
        raise ValueError("both frozen task deployments are required")
    for task_name in TASK_ORDER:
        _validate_deployment(
            task_name=task_name,
            benchmark_root=benchmark_roots[task_name].expanduser().resolve(),
            deployment_path=deployment_paths[task_name].expanduser().resolve(),
            plan=plan,
        )
    root.mkdir(parents=True)
    completed: list[dict[str, Any]] = []
    audit: dict[str, Any] = {
        "contract_version": "egab.hyperspectral_spatial_hidden_execution.v1",
        "status": "running",
        "plan_sha256": _sha256(plan_file),
        "expected_row_count": expected_rows,
        "completed_row_count": 0,
        "model_calls": 0,
        "automatic_retry": False,
        "selective_rerun": False,
        "rows": completed,
    }
    audit_path = root / EXECUTION_NAME
    atomic_write_json(audit_path, audit)
    for row in plan["rows"]:
        workspace = Path(str(row["local_workspace"])).expanduser().resolve()
        if _sha256(workspace / "method.py") != row["method_sha256"]:
            raise ValueError(f"frozen method changed: {row['hidden_job_id']}")
        if classify_method_route(workspace / "method.py") != row["mechanism"]:
            raise ValueError(f"frozen method mechanism changed: {row['hidden_job_id']}")
        results = (
            root
            / "results"
            / str(row["task_name"])
            / str(row["framework"])
            / str(row["arm"])
            / f"replicate-{row['replicate_id']}"
        )
        report = run_remote_round(
            RemoteRoundPlan(
                experiment_root=str(plan["remote_experiment_root"]),
                task_id=str(row["task_id"]),
                job_id=str(row["hidden_job_id"]),
                phase="confirmatory",
                round_index=1,
                local_workspace=workspace,
                local_results=results,
                allowed_edit_surface=("method.py",),
            ),
            timeout=timeout,
            reuse_workspace=False,
        )
        if report.get("status") != "ok":
            audit["status"] = "aborted_infrastructure_failure"
            audit["failure_job_id"] = row["hidden_job_id"]
            atomic_write_json(audit_path, audit)
            raise RuntimeError(f"hidden remote job failed: {row['hidden_job_id']}")
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("hidden metrics are missing")
        expected_evaluator = plan["tasks"][row["task_id"]]["evaluator_sha256"]
        if (
            metrics.get("task_id") != row["task_id"]
            or metrics.get("split") != "hidden"
            or metrics.get("evaluator_sha256") != expected_evaluator
            or not isinstance(metrics.get("submission_valid"), bool)
            or not isinstance(metrics.get("balanced_accuracy"), (int, float))
            or not math.isfinite(float(metrics["balanced_accuracy"]))
        ):
            raise ValueError(f"hidden metric contract mismatch: {row['hidden_job_id']}")
        completed.append(
            {
                "hidden_job_id": row["hidden_job_id"],
                "task_name": row["task_name"],
                "task_id": row["task_id"],
                "framework": row["framework"],
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "pair_id": row["pair_id"],
                "stratum": row["stratum"],
                "method_sha256": row["method_sha256"],
                "mechanism": row["mechanism"],
                "submission_valid": metrics["submission_valid"],
                "hidden_balanced_accuracy": float(metrics["balanced_accuracy"]),
                "metrics_path": str(results / "metrics.json"),
                "remote_round_report_path": str(results / "remote_round_report.json"),
            }
        )
        audit["completed_row_count"] = len(completed)
        atomic_write_json(audit_path, audit)
    audit["status"] = "complete"
    audit["all_methods_valid"] = all(row["submission_valid"] for row in completed)
    atomic_write_json(audit_path, audit)
    return audit


def analyze_hidden(*, plan_path: Path, execution_root: Path) -> dict[str, Any]:
    plan_file = plan_path.expanduser().resolve()
    plan = _load(plan_file)
    execution = _load(execution_root.expanduser().resolve() / EXECUTION_NAME)
    if (
        plan.get("contract_version") != PLAN_CONTRACT
        or execution.get("status") != "complete"
        or execution.get("model_calls") != 0
        or execution.get("plan_sha256") != _sha256(plan_file)
    ):
        raise ValueError("hidden execution is incomplete or non-sealed")
    rows = execution["rows"]
    expected_rows = len(FRAMEWORKS) * len(TASK_ORDER) * 2 * sum(STRATUM_QUOTAS.values())
    if (
        not isinstance(rows, list)
        or len(rows) != expected_rows
        or len({str(row.get("hidden_job_id")) for row in rows}) != expected_rows
    ):
        raise ValueError("hidden execution row count or identity changed")
    by_pair: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
    for row in rows:
        key = (str(row["task_name"]), str(row["framework"]), str(row["pair_id"]))
        by_pair.setdefault(key, {})[str(row["arm"])] = row
    pairs: list[dict[str, Any]] = []
    for (task_name, framework, pair_id), arms in by_pair.items():
        if set(arms) != set(ARMS):
            raise ValueError(f"incomplete hidden pair: {pair_id}/{framework}")
        uniform = arms["UNIFORM_PRIOR"]
        literature = arms["LITERATURE_PRIOR"]
        if uniform["stratum"] != literature["stratum"]:
            raise ValueError(f"hidden pair stratum mismatch: {pair_id}/{framework}")
        pairs.append(
            {
                "task_name": task_name,
                "framework": framework,
                "pair_id": pair_id,
                "stratum": uniform["stratum"],
                "literature_minus_uniform_hidden_balanced_accuracy": (
                    float(literature["hidden_balanced_accuracy"])
                    - float(uniform["hidden_balanced_accuracy"])
                ),
            }
        )
    probabilities = {
        str(key): float(value)
        for key, value in plan["estimator"]["stratum_probabilities"].items()
    }
    framework_results: dict[str, Any] = {}
    for framework in FRAMEWORKS:
        task_results: dict[str, Any] = {}
        for task_name in TASK_ORDER:
            subset = [
                row
                for row in pairs
                if row["framework"] == framework and row["task_name"] == task_name
            ]
            means, weighted = weighted_effect(
                subset,
                probabilities,
                key="literature_minus_uniform_hidden_balanced_accuracy",
            )
            task_results[task_name] = {
                "stratum_mean_hidden_deltas": means,
                "natural_stratum_weighted_hidden_delta": weighted,
            }
        framework_results[framework] = {
            "task_results": task_results,
            "equal_task_family_hidden_delta": statistics.mean(
                result["natural_stratum_weighted_hidden_delta"]
                for result in task_results.values()
            ),
        }
    all_valid = execution.get("all_methods_valid") is True
    hidden_checks = {
        "autoresearch_equal_task_family_effect_strictly_positive": (
            framework_results["autoresearch"]["equal_task_family_hidden_delta"] > 0.0
        ),
        "deepscientist_equal_task_family_effect_strictly_positive": (
            framework_results["deepscientist"]["equal_task_family_hidden_delta"] > 0.0
        ),
        "all_methods_valid": all_valid,
        "zero_model_calls": execution.get("model_calls") == 0,
        "all_frozen_methods_evaluated_exactly_once": len(rows) == expected_rows,
    }
    hidden_gate = {"checks": hidden_checks, "passed": all(hidden_checks.values())}
    report = {
        "contract_version": "egab.hyperspectral_spatial_hidden_analysis.v1",
        "status": "hidden_gate_passed" if hidden_gate["passed"] else "hidden_gate_failed",
        "decision": (
            "report_bounded_cross_framework_support"
            if hidden_gate["passed"]
            else "report_hidden_failure_without_rerun"
        ),
        "model_calls": 0,
        "all_methods_valid": all_valid,
        "method_count": len(rows),
        "pair_count": len(pairs),
        "framework_results": framework_results,
        "hidden_gate": hidden_gate,
        "pairs": pairs,
    }
    atomic_write_json(
        execution_root.expanduser().resolve() / ANALYSIS_OUTPUT_NAME, report
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze_parser = commands.add_parser("freeze")
    freeze_parser.add_argument("--autoresearch-root", required=True, type=Path)
    freeze_parser.add_argument("--deepscientist-root", required=True, type=Path)
    freeze_parser.add_argument("--remote-root", required=True)
    freeze_parser.add_argument("--output", required=True, type=Path)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--plan", required=True, type=Path)
    run_parser.add_argument("--pavia-benchmark", required=True, type=Path)
    run_parser.add_argument("--pavia-deployment", required=True, type=Path)
    run_parser.add_argument("--salinas-benchmark", required=True, type=Path)
    run_parser.add_argument("--salinas-deployment", required=True, type=Path)
    run_parser.add_argument("--output", required=True, type=Path)
    run_parser.add_argument("--timeout", type=int, default=300)
    analyze_parser = commands.add_parser("analyze")
    analyze_parser.add_argument("--plan", required=True, type=Path)
    analyze_parser.add_argument("--execution-root", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        report = freeze(
            autoresearch_root=args.autoresearch_root,
            deepscientist_root=args.deepscientist_root,
            remote_experiment_root=args.remote_root,
            output=args.output,
        )
    elif args.command == "run":
        report = run(
            plan_path=args.plan,
            benchmark_roots={
                "pavia": args.pavia_benchmark,
                "salinas": args.salinas_benchmark,
            },
            deployment_paths={
                "pavia": args.pavia_deployment,
                "salinas": args.salinas_deployment,
            },
            output=args.output,
            timeout=args.timeout,
        )
    else:
        report = analyze_hidden(plan_path=args.plan, execution_root=args.execution_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
