from __future__ import annotations

import pytest

from scripts.evidence_use_contracts import summarize_prior_utilization


def _row(
    hypothesis_id: str,
    *,
    decision: str,
    factor_ids: list[str],
    success: bool,
) -> dict[str, object]:
    return {
        "trace": {
            "generated_hypothesis_id": hypothesis_id,
            "prior_available": True,
            "prior_read": True,
            "prior_decision": decision,
            "property_ids_used": factor_ids,
        },
        "outcome_success": success,
    }


def test_summarizes_prior_use_as_downstream_utility_not_text_quality() -> None:
    summary = summarize_prior_utilization(
        [
            _row("H1", decision="used", factor_ids=["P001"], success=True),
            _row(
                "H2",
                decision="modified",
                factor_ids=["P001", "P002"],
                success=False,
            ),
            _row("H3", decision="rejected", factor_ids=[], success=True),
        ],
        known_factor_ids=["P001", "P002"],
    )

    assert summary["contract_version"] == "egab.prior_utilization.v1"
    assert summary["trace_count"] == 3
    assert summary["prior_read_rate"] == pytest.approx(1.0)
    assert summary["prior_use_rate"] == pytest.approx(2 / 3)
    assert summary["prior_rejection_rate"] == pytest.approx(1 / 3)
    assert summary["successful_prior_use_rate"] == pytest.approx(1 / 2)
    assert summary["factor_coverage"] == pytest.approx(1.0)
    assert summary["mean_factors_per_proposal"] == pytest.approx(1.0)
    assert summary["factor_use_counts"] == {"P001": 2, "P002": 1}


@pytest.mark.parametrize(
    ("prior_read", "prior_decision"),
    [(False, "rejected"), (True, "not_available")],
)
def test_rejects_inconsistent_available_prior_trace(
    prior_read: bool, prior_decision: str
) -> None:
    row = _row(
        "H1", decision=prior_decision, factor_ids=[], success=False
    )
    row["trace"]["prior_read"] = prior_read

    with pytest.raises(
        ValueError, match="available prior utilization trace is inconsistent"
    ):
        summarize_prior_utilization([row], known_factor_ids=["P001"])
