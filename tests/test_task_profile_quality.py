#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.evaluate_task_profile_quality import score_profile


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_profile_bundle(root: Path, *, route_mechanisms: list[str], route_mechanism_evidence: list[dict[str, object]]) -> None:
    profile = {
        "contract_version": "egab.task_profile.v1",
        "objective": "Improve an unseen fixed-budget benchmark.",
        "benchmark": "",
        "execution_mode": "supervised_modeling",
        "domain_pack": "dynamic_task_derived",
        "metric": "accuracy",
        "metric_direction": "higher",
        "budget": "",
        "profile_confidence": "high",
        "allowed_edits": ["model", "optimizer"],
        "forbidden_edits": ["data split", "evaluator"],
        "field_sources": {
            "execution_mode": "task_context",
            "domain_pack": "task_context",
        },
        "missing_core_fields": [],
        "repair_actions": [],
        "local_contract_count": 3,
    }
    repair = {
        "status": "ok",
        "missing_core_fields": [],
        "blocking_fields_for_verified_policy": [],
    }
    task_contract = {
        "contract_version": "egab.task_contract.v1",
        "status": "ok",
        "objective": profile["objective"],
        "benchmark": "",
        "metric": profile["metric"],
        "metric_direction": profile["metric_direction"],
        "budget": "",
        "allowed_edits": profile["allowed_edits"],
        "forbidden_edits": profile["forbidden_edits"],
        "execution_mode": profile["execution_mode"],
        "domain_pack": profile["domain_pack"],
        "valid_run_contract": {
            "must_optimize_declared_metric": True,
            "must_preserve_budget": False,
            "must_stay_within_allowed_edits": True,
            "must_avoid_forbidden_edits": True,
            "must_report_invalid_runs": True,
        },
        "pivot_contract": {
            "pivot_on": ["invalid_candidate", "no_equal_budget_improvement"],
            "do_not_repeat_failed_mechanism_without_new_evidence": True,
        },
        "missing_core_fields": [],
        "blocking_fields_for_verified_policy": [],
    }
    selected_family = "keyword_only_route"
    mechanism_audit = {
        "contract_version": "egab.mechanism_audit.v1",
        "status": "ok",
        "route_count": 4,
        "canonical_route_count": 3,
        "task_specific_route_count": 1,
        "canonical_coverage": 0.75,
        "task_specific_ratio": 0.25,
        "families": [
            {
                "family": selected_family,
                "mechanisms": route_mechanisms,
                "evidence": route_mechanism_evidence,
            },
            {
                "family": "canonical_route_a",
                "mechanisms": ["regularization"],
                "evidence": [{"mechanism": "regularization", "support_level": "explicit_route_family_spec"}],
            },
            {
                "family": "canonical_route_b",
                "mechanisms": ["optimization"],
                "evidence": [{"mechanism": "optimization", "support_level": "explicit_route_family_spec"}],
            },
            {
                "family": "canonical_route_c",
                "mechanisms": ["calibration"],
                "evidence": [{"mechanism": "calibration", "support_level": "explicit_route_family_spec"}],
            },
        ],
    }
    policy_ir = {
        "task_profile": profile,
        "task_contract": task_contract,
        "task_context_repair": repair,
        "evidence_cards": [
            {
                "evidence_id": "E_OPT",
                "evidence_type": "support",
                "source": "arxiv",
                "title": "Optimizer schedule evidence",
            }
        ],
        "evidence_mechanism_cards": [
            {
                "contract_version": "egab.evidence_mechanism_card.v1",
                "evidence_id": "E_OPT",
                "evidence_type": "support",
                "source": "arxiv",
                "title": "Optimizer schedule evidence",
                "source_kind": "scholarly",
                "route_families": [selected_family],
                "mechanisms": route_mechanisms,
                "mechanism_evidence": route_mechanism_evidence,
                "applicability_conditions": ["Metric remains: accuracy"],
                "metric_hypothesis": "Test whether the mechanism changes accuracy in the higher direction under the task contract.",
                "edit_surface_hint": "model, optimizer",
                "failure_conditions": ["Pivot if equal-budget benchmark feedback is invalid, neutral, or negative for this mechanism."],
                "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
            }
        ],
        "route_taxonomy": {
            "mode": "dynamic_task_derived",
            "lm_domain_pack_used": False,
        },
        "route_clusters": [
            {
                "family": selected_family,
                "supporting_evidence_ids": ["E_OPT"],
                "mechanisms": route_mechanisms,
                "mechanism_evidence": route_mechanism_evidence,
            }
        ],
        "mechanism_audit": mechanism_audit,
    }
    policy_ir["route_evidence_mechanism_bindings"] = [
        {
            "contract_version": "egab.route_evidence_mechanism_binding.v1",
            "route_id": f"{selected_family}_0",
            "rank": 1,
            "family": selected_family,
            "label": "Keyword only route",
            "supporting_evidence_ids": ["E_OPT"],
            "route_mechanisms": route_mechanisms,
            "linked_mechanisms": route_mechanisms,
            "evidence_links": [
                {
                    "evidence_id": "E_OPT",
                    "status": "linked",
                    "mechanisms": route_mechanisms,
                    "matched_route_mechanisms": route_mechanisms,
                    "metric_hypothesis": "Test whether the mechanism changes accuracy in the higher direction under the task contract.",
                    "failure_conditions": ["Pivot if equal-budget benchmark feedback is invalid, neutral, or negative for this mechanism."],
                }
            ],
            "status": "ok" if route_mechanisms != ["task_specific_mechanism"] else "needs_review",
            "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
        }
    ]
    write_json(root / "task_profile.json", profile)
    write_json(root / "task_contract.json", task_contract)
    write_json(root / "task_context_repair.json", repair)
    write_json(root / "evidence_mechanism_cards.json", policy_ir["evidence_mechanism_cards"])
    write_json(root / "route_evidence_mechanism_bindings.json", policy_ir["route_evidence_mechanism_bindings"])
    write_json(root / "policy_ir.json", policy_ir)


