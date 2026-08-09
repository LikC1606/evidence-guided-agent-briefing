#!/usr/bin/env python3
"""Open the hardened Yelp endpoint only after every autoresearch arm completes."""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        read_json,
        sha256_file,
        sha256_payload,
        sha256_text,
        write_json,
    )
    from scripts.run_prior_yelp_autoresearch import (
        ARMS,
        LEGACY_SEARCH_VERSION,
        SEARCH_VERSION,
    )
except ModuleNotFoundError:
    from prior_protocol import read_json, sha256_file, sha256_payload, sha256_text, write_json
    from run_prior_yelp_autoresearch import ARMS, LEGACY_SEARCH_VERSION, SEARCH_VERSION


ROOT = Path(__file__).resolve().parents[1]
LEGACY_ENDPOINT_VERSION = "egab.yelp_autoresearch_endpoint.v2"
ENDPOINT_VERSION = "egab.yelp_autoresearch_endpoint.v3"
DEFAULT_TASK_ROOT = (
    ROOT
    / "artifacts"
    / "prior-confirmatory-candidates"
    / "yelp-review-full-hardened-v3"
)
DEFAULT_SEARCH_ROOT = ROOT / "artifacts" / "yelp-autoresearch-pilot-v3"


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    write_json(temporary, payload)
    temporary.replace(path)


