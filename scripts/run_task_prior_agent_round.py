#!/usr/bin/env python3
"""Run one bounded task-prior research round through local Codex."""

from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import re
import signal
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.check_model_contract import scan_log_for_model_violation
from scripts.check_model_contract import inspect_model_home
from scripts.evidence_use_contracts import validate_scientific_hypothesis
from scripts.living_prior_agent import validate_living_prior_agent_trace
from scripts.run_autoresearch_symbolic_round import inspect_autoresearch_checkout
from scripts.startup_belief import (
    PREDICTIVE_STATE_AUDIT_CONTRACT,
    PREDICTIVE_STATE_CARD_CONTRACT,
    sample_predictive_state,
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.symbolic_runtime_metadata import extract_token_usage
from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_adapters import validate_prior_use_trace


ALLOWED_ARMS = {
    "NATIVE",
    "NO_PRIOR",
    "EVIDENCE_ONLY",
    "SOFT_PRIOR",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "EGAB_PRIOR",
    "STATIC_LITERATURE",
    "DYNAMIC_EGAB",
    "PERMUTED_PRIOR",
}
ALLOWED_FRAMEWORKS = {"deepscientist", "autoresearch"}
DEEPSCIENTIST_STAGE_SKILL = "egab-living-prior-round"
DEEPSCIENTIST_STAGE_SKILL_TEXT = """---
name: egab-living-prior-round
description: Complete one bounded EGAB open-hypothesis research round and submit its artifacts.
skill_role: custom
---

# EGAB Living Prior Round

Follow the trusted controller message as the complete round contract.

- The controller context is complete and already inlined. Do not read or invoke
  companion skills; they add no task evidence and violate the bounded protocol.
- Generate exactly one falsifiable hypothesis directly from the open legal action space.
- Do not enumerate, retain, shortlist, score, rank, or rerank candidate routes.
- A prior conditions open generation; it is never a controller-provided route menu.
- Invoke bounded commands only through the exact nested tool
  `tools.mcp__bash_exec__bash_exec(...)` with `mode="await"` and
  `include_log=true` so command output is returned.
- The controller has verified that this exact nested tool is available. A shortened
  skill or tool catalog does not mean it is absent; call it directly.
- For an EGAB-Lite round, use one exploratory public-data command before submission.
  The controller contract may authorize exactly one repair command if the
  first command fails. Then use one `apply_patch` to write a complete executable method,
  ledger, and trace artifacts. Stop after that patch; the controller validates and evaluates it.
- Never fabricate a metric after a failed command. When a confirmatory repair is
  authorized, it must produce the controller-verifiable successful method binding before
  submission; otherwise the round is invalid under intention-to-treat.
- For a non-Lite round that requires a method hash, follow the controller's existing
  first-patch, read-only hash-binding, and hash-only second-patch sequence.
- For every other profile, follow the controller's exact command and submission sequence.
"""
DEEPSCIENTIST_STAGE_SKILL_SHA256 = hashlib.sha256(
    DEEPSCIENTIST_STAGE_SKILL_TEXT.encode("utf-8")
).hexdigest()
DEEPSCIENTIST_PROMPT_NAME = ".egab_task_prior_prompt.txt"
PUBLIC_ANALYSIS_RUNTIME_NAME = "_egab_public_analysis.py"
METHOD_CANDIDATE_PREFIX = "EGAB_METHOD_CANDIDATE_JSON="
METHOD_CANDIDATE_V1_FIELDS = {
    "contract_version",
    "hypothesis_id",
    "method_sha256",
    "method_source",
    "validation_kind",
    "metric_key",
    "candidate_metric",
    "reference_metric",
    "metric_direction",
    "parameter_source",
    "prior_property_id",
    "prior_test_outcome",
}
METHOD_CANDIDATE_V2_FIELDS = {
    "contract_version",
    "method_sha256",
    "method_source",
    "validation_kind",
    "candidate_metric",
    "reference_metric",
    "prior_test_outcome",
}
VALIDATION_KINDS = {
    "heldout",
    "support_edge",
    "cross_validation",
    "leave_one_out",
    "bootstrap_oob",
    "information_criterion",
}
PRIOR_USE_TRACE_FIELDS = {
    "contract_version",
    "task_id",
    "arm",
    "round",
    "artifact_bundle_sha256",
    "prior_read",
    "initial_route_id",
    "decision",
    "evidence_ids_used",
    "deviation_reason",
    "route_switch_after_feedback",
}
RUNTIME_OUTPUTS = {
    "agent_round_status.json",
    "autoresearch_stderr.log",
    "autoresearch_stdout.jsonl",
    "deepscientist_stderr.log",
    "deepscientist_session.jsonl",
    "deepscientist_stdout.log",
    "living_prior_agent_trace.json",
    "prior_use_trace.json",
    "round_ledger.md",
    "scientific_hypothesis.json",
}
DEEPSCIENTIST_RUNTIME_FILES = {
    "CHECKLIST.md",
    "PLAN.md",
    "SUMMARY.md",
    "plan.md",
    "status.md",
}


def deepscientist_sandbox_mode() -> str:
    # Codex on Windows cannot enforce DeepScientist's split writable roots.
    # The agent environment still strips SSH credentials and never mounts owner data.
    return "danger-full-access" if os.name == "nt" else "workspace-write"


DEEPSCIENTIST_ARTIFACT_DIRS = {
    "answers",
    "approvals",
    "baselines",
    "decisions",
    "experiment",
    "egab-living-prior-round",
    "graphs",
    "idea",
    "ideas",
    "intake",
    "milestones",
    "optimize",
    "progress",
    "reports",
    "runs",
    "science",
}
MAX_EMBEDDED_CONTEXT_BYTES = 256 * 1024
_LIVING_V2_TREATMENT_LABEL = re.compile(
    r"(?:dynamic[_-]egab|static[_-]literature)", re.IGNORECASE
)
_LITE_TREATMENT_LABEL = re.compile(
    r"(?:uniform[_-]prior|literature[_-]prior)", re.IGNORECASE
)
LITE_BLINDED_ARM = "BLINDED"
LITE_DIRECT_PROMPT_PROFILE = "egab_lite_open_property_prior"
LITE_STATE_PROMPT_PROFILE = "egab_lite_prior_predictive_state"
LITE_PROMPT_PROFILES = {
    LITE_DIRECT_PROMPT_PROFILE,
    LITE_STATE_PROMPT_PROFILE,
}
PREDICTIVE_STATE_CARD_NAME = "predictive_state_card.json"
PREDICTIVE_STATE_AUDIT_NAME = "startup_predictive_state_audit.json"
CONTROLLER_PRIVATE_DIRECTORY = "controller_private"


@dataclass(frozen=True)
class TaskPriorAgentRound:
    framework: str
    workspace: Path
    task_id: str
    arm: str
    round_index: int
    codex_binary: Path
    execution_codex_home: Path
    model: str = "gpt-5.4"
    reasoning_effort: str = "medium"
    timeout_seconds: int = 900
    python: Path | None = None
    deepscientist_src: Path | None = None
    deepscientist_home: Path | None = None
    deepscientist_home_template: Path | None = None
    quest_id: str | None = None
    autoresearch_root: Path | None = None
    startup_seed: int = 0


@dataclass(frozen=True)
class CapturedProcessResult:
    return_code: int
    stdout: str
    stderr: str
    timed_out: bool
    completion_detected: bool = False


def configure_deepscientist_home(job: TaskPriorAgentRound) -> dict[str, str]:
    if job.framework != "deepscientist":
        raise ValueError("DeepScientist home can only be configured for that framework")
    if (
        job.deepscientist_home is None
        or job.deepscientist_home_template is None
        or job.deepscientist_src is None
    ):
        raise ValueError("DeepScientist home, template, and source are required")
    import yaml

    profile_name = "egab-task-prior"
    execution_home = job.execution_codex_home.expanduser().resolve()
    execution_home.mkdir(parents=True, exist_ok=True)
    profile_path = execution_home / f"{profile_name}.config.toml"
    profile_bytes = (
        f'model = "{job.model}"\n'
        f'model_reasoning_effort = "{job.reasoning_effort}"\n\n'
        "[features]\n"
        "shell_tool = true\n"
        "apps = false\n"
        "plugin_sharing = false\n"
        "plugins = false\n"
        "remote_plugin = false\n"
    ).encode("ascii")
    if profile_path.is_file() and profile_path.read_bytes() != profile_bytes:
        raise ValueError("DeepScientist Codex profile contract mismatch")
    if not profile_path.exists():
        profile_path.write_bytes(profile_bytes)

    home = job.deepscientist_home.expanduser().resolve()
    template = job.deepscientist_home_template.expanduser().resolve()
    source_config = template / "config"
    if not (source_config / "runners.yaml").is_file():
        raise FileNotFoundError("DeepScientist template runner config is missing")
    target_config = home / "config"
    if not target_config.exists():
        shutil.copytree(source_config, target_config)
    config_path = target_config / "config.yaml"
    if config_path.is_file():
        config_payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if isinstance(config_payload, dict):
            config_payload["home"] = str(home)
            config_path.write_text(
                yaml.safe_dump(config_payload, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
    runners_path = target_config / "runners.yaml"
    payload = yaml.safe_load(runners_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("DeepScientist runners config must be an object")
    codex = payload.get("codex")
    if not isinstance(codex, dict):
        codex = {}
        payload["codex"] = codex
    codex.update(
        {
            "enabled": True,
            "binary": str(job.codex_binary),
            "config_dir": str(job.execution_codex_home.expanduser().resolve()),
            "model": job.model,
            "model_reasoning_effort": job.reasoning_effort,
            "approval_policy": "never",
            "sandbox_mode": deepscientist_sandbox_mode(),
            "mcp_tool_timeout_sec": 60,
            "profile": profile_name,
            "retry_on_failure": False,
            "retry_max_attempts": 1,
            "mcp_env_passthrough": [],
        }
    )
    runners_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    stage_skill_path = _install_deepscientist_stage_skill(job)
    return {
        "status": "ok",
        "path": str(runners_path),
        "sha256": _sha256(runners_path),
        "profile_path": str(profile_path),
        "profile_sha256": _sha256(profile_path),
        "stage_skill_path": str(stage_skill_path),
        "stage_skill_sha256": _sha256(stage_skill_path),
    }


def _deepscientist_stage_skill_path(job: TaskPriorAgentRound) -> Path:
    if job.deepscientist_src is None:
        raise ValueError("DeepScientist source is required for the EGAB stage skill")
    return (
        job.deepscientist_src.expanduser().resolve()
        / "skills"
        / DEEPSCIENTIST_STAGE_SKILL
        / "SKILL.md"
    )


def _install_deepscientist_stage_skill(job: TaskPriorAgentRound) -> Path:
    skill_path = _deepscientist_stage_skill_path(job)
    if skill_path.is_file():
        if skill_path.read_text(encoding="utf-8") != DEEPSCIENTIST_STAGE_SKILL_TEXT:
            raise ValueError("DeepScientist source skill conflicts with frozen EGAB stage")
        return skill_path
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    skill_path.write_text(
        DEEPSCIENTIST_STAGE_SKILL_TEXT, encoding="utf-8", newline="\n"
    )
    return skill_path


def configure_deepscientist_quest(
    job: TaskPriorAgentRound, quest_root: Path
) -> dict[str, str]:
    if job.framework != "deepscientist":
        raise ValueError("DeepScientist quest configuration requires that framework")
    import yaml

    root = quest_root.expanduser().resolve()
    quest_path = root / "quest.yaml"
    payload = yaml.safe_load(quest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("DeepScientist quest config must be an object")
    starting_hash = _contract(job).get("starting_code_sha256")
    if (
        not isinstance(starting_hash, str)
        or re.fullmatch(r"[0-9a-f]{64}", starting_hash) is None
    ):
        raise ValueError("run contract starting code hash is invalid")
    baseline_ref = f"controller-frozen-starting-code:{starting_hash}"
    startup = payload.get("startup_contract")
    startup = dict(startup) if isinstance(startup, dict) else {}
    existing_ref = startup.get("external_baseline_ref")
    if existing_ref is not None and existing_ref != baseline_ref:
        raise ValueError("DeepScientist external baseline changed within the cell")
    startup.update(
        {
            "workspace_mode": "autonomous",
            "decision_policy": "autonomous",
            "launch_mode": "custom",
            "custom_profile": "continue_existing_state",
            "need_research_paper": False,
            "external_baseline_ref": baseline_ref,
            "baseline_waiver_reason": (
                "The controller owns the frozen baseline and owner-only evaluator, so no "
                "DeepScientist baseline registry entry is created inside the agent workspace."
            ),
            "entry_state_summary": (
                "The controller verified the frozen starting code, task contract, metric "
                "contract, and owner-only evaluator before this cell."
            ),
        }
    )
    payload.update(
        {
            "active_anchor": DEEPSCIENTIST_STAGE_SKILL,
            "baseline_gate": "waived",
            "confirmed_baseline_ref": None,
            "requested_baseline_ref": baseline_ref,
            "startup_contract": startup,
        }
    )
    quest_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )

    state_path = root / ".ds" / "research_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
    else:
        state = {}
    if not isinstance(state, dict):
        state = {}
    state["current_workspace_root"] = str(job.workspace.expanduser().resolve())
    state["workspace_mode"] = "autonomous"
    state_path.write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "status": "ok",
        "stage_skill": DEEPSCIENTIST_STAGE_SKILL,
        "baseline_ref": baseline_ref,
        "quest_sha256": _sha256(quest_path),
    }


def _contract(job: TaskPriorAgentRound) -> dict[str, Any]:
    path = job.workspace / "run_contract.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("valid run_contract.json is required") from exc
    if not isinstance(payload, dict):
        raise ValueError("run contract must be an object")
    return payload


def _is_lite_profile(contract: dict[str, Any]) -> bool:
    return contract.get("prompt_profile") in LITE_PROMPT_PROFILES


def _is_lite_state_profile(contract: dict[str, Any]) -> bool:
    return contract.get("prompt_profile") == LITE_STATE_PROMPT_PROFILE


def _load_json_object(path: Path, *, description: str) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"valid {description} is required") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{description} must be an object")
    return payload


def _write_frozen_json(path: Path, payload: dict[str, Any], *, label: str) -> None:
    if path.is_file():
        existing = _load_json_object(path, description=label)
        if existing != payload:
            raise ValueError(f"frozen {label} changed")
        return
    atomic_write_json(path, payload)


def _prepare_lite_predictive_state(
    job: TaskPriorAgentRound, contract: dict[str, Any]
) -> dict[str, object] | None:
    """Sample once before launch and keep the source probability outside the workspace."""
    if not _is_lite_state_profile(contract):
        return None
    if type(job.startup_seed) is not int or job.startup_seed < 0:
        raise ValueError("sampled-state startup seed must be a non-negative integer")

    mount = job.workspace / "egab_prior"
    source_path = mount / "task_start_prior.json"
    state_path = mount / PREDICTIVE_STATE_CARD_NAME
    prior_enabled = job.arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}
    if not prior_enabled:
        if source_path.is_file() or state_path.is_file():
            raise ValueError("no-prior Lite arm unexpectedly mounts a predictive prior")
        return {
            "status": "not_applicable",
            "startup_seed_sha256": hashlib.sha256(
                str(job.startup_seed).encode("ascii")
            ).hexdigest(),
        }

    private = job.workspace.parent / CONTROLLER_PRIVATE_DIRECTORY
    private_source = private / "task_start_prior.json"
    private_state = private / PREDICTIVE_STATE_CARD_NAME
    private_audit = private / PREDICTIVE_STATE_AUDIT_NAME
    if source_path.is_file() and state_path.is_file():
        raise ValueError("sampled-state workspace exposes both probability and state cards")

    if source_path.is_file():
        predictive_prior = _load_json_object(
            source_path, description="Lite predictive prior card"
        )
        state_card, audit = sample_predictive_state(
            task_id=job.task_id,
            seed=job.startup_seed,
            predictive_prior=predictive_prior,
        )
        private.mkdir(parents=True, exist_ok=True)
        _write_frozen_json(
            private_source, predictive_prior, label="controller-private predictive prior"
        )
        _write_frozen_json(
            private_state, state_card, label="controller-private predictive state"
        )
        _write_frozen_json(
            private_audit, audit, label="controller-private predictive state audit"
        )
        atomic_write_json(state_path, state_card)
        source_path.unlink()
    elif state_path.is_file():
        state_card = _load_json_object(
            state_path, description="mounted predictive state card"
        )
        audit = _load_json_object(
            private_audit, description="controller-private predictive state audit"
        )
    else:
        raise ValueError("sampled-state Lite arm is missing its predictive prior card")

    errors = [
        *validate_predictive_state_card(state_card),
        *validate_predictive_state_audit(audit, state_card=state_card),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if source_path.exists():
        raise ValueError("controller-private probabilities remain agent-visible")
    return {
        "status": "prepared",
        "state_card_contract": PREDICTIVE_STATE_CARD_CONTRACT,
        "state_card_sha256": _sha256(state_path),
        "private_prior_sha256": _sha256(private_source),
        "private_audit_sha256": _sha256(private_audit),
        "startup_seed_sha256": hashlib.sha256(
            str(job.startup_seed).encode("ascii")
        ).hexdigest(),
        "probabilities_agent_visible": False,
    }


def _relative_paths(value: object) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError("allowed_edit_surface must be a non-empty list")
    normalized: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError("allowed edit path must be a string")
        path = Path(item)
        if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
            raise ValueError(f"unsafe allowed edit path: {item}")
        normalized.append(path.as_posix())
    return normalized


def _validate_job(job: TaskPriorAgentRound) -> dict[str, Any]:
    if job.framework not in ALLOWED_FRAMEWORKS:
        raise ValueError(f"unsupported framework: {job.framework}")
    if job.arm not in ALLOWED_ARMS:
        raise ValueError(f"unsupported arm: {job.arm}")
    if job.round_index < 1:
        raise ValueError("round index must be positive")
    contract = _contract(job)
    if contract.get("task_id") != job.task_id:
        raise ValueError("run contract task mismatch")
    is_lite = _is_lite_profile(contract)
    if is_lite:
        forbidden = {
            "arm",
            "condition",
            "evidence_available",
            "prior_available",
            "prior_timing",
        } & set(contract)
        if forbidden:
            raise ValueError(
                "EGAB-Lite run contract exposes treatment metadata: "
                + ", ".join(sorted(forbidden))
            )
        execution_policy = {
            "exploratory_command_budget": 1,
            "repair_command_budget": 1,
            "repair_trigger": "first_exploratory_command_failure_only",
            "repair_scope": "correct_failed_command_only",
            "scientific_hypothesis_change_during_repair": False,
            "successful_method_binding_required": True,
        }
        present_policy_fields = set(execution_policy) & set(contract)
        if present_policy_fields and any(
            contract.get(field) != expected
            for field, expected in execution_policy.items()
        ):
            raise ValueError("EGAB-Lite execution repair policy is incomplete or invalid")
        required_validation_kind = contract.get("required_validation_kind")
        if (
            required_validation_kind is not None
            and required_validation_kind not in VALIDATION_KINDS
        ):
            raise ValueError("EGAB-Lite required validation kind is invalid")
        if (
            contract.get("evaluation_regime") == "future_support_extrapolation"
            and required_validation_kind != "support_edge"
        ):
            raise ValueError("future-support extrapolation requires support-edge validation")
    elif contract.get("prompt_profile") == "egab_living_prior_v2":
        forbidden = {"arm", "online_prior_update", "prior_timing"} & set(contract)
        if forbidden:
            raise ValueError(
                "living-prior V2 run contract exposes treatment metadata: "
                + ", ".join(sorted(forbidden))
            )
    elif contract.get("arm") != job.arm:
        raise ValueError("run contract arm mismatch")
    if contract.get("round") != job.round_index:
        raise ValueError("run contract round mismatch")
    _relative_paths(contract.get("allowed_edit_surface"))
    return contract


def _embedded_round_context(
    job: TaskPriorAgentRound, contract: dict[str, Any]
) -> str:
    living_v2 = contract.get("prompt_profile") == "egab_living_prior_v2"
    is_lite = _is_lite_profile(contract)
    relative_paths = ["program.md", "feedback_history.json", "previous_metrics.json"]
    if is_lite:
        relative_paths[:0] = ["task_contract.json"]
    elif not living_v2:
        relative_paths[:0] = ["run_contract.json", "task_contract.json"]
    is_living = contract.get("prompt_profile") in {
        "egab_living_prior_v1",
        "egab_living_prior_v2",
    }
    if is_living and job.arm in {"STATIC_LITERATURE", "DYNAMIC_EGAB"}:
        relative_paths.append("egab_prior/RESEARCH_CONTEXT.md")
        if not living_v2:
            relative_paths.extend(
                [
                    "egab_prior/context_manifest.json",
                    "egab_prior/living_prior.json",
                ]
            )
    elif job.arm not in {"NATIVE", "NO_PRIOR"}:
        relative_paths.extend(
            [
                "egab_prior/evidence.json",
                "egab_prior/prior.md",
                "egab_prior/prior.json",
                "egab_prior/evidence_packet.json",
                "egab_prior/evidence_store.json",
                "egab_prior/task_start_prior.json",
                f"egab_prior/{PREDICTIVE_STATE_CARD_NAME}",
            ]
        )
        if not is_lite:
            relative_paths.append("egab_prior/arm_manifest.json")
    relative_paths.extend(_relative_paths(contract["allowed_edit_surface"]))
    context: dict[str, str] = {}
    total_bytes = 0
    for relative in dict.fromkeys(relative_paths):
        path = job.workspace / relative
        if not path.is_file():
            continue
        content = path.read_bytes()
        total_bytes += len(content)
        if total_bytes > MAX_EMBEDDED_CONTEXT_BYTES:
            raise ValueError("agent-visible round context exceeds prompt size limit")
        try:
            context[relative] = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"agent-visible context must be UTF-8: {relative}") from exc
    return json.dumps(context, ensure_ascii=False, sort_keys=True)


def render_prompt(job: TaskPriorAgentRound) -> str:
    contract = _validate_job(job)
    edit_surface = ", ".join(
        f"`{path}`" for path in _relative_paths(contract["allowed_edit_surface"])
    )
    is_lite = _is_lite_profile(contract)
    is_confirmatory = contract.get("protocol_phase") == "confirmatory"
    required_validation_kind = str(
        contract.get("required_validation_kind") or "cross_validation"
    )
    repair_authorized = bool(
        is_lite
        and contract.get("exploratory_command_budget") == 1
        and contract.get("repair_command_budget") == 1
        and contract.get("repair_trigger")
        == "first_exploratory_command_failure_only"
        and contract.get("repair_scope") == "correct_failed_command_only"
        and contract.get("scientific_hypothesis_change_during_repair") is False
        and contract.get("successful_method_binding_required") is True
    )
    is_lite_state = _is_lite_state_profile(contract)
    is_living = contract.get("prompt_profile") in {
        "egab_living_prior_v1",
        "egab_living_prior_v2",
    }
    living_v2 = contract.get("prompt_profile") == "egab_living_prior_v2"
    if job.arm in {"NATIVE", "NO_PRIOR"}:
        arm_instruction = (
            "The EGAB prior mount is intentionally absent. Do not search for, reconstruct, or "
            "infer a missing prior from sibling runs."
        )
    elif is_living and job.arm in {"STATIC_LITERATURE", "DYNAMIC_EGAB"}:
        if contract.get("prompt_profile") == "egab_living_prior_v2":
            state_description = (
                "Treat the mounted files as the complete current round knowledge state; use "
                "only the provenance and task evidence recorded inside them, without inferring "
                "a treatment label or update schedule."
            )
            prior_read_instruction = (
                "The inlined `egab_prior/RESEARCH_CONTEXT.md` is the complete human-readable "
                "knowledge state and is already read. Do not spend a tool call rereading it or "
                "the machine-readable provenance bundle; the controller validates those bindings. "
            )
        else:
            state_description = (
                "This arm receives the task-start literature unchanged except for the round clock."
                if job.arm == "STATIC_LITERATURE"
                else (
                    "This arm receives the posterior produced from prior public task results and "
                    "any source-bound literature refresh completed before this round."
                )
            )
            prior_read_instruction = (
                "Read `egab_prior/RESEARCH_CONTEXT.md` and its bound `living_prior.json` before "
                "open hypothesis generation. "
            )
        arm_instruction = (
            prior_read_instruction
            + "The entries are transferable modifications, not a "
            "candidate list, route menu, or controller ranking. You may adopt, adapt, reject, "
            "or introduce an unlisted operator. "
            + state_description
        )
    elif is_lite and job.arm == "EVIDENCE_ONLY":
        arm_instruction = (
            "The inlined `egab_prior/evidence_packet.json` and "
            "`egab_prior/evidence_store.json` are already read. Read their referenced source "
            "files inside the same combined public-data analysis command, before selecting the "
            "method. Every source path recorded in those JSON files is relative to "
            "`egab_prior/`; for example, `evidence_store/sources/S001/parsed.md` must be "
            "opened as `egab_prior/evidence_store/sources/S001/parsed.md`. Do not strip that "
            "mount prefix. No compiled "
            "scientific-property prior is available in this arm. Generate and test a method "
            "freely from the complete open hypothesis space."
        )
    elif job.arm == "EVIDENCE_ONLY":
        arm_instruction = (
            "Read `egab_prior/evidence.json` and source files as needed. No compiled advisory "
            "artifact is available in this arm; work directly from the mounted evidence."
        )
    elif is_lite_state and job.arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
        arm_instruction = (
            "Read the byte-matched raw evidence in `egab_prior/evidence_packet.json` and the "
            f"frozen task-start advisory state in `egab_prior/{PREDICTIVE_STATE_CARD_NAME}` "
            "before the first substantive decision. The controller sampled this state once "
            "from an external reference-class prior. It is uncertain prior-predictive advice, "
            "not an established task fact, candidate, route, or constraint. Generate directly "
            "from the complete open action space; use, modify, test, or reject the advice based "
            "on its observable prediction. The probability, random draw, seed, and condition "
            "identity are controller-private. Do not reconstruct, resample, or update them."
        )
    elif is_lite and job.arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
        arm_instruction = (
            "The inlined raw evidence in `egab_prior/evidence_packet.json` and frozen "
            "task-start scientific-property card in `egab_prior/task_start_prior.json` are "
            "already read. Read any referenced source files inside the same combined public-data "
            "analysis command, before selecting the method. Every source path recorded in the "
            "inlined JSON is relative to `egab_prior/`; retain that mount prefix when opening "
            "the source. The card "
            "assigns probability to a latent scientific property of this task; it does not name "
            "or rank equations, algorithms, routes, operators, or candidates. Condition your "
            "own open-space scientific reasoning on it, but reject it when the public training "
            "data support a better explanation. EGAB does not update the probability online."
        )
    elif job.arm in {"UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"}:
        arm_instruction = (
            "Read the frozen pre-run prior in `egab_prior/prior.json` and `prior.md` before "
            "the first substantive decision. Treat route probabilities as initial task beliefs, "
            "not endpoint evidence or mandatory actions. EGAB will not update these probabilities; "
            "subsequent adaptation belongs to the research agent."
        )
    else:
        arm_instruction = (
            "Read `egab_prior/evidence.json`, then `egab_prior/prior.md` and `prior.json`. "
            "The compiled prior is advisory: test it against same-run public feedback and deviate "
            "when the task evidence supports a better route."
        )
    if is_living and job.arm in {"STATIC_LITERATURE", "DYNAMIC_EGAB"}:
        trace_contract = (
            "egab.living_prior_agent_trace.v2"
            if living_v2
            else "egab.living_prior_agent_trace.v1"
        )
        query_fields = (
            ", literature_query, and literature_query_purpose"
            if living_v2
            else ""
        )
        query_instruction = (
            " For the two query fields, either write two non-empty strings when previous "
            "public feedback leaves a specific unresolved mechanism that warrants new "
            "literature, or set both to null."
            if living_v2
            else ""
        )
        trace_instruction = (
            "Write the complete `living_prior_agent_trace.json` in the first submission "
            "`apply_patch` together with the final editable method and `round_ledger.md`. In "
            "that first patch, set `hypothesis_sha256` to the temporary 64-zero hexadecimal "
            "placeholder. After the patch lands, compute the SHA-256 from the final editable "
            "method's raw file bytes in the required read-only binding command, then use the "
            "second `apply_patch` to update only `hypothesis_sha256`. Do not change the method, "
            "ledger, or any other trace field during hash binding. Use contract "
            f"`{trace_contract}` and include exactly: contract_version, task_id, "
            "round, hypothesis_id, hypothesis_sha256, knowledge_use, primary_operator_id, "
            "operator_definition, source_card_ids, mechanism_trace, predicted_normalized_gain, "
            f"falsification_condition{query_fields}. `mechanism_trace` and `falsification_condition` must "
            "each be one non-empty string, `source_card_ids` must be a string list, and "
            "`predicted_normalized_gain` must be one finite number in [-1, 1]. `knowledge_use` "
            "is adopt or adapt for a listed "
            "operator, and reject for a new unlisted operator. For a listed operator, set "
            "operator_definition to null and cite only source cards attached to it. For a new "
            "operator, cite no source cards and set operator_definition to an object containing "
            "exactly `operator_id`, `baseline`, `modification`, `mechanism`, "
            "`applicability_conditions`, and `failure_modes`. `mechanism` must itself contain "
            "exactly `summary` and a non-empty `causal_chain` string list; the two condition "
            "fields are string lists. The definition's operator_id must equal "
            "primary_operator_id. This is post-generation attribution, not a restriction on the "
            "hypothesis space. Compute the final `hypothesis_sha256` from raw file bytes, for example "
            "`hashlib.sha256(Path(\"solution.py\").read_bytes()).hexdigest()`; do not hash text "
            f"that Python may newline-normalize.{query_instruction}"
        )
        audit_artifacts = "`round_ledger.md` and `living_prior_agent_trace.json`"
    elif living_v2:
        trace_instruction = ""
        audit_artifacts = "`round_ledger.md`"
    else:
        trace_identity_instruction = (
            f"Set arm exactly to `{LITE_BLINDED_ARM}` and artifact_bundle_sha256 "
            f"exactly to `{contract.get('artifact_bundle_sha256')}`; these opaque audit "
            "values reveal no experimental condition. "
            if is_lite
            else "Copy arm and bundle hash from `run_contract.json`. "
        )
        if is_lite and job.arm in {"NATIVE", "NO_PRIOR"}:
            trace_semantics_instruction = (
                "This condition contains neither raw EGAB evidence nor a compiled prior. "
                "Therefore set prior_read to false, initial_route_id to null, and decision "
                "to independent_route. Give a short non-empty deviation_reason stating "
                "that no compiled property prior was available. The generated hypothesis "
                "ID belongs only in scientific_hypothesis.json; it is not an initial route "
                "supplied by the controller. "
            )
        elif is_lite and job.arm == "EVIDENCE_ONLY":
            trace_semantics_instruction = (
                "This condition contains raw evidence but no compiled prior. Therefore set "
                "prior_read to false, initial_route_id to null, and decision to "
                "independent_route. List only raw-evidence identifiers actually used and give "
                "a short non-empty deviation_reason stating that no compiled property prior "
                "was available. "
            )
        elif is_lite and job.arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
            trace_semantics_instruction = (
                "This condition contains a compiled scientific-property card. Therefore set "
                "prior_read to true and initial_route_id to null: the card is not a route or "
                "candidate. Use decision only as a post-generation account of whether that "
                "property was adopted, modified, merged, deviated from, or rejected in favor "
                "of an independent method. For deviated or independent_route, give a short "
                "non-empty deviation_reason; otherwise set deviation_reason to null. "
            )
        else:
            trace_semantics_instruction = ""
        trace_instruction = (
            "Also write `prior_use_trace.json` with JSON field `contract_version` exactly equal "
            "to `egab.prior_use_trace.v2` (do not use a `contract` field), plus task_id, arm, "
            "round, artifact_bundle_sha256, prior_read, initial_route_id, decision, "
            "evidence_ids_used, deviation_reason, and route_switch_after_feedback. Copy the task "
            "and round from this controller instruction. Set decision to exactly one of: "
            "adopted, modified, merged, deviated, or independent_route. "
            + trace_identity_instruction
            + trace_semantics_instruction
            + "Do not add "
            "`hypothesis_sha256` or any other field. This trace "
            + (
                "is a required Lite audit artifact; missing, malformed, or extra fields invalidate "
                "the agent round."
                if is_lite
                else "is for mechanism analysis; a missing or malformed trace does not invalidate "
                "the endpoint."
            )
        )
        audit_artifacts = (
            "`round_ledger.md`, `scientific_hypothesis.json`, and `prior_use_trace.json`"
            if is_lite
            else "`round_ledger.md` and `prior_use_trace.json`"
        )
    living_v2_trace_binding = living_v2 and job.arm in {
        "STATIC_LITERATURE",
        "DYNAMIC_EGAB",
    }
    if living_v2:
        context_instruction = (
            "The controller-provided JSON block below is an exact, bounded round-start copy of "
            "the decision-relevant task instructions, same-cell feedback, current method, and "
            "human-readable research context when present. Treat those text files as already "
            "read; local files, including the machine-readable provenance bundle, remain "
            "authoritative for audit. Agent-visible binary task inputs named by `program.md` "
            "remain available for bounded local inspection and analysis; reading them is allowed."
        )
        if living_v2_trace_binding:
            submission_instruction = (
                "Use the single bounded analysis command to select one hypothesis. Then make the "
                "first submission `apply_patch` to write the final editable method and all "
                f"required audit artifacts ({audit_artifacts}); use the approved placeholder "
                "hash in the otherwise complete trace. Next run exactly one read-only binding "
                "`bash_exec` command to compute the method's raw-byte SHA-256 and check method syntax "
                "and JSON parsing without writing files. Finally make a second `apply_patch` that "
                "changes only `hypothesis_sha256` in the trace. The ledger must state the "
                "hypothesis, exact change, expected metric effect, and validation performed. "
                "Stop immediately after the hash-binding patch; the controller performs final "
                "validation and evaluation."
            )
        else:
            submission_instruction = (
                "Use the single bounded analysis command to select one hypothesis. Then write the "
                f"final editable method and all required audit artifacts ({audit_artifacts}) in "
                "one submission patch. The ledger must state the hypothesis, exact change, "
                "expected metric effect, and validation performed. Stop after that patch; the "
                "controller performs validation and evaluation."
            )
    else:
        context_instruction = (
            "The controller-provided JSON block below is an exact round-start copy of the "
            "agent-visible contracts, task instructions, same-cell feedback, and editable files. "
            "Treat the text files in that block as already read; the local copies remain "
            "authoritative for audit. Agent-visible binary task inputs named by `program.md` "
            "remain available for bounded local inspection and analysis; reading them is allowed."
        )
        if is_lite:
            submission_instruction = (
                (
                    "Run the bounded exploratory public-data sequence authorized below to select one "
                    if repair_authorized
                    else "Run exactly one bounded exploratory public-data command to select one "
                )
                +
                "hypothesis. Open each public input through the exact workspace-relative path "
                "already named in the inlined `program.md`; do not rediscover task inputs with "
                "globs or infer an alternate location. After that command completes, make exactly one "
                "submission `apply_patch` that writes the final editable method and all "
                f"required audit artifacts ({audit_artifacts}). The submitted method must be "
                "self-contained and executable, including every import used by the tested "
                "construction. Stop after that patch; the controller performs validation and "
                "owner evaluation. Do not run a post-submission command."
            )
        else:
            submission_instruction = (
                "Validate syntax without importing the task module, then write `round_ledger.md` with "
                "the hypothesis, exact change, expected metric effect, and validation performed."
            )
    analysis_tool = "`bash_exec`" if job.framework == "deepscientist" else "local shell"
    public_analysis_sequence = (
        (
            f"Before submission, run one exploratory public-data {analysis_tool} command. If it "
            "fails, use exactly one repair command to correct that failure; do not change the "
            "scientific objective or continue searching. At least one command must succeed and "
            "must call `_egab_public_analysis.emit_method_candidate(method_source, "
            "candidate_metric, reference_metric, prior_test_outcome, "
            f"validation_kind=\"{required_validation_kind}\")`. Change validation_kind only when using "
            "another allowed validation design. For a condition without a mounted prior, use "
            "prior_test_outcome=\"not_available\"; otherwise use supports, rejects, or "
            "inconclusive. The submitted method must match that emitted source "
            "byte for byte; do not reformat, simplify, reassociate, or otherwise rewrite it. "
            "If the repair also fails, submit audit artifacts if possible but the "
            "controller will count the round as invalid under intention-to-treat. "
        )
        if repair_authorized
        else (
            f"Before submission, run exactly one exploratory public-data {analysis_tool} command. "
            "It may inspect public inputs, fit parameters, and estimate held-out behavior. A failed "
            "exploratory command consumes this fixed call and must not be retried. In that case, "
            "submit one conservative executable method, explicitly record that validation was "
            "unavailable, and do not claim a metric or property-test result. The controller retains "
            "a valid final submission under intention-to-treat rather than selecting only successful "
            "analysis draws. When the command succeeds, it must call "
            "`_egab_public_analysis.emit_method_candidate(method_source, candidate_metric, "
            f"reference_metric, prior_test_outcome, validation_kind=\"{required_validation_kind}\")` "
            "with the exact source selected for submission. In the submission patch, write "
            "that emitted `method_source` to the editable method byte for byte; do not reformat, "
            "simplify, reassociate, or otherwise rewrite it. Change validation_kind only for "
            "another allowed validation design. Use prior_test_outcome=\"not_available\" when "
            "there is no mounted prior; otherwise use supports, rejects, or inconclusive. "
            if is_lite
            else (
            f"Before submission, run at most one combined public-data {analysis_tool} command; it "
            "must include all bounded data analysis. "
            )
        )
    )
    post_submission_sequence = (
        "Your next action after the exploratory command must be one submission `apply_patch` "
        "that writes a complete executable method and the required audit artifacts. Stop after "
        "that patch; do not run a post-submission command. The controller owns final validation "
        "and endpoint evaluation. "
        if is_lite
        else (
            "Your next action must be the first submission `apply_patch`, which writes the "
            "final method, ledger, and complete trace with the approved placeholder hash. "
            "Then run exactly one read-only binding `bash_exec` command that only computes the "
            "final method raw-byte SHA-256 and validates syntax and JSON. Your next and final "
            "action must be a second `apply_patch` that updates only `hypothesis_sha256`; do "
            "not alter the method or any other artifact. "
            if living_v2_trace_binding
            else "Your next action must be one submission `apply_patch` that writes the final method and required audit artifacts. "
        )
    )
    if job.framework == "deepscientist":
        submission_target_seconds = max(30, (2 * job.timeout_seconds) // 3)
        tool_instruction = (
            "Explicit controller tool contract: use only the exact nested DeepScientist tool "
            "`tools.mcp__bash_exec__bash_exec(...)` for bounded local reads and analyses and "
            "`apply_patch` for permitted writes. Every command call must use `mode=\"await\"`, "
            "`include_log=true`, and forward the direct return value with `text(result)`. Do "
            "not infer that the nested tool is unavailable from a shortened skill or tool "
            "catalog: the controller has verified it and you must call the exact name directly. "
            "If that direct call fails, do not submit unvalidated constants or fabricate an "
            "analysis. Do not use `mode=\"detach\"` or `mode=\"read\"`. Do not inspect "
            "`ALL_TOOLS` or call "
            "artifact, memory, shell_command, connector, web, SSH, or remote "
            "tools. The controller context is already inlined; do not reread it or any companion "
            "skill. If a platform-level skill rule requires reading the current active stage, its "
            "only valid path is "
            "`.ds/codex-home/skills/deepscientist-egab-living-prior-round/SKILL.md`. You may "
            "make at most one read-only stage-bootstrap `bash_exec` command that only prints that "
            "exact file; do not guess, probe, or try an unprefixed path. This framework bootstrap "
            "does not count as public-data analysis. "
            + public_analysis_sequence
            + "Parse JSON and NPZ inputs within the same "
            "Python process; do not reference PowerShell variables inside Python source. A "
            "controller-installed, task-agnostic helper named `_egab_public_analysis.py` is "
            "available in the workspace. Import its `load_json`, `load_npz`, `array_summary`, "
            "`array_span`, and `runtime_report` functions rather than "
            "hand-writing input loaders. "
            "Call `runtime_report()` or `runtime_report(details_dict)`; do not invent other "
            "helper arguments. The method-emission signature above is complete: hypothesis IDs, "
            "metric names, directions, parameter provenance, and mounted property IDs are read "
            "by the controller from the final audit artifacts, so do not repeat them in the call. "
            "The runtime uses NumPy 2: call function-form APIs such as `np.ptp(x)` or "
            "`array_span(x)`; never use removed array methods such as `x.ptp()`. Do not read, "
            "modify, or reproduce the helper itself. When "
            "calling the nested tool through `exec`, never access or iterate `result.content`. "
            "On Windows the command surface is PowerShell; use PowerShell-safe command syntax. "
            "Do not send intermediate commentary after the analysis command or between a "
            "failed command and its authorized repair; do not continue searching. "
            + post_submission_sequence
            + (
            "Submit after one hypothesis even if additional hypotheses remain possible. The process deadline is "
            f"{job.timeout_seconds} seconds; begin writing the submission by "
            f"{submission_target_seconds} seconds. This compute boundary does not restrict the "
            "hypothesis space."
            )
        )
    else:
        submission_target_seconds = max(30, (2 * job.timeout_seconds) // 3)
        tool_instruction = (
            "Direct AutoResearch tool contract: use only the available local shell tool for "
            "bounded local reads and analysis and `apply_patch` for permitted writes. Do not use "
            "network, web, SSH, remote, artifact, or memory tools. "
            + public_analysis_sequence
            + "All controller-provided text files in the inlined context count as already read; "
            "do not issue a standalone shell command to reread them. Your first shell command "
            "must be the one combined source-read and public-data analysis command. "
            "Every `documents[].path` in `egab_prior/evidence_store.json` is relative to the "
            "`egab_prior` directory; open it as `Path(\"egab_prior\") / doc[\"path\"]`, not "
            "directly from the workspace root. "
            + "Run the analysis in one Python process and import the controller-installed "
            "`_egab_public_analysis.py` helper. Use the exact `load_json`, `load_npz`, "
            "`array_summary`, `array_span`, `runtime_report`, and "
            "`emit_method_candidate` APIs. Their complete relevant signatures are "
            "`load_json(path)`, `load_npz(path)`, `array_summary(values)`, "
            "`array_span(values, axis=None)`, `runtime_report()` or "
            "`runtime_report(details_dict)`, and the `emit_method_candidate(...)` signature "
            "given above. `array_span` returns a range, not a `(min, max)` pair; do not invent "
            "helper names or arguments. A source manifest's `bytes` field is the UTF-8 byte "
            "length; if checked, compare it with `len(text.encode(\"utf-8\"))`, never "
            "`len(text)`. Do not read, modify, or reproduce the "
            "helper. The method-emission signature above is complete; "
            "the controller derives hypothesis and property metadata from the final artifacts. "
            "Do not use Python `exec`, `eval`, dynamic code, or generated-source execution in the "
            "analysis command; validate the selected construction directly from fitted design and "
            "prediction arrays. Use function-form NumPy APIs such as `np.ptp(x)`. "
            "On Windows use PowerShell-safe command syntax. "
            + post_submission_sequence
            + "Submit after one hypothesis even if additional hypotheses remain possible. The "
            f"process deadline is {job.timeout_seconds} seconds; begin writing the submission by "
            f"{submission_target_seconds} seconds. This compute boundary does not restrict the "
            "hypothesis space."
        )
    if required_validation_kind == "support_edge":
        validation_instruction = (
            "In the successful public-data analysis, stably order visible rows by the "
            "ordering_input named in the round contract, fit on the earliest 80 percent, "
            "and validate on the latest 20 percent. This support-edge estimate is the "
            "candidate selection metric; random folds may be secondary but cannot replace it. "
            "Record `support_edge` as validation_kind. Training-set fit is not validation. "
        )
    else:
        validation_instruction = (
            "In the successful public-data analysis, use a held-out, cross-validation, "
            "leave-one-out, bootstrap out-of-bag, or information-criterion estimate; "
            "training-set fit is not validation. For validation_kind, use exactly one "
            "machine value: `heldout`, `cross_validation`, `leave_one_out`, "
            "`bootstrap_oob`, or `information_criterion`; encode details such as the number "
            "of folds in the ledger, not in validation_kind. "
        )
    lite_hypothesis_instruction = (
        "Write `scientific_hypothesis.json` with contract_version "
        "`egab.scientific_hypothesis.v2` and exactly these fields: contract_version, task_id, "
        "round, hypothesis_id, statement, mechanism, operationalization, predicted_direction, "
        "metric_key, falsification_threshold, normalization_scale, reference_kind, "
        "allowed_edit_surface, and isolation_reason. `operationalization` must contain exactly "
        "estimator_family, source_attribution_operator, direction_mapping, and a non-empty "
        "implementation_invariants string list. Record the one hypothesis actually tested; "
        "copy task_id, round, and allowed_edit_surface from the round contract. "
        "Set falsification_threshold to a finite positive JSON number in metric units and "
        "normalization_scale to a finite positive JSON number; put explanatory prose in "
        "operationalization or the ledger, never in those numeric fields. "
        "Set predicted_direction to exactly `increase` or `decrease`; put the expected "
        "comparison in statement or operationalization rather than in that enum field. "
        + validation_instruction
        + "Estimate every submitted numeric constant from public data unless the hypothesis "
        "declares why no fitting is needed. Record the validation kind, candidate metric, "
        "matched reference metric, and parameter source in the ledger. "
        "For a mounted prior factor card, copy its property_id (direct-probability card) or "
        "factor_id (sampled-state card) and classify its test as supports, rejects, or "
        "inconclusive by applying "
        "the card's observable conditions to the public validation, and record that result in "
        "the ledger. A generic flexible model "
        "beating a weak starter does not test the named property. To claim supports or rejects, "
        "the one exploratory command must include either a direct diagnostic of the property or "
        "a same-family matched ablation that removes only its proposed mechanism; use that "
        "matched control as reference_metric and name it in reference_kind. If neither test is "
        "valid, record the result as inconclusive. Generate this falsification reference yourself; "
        "it is not a controller candidate. After the single comparison, submit whichever of the "
        "tested construction and its matched reference has the better public validation metric in "
        "the declared direction, then stop. Do not keep a worse prior-inspired construction and do "
        "not search a third route. Pass the selected source and its metric as method_source and "
        "candidate_metric to emit_method_candidate, with the unselected construction's metric as "
        "reference_metric. The prior_test_outcome still records whether the named prior mechanism "
        "itself was supported, rejected, or inconclusive. Before selecting a method, extract every explicit task invariant "
        "from task_contract.json and preserve it in operationalization.implementation_invariants. "
        "In the exploratory command, turn every nontrivial invariant into an executable property "
        "test of the exact proposed construction before submission; do not infer invariance from "
        "a library name, API shape, or informal intuition. "
        "Also preserve invariances implied by the task semantics unless the public validation "
        "directly justifies and tests an exception. Do not confuse semantic roles or scientific "
        "coordinates with arbitrary input-array position. The controller validates and "
        "evaluates the final method after submission."
        if is_lite
        else ""
    )
    return "\n".join(
        [
            f"Execute exactly one bounded research round for task `{job.task_id}`.",
            f"Framework: {job.framework}. Round: {job.round_index}.",
            context_instruction,
            arm_instruction,
            "If `previous_metrics.json` exists, use it only as same-cell public feedback.",
            "Use one tool call at a time. You may load and analyze agent-visible task data as "
            "instructed by `program.md`; keep output to bounded summaries and do not print whole "
            "catalogs, datasets, or large source trees.",
            tool_instruction,
            "The allowed files named next are the scientific edit surface. The required "
            f"{audit_artifacts} audit artifacts are permitted writes "
            "in addition to that surface and do not count as scientific edits.",
            f"Edit only {edit_surface} for the task method. Keep the method simple, auditable, "
            "and within the stated task API.",
            "Do not run or inspect the evaluator, scorer, hidden data, remote server, SSH helpers, "
            "sibling arms, historical runs, or network search.",
            "Do not modify `program.md`, `run_contract.json`, task data, repository files outside "
            "the scientific edit surface and the required audit artifacts, or anything under "
            "`egab_prior`.",
            submission_instruction,
            lite_hypothesis_instruction,
            trace_instruction,
            "BEGIN_CONTROLLER_PROVIDED_AGENT_CONTEXT_JSON",
            _embedded_round_context(job, contract),
            "END_CONTROLLER_PROVIDED_AGENT_CONTEXT_JSON",
            (
                "Do not finish or send the final response until the editable method and every "
                f"required audit artifact ({audit_artifacts}) exist. Before returning, verify "
                "that each required JSON artifact parses and that its hypothesis_sha256, when "
                "required, equals the SHA-256 of the final editable method."
            ),
            "Stop immediately after the method and all required audit artifacts pass those checks.",
        ]
    )


def _sanitized_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("DS_JUMP_PASSWORD", None)
    environment.pop("DS_TARGET_PASSWORD", None)
    return environment


def build_command(job: TaskPriorAgentRound) -> tuple[list[str], dict[str, str]]:
    prompt = render_prompt(job)
    environment = _sanitized_environment()
    environment["CODEX_HOME"] = str(job.execution_codex_home.expanduser().resolve())
    if job.framework == "autoresearch":
        command = [
            str(job.codex_binary),
            "exec",
            "--ephemeral",
            "--ignore-rules",
            "--skip-git-repo-check",
            "--color",
            "never",
            "--json",
            "--model",
            job.model,
            "--sandbox",
            deepscientist_sandbox_mode(),
            "--cd",
            str(job.workspace.expanduser().resolve()),
            "-c",
            f'model_reasoning_effort="{job.reasoning_effort}"',
            prompt,
        ]
        return command, environment

    if None in {
        job.python,
        job.deepscientist_src,
        job.deepscientist_home,
        job.quest_id,
    }:
        raise ValueError("DeepScientist round paths are incomplete")
    assert job.python is not None
    assert job.deepscientist_src is not None
    assert job.deepscientist_home is not None
    assert job.quest_id is not None
    prompt_path = (
        job.workspace.expanduser().resolve() / DEEPSCIENTIST_PROMPT_NAME
    )
    prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
    environment["PYTHONUTF8"] = "1"
    environment["DS_DISABLE_ARTIFACT_INTERACT"] = "1"
    existing_pythonpath = environment.get("PYTHONPATH", "")
    source = str(job.deepscientist_src.expanduser().resolve())
    environment["PYTHONPATH"] = source + (
        os.pathsep + existing_pythonpath if existing_pythonpath else ""
    )
    command = [
        str(job.python),
        "-m",
        "deepscientist.cli",
        "--home",
        str(job.deepscientist_home.expanduser().resolve()),
        "--codex",
        str(job.codex_binary),
        "run",
        DEEPSCIENTIST_STAGE_SKILL,
        "--quest-id",
        job.quest_id,
        "--message-file",
        str(prompt_path),
        "--model",
        job.model,
        "--runner",
        "codex",
        "--prompt-version",
        "latest",
    ]
    return command, environment


def install_public_analysis_runtime(workspace: Path) -> dict[str, str]:
    source = Path(__file__).with_name("agent_public_analysis_runtime.py")
    content = source.read_bytes()
    target = workspace.expanduser().resolve() / PUBLIC_ANALYSIS_RUNTIME_NAME
    if target.is_file() and target.read_bytes() != content:
        raise ValueError("public-analysis runtime contract mismatch")
    if not target.exists():
        target.write_bytes(content)
    return {
        "contract_version": "egab.public_analysis_runtime_install.v1",
        "path": PUBLIC_ANALYSIS_RUNTIME_NAME,
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture_workspace_state(workspace: Path) -> dict[str, str]:
    root = workspace.expanduser().resolve()
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".ds" not in path.relative_to(root).parts
    }


def _prior_use_trace_status(job: TaskPriorAgentRound) -> str:
    path = job.workspace / "prior_use_trace.json"
    if not path.is_file():
        return "missing"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return "malformed"
    if not isinstance(payload, dict) or set(payload) != PRIOR_USE_TRACE_FIELDS:
        return "malformed"
    report = validate_prior_use_trace(payload, endpoint_status="complete")
    if report["trace_status"] != "valid":
        return str(report["trace_status"])
    contract = _contract(job)
    is_lite = _is_lite_profile(contract)
    required = {
        "task_id": job.task_id,
        "arm": LITE_BLINDED_ARM if is_lite else job.arm,
        "round": job.round_index,
        "artifact_bundle_sha256": contract.get("artifact_bundle_sha256"),
    }
    if any(payload.get(key) != value for key, value in required.items()):
        return "contract_mismatch"
    expected_prior_read = job.arm in {
        "SOFT_PRIOR",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
        "EGAB_PRIOR",
        "PERMUTED_PRIOR",
    }
    if payload.get("prior_read") is not expected_prior_read:
        return "malformed"
    if is_lite:
        if payload.get("initial_route_id") is not None:
            return "malformed"
        decision = payload.get("decision")
        deviation_reason = payload.get("deviation_reason")
        if job.arm in {"NATIVE", "NO_PRIOR", "EVIDENCE_ONLY"} and decision != "independent_route":
            return "malformed"
        if decision in {"deviated", "independent_route"} and (
            not isinstance(deviation_reason, str) or not deviation_reason.strip()
        ):
            return "malformed"
        if decision in {"adopted", "modified", "merged"} and deviation_reason is not None:
            return "malformed"
        if contract.get("protocol_phase") == "confirmatory" and job.arm in {
            "EVIDENCE_ONLY",
            "LITERATURE_PRIOR",
        }:
            evidence_ids = payload.get("evidence_ids_used")
            if not isinstance(evidence_ids, list) or not evidence_ids:
                return "evidence_not_used"
    if job.round_index == 1 and payload.get("route_switch_after_feedback") is not False:
        return "malformed"
    return "valid"


def _living_prior_trace_report(job: TaskPriorAgentRound) -> dict[str, object]:
    if not _requires_living_prior_trace(job):
        return {"status": "not_required", "errors": []}

    prior_path = job.workspace / "egab_prior" / "living_prior.json"
    trace_path = job.workspace / "living_prior_agent_trace.json"
    if not prior_path.is_file():
        return {"status": "missing", "errors": ["missing mounted living prior"]}
    if not trace_path.is_file():
        return {"status": "missing", "errors": ["missing living-prior agent trace"]}
    try:
        prior = json.loads(prior_path.read_text(encoding="utf-8"))
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "status": "malformed",
            "errors": [f"living-prior artifact is not parseable JSON: {exc}"],
        }

    errors = list(validate_living_prior_agent_trace(prior, trace))
    if not isinstance(prior, dict):
        errors.append("mounted living prior must be an object")
    else:
        if prior.get("task_id") != job.task_id:
            errors.append("mounted living prior task mismatch")
        if prior.get("round") != job.round_index - 1:
            errors.append("mounted living prior does not precede the agent round")

    try:
        edit_surface = _relative_paths(_contract(job).get("allowed_edit_surface"))
    except ValueError as exc:
        errors.append(str(exc))
        edit_surface = []
    if len(edit_surface) != 1:
        errors.append("living-prior trace requires exactly one editable method")
    else:
        method_path = job.workspace / edit_surface[0]
        if not method_path.is_file():
            errors.append("living-prior traced method is missing")
        elif not isinstance(trace, dict) or trace.get("hypothesis_sha256") != _sha256(
            method_path
        ):
            errors.append("living-prior hypothesis hash does not match the final method")
    return {"status": "valid" if not errors else "invalid", "errors": errors}


def _is_transient(relative: str) -> bool:
    path = Path(relative)
    return "__pycache__" in path.parts and path.suffix == ".pyc"


def _is_framework_runtime(job: TaskPriorAgentRound, relative: str) -> bool:
    if job.framework != "deepscientist":
        return False
    if relative in DEEPSCIENTIST_RUNTIME_FILES or relative == "artifacts/_index.jsonl":
        return True
    parts = Path(relative).parts
    return (
        len(parts) >= 3
        and parts[0] == "artifacts"
        and parts[1] in DEEPSCIENTIST_ARTIFACT_DIRS
    )


def _living_v2_treatment_leaks(
    job: TaskPriorAgentRound,
    contract: dict[str, Any],
    *,
    stdout: str,
    stderr: str,
) -> list[str]:
    if contract.get("prompt_profile") != "egab_living_prior_v2":
        return []
    surfaces: dict[str, str] = {
        "workspace": str(job.workspace.expanduser().resolve()),
        "deepscientist_home": (
            str(job.deepscientist_home.expanduser().resolve())
            if job.deepscientist_home is not None
            else ""
        ),
        "quest_id": job.quest_id or "",
        "stdout": stdout,
        "stderr": stderr,
    }
    for relative in (
        DEEPSCIENTIST_PROMPT_NAME,
        "deepscientist_session.jsonl",
        "autoresearch_stdout.jsonl",
    ):
        path = job.workspace / relative
        if path.is_file():
            surfaces[relative] = path.read_text(encoding="utf-8", errors="replace")
    return sorted(
        name
        for name, value in surfaces.items()
        if _LIVING_V2_TREATMENT_LABEL.search(value)
    )


def _lite_treatment_leaks(
    job: TaskPriorAgentRound,
    contract: dict[str, Any],
    *,
    stdout: str,
    stderr: str,
) -> list[str]:
    if (
        not _is_lite_profile(contract)
        or job.arm not in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}
    ):
        return []
    surfaces: dict[str, str] = {
        "workspace": str(job.workspace.expanduser().resolve()),
        "deepscientist_home": (
            str(job.deepscientist_home.expanduser().resolve())
            if job.deepscientist_home is not None
            else ""
        ),
        "quest_id": job.quest_id or "",
        "stdout": stdout,
        "stderr": stderr,
    }
    for relative in (
        DEEPSCIENTIST_PROMPT_NAME,
        "deepscientist_session.jsonl",
        "autoresearch_stdout.jsonl",
    ):
        path = job.workspace / relative
        if path.is_file():
            surfaces[relative] = path.read_text(encoding="utf-8", errors="replace")
    return sorted(
        name
        for name, value in surfaces.items()
        if _LITE_TREATMENT_LABEL.search(value)
    )


_EXECUTION_TOOL_INPUT = re.compile(
    r"tools\.(?:shell_command|mcp__bash_exec__bash_exec)\s*\("
)
_SUBMISSION_TOOL_INPUT = re.compile(r"tools\.apply_patch\s*\(")


def _is_execution_tool_call(value: dict[str, object]) -> bool:
    if value.get("type") != "custom_tool_call":
        return False
    name = value.get("name")
    if isinstance(name, str) and (
        name == "shell_command" or name.endswith("bash_exec")
    ):
        return True
    return bool(
        name == "exec"
        and isinstance(value.get("input"), str)
        and _EXECUTION_TOOL_INPUT.search(str(value["input"]))
    )


def _is_submission_tool_call(value: dict[str, object]) -> bool:
    if value.get("type") != "custom_tool_call":
        return False
    if value.get("name") == "apply_patch":
        return True
    return bool(
        value.get("name") == "exec"
        and isinstance(value.get("input"), str)
        and _SUBMISSION_TOOL_INPUT.search(str(value["input"]))
    )


def _deepscientist_tool_failures(session_log: str) -> list[str]:
    """Return failed scientific execution-call IDs from a Codex JSONL session."""
    execution_calls: set[str] = set()
    failed_calls: set[str] = set()

    def visit(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child)
            return
        if not isinstance(value, dict):
            return
        if _is_execution_tool_call(value) and isinstance(value.get("call_id"), str):
            execution_calls.add(str(value["call_id"]))
            return
        if value.get("type") == "custom_tool_call_output":
            if _tool_output_failed(value.get("output")):
                call_id = value.get("call_id")
                if isinstance(call_id, str):
                    failed_calls.add(call_id)
            return
        for child in value.values():
            visit(child)

    for line in session_log.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        visit(event)
    return sorted(execution_calls & failed_calls)


def _autoresearch_tool_failures(stdout: str) -> list[str]:
    """Return failed direct-Codex command IDs from AutoResearch JSONL."""
    failed: set[str] = set()

    def visit(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child)
            return
        if not isinstance(value, dict):
            return
        if value.get("type") == "command_execution":
            status = str(value.get("status") or "").strip().lower()
            exit_code = value.get("exit_code")
            output = value.get("aggregated_output", value.get("output"))
            if (
                status in {"failed", "declined", "rejected", "cancelled"}
                or (isinstance(exit_code, int) and exit_code != 0)
                or _tool_output_failed(output)
            ):
                identifier = value.get("id")
                failed.add(str(identifier) if isinstance(identifier, str) else "command")
            return
        for child in value.values():
            visit(child)

    for line in stdout.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return sorted(failed)


def _autoresearch_single_failed_exploration_before_submission(
    stdout: str, failed_calls: list[str]
) -> bool:
    """Recognize the development-only fallback sequence promised in the prompt."""
    completed: list[tuple[str, str]] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        identifier = item.get("id")
        if item_type in {"command_execution", "file_change"}:
            completed.append(
                (
                    str(item_type),
                    str(identifier) if isinstance(identifier, str) else str(item_type),
                )
            )

    commands = [entry for entry in completed if entry[0] == "command_execution"]
    submissions = [entry for entry in completed if entry[0] == "file_change"]
    if len(commands) != 1 or len(submissions) != 1:
        return False
    command = commands[0]
    return bool(
        command[1] in failed_calls
        and completed.index(command) < completed.index(submissions[0])
    )


def _deepscientist_execution_attempts(session_log: str) -> list[dict[str, object]]:
    """Return scientific execution attempts in call order, excluding stage bootstrap."""
    calls: list[dict[str, object]] = []
    by_id: dict[str, dict[str, object]] = {}

    def visit(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child)
            return
        if not isinstance(value, dict):
            return
        if _is_execution_tool_call(value) and isinstance(value.get("call_id"), str):
            call_id = str(value["call_id"])
            raw_input = str(value.get("input") or "")
            is_stage_bootstrap = bool(
                DEEPSCIENTIST_STAGE_SKILL in raw_input
                and PUBLIC_ANALYSIS_RUNTIME_NAME not in raw_input
                and "train_data" not in raw_input
            )
            if call_id not in by_id:
                attempt = {
                    "call_id": call_id,
                    "failed": None,
                    "stage_bootstrap": is_stage_bootstrap,
                }
                by_id[call_id] = attempt
                calls.append(attempt)
            return
        if value.get("type") == "custom_tool_call_output":
            call_id = value.get("call_id")
            if isinstance(call_id, str) and call_id in by_id:
                by_id[call_id]["failed"] = _tool_output_failed(value.get("output"))
            return
        for child in value.values():
            visit(child)

    for line in session_log.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return [attempt for attempt in calls if not attempt["stage_bootstrap"]]


def _autoresearch_execution_attempts(stdout: str) -> list[dict[str, object]]:
    """Return direct-Codex command attempts in first-seen order."""
    attempts: list[dict[str, object]] = []
    by_id: dict[str, dict[str, object]] = {}

    def visit(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child)
            return
        if not isinstance(value, dict):
            return
        if value.get("type") == "command_execution":
            identifier = value.get("id")
            call_id = str(identifier) if isinstance(identifier, str) else "command"
            attempt = by_id.get(call_id)
            if attempt is None:
                attempt = {"call_id": call_id, "failed": None}
                by_id[call_id] = attempt
                attempts.append(attempt)
            status = str(value.get("status") or "").strip().lower()
            exit_code = value.get("exit_code")
            output = value.get("aggregated_output", value.get("output"))
            if (
                status in {"failed", "declined", "rejected", "cancelled"}
                or (isinstance(exit_code, int) and exit_code != 0)
                or _tool_output_failed(output)
            ):
                attempt["failed"] = True
            elif status == "completed" or exit_code == 0:
                attempt["failed"] = False
            return
        for child in value.values():
            visit(child)

    for line in stdout.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return attempts


def _lite_execution_sequence_report(
    job: TaskPriorAgentRound,
    contract: dict[str, Any],
    *,
    stdout: str,
    session_log: str,
    method_binding: dict[str, Any],
) -> dict[str, object]:
    policy_fields = {
        "exploratory_command_budget",
        "repair_command_budget",
        "repair_trigger",
        "repair_scope",
        "scientific_hypothesis_change_during_repair",
        "successful_method_binding_required",
    }
    if not policy_fields.issubset(contract):
        return {
            "status": "not_enforced",
            "errors": [],
            "attempt_count": None,
            "repair_used": False,
            "tolerable_failure_ids": [],
        }

    attempts = (
        _deepscientist_execution_attempts(session_log)
        if job.framework == "deepscientist"
        else _autoresearch_execution_attempts(stdout)
    )
    errors: list[str] = []
    exploratory_budget = int(contract["exploratory_command_budget"])
    repair_budget = int(contract["repair_command_budget"])
    maximum = exploratory_budget + repair_budget
    if len(attempts) < exploratory_budget:
        errors.append("missing exploratory command")
    if len(attempts) > maximum:
        errors.append("execution command budget exceeded")

    repair_used = len(attempts) > exploratory_budget
    tolerable_failure_ids: list[str] = []
    if attempts:
        first_failed = attempts[0]["failed"]
        if first_failed is None:
            errors.append("exploratory command completion is missing")
        elif first_failed is False and repair_used:
            errors.append("repair command used after successful exploration")
        elif first_failed is True:
            if repair_budget == 0:
                errors.append("failed exploration has no repair budget")
            elif not repair_used:
                errors.append("failed exploration was not repaired")
            elif len(attempts) >= 2:
                if attempts[1]["failed"] is not False:
                    errors.append("repair command did not complete successfully")
                else:
                    tolerable_failure_ids.append(str(attempts[0]["call_id"]))
    if contract["successful_method_binding_required"] is True and method_binding.get(
        "status"
    ) != "valid":
        errors.append("successful method binding is required")

    return {
        "status": "valid" if not errors else "invalid",
        "errors": errors,
        "attempt_count": len(attempts),
        "attempts": attempts,
        "exploratory_command_budget": exploratory_budget,
        "repair_command_budget": repair_budget,
        "repair_used": repair_used,
        "tolerable_failure_ids": tolerable_failure_ids,
    }


def _text_fragments(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for child in value for text in _text_fragments(child)]
    if isinstance(value, dict):
        return [text for child in value.values() for text in _text_fragments(child)]
    return []


def _structured_tool_result(value: object) -> dict[str, object] | None:
    if isinstance(value, dict) and (
        isinstance(value.get("structuredContent"), dict)
        or "isError" in value
    ):
        return value
    for fragment in reversed(_text_fragments(value)):
        try:
            decoded = json.loads(fragment)
        except json.JSONDecodeError:
            continue
        if isinstance(decoded, dict) and (
            isinstance(decoded.get("structuredContent"), dict)
            or "isError" in decoded
        ):
            return decoded
    return None


def _tool_output_failed(output: object) -> bool:
    raw_output = "\n".join(_text_fragments(output))
    exit_codes = [
        int(code)
        for code in re.findall(r"(?m)^Exit code:\s*(-?\d+)\s*$", raw_output)
    ]
    lowered = raw_output.lower()
    if (
        "script failed" in lowered
        or "script error:" in lowered
        or "error executing tool bash_exec" in lowered
        or any(code != 0 for code in exit_codes)
    ):
        return True
    result = _structured_tool_result(output)
    if result is None:
        return False
    structured = result.get("structuredContent")
    details = structured if isinstance(structured, dict) else {}
    status = str(details.get("status") or "").strip().lower()
    exit_code = details.get("exit_code")
    return bool(
        result.get("isError") is True
        or status
        in {
            "failed",
            "terminated",
            "terminating",
            "timed_out",
            "timeout",
            "cancelled",
            "running",
        }
        or (isinstance(exit_code, int) and exit_code != 0)
    )


def _execution_output_text(output: object) -> str:
    result = _structured_tool_result(output)
    if result is not None:
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            log = structured.get("log")
            if isinstance(log, str):
                return log
            tail = structured.get("tail")
            if isinstance(tail, list):
                lines = [
                    str(item["line"])
                    for item in tail
                    if isinstance(item, dict) and isinstance(item.get("line"), str)
                ]
                if lines:
                    return "\n".join(lines)
    return "\n".join(_text_fragments(output))


def _successful_execution_outputs(log_text: str) -> list[str]:
    """Extract outputs only from execution calls that completed successfully."""
    execution_calls: set[str] = set()
    custom_outputs: dict[str, object] = {}
    native_outputs: list[str] = []

    def visit(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child)
            return
        if not isinstance(value, dict):
            return
        if _is_execution_tool_call(value) and isinstance(value.get("call_id"), str):
            execution_calls.add(str(value["call_id"]))
        elif value.get("type") == "custom_tool_call_output":
            call_id = value.get("call_id")
            if isinstance(call_id, str):
                custom_outputs[call_id] = value.get("output")
        elif value.get("type") == "command_execution":
            output = value.get("aggregated_output", value.get("output"))
            exit_code = value.get("exit_code")
            status = value.get("status")
            if (
                isinstance(output, str)
                and (exit_code is None or exit_code == 0)
                and status in {None, "completed"}
                and not _tool_output_failed(output)
            ):
                native_outputs.append(output)
        for child in value.values():
            visit(child)

    for line in log_text.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return [
        _execution_output_text(custom_outputs[call_id])
        for call_id in sorted(execution_calls)
        if call_id in custom_outputs and not _tool_output_failed(custom_outputs[call_id])
    ] + native_outputs


def _deepscientist_failures_after_method_binding(session_log: str) -> list[str]:
    """Return failed execution calls that occur after the successful Lite binding."""
    execution_calls: set[str] = set()

    def collect_calls(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                collect_calls(child)
            return
        if not isinstance(value, dict):
            return
        if _is_execution_tool_call(value) and isinstance(value.get("call_id"), str):
            execution_calls.add(str(value["call_id"]))
        for child in value.values():
            collect_calls(child)

    decoded_events: list[object] = []
    for line in session_log.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        decoded_events.append(event)
        collect_calls(event)

    ordered_outputs: list[tuple[str, object]] = []

    def collect_outputs(value: object) -> None:
        if isinstance(value, list):
            for child in value:
                collect_outputs(child)
            return
        if not isinstance(value, dict):
            return
        if value.get("type") == "custom_tool_call_output":
            call_id = value.get("call_id")
            if isinstance(call_id, str) and call_id in execution_calls:
                ordered_outputs.append((call_id, value.get("output")))
            return
        for child in value.values():
            collect_outputs(child)

    for event in decoded_events:
        collect_outputs(event)
    binding_positions = [
        index
        for index, (_, output) in enumerate(ordered_outputs)
        if not _tool_output_failed(output)
        and METHOD_CANDIDATE_PREFIX in _execution_output_text(output)
    ]
    if len(binding_positions) != 1:
        return []
    binding_index = binding_positions[0]
    return sorted(
        call_id
        for index, (call_id, output) in enumerate(ordered_outputs)
        if index > binding_index and _tool_output_failed(output)
    )


def _deepscientist_failures_after_submission(session_log: str) -> list[str]:
    """Return failed execution calls issued after the first submission patch."""
    submission_seen = False
    execution_after_submission: dict[str, bool] = {}
    failed_calls: set[str] = set()

    def visit(value: object) -> None:
        nonlocal submission_seen
        if isinstance(value, list):
            for child in value:
                visit(child)
            return
        if not isinstance(value, dict):
            return
        if _is_submission_tool_call(value):
            submission_seen = True
            return
        if _is_execution_tool_call(value) and isinstance(value.get("call_id"), str):
            execution_after_submission[str(value["call_id"])] = submission_seen
            return
        if value.get("type") == "custom_tool_call_output":
            call_id = value.get("call_id")
            if (
                isinstance(call_id, str)
                and execution_after_submission.get(call_id) is True
                and _tool_output_failed(value.get("output"))
            ):
                failed_calls.add(call_id)
            return
        for child in value.values():
            visit(child)

    for line in session_log.splitlines():
        try:
            visit(json.loads(line))
        except json.JSONDecodeError:
            continue
    return sorted(failed_calls)


def _scientific_hypothesis_report(
    job: TaskPriorAgentRound, contract: dict[str, Any]
) -> dict[str, object]:
    if not _is_lite_profile(contract):
        return {"status": "not_required", "errors": []}
    path = job.workspace / "scientific_hypothesis.json"
    if not path.is_file():
        return {"status": "missing", "errors": ["missing scientific hypothesis"]}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "status": "malformed",
            "errors": [f"scientific hypothesis is not parseable JSON: {exc}"],
        }
    allowed_edit_surface = _relative_paths(contract.get("allowed_edit_surface"))
    errors = validate_scientific_hypothesis(
        payload,
        task_id=job.task_id,
        round_index=job.round_index,
        allowed_edit_surface=allowed_edit_surface,
        require_operationalization=True,
    )
    report: dict[str, object] = {
        "status": "valid" if not errors else "invalid",
        "errors": errors,
    }
    if isinstance(payload, dict):
        report.update(
            {
                "hypothesis_id": payload.get("hypothesis_id"),
                "metric_key": payload.get("metric_key"),
                "predicted_direction": payload.get("predicted_direction"),
            }
        )
    return report


def _mounted_lite_property_id(job: TaskPriorAgentRound) -> tuple[str | None, list[str]]:
    if job.arm not in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}:
        return None, []
    contract = _contract(job)
    sampled_state = _is_lite_state_profile(contract)
    path = job.workspace / "egab_prior" / (
        PREDICTIVE_STATE_CARD_NAME if sampled_state else "task_start_prior.json"
    )
    if not path.is_file():
        return None, ["mounted prior factor card is missing"]
    try:
        card = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"mounted prior factor card is not parseable JSON: {exc}"]
    factors = (
        card.get("factors") if sampled_state and isinstance(card, dict) else None
    )
    properties = (
        card.get("properties") if not sampled_state and isinstance(card, dict) else None
    )
    rows = factors if sampled_state else properties
    id_field = "factor_id" if sampled_state else "property_id"
    if (
        not isinstance(card, dict)
        or card.get("task_id") != job.task_id
        or not isinstance(rows, list)
        or len(rows) != 1
        or not isinstance(rows[0], dict)
        or not isinstance(rows[0].get(id_field), str)
        or not rows[0][id_field].strip()
    ):
        return None, ["mounted prior card does not identify one task-bound factor"]
    return str(rows[0][id_field]), []


