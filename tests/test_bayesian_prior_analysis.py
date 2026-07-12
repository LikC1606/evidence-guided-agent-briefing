import hashlib
import json

import pytest

from scripts.analyze_bayesian_prior_experiment import (
    analyze_payload,
    bootstrap_mean_ci,
    normalized_utility,
    paired_differences,
    selected_route_prior_mass,
    summarize_trajectory,
)


def canonical_sha256(payload: dict[str, object]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def valid_prior(arm: str = "EGAB_PRIOR") -> dict[str, object]:
    probabilities = (0.5, 0.5) if arm == "UNIFORM_PRIOR" else (0.75, 0.25)
    return {
        "contract_version": "egab.bayesian_prior.v1",
        "prior_kind": "uniform" if arm == "UNIFORM_PRIOR" else "evidence_conditioned",
        "evidence_snapshot_sha256": "e" * 64,
        "routes": [
            {"route_id": "R1", "prior_probability": probabilities[0]},
            {"route_id": "R2", "prior_probability": probabilities[1]},
        ],
    }


def valid_mechanism_row(
    *,
    arm: str = "EGAB_PRIOR",
    prior: object | None = None,
    trace: object | None = None,
    seed: int = 11,
    **extra: object,
) -> dict[str, object]:
    prior_payload = valid_prior(arm) if prior is None else prior
    bundle_hash = "b" * 64
    trace_payload = (
        {
            "trace_status": "valid",
            "initial_route_id": "R1",
            "artifact_bundle_sha256": bundle_hash,
        }
        if trace is None
        else trace
    )
    if isinstance(trace_payload, dict):
        trace_payload = {"artifact_bundle_sha256": bundle_hash, **trace_payload}
    return {
        "arm": arm,
        "task_id": "T1",
        "framework": "autoresearch",
        "seed": seed,
        "prior": prior_payload,
        "prior_canonical_sha256": (
            canonical_sha256(prior_payload)
            if isinstance(prior_payload, dict)
            else "0" * 64
        ),
        "artifact_bundle_sha256": bundle_hash,
        "trace": trace_payload,
        **extra,
    }


def expected_mechanism_priors() -> list[dict[str, object]]:
    return [
        {
            "task_id": "T1",
            "arm": arm,
            "prior_canonical_sha256": canonical_sha256(valid_prior(arm)),
            "artifact_bundle_sha256": "b" * 64,
        }
        for arm in ("UNIFORM_PRIOR", "EGAB_PRIOR")
    ]


def endpoint_payload(mechanism_rows: object) -> dict[str, object]:
    trajectories = []
    for arm in ("NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"):
        trajectories.append(
            {
                "task_id": "T1",
                "framework": "autoresearch",
                "seed": 11,
                "arm": arm,
                "scores": [0.5],
            }
        )
    return {
        "metric_contracts": {
            "T1": {
                "baseline": 0.0,
                "target": 1.0,
                "direction": "maximize",
                "early_horizon": 1,
            }
        },
        "expected_blocks": [
            {"task_id": "T1", "framework": "autoresearch", "seed": 11}
        ],
        "trajectories": trajectories,
        "mechanism_rows": mechanism_rows,
        "expected_mechanism_priors": expected_mechanism_priors(),
    }


def test_analysis_payload_requires_unique_preregistered_expected_blocks() -> None:
    missing = endpoint_payload(None)
    del missing["expected_blocks"]
    with pytest.raises(ValueError, match="expected_blocks"):
        analyze_payload(missing)

    duplicate = endpoint_payload(None)
    duplicate["expected_blocks"] = [
        *duplicate["expected_blocks"],
        dict(duplicate["expected_blocks"][0]),
    ]
    with pytest.raises(ValueError, match="expected block"):
        analyze_payload(duplicate)


def test_analysis_payload_rejects_an_entire_missing_expected_block() -> None:
    payload = endpoint_payload(None)
    payload["expected_blocks"].append(
        {"task_id": "T1", "framework": "autoresearch", "seed": 22}
    )

    with pytest.raises(ValueError, match="trajectory block coverage"):
        analyze_payload(payload)


def test_analysis_payload_rejects_extra_missing_and_duplicate_trajectory_arms() -> None:
    extra = endpoint_payload(None)
    extra["trajectories"].append(
        {
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 22,
            "arm": "NO_PRIOR",
            "scores": [0.5],
        }
    )
    with pytest.raises(ValueError, match="trajectory block coverage"):
        analyze_payload(extra)

    missing_arm = endpoint_payload(None)
    missing_arm["trajectories"].pop()
    with pytest.raises(ValueError, match="trajectory arm coverage"):
        analyze_payload(missing_arm)

    duplicate_arm = endpoint_payload(None)
    duplicate_arm["trajectories"].append(dict(duplicate_arm["trajectories"][0]))
    with pytest.raises(ValueError, match="duplicate trajectory arm"):
        analyze_payload(duplicate_arm)


def test_normalized_utility_handles_both_metric_directions() -> None:
    assert normalized_utility(
        0.7, baseline=0.5, target=0.9, direction="maximize"
    ) == pytest.approx(0.5)
    assert normalized_utility(
        0.3, baseline=0.5, target=0.1, direction="minimize"
    ) == pytest.approx(0.5)


def test_normalized_utility_rejects_nonimproving_target() -> None:
    with pytest.raises(ValueError, match="target must improve on baseline"):
        normalized_utility(0.6, baseline=0.5, target=0.4, direction="maximize")


def test_summary_uses_best_so_far_early_auc() -> None:
    result = summarize_trajectory([0.0, 0.4, 0.2, 0.8], early_horizon=3)

    assert result["best_at_1"] == 0.0
    assert result["best_at_3"] == 0.4
    assert result["early_best_so_far_auc"] == pytest.approx((0.0 + 0.4 + 0.4) / 3)
    assert result["final_best"] == 0.8


def test_paired_differences_require_complete_unique_blocks() -> None:
    rows = [
        {
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 11,
            "arm": "UNIFORM_PRIOR",
            "early_best_so_far_auc": 0.2,
        },
        {
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 11,
            "arm": "EGAB_PRIOR",
            "early_best_so_far_auc": 0.5,
        },
    ]

    assert paired_differences(
        rows,
        metric="early_best_so_far_auc",
        treatment="EGAB_PRIOR",
        control="UNIFORM_PRIOR",
    ) == [pytest.approx(0.3)]

    with pytest.raises(ValueError, match="incomplete paired block"):
        paired_differences(
            rows[:1],
            metric="early_best_so_far_auc",
            treatment="EGAB_PRIOR",
            control="UNIFORM_PRIOR",
        )

    with pytest.raises(ValueError, match="duplicate arm in paired block"):
        paired_differences(
            [*rows, dict(rows[-1])],
            metric="early_best_so_far_auc",
            treatment="EGAB_PRIOR",
            control="UNIFORM_PRIOR",
        )


def test_bootstrap_interval_is_deterministic() -> None:
    first = bootstrap_mean_ci([0.1, 0.2, 0.3], seed=20260712, samples=200)
    second = bootstrap_mean_ci([0.1, 0.2, 0.3], seed=20260712, samples=200)

    assert first == second
    assert first[0] <= 0.2 <= first[1]


def test_selected_route_prior_mass_joins_trace_to_frozen_prior() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.7},
            {"route_id": "R2", "prior_probability": 0.3},
        ]
    }
    trace = {"trace_status": "valid", "initial_route_id": "R2"}

    assert selected_route_prior_mass(prior, trace) == 0.3
    assert selected_route_prior_mass(prior, {"trace_status": "missing"}) is None


