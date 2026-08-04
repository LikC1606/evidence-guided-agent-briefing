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

    assert "single root field evidence" in prompt
    assert "single root field claims" in prompt
    assert "single root field assessments" in prompt
    assert "Write exactly three JSON files" in prompt
    assert "claim_candidates.json" in prompt
    assert "Use tools to create those files" in prompt
    assert "exactly 5 claims" in prompt
    assert "exactly one mechanism" in prompt
    assert "predicted_observation" in prompt
    assert "non-empty JSON list of strings" in prompt
    assert "first primary metric" in prompt
    assert "Do not use a secondary metric" in prompt
    assert "required_capabilities" in prompt
    assert "intervention_dimension" in prompt
    assert "forbidden_edit_markers" in prompt
    assert "claim_role" in prompt
    assert "mechanism_prior" in prompt
    assert "procedure_guardrail" in prompt
    assert "Mere implementation availability or generic plausibility is not enough" in prompt
    assert "If task-specific support is ambiguous, use procedure_guardrail" in prompt
    assert "Do not use a root JSON array in any output file" in prompt
    assert "Do not propose or rank research routes" in prompt
    assert "Do not output probabilities" in prompt


def test_latent_prior_prompt_treats_fixed_conditions_as_authoritative() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="latent-scientific-prior"
    )
    normalized = " ".join(prompt.split())

    assert "fixed_conditions" in prompt
    assert "authoritative descriptions of the frozen" in prompt
    assert "Do not claim that a default branch or parameter is active" in prompt
    assert "TASK_CONTRACT remains context rather than an evidence source_id" in prompt
    assert "Counterevidence must address that same proposition" in normalized
    assert "Separate an implementation condition from its downstream performance consequence" in normalized
    assert "0 to 5 latent scientific properties" in prompt
    assert "Output zero properties" in prompt
    assert "Evidence confidence and relevance are not prevalence" in normalized
    assert "deterministic generator settings" in normalized.lower()
    assert "Multiple excerpts, tables, repository files" in prompt
    assert "only one retained source may enter startup sampling" in prompt
    assert "source reliability alone does not determine the probability" in normalized
    assert "never invent neutral or irrelevant support" in normalized.lower()
    assert "verify every evidence quote as an exact UTF-8 substring" in prompt
    assert "Never repair a mismatch by normalizing whitespace" in prompt
    assert "Never use metadata.md as evidence" in prompt
    assert "Evidence from metadata.md must use confidence low" not in prompt
    assert "confidence must be exactly one of low, medium, or high" in prompt


def test_latent_prior_prompt_freezes_optional_property_taxonomy(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    sources.mkdir()
    taxonomy = sources / "property_taxonomy.json"
    taxonomy.write_text("{}", encoding="utf-8")

    prompt = evidence_and_prior_prompt(
        Path("task.json"), sources, prior_mode="latent-scientific-prior"
    )
    normalized = " ".join(prompt.split())

    assert str(taxonomy) in prompt
    assert "evaluate every taxonomy factor" in prompt
    assert "use its property_id, property_type, and proposition verbatim" in prompt
    assert "result may contain zero properties" in normalized
    assert "not a hypothesis list" in normalized
    assert "downstream open" in normalized
    assert "not whether the factor can be represented" in normalized
    assert "generic feature list, software capability" in normalized
    assert "must use directional_support 0" in normalized
    assert "missing evidence is neutral rather than negative" in normalized


def test_decision_prior_separates_task_condition_from_utility() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="decision-separating-prior"
    )
    normalized = " ".join(prompt.split())

    assert "limited to the latent task condition itself" in prompt
    assert "deterministic generator settings" in normalized.lower()
    assert "belong in evidence, not in the probabilistic prior" in normalized
    assert "utility_if_true and utility_if_false" in prompt
    assert "do not turn an upper bound into equality" in normalized
    assert "scope_conditions and observable_implications must each be non-empty JSON lists" in normalized
    assert "evidence_ids must be a non-empty JSON list" in normalized
    assert "utility_if_true, utility_if_false, and discriminating_observation must each be a non-empty string" in normalized


def test_multiv1_prompt_requires_decision_separation_without_ensembling() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="multiv1"
    )
    normalized = " ".join(prompt.split())

    assert "at least one observable implication" in normalized
    assert "distinguish it from every other candidate" in normalized
    assert "different property IDs or titles do not establish useful diversity" in normalized
    assert "must not interpret probabilities as feature, model, prediction, or ensemble weights" in normalized
    assert "must not implement all candidates simultaneously" in normalized


def test_decision_prior_prefers_finite_budget_decision_quality() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="decision-separating-prior"
    )
    normalized = " ".join(prompt.split())

    assert "change a finite-budget scientific decision" in normalized
    assert "Reject redundant properties" in normalized
    assert "scaling, repeated structure, dimensional growth, or amortization" in normalized
    assert "Inspect relevant retained generator and implementation files" in normalized
    assert "API documentation alone is insufficient" in normalized
    assert "concrete, falsifiable failure conditions" in normalized
    assert "without prescribing a repair, candidate, or experiment" in normalized
    assert "0 to 3 latent scientific properties" in normalized
    assert "Return fewer properties rather than filler" in normalized
    assert "complement rather than duplicate" in normalized
    assert "remain unresolved at the first agent decision" in normalized


def test_latent_prior_prompt_conditions_on_frozen_shared_context() -> None:
    prompt = evidence_and_prior_prompt(
        Path("task.json"), Path("sources"), prior_mode="decision-separating-prior"
    )
    normalized = " ".join(prompt.split())

    assert "P(z | frozen prior context, literature)" in normalized
    assert "shared with every experimental arm" in normalized
    assert "reference-class prevalence" in normalized
    assert "A single matching example is not prevalence evidence" in normalized
    assert "target labels, residuals, metrics, endpoint outcomes" in normalized
    assert "intervention convention" in normalized
    assert "cannot establish that the current task already applies" in normalized
    assert "only in utility_if_true and utility_if_false" in normalized


def test_prior_prompt_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="unsupported prior mode"):
        evidence_and_prior_prompt(
            Path("task.json"), Path("sources"), prior_mode="online-bayes"
        )