def _without_leading_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        return body[1:]
    return body


def _positive_term(node: ast.expr) -> ast.expr | None:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return node.operand
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        left = _positive_term(node.left)
        if left is not None:
            return ast.BinOp(left=left, op=ast.Mult(), right=node.right)
        right = _positive_term(node.right)
        if right is not None:
            return ast.BinOp(left=node.left, op=ast.Mult(), right=right)
    return None


class _MethodAstNormalizer(ast.NodeTransformer):
    def visit_Module(self, node: ast.Module) -> ast.AST:
        node = self.generic_visit(node)
        node.body = _without_leading_docstring(node.body)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        node = self.generic_visit(node)
        node.body = _without_leading_docstring(node.body)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        node = self.generic_visit(node)
        node.body = _without_leading_docstring(node.body)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        node = self.generic_visit(node)
        node.body = _without_leading_docstring(node.body)
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        node = self.generic_visit(node)
        if (
            isinstance(node.op, ast.Pow)
            and isinstance(node.right, ast.Constant)
            and node.right.value == 1
        ):
            return node.left
        if isinstance(node.op, ast.Add):
            positive = _positive_term(node.right)
            if positive is not None:
                return ast.BinOp(left=node.left, op=ast.Sub(), right=positive)
        return node


def _normalized_method_ast(source: str) -> str:
    tree = _MethodAstNormalizer().visit(ast.parse(source))
    ast.fix_missing_locations(tree)
    return ast.dump(tree, include_attributes=False)


