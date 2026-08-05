#!/usr/bin/env python3
"""Admit an EGAB-Lite task to a prospective positive-efficacy campaign."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.egab_lite_task_admission.v4"
MINIMUM_INDEPENDENT_SOURCE_FAMILIES = 5


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.expanduser().resolve().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _require_bool(payload: dict[str, Any], field: str, artifact: str) -> bool:
    value = payload.get(field)
    if type(value) is not bool:
        raise ValueError(f"{artifact}.{field} must be boolean")
    return value


def _task_id(payload: dict[str, Any], artifact: str) -> str:
    value = payload.get("task_id")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{artifact}.task_id must be non-empty")
    return value


def _sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def build_egab_lite_task_admission(
    *,
    prior_finalization: dict[str, Any],
    source_independence_audit: dict[str, Any],
    native_screen: dict[str, Any],
    open_action_audit: dict[str, Any] | None = None,
) -> dict[str, object]:
    """Combine treatment-blind pre-endpoint audits without defining candidates."""
    artifacts = {
        "prior_finalization": prior_finalization,
        "source_independence_audit": source_independence_audit,
        "native_screen": native_screen,
    }
    if open_action_audit is not None:
        artifacts["open_action_audit"] = open_action_audit
    task_ids = {_task_id(payload, name) for name, payload in artifacts.items()}
    if len(task_ids) != 1:
        raise ValueError("all EGAB-Lite admission artifacts must use the same task_id")
    task_id = next(iter(task_ids))

    source_family_count = source_independence_audit.get(
        "independent_source_family_count"
    )
    if type(source_family_count) is not int or source_family_count < 0:
        raise ValueError(
            "source_independence_audit.independent_source_family_count "
            "must be a non-negative integer"
        )

    checks = {
        "prior_finalization_admitted": (
            prior_finalization.get("status") == "admitted"
        ),
        "proposal_space_open": (
            prior_finalization.get("proposal_space") == "open"
        ),
        "prior_frozen_at_task_start": (
            prior_finalization.get("prior_timing") == "task_start_frozen"
        ),
        "online_prior_update_disabled": not _require_bool(
            prior_finalization,
            "online_prior_update",
            "prior_finalization",
        ),
        "no_target_leakage": not _require_bool(
            source_independence_audit,
            "target_leakage_detected",
            "source_independence_audit",
        ),
        "sufficient_independent_source_families": (
            source_family_count >= MINIMUM_INDEPENDENT_SOURCE_FAMILIES
        ),
        "external_task_relevant_evidence": (
            source_independence_audit.get("evidence_scope")
            == "external_task_relevant"
        ),
        "positive_efficacy_evidence_eligible": _require_bool(
            source_independence_audit,
            "positive_efficacy_eligible",
            "source_independence_audit",
        ),
        "source_audit_bound_to_finalized_reference_cases": (
            _sha256(prior_finalization.get("reference_cases_sha256"))
            and source_independence_audit.get("reference_cases_sha256")
            == prior_finalization.get("reference_cases_sha256")
        ),
        "native_screen_passed": native_screen.get("status") == "passed",
        "native_headroom_valid": _require_bool(
            native_screen, "native_headroom_valid", "native_screen"
        ),
        "native_round1_meaningful_progress": _require_bool(
            native_screen, "round1_meaningful_progress", "native_screen"
        ),
        "native_not_saturated_by_round1": not _require_bool(
            native_screen, "saturated_by_round1", "native_screen"
        ),
        "native_round1_runtime_within_budget": _require_bool(
            native_screen, "round1_runtime_within_budget", "native_screen"
        ),
        "round1_owner_endpoint_validated": _require_bool(
            native_screen, "round1_owner_endpoint_valid", "native_screen"
        ),
        "round1_hidden_feedback_withheld": not _require_bool(
            native_screen,
            "round1_hidden_feedback_revealed_to_agent",
            "native_screen",
        ),
        "treatment_outcomes_unseen": not _require_bool(
            native_screen, "treatment_outcomes_seen", "native_screen"
        ),
    }
    reason_by_check = {
        "prior_finalization_admitted": "prior_finalization_not_admitted",
        "proposal_space_open": "proposal_space_not_open",
        "prior_frozen_at_task_start": "prior_not_frozen_at_task_start",
        "online_prior_update_disabled": "online_prior_update_enabled",
        "no_target_leakage": "target_leakage_detected",
        "sufficient_independent_source_families": (
            "insufficient_independent_source_families"
        ),
        "external_task_relevant_evidence": "evidence_not_external_task_relevant",
        "positive_efficacy_evidence_eligible": (
            "source_evidence_not_positive_efficacy_eligible"
        ),
        "source_audit_bound_to_finalized_reference_cases": (
            "source_audit_reference_cases_mismatch"
        ),
        "native_screen_passed": "native_screen_not_passed",
        "native_headroom_valid": "native_headroom_not_demonstrated",
        "native_round1_meaningful_progress": (
            "native_round1_progress_not_demonstrated"
        ),
        "native_not_saturated_by_round1": "native_saturated_by_round1",
        "native_round1_runtime_within_budget": (
            "native_round1_runtime_budget_exceeded"
        ),
        "round1_owner_endpoint_validated": (
            "round1_owner_endpoint_not_validated"
        ),
        "round1_hidden_feedback_withheld": (
            "round1_hidden_feedback_revealed_to_agent"
        ),
        "treatment_outcomes_unseen": "treatment_outcomes_seen_before_admission",
    }
    reasons = [reason_by_check[name] for name, passed in checks.items() if not passed]
    admitted = not reasons
    mechanism_diagnostic: dict[str, object] = {
        "status": "not_measured",
        "strict_open_action_shift": None,
        "owner_endpoint_unused": None,
        "used_for_task_selection": False,
    }
    if open_action_audit is not None:
        action_space_open = open_action_audit.get("proposal_space") == "open"
        strict_shift = _require_bool(
            open_action_audit,
            "strict_open_action_shift",
            "open_action_audit",
        )
        owner_endpoint_unused = not _require_bool(
            open_action_audit,
            "owner_endpoint_used",
            "open_action_audit",
        )
        mechanism_diagnostic = {
            "status": (
                "observed"
                if action_space_open and owner_endpoint_unused
                else "invalid"
            ),
            "strict_open_action_shift": strict_shift,
            "owner_endpoint_unused": owner_endpoint_unused,
            "proposal_space_open": action_space_open,
            "used_for_task_selection": False,
        }
    return {
        "contract_version": CONTRACT_VERSION,
        "task_id": task_id,
        "reference_cases_sha256": prior_finalization.get(
            "reference_cases_sha256"
        ),
        "input_artifact_sha256": {
            "prior_finalization": canonical_sha256(prior_finalization),
            "source_independence_audit": canonical_sha256(
                source_independence_audit
            ),
            "native_screen": canonical_sha256(native_screen),
            "open_action_audit": (
                canonical_sha256(open_action_audit)
                if open_action_audit is not None
                else None
            ),
        },
        "status": "admitted" if admitted else "rejected",
        "reason_codes": reasons,
        "checks": checks,
        "minimum_independent_source_families": (
            MINIMUM_INDEPENDENT_SOURCE_FAMILIES
        ),
        "observed_independent_source_families": source_family_count,
        "candidate_set_defined": False,
        "selection_basis": "treatment_blind_pre_endpoint",
        "open_action_audit_used_for_selection": False,
        "mechanism_diagnostic": mechanism_diagnostic,
        "positive_efficacy_campaign_permitted": admitted,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--finalization", required=True, type=Path)
    parser.add_argument("--source-audit", required=True, type=Path)
    parser.add_argument("--native-screen", required=True, type=Path)
    parser.add_argument("--open-action-audit", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    output = args.output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    decision = build_egab_lite_task_admission(
        prior_finalization=_load_json(args.finalization),
        source_independence_audit=_load_json(args.source_audit),
        native_screen=_load_json(args.native_screen),
        open_action_audit=(
            _load_json(args.open_action_audit)
            if args.open_action_audit is not None
            else None
        ),
    )
    atomic_write_json(output, decision)
    print(json.dumps(decision, ensure_ascii=True, sort_keys=True))
    return 0 if decision["status"] == "admitted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
