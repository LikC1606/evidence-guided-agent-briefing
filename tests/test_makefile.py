#!/usr/bin/env python3

from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_makefile_exposes_standard_developer_targets() -> None:
    makefile = ROOT / "Makefile"
    assert makefile.is_file()
    text = makefile.read_text(encoding="utf-8")
    for target in ["help", "doctor", "self-test", "test", "safety", "check", "clean"]:
        assert f"{target}:" in text


def test_make_doctor_runs_cli_health_check() -> None:
    result = subprocess.run(
        ["make", "doctor"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert '"status": "ok"' in result.stdout or '"status":"ok"' in result.stdout
