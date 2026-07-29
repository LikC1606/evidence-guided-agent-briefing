from __future__ import annotations

from scripts.run_pmlb_mixed_prospective_campaign import analyze, exact_one_sided_sign_flip


def test_exact_sign_flip_uses_source_family_as_the_unit() -> None:
    assert exact_one_sided_sign_flip([0.1, 0.2]) == 0.25
    assert exact_one_sided_sign_flip([-0.1, -0.2]) == 1.0


def test_exact_sign_flip_preserves_zero_deltas() -> None:
    assert exact_one_sided_sign_flip([0.0, 0.1]) == 0.5


def test_analysis_records_invalid_cells_without_loading_missing_outputs(tmp_path) -> None:
    campaign = {
        "cell_count": 1,
        "source_family_count": 1,
        "success_gate": {
            "minimum_source_family_macro_delta": 0.01,
            "maximum_one_sided_p_value": 0.05,
            "minimum_positive_source_family_count": 1,
        },
    }
    ledger = {
        "contract_version": "egab.pmlb_mixed_prospective_ledger.v1",
        "status": "terminal",
        "cell_count": 1,
        "cells": [
            {
                "cell_id": "failed-cell",
                "task_id": "task-1",
                "source_family": "family-1",
                "arm": "LITERATURE_PRIOR",
                "replicate_id": 1,
                "status": {
                    "status": "failed",
                    "failure_stage": "agent",
                    "error": "process failed",
                },
                "validation": None,
            }
        ],
    }

    report = analyze(campaign=campaign, run_root=tmp_path, ledger=ledger)

    assert report["status"] == "invalid_incomplete_cells"
    assert report["decision"] == "invalid"
    assert report["valid_cell_count"] == 0
    assert report["source_family_macro_delta"] is None
    assert report["cells"][0]["failure_stage"] == "agent"