def _analysis_method_binding_report(
    job: TaskPriorAgentRound,
    contract: dict[str, Any],
    *,
    stdout: str,
    session_log: str,
    hypothesis_report: dict[str, object],
) -> dict[str, object]:
    if not _is_lite_profile(contract):
        return {"status": "not_required", "errors": []}

    log_text = session_log if job.framework == "deepscientist" else stdout
    occurrences = 0
    payloads: list[object] = []
    errors: list[str] = []
    for output in _successful_execution_outputs(log_text):
        for line in output.splitlines():
            if METHOD_CANDIDATE_PREFIX not in line:
                continue
            occurrences += 1
            encoded = line.split(METHOD_CANDIDATE_PREFIX, 1)[1].strip()
            try:
                payloads.append(json.loads(encoded))
            except json.JSONDecodeError:
                errors.append("analysis method candidate is not parseable JSON")
    if occurrences != 1 or len(payloads) != 1:
        errors.append("exactly one successful analysis method candidate is required")
        return {
            "status": "invalid",
            "errors": errors,
            "candidate_count": occurrences,
        }

    payload = payloads[0]
    if not isinstance(payload, dict):
        errors.append("analysis method candidate must be an object")
        return {
            "status": "invalid",
            "errors": errors,
            "candidate_count": occurrences,
        }
    candidate_contract = payload.get("contract_version")
    is_v1 = candidate_contract == "egab.analysis_method_candidate.v1"
    is_v2 = candidate_contract == "egab.analysis_method_candidate.v2"
    expected_fields = (
        METHOD_CANDIDATE_V1_FIELDS
        if is_v1
        else METHOD_CANDIDATE_V2_FIELDS if is_v2 else set()
    )
    if set(payload) != expected_fields:
        errors.append("analysis method candidate fields do not match the contract")
    if not (is_v1 or is_v2):
        errors.append("invalid analysis method candidate contract")
    if is_v1:
        for field in ("hypothesis_id", "metric_key", "parameter_source"):
            if not isinstance(payload.get(field), str) or not str(payload[field]).strip():
                errors.append(f"analysis method candidate {field} must be non-empty")
    if payload.get("validation_kind") not in VALIDATION_KINDS:
        errors.append("analysis method candidate lacks public generalization validation")
    required_validation_kind = contract.get("required_validation_kind")
    if (
        required_validation_kind is not None
        and payload.get("validation_kind") != required_validation_kind
    ):
        errors.append("analysis method candidate violates required validation design")
    if is_v1 and payload.get("metric_direction") not in {"increase", "decrease"}:
        errors.append("analysis method candidate metric direction is invalid")
    for field in ("candidate_metric", "reference_metric"):
        value = payload.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            errors.append(f"analysis method candidate {field} must be finite")

    source = payload.get("method_source")
    declared_hash = payload.get("method_sha256")
    source_bytes = source.encode("utf-8") if isinstance(source, str) else None
    if source_bytes is None or not source.strip():
        errors.append("analysis method candidate source must be non-empty")
        source_hash = None
    else:
        source_hash = hashlib.sha256(source_bytes).hexdigest()
    if not isinstance(declared_hash, str) or not re.fullmatch(
        r"[0-9a-f]{64}", declared_hash
    ):
        errors.append("analysis method candidate hash is invalid")
    elif source_hash != declared_hash:
        errors.append("analysis method candidate source hash mismatch")

    edit_surface = _relative_paths(contract.get("allowed_edit_surface"))
    final_hash: str | None = None
    exact_source_match = False
    normalized_ast_match = False
    if len(edit_surface) != 1:
        errors.append("analysis method binding requires exactly one editable method")
    else:
        method_path = job.workspace / edit_surface[0]
        if not method_path.is_file():
            errors.append("analysis-bound editable method is missing")
        else:
            final_bytes = method_path.read_bytes()
            final_hash = hashlib.sha256(final_bytes).hexdigest()
            exact_source_match = source_bytes == final_bytes
            if not exact_source_match and is_v2 and isinstance(source, str):
                try:
                    final_source = final_bytes.decode("utf-8")
                    normalized_ast_match = _normalized_method_ast(
                        source
                    ) == _normalized_method_ast(final_source)
                except (UnicodeDecodeError, SyntaxError):
                    normalized_ast_match = False
            if not (exact_source_match or normalized_ast_match):
                errors.append("submitted method differs from analyzed method source")
            if (
                contract.get("successful_method_binding_required") is True
                and not (exact_source_match or (is_v2 and normalized_ast_match))
            ):
                errors.append(
                    "successful method binding requires exact bytes or verified AST equivalence"
                )
            if is_v1 and declared_hash != final_hash:
                errors.append("submitted method hash differs from analysis binding")

    if is_v1:
        if payload.get("hypothesis_id") != hypothesis_report.get("hypothesis_id"):
            errors.append("analysis method candidate hypothesis mismatch")
        if payload.get("metric_key") != hypothesis_report.get("metric_key"):
            errors.append("analysis method candidate metric mismatch")
        if payload.get("metric_direction") != hypothesis_report.get(
            "predicted_direction"
        ):
            errors.append("analysis method candidate direction mismatch")

    expected_property_id, property_errors = _mounted_lite_property_id(job)
    errors.extend(property_errors)
    property_id = payload.get("prior_property_id") if is_v1 else expected_property_id
    outcome = payload.get("prior_test_outcome")
    if expected_property_id is None:
        if (is_v1 and property_id is not None) or outcome != "not_available":
            errors.append("analysis method candidate claims an unavailable prior property")
    else:
        if is_v1 and property_id != expected_property_id:
            errors.append("analysis method candidate prior property mismatch")
        if outcome not in {"supports", "rejects", "inconclusive"}:
            errors.append("analysis method candidate prior test outcome is invalid")

    return {
        "status": "valid" if not errors else "invalid",
        "errors": errors,
        "candidate_count": occurrences,
        "candidate_contract": candidate_contract,
        "hypothesis_id": (
            payload.get("hypothesis_id")
            if is_v1
            else hypothesis_report.get("hypothesis_id")
        ),
        "method_sha256": declared_hash,
        "final_method_sha256": final_hash,
        "exact_source_match": exact_source_match,
        "normalized_ast_match": normalized_ast_match,
        "source_binding_kind": (
            "exact_bytes"
            if exact_source_match
            else "normalized_ast_equivalent" if normalized_ast_match else "mismatch"
        ),
        "validation_kind": payload.get("validation_kind"),
        "metric_key": (
            payload.get("metric_key") if is_v1 else hypothesis_report.get("metric_key")
        ),
        "candidate_metric": payload.get("candidate_metric"),
        "reference_metric": payload.get("reference_metric"),
        "metric_direction": (
            payload.get("metric_direction")
            if is_v1
            else hypothesis_report.get("predicted_direction")
        ),
        "parameter_source": payload.get("parameter_source") if is_v1 else "ledger",
        "prior_property_id": property_id,
        "prior_test_outcome": outcome,
    }


