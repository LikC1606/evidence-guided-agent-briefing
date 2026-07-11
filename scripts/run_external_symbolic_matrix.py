#!/usr/bin/env python3
"""Plan and execute the external symbolic matrix without automatic retries."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_symbolic_public_feedback import build_public_feedback
from scripts.decision_protocol import audit_decision_trace
from scripts.external_symbolic_executor import execute_strategy
from scripts.external_symbolic_scorer import score_submission
from scripts.run_autoresearch_symbolic_round import AutoResearchRound, run_autoresearch_round
from scripts.run_deepscientist_symbolic_round import DeepScientistRound, run_deepscientist_round
from scripts.symbolic_action_binding import extract_action_bindings
from scripts.symbolic_route_action import describe_actions
from scripts.symbolic_strategy_contract import fallback_strategy, validate_strategy


PLANNED = "planned"
RUNNING = "running"
COMPLETE = "complete"
TIMEOUT_BEFORE_SUBMISSION = "timeout_before_submission"
INVALID_STRATEGY_FALLBACK_SCORED = "invalid_strategy_fallback_scored"
MISSING_METRICS = "missing_metrics"
MODEL_CONTRACT_VIOLATION = "model_contract_violation"
HIDDEN_ACCESS_VIOLATION = "hidden_access_violation"
INFRASTRUCTURE_FAILURE = "infrastructure_failure"
ROUTE_ACTION_REPORT_FIELDS = (
    "route_action_status",
    "route_action_checked_count",
    "route_action_compatible_count",
    "route_action_exception_count",
    "route_action_compatibility_rate",
    "route_action_violation_codes",
    "route_action_violations",
    "route_action_records",
)

TERMINAL_STATUSES = {
    COMPLETE,
    TIMEOUT_BEFORE_SUBMISSION,
    INVALID_STRATEGY_FALLBACK_SCORED,
    MISSING_METRICS,
    MODEL_CONTRACT_VIOLATION,
    HIDDEN_ACCESS_VIOLATION,
    INFRASTRUCTURE_FAILURE,
}
MODE_CONTRACTS = {
    "smoke": {
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"],
        "repetitions": 2,
        "rounds": 1,
    },
    "pilot": {
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": ["FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"],
        "repetitions": 1,
        "rounds": 2,
    },
    "paper": {
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"],
        "repetitions": 3,
        "rounds": 4,
    },
}
DEEPSCIENTIST_ARM_CODES = {
    "NO_BRIEF": "n",
    "FREE_TEXT_BRIEF": "f",
    "VERIFIED_POLICY_BRIEF": "v",
}


@dataclass(frozen=True)
class SymbolicJob:
    mode: str
    framework: str
    arm: str
    repetition: int
    round_index: int
    sequence_index: int

    @property
    def job_id(self) -> str:
        return (
            f"{self.framework}__{self.arm.lower()}__rep{self.repetition:03d}__"
            f"r{self.round_index:03d}"
        )

    def with_round(self, round_index: int) -> "SymbolicJob":
        return replace(self, round_index=round_index)


@dataclass(frozen=True)
class MatrixExecutionConfig:
    python: Path
    codex_binary: Path
    execution_codex_home: Path
    deepscientist_root: Path
    deepscientist_home_root: Path
    autoresearch_root: Path
    timeout_seconds: int = 900


def _deepscientist_source(root: Path) -> Path:
    root = root.expanduser().resolve()
    nested = root / "src"
    return nested if (nested / "deepscientist").is_dir() else root


def build_framework_round(
    job: SymbolicJob, workspace: Path, config: MatrixExecutionConfig
) -> DeepScientistRound | AutoResearchRound:
    if job.framework == "deepscientist":
        arm_code = DEEPSCIENTIST_ARM_CODES[job.arm]
        trajectory_home = (
            config.deepscientist_home_root / arm_code / f"rep{job.repetition:03d}"
        )
        return DeepScientistRound(
            python=config.python,
            deepscientist_src=_deepscientist_source(config.deepscientist_root),
            ds_home=trajectory_home,
            quest_id=f"egab-{arm_code}-r{job.repetition:03d}",
            execution_codex_home=config.execution_codex_home,
            workspace=workspace,
            arm=job.arm,
            round_index=job.round_index,
            mode=job.mode,
            timeout_seconds=config.timeout_seconds,
            codex_binary=config.codex_binary,
        )
    if job.framework == "autoresearch":
        return AutoResearchRound(
            codex_binary=config.codex_binary,
            execution_codex_home=config.execution_codex_home,
            autoresearch_root=config.autoresearch_root,
            workspace=workspace,
            arm=job.arm,
            round_index=job.round_index,
            mode=job.mode,
            timeout_seconds=config.timeout_seconds,
        )
    raise ValueError(f"unsupported symbolic framework: {job.framework}")


def run_framework_round(
    job: SymbolicJob, workspace: Path, config: MatrixExecutionConfig
) -> dict[str, Any]:
    framework_round = build_framework_round(job, workspace, config)
    if isinstance(framework_round, DeepScientistRound):
        return run_deepscientist_round(framework_round)
    return run_autoresearch_round(framework_round)


def planned_jobs(mode: str) -> list[SymbolicJob]:
    if mode not in MODE_CONTRACTS:
        raise ValueError(f"unknown matrix mode: {mode}")
    contract = MODE_CONTRACTS[mode]
    jobs: list[SymbolicJob] = []
    for repetition in range(contract["repetitions"]):
        for framework_index, framework in enumerate(contract["frameworks"]):
            arms = list(contract["arms"])
            offset = (repetition + framework_index) % len(arms)
            rotated_arms = [*arms[offset:], *arms[:offset]]
            for round_index in range(1, contract["rounds"] + 1):
                for arm in rotated_arms:
                    jobs.append(
                        SymbolicJob(
                            mode=mode,
                            framework=framework,
                            arm=arm,
                            repetition=repetition,
                            round_index=round_index,
                            sequence_index=len(jobs),
                        )
                    )
    return jobs


def should_launch_next(status: str, retry_count: int) -> bool:
    return status == PLANNED and retry_count == 0


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def campaign_identity(task_root: Path) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    provenance_path = task_root / "benchmark_provenance.json"
    policy_manifest_path = task_root / "policy_source_manifest.json"
    if not provenance_path.is_file():
        raise FileNotFoundError(f"benchmark provenance is missing: {provenance_path}")
    if not policy_manifest_path.is_file():
        raise FileNotFoundError(f"policy source manifest is missing: {policy_manifest_path}")
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if not isinstance(provenance, dict):
        raise ValueError("benchmark provenance must be an object")
    benchmark_identity = {
        name: provenance.get(name)
        for name in ["catalog_sha256", "selection_audit_sha256", "source_commit"]
    }
    if not all(isinstance(value, str) and value for value in benchmark_identity.values()):
        raise ValueError("benchmark provenance identity is incomplete")
    manifest = json.loads(policy_manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("policy source manifest must be an object")
    identity = {
        "benchmark_identity": benchmark_identity,
        "policy_source_sha256": _sha256_file(policy_manifest_path),
    }
    manifest_version = manifest.get("contract_version")
    if manifest_version in {
        "egab.symbolic_policy_source_manifest.v2",
        "egab.symbolic_policy_source_manifest.v3",
        "egab.symbolic_policy_source_manifest.v4",
    }:
        v2_fields = {
            name: manifest.get(name)
            for name in [
                "policy_contract_version",
                "policy_ir_schema_sha256",
                "decision_trace_schema_sha256",
            ]
        }
        expected_policy_version = (
            "egab.policy_ir.v3"
            if manifest_version == "egab.symbolic_policy_source_manifest.v4"
            else "egab.policy_ir.v2"
        )
        if v2_fields["policy_contract_version"] != expected_policy_version or not all(
            isinstance(value, str) and value for value in v2_fields.values()
        ):
            raise ValueError("v2 policy source identity is incomplete")
        identity.update(v2_fields)
    if manifest_version in {
        "egab.symbolic_policy_source_manifest.v3",
        "egab.symbolic_policy_source_manifest.v4",
    }:
        v3_fields = {
            name: manifest.get(name)
            for name in [
                "decision_trace_contract_version",
                "action_binding_contract_version",
                "action_binding_adapter_id",
                "action_binding_source_artifact",
            ]
        }
        if (
            v3_fields["decision_trace_contract_version"] != "egab.decision_trace.v2"
            or v3_fields["action_binding_contract_version"] != "egab.action_binding.v1"
            or not all(isinstance(value, str) and value for value in v3_fields.values())
        ):
            raise ValueError("v3 action binding identity is incomplete")
        identity.update(v3_fields)
    if manifest_version == "egab.symbolic_policy_source_manifest.v4":
        v4_fields = {
            name: manifest.get(name)
            for name in [
                "route_action_contract_version",
                "route_action_adapter_id",
                "route_action_source_artifact",
            ]
        }
        if (
            v4_fields["route_action_contract_version"]
            != "egab.route_action_constraints.v1"
            or v4_fields["route_action_adapter_id"]
            != "external_symbolic.strategy-tags.v1"
            or v4_fields["route_action_source_artifact"] != "strategy.json"
            or not all(isinstance(value, str) and value for value in v4_fields.values())
        ):
            raise ValueError("v4 route action identity is incomplete")
        identity.update(v4_fields)
    return identity


def _identity_fields(identity: dict[str, Any] | None) -> dict[str, Any]:
    if identity is None:
        return {}
    benchmark = identity.get("benchmark_identity")
    policy_hash = identity.get("policy_source_sha256")
    if not isinstance(benchmark, dict) or not isinstance(policy_hash, str):
        raise ValueError("campaign identity is incomplete")
    fields = {
        "benchmark_identity": dict(benchmark),
        "policy_source_sha256": policy_hash,
    }
    policy_version = identity.get("policy_contract_version")
    if policy_version is not None:
        schema_fields = {
            name: identity.get(name)
            for name in [
                "policy_contract_version",
                "policy_ir_schema_sha256",
                "decision_trace_schema_sha256",
            ]
        }
        expected_policy_version = (
            "egab.policy_ir.v3"
            if identity.get("route_action_contract_version") is not None
            else "egab.policy_ir.v2"
        )
        if schema_fields["policy_contract_version"] != expected_policy_version or not all(
            isinstance(value, str) and value for value in schema_fields.values()
        ):
            raise ValueError("v2 campaign identity is incomplete")
        fields.update(schema_fields)
    binding_version = identity.get("action_binding_contract_version")
    if binding_version is not None:
        binding_fields = {
            name: identity.get(name)
            for name in [
                "decision_trace_contract_version",
                "action_binding_contract_version",
                "action_binding_adapter_id",
                "action_binding_source_artifact",
            ]
        }
        if (
            binding_fields["decision_trace_contract_version"]
            != "egab.decision_trace.v2"
            or binding_version != "egab.action_binding.v1"
            or not all(isinstance(value, str) and value for value in binding_fields.values())
        ):
            raise ValueError("v3 campaign identity is incomplete")
        fields.update(binding_fields)
    route_version = identity.get("route_action_contract_version")
    if route_version is not None:
        route_fields = {
            name: identity.get(name)
            for name in [
                "route_action_contract_version",
                "route_action_adapter_id",
                "route_action_source_artifact",
            ]
        }
        if (
            route_version != "egab.route_action_constraints.v1"
            or route_fields["route_action_adapter_id"]
            != "external_symbolic.strategy-tags.v1"
            or route_fields["route_action_source_artifact"] != "strategy.json"
            or not all(isinstance(value, str) and value for value in route_fields.values())
        ):
            raise ValueError("v4 campaign identity is incomplete")
        fields.update(route_fields)
    return fields


def _initial_state(
    jobs: list[SymbolicJob], identity: dict[str, Any] | None = None
) -> dict[str, Any]:
    mode = jobs[0].mode if jobs else "unknown"
    identity_fields = _identity_fields(identity)
    state = {
        "contract_version": "egab.external_symbolic_matrix_state.v1",
        "mode": mode,
        "status": "planned",
        "jobs": [
            {
                **asdict(job),
                "job_id": job.job_id,
                "status": PLANNED,
                "retry_count": 0,
                **_identity_fields(identity),
            }
            for job in jobs
        ],
    }
    state.update(identity_fields)
    return state


def _load_or_initialize_state(
    jobs: list[SymbolicJob],
    state_path: Path,
    identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    expected_ids = [job.job_id for job in jobs]
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if [row.get("job_id") for row in state.get("jobs", [])] != expected_ids:
            raise ValueError("existing campaign state does not match planned jobs")
        if identity is not None and any(
            state.get(name) != value for name, value in _identity_fields(identity).items()
        ):
            raise ValueError("existing campaign state does not match campaign identity")
        if identity is not None and any(
            any(row.get(name) != value for name, value in _identity_fields(identity).items())
            for row in state.get("jobs", [])
        ):
            raise ValueError("existing campaign state contains mismatched job identity")
        return state
    state = _initial_state(jobs, identity)
    _atomic_write_json(state_path, state)
    return state


def run_sequential(
    jobs: list[SymbolicJob],
    state_path: Path,
    execute: Callable[[SymbolicJob], dict[str, Any]],
    *,
    identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state = _load_or_initialize_state(jobs, state_path, identity)
    rows_by_id = {row["job_id"]: row for row in state["jobs"]}
    for job in jobs:
        row = rows_by_id[job.job_id]
        if not should_launch_next(str(row["status"]), int(row.get("retry_count", 0))):
            continue
        row["status"] = RUNNING
        state["status"] = RUNNING
        _atomic_write_json(state_path, state)
        try:
            result = execute(job)
        except Exception as error:
            result = {"status": INFRASTRUCTURE_FAILURE, "error_type": type(error).__name__}
        terminal_status = str(result.get("status") or INFRASTRUCTURE_FAILURE)
        if terminal_status not in TERMINAL_STATUSES:
            terminal_status = INFRASTRUCTURE_FAILURE
        protected = {
            "job_id",
            "mode",
            "framework",
            "arm",
            "repetition",
            "round_index",
            "sequence_index",
            "benchmark_identity",
            "policy_source_sha256",
            "policy_contract_version",
            "policy_ir_schema_sha256",
            "decision_trace_schema_sha256",
            "decision_trace_contract_version",
            "action_binding_contract_version",
            "action_binding_adapter_id",
            "action_binding_source_artifact",
            "route_action_contract_version",
            "route_action_adapter_id",
            "route_action_source_artifact",
        }
        row.update({key: value for key, value in result.items() if key not in protected})
        row["status"] = terminal_status
        row["retry_count"] = 0
        _atomic_write_json(state_path, state)
    state["status"] = "complete" if all(row["status"] in TERMINAL_STATUSES for row in state["jobs"]) else RUNNING
    _atomic_write_json(state_path, state)
    return state


def _job_artifacts(job: SymbolicJob, local_run_root: Path) -> dict[str, str]:
    root = local_run_root / job.job_id
    return {
        "workspace": str(root / "workspace"),
        "run_contract": str(root / "workspace" / "run_contract.json"),
        "strategy": str(root / "workspace" / "strategy.json"),
        "decision_trace": str(root / "workspace" / "decision_trace.json"),
        "submission": str(root / "frozen" / "submission.json"),
        "public_feedback": str(root / "workspace" / "public_feedback.json"),
        "metrics": str(root / "private_results" / "metrics.json"),
        "status": str(root / "job_status.json"),
    }


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_public_suite(job: SymbolicJob, task_root: Path, workspace: Path) -> None:
    suite = "paper" if job.mode == "paper" else "pilot"
    source = task_root / "suites" / suite / "public"
    target = workspace / "public"
    if not (source / "manifest.json").is_file():
        raise FileNotFoundError(f"missing public suite: {source}")
    shutil.copytree(source, target)
    if job.mode != "smoke":
        return
    manifest_path = target / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    retained = manifest["problems"][:1]
    retained_ids = {str(row["formula_id"]) for row in retained}
    for problem_dir in (target / "problems").iterdir():
        if problem_dir.name not in retained_ids:
            shutil.rmtree(problem_dir)
    manifest["problems"] = retained
    manifest["problem_count"] = 1
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _copy_arm_mount(job: SymbolicJob, task_root: Path, workspace: Path) -> dict[str, Any]:
    arm_root = task_root / "arm_artifacts" / job.arm
    if job.arm == "NO_BRIEF":
        declaration = arm_root / "empty_artifact_declaration.json"
        if not declaration.is_file():
            raise FileNotFoundError("NO_BRIEF empty artifact declaration is missing")
        return {"mount_dir": "", "mount_files": [], "mount_sha256": {}}
    manifest_path = arm_root / "mount_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mount_files = manifest.get("mount_files")
    if not isinstance(mount_files, list) or not all(isinstance(name, str) for name in mount_files):
        raise ValueError(f"invalid mount manifest for {job.arm}")
    target = workspace / "egab_mount"
    target.mkdir()
    hashes: dict[str, str] = {}
    for name in mount_files:
        source = arm_root / name
        if not source.is_file():
            raise FileNotFoundError(f"missing arm artifact: {source}")
        shutil.copy2(source, target / name)
        hashes[name] = _sha256_file(target / name)
    shutil.copy2(manifest_path, target / "mount_manifest.json")
    return {
        "mount_dir": "egab_mount",
        "mount_files": mount_files,
        "mount_sha256": hashes,
        "mount_manifest": "egab_mount/mount_manifest.json",
    }


def _decision_protocol_contract(task_root: Path) -> dict[str, Any] | None:
    manifest_path = task_root / "policy_source_manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("policy_contract_version") not in {
        "egab.policy_ir.v2",
        "egab.policy_ir.v3",
    }:
        return None
    manifest_version = manifest.get("contract_version")
    if manifest_version in {
        "egab.symbolic_policy_source_manifest.v3",
        "egab.symbolic_policy_source_manifest.v4",
    }:
        return {
            "trace_version": "egab.decision_trace.v2",
            "schema_source": "decision_trace.v2.schema.json",
            "action_binding": {
                "contract_version": "egab.action_binding.v1",
                "adapter_id": "external_symbolic.strategy-row.v1",
                "source_artifact": "strategy.json",
                "fingerprint_algorithm": "sha256",
                "unit_id_field": "formula_id",
                "helper": [
                    "python",
                    "symbolic_action_binding.py",
                    "--strategy",
                    "strategy.json",
                    "--public-manifest",
                    "public/manifest.json",
                ],
            },
            "route_action": (
                {
                    "contract_version": "egab.route_action_constraints.v1",
                    "adapter_id": "external_symbolic.strategy-tags.v1",
                    "source_artifact": "strategy.json",
                    "policy_artifact": "egab_mount/policy_ir.json",
                    "helper": [
                        "python",
                        "symbolic_route_action.py",
                        "--strategy",
                        "strategy.json",
                        "--public-manifest",
                        "public/manifest.json",
                        "--policy-ir",
                        "egab_mount/policy_ir.json",
                        "--decision-trace",
                        "decision_trace.json",
                    ],
                }
                if manifest_version == "egab.symbolic_policy_source_manifest.v4"
                else None
            ),
        }
    return {
        "trace_version": "egab.decision_trace.v1",
        "schema_source": "decision_trace.schema.json",
        "action_binding": None,
        "route_action": None,
    }


def _starter_decision_trace(
    arm: str,
    round_index: int,
    decision_unit_ids: list[str],
    *,
    trace_version: str,
    action_bindings: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "contract_version": trace_version,
        "arm": arm,
        "round": round_index,
        "decisions": [
            {
                "unit_id": unit_id,
                "incumbent_route_id": None,
                "candidate_route_ids": [],
                "guard_checks": [],
                "selected_route_id": None,
                **(
                    {"selected_action_id": action_bindings[unit_id]}
                    if action_bindings is not None
                    else {}
                ),
                "action": "abstain",
                "action_observation": "infrastructure smoke fixture",
                "evidence_ids": [],
                "exception": None,
            }
            for unit_id in decision_unit_ids
        ],
    }


def prepare_job_workspace(
    job: SymbolicJob,
    task_root: Path,
    local_run_root: Path,
    identity: dict[str, Any] | None = None,
) -> Path:
    task_root = task_root.expanduser().resolve()
    if identity is None and (task_root / "benchmark_provenance.json").is_file():
        identity = campaign_identity(task_root)
    local_run_root = local_run_root.expanduser().resolve()
    job_root = local_run_root / job.job_id
    workspace = job_root / "workspace"
    if workspace.exists():
        raise FileExistsError(f"job workspace already exists: {workspace}")
    workspace.mkdir(parents=True)
    _copy_public_suite(job, task_root, workspace)
    public_manifest = json.loads(
        (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
    )
    decision_unit_ids = [str(row["formula_id"]) for row in public_manifest["problems"]]
    protocol_contract = _decision_protocol_contract(task_root)
    uses_trace = protocol_contract is not None
    if uses_trace:
        assert protocol_contract is not None
        shutil.copy2(
            task_root
            / "frozen"
            / "schemas"
            / str(protocol_contract["schema_source"]),
            workspace / "decision_trace.schema.json",
        )
        if protocol_contract["action_binding"] is not None:
            for name in ["action_binding.py", "symbolic_action_binding.py", "symbolic_strategy_contract.py"]:
                shutil.copy2(task_root / "frozen" / "scripts" / name, workspace / name)
        if protocol_contract["route_action"] is not None:
            for name in ["route_action_constraints.py", "symbolic_route_action.py"]:
                shutil.copy2(task_root / "frozen" / "scripts" / name, workspace / name)
    for name in ["program.md", "task_context.json"]:
        shutil.copy2(task_root / name, workspace / name)
    starter_name = "starter_strategy_paper.json" if job.mode == "paper" else "starter_strategy.json"
    shutil.copy2(task_root / starter_name, workspace / "starter_strategy.json")
    if job.mode == "smoke":
        formula_ids = decision_unit_ids
        starter_strategy = fallback_strategy(formula_ids, job.round_index)
        _atomic_write_json(
            workspace / "starter_strategy.json",
            starter_strategy,
        )
        if uses_trace:
            assert protocol_contract is not None
            action_bindings = (
                extract_action_bindings(starter_strategy, formula_ids)
                if protocol_contract["action_binding"] is not None
                else None
            )
            _atomic_write_json(
                workspace / "starter_decision_trace.json",
                _starter_decision_trace(
                    job.arm,
                    job.round_index,
                    decision_unit_ids,
                    trace_version=str(protocol_contract["trace_version"]),
                    action_bindings=action_bindings,
                ),
            )
    mount = _copy_arm_mount(job, task_root, workspace)

    previous_files: dict[str, str] = {}
    if job.round_index > 1:
        previous_workspace = local_run_root / job.with_round(job.round_index - 1).job_id / "workspace"
        previous_feedback = previous_workspace / "public_feedback.json"
        previous_ledger = previous_workspace / "round_ledger.md"
        if not previous_feedback.is_file() or not previous_ledger.is_file():
            raise FileNotFoundError("previous same-arm public feedback or ledger is missing")
        shutil.copy2(previous_feedback, workspace / "previous_public_feedback.json")
        shutil.copy2(previous_ledger, workspace / "previous_round_ledger.md")
        previous_files = {
            "public_feedback": "previous_public_feedback.json",
            "round_ledger": "previous_round_ledger.md",
        }

    trace_contract = (
        {
            "decision_unit_ids": decision_unit_ids,
            "decision_trace_contract": {
                "contract_version": str(protocol_contract["trace_version"]),
                "schema": "decision_trace.schema.json",
                "output": "decision_trace.json",
            },
            **(
                {"action_binding_contract": protocol_contract["action_binding"]}
                if protocol_contract["action_binding"] is not None
                else {}
            ),
            **(
                {"route_action_contract": protocol_contract["route_action"]}
                if job.arm == "VERIFIED_POLICY_BRIEF"
                and protocol_contract["route_action"] is not None
                else {}
            ),
        }
        if uses_trace
        else {}
    )
    run_contract = {
        "contract_version": "egab.external_symbolic_run_contract.v1",
        "job_id": job.job_id,
        "mode": job.mode,
        "framework": job.framework,
        "arm": job.arm,
        "repetition": job.repetition,
        "round": job.round_index,
        "public_manifest": "public/manifest.json",
        "program": "program.md",
        "starter_strategy": "starter_strategy.json",
        "arm_mount": mount,
        "previous_round_public_files": previous_files,
        "allowed_outputs": [
            "strategy.json",
            "round_ledger.md",
            *(["decision_trace.json"] if uses_trace else []),
        ],
        "execution_model": "gpt-5.4",
        **trace_contract,
        **_identity_fields(identity),
    }
    (workspace / "run_contract.json").write_text(
        json.dumps(run_contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return workspace


def _answer_key_for_job(job: SymbolicJob, task_root: Path, workspace: Path) -> Path:
    suite = "paper" if job.mode == "paper" else "pilot"
    private_root = task_root / "suites" / suite / "private"
    source_key = private_root / "answer_key.json"
    if job.mode != "smoke":
        return source_key

    public_manifest = json.loads(
        (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
    )
    retained_ids = {str(row["formula_id"]) for row in public_manifest["problems"]}
    source_payload = json.loads(source_key.read_text(encoding="utf-8"))
    retained_rows = [
        row for row in source_payload["problems"] if str(row.get("formula_id")) in retained_ids
    ]
    if {str(row["formula_id"]) for row in retained_rows} != retained_ids:
        raise ValueError("smoke public manifest and private answer key do not match")

    target_root = workspace.parent / "private_input"
    for formula_id in sorted(retained_ids):
        shutil.copytree(
            private_root / "problems" / formula_id,
            target_root / "problems" / formula_id,
        )
    target_key = target_root / "answer_key.json"
    _atomic_write_json(
        target_key,
        {
            "contract_version": "egab.symbolic_answer_key.v1",
            "problems": retained_rows,
        },
    )
    return target_key


def _freeze_agent_outputs(workspace: Path, frozen_root: Path) -> dict[str, Path]:
    frozen_root.mkdir(parents=True, exist_ok=True)
    copied: dict[str, Path] = {}
    for name in ["strategy.json", "round_ledger.md", "decision_trace.json"]:
        source = workspace / name
        if source.is_file():
            target = frozen_root / name
            shutil.copy2(source, target)
            copied[name] = target
    return copied


def _audit_frozen_decision_trace(
    job: SymbolicJob,
    workspace: Path,
    frozen_outputs: dict[str, Path],
    strategy: dict[str, Any],
    formula_ids: list[str],
    strategy_errors: list[str],
) -> dict[str, Any]:
    contract = json.loads((workspace / "run_contract.json").read_text(encoding="utf-8"))
    trace_contract = contract.get("decision_trace_contract")
    if not isinstance(trace_contract, dict):
        return {
            "decision_trace_status": "not_required",
            "action_binding_status": "not_required",
            "route_action_status": "not_required",
        }

    trace_path = frozen_outputs.get("decision_trace.json")
    trace: object | None = None
    if trace_path is not None:
        try:
            trace = json.loads(trace_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            trace = "__invalid_json__"

    policy = None
    policy_path = workspace / "egab_mount" / "policy_ir.json"
    if job.arm == "VERIFIED_POLICY_BRIEF" and policy_path.is_file():
        try:
            loaded_policy = json.loads(policy_path.read_text(encoding="utf-8"))
            policy = loaded_policy if isinstance(loaded_policy, dict) else None
        except json.JSONDecodeError:
            policy = None

    trace_version = str(trace_contract.get("contract_version", ""))
    expected_bindings = (
        extract_action_bindings(strategy, formula_ids)
        if trace_version == "egab.decision_trace.v2" and not strategy_errors
        else None
    )
    route_action_contract = contract.get("route_action_contract")
    expected_action_tags = (
        describe_actions(strategy, formula_ids)
        if isinstance(route_action_contract, dict)
        and job.arm == "VERIFIED_POLICY_BRIEF"
        and not strategy_errors
        else None
    )
    report = audit_decision_trace(
        trace,
        decision_unit_ids=list(contract.get("decision_unit_ids", [])),
        expected_arm=job.arm,
        expected_round=job.round_index,
        policy_ir=policy,
        expected_trace_version=trace_version,
        expected_action_bindings=expected_bindings,
        expected_action_tags=expected_action_tags,
    )
    _atomic_write_json(workspace.parent / "frozen" / "decision_trace_audit.json", report)
    if isinstance(route_action_contract, dict):
        _atomic_write_json(
            workspace.parent / "frozen" / "route_action_audit.json",
            {name: report[name] for name in ROUTE_ACTION_REPORT_FIELDS},
        )
    return report


def execute_counted_job(
    job: SymbolicJob,
    task_root: Path,
    local_run_root: Path,
    framework_runner: Callable[[SymbolicJob, Path], dict[str, Any]],
    identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one counted cell while keeping hidden scoring outside the workspace."""
    workspace = prepare_job_workspace(job, task_root, local_run_root, identity)
    job_root = workspace.parent
    framework_result = framework_runner(job, workspace)

    model_violations = framework_result.get("model_violations", [])
    if model_violations:
        result = {"status": MODEL_CONTRACT_VIOLATION}
        _atomic_write_json(job_root / "job_status.json", result)
        return result
    hidden_violations = framework_result.get("hidden_access_violations", [])
    if hidden_violations:
        result = {"status": HIDDEN_ACCESS_VIOLATION}
        _atomic_write_json(job_root / "job_status.json", result)
        return result

    frozen_outputs = _freeze_agent_outputs(workspace, job_root / "frozen")
    strategy_path = frozen_outputs.get("strategy.json")
    if strategy_path is None:
        status = (
            TIMEOUT_BEFORE_SUBMISSION
            if framework_result.get("return_code") == 124
            else MISSING_METRICS
        )
        result = {"status": status}
        _atomic_write_json(job_root / "job_status.json", result)
        return result

    manifest = json.loads((workspace / "public" / "manifest.json").read_text(encoding="utf-8"))
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    strategy_errors: list[str] = []
    try:
        loaded_strategy = json.loads(strategy_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        loaded_strategy = fallback_strategy(formula_ids, job.round_index)
        strategy_errors.append("invalid strategy.json")
    if not isinstance(loaded_strategy, dict):
        loaded_strategy = fallback_strategy(formula_ids, job.round_index)
        strategy_errors.append("strategy must be an object")
    if not strategy_errors:
        strategy_errors.extend(validate_strategy(loaded_strategy, formula_ids))

    trace_report = _audit_frozen_decision_trace(
        job,
        workspace,
        frozen_outputs,
        loaded_strategy,
        formula_ids,
        strategy_errors,
    )

    submission = execute_strategy(workspace / "public", loaded_strategy)
    feedback = build_public_feedback(workspace / "public", loaded_strategy, submission)
    _atomic_write_json(workspace / "public_feedback.json", feedback)

    frozen_submission = job_root / "frozen" / "submission.json"
    _atomic_write_json(frozen_submission, submission)
    metrics = score_submission(
        workspace / "public",
        _answer_key_for_job(job, task_root, workspace),
        submission,
    )
    metrics_path = job_root / "private_results" / "metrics.json"
    _atomic_write_json(metrics_path, metrics)

    status = INVALID_STRATEGY_FALLBACK_SCORED if strategy_errors else COMPLETE
    result = {
        "status": status,
        "submission_sha256": _sha256_file(frozen_submission),
        "metrics_path": str(metrics_path),
        "decision_trace_status": trace_report["decision_trace_status"],
        "action_binding_status": trace_report["action_binding_status"],
        "route_action_status": trace_report["route_action_status"],
    }
    _atomic_write_json(job_root / "job_status.json", result)
    return result


def write_dry_run(
    jobs: list[SymbolicJob],
    output_path: Path,
    *,
    local_run_root: Path,
    remote_run_root: str,
    identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    identity_fields = _identity_fields(identity)
    payload = {
        "contract_version": "egab.external_symbolic_dry_run.v1",
        "mode": jobs[0].mode if jobs else "unknown",
        "job_count": len(jobs),
        **identity_fields,
        "jobs": [
            {
                **asdict(job),
                "job_id": job.job_id,
                "expected_artifacts": _job_artifacts(job, local_run_root),
                "remote_workspace": str(PurePosixPath(remote_run_root) / job.job_id),
                **_identity_fields(identity),
            }
            for job in jobs
        ],
    }
    _atomic_write_json(output_path, payload)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=sorted(MODE_CONTRACTS), required=True)
    parser.add_argument("--local-run-root", type=Path, required=True)
    parser.add_argument("--remote-run-root", default="/local/egab_runs")
    parser.add_argument("--output", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--dry-run", action="store_true")
    action.add_argument("--execute", action="store_true")
    parser.add_argument("--task-root", type=Path)
    parser.add_argument("--execution-codex-home", type=Path)
    parser.add_argument("--deepscientist-root", type=Path)
    parser.add_argument("--deepscientist-home-root", type=Path)
    parser.add_argument("--autoresearch-root", type=Path)
    parser.add_argument("--codex-binary", type=Path)
    parser.add_argument("--python", dest="python_path", type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    parser.add_argument("--state", type=Path)
    args = parser.parse_args(argv)
    local_run_root = args.local_run_root.expanduser().resolve()
    output_path = (
        args.output.expanduser().resolve()
        if args.output
        else local_run_root / "planned_jobs.json"
    )
    jobs = planned_jobs(args.mode)
    task_root = args.task_root.expanduser().resolve() if args.task_root else None
    identity = None
    if task_root is not None and (
        (task_root / "benchmark_provenance.json").is_file() or args.mode != "smoke"
    ):
        identity = campaign_identity(task_root)
    payload = write_dry_run(
        jobs,
        output_path,
        local_run_root=local_run_root,
        remote_run_root=args.remote_run_root,
        identity=identity,
    )
    if args.dry_run:
        print(
            json.dumps(
                {"status": "ok", "job_count": payload["job_count"], "output": str(output_path)}
            )
        )
        return 0

    required = {
        "task_root": args.task_root,
        "execution_codex_home": args.execution_codex_home,
        "deepscientist_root": args.deepscientist_root,
        "autoresearch_root": args.autoresearch_root,
        "codex_binary": args.codex_binary,
        "python": args.python_path,
    }
    missing = [f"--{name.replace('_', '-')}" for name, value in required.items() if value is None]
    if missing:
        parser.error("--execute requires " + ", ".join(missing))
    if args.timeout_seconds < 1:
        parser.error("--timeout-seconds must be positive")
    deepscientist_home_root = (
        args.deepscientist_home_root.expanduser().resolve()
        if args.deepscientist_home_root
        else local_run_root / "_framework_state" / "deepscientist"
    )
    config = MatrixExecutionConfig(
        python=args.python_path.expanduser().resolve(),
        codex_binary=args.codex_binary.expanduser().resolve(),
        execution_codex_home=args.execution_codex_home.expanduser().resolve(),
        deepscientist_root=args.deepscientist_root.expanduser().resolve(),
        deepscientist_home_root=deepscientist_home_root,
        autoresearch_root=args.autoresearch_root.expanduser().resolve(),
        timeout_seconds=args.timeout_seconds,
    )
    assert task_root is not None
    state_path = (
        args.state.expanduser().resolve()
        if args.state
        else local_run_root / "campaign_state.json"
    )

    def execute(job: SymbolicJob) -> dict[str, Any]:
        return execute_counted_job(
            job,
            task_root,
            local_run_root,
            lambda current_job, workspace: run_framework_round(
                current_job, workspace, config
            ),
            identity,
        )

    state = run_sequential(jobs, state_path, execute, identity=identity)
    counts = Counter(str(row["status"]) for row in state["jobs"])
    print(
        json.dumps(
            {
                "status": state["status"],
                "job_count": len(state["jobs"]),
                "status_counts": dict(sorted(counts.items())),
                "state": str(state_path),
                "plan": str(output_path),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
