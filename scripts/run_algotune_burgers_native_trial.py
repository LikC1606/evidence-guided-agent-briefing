#!/usr/bin/env python3
"""Deploy, smoke, and run the two-round AlgoTune Burgers native canary."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_newtonbench_native_trial import deploy_snapshot
from scripts.run_task_prior_agent_round import TaskPriorAgentRound, run_agent_round
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


TASK_ID = "algotune-pde-burgers1d-native-v0"
EDIT_SURFACE = ("solver.py",)
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_contract(
    workspace: Path,
    round_index: int,
    starter_sha256: str,
    *,
    task_id: str = TASK_ID,
    edit_surface: tuple[str, ...] = EDIT_SURFACE,
    proposal_space: str = "open_python_solver",
) -> None:
    _write_json(
        workspace / "run_contract.json",
        {
            "contract_version": "egab.native_headroom_round.v1",
            "task_id": task_id,
            "condition": "NATIVE",
            "arm": "NO_PRIOR",
            "round": round_index,
            "round_budget": 2,
            "allowed_edit_surface": list(edit_surface),
            "starting_code_sha256": starter_sha256,
            "artifact_bundle_sha256": "0" * 64,
            "proposal_space": proposal_space,
            "prior_available": False,
            "online_prior_update": False,
            "owner_feedback_only": True,
        },
    )


def _archive(
    workspace: Path, destination: Path, edit_surface: tuple[str, ...] = EDIT_SURFACE
) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    names = (
        *edit_surface,
        "round_ledger.md",
        "prior_use_trace.json",
        "agent_round_status.json",
        "deepscientist_stdout.log",
        "deepscientist_stderr.log",
        "deepscientist_session.jsonl",
    )
    for name in dict.fromkeys(names):
        source = workspace / name
        if source.is_file():
            shutil.copy2(source, destination / name)


def owner_smoke(
    *,
    run_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
    task_id: str = TASK_ID,
    edit_surface: tuple[str, ...] = EDIT_SURFACE,
) -> dict[str, Any]:
    root = run_root / "owner_smoke"
    workspace = root / "workspace"
    if root.exists():
        raise FileExistsError(root)
    shutil.copytree(snapshot / "agent_seed", workspace)
    results = root / "owner_results"
    report = run_remote_round(
        RemoteRoundPlan(
            experiment_root=remote_experiment_root,
            task_id=task_id,
            job_id=f"owner-smoke-{task_id}",
            phase="smoke",
            round_index=1,
            local_workspace=workspace,
            local_results=results,
            allowed_edit_surface=edit_surface,
        ),
        timeout=300,
        reuse_workspace=False,
    )
    if report.get("status") != "ok":
        return report
    metrics = report["metrics"]
    smoke = {
        "contract_version": "egab.native_headroom_owner_smoke.v1",
        "status": "ok",
        "task_id": task_id,
        "correctness_rate": metrics.get("correctness_rate"),
        "mean_speedup": metrics.get("mean_speedup"),
        "problem_count": metrics.get("problem_count"),
        "owner_before": report.get("owner_before"),
        "owner_after": report.get("owner_after"),
        "automatic_retry": False,
    }
    _write_json(root / "owner_smoke_report.json", smoke)
    return smoke


def run_trial(
    *,
    run_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
    trial_id: str,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    deepscientist_home_root: Path,
    task_id: str = TASK_ID,
    edit_surface: tuple[str, ...] = EDIT_SURFACE,
) -> dict[str, Any]:
    trial = run_root / "trials" / trial_id
    workspace = trial / "workspace"
    if trial.exists():
        raise FileExistsError(trial)
    shutil.copytree(snapshot / "agent_seed", workspace)
    build_manifest = _load_object(snapshot / "build_manifest.json")
    task_contract = _load_object(snapshot / "agent_seed" / "task_contract.json")
    starter_sha256 = str(build_manifest["starter_sha256"])
    metric_key = str(task_contract.get("metric_key") or "mean_speedup")
    metric_direction = str(task_contract.get("metric_direction") or "increase")
    proposal_space = str(task_contract.get("proposal_space") or "open_python_solver")
    manifest: dict[str, Any] = {
        "contract_version": "egab.native_headroom_trial.v1",
        "status": "running",
        "counted": False,
        "condition": "NATIVE",
        "runner_arm": "NO_PRIOR",
        "task_id": task_id,
        "trial_id": trial_id,
        "round_budget": 2,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "framework": "deepscientist",
        "prior_mounted": False,
        "automatic_retry": False,
        "source_build_manifest": build_manifest,
        "metric_key": metric_key,
        "metric_direction": metric_direction,
        "turns": [],
    }
    trial.mkdir(parents=True, exist_ok=True)
    _write_json(trial / "trial_manifest.json", manifest)
    history: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    started = time.perf_counter()
    for round_index in (1, 2):
        _write_contract(
            workspace,
            round_index,
            starter_sha256,
            task_id=task_id,
            edit_surface=edit_surface,
            proposal_space=proposal_space,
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
            timeout_seconds=900,
            python=python,
            deepscientist_src=deepscientist_src,
            deepscientist_home=deepscientist_home_root / trial_id,
            deepscientist_home_template=deepscientist_home_template,
            quest_id=f"native-headroom-{task_id}-{trial_id}",
        )
        agent_started = time.perf_counter()
        agent_report = run_agent_round(job)
        agent_seconds = time.perf_counter() - agent_started
        agent_archive = trial / "turns" / f"round-{round_index:03d}" / "agent"
        _archive(workspace, agent_archive, edit_surface)
        if agent_report.get("status") != "ok":
            failure = {"stage": "agent", "round": round_index, "report": agent_report}
            break
        owner_results = trial / "turns" / f"round-{round_index:03d}" / "owner"
        phase = "development" if round_index == 1 else "confirmatory"
        owner_started = time.perf_counter()
        owner_report = run_remote_round(
            RemoteRoundPlan(
                experiment_root=remote_experiment_root,
                task_id=task_id,
                job_id=trial_id,
                phase=phase,
                round_index=round_index,
                local_workspace=workspace,
                local_results=owner_results,
                allowed_edit_surface=edit_surface,
            ),
            timeout=300,
            reuse_workspace=round_index > 1,
        )
        owner_seconds = time.perf_counter() - owner_started
        manifest["turns"].append(
            {
                "round": round_index,
                "split": "public" if round_index == 1 else "hidden",
                "agent_status": agent_report.get("status"),
                "agent_wall_time_seconds": agent_seconds,
                "owner_status": owner_report.get("status"),
                "owner_wall_time_seconds": owner_seconds,
                "automatic_retry": False,
            }
        )
        if owner_report.get("status") != "ok":
            failure = {"stage": "owner", "round": round_index, "report": owner_report}
            break
        feedback = _load_object(owner_results / "feedback.json")
        history.append(feedback)
        _write_json(trial / "trial_manifest.json", manifest)
    elapsed = time.perf_counter() - started
    final_metrics = history[-1] if len(history) == 2 else None
    if failure is not None:
        status = "failed"
        decision = "infrastructure_or_protocol_failure"
    elif final_metrics is None:
        status = "inconclusive"
        decision = "missing_hidden_endpoint"
    elif (
        not bool(final_metrics.get("submission_valid", True))
        or float(final_metrics.get("correctness_rate", 0.0)) < 1.0
    ):
        status = "complete"
        decision = "reject_native_invalid"
    else:
        status = "complete"
        final_value = float(final_metrics.get(metric_key, float("nan")))
        baseline_payload = build_manifest.get("baseline_metric")
        if isinstance(baseline_payload, dict):
            baseline_value = float(baseline_payload.get("hidden", float("nan")))
        elif metric_key == "mean_speedup":
            baseline_value = 1.0
        else:
            baseline_value = float("nan")
        minimum_improvement = float(
            build_manifest.get(
                "minimum_native_improvement", 0.05 if metric_key == "mean_speedup" else 0.02
            )
        )
        native_ceiling = build_manifest.get("native_ceiling_threshold")
        if not math.isfinite(final_value) or not math.isfinite(baseline_value):
            status = "inconclusive"
            decision = "missing_comparable_native_metric"
        else:
            delta = (
                final_value - baseline_value
                if metric_direction == "increase"
                else baseline_value - final_value
            )
            if delta < minimum_improvement:
                decision = "reject_no_native_improvement"
            elif (
                native_ceiling is not None
                and metric_direction == "increase"
                and final_value >= float(native_ceiling)
            ):
                decision = "reject_native_ceiling"
            else:
                decision = "retain_for_prior_feasibility"
            manifest["native_comparison"] = {
                "metric_key": metric_key,
                "metric_direction": metric_direction,
                "baseline_hidden": baseline_value,
                "native_hidden": final_value,
                "improvement": delta,
                "minimum_improvement": minimum_improvement,
                "native_ceiling_threshold": native_ceiling,
            }
    manifest.update(
        {
            "status": status,
            "decision": decision,
            "completed_rounds": len(history),
            "public_metrics": history[0] if history else None,
            "final_metrics": final_metrics,
            "failure": failure,
            "wall_time_seconds": elapsed,
        }
    )
    _write_json(trial / "trial_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--run-root", type=Path, required=True)
    common.add_argument("--snapshot", type=Path, required=True)
    common.add_argument("--remote-experiment-root", required=True)
    common.add_argument("--task-id", default=TASK_ID)
    common.add_argument("--edit-surface", nargs="+", default=list(EDIT_SURFACE))
    deploy = commands.add_parser("deploy", parents=[common])
    deploy.add_argument("--report", type=Path, required=True)
    commands.add_parser("owner-smoke", parents=[common])
    run = commands.add_parser("run", parents=[common])
    run.add_argument("--trial-id", required=True)
    run.add_argument("--codex-binary", type=Path, required=True)
    run.add_argument("--execution-codex-home", type=Path, required=True)
    run.add_argument("--python", type=Path, required=True)
    run.add_argument("--deepscientist-src", type=Path, required=True)
    run.add_argument("--deepscientist-home-template", type=Path, required=True)
    run.add_argument("--deepscientist-home-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "deploy":
        report = deploy_snapshot(
            snapshot=args.snapshot,
            remote_experiment_root=args.remote_experiment_root,
            task_id=args.task_id,
            report_path=args.report,
        )
    elif args.command == "owner-smoke":
        report = owner_smoke(
            run_root=args.run_root,
            snapshot=args.snapshot,
            remote_experiment_root=args.remote_experiment_root,
            task_id=args.task_id,
            edit_surface=tuple(args.edit_surface),
        )
    else:
        report = run_trial(
            run_root=args.run_root,
            snapshot=args.snapshot,
            remote_experiment_root=args.remote_experiment_root,
            trial_id=args.trial_id,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            deepscientist_src=args.deepscientist_src,
            deepscientist_home_template=args.deepscientist_home_template,
            deepscientist_home_root=args.deepscientist_home_root,
            task_id=args.task_id,
            edit_surface=tuple(args.edit_surface),
        )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("status") in {"ok", "complete", "inconclusive"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
