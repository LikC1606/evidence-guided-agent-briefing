#!/usr/bin/env python3
"""Does the EGAB evidence channel keep paying off with more compute?

Compares the held-out SciCode ladder at R=3 (one shot + two repairs) with a fresh
R=6 run of the same arms, models and 85 sub-steps. Endpoints are step pass (all
hidden checks of the sub-step pass) and per-test pass rate; the paired contrast is
base vs feedback_pos (S9) inside each budget, so the model/step sample is held fixed.

Usage: python scripts/analyze_scicode_rounds.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import exact_binom_two_sided, mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SYMS = {"glm-flash": "H", "deepseek": "D", "Qwen": "Q"}
ARMS = ("base", "feedback_pos")

# budget -> model -> arm -> relative dir
DIRS = {
    3: {m: f"plan/egab-crossmodel-20261007/heldout_merged_{m}" for m in SYMS},
    6: {m: f"plan/egab-crossmodel-20261007/rounds6/{m}" for m in SYMS},
}


def load(rel: str, arm: str) -> dict:
    f = ROOT / rel / f"runs_{arm}.jsonl"
    if not f.exists():
        return {}
    out = {}
    for line in f.open():
        r = json.loads(line)
        out[str(r["problem_id"])] = r
    return out


def cells(rows: dict) -> dict:
    """(problem, step) -> bool for step pass; plus test tallies."""
    st: dict = {}
    tests = [0, 0]
    for pid, r in rows.items():
        for s in r["steps"]:
            st[(pid, str(s["step_number"]))] = bool(s["all_passed"])
            tests[0] += s["passed"]
            tests[1] += s["total"]
    return {"steps": st, "tests": tuple(tests)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    payload = {}
    pooled: dict = {}
    for budget in (3, 6):
        pooled[budget] = {a: {"steps_passed": 0, "steps_total": 0} for a in ARMS}
        print(f"\n################  R = {budget} rounds  ################")
        for model in SYMS:
            merged: dict = {}
            for arm in ARMS:
                rows = load(DIRS[budget][model], arm)
                if not rows:
                    print(f"  {model:9s} {arm:14s} MISSING")
                    continue
                c = cells(rows)
                merged[arm] = c
                n, tot = sum(c["steps"].values()), len(c["steps"])
                pooled[budget][arm]["steps_passed"] += n
                pooled[budget][arm]["steps_total"] += tot
                print(f"  {model:9s} {arm:14s} steps {n:2d}/{tot} ({100*n/tot:4.1f}%)  "
                      f"tests {c['tests'][0]}/{c['tests'][1]} ({100*c['tests'][0]/c['tests'][1]:4.1f}%)")
            if len(merged) == 2:
                kb = merged["base"]["steps"]
                kp = merged["feedback_pos"]["steps"]
                keys = sorted(set(kb) & set(kp))
                b = {k: kb[k] for k in keys}
                p = {k: kp[k] for k in keys}
                mc = mcnemar(p, b)
                print(f"    paired base vs pos: base {sum(kb[k] for k in keys)}/{len(keys)} vs "
                      f"pos {sum(kp[k] for k in keys)}/{len(keys)} -> "
                      f"{sum(kp[k] for k in keys)-sum(kb[k] for k in keys):+d} steps; "
                      f"McNemar pos_only={mc['a_only']} base_only={mc['b_only']} p={mc['p']:.4f}")
                payload.setdefault(str(budget), {})[model] = {
                    "base": sum(kb[k] for k in keys), "pos": sum(kp[k] for k in keys),
                    "n": len(keys), **mc}
    print("\n################  pooled  ################")
    for budget in (3, 6):
        for arm in ARMS:
            v = pooled[budget][arm]
            rate = 100 * v["steps_passed"] / v["steps_total"] if v["steps_total"] else float("nan")
            print(f"  R={budget} {arm:14s} {v['steps_passed']:3d}/{v['steps_total']} ({rate:4.1f}%)")
    if args.json:
        Path(args.json).write_text(json.dumps(payload, indent=1))
        print("wrote", args.json)


if __name__ == "__main__":
    main()
