#!/usr/bin/env python3
"""Check that the EGAB repository has the files needed for release use."""

from __future__ import annotations

import sys
from pathlib import Path


REQUIRED_PATHS = [
    "README.md",
    "SKILL.md",
    "pyproject.toml",
    "egab.py",
    "Makefile",
    "LICENSE",
    "CITATION.cff",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    ".github/workflows/ci.yml",
    "docs/quickstart.md",
    "docs/collaborator-handoff.md",
    "docs/contribution-upgrade.md",
    "docs/github-release-checklist.md",
    "docs/repository-map.md",
    "examples/minimal/README.md",
    "schemas/policy_ir.schema.json",
    "schemas/route_trajectory.schema.json",
    "schemas/valid_run_curation.schema.json",
    "schemas/failure_diagnosis.schema.json",
    "schemas/experiment_protocol.schema.json",
    "references/structure-vs-prose-protocol-template.md",
    "examples/minimal/expected/experiment_protocol.json",
    "scripts/check_doc_links.py",
    "scripts/check_release_safety.py",
    "scripts/run_default_briefing_pipeline.py",
    "scripts/compile_reviewed_memo_to_brief.py",
    "scripts/verify_policy_ir_artifacts.py",
    "scripts/analyze_route_trajectory.py",
    "scripts/curate_valid_runs.py",
    "scripts/diagnose_egab_failures.py",
    "scripts/validate_egab_contracts.py",
]

REQUIRED_TEXT = {
    "pyproject.toml": [
        'name = "evidence-guided-agent-briefing"',
        'egab = "egab:main"',
        'py-modules = ["egab"]',
    ],
    "Makefile": [
        "check: self-test test docs manifest safety",
        "scripts/check_doc_links.py",
        "scripts/check_repository_manifest.py",
        "scripts/check_release_safety.py",
    ],
    ".github/workflows/ci.yml": [
        "egab self-test",
        "pytest -q tests",
        "python scripts/check_doc_links.py",
        "python scripts/check_repository_manifest.py",
        "python scripts/check_release_safety.py",
    ],
    "README.md": [
        "docs/quickstart.md",
        "docs/collaborator-handoff.md",
    ],
    "docs/contribution-upgrade.md": [
        "evidence-to-policy compiler",
        "policy_ir.json",
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    ],
    "references/structure-vs-prose-protocol-template.md": [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "validate_egab_contracts.py --experiment-protocol",
    ],
}


def check_repository(root: Path) -> list[str]:
    findings: list[str] = []
    for rel_path in REQUIRED_PATHS:
        if not (root / rel_path).exists():
            findings.append(f"missing required path: {rel_path}")
    for rel_path, needles in REQUIRED_TEXT.items():
        path = root / rel_path
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                findings.append(f"{rel_path}: missing required text: {needle}")
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[1]
    findings = check_repository(root)
    if findings:
        print("Repository manifest check failed:")
        print("\n".join(findings))
        return 1
    print(f"Repository manifest check passed ({len(REQUIRED_PATHS)} required paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
