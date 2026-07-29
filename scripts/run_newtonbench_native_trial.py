#!/usr/bin/env python3
"""Deploy and run one NATIVE NewtonBench trial through local DeepScientist."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.run_task_prior_agent_round import TaskPriorAgentRound, run_agent_round
from scripts.task_prior_remote_controller import (
    RemoteRoundPlan,
    _connect,
    _run,
    run_remote_round,
)


EDIT_SURFACE = ("action.json", "discovered_law.py")


def _load_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"valid JSON object required: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_remote_root(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or any(
            part != "/" and re.fullmatch(r"[A-Za-z0-9._-]+", part) is None
            for part in path.parts
        )
    ):
        raise ValueError("remote experiment root must be an absolute safe path")
    return path.as_posix().rstrip("/")


def _snapshot_checksums(snapshot: Path) -> list[tuple[str, str]]:
    records: list[tuple[str, str]] = []
    for path in sorted(snapshot.rglob("*")):
        if path.is_file() and path.name != "DEPLOY_SHA256SUMS":
            records.append((_sha256(path), path.relative_to(snapshot).as_posix()))
    return records


def _mkdir_remote(sftp: Any, path: str) -> None:
    current = "/" if path.startswith("/") else ""
    for part in PurePosixPath(path).parts:
        if part == "/":
            continue
        current = posixpath.join(current, part)
        try:
            sftp.stat(current)
        except OSError:
            sftp.mkdir(current)


def deploy_snapshot(
    *, snapshot: Path, remote_experiment_root: str, task_id: str, report_path: Path
) -> dict[str, Any]:
    local = snapshot.expanduser().resolve()
    if not (local / "owner_eval/launcher.py").is_file():
        raise ValueError("local owner snapshot is incomplete")
    remote_root = _safe_remote_root(remote_experiment_root)
    remote_snapshot = f"{remote_root}/snapshots/{task_id}"
    checksums = _snapshot_checksums(local)
    checksum_bytes = "".join(
        f"{digest}  {relative}\n" for digest, relative in checksums
    ).encode("ascii")
    checksum_file = tempfile.NamedTemporaryFile(delete=False)
    try:
        checksum_file.write(checksum_bytes)
        checksum_file.close()
        checksum_path = Path(checksum_file.name)
        quote = shlex.quote
        jump, target = _connect(120)
        try:
            prepare = _run(
                target,
                "\n".join(
                    [
                        "set -eu",
                        f"test ! -e {quote(remote_snapshot)}",
                        f"mkdir -p {quote(remote_snapshot)}",
                    ]
                ),
                timeout=120,
            )
            if prepare["return_code"] != 0:
                raise RuntimeError(f"remote snapshot path is not fresh: {prepare['stderr']}")
            sftp = target.open_sftp()
            try:
                for directory in sorted(
                    [path for path in local.rglob("*") if path.is_dir()],
                    key=lambda path: len(path.parts),
                ):
                    relative = directory.relative_to(local).as_posix()
                    _mkdir_remote(sftp, posixpath.join(remote_snapshot, relative))
                uploaded: list[str] = []
                for path in sorted(local.rglob("*")):
                    if not path.is_file() or path.name == "DEPLOY_SHA256SUMS":
                        continue
                    relative = path.relative_to(local).as_posix()
                    remote = posixpath.join(remote_snapshot, relative)
                    _mkdir_remote(sftp, posixpath.dirname(remote))
                    sftp.put(str(path), remote)
                    uploaded.append(relative)
                sftp.put(
                    str(checksum_path),
                    posixpath.join(remote_snapshot, "DEPLOY_SHA256SUMS"),
                )
                uploaded.append("DEPLOY_SHA256SUMS")
            finally:
                sftp.close()
            verify = _run(
                target,
                "\n".join(
                    [
                        "set -eu",
                        f"cd {quote(remote_snapshot)}",
                        "sha256sum -c DEPLOY_SHA256SUMS",
                        (
                            f"find {quote(remote_snapshot)} -type d "
                            "-exec chmod 0555 {} +"
                        ),
                        (
                            f"find {quote(remote_snapshot)} -type f "
                            "-exec chmod 0444 {} +"
                        ),
                        (
                            f"test -z \"$(find {quote(remote_snapshot + '/owner_eval')} "
                            "-perm /222 -print -quit)\""
                        ),
                    ]
                ),
                timeout=180,
            )
            if verify["return_code"] != 0:
                raise RuntimeError(
                    f"remote snapshot verification failed: {verify['stderr']}"
                )
        finally:
            target.close()
            jump.close()
    finally:
        checksum_file.close()
        checksum_path.unlink(missing_ok=True)
    report = {
        "contract_version": "egab.task_prior_snapshot_deployment.v1",
        "status": "ok",
        "task_id": task_id,
        "remote_snapshot": remote_snapshot,
        "file_count": len(uploaded),
        "automatic_retry": False,
        "owner_read_only": True,
        "checksum_verification_return_code": verify["return_code"],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def _write_action(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def run_owner_smoke(
    *, run_root: Path, snapshot: Path, remote_experiment_root: str, task_id: str
) -> dict[str, Any]:
    root = run_root / "owner_smoke"
    workspace = root / "workspace"
    if root.exists():
        raise FileExistsError(f"owner smoke already exists: {root}")
    shutil.copytree(snapshot / "agent_seed", workspace)
    _write_action(
        workspace / "action.json",
        {
            "action": "experiment",
            "round": 1,
            "experiments": [
                {"k": 1.0, "A": 0.001, "delta_T": 100.0, "d": 0.1}
            ],
        },
    )
    local_results = root / "owner_results"
    plan = RemoteRoundPlan(
        experiment_root=remote_experiment_root,
        task_id=task_id,
        job_id="owner-smoke-newtonbench-fourier",
        phase="smoke",
        round_index=1,
        local_workspace=workspace,
        local_results=local_results,
        allowed_edit_surface=EDIT_SURFACE,
    )
    report = run_remote_round(plan, timeout=180, reuse_workspace=False)
    if report.get("status") != "ok":
        return report
    feedback = _load_object(local_results / "feedback.json")
    serialized = json.dumps(feedback).lower()
    forbidden = ["rmsle", "exact_accuracy", "ground_truth", "target_formula"]
    leakage = [term for term in forbidden if term in serialized]
    smoke = {
        "contract_version": "egab.newtonbench_owner_smoke.v1",
        "status": "ok" if not leakage else "failed",
        "task_id": task_id,
        "measurement_count": report["metrics"].get("measurement_count"),
        "feedback_leakage_terms": leakage,
        "owner_before": report.get("owner_before"),
        "owner_after": report.get("owner_after"),
        "automatic_retry": False,
    }
    (root / "owner_smoke_report.json").write_text(
        json.dumps(smoke, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return smoke


def _write_run_contract(
    *, workspace: Path, task_id: str, round_index: int, starting_hash: str
) -> None:
    payload = {
        "contract_version": "egab.newtonbench_native_round.v1",
        "task_id": task_id,
        "condition": "NATIVE",
        "arm": "NO_PRIOR",
        "round": round_index,
        "round_budget": 10,
        "allowed_edit_surface": list(EDIT_SURFACE),
        "starting_code_sha256": starting_hash,
        "artifact_bundle_sha256": "0" * 64,
        "proposal_space": "open_expression",
        "prior_available": False,
        "online_prior_update": False,
        "owner_feedback_only": True,
    }
    (workspace / "run_contract.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _archive_agent_turn(workspace: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    names = (
        "action.json",
        "discovered_law.py",
        "round_ledger.md",
        "agent_round_status.json",
        "deepscientist_stdout.log",
        "deepscientist_stderr.log",
        "deepscientist_session.jsonl",
    )
    for name in names:
        path = workspace / name
        if path.is_file():
            shutil.copy2(path, destination / name)


def _environment_snapshot(codex_binary: Path, source_snapshot: Path) -> dict[str, Any]:
    codex = subprocess.run(
        [str(codex_binary), "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    return {
        "python": sys.version,
        "platform": sys.platform,
        "codex_binary": str(codex_binary.resolve()),
        "codex_binary_sha256": _sha256(codex_binary),
        "codex_version": codex.stdout.strip(),
        "source_build_manifest": _load_object(source_snapshot / "build_manifest.json"),
    }


def run_native_trial(
    *,
    run_root: Path,
    snapshot: Path,
    remote_experiment_root: str,
    task_id: str,
    trial_id: str,
    max_turns: int,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    deepscientist_home_root: Path,
) -> dict[str, Any]:
    trial = run_root / "trials" / trial_id
    workspace = trial / "workspace"
    if trial.exists():
        raise FileExistsError(f"trial already exists: {trial}")
    shutil.copytree(snapshot / "agent_seed", workspace)
    manifest = _load_object(snapshot / "build_manifest.json")
    starting_hash = str(manifest["agent_seed_sha256"])
    trial.mkdir(parents=True, exist_ok=True)
    trial_manifest = {
        "contract_version": "egab.newtonbench_native_trial.v1",
        "status": "running",
        "counted": False,
        "condition": "NATIVE",
        "runner_arm": "NO_PRIOR",
        "task_id": task_id,
        "trial_id": trial_id,
        "max_turns": max_turns,
        "model": "gpt-5.4",
        "reasoning_effort": "medium",
        "framework": "deepscientist",
        "prior_mounted": False,
        "automatic_retry": False,
        "environment": _environment_snapshot(codex_binary, snapshot),
        "turns": [],
    }
    (trial / "trial_manifest.json").write_text(
        json.dumps(trial_manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    history: list[dict[str, Any]] = []
    final_metrics: dict[str, Any] | None = None
    failure: dict[str, Any] | None = None
    started = time.perf_counter()
    for round_index in range(1, max_turns + 1):
        _write_action(
            workspace / "action.json",
            {"action": "pending", "round": round_index},
        )
        (workspace / "round_ledger.md").write_text(
            f"# Round {round_index} pending\n", encoding="utf-8"
        )
        _write_run_contract(
            workspace=workspace,
            task_id=task_id,
            round_index=round_index,
            starting_hash=starting_hash,
        )
        (workspace / "feedback_history.json").write_text(
            json.dumps(history, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        if history:
            (workspace / "previous_metrics.json").write_text(
                json.dumps(history[-1], indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        job = TaskPriorAgentRound(
            framework="deepscientist",
            workspace=workspace,
            task_id=task_id,
            arm="NO_PRIOR",
            round_index=round_index,
            codex_binary=codex_binary,
            execution_codex_home=execution_codex_home,
            model="gpt-5.4",
            reasoning_effort="medium",
            timeout_seconds=900,
            python=python,
            deepscientist_src=deepscientist_src,
            deepscientist_home=deepscientist_home_root / trial_id,
            deepscientist_home_template=deepscientist_home_template,
            quest_id=f"newtonbench-{trial_id}",
        )
        agent_started = time.perf_counter()
        agent_report = run_agent_round(job)
        agent_seconds = time.perf_counter() - agent_started
        agent_archive = trial / "turns" / f"round-{round_index:03d}" / "agent"
        _archive_agent_turn(workspace, agent_archive)
        if agent_report.get("status") != "ok":
            failure = {
                "stage": "agent",
                "round": round_index,
                "report": agent_report,
            }
            break
        action = _load_object(workspace / "action.json")
        if action.get("round") != round_index or action.get("action") not in {
            "experiment",
            "final",
        }:
            failure = {
                "stage": "action_contract",
                "round": round_index,
                "action": action,
            }
            break
        owner_results = trial / "turns" / f"round-{round_index:03d}" / "owner"
        remote_plan = RemoteRoundPlan(
            experiment_root=remote_experiment_root,
            task_id=task_id,
            job_id=trial_id,
            phase="development",
            round_index=round_index,
            local_workspace=workspace,
            local_results=owner_results,
            allowed_edit_surface=EDIT_SURFACE,
        )
        owner_started = time.perf_counter()
        owner_report = run_remote_round(
            remote_plan, timeout=240, reuse_workspace=round_index > 1
        )
        owner_seconds = time.perf_counter() - owner_started
        turn_record = {
            "round": round_index,
            "action": action.get("action"),
            "agent_status": agent_report.get("status"),
            "agent_wall_time_seconds": agent_seconds,
            "owner_status": owner_report.get("status"),
            "owner_wall_time_seconds": owner_seconds,
            "automatic_retry": False,
        }
        trial_manifest["turns"].append(turn_record)
        if owner_report.get("status") != "ok":
            failure = {
                "stage": "owner",
                "round": round_index,
                "report": owner_report,
            }
            break
        feedback = _load_object(owner_results / "feedback.json")
        history.append(feedback)
        if action["action"] == "final":
            final_metrics = dict(owner_report["metrics"])
            break
        (trial / "trial_manifest.json").write_text(
            json.dumps(trial_manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    elapsed = time.perf_counter() - started
    if failure is not None:
        status = "failed"
        decision = "infrastructure_or_protocol_failure"
    elif final_metrics is None:
        status = "inconclusive"
        decision = "reject_no_final_within_budget"
    else:
        status = "complete"
        exact = float(final_metrics.get("functional_exact_accuracy", 0.0))
        rmsle = float(final_metrics.get("rmsle", 1_000_000.0))
        decision = (
            "saturated_native_reject_task"
            if exact == 1.0 and len(trial_manifest["turns"]) <= 2
            else "retain_for_additional_native_trials"
            if exact == 1.0 or rmsle < 1.0
            else "native_failed_to_make_headroom_progress"
        )
    trial_manifest.update(
        {
            "status": status,
            "decision": decision,
            "wall_time_seconds": elapsed,
            "completed_turns": len(trial_manifest["turns"]),
            "final_metrics": final_metrics,
            "failure": failure,
        }
    )
    (trial / "trial_manifest.json").write_text(
        json.dumps(trial_manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return trial_manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--run-root", type=Path, required=True)
    common.add_argument("--snapshot", type=Path, required=True)
    common.add_argument("--remote-experiment-root", required=True)
    common.add_argument("--task-id", required=True)

    deploy = subparsers.add_parser("deploy", parents=[common])
    deploy.add_argument("--report", type=Path, required=True)
    subparsers.add_parser("owner-smoke", parents=[common])
    run = subparsers.add_parser("run", parents=[common])
    run.add_argument("--trial-id", required=True)
    run.add_argument("--max-turns", type=int, default=10)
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
        report = run_owner_smoke(
            run_root=args.run_root,
            snapshot=args.snapshot,
            remote_experiment_root=args.remote_experiment_root,
            task_id=args.task_id,
        )
    else:
        if not 1 <= args.max_turns <= 10:
            raise ValueError("max turns must be between 1 and 10")
        report = run_native_trial(
            run_root=args.run_root,
            snapshot=args.snapshot,
            remote_experiment_root=args.remote_experiment_root,
            task_id=args.task_id,
            trial_id=args.trial_id,
            max_turns=args.max_turns,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            deepscientist_src=args.deepscientist_src,
            deepscientist_home_template=args.deepscientist_home_template,
            deepscientist_home_root=args.deepscientist_home_root,
        )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("status") in {"ok", "complete", "inconclusive"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
