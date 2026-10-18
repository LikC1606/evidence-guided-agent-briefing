#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
HANDOFF = SKILL_ROOT / "history/docs/collaborator-handoff.md"
README = SKILL_ROOT / "README.md"


def test_archived_collaborator_handoff_exists_and_names_core_artifacts() -> None:
    text = HANDOFF.read_text(encoding="utf-8")

    required_terms = [
        "Evidence-Guided Experiment Planning",
        "task_context.json",
        "project_context.md",
        "memo_for_review.md",
        "reviewed_memo_v2.md",
        "policy_ir.json",
        "agent_brief.md",
        "route_trajectory_summary.json",
        "valid_run_summary.json",
        "failure_diagnosis.json",
        "diagnostic-arm pipeline/batch gates",
    ]
    for term in required_terms:
        assert term in text


def test_archived_collaborator_handoff_includes_run_and_audit_commands() -> None:
    text = HANDOFF.read_text(encoding="utf-8")

    required_commands = [
        "scripts/run_default_briefing_pipeline.py",
        "scripts/update_literature_status.py",
        "scripts/compile_reviewed_memo_to_brief.py",
        "scripts/verify_policy_ir_artifacts.py",
        "scripts/analyze_route_trajectory.py",
        "scripts/curate_valid_runs.py",
        "scripts/diagnose_egab_failures.py",
        "scripts/validate_egab_contracts.py",
        "--arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
        "--control-arm FREE_TEXT_BRIEF",
        "--treatment-arm VERIFIED_POLICY_BRIEF",
    ]
    for command in required_commands:
        assert command in text

    stale_two_arm_terms = [
        "--arms CONTROL,EGAB",
        "--control-arm CONTROL",
        "--treatment-arm EGAB",
    ]
    for term in stale_two_arm_terms:
        assert term not in text


def test_archived_collaborator_handoff_states_claim_boundaries() -> None:
    text = HANDOFF.read_text(encoding="utf-8")

    boundary_terms = [
        "proxy review",
        "not independent human validation",
        "matched seeds",
        "equal budget",
        "must not use current ablation endpoint results",
        "does not prove endpoint causality",
    ]
    for term in boundary_terms:
        assert term in text


def test_readme_history_entry_leads_to_archived_collaborator_handoff() -> None:
    text = README.read_text(encoding="utf-8")

    assert "history/README.md" in text
    history_index = (SKILL_ROOT / "history/README.md").read_text(encoding="utf-8")
    assert "catalog.md" in history_index
    catalog = (SKILL_ROOT / "history/catalog.md").read_text(encoding="utf-8")
    assert "docs/collaborator-handoff.md" in catalog
