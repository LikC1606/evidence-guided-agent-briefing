from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from scripts.analyze_pmlb_ordered_shape_v14_confirmatory import weighted_effects
from scripts.run_pmlb_ordered_shape_v14_confirmatory import (
    ARMS,
    CONTRACT_NAME,
    _cell,
    prepare,
    stratum_probabilities,
)
from scripts.run_pmlb_ordered_shape_v14_pilot import _load
from scripts.reference_class_predictive_prior import predictive_factor_text_sha256
from scripts.task_prior_contracts import atomic_write_json


TASK_IDS = ["anon-vector-e-v0", "anon-vector-f-v0"]
PROBABILITY = 27 / 34


def _write(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, payload)


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    suite = tmp_path / "suite"
    arms = tmp_path / "arms"
    pilot = tmp_path / "PUBLIC_PILOT_ANALYSIS.json"
    rows: list[dict[str, object]] = []
    strata = ["shared_true"] * 3 + ["literature_only_true"] * 2 + ["shared_false"]
    from scripts.run_fixed_prior_campaign import fixed_startup_seed
    from scripts.startup_belief import _predictive_draw

    # Use real deterministic draws and classify them so state-card validation stays exact.
    for task_id in TASK_IDS:
        selected: dict[str, list[tuple[int, int, float, str]]] = {
            "shared_true": [],
            "literature_only_true": [],
            "shared_false": [],
        }
        replicate_id = 0
        quotas = {"shared_true": 3, "literature_only_true": 2, "shared_false": 1}
        while any(len(selected[name]) < quotas[name] for name in quotas):
            replicate_id += 1
            seed = fixed_startup_seed(task_id, "autoresearch", replicate_id)
            draw, digest = _predictive_draw(task_id=task_id, seed=seed, factor_id="P001")
            stratum = (
                "shared_true"
                if draw < 0.5
                else "literature_only_true"
                if draw < PROBABILITY
                else "shared_false"
            )
            if len(selected[stratum]) < quotas[stratum]:
                selected[stratum].append((replicate_id, seed, draw, digest))
        rank = Counter()
        for stratum in strata:
            replicate_id, seed, draw, digest = selected[stratum][rank[stratum]]
            rank[stratum] += 1
            rows.append(
                {
                    "task_id": task_id,
                    "replicate_id": replicate_id,
                    "startup_seed": seed,
                    "common_random_number": draw,
                    "draw_sha256": digest,
                    "stratum": stratum,
                    "stratum_rank": rank[stratum],
                }
            )
    _write(
        suite / "PUBLIC_V14_CRN_PROTOCOL.json",
        {
            "status": "frozen_before_treatment",
            "treatment_outcomes_seen": False,
            "task_ids": TASK_IDS,
            "literature_probability_true": PROBABILITY,
            "stratum_quotas_per_task": {
                "shared_true": 3,
                "literature_only_true": 2,
                "shared_false": 1,
            },
            "rows": rows,
        },
    )
    _write(
        arms / "ARM_BUILD_MANIFEST.json",
        {"status": "ready_for_paired_pilot", "task_ids": TASK_IDS},
    )
    for task_id in TASK_IDS:
        _write(
            suite / task_id / "build_manifest.json",
            {
                "baseline_metric": {"public": 0.5},
                "evaluator_sha256": "a" * 64,
            },
        )
        _write(
            suite / task_id / "agent_seed" / "task_contract.json",
            {"round_budget": 3},
        )
        (suite / task_id / "agent_seed" / "method.py").write_text("VALUE = 1\n")
        for arm, probability in (("UNIFORM_PRIOR", 0.5), ("LITERATURE_PRIOR", PROBABILITY)):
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
                    "method": "neutral_control" if arm == "UNIFORM_PRIOR" else "beta_equal_tail",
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
                    "probability_mode": "uniform" if arm == "UNIFORM_PRIOR" else "literature",
                    "factor_count": 1,
                    "factor_text_sha256": predictive_factor_text_sha256([factor]),
                    "factors": [factor],
                },
            )
    _write(
        pilot,
        {
            "tier": "auxiliary_development_mechanism_pilot",
            "hidden_metrics_used": False,
        },
    )
    return suite, arms, pilot


def test_prepare_freezes_all_pairs_and_natural_stratum_weights(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite, arms, pilot = _fixture(tmp_path)
    fake_codex = tmp_path / "codex.exe"
    fake_codex.write_bytes(b"codex")
    config_home = tmp_path / "codex-home"
    config_home.mkdir()
    (config_home / "config.toml").write_text('model = "gpt-5.6-terra"\n')
    monkeypatch.setattr(
        "scripts.run_pmlb_ordered_shape_v14_confirmatory.shutil.which",
        lambda _: str(fake_codex),
    )
    monkeypatch.setattr(
        "scripts.run_pmlb_ordered_shape_v14_confirmatory.EXECUTION_CODEX_HOME",
        config_home,
    )
    output = tmp_path / "confirmatory"

    contract = prepare(
        suite_root=suite,
        arm_root=arms,
        excluded_pilot_analysis=pilot,
        output_root=output,
    )

    assert _load(output / CONTRACT_NAME) == contract
    assert len(contract["rows"]) == 24
    assert contract["cell_count"] == 24
    assert contract["development_pilot_reused_as_confirmatory"] is False
    assert contract["confirmatory_outcomes_seen"] is False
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
    assert sum(next(iter(pair))["pair_estimator_weight"] for pair in pair_rows.values()) == pytest.approx(1.0)
    assert all(_cell(row, contract).counted for row in contract["rows"])
    assert contract["execution_phase"] == "development"
    assert contract["remote_evaluator_phase"] == "smoke"
    assert all(_cell(row, contract).phase == "development" for row in contract["rows"])


def test_stratified_weighted_effect_uses_natural_not_quota_distribution() -> None:
    probabilities = stratum_probabilities(PROBABILITY)
    contract = {
        "task_ids": TASK_IDS,
        "estimator": {"stratum_probabilities": probabilities},
    }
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

    task_effects, overall = weighted_effects(
        pairs, contract, metric="candidate_auc_delta"
    )

    expected = 0.5 * 1.0 + (PROBABILITY - 0.5) * 2.0 + (1 - PROBABILITY) * 3.0
    assert overall == pytest.approx(expected)
    assert all(row["weighted_delta"] == pytest.approx(expected) for row in task_effects)
