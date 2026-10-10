#!/usr/bin/env python3
"""Does a more precise knowledge brief change the result?

Contrasts, on the held-out SciCode sample (3 models x 85 sub-steps, R=3):
  base            - no brief
  egab_v3         - structured brief with the v1 (imprecise) router
  egab_route2     - structured brief with the v2 precise, step-level router
  egab_route2n    - v2 router only, no generic protocol units
  egab_route3     - v2 router + extracted reuse contract (exact earlier signatures)
  egab_v3n        - PROTOCOL units + diagnostics, NO routed units   (ablation of the knowledge block)
  egab_route2fb   - v2 precise routing + diagnostics                 (same feedback as egab_v3)
  egab_route3fb   - v2 routing + reuse contract + diagnostics
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["glm-flash", "deepseek", "Qwen"]
S20 = "plan/egab-crossmodel-20261007/s20"


def load(arm: str, model: str) -> dict:
    if arm in ("base", "feedback_diag", "feedback_pos"):
        f = ROOT / f"plan/egab-crossmodel-20261007/heldout_merged_{model}" / f"runs_{arm}.jsonl"
    else:
        f = ROOT / S20 / model / f"runs_{arm}.jsonl"
    if not f.exists():
        return {}
    return {str(json.loads(l)["problem_id"]): json.loads(l) for l in f.open()}


def cells(rows: dict) -> dict:
    return {(p, str(s["step_number"])): bool(s["all_passed"])
            for p, r in rows.items() for s in r["steps"]}


def main() -> None:
    arms = ["base", "feedback_diag", "feedback_pos", "egab_v3", "egab_v3n",
        "egab_route2", "egab_route3", "egab_route2fb", "egab_route3fb"]
    union: dict[str, dict] = {}
    for a in arms:
        n = t = 0
        per = {}
        for m in MODELS:
            c = cells(load(a, m))
            if not c:
                per[m] = "-"; continue
            per[m] = f"{sum(c.values())}/{len(c)}"
            n += sum(c.values()); t += len(c)
            for k, v in c.items():
                union.setdefault(a, {})[(m,) + k] = v
        rate = f"{100*n/t:.1f}%" if t else "-"
        print(f"  {a:14s} " + "  ".join(f"{per.get(m,'-'):>7s}" for m in MODELS)
              + f"   pooled {n}/{t} ({rate})")
    print()
    ref = union.get("base", {})
    for a in arms[1:]:
        x = union.get(a)
        if not x:
            print(f"  {a:14s} (no data)"); continue
        n = t = 0
        for m in MODELS:
            c = cells(load(a, m)); n += sum(c.values()); t += len(c)
        keys = sorted(set(ref) & set(x))
        refk = {k: ref[k] for k in keys}; ak = {k: x[k] for k in keys}
        mc = mcnemar(ak, refk)
        print(f"  {a:14s} vs base: {sum(ak.values())}/{len(keys)} vs {sum(refk.values())}/{len(keys)}"
              f"  delta {sum(ak.values())-sum(refk.values()):+d}"
              f"  arm-only/base-only {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")
    print()
    for a1, a2 in (("egab_v3", "feedback_diag"), ("egab_v3", "feedback_pos"),
                   ("egab_v3n", "feedback_diag"), ("egab_v3", "egab_v3n"),
                   ("egab_route2fb", "egab_v3"), ("egab_route3fb", "egab_v3"),
                   ("egab_route2", "base"), ("egab_route3", "base")):
        x, y = union.get(a1), union.get(a2)
        if not x or not y:
            print(f"  {a1} vs {a2}: (no data)"); continue
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  {a1:13s} vs {a2:13s}: {sum(xk.values())}/{len(keys)} vs {sum(yk.values())}/{len(keys)}"
              f"  delta {sum(xk.values())-sum(yk.values()):+d}  p={mc['p']:.4f}")


if __name__ == "__main__":
    main()
