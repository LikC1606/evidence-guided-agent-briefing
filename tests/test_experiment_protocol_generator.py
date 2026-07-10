#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"
VALIDATOR = ROOT / "scripts" / "validate_egab_contracts.py"


def test_protocol_generator_writes_valid_three_arm_protocol(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    result = subprocess.run(
        [
            "python3",
            str(CLI),
            "protocol",
            str(task_root),
            "--experiment-name",
            "structure_vs_prose_demo",
            "--objective",
            "Test whether verified policy structure improves route control beyond prose evidence.",
            "--seed",
            "11",
            "--seed",
            "13",
            "--budget",
            "100 rounds",
            "--task",
            "demo benchmark",
            "--metric",
            "primary score",
            "--framework",
            "deepscientist",
            "--framework",
            "autoresearch",
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    protocol_path = task_root / "experiment_protocol.json"
    assert payload["status"] == "ok"
    assert payload["experiment_protocol"] == str(protocol_path)
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    assert [arm["name"] for arm in protocol["arms"]] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    ]
    assert protocol["matched_factors"]["seed_set"] == [11, 13]
    assert protocol["matched_factors"]["budget"] == "100 rounds"
    assert protocol["matched_factors"]["task"] == "demo benchmark"
    assert protocol["frameworks"] == ["deepscientist", "autoresearch"]
    assert protocol["model_contract"]["control"]["model"] == "gpt-5.6"
    assert protocol["model_contract"]["control"]["reasoning_effort"] == "xhigh"
    assert protocol["model_contract"]["execution"]["model"] == "gpt-5.4"
    assert protocol["model_contract"]["fallback_model_allowed"] is False
    assert protocol["primary_comparison"] == {
        "control_arm": "FREE_TEXT_BRIEF",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "rationale": "Isolate verified policy structure beyond equivalent prose evidence context.",
    }
    assert protocol["evidence_pool_control"] == {
        "source": "same_retained_evidence_registry",
        "free_text_arm": "FREE_TEXT_BRIEF",
        "verified_policy_arm": "VERIFIED_POLICY_BRIEF",
        "require_matching_evidence_fingerprint": True,
        "purpose": "Control for evidence volume/content so the primary contrast isolates verified policy structure.",
    }
    assert {
        "control_arm": "NO_BRIEF",
        "treatment_arm": "FREE_TEXT_BRIEF",
        "purpose": "Estimate the effect of adding unverified evidence context.",
    } in protocol["secondary_comparisons"]
    assert "frontier_adoption_rate" in protocol["primary_process_metrics"]
    assert "best_at_100" in protocol["endpoint_metrics"]

    validation = subprocess.run(
        ["python3", str(VALIDATOR), "--experiment-protocol", str(protocol_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert validation.returncode == 0, validation.stderr + validation.stdout


def test_protocol_generator_writes_optional_diagnostic_arm_contract(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    result = subprocess.run(
        [
            "python3",
            str(CLI),
            "protocol",
            str(task_root),
            "--experiment-name",
            "diagnostic_structure_vs_retrieval",
            "--objective",
            "Separate policy structure from search-only and irrelevant-brief effects.",
            "--seed",
            "11",
            "--seed",
            "13",
            "--budget",
            "100 rounds",
            "--task",
            "demo benchmark",
            "--metric",
            "primary score",
            "--framework",
            "deepscientist",
            "--framework",
            "autoresearch",
            "--diagnostic-arms",
            "IRRELEVANT_BRIEF,SEARCH_ONLY",
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    protocol_path = task_root / "experiment_protocol.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    assert [arm["name"] for arm in protocol["arms"]] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    ]
    assert [arm["name"] for arm in protocol["diagnostic_arms"]] == ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]
    assert all(arm["analysis_role"] == "diagnostic_only" for arm in protocol["diagnostic_arms"])
    assert {
        "control_arm": "SEARCH_ONLY",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "purpose": "Separate retrieval-only evidence from reviewed policy compilation.",
        "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
    } in protocol["diagnostic_comparisons"]
    assert {
        "control_arm": "IRRELEVANT_BRIEF",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "purpose": "Detect generic verbosity or placebo-brief effects.",
        "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
    } in protocol["diagnostic_comparisons"]

    validation = subprocess.run(
        ["python3", str(VALIDATOR), "--experiment-protocol", str(protocol_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert validation.returncode == 0, validation.stderr + validation.stdout
