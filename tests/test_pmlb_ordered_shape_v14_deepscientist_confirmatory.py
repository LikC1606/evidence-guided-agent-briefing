from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from scripts.analyze_pmlb_ordered_shape_v14_deepscientist_confirmatory import (
    same_state_conditional_effects,
    weighted_effects,
)
from scripts.reference_class_predictive_prior import predictive_factor_text_sha256
from scripts.run_fixed_prior_campaign import fixed_startup_seed
from scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory import (
    ARMS,
    CONTRACT_NAME,
    _cell,
    prepare,
)
from scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory_v2 import (
    CONTRACT_NAME as V2_CONTRACT_NAME,
    prepare as prepare_v2,
)
from scripts.startup_belief import _predictive_draw
from scripts.task_prior_contracts import atomic_write_json


TASK_IDS = ["anon-vector-e-v0", "anon-vector-f-v0"]
PROBABILITY = 27 / 34
QUOTAS = {"shared_true": 3, "literature_only_true": 2, "shared_false": 1}


def _write(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, payload)


def _crn_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for task_id in TASK_IDS:
        selected: dict[str, list[tuple[int, int, float, str]]] = {
            name: [] for name in QUOTAS
        }
        replicate_id = 0
        while any(len(selected[name]) < QUOTAS[name] for name in QUOTAS):
            replicate_id += 1
            seed = fixed_startup_seed(task_id, "deepscientist", replicate_id)
            draw, digest = _predictive_draw(
                task_id=task_id, seed=seed, factor_id="P001"
            )
            stratum = (
                "shared_true"
                if draw < 0.5
                else "literature_only_true"
                if draw < PROBABILITY
                else "shared_false"
            )
            if len(selected[stratum]) < QUOTAS[stratum]:
                selected[stratum].append((replicate_id, seed, draw, digest))
        for stratum in QUOTAS:
            for rank, (replicate_id, seed, draw, digest) in enumerate(
                selected[stratum], start=1
            ):
                rows.append(
                    {
                        "task_id": task_id,
                        "framework": "deepscientist",
                        "replicate_id": replicate_id,
                        "startup_seed": seed,
                        "factor_id": "P001",
                        "common_random_number": draw,
                        "draw_sha256": digest,
                        "stratum": stratum,
                        "stratum_rank": rank,
                    }
                )
    return rows


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    suite = tmp_path / "suite"
    arms = tmp_path / "arms"
    crn = tmp_path / "DEEPSCIENTIST_V14_CRN_PROTOCOL.json"
    pilot = tmp_path / "PUBLIC_DEEPSCIENTIST_PILOT_ANALYSIS.json"
    _write(
        suite / "SUITE_MANIFEST.json",
        {"status": "ready_for_native_headroom", "task_ids": TASK_IDS},
    )
    _write(
        suite / "ORDERED_SOURCE_CONDITIONED_PRIOR_BUILD.json",
        {"status": "ready", "conditioned_probability_true": PROBABILITY},
    )
    _write(
        arms / "ARM_BUILD_MANIFEST.json",
        {"status": "ready_for_paired_pilot", "task_ids": TASK_IDS},
    )
    _write(
        crn,
        {
            "status": "frozen_before_deepscientist_treatment",
            "framework": "deepscientist",
            "task_ids": TASK_IDS,
            "literature_probability_true": PROBABILITY,
            "stratum_quotas_per_task": QUOTAS,
            "deepscientist_outcomes_seen": False,
            "deepscientist_arms_executed": False,
            "rows": _crn_rows(),
        },
    )
    _write(
        pilot,
        {
            "status": "framework_transfer_gate_passed",
            "framework_transfer_gate_passed": True,
            "hidden_metrics_used": False,
            "cell_count": 4,
        },
    )
    for task_id in TASK_IDS:
        _write(
            suite / task_id / "build_manifest.json",
            {"baseline_metric": {"public": 0.5}, "evaluator_sha256": "a" * 64},
        )
        _write(
            suite / task_id / "agent_seed" / "task_contract.json",
            {"round_budget": 3},
        )
        (suite / task_id / "agent_seed" / "method.py").write_text("VALUE = 1\n")
        for arm, probability in (
            ("UNIFORM_PRIOR", 0.5),
            ("LITERATURE_PRIOR", PROBABILITY),
        ):
            factor = {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Does order matter?",
                "state_true": "Treat coordinates as ordered.",
                "state_false": "Treat coordinates as unordered.",
                "observable_if_true": "Ordered features improve AUC.",
                "observable_if_false": "Ordered features do not improve AUC.",
                "scope_conditions": ["Fixed-length numeric sequence."],
                "reference_count": 5,
                "probability_true": probability,
                "probability_false": 1 - probability,
                "credible_interval": {
                    "level": 0.9,
                    "lower": 0.0,
                    "upper": 1.0,
                    "method": (
                        "neutral_control"
                        if arm == "UNIFORM_PRIOR"
                        else "beta_equal_tail"
                    ),
                },
                "source_refs": [
                    {
                        "source_id": f"S{index:03d}",
                        "evidence_id": f"E{index:03d}",
                        "locator": {"line": index},
                    }
                    for index in range(1, 6)
                ],
            }
            _write(
                arms / task_id / arm / "task_start_prior.json",
                {
                    "contract_version": "egab.predictive_prior_card.v1",
                    "task_id": task_id,
                    "prior_timing": "task_start_frozen",
                    "proposal_space": "open",
                    "factor_semantics": "reference_class_predictive_state",
                    "probability_mode": (
                        "uniform" if arm == "UNIFORM_PRIOR" else "literature"
                    ),
                    "factor_count": 1,
                    "factor_text_sha256": predictive_factor_text_sha256([factor]),
                    "factors": [factor],
                },
            )
    return suite, arms, crn, pilot


