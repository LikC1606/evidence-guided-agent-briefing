#!/usr/bin/env python3
"""Freeze and run the public-only UCI physics NATIVE headroom block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_fixed_prior_arms import ARM_CONTRACT
from scripts.run_fixed_prior_agent_round import (
    FIXED_PRIOR_EXECUTION_MODEL,
    FIXED_PRIOR_REASONING_EFFORT,
    run_fixed_prior_agent_round,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    _execution_codex_config_sha256,
    run_fixed_cell,
)
from scripts.run_task_belief_agent_round import StageInvocationResult
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "uci-physics-native-headroom-v1"
CONTRACT_NAME = "NATIVE_HEADROOM_CONTRACT.json"
DECISION_NAME = "NATIVE_HEADROOM_DECISION.json"
TASK_RESULT_DIRECTORY = "task_results"
YACHT_TASK_ID = "uci-yacht-hydrodynamics-v1"
CONCRETE_TASK_ID = "uci-concrete-strength-v1"
ENERGY_TASK_ID = "uci-energy-efficiency-v1"
ALL_TASK_IDS = (YACHT_TASK_ID, CONCRETE_TASK_ID, ENERGY_TASK_ID)
RUN_TASK_IDS = (CONCRETE_TASK_ID, ENERGY_TASK_ID)
RUNNER_PATH = Path(__file__).resolve()
FIXED_AGENT_PATH = RUNNER_PATH.with_name("run_fixed_prior_agent_round.py")
FIXED_CAMPAIGN_PATH = RUNNER_PATH.with_name("run_fixed_prior_campaign.py")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _task_rows(block: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = block.get("tasks")
    if not isinstance(rows, list):
        raise ValueError("UCI block task manifests are missing")
    result = {
        str(row.get("task_id")): row
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("task_id"), str)
    }
    if tuple(block.get("task_ids", [])) != ALL_TASK_IDS or set(result) != set(
        ALL_TASK_IDS
    ):
        raise ValueError("UCI block task set changed")
    return result


def _native_arm(task_id: str, output: Path) -> None:
    atomic_write_json(
        output / "arms" / task_id / "NATIVE" / "arm_manifest.json",
        {
            "contract_version": ARM_CONTRACT,
            "task_id": task_id,
            "arm": "NATIVE",
            "evidence_enabled": False,
            "prior_enabled": False,
            "prior_timing": "none",
            "probability_mode": "none",
            "evidence_packet_sha256": None,
            "factor_text_sha256": None,
            "prior_actionability": None,
            "proposal_space": "open",
            "online_prior_update": False,
            "model_calls_per_round": 2,
            "files": [],
        },
    )


def _runtime_paths(
    *,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
) -> dict[str, str]:
    paths = {
        "codex_binary": codex_binary.expanduser().resolve(),
        "execution_codex_home": execution_codex_home.expanduser().resolve(),
        "python": python.expanduser().resolve(),
        "autoresearch_root": autoresearch_root.expanduser().resolve(),
        "deepscientist_src": deepscientist_src.expanduser().resolve(),
        "deepscientist_home_template": deepscientist_home_template.expanduser().resolve(),
    }
    required_files = ("codex_binary", "python")
    required_directories = tuple(set(paths) - set(required_files))
    for name in required_files:
        if not paths[name].is_file():
            raise FileNotFoundError(f"runtime file is missing: {name}")
    for name in required_directories:
        if not paths[name].is_dir():
            raise FileNotFoundError(f"runtime directory is missing: {name}")
    return {name: str(path) for name, path in paths.items()}


def prepare(
    *,
    package_root: Path,
    protocol_path: Path,
    output: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
) -> dict[str, Any]:
    package = package_root.expanduser().resolve()
    protocol_source = protocol_path.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    protocol = _load(protocol_source)
    block_path = package / "BLOCK_MANIFEST.json"
    block = _load(block_path)
    expected_block_hash = str(protocol["frozen_build"]["block_manifest_sha256"])
    if _sha256(block_path) != expected_block_hash:
        raise ValueError("frozen UCI block manifest hash changed")
    if (
        block.get("status") != "frozen_before_agent_or_treatment_calls"
        or block.get("hidden_metrics_computed") is not False
        or block.get("target_agent_calls_seen") is not False
        or block.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("UCI block is no longer treatment-blind")
    tasks = _task_rows(block)
    gate = block.get("headroom_gate")
    if not isinstance(gate, dict) or gate != {
        "framework": "autoresearch",
        "minimum_admitted_tasks": 2,
        "minimum_public_nrmse_improvement": 0.03,
        "minimum_screen_nrmse_improvement": 0.03,
        "replacement_allowed": False,
        "rounds": 1,
        "screen_arm": "NATIVE",
        "screen_saturation_nrmse": 0.1,
    }:
        raise ValueError("UCI Native headroom gate changed")
    runtime = _runtime_paths(
        codex_binary=codex_binary,
        execution_codex_home=execution_codex_home,
        python=python,
        autoresearch_root=autoresearch_root,
        deepscientist_src=deepscientist_src,
        deepscientist_home_template=deepscientist_home_template,
    )
    root.mkdir(parents=True)
    shutil.copy2(protocol_source, root / "PROTOCOL_SNAPSHOT.json")
    for task_id in RUN_TASK_IDS:
        source = package / task_id / "agent_seed"
        workspace = root / "tasks" / task_id / "workspace_seed"
        shutil.copytree(source, workspace)
        contract = _load(workspace / "task_contract.json")
        contract["round_budget"] = 1
        contract["public_promotion_threshold"] = 0.03
        atomic_write_json(workspace / "task_contract.json", contract)
        with (workspace / "program.md").open(
            "a", encoding="utf-8", newline="\n"
        ) as stream:
            stream.write(
                "\nThis frozen headroom screen allows exactly one Native research "
                "round. No evidence, feature semantics, task identity, or task-start "
                "prior is available. Public improvement must reach 0.03; hidden "
                "evaluation is disabled.\n"
            )
        _native_arm(task_id, root)
    config_path = Path(runtime["execution_codex_home"]) / "config.toml"
    rows = []
    for order, task_id in enumerate(RUN_TASK_IDS, start=1):
        task = tasks[task_id]
        rows.append(
            {
                "order": order,
                "task_id": task_id,
                "baseline_public_nrmse": float(
                    task["baseline_metrics"]["public"]["nrmse"]
                ),
                "baseline_screen_nrmse": float(
                    task["baseline_metrics"]["screen"]["nrmse"]
                ),
                "evaluator_sha256": str(task["evaluator_sha256"]),
            }
        )
    yacht = tasks[YACHT_TASK_ID]
    contract = {
        "contract_version": "egab.uci_physics_native_headroom_contract.v1",
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_native_agent_calls",
        "task_order": list(RUN_TASK_IDS),
        "complete_fixed_task_set": list(ALL_TASK_IDS),
        "framework": "autoresearch",
        "arm": "NATIVE",
        "rounds_per_called_task": 1,
        "model": FIXED_PRIOR_EXECUTION_MODEL,
        "reasoning_effort": FIXED_PRIOR_REASONING_EFFORT,
        "minimum_public_nrmse_improvement": 0.03,
        "minimum_screen_nrmse_improvement": 0.03,
        "screen_saturation_nrmse": 0.1,
        "minimum_admitted_tasks": 2,
        "replacement_allowed": False,
        "automatic_retry": False,
        "run_all_called_tasks_even_if_first_rejects": True,
        "candidate_set_fixed": False,
        "proposal_space": "open_python_regressor",
        "prior_mounted": False,
        "evidence_mounted": False,
        "hidden_evaluation_allowed": False,
        "hidden_metrics_computed": False,
        "treatment_outcomes_seen": False,
        "package_root": str(package),
        "block_manifest_sha256": expected_block_hash,
        "protocol_snapshot_sha256": _sha256(root / "PROTOCOL_SNAPSHOT.json"),
        "code_sha256": {
            "runner": _sha256(RUNNER_PATH),
            "fixed_agent": _sha256(FIXED_AGENT_PATH),
            "fixed_campaign": _sha256(FIXED_CAMPAIGN_PATH),
        },
        "runtime": runtime,
        "codex_binary_sha256": _sha256(Path(runtime["codex_binary"])),
        "execution_codex_config_sha256": _execution_codex_config_sha256(config_path),
        "workspace_seed_sha256": {
            task_id: _tree_sha256(root / "tasks" / task_id / "workspace_seed")
            for task_id in RUN_TASK_IDS
        },
        "native_arm_sha256": {
            task_id: _tree_sha256(root / "arms" / task_id / "NATIVE")
            for task_id in RUN_TASK_IDS
        },
        "deterministic_rejection": {
            "task_id": YACHT_TASK_ID,
            "reason": "frozen_starter_screen_nrmse_at_or_below_saturation_threshold",
            "baseline_public_nrmse": float(
                yacht["baseline_metrics"]["public"]["nrmse"]
            ),
            "baseline_screen_nrmse": float(
                yacht["baseline_metrics"]["screen"]["nrmse"]
            ),
            "model_invocations": 0,
        },
        "rows": rows,
    }
    atomic_write_json(root / CONTRACT_NAME, contract)
    yacht_result = {
        "contract_version": "egab.uci_physics_native_task_result.v1",
        "status": "complete",
        "decision": "reject_task",
        "task_id": YACHT_TASK_ID,
        "rejection_reason": contract["deterministic_rejection"]["reason"],
        "baseline_public_nrmse": contract["deterministic_rejection"][
            "baseline_public_nrmse"
        ],
        "baseline_screen_nrmse": contract["deterministic_rejection"][
            "baseline_screen_nrmse"
        ],
        "model_invocations": 0,
        "hidden_evaluation_used": False,
        "treatment_outcomes_seen": False,
    }
    _write_task_result(root, yacht_result)
    return contract


def _validate_frozen_execution(root: Path, contract: dict[str, Any]) -> None:
    if (
        contract.get("contract_version")
        != "egab.uci_physics_native_headroom_contract.v1"
        or contract.get("status") != "frozen_before_native_agent_calls"
        or contract.get("task_order") != list(RUN_TASK_IDS)
        or contract.get("automatic_retry") is not False
        or contract.get("hidden_evaluation_allowed") is not False
    ):
        raise ValueError("UCI Native headroom contract is not executable")
    code_paths = {
        "runner": RUNNER_PATH,
        "fixed_agent": FIXED_AGENT_PATH,
        "fixed_campaign": FIXED_CAMPAIGN_PATH,
    }
    for name, path in code_paths.items():
        if _sha256(path) != contract["code_sha256"][name]:
            raise ValueError(f"frozen execution code changed: {name}")
    package = Path(str(contract["package_root"])).resolve()
    if _sha256(package / "BLOCK_MANIFEST.json") != contract["block_manifest_sha256"]:
        raise ValueError("frozen UCI block changed after headroom freeze")
    if _sha256(root / "PROTOCOL_SNAPSHOT.json") != contract["protocol_snapshot_sha256"]:
        raise ValueError("headroom protocol snapshot changed")
    runtime = contract["runtime"]
    if _sha256(Path(str(runtime["codex_binary"]))) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    config_path = Path(str(runtime["execution_codex_home"])) / "config.toml"
    if (
        _execution_codex_config_sha256(config_path)
        != contract["execution_codex_config_sha256"]
    ):
        raise ValueError("local Codex model config changed after freeze")
    for task_id in RUN_TASK_IDS:
        workspace = root / "tasks" / task_id / "workspace_seed"
        arm = root / "arms" / task_id / "NATIVE"
        if _tree_sha256(workspace) != contract["workspace_seed_sha256"][task_id]:
            raise ValueError(f"frozen workspace changed: {task_id}")
        if _tree_sha256(arm) != contract["native_arm_sha256"][task_id]:
            raise ValueError(f"frozen Native arm changed: {task_id}")
        if any(workspace.rglob("*labels.csv")) or (root / "owner_eval").exists():
            raise ValueError("owner labels leaked into the agent execution package")


def _owner_evaluate(
    *,
    contract: dict[str, Any],
    task_id: str,
    phase: str,
    workspace: Path,
    output: Path,
    timeout_seconds: int,
) -> dict[str, Any]:
    if phase not in {"public", "screen"}:
        raise ValueError("Native headroom evaluation is public/screen only")
    package = Path(str(contract["package_root"])).resolve()
    owner = package / task_id / "owner_eval"
    expected_hash = next(
        str(row["evaluator_sha256"])
        for row in contract["rows"]
        if row["task_id"] == task_id
    )
    if output.exists():
        raise FileExistsError(output)
    environment = dict(os.environ)
    for key in (
        "DS_JUMP_PASSWORD",
        "DS_TARGET_PASSWORD",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        environment.pop(key, None)
    command = [
        str(contract["runtime"]["python"]),
        str(owner / "launcher.py"),
        "--task-id",
        task_id,
        "--phase",
        phase,
        "--owner-evaluator-root",
        str(owner),
        "--workspace",
        str(workspace),
        "--output-dir",
        str(output),
    ]
    completed = subprocess.run(
        command,
        cwd=workspace,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout_seconds,
        env=environment,
    )
    if completed.returncode != 0:
        return {
            "status": "failed",
            "return_code": completed.returncode,
            "stdout": completed.stdout[-2000:],
            "stderr": completed.stderr[-2000:],
            "phase": phase,
        }
    metrics = _load(output / "metrics.json")
    if (
        metrics.get("task_id") != task_id
        or metrics.get("split") != phase
        or metrics.get("evaluator_sha256") != expected_hash
    ):
        raise ValueError("owner evaluator identity mismatch")
    return {
        "status": "ok",
        "return_code": completed.returncode,
        "stdout": completed.stdout[-2000:],
        "stderr": completed.stderr[-2000:],
        "phase": phase,
        "metrics": metrics,
        "evaluator_sha256": expected_hash,
    }


def _valid_nrmse(report: dict[str, Any]) -> float | None:
    metrics = report.get("metrics")
    if not isinstance(metrics, dict):
        return None
    value = metrics.get("nrmse")
    if (
        metrics.get("status") != "ok"
        or metrics.get("submission_valid") is not True
        or isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        return None
    return float(value)


def task_gate_result(
    *,
    task_id: str,
    baseline_public: float,
    baseline_screen: float,
    final_public: float | None,
    final_screen: float | None,
    minimum_improvement: float = 0.03,
    saturation_threshold: float = 0.1,
) -> dict[str, Any]:
    public_improvement = (
        baseline_public - final_public if final_public is not None else None
    )
    screen_improvement = (
        baseline_screen - final_screen if final_screen is not None else None
    )
    public_passed = (
        public_improvement is not None
        and public_improvement + 1.0e-12 >= minimum_improvement
    )
    screen_passed = (
        screen_improvement is not None
        and screen_improvement + 1.0e-12 >= minimum_improvement
    )
    unsaturated = final_screen is not None and final_screen > saturation_threshold
    passed = public_passed and screen_passed and unsaturated
    return {
        "task_id": task_id,
        "decision": "pass_to_prior_construction" if passed else "reject_task",
        "baseline_public_nrmse": baseline_public,
        "final_public_nrmse": final_public,
        "public_nrmse_improvement": public_improvement,
        "minimum_public_nrmse_improvement": minimum_improvement,
        "public_gate_passed": public_passed,
        "baseline_screen_nrmse": baseline_screen,
        "final_screen_nrmse": final_screen,
        "screen_nrmse_improvement": screen_improvement,
        "minimum_screen_nrmse_improvement": minimum_improvement,
        "screen_improvement_gate_passed": screen_passed,
        "screen_saturation_nrmse": saturation_threshold,
        "screen_unsaturated": unsaturated,
    }


def _write_task_result(root: Path, result: dict[str, Any]) -> None:
    task_id = str(result["task_id"])
    directory = root / TASK_RESULT_DIRECTORY
    atomic_write_json(directory / f"{task_id}.json", result)
    lines = [
        f"# {task_id} Native Headroom",
        "",
        f"- Status: `{result['status']}`",
        f"- Decision: `{result['decision']}`",
        f"- Model invocations: `{result.get('model_invocations', 0)}`",
        f"- Hidden evaluation used: `{str(result.get('hidden_evaluation_used', False)).lower()}`",
    ]
    if "final_public_nrmse" in result:
        lines.extend(
            [
                f"- Public NRMSE: `{result['final_public_nrmse']}`",
                f"- Public improvement: `{result['public_nrmse_improvement']}`",
                f"- Screen NRMSE: `{result['final_screen_nrmse']}`",
                f"- Screen improvement: `{result['screen_nrmse_improvement']}`",
                f"- Screen unsaturated: `{str(result['screen_unsaturated']).lower()}`",
            ]
        )
    (directory / f"{task_id}.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


def _row(contract: dict[str, Any], task_id: str) -> dict[str, Any]:
    return next(row for row in contract["rows"] if row["task_id"] == task_id)


def _cell(contract: dict[str, Any], task_id: str) -> FixedPriorCell:
    row = _row(contract, task_id)
    return FixedPriorCell(
        cell_id=(
            f"{PROTOCOL_ID}|development|{row['order']}|{task_id}|"
            "autoresearch|NATIVE|r1"
        ),
        task_id=task_id,
        framework="autoresearch",
        arm="NATIVE",
        seed=1,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="nrmse",
        baseline_metric=float(row["baseline_screen_nrmse"]),
        evaluator_sha256=str(row["evaluator_sha256"]),
        counted=False,
    )


def run_task(*, experiment_root: Path, task_id: str) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    _validate_frozen_execution(root, contract)
    if task_id not in RUN_TASK_IDS:
        raise ValueError("only Concrete and Energy require Native agent calls")
    result_path = root / TASK_RESULT_DIRECTORY / f"{task_id}.json"
    if result_path.is_file():
        return _load(result_path)
    task_index = RUN_TASK_IDS.index(task_id)
    if (
        task_index
        and not (
            root / TASK_RESULT_DIRECTORY / f"{RUN_TASK_IDS[task_index - 1]}.json"
        ).is_file()
    ):
        raise ValueError("UCI Native tasks must run in the frozen order")
    cell = _cell(contract, task_id)
    runtime = contract["runtime"]
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / task_id / "workspace_seed",
        arm_bundle=root / "arms" / task_id / "NATIVE",
        codex_binary=Path(str(runtime["codex_binary"])),
        execution_codex_home=Path(str(runtime["execution_codex_home"])),
        python=Path(str(runtime["python"])),
        deepscientist_src=Path(str(runtime["deepscientist_src"])),
        deepscientist_home_root=root / "unused_deepscientist_homes",
        deepscientist_home_template=Path(str(runtime["deepscientist_home_template"])),
        autoresearch_root=Path(str(runtime["autoresearch_root"])),
        remote_experiment_root="local-owner-only-uci-native-headroom",
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=180,
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
    )
    validation_call = 0

    def validate(
        command: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        timeout: int,
        stage: str,
    ) -> StageInvocationResult:
        nonlocal validation_call
        del command, env
        if stage != "public-validation":
            raise ValueError("controller only accepts public validation")
        validation_call += 1
        report = _owner_evaluate(
            contract=contract,
            task_id=task_id,
            phase="public",
            workspace=cwd,
            output=(
                root
                / "controller_public_validation"
                / task_id
                / f"call_{validation_call:02d}"
            ),
            timeout_seconds=min(timeout, resources.remote_timeout_seconds),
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

    def agent(job: Any) -> dict[str, Any]:
        return run_fixed_prior_agent_round(job, validate=validate)

    def evaluate(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
        if plan.phase != "development":
            raise ValueError("UCI Native screen must remain development-only")
        public = _owner_evaluate(
            contract=contract,
            task_id=task_id,
            phase="public",
            workspace=plan.workspace,
            output=plan.output_directory / "final_public",
            timeout_seconds=plan.timeout_seconds,
        )
        screen = _owner_evaluate(
            contract=contract,
            task_id=task_id,
            phase="screen",
            workspace=plan.workspace,
            output=plan.output_directory / "final_screen",
            timeout_seconds=plan.timeout_seconds,
        )
        public_value = _valid_nrmse(public)
        screen_value = _valid_nrmse(screen)
        if public_value is None or screen_value is None:
            return {
                "status": "failed",
                "task_id": task_id,
                "public": public,
                "screen": screen,
                "hidden_evaluation_used": False,
            }
        return {
            "contract_version": "egab.uci_physics_native_evaluation.v1",
            "status": "ok",
            "task_id": task_id,
            "phase": "development",
            "metric_key": "nrmse",
            "metric_value": screen_value,
            "evaluator_sha256": plan.evaluator_sha256,
            "metrics": screen["metrics"],
            "public_metrics": public["metrics"],
            "screen_metrics": screen["metrics"],
            "hidden_evaluation_used": False,
        }

    status = run_fixed_cell(
        cell,
        resources,
        agent=agent,
        evaluate=evaluate,
        max_new_rounds=1,
    )
    if status.get("status") != "complete":
        result = {
            "contract_version": "egab.uci_physics_native_task_result.v1",
            "status": "failed",
            "decision": "reject_task",
            "task_id": task_id,
            "rejection_reason": "native_agent_or_evaluator_failed",
            "cell_status": status,
            "automatic_retry": False,
            "hidden_evaluation_used": False,
            "treatment_outcomes_seen": False,
        }
        _write_task_result(root, result)
        return result
    frozen = Path(str(status["cell_root"])) / "rounds" / "round_001"
    agent_report = _load(frozen / "agent_report.json")
    evaluation = _load(frozen / "evaluation.json")
    row = _row(contract, task_id)
    final_public = _valid_nrmse({"metrics": evaluation.get("public_metrics")})
    final_screen = _valid_nrmse({"metrics": evaluation.get("screen_metrics")})
    gate = task_gate_result(
        task_id=task_id,
        baseline_public=float(row["baseline_public_nrmse"]),
        baseline_screen=float(row["baseline_screen_nrmse"]),
        final_public=final_public,
        final_screen=final_screen,
        minimum_improvement=float(contract["minimum_public_nrmse_improvement"]),
        saturation_threshold=float(contract["screen_saturation_nrmse"]),
    )
    result = {
        "contract_version": "egab.uci_physics_native_task_result.v1",
        "status": "complete",
        **gate,
        "framework": "autoresearch",
        "arm": "NATIVE",
        "rounds": 1,
        "model": contract["model"],
        "reasoning_effort": contract["reasoning_effort"],
        "model_invocations": int(agent_report.get("model_invocations", 0)),
        "candidate_promoted_on_public": bool(
            agent_report.get("public_selection", {}).get("candidate_promoted", False)
        ),
        "hypothesis": _load(frozen / "scientific_hypothesis.json"),
        "cell_status": status,
        "automatic_retry": False,
        "hidden_evaluation_used": False,
        "treatment_outcomes_seen": False,
    }
    _write_task_result(root, result)
    return result


def finalize(*, experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    _validate_frozen_execution(root, contract)
    results = []
    for task_id in ALL_TASK_IDS:
        path = root / TASK_RESULT_DIRECTORY / f"{task_id}.json"
        if not path.is_file():
            raise ValueError(f"Native task result is missing: {task_id}")
        result = _load(path)
        if result.get("hidden_evaluation_used") is not False:
            raise ValueError("hidden metric appeared in Native headroom results")
        results.append(result)
    admitted = [
        str(result["task_id"])
        for result in results
        if result.get("status") == "complete"
        and result.get("decision") == "pass_to_prior_construction"
    ]
    passed = len(admitted) >= int(contract["minimum_admitted_tasks"])
    decision = {
        "contract_version": "egab.uci_physics_native_headroom_decision.v1",
        "status": "complete",
        "decision": "pass_to_prior_construction" if passed else "close_block",
        "admitted_task_ids": admitted,
        "admitted_task_count": len(admitted),
        "minimum_admitted_tasks": int(contract["minimum_admitted_tasks"]),
        "fixed_task_ids": list(ALL_TASK_IDS),
        "replacement_allowed": False,
        "automatic_retry": False,
        "hidden_metrics_computed": False,
        "treatment_outcomes_seen": False,
        "task_results": results,
    }
    atomic_write_json(root / DECISION_NAME, decision)
    lines = [
        "# UCI Physical Prior Block Native Headroom Decision",
        "",
        f"- Decision: `{decision['decision']}`",
        f"- Admitted tasks: `{len(admitted)}/3`",
        f"- Required: `{decision['minimum_admitted_tasks']}`",
        f"- Hidden metrics computed: `false`",
        f"- Treatment outcomes seen: `false`",
        "",
        "| Task | Status | Decision | Public NRMSE | Screen NRMSE |",
        "|---|---|---|---:|---:|",
    ]
    for result in results:
        lines.append(
            "| {task} | {status} | {decision} | {public} | {screen} |".format(
                task=result["task_id"],
                status=result["status"],
                decision=result["decision"],
                public=result.get("final_public_nrmse", "n/a"),
                screen=result.get("final_screen_nrmse", "n/a"),
            )
        )
    (root / "NATIVE_HEADROOM_DECISION.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return decision


def run_all(*, experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    reports = [
        run_task(experiment_root=root, task_id=task_id) for task_id in RUN_TASK_IDS
    ]
    decision = finalize(experiment_root=root)
    return {
        "status": "complete",
        "task_reports": reports,
        "decision": decision,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--package-root", type=Path, required=True)
    prepare_parser.add_argument("--protocol", type=Path, required=True)
    prepare_parser.add_argument("--output", type=Path, required=True)
    prepare_parser.add_argument("--codex-binary", type=Path, required=True)
    prepare_parser.add_argument("--execution-codex-home", type=Path, required=True)
    prepare_parser.add_argument("--python", type=Path, required=True)
    prepare_parser.add_argument("--autoresearch-root", type=Path, required=True)
    prepare_parser.add_argument("--deepscientist-src", type=Path, required=True)
    prepare_parser.add_argument(
        "--deepscientist-home-template", type=Path, required=True
    )
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--task-id", choices=RUN_TASK_IDS, required=True)
    all_parser = commands.add_parser("run-all")
    all_parser.add_argument("--experiment-root", type=Path, required=True)
    finalize_parser = commands.add_parser("finalize")
    finalize_parser.add_argument("--experiment-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            package_root=args.package_root,
            protocol_path=args.protocol,
            output=args.output,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            autoresearch_root=args.autoresearch_root,
            deepscientist_src=args.deepscientist_src,
            deepscientist_home_template=args.deepscientist_home_template,
        )
    elif args.command == "run":
        report = run_task(experiment_root=args.experiment_root, task_id=args.task_id)
    elif args.command == "run-all":
        report = run_all(experiment_root=args.experiment_root)
    else:
        report = finalize(experiment_root=args.experiment_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    if args.command == "prepare":
        return 0
    return 0 if report.get("status") in {"complete", "ok"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
