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


def test_prior_prompt_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="unsupported prior mode"):
        evidence_and_prior_prompt(
            Path("task.json"), Path("sources"), prior_mode="online-bayes"
        )
