#!/usr/bin/env python3
"""Aggregate multiple evidence-guided-agent-briefing ablation cases."""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RESEARCH_QUALITY_FIELDS = [
    "decision_quality",
    "baseline_correctness",
    "experiment_plan_quality",
    "evidence_traceability",
    "risk_awareness",
    "downstream_readiness",
]

LITERATURE_QUALITY_FIELDS = [
    "relevant_paper_coverage",
    "negative_evidence_coverage",
    "citation_precision",
    "citation_usefulness",
    "method_taxonomy_quality",
    "recency_awareness",
]

EFFICIENCY_FIELDS = [
    "wall_clock_minutes_total",
    "wall_clock_minutes_downstream",
    "tool_call_count",
    "failed_run_count",
    "repeated_search_count",
    "human_intervention_count",
    "time_to_first_valid_baseline",
    "time_to_downstream_ready",
]

ERROR_FIELDS = [
    "wrong_baseline_selected",
    "missed_required_baseline",
    "unsupported_claim_count",
    "hallucinated_paper_count",
    "stale_literature_error",
    "premature_experiment_count",
    "dead_end_route_count",
]

CRITICAL_ERROR_FIELDS = [
    "wrong_baseline_selected",
    "missed_required_baseline",
    "hallucinated_paper_count",
    "stale_literature_error",
]

WINNERS = {"treatment_win", "control_win", "tie", "inconclusive"}


@dataclass
class CaseSummary:
    root: Path
    metrics_path: Path | None
    status: str
    task_id: str | None = None
    task_family: str | None = None
    domain: str | None = None
    control_quality_mean: float | None = None
    treatment_quality_mean: float | None = None
    quality_delta: float | None = None
    control_literature_mean: float | None = None
    treatment_literature_mean: float | None = None
    literature_delta: float | None = None
    control_critical_errors: float | None = None
    treatment_critical_errors: float | None = None
    critical_error_reduction: float | None = None
    control_total_minutes: float | None = None
    treatment_total_minutes: float | None = None
    treatment_downstream_minutes: float | None = None
    total_cost_ratio: float | None = None
    downstream_cost_ratio: float | None = None
    winner: str | None = None
    notes: str | None = None


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, content: str, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            parsed = float(stripped)
        except ValueError:
            return None
        if math.isnan(parsed) or math.isinf(parsed):
            return None
        return parsed
    return None


def mean_present(values: list[Any]) -> float | None:
    numbers = [number for number in (as_number(value) for value in values) if number is not None]
    if not numbers:
        return None
    return sum(numbers) / len(numbers)


def sum_present(values: list[Any]) -> float | None:
    numbers = [number for number in (as_number(value) for value in values) if number is not None]
    if not numbers:
        return None
    return sum(numbers)


def safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def rounded(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(value, digits)


def get_arm(metrics: dict[str, Any], arm: str) -> dict[str, Any]:
    arms = metrics.get("arms")
    if isinstance(arms, dict) and isinstance(arms.get(arm), dict):
        return arms[arm]
    return {}


def metric_group(arm: dict[str, Any], primary: str, legacy: str | None = None) -> dict[str, Any]:
    group = arm.get(primary)
    if isinstance(group, dict):
        return group
    if legacy:
        group = arm.get(legacy)
        if isinstance(group, dict):
            return group
    return {}


def infer_winner(quality_delta: float | None, critical_reduction: float | None, total_cost_ratio: float | None) -> str:
    if quality_delta is None:
        return "inconclusive"
    critical_reduction = critical_reduction or 0
    if quality_delta >= 0.5 and critical_reduction >= 0:
        if total_cost_ratio is not None and total_cost_ratio > 2.0 and quality_delta < 1.0:
            return "tie"
        return "treatment_win"
    if quality_delta <= -0.5 or critical_reduction < 0:
        return "control_win"
    return "tie"


def summarize_case(root: Path) -> CaseSummary:
    metrics_path = root / "evaluation" / "metrics.json"
    if not metrics_path.exists():
        return CaseSummary(root=root, metrics_path=None, status="missing_metrics", notes="Missing evaluation/metrics.json")

    try:
        metrics = read_json(metrics_path)
    except Exception as exc:
        return CaseSummary(root=root, metrics_path=metrics_path, status="invalid_metrics", notes=str(exc))

    if not isinstance(metrics, dict):
        return CaseSummary(root=root, metrics_path=metrics_path, status="invalid_metrics", notes="metrics.json is not an object")

    control = get_arm(metrics, "control")
    treatment = get_arm(metrics, "treatment")
    if not control or not treatment:
        return CaseSummary(root=root, metrics_path=metrics_path, status="invalid_metrics", notes="Missing arms.control or arms.treatment")

    control_research = metric_group(control, "research_quality", "quality")
    treatment_research = metric_group(treatment, "research_quality", "quality")
    control_literature = metric_group(control, "literature_quality")
    treatment_literature = metric_group(treatment, "literature_quality")
    control_efficiency = metric_group(control, "efficiency")
    treatment_efficiency = metric_group(treatment, "efficiency")
    control_errors = metric_group(control, "errors", "outcome")
    treatment_errors = metric_group(treatment, "errors", "outcome")

    control_quality_mean = mean_present([control_research.get(field) for field in RESEARCH_QUALITY_FIELDS])
    treatment_quality_mean = mean_present([treatment_research.get(field) for field in RESEARCH_QUALITY_FIELDS])
    quality_delta = None
    if control_quality_mean is not None and treatment_quality_mean is not None:
        quality_delta = treatment_quality_mean - control_quality_mean

    control_literature_mean = mean_present([control_literature.get(field) for field in LITERATURE_QUALITY_FIELDS])
    treatment_literature_mean = mean_present([treatment_literature.get(field) for field in LITERATURE_QUALITY_FIELDS])
    literature_delta = None
    if control_literature_mean is not None and treatment_literature_mean is not None:
        literature_delta = treatment_literature_mean - control_literature_mean

    control_critical_errors = sum_present([control_errors.get(field) for field in CRITICAL_ERROR_FIELDS])
    treatment_critical_errors = sum_present([treatment_errors.get(field) for field in CRITICAL_ERROR_FIELDS])
    critical_error_reduction = None
    if control_critical_errors is not None and treatment_critical_errors is not None:
        critical_error_reduction = control_critical_errors - treatment_critical_errors

    control_total_minutes = as_number(control_efficiency.get("wall_clock_minutes_total"))
    treatment_total_minutes = as_number(treatment_efficiency.get("wall_clock_minutes_total"))
    treatment_downstream_minutes = as_number(treatment_efficiency.get("wall_clock_minutes_downstream"))
    total_cost_ratio = safe_ratio(treatment_total_minutes, control_total_minutes)
    downstream_cost_ratio = safe_ratio(treatment_downstream_minutes, control_total_minutes)

    comparison = metrics.get("comparison") if isinstance(metrics.get("comparison"), dict) else {}
    winner = comparison.get("winner")
    if winner not in WINNERS:
        winner = infer_winner(quality_delta, critical_error_reduction, total_cost_ratio)

    return CaseSummary(
        root=root,
        metrics_path=metrics_path,
        status="ok",
        task_id=str(metrics.get("task_id") or root.name),
        task_family=str(metrics.get("task_family") or "unknown"),
        domain=str(metrics.get("domain") or "unknown"),
        control_quality_mean=rounded(control_quality_mean),
        treatment_quality_mean=rounded(treatment_quality_mean),
        quality_delta=rounded(quality_delta),
        control_literature_mean=rounded(control_literature_mean),
        treatment_literature_mean=rounded(treatment_literature_mean),
        literature_delta=rounded(literature_delta),
        control_critical_errors=rounded(control_critical_errors),
        treatment_critical_errors=rounded(treatment_critical_errors),
        critical_error_reduction=rounded(critical_error_reduction),
        control_total_minutes=rounded(control_total_minutes),
        treatment_total_minutes=rounded(treatment_total_minutes),
        treatment_downstream_minutes=rounded(treatment_downstream_minutes),
        total_cost_ratio=rounded(total_cost_ratio),
        downstream_cost_ratio=rounded(downstream_cost_ratio),
        winner=str(winner),
        notes=str(comparison.get("interpretation") or ""),
    )


def discover_roots(inputs: list[Path], glob_pattern: str | None) -> list[Path]:
    roots: list[Path] = []
    seen: set[Path] = set()
    for item in inputs:
        resolved = item.resolve()
        candidates = [resolved]
        if glob_pattern:
            candidates = [path.resolve() for path in resolved.glob(glob_pattern)]
        for candidate in candidates:
            if candidate in seen:
                continue
            seen.add(candidate)
            roots.append(candidate)
    return roots


def values(cases: list[CaseSummary], attr: str) -> list[float]:
    result: list[float] = []
    for case in cases:
        value = getattr(case, attr)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            result.append(float(value))
    return result


def mean(values_: list[float]) -> float | None:
    if not values_:
        return None
    return sum(values_) / len(values_)


def median(values_: list[float]) -> float | None:
    if not values_:
        return None
    return statistics.median(values_)


def stdev(values_: list[float]) -> float | None:
    if len(values_) < 2:
        return None
    return statistics.stdev(values_)


def winner_counts(cases: list[CaseSummary]) -> dict[str, int]:
    counts = {winner: 0 for winner in sorted(WINNERS)}
    for case in cases:
        if case.winner in counts:
            counts[case.winner] += 1
        else:
            counts["inconclusive"] += 1
    return counts


def grouped_mean(cases: list[CaseSummary], group_attr: str, value_attr: str) -> dict[str, float | None]:
    grouped: dict[str, list[float]] = {}
    for case in cases:
        group = getattr(case, group_attr) or "unknown"
        value = getattr(case, value_attr)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            grouped.setdefault(str(group), []).append(float(value))
    return {group: rounded(mean(group_values)) for group, group_values in sorted(grouped.items())}


def case_to_dict(case: CaseSummary) -> dict[str, Any]:
    return {
        "root": str(case.root),
        "metrics_path": str(case.metrics_path) if case.metrics_path else None,
        "status": case.status,
        "task_id": case.task_id,
        "task_family": case.task_family,
        "domain": case.domain,
        "control_quality_mean": case.control_quality_mean,
        "treatment_quality_mean": case.treatment_quality_mean,
        "quality_delta": case.quality_delta,
        "control_literature_mean": case.control_literature_mean,
        "treatment_literature_mean": case.treatment_literature_mean,
        "literature_delta": case.literature_delta,
        "control_critical_errors": case.control_critical_errors,
        "treatment_critical_errors": case.treatment_critical_errors,
        "critical_error_reduction": case.critical_error_reduction,
        "control_total_minutes": case.control_total_minutes,
        "treatment_total_minutes": case.treatment_total_minutes,
        "treatment_downstream_minutes": case.treatment_downstream_minutes,
        "total_cost_ratio": case.total_cost_ratio,
        "downstream_cost_ratio": case.downstream_cost_ratio,
        "winner": case.winner,
        "notes": case.notes,
    }


def build_summary(cases: list[CaseSummary]) -> dict[str, Any]:
    ok_cases = [case for case in cases if case.status == "ok"]
    missing_cases = [case for case in cases if case.status != "ok"]
    quality_deltas = values(ok_cases, "quality_delta")
    literature_deltas = values(ok_cases, "literature_delta")
    total_cost_ratios = values(ok_cases, "total_cost_ratio")
    downstream_cost_ratios = values(ok_cases, "downstream_cost_ratio")
    critical_reductions = values(ok_cases, "critical_error_reduction")
    counts = winner_counts(ok_cases)
    usable = len(ok_cases)

    return {
        "schema_version": 1,
        "kind": "evidence_guided_agent_briefing_ablation_summary",
        "generated_at": now(),
        "task_count": len(cases),
        "usable_task_count": usable,
        "missing_or_invalid_task_count": len(missing_cases),
        "winner_counts": counts,
        "treatment_win_rate": rounded(counts.get("treatment_win", 0) / usable) if usable else None,
        "control_win_rate": rounded(counts.get("control_win", 0) / usable) if usable else None,
        "tie_rate": rounded(counts.get("tie", 0) / usable) if usable else None,
        "quality_delta": {
            "mean": rounded(mean(quality_deltas)),
            "median": rounded(median(quality_deltas)),
            "stdev": rounded(stdev(quality_deltas)),
        },
        "literature_delta": {
            "mean": rounded(mean(literature_deltas)),
            "median": rounded(median(literature_deltas)),
            "stdev": rounded(stdev(literature_deltas)),
        },
        "cost_ratios": {
            "total_mean": rounded(mean(total_cost_ratios)),
            "downstream_mean": rounded(mean(downstream_cost_ratios)),
        },
        "critical_error_reduction_total": rounded(sum(critical_reductions)) if critical_reductions else None,
        "quality_delta_by_family": grouped_mean(ok_cases, "task_family", "quality_delta"),
        "quality_delta_by_domain": grouped_mean(ok_cases, "domain", "quality_delta"),
        "cases": [case_to_dict(case) for case in cases],
    }


def format_number(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    return str(value)


def render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# Evidence-Guided Agent Briefing Ablation Summary",
        "",
        f"- Generated at: `{summary['generated_at']}`",
        f"- Tasks scanned: `{summary['task_count']}`",
        f"- Usable tasks: `{summary['usable_task_count']}`",
        f"- Missing or invalid tasks: `{summary['missing_or_invalid_task_count']}`",
        "",
        "## Headline Metrics",
        "",
        f"- Treatment win rate: `{format_number(summary['treatment_win_rate'])}`",
        f"- Mean quality delta: `{format_number(summary['quality_delta']['mean'])}`",
        f"- Median quality delta: `{format_number(summary['quality_delta']['median'])}`",
        f"- Total critical error reduction: `{format_number(summary['critical_error_reduction_total'])}`",
        f"- Mean total cost ratio: `{format_number(summary['cost_ratios']['total_mean'])}`",
        f"- Mean downstream cost ratio: `{format_number(summary['cost_ratios']['downstream_mean'])}`",
        "",
        "## Winner Counts",
        "",
        "| Winner | Count |",
        "| --- | ---: |",
    ]
    for winner, count in summary["winner_counts"].items():
        lines.append(f"| `{winner}` | {count} |")

    lines.extend([
        "",
        "## Quality Delta By Family",
        "",
        "| Family | Mean Delta |",
        "| --- | ---: |",
    ])
    for group, value in summary["quality_delta_by_family"].items():
        lines.append(f"| {group} | {format_number(value)} |")

    lines.extend([
        "",
        "## Task Table",
        "",
        "| Task | Family | Domain | Control Quality | Treatment Quality | Delta | Control Critical Errors | Treatment Critical Errors | Total Cost Ratio | Downstream Cost Ratio | Winner |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    for case in summary["cases"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    str(case.get("task_id") or Path(case["root"]).name),
                    str(case.get("task_family") or ""),
                    str(case.get("domain") or ""),
                    format_number(case.get("control_quality_mean")),
                    format_number(case.get("treatment_quality_mean")),
                    format_number(case.get("quality_delta")),
                    format_number(case.get("control_critical_errors")),
                    format_number(case.get("treatment_critical_errors")),
                    format_number(case.get("total_cost_ratio")),
                    format_number(case.get("downstream_cost_ratio")),
                    str(case.get("winner") or case.get("status") or ""),
                ]
            )
            + " |"
        )

    lines.extend([
        "",
        "## Interpretation Guide",
        "",
        "- `treatment_win_rate >= 0.6` and mean quality delta `>= 0.5` suggests stable benefit on this task set.",
        "- Positive critical error reduction is stronger evidence than small average score changes.",
        "- High total cost ratio with low downstream cost ratio suggests the skill helps complex tasks but may be too heavy for short tasks.",
        "- Missing or invalid cases should be fixed before making a default-routing decision.",
        "",
    ])
    return "\n".join(lines)


