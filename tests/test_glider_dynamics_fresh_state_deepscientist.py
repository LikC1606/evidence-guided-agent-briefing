from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import scripts.analyze_glider_dynamics_fresh_state_deepscientist as analyzer
from scripts.analyze_glider_dynamics_fresh_state_deepscientist import (
    _gate,
    weighted_effect,
)
from scripts.audit_glider_dynamics_fresh_state_deepscientist_erratum import (
    KNOWN_ANALYZER_ERRORS,
    narrow_erratum_applicable,
)
from scripts.build_glider_dynamics_fresh_state_prior import (
    EXPECTED_LITERATURE_PROBABILITY,
    TASK_ID,
)
from scripts.build_open_dynamics_benchmark import build_task
from scripts.run_fixed_prior_campaign import FixedPriorEvaluationPlan
from scripts.run_glider_dynamics_fresh_state_deepscientist import (
    STRATUM_QUOTAS,
    _public_evaluator_sha256,
    evaluate_local_public_round,
    select_crn_replicates,
    stratum_probabilities,
)


def _write_source_pair(root: Path, rows: int = 40) -> None:
    x = np.linspace(-2.0, 2.0, rows)
    y = np.linspace(1.5, -1.5, rows)
    frames = (
        pd.DataFrame({"target": x + y + x * y, "x": x, "y": y}),
        pd.DataFrame({"target": x**2 - y, "x": x, "y": y}),
    )
    for suffix, frame in zip(("1", "2"), frames, strict=True):
        dataset = f"strogatz_glider{suffix}"
        directory = root / "datasets" / dataset
        directory.mkdir(parents=True)
        frame.to_csv(directory / f"{dataset}.tsv.gz", sep="\t", index=False)


def test_crn_selection_is_deterministic_and_fills_frozen_strata() -> None:
    rows, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID,
        literature_probability=EXPECTED_LITERATURE_PROBABILITY,
    )

    assert maximum_scanned == 7
    assert [row["replicate_id"] for row in rows] == [1, 2, 3, 4, 5, 7]
    assert {
        stratum: sum(row["stratum"] == stratum for row in rows)
        for stratum in STRATUM_QUOTAS
    } == STRATUM_QUOTAS


def test_nmse_improvement_estimator_uses_natural_stratum_weights() -> None:
    pairs = []
    values = {
        "shared_true": [1.0, 1.0, 1.0],
        "literature_only_true": [10.0, 10.0],
        "shared_false": [-2.0],
    }
    for stratum, improvements in values.items():
        for improvement in improvements:
            pairs.append({"stratum": stratum, "improvement": improvement})

    means, estimate = weighted_effect(
        pairs,
        stratum_probabilities(EXPECTED_LITERATURE_PROBABILITY),
        key="improvement",
    )

    assert means == {
        "shared_true": pytest.approx(1.0),
        "literature_only_true": pytest.approx(10.0),
        "shared_false": pytest.approx(-2.0),
    }
    assert estimate == pytest.approx(
        0.5 * 1.0
        + (EXPECTED_LITERATURE_PROBABILITY - 0.5) * 10.0
        + (1.0 - EXPECTED_LITERATURE_PROBABILITY) * -2.0
    )


def test_public_gate_requires_positive_nmse_improvement_and_clean_audits() -> None:
    passed = _gate(
        weighted_nmse_improvement=1.0,
        discordant_nmse_improvement=2.0,
        literature_invalid_or_failed=1,
        uniform_invalid_or_failed=1,
        all_audits_passed=True,
    )
    failed = _gate(
        weighted_nmse_improvement=1.0,
        discordant_nmse_improvement=-0.1,
        literature_invalid_or_failed=1,
        uniform_invalid_or_failed=1,
        all_audits_passed=True,
    )

    assert passed["passed"] is True
    assert failed["passed"] is False


def test_public_adapter_uses_workspace_validation_not_hidden_owner_eval(
    tmp_path: Path,
) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source)
    benchmark = tmp_path / "benchmark"
    manifest = build_task(source, benchmark, TASK_ID)
    workspace = benchmark / "workspace_seed"
    output = tmp_path / "controller_public"
    public_hash = _public_evaluator_sha256(workspace)

    report = evaluate_local_public_round(
        FixedPriorEvaluationPlan(
            task_id=TASK_ID,
            cell_id="test-cell",
            phase="development",
            round_index=1,
            workspace=workspace,
            output_directory=output,
            allowed_edit_surface=("method.py",),
            metric_key="mean_nmse",
            evaluator_sha256=public_hash,
            remote_experiment_root="unused",
            timeout_seconds=30,
        ),
        python=Path(sys.executable),
    )

    assert public_hash == manifest["public_evaluator_sha256"]
    assert public_hash != manifest["evaluator_sha256"]
    assert report["status"] == "ok"
    assert report["evaluation_route"] == "local_workspace_public_only"
    assert report["split"] == "public"
    assert report["evaluator_sha256"] == public_hash
    assert (output / "metrics.json").is_file()


def test_public_adapter_mounts_controller_labels_only_during_validation(
    tmp_path: Path,
) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source)
    benchmark = tmp_path / "benchmark"
    manifest = build_task(source, benchmark, TASK_ID)
    workspace = benchmark / "workspace_seed"
    labels = tmp_path / "controller_private" / "validation_labels.csv"
    labels.parent.mkdir()
    agent_labels = workspace / "public" / "validation_labels.csv"
    shutil.copy2(agent_labels, labels)
    agent_labels.unlink()

    report = evaluate_local_public_round(
        FixedPriorEvaluationPlan(
            task_id=TASK_ID,
            cell_id="isolated-label-test",
            phase="development",
            round_index=1,
            workspace=workspace,
            output_directory=tmp_path / "controller_public_isolated",
            allowed_edit_surface=("method.py",),
            metric_key="mean_nmse",
            evaluator_sha256=manifest["public_evaluator_sha256"],
            remote_experiment_root="unused",
            timeout_seconds=30,
        ),
        python=Path(sys.executable),
        validation_labels=labels,
    )

    assert report["status"] == "ok"
    assert agent_labels.exists() is False


def test_trace_audit_uses_original_prior_and_conditioned_packet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prior = {"contract_version": "predictive-prior"}
    packet = {"contract_version": "conditioned-packet"}
    calls: list[dict[str, Any]] = []

    monkeypatch.setattr(analyzer, "validate_scientific_hypothesis", lambda *a, **k: [])

    def fake_validate(*args: object, **kwargs: Any) -> list[str]:
        calls.append(kwargs)
        return []

    monkeypatch.setattr(analyzer, "validate_evidence_use_trace", fake_validate)

    errors = analyzer._trace_audit(
        hypothesis={"hypothesis_id": "h1"},
        trace={"trace_id": "t1"},
        predictive_prior=prior,
        conditioned_packet=packet,
        arm="LITERATURE_PRIOR",
    )

    assert errors == []
    assert calls[0]["latent_prior"] is prior
    assert calls[0]["retrieval_results"] is packet


def test_erratum_accepts_only_the_known_trace_validator_mismatch() -> None:
    expected = [
        {
            "trace_errors": sorted(KNOWN_ANALYZER_ERRORS),
            "execution_audit_passed": True,
        }
    ]
    extra_error = [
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
    assert narrow_erratum_applicable(extra_error) is False
    assert narrow_erratum_applicable(failed_execution) is False
