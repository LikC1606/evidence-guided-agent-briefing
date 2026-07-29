from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.analyze_adbench_landsat_canary import analyze
from scripts.build_adbench_landsat_canary import TASK_ID


ARMS = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)
PRIOR_ARMS = ARMS[2:]


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        + "\n",
        encoding="utf-8",
    )


def _prior(arm: str) -> dict[str, object]:
    values = {
        "UNIFORM_PRIOR": (0.5, 0.5, 0.5),
        "LITERATURE_PRIOR": (0.7, 0.4, 0.6),
        "PERMUTED_PRIOR": (0.4, 0.6, 0.7),
    }[arm]
    return {
        "contract_version": "egab.agent_task_start_prior.v3",
        "task_id": TASK_ID,
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "factor_semantics": "nonexclusive_marginal_coordinates",
        "joint_model": "independent_bernoulli_maximum_entropy",
        "conditioning_mode": "continuous_expected_utility",
        "decision_rule": "synthesize_one_open_space_hypothesis_for_expected_utility",
        "factor_count": 3,
        "factors": [
            {
                "factor_id": f"P{index}",
                "factor_type": "mechanism",
                "question": f"Question {index}",
                "state_true": f"True {index}",
                "state_false": f"False {index}",
                "scope_conditions": ["scope"],
                "observable_implications": ["implication"],
                "probability_true": value,
                "probability_false": 1.0 - value,
                "log_odds_true": 0.0 if value == 0.5 else index + 0.25,
            }
            for index, value in enumerate(values, start=1)
        ],
    }


def test_analyzer_audits_continuous_prior_context_without_draws(
    tmp_path: Path,
) -> None:
    protocol = "fixture-v11"
    evaluator = "a" * 64
    _write(
        tmp_path / "execution_manifest.json",
        {
            "protocol_id": protocol,
            "task_ids": [TASK_ID],
            "arms": list(ARMS),
            "formal_replicate_ids": [1, 2, 3],
            "evaluator_sha256": {TASK_ID: evaluator},
            "public_row_count": 10,
            "prior_use_policy": "continuous_expected_utility_open_proposal_space",
        },
    )
    rows = [
        {"order": order, "arm": arm, "replicate_id": replicate}
        for order, (replicate, arm) in enumerate(
            ((replicate, arm) for replicate in (1, 2, 3) for arm in ARMS),
            start=1,
        )
    ]
    _write(tmp_path / "PUBLIC_DEVELOPMENT_PLAN.json", {"rows": rows})

    scores = {
        "NATIVE": 0.70,
        "EVIDENCE_ONLY": 0.72,
        "UNIFORM_PRIOR": 0.71,
        "LITERATURE_PRIOR": 0.80,
        "PERMUTED_PRIOR": 0.73,
    }
    for index, row in enumerate(rows, start=1):
        arm = row["arm"]
        replicate = str(row["replicate_id"])
        cell = tmp_path / "campaigns" / "development" / f"cell-{index:02d}"
        round_root = cell / "rounds" / "round_001"
        _write(
            cell / "cell_status.json",
            {
                "cell_id": f"{protocol}|{arm}|{replicate}",
                "arm": arm,
                "replicate_id": replicate,
                "status": "complete",
                "completed_rounds": [1],
            },
        )
        agent = {
            "status": "ok",
            "model_invocations": 1,
            "proposal_space": "open",
            "online_prior_update": False,
            "public_selection": {"candidate_promoted": True},
        }
        trace = {
            "prior_read": arm in PRIOR_ARMS,
            "prior_decision": "used" if arm in PRIOR_ARMS else "not_available",
        }
        if arm in PRIOR_ARMS:
            prior = _prior(arm)
            digest = hashlib.sha256(
                json.dumps(
                    prior,
                    ensure_ascii=True,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            agent.update(
                {
                    "prior_conditioning_mode": "continuous_expected_utility",
                    "startup_draw_sha256": None,
                    "startup_prior_context_sha256": digest,
                }
            )
            _write(round_root / "task_start_prior.json", prior)
        _write(round_root / "agent_report.json", agent)
        _write(round_root / "evidence_use_trace.json", trace)
        _write(
            round_root / "evaluation.json",
            {
                "metrics": {
                    "status": "ok",
                    "submission_valid": True,
                    "split": "public",
                    "row_count": 10,
                    "evaluator_sha256": evaluator,
                    "average_precision": scores[arm] + 0.001 * int(replicate),
                }
            },
        )
        (round_root / "method.py").write_text("VALUE = 1\n", encoding="utf-8")

    report = analyze(tmp_path)

    assert report["contract_version"] == "egab.adbench_fixed_prior_canary.v2"
    assert report["continuation_gate"]["passed"] is True
    assert report["common_random_number_audit"] == {}
    audit = report["prior_context_audit"]
    assert all(audit["replicate_invariant_by_arm"].values())
    assert audit["factor_text_matched"] is True
    assert audit["probability_assignments_distinct"] is True
    assert audit["legacy_startup_draw_absent"] is True
