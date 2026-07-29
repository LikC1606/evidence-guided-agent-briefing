from __future__ import annotations

from scripts.analyze_open_prior_experiment import analyze_open_prior_rows


def row(
    seed: int,
    arm: str,
    metric: float | None,
    *,
    status: str = "complete",
) -> dict[str, object]:
    return {
        "task_id": "fast-task",
        "seed": seed,
        "arm": arm,
        "status": status,
        "valid": status == "complete",
        "metric_value": metric,
        "baseline_metric": 1.0,
        "metric_direction": "decrease",
        "success_threshold": 0.05,
    }


def test_open_prior_analysis_uses_endpoint_success_not_candidate_regret() -> None:
    rows = [
        row(1, "NATIVE", 0.90),
        row(1, "STATIC_EGAB", 0.80),
        row(1, "SHUFFLED_DYNAMIC", 0.96),
        row(2, "NATIVE", 0.98),
        row(2, "STATIC_EGAB", 0.90),
        row(2, "SHUFFLED_DYNAMIC", 0.99),
        row(3, "NATIVE", None, status="failed"),
        row(3, "STATIC_EGAB", None, status="failed"),
        row(3, "SHUFFLED_DYNAMIC", None, status="failed"),
    ]

    report = analyze_open_prior_rows(rows)

    assert report["arms"]["NATIVE"] == {
        "attempted": 3,
        "complete_valid": 2,
        "failures": 1,
        "failure_rate": 1 / 3,
        "successes": 1,
        "success_rate": 0.5,
        "mean_improvement": 0.06,
    }
    assert report["arms"]["STATIC_EGAB"]["success_rate"] == 1.0
    assert report["paired"]["egab_vs_native"] == {
        "complete_pairs": 2,
        "success_rate_difference": 0.5,
        "continuous_wins": 2,
        "continuous_losses": 0,
        "continuous_ties": 0,
        "mean_paired_improvement_difference": 0.09,
    }
    assert report["paired"]["shuffled_vs_native"]["success_rate_difference"] == -0.5
    assert "candidate" not in str(report).lower()


def test_open_prior_analysis_reports_dynamic_egab_separately() -> None:
    rows = [
        row(1, "NATIVE", 0.90),
        row(1, "DYNAMIC_EGAB", 0.70),
        row(1, "SHUFFLED_DYNAMIC", 0.95),
    ]

    report = analyze_open_prior_rows(rows)

    assert report["arms"]["DYNAMIC_EGAB"]["success_rate"] == 1.0
    assert report["paired"]["dynamic_egab_vs_native"] == {
        "complete_pairs": 1,
        "success_rate_difference": 0.0,
        "continuous_wins": 1,
        "continuous_losses": 0,
        "continuous_ties": 0,
        "mean_paired_improvement_difference": 0.2,
    }
