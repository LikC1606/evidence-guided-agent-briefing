#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_release_checklist_covers_current_engineering_surface() -> None:
    text = (ROOT / "docs" / "github-release-checklist.md").read_text(encoding="utf-8")
    required = [
        "docs/quickstart.md",
        "docs/collaborator-handoff.md",
        "docs/contribution-upgrade.md",
        "python -m pip install -e .",
        "egab self-test",
        "make check",
        "Python 3.10 and 3.11",
        "actions/checkout@v6",
        "actions/setup-python@v6",
        "scripts/public_clone_mirror.sh",
        "private repositories",
        "GitHub API blob",
        "pytest -q tests",
        "scripts/check_release_safety.py",
        "scripts/check_doc_links.py",
        "scripts/check_repository_manifest.py",
        "experiment protocol",
    ]
    for needle in required:
        assert needle in text
    forbidden = ["TODO", "TBD", "actions/checkout@v4", "actions/setup-python@v5"]
    for needle in forbidden:
        assert needle not in text