def test_task_profile_quality_rejects_selected_task_specific_only_route(tmp_path: Path) -> None:
    write_profile_bundle(
        tmp_path,
        route_mechanisms=["task_specific_mechanism"],
        route_mechanism_evidence=[
            {
                "mechanism": "task_specific_mechanism",
                "support_level": "keyword_overlap",
                "evidence": ["task words overlapped route words"],
            }
        ],
    )

    payload = score_profile(tmp_path, pass_threshold=0.85)

    assert payload["checks"]["mechanism_canonical_route_coverage_ok"] is True
    assert payload["checks"]["selected_routes_have_transferable_mechanisms"] is False
    assert payload["checks"]["selected_evidence_have_mechanism_cards"] is False
    assert "selected_routes_have_transferable_mechanisms" in payload["mandatory_missing_checks"]


def test_task_profile_quality_accepts_selected_route_with_transferable_mechanism(tmp_path: Path) -> None:
    write_profile_bundle(
        tmp_path,
        route_mechanisms=["optimization"],
        route_mechanism_evidence=[
            {
                "mechanism": "optimization",
                "support_level": "explicit_route_family_spec",
                "evidence": ["optimizer schedule changes alter convergence under fixed budget"],
            }
        ],
    )

    payload = score_profile(tmp_path, pass_threshold=0.85)

    assert payload["checks"]["selected_routes_have_transferable_mechanisms"] is True
    assert payload["checks"]["selected_evidence_have_mechanism_cards"] is True
    assert payload["checks"]["route_evidence_mechanism_bindings_cover_routes"] is True
    assert payload["checks"]["route_evidence_mechanism_binding_quality_ok"] is True
    assert payload["route_evidence_mechanism_binding_quality"]["status"] == "ok"
    assert payload["mandatory_missing_checks"] == []
    assert payload["passed"] is True


