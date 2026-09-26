#!/usr/bin/env python3
"""Aggregate Stage-B (M4) outcomes into the Stage-B report.

Reads each (task, rep, arm) normalized outcome and summarizes per plan:
- within-task aggregate of the 2 valid reps per arm,
- then task-equal-weight mean across tasks,
- per-task deltas for the four specified comparisons,
- win/tie/loss and failure rate,
- single-listed extra costs (material prep, building, verifying, online
  update, downstream experiment, failure recovery) -- token counts are not
  fabricated; "unavailable" is written when the API does not report tokens.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_GENERIC_UPDATE", "EGAB_DYNAMIC")
TASKS = ("vectorization", "yelp", "whoandwhen")
TASK_NAMES = {
    "vectorization": "Numerical Kernel Optimization (mlagentbench-vectorization)",
    "yelp": "Text Classification (yelp-review-full)",
    "whoandwhen": "Agent Failure Attribution (whoandwhen)",
}
LOWER = {"vectorization": True, "yelp": False, "whoandwhen": False}

# The four specified Stage-B comparisons (plan 8 M4) plus the final headline one.
COMPARISONS = (
    ("EGAB_STATIC", "NATIVE", "EGAB_STATIC - NATIVE"),
    ("EGAB_STATIC", "DIRECT_CONTENT", "EGAB_STATIC - DIRECT_CONTENT"),
    ("EGAB_DYNAMIC", "EGAB_STATIC", "EGAB_DYNAMIC - EGAB_STATIC"),
    ("EGAB_DYNAMIC", "EGAB_GENERIC_UPDATE", "EGAB_DYNAMIC - EGAB_GENERIC_UPDATE"),
    ("EGAB_DYNAMIC", "NATIVE", "EGAB_DYNAMIC - NATIVE"),
)


def best_score_payload(outcome: dict) -> float | None:
    b = outcome.get("best_score")
    if isinstance(outcome.get("best_candidate"), dict):
        b = outcome.get("best_score")
    if isinstance(b, (int, float)):
        return float(b)
    return None


def load_outcome(run_root: Path, task: str, rep: int, arm: str) -> dict | None:
    norm = run_root / task / f"rep{rep}" / f"{arm}_ws" / "normalized" / "outcome_result.json"
    if not norm.is_file():
        return None
    try:
        d = json.loads(norm.read_text())
        return d if d.get("valid") else None
    except Exception:
        return None


def group_by_task(rows: list[dict]) -> dict[str, list[dict]]:
    by_task: dict[str, list[dict]] = {t: [] for t in TASKS}
    for r in rows:
        by_task[r["task"]].append(r)
    return by_task


def better(x: float, base: float, lower: bool) -> bool:
    return (x < base) if lower else (x > base)


def main() -> int:
    run_root = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "artifacts/stage-b"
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
                row[arm] = {
                    "best_score": best_score_payload(out) if out else None,
                    "valid": bool(out),
                    "baseline_score": out.get("baseline_score") if out else None,
                }
            rows.append(row)

    report = {
        "contract_version": "egab.m4.stage_b_report.v1",
        "title": "Stage-B 受控验证自动化与更新报告 (30 条轨迹)",
        "metric_units": "任务内使用 benchmark 规定的固定主指标；不同任务指标不混合平均（计划 §7.1）。"
                        "vectorization=lower(秒)；yelp=higher(top1)；whoandwhen=higher(joint)。",
        "arms": list(ARMS),
        "comparisons": [c for (_, _, c) in COMPARISONS],
        "per_rep": rows,
        "summary": {},
    }

    by_task = group_by_task(rows)

    # Per-task: mean across valid reps per arm; deltas for the four comparisons.
    for task in TASKS:
        task_rows = by_task[task]
        mean = {}
        vcount = {}
        for arm in ARMS:
            vals = [r[arm]["best_score"] for r in task_rows
                    if r[arm]["valid"] and r[arm]["best_score"] is not None]
            mean[arm] = (sum(vals) / len(vals)) if vals else None
            vcount[arm] = sum(1 for r in task_rows if r[arm]["valid"])
        deltas = {}
        for a, b, label in COMPARISONS:
            x, base = mean.get(a), mean.get(b)
            deltas[label] = (x - base) if (x is not None and base is not None) else None
        report["summary"][task] = {
            "task_name": TASK_NAMES[task],
            "metric_direction": "lower" if LOWER[task] else "higher",
            "mean_by_arm": mean,
            "valid_count_by_arm": vcount,
            "comparison_deltas": deltas,
        }

    # Task-equal-weight mean across tasks and win/tie/loss per comparison.
    cw = {}
    task_means = {}
    for arm in ARMS:
        vals = [report["summary"][t]["mean_by_arm"][arm] for t in TASKS
                if report["summary"][t]["mean_by_arm"][arm] is not None]
        task_means[arm] = (sum(vals) / len(vals)) if vals else None
    report["summary"]["task_equal_weight_mean_by_arm"] = task_means

    for a, b, label in COMPARISONS:
        win = tie = loss = 0
        for task in TASKS:
            x, base = report["summary"][task]["mean_by_arm"].get(a), report["summary"][task]["mean_by_arm"].get(b)
            if x is None or base is None:
                continue
            if better(x, base, LOWER[task]):
                win += 1
            elif x == base:
                tie += 1
            else:
                loss += 1
        report["summary"][f"{label} win_tie_loss"] = {"win": win, "tie": tie, "loss": loss}

        paired = {}
        paired_wins = paired_ties = paired_losses = 0
        for task in TASKS:
            rep_deltas = []
            task_wins = task_ties = task_losses = 0
            for row in by_task[task]:
                left, right = row[a], row[b]
                if not left["valid"] or not right["valid"]:
                    continue
                left_score, right_score = left["best_score"], right["best_score"]
                if left_score is None or right_score is None:
                    continue
                rep_deltas.append({"rep": row["rep"], "delta": left_score - right_score})
                if better(left_score, right_score, LOWER[task]):
                    task_wins += 1
                elif left_score == right_score:
                    task_ties += 1
                else:
                    task_losses += 1
            paired[task] = {
                "rep_deltas": rep_deltas,
                "win_tie_loss": {"win": task_wins, "tie": task_ties, "loss": task_losses},
                "direction_consistent": (
                    task_wins == len(rep_deltas) or task_losses == len(rep_deltas)
                    if rep_deltas else None
                ),
            }
            paired_wins += task_wins
            paired_ties += task_ties
            paired_losses += task_losses
        report["summary"][f"{label} paired_replicates"] = {
            "by_task": paired,
            "pooled_descriptive_win_tie_loss": {
                "win": paired_wins, "tie": paired_ties, "loss": paired_losses,
            },
            "interpretation": "Descriptive only; replicate pairs are nested within tasks and are not independent tasks.",
        }

    # Coverage / failure rate.
    total = len(TASKS) * 2 * len(ARMS)
    present = sum(1 for _ in cells)
    report["coverage"] = {
        "expected_slots": total,
        "valid_slots": present,
        "invalid_or_missing_slots": total - present,
        "failure_rate": (total - present) / total if total else None,
    }

    # Extra costs are recorded separately (plan 7.3); token counts are not
    # fabricated -- they are written "unavailable" when the API does not report them.
    report["extra_costs"] = {
        "material_preparation": "brief generation via research_brief.py (offline, no LLM per-run)",
        "content_building": "offline builder run once per task (not per downstream run)",
        "content_verification": "research_brief.py validate per task (offline)",
        "online_update": "EGAB_DYNAMIC / EGAB_GENERIC_UPDATE invoke a glm-flash updater per committed candidate; token count unavailable from API",
        "downstream_experiment": "equal 6-record (one baseline + two candidates) budget per arm per rep",
        "failure_recovery": "transient artifact_use_trace omissions re-run individually; not counted as free re-trials",
    }

    out_path = run_root / "stage_b_report.json"
    data = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    try:
        with tmp.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, out_path)
    except Exception as exc:  # noqa: BLE001
        print(f"REPORT WRITE FAILED: {exc}; existing report left untouched", file=sys.stderr)
        return 2
    if not out_path.is_file() or hashlib.sha256(out_path.read_bytes()).hexdigest() != digest:
        print(f"REPORT READBACK MISMATCH at {out_path}; do not trust the report", file=sys.stderr)
        return 3
    print(f"WROTE {out_path}")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
