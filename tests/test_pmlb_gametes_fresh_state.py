from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.analyze_pmlb_gametes_fresh_state_deepscientist import (
    _gate,
    weighted_effect,
)
from scripts.audit_pmlb_gametes_fresh_state_erratum import (
    KNOWN_ANALYZER_ERRORS,
    narrow_erratum_applicable,
)
from scripts.build_pmlb_gametes_fresh_state_benchmark import (
    EXPECTED_FALSE_COUNT,
    EXPECTED_LITERATURE_PROBABILITY,
    EXPECTED_TRUE_COUNT,
    TASK_ID,
    build,
)
from scripts.build_pmlb_gametes_fresh_state_prior import build as build_prior
from scripts.pmlb_gametes_owner_launcher import is_supported_task_id
from scripts.run_pmlb_gametes_fresh_state_deepscientist import (
    ARMS,
    STRATUM_QUOTAS,
    select_crn_replicates,
)


ROOT = Path(__file__).resolve().parents[1]
PMLB = Path(r"D:\My work\external_benchmarks\pmlb")


def test_builds_anonymous_fresh_task_and_sampled_state_arms(tmp_path: Path) -> None:
    benchmark = tmp_path / "benchmark"
    manifest = build(
        source_root=PMLB,
        output=benchmark,
        launcher=ROOT / "scripts" / "pmlb_gametes_owner_launcher.py",
    )

    assert manifest["status"] == "ready_for_fresh_state_public_development"
    assert manifest["task_id"] == TASK_ID
    assert manifest["target_excluded_from_reference_cases"] is True
    assert manifest["target_diagnostic_computed_by_this_build"] is False
    assert manifest["hidden_baseline_computed"] is False
    assert manifest["hidden_treatment_metrics_seen"] is False
    assert manifest["reference_true_count"] == EXPECTED_TRUE_COUNT
    assert manifest["reference_false_count"] == EXPECTED_FALSE_COUNT
    assert manifest["literature_probability_true"] == pytest.approx(
        EXPECTED_LITERATURE_PROBABILITY
    )
    assert is_supported_task_id(TASK_ID)

    agent_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (benchmark / "agent_seed").rglob("*")
        if path.is_file() and path.suffix in {".md", ".json", ".py"}
    ).lower()
    assert "gametes" not in agent_text
    assert "epistasis" not in agent_text
    assert "three research rounds" not in agent_text
    contract = json.loads((benchmark / "agent_seed" / "task_contract.json").read_text())
    assert contract["round_budget"] == 1
    assert contract["proposal_space"] == "open_python_binary_classifier"

    prior_root = tmp_path / "prior"
    prior_report = build_prior(benchmark=benchmark, output=prior_root)
    assert prior_report["status"] == "ready_for_frozen_public_development"
    assert prior_report["probability_visible_to_agent"] is False
    for arm in ARMS:
        arm_root = prior_root / "arms" / arm
        arm_manifest = json.loads((arm_root / "arm_manifest.json").read_text())
        packet = json.loads((arm_root / "evidence_packet.json").read_text())
        assert arm_manifest["proposal_space"] == "open"
        assert (
            arm_manifest["intervention_components"][
                "probability_information_visible_to_agent"
            ]
            is False
        )
        assert {
            (row["factor_id"], row["sampled_state"]) for row in packet["results"]
        } == {
            ("P001", "true"),
            ("P001", "false"),
        }


def test_crn_and_weighted_gate_follow_the_frozen_natural_distribution() -> None:
    rows, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID,
        literature_probability=EXPECTED_LITERATURE_PROBABILITY,
    )
    assert maximum_scanned == 10
    assert Counter(str(row["stratum"]) for row in rows) == Counter(STRATUM_QUOTAS)

    pairs: list[dict[str, object]] = []
    for stratum, count, delta in (
        ("shared_true", 3, 0.01),
        ("literature_only_true", 2, 0.08),
        ("shared_false", 1, -0.01),
    ):
        pairs.extend({"stratum": stratum, "delta": delta} for _ in range(count))
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": EXPECTED_LITERATURE_PROBABILITY - 0.5,
        "shared_false": 1 - EXPECTED_LITERATURE_PROBABILITY,
    }
    _, estimate = weighted_effect(pairs, probabilities, key="delta")
    assert estimate == pytest.approx(
        0.5 * 0.01
        + (EXPECTED_LITERATURE_PROBABILITY - 0.5) * 0.08
        + (1 - EXPECTED_LITERATURE_PROBABILITY) * -0.01
    )
    assert (
        _gate(
            weighted_utility_delta=estimate,
            discordant_utility_delta=0.08,
            literature_invalid_or_failed=0,
            uniform_invalid_or_failed=0,
            all_audits_passed=True,
        )["passed"]
        is True
    )


def test_erratum_is_limited_to_the_known_state_card_validator_mismatch() -> None:
    expected = [
        {
            "trace_errors": sorted(KNOWN_ANALYZER_ERRORS),
            "execution_audit_passed": True,
        }
    ]
    unexpected_error = [
        {
            "trace_errors": [*sorted(KNOWN_ANALYZER_ERRORS), "citation mismatch"],
            "execution_audit_passed": True,
        }
    ]
    failed_execution = [
        {
            "trace_errors": sorted(KNOWN_ANALYZER_ERRORS),
            "execution_audit_passed": False,
        }
    ]

    assert narrow_erratum_applicable(expected) is True
    assert narrow_erratum_applicable(unexpected_error) is False
    assert narrow_erratum_applicable(failed_execution) is False
    assert narrow_erratum_applicable([]) is False
