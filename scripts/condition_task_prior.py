#!/usr/bin/env python3
"""Bind a prospectively frozen C0-conditioned prior to one task package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import compile_task_conditioned_prior
from scripts.task_prior_contracts import atomic_write_json


INPUT_CONTRACT = "egab.task_conditioning_inputs.v1"
SCOPED_INPUT_CONTRACT = "egab.task_conditioning_inputs.v2"
BINDING_CONTRACT = "egab.task_conditioned_prior_binding.v1"
INPUT_FIELDS = {
    "contract_version",
    "task_id",
    "required_context_fields",
    "target_context",
    "case_contexts",
    "target_context_public_only",
    "matching_rule_frozen_before_target_outcomes",
    "target_outcomes_seen",
    "treatment_outcomes_seen",
}
SCOPED_INPUT_FIELDS = {
    *INPUT_FIELDS,
    "factor_scope_context_fields",
    "case_source_groups",
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def validate_conditioning_inputs(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        INPUT_CONTRACT,
        SCOPED_INPUT_CONTRACT,
    }:
        return ["invalid task-conditioning input contract"]
    errors: list[str] = []
    expected_fields = (
        SCOPED_INPUT_FIELDS
        if payload["contract_version"] == SCOPED_INPUT_CONTRACT
        else INPUT_FIELDS
    )
    if set(payload) != expected_fields:
        errors.append("task-conditioning input fields do not match")
    if not isinstance(payload.get("task_id"), str) or not payload["task_id"].strip():
        errors.append("task-conditioning task ID must be non-empty")
    fields = payload.get("required_context_fields")
    if (
        not isinstance(fields, list)
        or not fields
        or not all(isinstance(field, str) and field.strip() for field in fields)
        or len(fields) != len(set(fields))
    ):
        errors.append("task-conditioning context fields are invalid")
    if not isinstance(payload.get("target_context"), dict) or not payload["target_context"]:
        errors.append("task-conditioning target context must be non-empty")
    if not isinstance(payload.get("case_contexts"), dict) or not payload["case_contexts"]:
        errors.append("task-conditioning case contexts must be non-empty")
    if payload.get("contract_version") == SCOPED_INPUT_CONTRACT:
        scope_fields = payload.get("factor_scope_context_fields")
        if (
            not isinstance(scope_fields, dict)
            or not scope_fields
            or not all(
                isinstance(factor_id, str)
                and factor_id.strip()
                and isinstance(values, list)
                and values
                and len(values) == len(set(values))
                and all(isinstance(value, str) and value.strip() for value in values)
                for factor_id, values in scope_fields.items()
            )
        ):
            errors.append("task-conditioning factor scope fields are invalid")
        source_groups = payload.get("case_source_groups")
        if (
            not isinstance(source_groups, dict)
            or not source_groups
            or not all(
                isinstance(case_id, str)
                and case_id.strip()
                and isinstance(group, str)
                and group.strip()
                for case_id, group in source_groups.items()
            )
        ):
            errors.append("task-conditioning case source groups are invalid")
    if payload.get("target_context_public_only") is not True:
        errors.append("task-conditioning target context must be public-only")
    if payload.get("matching_rule_frozen_before_target_outcomes") is not True:
        errors.append("task-conditioning matching rule must be prospectively frozen")
    if payload.get("target_outcomes_seen") is not False:
        errors.append("task-conditioning target outcomes must be unseen")
    if payload.get("treatment_outcomes_seen") is not False:
        errors.append("task-conditioning treatment outcomes must be unseen")
    return errors


def condition_task_prior(
    *, task_root: Path, conditioning_inputs: dict[str, Any]
) -> dict[str, object]:
    root = task_root.expanduser().resolve()
    errors = validate_conditioning_inputs(conditioning_inputs)
    if errors:
        raise ValueError("; ".join(errors))
    build_path = root / "build_manifest.json"
    reference_path = root / "reference_class_cases.json"
    prior_path = root / "predictive_prior.json"
    audit_path = root / "task_conditioning_audit.json"
    input_path = root / "task_conditioning_inputs.json"
    binding_path = root / "task_conditioned_prior_binding.json"
    if any(path.exists() for path in (audit_path, input_path, binding_path)):
        raise FileExistsError("task package is already C0-conditioned")

    build = _load(build_path)
    task_id = str(conditioning_inputs["task_id"])
    if build.get("task_id") != task_id:
        raise ValueError("task-conditioning task identity mismatch")
    if build.get("target_agent_calls_seen") is not False:
        raise ValueError("task conditioning must precede target agent calls")
    if build.get("target_metrics_computed") is not False:
        raise ValueError("task conditioning must precede target metrics")

    source_reference = _load(reference_path)
    source_reference_sha256 = canonical_sha256(source_reference)
    reference = dict(source_reference)
    reference["task_id"] = task_id
    reference["target_context"] = dict(conditioning_inputs["target_context"])
    matched, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts=conditioning_inputs["case_contexts"],
        required_context_fields=conditioning_inputs["required_context_fields"],
        factor_scope_context_fields=conditioning_inputs.get(
            "factor_scope_context_fields"
        ),
        case_source_groups=conditioning_inputs.get("case_source_groups"),
        target_context_public_only=conditioning_inputs["target_context_public_only"],
        matching_rule_frozen_before_target_outcomes=conditioning_inputs[
            "matching_rule_frozen_before_target_outcomes"
        ],
        target_outcomes_seen=conditioning_inputs["target_outcomes_seen"],
        treatment_outcomes_seen=conditioning_inputs["treatment_outcomes_seen"],
    )
    scoped_contract = (
        conditioning_inputs["contract_version"] == SCOPED_INPUT_CONTRACT
    )
    if audit["status"] != "admitted" and not scoped_contract:
        raise ValueError("task-conditioned prior abstained; treatment arms are blocked")

    binding: dict[str, object] = {
        "contract_version": BINDING_CONTRACT,
        "task_id": task_id,
        "status": (
            "admitted_before_target_agent_calls"
            if audit["status"] == "admitted"
            else "abstained_before_target_agent_calls"
        ),
        "source_reference_cases_sha256": source_reference_sha256,
        "conditioning_inputs_sha256": canonical_sha256(conditioning_inputs),
        "matched_reference_cases_sha256": canonical_sha256(matched),
        "predictive_prior_sha256": canonical_sha256(prior),
        "task_conditioning_audit_sha256": canonical_sha256(audit),
        "matched_case_count": audit["matched_case_count"],
        "admitted_factor_count": audit["admitted_factor_count"],
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(input_path, conditioning_inputs)
    atomic_write_json(reference_path, matched)
    atomic_write_json(prior_path, prior)
    atomic_write_json(audit_path, audit)
    atomic_write_json(binding_path, binding)
    build["prior_binding"] = binding
    build["task_conditioning"] = binding
    atomic_write_json(build_path, build)
    return binding


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    args = parser.parse_args(argv)
    binding = condition_task_prior(
        task_root=args.task_root,
        conditioning_inputs=_load(args.inputs.expanduser().resolve()),
    )
    print(json.dumps(binding, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
