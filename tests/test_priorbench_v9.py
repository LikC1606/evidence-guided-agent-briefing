from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts.analyze_priorbench_v9_replication import analyze
from scripts.freeze_priorbench_v9_replication import (
    CAMPAIGN_CONTRACT,
    build_cell_blueprint,
)
from scripts.prepare_priorbench_v8_agent_pilot import TASK_IDS as V8_TASK_IDS
from scripts.prepare_priorbench_v9_replication import GENERATORS, TASK_IDS, task_specs
from scripts.run_priorbench_v9_replication import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


def _write_artifacts(
    root: Path,
    cell_id: str,
    *,
    statement: str,
    mechanism: str,
    reference: str,
    prior_decision: str,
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
    atomic_write_json(
        path / "evidence_use_trace.json",
        {"prior_decision": prior_decision},
    )


def test_v9_tasks_are_fresh_balanced_and_outcome_blind() -> None:
    specs = task_specs()

    assert tuple(row["task_id"] for row in specs) == TASK_IDS
    assert tuple(row["generator_family"] for row in specs) == GENERATORS
    assert set(TASK_IDS).isdisjoint(V8_TASK_IDS)
    assert len({row["selection_key"] for row in specs}) == 4
    assert all("latent_property_state" not in row for row in specs)
    assert all("target_outcome" not in row for row in specs)


def test_v9_blueprint_balances_two_replicates_per_task_arm() -> None:
    cells = build_cell_blueprint(list(TASK_IDS))

    assert len(cells) == 16
    assert [row["execution_order"] for row in cells] == list(range(1, 17))
    keys = {
        (row["task_id"], row["arm"], row["replicate_id"]) for row in cells
    }
    assert len(keys) == 16
    assert {row["replicate_id"] for row in cells} == {1, 2}


def test_v9_analysis_applies_task_replicate_and_mechanism_gates(
    tmp_path: Path,
) -> None:
    cells = []
    ledger_cells = []
    for task_id in TASK_IDS:
        for replicate_id in (1, 2):
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
                cell_id = f"pb9-{task_id}-{replicate_id}-{arm}"
                metric = 0.60 if arm == "UNIFORM_PRIOR" else 0.70
                cells.append(
                    {
                        "cell_id": cell_id,
                        "task_id": task_id,
                        "arm": arm,
                        "replicate_id": replicate_id,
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
                    _write_artifacts(
                        tmp_path,
                        cell_id,
                        statement="Use pairwise conditional effects.",
                        mechanism="Sparse pairwise product terms.",
                        reference="incumbent",
                        prior_decision="used",
                    )
                else:
                    _write_artifacts(
                        tmp_path,
                        cell_id,
                        statement="Retain the incumbent.",
                        mechanism="No change is justified.",
                        reference="retain_incumbent",
                        prior_decision="rejected",
                    )
    campaign = {
        "contract_version": CAMPAIGN_CONTRACT,
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "arms": ["UNIFORM_PRIOR", "LITERATURE_PRIOR"],
        "pilot_gate": {
            "minimum_positive_task_count": 3,
            "minimum_positive_replicate_pair_count": 6,
            "minimum_semantic_family_separations": 4,
            "minimum_literature_prior_used_count": 6,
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
    assert report["literature_minus_uniform_task_mean"] == pytest.approx(0.1)
    assert report["positive_task_count"] == 4
    assert report["positive_replicate_pair_count"] == 8
    assert report["semantic_family_separation_count"] == 8
    assert report["literature_prior_used_count"] == 8
