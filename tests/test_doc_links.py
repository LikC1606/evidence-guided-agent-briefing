#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_doc_links.py"


def test_doc_link_checker_exists_and_accepts_current_docs() -> None:
    assert SCRIPT.is_file()
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Documentation link check passed" in result.stdout


def test_doc_link_checker_reports_missing_relative_link(tmp_path: Path) -> None:
    broken = tmp_path / "broken.md"
    broken.write_text("[missing](missing-file.md)\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(broken)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode != 0
    assert "missing-file.md" in result.stdout
