#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_artifact_contract.py"
CLI = ROOT / "egab.py"


def write_valid_bundle(root: Path) -> None:
    arm_root = root / "arm_artifacts"
    (arm_root / "NO_BRIEF").mkdir(parents=True)
    (arm_root / "NO_BRIEF" / "empty_artifact_declaration.json").write_text(
        json.dumps({"arm": "NO_BRIEF", "egab_artifact_exposure": "none"}) + "\n",
        encoding="utf-8",
    )
    (arm_root / "FREE_TEXT_BRIEF").mkdir()
    (arm_root / "FREE_TEXT_BRIEF" / "free_text_brief.md").write_text("Free-text route prior.\n", encoding="utf-8")
    (arm_root / "VERIFIED_POLICY_BRIEF").mkdir()
    (arm_root / "VERIFIED_POLICY_BRIEF" / "agent_brief.md").write_text("Agent brief.\n", encoding="utf-8")
    (arm_root / "VERIFIED_POLICY_BRIEF" / "policy_ir.json").write_text(
        json.dumps({"contract_version": "egab.policy_ir.v1"}) + "\n",
        encoding="utf-8",
    )


def test_check_artifact_contract_accepts_clean_core_arms(tmp_path: Path) -> None:
    write_valid_bundle(tmp_path)

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["checked_arms"] == ["FREE_TEXT_BRIEF", "NO_BRIEF", "VERIFIED_POLICY_BRIEF"]
    assert payload["errors"] == []


def test_check_artifact_contract_rejects_no_brief_leakage(tmp_path: Path) -> None:
    write_valid_bundle(tmp_path)
    (tmp_path / "arm_artifacts" / "NO_BRIEF" / "agent_brief.md").write_text("leaked brief\n", encoding="utf-8")

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert any("NO_BRIEF must not expose agent_brief.md" in error for error in payload["errors"])


def test_cli_artifact_contract_dispatches_checker(tmp_path: Path) -> None:
    write_valid_bundle(tmp_path)

    completed = subprocess.run(
        [sys.executable, str(CLI), "artifact-contract", str(tmp_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