def require_complete_search(
    search_root: Path,
    *,
    expected_endpoint_opened: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    plan_path = search_root / "search_plan.json"
    complete_path = search_root / "search_complete.json"
    if not plan_path.is_file() or not complete_path.is_file():
        raise ValueError("hidden endpoint remains sealed until search_complete.json exists")
    plan = read_json(plan_path)
    complete = read_json(complete_path)
    search_version = plan.get("contract_version")
    if search_version not in {LEGACY_SEARCH_VERSION, SEARCH_VERSION} or complete.get("status") != "complete":
        raise ValueError("search plan or completion marker is invalid")
    if complete.get("freeze_hash") != plan.get("freeze_hash"):
        raise ValueError("search completion marker does not match the frozen plan")
    if complete.get("hidden_endpoint_opened") is not expected_endpoint_opened:
        expected_state = "opened" if expected_endpoint_opened else "sealed"
        raise ValueError(
            f"search completion marker does not show the endpoint as {expected_state}"
        )
    expected = int(plan["repeats"]) * len(ARMS)
    if complete.get("completed_arm_count") != expected:
        raise ValueError("search completion marker has an incomplete arm count")
    if search_version == SEARCH_VERSION:
        if complete.get("process_contract_gate_pass") is not True:
            raise ValueError("v3 search did not pass the frozen process-contract gate")
        process_hashes = complete.get("process_artifact_hashes")
        if not isinstance(process_hashes, dict) or not process_hashes:
            raise ValueError("v3 search completion lacks process artifact hashes")
        for relative, expected_hash in sorted(process_hashes.items()):
            process_path = search_root / relative
            if not process_path.is_file() or sha256_file(process_path) != expected_hash:
                raise ValueError(
                    f"process artifact is missing or changed after completion: {relative}"
                )
    summaries: list[dict[str, Any]] = []
    frozen_hashes = complete.get("run_summary_hashes")
    if not isinstance(frozen_hashes, dict) or len(frozen_hashes) != expected:
        raise ValueError("search completion marker lacks all frozen run summaries")
    for relative, expected_hash in sorted(frozen_hashes.items()):
        path = search_root / relative
        if not path.is_file() or sha256_file(path) != expected_hash:
            raise ValueError(f"run summary is missing or changed after completion: {relative}")
        summary = read_json(path)
        if summary.get("status") != "complete" or summary.get("arm") not in ARMS:
            raise ValueError(f"invalid completed run summary: {relative}")
        if summary.get("round_count") != plan.get("rounds_per_arm"):
            raise ValueError(f"round count changed in {relative}")
        workspace = Path(summary["workspace"]).resolve()
        for filename, field in [
            ("train.py", "final_train_hash"),
            ("calibration_predictions.jsonl", "final_calibration_predictions_hash"),
            ("submission.jsonl", "final_submission_hash"),
        ]:
            path_to_check = workspace / filename
            if not path_to_check.is_file() or sha256_file(path_to_check) != summary.get(field):
                raise ValueError(f"final arm artifact changed after completion: {path_to_check}")
        summaries.append(summary)
    identities = {(row["repeat"], row["arm"]) for row in summaries}
    expected_identities = {
        (repeat, arm)
        for repeat in range(1, int(plan["repeats"]) + 1)
        for arm in ARMS
    }
    if identities != expected_identities:
        raise ValueError("completed summaries do not form matched three-arm blocks")
    return plan, summaries


def run_endpoint(
    *,
    evaluator: Path,
    scoring_workspace: Path,
    predictions: Path,
    output: Path,
) -> dict[str, Any]:
    result = subprocess.run(
        [
            sys.executable,
            str(evaluator),
            "--workspace",
            str(scoring_workspace),
            "--predictions",
            str(predictions),
            "--output",
            str(output),
        ],
        cwd=evaluator.parent,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
    )
    (output.parent / "evaluator_stdout.log").write_text(result.stdout, encoding="utf-8")
    (output.parent / "evaluator_stderr.log").write_text(result.stderr, encoding="utf-8")
    if not output.is_file():
        raise ValueError(f"evaluator did not write {output}")
    report = read_json(output)
    if result.returncode != 0 or report.get("valid_endpoint") is not True:
        raise ValueError(
            f"invalid hidden endpoint for {predictions}: "
            f"returncode={result.returncode}, integrity={report.get('integrity_errors')}"
        )
    return report


def normalized_auc(values: list[float]) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    area = sum((left + right) / 2 for left, right in zip(values, values[1:]))
    return area / (len(values) - 1)


def process_counts(summary: dict[str, Any]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for raw_path in summary["round_results"]:
        row = read_json(Path(raw_path))
        counts["rounds"] += 1
        counts["kept"] += int(bool(row.get("kept")))
        counts["proposal_invalid"] += int(not bool(row.get("proposal_valid")))
        execution = row.get("candidate_execution")
        counts["candidate_invalid"] += int(
            isinstance(execution, dict) and not bool(execution.get("valid_candidate"))
        )
        counts["candidate_timeout"] += int(
            isinstance(execution, dict) and bool(execution.get("timed_out"))
        )
        counts["proposal_timeout"] += int(
            bool((row.get("proposal_process") or {}).get("timed_out"))
        )
    return dict(counts)


def paired_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[int, dict[str, dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(int(row["repeat"]), {})[row["arm"]] = row
    pairs: list[dict[str, Any]] = []
    for repeat, by_arm in sorted(grouped.items()):
        if set(by_arm) != set(ARMS):
            raise ValueError(f"repeat {repeat} is not a complete matched block")
        structured = float(by_arm["STRUCTURED_PRIOR"]["endpoint_top1_accuracy"])
        prose = float(by_arm["FREE_TEXT"]["endpoint_top1_accuracy"])
        native = float(by_arm["NATIVE"]["endpoint_top1_accuracy"])
        pairs.append(
            {
                "repeat": repeat,
                "native": native,
                "free_text": prose,
                "structured_prior": structured,
                "structured_minus_free_text": structured - prose,
                "structured_minus_native": structured - native,
                "free_text_minus_native": prose - native,
            }
        )
    return pairs


def delta_summary(values: list[float]) -> dict[str, Any]:
    positive = sum(value > 1e-12 for value in values)
    ties = sum(abs(value) <= 1e-12 for value in values)
    negative = sum(value < -1e-12 for value in values)
    return {
        "count": len(values),
        "mean": statistics.mean(values) if values else None,
        "median": statistics.median(values) if values else None,
        "sample_standard_deviation": statistics.stdev(values) if len(values) > 1 else None,
        "minimum": min(values) if values else None,
        "maximum": max(values) if values else None,
        "wins_ties_losses": {"wins": positive, "ties": ties, "losses": negative},
    }


def write_rows_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def render_markdown(payload: dict[str, Any]) -> str:
    repeat_count = len(payload["paired_results"])
    lines = [
        "# Yelp Autoresearch Pilot Results",
        "",
        f"This is one automatically screened hardened Yelp task with {repeat_count} matched repeats. "
        "It is a pilot, not multi-task confirmatory evidence or an official Yelp score.",
        "",
        "## Endpoint by repeat",
        "",
        "| Repeat | NATIVE | FREE_TEXT | STRUCTURED_PRIOR | Structured - prose |",
        "|---:|---:|---:|---:|---:|",
    ]
    for row in payload["paired_results"]:
        lines.append(
            f"| {row['repeat']} | {row['native']:.6f} | {row['free_text']:.6f} | "
            f"{row['structured_prior']:.6f} | {row['structured_minus_free_text']:+.6f} |"
        )
    primary = payload["primary_comparison"]
    lines.extend(
        [
            "",
            "## Primary descriptive comparison",
            "",
            f"Mean STRUCTURED_PRIOR - FREE_TEXT: {primary['mean']:+.6f}",
            f"Wins/ties/losses: {primary['wins_ties_losses']['wins']}/"
            f"{primary['wins_ties_losses']['ties']}/{primary['wins_ties_losses']['losses']}",
            "",
            f"No significance or generalization claim is made from one task and {repeat_count} model repeats.",
            "",
        ]
    )
    return "\n".join(lines)


def interpretation_limit(repeat_count: int) -> str:
    if repeat_count < 1:
        raise ValueError("repeat_count must be positive")
    return (
        f"Descriptive single-task pilot only. {repeat_count} repeated LLM searches "
        "are not independent benchmark tasks and do not establish a "
        "top-conference efficacy claim."
    )


def verify_existing_endpoint(
    search_root: Path,
    *,
    scorer_at_scoring_sha256: str | None = None,
    audit_output: Path | None = None,
) -> dict[str, Any]:
    plan, summaries = require_complete_search(
        search_root,
        expected_endpoint_opened=True,
    )
    endpoint_root = search_root / "endpoint"
    summary_path = endpoint_root / "endpoint_summary.json"
    complete_path = search_root / "search_complete.json"
    exclusion_path = endpoint_root / "excluded_runs_audit.csv"
    if not summary_path.is_file() or not exclusion_path.is_file():
        raise ValueError("existing endpoint summary or exclusion audit is missing")

    summary = read_json(summary_path)
    completion = read_json(complete_path)
    if summary.get("contract_version") not in {
        LEGACY_ENDPOINT_VERSION,
        ENDPOINT_VERSION,
    } or summary.get("status") != "ok":
        raise ValueError("existing endpoint summary has an invalid contract or status")
    if summary.get("search_freeze_hash") != plan.get("freeze_hash"):
        raise ValueError("endpoint summary does not match the frozen search plan")
    if summary.get("endpoint_opened_after_all_arms") is not True:
        raise ValueError("endpoint summary does not attest post-search opening")
    if summary.get("arm_result_count") != len(summaries):
        raise ValueError("endpoint summary arm count does not match completed search")
    if completion.get("endpoint_summary_hash") != sha256_file(summary_path):
        raise ValueError("completion marker does not match endpoint_summary.json")

    unhashed_summary = dict(summary)
    result_hash = unhashed_summary.pop("result_hash", None)
    if result_hash != sha256_payload(unhashed_summary):
        raise ValueError("endpoint summary canonical result hash is invalid")

    reports: dict[str, str] = {}
    for row in summary.get("run_results", []):
        identity = f"repeat-{int(row['repeat']):02d}/{str(row['arm']).lower()}"
        report_path = Path(str(row.get("endpoint_report", "")))
        expected_hash = row.get("endpoint_report_hash")
        if not report_path.is_file() or sha256_file(report_path) != expected_hash:
            raise ValueError(f"endpoint report is missing or changed: {identity}")
        report = read_json(report_path)
        try:
            values_match = (
                float(report.get("endpoint_value"))
                == float(row.get("endpoint_top1_accuracy"))
                and float(report.get("macro_f1"))
                == float(row.get("endpoint_macro_f1"))
            )
        except (TypeError, ValueError):
            values_match = False
        if report.get("valid_endpoint") is not True or not values_match:
            raise ValueError(f"endpoint report values do not match summary: {identity}")
        reports[identity] = str(expected_hash)
    if len(reports) != len(summaries):
        raise ValueError("endpoint report identities are incomplete or duplicated")

    recomputed_pairs = paired_rows(list(summary["run_results"]))
    if recomputed_pairs != summary.get("paired_results"):
        raise ValueError("paired endpoint rows do not recompute from run results")
    primary_values = [float(row["structured_minus_free_text"]) for row in recomputed_pairs]
    if delta_summary(primary_values) != summary.get("primary_comparison"):
        raise ValueError("primary endpoint aggregation does not recompute")
    secondary = {
        "structured_minus_native": delta_summary(
            [float(row["structured_minus_native"]) for row in recomputed_pairs]
        ),
        "free_text_minus_native": delta_summary(
            [float(row["free_text_minus_native"]) for row in recomputed_pairs]
        ),
    }
    if secondary != summary.get("secondary_comparisons"):
        raise ValueError("secondary endpoint aggregations do not recompute")

    pre_endpoint_completion = dict(completion)
    pre_endpoint_completion["hidden_endpoint_opened"] = False
    pre_endpoint_completion.pop("endpoint_summary_hash", None)
    serialized_completion = (
        json.dumps(pre_endpoint_completion, ensure_ascii=False, indent=2, sort_keys=True)
        + "\n"
    )
    if sha256_text(serialized_completion) != summary.get("search_complete_hash"):
        raise ValueError("pre-endpoint completion marker hash does not reconstruct")

    with exclusion_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        exclusion_rows = list(reader)
        if reader.fieldnames != ["repeat", "arm", "excluded", "reason"]:
            raise ValueError("excluded_runs_audit.csv has an invalid header")
    if exclusion_rows:
        raise ValueError("this scorer contract expects a zero-row exclusion audit")

    recorded_scorer_hash = summary.get("endpoint_scorer_hash") or scorer_at_scoring_sha256
    if not isinstance(recorded_scorer_hash, str) or not recorded_scorer_hash.startswith(
        "sha256:"
    ):
        raise ValueError(
            "scorer provenance is missing; pass --scorer-at-scoring-sha256 for a legacy run"
        )
    if (
        summary.get("endpoint_scorer_hash")
        and scorer_at_scoring_sha256
        and summary["endpoint_scorer_hash"] != scorer_at_scoring_sha256
    ):
        raise ValueError("provided scorer provenance conflicts with endpoint summary")

    audit = {
        "audit_contract": "egab.yelp_autoresearch_post_endpoint_integrity.v1",
        "status": "ok",
        "checks": {
            "completed_search_artifacts_unchanged": True,
            "endpoint_report_hashes_match": True,
            "endpoint_report_values_match_summary": True,
            "endpoint_summary_file_hash_matches_completion_marker": True,
            "endpoint_summary_result_hash_matches_canonical_payload": True,
            "exclusion_audit_has_zero_rows": True,
            "paired_aggregation_recomputes": True,
            "secondary_aggregations_recompute": True,
            "pre_endpoint_completion_hash_reconstructs": True,
        },
        "endpoint_report_count": len(reports),
        "endpoint_report_hashes": reports,
        "endpoint_scorer_sha256_at_scoring": recorded_scorer_hash,
        "endpoint_scorer_sha256_at_audit": sha256_file(Path(__file__).resolve()),
        "files": {
            "endpoint_summary.json": sha256_file(summary_path),
            "excluded_runs_audit.csv": sha256_file(exclusion_path),
            "search_complete.json": sha256_file(complete_path),
        },
        "pre_endpoint_search_complete_sha256": summary["search_complete_hash"],
        "result_hash": result_hash,
        "search_freeze_hash": plan["freeze_hash"],
    }
    if audit_output is not None:
        atomic_write_json(audit_output, audit)
    return audit


def score(args: argparse.Namespace) -> dict[str, Any]:
    plan, summaries = require_complete_search(args.search_root)
    evaluator = args.task_root / "verifier_bundle" / "evaluate.py"
    scoring_workspace = args.task_root / "agent_workspace"
    if not evaluator.is_file() or not scoring_workspace.is_dir():
        raise ValueError("hardened task evaluator or immutable scoring workspace is missing")
    endpoint_root = args.search_root / "endpoint"
    if endpoint_root.exists() and not args.overwrite:
        raise ValueError(f"endpoint output exists; pass --overwrite: {endpoint_root}")
    endpoint_root.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for summary in sorted(summaries, key=lambda row: (int(row["repeat"]), ARMS.index(row["arm"]))):
        repeat = int(summary["repeat"])
        arm = str(summary["arm"])
        run_root = endpoint_root / f"repeat-{repeat:02d}" / arm.lower()
        run_root.mkdir(parents=True, exist_ok=True)
        workspace = Path(summary["workspace"]).resolve()
        report_path = run_root / "endpoint_report.json"
        report = run_endpoint(
            evaluator=evaluator,
            scoring_workspace=scoring_workspace,
            predictions=workspace / "submission.jsonl",
            output=report_path,
        )
        trajectory = [float(value) for value in summary["public_top1_trajectory"]]
        counts = process_counts(summary)
        row = {
            "repeat": repeat,
            "repeat_seed": summary["repeat_seed"],
            "arm": arm,
            "baseline_public_top1_accuracy": float(summary["baseline_top1_accuracy"]),
            "final_public_top1_accuracy": float(summary["final_public_top1_accuracy"]),
            "public_auc_over_rounds": normalized_auc(trajectory),
            "accepted_candidate_count": int(summary["accepted_candidate_count"]),
            "proposal_invalid_count": counts.get("proposal_invalid", 0),
            "candidate_invalid_count": counts.get("candidate_invalid", 0),
            "proposal_timeout_count": counts.get("proposal_timeout", 0),
            "candidate_timeout_count": counts.get("candidate_timeout", 0),
            "endpoint_top1_accuracy": float(report["endpoint_value"]),
            "endpoint_macro_f1": float(report["macro_f1"]),
            "endpoint_report": str(report_path),
            "endpoint_report_hash": sha256_file(report_path),
            "final_train_hash": summary["final_train_hash"],
            "final_submission_hash": summary["final_submission_hash"],
        }
        rows.append(row)
        print(
            f"repeat {repeat} {arm}: endpoint accuracy {row['endpoint_top1_accuracy']:.6f}",
            flush=True,
        )
    pairs = paired_rows(rows)
    primary_values = [float(row["structured_minus_free_text"]) for row in pairs]
    structured_native = [float(row["structured_minus_native"]) for row in pairs]
    prose_native = [float(row["free_text_minus_native"]) for row in pairs]
    payload = {
        "contract_version": ENDPOINT_VERSION,
        "status": "ok",
        "task_id": plan["task_id"],
        "claim_boundary": plan["benchmark_claim_boundary"],
        "human_review_gate": plan["human_review_gate"],
        "search_freeze_hash": plan["freeze_hash"],
        "search_complete_hash": sha256_file(args.search_root / "search_complete.json"),
        "endpoint_scorer_hash": sha256_file(Path(__file__).resolve()),
        "endpoint_opened_after_all_arms": True,
        "matched_repeat_count": int(plan["repeats"]),
        "arm_result_count": len(rows),
        "primary_estimand": "STRUCTURED_PRIOR - FREE_TEXT hardened Yelp top1_accuracy",
        "primary_comparison": delta_summary(primary_values),
        "secondary_comparisons": {
            "structured_minus_native": delta_summary(structured_native),
            "free_text_minus_native": delta_summary(prose_native),
        },
        "paired_results": pairs,
        "run_results": rows,
        "interpretation_limit": interpretation_limit(len(pairs)),
    }
    payload["result_hash"] = sha256_payload(payload)
    atomic_write_json(endpoint_root / "endpoint_summary.json", payload)
    (endpoint_root / "endpoint_summary.md").write_text(render_markdown(payload), encoding="utf-8")
    run_fields = list(rows[0]) if rows else []
    write_rows_csv(endpoint_root / "run_results.csv", rows, run_fields)
    write_rows_csv(
        endpoint_root / "paired_deltas.csv",
        pairs,
        [
            "repeat",
            "native",
            "free_text",
            "structured_prior",
            "structured_minus_free_text",
            "structured_minus_native",
            "free_text_minus_native",
        ],
    )
    write_rows_csv(
        endpoint_root / "excluded_runs_audit.csv",
        [],
        ["repeat", "arm", "excluded", "reason"],
    )
    completion = read_json(args.search_root / "search_complete.json")
    completion["hidden_endpoint_opened"] = True
    completion["endpoint_summary_hash"] = sha256_file(endpoint_root / "endpoint_summary.json")
    atomic_write_json(args.search_root / "search_complete.json", completion)
    print(json.dumps(payload, sort_keys=True), flush=True)
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", type=Path, default=DEFAULT_SEARCH_ROOT)
    parser.add_argument("--task-root", type=Path, default=DEFAULT_TASK_ROOT)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--verify-existing",
        action="store_true",
        help="Verify an already opened endpoint without rescoring it.",
    )
    parser.add_argument(
        "--scorer-at-scoring-sha256",
        help="Legacy scorer hash when endpoint_summary.json predates embedded provenance.",
    )
    parser.add_argument(
        "--audit-output",
        type=Path,
        help="Integrity JSON path (default: <search-root>/endpoint/post_endpoint_integrity.json).",
    )
    args = parser.parse_args(argv)
    if args.verify_existing and args.overwrite:
        parser.error("--verify-existing and --overwrite cannot be combined")
    args.search_root = args.search_root.expanduser().resolve()
    args.task_root = args.task_root.expanduser().resolve()
    if args.audit_output is not None:
        args.audit_output = args.audit_output.expanduser().resolve()
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.verify_existing:
            audit_output = args.audit_output or (
                args.search_root / "endpoint" / "post_endpoint_integrity.json"
            )
            payload = verify_existing_endpoint(
                args.search_root,
                scorer_at_scoring_sha256=args.scorer_at_scoring_sha256,
                audit_output=audit_output,
            )
            print(json.dumps(payload, sort_keys=True), flush=True)
        else:
            score(args)
    except (OSError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        return fail(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
