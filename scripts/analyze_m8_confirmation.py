#!/usr/bin/env python3
"""M8 independent-confirmation analysis (pre-registered per m8_protocol §5).

Reads the 16-slot matrix summary + per-slot outcome/audit and reports:
  - per-task per-arm sealed ROC-AUC (by rep) + per-task mean of valid reps;
  - within-task paired deltas (rep level) for the two primary comparisons
    (EGAB_STATIC - DIRECT_CONTENT; EGAB_SELECTIVE_UPDATE - EGAB_STATIC), with
    sign test over tasks as the generalization unit (task = sample);
  - process counters (valid/failed/ec/no_change) and cost; endpoint direction
    is higher=better, task-level units (no cross-unit averaging).
"""  # noqa: D205
from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from itertools import combinations
from pathlib import Path

TASKS = ("sonar", "saheart", "breast_cancer", "bupa", "colic", "glass2", "ionosphere", "vote")
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_SELECTIVE_UPDATE")
PRIMARY = [("EGAB_STATIC", "DIRECT_CONTENT"), ("EGAB_SELECTIVE_UPDATE", "EGAB_STATIC")]


def load_slot(run_root, task, rep, arm):
    nf = Path(run_root) / task / f"rep{rep}" / f"{arm}_ws" / "normalized" / "outcome_result.json"
    af = Path(run_root) / task / f"rep{rep}" / f"{arm}_ws" / "normalized" / "post_run_audit.json"
    if not nf.is_file() or not af.is_file():
        return None
    o = json.loads(nf.read_text())
    a = json.loads(af.read_text())
    valid = bool(o.get("valid") and a.get("status") == "ok")
    # Cross-check the sealed outcome ran on this slot's declared dataset.
    # Guards against the materialization-cache bug (slot running another task).
    expected_task = f"pmlbmini/{task}/outer_fold_0"
    if o.get("task") != expected_task:
        valid = False
    return {
        "valid": valid,
        "best": o.get("best_score"),
        "base": o.get("baseline_score"),
        "ec": o.get("evaluation_count"),
        "audit": a.get("status"),
        "task_ok": o.get("task") == expected_task,
    }


def sign_test_wins(rows):
    # rows: list of paired per-task deltas (higher=better for arm A - arm B)
    sign = [1 if d > 0 else (-1 if d < 0 else 0) for d in rows if d is not None]
    pos = sum(1 for s in sign if s > 0)
    neg = sum(1 for s in sign if s < 0)
    n = pos + neg
    # two-sided binomial sign-test p (smallest tail *2, conservative)
    import math
    p = 1.0
    if n:
        from math import comb
        k = min(pos, neg)
        p = 2 * sum(comb(n, i) * (0.5 ** n) for i in range(k + 1))
        p = min(p, 1.0)
    return {"pos": pos, "neg": neg, "ties": len(sign) - n, "n": n, "binomial_p": round(p, 4)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", default=str(Path(__file__).resolve().parents[1] / "artifacts/m8-confirm/matrix"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    run_root = Path(args.run_root)
    slots = {}
    for task in TASKS:
        for rep in (0, 1):
            for arm in ARMS:
                slots[(task, rep, arm)] = load_slot(run_root, task, rep, arm)

    report = {"metric": "roc_auc", "direction": "higher_is_better", "unit": "task"}
    per_task = {}
    for task in TASKS:
        per_task[task] = {}
        for arm in ARMS:
            vals = [slots[(task, rep, arm)]["best"] for rep in (0, 1)
                    if slots[(task, rep, arm)] and slots[(task, rep, arm)]["valid"]]
            maybe = [slots[(task, rep, arm)]["best"] for rep in (0, 1)
                     if slots[(task, rep, arm)] and slots[(task, rep, arm)]["valid"]]
            per_task[task][arm] = {
                "valid_means": [round(v, 4) for v in vals],
                "mean_of_valid": round(sum(vals) / len(vals), 4) if vals else None,
                "n_valid": len(vals),
            }
    report["per_task_arm"] = per_task

    # Primary comparisons: within-task rep-level paired deltas (task = unit)
    comparisons = {}
    for a, b in PRIMARY:
        deltas = []
        for task in TASKS:
            pair_rows = []
            for rep in (0, 1):
                sa, sb = slots[(task, rep, a)], slots[(task, rep, b)]
                if sa and sb and sa["valid"] and sb["valid"]:
                    pair_rows.append(sa["best"] - sb["best"])
            mean = sum(pair_rows) / len(pair_rows) if pair_rows else None
            deltas.append({"task": task, "rep_deltas": [round(d, 4) for d in pair_rows],
                           "mean_rep_delta": round(mean, 4) if mean is not None else None})
        st = sign_test_wins([d["mean_rep_delta"] for d in deltas if d["mean_rep_delta"] is not None])
        comparisons[f"{a} - {b}"] = {"deltas": deltas, "sign_test": st}
    report["primary_comparisons"] = comparisons

    # External baseline vs EGAB (task-level, valid where present)
    baseline = {}
    for arm in ("EGAB_STATIC", "EGAB_SELECTIVE_UPDATE"):
        deltas = []
        for task in TASKS:
            pair_rows = []
            for rep in (0, 1):
                s_arm, s_nat = slots[(task, rep, arm)], slots[(task, rep, "NATIVE")]
                if s_arm and s_nat and s_arm["valid"] and s_nat["valid"]:
                    pair_rows.append(s_arm["best"] - s_nat["best"])
            mean = sum(pair_rows) / len(pair_rows) if pair_rows else None
            deltas.append({"task": task, "rep_deltas": [round(d, 4) for d in pair_rows],
                           "mean_rep_delta": round(mean, 4) if mean is not None else None})
        baseline[arm] = {"deltas": deltas,
                         "sign_test": sign_test_wins([d["mean_rep_delta"] for d in deltas if d["mean_rep_delta"] is not None])}
    report["external_baseline_vs_native"] = baseline

    # Process counters
    valid = sum(1 for s in slots.values() if s and s["valid"])
    report["process"] = {
        "slots_total": len(slots),
        "slots_valid": valid,
        "slots_failed": len(slots) - valid,
        "failed_slots": [f"{t}/{arm}/rep{r}" for (t, r, arm), s in slots.items() if s and not s["valid"]],
        "evaluation_counts": [s["ec"] for s in slots.values() if s],
    }

    out_path = Path(args.out) if args.out else run_root / "m8_analysis.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"WROTE {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
