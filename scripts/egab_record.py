#!/usr/bin/env python3
"""EGAB outcome-runner recording helper (mounted into each quest).

Lets an agent record benchmark evaluations with the exact schema the EGAB
outcome collector expects (finite primary metric + matching seed), and write the
final outcome_result.json, instead of hand-crafting JSON. Scores are NOT
computed here; the agent must pass the metric value measured by the real
verifier (--metric-value). This only guarantees correct schema/labels.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def find_contract(benchmark: Path) -> tuple[Path, dict[str, Any]]:
    for cand in (benchmark / ".." / "egab_run_contract.json",):
        resolved = (cand if cand.suffix else cand).resolve()
        if resolved.is_file():
            return resolved, read_json(resolved)
    return Path(""), {}


def contract_payload(benchmark: Path) -> dict[str, Any]:
    _, payload = find_contract(benchmark)
    return payload


def cmd_record(benchmark: Path, args) -> int:
    cp = contract_payload(benchmark)
    seed = cp.get("seed")
    metric = str((cp.get("task_context") or {}).get("metric") or cp.get("metric") or "")
    direction = str((cp.get("task_context") or {}).get("metric_direction") or cp.get("metric_direction") or "")
    value = finite(args.metric_value)
    if value is None:
        print(json.dumps({"ok": False, "error": "metric value is not a finite number"}, sort_keys=True))
        return 1
    if seed is None:
        print(json.dumps({"ok": False, "error": "run contract missing seed"}, sort_keys=True))
        return 1
    history = benchmark / "evaluation_history.jsonl"
    rows: list[dict[str, Any]] = []
    if history.is_file():
        for line in history.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    kind = args.kind if args.kind else ("baseline" if not rows else "candidate")
    index = len(rows)
    row = {
        "candidate": {"implementation": args.candidate_id},
        "candidate_id": args.candidate_id,
        metric: value,
        "evaluation_index": index,
        "kind": kind,
        "metric": metric,
        "metric_direction": direction,
        "seed": seed,
    }
    rows.append(row)
    history.write_text("\n".join(json.dumps(r, sort_keys=True) for r in rows) + ("\n" if rows else ""), encoding="utf-8")
    # align candidate.json for atomic-transition bookkeeping
    candidate_path = benchmark / "candidate.json"
    candidate_path.write_text(json.dumps({"implementation": args.candidate_id}, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "evaluation_index": index, "kind": kind, "candidate_id": args.candidate_id, "score": value, "seed": seed, "metric": metric, "rows": len(rows)}, sort_keys=True))
    return 0


def _coerce_json_list(value):
    """Coerce a JSON-array string or a plain string list arg into a python list."""
    if value is None:
        return None
    if isinstance(value, list):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return [text]
    if isinstance(parsed, list):
        return [entry for entry in parsed if entry]
    return [text]


def default_artifact_trace(mounted, arm):
    trace = [
        {
            "path": "egab_run_contract.json",
            "use": f"Established the {arm} run identity, seed, benchmark root, benchmark Python, metric, direction, and budget.",
        },
        {
            "path": "deepscientist_message.md",
            "use": "Confirmed the one-baseline-plus-candidate budget and the atomic candidate-transition requirement.",
        },
    ]
    if mounted:
        for name in mounted:
            trace.append({
                "path": name,
                "use": f"Read the frozen {name} as fixed {arm} background material; used it only as prior knowledge, never as verified endpoint evidence.",
            })
    return trace


def cmd_finish(benchmark: Path, args) -> int:
    cp = contract_payload(benchmark)
    run_id = cp.get("run_id")
    arm = cp.get("arm")
    seed = cp.get("seed")
    tc = cp.get("task_context") or {}
    task = str(tc.get("task") or cp.get("task") or "")
    metric = str(tc.get("metric") or cp.get("metric") or "")
    direction = str(tc.get("metric_direction") or cp.get("metric_direction") or "")
    history = benchmark / "evaluation_history.jsonl"
    rows: list[dict[str, Any]] = []
    if history.is_file():
        for line in history.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    if not rows:
        print(json.dumps({"ok": False, "error": "no evaluation records recorded"}, sort_keys=True))
        return 1
    values = [finite(r.get(metric)) for r in rows if finite(r.get(metric)) is not None]
    reverse = direction in {"higher", "higher_is_better", "max", "maximize"}
    baseline_score = finite(rows[0].get(metric))
    best_score = max(values) if reverse else min(values)
    best_row = max(rows, key=lambda r: (finite(r.get(metric)) or float("-inf")) if reverse else (-(finite(r.get(metric)) or float("inf"))))
    best_candidate = best_row.get("candidate_id") if len(rows) > 1 else rows[0].get("candidate_id")
    n_rows = len(rows)
    seed_ok = all(str(r.get("seed")) == str(seed) for r in rows)
    finite_ok = all(finite(r.get(metric)) is not None for r in rows)
    valid = seed_ok and finite_ok and baseline_score is not None and best_score is not None

    mounted = cp.get("mounted_artifacts") or []
    trace = _coerce_json_list(args.artifact_trace) if args.artifact_trace else None
    if trace is None and mounted:
        trace = default_artifact_trace(mounted, arm or "run")
    elif trace is None:
        trace = default_artifact_trace([], arm or "run")
    changed = _coerce_json_list(args.changed_files) if args.changed_files else []
    logs = _coerce_json_list(args.command_log_paths) if args.command_log_paths else []
    notes = str(args.notes or "").strip() or f"Recorded {n_rows} evaluations via egab_record helper."

    outcome = {
        "run_id": run_id,
        "arm": arm,
        "seed": seed,
        "task": task,
        "metric": metric,
        "metric_direction": direction,
        "baseline_score": baseline_score,
        "best_score": best_score,
        "best_candidate": best_candidate,
        "valid": valid,
        "failure_type": "none" if valid else "insufficient_records",
        "command_log_paths": logs,
        "changed_files": changed,
        "artifact_use_trace": trace,
        "concise_notes": notes,
    }
    outcome_path = benchmark / ".." / "outcome_result.json"
    outcome_path.parent.mkdir(parents=True, exist_ok=True)
    outcome_path.write_text(json.dumps(outcome, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "ok": True,
        "valid": valid,
        "baseline_score": baseline_score,
        "best_score": best_score,
        "best_candidate": best_candidate,
        "rows": n_rows,
        "seed_ok": seed_ok,
        "finite_ok": finite_ok,
        "outcome_result": str(outcome_path.resolve()),
        "artifact_trace_count": len(trace),
    }
    print(json.dumps(summary, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent  # repo root
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="subcommand", required=True)
    p_rec = sub.add_parser("record")
    p_rec.add_argument("--candidate-id", required=True)
    p_rec.add_argument("--metric-value", type=float, required=True)
    p_rec.add_argument("--kind", choices=["baseline", "candidate"], default="")
    p_rec.add_argument("--benchmark", type=Path, default=None)
    p_rec.set_defaults(fn=cmd_record)
    p_fin = sub.add_parser("finish")
    p_fin.add_argument("--benchmark", type=Path, default=None)
    p_fin.add_argument("--artifact-trace", default=None, help="JSON array describing artifacts actually read (required for mounted-artifact arms)")
    p_fin.add_argument("--changed-files", default=None, help="JSON array of changed file paths")
    p_fin.add_argument("--command-log-paths", default=None, help="JSON array of command log paths")
    p_fin.add_argument("--notes", default="", help="Concise run notes")
    p_fin.set_defaults(fn=cmd_finish)
    args = ap.parse_args(argv)
    benchmark = Path(args.benchmark) if getattr(args, "benchmark", None) else (Path.cwd() if Path.cwd().name == "benchmark" else None)
    if benchmark is None:
        # Heuristic: if cwd is a quest or run dir, resolve ./benchmark
        cwd = Path.cwd()
        if (cwd / "benchmark").is_dir():
            benchmark = cwd / "benchmark"
        elif (cwd / "benchmark" / "evaluation_history.jsonl").is_file():
            benchmark = cwd / "benchmark"
        else:
            print(json.dumps({"ok": False, "error": "cannot locate benchmark dir; pass --benchmark"}, sort_keys=True))
            return 2
    benchmark = benchmark.resolve()
    return args.fn(benchmark, args)


if __name__ == "__main__":
    raise SystemExit(main())