def test_analysis_payload_emits_both_preregistered_primary_comparisons() -> None:
    trajectories = []
    for seed in (11, 22):
        for arm, scores in {
            "NO_PRIOR": [0.5, 0.55, 0.6],
            "EVIDENCE_ONLY": [0.5, 0.6, 0.65],
            "UNIFORM_PRIOR": [0.5, 0.62, 0.68],
            "EGAB_PRIOR": [0.55, 0.7, 0.8],
        }.items():
            trajectories.append(
                {
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": seed,
                    "arm": arm,
                    "scores": scores,
                }
            )
    report = analyze_payload(
        {
            "metric_contracts": {
                "T1": {
                    "baseline": 0.5,
                    "target": 0.9,
                    "direction": "maximize",
                    "early_horizon": 3,
                }
            },
            "expected_blocks": [
                {"task_id": "T1", "framework": "autoresearch", "seed": seed}
                for seed in (11, 22)
            ],
            "trajectories": trajectories,
            "analysis_seed": 7,
        }
    )

    assert report["status"] == "ok"
    comparisons = report["primary_comparisons"]
    assert {(row["control_arm"], row["treatment_arm"]) for row in comparisons} == {
        ("EVIDENCE_ONLY", "EGAB_PRIOR"),
        ("UNIFORM_PRIOR", "EGAB_PRIOR"),
    }
    assert all(row["paired_block_count"] == 2 for row in comparisons)
    assert all(row["mean_delta"] > 0.0 for row in comparisons)
    assert all(row["pooled_scope"] == "exploratory" for row in comparisons)
    assert all(
        row["standardized_paired_effect_size_method"] == "cohen_dz"
        for row in comparisons
    )
    assert all(row["per_task"][0]["task_id"] == "T1" for row in comparisons)
    assert all(
        row["per_task"][0]["standardized_paired_effect_size"] is None
        for row in comparisons
    )
    supporting = report["supporting_comparisons"]
    assert [(row["control_arm"], row["treatment_arm"]) for row in supporting] == [
        ("NO_PRIOR", "EGAB_PRIOR")
    ]
    assert supporting[0]["evidential_role"] == (
        "supporting_only_not_bayesian_mechanism_evidence"
    )
    assert report["mechanism_analysis"]["status"] == "not_available"
    assert report["theory_alignment_analysis"]["status"] == "not_available"


