#!/usr/bin/env python3
"""Freeze and execute the local-Codex PriorBench v1 campaign."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.run_fixed_prior_agent_round as fixed_runner
import scripts.run_fixed_prior_campaign as campaign_runner
import scripts.run_task_belief_agent_round as task_belief_runner
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    run_fixed_cell,
)
from scripts.run_task_belief_agent_round import StageInvocationResult
from scripts.task_prior_contracts import atomic_write_json


CAMPAIGN_CONTRACT = "egab.priorbench_v1_campaign.v1"
CAMPAIGN_CONTRACTS = {
    CAMPAIGN_CONTRACT,
    "egab.priorbench_v2_campaign.v1",
    "egab.priorbench_v2_heldout_campaign.v1",
}
BASELINE_CONTRACT = "egab.priorbench_v1_frozen_baselines.v1"
EXECUTION_CONTRACT = "egab.priorbench_v1_execution.v1"
EVALUATION_CONTRACT = "egab.priorbench_v1_local_evaluation.v1"
CELL_VALIDATION_CONTRACT = "egab.priorbench_v1_cell_validation.v1"
EXECUTION_CONTRACT_NAME = "PRIORBENCH_EXECUTION_CONTRACT.json"
CAMPAIGN_NAME = "PRIORBENCH_192_CELL_MANIFEST.json"
BASELINE_RELATIVE = Path("baseline_evaluations") / "PRIORBENCH_BASELINES.json"
OWNER_SUITE_NAME = "OWNER_PACKAGE_SUITE.json"
ARM_SUITE_NAME = "ARM_SUITE.json"
CAMPAIGN_DIRECTORY = "counted_campaign"
LEDGER_NAME = "PRIORBENCH_RUN_LEDGER.json"
SNAPSHOT_DIRECTORY = "execution_code_snapshot"
PRIMARY_METRIC = "roc_auc"
PRIMARY_ENDPOINT = "paired_raw_first_hypothesis_hidden_roc_auc"
SECONDARY_FINAL_ENDPOINT = "public_selected_final_hidden_roc_auc"
DEFAULT_ROOT = Path(r"D:\My work\egab_runs\priorbench_v1_frozen_20260726")
DEFAULT_CODEX = Path(
    r"C:\Users\Administrator\.vscode\extensions"
    r"\openai.chatgpt-26.5721.30844-win32-x64"
    r"\bin\windows-x86_64\codex.exe"
)
DEFAULT_EXECUTION_CODEX_HOME = Path(
    r"D:\My work\ds_runtime_codex_home_v14_fallback"
)
DEFAULT_DS_ROOT = Path(r"D:\My work\DeepScientist-current")
DEFAULT_DS_TEMPLATE = Path(r"D:\My work\ds_local_codex_home")
DEFAULT_AUTORESEARCH_ROOT = Path(r"D:\My work\external_benchmarks\autoresearch")
DEFAULT_OWNER_PYTHON = Path(
    r"C:\Users\Administrator\AppData\Local\Programs\Python"
    r"\Python312\python.exe"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path, include: Callable[[Path], bool]) -> str:
    directory = root.expanduser().resolve()
    digest = hashlib.sha256()
    paths = sorted(
        (path for path in directory.rglob("*") if path.is_file() and include(path)),
        key=lambda path: path.relative_to(directory).as_posix(),
    )
    if not paths:
        raise ValueError(f"no files selected for tree hash: {directory}")
    for path in paths:
        relative = path.relative_to(directory).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _source_tree_sha256(repository: Path) -> str:
    return _tree_sha256(
        repository,
        lambda path: (
            "__pycache__" not in path.parts
            and path.suffix.lower() in {".py", ".json"}
            and path.parts[-2] in {"scripts", "schemas"}
        ),
    )


def _deepscientist_tree_sha256(root: Path) -> str:
    return _tree_sha256(
        root / "src",
        lambda path: "__pycache__" not in path.parts
        and path.suffix.lower() in {".py", ".md", ".yaml", ".yml", ".toml"},
    )


def _template_config_sha256(root: Path) -> str:
    return _tree_sha256(
        root / "config",
        lambda path: path.suffix.lower() in {".yaml", ".yml", ".json", ".toml"},
    )


def _python_identity(python: Path) -> dict[str, Any]:
    executable = python.expanduser().resolve()
    command = [
        str(executable),
        "-c",
        (
            "import importlib.metadata as m,json,platform,sys;"
            "names=('numpy','pandas','scikit-learn','scipy');"
            "print(json.dumps({'executable':sys.executable,"
            "'python':platform.python_version(),"
            "'packages':{n:(m.version(n) if True else None) for n in names}}))"
        ),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"Python identity probe failed: {completed.stderr[-500:]}")
    identity = json.loads(completed.stdout)
    if not isinstance(identity, dict):
        raise ValueError("Python identity probe returned a non-object")
    identity["binary_sha256"] = _sha256(executable)
    return identity


def _arm_suite_name(campaign: dict[str, Any]) -> str:
    name = campaign.get("arm_suite_name", ARM_SUITE_NAME)
    if name not in {ARM_SUITE_NAME, "ARM_SUITE_V2.json"}:
        raise ValueError("unsupported PriorBench arm suite name")
    return str(name)


def _core_paths(
    campaign_contract: str = CAMPAIGN_CONTRACT,
) -> dict[str, Path]:
    freezer = {
        "egab.priorbench_v2_campaign.v1": "freeze_priorbench_v2_campaign.py",
        "egab.priorbench_v2_heldout_campaign.v1": (
            "freeze_priorbench_v2_heldout_campaign.py"
        ),
    }.get(campaign_contract, "freeze_priorbench_v1_campaign.py")
    return {
        "priorbench_runner": Path(__file__).resolve(),
        "fixed_prior_campaign": Path(campaign_runner.__file__).resolve(),
        "fixed_prior_agent_round": Path(fixed_runner.__file__).resolve(),
        "task_belief_agent_round": Path(task_belief_runner.__file__).resolve(),
        "baseline_scorer": Path(__file__).with_name(
            "score_priorbench_v1_baselines.py"
        ),
        "campaign_freezer": Path(__file__).with_name(
            freezer
        ),
    }


def _validate_frozen_inputs(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    campaign_path = root / CAMPAIGN_NAME
    baseline_path = root / BASELINE_RELATIVE
    campaign = _load_json(campaign_path)
    baseline = _load_json(baseline_path)
    if campaign.get("contract_version") not in CAMPAIGN_CONTRACTS:
        raise ValueError("invalid PriorBench campaign contract")
    if campaign.get("status") != "frozen_before_first_priorbench_agent_call":
        raise ValueError("PriorBench campaign is not frozen before agent calls")
    if campaign.get("target_agent_calls_seen") is not False:
        raise ValueError("PriorBench target agent calls were already observed")
    declared_cell_count = campaign.get("cell_count")
    if (
        isinstance(declared_cell_count, bool)
        or not isinstance(declared_cell_count, int)
        or declared_cell_count < 1
        or len(campaign.get("cells", [])) != declared_cell_count
    ):
        raise ValueError("PriorBench campaign cell count is inconsistent")
    if campaign.get("contract_version") != "egab.priorbench_v2_heldout_campaign.v1" and declared_cell_count != 192:
        raise ValueError("legacy PriorBench campaign must contain 192 cells")
    if campaign.get("primary_endpoint") not in {
        PRIMARY_ENDPOINT,
        "stratified_raw_first_hypothesis_hidden_roc_auc_delta",
    }:
        raise ValueError("PriorBench primary endpoint changed")
    if campaign.get("invalid_candidate_primary_policy") != "frozen_incumbent_utility":
        raise ValueError("PriorBench invalid-candidate policy changed")
    if baseline.get("contract_version") != BASELINE_CONTRACT:
        raise ValueError("invalid PriorBench baseline contract")
    if baseline.get("campaign_manifest_sha256") != _sha256(campaign_path):
        raise ValueError("PriorBench baseline is not bound to this campaign")
    if baseline.get("used_for_task_or_cell_selection") is not False:
        raise ValueError("PriorBench baseline was used for selection")
    if baseline.get("used_for_invalid_candidate_itt_fallback") is not True:
        raise ValueError("PriorBench ITT fallback is not frozen")
    if {str(row["task_id"]) for row in baseline.get("tasks", [])} != set(
        campaign["task_ids"]
    ):
        raise ValueError("PriorBench baseline task set changed")
    package_root = Path(str(campaign["package_root"])).resolve()
    owner_path = package_root / OWNER_SUITE_NAME
    arm_path = package_root / _arm_suite_name(campaign)
    if _sha256(owner_path) != campaign["owner_package_suite_sha256"]:
        raise ValueError("PriorBench owner suite changed")
    if _sha256(arm_path) != campaign["arm_suite_sha256"]:
        raise ValueError("PriorBench arm suite changed")
    return campaign, baseline


def _validate_pre_output_execution_failure(root: Path) -> dict[str, Any]:
    superseded_root = root.expanduser().resolve()
    contract_path = superseded_root / EXECUTION_CONTRACT_NAME
    contract = _load_json(contract_path)
    if contract.get("contract_version") != EXECUTION_CONTRACT:
        raise ValueError("superseded PriorBench execution contract is invalid")
    campaign_root = Path(str(contract["campaign_root"])).resolve()
    status_paths = sorted(campaign_root.glob("cell-*/cell_status.json"))
    if len(status_paths) != 1:
        raise ValueError("provider recovery requires exactly one attempted cell")
    status_path = status_paths[0]
    status = _load_json(status_path)
    stage = status.get("stage_report")
    provider_failure = False
    sandbox_failure = False
    setup_failure = False
    if isinstance(stage, dict):
        stages = stage.get("stages")
        first_stage = (
            stages[0] if isinstance(stages, list) and len(stages) == 1 else None
        )
        stage_text = json.dumps(first_stage, ensure_ascii=True, sort_keys=True)
        provider_failure = (
            stage.get("status") == "failed"
            and stage.get("errors") == ["open-proposal_process_failed"]
            and stage.get("model_invocations") == 1
            and stage.get("model_tokens") == 0
            and stage.get("usage") == {"input_tokens": 0, "output_tokens": 0}
            and first_stage is not None
            and first_stage.get("stage") == "open-proposal"
            and first_stage.get("return_code") == 1
            and any(code in stage_text for code in ("429", "503"))
        )
        sandbox_failure = (
            stage.get("status") == "failed"
            and stage.get("model_invocations") == 1
            and isinstance(stage.get("model_tokens"), int)
            and stage.get("model_tokens", 0) > 0
            and first_stage is not None
            and first_stage.get("stage") == "open-proposal"
            and first_stage.get("return_code") == 0
            and "invalid_blinded_trace" in " ".join(stage.get("errors", []))
            and "apply_patch" in stage_text
            and "filesystem sandbox" in stage_text
        )
    setup_failure = stage is None and _is_deepscientist_path_length_failure(status)
    if (
        status.get("status") != "failed"
        or status.get("failure_stage") != "agent"
        or status.get("completed_rounds") != []
        or not (provider_failure or setup_failure or sandbox_failure)
    ):
        raise ValueError("superseded cell is not an allowed zero-output failure")
    cell_root = status_path.parent
    forbidden = [
        cell_root / "rounds",
        cell_root / "workspace" / fixed_runner.CANDIDATE_EDIT_SURFACE_NAME,
    ]
    placeholders = [
        cell_root / "workspace" / "scientific_hypothesis.json",
        cell_root / "workspace" / "evidence_use_trace.json",
    ]
    if any(path.exists() for path in forbidden) or any(
        path.is_file() and path.stat().st_size > 0 for path in placeholders
    ):
        raise ValueError("provider recovery found target model or candidate artifacts")
    return {
        "root": str(superseded_root),
        "execution_contract_sha256": _sha256(contract_path),
        "failed_cell_status": str(status_path),
        "failed_cell_status_sha256": _sha256(status_path),
        "failed_cell_id": status["cell_id"],
        "failed_execution_order": 1,
        "failure_class": (
            "pre_output_provider_unavailable"
            if provider_failure
            else "pre_artifact_windows_split_writable_sandbox"
            if sandbox_failure
            else "pre_output_deepscientist_path_length"
        ),
        "failed_stage": (
            "open-proposal"
            if provider_failure or sandbox_failure
            else "agent_setup"
        ),
        "model_invocations": 1 if provider_failure or sandbox_failure else 0,
        "model_tokens": int(stage.get("model_tokens", 0)) if isinstance(stage, dict) else 0,
        "completed_rounds": 0,
        "target_hypotheses_seen": 0,
        "target_metrics_seen": 0,
        "automatic_retry_used": False,
        "replacement_policy": "restart_entire_192_cell_block_after_zero-output_failure",
        "superseded_prior_recovery": (
            contract.get("supersedes_pre_artifact_execution_failure")
            or contract.get("supersedes_pre_output_execution_failure")
            or contract.get("supersedes_pre_output_provider_failure")
            or contract.get("supersedes_aborted_infrastructure_campaign")
        ),
    }


def _is_deepscientist_path_length_failure(status: dict[str, Any]) -> bool:
    error_text = str(status.get("error", ""))
    return (
        status.get("status") == "failed"
        and status.get("failure_stage") == "agent"
        and status.get("completed_rounds") == []
        and "failed to initialize DeepScientist quest" in error_text
        and "FileNotFoundError" in error_text
        and ".tmp-" in error_text
    )


def _is_deepscientist_skill_alias_audit_failure(status: dict[str, Any]) -> bool:
    stage = status.get("stage_report")
    if not isinstance(stage, dict):
        return False
    errors = stage.get("errors")
    if not isinstance(errors, list) or "undeclared_shell_command" not in errors:
        return False
    return (
        status.get("status") == "failed"
        and status.get("framework") == "deepscientist"
        and status.get("failure_stage") == "agent"
        and status.get("completed_rounds") == []
    )


def _is_autoresearch_windows_split_writable_sandbox_failure(
    status: dict[str, Any],
) -> bool:
    stage = status.get("stage_report")
    if not isinstance(stage, dict):
        return False
    errors = stage.get("errors")
    stages = stage.get("stages")
    first_stage = (
        stages[0] if isinstance(stages, list) and len(stages) == 1 else None
    )
    if (
        not isinstance(errors, list)
        or len(errors) != 1
        or not str(errors[0]).startswith("invalid_blinded_trace:")
        or not isinstance(first_stage, dict)
    ):
        return False
    stage_text = json.dumps(first_stage, ensure_ascii=True, sort_keys=True).lower()
    return (
        status.get("status") == "failed"
        and status.get("framework") == "autoresearch"
        and status.get("failure_stage") == "agent"
        and status.get("completed_rounds") == []
        and stage.get("model_invocations") == 1
        and first_stage.get("stage") == "open-proposal"
        and first_stage.get("return_code") == 0
        and "apply_patch" in stage_text
        and "split writable root sets" in stage_text
        and "refusing to run unsandboxed" in stage_text
    )


def _validate_aborted_infrastructure_campaign(root: Path) -> dict[str, Any]:
    superseded_root = root.expanduser().resolve()
    contract_path = superseded_root / EXECUTION_CONTRACT_NAME
    contract = _load_json(contract_path)
    if contract.get("contract_version") != EXECUTION_CONTRACT:
        raise ValueError("superseded PriorBench execution contract is invalid")
    campaign_root = Path(str(contract["campaign_root"])).resolve()
    status_paths = sorted(campaign_root.glob("cell-*/cell_status.json"))
    if len(status_paths) < 2:
        raise ValueError("partial infrastructure restart requires multiple attempted cells")
    statuses = [(path, _load_json(path)) for path in status_paths]
    allowed_states = {"complete", "failed", "running"}
    if any(str(status.get("status")) not in allowed_states for _, status in statuses):
        raise ValueError("superseded campaign contains an unsupported cell state")
    failed_pairs = [
        (path, status) for path, status in statuses if status.get("status") == "failed"
    ]
    failed = [status for _, status in failed_pairs]
    path_length_failure = bool(failed) and all(
        _is_deepscientist_path_length_failure(row) for row in failed
    )
    skill_alias_failure = (
        bool(failed)
        and all(_is_deepscientist_skill_alias_audit_failure(row) for row in failed)
        and any(
            row.get("stage_report", {}).get("errors")
            == ["undeclared_shell_command"]
            for row in failed
        )
        and all(
            (
                path.parent
                / "workspace"
                / ".ds"
                / "codex-home"
                / "skills"
                / "egab-open-proposal"
                / "SKILL.md"
            ).is_file()
            for path, _ in failed_pairs
        )
    )
    split_writable_sandbox_failure = (
        bool(failed_pairs)
        and all(
            _is_autoresearch_windows_split_writable_sandbox_failure(status)
            for _, status in failed_pairs
        )
        and all(
            not (path.parent / "rounds").exists()
            and not (path.parent / "workspace" / "candidate_edit_surface").exists()
            and all(
                not artifact.is_file() or artifact.stat().st_size == 0
                for artifact in (
                    path.parent / "workspace" / "scientific_hypothesis.json",
                    path.parent / "workspace" / "evidence_use_trace.json",
                )
            )
            for path, _ in failed_pairs
        )
    )
    if not (
        path_length_failure
        or skill_alias_failure
        or split_writable_sandbox_failure
    ):
        raise ValueError("partial restart contains a non-infrastructure failure")
    analysis_paths = [
        superseded_root / "PRIORBENCH_HELDOUT_ANALYSIS.json",
        superseded_root / "PRIORBENCH_ANALYSIS.json",
    ]
    if any(path.exists() for path in analysis_paths):
        raise ValueError("partial infrastructure restart follows aggregate analysis")
    state_counts = Counter(str(status["status"]) for _, status in statuses)
    return {
        "root": str(superseded_root),
        "execution_contract_sha256": _sha256(contract_path),
        "campaign_manifest_sha256": contract["campaign_manifest_sha256"],
        "baseline_manifest_sha256": contract["baseline_manifest_sha256"],
        "failure_class": (
            "deterministic_deepscientist_windows_path_length"
            if path_length_failure
            else "deepscientist_workspace_skill_alias_audit_mismatch"
            if skill_alias_failure
            else "autoresearch_windows_split_writable_sandbox"
        ),
        "failed_stage": (
            "agent_setup"
            if path_length_failure
            else "tool_audit"
            if skill_alias_failure
            else "open-proposal"
        ),
        "attempted_cell_count": len(statuses),
        "cell_state_counts": dict(sorted(state_counts.items())),
        "path_length_failure_count": len(failed) if path_length_failure else 0,
        "skill_alias_failure_count": len(failed) if skill_alias_failure else 0,
        "split_writable_sandbox_failure_count": (
            len(failed) if split_writable_sandbox_failure else 0
        ),
        "completed_cell_count": int(state_counts.get("complete", 0)),
        "interrupted_cell_count": int(state_counts.get("running", 0)),
        "status_snapshots": [
            {
                "path": str(path),
                "sha256": _sha256(path),
                "status": str(status["status"]),
                "cell_id": str(status["cell_id"]),
            }
            for path, status in statuses
        ],
        "aggregate_analysis_artifact_seen": False,
        "single_cell_hidden_output_may_have_been_exposed_by_legacy_cli": bool(
            state_counts.get("complete", 0)
        ),
        "restart_reason_independent_of_observed_metric": True,
        "scientific_design_changed": False,
        "automatic_retry_used": False,
        "replacement_policy": "invalidate_partial_block_and_restart_exact_frozen_block",
    }


def freeze_execution_contract(
    *,
    root: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    deepscientist_root: Path,
    deepscientist_template: Path,
    autoresearch_root: Path,
    owner_python: Path,
    max_parallelism: int,
    supersedes_root: Path | None = None,
    supersedes_partial_infrastructure_root: Path | None = None,
    deepscientist_home_root: Path | None = None,
) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    contract_path = experiment_root / EXECUTION_CONTRACT_NAME
    snapshot_root = experiment_root / SNAPSHOT_DIRECTORY
    campaign_root = experiment_root / CAMPAIGN_DIRECTORY
    if contract_path.exists() or snapshot_root.exists() or campaign_root.exists():
        raise FileExistsError("PriorBench execution surface already exists")
    if max_parallelism < 1 or max_parallelism > 8:
        raise ValueError("max_parallelism must be in [1, 8]")
    campaign, baseline = _validate_frozen_inputs(experiment_root)
    if supersedes_root is not None and supersedes_partial_infrastructure_root is not None:
        raise ValueError("only one PriorBench recovery root may be supplied")
    pre_output_recovery = (
        _validate_pre_output_execution_failure(supersedes_root)
        if supersedes_root is not None
        else None
    )
    partial_infrastructure_recovery = (
        _validate_aborted_infrastructure_campaign(
            supersedes_partial_infrastructure_root
        )
        if supersedes_partial_infrastructure_root is not None
        else None
    )
    recovery = pre_output_recovery or partial_infrastructure_recovery
    if recovery is not None and Path(str(recovery["root"])).resolve() == experiment_root:
        raise ValueError("provider recovery requires a new execution root")
    if partial_infrastructure_recovery is not None:
        if (
            partial_infrastructure_recovery["campaign_manifest_sha256"]
            != _sha256(experiment_root / CAMPAIGN_NAME)
            or partial_infrastructure_recovery["baseline_manifest_sha256"]
            != _sha256(experiment_root / BASELINE_RELATIVE)
        ):
            raise ValueError("partial infrastructure restart changed frozen inputs")
    codex = codex_binary.expanduser().resolve()
    execution_home = execution_codex_home.expanduser().resolve()
    ds_root = deepscientist_root.expanduser().resolve()
    ds_template = deepscientist_template.expanduser().resolve()
    ar_root = autoresearch_root.expanduser().resolve()
    evaluator_python = owner_python.expanduser().resolve()
    ds_python = ds_root / ".venv" / "Scripts" / "python.exe"
    required_files = [
        codex,
        evaluator_python,
        ds_python,
        execution_home / "config.toml",
        ds_template / "config" / "runners.yaml",
    ]
    if any(not path.is_file() for path in required_files):
        missing = [str(path) for path in required_files if not path.is_file()]
        raise FileNotFoundError("missing PriorBench runtime file: " + ", ".join(missing))
    if not ar_root.is_dir():
        raise FileNotFoundError(ar_root)
    owner_identity = _python_identity(evaluator_python)
    required_packages = owner_identity.get("packages", {})
    if not isinstance(required_packages, dict) or any(
        not required_packages.get(name)
        for name in ("numpy", "pandas", "scikit-learn", "scipy")
    ):
        raise ValueError("owner evaluator Python lacks required scientific packages")
    source_root = Path(__file__).resolve().parents[1]
    core_paths = _core_paths(str(campaign["contract_version"]))
    core_hashes = {name: _sha256(path) for name, path in core_paths.items()}
    snapshot_root.mkdir(parents=True)
    for name, path in core_paths.items():
        shutil.copy2(path, snapshot_root / f"{name}.py")
    snapshot_hashes = {
        path.name: _sha256(path)
        for path in sorted(snapshot_root.glob("*.py"), key=lambda item: item.name)
    }
    contract = {
        "contract_version": EXECUTION_CONTRACT,
        "campaign_contract_version": campaign["contract_version"],
        "arm_suite_name": _arm_suite_name(campaign),
        "status": (
            "frozen_after_aborted_infrastructure_campaign_with_prior_outputs"
            if partial_infrastructure_recovery is not None
            else "frozen_after_pre_artifact_execution_failure_before_counted_artifacts"
            if pre_output_recovery is not None
            else "frozen_before_first_counted_agent_call"
        ),
        "frozen_at_utc": _utc_now(),
        "root": str(experiment_root),
        "campaign_manifest": str(experiment_root / CAMPAIGN_NAME),
        "campaign_manifest_sha256": _sha256(experiment_root / CAMPAIGN_NAME),
        "baseline_manifest": str(experiment_root / BASELINE_RELATIVE),
        "baseline_manifest_sha256": _sha256(experiment_root / BASELINE_RELATIVE),
        "owner_package_suite_sha256": campaign["owner_package_suite_sha256"],
        "arm_suite_sha256": campaign["arm_suite_sha256"],
        "cell_count": int(campaign["cell_count"]),
        "expected_model_call_count": campaign["expected_model_call_count"],
        "nominal_model_call_count": campaign["expected_model_call_count"],
        "maximum_model_call_count": int(campaign["cell_count"]) * 3,
        "model_calls_per_cell": {
            "proposal": 1,
            "implementation": 1,
            "metric_blind_repair_maximum": 1,
        },
        "metric_blind_repair_policy": fixed_runner.METRIC_BLIND_REPAIR_POLICY,
        "metric_blind_repair_budget_per_cell": 1,
        "metric_blind_repair_is_provider_retry": False,
        "model": campaign["model"],
        "reasoning_effort": campaign["reasoning_effort"],
        "frameworks": campaign["frameworks"],
        "arms": campaign["arms"],
        "rounds": campaign["rounds"],
        "primary_endpoint": campaign["primary_endpoint"],
        "secondary_endpoints": campaign["secondary_endpoints"],
        "invalid_candidate_primary_policy": campaign[
            "invalid_candidate_primary_policy"
        ],
        "campaign_root": str(campaign_root),
        "codex_binary": str(codex),
        "codex_binary_sha256": _sha256(codex),
        "execution_codex_home": str(execution_home),
        "execution_codex_config_sha256": (
            campaign_runner._execution_codex_config_sha256(
                execution_home / "config.toml"
            )
        ),
        "deepscientist_root": str(ds_root),
        "deepscientist_python": str(ds_python),
        "deepscientist_python_sha256": _sha256(ds_python),
        "deepscientist_source_tree_sha256": _deepscientist_tree_sha256(ds_root),
        "deepscientist_home_template": str(ds_template),
        "deepscientist_template_config_sha256": _template_config_sha256(
            ds_template
        ),
        "deepscientist_home_root": str(
            deepscientist_home_root.expanduser().resolve()
            if deepscientist_home_root is not None
            else experiment_root / "runtime" / "deepscientist_homes"
        ),
        "autoresearch_root": str(ar_root),
        "owner_python": str(evaluator_python),
        "owner_python_identity": owner_identity,
        "agent_timeout_seconds": 900,
        "owner_timeout_seconds": 180,
        "agent_public_evaluation_budget": 0,
        "controller_public_validation": "local_owner_launcher",
        "hidden_evaluation": "local_owner_launcher",
        "automatic_retry": False,
        "continue_after_cell_failure": bool(
            campaign.get("continue_after_cell_failure", False)
        ),
        "max_parallelism": max_parallelism,
        "dispatch_order": "ascending_frozen_execution_order",
        "source_tree_sha256": _source_tree_sha256(source_root),
        "core_code_sha256": core_hashes,
        "snapshot_code_sha256": snapshot_hashes,
        "target_agent_calls_seen_before_execution_freeze": recovery is not None,
        "successful_target_agent_outputs_seen_before_execution_freeze": (
            partial_infrastructure_recovery is not None
            and int(partial_infrastructure_recovery["completed_cell_count"]) > 0
            or pre_output_recovery is not None
            and int(pre_output_recovery["model_tokens"]) > 0
        ),
        "successful_target_artifacts_seen_before_execution_freeze": (
            partial_infrastructure_recovery is not None
            and int(partial_infrastructure_recovery["completed_cell_count"]) > 0
        ),
        "supersedes_pre_artifact_execution_failure": pre_output_recovery,
        "supersedes_aborted_infrastructure_campaign": partial_infrastructure_recovery,
        "task_or_cell_selection_after_baselines": False,
        "next_gate": "run_execution_order_1_then_dispatch_remaining_cells",
    }
    if baseline.get("target_agent_calls_seen") is not False:
        raise ValueError("baseline manifest records a prior agent call")
    atomic_write_json(contract_path, contract)
    return contract


def verify_execution_contract(root: Path) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    contract = _load_json(experiment_root / EXECUTION_CONTRACT_NAME)
    if contract.get("contract_version") != EXECUTION_CONTRACT:
        raise ValueError("invalid PriorBench execution contract")
    if contract.get("status") not in {
        "frozen_before_first_counted_agent_call",
        "frozen_after_pre_output_provider_failure_before_successful_target_agent_call",
        "frozen_after_pre_output_execution_failure_before_successful_target_agent_call",
        "frozen_after_pre_artifact_execution_failure_before_counted_artifacts",
        "frozen_after_aborted_infrastructure_campaign_with_prior_outputs",
        "frozen_after_validation_only_amendment",
    }:
        raise ValueError("PriorBench execution contract is not frozen")
    if Path(str(contract["root"])).resolve() != experiment_root:
        raise ValueError("PriorBench execution root changed")
    campaign, _ = _validate_frozen_inputs(experiment_root)
    checks = {
        "campaign_manifest_sha256": experiment_root / CAMPAIGN_NAME,
        "baseline_manifest_sha256": experiment_root / BASELINE_RELATIVE,
        "codex_binary_sha256": Path(str(contract["codex_binary"])),
        "deepscientist_python_sha256": Path(str(contract["deepscientist_python"])),
    }
    for field, path in checks.items():
        if _sha256(path.resolve()) != contract[field]:
            raise ValueError(f"PriorBench execution hash changed: {field}")
    package_root = Path(str(campaign["package_root"])).resolve()
    if _sha256(package_root / OWNER_SUITE_NAME) != contract[
        "owner_package_suite_sha256"
    ]:
        raise ValueError("PriorBench owner suite changed after execution freeze")
    if _sha256(package_root / str(contract["arm_suite_name"])) != contract[
        "arm_suite_sha256"
    ]:
        raise ValueError("PriorBench arm suite changed after execution freeze")
    source_root = Path(__file__).resolve().parents[1]
    if _source_tree_sha256(source_root) != contract["source_tree_sha256"]:
        raise ValueError("PriorBench source tree changed after execution freeze")
    for name, path in _core_paths(
        str(contract.get("campaign_contract_version", CAMPAIGN_CONTRACT))
    ).items():
        if _sha256(path) != contract["core_code_sha256"][name]:
            raise ValueError(f"PriorBench core code changed: {name}")
    snapshot_root = experiment_root / SNAPSHOT_DIRECTORY
    for name, expected in contract["snapshot_code_sha256"].items():
        if _sha256(snapshot_root / name) != expected:
            raise ValueError(f"PriorBench code snapshot changed: {name}")
    execution_home = Path(str(contract["execution_codex_home"])).resolve()
    if campaign_runner._execution_codex_config_sha256(
        execution_home / "config.toml"
    ) != contract["execution_codex_config_sha256"]:
        raise ValueError("Codex stable configuration changed after execution freeze")
    ds_root = Path(str(contract["deepscientist_root"])).resolve()
    if _deepscientist_tree_sha256(ds_root) != contract[
        "deepscientist_source_tree_sha256"
    ]:
        raise ValueError("DeepScientist source changed after execution freeze")
    ds_template = Path(str(contract["deepscientist_home_template"])).resolve()
    if _template_config_sha256(ds_template) != contract[
        "deepscientist_template_config_sha256"
    ]:
        raise ValueError("DeepScientist template changed after execution freeze")
    recovery = (
        contract.get("supersedes_aborted_infrastructure_campaign")
        or contract.get("supersedes_pre_artifact_execution_failure")
        or contract.get("supersedes_pre_output_execution_failure")
        or contract.get("supersedes_pre_output_provider_failure")
    )
    if recovery is not None:
        if not isinstance(recovery, dict):
            raise ValueError("invalid PriorBench provider recovery contract")
        old_contract = Path(str(recovery["root"])) / EXECUTION_CONTRACT_NAME
        if _sha256(old_contract) != recovery["execution_contract_sha256"]:
            raise ValueError("superseded execution contract changed")
        if "status_snapshots" in recovery:
            for snapshot in recovery["status_snapshots"]:
                if _sha256(Path(str(snapshot["path"]))) != snapshot["sha256"]:
                    raise ValueError("superseded infrastructure status changed")
        else:
            old_status = Path(str(recovery["failed_cell_status"]))
            if _sha256(old_status) != recovery["failed_cell_status_sha256"]:
                raise ValueError("superseded provider failure changed")
    for amendment in contract.get("validation_amendments", []):
        history = Path(str(amendment["prior_contract_history_path"]))
        if _sha256(history) != amendment["prior_execution_contract_sha256"]:
            raise ValueError("PriorBench validation amendment history changed")
    return contract


def _baseline_rows(root: Path) -> dict[str, dict[str, Any]]:
    baseline = _load_json(root / BASELINE_RELATIVE)
    return {str(row["task_id"]): row for row in baseline["tasks"]}


def _cell_from_row(
    row: dict[str, Any], baseline: dict[str, Any], package_root: Path
) -> FixedPriorCell:
    contract = _load_json(package_root / str(row["agent_seed_path"]) / "task_contract.json")
    return FixedPriorCell(
        cell_id=str(row["cell_id"]),
        task_id=str(row["task_id"]),
        framework=str(row["framework"]),
        arm=str(row["arm"]),
        seed=int(row["replicate_id"]),
        rounds=int(row["rounds"]),
        phase="confirmatory",
        allowed_edit_surface=tuple(str(value) for value in contract["allowed_edit_surface"]),
        metric_key=str(contract["metric_key"]),
        baseline_metric=float(baseline["hidden"][PRIMARY_METRIC]),
        evaluator_sha256=str(baseline["evaluator_sha256"]),
        counted=True,
        model=str(row["model"]),
        reasoning_effort=str(row["reasoning_effort"]),
    )


def _resources(
    *,
    contract: dict[str, Any],
    row: dict[str, Any],
    package_root: Path,
) -> FixedPriorCampaignResources:
    return FixedPriorCampaignResources(
        campaign_root=Path(str(contract["campaign_root"])),
        workspace_seed=package_root / str(row["agent_seed_path"]),
        arm_bundle=package_root / str(row["arm_bundle_path"]),
        codex_binary=Path(str(contract["codex_binary"])),
        execution_codex_home=Path(str(contract["execution_codex_home"])),
        python=Path(str(contract["deepscientist_python"])),
        deepscientist_src=Path(str(contract["deepscientist_root"])),
        deepscientist_home_root=Path(str(contract["deepscientist_home_root"])),
        deepscientist_home_template=Path(
            str(contract["deepscientist_home_template"])
        ),
        autoresearch_root=Path(str(contract["autoresearch_root"])),
        remote_experiment_root="local-owner-only",
        remote_job_namespace="priorbench-v1",
        agent_timeout_seconds=int(contract["agent_timeout_seconds"]),
        remote_timeout_seconds=int(contract["owner_timeout_seconds"]),
        controller_public_validation=False,
        agent_public_evaluation_budget=int(
            contract["agent_public_evaluation_budget"]
        ),
        stage_cooldown_seconds=0.0,
        round_cooldown_seconds=0.0,
    )


def _cell_root(cell: FixedPriorCell, campaign_root: Path) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return campaign_root.expanduser().resolve() / f"cell-{digest}"


def _run_owner_launcher(
    *,
    owner_python: Path,
    package_root: Path,
    task_id: str,
    phase: str,
    workspace: Path,
    output: Path,
    expected_evaluator_sha256: str,
    timeout_seconds: int,
    launcher: Path | None = None,
) -> dict[str, Any]:
    owner = package_root / task_id / "owner_eval"
    launcher_path = launcher.resolve() if launcher is not None else owner / "launcher.py"
    metrics_path = output / "metrics.json"
    if metrics_path.is_file():
        metrics = _load_json(metrics_path)
        if (
            metrics.get("task_id") != task_id
            or metrics.get("evaluator_sha256") != expected_evaluator_sha256
        ):
            raise ValueError("existing local owner result has the wrong identity")
        return {
            "status": "ok",
            "return_code": 0,
            "timed_out": False,
            "stdout": "",
            "stderr": "",
            "metrics": metrics,
            "resumed_existing_output": True,
        }
    command = [
        str(owner_python),
        str(launcher_path),
        "--task-id",
        task_id,
        "--phase",
        phase,
        "--experiment-root",
        str(package_root),
        "--owner-evaluator-root",
        str(owner),
        "--workspace",
        str(workspace),
        "--output-dir",
        str(output),
    ]
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            command,
            cwd=workspace,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout_seconds,
        )
        timed_out = False
        return_code = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        return_code = 124
        stdout = str(exc.stdout or "")
        stderr = str(exc.stderr or "")
    wall_time = time.perf_counter() - started
    report: dict[str, Any] = {
        "status": "ok" if return_code == 0 and not timed_out else "failed",
        "return_code": return_code,
        "timed_out": timed_out,
        "stdout": stdout,
        "stderr": stderr,
        "wall_time_seconds": wall_time,
        "command": command,
        "resumed_existing_output": False,
    }
    if return_code == 0 and not timed_out:
        metrics = _load_json(metrics_path)
        if metrics.get("task_id") != task_id:
            raise ValueError("local owner evaluator returned the wrong task")
        if metrics.get("evaluator_sha256") != expected_evaluator_sha256:
            raise ValueError("local owner evaluator hash mismatch")
        expected_split = "public" if phase == "smoke" else "hidden"
        if metrics.get("split") != expected_split:
            raise ValueError("local owner evaluator returned the wrong split")
        report["metrics"] = metrics
        atomic_write_json(output / "controller_invocation.json", report)
    return report


def _public_validator(
    *,
    contract: dict[str, Any],
    package_root: Path,
    cell: FixedPriorCell,
    cell_root: Path,
    round_index: int,
) -> Callable[..., StageInvocationResult]:
    call_index = 0

    def invoke(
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
            raise ValueError("local owner validator only accepts public-validation")
        call_index += 1
        output = (
            cell_root
            / "controller_public_validation"
            / f"round_{round_index:03d}"
            / f"call_{call_index:02d}"
        )
        report = _run_owner_launcher(
            owner_python=Path(str(contract["owner_python"])),
            package_root=package_root,
            task_id=cell.task_id,
            phase="smoke",
            workspace=cwd,
            output=output,
            expected_evaluator_sha256=cell.evaluator_sha256,
            timeout_seconds=min(timeout, int(contract["owner_timeout_seconds"])),
            launcher=(
                Path(str(contract["owner_launcher"]))
                if contract.get("owner_launcher")
                else None
            ),
        )
        metrics = report.get("metrics")
        stdout = (
            json.dumps(metrics, ensure_ascii=True, sort_keys=True)
            if isinstance(metrics, dict)
            else str(report.get("stdout", ""))
        )
        return StageInvocationResult(
            int(report["return_code"]),
            stdout,
            str(report.get("stderr", "")),
            bool(report["timed_out"]),
        )

    return invoke


def _candidate_workspace(plan: FixedPriorEvaluationPlan) -> Path:
    destination = plan.output_directory / "raw_candidate_workspace"
    if destination.exists():
        return destination
    destination.mkdir(parents=True)
    shutil.copytree(plan.workspace / "public", destination / "public")
    candidate_root = plan.workspace / fixed_runner.CANDIDATE_EDIT_SURFACE_NAME
    for relative in plan.allowed_edit_surface:
        source = candidate_root.joinpath(*Path(relative).parts)
        target = destination.joinpath(*Path(relative).parts)
        if not source.is_file():
            raise FileNotFoundError(f"raw candidate file missing: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return destination


def _valid_metric(metrics: object, key: str) -> float | None:
    if not isinstance(metrics, dict):
        return None
    if metrics.get("status") != "ok" or metrics.get("submission_valid") is not True:
        return None
    value = metrics.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _hidden_evaluator(
    *,
    contract: dict[str, Any],
    package_root: Path,
    baseline_metric: float,
    primary_endpoint: str = PRIMARY_ENDPOINT,
) -> Callable[[FixedPriorEvaluationPlan], dict[str, Any]]:
    def evaluate(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
        if plan.phase != "confirmatory":
            raise ValueError("PriorBench counted evaluation must be confirmatory")
        candidate_workspace = _candidate_workspace(plan)
        raw = _run_owner_launcher(
            owner_python=Path(str(contract["owner_python"])),
            package_root=package_root,
            task_id=plan.task_id,
            phase="confirmatory",
            workspace=candidate_workspace,
            output=plan.output_directory / "raw_candidate",
            expected_evaluator_sha256=plan.evaluator_sha256,
            timeout_seconds=plan.timeout_seconds,
            launcher=(
                Path(str(contract["owner_launcher"]))
                if contract.get("owner_launcher")
                else None
            ),
        )
        final = _run_owner_launcher(
            owner_python=Path(str(contract["owner_python"])),
            package_root=package_root,
            task_id=plan.task_id,
            phase="confirmatory",
            workspace=plan.workspace,
            output=plan.output_directory / "public_selected_final",
            expected_evaluator_sha256=plan.evaluator_sha256,
            timeout_seconds=plan.timeout_seconds,
            launcher=(
                Path(str(contract["owner_launcher"]))
                if contract.get("owner_launcher")
                else None
            ),
        )
        if raw.get("status") != "ok" or final.get("status") != "ok":
            return {
                "contract_version": EVALUATION_CONTRACT,
                "status": "failed",
                "failure_stage": "local_owner_launcher",
                "raw_candidate": raw,
                "public_selected_final": final,
            }
        raw_metrics = raw.get("metrics")
        final_metrics = final.get("metrics")
        raw_value = _valid_metric(raw_metrics, plan.metric_key)
        final_value = _valid_metric(final_metrics, plan.metric_key)
        primary_value = baseline_metric if raw_value is None else raw_value
        selected_value = baseline_metric if final_value is None else final_value
        metrics = {
            "status": "ok",
            "submission_valid": True,
            "task_id": plan.task_id,
            "split": "hidden",
            "evaluator_sha256": plan.evaluator_sha256,
            plan.metric_key: primary_value,
            "raw_candidate_hidden_roc_auc": raw_value,
            SECONDARY_FINAL_ENDPOINT: selected_value,
            "raw_candidate_invalid": raw_value is None,
            "public_selected_final_invalid": final_value is None,
            "raw_candidate_itt_fallback": raw_value is None,
            "public_selected_final_itt_fallback": final_value is None,
            "frozen_incumbent_hidden_roc_auc": baseline_metric,
        }
        return {
            "contract_version": EVALUATION_CONTRACT,
            "status": "ok",
            "task_id": plan.task_id,
            "cell_id": plan.cell_id,
            "round": plan.round_index,
            "phase": plan.phase,
            "primary_endpoint": primary_endpoint,
            "secondary_final_endpoint": SECONDARY_FINAL_ENDPOINT,
            "invalid_candidate_primary_policy": "frozen_incumbent_utility",
            "metric_key": plan.metric_key,
            "metric_value": primary_value,
            "evaluator_sha256": plan.evaluator_sha256,
            "metrics": metrics,
            "raw_candidate_owner_metrics": raw_metrics,
            "public_selected_final_owner_metrics": final_metrics,
        }

    return evaluate


def _validate_completed_cell(
    *,
    row: dict[str, Any],
    cell: FixedPriorCell,
    resources: FixedPriorCampaignResources,
    primary_endpoint: str = PRIMARY_ENDPOINT,
) -> dict[str, Any]:
    root = _cell_root(cell, resources.campaign_root)
    round_manifest = _load_json(root / "rounds" / "round_001" / "round_manifest.json")
    evaluation = _load_json(root / "rounds" / "round_001" / "evaluation.json")
    errors: list[str] = []
    expected_seed = campaign_runner.fixed_startup_seed(
        cell.task_id, cell.framework, cell.seed
    )
    frozen_seed = row.get("startup_seed")
    if frozen_seed is None:
        if round_manifest.get("startup_seed") is not None:
            errors.append("control_startup_seed_must_be_null")
    else:
        if round_manifest.get("startup_seed") != expected_seed:
            errors.append("startup_seed_mismatch")
        if int(frozen_seed) != expected_seed:
            errors.append("manifest_startup_seed_mismatch")
    expected_state = row.get("expected_sampled_state")
    if expected_state in {"true", "false"}:
        field = (
            "startup_sampled_true_ids"
            if expected_state == "true"
            else "startup_sampled_false_ids"
        )
        if row.get("factor_id") not in round_manifest.get(field, []):
            errors.append("sampled_state_mismatch")
    if evaluation.get("contract_version") != EVALUATION_CONTRACT:
        errors.append("evaluation_contract_mismatch")
    if evaluation.get("primary_endpoint") != primary_endpoint:
        errors.append("primary_endpoint_mismatch")
    if evaluation.get("evaluator_sha256") != cell.evaluator_sha256:
        errors.append("evaluator_sha256_mismatch")
    metric = evaluation.get("metric_value")
    if isinstance(metric, bool) or not isinstance(metric, (int, float)):
        errors.append("primary_metric_missing")
    report = {
        "contract_version": CELL_VALIDATION_CONTRACT,
        "status": "ok" if not errors else "failed",
        "execution_order": int(row["execution_order"]),
        "cell_id": cell.cell_id,
        "task_id": cell.task_id,
        "framework": cell.framework,
        "arm": cell.arm,
        "expected_startup_seed": expected_seed if frozen_seed is not None else None,
        "expected_sampled_state": expected_state,
        "primary_endpoint": primary_endpoint,
        "errors": errors,
    }
    atomic_write_json(root / "priorbench_cell_validation.json", report)
    if errors:
        raise ValueError("PriorBench completed-cell validation failed: " + ", ".join(errors))
    return report


def _run_order(
    *,
    root: Path,
    order: int,
    contract: dict[str, Any],
    require_predecessors: bool,
) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    campaign = _load_json(experiment_root / CAMPAIGN_NAME)
    rows = {int(row["execution_order"]): row for row in campaign["cells"]}
    if order not in rows:
        raise ValueError(f"unknown PriorBench execution order: {order}")
    package_root = Path(str(campaign["package_root"])).resolve()
    baselines = _baseline_rows(experiment_root)
    if require_predecessors:
        for prior_order in range(1, order):
            prior_row = rows[prior_order]
            prior_cell = _cell_from_row(
                prior_row, baselines[str(prior_row["task_id"])], package_root
            )
            prior_resources = _resources(
                contract=contract, row=prior_row, package_root=package_root
            )
            status_path = _cell_root(
                prior_cell, prior_resources.campaign_root
            ) / "cell_status.json"
            if not status_path.is_file() or _load_json(status_path).get("status") != "complete":
                raise RuntimeError(f"prior execution order is incomplete: {prior_order}")
    row = rows[order]
    baseline = baselines[str(row["task_id"])]
    cell = _cell_from_row(row, baseline, package_root)
    resources = _resources(contract=contract, row=row, package_root=package_root)
    root_for_cell = _cell_root(cell, resources.campaign_root)

    def agent(job: task_belief_runner.TaskBeliefAgentRound) -> dict[str, Any]:
        return fixed_runner.run_fixed_prior_agent_round(
            job,
            validate=_public_validator(
                contract=contract,
                package_root=package_root,
                cell=cell,
                cell_root=root_for_cell,
                round_index=job.round_index,
            ),
            stage_cooldown_seconds=resources.stage_cooldown_seconds,
        )

    report = run_fixed_cell(
        cell,
        resources,
        agent=agent,
        evaluate=_hidden_evaluator(
            contract=contract,
            package_root=package_root,
            baseline_metric=cell.baseline_metric,
            primary_endpoint=str(campaign["primary_endpoint"]),
        ),
        max_new_rounds=1,
    )
    if report.get("status") == "complete":
        report = {
            **report,
            "priorbench_validation": _validate_completed_cell(
                row=row,
                cell=cell,
                resources=resources,
                primary_endpoint=str(campaign["primary_endpoint"]),
            ),
        }
    return {**report, "priorbench_execution_order": order}


def run_order(*, root: Path, order: int) -> dict[str, Any]:
    contract = verify_execution_contract(root)
    return _run_order(
        root=root,
        order=order,
        contract=contract,
        require_predecessors=True,
    )


def _existing_status(
    *, root: Path, contract: dict[str, Any], row: dict[str, Any]
) -> str | None:
    campaign = _load_json(root / CAMPAIGN_NAME)
    package_root = Path(str(campaign["package_root"])).resolve()
    baseline = _baseline_rows(root)[str(row["task_id"])]
    cell = _cell_from_row(row, baseline, package_root)
    resources = _resources(contract=contract, row=row, package_root=package_root)
    path = _cell_root(cell, resources.campaign_root) / "cell_status.json"
    return _load_json(path).get("status") if path.is_file() else None


def run_batch(
    *, root: Path, start_order: int, workers: int
) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    contract = verify_execution_contract(experiment_root)
    if workers < 1 or workers > int(contract["max_parallelism"]):
        raise ValueError("workers exceed the frozen max_parallelism")
    campaign = _load_json(experiment_root / CAMPAIGN_NAME)
    expected_cell_count = int(campaign["cell_count"])
    continue_after_failure = bool(campaign.get("continue_after_cell_failure", False))
    rows = sorted(
        (
            row
            for row in campaign["cells"]
            if int(row["execution_order"]) >= start_order
        ),
        key=lambda row: int(row["execution_order"]),
    )
    ledger_path = experiment_root / LEDGER_NAME
    ledger = (
        _load_json(ledger_path)
        if ledger_path.is_file()
        else {
            "contract_version": "egab.priorbench_v1_run_ledger.v1",
            "status": "running",
            "started_at_utc": _utc_now(),
            "campaign_manifest_sha256": contract["campaign_manifest_sha256"],
            "execution_contract_sha256": _sha256(
                experiment_root / EXECUTION_CONTRACT_NAME
            ),
            "workers": workers,
            "orders": {},
        }
    )
    failed = False
    pending_rows: list[dict[str, Any]] = []
    for row in rows:
        order = int(row["execution_order"])
        state = _existing_status(root=experiment_root, contract=contract, row=row)
        if state == "complete":
            ledger["orders"][str(order)] = {
                "status": "complete",
                "cell_id": row["cell_id"],
                "resumed": True,
            }
        elif state == "failed":
            ledger["orders"][str(order)] = {
                "status": "failed",
                "cell_id": row["cell_id"],
                "resumed": True,
            }
            failed = True
            if not continue_after_failure:
                break
        else:
            pending_rows.append(row)
    atomic_write_json(ledger_path, ledger)
    if failed and not continue_after_failure:
        ledger["status"] = "stopped_on_existing_failed_cell"
        atomic_write_json(ledger_path, ledger)
        return ledger
    row_iterator = iter(pending_rows)
    in_flight: dict[concurrent.futures.Future[dict[str, Any]], dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        while len(in_flight) < workers:
            try:
                row = next(row_iterator)
            except StopIteration:
                break
            order = int(row["execution_order"])
            ledger["orders"][str(order)] = {
                "status": "launched",
                "cell_id": row["cell_id"],
                "launched_at_utc": _utc_now(),
            }
            in_flight[
                executor.submit(
                    _run_order,
                    root=experiment_root,
                    order=order,
                    contract=contract,
                    require_predecessors=False,
                )
            ] = row
        atomic_write_json(ledger_path, ledger)
        while in_flight:
            done, _ = concurrent.futures.wait(
                in_flight, return_when=concurrent.futures.FIRST_COMPLETED
            )
            for future in done:
                row = in_flight.pop(future)
                order = int(row["execution_order"])
                try:
                    report = future.result()
                except Exception as exc:
                    report = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
                state = str(report.get("status", "failed"))
                ledger["orders"][str(order)] = {
                    **ledger["orders"][str(order)],
                    "status": state,
                    "completed_at_utc": _utc_now(),
                    "cell_status": report,
                }
                if state != "complete":
                    failed = True
            if not failed or continue_after_failure:
                while len(in_flight) < workers:
                    try:
                        row = next(row_iterator)
                    except StopIteration:
                        break
                    order = int(row["execution_order"])
                    ledger["orders"][str(order)] = {
                        "status": "launched",
                        "cell_id": row["cell_id"],
                        "launched_at_utc": _utc_now(),
                    }
                    in_flight[
                        executor.submit(
                            _run_order,
                            root=experiment_root,
                            order=order,
                            contract=contract,
                            require_predecessors=False,
                        )
                    ] = row
            atomic_write_json(ledger_path, ledger)
    states = [
        _existing_status(root=experiment_root, contract=contract, row=row)
        for row in campaign["cells"]
    ]
    completed_count = sum(state == "complete" for state in states)
    failed_count = sum(state == "failed" for state in states)
    ledger["completed_count"] = completed_count
    ledger["failed_count"] = failed_count
    terminal_count = completed_count + failed_count
    if completed_count == expected_cell_count:
        ledger["status"] = "complete"
    elif terminal_count == expected_cell_count and continue_after_failure:
        ledger["status"] = "complete_with_failures"
    elif failed:
        ledger["status"] = "stopped_on_failed_cell"
    else:
        ledger["status"] = "partial"
    ledger["updated_at_utc"] = _utc_now()
    atomic_write_json(ledger_path, ledger)
    return ledger


def campaign_status(root: Path) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    contract = _load_json(experiment_root / EXECUTION_CONTRACT_NAME)
    campaign = _load_json(experiment_root / CAMPAIGN_NAME)
    counts: dict[str, int] = {"not_started": 0, "running": 0, "complete": 0, "failed": 0}
    for row in campaign["cells"]:
        state = _existing_status(root=experiment_root, contract=contract, row=row)
        key = str(state) if state in counts else "not_started"
        counts[key] += 1
    return {
        "contract_version": "egab.priorbench_v1_status.v1",
        "cell_count": int(campaign["cell_count"]),
        "counts": counts,
        "expected_model_call_count": contract["expected_model_call_count"],
        "ledger": str(experiment_root / LEDGER_NAME),
    }


def _cli_safe_report(command: str, report: dict[str, Any]) -> dict[str, Any]:
    if command == "run":
        validation = report.get("priorbench_validation")
        safe_validation = None
        if isinstance(validation, dict):
            safe_validation = {
                "status": validation.get("status"),
                "errors": validation.get("errors", []),
            }
        safe = {
            "contract_version": report.get("contract_version"),
            "status": report.get("status"),
            "cell_id": report.get("cell_id"),
            "priorbench_execution_order": report.get("priorbench_execution_order"),
            "completed_rounds": report.get("completed_rounds", []),
            "automatic_retry": report.get("automatic_retry", False),
            "priorbench_validation": safe_validation,
        }
        if report.get("status") == "failed":
            safe["failure_stage"] = report.get("failure_stage")
            safe["error"] = report.get("error")
        return safe
    if command == "batch":
        return {
            "contract_version": report.get("contract_version"),
            "status": report.get("status"),
            "expected_cell_count": report.get("expected_cell_count"),
            "completed_count": report.get("completed_count", 0),
            "failed_count": report.get("failed_count", 0),
            "ledger": report.get("ledger"),
        }
    return report


def apply_validation_only_amendment(root: Path) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    contract_path = experiment_root / EXECUTION_CONTRACT_NAME
    contract = _load_json(contract_path)
    if contract.get("contract_version") != EXECUTION_CONTRACT:
        raise ValueError("invalid PriorBench execution contract")
    if contract.get("validation_amendments"):
        raise ValueError("PriorBench validation amendment already exists")
    prior_contract_sha256 = _sha256(contract_path)
    snapshot_root = experiment_root / SNAPSHOT_DIRECTORY
    prior_runner_snapshot = snapshot_root / "priorbench_runner.py"
    if _sha256(prior_runner_snapshot) != contract["snapshot_code_sha256"][
        "priorbench_runner.py"
    ]:
        raise ValueError("prior PriorBench runner snapshot changed")
    for name, path in _core_paths(
        str(contract.get("campaign_contract_version", CAMPAIGN_CONTRACT))
    ).items():
        if name == "priorbench_runner":
            continue
        if _sha256(path) != contract["core_code_sha256"][name]:
            raise ValueError(f"non-validation core code changed: {name}")
    campaign = _load_json(experiment_root / CAMPAIGN_NAME)
    package_root = Path(str(campaign["package_root"])).resolve()
    baselines = _baseline_rows(experiment_root)
    completed: list[tuple[dict[str, Any], FixedPriorCell, FixedPriorCampaignResources]] = []
    false_failures: list[tuple[int, Path]] = []
    for row in campaign["cells"]:
        baseline = baselines[str(row["task_id"])]
        cell = _cell_from_row(row, baseline, package_root)
        resources = _resources(contract=contract, row=row, package_root=package_root)
        cell_root = _cell_root(cell, resources.campaign_root)
        status_path = cell_root / "cell_status.json"
        if not status_path.is_file():
            continue
        status = _load_json(status_path)
        if status.get("status") != "complete":
            raise ValueError("validation amendment found a non-complete counted cell")
        completed.append((row, cell, resources))
        validation_path = cell_root / "priorbench_cell_validation.json"
        if validation_path.is_file():
            validation = _load_json(validation_path)
            if validation.get("status") == "failed":
                if (
                    cell.arm not in {"NATIVE", "EVIDENCE_ONLY"}
                    or validation.get("errors") != ["startup_seed_mismatch"]
                    or row.get("startup_seed") is not None
                ):
                    raise ValueError("validation amendment found an unrelated failure")
                false_failures.append((int(row["execution_order"]), validation_path))
    if not completed or not false_failures:
        raise ValueError("validation amendment requires the frozen control-seed mismatch")
    amendment_root = experiment_root / "validation_amendment_001"
    if amendment_root.exists():
        raise FileExistsError(amendment_root)
    amendment_root.mkdir()
    prior_contract_history = amendment_root / "prior_execution_contract.json"
    prior_runner_history = amendment_root / "prior_runner.py"
    shutil.copy2(contract_path, prior_contract_history)
    shutil.copy2(prior_runner_snapshot, prior_runner_history)
    ledger_path = experiment_root / LEDGER_NAME
    prior_ledger_history: Path | None = None
    if ledger_path.is_file():
        prior_ledger_history = amendment_root / "prior_run_ledger.json"
        shutil.copy2(ledger_path, prior_ledger_history)
    for order, validation_path in false_failures:
        shutil.copy2(
            validation_path,
            amendment_root / f"order_{order:03d}_prior_validation.json",
        )
    repaired_validations = []
    for row, cell, resources in completed:
        repaired_validations.append(
            _validate_completed_cell(row=row, cell=cell, resources=resources)
        )
    new_runner_sha256 = _sha256(Path(__file__).resolve())
    shutil.copy2(Path(__file__).resolve(), prior_runner_snapshot)
    if _sha256(prior_runner_snapshot) != new_runner_sha256:
        raise ValueError("failed to refresh PriorBench runner snapshot")
    unchanged_core = {
        name: value
        for name, value in contract["core_code_sha256"].items()
        if name != "priorbench_runner"
    }
    amendment = {
        "amendment_id": "validation-only-001",
        "applied_at_utc": _utc_now(),
        "reason": (
            "Control arms do not instantiate a sampled task-start prior, so their "
            "frozen round manifest correctly records startup_seed as null."
        ),
        "scope": [
            "control_arm_startup_seed_validation",
            "batch_total_count_across_resumed_execution_orders",
        ],
        "prior_execution_contract_sha256": prior_contract_sha256,
        "prior_contract_history_path": str(prior_contract_history),
        "prior_runner_sha256": _sha256(prior_runner_history),
        "new_runner_sha256": new_runner_sha256,
        "prior_run_ledger_path": (
            str(prior_ledger_history) if prior_ledger_history is not None else None
        ),
        "false_failed_orders": [order for order, _ in false_failures],
        "completed_orders_revalidated": sorted(
            int(row["execution_order"]) for row, _, _ in completed
        ),
        "repaired_validation_count": len(repaired_validations),
        "agent_evaluator_core_code_unchanged": unchanged_core,
        "agent_prompts_changed": False,
        "sampling_changed": False,
        "public_evaluator_changed": False,
        "hidden_evaluator_changed": False,
        "metrics_changed": False,
        "existing_agent_calls_replayed": False,
        "outcome_used_to_choose_scientific_route": False,
    }
    contract["status"] = "frozen_after_validation_only_amendment"
    contract["source_tree_sha256"] = _source_tree_sha256(
        Path(__file__).resolve().parents[1]
    )
    contract["core_code_sha256"]["priorbench_runner"] = new_runner_sha256
    contract["snapshot_code_sha256"]["priorbench_runner.py"] = new_runner_sha256
    contract["validation_amendments"] = [amendment]
    contract["next_gate"] = "resume_remaining_cells_without_replaying_completed_cells"
    atomic_write_json(contract_path, contract)
    if ledger_path.is_file():
        ledger = _load_json(ledger_path)
        for order, _ in false_failures:
            row = next(
                row
                for row in campaign["cells"]
                if int(row["execution_order"]) == order
            )
            baseline = baselines[str(row["task_id"])]
            cell = _cell_from_row(row, baseline, package_root)
            resources = _resources(contract=contract, row=row, package_root=package_root)
            status = _load_json(
                _cell_root(cell, resources.campaign_root) / "cell_status.json"
            )
            ledger["orders"][str(order)] = {
                **ledger["orders"].get(str(order), {}),
                "status": "complete",
                "cell_status": status,
                "validation_amendment": "validation-only-001",
            }
        ledger["status"] = "partial"
        ledger["failed_count"] = 0
        ledger["completed_count"] = len(completed)
        ledger["execution_contract_sha256"] = _sha256(contract_path)
        ledger["validation_amendments"] = [amendment]
        ledger["updated_at_utc"] = _utc_now()
        atomic_write_json(ledger_path, ledger)
    return amendment


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    freeze.add_argument("--codex-binary", type=Path, default=DEFAULT_CODEX)
    freeze.add_argument(
        "--execution-codex-home", type=Path, default=DEFAULT_EXECUTION_CODEX_HOME
    )
    freeze.add_argument("--deepscientist-root", type=Path, default=DEFAULT_DS_ROOT)
    freeze.add_argument(
        "--deepscientist-template", type=Path, default=DEFAULT_DS_TEMPLATE
    )
    freeze.add_argument(
        "--autoresearch-root", type=Path, default=DEFAULT_AUTORESEARCH_ROOT
    )
    freeze.add_argument("--owner-python", type=Path, default=DEFAULT_OWNER_PYTHON)
    freeze.add_argument("--max-parallelism", type=int, default=4)
    freeze.add_argument("--supersedes-root", type=Path)
    freeze.add_argument("--supersedes-partial-infrastructure-root", type=Path)
    freeze.add_argument("--deepscientist-home-root", type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    run = commands.add_parser("run")
    run.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    run.add_argument("--order", type=int, required=True)
    batch = commands.add_parser("batch")
    batch.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    batch.add_argument("--start-order", type=int, default=1)
    batch.add_argument("--workers", type=int, default=4)
    status = commands.add_parser("status")
    status.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    amend = commands.add_parser("amend-validation")
    amend.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        report = freeze_execution_contract(
            root=args.root,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            deepscientist_root=args.deepscientist_root,
            deepscientist_template=args.deepscientist_template,
            autoresearch_root=args.autoresearch_root,
            owner_python=args.owner_python,
            max_parallelism=args.max_parallelism,
            supersedes_root=args.supersedes_root,
            supersedes_partial_infrastructure_root=(
                args.supersedes_partial_infrastructure_root
            ),
            deepscientist_home_root=args.deepscientist_home_root,
        )
    elif args.command == "verify":
        report = verify_execution_contract(args.root)
    elif args.command == "run":
        report = run_order(root=args.root, order=args.order)
    elif args.command == "batch":
        report = run_batch(
            root=args.root, start_order=args.start_order, workers=args.workers
        )
    elif args.command == "status":
        report = campaign_status(args.root)
    else:
        report = apply_validation_only_amendment(args.root)
    print(
        json.dumps(
            _cli_safe_report(args.command, report),
            ensure_ascii=True,
            indent=2,
            sort_keys=True,
        )
    )
    if args.command in {"run", "batch"} and report.get("status") not in {
        "complete",
        "complete_with_failures",
    }:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
