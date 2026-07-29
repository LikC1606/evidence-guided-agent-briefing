from __future__ import annotations

from scripts.analyze_gas_drift_fixed_prior_public import (
    _markdown,
    _mean_pairwise_token_jaccard_distance,
    _mechanism_summary,
)


def test_pairwise_mechanism_distance_is_lexical_and_bounded() -> None:
    assert _mean_pairwise_token_jaccard_distance(["quantile alignment"]) == 0.0
    distance = _mean_pairwise_token_jaccard_distance(
        ["quantile feature alignment", "covariance feature alignment"]
    )
    assert distance == 0.5


def test_mechanism_summary_counts_promotions_and_clean_audits() -> None:
    rows = [
        {
            "arm": "NATIVE",
            "mechanism": "quantile alignment",
            "mechanism_sha256": "a" * 64,
            "candidate_promoted": True,
            "prior_decision": "not_available",
            "proposal_audit": "ok",
            "implementation_audit": "ok",
        },
        {
            "arm": "NATIVE",
            "mechanism": "covariance alignment",
            "mechanism_sha256": "b" * 64,
            "candidate_promoted": False,
            "prior_decision": "not_available",
            "proposal_audit": "ok",
            "implementation_audit": "ok",
        },
    ]
    summary = _mechanism_summary(rows, ["NATIVE"])["NATIVE"]
    assert summary["proposal_count"] == 2
    assert summary["exact_unique_mechanism_count"] == 2
    assert summary["candidate_promotion_count"] == 1
    assert summary["all_stage_audits_clean"] is True


def test_markdown_uses_frozen_round_count() -> None:
    report = {
        "decision": "stop_before_hidden_evaluation",
        "rounds": 2,
        "baseline_metric": 0.3,
        "observed_campaign_start_metric": 0.31,
        "baseline_remeasurement_delta": 0.01,
        "arm_summary": {},
        "primary_contrasts": [],
        "mechanism_summary": {},
    }
    markdown = _markdown(report)
    assert "Mean 2-round metric" in markdown
    assert "Mean 4-round metric" not in markdown