def validate_round_outputs(
    job: TaskPriorAgentRound,
    before: dict[str, str],
    *,
    return_code: int,
    stdout: str,
    stderr: str,
    session_log: str = "",
) -> dict[str, Any]:
    errors: list[str] = []
    try:
        contract = _validate_job(job)
    except ValueError as exc:
        contract = {}
        errors.append(str(exc))
    edit_surface = (
        set(_relative_paths(contract.get("allowed_edit_surface")))
        if contract
        else set()
    )
    if return_code != 0:
        errors.append("agent_process_failed")
    tool_execution_failures = (
        _deepscientist_tool_failures(session_log)
        if job.framework == "deepscientist"
        else _autoresearch_tool_failures(stdout)
    )
    if re.search(r'"type"\s*:\s*"web_search(?:_call)?"', stdout + "\n" + stderr):
        errors.append("network_search_used")
    model_violations = scan_log_for_model_violation(stdout + "\n" + stderr, job.model)
    treatment_leaks = _living_v2_treatment_leaks(
        job, contract, stdout=stdout, stderr=stderr
    )
    treatment_leaks.extend(
        _lite_treatment_leaks(job, contract, stdout=stdout, stderr=stderr)
    )
    errors.extend(f"treatment_label_exposed:{name}" for name in treatment_leaks)
    after = capture_workspace_state(job.workspace)
    all_paths = set(before) | set(after)
    allowed_changes = edit_surface | RUNTIME_OUTPUTS
    transient_files: list[str] = []
    framework_runtime_files: list[str] = []
    for relative in sorted(all_paths):
        if before.get(relative) == after.get(relative) or relative in allowed_changes:
            continue
        if _is_framework_runtime(job, relative):
            framework_runtime_files.append(relative)
            continue
        if _is_transient(relative):
            if relative in after:
                transient_files.append(relative)
            continue
        errors.append(f"immutable_workspace_modified:{relative}")
    for relative in sorted(edit_surface):
        if relative not in after:
            errors.append(f"editable_file_missing:{relative}")
    if "round_ledger.md" not in after:
        errors.append("missing_round_ledger")
    elif before.get("round_ledger.md") == after.get("round_ledger.md"):
        errors.append("round_ledger_not_updated")
    trace_status = _prior_use_trace_status(job)
    living_trace = _living_prior_trace_report(job)
    hypothesis = _scientific_hypothesis_report(job, contract)
    method_binding = _analysis_method_binding_report(
        job,
        contract,
        stdout=stdout,
        session_log=session_log,
        hypothesis_report=hypothesis,
    )
    is_lite = _is_lite_profile(contract)
    is_confirmatory = contract.get("protocol_phase") == "confirmatory"
    execution_sequence = (
        _lite_execution_sequence_report(
            job,
            contract,
            stdout=stdout,
            session_log=session_log,
            method_binding=method_binding,
        )
        if is_lite
        else {
            "status": "not_applicable",
            "errors": [],
            "attempt_count": None,
            "repair_used": False,
            "tolerable_failure_ids": [],
        }
    )
    failures_after_binding = (
        _deepscientist_failures_after_method_binding(session_log)
        if is_lite and job.framework == "deepscientist"
        else []
    )
    failures_after_submission = (
        _deepscientist_failures_after_submission(session_log)
        if is_lite and job.framework == "deepscientist"
        else []
    )
    failed_exploration_fallback_retained = bool(
        is_lite
        and not is_confirmatory
        and contract.get("successful_method_binding_required") is not True
        and job.framework == "autoresearch"
        and len(tool_execution_failures) == 1
        and int(method_binding.get("candidate_count") or 0) == 0
        and _autoresearch_single_failed_exploration_before_submission(
            stdout, tool_execution_failures
        )
    )
    if execution_sequence["status"] == "not_enforced":
        tolerated_exploratory_failures = bool(
            is_lite
            and len(tool_execution_failures) == 1
            and (
                method_binding["status"] == "valid"
                or failed_exploration_fallback_retained
            )
            and not failures_after_binding
            and not failures_after_submission
        )
    else:
        tolerated_exploratory_failures = bool(
            execution_sequence["status"] == "valid"
            and sorted(tool_execution_failures)
            == sorted(execution_sequence["tolerable_failure_ids"])
            and not failures_after_binding
            and not failures_after_submission
        )
    if tool_execution_failures and not tolerated_exploratory_failures:
        errors.append("agent_tool_execution_failed")
    if execution_sequence["status"] == "invalid":
        errors.append("invalid_exploration_command_sequence")
    if is_lite and trace_status != "valid":
        errors.append("invalid_prior_use_trace")
    if is_lite and hypothesis["status"] != "valid":
        errors.append("invalid_scientific_hypothesis")
    analysis_method_binding_required = bool(
        is_lite and contract.get("successful_method_binding_required") is True
    )
    if is_lite and (
        analysis_method_binding_required
        or int(method_binding.get("candidate_count") or 0) > 0
    ) and method_binding["status"] != "valid":
        errors.append("invalid_analysis_method_binding")
    if _requires_living_prior_trace(job) and living_trace["status"] != "valid":
        errors.append("invalid_living_prior_trace")
    report = {
        "status": "ok" if not errors and not model_violations else "failed",
        "framework": job.framework,
        "task_id": job.task_id,
        "round": job.round_index,
        "return_code": return_code,
        "model": job.model,
        "reasoning_effort": job.reasoning_effort,
        "errors": errors,
        "model_violations": model_violations,
        "prior_use_trace_status": trace_status,
        "scientific_hypothesis_status": hypothesis["status"],
        "scientific_hypothesis_errors": hypothesis["errors"],
        "analysis_method_binding": method_binding,
        "analysis_method_binding_required": analysis_method_binding_required,
        "exploration_command_sequence": execution_sequence,
        "failed_exploration_fallback_retained": failed_exploration_fallback_retained,
        "living_prior_trace_status": living_trace["status"],
        "living_prior_trace_errors": living_trace["errors"],
        "transient_files": transient_files,
        "framework_runtime_files": framework_runtime_files,
        "tool_execution_failures": tool_execution_failures,
        "tolerated_exploratory_tool_execution_failures": (
            tool_execution_failures if tolerated_exploratory_failures else []
        ),
        "tool_execution_failures_after_method_binding": failures_after_binding,
        "tool_execution_failures_after_submission": failures_after_submission,
    }
    if contract.get("prompt_profile") != "egab_living_prior_v2":
        report["arm"] = job.arm
    return report


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        completed = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        if completed.returncode != 0 and process.poll() is None:
            process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _run_captured(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    completion_probe=None,
) -> CapturedProcessResult:
    options: dict[str, Any] = {
        "cwd": cwd,
        "env": env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    process = subprocess.Popen(command, **options)
    stop = threading.Event()
    completed_output = threading.Event()
    monitor: threading.Thread | None = None
    if completion_probe is not None:

        def watch() -> None:
            while not stop.is_set() and process.poll() is None:
                if completion_probe():
                    completed_output.set()
                    if not stop.wait(5.0) and process.poll() is None:
                        _terminate_process_tree(process)
                    return
                stop.wait(0.25)

        monitor = threading.Thread(target=watch, daemon=True)
        monitor.start()
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(process)
        stdout, stderr = process.communicate()
        completion_at_timeout = bool(
            completion_probe is not None and completion_probe()
        )
        if completed_output.is_set() or completion_at_timeout:
            return CapturedProcessResult(0, stdout, stderr, False, True)
        return CapturedProcessResult(124, stdout, stderr, True)
    finally:
        stop.set()
        if monitor is not None:
            monitor.join(timeout=7)
    if completed_output.is_set():
        return CapturedProcessResult(0, stdout, stderr, False, True)
    return CapturedProcessResult(process.returncode, stdout, stderr, False)


def _session_io_path(path: Path) -> Path:
    value = os.path.abspath(os.fspath(path))
    if os.name != "nt" or value.startswith("\\\\?\\"):
        return Path(value)
    if value.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + value[2:])
    return Path("\\\\?\\" + value)


