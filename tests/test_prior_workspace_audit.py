from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "activescibench-chem"


def run_audit(
    workspace: Path,
    output: Path,
    *,
    arm: str,
    manifest: str,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-workspace-audit",
            "--workspace",
            str(workspace),
            "--arm",
            arm,
            "--bundle",
            str(EXAMPLE / "prior_cards.json"),
            "--manifest",
            str(EXAMPLE / manifest),
            "--task-contract",
            str(EXAMPLE / "task_context.json"),
            "--output",
            str(output),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


@pytest.mark.parametrize(
    ("arm", "manifest", "visible_name"),
    [
        ("NATIVE", "native_manifest.json", None),
        ("FREE_TEXT", "free_text_manifest.json", "free_text_prior.md"),
        ("STRUCTURED_PRIOR", "prior_manifest.json", "AGENTS.md"),
    ],
)
def test_workspace_audit_accepts_only_the_declared_visible_surface(
    tmp_path: Path,
    arm: str,
    manifest: str,
    visible_name: str | None,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    if visible_name:
        (workspace / visible_name).write_bytes((EXAMPLE / visible_name).read_bytes())
    output = tmp_path / "audit.json"

    result = run_audit(workspace, output, arm=arm, manifest=manifest)

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "ok"
    assert payload["profile"] == arm
    assert payload["findings"] == []


@pytest.mark.parametrize(
    ("arm", "manifest", "visible_name", "leak_name", "leak_source", "expected_code"),
    [
        (
            "NATIVE",
            "native_manifest.json",
            None,
            "renamed.json",
            "prior_cards.json",
            "prior_bundle_copy",
        ),
        (
            "FREE_TEXT",
            "free_text_manifest.json",
            "free_text_prior.md",
            "AGENTS.md",
            "AGENTS.md",
            "forbidden_artifact_name",
        ),
        (
            "STRUCTURED_PRIOR",
            "prior_manifest.json",
            "AGENTS.md",
            "free_text_prior.md",
            "free_text_prior.md",
            "forbidden_artifact_name",
        ),
    ],
)
def test_workspace_audit_rejects_control_and_sibling_artifact_contamination(
    tmp_path: Path,
    arm: str,
    manifest: str,
    visible_name: str | None,
    leak_name: str,
    leak_source: str,
    expected_code: str,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    if visible_name:
        (workspace / visible_name).write_bytes((EXAMPLE / visible_name).read_bytes())
    (workspace / leak_name).write_bytes((EXAMPLE / leak_source).read_bytes())
    output = tmp_path / "audit.json"

    result = run_audit(workspace, output, arm=arm, manifest=manifest)

    assert result.returncode == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    assert expected_code in {finding["code"] for finding in payload["findings"]}


def test_workspace_audit_report_must_remain_verifier_side(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    result = run_audit(
        workspace,
        workspace / "audit.json",
        arm="NATIVE",
        manifest="native_manifest.json",
    )

    assert result.returncode == 1
    assert "must remain outside" in result.stdout
