#!/usr/bin/env python3
"""Build a public-feedback envelope from frozen rules and normalized benchmark output."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    from scripts.adaptive_prior import (
        finite_number,
        nonempty_text,
        nonnegative_number,
        probability,
        string_list,
        valid_relative_ref,
    )
    from scripts.prior_protocol import high_risk_text_findings, is_sha256, read_json, sha256_file
    from scripts.prior_study import OBSERVATION_QUALITIES, PHASES, PUBLIC_FEEDBACK_VERSION
except ModuleNotFoundError:
    from adaptive_prior import (
        finite_number,
        nonempty_text,
        nonnegative_number,
        probability,
        string_list,
        valid_relative_ref,
    )
    from prior_protocol import high_risk_text_findings, is_sha256, read_json, sha256_file
    from prior_study import OBSERVATION_QUALITIES, PHASES, PUBLIC_FEEDBACK_VERSION


ACTION_VERSION = "egab.public_action_record.v1"
BENCHMARK_FEEDBACK_VERSION = "egab.benchmark_public_feedback.v1"
ADAPTER_CONFIG_VERSION = "egab.public_feedback_adapter_config.v1"


def validation(errors: list[str], **stats: Any) -> dict[str, Any]:
    return {"status": "ok" if not errors else "failed", "errors": errors, "stats": stats}


def require_object(
    value: Any,
    *,
    fields: set[str],
    prefix: str,
    errors: list[str],
) -> bool:
    if not isinstance(value, dict):
        errors.append(f"{prefix} must be an object")
        return False
    missing = sorted(fields - set(value))
    unexpected = sorted(set(value) - fields)
    errors.extend(f"{prefix} missing {field}" for field in missing)
    errors.extend(f"{prefix} contains unexpected field {field}" for field in unexpected)
    return not missing and not unexpected


def validate_action_record(action: Any) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version", "task_id", "run_id", "round", "event_type", "phase",
        "action_id", "action_summary", "selected_reason", "cost", "expected_discrimination",
        "target_card_ids", "candidate", "final_uncertainties",
    }
    if not require_object(action, fields=fields, prefix="public_action_record", errors=errors):
        return validation(errors)
    if action["contract_version"] != ACTION_VERSION:
        errors.append(f"public_action_record.contract_version must be {ACTION_VERSION}")
    for field in ["task_id", "run_id", "action_id", "action_summary", "selected_reason"]:
        if not nonempty_text(action[field]):
            errors.append(f"public_action_record.{field} must be non-empty")
    if not isinstance(action["round"], int) or isinstance(action["round"], bool) or action["round"] < 1:
        errors.append("public_action_record.round must be a positive integer")
    if action["event_type"] not in {"experiment", "finalize"} or action["phase"] not in PHASES:
        errors.append("public_action_record event_type or phase is invalid")
    if not nonnegative_number(action["cost"]):
        errors.append("public_action_record.cost must be non-negative")
    if not probability(action["expected_discrimination"]):
        errors.append("public_action_record.expected_discrimination must be in [0, 1]")
    if not string_list(action["target_card_ids"]):
        errors.append("public_action_record.target_card_ids must contain unique strings")
    candidate = action["candidate"]
    if candidate is not None:
        candidate_fields = {
            "candidate_id", "parent_ids", "artifact_ref", "artifact_hash",
            "hypothesis", "rival", "changed_dimensions", "retain",
        }
        if require_object(candidate, fields=candidate_fields, prefix="public_action_record.candidate", errors=errors):
            for field in ["candidate_id", "hypothesis", "rival"]:
                if not nonempty_text(candidate[field]):
                    errors.append(f"public_action_record.candidate.{field} must be non-empty")
            if not string_list(candidate["parent_ids"]) or not candidate["parent_ids"]:
                errors.append("public_action_record.candidate.parent_ids must contain a parent")
            if not string_list(candidate["changed_dimensions"]) or not candidate["changed_dimensions"]:
                errors.append("public_action_record.candidate.changed_dimensions must be non-empty and unique")
            if not valid_relative_ref(candidate["artifact_ref"]):
                errors.append("public_action_record.candidate.artifact_ref must be a safe relative path")
            if (candidate["artifact_ref"] is None) != (candidate["artifact_hash"] is None):
                errors.append("public_action_record.candidate artifact ref and hash must be paired")
            if candidate["artifact_hash"] is not None and not is_sha256(candidate["artifact_hash"]):
                errors.append("public_action_record.candidate.artifact_hash must be a sha256 digest")
            if not isinstance(candidate["retain"], bool):
                errors.append("public_action_record.candidate.retain must be boolean")
            if (
                action["phase"] == "compose"
                and isinstance(candidate["parent_ids"], list)
                and len(candidate["parent_ids"]) < 2
            ):
                errors.append("compose action requires at least two candidate parents")
    elif action["phase"] == "compose":
        errors.append("compose action requires a candidate")
    if not string_list(action["final_uncertainties"]):
        errors.append("public_action_record.final_uncertainties must contain unique strings")
    if action["event_type"] == "finalize":
        if action["phase"] != "finalize" or candidate is not None or action["target_card_ids"]:
            errors.append("finalize action requires finalize phase and no candidate or card targets")
        if action["cost"] != 0:
            errors.append("finalize action requires zero cost")
    else:
        if action["phase"] == "finalize":
            errors.append("experiment action cannot use finalize phase")
        if action["final_uncertainties"]:
            errors.append("experiment action cannot declare final uncertainties")
    errors.extend(high_risk_text_findings(action, "public_action_record"))
    return validation(errors, round=action.get("round"))


def validate_benchmark_feedback(feedback: Any) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version", "observation_id", "observation_quality", "public_score",
        "public_payload", "card_measurements",
    }
    if not require_object(feedback, fields=fields, prefix="benchmark_public_feedback", errors=errors):
        return validation(errors)
    if feedback["contract_version"] != BENCHMARK_FEEDBACK_VERSION:
        errors.append(f"benchmark_public_feedback.contract_version must be {BENCHMARK_FEEDBACK_VERSION}")
    if not nonempty_text(feedback["observation_id"]):
        errors.append("benchmark_public_feedback.observation_id must be non-empty")
    if feedback["observation_quality"] not in OBSERVATION_QUALITIES:
        errors.append("benchmark_public_feedback.observation_quality is invalid")
    if feedback["public_score"] is not None and not finite_number(feedback["public_score"]):
        errors.append("benchmark_public_feedback.public_score must be finite or null")
    if feedback["observation_quality"] != "valid" and feedback["public_score"] is not None:
        errors.append("non-valid benchmark feedback cannot contain a public score")
    measurements = feedback["card_measurements"]
    if not isinstance(measurements, list):
        errors.append("benchmark_public_feedback.card_measurements must be a list")
        measurements = []
    measurement_fields = {"card_id", "value", "evidence_refs"}
    card_ids: list[str] = []
    for index, measurement in enumerate(measurements):
        prefix = f"benchmark_public_feedback.card_measurements[{index}]"
        if not require_object(measurement, fields=measurement_fields, prefix=prefix, errors=errors):
            continue
        card_ids.append(measurement["card_id"])
        if not nonempty_text(measurement["card_id"]):
            errors.append(f"{prefix}.card_id must be non-empty")
        if measurement["value"] is not None and not finite_number(measurement["value"]):
            errors.append(f"{prefix}.value must be finite or null")
        if not string_list(measurement["evidence_refs"]) or not measurement["evidence_refs"]:
            errors.append(f"{prefix}.evidence_refs must contain public references")
    if len(card_ids) != len(set(card_ids)):
        errors.append("benchmark_public_feedback.card_measurements contains duplicate card IDs")
    errors.extend(high_risk_text_findings(feedback, "benchmark_public_feedback"))
    return validation(errors, measurement_count=len(measurements))


def validate_adapter_config(config: Any) -> dict[str, Any]:
    errors: list[str] = []
    fields = {"contract_version", "adapter_id", "adapter_version", "public_feedback_source_hash", "card_rules"}
    if not require_object(config, fields=fields, prefix="public_feedback_adapter_config", errors=errors):
        return validation(errors)
    if config["contract_version"] != ADAPTER_CONFIG_VERSION:
        errors.append(f"public_feedback_adapter_config.contract_version must be {ADAPTER_CONFIG_VERSION}")
    for field in ["adapter_id", "adapter_version"]:
        if not nonempty_text(config[field]):
            errors.append(f"public_feedback_adapter_config.{field} must be non-empty")
    if not is_sha256(config["public_feedback_source_hash"]):
        errors.append("public_feedback_adapter_config.public_feedback_source_hash must be a sha256 digest")
    rules = config["card_rules"]
    if not isinstance(rules, list):
        errors.append("public_feedback_adapter_config.card_rules must be a list")
        rules = []
    rule_fields = {
        "card_id", "support_min", "contradiction_max", "supported_reason",
        "contradicted_reason", "ambiguous_reason", "next_test",
    }
    card_ids: list[str] = []
    for index, rule in enumerate(rules):
        prefix = f"public_feedback_adapter_config.card_rules[{index}]"
        if not require_object(rule, fields=rule_fields, prefix=prefix, errors=errors):
            continue
        card_ids.append(rule["card_id"])
        for field in ["card_id", "supported_reason", "contradicted_reason", "ambiguous_reason"]:
            if not nonempty_text(rule[field]):
                errors.append(f"{prefix}.{field} must be non-empty")
        for field in ["support_min", "contradiction_max"]:
            if rule[field] is not None and not finite_number(rule[field]):
                errors.append(f"{prefix}.{field} must be finite or null")
        if rule["support_min"] is None and rule["contradiction_max"] is None:
            errors.append(f"{prefix} requires at least one decision threshold")
        if finite_number(rule["support_min"]) and finite_number(rule["contradiction_max"]):
            if float(rule["contradiction_max"]) >= float(rule["support_min"]):
                errors.append(f"{prefix}.contradiction_max must be smaller than support_min")
        if rule["next_test"] is not None and not isinstance(rule["next_test"], str):
            errors.append(f"{prefix}.next_test must be text or null")
    if len(card_ids) != len(set(card_ids)):
        errors.append("public_feedback_adapter_config.card_rules contains duplicate card IDs")
    errors.extend(high_risk_text_findings(config, "public_feedback_adapter_config"))
    return validation(errors, rule_count=len(rules))


def classify_measurement(
    rule: dict[str, Any],
    measurement: dict[str, Any],
    *,
    quality: str,
) -> tuple[str, str]:
    value = measurement["value"]
    if quality != "valid" or value is None:
        return "ambiguous", rule["ambiguous_reason"]
    if rule["support_min"] is not None and float(value) >= float(rule["support_min"]):
        return "supported", rule["supported_reason"]
    if rule["contradiction_max"] is not None and float(value) <= float(rule["contradiction_max"]):
        return "contradicted", rule["contradicted_reason"]
    return "ambiguous", rule["ambiguous_reason"]


def build_envelope(
    action: dict[str, Any],
    feedback: dict[str, Any],
    config: dict[str, Any],
    *,
    executable_hash: str,
    configuration_hash: str,
    public_feedback_source_hash: str,
) -> dict[str, Any]:
    results = [
        validate_action_record(action),
        validate_benchmark_feedback(feedback),
        validate_adapter_config(config),
    ]
    errors = [error for result in results for error in result["errors"]]
    if public_feedback_source_hash != config.get("public_feedback_source_hash"):
        errors.append("public feedback source executable does not match frozen adapter config")
    if errors:
        raise ValueError("invalid public feedback adapter input: " + "; ".join(errors))
    measurements = {
        row["card_id"]: row
        for row in feedback.get("card_measurements", [])
        if isinstance(row, dict) and nonempty_text(row.get("card_id"))
    }
    rules = {
        row["card_id"]: row
        for row in config.get("card_rules", [])
        if isinstance(row, dict) and nonempty_text(row.get("card_id"))
    }
    targets = action.get("target_card_ids") if isinstance(action.get("target_card_ids"), list) else []
    if set(measurements) != set(targets):
        errors.append("benchmark public card measurements must cover action targets exactly")
    missing_rules = sorted(set(targets) - set(rules))
    if missing_rules:
        errors.append(f"adapter config lacks rules for target cards: {missing_rules}")
    if action.get("event_type") == "finalize":
        if feedback.get("observation_quality") != "missing" or feedback.get("public_score") is not None:
            errors.append("finalize feedback requires missing quality and null public score")
    if errors:
        raise ValueError("invalid public feedback adapter input: " + "; ".join(errors))
    signals = []
    for card_id in targets:
        measurement = measurements[card_id]
        rule = rules[card_id]
        outcome, reason = classify_measurement(
            rule,
            measurement,
            quality=feedback["observation_quality"],
        )
        signals.append(
            {
                "card_id": card_id,
                "outcome": outcome,
                "evidence_refs": list(measurement["evidence_refs"]),
                "reason": reason,
                "next_test": rule["next_test"],
                "materially_new_evidence": False,
            }
        )
    candidate = action["candidate"]
    if candidate is not None:
        candidate = {**candidate, "public_score": feedback["public_score"]}
    envelope = {
        "contract_version": PUBLIC_FEEDBACK_VERSION,
        "task_id": action["task_id"],
        "run_id": action["run_id"],
        "round": action["round"],
        "event_type": action["event_type"],
        "phase": action["phase"],
        "public_only": True,
        "producer": {
            "adapter_id": config["adapter_id"],
            "adapter_version": config["adapter_version"],
            "executable_hash": executable_hash,
            "configuration_hash": configuration_hash,
        },
        "action_id": action["action_id"],
        "observation_id": feedback["observation_id"],
        "action_summary": action["action_summary"],
        "selected_reason": action["selected_reason"],
        "cost": action["cost"],
        "observation_quality": feedback["observation_quality"],
        "expected_discrimination": action["expected_discrimination"],
        "target_card_ids": list(targets),
        "public_payload": {
            "benchmark_feedback": feedback["public_payload"],
            "public_score": feedback["public_score"],
            "card_measurements": feedback["card_measurements"],
        },
        "card_signals": signals,
        "candidate": candidate,
        "final_uncertainties": list(action["final_uncertainties"]),
    }
    return envelope


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert normalized benchmark public feedback into a frozen-producer envelope."
    )
    parser.add_argument("--action", type=Path, required=True)
    parser.add_argument("--public-feedback", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--public-feedback-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        action_path = args.action.expanduser().resolve()
        feedback_path = args.public_feedback.expanduser().resolve()
        config_path = args.config.expanduser().resolve()
        source_path = args.public_feedback_source.expanduser().resolve()
        output_path = args.output.expanduser().resolve()
        for label, path in [
            ("action", action_path),
            ("public feedback", feedback_path),
            ("adapter config", config_path),
            ("public feedback source", source_path),
        ]:
            if not path.is_file():
                raise ValueError(f"{label} file is missing: {path}")
        if output_path.exists() and not args.overwrite:
            raise ValueError(f"output exists; pass --overwrite to replace it: {output_path}")
        action = read_json(action_path)
        feedback = read_json(feedback_path)
        config = read_json(config_path)
        envelope = build_envelope(
            action,
            feedback,
            config,
            executable_hash=sha256_file(Path(__file__).resolve()),
            configuration_hash=sha256_file(config_path),
            public_feedback_source_hash=sha256_file(source_path),
        )
        atomic_write_json(output_path, envelope)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    print(
        json.dumps(
            {
                "status": "ok",
                "output": str(output_path),
                "producer": envelope["producer"],
                "round": envelope["round"],
                "target_card_count": len(envelope["target_card_ids"]),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
