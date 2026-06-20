#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

from scripts.evaluate_agent_brief_quality import score_brief


def write_task(root: Path, brief: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "agent_brief.md").write_text(brief, encoding="utf-8")
    (root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v1",
                "evidence_cards": [],
                "route_clusters": [],
                "claim_boundaries": [],
                "task_context": {},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def write_task_with_policy(root: Path, brief: str, policy_ir: dict[str, object]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "agent_brief.md").write_text(brief, encoding="utf-8")
    (root / "policy_ir.json").write_text(
        json.dumps(policy_ir, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def route_execution_contract(mode: str = "artifact_backed_experiment") -> dict[str, object]:
    artifacts = {
        "artifact_backed_experiment": ["implementation_trace.md", "validation_report.json", "result_summary.json"],
        "model_backed_reasoning": ["model_config.json", "raw_model_outputs.jsonl", "parse_report.json"],
    }.get(mode, ["implementation_trace.md", "validation_report.json"])
    shortcuts = ["Do not claim the route was executed unless the required artifacts exist."]
    if mode == "model_backed_reasoning":
        shortcuts.append("Do not replace required model-backed reasoning with deterministic keyword or regex rules without a downgrade record.")
    return {
        "contract_version": "egab.route_execution_contract.v1",
        "required_execution_mode": mode,
        "required_artifacts": artifacts,
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": [
                "original_required_execution_mode",
                "proxy_execution_mode",
                "downgrade_reason",
            ],
        },
        "forbidden_shortcuts": shortcuts,
    }


def task_execution_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.task_execution_contract.v1",
        "status": "ok",
        "indexing_contracts": [
            {
                "scope": "visible_step_index",
                "basis": "0-based",
                "must_preserve_exact_basis": True,
                "evidence": "Visible history uses 0-based step indices.",
            }
        ],
        "field_preservation_contracts": [
            {
                "scope": "history_message",
                "required_fields": ["role", "name"],
                "must_preserve": True,
                "evidence": "Preserve role and name fields from the visible history.",
            }
        ],
        "output_contracts": [
            {
                "scope": "candidate_output",
                "required_fields": ["current_step", "current_agent"],
                "evidence": "Output current_step and current_agent.",
            }
        ],
        "valid_value_contracts": [
            {
                "scope": "step_agent_pair",
                "fields": ["step", "agent"],
                "valid_pairs": [{"step": 0, "agent": "Excel_Expert"}, {"step": 1, "agent": "Plot_Expert"}],
                "must_choose_agent_from_same_step": True,
            }
        ],
        "forbidden_drift": ["Do not change index basis or collapse name into role."],
        "brief_must_include": ["0-based", "role", "name", "valid step-agent pairs"],
    }


def test_future_repair_boundary_fails_when_completed_run_boundary_missing(tmp_path: Path) -> None:
    write_task(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "## Future-only outcome repairs",
                "",
                "- compare_control_winner_route_for_future_policy: Use the control winner route.",
                "",
            ]
        ),
    )

    payload = score_brief(tmp_path, 0.85)

    assert payload["checks"]["future_repair_boundary"] is False
    assert "future_repair_boundary" in payload["mandatory_missing_checks"]


def test_future_repair_boundary_passes_with_future_only_completed_run_guard(tmp_path: Path) -> None:
    write_task(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "## Future-only outcome repairs",
                "",
                "- compare_control_winner_route_for_future_policy: Audit route choice for the next run only. "
                "Boundary: Apply only to future EGAB artifacts; do not recompile treatment artifacts for completed runs.",
                "",
            ]
        ),
    )

    payload = score_brief(tmp_path, 0.85)

    assert payload["checks"]["future_repair_boundary"] is True
    assert "future_repair_boundary" not in payload["mandatory_missing_checks"]