def test_prepare_freezes_fresh_full_deepscientist_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite, arms, crn, pilot = _fixture(tmp_path)
    fake_codex = tmp_path / "codex.exe"
    fake_codex.write_bytes(b"codex")
    config_home = tmp_path / "codex-home"
    config_home.mkdir()
    (config_home / "config.toml").write_text('model = "gpt-5.6-terra"\n')
    monkeypatch.setattr(
        "scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory.shutil.which",
        lambda _: str(fake_codex),
    )
    monkeypatch.setattr(
        "scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory.EXECUTION_CODEX_HOME",
        config_home,
    )
    output = tmp_path / "full"

    contract = prepare(
        suite_root=suite,
        arm_root=arms,
        frozen_crn_protocol=crn,
        excluded_pilot_analysis=pilot,
        output_root=output,
    )

    assert (output / CONTRACT_NAME).is_file()
    assert len(contract["rows"]) == 24
    assert contract["paired_block_count"] == 12
    assert contract["pilot_outputs_reused_as_confirmatory"] is False
    assert all(row["fresh_execution_required"] for row in contract["rows"])
    assert all(_cell(row, contract).counted for row in contract["rows"])
    assert all(_cell(row, contract).framework == "deepscientist" for row in contract["rows"])
    counts = Counter((row["task_id"], row["stratum"]) for row in contract["rows"])
    for task_id in TASK_IDS:
        assert counts[(task_id, "shared_true")] == 6
        assert counts[(task_id, "literature_only_true")] == 4
        assert counts[(task_id, "shared_false")] == 2
    pair_rows: dict[str, list[dict[str, object]]] = {}
    for row in contract["rows"]:
        pair_rows.setdefault(str(row["pair_id"]), []).append(row)
    assert len(pair_rows) == 12
    assert all({row["arm"] for row in pair} == set(ARMS) for pair in pair_rows.values())
    assert sum(pair[0]["pair_estimator_weight"] for pair in pair_rows.values()) == pytest.approx(1.0)


def test_weighted_and_same_state_estimators_use_natural_probabilities() -> None:
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": PROBABILITY - 0.5,
        "shared_false": 1 - PROBABILITY,
    }
    contract = {"task_ids": TASK_IDS, "estimator": {"stratum_probabilities": probabilities}}
    pairs: list[dict[str, object]] = []
    for task_id in TASK_IDS:
        for stratum, count, delta in (
            ("shared_true", 3, 1.0),
            ("literature_only_true", 2, 2.0),
            ("shared_false", 1, 3.0),
        ):
            pairs.extend(
                {"task_id": task_id, "stratum": stratum, "candidate_auc_delta": delta}
                for _ in range(count)
            )

    _, marginal = weighted_effects(pairs, contract, metric="candidate_auc_delta")
    _, same_state = same_state_conditional_effects(
        pairs, contract, metric="candidate_auc_delta"
    )

    expected_marginal = 0.5 * 1.0 + (PROBABILITY - 0.5) * 2.0 + (1 - PROBABILITY) * 3.0
    expected_same = (0.5 * 1.0 + (1 - PROBABILITY) * 3.0) / (
        0.5 + 1 - PROBABILITY
    )
    assert marginal == pytest.approx(expected_marginal)
    assert same_state == pytest.approx(expected_same)


def test_v2_prepare_excludes_invalidated_v1_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite, arms, crn, pilot = _fixture(tmp_path)
    incident = tmp_path / "INVALIDATED_RUN.json"
    _write(
        incident,
        {
            "status": "invalidated_before_analysis",
            "all_v1_outcomes_excluded": True,
            "next_action": "freeze_and_execute_fresh_v2_full_block",
        },
    )
    fake_codex = tmp_path / "codex.exe"
    fake_codex.write_bytes(b"codex")
    config_home = tmp_path / "codex-home"
    config_home.mkdir()
    (config_home / "config.toml").write_text('model = "gpt-5.6-terra"\n')
    monkeypatch.setattr(
        "scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory_v2.shutil.which",
        lambda _: str(fake_codex),
    )
    monkeypatch.setattr(
        "scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory_v2.EXECUTION_CODEX_HOME",
        config_home,
    )
    output = tmp_path / "full-v2"

    contract = prepare_v2(
        suite_root=suite,
        arm_root=arms,
        frozen_crn_protocol=crn,
        excluded_pilot_analysis=pilot,
        invalidated_v1_incident=incident,
        output_root=output,
    )

    assert (output / V2_CONTRACT_NAME).is_file()
    assert contract["v1_outputs_reused_as_v2"] is False
    assert len(contract["rows"]) == 24
    assert len(contract["fixed_prior_agent_round_sha256"]) == 64