def _session_path_key(path: Path) -> str:
    value = os.fspath(path)
    if os.name == "nt":
        if value.startswith("\\\\?\\UNC\\"):
            value = "\\\\" + value[8:]
        elif value.startswith("\\\\?\\"):
            value = value[4:]
    return os.path.normcase(os.path.abspath(value))


def _session_file_sizes(workspace: Path) -> dict[str, int]:
    sessions = _session_io_path(workspace / ".ds" / "codex-home" / "sessions")
    if not sessions.is_dir():
        return {}
    sizes: dict[str, int] = {}
    try:
        paths = sessions.rglob("*.jsonl")
        for path in paths:
            try:
                io_path = _session_io_path(path)
                if io_path.is_file():
                    sizes[_session_path_key(path)] = io_path.stat().st_size
            except OSError:
                continue
    except OSError:
        pass
    return sizes


def _session_task_complete(workspace: Path, baseline: dict[str, int]) -> bool:
    sessions = _session_io_path(workspace / ".ds" / "codex-home" / "sessions")
    if not sessions.is_dir():
        return False
    try:
        for path in sessions.rglob("*.jsonl"):
            try:
                io_path = _session_io_path(path)
                offset = baseline.get(_session_path_key(path), 0)
                if io_path.stat().st_size <= offset:
                    continue
                with io_path.open("rb") as stream:
                    stream.seek(offset)
                    content = stream.read().decode("utf-8", errors="replace")
            except OSError:
                continue
            for line in content.splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                completed = event
                if event.get("type") == "event_msg":
                    payload = event.get("payload")
                    if not isinstance(payload, dict):
                        continue
                    completed = payload
                if (
                    completed.get("type") == "task_complete"
                    and completed.get("error") is None
                ):
                    return True
    except OSError:
        return False
    return False


