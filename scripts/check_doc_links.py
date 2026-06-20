#!/usr/bin/env python3
"""Check relative Markdown links without network access."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SKIP_DIRS = {".git", ".pytest_cache", "__pycache__", ".venv", "node_modules"}
SKIP_PATH_PREFIXES = {
    "artifacts/",
    "artifacts/deepscientist_benchmarks/",
    "artifacts/effect-probability-readiness/outcome_bound_matrix/runs/",
}
REMOTE_SCHEMES = {"http", "https", "mailto"}


def iter_markdown_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        rel_path = path.relative_to(root).as_posix()
        if any(rel_path.startswith(prefix) for prefix in SKIP_PATH_PREFIXES):
            continue
        files.append(path)
    return sorted(files)


def is_relative_target(raw_target: str) -> bool:
    parsed = urlparse(raw_target)
    if parsed.scheme in REMOTE_SCHEMES:
        return False
    if raw_target.startswith("#"):
        return False
    return True


def resolve_target(source: Path, raw_target: str) -> Path:
    target = raw_target.split("#", 1)[0]
    target = unquote(target)
    return (source.parent / target).resolve()


def check_file(path: Path) -> list[str]:
    findings: list[str] = []
    text = path.read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), 1):
        for match in LINK_RE.finditer(line):
            raw_target = match.group(1)
            if not is_relative_target(raw_target):
                continue
            target = resolve_target(path, raw_target)
            if not target.exists():
                findings.append(f"{path}:{line_no}: missing link target {raw_target}")
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(__file__).resolve().parents[1]
    files = [Path(arg).resolve() for arg in args] if args else iter_markdown_files(root)
    findings: list[str] = []
    for path in files:
        if not path.is_file():
            findings.append(f"{path}: file does not exist")
            continue
        findings.extend(check_file(path))
    if findings:
        print("Documentation link check failed:")
        print("\n".join(findings))
        return 1
    print(f"Documentation link check passed ({len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
