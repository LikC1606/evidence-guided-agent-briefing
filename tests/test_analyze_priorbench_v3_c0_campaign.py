from __future__ import annotations

from scripts.analyze_priorbench_v3_c0_campaign import PLAN_CONTRACT


def test_priorbench_c0_analysis_contract_is_versioned() -> None:
    assert PLAN_CONTRACT == "egab.priorbench_v3_c0_analysis_plan.v1"