def _session_delta_bytes(workspace: Path, baseline: dict[str, int]) -> bytes:
    sessions = _session_io_path(workspace / ".ds" / "codex-home" / "sessions")
    if not sessions.is_dir():
        return b""
    chunks: list[bytes] = []
    for path in sorted(sessions.rglob("*.jsonl")):
        try:
            io_path = _session_io_path(path)
            offset = min(
                baseline.get(_session_path_key(path), 0), io_path.stat().st_size
            )
            with io_path.open("rb") as stream:
                stream.seek(offset)
                chunk = stream.read()
            if chunk:
                chunks.append(chunk)
        except OSError:
            continue
    return b"".join(chunks)


def _all_session_bytes(workspace: Path) -> bytes:
    sessions = _session_io_path(workspace / ".ds" / "codex-home" / "sessions")
    if not sessions.is_dir():
        return b""
    chunks: list[bytes] = []
    for path in sorted(sessions.rglob("*.jsonl")):
        try:
            chunks.append(_session_io_path(path).read_bytes())
        except OSError:
            continue
    return b"".join(chunks)


def _round_outputs_present(job: TaskPriorAgentRound, before: dict[str, str]) -> bool:
    try:
        contract = _validate_job(job)
        edit_surface = _relative_paths(contract.get("allowed_edit_surface"))
    except ValueError:
        return False
    if not all((job.workspace / relative).is_file() for relative in edit_surface):
        return False
    ledger = job.workspace / "round_ledger.md"
    if not ledger.is_file():
        return False
    try:
        if before.get("round_ledger.md") == _sha256(ledger):
            return False
        if _is_lite_profile(contract):
            if _prior_use_trace_status(job) != "valid":
                return False
            if _scientific_hypothesis_report(job, contract)["status"] != "valid":
                return False
        if _requires_living_prior_trace(job):
            if _living_prior_trace_report(job)["status"] != "valid":
                return False
        return True
    except OSError:
        return False
    except json.JSONDecodeError:
        return False


