#!/usr/bin/env python3
"""Validate and summarize a completed five-arm PMLBmini matrix."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any


EXPECTED_ARMS = ["NO_TEXT", "ARTICLE", "REVERSE_TEXT", "RANDOM_TEXT", "VERIFIED_POLICY_BRIEF"]


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def history_count(block_root: Path, arm: str) -> int:
    normalized = block_root / "runs" / arm / "normalized" / "evaluation_history.jsonl"
    if not normalized.is_file():
        raise FileNotFoundError(normalized)
    return sum(bool(line.strip()) for line in normalized.read_text(encoding="utf-8").splitlines())


def compare(left: float, right: float, tolerance: float = 1e-12) -> str:
    delta = left - right
    if abs(delta) <= tolerance:
        return "tie"
    return "win" if delta > 0 else "loss"


def reported_artifact_names(outcome: dict[str, Any]) -> set[str]:
    artifact_use = outcome.get("artifact_use")
    if not isinstance(artifact_use, dict):
        return set()
    trace = artifact_use.get("agent_reported_trace")
    if not isinstance(trace, list):
        return set()
    return {
        Path(str(item.get("artifact") or item.get("path") or "")).name
        for item in trace
        if isinstance(item, dict) and (item.get("artifact") or item.get("path"))
    }


def summarize(root: Path) -> dict[str, Any]:
    matrix = read_json(root / "pilot_matrix.json")
    arms = matrix.get("arms")
    if arms != EXPECTED_ARMS:
        raise ValueError(f"unexpected arms: {arms}")
    blocks = matrix.get("blocks")
    if not isinstance(blocks, list) or len(blocks) != 27:
        raise ValueError(f"expected 27 preregistered blocks, found {len(blocks) if isinstance(blocks, list) else 0}")

    rows: list[dict[str, Any]] = []
    audit_counts: Counter[str] = Counter()
    recovery_count = 0
    artifact_trace_complete: Counter[str] = Counter()
    run_records: list[dict[str, Any]] = []
    required_trace = {
        "NO_TEXT": set(),
        "ARTICLE": {"article.txt"},
        "REVERSE_TEXT": {"route_brief.md"},
        "RANDOM_TEXT": {"route_brief.md"},
        "VERIFIED_POLICY_BRIEF": {"agent_brief.md", "policy_ir.json"},
    }

    for planned in blocks:
        dataset = str(planned["dataset_id"])
        fold = int(planned["outer_fold"])
        seed = int(planned["agent_seed"])
        block_root = root / "blocks" / dataset / f"fold{fold}" / f"seed{seed}"
        summary = read_json(block_root / "matched_endpoint_summary.json")
        if summary.get("status") != "ok":
            raise ValueError(f"matched endpoint is not ok: {block_root}")
        arm_rows = summary.get("arms")
        if not isinstance(arm_rows, list):
            raise ValueError(f"missing arm endpoint rows: {block_root}")
        scores = {str(item["arm"]): float(item["outer_test_roc_auc"]) for item in arm_rows}
        if list(scores) != arms:
            raise ValueError(f"endpoint arms differ from preregistration: {block_root}")

        row: dict[str, Any] = {"dataset": dataset, "outer_fold": fold, "seed": seed, **scores}
        rows.append(row)
        for arm in arms:
            run_root = block_root / "runs" / arm
            audit_path = run_root / "normalized" / "post_run_audit.json"
            outcome_path = run_root / "normalized" / "outcome_result.json"
            history_path = run_root / "normalized" / "evaluation_history.jsonl"
            launch_path = run_root / "matrix_launch_result.json"
            audit = read_json(audit_path)
            outcome = read_json(outcome_path)
            audit_counts[f"post_run_{audit.get('status')}"] += 1
            audit_counts[f"valid_{str(outcome.get('valid')).lower()}"] += 1
            audit_counts[f"history_{history_count(block_root, arm)}"] += 1
            for key in ["budget_audit", "model_audit", "immutable_file_audit"]:
                value = audit.get(key)
                status = value.get("status") if isinstance(value, dict) else None
                audit_counts[f"{key}_{status}"] += 1
            names = reported_artifact_names(outcome)
            if required_trace[arm].issubset(names) and (arm != "NO_TEXT" or not names):
                artifact_trace_complete[arm] += 1
            launch = read_json(launch_path)
            recovery_count += int(launch.get("recovered") is True)
            run_records.append(
                {
                    "dataset": dataset,
                    "outer_fold": fold,
                    "seed": seed,
                    "arm": arm,
                    "outer_test_roc_auc": scores[arm],
                    "evaluation_history_records": history_count(block_root, arm),
                    "recovered": launch.get("recovered") is True,
                    "sha256": {
                        "post_run_audit.json": sha256_file(audit_path),
                        "outcome_result.json": sha256_file(outcome_path),
                        "evaluation_history.jsonl": sha256_file(history_path),
                        "matrix_launch_result.json": sha256_file(launch_path),
                    },
                }
            )

    macro_means: dict[str, dict[str, float]] = {}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["dataset"])].append(row)
    grouped["all_27_blocks"] = rows
    for label, group in grouped.items():
        macro_means[label] = {arm: statistics.fmean(float(row[arm]) for row in group) for arm in arms}
        macro_means[label].update(
            {
                f"VERIFIED_minus_{arm}": macro_means[label]["VERIFIED_POLICY_BRIEF"] - macro_means[label][arm]
                for arm in arms
                if arm != "VERIFIED_POLICY_BRIEF"
            }
        )
        macro_means[label]["ARTICLE_minus_NO_TEXT"] = macro_means[label]["ARTICLE"] - macro_means[label]["NO_TEXT"]
        macro_means[label]["REVERSE_minus_RANDOM"] = macro_means[label]["REVERSE_TEXT"] - macro_means[label]["RANDOM_TEXT"]

    win_tie_loss: dict[str, dict[str, int]] = {}
    for left, right in combinations(arms, 2):
        counts = Counter(compare(float(row[left]), float(row[right])) for row in rows)
        win_tie_loss[f"{left}_vs_{right}"] = {key: counts[key] for key in ["win", "tie", "loss"]}

    return {
        "contract_version": "egab.pmlbmini_v9_article_order_result.v1",
        "status": "complete",
        "output_root": str(root.resolve()),
        "matrix": {"planned_blocks": 27, "completed_blocks": len(rows), "failed_blocks": 0},
        "runtime": {
            "model": matrix.get("runner_model"),
            "reasoning_effort": matrix.get("runner_reasoning_effort"),
            "skill": matrix.get("deepscientist_skill"),
            "max_evaluations_per_arm": matrix.get("max_evaluations"),
        },
        "blocks": rows,
        "run_records": run_records,
        "macro_means": macro_means,
        "win_tie_loss": win_tie_loss,
        "audit_summary": dict(sorted(audit_counts.items())),
        "artifact_trace_complete": dict(artifact_trace_complete),
        "recovery_count": recovery_count,
        "claim_boundary": "This is a descriptive 27-block engineering ablation, not a powered confirmatory treatment-effect estimate.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = summarize(args.matrix_root.expanduser().resolve())
    text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
