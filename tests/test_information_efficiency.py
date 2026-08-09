#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.prior_protocol import (
    BUNDLE_VERSION,
    CARD_VERSION,
    apply_ledger_event,
    build_free_text_manifest,
    build_manifest,
    finalize_ledger,
    initial_ledger,
    render_free_text_prior,
    render_prior,
    sha256_file,
    sha256_payload,
    source_fingerprint,
    write_json,
)


ROOT = Path(__file__).resolve().parents[1]


def make_bundle(task_root: Path, task_id: str) -> dict[str, Any]:
    snapshot = task_root / "source_snapshots" / "S001.txt"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    passage = "Matched contrasts can distinguish a local response from a null alternative."
    snapshot.write_text(passage + "\n", encoding="utf-8")
    source = {
        "source_id": "S001",
        "title": "Synthetic contrast source",
        "locator": "https://example.test/contrast",
        "snapshot_path": "source_snapshots/S001.txt",
        "snapshot_hash": sha256_file(snapshot),
        "snapshot_kind": "content",
        "spans": [passage],
    }

    def card(card_id: str, role: str, weight: float) -> dict[str, Any]:
        return {
            "contract_version": CARD_VERSION,
            "card_id": card_id,
            "source_ids": ["S001"],
            "role": role,
            "claim": "A matched intervention produces a stable directional response.",
            "rival": "The matched response is null or driven by another factor.",
            "test": {
                "design": "Compare a reference with one changed level",
                "cost": 2,
                "expected_observation": "A repeatable directional difference",
            },
            "applicability": ["The factor is independently adjustable"],
            "falsification": ["A repeated valid matched null"],
            "abstain_if": ["The factor is absent"],
            "provenance": {
                "source_spans": [passage],
                "source_fingerprint": source_fingerprint([source]),
                "review_status": "proxy_reviewed",
                "reviewer_type": "proxy_llm",
            },
            "priority": {"decision_relevance": weight, "criticality": "important"},
            "transfer": {
                "source_reliability": "high",
                "task_fit": "moderate",
                "transfer_uncertainty": "moderate",
            },
            "state": "unresolved",
            "evidence_count": 0,
            "contradiction_count": 0,
        }

    return {
        "contract_version": BUNDLE_VERSION,
        "task_id": task_id,
        "prior_version": "pilot-v1",
        "objective": "Resolve synthetic distinctions under eight measurements.",
        "runtime": {
            "required_reads": ["program.md", "feedback.json"],
            "budget": 8,
            "budget_unit": "measurements",
            "finalization_rule": "Submit after the final scheduled measurement.",
        },
        "sources": [source],
        "cards": [
            card("E001", "The first synthetic factor", 0.9),
            card("E002", "The second synthetic factor", 0.7),
            card("E003", "The third synthetic factor", 0.5),
        ],
        "review": {"status": "proxy_reviewed", "reviewer_type": "proxy_llm"},
        "abstention": {"active": False, "reason": ""},
    }


def event(round_index: int, card_id: str, *, resolve: bool) -> dict[str, Any]:
    return {
        "round": round_index,
        "action_id": f"action-{round_index}",
        "action_summary": f"Measure {card_id}",
        "cost": 2,
        "observation_quality": "valid",
        "selected_reason": "Measure an unresolved distinction.",
        "expected_discrimination": 0.8,
        "actual_discrimination": 0.7 if resolve else 0.1,
        "target_card_ids": [card_id],
        "design_tags": ["matched_contrast"] if resolve else ["unmatched_probe"],
        "redundant": not resolve,
        "challenge": False,
        "held_out": False,
        "finalization": False,
        "pivoted_from_cards": [],
        "card_updates": [
            {
                "card_id": card_id,
                "state_before": "unresolved",
                "state_after": "supported" if resolve else "unresolved",
                "evidence_refs": [f"obs-{round_index}"],
            }
        ],
    }


def final_event() -> dict[str, Any]:
    return {
        "round": 3,
        "action_id": "action-3",
        "action_summary": "Submit final answer",
        "cost": 0,
        "observation_quality": "missing",
        "selected_reason": "The contract requires finalization.",
        "expected_discrimination": 0,
        "actual_discrimination": None,
        "target_card_ids": [],
        "design_tags": [],
        "redundant": False,
        "challenge": False,
        "held_out": False,
        "finalization": True,
        "pivoted_from_cards": [],
        "card_updates": [],
    }


