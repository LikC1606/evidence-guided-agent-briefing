#!/usr/bin/env python3
"""Evaluate whether retrieval artifacts are strong enough to seed EGAB memo/brief generation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


QUALITY_VERSION = "egab.retrieval_quality_gate.v1"
IMPLEMENTATION_MARKERS = {"implementation", "github", "official_docs", "docs", "repository", "code"}
NEGATIVE_MARKERS = {"negative", "failure", "limitation", "contradiction", "risk", "oom", "instability"}
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MISSING_CHECK_REGISTRY_PATH = ROOT / "configs" / "missing_check_registry.json"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--pass-threshold", type=float, default=0.75)
    parser.add_argument("--missing-check-registry", type=Path, default=DEFAULT_MISSING_CHECK_REGISTRY_PATH)
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
    return parser.parse_args(argv)


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def load_missing_check_registry(path: Path) -> set[str]:
    payload = read_json(path.expanduser())
    if not isinstance(payload, dict):
        return set()
    keys = payload.get("recommended_repair_template_keys")
    return {str(key) for key in keys} if isinstance(keys, list) else set()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def load_nonpaper_records(task_root: Path) -> list[dict[str, Any]]:
    payload = read_json(task_root / "retrieval" / "nonpaper_sources" / "nonpaper_sources.json")
    if not isinstance(payload, dict):
        return []
    records = payload.get("records")
    return [record for record in records if isinstance(record, dict)] if isinstance(records, list) else []


def text_blob(record: dict[str, Any]) -> str:
    fields = [
        record.get("provider"),
        record.get("source_type"),
        record.get("bucket"),
        record.get("title"),
        record.get("abstract"),
        record.get("summary_excerpt"),
        record.get("query"),
        record.get("url"),
    ]
    return " ".join(str(field or "") for field in fields).lower()


def has_marker(record: dict[str, Any], markers: set[str]) -> bool:
    blob = text_blob(record)
    return any(marker in blob for marker in markers)


def source_types(records: list[dict[str, Any]]) -> set[str]:
    return {str(record.get("source_type") or record.get("provider") or "unknown") for record in records}


def relevance_scores(records: list[dict[str, Any]]) -> list[float]:
    scores: list[float] = []
    for record in records:
        value = record.get("task_relevance_score")
        try:
            scores.append(float(value))
        except (TypeError, ValueError):
            continue
    return scores


def quality_round_counts(report: Any) -> tuple[int, int, int, int, list[str]]:
    if not isinstance(report, dict):
        return 0, 0, 0, 0, ["missing retrieval_quality_report.json"]
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    rounds = report.get("rounds") if isinstance(report.get("rounds"), list) else []
    round_count = int(summary.get("round_count") or len(rounds) or 0)
    good = int(summary.get("good_rounds") or sum(1 for item in rounds if isinstance(item, dict) and item.get("status") == "good"))
    repair = int(summary.get("repair_rounds") or sum(1 for item in rounds if isinstance(item, dict) and item.get("status") == "needs_query_repair"))
    thin = int(summary.get("thin_rounds") or sum(1 for item in rounds if isinstance(item, dict) and item.get("status") == "too_thin"))
    errors = summary.get("errors") if isinstance(summary.get("errors"), list) else []
    return round_count, good, repair, thin, [str(error) for error in errors]


def score_task(task_root: Path, pass_threshold: float, missing_check_registry: Path = DEFAULT_MISSING_CHECK_REGISTRY_PATH) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    missing_check_registry = missing_check_registry.expanduser().resolve()
    repair_template_keys = load_missing_check_registry(missing_check_registry)
    records = read_jsonl(task_root / "retrieval" / "raw_results.jsonl")
    nonpaper_records = load_nonpaper_records(task_root)
    all_records = records + nonpaper_records
    report = read_json(task_root / "retrieval" / "retrieval_quality_report.json")
    round_count, good_round_count, repair_round_count, thin_round_count, errors = quality_round_counts(report)
    scores = relevance_scores(records)
    mean_relevance = sum(scores) / len(scores) if scores else 0.0
    types = source_types(all_records)
    checks = {
        "retrieval_artifacts_present": bool(records) and isinstance(report, dict),
        "good_rounds": round_count > 0 and good_round_count / max(round_count, 1) >= 0.5,
        "not_too_thin": thin_round_count == 0,
        "multi_source_coverage": len(types) >= 2,
        "implementation_coverage": any(has_marker(record, IMPLEMENTATION_MARKERS) for record in all_records),
        "negative_or_failure_coverage": any(has_marker(record, NEGATIVE_MARKERS) for record in all_records),
        "task_relevance": mean_relevance >= 0.5,
        "provider_errors_absent": not errors,
    }
    score = sum(1 for value in checks.values() if value) / len(checks)
    missing = [name for name, passed in checks.items() if not passed]
    repair_template_missing = [name for name in missing if name in repair_template_keys]
    return {
        "contract_version": QUALITY_VERSION,
        "status": "ok" if score >= pass_threshold else "failed",
        "task_root": str(task_root),
        "score": score,
        "passed": score >= pass_threshold,
        "pass_threshold": pass_threshold,
        "checks": checks,
        "missing_checks": missing,
        "missing_check_registry_path": str(missing_check_registry),
        "repair_template_missing_checks": repair_template_missing,
        "candidate_count": len(records),
        "nonpaper_count": len(nonpaper_records),
        "source_types": sorted(types),
        "round_count": round_count,
        "good_round_count": good_round_count,
        "repair_round_count": repair_round_count,
        "thin_round_count": thin_round_count,
        "mean_task_relevance": mean_relevance,
        "provider_errors": errors,
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = score_task(args.task_root, args.pass_threshold, args.missing_check_registry)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
