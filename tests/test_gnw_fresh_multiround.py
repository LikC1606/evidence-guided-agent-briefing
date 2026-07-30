from __future__ import annotations

import json
from pathlib import Path

from scripts.build_gnw_fresh_prior import EXPECTED_LITERATURE_PROBABILITY
from scripts.gnw_fresh_multiround import (
    FACTOR_ID,
    TASK_ID,
    _first_unused_reserve,
    _stratum,
    freeze_task_protocol,
    select_fresh_discordant_replicates,
)
from scripts.run_fixed_prior_campaign import fixed_startup_seed
from scripts.startup_belief import _predictive_draw


def test_first_unused_reserve_preserves_frozen_order() -> None:
    slot = {
        "case_id": "case-v2-001",
        "reserve_random_seeds": [11, 22, 33],
    }
    assert _first_unused_reserve(slot, used_seeds={11}) == (2, 22)
    assert _first_unused_reserve(slot, used_seeds={11, 22}) == (3, 33)


def test_fresh_discordant_replicates_are_deterministic_and_unused() -> None:
    used = {1, 2, 4, 5, 6, 8}
    first = select_fresh_discordant_replicates(
        framework="deepscientist", used_replicates=used
    )
    second = select_fresh_discordant_replicates(
        framework="deepscientist", used_replicates=used
    )
    assert first == second
    assert len(first) == 2
    assert not ({int(row["replicate_id"]) for row in first} & used)
    assert all(row["stratum"] == "literature_only_true" for row in first)
    for row in first:
        seed = fixed_startup_seed(TASK_ID, "deepscientist", int(row["replicate_id"]))
        draw, digest = _predictive_draw(task_id=TASK_ID, seed=seed, factor_id=FACTOR_ID)
        assert 0.5 <= draw < EXPECTED_LITERATURE_PROBABILITY
        assert row["common_random_number"] == draw
        assert row["draw_sha256"] == digest


def test_predictive_strata_cover_probability_intervals() -> None:
    assert _stratum(0.0) == "shared_true"
    assert _stratum(0.5) == "literature_only_true"
    assert _stratum(EXPECTED_LITERATURE_PROBABILITY - 1e-12) == "literature_only_true"
    assert _stratum(EXPECTED_LITERATURE_PROBABILITY) == "shared_false"


def test_freeze_task_protocol_selects_only_outcome_unseen_reserves(
    tmp_path: Path,
) -> None:
    source = {
        "contract_version": "egab.gnw_fresh_fixed_prior_protocol.v1",
        "status": "scientific_protocol_frozen_before_formal_target_generation",
        "protocol_id": "source",
        "generator": {},
        "task": {},
        "prior": {},
        "agent_protocol": {},
    }
    plan = {
        "contract_version": "egab.gnw_fresh_state_hidden_plan.v2",
        "case_slots": [
            {
                "case_id": "case-v2-001",
                "source_network": "yeast",
                "reserve_random_seeds": [11, 12, 13],
            },
            {
                "case_id": "case-v2-002",
                "source_network": "ecoli",
                "reserve_random_seeds": [21, 22, 23],
            },
            {
                "case_id": "case-v2-003",
                "source_network": "yeast",
                "reserve_random_seeds": [31, 32, 33],
            },
        ],
    }
    manifest = {
        "contract_version": "egab.gnw_fresh_hidden_build.v2",
        "metrics_computed": False,
        "model_calls": 0,
        "cases": [
            {"random_seed": 11},
            {"random_seed": 21},
            {"random_seed": 31},
        ],
    }
    paths = {}
    for name, payload in (
        ("source", source),
        ("plan", plan),
        ("manifest", manifest),
    ):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        paths[name] = path
    output = tmp_path / "frozen.json"
    frozen = freeze_task_protocol(
        source_protocol_path=paths["source"],
        hidden_plan_path=paths["plan"],
        hidden_manifest_path=paths["manifest"],
        output=output,
    )
    selected = frozen["fresh_multiround_selection"]["selected_cases"]
    assert [row["random_seed"] for row in selected] == [12, 22]
    assert [row["source_reserve_index"] for row in selected] == [2, 2]
    assert (
        frozen["fresh_multiround_selection"]["selection_inputs_exclude_target_outcomes"]
        is True
    )
    assert output.is_file()