def test_analysis_joins_trusted_route_probes_to_observed_uniform_effect() -> None:
    payload = endpoint_payload(None)
    for row in payload["trajectories"]:
        row["scores"] = [0.7 if row["arm"] == "EGAB_PRIOR" else 0.5]
    probe_prior = {
        "contract_version": "egab.bayesian_prior.v2",
        "routes": [
            {"route_id": "R1", "prior_probability": 0.75},
            {"route_id": "R2", "prior_probability": 0.25},
        ],
    }
    prior_hash = canonical_sha256(probe_prior)
    payload["route_probe_rows"] = [
        {
            "task_id": "T1",
            "prior": probe_prior,
            "prior_canonical_sha256": prior_hash,
            "artifact_bundle_sha256": "d" * 64,
            "route_outcomes": {"R1": 0.8, "R2": 0.2},
        }
    ]
    payload["expected_route_probes"] = [
        {
            "task_id": "T1",
            "prior_canonical_sha256": prior_hash,
            "artifact_bundle_sha256": "d" * 64,
        }
    ]

    report = analyze_payload(payload)
    theory = report["theory_alignment_analysis"]

    assert theory["status"] == "available"
    assert theory["per_task"][0]["alignment"] == pytest.approx(0.15)
    assert theory["per_task"][0]["observed_egab_minus_uniform"] == pytest.approx(0.2)
    assert theory["per_task"][0]["sign_concordant"] is True
    assert theory["sign_concordance_rate"] == 1.0


def test_probe_hash_mismatch_does_not_invalidate_endpoint_analysis() -> None:
    payload = endpoint_payload(None)
    probe_prior = {
        "contract_version": "egab.bayesian_prior.v2",
        "routes": [
            {"route_id": "R1", "prior_probability": 0.5},
            {"route_id": "R2", "prior_probability": 0.5},
        ],
    }
    payload["route_probe_rows"] = [
        {
            "task_id": "T1", "prior": probe_prior,
            "prior_canonical_sha256": canonical_sha256(probe_prior),
            "artifact_bundle_sha256": "d" * 64,
            "route_outcomes": {"R1": 0.8, "R2": 0.2},
        }
    ]
    payload["expected_route_probes"] = [
        {
            "task_id": "T1", "prior_canonical_sha256": "f" * 64,
            "artifact_bundle_sha256": "d" * 64,
        }
    ]

    report = analyze_payload(payload)

    assert report["status"] == "ok"
    assert report["theory_alignment_analysis"]["status"] == "not_available"
    assert report["theory_alignment_analysis"]["invalid_reasons"] == {
        "probe_hash_mismatch": 1
    }


