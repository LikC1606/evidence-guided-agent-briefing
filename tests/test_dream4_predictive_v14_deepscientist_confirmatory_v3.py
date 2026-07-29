from __future__ import annotations

from collections import Counter

from scripts.run_dream4_predictive_v14_deepscientist_confirmatory_v3 import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    FRAMEWORK,
    FROZEN_IMPLEMENTATION_SKILL_SHA256,
    ROUTE_AUDITOR_PATH,
    STRATUM_QUOTAS,
    select_crn_replicates,
)


def test_v3_protocol_freezes_custom_implementation_skill() -> None:
    assert CONTRACT_NAME == "DEEPSCIENTIST_CONFIRMATORY_V3_CONTRACT.json"
    assert CONTRACT_VERSION.endswith(".v3")
    assert len(FROZEN_IMPLEMENTATION_SKILL_SHA256) == 64
    assert ROUTE_AUDITOR_PATH.name == (
        "analyze_dream4_predictive_v14_deepscientist_supplementary.py"
    )


def test_v3_keeps_the_frozen_outcome_independent_crn_design() -> None:
    rows = select_crn_replicates(
        task_id="anon-directed-c-v0", literature_probability=12 / 13
    )

    assert len(rows) == sum(STRATUM_QUOTAS.values())
    assert Counter(str(row["stratum"]) for row in rows) == Counter(STRATUM_QUOTAS)
    assert all(row["framework"] == FRAMEWORK for row in rows)