def test_brief_quality_rejects_primary_route_without_transferable_mechanism_evidence(tmp_path: Path) -> None:
    write_task_with_policy(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "Machine-readable route policy: `policy_ir.json`.",
                "",
                "## Task objective",
                "",
                "Task: improve the benchmark.",
                "",
                "## Strong route plan",
                "",
                "### Primary route",
                "",
                "1. First implement: change the model with one minimal patch. Evidence IDs: E_ROUTE.",
                "   - Allowed edit surface: model.",
                "   - Do not edit: data, evaluator.",
                "   - Budget/resource guard: 20 rounds.",
                "   - Metric/success guard: accuracy, higher is better.",
                "   - Context fit: unseen supervised benchmark.",
                "   - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.",
                "   - Pivot rule: If invalid or worse, pivot to the next distinct route.",
                "   - Risk control: avoid leakage.",
                "   - Claim boundary: Evidence supports route priority only, not endpoint superiority.",
                "",
                "## Execution contract",
                "",
                "- Required execution mode: `artifact_backed_experiment`.",
                "- Required artifacts: implementation_trace.md, validation_report.json, result_summary.json.",
                "- Downgrade rule: do not substitute a weaker proxy as the same route; new route label required=True; allowed_without_review=False.",
                "- Forbidden shortcut: Do not claim the route was executed unless the required artifacts exist.",
                "",
                "## Mandatory constraints",
                "",
                "- Machine-readable route policy: `policy_ir.json` is authoritative.",
                "- Evidence supports route priority only, not endpoint superiority.",
                "- Diagnose and pivot under the same budget.",
                "",
            ]
        ),
        {
            "contract_version": "egab.policy_ir.v1",
            "evidence_cards": [{"evidence_id": "E_ROUTE"}],
            "route_clusters": [
                {
                    "rank": 1,
                    "family": "keyword_only_route",
                    "label": "Keyword only route",
                    "mechanisms": ["task_specific_mechanism"],
                    "mechanism_evidence": [
                        {
                            "mechanism": "task_specific_mechanism",
                            "support_level": "keyword_overlap",
                            "evidence": ["task words overlap route words"],
                        }
                    ],
                    "supporting_evidence_ids": ["E_ROUTE"],
                    "execution_contract": route_execution_contract(),
                }
            ],
            "task_context": {
                "allowed_edits": ["model"],
                "forbidden_edits": ["data", "evaluator"],
                "budget": "20 rounds",
                "metric": "accuracy, higher is better",
                "benchmark": "unseen supervised benchmark",
            },
            "pivot_rules": ["If invalid or worse, pivot to the next distinct route."],
            "known_failure_modes": ["leakage"],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
        },
    )

    payload = score_brief(tmp_path, 0.85)

    assert payload["checks"]["route_mechanism_transfer"] is False
    assert payload["checks"]["route_mechanism_anchor"] is False
    assert "route_mechanism_transfer" in payload["mandatory_missing_checks"]
    assert "route_mechanism_anchor" in payload["mandatory_missing_checks"]
    assert payload["first_route_contract"]["required_mechanisms"] == ["task_specific_mechanism"]


def test_brief_quality_rejects_task_execution_contract_drift(tmp_path: Path) -> None:
    write_task_with_policy(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "Machine-readable route policy: `policy_ir.json`.",
                "",
                "## Task Execution Contract Appendix",
                "",
                "- Use 1-based visible step index.",
                "- Preserve role only.",
                "- Output current_step and current_agent.",
                "",
            ]
        ),
        {
            "contract_version": "egab.policy_ir.v1",
            "evidence_cards": [],
            "route_clusters": [],
            "claim_boundaries": [],
            "task_context": {},
            "task_execution_contract": task_execution_contract(),
        },
    )

    payload = score_brief(tmp_path, 0.0)

    assert payload["checks"]["task_execution_contract_preserved"] is False
    assert "task_execution_contract_preserved" in payload["mandatory_missing_checks"]
    errors = payload["first_route_contract"]["task_execution_contract_errors"]
    assert any("0-based" in error and "1-based" in error for error in errors)
    assert any("name" in error for error in errors)


def test_brief_quality_accepts_task_execution_contract_preservation(tmp_path: Path) -> None:
    write_task_with_policy(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "Machine-readable route policy: `policy_ir.json`.",
                "",
                "## Task Execution Contract Appendix",
                "",
                "- `visible_step_index` must stay `0-based`; do not convert it to 1-based.",
                "- Preserve fields `role`, `name`; do not collapse them into generic labels.",
                "- Output fields: `current_step`, `current_agent`.",
                "- Valid step-agent pairs: 0:Excel_Expert; 1:Plot_Expert.",
                "",
            ]
        ),
        {
            "contract_version": "egab.policy_ir.v1",
            "evidence_cards": [],
            "route_clusters": [],
            "claim_boundaries": [],
            "task_context": {},
            "task_execution_contract": task_execution_contract(),
        },
    )

    payload = score_brief(tmp_path, 0.0)

    assert payload["checks"]["task_execution_contract_preserved"] is True
    assert "task_execution_contract_preserved" not in payload["mandatory_missing_checks"]


