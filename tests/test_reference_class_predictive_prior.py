from __future__ import annotations

import copy

import pytest

from scripts.reference_class_predictive_prior import (
    CREDIBLE_LEVEL,
    PREDICTIVE_PRIOR_CARD_CONTRACT,
    PREDICTIVE_PRIOR_CONTRACT,
    REFERENCE_CASES_CONTRACT,
    build_headroom_audit,
    build_predictive_prior_curation_audit,
    build_prospective_headroom_audit,
    build_predictive_prior_card,
    compile_reference_class_predictive_prior,
    predictive_factor_text_sha256,
    validate_headroom_audit,
    validate_predictive_prior_curation_audit,
    validate_predictive_prior_card,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256


def test_mechanism_operational_boundary_survives_prior_compilation() -> None:
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": [],
        "evidence": [],
    }
    cases = []
    for index, state in enumerate(("true", "true", "true", "true", "false"), 1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        evidence["sources"].append({"source_id": source_id})
        evidence["evidence"].append(
            {"source_id": source_id, "evidence_id": evidence_id}
        )
        cases.append(
            {
                "case_id": f"C{index:03d}",
                "state": state,
                "source_id": source_id,
                "evidence_id": evidence_id,
                "context_match": True,
                "explicit_support": True,
                "locator": {"artifact": "parsed.md"},
            }
        )
    boundary = {
        "supported_structure": [
            "fit each target from competing measured predictors",
            "score each source by its direct target-conditional contribution",
        ],
        "required_invariants": [
            "preserve source-to-target direction",
        ],
        "unsupported_substitutions": [
            "residual dependence as a direction proxy without separate evidence",
        ],
    }
    reference = {
        "contract_version": "egab.reference_class_cases.v1",
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {"domain": "fixture"},
        "reference_class_rule": "Matched fixture protocol.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Does nonlinear conditional structure help?",
                "state_true": "Nonlinear conditional structure helps.",
                "state_false": "Linear conditional structure is sufficient.",
                "observable_if_true": "The nonlinear diagnostic improves AUPRC.",
                "observable_if_false": "The nonlinear diagnostic does not improve AUPRC.",
                "scope_conditions": ["Matched fixture protocol."],
                "operational_boundary": boundary,
                "cases": cases,
            }
        ],
    }

    compiled = compile_reference_class_predictive_prior(reference)
    card = build_predictive_prior_card(compiled, probability_mode="literature")

    assert compiled["factors"][0]["operational_boundary"] == boundary
    assert card["factors"][0]["operational_boundary"] == boundary


def _reference(
    states: tuple[str, ...] = ("true", "true", "true", "true", "false")
) -> dict[str, object]:
    return {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": "a" * 64,
        "target_context": {"domain": "fixture", "sampling": "regular"},
        "reference_class_rule": "Same domain and measurement protocol.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Does local temporal dependence affect the task?",
                "state_true": "Local temporal dependence is active.",
                "state_false": "Local temporal dependence is absent.",
                "observable_if_true": "Short-lag residual correlation remains positive.",
                "observable_if_false": "Lag features do not improve held-out error.",
                "scope_conditions": ["Regularly sampled measurements."],
                "cases": [
                    {
                        "case_id": f"C{index:03d}",
                        "state": state,
                        "source_id": f"S{index:03d}",
                        "evidence_id": f"E{index:03d}",
                        "context_match": True,
                        "explicit_support": True,
                        "locator": {"page": index},
                    }
                    for index, state in enumerate(states, start=1)
                ],
            }
        ],
    }


