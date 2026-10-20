#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import shutil
import subprocess
import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def test_arm_artifact_generator_writes_three_isolated_arms(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)

    result = subprocess.run(
        [sys.executable, str(CLI), "arm-artifacts", str(task_root), "--overwrite"],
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
    assert "agent_brief_audit.md" in no_brief["forbidden_artifacts"]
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
    assert "agent_brief.md" in verified_manifest["mount_files"]
    assert "policy_ir.json" in verified_manifest["mount_files"]
    assert payload["artifact_hashes_csv"] == str((arm_root / "artifact_hashes.csv").resolve())
    assert [row["arm"] for row in hash_rows] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    assert hash_rows[0]["expected_artifact_hash"] == "NO_ARTIFACTS"
    assert hash_rows[1]["expected_artifact_hash"] == free_manifest["artifact_bundle_hash"]
    assert hash_rows[2]["mounted_artifacts"] == "agent_brief.md;policy_ir.json"
    assert hash_rows[2]["expected_artifact_hash"] == verified_manifest["artifact_bundle_hash"]


def test_arm_artifact_generator_records_selected_candidate_audit(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)
    selected = {
        "schema_version": 1,
        "selected_candidate_id": "balanced_execution_packet",
        "selected_candidate_path": "agent_brief_candidates/balanced_execution_packet.md",
        "selection_reason": "A balanced packet best matches the current mixed evidence state.",
        "task_contract": {
            "structured_task_contract_present": True,
            "task_contract_item_count": 4,
            "required_for_candidate_selection": True,
        },
        "future_only_repair_spec_audit": {
            "action_count": 1,
            "spec_count": 1,
            "required_fields_present": True,
            "missing_fields": [],
            "validation_gates": ["validate_policy_ir"],
        },
    }
    (task_root / "selected_agent_brief_candidate.json").write_text(
        json.dumps(selected, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(CLI), "arm-artifacts", str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    verified_manifest = json.loads(
        (task_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    audit = verified_manifest["selected_agent_brief_candidate"]
    assert audit["present"] is True
    assert audit["status"] == "ok"
    assert audit["selected_candidate_id"] == "balanced_execution_packet"
    assert audit["task_contract_present"] is True
    assert audit["future_only_repair_spec_audit"]["validation_gates"] == ["validate_policy_ir"]


def test_arm_artifact_generator_writes_optional_diagnostic_arms(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)

    result = subprocess.run(
        [
            sys.executable,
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


def test_arm_artifact_generator_rejects_invalid_policy_before_overwrite(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)
    policy_path = task_root / "policy_ir.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["route_clusters"][0]["mechanisms"] = ["task_specific_mechanism"]
    policy["route_clusters"][0]["mechanism_evidence"] = [
        {
            "mechanism": "task_specific_mechanism",
            "support_level": "keyword_overlap",
            "evidence": ["route words overlap task words"],
        }
    ]
    policy_path.write_text(json.dumps(policy, ensure_ascii=False, indent=2), encoding="utf-8")
    old_output = task_root / "arm_artifacts" / "KEEP_ME.txt"
    old_output.parent.mkdir(parents=True, exist_ok=True)
    old_output.write_text("existing artifact output\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(CLI), "arm-artifacts", str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    assert "policy_ir.json contract failed before arm artifact generation" in result.stderr
    assert "transferable mechanism" in result.stderr
    assert old_output.is_file()


def test_arm_artifact_generator_rejects_bad_selected_candidate_audit_before_overwrite(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    shutil.copytree(ROOT / "examples" / "minimal" / "task", task_root)
    selected = {
        "schema_version": 1,
        "selected_candidate_id": "balanced_execution_packet",
        "task_contract": {
            "structured_task_contract_present": True,
            "task_contract_item_count": 4,
            "required_for_candidate_selection": True,
        },
        "future_only_repair_spec_audit": {
            "action_count": 1,
            "spec_count": 1,
            "required_fields_present": False,
            "missing_fields": ["compare_control_winner_route_for_future_policy.repair_spec.artifact_targets"],
            "validation_gates": ["validate_policy_ir"],
        },
    }
    (task_root / "selected_agent_brief_candidate.json").write_text(
        json.dumps(selected, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    old_output = task_root / "arm_artifacts" / "KEEP_ME.txt"
    old_output.parent.mkdir(parents=True, exist_ok=True)
    old_output.write_text("existing artifact output\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(CLI), "arm-artifacts", str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    assert "selected_agent_brief_candidate.json failed before arm artifact generation" in result.stderr
    assert "artifact_targets" in result.stderr
    assert old_output.is_file()
