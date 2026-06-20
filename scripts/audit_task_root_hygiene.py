#!/usr/bin/env python3
"""Audit task roots for experiment-leaking artifacts before outcome binding."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.task_root_hygiene.v1"
BLOCKING_STATUS_VALUES = {
    "blocked",
    "blocked-prior-optimization-report",
    "blocked_prior_optimization_report",
    "leaky",
    "leakage_detected",
}
PRIOR_ARTIFACT_FILENAMES = {
    "optimization.md": "prior_optimization_report",
    "optimizations.md": "prior_optimization_report",
    "optimization_report.md": "prior_optimization_report",
    "final_optimization_report.md": "prior_optimization_report",
    "final_patch.diff": "prior_patch_artifact",
    "best_patch.diff": "prior_patch_artifact",
    "idea_library.md": "prior_idea_library",
    "patch.diff": "prior_patch_artifact",
    "research_report.md": "prior_research_report",
}
AGENT_INSTRUCTION_FILES = {"agents.md", "agent.md"}
SKIP_DIRS = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def iter_files(task_root: Path, max_depth: int) -> list[Path]:
    output: list[Path] = []
    root = task_root.resolve()
    if not root.is_dir():
        return output
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if len(relative.parts) > max_depth:
            continue
        if any(part.lower() in SKIP_DIRS for part in relative.parts[:-1]):
            continue
        output.append(path)
    return output


def context_status_findings(context: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for key in ["hygiene_status", "leakage_status", "evidence_hygiene_status"]:
        value = str(context.get(key) or "").strip()
        if value.lower() in BLOCKING_STATUS_VALUES:
            findings.append(
                {
                    "kind": "declared_hygiene_blocker",
                    "severity": "blocking",
                    "path": "task_context.json",
                    "field": key,
                    "value": value,
                    "reason": "task context declares that the root is not leakage-clean for outcome binding",
                }
            )
    risk_flags = context.get("risk_flags") if isinstance(context.get("risk_flags"), list) else []
    for flag in risk_flags:
        text = str(flag or "").strip()
        if text.lower() in {"prior_optimization_report", "leakage_detected", "leaky_task_root"}:
            findings.append(
                {
                    "kind": "declared_hygiene_blocker",
                    "severity": "blocking",
                    "path": "task_context.json",
                    "field": "risk_flags",
                    "value": text,
                    "reason": "task context risk flag declares prior optimization or leakage exposure",
                }
            )
    return findings


def artifact_file_findings(task_root: Path, max_depth: int) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    prior_files: set[str] = set()
    files = iter_files(task_root, max_depth)
    for path in files:
        lower_name = path.name.lower()
        artifact_kind = PRIOR_ARTIFACT_FILENAMES.get(lower_name)
        if artifact_kind:
            relative = display_path(path, task_root)
            prior_files.add(relative.lower())
            findings.append(
                {
                    "kind": artifact_kind,
                    "severity": "blocking",
                    "path": relative,
                    "reason": "task root contains a prior optimization/research artifact that can reveal tested ideas or outcomes",
                }
            )
    if not prior_files:
        return findings
    for path in files:
        if path.name.lower() not in AGENT_INSTRUCTION_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:200_000].lower()
        except OSError:
            continue
        referenced = sorted(relative for relative in prior_files if relative in text or Path(relative).name in text)
        if not referenced:
            continue
        findings.append(
            {
                "kind": "agent_instruction_references_prior_artifact",
                "severity": "blocking",
                "path": display_path(path, task_root),
                "referenced_artifacts": referenced,
                "reason": "agent-facing instructions tell the downstream agent to read a prior experiment artifact",
            }
        )
    return findings


def audit_task_root(task_root: Path, max_depth: int = 4) -> dict[str, Any]:
    root = task_root.expanduser().resolve()
    findings: list[dict[str, Any]] = []
    context_path = root / "task_context.json"
    if context_path.is_file():
        try:
            context = read_json(context_path)
        except (OSError, json.JSONDecodeError):
            context = {}
        if isinstance(context, dict):
            findings.extend(context_status_findings(context))
    findings.extend(artifact_file_findings(root, max_depth=max_depth))
    blocker_count = sum(1 for finding in findings if finding.get("severity") == "blocking")
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "blocked" if blocker_count else "ok",
        "task_root": str(root),
        "task_root_exists": root.exists(),
        "task_root_is_dir": root.is_dir(),
        "max_depth": max_depth,
        "blocking_finding_count": blocker_count,
        "findings": findings,
        "claim_boundary": (
            "This audit checks whether a task root is safe to expose to a no-brief/control agent. "
            "It is not endpoint evidence and does not prove benchmark executability."
        ),
    }


def hygiene_blockers(task_root: Path, max_depth: int = 4) -> list[str]:
    payload = audit_task_root(task_root, max_depth=max_depth)
    blockers: list[str] = []
    for finding in payload["findings"]:
        if finding.get("severity") != "blocking":
            continue
        blockers.append(f"hygiene={finding.get('kind')}:{finding.get('path')}")
    return blockers


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--max-depth", type=int, default=4)
    parser.add_argument("--fail-on-blocked", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = audit_task_root(args.task_root, max_depth=max(1, args.max_depth))
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    if args.fail_on_blocked and payload["status"] != "ok":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
