import pytest

from scripts.theory_alignment import expected_early_auc, theory_alignment


def test_exact_alignment_and_predicted_early_lift() -> None:
    report = theory_alignment(
        {"R1": 0.50, "R2": 0.28, "R3": 0.15, "R4": 0.07},
        {"R1": 0.55, "R2": 0.25, "R3": 0.15, "R4": 0.05},
        early_horizon=10,
    )

    assert report["alignment"] == pytest.approx(0.121)
    assert report["predicted_early_auc"] == pytest.approx(0.832102, abs=1e-6)
    assert report["uniform_predicted_early_auc"] == pytest.approx(0.716894, abs=1e-6)
    assert report["predicted_early_auc_lift"] > 0.0
    assert report["predicted_lift_sign"] == 1


def test_anti_alignment_has_negative_predicted_lift() -> None:
    report = theory_alignment(
        {"R1": 0.8, "R2": 0.2}, {"R1": 0.1, "R2": 0.9}, early_horizon=5
    )

    assert report["alignment"] < 0.0
    assert report["predicted_early_auc_lift"] < 0.0
    assert report["predicted_lift_sign"] == -1


def test_uniform_prior_has_zero_alignment() -> None:
    report = theory_alignment(
        {"R1": 0.5, "R2": 0.5}, {"R1": 0.2, "R2": 0.9}, early_horizon=3
    )

    assert report["alignment"] == pytest.approx(0.0)
    assert report["predicted_early_auc_lift"] == pytest.approx(0.0)
    assert report["predicted_lift_sign"] == 0


def test_expected_early_auc_rejects_invalid_contract() -> None:
    with pytest.raises(ValueError, match="success_probability"):
        expected_early_auc(1.1, 3)
    with pytest.raises(ValueError, match="horizon"):
        expected_early_auc(0.5, 0)


def test_alignment_rejects_incomplete_routes_and_invalid_values() -> None:
    with pytest.raises(ValueError, match="route sets must match"):
        theory_alignment({"R1": 1.0}, {"R2": 1.0}, early_horizon=2)
    with pytest.raises(ValueError, match="outcomes"):
        theory_alignment({"R1": 0.5, "R2": 0.5}, {"R1": 0.0, "R2": 1.1}, early_horizon=2)
    with pytest.raises(ValueError, match="sum to one"):
        theory_alignment({"R1": 0.8, "R2": 0.8}, {"R1": 0.0, "R2": 1.0}, early_horizon=2)
