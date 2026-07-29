from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.analyze_priorbench_v6_campaign import analyze
from scripts.freeze_priorbench_v6_campaign import CAMPAIGN_CONTRACT
from scripts.prepare_priorbench_v6_conflict_pilot import _candidate
from scripts.run_priorbench_v6_campaign import LEDGER_CONTRACT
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


def test_v6_candidate_namespace_does_not_consume_reserved_v5_tasks() -> None:
    candidate = _candidate(5, 11 / 15)
    assert candidate["task_id"] == "priorbench-posterior-rule-05-v1"
    assert candidate["task_id"] not in {
        "priorbench-posterior-rule-03-v1",
        "priorbench-posterior-rule-04-v1",
    }


def test_v6_analysis_requires_metric_and_semantic_separation(tmp_path: Path) -> None:
    cells = []
    ledger_cells = []
    for task_index in range(5, 9):
        task_id = f"priorbench-posterior-rule-{task_index:02d}-v1"
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
            cell_id = f"pb6-{task_index}-{arm}"
            baseline = 0.5
            metric = 0.6 if arm == "UNIFORM_PRIOR" else 0.7
            cells.append(
                {
                    "cell_id": cell_id,
                    "task_id": task_id,
                    "arm": arm,
                    "replicate_id": 1,
                    "baseline_metric": baseline,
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
    assert {
        row["literature_mechanism_family"] for row in report["task_pairs"]
    } == {"joint_expansion"}
    assert {row["uniform_mechanism_family"] for row in report["task_pairs"]} == {
        "retain_incumbent"
    }
    assert json.loads((tmp_path / "PRIORBENCH_V6_ANALYSIS.json").read_text())[
        "decision"
    ] == "pass"
