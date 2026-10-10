#!/usr/bin/env python3
"""S21: does an explicit, problem-specific spec sheet (equations + contract) help?"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["glm-flash", "deepseek", "Qwen"]
REL = {"spec": "plan/egab-crossmodel-20261007/s21",
       "egab_spec": "plan/egab-crossmodel-20261007/s21",
       "egab_v3": "plan/egab-crossmodel-20261007/s20",
       "egab_v3n": "plan/egab-crossmodel-20261007/s20",
       "feedback_diag": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
       "feedback_pos": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
       "base": "plan/egab-crossmodel-20261007/heldout_merged_{m}"}


def cells(arm: str, m: str) -> dict:
    rel = REL[arm]
    f = ROOT / (rel.format(m=m) if "{m}" in rel else f"{rel}/{m}") / f"runs_{arm}.jsonl"
    if not f.exists():
        return {}
    out = {}
    for line in f.open():
        r = json.loads(line)
        for s in r["steps"]:
            out[(m, str(r["problem_id"]), str(s["step_number"]))] = bool(s["all_passed"])
    return out


def main() -> None:
    U = {a: {k: v for m in MODELS for k, v in cells(a, m).items()} for a in REL}
    print("=== step pass (held-out, R=3) ===")
    for a, u in U.items():
        if u:
            print(f"  {a:14s} {sum(u.values()):3d}/{len(u)} ({100*sum(u.values())/len(u):4.1f}%)")
    print("\n=== per model ===")
    for m in MODELS:
        print(f"  {m:9s} " + "  ".join(
            f"{a}={sum(v for k, v in U[a].items() if k[0]==m)}/85" for a in ("base","feedback_diag","egab_v3","spec","egab_spec")))
    print("\n=== paired contrasts ===")
    for a1, a2 in (("spec", "base"), ("egab_spec", "feedback_diag"), ("egab_spec", "egab_v3"),
                   ("egab_spec", "base"), ("egab_spec", "spec")):
        x, y = U[a1], U[a2]
        if not x or not y:
            print(f"  {a1} vs {a2}: (no data)"); continue
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  {a1:12s} vs {a2:13s}: {sum(xk.values()):3d} vs {sum(yk.values()):3d} (n={len(keys)})"
              f"  delta {sum(xk.values())-sum(yk.values()):+4d}  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")


if __name__ == "__main__":
    main()
