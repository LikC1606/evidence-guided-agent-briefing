from __future__ import annotations

from scripts.build_budget_matched_pmlb_reference import is_eligible, source_group


def _metadata(**overrides: str) -> dict[str, str]:
    row = {
        "task": "classification",
        "n_classes": "2.0",
        "n_instances": "1600",
        "n_features": "20",
        "n_continuous_features": "0",
        "imbalance": "0.0",
    }
    row.update(overrides)
    return row


def test_reference_eligibility_is_public_metadata_only() -> None:
    assert is_eligible(_metadata()) is True
    assert is_eligible(_metadata(n_instances="499")) is False
    assert is_eligible(_metadata(n_features="21")) is False
    assert is_eligible(_metadata(n_continuous_features="1")) is False
    assert is_eligible(_metadata(imbalance="0.21")) is False
    assert is_eligible(_metadata(n_classes="3.0")) is False


def test_related_benchmark_cases_share_independence_group() -> None:
    assert source_group("GAMETES_one") == source_group("GAMETES_two")
    assert source_group("monk1") == source_group("monk3")
    assert source_group("parity5+5") != source_group("threeOf9")
