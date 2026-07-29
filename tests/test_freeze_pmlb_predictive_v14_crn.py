from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.freeze_pmlb_predictive_v14_crn import (
    CRN_CONTRACT,
    STRATUM_QUOTAS,
    freeze,
    select_crn_replicates,
)
from scripts.run_fixed_prior_campaign import fixed_startup_seed
from scripts.startup_belief import _predictive_draw


TASK_IDS = ["anon-discrete-c-v0", "anon-discrete-d-v0"]


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _suite(root: Path) -> None:
    _write(
        root / "SUITE_MANIFEST.json",
        {
            "contract_version": "egab.pmlb_predictive_v14_suite.v1",
            "status": "ready_for_native_headroom",
            "task_ids": TASK_IDS,
            "reference_prior_probability": 0.666666666667,
            "treatment_outcomes_seen": False,
            "treatment_arms_generated": False,
        },
    )
    for task_id in TASK_IDS:
        _write(
            root / task_id / "predictive_prior_preview.json",
            {
                "prior_readiness": "ready",
                "factors": [
                    {"factor_id": "P001", "probability_true": 0.666666666667}
                ],
            },
        )


def test_crn_selection_is_deterministic_and_fills_causal_strata() -> None:
    for task_id in TASK_IDS:
        first, scanned = select_crn_replicates(
            task_id=task_id, literature_probability=2 / 3
        )
        second, _ = select_crn_replicates(
            task_id=task_id, literature_probability=2 / 3
        )
        assert first == second
        assert len(first) == 6
        assert Counter(row["stratum"] for row in first) == STRATUM_QUOTAS
        assert scanned == max(int(row["replicate_id"]) for row in first)
        for row in first:
            seed = fixed_startup_seed(task_id, "autoresearch", int(row["replicate_id"]))
            draw, digest = _predictive_draw(
                task_id=task_id, seed=seed, factor_id="P001"
            )
            assert row["startup_seed"] == seed
            assert row["common_random_number"] == draw
            assert row["draw_sha256"] == digest


def test_freeze_records_draws_before_treatment_and_rejects_refreeze(
    tmp_path: Path,
) -> None:
    suite = tmp_path / "suite"
    _suite(suite)
    output = tmp_path / "PUBLIC_V14_CRN_PROTOCOL.json"

    manifest = freeze(suite_root=suite, output=output)

    assert manifest["contract_version"] == CRN_CONTRACT
    assert manifest["status"] == "frozen_before_treatment"
    assert manifest["task_ids"] == TASK_IDS
    assert manifest["literature_probability_true"] == pytest.approx(2 / 3)
    assert manifest["treatment_outcomes_seen"] is False
    assert manifest["treatment_arms_generated"] is False
    assert manifest["agent_mount_allowed"] is False
    assert len(manifest["rows"]) == 12
    for task_id in TASK_IDS:
        task_rows = [row for row in manifest["rows"] if row["task_id"] == task_id]
        assert Counter(row["stratum"] for row in task_rows) == STRATUM_QUOTAS
    with pytest.raises(FileExistsError):
        freeze(suite_root=suite, output=output)


def test_freeze_accepts_admitted_ordered_suite_with_conditioned_prior(
    tmp_path: Path,
) -> None:
    suite = tmp_path / "ordered"
    probability = 27 / 34
    _write(
        suite / "SUITE_MANIFEST.json",
        {
            "contract_version": "egab.pmlb_ordered_shape_candidate_suite.v1",
            "status": "ready_for_native_headroom",
            "task_ids": TASK_IDS,
            "treatment_outcomes_seen": False,
            "treatment_arms_generated": False,
        },
    )
    _write(
        suite / "NATIVE_HEADROOM_DECISION.json",
        {
            "status": "admitted",
            "treatment_generation_allowed": True,
            "treatment_outcomes_seen": False,
        },
    )
    _write(
        suite / "ORDERED_SOURCE_CONDITIONED_PRIOR_BUILD.json",
        {
            "status": "ready",
            "conditioned_probability_true": probability,
            "treatment_outcomes_seen": False,
            "treatment_arms_generated": False,
        },
    )
    for task_id in TASK_IDS:
        _write(
            suite / task_id / "predictive_prior_preview.json",
            {
                "prior_readiness": "ready",
                "factors": [{"factor_id": "P001", "probability_true": probability}],
            },
        )

    manifest = freeze(
        suite_root=suite, output=suite / "PUBLIC_V14_CRN_PROTOCOL.json"
    )

    assert manifest["literature_probability_true"] == pytest.approx(probability)
    assert len(manifest["source_conditioned_prior_build_sha256"]) == 64
