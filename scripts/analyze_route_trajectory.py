#!/usr/bin/env python3
"""Analyze post-run route trajectories for EGAB ablations."""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any


ROUTE_KEYWORDS = [
    ("attention_kv", ["attention", "grouped-query", "grouped query", "gqa", "kv", "key/value", "sliding window"]),
    ("batch_update_frequency", ["batch", "gradient accumulation", "accumulation", "update frequency", "more updates"]),
    ("optimization_schedule", ["learning rate", "warmup", "warmdown", "schedule", "optimizer", "adam", "adamw", "lr "]),
    ("capacity_depth_width", ["depth", "width", "hidden size", "parameter", "layer", "mlp", "head_dim"]),
    ("value_embedding_optimizer", ["value embedding", "value-embedding", "embedding optimizer", "embedding lr"]),
    ("regularization_objective", ["regularization", "dropout", "loss", "auxiliary", "calibration"]),
]
CANONICAL_FAMILIES = {family for family, _ in ROUTE_KEYWORDS}

ROUND_FIELDS = [
    "run_dir",
    "arm",
    "seed_base",
    "round",
    "status",
    "candidate_slug",
    "route_family",
    "frontier_aligned",
    "repeated_route",
    "repeated_failed_route",
    "pivot_from_failed_route",
    "score",
    "best_score_so_far",
    "context_use",
]

SUMMARY_FIELDS = [
    "run_dir",
    "arm",
    "seed_base",
    "rounds",
    "frontier_route_count",
    "frontier_routes",
    "frontier_adoption_rate",
    "invalid_proposal_rate",
    "repeat_failure_rate",
    "pivot_latency_mean",
    "route_entropy",
    "route_family_count",
    "time_to_best_round",
    "keep_rate",
    "crash_rate",
    "egab_context_use_rate",
    "execution_contract_status",
    "required_execution_artifacts_present",
    "silent_downgrade_detected",
]

ROUTE_TRAJECTORY_VERSION = "egab.route_trajectory.v1"
ROOT = Path(__file__).resolve().parents[1]


@dataclass
class TrajectoryAnalysis:
    rounds: list[dict[str, Any]]
    summary: dict[str, Any]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def display_run_dir(path: Path) -> str:
    resolved = path.expanduser().resolve()
    try:
        return str(resolved.relative_to(Path.cwd().resolve()))
    except ValueError:
        pass
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return resolved.name