def freeze_run(base: Path, task_id: str, arm: str, seed: str) -> dict[str, str]:
    run_root = base / f"{task_id}-{arm.lower()}-{seed}"
    bundle = make_bundle(run_root, task_id)
    bundle_path = run_root / "prior_cards.json"
    task_contract = run_root / "task_context.json"
    write_json(bundle_path, bundle)
    write_json(task_contract, {"task_id": task_id, "action_space": "all legal measurements"})
    if arm == "STRUCTURED_PRIOR":
        visible = run_root / "AGENTS.md"
        rendered = render_prior(bundle)
        manifest = build_manifest(bundle, task_contract, rendered)
        manifest_path = run_root / "prior_manifest.json"
    else:
        visible = run_root / "free_text_prior.md"
        rendered = render_free_text_prior(bundle)
        manifest = build_free_text_manifest(bundle, task_contract, rendered)
        manifest_path = run_root / "free_text_manifest.json"
    visible.write_text(rendered, encoding="utf-8")
    write_json(manifest_path, manifest)
    ledger = initial_ledger(bundle, sha256_payload(manifest), arm=arm, seed=seed)
    ledger = apply_ledger_event(ledger, event(1, "E001", resolve=arm == "STRUCTURED_PRIOR"))
    ledger = apply_ledger_event(ledger, event(2, "E002", resolve=True))
    ledger = finalize_ledger(ledger, final_event(), [])
    ledger_path = run_root / "belief_ledger.json"
    write_json(ledger_path, ledger)
    return {
        "bundle": str(bundle_path),
        "ledger": str(ledger_path),
        "manifest": str(manifest_path),
        "task_contract": str(task_contract),
        "visible_prior": str(visible),
    }


def run_aggregator(index: Path, output: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "aggregate_information_efficiency.py"),
            str(index),
            "--output-dir",
            str(output),
            *extra,
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_aggregates_primary_and_full_horizons_with_matched_pairs(tmp_path: Path) -> None:
    runs = [
        freeze_run(tmp_path, task_id, arm, seed)
        for task_id, seed in [("task-a", "1"), ("task-a", "2"), ("task-b", "1")]
        for arm in ["STRUCTURED_PRIOR", "FREE_TEXT"]
    ]
    index = tmp_path / "run_index.json"
    write_json(index, {"runs": runs})

    result = run_aggregator(index, tmp_path / "metrics", "--require-matched")

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["run_count"] == 6
    assert payload["metric_row_count"] == 12
    comparison = payload["primary_comparison"]
    assert comparison["pair_count"] == 3
    assert comparison["mean_delta"] == pytest.approx(0.225)
    assert comparison["wins"] == 3
    assert comparison["unmatched_primary_count"] == 0
    assert comparison["unmatched_comparison_count"] == 0
    run_metrics = json.loads((tmp_path / "metrics" / "information_efficiency_runs.json").read_text())["runs"]
    assert {row["horizon"] for row in run_metrics} == {"primary", "full"}


def test_aggregator_fails_closed_on_duplicate_identity(tmp_path: Path) -> None:
    row = freeze_run(tmp_path, "task-a", "STRUCTURED_PRIOR", "1")
    index = tmp_path / "run_index.json"
    write_json(index, [row, row])

    result = run_aggregator(index, tmp_path / "metrics")

    assert result.returncode == 1
    assert "duplicate run identity" in result.stdout


@pytest.mark.parametrize("target", ["bundle", "ledger", "manifest"])
def test_aggregator_fails_closed_on_tampered_artifact(tmp_path: Path, target: str) -> None:
    row = freeze_run(tmp_path, "task-a", "STRUCTURED_PRIOR", "1")
    path = Path(row[target])
    payload = json.loads(path.read_text(encoding="utf-8"))
    if target == "bundle":
        payload["objective"] = "Changed after freeze."
    elif target == "ledger":
        payload["cards"][0]["evidence_count"] = 99
    else:
        payload["card_bundle_hash"] = "sha256:" + "0" * 64
    write_json(path, payload)
    index = tmp_path / "run_index.json"
    write_json(index, [row])

    result = run_aggregator(index, tmp_path / "metrics")

    assert result.returncode == 1
    assert '"status": "failed"' in result.stdout


def test_require_matched_rejects_missing_comparison_block(tmp_path: Path) -> None:
    index = tmp_path / "run_index.json"
    write_json(index, [freeze_run(tmp_path, "task-a", "STRUCTURED_PRIOR", "1")])

    result = run_aggregator(index, tmp_path / "metrics", "--require-matched")

    assert result.returncode == 1
    assert "unmatched task/seed blocks" in result.stdout
