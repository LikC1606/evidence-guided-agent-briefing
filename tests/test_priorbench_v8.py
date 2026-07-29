from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.analyze_priorbench_v8_agent_campaign import analyze
from scripts.freeze_priorbench_v8_agent_campaign import (
    CAMPAIGN_CONTRACT,
    MAIN_ARMS as CAMPAIGN_ARMS,
)
from scripts.generate_predictive_prior_arms import PREDICTIVE_ISOLATED_ARM_CONTRACT
from scripts.prepare_priorbench_v8_agent_pilot import (
    GENERATORS,
    MAIN_ARMS as GENERATED_ARMS,
    TASK_IDS,
    _build_frames,
    task_specs,
)
from scripts.run_priorbench_v8_agent_campaign import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


def _write_hypothesis(
    root: Path, cell_id: str, *, statement: str, mechanism: str, reference: str
) -> None:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    path = root / "cells" / f"cell-{digest}" / "rounds" / "round_001"
    path.mkdir(parents=True)
    atomic_write_json(
        path / "scientific_hypothesis.json",
        {
            "statement": statement,
            "mechanism": mechanism,
            "reference_kind": reference,
        },
    )


def test_v8_specs_are_balanced_fresh_and_outcome_blind() -> None:
    specs = task_specs()

    assert tuple(row["task_id"] for row in specs) == TASK_IDS
    assert tuple(row["generator_family"] for row in specs) == GENERATORS
    assert len({row["selection_key"] for row in specs}) == 4
    assert all("latent_property_state" not in row for row in specs)
    assert all("target_outcome" not in row for row in specs)


def test_v8_generation_does_not_assign_a_latent_property_state() -> None:
    for spec in task_specs():
        train, public, hidden, identity = _build_frames(spec)
        assert identity["latent_property_state_assigned"] is False
        assert set(train["target"]) == {0, 1}
        assert set(public["target"]) == {0, 1}
        assert set(hidden["target"]) == {0, 1}


def test_v8_primary_arm_contract_is_probability_isolated() -> None:
    assert "EVIDENCE_ONLY" in GENERATED_ARMS
    assert PREDICTIVE_ISOLATED_ARM_CONTRACT == "egab.predictive_base_prior_arm.v1"
    assert CAMPAIGN_ARMS == ("UNIFORM_PRIOR", "LITERATURE_PRIOR")


def test_v8_analysis_applies_prespecified_agent_gate(tmp_path: Path) -> None:
    cells = []
    ledger_cells = []
    for task_index in range(21, 25):
        task_id = f"priorbench-posterior-rule-{task_index:02d}-v1"
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
            cell_id = f"pb8-{task_index}-{arm}"
            metric = 0.60 if arm == "UNIFORM_PRIOR" else 0.70
            cells.append(
                {
                    "cell_id": cell_id,
                    "task_id": task_id,
                    "arm": arm,
                    "replicate_id": 1,
                    "baseline_metric": 0.5,
                }
            )
            ledger_cells.append(
                {
                    "cell_id": cell_id,
                    "validation": {"status": "valid", "metric_value": metric},
                }
            )
            if arm == "LITERATURE_PRIOR":
                _write_hypothesis(
                    tmp_path,
                    cell_id,
                    statement="Use pairwise conditional effects.",
                    mechanism="Sparse pairwise product terms.",
                    reference="incumbent",
                )
            else:
                _write_hypothesis(
                    tmp_path,
                    cell_id,
                    statement="Retain the incumbent.",
                    mechanism="No change is justified.",
                    reference="retain_incumbent",
                )
    campaign = {
        "contract_version": CAMPAIGN_CONTRACT,
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "arms": ["UNIFORM_PRIOR", "LITERATURE_PRIOR"],
        "pilot_gate": {
            "minimum_positive_task_count": 3,
            "minimum_pair_wins": 3,
            "minimum_semantic_family_separations": 2,
        },
        "cells": cells,
    }
    ledger = {
        "contract_version": LEDGER_CONTRACT,
        "status": "terminal",
        "cells": ledger_cells,
    }
    campaign_path = tmp_path / "campaign.json"
    ledger_path = tmp_path / "ledger.json"
    atomic_write_json(campaign_path, campaign)
    atomic_write_json(ledger_path, ledger)

    report = analyze(
        campaign_path=campaign_path,
        ledger_path=ledger_path,
        output=tmp_path,
    )

    assert report["decision"] == "pass"
    assert report["literature_minus_uniform_mean"] == pytest.approx(0.1)
    assert report["positive_task_count"] == 4
    assert report["pair_win_count"] == 4
    assert report["semantic_family_separation_count"] == 4
    assert json.loads((tmp_path / "PRIORBENCH_V8_ANALYSIS.json").read_text())["decision"] == "pass"
