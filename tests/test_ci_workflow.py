#!/usr/bin/env python3

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_ci_workflow_uses_python_matrix_and_self_test() -> None:
    workflow = ROOT / ".github" / "workflows" / "ci.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "strategy:" in text
    assert "matrix:" in text
    assert "python-version:" in text
    assert '"3.10"' in text
    assert '"3.11"' in text
    assert "actions/checkout@v6" in text
    assert "actions/setup-python@v6" in text
    assert "actions/checkout@v4" not in text
    assert "actions/setup-python@v5" not in text
    assert "python -m pip install -e ." in text
    assert "python scripts/run_self_test_with_summary.py" in text
    assert "python scripts/check_release_safety.py" in text
    assert "python scripts/check_doc_links.py" in text
    assert "python scripts/check_repository_manifest.py" in text
    assert "python scripts/check_wheel_build.py" in text
    assert "python scripts/check_wheel_install.py" in text


def test_bare_pytest_imports_repo_packages_from_outside_cwd(tmp_path: Path) -> None:
    # CI runs bare `pytest`, which does not put the repository root on sys.path
    # the way `python -m pytest` does; tests importing `paper` must still collect.
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         str(ROOT / "tests" / "test_appworld_procedure.py")],
        cwd=tmp_path, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert completed.returncode == 0, completed.stdout[-2000:]
