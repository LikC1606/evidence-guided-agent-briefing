#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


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
