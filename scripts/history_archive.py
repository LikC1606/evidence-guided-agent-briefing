#!/usr/bin/env python3
"""Verify preserved history and restore its original layout without running it."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from typing import Any


MANIFEST_PATH = "history/manifest.json"
SCHEMA = "egab.history.v1"


@dataclass(frozen=True)
class HistoryManifest:
    snapshot_commit: str
    entries: tuple[dict[str, Any], ...]

    @property
    def relocated_paths(self) -> dict[str, str]:
        return {entry["original"]: entry["archived"] for entry in self.entries
                if entry["kind"] == "relocated"}

    @property
    def source_bases(self) -> dict[str, str]:
        return {entry["archived"]: entry["original"] for entry in self.entries}


def _relative_path(value: Any) -> str:
    if (not isinstance(value, str) or not value or "\\" in value
            or any(ord(char) < 32 for char in value)
            or PurePosixPath(value).is_absolute()
            or any(part in {"", ".", ".."} for part in value.split("/"))
            or PurePosixPath(value).as_posix() != value):
        raise ValueError(f"invalid repository-relative path: {value!r}")
    return value


def _check_directories(path: Path) -> None:
    """Reject symlinks and nondirectories in all existing path components."""
    for directory in (*reversed(path.parents), path):
        try:
            mode = directory.lstat().st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode):
            raise ValueError(f"symlink directory is not allowed: {directory}")
        if not stat.S_ISDIR(mode):
            raise ValueError(f"parent is not a directory: {directory}")


def _regular_file(root: Path, relative: str) -> tuple[Path, os.stat_result]:
    path = root / relative
    _check_directories(path.parent)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"not a regular file: {relative}")
    return path, info


def load_history(root: Path | str) -> HistoryManifest:
    root = Path(root).resolve()
    path, _ = _regular_file(root, MANIFEST_PATH)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("invalid history schema")
    commit = data.get("snapshot_commit")
    if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError("snapshot_commit must be a 40-character Git hash")
    if not isinstance(data.get("entries"), list):
        raise ValueError("history entries must be a list")
    archived_paths: set[str] = set()
    relocated: set[str] = set()
    snapshots: dict[str, tuple[str, int]] = {}
    entries = []
    for entry in data["entries"]:
        if not isinstance(entry, dict) or set(entry) != {
                "original", "archived", "sha256", "bytes", "kind"}:
            raise ValueError("invalid history entry fields")
        original = _relative_path(entry["original"])
        archived = _relative_path(entry["archived"])
        if not archived.startswith("history/"):
            raise ValueError(f"archived path must be inside history/: {archived}")
        if archived in archived_paths:
            raise ValueError(f"duplicate archived path: {archived}")
        archived_paths.add(archived)
        digest = entry["sha256"]
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError(f"invalid SHA256: {archived}")
        size = entry["bytes"]
        if type(size) is not int or size < 0:
            raise ValueError(f"invalid byte count: {archived}")
        if entry["kind"] == "relocated":
            if original in relocated:
                raise ValueError(f"duplicate relocated original: {original}")
            relocated.add(original)
        elif entry["kind"] == "snapshot":
            signature = (digest, size)
            if original in snapshots and snapshots[original] != signature:
                raise ValueError(f"different snapshots share an original: {original}")
            snapshots[original] = signature
        else:
            raise ValueError(f"invalid history kind: {entry['kind']!r}")
        entries.append(dict(entry))
    return HistoryManifest(commit, tuple(entries))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_entries(root: Path, history: HistoryManifest) -> list[str]:
    errors = []
    for entry in history.entries:
        archived = entry["archived"]
        try:
            path, info = _regular_file(root, archived)
            if info.st_size != entry["bytes"]:
                errors.append(f"{archived}: byte count mismatch")
            if _sha256(path) != entry["sha256"]:
                errors.append(f"{archived}: SHA256 mismatch")
        except (OSError, ValueError) as exc:
            errors.append(f"{archived}: {exc}")
    return errors


def verify_history(root: Path | str) -> list[str]:
    root = Path(root).resolve()
    try:
        history = load_history(root)
    except (OSError, ValueError) as exc:
        return [f"{MANIFEST_PATH}: {exc}"]
    return _verify_entries(root, history)


def _open_directory(path: Path) -> int:
    """Create directories componentwise, refusing symlinks even after preflight."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            try:
                next_descriptor = os.open(part, flags, dir_fd=descriptor)
            except FileNotFoundError:
                try:
                    os.mkdir(part, dir_fd=descriptor)
                except FileExistsError:
                    pass
                next_descriptor = os.open(part, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = next_descriptor
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def restore_history(root: Path | str, output: Path | str) -> int:
    """Restore verified entries outside the repository after a complete preflight."""
    root = Path(root).resolve()
    history = load_history(root)
    errors = _verify_entries(root, history)
    if errors:
        raise ValueError("\n".join(errors))
    requested = Path(output).absolute()
    _check_directories(requested)
    destination = Path(os.path.abspath(requested))
    if destination.is_relative_to(root):
        raise ValueError("restore output must be outside the source repository")
    entries: dict[str, dict[str, Any]] = {}
    modes: dict[str, int] = {}
    for entry in history.entries:
        original = entry["original"]
        _, info = _regular_file(root, entry["archived"])
        mode = stat.S_IMODE(info.st_mode)
        if original in entries:
            previous = entries[original]
            if ((previous["sha256"], previous["bytes"], modes[original])
                    != (entry["sha256"], entry["bytes"], mode)):
                raise ValueError(f"conflicting history entries restore to: {original}")
            continue
        entries[original] = entry
        modes[original] = mode
    for original, entry in entries.items():
        if any(parent.as_posix() in entries for parent in PurePosixPath(original).parents
               if parent != PurePosixPath(".")):
            raise ValueError(f"restore file conflicts with another entry's parent: {original}")
        target = destination / original
        _check_directories(target.parent)
        try:
            info = target.lstat()
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(info.st_mode) or info.st_size != entry["bytes"]
                or _sha256(target) != entry["sha256"]):
            raise ValueError(f"restore target conflict: {target}")
    # No directories, file bytes, or modes are changed before all checks pass.
    for original, entry in entries.items():
        source, _ = _regular_file(root, entry["archived"])
        content = source.read_bytes()
        if (len(content) != entry["bytes"]
                or hashlib.sha256(content).hexdigest() != entry["sha256"]):
            raise ValueError(f"archive changed during restore: {entry['archived']}")
        target = destination / original
        parent_fd = _open_directory(target.parent)
        descriptor = None
        created = False
        try:
            try:
                descriptor = os.open(target.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                     | os.O_NOFOLLOW, 0o600, dir_fd=parent_fd)
                created = True
            except FileExistsError:
                descriptor = os.open(target.name, os.O_RDONLY | os.O_NOFOLLOW,
                                     dir_fd=parent_fd)
                info = os.fstat(descriptor)
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError(f"restore target conflict: {target}")
                with os.fdopen(os.dup(descriptor), "rb") as existing:
                    if existing.read() != content:
                        raise ValueError(f"restore target conflict: {target}")
            if created:
                with os.fdopen(os.dup(descriptor), "wb") as stream:
                    stream.write(content)
            os.fchmod(descriptor, modes[original])
        except BaseException:
            if created:
                os.unlink(target.name, dir_fd=parent_fd)
            raise
        finally:
            if descriptor is not None:
                os.close(descriptor)
            os.close(parent_fd)
    return len(entries)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    subparsers = parser.add_subparsers(dest="command")
    verify = subparsers.add_parser("verify", help="verify preserved file bytes")
    restore = subparsers.add_parser("restore", help="restore the original layout outside this repo")
    for subparser in (verify, restore):
        subparser.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    restore.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "restore":
            count = restore_history(args.root, args.output)
            print(f"History restored ({count} files) to {args.output}")
        else:
            errors = verify_history(args.root)
            if errors:
                raise ValueError("\n".join(errors))
            print(f"History archive verified ({len(load_history(args.root).entries)} files)")
    except (OSError, ValueError) as exc:
        print(f"History archive failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
