#!/usr/bin/env python3

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

from scripts.build_ekb import EKB, build_ekb


ROOT = Path(__file__).resolve().parents[1]


def policy_ir_with_mechanism_card() -> dict[str, object]:
    return {
        "contract_version": "egab.policy_ir.v1",
        "task": "Improve a benchmark.",
        "evidence_cards": [
            {
                "evidence_id": "E1",
                "evidence_type": "support",
                "source": "arxiv",
                "title": "Optimizer route evidence",
            }
        ],
        "evidence_mechanism_cards": [
            {
                "contract_version": "egab.evidence_mechanism_card.v1",
                "evidence_id": "E1",
                "evidence_type": "support",
                "source": "arxiv",
                "title": "Optimizer route evidence",
                "source_kind": "scholarly",
                "route_families": ["optimizer_schedule"],
                "mechanisms": ["optimizer_or_schedule"],
                "mechanism_evidence": [
                    {
                        "mechanism": "optimizer_or_schedule",
                        "support_level": "field_inferred",
                        "evidence": [{"source": "evidence.abstract", "snippet": "optimizer schedule"}],
                    }
                ],
                "applicability_conditions": ["Metric, budget, and edit surface match."],
                "metric_hypothesis": "Test whether optimizer_or_schedule changes the declared metric.",
                "edit_surface_hint": "train.py optimizer settings",
                "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
                "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
            }
        ],
        "route_evidence_mechanism_bindings": [
            {
                "contract_version": "egab.route_evidence_mechanism_binding.v1",
                "route_id": "optimizer_schedule_0",
                "rank": 1,
                "family": "optimizer_schedule",
                "label": "Optimizer schedule",
                "supporting_evidence_ids": ["E1"],
                "route_mechanisms": ["optimizer_or_schedule"],
                "linked_mechanisms": ["optimizer_or_schedule"],
                "evidence_links": [
                    {
                        "evidence_id": "E1",
                        "status": "linked",
                        "mechanisms": ["optimizer_or_schedule"],
                        "matched_route_mechanisms": ["optimizer_or_schedule"],
                        "metric_hypothesis": "Test whether optimizer_or_schedule changes the declared metric.",
                        "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
                    }
                ],
                "status": "ok",
                "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
            }
        ],
        "route_clusters": [
            {
                "route_id": "optimizer_schedule_0",
                "family": "optimizer_schedule",
                "label": "Optimizer schedule",
                "rank": 1,
                "score": 0.9,
                "supporting_evidence_ids": ["E1"],
                "mechanisms": ["optimizer_or_schedule"],
                "mechanism_evidence": [
                    {
                        "mechanism": "optimizer_or_schedule",
                        "support_level": "explicit_route_family_spec",
                        "evidence": ["optimizer schedule"],
                    }
                ],
            }
        ],
        "operational_first_patch": {
            "contract_version": "egab.operational_first_patch.v1",
            "route_family": "optimizer_schedule",
            "route_label": "Optimizer schedule",
            "supporting_evidence_ids": ["E1"],
            "expected_artifact_parts": ["task-specific implementation patch"],
            "prediction_fields": ["metric_value"],
            "prediction_unit": "score",
            "split_names": ["validation"],
            "evidence_actions": [{"evidence_id": "E1", "action": "Test one optimizer schedule change."}],
            "recipe_steps": ["Modify one optimizer schedule setting.", "Validate the metric under the same budget."],
            "scope_guard": "Test one minimal, reversible candidate; do not combine it with unrelated mechanisms.",
            "claim_boundary": "Operational first patch is a route-fit prior, not endpoint evidence.",
        },
        "review_actions": {},
        "pivot_rules": [],
        "avoid_list": [],
        "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
        "abstention": {"no_strong_route_available": True, "reason": "test"},
    }


