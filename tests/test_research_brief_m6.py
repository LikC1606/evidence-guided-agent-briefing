#!/usr/bin/env python3
"""M6 offline tests (v4 plan §5 M6 / §4.1-4.2).

Covers: condition-aware rendering (no unconditional advice), unknown-not-as-verified,
no single-factor attribution from confounded/invalid feedback, no-update on exhausted
budget, and rollback on update/provider failure.
"""
from __future__ import annotations

from scripts.research_brief import (
    CONTRACT_VERSION,
    apply_patch,
    render_unit,
    request_update,
    validate_brief,
    validate_patch,
)


def _base_unit(task_match_status: str = "unknown", task_evidence_status: str = "unverified") -> dict:
    return {
        "method_id": "M1",
        "problem_addressed": "p",
        "method_and_mechanism": "use einsum",
        "applicability": "applies when X",
        "task_match_status": task_match_status,
        "implementation": "edit solution.py",
        "validation": "run check",
        "source_refs": ["S001"],
        "source_support_status": "source_supported",
        "task_evidence_status": task_evidence_status,
        "open_questions": "o",
    }


def _base_brief(units=None) -> dict:
    return {
        "contract_version": CONTRACT_VERSION,
        "task_id": "test-task",
        "task_objective": "x",
        "metric": "runtime_seconds",
        "metric_direction": "lower",
        "allowed_edits": ["solution.py"],
        "forbidden_edits": ["AGENTS.md"],
        "code_snapshot": {"file": None, "sha256": None},
        "source_pack": {"sources": [{"source_id": "S001", "title": "doc A",
                                     "snapshot_hash": "sha256:aa"}]},
        "method_units": units or [_base_unit()],
    }


def test_inapplicable_condition_not_rendered_as_unconditional_advice() -> None:
    not_met = render_unit(_base_unit(task_match_status="condition_not_met"))
    assert "当前任务不适用" in not_met and "不推荐作为无条件方案" in not_met
    unknown = render_unit(_base_unit(task_match_status="unknown"))
    assert "适用条件未知" in unknown and "需先验证条件再采纳" in unknown
    # A condition-met method is not flagged as conditional-unknown.
    met = render_unit(_base_unit(task_match_status="condition_met"))
    assert "当前任务不适用" not in met and "适用条件未知" not in met


def test_unknown_condition_not_changed_to_verified() -> None:
    brief = _base_brief([_base_unit(task_match_status="unknown", task_evidence_status="validated")])
    errors = validate_brief(brief, require_code_snapshot=False)
    assert any("unknown condition" in e and "verified" in e for e in errors), errors
    # unknown is an allowed value; validated evidence only when the condition is known/met.
    good = _base_brief([_base_unit(task_match_status="condition_met", task_evidence_status="validated")])
    good_errors = validate_brief(good, require_code_snapshot=False)
    assert not any("unknown condition" in e for e in good_errors)


def test_allowed_task_match_values_checked() -> None:
    bad = _base_brief([_base_unit()])
    bad["method_units"][0]["task_match_status"] = "not_a_real_value"
    errors = validate_brief(bad, require_code_snapshot=False)
    assert any("task_match_status value" in e for e in errors)


def test_confounded_feedback_cannot_change_evidence_claim_fields() -> None:
    brief = _base_brief([_base_unit()])
    known = {"S001"}
    # Attributing a single method from confounded feedback is rejected.
    patch = {"operations": [{"op": "revise", "method_id": "M1",
                             "unit": {"task_evidence_status": "validated"}}]}
    errors = validate_patch(patch, brief=brief, source_ids_known=known,
                            feedback_category="confounded_or_unattributable")
    assert any("may not change evidence/attribution fields" in e for e in errors), errors
    # Adding a method from confounded feedback is rejected.
    add_patch = {"operations": [{"op": "add", "method_id": "M-NEW", "unit": {"source_refs": ["S001"]}}]}
    errors2 = validate_patch(add_patch, brief=brief, source_ids_known=known,
                             feedback_category="confounded_or_unattributable")
    assert any("confounded feedback may not add a method" in e for e in errors2), errors2
    # Only an uncertainty note (open_questions) is permitted under confounded feedback.
    ok_patch = {"operations": [{"op": "revise", "method_id": "M1",
                                "unit": {"open_questions": "outcome confounded; no attribution"}}]}
    assert not validate_patch(ok_patch, brief=brief, source_ids_known=known,
                              feedback_category="confounded_or_unattributable")


def test_invalid_feedback_cannot_change_evidence_or_content() -> None:
    brief = _base_brief([_base_unit()])
    known = {"S001"}
    patch = {"operations": [{"op": "revise", "method_id": "M1",
                             "unit": {"method_and_mechanism": "new mechanism claim"}}]}
    errors = validate_patch(patch, brief=brief, source_ids_known=known,
                            feedback_category="invalid_feedback")
    assert any("invalid_feedback" in e for e in errors), errors


def test_no_future_budget_rejects_update() -> None:
    brief = _base_brief([_base_unit()])
    known = {"S001"}
    patch = {"operations": [{"op": "revise", "method_id": "M1", "unit": {"open_questions": "n"}}]}
    # Last round: not even a substantive note is committed without a future budget.
    errors = validate_patch(patch, brief=brief, source_ids_known=known, budget_left=0)
    assert any("no future budget" in e for e in errors), errors
    # no_change is still legal at the final round.
    assert not validate_patch({"operation": "no_change"}, brief=brief, source_ids_known=known, budget_left=0)


def test_update_failure_rolls_back_to_original_brief() -> None:
    brief = _base_brief([_base_unit(), _base_unit()])
    brief["method_units"][1]["method_id"] = "M2"
    units_before = [dict(u) for u in brief["method_units"]]

    # Provider error -> fail -> original brief returned unchanged.
    def failing_provider(prompt, max_tokens, timeout):
        return "", "provider boom"

    out = request_update(dict(brief), recent_event={"trial_id": 1, "feedback_category": "measurement_support"},
                         provider=failing_provider, source_ids_known={"S001"})
    assert out["accepted"] is False and out["status"] == "failed"
    assert out["brief"]["method_units"] == units_before

    # Invalid patch JSON from provider -> fail -> rollback to original.
    def bad_json_provider(prompt, max_tokens, timeout):
        return "not json", ""

    out2 = request_update(dict(brief), recent_event={"trial_id": 1, "feedback_category": "measurement_support"},
                          provider=bad_json_provider, source_ids_known={"S001"})
    assert out2["accepted"] is False and out2["status"] == "invalid"
    assert out2["brief"]["method_units"] == units_before