def test_analysis_reports_per_task_paired_effects() -> None:
    trajectories = []
    values = {
        ("T1", 11): {
            "NO_PRIOR": 0.0,
            "EVIDENCE_ONLY": 0.2,
            "UNIFORM_PRIOR": 0.1,
            "EGAB_PRIOR": 0.4,
        },
        ("T1", 22): {
            "NO_PRIOR": 0.1,
            "EVIDENCE_ONLY": 0.3,
            "UNIFORM_PRIOR": 0.2,
            "EGAB_PRIOR": 0.6,
        },
        ("T2", 11): {
            "NO_PRIOR": 0.3,
            "EVIDENCE_ONLY": 0.5,
            "UNIFORM_PRIOR": 0.4,
            "EGAB_PRIOR": 0.6,
        },
        ("T2", 22): {
            "NO_PRIOR": 0.2,
            "EVIDENCE_ONLY": 0.4,
            "UNIFORM_PRIOR": 0.3,
            "EGAB_PRIOR": 0.7,
        },
    }
    for (task_id, seed), by_arm in values.items():
        for arm, score in by_arm.items():
            trajectories.append(
                {
                    "task_id": task_id,
                    "framework": "autoresearch",
                    "seed": seed,
                    "arm": arm,
                    "scores": [score],
                }
            )

    report = analyze_payload(
        {
            "metric_contracts": {
                task_id: {
                    "baseline": 0.0,
                    "target": 1.0,
                    "direction": "maximize",
                    "early_horizon": 1,
                }
                for task_id in ("T1", "T2")
            },
            "expected_blocks": [
                {"task_id": task_id, "framework": "autoresearch", "seed": seed}
                for task_id in ("T1", "T2")
                for seed in (11, 22)
            ],
            "trajectories": trajectories,
            "analysis_seed": 7,
        }
    )

    for comparison in [
        *report["primary_comparisons"],
        *report["supporting_comparisons"],
    ]:
        assert [row["task_id"] for row in comparison["per_task"]] == ["T1", "T2"]
        assert all(row["paired_block_count"] == 2 for row in comparison["per_task"])
        assert all(
            row["standardized_paired_effect_size"] is not None
            for row in comparison["per_task"]
        )
        assert all(
            row["bootstrap_ci95"]
            == list(
                bootstrap_mean_ci(
                    row["paired_differences"], seed=7
                )
            )
            for row in comparison["per_task"]
        )
        assert comparison["standardized_paired_effect_size"] is not None


def test_mechanism_analysis_uses_only_frozen_prior_and_valid_trace() -> None:
    prior = valid_prior()
    mechanism_rows = [
        valid_mechanism_row(prior=prior, seed=11),
        valid_mechanism_row(
            prior=prior,
            seed=22,
            trace={"trace_status": "valid", "initial_route_id": "R2"},
            framework="deepscientist",
        ),
        valid_mechanism_row(prior=prior, seed=33, trace={"trace_status": "missing"}),
    ]
    trajectories = []
    for seed in (11, 22):
        for arm in ("NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"):
            trajectories.append(
                {
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": seed,
                    "arm": arm,
                    "scores": [0.5],
                }
            )

    report = analyze_payload(
        {
            "metric_contracts": {
                "T1": {
                    "baseline": 0.0,
                    "target": 1.0,
                    "direction": "maximize",
                    "early_horizon": 1,
                }
            },
            "expected_blocks": [
                {"task_id": "T1", "framework": "autoresearch", "seed": seed}
                for seed in (11, 22)
            ],
            "trajectories": trajectories,
            "mechanism_rows": mechanism_rows,
            "expected_mechanism_priors": expected_mechanism_priors(),
        }
    )

    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "available"
    summary = mechanism["by_arm"]["EGAB_PRIOR"]
    assert summary["valid_trace_count"] == 2
    assert summary["missing_trace_count"] == 1
    assert summary["initial_route_adoption"] == {
        "R1": {"count": 1, "rate": 0.5},
        "R2": {"count": 1, "rate": 0.5},
    }
    assert summary["mean_selected_prior_mass"] == pytest.approx(0.5)
    assert summary["top_prior_adoption_rate"] == pytest.approx(0.5)
    assert summary["prior_action_rank_correlation"] == pytest.approx(0.0)
    assert summary["route_selection_brier_score"] == pytest.approx(0.625)
    assert summary["route_level_prior_calibration"] == {
        "status": "not_available",
        "reason": "route_outcomes missing",
        "outcome_count": 0,
        "invalid_outcome_row_count": 0,
    }
    assert mechanism["action_metrics_source"] == (
        "preregistered_frozen_prior_hashes_and_valid_trace_only"
    )
    assert mechanism["route_level_prior_calibration_source"] == (
        "preregistered_frozen_prior_hashes_and_route_outcomes_only"
    )