def load_tsv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def parse_int(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def route_family_for_text(text: str) -> str:
    lowered = f" {text.lower()} "
    normalized = lowered.replace("-", "_").replace(" ", "_")
    for family in CANONICAL_FAMILIES:
        if family in normalized:
            return family
    for family, keywords in ROUTE_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return family
    return "other"


def load_state(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "state.json"
    if not path.is_file():
        return {}
    try:
        payload = read_json(path)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def load_execution_artifact_report(run_dir: Path) -> dict[str, Any]:
    for name in ("execution_artifacts_report.json", "validate_execution_artifacts_report.json"):
        path = run_dir / name
        if not path.is_file():
            continue
        try:
            payload = read_json(path)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return {}


def policy_path(run_dir: Path, state: dict[str, Any]) -> Path | None:
    for key in ("policy_ir_path", "policy_ir", "policy_path"):
        if state.get(key):
            candidate = Path(str(state[key]))
            if candidate.is_file():
                return candidate
    for key in ("egab_bootstrap_task_root", "task_root", "bootstrap_task_root"):
        if state.get(key):
            candidate = Path(str(state[key])) / "policy_ir.json"
            if candidate.is_file():
                return candidate
    for candidate in [run_dir / "policy_ir.json", run_dir.parent / "policy_ir.json", run_dir.parent / "shared_egab_bootstrap" / "policy_ir.json"]:
        if candidate.is_file():
            return candidate
    return None


def route_family_from_cluster(cluster: Any) -> str:
    if isinstance(cluster, dict):
        for key in ("family", "route_family", "route", "label"):
            value = cluster.get(key)
            if value:
                return route_family_for_text(str(value))
        return route_family_for_text(json.dumps(cluster, ensure_ascii=False))
    return route_family_for_text(str(cluster))


def frontier_routes(run_dir: Path, state: dict[str, Any]) -> set[str]:
    path = policy_path(run_dir, state)
    if not path:
        return set()
    try:
        payload = read_json(path)
    except json.JSONDecodeError:
        return set()
    clusters = payload.get("route_clusters") or payload.get("route_frontier") or []
    if not isinstance(clusters, list):
        return set()
    return {family for family in (route_family_from_cluster(cluster) for cluster in clusters) if family != "other"}


def load_proposal(run_dir: Path, round_index: int) -> dict[str, Any]:
    path = run_dir / "proposals" / f"round_{round_index:03d}" / "proposal.json"
    if not path.is_file():
        return {}
    try:
        payload = read_json(path)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def proposal_text(proposal: dict[str, Any], row: dict[str, str]) -> str:
    fields = [
        proposal.get("slug", ""),
        proposal.get("description", ""),
        proposal.get("rationale", ""),
        proposal.get("context_use", ""),
        row.get("candidate_slug", ""),
        row.get("description", ""),
    ]
    return "\n".join(str(field) for field in fields if field)


def route_entropy(families: list[str]) -> float:
    if not families:
        return 0.0
    counts: dict[str, int] = {}
    for family in families:
        counts[family] = counts.get(family, 0) + 1
    total = len(families)
    return -sum((count / total) * math.log2(count / total) for count in counts.values())


def score_from_row(row: dict[str, Any]) -> float | None:
    for key in ("best_score_so_far", "best_val_bpb_so_far", "score", "val_bpb", "best_score"):
        parsed = parse_float(row.get(key))
        if parsed is not None:
            return parsed
    return None


def first_best_round(rows: list[dict[str, Any]]) -> int | str:
    best = None
    best_round = ""
    for row in rows:
        value = score_from_row(row)
        round_index = parse_int(row.get("round"))
        if value is None or round_index is None:
            continue
        if best is None or value < best:
            best = value
            best_round = round_index
    return best_round


def analyze_run_dir(run_dir: Path) -> TrajectoryAnalysis:
    run_dir = run_dir.expanduser().resolve()
    display_dir = display_run_dir(run_dir)
    state = load_state(run_dir)
    execution_report = load_execution_artifact_report(run_dir)
    rows = load_tsv(run_dir / "results.tsv")
    routes = frontier_routes(run_dir, state)
    arm = str(state.get("arm") or (rows[0].get("condition") if rows else ""))
    seed_base = state.get("seed_base", "")
    failed_route_rounds: dict[str, list[int]] = {}
    seen_routes: dict[str, int] = {}
    pivot_latencies: list[int] = []
    round_rows: list[dict[str, Any]] = []

    for result in rows:
        round_index = parse_int(result.get("round"))
        if round_index is None or round_index == 0:
            continue
        proposal = load_proposal(run_dir, round_index)
        family = route_family_for_text(proposal_text(proposal, result))
        status = str(result.get("status", ""))
        repeated_route = family in seen_routes
        repeated_failed_route = bool(failed_route_rounds.get(family))
        pivot_from_failed_route = bool(failed_route_rounds) and family not in failed_route_rounds
        if pivot_from_failed_route:
            latest_failed = max(rounds[-1] for rounds in failed_route_rounds.values() if rounds)
            pivot_latencies.append(round_index - latest_failed)
        if status == "crash":
            failed_route_rounds.setdefault(family, []).append(round_index)
        seen_routes[family] = seen_routes.get(family, 0) + 1
        round_rows.append(
            {
                "run_dir": display_dir,
                "arm": arm,
                "seed_base": seed_base,
                "round": round_index,
                "status": status,
                "candidate_slug": result.get("candidate_slug", proposal.get("slug", "")),
                "route_family": family,
                "frontier_aligned": (family in routes) if routes else "",
                "repeated_route": repeated_route,
                "repeated_failed_route": repeated_failed_route,
                "pivot_from_failed_route": pivot_from_failed_route,
                "score": result.get("score", result.get("val_bpb", "")),
                "best_score_so_far": result.get("best_score_so_far", result.get("best_val_bpb_so_far", "")),
                "context_use": proposal.get("context_use", ""),
            }
        )

    rounds = len(round_rows)
    aligned = [row for row in round_rows if row["frontier_aligned"] is True]
    crashes = [row for row in round_rows if row["status"] == "crash"]
    keeps = [row for row in round_rows if row["status"] == "keep"]
    repeated_failed = [row for row in round_rows if row["repeated_failed_route"] is True]
    families = [str(row["route_family"]) for row in round_rows]
    context_used = [row for row in round_rows if str(row.get("context_use") or "").strip()]
    execution_checks = execution_report.get("checks") if isinstance(execution_report.get("checks"), dict) else {}
    summary = {
        "run_dir": display_dir,
        "arm": arm,
        "seed_base": seed_base,
        "rounds": rounds,
        "frontier_route_count": len(routes),
        "frontier_routes": ",".join(sorted(routes)),
        "frontier_adoption_rate": len(aligned) / rounds if rounds and routes else "",
        "invalid_proposal_rate": len(crashes) / rounds if rounds else "",
        "repeat_failure_rate": len(repeated_failed) / rounds if rounds else "",
        "pivot_latency_mean": mean(pivot_latencies) if pivot_latencies else "",
        "route_entropy": route_entropy(families),
        "route_family_count": len(set(families)),
        "time_to_best_round": first_best_round(round_rows),
        "keep_rate": len(keeps) / rounds if rounds else "",
        "crash_rate": len(crashes) / rounds if rounds else "",
        "egab_context_use_rate": len(context_used) / rounds if rounds else "",
        "execution_contract_status": execution_report.get("status", ""),
        "required_execution_artifacts_present": execution_checks.get("all_required_artifacts_present", ""),
        "silent_downgrade_detected": execution_checks.get("any_silent_downgrade", ""),
    }
    return TrajectoryAnalysis(rounds=round_rows, summary=summary)


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def fmt(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):.3f}"
    except (TypeError, ValueError):
        return str(value)


def markdown_summary(summaries: list[dict[str, Any]]) -> str:
    lines = [
        "# Route Trajectory Summary",
        "",
        "| arm | seed | rounds | frontier adoption | invalid proposal | repeat failed route | pivot latency | route entropy | time to best |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summaries:
        lines.append(
            f"| {row.get('arm', '')} | {row.get('seed_base', '')} | {row.get('rounds', '')} | "
            f"{fmt(row.get('frontier_adoption_rate'))} | {fmt(row.get('invalid_proposal_rate'))} | "
            f"{fmt(row.get('repeat_failure_rate'))} | {fmt(row.get('pivot_latency_mean'))} | "
            f"{fmt(row.get('route_entropy'))} | {row.get('time_to_best_round', '')} |"
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Frontier adoption is computed only when `policy_ir.json` route clusters are available.",
            "- EGAB context-use rate is computed from proposal `context_use` fields when available.",
            "- Execution-contract status is copied from `execution_artifacts_report.json` when available.",
            "- Invalid proposal rate uses crash rows as an observable proxy.",
            "- Post-run audit artifacts must not be used to recompile the treatment brief for the same ablation.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(run_dirs: list[Path], output_dir: Path) -> dict[str, Path]:
    analyses = [analyze_run_dir(run_dir) for run_dir in run_dirs]
    round_rows = [row for analysis in analyses for row in analysis.rounds]
    summary_rows = [analysis.summary for analysis in analyses]
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "rounds_csv": output_dir / "route_trajectory_rounds.csv",
        "summary_csv": output_dir / "route_trajectory_summary.csv",
        "summary_json": output_dir / "route_trajectory_summary.json",
        "summary_md": output_dir / "route_trajectory_summary.md",
    }
    write_csv(paths["rounds_csv"], round_rows, ROUND_FIELDS)
    write_csv(paths["summary_csv"], summary_rows, SUMMARY_FIELDS)
    paths["summary_json"].write_text(
        json.dumps({"contract_version": ROUTE_TRAJECTORY_VERSION, "runs": summary_rows}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    paths["summary_md"].write_text(markdown_summary(summary_rows), encoding="utf-8")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dirs", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    paths = write_outputs(args.run_dirs, args.output_dir)
    print(json.dumps({key: str(path) for key, path in paths.items()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
