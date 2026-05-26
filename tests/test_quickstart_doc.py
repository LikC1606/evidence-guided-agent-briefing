#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_quickstart_exists_and_covers_collaborator_flow() -> None:
    path = ROOT / "docs" / "quickstart.md"
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    required = [
        "# EGAB Quickstart",
        "python -m pip install -e .",
        "egab self-test",
        "egab init",
        "scripts/run_default_briefing_pipeline.py",
        "memo_for_review.md",
        "reviewed_memo_v2.md",
        "agent_brief.md",
        "scripts/verify_policy_ir_artifacts.py",
        "scripts/analyze_route_trajectory.py",
        "scripts/curate_valid_runs.py",
        "control",
        "treatment",
        "matched seeds",
        "equal budget",
    ]
    for needle in required:
        assert needle in text
    forbidden = ["TODO", "TBD", "<fill", "your-token", "OPENAI" + "_API_KEY"]
    for needle in forbidden:
        assert needle not in text


def test_readme_links_to_quickstart() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/quickstart.md" in readme


def test_repository_map_links_to_quickstart() -> None:
    repo_map = (ROOT / "docs" / "repository-map.md").read_text(encoding="utf-8")
    assert "docs/quickstart.md" in repo_map