@pytest.mark.parametrize(
    ("expected", "trust_reason"),
    [
        (None, "expected_mechanism_priors missing"),
        ([], "expected_mechanism_priors must be a non-empty list"),
        (
            [
                {
                    "task_id": "T1",
                    "arm": "EGAB_PRIOR",
                    "prior_canonical_sha256": "A" * 64,
                    "artifact_bundle_sha256": "b" * 64,
                }
            ],
            "expected mechanism hashes must be lowercase sha256",
        ),
        (
            [
                expected_mechanism_priors()[1],
                dict(expected_mechanism_priors()[1]),
            ],
            "duplicate expected mechanism prior: ('T1', 'EGAB_PRIOR')",
        ),
    ],
)
def test_invalid_expected_mechanism_priors_do_not_abort_endpoint(
    expected: object, trust_reason: str
) -> None:
    payload = endpoint_payload([valid_mechanism_row()])
    payload["expected_mechanism_priors"] = expected

    report = analyze_payload(payload)

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "mechanism trust contract unavailable"
    assert mechanism["trust_reason"] == trust_reason
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["invalid_reasons"] == {
        "invalid_expected_mechanism_priors": 1
    }


def test_mechanism_rows_must_match_preregistered_frozen_hashes() -> None:
    alternate_prior = valid_prior()
    alternate_prior["routes"][0]["prior_probability"] = 0.6
    alternate_prior["routes"][1]["prior_probability"] = 0.4
    alternate_bundle = valid_mechanism_row(
        artifact_bundle_sha256="c" * 64,
        trace={
            "trace_status": "valid",
            "initial_route_id": "R1",
            "artifact_bundle_sha256": "c" * 64,
        },
    )

    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior=alternate_prior),
                alternate_bundle,
                valid_mechanism_row(task_id="T2"),
            ]
        )
    )

    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["invalid_reasons"] == {
        "mechanism_hash_mismatch": 2,
        "mechanism_hash_not_preregistered": 1,
    }


def test_route_level_calibration_uses_improvement_outcomes_not_actions() -> None:
    prior = valid_prior()
    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(
                    prior=prior, route_outcomes={"R1": True, "R2": 0}
                )
            ]
        )
    )

    summary = report["mechanism_analysis"]["by_arm"]["EGAB_PRIOR"]
    assert summary["route_selection_brier_score"] == pytest.approx(0.125)
    assert summary["route_level_prior_calibration"] == {
        "status": "available",
        "metric": "mean_route_outcome_brier_score",
        "mean_route_outcome_brier_score": pytest.approx(0.0625),
        "outcome_count": 2,
        "route_outcome_row_count": 1,
        "invalid_outcome_row_count": 0,
    }


def test_missing_and_incomplete_mechanism_rows_do_not_abort_endpoint() -> None:
    report = analyze_payload(endpoint_payload([None, {}]))

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "no valid mechanism rows"
    assert mechanism["input_row_count"] == 2
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["missing_row_count"] == 1
    assert mechanism["invalid_row_count"] == 1
    assert mechanism["invalid_reasons"] == {"incomplete_row": 1}


def test_invalid_prior_and_trace_do_not_abort_endpoint() -> None:
    report = analyze_payload(
        endpoint_payload([valid_mechanism_row(prior="invalid", trace=[])])
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "no valid mechanism rows"
    assert mechanism["input_row_count"] == 1
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["missing_row_count"] == 0
    assert mechanism["invalid_row_count"] == 1
    assert mechanism["invalid_reasons"] == {"invalid_prior_or_trace": 1}


@pytest.mark.parametrize("mechanism_rows", ["invalid", 7, {}, True])
def test_arbitrary_mechanism_rows_input_does_not_abort_endpoint(
    mechanism_rows: object,
) -> None:
    report = analyze_payload(endpoint_payload(mechanism_rows))

    assert report["status"] == "ok"
    assert report["mechanism_analysis"] == {
        "status": "not_available",
        "reason": "mechanism_rows must be a list",
        "input_row_count": 0,
        "accepted_row_count": 0,
        "missing_row_count": 0,
        "invalid_row_count": 1,
        "invalid_reasons": {"mechanism_rows_not_list": 1},
    }


def test_malformed_nested_mechanism_data_is_counted_not_raised() -> None:
    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior={"routes": [None]})
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["invalid_row_count"] == 1
    assert mechanism["invalid_reasons"] == {"invalid_prior_routes": 1}


