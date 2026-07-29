#!/usr/bin/env python3
"""Deploy one immutable held-out evaluator snapshot through the configured jump host."""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import shlex
import stat
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import SAFE_ID, _connect, _run, _safe_root


DEPLOYED_ROOTS = ("agent_seed", "owner_eval")
TRANSIENT_AGENT_FILES = {
    "public_validation_status.json",
    "submission.public-validation.csv",
    "submission.public-validation.json",
    "submission.public-validation.tsv",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mkdir_remote(sftp: Any, path: str) -> None:
    current = "/"
    for part in PurePosixPath(path).parts[1:]:
        current = posixpath.join(current, part)
        try:
            mode = sftp.stat(current).st_mode
        except OSError:
            sftp.mkdir(current)
            continue
        if not stat.S_ISDIR(mode):
            raise ValueError(f"remote path component is not a directory: {current}")


def _deployment_files(source: Path) -> list[Path]:
    files = [
        path
        for root_name in DEPLOYED_ROOTS
        for path in sorted((source / root_name).rglob("*"))
        if path.is_file()
    ]
    transient = [
        path.relative_to(source).as_posix()
        for path in files
        if "__pycache__" in path.parts
        or path.suffix.casefold() in {".pyc", ".pyo"}
        or (
            path.relative_to(source).parts[0] == "agent_seed"
            and path.name in TRANSIENT_AGENT_FILES
        )
    ]
    if transient:
        raise ValueError(
            "local snapshot contains transient runtime files: "
            + ", ".join(sorted(transient))
        )
    return files


def deploy(
    *,
    local_snapshot: Path,
    remote_experiment_root: str,
    task_id: str,
    output: Path,
    timeout: int = 180,
    required_owner_files: tuple[str, ...] = ("launcher.py", "scorer.py"),
) -> dict[str, object]:
    source = local_snapshot.expanduser().resolve()
    destination = output.expanduser().resolve()
    remote_root = _safe_root(remote_experiment_root)
    if SAFE_ID.fullmatch(task_id) is None or task_id in {".", ".."}:
        raise ValueError("unsafe task ID")
    if destination.exists():
        raise FileExistsError(destination)
    for name in ("agent_seed", "owner_eval"):
        if not (source / name).is_dir():
            raise FileNotFoundError(f"local snapshot is missing {name}")
    if (source / "agent_seed" / "public" / "validation_labels.csv").exists():
        raise ValueError("agent seed contains public validation labels")
    if not required_owner_files or any(
        PurePosixPath(name).name != name or name in {"", ".", ".."}
        for name in required_owner_files
    ):
        raise ValueError("required owner files must be safe basenames")
    for name in required_owner_files:
        if not (source / "owner_eval" / name).is_file():
            raise FileNotFoundError(f"owner evaluator is missing {name}")

    files = _deployment_files(source)
    records = [
        {
            "path": path.relative_to(source).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in files
    ]
    remote_snapshot = f"{remote_root}/snapshots/{task_id}"
    jump, target = _connect(timeout)
    try:
        prepare = _run(
            target,
            "\n".join(
                [
                    "set -eu",
                    f"test ! -e {shlex.quote(remote_snapshot)}",
                    f"mkdir -p {shlex.quote(remote_snapshot)}",
                ]
            ),
            timeout=timeout,
        )
        if prepare["return_code"] != 0:
            raise RuntimeError(f"remote snapshot preparation failed: {prepare['stderr']}")
        sftp = target.open_sftp()
        try:
            for root_name in DEPLOYED_ROOTS:
                for path in sorted(
                    value for value in (source / root_name).rglob("*") if value.is_dir()
                ):
                    relative = path.relative_to(source).as_posix()
                    _mkdir_remote(sftp, posixpath.join(remote_snapshot, relative))
            for path in files:
                relative = path.relative_to(source).as_posix()
                remote = posixpath.join(remote_snapshot, relative)
                _mkdir_remote(sftp, posixpath.dirname(remote))
                sftp.put(str(path), remote)
        finally:
            sftp.close()
        quoted_files = " ".join(
            shlex.quote(posixpath.join(remote_snapshot, str(row["path"])))
            for row in records
        )
        verify = _run(
            target,
            "\n".join(
                [
                    "set -eu",
                    f"sha256sum {quoted_files}",
                    f"find {shlex.quote(remote_snapshot)} -type d -exec chmod 0555 {{}} +",
                    f"find {shlex.quote(remote_snapshot)} -type f -exec chmod 0444 {{}} +",
                    (
                        f"test -z \"$(find {shlex.quote(remote_snapshot + '/owner_eval')} "
                        "-perm /222 -print -quit)\""
                    ),
                ]
            ),
            timeout=timeout,
        )
        if verify["return_code"] != 0:
            raise RuntimeError(f"remote snapshot verification failed: {verify['stderr']}")
        observed = [
            line.split(maxsplit=1)[0]
            for line in str(verify["stdout"]).splitlines()
            if line.strip()
        ]
        expected = [str(row["sha256"]) for row in records]
        if observed != expected:
            raise ValueError("remote snapshot file hashes do not match local snapshot")
    finally:
        target.close()
        jump.close()
    report: dict[str, object] = {
        "contract_version": "egab.remote_snapshot_deployment.v1",
        "status": "ok",
        "task_id": task_id,
        "remote_experiment_root": remote_root,
        "remote_snapshot": remote_snapshot,
        "file_count": len(records),
        "files": records,
        "owner_read_only": True,
        "required_owner_files": list(required_owner_files),
        "agent_validation_labels_visible": False,
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-snapshot", required=True, type=Path)
    parser.add_argument("--remote-experiment-root", required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--required-owner-file", action="append")
    args = parser.parse_args(argv)
    report = deploy(
        local_snapshot=args.local_snapshot,
        remote_experiment_root=args.remote_experiment_root,
        task_id=args.task_id,
        output=args.output,
        timeout=args.timeout,
        required_owner_files=tuple(
            args.required_owner_file or ("launcher.py", "scorer.py")
        ),
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