def test_compiles_beta_binomial_predictive_prior() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())

    assert compiled["contract_version"] == PREDICTIVE_PRIOR_CONTRACT
    assert compiled["prior_readiness"] == "ready"
    assert compiled["informative_factor_count"] == 1
    factor = compiled["factors"][0]
    assert factor["matched_true_count"] == 4
    assert factor["matched_false_count"] == 1
    assert factor["posterior_alpha"] == 5.0
    assert factor["posterior_beta"] == 2.0
    assert factor["probability_true"] == pytest.approx(5 / 7)
    assert factor["credible_interval"]["level"] == CREDIBLE_LEVEL
    assert factor["credible_interval"]["lower"] < factor["probability_true"]
    assert factor["credible_interval"]["upper"] > factor["probability_true"]
    assert factor["leave_one_source_out"]["direction_stable"] is True
    assert validate_reference_class_predictive_prior(compiled) == []


def test_source_clusters_contribute_one_bernoulli_observation() -> None:
    reference = _reference(
        ("true", "true", "true", "true", "false", "false")
    )
    cluster_ids = (
        "shared-generator",
        "shared-generator",
        "independent-2",
        "independent-3",
        "independent-4",
        "independent-5",
    )
    for case, cluster_id in zip(
        reference["factors"][0]["cases"], cluster_ids, strict=True
    ):
        case["source_cluster_id"] = cluster_id

    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]

    assert factor["matched_source_count"] == 5
    assert factor["matched_true_count"] == 3
    assert factor["matched_false_count"] == 2
    assert factor["posterior_alpha"] == 4.0
    assert factor["posterior_beta"] == 3.0


def test_unknown_and_context_mismatch_are_not_counted_as_false() -> None:
    payload = _reference(("true", "true", "true", "true", "false", "unknown"))
    payload["factors"][0]["cases"][-1]["explicit_support"] = False
    extra = copy.deepcopy(payload["factors"][0]["cases"][0])
    extra.update(
        {
            "case_id": "C999",
            "source_id": "S999",
            "evidence_id": "E999",
            "state": "false",
            "context_match": False,
        }
    )
    payload["factors"][0]["cases"].append(extra)

    factor = compile_reference_class_predictive_prior(payload)["factors"][0]

    assert factor["matched_true_count"] == 4
    assert factor["matched_false_count"] == 1
    assert factor["matched_source_count"] == 5


def test_rejects_implicit_false_and_duplicate_counted_source() -> None:
    implicit = _reference()
    implicit["factors"][0]["cases"][-1]["explicit_support"] = False
    assert "counted true/false cases require explicit source support" in (
        validate_reference_class_cases(implicit)
    )

    duplicate = _reference()
    duplicate["factors"][0]["cases"][-1]["source_id"] = "S001"
    assert (
        "counted reference cases must use independent source IDs within a factor"
        in validate_reference_class_cases(duplicate)
    )


def test_abstains_when_probability_or_loo_direction_is_not_stable() -> None:
    compiled = compile_reference_class_predictive_prior(
        _reference(("true", "true", "true", "false", "false"))
    )

    factor = compiled["factors"][0]
    assert compiled["prior_readiness"] == "abstain"
    assert factor["informative"] is False
    assert "posterior_mean_is_neutral" in factor["abstain_reasons"]
    assert "leave_one_source_out_direction_is_unstable" in factor["abstain_reasons"]


def test_admits_probability_exactly_at_non_neutral_boundary() -> None:
    compiled = compile_reference_class_predictive_prior(
        _reference(("true", "true", "true", "true", "true", "false", "false", "false"))
    )

    factor = compiled["factors"][0]
    assert factor["probability_true"] == 0.6
    assert factor["informative"] is True
    assert factor["abstain_reasons"] == []


def test_cards_match_semantics_and_change_only_probability_assignment() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())
    literature = build_predictive_prior_card(compiled, probability_mode="literature")
    uniform = build_predictive_prior_card(compiled, probability_mode="uniform")

    assert literature["contract_version"] == PREDICTIVE_PRIOR_CARD_CONTRACT
    assert literature["factor_text_sha256"] == uniform["factor_text_sha256"]
    assert literature["factors"][0]["probability_true"] == pytest.approx(5 / 7)
    assert uniform["factors"][0]["probability_true"] == 0.5
    assert uniform["factors"][0]["credible_interval"] == {
        "level": CREDIBLE_LEVEL,
        "lower": 0.0,
        "upper": 1.0,
        "method": "neutral_control",
    }
    assert all("state" not in row for row in literature["factors"][0]["source_refs"])
    assert validate_predictive_prior_card(literature) == []
    assert validate_predictive_prior_card(uniform) == []