def test_brief_quality_accepts_primary_route_with_transferable_mechanism_anchor(tmp_path: Path) -> None:
    write_task_with_policy(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "Machine-readable route policy: `policy_ir.json`.",
                "",
                "## Task objective",
                "",
                "Task: improve the benchmark.",
                "",
                "## Strong route plan",
                "",
                "### Primary route",
                "",
                "1. First implement: change the optimizer schedule with one minimal patch. Evidence IDs: E_ROUTE.",
                "   - Allowed edit surface: optimizer.",
                "   - Do not edit: data, evaluator.",
                "   - Budget/resource guard: 20 rounds.",
                "   - Metric/success guard: accuracy, higher is better.",
                "   - Context fit: unseen supervised benchmark.",
                "   - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.",
                "   - Pivot rule: If invalid or worse, pivot to the next distinct route.",
                "   - Risk control: avoid leakage.",
                "   - Claim boundary: Evidence supports route priority only, not endpoint superiority.",
                "",
                "## Execution contract",
                "",
                "- Required execution mode: `artifact_backed_experiment`.",
                "- Required artifacts: implementation_trace.md, validation_report.json, result_summary.json.",
                "- Downgrade rule: do not substitute a weaker proxy as the same route; new route label required=True; allowed_without_review=False.",
                "- Forbidden shortcut: Do not claim the route was executed unless the required artifacts exist.",
                "",
                "## Mandatory constraints",
                "",
                "- Machine-readable route policy: `policy_ir.json` is authoritative.",
                "- Evidence supports route priority only, not endpoint superiority.",
                "- Diagnose and pivot under the same budget.",
                "",
            ]
        ),
        {
            "contract_version": "egab.policy_ir.v1",
            "evidence_cards": [{"evidence_id": "E_ROUTE"}],
            "route_clusters": [
                {
                    "rank": 1,
                    "family": "optimizer_schedule",
                    "label": "Optimizer schedule",
                    "mechanisms": ["optimizer_or_schedule"],
                    "mechanism_evidence": [
                        {
                            "mechanism": "optimizer_or_schedule",
                            "support_level": "explicit_route_family_spec",
                            "evidence": ["optimizer schedule changes alter convergence under fixed budget"],
                        }
                    ],
                    "supporting_evidence_ids": ["E_ROUTE"],
                    "execution_contract": route_execution_contract(),
                }
            ],
            "task_context": {
                "allowed_edits": ["optimizer"],
                "forbidden_edits": ["data", "evaluator"],
                "budget": "20 rounds",
                "metric": "accuracy, higher is better",
                "benchmark": "unseen supervised benchmark",
            },
            "pivot_rules": ["If invalid or worse, pivot to the next distinct route."],
            "known_failure_modes": ["leakage"],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
        },
    )

    payload = score_brief(tmp_path, 0.85)

    assert payload["checks"]["route_mechanism_transfer"] is True
    assert payload["checks"]["route_mechanism_anchor"] is True
    assert "route_mechanism_transfer" not in payload["mandatory_missing_checks"]
    assert "route_mechanism_anchor" not in payload["mandatory_missing_checks"]
    assert "optimizer_or_schedule" in payload["first_route_contract"]["required_mechanisms"]


def test_brief_quality_rejects_primary_route_without_execution_contract(tmp_path: Path) -> None:
    policy_ir = {
        "contract_version": "egab.policy_ir.v1",
        "evidence_cards": [{"evidence_id": "E_ROUTE"}],
        "route_clusters": [
            {
                "rank": 1,
                "family": "model_backed_route",
                "label": "Model-backed route",
                "mechanisms": ["prompt_reasoning_strategy"],
                "mechanism_evidence": [
                    {
                        "mechanism": "prompt_reasoning_strategy",
                        "support_level": "explicit_route_family_spec",
                        "evidence": ["prompted reasoning changes route behavior"],
                    }
                ],
                "supporting_evidence_ids": ["E_ROUTE"],
            }
        ],
        "task_context": {
            "allowed_edits": ["prompt"],
            "forbidden_edits": ["data", "evaluator"],
            "budget": "20 rounds",
            "metric": "accuracy, higher is better",
            "benchmark": "prompt benchmark",
        },
        "pivot_rules": ["If invalid or worse, pivot to the next distinct route."],
        "known_failure_modes": ["leakage"],
        "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
    }
    write_task_with_policy(
        tmp_path,
        "\n".join(
            [
                "# Agent Brief",
                "",
                "Machine-readable route policy: `policy_ir.json`.",
                "",
                "## Task objective",
                "",
                "Task: improve the benchmark.",
                "",
                "## Strong route plan",
                "",
                "### Primary route",
                "",
                "1. First implement: change the prompt reasoning strategy with one minimal patch. Evidence IDs: E_ROUTE.",
                "   - Allowed edit surface: prompt.",
                "   - Do not edit: data, evaluator.",
                "   - Budget/resource guard: 20 rounds.",
                "   - Metric/success guard: accuracy, higher is better.",
                "   - Context fit: prompt benchmark.",
                "   - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.",
                "   - Pivot rule: If invalid or worse, pivot to the next distinct route.",
                "   - Risk control: avoid leakage.",
                "   - Claim boundary: Evidence supports route priority only, not endpoint superiority.",
                "",
            ]
        ),
        policy_ir,
    )

    payload = score_brief(tmp_path, 0.85)

    assert payload["checks"]["route_execution_contract"] is False
    assert "route_execution_contract" in payload["mandatory_missing_checks"]