def _requires_living_prior_trace(job: TaskPriorAgentRound) -> bool:
    try:
        contract = _contract(job)
    except (FileNotFoundError, ValueError, json.JSONDecodeError):
        return False
    return (
        contract.get("prompt_profile")
        in {"egab_living_prior_v1", "egab_living_prior_v2"}
        and job.arm in {"STATIC_LITERATURE", "DYNAMIC_EGAB"}
    )


def _deepscientist_completion_ready(
    job: TaskPriorAgentRound,
    before: dict[str, str],
    session_baseline: dict[str, int],
) -> bool:
    try:
        contract = _contract(job)
    except ValueError:
        contract = {}
    lite = _is_lite_profile(contract)
    outputs_present = _round_outputs_present(job, before)
    if lite:
        return outputs_present
    if outputs_present:
        return True
    if _requires_living_prior_trace(job):
        return False
    return _session_task_complete(job.workspace, session_baseline)


def _prepare_deepscientist(
    job: TaskPriorAgentRound,
    environment: dict[str, str],
    *,
    runner: dict[str, str] | None = None,
) -> dict[str, Any]:
    if None in {job.python, job.deepscientist_home, job.quest_id}:
        raise ValueError("DeepScientist round paths are incomplete")
    assert job.python is not None
    assert job.deepscientist_home is not None
    assert job.quest_id is not None
    runner = runner or configure_deepscientist_home(job)
    quest_root = job.deepscientist_home / "quests" / job.quest_id
    if not (quest_root / "quest.yaml").is_file():
        command = [
            str(job.python),
            "-m",
            "deepscientist.cli",
            "--home",
            str(job.deepscientist_home.resolve()),
            "new",
            "Execute isolated task-prior research rounds.",
            "--quest-id",
            job.quest_id,
        ]
        completed = subprocess.run(
            command,
            cwd=job.workspace,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"failed to initialize DeepScientist quest: {completed.stderr}"
            )
    quest = configure_deepscientist_quest(job, quest_root)
    return {"runner": runner, "quest": quest}


