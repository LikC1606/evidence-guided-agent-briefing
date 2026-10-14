#!/usr/bin/env python3
"""Paired analysis of the faithful-Reflexion arms (Part XVII).

Reads the run files produced by run_reflexion_multidata.py (code datasets),
run_reflexion_hotpotqa.py and run_reflexion_alfworld.py, and reports

  * per-arm solve rate on the tasks that every arm has actually finished, and
  * a paired McNemar test between the Reflexion arm and the EGAB arm on exactly those tasks.

The `first_trial_solved` column is the within-arm control for "just sampling more": the reflexion
arms get several trials, so a gain over the one-shot baseline can be either the reflection loop or
plain resampling; the EGAB contrast is measured against reflexion, which has the same token budget
and the same number of trials.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "plan/egab-reflexion-20261013"

GROUPS = {
    "humaneval": ("humaneval", ["direct", "reflexion", "reflexion_egab"],
                  "runs_humaneval_{arm}.jsonl"),
    "mbpp": ("mbpp", ["direct", "reflexion", "reflexion_egab"], "runs_mbpp_{arm}.jsonl"),
    "leetcode": ("leetcode", ["direct", "reflexion", "reflexion_egab"],
                 "runs_leetcode_{arm}.jsonl"),
    "hotpotqa": ("hotpotqa", ["react", "reflexion", "reflexion_egab", "reflexion_egab_v2"],
                 "runs_hotpotqa_{arm}.jsonl"),
    "alfworld": ("alfworld/runs", ["react", "reflexion", "reflexion_egab"],
                 "runs_alfworld_{arm}.jsonl"),
}


def load(dataset: str, arm: str) -> dict[str, dict]:
    subdir, _arms, pattern = GROUPS[dataset]
    path = BASE / subdir / arm / pattern.format(arm=arm)
    if not path.exists():
        return {}
    out = {}
    for line in path.open():
        try:
            row = json.loads(line)
        except Exception:
            continue
        out[row["task_id"]] = row
    return out


def mcnemar(a_only: int, b_only: int) -> float:
    n = a_only + b_only
    if n == 0:
        return 1.0
    # Exact binomial two-sided p-value.
    k = min(a_only, b_only)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def report(dataset: str) -> None:
    runs = {arm: load(dataset, arm) for arm in GROUPS[dataset][1]}
    common = set.intersection(*[set(r) for r in runs.values() if r])
    if not common:
        print(f"{dataset:10s} no overlapping tasks yet")
        return
    print(f"{dataset:10s} {len(common)} tasks common to all arms")
    for arm, rows in runs.items():
        solved = sum(rows[t]["solved"] for t in common)
        first = sum(rows[t].get("first_trial_solved", rows[t]["solved"]) for t in common)
        print(f"  {arm:16s} resolved {solved:3d}/{len(common)} ({solved/len(common)*100:5.1f}%)  "
              f"first-trial {first:3d} ({first/len(common)*100:5.1f}%)")
    base_arm = "react" if "react" in runs else "direct"
    base, refl, egab = runs[base_arm], runs["reflexion"], runs["reflexion_egab"]
    print(f"  paired {base_arm} -> reflexion: fixed {sum(not base[t]['solved'] and refl[t]['solved'] for t in common)}, "
          f"broke {sum(base[t]['solved'] and not refl[t]['solved'] for t in common)}, "
          f"p={mcnemar(sum(not base[t]['solved'] and refl[t]['solved'] for t in common), sum(base[t]['solved'] and not refl[t]['solved'] for t in common)):.4f}")
    fixed = sum(not refl[t]["solved"] and egab[t]["solved"] for t in common)
    broke = sum(refl[t]["solved"] and not egab[t]["solved"] for t in common)
    print(f"  paired reflexion -> EGAB: fixed {fixed}, broke {broke}, p={mcnemar(fixed, broke):.4f}")
    for arm, rows in runs.items():
        if arm in (base_arm, "reflexion", "reflexion_egab"):
            continue
        extra_fixed = sum(not refl[t]["solved"] and rows[t]["solved"] for t in common)
        extra_broke = sum(refl[t]["solved"] and not rows[t]["solved"] for t in common)
        print(f"  paired reflexion -> {arm}: fixed {extra_fixed}, broke {extra_broke}, "
              f"p={mcnemar(extra_fixed, extra_broke):.4f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=list(GROUPS))
    args = ap.parse_args()
    for dataset in args.datasets:
        report(dataset)
        print()


if __name__ == "__main__":
    main()
