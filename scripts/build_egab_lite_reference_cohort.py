#!/usr/bin/env python3
"""Compile reviewed retrieval decisions into an EGAB-Lite reference cohort."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite_source_independence import (
    SOURCE_FAMILY_MANIFEST_CONTRACT,
    build_lite_source_independence_audit,
)
from scripts.reference_class_predictive_prior import REFERENCE_CASES_CONTRACT
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import compile_task_conditioned_prior
from scripts.task_prior_contracts import atomic_write_json, validate_evidence_snapshot


CURATION_CONTRACT = "egab.egab_lite_reference_curation.v1"
BRIDGE_CONTRACT = "egab.egab_lite_reference_bridge.v1"
PROPERTY_FIELDS = {
    "factor_id",
    "factor_type",
    "question",
    "state_true",
    "state_false",
    "observable_if_true",
    "observable_if_false",
    "scope_conditions",
}
DECISION_FIELDS = {
    "source_id",
    "disposition",
    "reason",
    "evidence_id",
    "state",
    "case_id",
    "source_cluster_id",
    "source_family_id",
    "external_task_relevant",
    "case_context",
    "explicit_support",
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.expanduser().resolve().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_curation(
    curation: dict[str, Any],
    evidence: dict[str, Any],
    task_contract: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    evidence_errors = validate_evidence_snapshot(evidence)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    if curation.get("contract_version") != CURATION_CONTRACT:
        raise ValueError("invalid EGAB-Lite reference curation contract")
    if not _text(curation.get("task_id")):
        raise ValueError("curation task_id must be non-empty")
    if not _text(task_contract.get("task_id")):
        raise ValueError("package task_contract.task_id must be non-empty")
    if curation.get("task_id") != task_contract.get("task_id"):
        raise ValueError("curation task_id does not match the package task contract")
    if curation.get("evidence_snapshot_sha256") != canonical_sha256(evidence):
        raise ValueError("curation does not bind the frozen evidence snapshot")
    property_row = curation.get("property")
    if not isinstance(property_row, dict) or set(property_row) != PROPERTY_FIELDS:
        raise ValueError("curation property fields do not match the contract")
    if property_row.get("factor_type") != "property":
        raise ValueError("EGAB-Lite curation requires one scientific property")
    for field in PROPERTY_FIELDS - {"scope_conditions"}:
        if not _text(property_row.get(field)):
            raise ValueError(f"curation property {field} must be non-empty")
    scope = property_row.get("scope_conditions")
    if (
        not isinstance(scope, list)
        or not scope
        or not all(_text(value) for value in scope)
        or len(scope) != len(set(scope))
    ):
        raise ValueError("curation scope_conditions must be unique strings")
    target_context = curation.get("target_context")
    if not isinstance(target_context, dict) or not target_context:
        raise ValueError("curation target_context must be non-empty")
    required_fields = curation.get("required_context_fields")
    if (
        not isinstance(required_fields, list)
        or not required_fields
        or not all(_text(value) for value in required_fields)
        or len(required_fields) != len(set(required_fields))
    ):
        raise ValueError("required_context_fields must be unique strings")
    scope_fields = curation.get("scope_context_fields")
    if (
        not isinstance(scope_fields, list)
        or not scope_fields
        or not all(_text(value) for value in scope_fields)
        or len(scope_fields) != len(set(scope_fields))
    ):
        raise ValueError("scope_context_fields must be unique strings")
    if not set(required_fields) <= set(scope_fields):
        raise ValueError("scope_context_fields must include required_context_fields")
    for field in scope_fields:
        if field not in target_context:
            raise ValueError(f"target context is missing scope field: {field}")
    for field in (
        "target_context_public_only",
        "matching_rule_frozen_before_target_outcomes",
    ):
        if curation.get(field) is not True:
            raise ValueError(f"curation {field} must be true")
    for field in ("target_outcomes_seen", "treatment_outcomes_seen"):
        if curation.get(field) is not False:
            raise ValueError(f"curation {field} must be false")
    if not _text(curation.get("reference_class_rule")):
        raise ValueError("curation reference_class_rule must be non-empty")
    target_source_ids = curation.get("target_source_ids")
    if (
        not isinstance(target_source_ids, list)
        or not all(_text(value) for value in target_source_ids)
        or len(target_source_ids) != len(set(target_source_ids))
    ):
        raise ValueError("target_source_ids must be unique strings")

    source_rows = evidence["sources"]
    evidence_rows = evidence["evidence"]
    assert isinstance(source_rows, list) and isinstance(evidence_rows, list)
    source_ids = {
        str(row["source_id"])
        for row in source_rows
        if isinstance(row, dict) and _text(row.get("source_id"))
    }
    evidence_by_id = {
        str(row["evidence_id"]): row
        for row in evidence_rows
        if isinstance(row, dict)
    }
    decisions = curation.get("source_decisions")
    if not isinstance(decisions, list):
        raise ValueError("curation source_decisions must be a list")
    by_source: dict[str, dict[str, Any]] = {}
    case_ids: set[str] = set()
    for decision in decisions:
        if not isinstance(decision, dict) or set(decision) != DECISION_FIELDS:
            raise ValueError("curation source decision fields do not match")
        source_id = str(decision.get("source_id") or "")
        if source_id not in source_ids:
            raise ValueError(f"curation decision has unknown source_id: {source_id}")
        if source_id in by_source:
            raise ValueError(f"duplicate curation source decision: {source_id}")
        if not _text(decision.get("reason")):
            raise ValueError(f"curation decision reason is missing: {source_id}")
        disposition = decision.get("disposition")
        if disposition not in {"include", "exclude"}:
            raise ValueError(f"invalid source disposition: {source_id}")
        if type(decision.get("external_task_relevant")) is not bool:
            raise ValueError(f"external_task_relevant must be boolean: {source_id}")
        if type(decision.get("explicit_support")) is not bool:
            raise ValueError(f"explicit_support must be boolean: {source_id}")
        if disposition == "exclude":
            nullable = (
                "evidence_id",
                "state",
                "case_id",
                "source_cluster_id",
                "source_family_id",
                "case_context",
            )
            if any(decision.get(field) is not None for field in nullable):
                raise ValueError(f"excluded source has case fields: {source_id}")
            if decision["explicit_support"] is not False:
                raise ValueError(f"excluded source cannot have explicit support: {source_id}")
            by_source[source_id] = decision
            continue
        for field in (
            "evidence_id",
            "case_id",
            "source_cluster_id",
            "source_family_id",
        ):
            if not _text(decision.get(field)):
                raise ValueError(f"included source {field} is missing: {source_id}")
        evidence_id = str(decision["evidence_id"])
        evidence_row = evidence_by_id.get(evidence_id)
        if evidence_row is None or evidence_row.get("source_id") != source_id:
            raise ValueError(f"included source evidence binding is invalid: {source_id}")
        state = decision.get("state")
        if state not in {"true", "false", "unknown"}:
            raise ValueError(f"included source state is invalid: {source_id}")
        if (state in {"true", "false"}) != bool(decision["explicit_support"]):
            raise ValueError(
                f"true/false requires explicit support and unknown must not count: {source_id}"
            )
        case_id = str(decision["case_id"])
        if case_id in case_ids:
            raise ValueError(f"duplicate curation case_id: {case_id}")
        case_ids.add(case_id)
        context = decision.get("case_context")
        if not isinstance(context, dict):
            raise ValueError(f"included source case_context is missing: {source_id}")
        for field in scope_fields:
            if field not in context:
                raise ValueError(f"case context is missing {field}: {source_id}")
        by_source[source_id] = decision
    if set(by_source) != source_ids:
        missing = sorted(source_ids - set(by_source))
        raise ValueError(
            "curation must include or exclude every frozen source: " + ",".join(missing)
        )
    included = [by_source[source_id] for source_id in sorted(by_source) if by_source[source_id]["disposition"] == "include"]
    if not included:
        raise ValueError("curation includes no reference cases")
    return included, evidence_by_id


def build_egab_lite_reference_cohort(
    *,
    evidence: dict[str, Any],
    task_contract: dict[str, Any],
    curation: dict[str, Any],
    output_root: Path,
) -> dict[str, object]:
    included, evidence_by_id = _validate_curation(
        curation, evidence, task_contract
    )
    property_row = curation["property"]
    cases = []
    case_contexts: dict[str, dict[str, object]] = {}
    for decision in included:
        evidence_row = evidence_by_id[str(decision["evidence_id"])]
        case_id = str(decision["case_id"])
        cases.append(
            {
                "case_id": case_id,
                "state": decision["state"],
                "source_id": decision["source_id"],
                "source_cluster_id": decision["source_cluster_id"],
                "evidence_id": decision["evidence_id"],
                "context_match": False,
                "explicit_support": decision["explicit_support"],
                "locator": evidence_row["locator"],
            }
        )
        case_contexts[case_id] = dict(decision["case_context"])
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": curation["task_id"],
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": curation["target_context"],
        "reference_class_rule": curation["reference_class_rule"],
        "factors": [{**property_row, "cases": cases}],
    }
    matched, prior, conditioning = compile_task_conditioned_prior(
        reference,
        case_contexts=case_contexts,
        required_context_fields=list(curation["required_context_fields"]),
        factor_scope_context_fields={
            str(property_row["factor_id"]): list(curation["scope_context_fields"])
        },
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    source_manifest = {
        "contract_version": SOURCE_FAMILY_MANIFEST_CONTRACT,
        "task_id": curation["task_id"],
        "evidence_scope": "external_task_relevant",
        "target_source_ids": list(curation["target_source_ids"]),
        "sources": [
            {
                "source_id": decision["source_id"],
                "source_cluster_id": decision["source_cluster_id"],
                "source_family_id": decision["source_family_id"],
                "external_task_relevant": decision["external_task_relevant"],
            }
            for decision in included
        ],
    }
    source_audit = build_lite_source_independence_audit(
        reference_cases=matched,
        source_family_manifest=source_manifest,
    )
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    artifacts = {
        "reference_curation.frozen.json": curation,
        "reference_class_cases.json": matched,
        "predictive_prior.json": prior,
        "task_conditioning_audit.json": conditioning,
        "source_family_manifest.json": source_manifest,
        "source_independence_audit.json": source_audit,
    }
    for name, payload in artifacts.items():
        atomic_write_json(output / name, payload)
    reasons: list[str] = []
    if conditioning["status"] != "admitted":
        reasons.append("task_conditioning_abstained")
    if source_audit["positive_efficacy_eligible"] is not True:
        reasons.extend(str(value) for value in source_audit["reason_codes"])
    decision = {
        "contract_version": BRIDGE_CONTRACT,
        "task_id": curation["task_id"],
        "status": "admitted" if not reasons else "rejected",
        "reason_codes": list(dict.fromkeys(reasons)),
        "source_decision_count": len(curation["source_decisions"]),
        "included_case_count": len(included),
        "counted_source_family_count": source_audit[
            "independent_source_family_count"
        ],
        "unknown_case_count": sum(row["state"] == "unknown" for row in included),
        "unknown_counted_as_false": False,
        "proposal_space": "open",
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "task_contract_sha256": canonical_sha256(task_contract),
        "reference_cases_sha256": canonical_sha256(matched),
        "predictive_prior_sha256": canonical_sha256(prior),
        "source_independence_audit_sha256": canonical_sha256(source_audit),
    }
    atomic_write_json(output / "REFERENCE_BRIDGE_DECISION.json", decision)
    return decision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--curation", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    decision = build_egab_lite_reference_cohort(
        evidence=_load(args.package / "evidence.json"),
        task_contract=_load(args.package / "task_contract.json"),
        curation=_load(args.curation),
        output_root=args.output,
    )
    print(json.dumps(decision, ensure_ascii=True, sort_keys=True))
    return 0 if decision["status"] == "admitted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
