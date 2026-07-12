#!/usr/bin/env python3

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts.platform_tools import find_bash


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "public_clone_mirror.sh"


def test_public_clone_mirror_script_documents_private_repo_guardrails() -> None:
    assert SCRIPT.is_file()
    text = SCRIPT.read_text(encoding="utf-8")
    required = [
        "PUBLIC repositories only",
        "Never use this script for private repositories",
        "--mirror",
        "hub.gitmirror.com",
        "git clone",
        "GIT_TERMINAL_PROMPT=0",
    ]
    for needle in required:
        assert needle in text


@pytest.mark.skipif(find_bash() is None, reason="bash is not installed")
def test_public_clone_mirror_rejects_private_style_urls(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(find_bash()), str(SCRIPT), "git@github.com:LikC1606/evidence-guided-agent-briefing.git", str(tmp_path / "repo")],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode != 0
    assert "private or SSH-style repositories" in result.stderr


@pytest.mark.skipif(find_bash() is None, reason="bash is not installed")
def test_public_clone_mirror_dry_run_prints_mirrored_url(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(find_bash()), str(SCRIPT), "--dry-run", "https://github.com/openai/codex.git", str(tmp_path / "codex")],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "https://hub.gitmirror.com/https://github.com/openai/codex.git" in result.stdout
