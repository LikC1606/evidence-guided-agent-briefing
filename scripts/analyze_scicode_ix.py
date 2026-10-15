#!/usr/bin/env python3
"""Part IX: does the routed knowledge block add, and does routing precision matter?

Pools the two independent samples of the S20 arms (sample 1 = s20/, sample 2 = s20rep/)
over the 3 held-out base models and 85 sub-steps, and reports step pass plus paired
McNemar on the same (model, problem, step) keys.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["glm-flash", "deepseek", "Qwen"]
SAMPLES = {"s1": "plan/egab-crossmodel-20261007/s20",
           "s2": "plan/egab-crossmodel-20261007/s20rep"}
FIXED = {"base": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
         "feedback_diag": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
         "feedback_pos": "plan/egab-crossmodel-20261007/heldout_merged_{m}"}


def path(arm: str, model: str, sample: str) -> Path:
    if arm in FIXED:
        return ROOT / FIXED[arm].format(m=model) / f"runs_{arm}.jsonl"
    return ROOT / SAMPLES[sample] / model / f"runs_{arm}.jsonl"


def cells(arm: str, model: str, sample: str) -> dict:
    """Keyed by (sample, model, problem, step) so two samples stay distinct."""
    f = path(arm, model, sample)
    if not f.exists():
        return {}
    out = {}
    for line in f.open():
        r = json.loads(line)
        for s in r["steps"]:
            out[(sample, model, str(r["problem_id"]), str(s["step_number"]))] = bool(s["all_passed"])
    return out


def pooled(arm: str, samples=("s1", "s2")) -> dict:
    u = {}
    for sample in samples:
        for m in MODELS:
            u.update(cells(arm, m, sample))
    return u


def main() -> None:
    print("=== per-sample step pass ===")
    for arm in ("base", "feedback_diag", "egab_v3", "egab_v3n", "egab_route2fb", "egab_route3fb"):
        row = []
        for sample in ("s1", "s2"):
            u = pooled(arm, (sample,))
            row.append(f"{sum(u.values()):3d}/{len(u)}" if u else "   -   ")
        print(f"  {arm:15s} s1 {row[0]:>8s}   s2 {row[1]:>8s}")
    print("\n=== pooled over both samples (510 step-instances per arm over 3 models) ===")
    P = {a: pooled(a) for a in ("base", "feedback_diag", "feedback_pos", "egab_v3",
                                "egab_v3n", "egab_route2fb", "egab_route3fb")}
    for a, u in P.items():
        n, t = sum(u.values()), len(u)
        print(f"  {a:15s} {n:4d}/{t} ({100*n/t:4.1f}%)")
    print("\n=== paired contrasts (intersection of keys) ===")
    for a1, a2 in (("egab_v3", "egab_v3n"), ("egab_v3", "feedback_diag"),
                   ("egab_v3", "feedback_pos"), ("egab_v3n", "feedback_diag"),
                   ("egab_route2fb", "egab_v3"), ("egab_route3fb", "egab_v3"),
                   ("egab_v3", "base")):
        x, y = P[a1], P[a2]
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  {a1:14s} vs {a2:13s}: {sum(xk.values()):4d} vs {sum(yk.values()):4d} "
              f"(n={len(keys)})  delta {sum(xk.values())-sum(yk.values()):+4d}  "
              f"{mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")
    print("\n=== egab_v3 vs egab_v3n per sample ===")
    for sample in ("s1", "s2"):
        x, y = pooled("egab_v3", (sample,)), pooled("egab_v3n", (sample,))
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  {sample}: v3 {sum(xk.values()):3d}/{len(keys)} vs v3n {sum(yk.values()):3d}/{len(keys)}"
              f"  delta {sum(xk.values())-sum(yk.values()):+3d}  p={mc['p']:.4f}")
    print("\n=== egab_v3 vs egab_v3n per model (pooled samples) ===")
    for m in MODELS:
        x = {}; y = {}
        for sample in ("s1", "s2"):
            x.update(cells("egab_v3", m, sample)); y.update(cells("egab_v3n", m, sample))
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  {m:9s}: v3 {sum(xk.values()):3d}/{len(keys)} vs v3n {sum(yk.values()):3d}/{len(keys)}"
              f"  delta {sum(xk.values())-sum(yk.values()):+3d}  p={mc['p']:.4f}")


if __name__ == "__main__":
    main()
