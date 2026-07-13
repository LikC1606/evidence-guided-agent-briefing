from pathlib import Path

import pytest

from scripts.prior_compiler_prompts import evidence_and_prior_prompt


def test_legacy_prior_prompt_does_not_request_probability_assessments() -> None:
    prompt = evidence_and_prior_prompt(Path("task.json"), Path("sources"))

    assert "Include one baseline" in prompt
    assert "route_evidence_assessments" not in prompt
    assert "directional_support" not in prompt


def test_bayesian_prior_prompt_requests_bounded_evidence_route_assessments() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="bayesian-prior"
    )

    for field in (
        "route_evidence_assessments",
        "task_relevance",
        "source_reliability",
        "applicability",
        "directional_support",
    ):
        assert field in prompt
    assert "two to four" in prompt
    assert "candidate or fallback" in prompt
    assert "Do not output route probabilities" in prompt
    assert "current-run endpoints" in prompt


def test_theory_aligned_prompt_requests_only_primitive_assessments() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="theory-aligned-prior"
    )

    for field in (
        "task_relevance",
        "source_reliability",
        "applicability",
        "directional_support",
    ):
        assert field in prompt
    for derived in (
        "prior_strength",
        "prior_entropy",
        "effective_evidence",
        "route_outcome",
    ):
        assert derived not in prompt
    assert "Do not output route probabilities" in prompt


def test_task_belief_prompt_requests_atomic_falsifiable_claims() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="dynamic-task-belief"
    )

    assert "evidence_candidates.json" in prompt
    assert "claim_candidates.json" in prompt
    assert "claims_assessments.json" in prompt
    assert "5 to 10" in prompt
    assert "exactly one mechanism" in prompt
    assert "predicted_observation" in prompt
    assert "non-empty JSON list of strings" in prompt
    assert "first primary metric" in prompt
    assert "Do not use a secondary metric" in prompt
    assert '{"evidence": [...]}' in prompt
    assert '{"claims": [...]}' in prompt
    assert '{"assessments": [...]}' in prompt
    assert "required_capabilities" in prompt
    assert "intervention_dimension" in prompt
    assert "forbidden_edit_markers" in prompt
    assert "Do not write a root JSON array" in prompt
    assert "Do not propose or rank research routes" in prompt
    assert "Do not output probabilities" in prompt


def test_prior_prompt_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="unsupported prior mode"):
        evidence_and_prior_prompt(
            Path("task.json"), Path("sources"), prior_mode="online-bayes"
        )
