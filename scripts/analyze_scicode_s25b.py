#!/usr/bin/env python3
"""S25: does a domain-keyed numeric-constants / unit-system card help?

This is the one knowledge layer the prompt never contains: the existing method units
mention a numeric constant zero times, the failure taxonomy is dominated by 1e0-1e2 value
errors (the signature of a unit slip), and several held-out problems never state a unit
system. Unlike the S21 spec sheet (quoted from the prompt) this is genuinely external.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["glm-flash", "deepseek", "Qwen"]
REL = {"units": "plan/egab-crossmodel-20261007/s25b",
       "egab_units": "plan/egab-crossmodel-20261007/s25b",
       "egab_v3u": "plan/egab-crossmodel-20261007/s25b",
       "egab_v3s": "plan/egab-crossmodel-20261007/s23",
       "egab_ens": "plan/egab-crossmodel-20261007/s24",
       "egab_v3": "plan/egab-crossmodel-20261007/s20",
       "egab_spec": "plan/egab-crossmodel-20261007/s21",
       "spec": "plan/egab-crossmodel-20261007/s21",
       "feedback_pos": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
       "feedback_diag": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
       "base": "plan/egab-crossmodel-20261007/heldout_merged_{m}"}


def rows(arm, m):
    rel = REL.get(arm)
    if rel is None:
        return []
    f = ROOT / (rel.format(m=m) if "{m}" in rel else f"{rel}/{m}") / f"runs_{arm}.jsonl"
    return [json.loads(l) for l in f.open()] if f.exists() else []


def cells(arm, m):
    return {(m, str(r["problem_id"]), str(s["step_number"])): bool(s["all_passed"])
            for r in rows(arm, m) for s in r["steps"]}


def main():
    U = {a: {k: v for m in MODELS for k, v in cells(a, m).items()} for a in REL}
    print("=== step pass (held-out 12 problems, R=3) ===")
    for a, u in U.items():
        if u:
            print(f"  {a:14s} {sum(u.values()):3d}/{len(u)} ({100*sum(u.values())/len(u):4.1f}%)")
    print("\n=== per model ===")
    arms = [a for a in ("base", "feedback_diag", "feedback_pos", "egab_v3", "egab_spec",
                        "units", "egab_units", "egab_v3u") if U[a]]
    for m in MODELS:
        print(f"  {m:9s} " + "  ".join(f"{a}={sum(v for k, v in U[a].items() if k[0]==m)}/85" for a in arms))
    print("\n=== paired contrasts ===")
    for a1, a2 in (("units", "base"), ("egab_units", "feedback_diag"), ("egab_units", "units"),
                   ("egab_units", "egab_spec"), ("egab_units", "egab_v3"),
                   ("egab_v3u", "egab_v3"), ("egab_v3u", "egab_units")):
        x, y = U[a1], U[a2]
        if not x or not y:
            print(f"  {a1} vs {a2}: (no data)"); continue
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  {a1:12s} vs {a2:14s}: {sum(xk.values()):3d} vs {sum(yk.values()):3d} (n={len(keys)})"
              f"  delta {sum(xk.values())-sum(yk.values()):+4d}  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")
    print("\n=== per problem (steps_passed/n) ===")
    for m in MODELS:
        print(f"-- {m}")
        for a in ("base", "feedback_diag", "egab_v3", "units", "egab_units"):
            d = {str(r["problem_id"]): f"{r['steps_passed']}/{r['n_steps']}" for r in rows(a, m)}
            print(f"   {a:11s} " + " ".join(f"p{k}={d.get(k,'-')}" for k in sorted(d, key=int)))


if __name__ == "__main__":
    main()
