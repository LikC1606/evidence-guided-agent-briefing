#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.config_validation import load_missing_check_registry, load_repair_templates, validate_repair_templates

ROOT = Path(__file__).resolve().parents[1]


def test_shared_registry_validation_rejects_empty_and_duplicate_keys(tmp_path: Path) -> None:
    registry_path = tmp_path / "missing_check_registry.json"
    registry_path.write_text(
        json.dumps({"recommended_repair_template_keys": ["task_relevance", "", "task_relevance"]}),
        encoding="utf-8",
    )

    payload = load_missing_check_registry(registry_path)

    assert payload["status"] == "failed"
    assert payload["recommended_key_count"] == 3
    assert payload["recommended_keys"] == ["task_relevance", "", "task_relevance"]
    assert "empty recommended repair template key" in payload["findings"]
    assert "duplicate recommended repair template key: task_relevance" in payload["findings"]


def test_shared_repair_template_validation_uses_registry_findings(tmp_path: Path) -> None:
    registry_path = tmp_path / "missing_check_registry.json"
    registry_path.write_text(
        json.dumps({"recommended_repair_template_keys": ["task_relevance", "", "task_relevance"]}),
        encoding="utf-8",
    )
    templates_path = tmp_path / "repair_templates.json"
    templates_path.write_text(
        json.dumps({"task_relevance": "Template: relevance guidance."}),
        encoding="utf-8",
    )

    payload = validate_repair_templates(templates_path, registry_path)

    assert payload["status"] == "failed"
    assert payload["template_count"] == 1
    assert "empty recommended repair template key" in payload["findings"]
    assert "duplicate recommended repair template key: task_relevance" in payload["findings"]


def test_default_repair_templates_cover_actionable_route_step() -> None:
    payload = validate_repair_templates(
        ROOT / "configs" / "repair_templates.json",
        ROOT / "configs" / "missing_check_registry.json",
    )

    assert payload["status"] == "ok"
    assert "missing recommended template key: actionable_route_step" not in payload["warnings"]
    assert "missing recommended template key: route_budget_guard" not in payload["warnings"]
    assert "missing recommended template key: route_claim_boundary" not in payload["warnings"]
    assert "missing recommended template key: route_context_fit" not in payload["warnings"]
    assert "missing recommended template key: route_edit_surface_link" not in payload["warnings"]
    assert "missing recommended template key: route_evidence_link" not in payload["warnings"]
    assert "missing recommended template key: route_forbidden_surface_guard" not in payload["warnings"]
    assert "missing recommended template key: route_metric_guard" not in payload["warnings"]
    assert "missing recommended template key: route_pivot_rule" not in payload["warnings"]
    assert "missing recommended template key: route_risk_control" not in payload["warnings"]
    assert "missing recommended template key: route_scope_guard" not in payload["warnings"]
    assert "missing recommended template key: first_route_item_present" not in payload["warnings"]

    registry = load_missing_check_registry(ROOT / "configs" / "missing_check_registry.json")
    assert "actionable_route_step" in registry["recommended_keys"]
    assert "first_route_item_present" in registry["recommended_keys"]
    assert "route_budget_guard" in registry["recommended_keys"]
    assert "route_claim_boundary" in registry["recommended_keys"]
    assert "route_context_fit" in registry["recommended_keys"]
    assert "route_edit_surface_link" in registry["recommended_keys"]
    assert "route_evidence_link" in registry["recommended_keys"]
    assert "route_forbidden_surface_guard" in registry["recommended_keys"]
    assert "route_metric_guard" in registry["recommended_keys"]
    assert "route_pivot_rule" in registry["recommended_keys"]
    assert "route_risk_control" in registry["recommended_keys"]
    assert "route_scope_guard" in registry["recommended_keys"]


def test_default_route_repair_templates_are_first_route_local() -> None:
    payload = load_repair_templates(ROOT / "configs" / "repair_templates.json")

    templates = payload["templates"]
    route_local_keys = [
        "actionable_route_step",
        "route_budget_guard",
        "route_claim_boundary",
        "route_context_fit",
        "route_edit_surface_link",
        "route_evidence_link",
        "route_forbidden_surface_guard",
        "route_metric_guard",
        "route_pivot_rule",
        "route_risk_control",
        "route_scope_guard",
    ]
    for key in route_local_keys:
        assert "first route item" in templates[key]
    assert "required primary-route supporting evidence IDs" in templates["route_evidence_link"]
    assert "required policy pivot condition" in templates["route_pivot_rule"]
    assert "required policy claim boundary" in templates["route_claim_boundary"]
