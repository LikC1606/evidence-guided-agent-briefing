#!/usr/bin/env python3
"""Run one legacy single-pass EGAB-Lite LLM-SRBench diagnostic cell."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite import (
    LITE_ARMS,
    validate_egab_lite_arm_manifest,
)
from scripts.run_llm_srbench_native_trial import _owner_round
from scripts.run_task_prior_agent_round import TaskPriorAgentRound, run_agent_round
from scripts.task_belief_contracts import canonical_sha256


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
EDIT_SURFACE = ("solution.py",)
TRIAL_CONTRACT = "egab.llm_srbench_egab_lite_trial.v2"
ROUND_CONTRACT = "egab.llm_srbench_egab_lite_round.v2"
PROTOCOL_PHASES = {"development", "confirmatory"}
FRAMEWORKS = {"deepscientist", "autoresearch"}
CONFIRMATORY_FREEZE_STATUSES = {
    "frozen_before_any_confirmatory_agent_call",
    "frozen_before_confirmatory_block_execution",
}

AgentRunner = Callable[[TaskPriorAgentRound], dict[str, Any]]
OwnerRunner = Callable[..., dict[str, Any]]


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _quest_id(task_id: str, arm: str, replicate_id: str) -> str:
    identity = f"llmsrb-lite-{task_id}-{arm}-{replicate_id}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
    return f"lsrb-lite-{digest}"


def _cell_id(task_id: str, replicate_id: str) -> str:
    digest = hashlib.sha256(
        f"llmsrb-lite-cell|{task_id}|{replicate_id}".encode("utf-8")
    ).hexdigest()
    return f"cell-{digest[:16]}"


def verify_arm_bundle(arm_root: Path, expected_arm: str) -> dict[str, Any]:
    root = arm_root.expanduser().resolve()
    manifest = _load_object(root / "arm_manifest.json")
    errors = validate_egab_lite_arm_manifest(manifest)
    if errors:
        raise ValueError("; ".join(errors))
    if manifest["arm"] != expected_arm:
        raise ValueError("EGAB-Lite arm bundle identity mismatch")
    expected = {
        str(row["path"]): (int(row["bytes"]), str(row["sha256"]))
        for row in manifest["files"]
    }
    actual_paths = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "arm_manifest.json"
    }
    if actual_paths != set(expected):
        raise ValueError("EGAB-Lite arm bundle file set mismatch")
    for relative, (size, digest) in expected.items():
        path = root / Path(relative)
        if path.stat().st_size != size or _sha256(path) != digest:
            raise ValueError(f"EGAB-Lite arm bundle hash mismatch: {relative}")
    return manifest


def _program(task: dict[str, Any]) -> str:
    output_symbol = str(task["output_symbol"])
    inputs = [str(value) for value in task["input_symbols"]]
    evaluation_regime = str(task.get("evaluation_regime", "iid_generalization"))
    required_validation_kind = task.get("required_validation_kind")
    if evaluation_regime == "future_support_extrapolation":
        evaluation_text = f'''The primary endpoint is near-future extrapolation beyond the largest observed
value of `{inputs[0]}`. Hidden inputs and labels remain owner-only. Select the
submitted equation using support-edge validation: stably order visible rows by
`{inputs[0]}`, fit on the earliest 80 percent, and validate on the latest 20
percent. Random folds may be secondary but cannot be the sole selection rule.
Record `validation_kind="{required_validation_kind}"` in the method binding.
'''
    else:
        evaluation_text = ""
    return f"""# Anonymous Scientific Equation Discovery

Discover a mathematical relation for output `{output_symbol}` from inputs
`{", ".join(inputs)}`. Public variable meanings are in `task.json`; observations
are in `train_data.npz` as arrays `X` and `y`, with columns ordered exactly as
`task.json`.

`train_data.npz` is agent-visible scientific evidence. Load and analyze both
`X` and `y` with bounded local commands before choosing an equation. The
file-access restriction below applies to submitted `solution.py`, not to local
analysis during the research round.

Edit only `solution.py` and preserve `predict(X) -> one finite value per row`.
The equation, operator, feature, and algorithm spaces are open; no candidate
expression, route, or shortlist is supplied. NumPy, `math`, and
`scipy.special` are available. File, process, environment, network,
reflection, serialization, and dynamic-code access from `solution.py` are
forbidden.

