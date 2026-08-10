#!/usr/bin/env python3
"""Audit and separately score the sealed four-arm vectorization endpoint.

The public search runner intentionally cannot import or invoke this module.  A
separate ``--open`` invocation verifies the completed public-search manifest,
then evaluates only the final arm workspaces with the verifier-only evaluator.
The search tree is never modified.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import read_json, sha256_file, write_json
except ModuleNotFoundError:
    from prior_protocol import read_json, sha256_file, write_json


VERSION = "egab.vectorization_endpoint_scoring.v1"
OBSERVATIONS_VERSION = "egab.vectorization_endpoint_observations.v1"
ANALYSIS_VERSION = "egab.vectorization_endpoint_analysis.v1"
ARMS = ("NATIVE", "EVIDENCE_PROSE", "STATIC_CARDS", "ADAPTIVE_PRIOR")
ARM_SLUGS = {
    "NATIVE": "native",
    "EVIDENCE_PROSE": "evidence-prose",
    "STATIC_CARDS": "static-cards",
    "ADAPTIVE_PRIOR": "adaptive-prior",
}
BOOTSTRAP_SAMPLES = 10000
CONTRACT_VERSION = "egab.vectorization_endpoint_analysis_contract.v1"


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def require_hash(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 71 or not value.startswith("sha256:"):
        raise ValueError(f"{field} must be a sha256 hash")
    try:
        int(value[7:], 16)
    except ValueError as exc:
        raise ValueError(f"{field} must be a sha256 hash") from exc
    return value


def safe_child(root: Path, value: str, field: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        raise ValueError(f"{field} must be relative")
    resolved = (root / path).resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"{field} escapes its root") from exc
    return resolved


def assert_disjoint(output_root: Path, *roots: Path) -> None:
    output = output_root.resolve()
    for root in roots:
        candidate = root.resolve()
        if output == candidate or output.is_relative_to(candidate) or candidate.is_relative_to(output):
            raise ValueError("endpoint output must be disjoint from search and materialized roots")


def verify_artifact_manifest(search_root: Path, complete: dict[str, Any]) -> dict[str, Any]:
    reference = complete.get("artifact_manifest")
    if not isinstance(reference, dict):
        raise ValueError("search completion is missing artifact_manifest")
    manifest_path = safe_child(search_root, reference.get("path", ""), "artifact_manifest.path")
    if not manifest_path.is_file():
        raise ValueError("artifact manifest is missing")
    manifest_hash = sha256_file(manifest_path)
    if manifest_hash != reference.get("sha256"):
        raise ValueError("artifact manifest hash does not match search completion")
    manifest = read_json(manifest_path)
    if manifest.get("freeze_hash") != complete.get("freeze_hash"):
        raise ValueError("artifact manifest freeze hash differs from search completion")
    entries = manifest.get("artifact_hashes")
    if not isinstance(entries, dict) or not entries:
        raise ValueError("artifact manifest has no artifact hashes")
    missing: list[str] = []
    mismatched: list[str] = []
    for raw_path, expected in sorted(entries.items()):
        try:
            path = safe_child(search_root, raw_path, "artifact manifest path")
            require_hash(expected, f"artifact hash {raw_path}")
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        if not path.is_file():
            missing.append(raw_path)
        elif sha256_file(path) != expected:
            mismatched.append(raw_path)
    if missing or mismatched:
        raise ValueError(
            "artifact manifest audit failed: "
            f"missing={len(missing)} mismatched={len(mismatched)}"
        )
    return {
        "path": manifest_path.name,
        "sha256": manifest_hash,
        "artifact_count": len(entries),
    }


def verify_materialization(materialized_root: Path) -> dict[str, Any]:
    manifest_path = materialized_root / "materialization_manifest.json"
    bundle = materialized_root / "verifier_bundle"
    if not manifest_path.is_file() or not bundle.is_dir():
        raise ValueError("materialized root must contain materialization_manifest.json and verifier_bundle")
    manifest = read_json(manifest_path)
    if manifest.get("status") != "ready":
        raise ValueError("materialization manifest is not ready")
    verifier_entries = manifest.get("verifier_only_files")
    if not isinstance(verifier_entries, list) or not verifier_entries:
        raise ValueError("materialization manifest has no verifier-only files")
    checked: dict[str, str] = {}
    for entry in verifier_entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("invalid verifier-only manifest entry")
        path = safe_child(bundle, entry["path"], "verifier-only path")
        expected = require_hash(entry.get("sha256"), f"verifier-only hash {entry['path']}")
        if not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"verifier-only artifact hash mismatch: {entry['path']}")
        checked[entry["path"]] = expected
    for required in ("config.json", "evaluate.py", "environment_lock.json"):
        if required not in checked:
            raise ValueError(f"verifier-only manifest does not freeze {required}")
    return {
        "path": manifest_path.name,
        "sha256": sha256_file(manifest_path),
        "task_identity": manifest.get("task_identity"),
        "verifier_only_files": checked,
        "environment_lock": manifest.get("environment_lock"),
    }


def verify_search(search_root: Path) -> dict[str, Any]:
    complete_path = search_root / "search_complete.json"
    plan_path = search_root / "search_plan.json"
    if not complete_path.is_file() or not plan_path.is_file():
        raise ValueError("search root must contain search_complete.json and search_plan.json")
    complete = read_json(complete_path)
    plan = read_json(plan_path)
    if complete.get("contract_version") != "egab.vectorization_autoresearch_search.v1":
        raise ValueError("unsupported vectorization search completion contract")
    if complete.get("status") != "complete":
        raise ValueError("public search is not complete")
    if complete.get("endpoint_opened") is not False:
        raise ValueError("endpoint must still be sealed before scoring")
    if plan.get("status") != "frozen_before_model_proposals":
        raise ValueError("search plan was not frozen before proposals")
    freeze_hash = require_hash(complete.get("freeze_hash"), "search freeze_hash")
    if plan.get("freeze_hash") != freeze_hash:
        raise ValueError("search plan and completion freeze hashes differ")
    expected_proposals = int(plan.get("proposal_count", 0))
    expected_arms = int(plan.get("repeats", 0)) * len(ARMS)
    if complete.get("expected_proposal_count") != expected_proposals:
        raise ValueError("search proposal count differs from frozen plan")
    if complete.get("completed_proposal_count") != expected_proposals:
        raise ValueError("public search did not complete every proposal")
    if complete.get("expected_arm_count") != expected_arms or complete.get("completed_arm_count") != expected_arms:
        raise ValueError("public search did not complete every matched arm")
    if expected_arms <= 0 or expected_arms % len(ARMS):
        raise ValueError("frozen plan must contain complete four-arm blocks")
    manifest = verify_artifact_manifest(search_root, complete)
    final_candidates: list[dict[str, Any]] = []
    run_summary_hashes = complete.get("run_summary_hashes")
    if not isinstance(run_summary_hashes, dict) or len(run_summary_hashes) != expected_arms:
        raise ValueError("search completion has an incomplete run-summary hash map")
    repeats = expected_arms // len(ARMS)
    for repeat in range(1, repeats + 1):
        for arm in ARMS:
            slug = ARM_SLUGS[arm]
            relative_summary = Path("runs") / f"repeat-{repeat:02d}" / slug / "run_summary.json"
            summary_path = search_root / relative_summary
            if not summary_path.is_file() or run_summary_hashes.get(relative_summary.as_posix()) != sha256_file(summary_path):
                raise ValueError(f"run summary hash mismatch: {relative_summary}")
            summary = read_json(summary_path)
            if summary.get("status") != "complete" or summary.get("endpoint_opened") is not False:
                raise ValueError(f"run summary is not finalized and sealed: {relative_summary}")
            if summary.get("arm") != arm or summary.get("repeat") != repeat or summary.get("freeze_hash") != freeze_hash:
                raise ValueError(f"run summary identity mismatch: {relative_summary}")
            candidate_path = safe_child(
                search_root,
                (relative_summary.parent / "workspace" / "solution.py").as_posix(),
                "final candidate path",
            )
            candidate_hash = require_hash(summary.get("final_solution_hash"), f"{relative_summary}.final_solution_hash")
            if not candidate_path.is_file() or sha256_file(candidate_path) != candidate_hash:
                raise ValueError(f"final candidate hash mismatch: {relative_summary}")
            final_candidates.append(
                {
                    "repeat": repeat,
                    "arm": arm,
                    "candidate_id": summary.get("final_candidate_id"),
                    "candidate_path": candidate_path,
                    "candidate_relative_path": candidate_path.relative_to(search_root).as_posix(),
                    "candidate_sha256": candidate_hash,
                    "public_score": summary.get("final_public_score"),
                    "summary_relative_path": relative_summary.as_posix(),
                }
            )
    serialized_search = json.dumps(complete, ensure_ascii=False, sort_keys=True)
    if "verifier_bundle" in serialized_search or "verifier_bundle" in json.dumps(plan, ensure_ascii=False, sort_keys=True):
        raise ValueError("search artifacts expose verifier_bundle identity")
    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or len(schedule) != repeats:
        raise ValueError("frozen search schedule is incomplete")
    candidates_by_identity = {
        (int(row["repeat"]), str(row["arm"])): row for row in final_candidates
    }
    scheduled_candidates: list[dict[str, Any]] = []
    for expected_repeat, row in enumerate(schedule, start=1):
        if not isinstance(row, dict) or row.get("repeat") != expected_repeat:
            raise ValueError("frozen search schedule repeat identities are not contiguous")
        arm_order = row.get("arm_order")
        if not isinstance(arm_order, list) or set(arm_order) != set(ARMS) or len(arm_order) != len(ARMS):
            raise ValueError(f"frozen search schedule has an invalid arm order for repeat {expected_repeat}")
        scheduled_candidates.extend(
            candidates_by_identity[(expected_repeat, arm)] for arm in arm_order
        )
    return {
        "search_complete_hash": sha256_file(complete_path),
        "search_plan_hash": sha256_file(plan_path),
        "freeze_hash": freeze_hash,
        "repeat_count": repeats,
        "proposal_count": expected_proposals,
        "arm_count": expected_arms,
        "artifact_manifest": manifest,
        "final_candidates": scheduled_candidates,
        "primary_comparison": plan.get("primary_comparison"),
    }


def evaluate_candidate(
    candidate: dict[str, Any],
    *,
    verifier_root: Path,
    output_root: Path,
    timeout: int,
) -> dict[str, Any]:
    report_relative = Path("endpoint_reports") / f"repeat-{candidate['repeat']:02d}" / f"{ARM_SLUGS[candidate['arm']]}.json"
    report_path = output_root / report_relative
    report_path.unlink(missing_ok=True)
    workspace = candidate["candidate_path"].parent
    command = [
        sys.executable,
        str(verifier_root / "evaluate.py"),
        "--workspace",
        str(workspace),
        "--config",
        str(verifier_root / "config.json"),
        "--environment-lock",
        str(verifier_root / "environment_lock.json"),
        "--output",
        str(report_path),
    ]
    allowed_environment = {key: value for key, value in os.environ.items() if key in {"PATH", "LANG", "LC_ALL", "TMPDIR"}}
    allowed_environment["PYTHONHASHSEED"] = "0"
    try:
        completed = subprocess.run(
            command,
            cwd=workspace,
            env=allowed_environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
        if report_path.is_file():
            report = read_json(report_path)
        else:
            report = {"status": "failed", "valid_endpoint": False, "errors": ["evaluator wrote no report"]}
        if completed.returncode != 0 and report.get("status") == "ok":
            report["status"] = "failed"
            report["valid_endpoint"] = False
            report["endpoint_value"] = None
            report.setdefault("errors", []).append(f"evaluator returned {completed.returncode}")
    except subprocess.TimeoutExpired:
        report = {
            "status": "failed",
            "valid_endpoint": False,
            "endpoint_value": None,
            "errors": [f"evaluator timed out after {timeout} seconds"],
        }
        write_json(report_path, report)
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        report = {
            "status": "failed",
            "valid_endpoint": False,
            "endpoint_value": None,
            "errors": [f"evaluator invocation failed: {type(exc).__name__}: {exc}"],
        }
        write_json(report_path, report)
    return {
        "repeat": candidate["repeat"],
        "arm": candidate["arm"],
        "candidate_id": candidate["candidate_id"],
        "candidate_path": candidate["candidate_relative_path"],
        "candidate_sha256": candidate["candidate_sha256"],
        "public_score": candidate["public_score"],
        "report_path": report_relative.as_posix(),
        "report_sha256": sha256_file(report_path),
        "status": report.get("status"),
        "valid_endpoint": report.get("valid_endpoint") is True and isinstance(report.get("endpoint_value"), (int, float)),
        "endpoint_name": report.get("endpoint_name"),
        "endpoint_value": report.get("endpoint_value") if report.get("valid_endpoint") is True else None,
        "metric_direction": report.get("metric_direction"),
        "errors": report.get("errors", []),
    }


def exact_sign_test(values: list[float]) -> dict[str, Any]:
    nonzero = [value for value in values if value != 0]
    if not nonzero:
        return {"n": 0, "positive": 0, "negative": 0, "ties": len(values), "p_value": 1.0}
    positive = sum(value > 0 for value in nonzero)
    negative = len(nonzero) - positive
    tail = min(positive, negative)
    probability = sum(math.comb(len(nonzero), index) for index in range(tail + 1)) / (2 ** len(nonzero))
    return {
        "n": len(nonzero),
        "positive": positive,
        "negative": negative,
        "ties": len(values) - len(nonzero),
        "p_value": round(min(1.0, 2.0 * probability), 8),
    }


def bootstrap_interval(values: list[float], *, seed: int) -> list[float] | None:
    if not values:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        means.append(statistics.mean(rng.choice(values) for _ in values))
    means.sort()
    return [round(means[int(0.025 * len(means))], 8), round(means[int(0.975 * len(means))], 8)]


def compare(analysis_rows: list[dict[str, Any]], left: str, right: str) -> dict[str, Any]:
    pairs: list[dict[str, Any]] = []
    for repeat in sorted({int(row["repeat"]) for row in analysis_rows}):
        rows = {row["arm"]: row for row in analysis_rows if int(row["repeat"]) == repeat}
        if left not in rows or right not in rows or not rows[left]["valid_endpoint"] or not rows[right]["valid_endpoint"]:
            continue
        left_value = float(rows[left]["endpoint_value"])
        right_value = float(rows[right]["endpoint_value"])
        if left_value <= 0 or right_value <= 0:
            continue
        pairs.append(
            {
                "repeat": repeat,
                "left": left,
                "right": right,
                "left_value": left_value,
                "right_value": right_value,
                "left_minus_right_seconds": left_value - right_value,
                "relative_delta_left_minus_right": left_value / right_value - 1.0,
                "log_ratio_left_over_right": math.log(left_value / right_value),
            }
        )
    relative = [row["relative_delta_left_minus_right"] for row in pairs]
    log_ratios = [row["log_ratio_left_over_right"] for row in pairs]
    return {
        "left": left,
        "right": right,
        "valid_block_count": len(pairs),
        "excluded_block_count": len(analysis_rows) // len(ARMS) - len(pairs),
        "wins_left_lower": sum(row["left_value"] < row["right_value"] for row in pairs),
        "ties": sum(row["left_value"] == row["right_value"] for row in pairs),
        "wins_right_lower": sum(row["left_value"] > row["right_value"] for row in pairs),
        "mean_relative_delta": statistics.mean(relative) if relative else None,
        "median_relative_delta": statistics.median(relative) if relative else None,
        "mean_log_ratio": statistics.mean(log_ratios) if log_ratios else None,
        "bootstrap_mean_relative_delta_95ci": bootstrap_interval(relative, seed=20260810),
        "sign_test_relative_delta": exact_sign_test(relative),
        "pairs": pairs,
    }


def recommendation(
    primary: dict[str, Any],
    practical: float,
    harm: float,
    alpha: float,
    min_valid_blocks: int,
) -> str:
    if primary["valid_block_count"] < min_valid_blocks:
        return "INSUFFICIENT_VALID_BLOCKS"
    mean_delta = primary["mean_relative_delta"]
    p_value = primary["sign_test_relative_delta"]["p_value"]
    if mean_delta is None:
        return "INSUFFICIENT_VALID_BLOCKS"
    if mean_delta <= -practical and p_value <= alpha and primary["wins_right_lower"] == 0:
        return "ENDPOINT_IMPROVEMENT"
    if mean_delta >= harm and p_value <= alpha and primary["wins_left_lower"] == 0:
        return "ENDPOINT_HARM"
    return "NO_CLEAR_ENDPOINT_EFFECT"


def build_analysis(
    observations: list[dict[str, Any]],
    *,
    practical: float,
    harm: float,
    alpha: float,
    min_valid_blocks: int = 12,
) -> dict[str, Any]:
    primary = compare(observations, "ADAPTIVE_PRIOR", "STATIC_CARDS")
    primary["practical_relative_improvement"] = practical
    primary["harm_relative_increase"] = harm
    primary["alpha"] = alpha
    primary["minimum_valid_blocks"] = min_valid_blocks
    primary["recommendation"] = recommendation(
        primary,
        practical,
        harm,
        alpha,
        min_valid_blocks,
    )
    return {
        "contract_version": ANALYSIS_VERSION,
        "status": "ok",
        "estimand": "matched repeat endpoint runtime, ADAPTIVE_PRIOR relative to STATIC_CARDS",
        "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
        "metric_direction": "lower",
        "primary": primary,
        "secondary": {
            "static_cards_vs_evidence_prose": compare(observations, "STATIC_CARDS", "EVIDENCE_PROSE"),
            "evidence_prose_vs_native": compare(observations, "EVIDENCE_PROSE", "NATIVE"),
            "adaptive_prior_vs_native": compare(observations, "ADAPTIVE_PRIOR", "NATIVE"),
        },
        "claim_scope": "within_task_endpoint_descriptive",
        "claim_boundary": (
            "A four-arm endpoint result on one hardened task is not independent-task confirmation "
            "or broad scientific-agent generalization."
        ),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", type=Path, required=True)
    parser.add_argument("--materialized-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--open", action="store_true", help="Run the sealed verifier endpoint after audit.")
    parser.add_argument("--audit-only", action="store_true", help="Audit inputs without running the endpoint.")
    parser.add_argument(
        "--analysis-contract",
        type=Path,
        help="Frozen post-search, pre-endpoint analysis contract required by --open.",
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--evaluator-timeout", type=int, default=180)
    args = parser.parse_args(argv)
    if args.open and args.audit_only:
        parser.error("--open and --audit-only are mutually exclusive")
    if not args.open and not args.audit_only:
        parser.error("choose --audit-only or explicit --open")
    if args.open and args.analysis_contract is None:
        parser.error("--open requires --analysis-contract")
    if args.evaluator_timeout <= 0:
        parser.error("evaluator timeout must be positive")
    return args


def load_analysis_contract(
    path: Path,
    *,
    search: dict[str, Any],
    materialized: dict[str, Any],
) -> dict[str, Any]:
    resolved = path.expanduser().resolve()
    payload = read_json(resolved)
    if payload.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported vectorization endpoint analysis contract")
    if payload.get("frozen_before_endpoint") is not True:
        raise ValueError("analysis contract must be frozen before endpoint opening")
    expected = {
        "search_complete_hash": search["search_complete_hash"],
        "freeze_hash": search["freeze_hash"],
        "materialization_manifest_hash": materialized["sha256"],
        "primary_comparison": "ADAPTIVE_PRIOR - STATIC_CARDS",
        "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
        "metric_direction": "lower",
    }
    for field, value in expected.items():
        if payload.get(field) != value:
            raise ValueError(f"analysis contract {field} does not match audited inputs")
    for field in ("practical_relative_improvement", "harm_relative_increase"):
        value = payload.get(field)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= float(value) <= 1:
            raise ValueError(f"analysis contract {field} must be in [0, 1]")
    alpha = payload.get("alpha")
    if not isinstance(alpha, (int, float)) or isinstance(alpha, bool) or not 0 < float(alpha) < 1:
        raise ValueError("analysis contract alpha must be in (0, 1)")
    minimum = payload.get("minimum_valid_blocks")
    if not isinstance(minimum, int) or isinstance(minimum, bool) or not 1 <= minimum <= search["repeat_count"]:
        raise ValueError("analysis contract minimum_valid_blocks is invalid")
    if payload.get("bootstrap_samples") != BOOTSTRAP_SAMPLES:
        raise ValueError(f"analysis contract bootstrap_samples must be {BOOTSTRAP_SAMPLES}")
    return {**payload, "path": str(resolved), "sha256": sha256_file(resolved)}


def run(args: argparse.Namespace) -> dict[str, Any]:
    search_root = args.search_root.expanduser().resolve()
    materialized_root = args.materialized_root.expanduser().resolve()
    output_root = args.output_root.expanduser().resolve()
    assert_disjoint(output_root, search_root, materialized_root)
    if output_root.exists() and any(output_root.iterdir()) and not args.overwrite:
        raise ValueError(f"output root exists and is non-empty; pass --overwrite: {output_root}")
    output_root.mkdir(parents=True, exist_ok=True)
    search = verify_search(search_root)
    materialized = verify_materialization(materialized_root)
    audit = {
        "contract_version": VERSION,
        "status": "ok",
        "ready": True,
        "search": {key: value for key, value in search.items() if key != "final_candidates"},
        "materialization": materialized,
        "candidate_count": len(search["final_candidates"]),
        "endpoint_opened": False,
        "claim_boundary": "Audit readiness is not endpoint efficacy evidence.",
    }
    write_json(output_root / "endpoint_audit.json", audit)
    if args.audit_only:
        return {**audit, "output": str(output_root / "endpoint_audit.json")}
    if search.get("primary_comparison") != "ADAPTIVE_PRIOR - STATIC_CARDS":
        raise ValueError("frozen search primary comparison is not ADAPTIVE_PRIOR - STATIC_CARDS")
    analysis_contract = load_analysis_contract(
        args.analysis_contract,
        search=search,
        materialized=materialized,
    )
    verifier_root = materialized_root / "verifier_bundle"
    observations: list[dict[str, Any]] = []
    for index, candidate in enumerate(search["final_candidates"]):
        print(f"endpoint evaluation {index + 1}/{len(search['final_candidates'])}: repeat={candidate['repeat']} arm={candidate['arm']}", flush=True)
        observations.append(
            evaluate_candidate(
                candidate,
                verifier_root=verifier_root,
                output_root=output_root,
                timeout=args.evaluator_timeout,
            )
        )
    observations_payload = {
        "contract_version": OBSERVATIONS_VERSION,
        "status": "ok",
        "search_complete_hash": search["search_complete_hash"],
        "materialization_manifest_hash": materialized["sha256"],
        "analysis_contract_hash": analysis_contract["sha256"],
        "freeze_hash": search["freeze_hash"],
        "observations": observations,
    }
    write_json(output_root / "endpoint_observations.json", observations_payload)
    analysis = build_analysis(
        observations,
        practical=float(analysis_contract["practical_relative_improvement"]),
        harm=float(analysis_contract["harm_relative_increase"]),
        alpha=float(analysis_contract["alpha"]),
        min_valid_blocks=int(analysis_contract["minimum_valid_blocks"]),
    )
    analysis.update(
        {
            "search_complete_hash": search["search_complete_hash"],
            "materialization_manifest_hash": materialized["sha256"],
            "analysis_contract_hash": analysis_contract["sha256"],
            "freeze_hash": search["freeze_hash"],
            "observation_count": len(observations),
        }
    )
    write_json(output_root / "endpoint_analysis.json", analysis)
    opened = {
        "contract_version": f"{VERSION}.opened",
        "status": "complete",
        "endpoint_opened": True,
        "search_complete_hash": search["search_complete_hash"],
        "materialization_manifest_hash": materialized["sha256"],
        "analysis_contract_hash": analysis_contract["sha256"],
        "freeze_hash": search["freeze_hash"],
        "observation_count": len(observations),
        "valid_observation_count": sum(row["valid_endpoint"] for row in observations),
        "analysis_path": "endpoint_analysis.json",
        "claim_scope": analysis["claim_scope"],
        "claim_boundary": analysis["claim_boundary"],
    }
    write_json(output_root / "endpoint_opened.json", opened)
    endpoint_manifest = {
        "contract_version": f"{VERSION}.manifest",
        "search_complete_hash": search["search_complete_hash"],
        "materialization_manifest_hash": materialized["sha256"],
        "analysis_contract_hash": analysis_contract["sha256"],
        "freeze_hash": search["freeze_hash"],
        "files": {
            path.relative_to(output_root).as_posix(): sha256_file(path)
            for path in sorted(output_root.rglob("*"))
            if path.is_file() and path.name != "endpoint_manifest.json"
        },
    }
    write_json(output_root / "endpoint_manifest.json", endpoint_manifest)
    return {**opened, "analysis": analysis, "output": str(output_root)}


def main(argv: list[str] | None = None) -> int:
    try:
        result = run(parse_args(argv))
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return fail(str(exc))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
