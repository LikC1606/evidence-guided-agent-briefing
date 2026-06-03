#!/usr/bin/env python3
"""Evaluate internal EGAB trace JSONL for memo-to-brief regression quality."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


QUALITY_VERSION = "egab.internal_trace_quality.v1"
EVIDENCE_ID_PATTERN = re.compile(r"\bE(?:\d[A-Za-z0-9_-]*|_[A-Za-z0-9_-]+)\b")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces-jsonl", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--pass-threshold", type=float, default=1.0)
    return parser.parse_args()


def read_traces(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def evidence_ids_from_text(text: str) -> set[str]:
    return set(EVIDENCE_ID_PATTERN.findall(text))


def registry_evidence_ids(row: dict[str, Any]) -> set[str]:
    values = row.get("registry_evidence_ids")
    if not isinstance(values, list):
        return set()
    return {str(value).strip() for value in values if str(value).strip()}


def has_claim_boundary(text: str) -> bool:
    lowered = text.lower()
    boundary_markers = [
        "claim boundary",
        "claim-boundary",
        "claim_boundar",
        "route priority only",
        "route-priority evidence only",
        "route prioritization only",
        "route selection only",
        "route-selection context only",
        "route-selection only",
        "not endpoint evidence",
        "not endpoint proof",
        "not endpoint superiority",
        "do not infer endpoint improvement",
        "endpoint claims require",
    ]
    if any(marker in lowered for marker in boundary_markers):
        return True
    return "do not treat" in lowered and ("endpoint proof" in lowered or "endpoint evidence" in lowered)


def score_trace(row: dict[str, Any], pass_threshold: float) -> dict[str, Any]:
    texts = row.get("texts") if isinstance(row.get("texts"), dict) else {}
    reviewed_memo = str(texts.get("reviewed_memo", ""))
    agent_brief = str(texts.get("agent_brief", ""))
    reviewed_ids = evidence_ids_from_text(reviewed_memo)
    brief_ids = evidence_ids_from_text(agent_brief)
    required_ids = reviewed_ids or registry_evidence_ids(row) or brief_ids
    checks = {
        "reviewed_memo_present": bool(reviewed_memo.strip()),
        "brief_present": bool(agent_brief.strip()),
        "evidence_id_preserved": bool(required_ids) and required_ids.issubset(brief_ids),
        "claim_boundary_preserved": has_claim_boundary(reviewed_memo) and has_claim_boundary(agent_brief),
    }
    score = sum(1 for value in checks.values() if value) / len(checks)
    return {
        "trace_id": row.get("trace_id", ""),
        "content_hash": row.get("content_hash", ""),
        "score": score,
        "passed": score >= pass_threshold,
        "checks": checks,
        "missing_checks": [name for name, passed in checks.items() if not passed],
    }


def write_outputs(traces_jsonl: Path, output_dir: Path, pass_threshold: float) -> dict[str, Any]:
    traces = read_traces(traces_jsonl)
    scored = [score_trace(row, pass_threshold) for row in traces]
    pass_count = sum(1 for row in scored if row["passed"])
    mean_score = sum(float(row["score"]) for row in scored) / len(scored) if scored else 0.0
    report = {
        "contract_version": QUALITY_VERSION,
        "status": "ok",
        "traces_jsonl": str(traces_jsonl.resolve()),
        "trace_count": len(scored),
        "pass_count": pass_count,
        "mean_score": mean_score,
        "pass_threshold": pass_threshold,
        "traces": scored,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_json = output_dir / "trace_quality_report.json"
    report_md = output_dir / "trace_quality_report.md"
    failure_json = output_dir / "trace_failure_report.json"
    failure_md = output_dir / "trace_failure_report.md"
    report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(report_md, report)
    failure_report = build_failure_report(scored, traces_jsonl)
    failure_json.write_text(json.dumps(failure_report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_failure_markdown(failure_md, failure_report)
    return {
        "status": "ok",
        "trace_count": len(scored),
        "pass_count": pass_count,
        "mean_score": mean_score,
        "trace_quality_report": str(report_json.resolve()),
        "trace_failure_report": str(failure_json.resolve()),
    }


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Internal Trace Quality Report",
        "",
        f"- Trace count: {report['trace_count']}",
        f"- Pass count: {report['pass_count']}",
        f"- Mean score: {report['mean_score']:.4f}",
        "",
        "| trace | score | passed | missing checks |",
        "|---|---:|---|---|",
    ]
    for row in report["traces"]:
        missing = ", ".join(row["missing_checks"]) if row["missing_checks"] else ""
        lines.append(f"| {row['trace_id']} | {row['score']:.4f} | {row['passed']} | {missing} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_failure_report(scored: list[dict[str, Any]], traces_jsonl: Path) -> dict[str, Any]:
    failures = [row for row in scored if not row["passed"]]
    missing_check_counts: dict[str, int] = {}
    failures_by_check: dict[str, list[str]] = {}
    for row in failures:
        trace_id = str(row.get("trace_id", ""))
        for check in row.get("missing_checks", []):
            check_name = str(check)
            missing_check_counts[check_name] = missing_check_counts.get(check_name, 0) + 1
            failures_by_check.setdefault(check_name, []).append(trace_id)
    return {
        "contract_version": "egab.internal_trace_failure_report.v1",
        "status": "ok",
        "traces_jsonl": str(traces_jsonl.resolve()),
        "failure_count": len(failures),
        "missing_check_counts": dict(sorted(missing_check_counts.items())),
        "failures_by_check": {key: sorted(value) for key, value in sorted(failures_by_check.items())},
        "failures": failures,
    }


def write_failure_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Internal Trace Failure Report",
        "",
        f"- Failure count: {report['failure_count']}",
        "",
        "## Missing Check Counts",
        "",
        "| check | count |",
        "|---|---:|",
    ]
    for check, count in report["missing_check_counts"].items():
        lines.append(f"| {check} | {count} |")
    lines.extend(["", "## Failures By Check", ""])
    for check, trace_ids in report["failures_by_check"].items():
        lines.append(f"### {check}")
        lines.extend(f"- {trace_id}" for trace_id in trace_ids)
        lines.append("")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    payload = write_outputs(args.traces_jsonl.expanduser(), args.output_dir.expanduser(), args.pass_threshold)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
