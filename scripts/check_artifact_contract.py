#!/usr/bin/env python3
"""Check pre-run EGAB arm artifact exposure before GPU execution."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.artifact_contract_check.v1"

ARM_RULES = {
    "NO_BRIEF": {
        "required": ["empty_artifact_declaration.json"],
        "forbidden": [
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
            "free_text_brief.md",
            "search_only_brief.md",
        ],
    },
    "FREE_TEXT_BRIEF": {
        "required": ["free_text_brief.md"],
        "forbidden": ["agent_brief.md", "policy_ir.json", "memo_for_review.md", "reviewed_memo_v2.md"],
    },
    "VERIFIED_POLICY_BRIEF": {
        "required": ["agent_brief.md", "policy_ir.json"],
        "forbidden": ["baseline_trajectory.json", "baseline_debug.log", "no_brief_results.tsv"],
    },
    "EGAB_RESOURCE_PRIOR": {
        "required": [
            "EGAB_AGENT_BRIEF.md",
            "policy_ir.json",
            "resource_manifest.json",
            "resource_index.jsonl",
            "resource_index.sqlite",
            "query_resource_index.py",
            "RESOURCE_PRIOR_GUIDE.md",
            "allowed_resource_contract.md",
            "contamination_precheck.json",
            "resource_prior_download_manifest.json",
            "resource_prior_facts.json",
            "resource_prior_facts.md",
            "resource_prior_playbook.json",
            "resource_prior_playbook.md",
            "task_execution_contract.json",
            "execution_contracts.json",
            "artifact_hashes.json",
        ],
        "forbidden": [
            "agent_brief.md",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
            "baseline_trajectory.json",
            "baseline_debug.log",
            "no_brief_results.tsv",
            "target_lock.json",
        ],
    },
    "SEARCH_ONLY": {
        "required": ["search_only_brief.md"],
        "forbidden": ["agent_brief.md", "policy_ir.json", "memo_for_review.md", "reviewed_memo_v2.md"],
    },
    "IRRELEVANT_BRIEF": {
        "required": ["irrelevant_brief.md"],
        "forbidden": ["agent_brief.md", "policy_ir.json", "evidence_registry.json", "memo_for_review.md", "reviewed_memo_v2.md"],
    },
}


def arm_artifact_root(task_root: Path) -> Path:
    nested = task_root / "arm_artifacts"
    return nested if nested.is_dir() else task_root


def contains_filename(root: Path, filename: str) -> bool:
    return any(path.name == filename for path in root.rglob("*") if path.is_file())


def check_arm(arm: str, path: Path) -> list[str]:
    rules = ARM_RULES.get(arm)
    if rules is None:
        return [f"unknown arm directory: {arm}"]
    errors: list[str] = []
    for filename in rules["required"]:
        if not contains_filename(path, filename):
            errors.append(f"{arm} must expose {filename}")
    for filename in rules["forbidden"]:
        if contains_filename(path, filename):
            errors.append(f"{arm} must not expose {filename}")
    return errors


def check_contract(task_root: Path) -> dict[str, Any]:
    root = arm_artifact_root(task_root)
    errors: list[str] = []
    if not root.is_dir():
        errors.append(f"artifact root does not exist: {root}")
        return {
            "contract_version": CONTRACT_VERSION,
            "status": "failed",
            "task_root": str(task_root),
            "arm_artifact_root": str(root),
            "checked_arms": [],
            "errors": errors,
        }
    arm_dirs = sorted(path for path in root.iterdir() if path.is_dir())
    checked_arms = [path.name for path in arm_dirs]
    if not checked_arms:
        errors.append(f"no arm artifact directories found under {root}")
    for path in arm_dirs:
        errors.extend(check_arm(path.name, path))
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if not errors else "failed",
        "task_root": str(task_root),
        "arm_artifact_root": str(root),
        "checked_arms": checked_arms,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path, help="Task root containing arm_artifacts/, or the arm artifact root itself.")
    parser.add_argument("--output", type=Path, help="Optional path for JSON report.")
    args = parser.parse_args()
    task_root = args.task_root.expanduser().resolve()
    payload = check_contract(task_root)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
