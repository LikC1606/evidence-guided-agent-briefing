#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from egab import run_check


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
    assert payload["summary"] == {"total": 12, "passed": 12, "failed": 0, "failed_checks": []}
    checks = {check["name"]: check for check in payload["checks"]}
    assert checks["doctor"]["status"] == "ok"
    assert checks["minimal_example_validate"]["status"] == "ok"
    assert checks["doc_links"]["status"] == "ok"
    assert checks["repository_manifest"]["status"] == "ok"
    assert checks["release_safety"]["status"] == "ok"
    assert checks["minimal_batch_repair_template_coverage"]["status"] == "ok"
    assert checks["minimal_pipeline_gate_diagnostic_arms"]["status"] == "ok"
    assert checks["minimal_batch_diagnostic_arms"]["status"] == "ok"
    assert "--diagnostic-arms" in checks["minimal_pipeline_gate_diagnostic_arms"]["command"]
    assert "--diagnostic-arms" in checks["minimal_batch_diagnostic_arms"]["command"]
    assert checks["batch_config_example"]["status"] == "ok"
    assert all("command" in check for check in payload["checks"])


def test_failed_check_preserves_stdout_diagnostic() -> None:
    result = run_check("broken-link", [sys.executable, "-c", "print('missing link: guide.md'); raise SystemExit(1)"])

    assert result["status"] == "failed"
    assert result["stdout"] == "missing link: guide.md\n"


def test_failed_check_bounds_diagnostic_size() -> None:
    result = run_check("verbose", [sys.executable, "-c", "import sys; print('x' * 5000); print('error', file=sys.stderr); raise SystemExit(1)"])

    assert len(result["stdout"]) == 4000
    assert result["stderr"] == "error\n"