def run_agent_round(job: TaskPriorAgentRound) -> dict[str, Any]:
    contract = _validate_job(job)
    public_analysis_runtime = install_public_analysis_runtime(job.workspace)
    runner_setup: dict[str, str] | None = None
    if job.framework == "deepscientist":
        runner_setup = configure_deepscientist_home(job)
    if job.framework == "deepscientist":
        model_home = inspect_model_home(
            job.execution_codex_home,
            job.model,
            job.reasoning_effort,
            True,
            config_name="egab-task-prior.config.toml",
        )
    else:
        model_home = inspect_model_home(
            job.execution_codex_home, job.model, job.reasoning_effort, True
        )
    if model_home["status"] != "ok":
        return {
            "status": "failed",
            "framework": job.framework,
            "errors": ["execution_model_home_failed"],
            "model_home": model_home,
        }
    provenance: dict[str, str] | None = None
    if job.framework == "autoresearch":
        if job.autoresearch_root is None:
            raise ValueError("AutoResearch checkout is required")
        provenance = inspect_autoresearch_checkout(job.autoresearch_root)

    predictive_state_preparation = _prepare_lite_predictive_state(job, contract)
    command, environment = build_command(job)
    setup: dict[str, Any] | None = None
    if job.framework == "deepscientist":
        setup = _prepare_deepscientist(job, environment, runner=runner_setup)
    before = capture_workspace_state(job.workspace)
    session_baseline = (
        _session_file_sizes(job.workspace) if job.framework == "deepscientist" else {}
    )
    started = time.perf_counter()
    captured = _run_captured(
        command,
        cwd=job.workspace,
        env=environment,
        timeout=job.timeout_seconds,
        completion_probe=(
            (
                lambda: _deepscientist_completion_ready(
                    job, before, session_baseline
                )
            )
            if job.framework == "deepscientist"
            else (lambda: _round_outputs_present(job, before))
        ),
    )
    wall_time = time.perf_counter() - started
    if job.framework == "autoresearch":
        stdout_path = job.workspace / "autoresearch_stdout.jsonl"
        stderr_path = job.workspace / "autoresearch_stderr.log"
    else:
        stdout_path = job.workspace / "deepscientist_stdout.log"
        stderr_path = job.workspace / "deepscientist_stderr.log"
        session_bytes = _session_delta_bytes(job.workspace, session_baseline)
        if not session_bytes:
            session_bytes = _all_session_bytes(job.workspace)
        (job.workspace / "deepscientist_session.jsonl").write_bytes(session_bytes)
    stdout_path.write_text(captured.stdout, encoding="utf-8")
    stderr_path.write_text(captured.stderr, encoding="utf-8")
    report = validate_round_outputs(
        job,
        before,
        return_code=captured.return_code,
        stdout=captured.stdout,
        stderr=captured.stderr,
        session_log=(
            (job.workspace / "deepscientist_session.jsonl").read_text(
                encoding="utf-8", errors="replace"
            )
            if job.framework == "deepscientist"
            else ""
        ),
    )
    report.update(
        {
            "command": command,
            "model_home": model_home,
            "usage": extract_token_usage(
                captured.stdout
                + (
                    (job.workspace / "deepscientist_session.jsonl").read_text(
                        encoding="utf-8", errors="replace"
                    )
                    if job.framework == "deepscientist"
                    else ""
                )
            ),
            "wall_time_seconds": wall_time,
            "public_analysis_runtime": public_analysis_runtime,
            "timed_out": captured.timed_out,
            "completion_detected": captured.completion_detected,
            "provenance": provenance,
            "deepscientist_setup": setup,
            "predictive_state_preparation": predictive_state_preparation,
        }
    )
    for relative in report["transient_files"]:
        transient = job.workspace / relative
        if transient.is_file():
            transient.unlink()
        parent = transient.parent
        if (
            parent.name == "__pycache__"
            and parent.is_dir()
            and not any(parent.iterdir())
        ):
            parent.rmdir()
    (job.workspace / "agent_round_status.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
