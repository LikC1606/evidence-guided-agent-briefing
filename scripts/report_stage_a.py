#!/usr/bin/env python3
"""Aggregate Stage-A (M2) outcomes into the Stage-A report.

Reads each (task, rep, arm) normalized outcome and summarizes per the plan:
within-task average of 2 reps, then task-mean, arm deltas (REVIEWED_REFERENCE -
NATIVE, CURRENT_AUTO - NATIVE), win/tie/loss counts and failure rate.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("NATIVE", "CURRENT_AUTO", "REVIEWED_REFERENCE")
TASKS = ("vectorization", "yelp", "whoandwhen")
TASK_NAMES = {
    "vectorization": "Numerical Kernel Optimization (mlagentbench-vectorization)",
    "yelp": "Text Classification (yelp-review-full)",
    "whoandwhen": "Agent Failure Attribution (whoandwhen)",
}
LOWER = {"vectorization": True, "yelp": False, "whoandwhen": False}


def best_score_payload(outcome: dict) -> float | None:
    b = outcome.get("best_score")
    if isinstance(b, (int, float)):
        return float(b)
    return None


def load_outcome(run_root: Path, task: str, rep: int, arm: str) -> dict | None:
    norm = run_root / task / f"rep{rep}" / f"{arm}_ws" / "normalized" / "outcome_result.json"
    if not norm.is_file():
        return None
    try:
        return json.loads(norm.read_text())
    except Exception:
        return None


def main() -> int:
    run_root = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "artifacts/stage-a"
    cells = {}
    for task in TASKS:
        for rep in (0, 1):
            for arm in ARMS:
                out = load_outcome(run_root, task, rep, arm)
                if out is not None:
                    cells[(task, rep, arm)] = out

    rows = []
    for task in TASKS:
        for rep in (0, 1):
            row = {"task": task, "rep": rep}
            for arm in ARMS:
                out = cells.get((task, rep, arm))
                if out is None:
                    row[arm] = None
                else:
                    row[arm] = {
                        "best_score": best_score_payload(out),
                        "valid": bool(out.get("valid")),
                        "baseline_score": out.get("baseline_score"),
                        "endpoint": (out.get("endpoint") or {}),
                    }
            rows.append(row)

    report = {
        "contract_version": "egab.m2.stage_a_report.v1",
        "title": "Stage-A 内容样板诊断报告 (18 条轨迹)",
        "metric_units": "任务内使用 benchmark 规定的固定主指标；不同任务指标不混合平均（计划 §7.1）。"
                        "vectorization=lower(秒)；yelp=higher(top1)；whoandwhen=higher(joint)。",
        "arms": ["NATIVE", "CURRENT_AUTO", "REVIEWED_REFERENCE"],
        "per_rep": rows,
        "summary": {},
    }

    # per-task: mean across reps per arm, and deltas (slice rows to the current task)
    for ti, task in enumerate(TASKS):
        task_rows = rows[ti * 2:(ti + 1) * 2]
        mean = {}
        valid = {}
        for arm in ARMS:
            vals = [task_rows[r][arm]["best_score"] for r in range(2)
                    if task_rows[r][arm] and task_rows[r][arm]["valid"] and task_rows[r][arm]["best_score"] is not None]
            vcount = sum(1 for r in range(2) if task_rows[r][arm] and task_rows[r][arm]["valid"])
            mean[arm] = sum(vals) / len(vals) if vals else None
            valid[arm] = vcount
        a = mean.get("NATIVE"); b = mean.get("CURRENT_AUTO"); c = mean.get("REVIEWED_REFERENCE")
        def delta(x, base):
            if x is None or base is None:
                return None
            return x - base
        report["summary"][task] = {
            "task_name": TASK_NAMES[task],
            "metric_direction": "lower" if LOWER[task] else "higher",
            "mean_by_arm": mean,
            "valid_count_by_arm": valid,
            "delta_CURRENT_AUTO_minus_NATIVE": delta(b, a),
            "delta_REVIEWED_minus_NATIVE": delta(c, a),
            "interpretation": (
                "REVIEWED 优于 NATIVE" if (c is not None and a is not None and ((LOWER[task] and c < a) or (not LOWER[task] and c > a)))
                else "REVIEWED 未优于 NATIVE" if (c is not None and a is not None)
                else "数据不足"
            ),
        }

    # win/tie/loss vs NATIVE across tasks (using task means)
    summary = report["summary"]
    for arm_name in ("CURRENT_AUTO", "REVIEWED_REFERENCE"):
        win = tie = loss = 0
        for task in TASKS:
            s = summary[task]
            base = s["mean_by_arm"].get("NATIVE")
            x = s["mean_by_arm"].get(arm_name)
            if base is None or x is None:
                continue
            better = (x < base) if LOWER[task] else (x > base)
            if better:
                win += 1
            elif x == base:
                tie += 1
            else:
                loss += 1
        report["summary"][f"{arm_name}_vs_NATIVE_win_tie_loss"] = {"win": win, "tie": tie, "loss": loss}

    # failure rate: count missing->invalid outcomes across all 18 slots
    total = len(TASKS) * 2 * len(ARMS)
    present = sum(1 for (tuple_key) in cells)
    report["coverage"] = {"expected_slots": total, "completed_slots": present, "missing_slots": total - present}

    out_path = run_root / "stage_a_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"WROTE {out_path}")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
