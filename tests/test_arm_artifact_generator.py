#!/usr/bin/env python3

from __future__ import annotations

import json
import shutil
import subprocess
import csv
from pathlib import Path

from scripts.generate_arm_artifacts import generate_arm_artifacts
from tests.test_verify_policy_ir_artifacts import write_valid_v2_bundle


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def test_arm_artifact_generator_writes_three_isolated_arms(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)

    result = subprocess.run(
        ["python3", str(CLI), "arm-artifacts", str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["arms"] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]

    arm_root = task_root / "arm_artifacts"
    no_brief = json.loads((arm_root / "NO_BRIEF" / "empty_artifact_declaration.json").read_text(encoding="utf-8"))
    free_text = (arm_root / "FREE_TEXT_BRIEF" / "free_text_brief.md").read_text(encoding="utf-8")
    free_manifest = json.loads((arm_root / "FREE_TEXT_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8"))
    verified_manifest = json.loads((arm_root / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8"))
    hash_rows = list(csv.DictReader((arm_root / "artifact_hashes.csv").open(encoding="utf-8")))

    assert no_brief["arm"] == "NO_BRIEF"
    assert no_brief["mount_allowed"] is False
    assert "agent_brief.md" in no_brief["forbidden_artifacts"]
    assert "# Free-Text Evidence Brief" in free_text
    assert "E_SYN_1" in free_text
    assert "policy_ir.json" not in free_text
    assert free_manifest["arm"] == "FREE_TEXT_BRIEF"
    assert free_manifest["policy_ir_mounted"] is False
    assert free_manifest["evidence_fingerprint"]
    assert free_manifest["artifact_bundle_hash"].startswith("sha256:")
    assert verified_manifest["arm"] == "VERIFIED_POLICY_BRIEF"
    assert verified_manifest["policy_ir_mounted"] is True
    assert verified_manifest["artifact_bundle_hash"].startswith("sha256:")
    assert no_brief["artifact_bundle_hash"] == "NO_ARTIFACTS"
    assert verified_manifest["evidence_fingerprint"] == free_manifest["evidence_fingerprint"]
    assert verified_manifest["evidence_content_rule"] == free_manifest["evidence_content_rule"]
    assert free_manifest["token_count"] > 0
    assert verified_manifest["token_count"] > 0
    assert abs(free_manifest["token_count"] - verified_manifest["token_count"]) / verified_manifest["token_count"] <= 0.05
    assert verified_manifest["policy_token_count"] > 0
    assert "agent_brief.md" in verified_manifest["mount_files"]
    assert "policy_ir.json" in verified_manifest["mount_files"]
    assert payload["artifact_hashes_csv"] == str((arm_root / "artifact_hashes.csv").resolve())
    assert [row["arm"] for row in hash_rows] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    assert hash_rows[0]["expected_artifact_hash"] == "NO_ARTIFACTS"
    assert hash_rows[1]["expected_artifact_hash"] == free_manifest["artifact_bundle_hash"]
    assert hash_rows[2]["mounted_artifacts"] == "agent_brief.md;policy_ir.json"
    assert hash_rows[2]["expected_artifact_hash"] == verified_manifest["artifact_bundle_hash"]


def test_arm_artifact_generator_writes_optional_diagnostic_arms(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)

    result = subprocess.run(
        [
            "python3",
            str(CLI),
            "arm-artifacts",
            str(task_root),
            "--overwrite",
            "--diagnostic-arms",
            "IRRELEVANT_BRIEF,SEARCH_ONLY",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["arms"] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "IRRELEVANT_BRIEF",
        "SEARCH_ONLY",
    ]

    arm_root = task_root / "arm_artifacts"
    free_manifest = json.loads((arm_root / "FREE_TEXT_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8"))
    search_manifest = json.loads((arm_root / "SEARCH_ONLY" / "mount_manifest.json").read_text(encoding="utf-8"))
    irrelevant_manifest = json.loads((arm_root / "IRRELEVANT_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8"))
    search_brief = (arm_root / "SEARCH_ONLY" / "search_only_brief.md").read_text(encoding="utf-8")
    irrelevant_brief = (arm_root / "IRRELEVANT_BRIEF" / "irrelevant_brief.md").read_text(encoding="utf-8")
    hash_rows = list(csv.DictReader((arm_root / "artifact_hashes.csv").open(encoding="utf-8")))

    assert "E_SYN_1" in search_brief
    assert "policy_ir.json" not in search_brief
    assert "reviewed memo" not in search_brief.lower()
    assert "E_SYN_1" not in irrelevant_brief
    assert search_manifest["diagnostic_arm"] is True
    assert search_manifest["policy_ir_mounted"] is False
    assert search_manifest["reviewed_memo_mounted"] is False
    assert search_manifest["evidence_fingerprint"] == free_manifest["evidence_fingerprint"]
    assert irrelevant_manifest["diagnostic_arm"] is True
    assert irrelevant_manifest["task_relevance"] == "intentionally_irrelevant"
    assert irrelevant_manifest["policy_ir_mounted"] is False
    assert [row["arm"] for row in hash_rows] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "IRRELEVANT_BRIEF",
        "SEARCH_ONLY",
    ]


def test_arm_artifact_generator_preserves_v2_contrast_and_shared_trace_burden(
    tmp_path: Path,
) -> None:
    task_root = write_valid_v2_bundle(tmp_path / "task_v2")

    report = generate_arm_artifacts(
        task_root,
        task_root / "arm_artifacts",
        overwrite=False,
        diagnostic_arms=[],
    )

    assert report["status"] == "ok"
    arm_root = task_root / "arm_artifacts"
    no_brief = json.loads(
        (arm_root / "NO_BRIEF" / "empty_artifact_declaration.json").read_text(
            encoding="utf-8"
        )
    )
    free_manifest = json.loads(
        (arm_root / "FREE_TEXT_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    verified_manifest = json.loads(
        (arm_root / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert free_manifest["evidence_fingerprint"] == verified_manifest["evidence_fingerprint"]
    assert (
        abs(free_manifest["token_count"] - verified_manifest["token_count"])
        / verified_manifest["token_count"]
        <= 0.05
    )
    for manifest in [no_brief, free_manifest, verified_manifest]:
        assert manifest["policy_contract_version"] == "egab.policy_ir.v2"
        assert manifest["decision_trace_required"] is True
        assert manifest["decision_trace_contract_version"] == "egab.decision_trace.v1"
    assert "policy_ir.json" not in free_manifest["mount_files"]
    assert verified_manifest["mount_files"] == ["agent_brief.md", "policy_ir.json"]
