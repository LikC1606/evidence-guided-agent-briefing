#!/usr/bin/env python3
"""Analyze task-native endpoints for matched prior-experiment arms."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from scripts.aggregate_information_efficiency import load_run_rows, resolve_index_path
    from scripts.prior_protocol import read_json, sha256_file, write_json
except ModuleNotFoundError:
    from aggregate_information_efficiency import load_run_rows, resolve_index_path
    from prior_protocol import read_json, sha256_file, write_json


ANALYSIS_VERSION = "egab.prior_endpoint_analysis.v1"
OBSERVATIONS_VERSION = "egab.prior_endpoint_observations.v1"
MAIN_ARMS = {"NATIVE", "FREE_TEXT", "STRUCTURED_PRIOR"}
HASH_FIELDS = {
    "task_contract_hash",
    "workspace_audit_hash",
    "evaluator_hash",
    "parser_hash",
    "execution_fingerprint",
    "source_artifact_hash",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze matched task-native endpoints without pooling incompatible task scales."
    )
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--run-index", type=Path, required=True)
    parser.add_argument("--process-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--min-tasks", type=int, default=6)
    parser.add_argument("--min-meaningful-task-fraction", type=float, default=2 / 3)
    parser.add_argument("--max-exclusion-rate", type=float, default=0.1)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def require_hash(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 71 or not value.startswith("sha256:"):
        raise ValueError(f"{field} must be a sha256: hash")
    try:
        int(value[7:], 16)
    except ValueError as exc:
        raise ValueError(f"{field} must be a sha256: hash") from exc
    return value


def require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def require_number(value: Any, field: str, *, non_negative: bool = False) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError(f"{field} must be a finite number")
    number = float(value)
    if non_negative and number < 0:
        raise ValueError(f"{field} must be non-negative")
    return number


def normalize_seed(value: Any, field: str) -> str:
    if value is None or isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"{field} must be a non-empty string or number")
    return require_text(str(value), field)


def load_expected_runs(index_path: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    expected: dict[tuple[str, str, str], dict[str, Any]] = {}
    block_arms: dict[tuple[str, str], set[str]] = defaultdict(set)
    for index, row in enumerate(load_run_rows(index_path)):
        ledger_path = resolve_index_path(index_path, row.get("ledger"), "ledger")
        ledger = read_json(ledger_path)
        task_id = require_text(ledger.get("task_id"), f"run {index} ledger.task_id")
        arm = require_text(ledger.get("arm"), f"run {index} ledger.arm")
        seed = normalize_seed(ledger.get("seed"), f"run {index} ledger.seed")
        if arm not in MAIN_ARMS:
            continue
        identity = (task_id, seed, arm)
        if identity in expected:
            raise ValueError(f"duplicate main-arm run identity in run index: {identity}")
        task_contract_path = resolve_index_path(index_path, row.get("task_contract"), "task_contract")
        workspace_audit_path = resolve_index_path(index_path, row.get("workspace_audit"), "workspace_audit")
        if not task_contract_path.is_file() or not workspace_audit_path.is_file():
            raise ValueError(f"run {index} is missing task-contract or workspace-audit evidence")
        expected[identity] = {
            "task_contract_hash": sha256_file(task_contract_path),
            "workspace_audit_hash": sha256_file(workspace_audit_path),
        }
        block_arms[(task_id, seed)].add(arm)
    if not expected:
        raise ValueError("run index contains no NATIVE/FREE_TEXT/STRUCTURED_PRIOR runs")
    incomplete = [
        {"task_id": task_id, "seed": seed, "arms": sorted(arms)}
        for (task_id, seed), arms in sorted(block_arms.items())
        if arms != MAIN_ARMS
    ]
    if incomplete:
        raise ValueError("run index has incomplete three-arm blocks: " + json.dumps(incomplete, sort_keys=True))
    return expected


def validate_process_report(payload: Any, expected_run_count: int) -> None:
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise ValueError("process report must be a successful information-efficiency report")
    if payload.get("contract_version") != "egab.information_efficiency.v1":
        raise ValueError("process report has an unsupported contract version")
    if payload.get("contract_gate_pass") is not True:
        raise ValueError("process report contract_gate_pass is not true")
    if payload.get("workspace_gate_pass") is not True:
        raise ValueError("process report workspace_gate_pass is not true")
    run_count = payload.get("run_count")
    if run_count != expected_run_count:
        raise ValueError(
            f"process report run_count {run_count!r} does not match run index count {expected_run_count}"
        )


def validate_observation(
    row: Any,
    *,
    index: int,
    observations_path: Path,
    expected: dict[tuple[str, str, str], dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise ValueError(f"observation {index} must be an object")
    task_id = require_text(row.get("task_id"), f"observation {index}.task_id")
    task_family = require_text(row.get("task_family"), f"observation {index}.task_family")
    seed = normalize_seed(row.get("seed"), f"observation {index}.seed")
    arm = require_text(row.get("arm"), f"observation {index}.arm")
    identity = (task_id, seed, arm)
    if arm not in MAIN_ARMS:
        raise ValueError(f"observation {index}.arm is not a primary three-arm profile")
    if identity not in expected:
        raise ValueError(f"observation {index} has no matching run-index identity: {identity}")
    for field in HASH_FIELDS:
        require_hash(row.get(field), f"observation {index}.{field}")
    for field in ["task_contract_hash", "workspace_audit_hash"]:
        if row[field] != expected[identity][field]:
            raise ValueError(f"observation {index}.{field} does not match the run index")
    endpoint_name = require_text(row.get("endpoint_name"), f"observation {index}.endpoint_name")
    endpoint_unit = require_text(row.get("endpoint_unit"), f"observation {index}.endpoint_unit")
    score_direction = row.get("score_direction")
    if score_direction not in {"min", "max"}:
        raise ValueError(f"observation {index}.score_direction must be min or max")
    practical_effect = require_number(
        row.get("practical_effect"),
        f"observation {index}.practical_effect",
        non_negative=True,
    )
    harm_threshold = require_number(
        row.get("harm_threshold"),
        f"observation {index}.harm_threshold",
        non_negative=True,
    )
    budget_value = require_number(
        row.get("budget_value"),
        f"observation {index}.budget_value",
        non_negative=True,
    )
    if budget_value <= 0:
        raise ValueError(f"observation {index}.budget_value must be positive")
    budget_unit = require_text(row.get("budget_unit"), f"observation {index}.budget_unit")
    evaluator_id = require_text(row.get("evaluator_id"), f"observation {index}.evaluator_id")
    parser_id = require_text(row.get("parser_id"), f"observation {index}.parser_id")
    source_value = require_text(row.get("source_artifact"), f"observation {index}.source_artifact")
    source_path = Path(source_value).expanduser()
    if not source_path.is_absolute():
        source_path = (observations_path.parent / source_path).resolve()
    else:
        source_path = source_path.resolve()
    if not source_path.is_file():
        raise ValueError(f"observation {index}.source_artifact does not exist: {source_path}")
    if sha256_file(source_path) != row["source_artifact_hash"]:
        raise ValueError(f"observation {index}.source_artifact_hash does not match the source file")
    valid = row.get("valid")
    if not isinstance(valid, bool):
        raise ValueError(f"observation {index}.valid must be boolean")
    exclusion_reason = row.get("exclusion_reason")
    if valid:
        endpoint_value: float | None = require_number(
            row.get("endpoint_value"),
            f"observation {index}.endpoint_value",
        )
        if exclusion_reason not in {None, ""}:
            raise ValueError(f"observation {index} is valid but has an exclusion_reason")
        exclusion_reason = None
    else:
        if row.get("endpoint_value") is not None:
            raise ValueError(f"observation {index} is invalid but endpoint_value is not null")
        endpoint_value = None
        exclusion_reason = require_text(exclusion_reason, f"observation {index}.exclusion_reason")
    return {
        **row,
        "task_id": task_id,
        "task_family": task_family,
        "seed": seed,
        "arm": arm,
        "endpoint_name": endpoint_name,
        "endpoint_unit": endpoint_unit,
        "score_direction": score_direction,
        "practical_effect": practical_effect,
        "harm_threshold": harm_threshold,
        "budget_value": budget_value,
        "budget_unit": budget_unit,
        "evaluator_id": evaluator_id,
        "parser_id": parser_id,
        "source_artifact": str(source_path),
        "valid": valid,
        "endpoint_value": endpoint_value,
        "exclusion_reason": exclusion_reason,
    }


def exact_sign_test(values: list[float], centers: list[float]) -> dict[str, Any]:
    tolerance = 1e-12
    centered = [value - center for value, center in zip(values, centers)]
    wins = sum(value > tolerance for value in centered)
    losses = sum(value < -tolerance for value in centered)
    ties = len(centered) - wins - losses
    non_ties = wins + losses
    p_value = None
    if non_ties:
        tail = sum(math.comb(non_ties, k) for k in range(min(wins, losses) + 1)) / (2**non_ties)
        p_value = min(1.0, 2 * tail)
    return {
        "method": "exact_two_sided_task_sign_test",
        "independent_unit": "task_id",
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "p_value": round(p_value, 6) if p_value is not None else None,
    }


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> list[float] | None:
    if total <= 0:
        return None
    proportion = successes / total
    denominator = 1 + z**2 / total
    center = (proportion + z**2 / (2 * total)) / denominator
    half_width = z * math.sqrt(proportion * (1 - proportion) / total + z**2 / (4 * total**2)) / denominator
    return [round(max(0.0, center - half_width), 6), round(min(1.0, center + half_width), 6)]


def task_summary(pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pair in pairs:
        grouped[pair["task_id"]].append(pair)
    output: list[dict[str, Any]] = []
    for task_id, rows in sorted(grouped.items()):
        invariant_fields = [
            "task_family",
            "endpoint_name",
            "endpoint_unit",
            "score_direction",
            "practical_effect",
            "harm_threshold",
        ]
        for field in invariant_fields:
            if len({row[field] for row in rows}) != 1:
                raise ValueError(f"task {task_id} changes {field} across seeds")
        mean_delta = statistics.mean(float(row["structured_minus_free_text"]) for row in rows)
        practical_effect = float(rows[0]["practical_effect"])
        harm_threshold = float(rows[0]["harm_threshold"])
        output.append(
            {
                "task_id": task_id,
                "task_family": rows[0]["task_family"],
                "endpoint_name": rows[0]["endpoint_name"],
                "endpoint_unit": rows[0]["endpoint_unit"],
                "score_direction": rows[0]["score_direction"],
                "pair_count": len(rows),
                "mean_direction_normalized_delta": round(mean_delta, 6),
                "practical_effect": practical_effect,
                "harm_threshold": harm_threshold,
                "positive": mean_delta > 0,
                "meaningful": mean_delta > practical_effect,
                "harmful": mean_delta < -harm_threshold,
            }
        )
    return output


def render_markdown(payload: dict[str, Any]) -> str:
    primary = payload["primary"]
    lines = [
        "# Prior Endpoint Analysis",
        "",
        f"Claim recommendation: {payload['claim_recommendation']}",
        f"Valid tasks / blocks: {payload['valid_task_count']} / {payload['valid_block_count']}",
        f"Excluded block rate: {payload['exclusion_rate']}",
        f"Meaningful task fraction: {primary['meaningful_task_fraction']}",
        f"Practical-threshold task sign-test p-value: {primary['practical_sign_test']['p_value']}",
        "",
        "Endpoint values remain in each task's native unit. The analysis never pools",
        "raw magnitudes across incompatible task scales; tasks contribute through",
        "pre-registered direction, practical threshold, harm threshold, and sign.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not 0 < args.alpha < 1:
        return fail("--alpha must be in (0, 1)")
    if args.min_tasks < 2:
        return fail("--min-tasks must be at least 2")
    if not 0 < args.min_meaningful_task_fraction <= 1:
        return fail("--min-meaningful-task-fraction must be in (0, 1]")
    if not 0 <= args.max_exclusion_rate < 1:
        return fail("--max-exclusion-rate must be in [0, 1)")
    observations_path = args.observations.expanduser().resolve()
    run_index_path = args.run_index.expanduser().resolve()
    process_report_path = args.process_report.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not args.overwrite:
        existing = [path for path in [output, output.with_suffix(".md")] if path.exists()]
        if existing:
            return fail("output exists; pass --overwrite to replace it: " + ", ".join(map(str, existing)))
    try:
        expected = load_expected_runs(run_index_path)
        process_report = read_json(process_report_path)
        validate_process_report(process_report, len(load_run_rows(run_index_path)))
        raw = read_json(observations_path)
        if raw.get("contract_version") != OBSERVATIONS_VERSION:
            raise ValueError(f"observations contract_version must be {OBSERVATIONS_VERSION}")
        expected_index_hash = sha256_file(run_index_path)
        if raw.get("run_index_hash") != expected_index_hash:
            raise ValueError("observations run_index_hash does not match --run-index")
        raw_rows = raw.get("observations")
        if not isinstance(raw_rows, list) or not raw_rows:
            raise ValueError("observations must be a non-empty list")
        rows = [
            validate_observation(
                row,
                index=index,
                observations_path=observations_path,
                expected=expected,
            )
            for index, row in enumerate(raw_rows)
        ]
        by_identity: dict[tuple[str, str, str], dict[str, Any]] = {}
        for row in rows:
            identity = (row["task_id"], row["seed"], row["arm"])
            if identity in by_identity:
                raise ValueError(f"duplicate endpoint observation: {identity}")
            by_identity[identity] = row
        missing = sorted(set(expected) - set(by_identity))
        extra = sorted(set(by_identity) - set(expected))
        if missing or extra:
            raise ValueError(f"endpoint observations do not match run index; missing={missing}, extra={extra}")

        blocks: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
        for row in rows:
            blocks[(row["task_id"], row["seed"])][row["arm"]] = row
        valid_pairs: list[dict[str, Any]] = []
        excluded_blocks: list[dict[str, Any]] = []
        match_fields = [
            "task_family",
            "endpoint_name",
            "endpoint_unit",
            "score_direction",
            "practical_effect",
            "harm_threshold",
            "budget_value",
            "budget_unit",
            "task_contract_hash",
            "evaluator_id",
            "evaluator_hash",
            "parser_id",
            "parser_hash",
            "execution_fingerprint",
        ]
        for (task_id, seed), arm_rows in sorted(blocks.items()):
            if set(arm_rows) != MAIN_ARMS:
                raise ValueError(f"endpoint block {(task_id, seed)} is not a complete three-arm block")
            for field in match_fields:
                if len({arm_rows[arm][field] for arm in MAIN_ARMS}) != 1:
                    raise ValueError(f"endpoint block {(task_id, seed)} changes matched field {field}")
            invalid = [arm for arm in sorted(MAIN_ARMS) if not arm_rows[arm]["valid"]]
            if invalid:
                excluded_blocks.append(
                    {
                        "task_id": task_id,
                        "seed": seed,
                        "invalid_arms": invalid,
                        "reasons": {arm: arm_rows[arm]["exclusion_reason"] for arm in invalid},
                    }
                )
                continue
            direction = 1 if arm_rows["STRUCTURED_PRIOR"]["score_direction"] == "max" else -1
            structured = float(arm_rows["STRUCTURED_PRIOR"]["endpoint_value"])
            free_text = float(arm_rows["FREE_TEXT"]["endpoint_value"])
            native = float(arm_rows["NATIVE"]["endpoint_value"])
            valid_pairs.append(
                {
                    "task_id": task_id,
                    "task_family": arm_rows["STRUCTURED_PRIOR"]["task_family"],
                    "seed": seed,
                    "endpoint_name": arm_rows["STRUCTURED_PRIOR"]["endpoint_name"],
                    "endpoint_unit": arm_rows["STRUCTURED_PRIOR"]["endpoint_unit"],
                    "score_direction": arm_rows["STRUCTURED_PRIOR"]["score_direction"],
                    "practical_effect": arm_rows["STRUCTURED_PRIOR"]["practical_effect"],
                    "harm_threshold": arm_rows["STRUCTURED_PRIOR"]["harm_threshold"],
                    "native": native,
                    "free_text": free_text,
                    "structured_prior": structured,
                    "structured_minus_free_text": round(direction * (structured - free_text), 6),
                    "structured_minus_native": round(direction * (structured - native), 6),
                    "free_text_minus_native": round(direction * (free_text - native), 6),
                }
            )
        task_rows = task_summary(valid_pairs)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return fail(str(exc))

    valid_task_count = len(task_rows)
    total_blocks = len(blocks)
    exclusion_rate = len(excluded_blocks) / total_blocks if total_blocks else 1.0
    task_deltas = [float(row["mean_direction_normalized_delta"]) for row in task_rows]
    task_practical = [float(row["practical_effect"]) for row in task_rows]
    positive_count = sum(row["positive"] for row in task_rows)
    meaningful_count = sum(row["meaningful"] for row in task_rows)
    harmful_tasks = [row["task_id"] for row in task_rows if row["harmful"]]
    meaningful_fraction = meaningful_count / valid_task_count if valid_task_count else 0.0
    positive_test = exact_sign_test(task_deltas, [0.0] * valid_task_count)
    practical_test = exact_sign_test(task_deltas, task_practical)

    claim_reasons: list[str] = []
    if valid_task_count < args.min_tasks:
        claim_reasons.append(f"valid task count {valid_task_count} is below {args.min_tasks}")
    if exclusion_rate > args.max_exclusion_rate + 1e-12:
        claim_reasons.append(
            f"excluded block rate {exclusion_rate:.6f} exceeds {args.max_exclusion_rate:.6f}"
        )
    if meaningful_fraction < args.min_meaningful_task_fraction - 1e-12:
        claim_reasons.append(
            f"meaningful task fraction {meaningful_fraction:.6f} is below "
            f"{args.min_meaningful_task_fraction:.6f}"
        )
    if practical_test["p_value"] is None or practical_test["p_value"] > args.alpha:
        claim_reasons.append("practical-threshold task sign test does not pass alpha")
    if harmful_tasks:
        claim_reasons.append("harm threshold exceeded in: " + ", ".join(harmful_tasks))

    if harmful_tasks:
        recommendation = "ENDPOINT_HARM"
    elif valid_task_count < args.min_tasks or exclusion_rate > args.max_exclusion_rate + 1e-12:
        recommendation = "INSUFFICIENT_VALID_DATA"
    elif claim_reasons:
        recommendation = "PROCESS_ONLY"
    else:
        recommendation = "ENDPOINT_SUPPORTED"

    def secondary_task_deltas(field: str) -> list[float]:
        grouped: dict[str, list[float]] = defaultdict(list)
        for row in valid_pairs:
            grouped[row["task_id"]].append(float(row[field]))
        return [statistics.mean(values) for _, values in sorted(grouped.items())]

    structured_native = secondary_task_deltas("structured_minus_native")
    free_native = secondary_task_deltas("free_text_minus_native")
    payload = {
        "contract_version": ANALYSIS_VERSION,
        "status": "ok",
        "estimand": "task-level direction-normalized STRUCTURED_PRIOR - FREE_TEXT benchmark-native endpoint",
        "run_index_hash": sha256_file(run_index_path),
        "process_report_hash": sha256_file(process_report_path),
        "parameters": {
            "alpha": args.alpha,
            "minimum_tasks": args.min_tasks,
            "minimum_meaningful_task_fraction": args.min_meaningful_task_fraction,
            "maximum_exclusion_rate": args.max_exclusion_rate,
        },
        "block_count": total_blocks,
        "valid_block_count": len(valid_pairs),
        "excluded_block_count": len(excluded_blocks),
        "exclusion_rate": round(exclusion_rate, 6),
        "valid_task_count": valid_task_count,
        "primary": {
            "positive_task_count": positive_count,
            "meaningful_task_count": meaningful_count,
            "meaningful_task_fraction": round(meaningful_fraction, 6),
            "positive_task_fraction_interval": wilson_interval(positive_count, valid_task_count),
            "harmful_task_count": len(harmful_tasks),
            "harmful_tasks": harmful_tasks,
            "positive_sign_test": positive_test,
            "practical_sign_test": practical_test,
        },
        "task_results": task_rows,
        "paired_results": valid_pairs,
        "excluded_blocks": excluded_blocks,
        "native_secondary": {
            "structured_prior_minus_native_sign_test": exact_sign_test(
                structured_native,
                [0.0] * len(structured_native),
            ),
            "free_text_minus_native_sign_test": exact_sign_test(
                free_native,
                [0.0] * len(free_native),
            ),
        },
        "claim_recommendation": recommendation,
        "claim_reasons": claim_reasons,
        "guardrails": {
            "raw_cross_task_mean_allowed": False,
            "task_weighting": "equal",
            "independent_unit": "task_id",
            "thresholds_frozen_per_task": True,
            "process_claim_separate": True,
        },
    }
    write_json(output, payload)
    output.with_suffix(".md").write_text(render_markdown(payload), encoding="utf-8")
    print(json.dumps({**payload, "output": str(output)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
