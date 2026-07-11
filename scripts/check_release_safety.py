#!/usr/bin/env python3
"""Check for obvious secrets and private workstation paths before release."""

from __future__ import annotations

import re
import sys
from pathlib import Path

SECRET_PATTERNS = [
    re.compile(r"auth\.json"),
    re.compile(r"OPENAI_API_KEY"),
    re.compile(r"\bsk-(?:proj-[A-Za-z0-9_-]{20,}|[A-Za-z0-9]{20,})\b"),
]
PRIVATE_PATH_PATTERNS = [
    re.compile(r"(?<![\w./-])/home/[^/\s]+/"),
]
IGNORED_DIRS = {".git", ".pytest_cache", "__pycache__", ".venv", "build", "dist", "node_modules"}
IGNORED_FILES = {".gitignore"}
IGNORED_EXAMPLE_FILES = {
    "scripts/check_release_safety.py",
    "scripts/check_release_cleanliness.py",
    "tests/test_release_cleanup_plan.py",
    "tests/test_release_cleanliness.py",
    "tests/test_release_safety.py",
}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".pdf", ".zip", ".gz", ".tar", ".pyc"}


def iter_files(root: Path):
    for path in root.rglob("*"):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if any(part.endswith(".egg-info") for part in path.parts):
            continue
        if path.is_file() and path.name not in IGNORED_FILES and path.suffix.lower() not in BINARY_SUFFIXES:
            yield path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    findings: list[str] = []
    for path in iter_files(root):
        rel_path = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if rel_path in IGNORED_EXAMPLE_FILES and ("auth" in line or "OPENAI" in line or "/home/" in line or "sk-" in line):
                continue
            if any(pattern.search(line) for pattern in SECRET_PATTERNS + PRIVATE_PATH_PATTERNS):
                findings.append(f"{path.relative_to(root)}:{line_no}: {line}")
    if findings:
        print("Release safety check failed:")
        print("\n".join(findings))
        return 1
    print("Release safety check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
