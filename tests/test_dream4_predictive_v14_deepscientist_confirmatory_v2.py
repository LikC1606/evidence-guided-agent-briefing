from __future__ import annotations

from collections import Counter

from scripts.run_dream4_predictive_v14_deepscientist_confirmatory_v2 import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    FRAMEWORK,
    ROUTE_AUDITOR_PATH,
    STRATUM_QUOTAS,
    select_crn_replicates,
)


def test_v2_protocol_identity_and_route_auditor_are_distinct() -> None:
    assert CONTRACT_NAME == "DEEPSCIENTIST_CONFIRMATORY_V2_CONTRACT.json"
    assert CONTRACT_VERSION.endswith(".v2")
    assert ROUTE_AUDITOR_PATH.name == (
        "analyze_dream4_predictive_v14_deepscientist_supplementary.py"
    )


def test_v2_keeps_the_frozen_outcome_independent_crn_design() -> None:
    rows = select_crn_replicates(
        task_id="anon-directed-c-v0", literature_probability=12 / 13
    )

    assert len(rows) == sum(STRATUM_QUOTAS.values())
    assert Counter(str(row["stratum"]) for row in rows) == Counter(STRATUM_QUOTAS)
    assert all(row["framework"] == FRAMEWORK for row in rows)