def test_build_ekb_persists_evidence_mechanism_cards(tmp_path):
    policy_ir = policy_ir_with_mechanism_card()
    db_path = tmp_path / "ekb.db"

    build_ekb(db_path, policy_ir, {})

    with sqlite3.connect(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM evidence_mechanism_cards").fetchone()[0]
        binding_count = conn.execute("SELECT COUNT(*) FROM route_evidence_mechanism_bindings").fetchone()[0]
        operational_count = conn.execute("SELECT COUNT(*) FROM operational_first_patch").fetchone()[0]
    assert count == 1
    assert binding_count == 1
    assert operational_count == 1
    with EKB(db_path) as ekb:
        assert ekb.summary()["evidence_mechanism_card_count"] == 1
        assert ekb.summary()["route_evidence_mechanism_binding_count"] == 1
        assert ekb.summary()["operational_first_patch_count"] == 1
        card = ekb.get_evidence_mechanism_card("E1")
        cards = ekb.list_evidence_mechanism_cards()
        route_bindings = ekb.get_route_evidence_mechanism_bindings("optimizer_schedule_0")
        route_quality = ekb.get_route_binding_quality("optimizer_schedule_0")
        operational_plan = ekb.get_operational_first_patch()
    assert card is not None
    assert card["mechanisms_json"] == ["optimizer_or_schedule"]
    assert card["applicability_conditions_json"] == ["Metric, budget, and edit surface match."]
    assert cards[0]["mechanisms_json"] == ["optimizer_or_schedule"]
    assert route_bindings[0]["matched_mechanisms_json"] == ["optimizer_or_schedule"]
    assert route_quality["status"] == "ok"
    assert route_quality["score"] == 1.0
    assert route_quality["matched_link_count"] == 1
    assert route_quality["repair_actions"] == []
    assert operational_plan["route_family"] == "optimizer_schedule"
    assert operational_plan["supporting_evidence_ids_json"] == ["E1"]
    assert operational_plan["recipe_steps_json"] == ["Modify one optimizer schedule setting.", "Validate the metric under the same budget."]


def test_build_ekb_rebuild_is_idempotent(tmp_path):
    policy_ir = policy_ir_with_mechanism_card()
    db_path = tmp_path / "ekb.db"

    build_ekb(db_path, policy_ir, {})
    build_ekb(db_path, policy_ir, {})

    with sqlite3.connect(db_path) as conn:
        counts = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in [
                "evidence_cards",
                "route_clusters",
                "mechanism_evidence",
                "evidence_mechanism_cards",
                "route_evidence_mechanism_bindings",
                "operational_first_patch",
                "claim_boundaries",
            ]
        }

    assert counts == {
        "evidence_cards": 1,
        "route_clusters": 1,
        "mechanism_evidence": 1,
        "evidence_mechanism_cards": 1,
        "route_evidence_mechanism_bindings": 1,
        "operational_first_patch": 1,
        "claim_boundaries": 1,
    }


def test_build_ekb_query_exports_evidence_mechanism_cards(tmp_path):
    policy_ir = policy_ir_with_mechanism_card()
    db_path = tmp_path / "ekb.db"

    build_ekb(db_path, policy_ir, {})

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/build_ekb.py",
            "query",
            str(db_path),
            "--evidence-mechanisms",
            "E1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=ROOT,
    )
    assert completed.returncode == 0, completed.stderr
    assert "optimizer_or_schedule" in completed.stdout

    route_completed = subprocess.run(
        [
            sys.executable,
            "scripts/build_ekb.py",
            "query",
            str(db_path),
            "--route-mechanisms",
            "optimizer_schedule_0",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=ROOT,
    )
    assert route_completed.returncode == 0, route_completed.stderr
    assert "optimizer_or_schedule" in route_completed.stdout

    quality_completed = subprocess.run(
        [
            sys.executable,
            "scripts/build_ekb.py",
            "query",
            str(db_path),
            "--route-binding-quality",
            "optimizer_schedule_0",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=ROOT,
    )
    assert quality_completed.returncode == 0, quality_completed.stderr
    assert "\"status\": \"ok\"" in quality_completed.stdout
    assert "\"matched_link_count\": 1" in quality_completed.stdout


def test_build_ekb_route_binding_quality_recommends_repairs_for_weak_links(tmp_path):
    policy_ir = policy_ir_with_mechanism_card()
    binding = policy_ir["route_evidence_mechanism_bindings"][0]
    binding["evidence_links"][0]["matched_route_mechanisms"] = []
    db_path = tmp_path / "ekb.db"

    build_ekb(db_path, policy_ir, {})

    with EKB(db_path) as ekb:
        quality = ekb.get_route_binding_quality("optimizer_schedule_0")

    assert quality["status"] == "weak"
    assert quality["repair_actions"]
    assert any(action["action"] == "align_route_and_evidence_mechanisms" for action in quality["repair_actions"])
