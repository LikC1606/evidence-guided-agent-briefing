#!/usr/bin/env python3
"""Generate a paper-facing EGAB experiment report from validated artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.experiment_report.v1"
ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def fmt(value: object) -> str:
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):.6f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(value)


def process_arms(payload: dict[str, Any]) -> list[str]:
    return [str(row.get("arm", "")) for row in payload.get("arms", []) if isinstance(row, dict) and row.get("arm")]


def endpoint_arms(payload: dict[str, Any]) -> list[str]:
    return [str(row.get("arm", "")) for row in payload.get("arms", []) if isinstance(row, dict) and row.get("arm")]


def comparison_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("comparisons", [])
    return [row for row in rows if isinstance(row, dict)]


def matched_seed_count_min(rows: list[dict[str, Any]]) -> int:
    counts = [row.get("matched_seed_count") for row in rows if isinstance(row.get("matched_seed_count"), int)]
    return min(counts) if counts else 0


def proxy_review_not_human_validation(protocol: dict[str, Any]) -> bool:
    text = json.dumps(protocol.get("claim_boundaries", []), ensure_ascii=False).lower()
    return "proxy review" in text and "not independent human validation" in text


def valid_run_summary(payload: dict[str, Any]) -> dict[str, Any]:
    tables = payload.get("tables", {})
    if not isinstance(tables, dict) or not tables:
        return {"included_rows": 0, "excluded_rows": 0, "matched_seeds": [], "arms": []}
    table = next(iter(tables.values()))
    return table if isinstance(table, dict) else {"included_rows": 0, "excluded_rows": 0, "matched_seeds": [], "arms": []}


def build_report(
    *,
    protocol_path: Path,
    valid_run_summary_path: Path,
    process_metrics_path: Path,
    endpoint_metrics_path: Path,
    endpoint_comparison_path: Path,
    process_comparison_path: Path | None = None,
) -> dict[str, Any]:
    protocol = read_json(protocol_path)
    valid_runs = read_json(valid_run_summary_path)
    process_metrics = read_json(process_metrics_path)
    endpoint_metrics = read_json(endpoint_metrics_path)
    endpoint_comparison = read_json(endpoint_comparison_path)
    process_comparison = read_json(process_comparison_path) if process_comparison_path else {}
    endpoint_comparisons = comparison_rows(endpoint_comparison)
    process_comparisons = comparison_rows(process_comparison)
    valid_summary = valid_run_summary(valid_runs)
    return {
        "contract_version": CONTRACT_VERSION,
        "experiment_name": protocol.get("experiment_name", ""),
        "objective": protocol.get("objective", ""),
        "artifacts": {
            "protocol": display_path(protocol_path),
            "valid_run_summary": display_path(valid_run_summary_path),
            "process_metrics": display_path(process_metrics_path),
            "endpoint_metrics": display_path(endpoint_metrics_path),
            "endpoint_comparison": display_path(endpoint_comparison_path),
            "process_comparison": display_path(process_comparison_path) if process_comparison_path else "",
        },
        "arms": [row.get("name", "") for row in protocol.get("arms", []) if isinstance(row, dict)],
        "primary_comparison": protocol.get("primary_comparison", {}),
        "evidence_pool_control": protocol.get("evidence_pool_control", {}),
        "secondary_comparisons": protocol.get("secondary_comparisons", []),
        "diagnostic_arms": protocol.get("diagnostic_arms", []),
        "diagnostic_comparisons": protocol.get("diagnostic_comparisons", []),
        "matched_factors": protocol.get("matched_factors", {}),
        "claim_boundaries": protocol.get("claim_boundaries", []),
        "valid_run_summary": {
            "included_rows": valid_summary.get("included_rows", 0),
            "excluded_rows": valid_summary.get("excluded_rows", 0),
            "matched_seeds": valid_summary.get("matched_seeds", []),
            "arms": valid_summary.get("arms", []),
            "preflight_verified": valid_summary.get("preflight_verified", False),
        },
        "process_arms": process_arms(process_metrics),
        "endpoint_arms": endpoint_arms(endpoint_metrics),
        "endpoint_comparisons": [
            {
                "metric": row.get("metric", ""),
                "matched_seed_count": row.get("matched_seed_count", 0),
                "mean_delta_treatment_minus_control": row.get("mean_delta_treatment_minus_control", ""),
                "mean_improvement": row.get("mean_improvement", ""),
                "bootstrap_ci95_improvement": row.get("bootstrap_ci95_improvement", ["", ""]),
                "improvement_direction": row.get("improvement_direction", ""),
            }
            for row in endpoint_comparisons
        ],
        "process_comparisons": [
            {
                "metric": row.get("metric", ""),
                "matched_seed_count": row.get("matched_seed_count", 0),
                "mean_delta_treatment_minus_control": row.get("mean_delta_treatment_minus_control", ""),
                "mean_improvement": row.get("mean_improvement", ""),
                "bootstrap_ci95_improvement": row.get("bootstrap_ci95_improvement", ["", ""]),
                "improvement_direction": row.get("improvement_direction", ""),
            }
            for row in process_comparisons
        ],
        "claim_status": {
            "proxy_review_not_human_validation": proxy_review_not_human_validation(protocol),
            "preflight_verified": bool(valid_summary.get("preflight_verified", False)),
            "matched_seed_count_min": matched_seed_count_min(endpoint_comparisons),
            "process_matched_seed_count_min": matched_seed_count_min(process_comparisons),
            "endpoint_claim_requires_matched_budget": True,
            "diagnostic_endpoint_claim_allowed": False,
        },
    }


def markdown(report: dict[str, Any]) -> str:
    valid = report["valid_run_summary"]
    lines = [
        "# EGAB Experiment Report",
        "",
        f"- Experiment: `{report.get('experiment_name', '')}`",
        f"- Objective: {report.get('objective', '')}",
        f"- Included valid rows: {valid.get('included_rows', 0)}",
        f"- Excluded rows: {valid.get('excluded_rows', 0)}",
        f"- Matched seeds: {', '.join(str(seed) for seed in valid.get('matched_seeds', [])) or 'none'}",
        f"- Preflight verified: `{valid.get('preflight_verified', False)}`",
        "",
        "## Artifacts",
        "",
    ]
    for name, path in report["artifacts"].items():
        lines.append(f"- `{name}`: `{path}`")
    lines.extend(
        [
            "",
            "## Arms",
            "",
            "| arm |",
            "|---|",
        ]
    )
    for arm in report.get("arms", []):
        lines.append(f"| {arm} |")
    diagnostic_arms = report.get("diagnostic_arms", [])
    if diagnostic_arms:
        lines.extend(
            [
                "",
                "## Diagnostic Arms",
                "",
                "| arm | analysis role | artifact contract |",
                "|---|---|---|",
            ]
        )
        for arm in diagnostic_arms:
            if not isinstance(arm, dict):
                continue
            lines.append(
                f"| {arm.get('name', '')} | {arm.get('analysis_role', '')} | {arm.get('artifact_contract', '')} |"
            )
    lines.extend(
        [
            "",
            "## Primary Comparison",
            "",
            f"- Main contrast: `{report.get('primary_comparison', {}).get('control_arm', '')}` -> `{report.get('primary_comparison', {}).get('treatment_arm', '')}`",
            f"- Rationale: {report.get('primary_comparison', {}).get('rationale', '')}",
            "",
            "## Evidence Pool Control",
            "",
            f"- Source: `{report.get('evidence_pool_control', {}).get('source', '')}`",
            f"- Free-text arm: `{report.get('evidence_pool_control', {}).get('free_text_arm', '')}`",
            f"- Verified-policy arm: `{report.get('evidence_pool_control', {}).get('verified_policy_arm', '')}`",
            f"- require_matching_evidence_fingerprint: `{report.get('evidence_pool_control', {}).get('require_matching_evidence_fingerprint', False)}`",
            f"- Purpose: {report.get('evidence_pool_control', {}).get('purpose', '')}",
            "",
        ]
    )
    diagnostic_comparisons = report.get("diagnostic_comparisons", [])
    if diagnostic_comparisons:
        lines.extend(
            [
                "## Diagnostic Comparisons",
                "",
            ]
        )
        for comparison in diagnostic_comparisons:
            if not isinstance(comparison, dict):
                continue
            lines.extend(
                [
                    f"- Contrast: `{comparison.get('control_arm', '')}` -> `{comparison.get('treatment_arm', '')}`",
                    f"  - Purpose: {comparison.get('purpose', '')}",
                    f"  - Claim scope: {comparison.get('claim_scope', '')}",
                ]
            )
        lines.append("")
    lines.extend(
        [
            "## Endpoint Paired Comparisons",
            "",
            "| metric | matched seeds | delta treatment-control | mean improvement | 95% CI | direction |",
            "|---|---:|---:|---:|---:|---|",
        ]
    )
    for row in report.get("endpoint_comparisons", []):
        ci = row.get("bootstrap_ci95_improvement", ["", ""])
        lines.append(
            f"| {row.get('metric', '')} | {row.get('matched_seed_count', 0)} | "
            f"{fmt(row.get('mean_delta_treatment_minus_control', ''))} | {fmt(row.get('mean_improvement', ''))} | "
            f"[{fmt(ci[0] if len(ci) > 0 else '')}, {fmt(ci[1] if len(ci) > 1 else '')}] | "
            f"{row.get('improvement_direction', '')} |"
        )
    lines.extend(
        [
            "",
            "## Process Paired Comparisons",
            "",
            "| metric | matched seeds | delta treatment-control | mean improvement | 95% CI | direction |",
            "|---|---:|---:|---:|---:|---|",
        ]
    )
    for row in report.get("process_comparisons", []):
        ci = row.get("bootstrap_ci95_improvement", ["", ""])
        lines.append(
            f"| {row.get('metric', '')} | {row.get('matched_seed_count', 0)} | "
            f"{fmt(row.get('mean_delta_treatment_minus_control', ''))} | {fmt(row.get('mean_improvement', ''))} | "
            f"[{fmt(ci[0] if len(ci) > 0 else '')}, {fmt(ci[1] if len(ci) > 1 else '')}] | "
            f"{row.get('improvement_direction', '')} |"
        )
    lines.extend(
        [
            "",
            "## Claim Boundary",
            "",
        ]
    )
    for boundary in report.get("claim_boundaries", []):
        lines.append(f"- {boundary}")
    lines.extend(
        [
            "",
            "## Reproducibility Checklist",
            "",
            f"- Protocol contract present: `{bool(report['artifacts'].get('protocol'))}`",
            f"- Valid-run curation present: `{bool(report['artifacts'].get('valid_run_summary'))}`",
            f"- Process metrics present: `{bool(report['artifacts'].get('process_metrics'))}`",
            f"- Endpoint metrics present: `{bool(report['artifacts'].get('endpoint_metrics'))}`",
            f"- Paired comparison present: `{bool(report['artifacts'].get('endpoint_comparison'))}`",
            f"- Process paired comparison present: `{bool(report['artifacts'].get('process_comparison'))}`",
            f"- Proxy review is not human validation: `{report['claim_status']['proxy_review_not_human_validation']}`",
            "",
            "## Reporting Rule",
            "",
            "Use endpoint comparisons only for matched-budget endpoint claims; use process metrics for mechanism claims.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(report: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "experiment_report.json",
        "md": output_dir / "experiment_report.md",
    }
    paths["json"].write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["md"].write_text(markdown(report), encoding="utf-8")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--valid-run-summary", type=Path, required=True)
    parser.add_argument("--process-metrics", type=Path, required=True)
    parser.add_argument("--endpoint-metrics", type=Path, required=True)
    parser.add_argument("--endpoint-comparison", type=Path, required=True)
    parser.add_argument("--process-comparison", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(
        protocol_path=args.protocol.expanduser().resolve(),
        valid_run_summary_path=args.valid_run_summary.expanduser().resolve(),
        process_metrics_path=args.process_metrics.expanduser().resolve(),
        endpoint_metrics_path=args.endpoint_metrics.expanduser().resolve(),
        endpoint_comparison_path=args.endpoint_comparison.expanduser().resolve(),
        process_comparison_path=args.process_comparison.expanduser().resolve() if args.process_comparison else None,
    )
    paths = write_outputs(report, args.output_dir.expanduser().resolve())
    print(json.dumps({key: str(path) for key, path in paths.items()}, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
