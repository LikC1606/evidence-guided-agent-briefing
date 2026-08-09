#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
METHOD_CARD = SKILL_ROOT / "references" / "egab-method-card.md"


def test_method_card_exists_and_names_method_not_skill_only() -> None:
    assert METHOD_CARD.is_file()
    text = METHOD_CARD.read_text(encoding="utf-8")
    assert "Evidence-Guided Experiment Planning" in text
    assert "document-only prior compiler" in text
    assert "not a prompt-only skill" in text


def test_method_card_defines_inputs_outputs_and_contract_versions() -> None:
    text = METHOD_CARD.read_text(encoding="utf-8")
    for phrase in [
        "## Inputs",
        "## Outputs",
        "policy_ir.json",
        "agent_brief.md",
        "egab.policy_ir.v1",
        "egab.route_trajectory.v1",
        "egab.valid_run_curation.v1",
    ]:
        assert phrase in text


def test_method_card_contains_claim_boundaries_and_proxy_review_warning() -> None:
    text = METHOD_CARD.read_text(encoding="utf-8")
    for phrase in [
        "## Supported Claims",
        "## Unsupported Claims",
        "does not support universal endpoint superiority",
        "proxy review",
        "not independent human validation",
        "must not be used to recompile the treatment brief for the same ablation",
    ]:
        assert phrase in text


def test_method_card_contains_failure_taxonomy() -> None:
    text = METHOD_CARD.read_text(encoding="utf-8")
    for phrase in [
        "retrieval mismatch",
        "weak route compilation",
        "brief ignored",
        "invalid proposal",
        "endpoint variance",
        "post-hoc contamination",
    ]:
        assert phrase in text
