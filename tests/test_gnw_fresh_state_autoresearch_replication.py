from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

import scripts.analyze_gnw_fresh_state_autoresearch_replication as analyzer
from scripts.build_gnw_fresh_prior import TASK_ID
from scripts.run_gnw_fresh_state_autoresearch_replication import (
    ARMS,
    STRATUM_QUOTAS,
    _tree_sha256,
    _validate_frozen_inputs,
    select_crn_replicates,
)


LITERATURE_PROBABILITY = 0.923076923077


def test_autoresearch_crn_selection_is_fresh_and_fills_frozen_strata() -> None:
    rows, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID, literature_probability=LITERATURE_PROBABILITY
    )

    assert maximum_scanned == 24
    assert [row["replicate_id"] for row in rows] == [1, 2, 3, 4, 6, 24]
    assert {
        stratum: sum(row["stratum"] == stratum for row in rows)
        for stratum in STRATUM_QUOTAS
    } == STRATUM_QUOTAS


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


def test_frozen_input_audit_rejects_arm_drift(tmp_path: Path) -> None:
    workspace = tmp_path / "tasks" / TASK_ID / "workspace_seed"
    workspace.mkdir(parents=True)
    (workspace / "method.py").write_text("# frozen\n", encoding="utf-8")
    arm_hashes = {}
    for arm in ARMS:
        arm_root = tmp_path / "arms" / TASK_ID / arm
        arm_root.mkdir(parents=True)
        (arm_root / "task_start_prior.json").write_text("{}\n", encoding="utf-8")
        arm_hashes[arm] = _tree_sha256(arm_root)
    provenance = tmp_path / "provenance"
    provenance.mkdir()
    source = provenance / "source.json"
    source.write_text("{}\n", encoding="utf-8")
    contract = {
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_tree_sha256": arm_hashes,
        "copied_provenance_sha256": {
            source.name: hashlib.sha256(source.read_bytes()).hexdigest()
        },
    }

    _validate_frozen_inputs(tmp_path, contract)
    (tmp_path / "arms" / TASK_ID / ARMS[0] / "task_start_prior.json").write_text(
        '{"changed": true}\n', encoding="utf-8"
    )

    with pytest.raises(ValueError, match="frozen replication arm changed"):
        _validate_frozen_inputs(tmp_path, contract)


def test_replication_weighted_effect_and_gate_use_frozen_definition() -> None:
    pairs = [
        *({"stratum": "shared_true", "delta": 0.01} for _ in range(3)),
        *({"stratum": "literature_only_true", "delta": 0.10} for _ in range(2)),
        {"stratum": "shared_false", "delta": -0.02},
    ]
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": LITERATURE_PROBABILITY - 0.5,
        "shared_false": 1.0 - LITERATURE_PROBABILITY,
    }

    means, estimate = analyzer.weighted_effect(pairs, probabilities, key="delta")
    gate = analyzer._gate(
        weighted_utility_delta=estimate,
        discordant_utility_delta=means["literature_only_true"],
        literature_invalid_or_failed=0,
        uniform_invalid_or_failed=0,
        all_audits_passed=True,
    )

    assert estimate == pytest.approx(
        0.5 * 0.01
        + (LITERATURE_PROBABILITY - 0.5) * 0.10
        + (1.0 - LITERATURE_PROBABILITY) * -0.02
    )
    assert gate["passed"] is True
