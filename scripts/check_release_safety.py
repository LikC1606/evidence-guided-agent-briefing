#!/usr/bin/env python3
"""Check for obvious secrets and private workstation paths before release."""

from __future__ import annotations

import argparse
import hashlib
import re
import stat
import subprocess
import sys
from pathlib import Path

try:
    from .history_archive import MANIFEST_PATH, load_history
except ImportError:
    from history_archive import MANIFEST_PATH, load_history

SECRET_PATTERNS = [
    re.compile(r"\bsk-(?:proj-[A-Za-z0-9_-]{20,}|[A-Za-z0-9]{20,})\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(
        r"\b(?:[A-Z0-9_]*API_KEY|api[_-]?key|access[_-]?token|client[_-]?secret|password)"
        r"\b[\"']?\s*[:=]\s*(?:[\"'][A-Za-z0-9_+/.=-]{20,}[\"']"
        r"|[A-Za-z0-9_+/.=-]{20,}(?=$|[\s;#]))",
        re.IGNORECASE,
    ),
]
PRIVATE_PATH_PATTERNS = [
    re.compile(r"/(?:home|Users)/[^/\s\"'<>]+/"),
]
URL_RE = re.compile(r"https?://[^\s<>\"']+")
SENSITIVE_FILENAMES = {"auth.json", ".env"}
SENSITIVE_SUFFIXES = {".env", ".key", ".pem"}
IGNORED_DIRS = {".git", ".pytest_cache", "__pycache__", ".venv", "build", "dist", "node_modules"}
IGNORED_FILES = {".gitignore"}
IGNORED_PATH_PREFIXES = {
    "artifacts/deepscientist_benchmarks/",
}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".pdf", ".zip", ".gz", ".tar", ".pyc"}


def git_ignored_paths(root: Path) -> set[str]:
    try:
        result = subprocess.run(
            ["git", "status", "--ignored", "--porcelain", "-z", "--untracked-files=all"],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            check=False,
        )
    except OSError:
        return set()
    if result.returncode != 0:
        return set()
    ignored: set[str] = set()
    entries = result.stdout.split(b"\0")
    for entry in entries:
        if not entry:
            continue
        if not entry.startswith(b"!! "):
            continue
        ignored.add(entry[3:].decode("utf-8", errors="replace").rstrip("/"))
    return ignored


def is_git_ignored(rel_path: str, ignored_paths: set[str]) -> bool:
    if rel_path in ignored_paths:
        return True
    return any(rel_path.startswith(prefix + "/") for prefix in ignored_paths)


def iter_files(root: Path):
    ignored_paths = git_ignored_paths(root)
    for path in root.rglob("*"):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        try:
            rel_path = path.relative_to(root).as_posix()
        except ValueError:
            rel_path = str(path)
        if is_git_ignored(rel_path, ignored_paths):
            continue
        if any(rel_path.startswith(prefix) for prefix in IGNORED_PATH_PREFIXES):
            continue
        if any(part.endswith(".egg-info") for part in path.parts):
            continue
        if path.is_file() and path.name not in IGNORED_FILES and path.suffix.lower() not in BINARY_SUFFIXES:
            yield path


FROZEN_ARTIFACT_PROBE_DIRS = {
    "collaborative-frontier-20261111",
    "novelty-ten-20261111",
    "novelty-ten-r2-20261111",
}


def historical_record(path: Path, verified_history: set[str] | None = None) -> bool:
    if (len(path.parts) == 4
            and path.parts[0] == "artifacts"
            and path.parts[1] in FROZEN_ARTIFACT_PROBE_DIRS
            and path.name == "probe.py"):
        return True
    if path.suffix not in {".md", ".json", ".jsonl"}:
        return False
    return (path.parts[0] in {"plan", "artifacts"}
            or path.as_posix() in (verified_history or set()))


def verified_history_records(root: Path) -> tuple[set[str], list[str]]:
    """Recognize exact moved plan observations, without exempting historical code."""
    manifest = root / MANIFEST_PATH
    if not manifest.exists() and not manifest.is_symlink():
        return set(), []
    try:
        history = load_history(root)
    except (OSError, ValueError):
        return set(), [f"{MANIFEST_PATH}: invalid history manifest"]
    verified = set()
    for entry in history.entries:
        original, archived = entry["original"], entry["archived"]
        if (entry["kind"] != "relocated" or not original.startswith("plan/")
                or archived != "history/" + original
                or Path(original).suffix not in {".md", ".json", ".jsonl"}):
            continue
        path = root / archived
        try:
            if (not stat.S_ISREG(path.lstat().st_mode)
                    or any(parent.is_symlink() for parent in path.parents if parent != root)):
                continue
            content = path.read_bytes()
        except OSError:
            continue
        if len(content) == entry["bytes"] and hashlib.sha256(content).hexdigest() == entry["sha256"]:
            verified.add(archived)
    return verified, []


def check_repository(root: Path) -> tuple[list[str], list[str]]:
    root = root.resolve()
    verified_history, findings = verified_history_records(root)
    historical_paths: list[str] = []
    for path in iter_files(root):
        relative = path.relative_to(root)
        rel_path = relative.as_posix()
        if path.name in SENSITIVE_FILENAMES or path.suffix.lower() in SENSITIVE_SUFFIXES:
            findings.append(f"{rel_path}: credential file must not be published")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if any(pattern.search(line) for pattern in SECRET_PATTERNS):
                findings.append(f"{rel_path}:{line_no}: possible embedded credential (value redacted)")
            if any(pattern.search(URL_RE.sub("", line)) for pattern in PRIVATE_PATH_PATTERNS):
                location = f"{rel_path}:{line_no}: machine-specific filesystem path"
                # Frozen observations retain their provenance; executable defaults must be portable.
                if historical_record(relative, verified_history):
                    historical_paths.append(location)
                else:
                    findings.append(location)
    return findings, historical_paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    findings, historical_paths = check_repository(args.root)
    if historical_paths:
        print(f"Historical machine paths retained in research records: {len(historical_paths)}")
    if findings:
        print("Release safety check failed:")
        print("\n".join(findings))
        return 1
    print("Release safety check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