def test_overflowing_mechanism_numbers_do_not_abort_endpoint() -> None:
    huge = 10**1000
    overflowing_prior = valid_prior()
    overflowing_prior["routes"][0]["prior_probability"] = huge

    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior=overflowing_prior),
                valid_mechanism_row(
                    route_outcomes={"R1": huge, "R2": 0},
                ),
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["invalid_reasons"]["invalid_prior_routes"] == 1
    calibration = mechanism["by_arm"]["EGAB_PRIOR"][
        "route_level_prior_calibration"
    ]
    assert calibration["status"] == "not_available"
    assert calibration["invalid_outcome_row_count"] == 1


def test_forged_mechanism_contracts_are_counted_not_raised() -> None:
    forged_probability = valid_prior()
    forged_probability["routes"][0]["prior_probability"] = 1.2
    forged_probability["routes"][1]["prior_probability"] = -0.2

    wrong_kind = valid_prior("UNIFORM_PRIOR")
    wrong_kind["prior_kind"] = "evidence_conditioned"

    forged_hash = valid_mechanism_row()
    forged_hash["prior_canonical_sha256"] = "0" * 64

    bundle_mismatch = valid_mechanism_row()
    bundle_mismatch["trace"]["artifact_bundle_sha256"] = "c" * 64

    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior=forged_probability),
                valid_mechanism_row(arm="UNIFORM_PRIOR", prior=wrong_kind),
                forged_hash,
                bundle_mismatch,
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["invalid_row_count"] == 4


def test_mechanism_prior_requires_version_snapshot_routes_and_probability_sum() -> None:
    one_route = valid_prior()
    one_route["routes"] = one_route["routes"][:1]

    bad_sum = valid_prior()
    bad_sum["routes"][0]["prior_probability"] = 0.6
    bad_sum["routes"][1]["prior_probability"] = 0.3

    wrong_version = valid_prior()
    wrong_version["contract_version"] = "egab.bayesian_prior.v0"

    bad_snapshot = valid_prior()
    bad_snapshot["evidence_snapshot_sha256"] = "not-a-sha256"

    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior=one_route),
                valid_mechanism_row(prior=bad_sum),
                valid_mechanism_row(prior=wrong_version),
                valid_mechanism_row(prior=bad_snapshot),
            ]
        )
    )

    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["invalid_row_count"] == 4


def test_mechanism_analysis_accepts_only_bayesian_prior_arms() -> None:
    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(arm="UNIFORM_PRIOR"),
                valid_mechanism_row(arm="EVIDENCE_ONLY"),
            ]
        )
    )

    mechanism = report["mechanism_analysis"]
    assert mechanism["accepted_row_count"] == 1
    assert mechanism["invalid_row_count"] == 1
    assert set(mechanism["by_arm"]) == {"UNIFORM_PRIOR"}


def test_malformed_route_outcomes_are_excluded_from_calibration() -> None:
    prior = valid_prior()
    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(
                    prior=prior, route_outcomes={"R1": "improved", "R2": 0}
                )
            ]
        )
    )

    assert report["status"] == "ok"
    calibration = report["mechanism_analysis"]["by_arm"]["EGAB_PRIOR"][
        "route_level_prior_calibration"
    ]
    assert calibration == {
        "status": "not_available",
        "reason": "no valid route outcomes",
        "outcome_count": 0,
        "invalid_outcome_row_count": 1,
    }


def test_partial_route_outcomes_cannot_selectively_enter_calibration() -> None:
    prior = valid_prior()
    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior=prior, route_outcomes={"R1": True})
            ]
        )
    )

    calibration = report["mechanism_analysis"]["by_arm"]["EGAB_PRIOR"][
        "route_level_prior_calibration"
    ]
    assert calibration["status"] == "not_available"
    assert calibration["reason"] == "no complete route outcome rows"
    assert calibration["invalid_outcome_row_count"] == 1


def test_mechanism_analysis_is_not_available_without_usable_observations() -> None:
    prior = valid_prior()
    report = analyze_payload(
        endpoint_payload(
            [
                valid_mechanism_row(prior=prior, trace={"trace_status": "missing"})
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "no usable mechanism observations"
    assert mechanism["accepted_row_count"] == 1
    assert mechanism["by_arm"]["EGAB_PRIOR"]["missing_trace_count"] == 1
