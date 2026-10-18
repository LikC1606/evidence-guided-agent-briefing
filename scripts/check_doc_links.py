#!/usr/bin/env python3
"""Check Markdown links, with explicit exceptions for unbundled local evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse

try:
    from scripts.history_archive import MANIFEST_PATH, load_history
except ModuleNotFoundError:
    from history_archive import MANIFEST_PATH, load_history

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SKIP_DIRS = {".git", ".pytest_cache", "__pycache__", ".venv", "node_modules"}
SKIP_PATH_PREFIXES = {
    "artifacts/",
    "artifacts/deepscientist_benchmarks/",
    "artifacts/effect-probability-readiness/outcome_bound_matrix/runs/",
}
REMOTE_SCHEMES = {"http", "https", "mailto"}
POLICY_PATH = "configs/documentation_link_policy.json"
POLICY_VERSION = "egab.documentation_links.v1"


@dataclass
class LinkPolicy:
    optional_local_targets: frozenset[str] = frozenset()
    archived_source_bases: dict[str, str] = field(default_factory=dict)
    relocated_targets: dict[str, str] = field(default_factory=dict)


def _relocated_targets(paths: dict[str, str]) -> dict[str, str]:
    """Map recorded files and unambiguous directory links, never unknown children."""
    directories: dict[str, set[str]] = {}
    for original, archived in paths.items():
        for source, target in zip(PurePosixPath(original).parents, PurePosixPath(archived).parents):
            if source == PurePosixPath("."):
                break
            directories.setdefault(source.as_posix(), set()).add(target.as_posix())
    return {**{source: next(iter(targets)) for source, targets in directories.items()
               if len(targets) == 1}, **paths}


def _policy_path(value: str) -> str:
    if (not isinstance(value, str) or not value or "\\" in value
            or any(char in value for char in "*?[]")
            or PurePosixPath(value).is_absolute()
            or any(part in {".", ".."} for part in value.split("/"))
            or PurePosixPath(value).as_posix() != value):
        raise ValueError(f"invalid repository-relative policy path: {value!r}")
    return value


def _local_evidence_path(value: str) -> bool:
    parts = PurePosixPath(value).parts
    if len(parts) > 1 and parts[0] == "artifacts":
        return True
    return (len(parts) >= 4 and parts[:3] == ("paper", "analysis", "results")
            and ("_raw" in parts[3] or parts[3].endswith("_literature")
                 or parts[3].startswith("evidence_obligation_related_work-")
                 or parts[3] == "top_tier_existing_pmlb_audit"
                 or re.fullmatch(r"stage.*_figures", parts[3]) is not None))


def load_policy(root: Path) -> LinkPolicy:
    data = json.loads((root / POLICY_PATH).read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("version") != POLICY_VERSION
            or not isinstance(data.get("description"), str)
            or not isinstance(data.get("optional_local_targets"), list)
            or not isinstance(data.get("archived_source_bases"), dict)):
        raise ValueError("invalid documentation link policy")
    targets = [_policy_path(value) for value in data["optional_local_targets"]]
    if len(targets) != len(set(targets)) or any(not _local_evidence_path(value) for value in targets):
        raise ValueError("optional targets must be unique, exact local-evidence paths")
    bases: dict[str, str] = {}
    relocated: dict[str, str] = {}
    if "history_manifest" in data:
        if data["history_manifest"] != MANIFEST_PATH:
            raise ValueError(f"history_manifest must be {MANIFEST_PATH}")
        history = load_history(root)
        bases.update(history.source_bases)
        relocated = history.relocated_paths
    bases.update({_policy_path(source): _policy_path(original)
                  for source, original in data["archived_source_bases"].items()})
    # A stale exception must never hide a missing file that is now published.
    has_git_metadata = False
    for directory in (root, *root.parents):
        try:
            (directory / ".git").lstat()
        except FileNotFoundError:
            continue
        has_git_metadata = True
        break
    try:
        result = subprocess.run(["git", "ls-files", "-z"], cwd=root,
                                capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        if has_git_metadata:
            raise ValueError("cannot read Git index to validate documentation link policy") from exc
        result = None
    if result is not None and result.returncode != 0 and has_git_metadata:
        raise ValueError("cannot read Git index to validate documentation link policy")
    if result is not None and result.returncode == 0:
        published = set(result.stdout.split("\0"))
        published.update(original for original, archived in relocated.items() if archived in published)
        conflicts = sorted(target for target in targets
                           if target in published or any(path.startswith(target + "/") for path in published))
        if conflicts:
            raise ValueError("published targets cannot be optional: " + ", ".join(conflicts))
    return LinkPolicy(frozenset(targets), bases, _relocated_targets(relocated))


def iter_markdown_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*.md"):
        relative = path.relative_to(root)
        if any(part in SKIP_DIRS or part.startswith(".venv-") for part in relative.parts):
            continue
        rel_path = relative.as_posix()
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


def _logical_target(source: Path, raw_target: str, *, root: Path | None = None,
                    policy: LinkPolicy | None = None) -> Path:
    target = raw_target.split("#", 1)[0]
    target = unquote(target)
    base = source.parent
    if root is not None and policy is not None and source.is_relative_to(root):
        original = policy.archived_source_bases.get(source.relative_to(root).as_posix())
        if original is not None:
            base = (root / original).parent
    return (base / target).resolve()


def _redirect_target(target: Path, root: Path | None, policy: LinkPolicy | None) -> Path:
    if root is not None and policy is not None and not target.exists() and target.is_relative_to(root):
        archived = policy.relocated_targets.get(target.relative_to(root).as_posix())
        if archived is not None:
            return (root / archived).resolve()
    return target


def resolve_target(source: Path, raw_target: str, *, root: Path | None = None,
                   policy: LinkPolicy | None = None) -> Path:
    return _redirect_target(_logical_target(source, raw_target, root=root, policy=policy), root, policy)


def check_file(path: Path, *, root: Path | None = None,
               policy: LinkPolicy | None = None,
               optional_missing: set[str] | None = None) -> list[str]:
    findings: list[str] = []
    text = path.read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), 1):
        for match in LINK_RE.finditer(line):
            raw_target = match.group(1)
            if not is_relative_target(raw_target):
                continue
            logical_target = _logical_target(path, raw_target, root=root, policy=policy)
            target = _redirect_target(logical_target, root, policy)
            if not target.exists():
                if root is not None and policy is not None and logical_target.is_relative_to(root):
                    relative = logical_target.relative_to(root).as_posix()
                    if relative in policy.optional_local_targets:
                        if optional_missing is not None:
                            optional_missing.add(relative)
                        continue
                findings.append(f"{path}:{line_no}: missing link target {raw_target}")
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(__file__).resolve().parents[1]
    try:
        policy = load_policy(root)
    except (OSError, ValueError) as exc:
        print(f"Documentation link check failed: {exc}")
        return 1
    files = [Path(arg).resolve() for arg in args] if args else iter_markdown_files(root)
    findings: list[str] = []
    optional_missing: set[str] = set()
    for path in files:
        if not path.is_file():
            findings.append(f"{path}: file does not exist")
            continue
        findings.extend(check_file(path, root=root, policy=policy, optional_missing=optional_missing))
    if findings:
        print("Documentation link check failed:")
        print("\n".join(findings))
        return 1
    print(f"Documentation link check passed ({len(files)} files; "
          f"{len(optional_missing)} declared local evidence targets absent)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
