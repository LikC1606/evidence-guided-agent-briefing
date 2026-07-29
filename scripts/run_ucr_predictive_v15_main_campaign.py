#!/usr/bin/env python3
"""Freeze and run the public-only EGAB V15 UCR main campaign."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_v15_arms import (
    V15_ARMS,
    validate_predictive_prior_v15_arm_manifest,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    _execution_codex_config_sha256,
)
from scripts.run_predictive_prior_v15_campaign import (
    run_predictive_prior_v15_cell,
)
from scripts.run_predictive_prior_v15_agent_round import (
    run_predictive_prior_v15_agent_round,
)
from scripts.run_task_belief_agent_round import StageInvocationResult
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.ucr_predictive_v15_main_campaign.v5"
PROTOCOL_ID = "ucr-predictive-v15-main-v5-20260727"
DESIGN_RANDOMIZATION_ID = "ucr-predictive-v15-main-v2-20260727"
FRAMEWORKS = ("autoresearch", "deepscientist")
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
ROUNDS = 3
REPLICATE_ID = 1
EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
DEEPSCIENTIST_ROOT = Path(r"D:\My work\DeepScientist-current")
DEEPSCIENTIST_HOME_TEMPLATE = Path(r"D:\My work\ds_local_codex_home")
AUTORESEARCH_ROOT = Path(r"D:\My work\external_benchmarks\autoresearch")
EVALUATOR_FILES = (
    "launcher.py",
    "starter.py",
    "validation_inputs.csv",
    "validation_labels.csv",
    "test_inputs.csv",
    "test_labels.csv",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _evaluator_sha256(owner_root: Path) -> str:
    digest = hashlib.sha256()
    for name in EVALUATOR_FILES:
        path = owner_root / name
        digest.update(name.encode("ascii"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _stable_codex_config_sha256(home: Path) -> str:
    digest = _execution_codex_config_sha256(home / "config.toml")
    if digest is None:
        raise FileNotFoundError(home / "config.toml")
    return digest


def build_cell_blueprint(tasks: list[dict[str, Any]]) -> list[dict[str, object]]:
    cells: list[dict[str, object]] = []
    for task in tasks:
        task_id = str(task["task_id"])
        for framework in FRAMEWORKS:
            for arm in V15_ARMS:
                identity = f"{task_id}|{framework}|{arm}|replicate={REPLICATE_ID}"
                cells.append(
                    {
                        "cell_id": (
                            f"v15-main-{_key(DESIGN_RANDOMIZATION_ID, identity)[:16]}"
                        ),
                        "task_id": task_id,
                        "framework": framework,
                        "arm": arm,
                        "replicate_id": REPLICATE_ID,
                        "rounds": ROUNDS,
                        "phase": "development",
                        "counted": True,
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                        "baseline_metric": 1.0 - float(task["native_headroom"]),
                        "evaluator_sha256": str(task["evaluator_sha256"]),
                        "execution_key": _key(
                            DESIGN_RANDOMIZATION_ID, "execution", identity
                        ),
                    }
                )
    ordered = sorted(cells, key=lambda row: str(row["execution_key"]))
    for order, row in enumerate(ordered, start=1):
        row["execution_order"] = order
    return ordered


def _validate_predecessor_invalidation(invalidation: dict[str, Any]) -> None:
    corrected_audit = invalidation.get("corrected_offline_tool_audit")
    accounting = invalidation.get("model_call_accounting")
    if (
        invalidation.get("contract_version")
        != "egab.ucr_predictive_v15_campaign_invalidation.v1"
        or invalidation.get("status")
        != "invalid_infrastructure_not_in_efficacy_analysis"
        or invalidation.get("reason_code")
        != "native_prompt_requested_unavailable_evidence_store"
        or invalidation.get("selection_or_metric_rule_changed") is not False
        or invalidation.get("task_arm_or_framework_selection_changed") is not False
        or invalidation.get("hidden_metrics_computed") is not False
        or invalidation.get("all_v4_outcomes_excluded") is not True
        or invalidation.get("automatic_cell_retry_used") is not False
        or invalidation.get("active_campaign_processes_confirmed_absent") is not True
        or invalidation.get("partial_model_call_count") != 80
        or invalidation.get("partial_public_round_count") != 37
        or invalidation.get("failed_command_read_only") is not True
        or invalidation.get("failed_command_exit_code") != 1
        or invalidation.get("failed_command_returned_file_content") is not False
        or invalidation.get("failed_command_was_controller_prompted") is not True
        or not isinstance(corrected_audit, dict)
        or corrected_audit.get("status") != "ok"
        or corrected_audit.get("failed_read_only_path_misses") != 1
        or corrected_audit.get("violations") != []
        or not isinstance(accounting, dict)
        or accounting.get("total_started_calls") != 80
    ):
        raise ValueError("V15 predecessor invalidation audit is not admissible")


def prepare_campaign(
    *,
    main_set_path: Path,
    arm_root: Path,
    predecessor_invalidation: Path,
    output_root: Path,
) -> dict[str, object]:
    main_path = main_set_path.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    invalidation_path = predecessor_invalidation.expanduser().resolve()
    invalidation = _load(invalidation_path)
    _validate_predecessor_invalidation(invalidation)
    main = _load(main_path)
    if (
        main.get("contract_version") != "egab.ucr_predictive_v15_main_set.v1"
        or main.get("status") != "frozen_before_arm_generation_or_agent_calls"
        or main.get("task_count") != 3
        or main.get("arms") != list(V15_ARMS)
        or main.get("target_agent_calls_seen") is not False
        or main.get("hidden_metrics_computed") is not False
    ):
        raise ValueError("V15 main set is not frozen and treatment-blind")
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    python = DEEPSCIENTIST_ROOT / ".venv" / "Scripts" / "python.exe"
    controller_python = Path(sys.executable).resolve()
    for path in (
        EXECUTION_CODEX_HOME,
        DEEPSCIENTIST_ROOT,
        DEEPSCIENTIST_HOME_TEMPLATE,
        AUTORESEARCH_ROOT,
        python,
    ):
        if not path.exists():
            raise FileNotFoundError(path)
    tasks: list[dict[str, Any]] = []
    for source in main["tasks"]:
        task = dict(source)
        task_id = str(task["task_id"])
        target = Path(str(task["target_root"])).resolve()
        owner = target / "owner_eval"
        if _evaluator_sha256(owner) != task["evaluator_sha256"]:
            raise ValueError(f"V15 evaluator hash mismatch: {task_id}")
        suite_path = arms / task_id / "ARM_SUITE.json"
        suite = _load(suite_path)
        if (
            suite.get("status") != "generated_before_agent_calls"
            or suite.get("task_id") != task_id
            or suite.get("target_agent_calls_seen") is not False
            or suite.get("hidden_metrics_computed") is not False
        ):
            raise ValueError(f"V15 arm suite is not treatment-blind: {task_id}")
        suite_rows = {str(row["arm"]): row for row in suite["arms"]}
        for arm in V15_ARMS:
            manifest_path = arms / task_id / arm / "arm_manifest.json"
            manifest = _load(manifest_path)
            errors = validate_predictive_prior_v15_arm_manifest(manifest)
            if errors:
                raise ValueError("; ".join(errors))
            if _sha256(manifest_path) != suite_rows[arm]["manifest_sha256"]:
                raise ValueError(f"V15 arm suite hash mismatch: {task_id}/{arm}")
        task["owner_eval_path"] = str(owner)
        task["arm_suite_sha256"] = _sha256(suite_path)
        tasks.append(task)
    cells = build_cell_blueprint(tasks)
    arm_hashes: dict[tuple[str, str], str] = {}
    for task_id in main["task_ids"]:
        suite = _load(arms / task_id / "ARM_SUITE.json")
        for row in suite["arms"]:
            arm_hashes[(str(task_id), str(row["arm"]))] = str(
                row["manifest_sha256"]
            )
    for cell in cells:
        task_id = str(cell["task_id"])
        arm = str(cell["arm"])
        cell["workspace_seed_path"] = next(
            str(task["agent_seed_path"])
            for task in tasks
            if task["task_id"] == task_id
        )
        cell["owner_eval_path"] = next(
            str(task["owner_eval_path"])
            for task in tasks
            if task["task_id"] == task_id
        )
        cell["arm_bundle_path"] = str(arms / task_id / arm)
        cell["arm_manifest_sha256"] = arm_hashes[(task_id, arm)]
    analyzer = Path(__file__).with_name("analyze_predictive_prior_v15_campaign.py")
    report: dict[str, object] = {
        "contract_version": CONTRACT,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_agent_calls",
        "research_question": (
            "Does a frozen literature-derived Bayesian task-start prior improve "
            "three-round scientific optimization relative to native and matched controls?"
        ),
        "null_hypothesis": (
            "LITERATURE_PRIOR has no positive paired utility or efficiency effect "
            "relative to NATIVE across tasks and frameworks."
        ),
        "alternative_hypothesis": (
            "LITERATURE_PRIOR has a positive paired utility or efficiency effect "
            "relative to NATIVE across tasks and frameworks."
        ),
        "main_set_path": str(main_path),
        "main_set_sha256": _sha256(main_path),
        "predecessor_invalidation_path": str(invalidation_path),
        "predecessor_invalidation_sha256": _sha256(invalidation_path),
        "predecessor_outcomes_excluded": True,
        "amendment_scope": (
            "Generate V15 posterior and full-evidence-store instructions only when "
            "the corresponding artifact is present in that arm, so NATIVE receives "
            "no treatment-only read instruction. Parse syntactically read-only "
            "single-file Get-Content commands independently of option ordering while "
            "retaining the frozen one-failed-miss budget. A second failed miss, any "
            "successful undeclared read, or any other undeclared command remains fatal. "
            "No task, arm, metric, prior, evaluator, round budget, model-call budget, "
            "execution order, or scientific selection rule changed."
        ),
        "amendment_metric_blind": True,
        "proposal_context_availability_policy": (
            "describe_and_request_only_artifacts_present_in_the_selected_arm"
        ),
        "get_content_parser_policy": "single_file_read_options_order_independent",
        "predecessor_treatment_outcomes_seen": True,
        "current_campaign_treatment_outcomes_seen": False,
        "design_randomization_id": DESIGN_RANDOMIZATION_ID,
        "execution_order_preserved_from_v2": True,
        "arm_root": str(arms),
        "tasks": tasks,
        "task_ids": list(main["task_ids"]),
        "frameworks": list(FRAMEWORKS),
        "arms": list(V15_ARMS),
        "replicates_per_task_framework_arm": 1,
        "rounds_per_cell": ROUNDS,
        "cell_count": len(cells),
        "expected_agent_model_calls": len(cells) * ROUNDS * 2,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "codex_binary": str(Path(codex).resolve()),
        "codex_binary_sha256": _sha256(Path(codex)),
        "execution_codex_home": str(EXECUTION_CODEX_HOME.resolve()),
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "python": str(python.resolve()),
        "controller_evaluator_python": str(controller_python),
        "controller_evaluator_python_sha256": _sha256(controller_python),
        "deepscientist_root": str(DEEPSCIENTIST_ROOT.resolve()),
        "deepscientist_home_template": str(
            DEEPSCIENTIST_HOME_TEMPLATE.resolve()
        ),
        "autoresearch_root": str(AUTORESEARCH_ROOT.resolve()),
        "runner_script_sha256": _sha256(Path(__file__)),
        "fixed_agent_runner_sha256": _sha256(
            Path(__file__).with_name("run_fixed_prior_agent_round.py")
        ),
        "fixed_campaign_runner_sha256": _sha256(
            Path(__file__).with_name("run_fixed_prior_campaign.py")
        ),
        "predictive_v15_agent_runner_sha256": _sha256(
            Path(__file__).with_name("run_predictive_prior_v15_agent_round.py")
        ),
        "analyzer_script_sha256": _sha256(analyzer),
        "primary_comparison": "LITERATURE_PRIOR_vs_NATIVE",
        "mechanism_comparisons": [
            "LITERATURE_PRIOR_vs_UNIFORM_PRIOR",
            "LITERATURE_PRIOR_vs_EVIDENCE_ONLY",
            "LITERATURE_PRIOR_vs_PERMUTED_PRIOR",
        ],
        "round_endpoint": "public_roc_auc",
        "controller_public_validation": "local_owner_public_only",
        "agent_public_evaluation_budget": 0,
        "final_primary_endpoint": "owner_held_hidden_roc_auc_after_full_trajectory_freeze",
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "proposal_trace_correction_budget_per_round": 1,
        "proposal_trace_correction_model_call_added": False,
        "unresolved_trace_correction_policy": (
            "count_invalid_zero_public_utility_restore_incumbent"
        ),
        "failed_read_only_path_miss_budget_per_stage": 1,
        "failed_read_only_path_miss_policy": (
            "record_only_if_single_get_content_nonzero_exit_path_missing_no_content"
        ),
        "proposal_space": "open",
        "online_prior_update": False,
        "target_agent_calls_seen": False,
        "hidden_metrics_computed": False,
        "treatment_outcomes_seen": False,
        "cells": cells,
    }
    if len(cells) != 3 * len(FRAMEWORKS) * len(V15_ARMS):
        raise ValueError("V15 campaign cell count mismatch")
    output.mkdir(parents=True)
    atomic_write_json(output / "CAMPAIGN_CONTRACT.json", report)
    return report


def _cell(row: dict[str, Any]) -> FixedPriorCell:
    return FixedPriorCell(
        cell_id=str(row["cell_id"]),
        task_id=str(row["task_id"]),
        framework=str(row["framework"]),
        arm=str(row["arm"]),
        seed=int(row["replicate_id"]),
        rounds=int(row["rounds"]),
        phase=str(row["phase"]),
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=float(row["baseline_metric"]),
        evaluator_sha256=str(row["evaluator_sha256"]),
        counted=bool(row["counted"]),
        model=str(row["model"]),
        reasoning_effort=str(row["reasoning_effort"]),
    )


def evaluate_local_public_round(
    plan: FixedPriorEvaluationPlan, *, owner_root: Path, python: Path
) -> dict[str, Any]:
    if plan.phase not in {"smoke", "development"}:
        raise ValueError("V15 trajectory evaluation must remain public-only")
    command = [
        str(python),
        str(owner_root / "launcher.py"),
        "--task-id",
        plan.task_id,
        "--phase",
        "smoke",
        "--experiment-root",
        plan.remote_experiment_root,
        "--owner-evaluator-root",
        str(owner_root),
        "--workspace",
        str(plan.workspace),
        "--output-dir",
        str(plan.output_directory),
    ]
    environment = dict(os.environ)
    for key in (
        "DS_JUMP_PASSWORD",
        "DS_TARGET_PASSWORD",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        environment.pop(key, None)
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=plan.timeout_seconds,
        env=environment,
    )
    if completed.returncode != 0:
        return {
            "status": "failed",
            "failure_stage": "local_public_evaluation",
            "return_code": completed.returncode,
            "stdout": completed.stdout[-2000:],
            "stderr": completed.stderr[-2000:],
        }
    metrics = _load(plan.output_directory / "metrics.json")
    if (
        metrics.get("task_id") != plan.task_id
        or metrics.get("split") != "public"
        or metrics.get("evaluator_sha256") != plan.evaluator_sha256
    ):
        return {
            "status": "failed",
            "failure_stage": "local_public_evaluator_integrity",
            "metrics": metrics,
        }
    return {
        "status": "ok",
        "evaluation_route": "local_owner_public_only",
        "phase": "smoke",
        "round": plan.round_index,
        "metrics": metrics,
        "metric_key": plan.metric_key,
        "metric_value": metrics[plan.metric_key],
        "evaluator_sha256": plan.evaluator_sha256,
        "return_code": completed.returncode,
        "stdout": completed.stdout[-2000:],
        "stderr": completed.stderr[-2000:],
    }


def run_order(
    *, experiment_root: Path, order: int, max_new_rounds: int | None = None
) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / "CAMPAIGN_CONTRACT.json")
    if (
        contract.get("contract_version") != CONTRACT
        or contract.get("status") != "frozen_before_agent_calls"
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("automatic_retry") is not False
    ):
        raise ValueError("V15 campaign contract is not executable")
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("V15 campaign runner changed after freeze")
    frozen_runner_paths = {
        "fixed_agent_runner_sha256": Path(__file__).with_name(
            "run_fixed_prior_agent_round.py"
        ),
        "fixed_campaign_runner_sha256": Path(__file__).with_name(
            "run_fixed_prior_campaign.py"
        ),
        "predictive_v15_agent_runner_sha256": Path(__file__).with_name(
            "run_predictive_prior_v15_agent_round.py"
        ),
    }
    for field, path in frozen_runner_paths.items():
        if _sha256(path) != contract[field]:
            raise ValueError(f"V15 frozen runner changed after freeze: {path.name}")
    analyzer = Path(__file__).with_name("analyze_predictive_prior_v15_campaign.py")
    if _sha256(analyzer) != contract["analyzer_script_sha256"]:
        raise ValueError("V15 campaign analyzer changed after freeze")
    codex = Path(str(contract["codex_binary"])).resolve()
    if _sha256(codex) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    execution_home = Path(str(contract["execution_codex_home"])).resolve()
    if _stable_codex_config_sha256(execution_home) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("stable local Codex config changed after freeze")
    controller_python = Path(str(contract["controller_evaluator_python"])).resolve()
    if _sha256(controller_python) != contract["controller_evaluator_python_sha256"]:
        raise ValueError("controller evaluator Python changed after freeze")
    selected = next(
        (
            row
            for row in contract["cells"]
            if int(row["execution_order"]) == order
        ),
        None,
    )
    if not isinstance(selected, dict):
        raise ValueError(f"unknown V15 execution order: {order}")
    manifest_path = Path(str(selected["arm_bundle_path"])) / "arm_manifest.json"
    if _sha256(manifest_path) != selected["arm_manifest_sha256"]:
        raise ValueError("V15 arm manifest changed after campaign freeze")
    cell = _cell(selected)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns",
        workspace_seed=Path(str(selected["workspace_seed_path"])),
        arm_bundle=Path(str(selected["arm_bundle_path"])),
        codex_binary=codex,
        execution_codex_home=execution_home,
        python=Path(str(contract["python"])),
        deepscientist_src=Path(str(contract["deepscientist_root"])),
        deepscientist_home_root=root / "deepscientist_homes",
        deepscientist_home_template=Path(
            str(contract["deepscientist_home_template"])
        ),
        autoresearch_root=Path(str(contract["autoresearch_root"])),
        remote_experiment_root=PROTOCOL_ID,
        remote_job_namespace=root.name,
        agent_timeout_seconds=1200,
        remote_timeout_seconds=180,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )

    def evaluate(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
        return evaluate_local_public_round(
            plan,
            owner_root=Path(str(selected["owner_eval_path"])),
            python=controller_python,
        )

    def agent(job: Any) -> dict[str, Any]:
        call_index = 0

        def validate(
            command: list[str],
            *,
            cwd: Path,
            env: dict[str, str],
            timeout: int,
            stage: str,
        ) -> StageInvocationResult:
            nonlocal call_index
            del command, env
            if stage != "public-validation":
                raise ValueError("local controller accepts only public validation")
            call_index += 1
            output = (
                root
                / "controller_public_validation"
                / str(selected["cell_id"])
                / f"round_{job.round_index:03d}"
                / f"call_{call_index:02d}"
            )
            report = evaluate_local_public_round(
                FixedPriorEvaluationPlan(
                    task_id=cell.task_id,
                    cell_id=cell.cell_id,
                    phase="development",
                    round_index=job.round_index,
                    workspace=cwd,
                    output_directory=output,
                    allowed_edit_surface=cell.allowed_edit_surface,
                    metric_key=cell.metric_key,
                    evaluator_sha256=cell.evaluator_sha256,
                    remote_experiment_root=PROTOCOL_ID,
                    timeout_seconds=min(timeout, resources.remote_timeout_seconds),
                ),
                owner_root=Path(str(selected["owner_eval_path"])),
                python=controller_python,
            )
            if report.get("status") != "ok":
                return StageInvocationResult(
                    1,
                    "",
                    json.dumps(report, ensure_ascii=True, sort_keys=True),
                    False,
                )
            return StageInvocationResult(
                0,
                json.dumps(report["metrics"], ensure_ascii=True, sort_keys=True),
                "",
                False,
            )

        return run_predictive_prior_v15_agent_round(job, validate=validate)

    report = run_predictive_prior_v15_cell(
        cell,
        resources,
        agent=agent,
        evaluate=evaluate,
        max_new_rounds=max_new_rounds,
    )
    report["execution_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--main-set", type=Path, required=True)
    prepare.add_argument("--arm-root", type=Path, required=True)
    prepare.add_argument("--predecessor-invalidation", type=Path, required=True)
    prepare.add_argument("--output-root", type=Path, required=True)
    run = commands.add_parser("run")
    run.add_argument("--experiment-root", type=Path, required=True)
    run.add_argument("--order", type=int, required=True)
    run.add_argument("--max-new-rounds", type=int)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare_campaign(
            main_set_path=args.main_set,
            arm_root=args.arm_root,
            predecessor_invalidation=args.predecessor_invalidation,
            output_root=args.output_root,
        )
        summary = {
            "status": report["status"],
            "cell_count": report["cell_count"],
            "expected_agent_model_calls": report["expected_agent_model_calls"],
        }
    else:
        report = run_order(
            experiment_root=args.experiment_root,
            order=args.order,
            max_new_rounds=args.max_new_rounds,
        )
        summary = report
    print(json.dumps(summary, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
