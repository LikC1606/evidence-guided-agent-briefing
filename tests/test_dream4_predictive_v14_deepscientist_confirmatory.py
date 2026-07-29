from __future__ import annotations

from collections import Counter

from scripts.run_dream4_predictive_v14_deepscientist_confirmatory import (
    FRAMEWORK,
    STRATUM_QUOTAS,
    _cell,
    select_crn_replicates,
)
from scripts.run_fixed_prior_campaign import fixed_startup_seed


def test_deepscientist_crn_is_deterministic_and_fills_frozen_quotas() -> None:
    first = select_crn_replicates(
        task_id="anon-directed-c-v0", literature_probability=12 / 13
    )
    second = select_crn_replicates(
        task_id="anon-directed-c-v0", literature_probability=12 / 13
    )

    assert first == second
    assert len(first) == sum(STRATUM_QUOTAS.values())
    assert Counter(str(row["stratum"]) for row in first) == Counter(STRATUM_QUOTAS)
    assert all(row["framework"] == FRAMEWORK for row in first)
    assert all(
        row["startup_seed"]
        == fixed_startup_seed(
            "anon-directed-c-v0", FRAMEWORK, int(row["replicate_id"])
        )
        for row in first
    )


def test_deepscientist_cell_identity_and_public_metric_contract() -> None:
    row = {
        "task_id": "anon-directed-c-v0",
        "arm": "LITERATURE_PRIOR",
        "replicate_id": 7,
    }
    contract = {
        "protocol_id": "protocol",
        "baseline_remote_public_auprc": {"anon-directed-c-v0": 0.2},
        "evaluator_sha256": {"anon-directed-c-v0": "a" * 64},
    }

    cell = _cell(row, contract)

    assert cell.framework == "deepscientist"
    assert cell.phase == "development"
    assert cell.metric_key == "auprc"
    assert cell.baseline_metric == 0.2
    assert "|deepscientist|" in cell.cell_id