def test_task_profile_quality_rejects_route_binding_without_mechanism_overlap(tmp_path: Path) -> None:
    write_profile_bundle(
        tmp_path,
        route_mechanisms=["optimization"],
        route_mechanism_evidence=[
            {
                "mechanism": "optimization",
                "support_level": "explicit_route_family_spec",
                "evidence": ["optimizer schedule changes alter convergence under fixed budget"],
            }
        ],
    )
    policy_ir = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    binding = policy_ir["route_evidence_mechanism_bindings"][0]
    binding["linked_mechanisms"] = ["feature_representation"]
    binding["evidence_links"][0]["mechanisms"] = ["feature_representation"]
    binding["evidence_links"][0]["matched_route_mechanisms"] = []
    write_json(tmp_path / "policy_ir.json", policy_ir)
    write_json(tmp_path / "route_evidence_mechanism_bindings.json", policy_ir["route_evidence_mechanism_bindings"])

    payload = score_profile(tmp_path, pass_threshold=0.85)

    assert payload["checks"]["route_evidence_mechanism_bindings_cover_routes"] is True
    assert payload["checks"]["route_evidence_mechanism_binding_quality_ok"] is False
    quality = payload["route_evidence_mechanism_binding_quality"]
    assert quality["status"] == "failed"
    assert quality["failed_route_count"] == 1
    assert any("do not overlap" in failure for failure in quality["routes"][0]["failures"])
    assert quality["repair_action_count"] >= 1
    assert any(
        action["action"] == "align_route_and_evidence_mechanisms"
        for action in quality["routes"][0]["repair_actions"]
    )
    assert "route_evidence_mechanism_binding_quality_ok" in payload["mandatory_missing_checks"]


def test_task_profile_quality_rejects_task_specific_only_route_binding(tmp_path: Path) -> None:
    write_profile_bundle(
        tmp_path,
        route_mechanisms=["task_specific_mechanism"],
        route_mechanism_evidence=[
            {
                "mechanism": "task_specific_mechanism",
                "support_level": "keyword_overlap",
                "evidence": ["task words overlapped route words"],
            }
        ],
    )
    policy_ir = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    binding = policy_ir["route_evidence_mechanism_bindings"][0]
    binding["status"] = "ok"
    write_json(tmp_path / "policy_ir.json", policy_ir)
    write_json(tmp_path / "route_evidence_mechanism_bindings.json", policy_ir["route_evidence_mechanism_bindings"])

    payload = score_profile(tmp_path, pass_threshold=0.85)

    assert payload["checks"]["route_evidence_mechanism_binding_quality_ok"] is False
    quality = payload["route_evidence_mechanism_binding_quality"]
    assert quality["status"] == "failed"
    assert any("task_specific_mechanism" in failure for failure in quality["routes"][0]["failures"])
    assert any(
        action["action"] == "repair_or_demote_task_specific_route"
        for action in quality["routes"][0]["repair_actions"]
    )
    assert "route_evidence_mechanism_binding_quality_ok" in payload["mandatory_missing_checks"]


def test_task_profile_quality_rejects_missing_evidence_mechanism_cards(tmp_path: Path) -> None:
    write_profile_bundle(
        tmp_path,
        route_mechanisms=["optimization"],
        route_mechanism_evidence=[
            {
                "mechanism": "optimization",
                "support_level": "explicit_route_family_spec",
                "evidence": ["optimizer schedule changes alter convergence under fixed budget"],
            }
        ],
    )
    policy_ir = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    policy_ir["evidence_mechanism_cards"] = []
    write_json(tmp_path / "policy_ir.json", policy_ir)
    write_json(tmp_path / "evidence_mechanism_cards.json", [])

    payload = score_profile(tmp_path, pass_threshold=0.85)

    assert payload["checks"]["evidence_mechanism_cards_present"] is False
    assert payload["checks"]["selected_evidence_have_mechanism_cards"] is False
    assert "evidence_mechanism_cards_present" in payload["mandatory_missing_checks"]


def test_task_profile_quality_rejects_missing_route_evidence_mechanism_bindings(tmp_path: Path) -> None:
    write_profile_bundle(
        tmp_path,
        route_mechanisms=["optimization"],
        route_mechanism_evidence=[
            {
                "mechanism": "optimization",
                "support_level": "explicit_route_family_spec",
                "evidence": ["optimizer schedule changes alter convergence under fixed budget"],
            }
        ],
    )
    policy_ir = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    policy_ir["route_evidence_mechanism_bindings"] = []
    write_json(tmp_path / "policy_ir.json", policy_ir)
    write_json(tmp_path / "route_evidence_mechanism_bindings.json", [])

    payload = score_profile(tmp_path, pass_threshold=0.85)

    assert payload["checks"]["route_evidence_mechanism_bindings_present"] is False
    assert payload["checks"]["route_evidence_mechanism_bindings_cover_routes"] is False
    assert "route_evidence_mechanism_bindings_present" in payload["mandatory_missing_checks"]
