#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_repository_manifest as manifest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_repository_manifest.py"


@pytest.fixture
def manifest_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    for rel_path in set(manifest.REQUIRED_PATHS) | set(manifest.REQUIRED_TEXT):
        target = repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if rel_path == "README.md":
            target.write_text((ROOT / rel_path).read_text(encoding="utf-8"), encoding="utf-8")
        else:
            target.symlink_to(ROOT / rel_path)
    assert manifest.check_repository(repo) == []
    return repo


def test_repository_manifest_checker_exists_and_accepts_current_repo() -> None:
    assert SCRIPT.is_file()
    script_text = SCRIPT.read_text(encoding="utf-8")
    assert "schemas/experiment_report.schema.json" in script_text
    assert "scripts/check_wheel_build.py" in script_text
    assert "scripts/check_wheel_install.py" in script_text
    assert "release-check: check wheel-check wheel-install-check cleanliness" in script_text
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Repository manifest check passed" in result.stdout


def test_repository_manifest_checker_reports_missing_required_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("# stub\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(repo)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode != 0
    assert "missing required path" in result.stdout
    assert "SKILL.md" in result.stdout


@pytest.mark.parametrize(
    "entry",
    [
        "docs/RESEARCH_STATUS.md",
        "paper/README.md",
        "docs/cli-reference.md",
        "python -m pip install -e .",
        "egab doctor",
        "egab self-test",
        "make release-check",
        "Apache-2.0",
    ],
)
def test_repository_manifest_rejects_missing_readme_entry(manifest_repo: Path, entry: str) -> None:
    readme = manifest_repo / "README.md"
    text = readme.read_text(encoding="utf-8")
    readme.write_text(text.replace(entry, "removed-entry"), encoding="utf-8")

    assert manifest.check_repository(manifest_repo) == [
        f"README.md: missing required text: {entry}"
    ]


@pytest.mark.parametrize(
    "rel_path",
    ["docs/RESEARCH_STATUS.md", "docs/cli-reference.md", "paper/README.md", "LICENSE"],
)
def test_repository_manifest_rejects_missing_release_entry(
    manifest_repo: Path, rel_path: str
) -> None:
    (manifest_repo / rel_path).unlink()

    assert manifest.check_repository(manifest_repo) == [f"missing required path: {rel_path}"]
