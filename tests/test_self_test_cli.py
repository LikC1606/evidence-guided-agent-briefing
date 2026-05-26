#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_egab(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "egab.py"), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_self_test_runs_core_offline_checks() -> None:
    result = run_egab("self-test")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    checks = {check["name"]: check for check in payload["checks"]}
    assert checks["doctor"]["status"] == "ok"
    assert checks["minimal_example_validate"]["status"] == "ok"
    assert checks["doc_links"]["status"] == "ok"
    assert checks["repository_manifest"]["status"] == "ok"
    assert checks["release_safety"]["status"] == "ok"
    assert all("command" in check for check in payload["checks"])