def test_curated_card_audit_requires_atomic_bounded_actionable_knowledge() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())
    card = build_predictive_prior_card(compiled, probability_mode="literature")

    audit = build_predictive_prior_curation_audit(card)

    assert audit["status"] == "passed"
    assert audit["online_update"] is False
    assert audit["quality_dimensions"] == [
        "atomicity",
        "scope_boundedness",
        "actionability",
        "source_traceability",
        "compactness",
    ]
    assert audit["factor_audits"] == [
        {
            "factor_id": "P001",
            "atomicity": True,
            "scope_boundedness": True,
            "actionability": True,
            "source_traceability": True,
            "failure_reasons": [],
        }
    ]
    assert audit["compactness"] is True
    assert validate_predictive_prior_curation_audit(audit, card=card) == []


def test_curation_audit_is_recomputed_from_the_bound_card() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())
    card = build_predictive_prior_card(compiled, probability_mode="literature")
    audit = build_predictive_prior_curation_audit(card)
    audit["factor_audits"][0]["actionability"] = False
    audit["factor_audits"][0]["failure_reasons"] = ["actionability"]
    audit["status"] = "rejected"

    assert "predictive prior curation factor audit does not match card" in (
        validate_predictive_prior_curation_audit(audit, card=card)
    )


def test_curation_audit_rejects_inflated_independent_source_count() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())
    card = build_predictive_prior_card(compiled, probability_mode="literature")
    card["factors"][0]["source_refs"] = card["factors"][0]["source_refs"][:1]
    card["factor_text_sha256"] = predictive_factor_text_sha256(card["factors"])

    audit = build_predictive_prior_curation_audit(card)

    assert audit["status"] == "rejected"
    assert audit["factor_audits"][0]["source_traceability"] is False
    assert audit["factor_audits"][0]["failure_reasons"] == ["source_traceability"]


def test_curation_audit_requires_a_valid_bound_card_hash() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())
    card = build_predictive_prior_card(compiled, probability_mode="literature")
    audit = build_predictive_prior_curation_audit(card)
    audit["predictive_prior_card_sha256"] = "not-a-hash"

    assert "predictive prior curation card hash is invalid" in (
        validate_predictive_prior_curation_audit(audit)
    )


def test_permuted_card_requires_two_admitted_factors() -> None:
    compiled = compile_reference_class_predictive_prior(_reference())

    with pytest.raises(ValueError, match="requires at least two factors"):
        build_predictive_prior_card(compiled, probability_mode="permuted")


def test_headroom_audit_is_treatment_blind_and_rejects_ceiling() -> None:
    passed = build_headroom_audit(
        task_id="fixture-task",
        ceiling_reached=False,
        native_artifact_sha256="b" * 64,
        evaluator_sha256="c" * 64,
    )
    rejected = build_headroom_audit(
        task_id="fixture-task",
        ceiling_reached=True,
        native_artifact_sha256="b" * 64,
        evaluator_sha256="c" * 64,
    )

    assert passed["status"] == "passed"
    assert rejected["status"] == "rejected"
    assert validate_headroom_audit(passed) == []
    assert validate_headroom_audit(rejected) == []


def test_prospective_headroom_audit_records_no_target_screen() -> None:
    audit = build_prospective_headroom_audit(
        task_id="fixture-task", evaluator_sha256="c" * 64
    )
    assert audit["status"] == "not_screened_prospective"
    assert audit["native_artifact_sha256"] is None
    assert audit["reason_codes"] == ["prospective_outcome_blind_design"]
    assert validate_headroom_audit(audit) == []
    audit["native_artifact_sha256"] = "b" * 64
    assert "prospective headroom audit cannot bind a Native outcome" in (
        validate_headroom_audit(audit)
    )
