from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path

import pytest

from scripts.analyze_dream4_predictive_v14_confirmatory import (
    _candidate_metric_for_analysis,
    _nonlinear_hypothesis,
    weighted_effects,
)
from scripts.run_dream4_predictive_v14_confirmatory import (
    ARMS,
    CONTRACT_NAME,
    REMOTE_EXPERIMENT_ROOT,
    _cell,
    prepare,
    stratum_probabilities,
    verify_remote_baseline,
)
from scripts.reference_class_predictive_prior import predictive_factor_text_sha256
from scripts.task_prior_contracts import atomic_write_json


DEV_TASK = "anon-directed-dev-v0"
TASK_IDS = ["anon-directed-a-v0", "anon-directed-b-v0"]
PROBABILITY = 12 / 13


def _write(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, payload)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    suite = tmp_path / "suite"
    arms = tmp_path / "arms"
    pilot = tmp_path / "PILOT_ANALYSIS.json"
    rows: list[dict[str, object]] = []
    strata = ["shared_true"] * 3 + ["literature_only_true"] * 2 + ["shared_false"]
    from scripts.run_fixed_prior_campaign import fixed_startup_seed
    from scripts.startup_belief import _predictive_draw

    for task_id in [DEV_TASK, *TASK_IDS]:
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
        suite / "SUITE_MANIFEST.json",
        {
            "status": "ready_for_crn_freeze",
            "treatment_outcomes_seen": False,
            "development_task_id": DEV_TASK,
            "confirmatory_task_ids": TASK_IDS,
            "reserved_source_networks": [4, 5],
        },
    )
    _write(
        suite / "PUBLIC_V14_CRN_PROTOCOL.json",
        {
            "status": "frozen_before_treatment",
            "treatment_outcomes_seen": False,
            "development_task_id": DEV_TASK,
            "confirmatory_task_ids": TASK_IDS,
            "task_ids": [DEV_TASK, *TASK_IDS],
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
        {
            "status": "ready_for_discordant_pilot",
            "development_task_id": DEV_TASK,
            "confirmatory_task_ids": TASK_IDS,
            "task_ids": [DEV_TASK, *TASK_IDS],
        },
    )
    for task_id in TASK_IDS:
        seed = suite / task_id / "agent_seed"
        seed.mkdir(parents=True)
        (seed / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
        method_hash = _sha256(seed / "method.py")
        _write(seed / "task_contract.json", {"round_budget": 3})
        _write(
            suite / task_id / "build_manifest.json",
            {
                "selection_status": "frozen_before_v14_treatment",
                "treatment_outcomes_seen": False,
                "baseline_metric": {"public": 0.5},
                "evaluator_sha256": "a" * 64,
                "agent_seed_sha256": {"method.py": method_hash},
            },
        )
        deployment_path = suite / f"DEPLOYMENT_{task_id}.json"
        _write(
            deployment_path,
            {
                "status": "ok",
                "task_id": task_id,
                "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
                "owner_read_only": True,
            },
        )
        _write(
            suite / f"REMOTE_BASELINE_{task_id}.json",
            {
                "status": "verified_before_confirmatory_treatment",
                "task_id": task_id,
                "split": "public",
                "remote_public_auprc": 0.51,
                "evaluator_sha256": "a" * 64,
                "starter_method_sha256": method_hash,
                "source_deployment_sha256": _sha256(deployment_path),
                "treatment_outcomes_seen": False,
                "hidden_metrics_used": False,
            },
        )
        for arm, probability in (
            ("UNIFORM_PRIOR", 0.5),
            ("LITERATURE_PRIOR", PROBABILITY),
        ):
            factor = {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Does nonlinear conditional structure matter?",
                "state_true": "Use nonlinear target-conditional structure.",
                "state_false": "Use linear target-conditional structure.",
                "observable_if_true": "Nonlinear scoring improves AUPRC.",
                "observable_if_false": "Nonlinear scoring does not improve AUPRC.",
                "scope_conditions": ["Directed steady-state network inference."],
                "reference_count": 8,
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
                    for index in range(1, 9)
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
    _write(
        pilot,
        {
            "status": "mechanism_gate_passed",
            "mechanism_gate_passed": True,
            "task_id": DEV_TASK,
            "hidden_metrics_used": False,
        },
    )
    return suite, arms, pilot


def test_prepare_freezes_only_reserved_confirmatory_pairs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite, arms, pilot = _fixture(tmp_path)
    fake_codex = tmp_path / "codex.exe"
    fake_codex.write_bytes(b"codex")
    config_home = tmp_path / "codex-home"
    config_home.mkdir()
    (config_home / "config.toml").write_text(
        'model = "gpt-5.6-terra"\n', encoding="utf-8"
    )
    monkeypatch.setattr(
        "scripts.run_dream4_predictive_v14_confirmatory.shutil.which",
        lambda _: str(fake_codex),
    )
    monkeypatch.setattr(
        "scripts.run_dream4_predictive_v14_confirmatory.EXECUTION_CODEX_HOME",
        config_home,
    )
    output = tmp_path / "confirmatory"

    contract = prepare(
        suite_root=suite,
        arm_root=arms,
        excluded_pilot_analysis=pilot,
        output_root=output,
    )

    assert len(contract["rows"]) == 24
    assert contract["task_ids"] == TASK_IDS
    assert contract["excluded_development_task_id"] == DEV_TASK
    assert all(row["task_id"] != DEV_TASK for row in contract["rows"])
    assert contract["baseline_remote_public_auprc"] == {
        task_id: 0.51 for task_id in TASK_IDS
    }
    assert contract["primary_endpoint"].endswith("public_auprc_delta")
    assert "restored incumbent" in contract["estimator"]["invalid_candidate_value"]
    counts = Counter((row["task_id"], row["stratum"]) for row in contract["rows"])
    for task_id in TASK_IDS:
        assert counts[(task_id, "shared_true")] == 6
        assert counts[(task_id, "literature_only_true")] == 4
        assert counts[(task_id, "shared_false")] == 2
    pairs: dict[str, list[dict[str, object]]] = {}
    for row in contract["rows"]:
        pairs.setdefault(str(row["pair_id"]), []).append(row)
    assert len(pairs) == 12
    assert all({row["arm"] for row in pair} == set(ARMS) for pair in pairs.values())
    assert sum(next(iter(pair))["pair_estimator_weight"] for pair in pairs.values()) == pytest.approx(1.0)
    assert all(_cell(row, contract).metric_key == "auprc" for row in contract["rows"])


def test_remote_baseline_records_runtime_metric(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite, _, _ = _fixture(tmp_path)
    task_id = TASK_IDS[0]
    output = tmp_path / "preflight.json"
    method = suite / task_id / "agent_seed" / "method.py"

    def fake_run(plan: object, *, timeout: int, reuse_workspace: bool) -> dict[str, object]:
        del timeout, reuse_workspace
        artifacts = plan.local_results  # type: ignore[attr-defined]
        artifacts.mkdir(parents=True)
        _write(artifacts / "remote_round_report.json", {"status": "ok"})
        return {
            "status": "ok",
            "metrics": {
                "split": "public",
                "auprc": 0.512,
                "evaluator_sha256": "a" * 64,
            },
            "uploads": [
                {
                    "path": "method.py",
                    "bytes": method.stat().st_size,
                    "sha256": _sha256(method),
                }
            ],
        }

    monkeypatch.setattr(
        "scripts.run_dream4_predictive_v14_confirmatory.run_remote_round",
        fake_run,
    )

    report = verify_remote_baseline(
        suite_root=suite, task_id=task_id, output=output
    )

    assert report["status"] == "verified_before_confirmatory_treatment"
    assert report["remote_public_auprc"] == pytest.approx(0.512)
    assert report["remote_minus_manifest_auprc"] == pytest.approx(0.012)
    assert report["treatment_outcomes_seen"] is False


def test_weighted_effect_uses_natural_stratum_distribution() -> None:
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
                {
                    "task_id": task_id,
                    "stratum": stratum,
                    "candidate_auprc_delta": delta,
                }
                for _ in range(count)
            )

    task_effects, overall = weighted_effects(
        pairs, contract, metric="candidate_auprc_delta"
    )

    expected = 0.5 * 1.0 + (PROBABILITY - 0.5) * 2.0 + (1 - PROBABILITY) * 3.0
    assert overall == pytest.approx(expected)
    assert all(row["weighted_delta"] == pytest.approx(expected) for row in task_effects)


def test_nonlinear_hypothesis_requires_explicit_mechanism_language() -> None:
    assert _nonlinear_hypothesis({"statement": "Use ExtraTrees target importances."})
    assert not _nonlinear_hypothesis(
        {"statement": "Infer directed interactions with ridge coefficients."}
    )


def test_invalid_candidate_is_scored_as_zero_utility_incumbent() -> None:
    metric, imputed = _candidate_metric_for_analysis(
        {
            "candidate_valid": False,
            "candidate_metric": None,
            "incumbent_metric": 0.42,
        }
    )

    assert metric == pytest.approx(0.42)
    assert imputed is True
