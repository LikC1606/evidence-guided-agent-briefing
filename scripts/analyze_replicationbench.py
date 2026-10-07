#!/usr/bin/env python3
"""Analyze the local ReplicationBench agent runs.

Reports, per arm: tasks solved (final), tasks solved at first submission, and a
graded partial-credit score (a task scores 1 if correct within tolerance, else
1/(1+log10(rel_err/tol)) clipped to [0,1] for numeric leaves) so that a floor
result is still measurable. Pairing is per (paper, task).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rb_harness as H  # noqa: E402

OUTDIR = ROOT / "plan/egab-rb-agent-20261007"


def partial(actual, expected, tolerance) -> float:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return 0.0
        vals = [partial(actual.get(k), expected[k],
                        tolerance.get(k, 0) if isinstance(tolerance, dict) else tolerance)
                for k in expected]
        return sum(vals) / len(vals) if vals else 1.0
    if isinstance(expected, (list, tuple)):
        if not isinstance(actual, (list, tuple)) or len(actual) != len(expected):
            return 0.0
        vals = [partial(a, e, tolerance[i] if isinstance(tolerance, (list, tuple)) and i < len(tolerance) else tolerance)
                for i, (a, e) in enumerate(zip(actual, expected))]
        return sum(vals) / len(vals) if vals else 1.0
    if isinstance(expected, (int, float)):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return 0.0
        err = abs(actual - expected)
        tol = float(tolerance) if isinstance(tolerance, (int, float)) else 0.0
        if err <= tol:
            return 1.0
        denom = max(abs(expected), 1e-12)
        rel = max(err / denom, 1e-12)
        ratio = err / max(tol, 1e-12)
        return max(0.0, min(1.0, 1.0 / (1.0 + math.log10(max(ratio, 1.0)))))
    return 1.0 if actual == expected else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=str(OUTDIR))
    ap.add_argument("--arms", default="rb_base,rb_egab")
    args = ap.parse_args()
    outdir = Path(args.outdir)
    compare_values = H.load_scorer()

    per_task: dict[str, dict[str, dict]] = {}
    for arm in args.arms.split(","):
        f = outdir / f"runs_{arm}.jsonl"
        if not f.exists():
            continue
        for line in f.open():
            rec = json.loads(line)
            key = f"{rec['paper_id']}::{rec['arm']}"
            per_task.setdefault(rec["paper_id"], {})[arm] = rec

    print(f"{'paper':16s} {'arm':10s} {'first':>7s} {'final':>7s} {'partial':>8s} "
          f"{'turns':>6s} {'submits':>7s}")
    summary: dict[str, dict] = {}
    for paper, arms in sorted(per_task.items()):
        paper_obj = H.load_paper(paper)
        for arm, rec in sorted(arms.items()):
            ws = outdir / paper / arm / "workspace" / "submission.json"
            sub = json.loads(ws.read_text()) if ws.exists() else {}
            parts = []
            for tid, task in paper_obj.tasks.items():
                parts.append(partial(sub.get(tid), task.expected_output, task.tolerance))
            pscore = sum(parts) / len(parts) if parts else 0.0
            summary.setdefault(arm, {"first": 0, "final": 0, "partial": [], "tasks": 0,
                                     "turns": [], "submits": []})
            s = summary[arm]
            s["first"] += rec.get("solved_first", 0)
            s["final"] += rec.get("solved_final", 0)
            s["partial"].append(pscore)
            s["tasks"] += rec["n_tasks"]
            s["turns"].append(rec["turns"])
            s["submits"].append(rec["submits"])
            print(f"{paper:16s} {arm:10s} {rec.get('solved_first', 0):>3d}/{rec['n_tasks']:<3d} "
                  f"{rec.get('solved_final', 0):>3d}/{rec['n_tasks']:<3d} {pscore:>8.3f} "
                  f"{rec['turns']:>6d} {rec['submits']:>7d}")
    print()
    for arm, s in sorted(summary.items()):
        mp = sum(s["partial"]) / len(s["partial"]) if s["partial"] else 0.0
        print(f"{arm:10s} solved final {s['final']}/{s['tasks']}  "
              f"first-submit {s['first']}/{s['tasks']}  partial {mp:.3f}  "
              f"turns {sum(s['turns'])/len(s['turns']):.1f}  "
              f"submits {sum(s['submits'])/len(s['submits']):.2f}")


if __name__ == "__main__":
    main()
