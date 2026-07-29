from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analyze_egab_v14_cross_domain_mechanism import BLOCKS, analyze


PROBABILITIES = {
    "shared_true": 0.4,
    "literature_only_true": 0.3,
    "shared_false": 0.3,
}


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_block(root: Path, *, metric: str, hash_field: str) -> None:
    root.mkdir()
    task_ids = ["task-a", "task-b"]
    pairs: list[dict[str, object]] = []
    cells: list[dict[str, object]] = []
    layout = [
        ("shared_true", 0.01),
        ("shared_true", 0.01),
        ("shared_true", 0.01),
        ("literature_only_true", 0.2),
        ("literature_only_true", 0.2),
        ("shared_false", -0.01),
    ]
    order = 0
    for task_id in task_ids:
        for replicate_id, (stratum, candidate_delta) in enumerate(layout, start=1):
            pair_id = f"{task_id}|{replicate_id}"
            final_delta = candidate_delta / 2.0
            pairs.append(
                {
                    "pair_id": pair_id,
                    "task_id": task_id,
                    "replicate_id": replicate_id,
                    "stratum": stratum,
                    f"candidate_{metric}_delta": candidate_delta,
                    f"final_{metric}_delta": final_delta,
                }
            )
            states = (
                ("true", "true")
                if stratum == "shared_true"
                else ("false", "false")
                if stratum == "shared_false"
                else ("true", "false")
            )
            hashes = (
                (f"same-{pair_id}", f"same-{pair_id}")
                if stratum != "literature_only_true"
                else (f"literature-{pair_id}", f"uniform-{pair_id}")
            )
            for arm, state, startup_hash, tokens in (
                ("LITERATURE_PRIOR", states[0], hashes[0], 100),
                ("UNIFORM_PRIOR", states[1], hashes[1], 110),
            ):
                order += 1
                cells.append(
                    {
                        "order": order,
                        "pair_id": pair_id,
                        "task_id": task_id,
                        "arm": arm,
                        "sampled_state": state,
                        hash_field: startup_hash,
                        "input_tokens": tokens,
                        "output_tokens": 10,
                        "model": "gpt-5.6-terra",
                        "reasoning_effort": "medium",
                        "hidden_metric_used": False,
                        "candidate_valid": True,
                    }
                )

    weighted_candidate = 0.4 * 0.01 + 0.3 * 0.2 + 0.3 * -0.01
    weighted_final = weighted_candidate / 2.0
    analysis = {
        "status": "passed",
        "confirmatory_gate_passed": True,
        "cell_count": 24,
        "paired_block_count": 12,
        "hidden_metrics_used": False,
        "invalid_cell_count_by_arm": {
            "LITERATURE_PRIOR": 0,
            "UNIFORM_PRIOR": 0,
        },
        "cells": cells,
        "pairs": pairs,
        f"weighted_marginal_candidate_{metric}_delta": weighted_candidate,
        f"weighted_marginal_final_{metric}_delta": weighted_final,
        f"discordant_stratum_mean_candidate_{metric}_delta": 0.2,
    }
    contract = {
        "task_ids": task_ids,
        "estimator": {"stratum_probabilities": PROBABILITIES},
    }
    definition = next(item for item in BLOCKS if item.metric == metric and item.startup_hash_field == hash_field)
    _write_json(root / definition.analysis_name, analysis)
    _write_json(root / definition.contract_name, contract)


def _roots(tmp_path: Path) -> dict[str, Path]:
    roots: dict[str, Path] = {}
    for definition in BLOCKS:
        root = tmp_path / definition.block_id
        _write_block(
            root,
            metric=definition.metric,
            hash_field=definition.startup_hash_field,
        )
        # Blocks sharing metric/hash use different filenames; rename the synthetic
        # files to the current definition's declared inputs.
        source_definition = next(
            item
            for item in BLOCKS
            if item.metric == definition.metric
            and item.startup_hash_field == definition.startup_hash_field
        )
        if source_definition.analysis_name != definition.analysis_name:
            (root / source_definition.analysis_name).rename(root / definition.analysis_name)
        if source_definition.contract_name != definition.contract_name:
            (root / source_definition.contract_name).rename(root / definition.contract_name)
        roots[definition.block_id] = root
    return roots


def test_cross_domain_audit_recomputes_mechanism_and_cost(tmp_path: Path) -> None:
    report = analyze(_roots(tmp_path))

    assert report["status"] == "cross_domain_mechanism_pattern_consistent"
    assert report["cell_count"] == 96
    assert report["pair_count"] == 48
    assert report["all_discordant_minus_same_state_contrasts_positive"] is True
    assert report["all_startup_hash_placebos_passed"] is True
    assert report["literature_total_tokens_lower_or_equal_block_count"] == 4
    for block in report["blocks"]:
        assert block["weighted_candidate_delta"] == pytest.approx(0.061)
        assert block["same_state_conditional_candidate_delta"] == pytest.approx(
            1.0 / 700.0
        )
        assert block["discordant_minus_same_state_candidate_contrast"] == pytest.approx(
            0.2 - 1.0 / 700.0
        )
        assert block["startup_hash_placebo"]["same_state_equal_pairs"] == 8
        assert block["startup_hash_placebo"]["discordant_different_pairs"] == 4


def test_cross_domain_audit_rejects_same_state_hash_mismatch(tmp_path: Path) -> None:
    roots = _roots(tmp_path)
    definition = BLOCKS[0]
    analysis_path = roots[definition.block_id] / definition.analysis_name
    payload = json.loads(analysis_path.read_text(encoding="utf-8"))
    payload["cells"][0][definition.startup_hash_field] = "mismatch"
    _write_json(analysis_path, payload)

    with pytest.raises(ValueError, match="same-state startup input mismatch"):
        analyze(roots)