{evaluation_text}
Depending on the randomized condition, the controller may mount frozen
task-start evidence or a scientific-property probability under `egab_prior`.
Use only the material actually mounted in this workspace. Do not search for a
benchmark answer or inspect owner files, hidden data, sibling runs, or
historical outputs.
"""


def _mount_arm(arm_root: Path, workspace: Path, arm: str) -> dict[str, Any]:
    manifest = verify_arm_bundle(arm_root, arm)
    if arm == "NATIVE":
        return manifest
    mount = workspace / "egab_prior"
    if mount.exists():
        raise FileExistsError(mount)
    shutil.copytree(
        arm_root.resolve(),
        mount,
        ignore=shutil.ignore_patterns("arm_manifest.json"),
    )
    for path in mount.rglob("*"):
        if path.is_file():
            path.chmod(stat.S_IREAD)
    return manifest


def prepare_anonymous_workspace(
    *, snapshot: Path, arm_root: Path, workspace: Path, arm: str
) -> dict[str, Any]:
    source = snapshot.expanduser().resolve()
    if workspace.exists():
        raise FileExistsError(workspace)
    build_manifest = _load_object(source / "build_manifest.json")
    problem_name = str(build_manifest["problem_name"])
    path_token = re.sub(r"[^a-z0-9]+", "", str(workspace.resolve()).lower())
    identity_token = re.sub(r"[^a-z0-9]+", "", problem_name.lower())
    if identity_token and identity_token in path_token:
        raise ValueError("benchmark identity appears in the agent workspace path")
    shutil.copytree(source / "agent_seed", workspace)
    arm_manifest = verify_arm_bundle(arm_root, arm)
    task_id = str(arm_manifest["task_id"])

    task = _load_object(workspace / "task.json")
    for field in ("benchmark_problem_name", "benchmark_subset"):
        task.pop(field, None)
    task.update(
        {
            "contract_version": "egab.llm_srbench_anonymous_public_task.v1",
            "task_id": task_id,
            "benchmark_identity_available": False,
        }
    )
    _write_json(workspace / "task.json", task)

    original_contract = _load_object(workspace / "task_contract.json")
    task_contract = {
        key: value
        for key, value in original_contract.items()
        if key not in {"benchmark", "source_commit", "dataset_revision"}
    }
    task_contract.update(
        {
            "contract_version": "egab.llm_srbench_anonymous_task_contract.v1",
            "task_id": task_id,
            "benchmark_identity_available": False,
        }
    )
    _write_json(workspace / "task_contract.json", task_contract)
    (workspace / "program.md").write_text(_program(task), encoding="utf-8")
    old_round_contract = workspace / "run_contract.json"
    if old_round_contract.exists():
        old_round_contract.unlink()
    _mount_arm(arm_root, workspace, arm)

    leaked_files: list[str] = []
    forbidden = problem_name.encode("utf-8")
    for path in workspace.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".json", ".md", ".py", ".txt"}:
            if forbidden in path.read_bytes():
                leaked_files.append(path.relative_to(workspace).as_posix())
    if leaked_files:
        raise ValueError(
            "benchmark identity remains in anonymous workspace: "
            + ",".join(leaked_files)
        )
    return {
        "task_id": task_id,
        "owner_task_id": str(build_manifest["task_id"]),
        "problem_name_sha256": hashlib.sha256(forbidden).hexdigest(),
        "starter_sha256": str(build_manifest["starter_sha256"]),
        "arm_manifest": arm_manifest,
        "arm_manifest_sha256": canonical_sha256(arm_manifest),
        "agent_identity_anonymized": True,
    }


def _write_round_contract(
    workspace: Path,
    *,
    task_id: str,
    arm: str,
    round_index: int,
    round_budget: int,
    starter_sha256: str,
    arm_manifest: dict[str, Any],
    protocol_phase: str,
) -> None:
    task_contract = _load_object(workspace / "task_contract.json")
    evaluation_fields = {
        key: task_contract[key]
        for key in (
            "evaluation_regime",
            "ordering_input",
            "required_validation_kind",
        )
        if key in task_contract
    }
    _write_json(
        workspace / "run_contract.json",
        {
            "contract_version": ROUND_CONTRACT,
            "task_id": task_id,
            "round": round_index,
            "round_budget": round_budget,
            "allowed_edit_surface": list(EDIT_SURFACE),
            "starting_code_sha256": starter_sha256,
            "artifact_bundle_sha256": canonical_sha256(arm_manifest),
            "proposal_space": "open_equation_program",
            "prompt_profile": "egab_lite_open_property_prior",
            "protocol_phase": protocol_phase,
            "exploratory_command_budget": 1,
            "repair_command_budget": 1,
            "repair_trigger": "first_exploratory_command_failure_only",
            "repair_scope": "correct_failed_command_only",
            "scientific_hypothesis_change_during_repair": False,
            "successful_method_binding_required": True,
            **evaluation_fields,
            "online_prior_update": False,
            "owner_feedback_only": True,
        },
    )


def _archive(workspace: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    for name in (
        "solution.py",
        "round_ledger.md",
        "prior_use_trace.json",
        "scientific_hypothesis.json",
        "agent_round_status.json",
        "deepscientist_stdout.log",
        "deepscientist_stderr.log",
        "deepscientist_session.jsonl",
        "autoresearch_stdout.jsonl",
        "autoresearch_stderr.log",
    ):
        source = workspace / name
        if source.is_file():
            shutil.copy2(source, destination / name)


def _public_feedback(
    owner_report: dict[str, Any], *, task_id: str, round_index: int
) -> dict[str, Any]:
    return {
        "contract_version": "egab.llm_srbench_public_feedback.v1",
        "task_id": task_id,
        "round": round_index,
        "status": owner_report.get("status"),
        "metrics": owner_report.get("metrics"),
        "metric_source": "controller_heldout_training_subset",
    }


def run_trial(
    *,
    run_root: Path,
    snapshot: Path,
    arms_root: Path,
    arm: str,
    replicate_id: str,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    deepscientist_home_root: Path,
    framework: str = "deepscientist",
    autoresearch_root: Path | None = None,
    round_budget: int = 1,
    agent_timeout_seconds: int = 240,
    evaluate_owner: bool = True,
    protocol_phase: str = "development",
    campaign_freeze: Path | None = None,
    agent_runner: AgentRunner = run_agent_round,
    owner_runner: OwnerRunner = _owner_round,
) -> dict[str, Any]:
    if arm not in LITE_ARMS:
        raise ValueError(f"unsupported EGAB-Lite arm: {arm}")
    if framework not in FRAMEWORKS:
        raise ValueError(f"unsupported research framework: {framework}")
    if framework == "autoresearch" and autoresearch_root is None:
        raise ValueError("AutoResearch trials require an official checkout")
    if round_budget not in {1, 2}:
        raise ValueError("LLM-SRBench EGAB-Lite supports one or two rounds")
    if not evaluate_owner and round_budget != 1:
        raise ValueError("owner-free action audit must use one round")
    if protocol_phase not in PROTOCOL_PHASES:
        raise ValueError(f"unsupported protocol phase: {protocol_phase}")
    if protocol_phase == "confirmatory" and (
        round_budget != 2 or not evaluate_owner
    ):
        raise ValueError(
            "confirmatory LLM-SRBench cells require two rounds and owner evaluation"
        )

    is_confirmatory = protocol_phase == "confirmatory"
    campaign_freeze_sha256: str | None = None
    if is_confirmatory:
        if campaign_freeze is None or not campaign_freeze.expanduser().is_file():
            raise ValueError("confirmatory LLM-SRBench cells require a campaign freeze")
        freeze_path = campaign_freeze.expanduser().resolve()
        freeze = _load_object(freeze_path)
        if freeze.get("status") not in CONFIRMATORY_FREEZE_STATUSES:
            raise ValueError("confirmatory campaign freeze status is invalid")
        current_target_seen = freeze.get(
            "current_task_outcomes_seen", freeze.get("target_outcomes_seen")
        )
        current_treatment_seen = freeze.get(
            "current_task_treatment_outputs_seen",
            freeze.get("treatment_outputs_seen"),
        )
        if current_target_seen is not False:
            raise ValueError("confirmatory block has seen current-task outcomes")
        if current_treatment_seen is not False:
            raise ValueError("confirmatory block has seen current-task treatment outputs")
        campaign_freeze_sha256 = _sha256(freeze_path)

    task_id_hint = str(_load_object(arms_root / arm / "arm_manifest.json")["task_id"])
    trial_id = _cell_id(task_id_hint, replicate_id)
    trial = run_root.expanduser().resolve() / "trials" / trial_id
    workspace = trial / "workspace"
    if trial.exists():
        raise FileExistsError(trial)
    trial.mkdir(parents=True)
    prepared = prepare_anonymous_workspace(
        snapshot=snapshot,
        arm_root=arms_root.expanduser().resolve() / arm,
        workspace=workspace,
        arm=arm,
    )
    task_id = str(prepared["task_id"])
    arm_manifest = prepared["arm_manifest"]
    task_contract = _load_object(workspace / "task_contract.json")
    manifest: dict[str, Any] = {
        "contract_version": TRIAL_CONTRACT,
        "status": "running",
        "counted": is_confirmatory,
        "paper_endpoint_counted": is_confirmatory,
        "protocol_phase": protocol_phase,
        "campaign_freeze_sha256": campaign_freeze_sha256,
        "framework": framework,
        "task_id": task_id,
        "owner_task_id": prepared["owner_task_id"],
        "problem_name_sha256": prepared["problem_name_sha256"],
        "agent_identity_anonymized": True,
        "arm": arm,
        "replicate_id": replicate_id,
        "trial_id": trial_id,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "round_budget": round_budget,
        "automatic_retry": False,
        "exploratory_command_budget": 1,
        "repair_command_budget": 1,
        "repair_trigger": "first_exploratory_command_failure_only",
        "repair_scope": "correct_failed_command_only",
        "scientific_hypothesis_change_during_repair": False,
        "successful_method_binding_required": True,
        "evaluation_regime": task_contract.get(
            "evaluation_regime", "iid_generalization"
        ),
        "required_validation_kind": task_contract.get("required_validation_kind"),
        "proposal_space": "open_equation_program",
        "prior_timing": arm_manifest["prior_timing"],
        "online_prior_update": False,
        "arm_manifest_sha256": prepared["arm_manifest_sha256"],
        "primary_endpoint": "owner_only_hidden_nmse_round1",
        "hidden_feedback_revealed_to_agent": False,
        "owner_evaluation_enabled": evaluate_owner,
        "mechanism_trace_contract": "egab.prior_use_trace.v2",
        "strict_open_action_shift_measured": False,
        "paper_protocol_eligible": is_confirmatory,
        "turns": [],
    }
    _write_json(trial / "trial_manifest.json", manifest)

    visible_history: list[dict[str, Any]] = []
    hidden_endpoints: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    started = time.perf_counter()
    for round_index in range(1, round_budget + 1):
        _write_round_contract(
            workspace,
            task_id=task_id,
            arm=arm,
            round_index=round_index,
            round_budget=round_budget,
            starter_sha256=str(prepared["starter_sha256"]),
            arm_manifest=arm_manifest,
            protocol_phase=protocol_phase,
        )
        _write_json(workspace / "feedback_history.json", visible_history)
        previous = workspace / "previous_metrics.json"
        if visible_history:
            _write_json(previous, visible_history[-1])
        elif previous.exists():
            previous.unlink()
        (workspace / "round_ledger.md").write_text(
            f"# Round {round_index} pending\n", encoding="utf-8"
        )
        job = TaskPriorAgentRound(
            framework=framework,
            workspace=workspace,
            task_id=task_id,
            arm=arm,
            round_index=round_index,
            codex_binary=codex_binary,
            execution_codex_home=execution_codex_home,
            model=MODEL,
            reasoning_effort=REASONING_EFFORT,
            timeout_seconds=agent_timeout_seconds,
            python=python,
            deepscientist_src=deepscientist_src,
            deepscientist_home=deepscientist_home_root / trial_id,
            deepscientist_home_template=deepscientist_home_template,
            quest_id=_quest_id(task_id, arm, replicate_id),
            autoresearch_root=autoresearch_root,
        )
        round_started = time.perf_counter()
        try:
            agent_report = agent_runner(job)
        except Exception as exc:
            agent_report = {
                "status": "failed",
                "errors": ["agent_runner_exception"],
                "exception_type": type(exc).__name__,
                "exception_message": str(exc)[-4000:],
                "exception_traceback": traceback.format_exc()[-8000:],
            }
        _archive(
            workspace,
            trial / "turns" / f"round-{round_index:03d}" / "agent",
        )
        turn: dict[str, Any] = {
            "round": round_index,
            "agent_status": agent_report.get("status"),
            "automatic_retry": False,
        }
        if agent_report.get("status") != "ok":
            failure = {"stage": "agent", "round": round_index, "report": agent_report}
            turn["round_wall_time_seconds"] = time.perf_counter() - round_started
            manifest["turns"].append(turn)
            break
        if not evaluate_owner:
            turn.update(
                {
                    "owner_status": "not_called",
                    "hidden_feedback_revealed_to_agent": False,
                    "round_wall_time_seconds": time.perf_counter() - round_started,
                }
            )
            manifest["turns"].append(turn)
            continue

        owner_dir = trial / "turns" / f"round-{round_index:03d}" / "owner"
        owner_dir.mkdir(parents=True)
        is_final_round = round_index == round_budget
        phase = "final" if is_final_round else "development"
        owner_report = owner_runner(
            python=python,
            snapshot=snapshot.expanduser().resolve(),
            workspace=workspace,
            phase=phase,
            output=owner_dir / "metrics.json",
        )
        if owner_report.get("status") not in {"ok", "invalid_candidate"}:
            failure = {"stage": "owner", "round": round_index, "report": owner_report}
        if is_final_round:
            endpoint = dict(owner_report)
            endpoint.update(
                {
                    "round": round_index,
                    "phase": "round1_hidden" if round_index == 1 else "final",
                    "revealed_to_agent": False,
                }
            )
        else:
            visible_history.append(
                _public_feedback(owner_report, task_id=task_id, round_index=round_index)
            )
            endpoint = owner_runner(
                python=python,
                snapshot=snapshot.expanduser().resolve(),
                workspace=workspace,
                phase="final",
                output=owner_dir / "hidden_shadow_metrics.json",
            )
            endpoint.update(
                {
                    "round": round_index,
                    "phase": "round1_hidden",
                    "revealed_to_agent": False,
                }
            )
        hidden_endpoints.append(endpoint)
        turn.update(
            {
                "owner_status": owner_report.get("status"),
                "hidden_endpoint_status": endpoint.get("status"),
                "hidden_feedback_revealed_to_agent": False,
                "round_wall_time_seconds": time.perf_counter() - round_started,
            }
        )
        manifest["turns"].append(turn)
        if failure is not None or endpoint.get("status") not in {
            "ok",
            "invalid_candidate",
        }:
            if failure is None:
                failure = {
                    "stage": "owner_hidden_endpoint",
                    "round": round_index,
                    "report": endpoint,
                }
            break

    manifest.update(
        {
            "status": (
                "failed"
                if failure is not None
                else "complete"
                if evaluate_owner
                else "legacy_mechanism_trace_complete"
            ),
            "completed_rounds": len(manifest["turns"]),
            "round1_hidden_endpoint": hidden_endpoints[0] if hidden_endpoints else None,
            "final_hidden_endpoint": hidden_endpoints[-1] if hidden_endpoints else None,
            "failure": failure,
            "wall_time_seconds": time.perf_counter() - started,
        }
    )
    _write_json(trial / "trial_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--arms-root", type=Path, required=True)
    parser.add_argument("--arm", choices=LITE_ARMS, required=True)
    parser.add_argument("--replicate-id", required=True)
    parser.add_argument("--codex-binary", type=Path, required=True)
    parser.add_argument("--execution-codex-home", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--deepscientist-src", type=Path, required=True)
    parser.add_argument("--deepscientist-home-template", type=Path, required=True)
    parser.add_argument("--deepscientist-home-root", type=Path, required=True)
    parser.add_argument("--framework", choices=sorted(FRAMEWORKS), default="deepscientist")
    parser.add_argument("--autoresearch-root", type=Path)
    parser.add_argument("--round-budget", type=int, choices=(1, 2), default=1)
    parser.add_argument("--agent-timeout-seconds", type=int, default=240)
    parser.add_argument(
        "--protocol-phase",
        choices=sorted(PROTOCOL_PHASES),
        default="development",
    )
    parser.add_argument("--campaign-freeze", type=Path)
    parser.add_argument("--skip-owner", action="store_true")
    args = parser.parse_args(argv)
    report = run_trial(
        run_root=args.run_root,
        snapshot=args.snapshot,
        arms_root=args.arms_root,
        arm=args.arm,
        replicate_id=args.replicate_id,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        deepscientist_src=args.deepscientist_src,
        deepscientist_home_template=args.deepscientist_home_template,
        deepscientist_home_root=args.deepscientist_home_root,
        framework=args.framework,
        autoresearch_root=args.autoresearch_root,
        round_budget=args.round_budget,
        agent_timeout_seconds=args.agent_timeout_seconds,
        evaluate_owner=not args.skip_owner,
        protocol_phase=args.protocol_phase,
        campaign_freeze=args.campaign_freeze,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] in {
        "complete",
        "legacy_mechanism_trace_complete",
    } else 1


if __name__ == "__main__":
    raise SystemExit(main())
