#!/usr/bin/env python3
"""Run a two-round startup-headroom screen through local DeepScientist."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.llm_srbench_owner_launcher import decide_native_screen
from scripts.run_task_prior_agent_round import TaskPriorAgentRound, run_agent_round


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
EDIT_SURFACE = ("solution.py",)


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


def _quest_id(task_id: str, trial_id: str) -> str:
    identity = f"llmsrb-native-{task_id}-{trial_id}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
    return f"lsrb-{digest}"


def _write_round_contract(
    workspace: Path, *, task_id: str, round_index: int, starter_sha256: str
) -> None:
    _write_json(
        workspace / "run_contract.json",
        {
            "contract_version": "egab.llm_srbench_native_round.v1",
            "task_id": task_id,
            "condition": "NATIVE_screen_only",
            "arm": "NO_PRIOR",
            "round": round_index,
            "round_budget": 2,
            "allowed_edit_surface": list(EDIT_SURFACE),
            "starting_code_sha256": starter_sha256,
            "artifact_bundle_sha256": "0" * 64,
            "proposal_space": "open_equation_program",
            "prior_available": False,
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
        "agent_round_status.json",
        "deepscientist_stdout.log",
        "deepscientist_stderr.log",
        "deepscientist_session.jsonl",
    ):
        source = workspace / name
        if source.is_file():
            shutil.copy2(source, destination / name)


def _owner_round(
    *,
    python: Path,
    snapshot: Path,
    workspace: Path,
    phase: str,
    output: Path,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    command = [
        str(python.expanduser().resolve()),
        str((snapshot / "owner_eval" / "launcher.py").resolve()),
        "--workspace",
        str(workspace.resolve()),
        "--owner-root",
        str((snapshot / "owner_eval").resolve()),
        "--phase",
        phase,
        "--output",
        str(output.resolve()),
    ]
    environment = dict(os.environ)
    environment.pop("DS_JUMP_PASSWORD", None)
    environment.pop("DS_TARGET_PASSWORD", None)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        completed = subprocess.run(
            command,
            cwd=output.parent,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "contract_version": "egab.llm_srbench_owner_process.v1",
            "status": "failed",
            "error": "owner_timeout",
        }
    if not output.is_file():
        return {
            "contract_version": "egab.llm_srbench_owner_process.v1",
            "status": "failed",
            "error": "owner_output_missing",
            "return_code": completed.returncode,
            "stderr_tail": completed.stderr[-1000:],
        }
    report = _load_object(output)
    report["owner_process_return_code"] = completed.returncode
    return report


def run_trial(
    *,
    run_root: Path,
    snapshot: Path,
    trial_id: str,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    deepscientist_home_root: Path,
    agent_timeout_seconds: int = 240,
) -> dict[str, Any]:
    source = snapshot.expanduser().resolve()
    build_manifest = _load_object(source / "build_manifest.json")
    task_id = str(build_manifest["task_id"])
    starter_sha256 = str(build_manifest["starter_sha256"])
    trial = run_root.expanduser().resolve() / "trials" / trial_id
    workspace = trial / "workspace"
    if trial.exists():
        raise FileExistsError(trial)
    shutil.copytree(source / "agent_seed", workspace)
    manifest: dict[str, Any] = {
        "contract_version": "egab.llm_srbench_native_trial.v2",
        "status": "running",
        "counted": False,
        "condition": "NATIVE_screen_only",
        "arm": "NO_PRIOR",
        "framework": "deepscientist",
        "task_id": task_id,
        "trial_id": trial_id,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "round_budget": 2,
        "automatic_retry": False,
        "prior_mounted": False,
        "primary_screen_endpoint": "round1_hidden_nmse",
        "hidden_feedback_revealed_to_agent": False,
        "source_build_manifest": build_manifest,
        "turns": [],
    }
    _write_json(trial / "trial_manifest.json", manifest)
    history: list[dict[str, Any]] = []
    decision_records: list[dict[str, Any]] = []
    hidden_records: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    started = time.perf_counter()
    for round_index, phase in ((1, "development"), (2, "final")):
        _write_round_contract(
            workspace,
            task_id=task_id,
            round_index=round_index,
            starter_sha256=starter_sha256,
        )
        _write_json(workspace / "feedback_history.json", history)
        if history:
            _write_json(workspace / "previous_metrics.json", history[-1])
        (workspace / "round_ledger.md").write_text(
            f"# Round {round_index} pending\n", encoding="utf-8"
        )
        job = TaskPriorAgentRound(
            framework="deepscientist",
            workspace=workspace,
            task_id=task_id,
            arm="NO_PRIOR",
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
            quest_id=_quest_id(task_id, trial_id),
        )
        round_started = time.perf_counter()
        agent_started = time.perf_counter()
        try:
            agent_report = run_agent_round(job)
        except Exception as exc:
            exception_traceback = traceback.format_exc()
            agent_report = {
                "status": "failed",
                "errors": ["agent_runner_exception"],
                "exception_type": type(exc).__name__,
                "exception_message": str(exc)[-8000:],
                "exception_traceback": exception_traceback[-8000:],
            }
        agent_seconds = time.perf_counter() - agent_started
        agent_archive = trial / "turns" / f"round-{round_index:03d}" / "agent"
        _archive(workspace, agent_archive)
        if agent_report.get("status") != "ok":
            failure = {"stage": "agent", "round": round_index, "report": agent_report}
            break
        owner_output = (
            trial / "turns" / f"round-{round_index:03d}" / "owner" / "metrics.json"
        )
        owner_output.parent.mkdir(parents=True, exist_ok=True)
        owner_started = time.perf_counter()
        owner_report = _owner_round(
            python=python,
            snapshot=source,
            workspace=workspace,
            phase=phase,
            output=owner_output,
        )
        hidden_report: dict[str, Any] | None = None
        hidden_seconds = 0.0
        if round_index == 1 and owner_report.get("status") in {
            "ok",
            "invalid_candidate",
        }:
            hidden_output = owner_output.with_name("hidden_shadow_metrics.json")
            hidden_started = time.perf_counter()
            hidden_report = _owner_round(
                python=python,
                snapshot=source,
                workspace=workspace,
                phase="final",
                output=hidden_output,
            )
            hidden_seconds = time.perf_counter() - hidden_started
            hidden_report["owner_split_phase"] = "final"
            hidden_report["phase"] = "round1_hidden"
            hidden_report["round"] = 1
            hidden_report["revealed_to_agent"] = False
        owner_seconds = time.perf_counter() - owner_started
        round_seconds = time.perf_counter() - round_started
        turn = {
            "round": round_index,
            "phase": phase,
            "agent_status": agent_report.get("status"),
            "agent_wall_time_seconds": agent_seconds,
            "owner_status": owner_report.get("status"),
            "owner_wall_time_seconds": owner_seconds,
            "hidden_shadow_status": (
                hidden_report.get("status") if hidden_report is not None else None
            ),
            "hidden_shadow_wall_time_seconds": hidden_seconds,
            "hidden_shadow_revealed_to_agent": False,
            "round_wall_time_seconds": round_seconds,
            "automatic_retry": False,
        }
        manifest["turns"].append(turn)
        if owner_report.get("status") not in {"ok", "invalid_candidate"}:
            failure = {"stage": "owner", "round": round_index, "report": owner_report}
            break
        if hidden_report is not None and hidden_report.get("status") not in {
            "ok",
            "invalid_candidate",
        }:
            failure = {
                "stage": "owner_hidden_shadow",
                "round": round_index,
                "report": hidden_report,
            }
            break
        owner_report["round_wall_time_seconds"] = round_seconds
        history.append(owner_report)
        if hidden_report is not None:
            hidden_report["round_wall_time_seconds"] = round_seconds
            hidden_records.append(hidden_report)
            decision_records.append(hidden_report)
        if phase == "final":
            decision_records.append(owner_report)
        _write_json(trial / "trial_manifest.json", manifest)
    elapsed = time.perf_counter() - started
    if failure is not None:
        status = "failed"
        decision = {
            "admitted": False,
            "decision": "infrastructure_or_protocol_failure",
        }
    else:
        status = "complete"
        decision = decide_native_screen(decision_records)
    manifest.update(
        {
            "status": status,
            "decision": decision,
            "completed_rounds": len(history),
            "public_metrics": history[0] if history else None,
            "round1_hidden_metrics": hidden_records[0] if hidden_records else None,
            "final_metrics": history[-1] if len(history) == 2 else None,
            "failure": failure,
            "wall_time_seconds": elapsed,
        }
    )
    _write_json(trial / "trial_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--trial-id", required=True)
    parser.add_argument("--codex-binary", type=Path, required=True)
    parser.add_argument("--execution-codex-home", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--deepscientist-src", type=Path, required=True)
    parser.add_argument("--deepscientist-home-template", type=Path, required=True)
    parser.add_argument("--deepscientist-home-root", type=Path, required=True)
    parser.add_argument("--agent-timeout-seconds", type=int, default=240)
    args = parser.parse_args(argv)
    report = run_trial(
        run_root=args.run_root,
        snapshot=args.snapshot,
        trial_id=args.trial_id,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        deepscientist_src=args.deepscientist_src,
        deepscientist_home_template=args.deepscientist_home_template,
        deepscientist_home_root=args.deepscientist_home_root,
        agent_timeout_seconds=args.agent_timeout_seconds,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
