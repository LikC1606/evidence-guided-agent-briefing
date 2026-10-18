#!/usr/bin/env python3
"""Report files that should be reviewed before publishing the repository."""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
import subprocess
from pathlib import Path
from typing import Any

try:
    from .history_archive import MANIFEST_PATH, HistoryManifest, load_history
except ImportError:
    from history_archive import MANIFEST_PATH, HistoryManifest, load_history


IGNORED_RELEASE_DIRS = {"artifacts", "handoffs", "tmp", "literature/task-bootstrap"}
SENSITIVE_FILENAMES = {"auth.json", ".env"}
ARCHIVE_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".zip", ".gz")
DEFAULT_MAX_FILE_BYTES = 5 * 1024 * 1024
SKIP_DIRS = {".git", ".pytest_cache", "__pycache__", ".mypy_cache", ".ruff_cache", ".venv", "node_modules"}
REVIEWED_ARCHIVE_SHA256 = {
    # Public HumanEval data; provenance is recorded in the release checklist.
    "plan/egab-reflexion-20261013/data/HumanEval.jsonl.gz": "b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef",
}
RECOMMENDED_ACTIONS = {
    "ignored_release_path": "remove from release or keep untracked",
    "sensitive_filename": "delete or move outside the repository before publishing",
    "archive_file": "delete generated archive or document why it must be released",
    "large_file": "move to external storage or justify in release notes",
}


class ReleaseIndexError(RuntimeError):
    """Git tracking information could not be read safely."""


class ReleaseHistoryError(RuntimeError):
    """Historical release exceptions could not be checked safely."""


def finding(path: str, reason: str) -> dict[str, str]:
    return {
        "path": path,
        "reason": reason,
        "recommended_action": RECOMMENDED_ACTIONS[reason],
    }


def finding_group(path: str) -> str:
    return path.split("/", 1)[0]


def grouped_findings(findings: list[dict[str, str]]) -> list[dict[str, Any]]:
    counts: dict[tuple[str, str], int] = {}
    for item in findings:
        key = (finding_group(item["path"]), item["reason"])
        counts[key] = counts.get(key, 0) + 1
    return [
        {
            "group": group,
            "reason": reason,
            "count": count,
            "recommended_action": RECOMMENDED_ACTIONS[reason],
        }
        for (group, reason), count in sorted(counts.items())
    ]


def is_under_ignored_release_dir(path: Path) -> bool:
    parts = path.parts
    if "literature" in parts:
        index = parts.index("literature")
        if len(parts) > index + 1 and parts[index + 1] == "task-bootstrap":
            return True
    return any(part in {"artifacts", "handoffs", "tmp"} for part in parts)


def archive_file(path: Path) -> bool:
    name = path.name.lower()
    return any(name.endswith(suffix) for suffix in ARCHIVE_SUFFIXES)


def tracked_release_paths(root: Path) -> set[str]:
    root = root.expanduser().resolve()
    for directory in (root, *root.parents):
        try:
            (directory / ".git").lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise ReleaseIndexError(f"Cannot inspect Git metadata for {root}: {exc}") from exc
        break
    else:
        return set()

    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "-z", "--", "."],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReleaseIndexError(f"Cannot read Git index for {root}: {exc}") from exc
    if result.returncode != 0:
        raise ReleaseIndexError(f"Cannot read Git index for {root}: git ls-files exited with code {result.returncode}")
    return set(result.stdout.split("\0")) - {""}


def reviewed_archive(path: Path, rel_path: str) -> bool:
    expected_digest = REVIEWED_ARCHIVE_SHA256.get(rel_path)
    if expected_digest is None or not stat.S_ISREG(path.lstat().st_mode):
        return False
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == expected_digest


def reviewed_history_archives(root: Path, tracked_paths: set[str]) -> set[str]:
    """Carry a specific reviewed archive across its verified, possibly unstaged move."""
    manifest_path = root / MANIFEST_PATH
    if not manifest_path.exists() and not manifest_path.is_symlink():
        return set()
    try:
        history: HistoryManifest = load_history(root)
    except (OSError, ValueError) as exc:
        raise ReleaseHistoryError(f"Cannot validate history manifest: {exc}") from exc
    approved = set()
    for entry in history.entries:
        original, archived = entry["original"], entry["archived"]
        expected_digest = REVIEWED_ARCHIVE_SHA256.get(original)
        if (entry["kind"] != "relocated" or expected_digest is None
                or archived != "history/" + original or entry["sha256"] != expected_digest
                or not ({original, archived} & tracked_paths)):
            continue
        path = root / archived
        try:
            if (any(parent.is_symlink() for parent in path.parents if parent != root)
                    or path.lstat().st_size != entry["bytes"]
                    or not reviewed_archive(path, original)):
                continue
        except OSError:
            continue
        approved.add(archived)
    return approved


def iter_release_files(root: Path):
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            yield path


def scan_release_cleanliness(root: Path, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES) -> dict[str, Any]:
    root = root.expanduser().resolve()
    tracked_paths = tracked_release_paths(root)
    reviewed_history = reviewed_history_archives(root, tracked_paths)
    findings: list[dict[str, str]] = []
    for path in iter_release_files(root):
        rel_path = path.relative_to(root).as_posix()
        tracked_evidence = rel_path.startswith("artifacts/") and rel_path in tracked_paths
        if is_under_ignored_release_dir(path.relative_to(root)) and not tracked_evidence:
            findings.append(finding(rel_path, "ignored_release_path"))
        if path.name in SENSITIVE_FILENAMES or path.suffix in {".env", ".key", ".pem"}:
            findings.append(finding(rel_path, "sensitive_filename"))
        if (archive_file(path) and rel_path not in reviewed_history
                and not (rel_path in tracked_paths and reviewed_archive(path, rel_path))):
            findings.append(finding(rel_path, "archive_file"))
        if path.stat().st_size > max_file_bytes:
            findings.append(finding(rel_path, "large_file"))
    findings = sorted(findings, key=lambda item: (item["path"], item["reason"]))
    return {
        "status": "ok" if not findings else "needs_review",
        "finding_count": len(findings),
        "grouped_findings": grouped_findings(findings),
        "findings": findings,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        payload = scan_release_cleanliness(args.root, args.max_file_bytes)
    except (ReleaseIndexError, ReleaseHistoryError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 1
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
