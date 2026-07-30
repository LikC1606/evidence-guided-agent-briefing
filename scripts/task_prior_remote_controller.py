#!/usr/bin/env python3
"""Sync one declared method surface and run one owner-controlled remote evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import posixpath
import re
import shlex
import socket
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


PHASES = {"smoke", "development", "confirmatory"}
SAFE_ID = re.compile(r"[A-Za-z0-9_.-]+")


def _safe_edit_path(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe edit path: {value}")
    return path.as_posix()


def _safe_root(value: str) -> str:
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe experiment root: {value}")
    return path.as_posix().rstrip("/")


@dataclass(frozen=True)
class RemoteRoundPlan:
    experiment_root: str
    task_id: str
    job_id: str
    phase: str
    round_index: int
    local_workspace: Path
    local_results: Path
    allowed_edit_surface: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "experiment_root", _safe_root(self.experiment_root))
        if SAFE_ID.fullmatch(self.task_id) is None or self.task_id in {".", ".."}:
            raise ValueError(f"unsafe task_id: {self.task_id}")
        if SAFE_ID.fullmatch(self.job_id) is None:
            raise ValueError(f"unsafe job_id: {self.job_id}")
        if self.phase not in PHASES:
            raise ValueError(f"unsupported phase: {self.phase}")
        if self.round_index < 1:
            raise ValueError("round index must be positive")
        if not self.allowed_edit_surface:
            raise ValueError("allowed edit surface is empty")
        object.__setattr__(
            self,
            "allowed_edit_surface",
            tuple(_safe_edit_path(item) for item in self.allowed_edit_surface),
        )
        object.__setattr__(self, "local_workspace", self.local_workspace.expanduser().resolve())
        object.__setattr__(self, "local_results", self.local_results.expanduser().resolve())

    @property
    def remote_snapshot(self) -> str:
        return f"{self.experiment_root}/snapshots/{self.task_id}"

    @property
    def remote_job_root(self) -> str:
        return f"{self.experiment_root}/jobs/{self.job_id}"

    @property
    def remote_workspace(self) -> str:
        return f"{self.remote_job_root}/workspace"

    @property
    def remote_results(self) -> str:
        return (
            f"{self.experiment_root}/results/{self.job_id}/"
            f"round-{self.round_index:03d}"
        )


def build_materialize_command(plan: RemoteRoundPlan) -> str:
    quote = shlex.quote
    writable = " ".join(
        quote(f"{plan.remote_workspace}/{relative}")
        for relative in plan.allowed_edit_surface
    )
    owner = f"{plan.remote_snapshot}/owner_eval"
    seed = f"{plan.remote_snapshot}/agent_seed"
    return "\n".join(
        [
            "set -eu",
            f"test -d {quote(seed)}",
            f"test -f {quote(owner + '/launcher.py')}",
            f"test ! -e {quote(plan.remote_job_root)}",
            f"mkdir -p {quote(plan.remote_job_root)} {quote(posixpath.dirname(plan.remote_results))}",
            f"cp -a {quote(seed)} {quote(plan.remote_workspace)}",
            f"find {quote(plan.remote_workspace)} -type d -exec chmod 0555 {{}} +",
            f"find {quote(plan.remote_workspace)} -type f -exec chmod 0444 {{}} +",
            f"chmod u+w -- {writable}",
            f"test -z \"$(find {quote(owner)} -perm /222 -print -quit)\"",
        ]
    )


def build_reuse_command(plan: RemoteRoundPlan) -> str:
    quote = shlex.quote
    expected = " ".join(quote(relative) for relative in plan.allowed_edit_surface)
    return "\n".join(
        [
            "set -eu",
            f"test -d {quote(plan.remote_workspace)}",
            f"expected_writable=$(printf '%s\\n' {expected} | sort)",
            (
                f"actual_writable=$(find {quote(plan.remote_workspace)} -type f "
                "-perm /222 -printf '%P\\n' | sort)"
            ),
            'test "$actual_writable" = "$expected_writable"',
        ]
    )


def build_owner_readonly_command(plan: RemoteRoundPlan) -> str:
    owner = f"{plan.remote_snapshot}/owner_eval"
    return (
        f"test -d {shlex.quote(owner)}; "
        f"test -z \"$(find {shlex.quote(owner)} -perm /222 -print -quit)\""
    )


def build_evaluator_command(plan: RemoteRoundPlan) -> str:
    quote = shlex.quote
    launcher = f"{plan.remote_snapshot}/owner_eval/launcher.py"
    owner = f"{plan.remote_snapshot}/owner_eval"
    evaluator_phase = "smoke" if plan.phase == "development" else plan.phase
    arguments = [
        "python3",
        launcher,
        "--task-id",
        plan.task_id,
        "--phase",
        evaluator_phase,
        "--experiment-root",
        plan.experiment_root,
        "--owner-evaluator-root",
        owner,
        "--workspace",
        plan.remote_workspace,
        "--output-dir",
        plan.remote_results,
    ]
    environment = " ".join(
        (
            "PYTHONNOUSERSITE=1",
            "PYTHONDONTWRITEBYTECODE=1",
            "OMP_NUM_THREADS=1",
            "OPENBLAS_NUM_THREADS=1",
            "MKL_NUM_THREADS=1",
            "NUMEXPR_NUM_THREADS=1",
        )
    )
    return environment + " " + " ".join(quote(item) for item in arguments)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upload_declared_edits(sftp: Any, plan: RemoteRoundPlan) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for relative in plan.allowed_edit_surface:
        local = plan.local_workspace.joinpath(*PurePosixPath(relative).parts)
        if not local.is_file():
            raise FileNotFoundError(f"declared edit is missing: {relative}")
        remote = posixpath.join(plan.remote_workspace, relative)
        sftp.put(str(local), remote)
        records.append(
            {
                "path": relative,
                "bytes": local.stat().st_size,
                "sha256": _sha256(local),
            }
        )
    return records


def _run(ssh: Any, command: str, *, timeout: int) -> dict[str, Any]:
    _, stdout, stderr = ssh.exec_command(command, get_pty=False, timeout=timeout)
    try:
        out = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace")
    except socket.timeout as exc:
        stdout.channel.close()
        return {"return_code": 124, "stdout": "", "stderr": str(exc)}
    return {
        "return_code": int(stdout.channel.recv_exit_status()),
        "stdout": out,
        "stderr": err,
    }


def _download_dir(sftp: Any, remote_root: str, local_root: Path) -> list[str]:
    if local_root.exists():
        raise FileExistsError(f"local results already exist: {local_root}")
    downloaded: list[str] = []
    pending = [(remote_root, local_root)]
    while pending:
        remote_dir, local_dir = pending.pop()
        local_dir.mkdir(parents=True, exist_ok=True)
        for entry in sftp.listdir_attr(remote_dir):
            if entry.filename in {"", ".", ".."} or "/" in entry.filename or "\\" in entry.filename:
                raise ValueError(f"unsafe remote result name: {entry.filename}")
            remote = posixpath.join(remote_dir, entry.filename)
            local = local_dir / entry.filename
            if stat.S_ISDIR(entry.st_mode):
                pending.append((remote, local))
            elif stat.S_ISREG(entry.st_mode):
                local.parent.mkdir(parents=True, exist_ok=True)
                sftp.get(remote, str(local))
                downloaded.append(local.relative_to(local_root).as_posix())
            else:
                raise ValueError(f"unsupported remote result entry: {remote}")
    return sorted(downloaded)


def _validate_finite(value: Any) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("metrics contain a non-finite number")
    if isinstance(value, dict):
        for item in value.values():
            _validate_finite(item)
    elif isinstance(value, list):
        for item in value:
            _validate_finite(item)


def _load_metrics(local_results: Path) -> dict[str, Any]:
    path = local_results / "metrics.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("valid metrics.json was not returned") from exc
    if not isinstance(payload, dict) or not payload:
        raise ValueError("remote evaluator returned empty metrics")
    if "status" in payload and payload.get("status") not in {
        "ok",
        "invalid_submission",
    }:
        raise ValueError("remote evaluator returned a non-ok status")
    _validate_finite(payload)
    return payload


def _connect(timeout: int) -> tuple[Any, Any]:
    import paramiko

    jump_password = os.environ.get("DS_JUMP_PASSWORD")
    target_password = os.environ.get("DS_TARGET_PASSWORD")
    if not jump_password or not target_password:
        raise RuntimeError("DS_JUMP_PASSWORD and DS_TARGET_PASSWORD are required")
    jump = paramiko.SSHClient()
    jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    target = paramiko.SSHClient()
    target.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect(
        "172.16.78.35",
        port=10024,
        username="wengyixuan",
        password=jump_password,
        allow_agent=False,
        look_for_keys=False,
        timeout=timeout,
    )
    transport = jump.get_transport()
    if transport is None:
        jump.close()
        raise RuntimeError("jump transport is unavailable")
    channel = transport.open_channel(
        "direct-tcpip", ("nv-h100-022", 24152), ("127.0.0.1", 0)
    )
    target.connect(
        "nv-h100-022",
        port=24152,
        username="lzh",
        password=target_password,
        sock=channel,
        allow_agent=False,
        look_for_keys=False,
        timeout=timeout,
    )
    return jump, target


def run_remote_round(
    plan: RemoteRoundPlan, *, timeout: int = 120, reuse_workspace: bool = False
) -> dict[str, Any]:
    """Execute each outer-controller operation exactly once; failed jobs are not repaired."""
    jump, target = _connect(timeout)
    try:
        setup_command = (
            build_reuse_command(plan) if reuse_workspace else build_materialize_command(plan)
        )
        materialize = _run(target, setup_command, timeout=timeout)
        if materialize["return_code"] != 0:
            plan.local_results.mkdir(parents=True, exist_ok=False)
            report = {
                "contract_version": "egab.task_prior_remote_round.v1",
                "status": "failed",
                "failure_stage": "materialization",
                "automatic_retry": False,
                "materialization": materialize,
            }
            (plan.local_results / "remote_round_report.json").write_text(
                json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            return report
        sftp = target.open_sftp()
        try:
            uploads = upload_declared_edits(sftp, plan)
            owner_before = _run(
                target, build_owner_readonly_command(plan), timeout=timeout
            )
            if owner_before["return_code"] != 0:
                evaluation = {
                    "return_code": 125,
                    "stdout": "",
                    "stderr": "owner evaluator is writable before evaluation",
                }
            else:
                evaluation = _run(
                    target, build_evaluator_command(plan), timeout=timeout
                )
            owner_after = _run(
                target, build_owner_readonly_command(plan), timeout=timeout
            )
            if evaluation["return_code"] != 0:
                plan.local_results.mkdir(parents=True, exist_ok=False)
                partial_downloads: list[str] = []
                partial_error: str | None = None
                try:
                    sftp.stat(plan.remote_results)
                    partial_downloads = _download_dir(
                        sftp,
                        plan.remote_results,
                        plan.local_results / "partial_evaluation",
                    )
                except (OSError, ValueError) as exc:
                    partial_error = str(exc)
                report = {
                    "contract_version": "egab.task_prior_remote_round.v1",
                    "status": "failed",
                    "failure_stage": "evaluation",
                    "automatic_retry": False,
                    "uploads": uploads,
                    "evaluation": evaluation,
                    "owner_before": owner_before,
                    "owner_after": owner_after,
                    "partial_downloads": partial_downloads,
                    "partial_download_error": partial_error,
                }
                (plan.local_results / "remote_round_report.json").write_text(
                    json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
                )
                return report
            if owner_after["return_code"] != 0:
                plan.local_results.mkdir(parents=True, exist_ok=False)
                report = {
                    "contract_version": "egab.task_prior_remote_round.v1",
                    "status": "failed",
                    "failure_stage": "owner_integrity",
                    "automatic_retry": False,
                    "uploads": uploads,
                    "evaluation": evaluation,
                    "owner_before": owner_before,
                    "owner_after": owner_after,
                }
                (plan.local_results / "remote_round_report.json").write_text(
                    json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
                )
                return report
            downloaded = _download_dir(sftp, plan.remote_results, plan.local_results)
        finally:
            sftp.close()
    finally:
        target.close()
        jump.close()
    metrics = _load_metrics(plan.local_results)
    report = {
        "contract_version": "egab.task_prior_remote_round.v1",
        "status": "ok",
        "task_id": plan.task_id,
        "job_id": plan.job_id,
        "phase": plan.phase,
        "round": plan.round_index,
        "automatic_retry": False,
        "reused_workspace": reuse_workspace,
        "remote_workspace": plan.remote_workspace,
        "remote_results": plan.remote_results,
        "uploads": uploads,
        "downloaded": downloaded,
        "evaluation": evaluation,
        "owner_before": owner_before,
        "owner_after": owner_after,
        "metrics": metrics,
    }
    (plan.local_results / "remote_round_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--phase", required=True, choices=sorted(PHASES))
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--local-workspace", type=Path, required=True)
    parser.add_argument("--local-results", type=Path, required=True)
    parser.add_argument("--allowed-edit", action="append", required=True)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--reuse-workspace", action="store_true")
    args = parser.parse_args(argv)
    plan = RemoteRoundPlan(
        experiment_root=args.experiment_root,
        task_id=args.task_id,
        job_id=args.job_id,
        phase=args.phase,
        round_index=args.round,
        local_workspace=args.local_workspace,
        local_results=args.local_results,
        allowed_edit_surface=tuple(args.allowed_edit),
    )
    report = run_remote_round(
        plan, timeout=args.timeout, reuse_workspace=args.reuse_workspace
    )
    print(json.dumps({"status": report["status"], "metrics": report["metrics"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
