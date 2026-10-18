#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_release_checklist_covers_current_engineering_surface() -> None:
    text = (ROOT / "docs" / "github-release-checklist.md").read_text(encoding="utf-8")
    required = [
        "docs/quickstart.md",
        "docs/operation-memory.md",
        "docs/operation-study.md",
        "history/README.md",
        "history/catalog.md",
        "history/manifest.json",
        "python -m pip install -e .",
        "python -m pip wheel --no-build-isolation --no-deps",
        "egab self-test",
        "diagnostic-arm pipeline/batch checks",
        "make check",
        "Python 3.10 and 3.11",
        "actions/checkout@v6",
        "actions/setup-python@v6",
        "scripts/public_clone_mirror.sh",
        "private repositories",
        "GitHub API blob",
        "pytest -q tests",
        "scripts/check_release_safety.py",
        "scripts/check_wheel_build.py",
        "scripts/check_wheel_install.py",
        "scripts/plan_release_cleanup.py",
        "scripts/plan_release_cleanup.py --format markdown",
        "make cleanup-plan",
        "scripts/check_doc_links.py",
        "scripts/check_repository_manifest.py",
        "scripts/history_archive.py verify",
        "experiment protocol",
        "process metrics",
        "endpoint metrics",
        "matched arm comparison",
        "experiment report",
        "experiment_report.schema.json",
        "experiment_report.json",
        "diagnostic fixtures",
        "arm artifacts",
        "proxy_review_not_human_validation",
        "route_taxonomy.mode",
    ]
    for needle in required:
        assert needle in text
    forbidden = ["TODO", "TBD", "actions/checkout@v4", "actions/setup-python@v5"]
    for needle in forbidden:
        assert needle not in text


def test_archived_release_notes_preserve_acceptance_snapshot() -> None:
    text = (ROOT / "history/project/RELEASE_NOTES.md").read_text(encoding="utf-8")
    required = [
        "python scripts/check_wheel_build.py",
        "python scripts/check_wheel_install.py",
        "`214 passed`",
        "missing_required_suffixes: []",
        "`egab self-test` passed `12/12`",
        "diagnostic-arm",
    ]
    for needle in required:
        assert needle in text
    forbidden = ["`194 passed`", "`egab self-test` passed `10/10`"]
    for needle in forbidden:
        assert needle not in text


def test_archived_staging_plan_preserves_acceptance_snapshot() -> None:
    text = (ROOT / "history/project/STAGING_PLAN.md").read_text(encoding="utf-8")
    required = [
        "python scripts/check_wheel_build.py",
        "pytest: `214 passed`",
        "wheel packaging: `status: ok`, `missing_required_suffixes: []`",
        "self-test: `12/12`",
    ]
    for needle in required:
        assert needle in text
    forbidden = ["pytest: `194 passed`", "self-test: `10/10`"]
    for needle in forbidden:
        assert needle not in text


def test_archived_release_documents_preserve_recorded_acceptance_counts() -> None:
    release_docs = [
        "history/project/CHANGE_SUMMARY.md",
        "history/project/PR_DESCRIPTION.md",
        "history/project/RELEASE_NOTES.md",
        "history/project/STAGING_AUDIT.md",
        "history/project/STAGING_PLAN.md",
        "history/docs/change-scope-audit.md",
    ]
    stale_markers = [
        "`194 passed`",
        "`206 passed`",
        "`209 passed`",
        "`212 passed`",
        "`213 passed`",
        "`egab self-test` passed `10/10`",
        "self-test: `10/10`",
    ]
    for rel_path in release_docs:
        text = (ROOT / rel_path).read_text(encoding="utf-8")
        for marker in stale_markers:
            assert marker not in text, f"{rel_path} contains stale marker {marker!r}"


def test_release_metadata_is_complete_for_distribution() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    required_pyproject = [
        'license = { text = "Apache-2.0" }',
        'authors = [{ name = "EGAB Contributors" }]',
        'keywords = [',
        '"autonomous research agents"',
        '"reproducibility"',
        '"Topic" = "https://github.com/LikC1606/evidence-guided-agent-briefing"',
        '"Source" = "https://github.com/LikC1606/evidence-guided-agent-briefing"',
        '"Issues" = "https://github.com/LikC1606/evidence-guided-agent-briefing/issues"',
        'classifiers = [',
        '"License :: OSI Approved :: Apache Software License"',
        '"Programming Language :: Python :: 3"',
        '"Operating System :: OS Independent"',
    ]
    for needle in required_pyproject:
        assert needle in pyproject
    assert "## 0.1.0 - 2026-05-29" in changelog
    assert "Initial GitHub-ready EGAB project snapshot." not in changelog
    assert 'date-released: "2026-05-29"' in citation