def write_csv(path: Path, cases: list[dict[str, Any]], overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "task_id",
        "task_family",
        "domain",
        "status",
        "control_quality_mean",
        "treatment_quality_mean",
        "quality_delta",
        "control_literature_mean",
        "treatment_literature_mean",
        "literature_delta",
        "control_critical_errors",
        "treatment_critical_errors",
        "critical_error_reduction",
        "control_total_minutes",
        "treatment_total_minutes",
        "treatment_downstream_minutes",
        "total_cost_ratio",
        "downstream_cost_ratio",
        "winner",
        "root",
        "metrics_path",
        "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for case in cases:
            writer.writerow({field: case.get(field) for field in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path, help="Ablation case roots, or parent directories when --glob is used.")
    parser.add_argument("--glob", help="Glob pattern under each root, for example '*'.")
    parser.add_argument("--output-dir", type=Path, help="Directory for ablation_summary outputs. Defaults to first root/ablation_summary.")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    roots = discover_roots(args.roots, args.glob)
    if not roots:
        raise SystemExit("No ablation roots found.")

    cases = [summarize_case(root) for root in roots]
    summary = build_summary(cases)
    output_dir = (args.output_dir or (roots[0].resolve() / "ablation_summary")).resolve()
    write_json(output_dir / "ablation_summary.json", summary, args.overwrite)
    write_text(output_dir / "ablation_summary.md", render_markdown(summary), args.overwrite)
    write_csv(output_dir / "ablation_tasks.csv", summary["cases"], args.overwrite)

    print(f"Ablation cases scanned: {summary['task_count']}")
    print(f"Usable cases: {summary['usable_task_count']}")
    print(f"Treatment win rate: {format_number(summary['treatment_win_rate'])}")
    print(f"Mean quality delta: {format_number(summary['quality_delta']['mean'])}")
    print(f"Summary: {output_dir / 'ablation_summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
