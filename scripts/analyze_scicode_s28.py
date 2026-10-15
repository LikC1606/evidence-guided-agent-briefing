#!/usr/bin/env python3
"""S28: does the best-of-K gain need *configuration diversity*, or only K draws?

Four independent whole-trajectory-selection pools now exist on the same held-out 12 problems:

  s27/rep     K=4  2 brief contents x 2 models   (S27 sample 2)
  s28/pool9   K=9  3 brief contents x 3 models   (S28)
  s28/same4   K=4  four independent draws of ONE configuration (S28 control)

This script puts them side by side, paired against the best *fixed* configuration inside each
pool, and pairs the two K=4 pools against each other per sub-step.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "plan/egab-crossmodel-20261007"
RUNS = {
    "S27 rep (K=4, diverse)": PLAN / "s27/rep/runs_egab_ptsel.jsonl",
    "S28 pool9 (K=9, diverse)": PLAN / "s28/pool9/runs_egab_ptsel2.jsonl",
    "S28 same4 (K=4, one config)": PLAN / "s28/same4/runs_egab_ptsel_same.jsonl",
}


def load(path: Path):
    out = {}
    if not path.exists():
        return out
    for line in path.open():
        r = json.loads(line)
        sel_vec = [bool(s["all_passed"]) for s in r["steps"]]
        cands = []
        for c in r.get("candidates", []):
            if "steps_passed" not in c:
                continue
            cands.append({"arm": c["arm"], "model": c["model"], "draw": c.get("draw"),
                          "steps_passed": c["steps_passed"], "checks": c.get("checks", 0),
                          "vec": c.get("steps_vec")})
        out[str(r["problem_id"])] = {"sel": r["steps_passed"], "vec": sel_vec,
                                     "cands": cands, "n": r["n_steps"],
                                     "winner": r.get("selected", {})}
    return out


def keyof(c):
    return (c["arm"], c["model"], c["draw"]) if c.get("draw") is not None else (c["arm"], c["model"])


def group(cands):
    """collapse a pool's candidates to one entry per configuration (best by checks)"""
    g = {}
    for c in cands:
        k = keyof(c)
        if k not in g or (c["checks"], c["steps_passed"]) > (g[k]["checks"], g[k]["steps_passed"]):
            g[k] = c
    return g


def main() -> None:
    pools = {name: load(p) for name, p in RUNS.items()}
    n_steps = 85
    print("=== S28: four verifier-selected whole-trajectory pools, held-out 12 / 85 sub-steps ===")
    print(f"  {'pool':<30s} {'K':>2s} {'selected':>9s} {'best fixed':>11s} {'oracle':>8s} "
          f"{'paired vs best fixed':>22s}")
    for name, pool in pools.items():
        if not pool:
            continue
        sel = sum(pool[p]["sel"] for p in pool)
        best_fixed, bf_name = 0, ""
        for k in group([c for p in pool for c in pool[p]["cands"]]):
            tot = 0
            for p in pool:
                m = [c for c in pool[p]["cands"] if keyof(c) == k]
                if m:
                    tot += m[0]["steps_passed"]
            if tot > best_fixed:
                best_fixed, bf_name = tot, "/".join(str(x) for x in k if x is not None)
        orc = 0
        for p in pool:
            g = group(pool[p]["cands"])
            orc += max(c["steps_passed"] for c in g.values()) if g else pool[p]["sel"]
        # paired, step level, vs that fixed configuration (vectors stored since S27b)
        A, B = {}, {}
        for p in pool:
            bf = [c for c in pool[p]["cands"]
                  if "/".join(str(x) for x in keyof(c) if x is not None) == bf_name]
            if not bf or bf[0]["vec"] is None:
                continue
            for i, v in enumerate(pool[p]["vec"]):
                A[(p, i)] = v
            for i, v in enumerate(bf[0]["vec"]):
                B[(p, i)] = v
        if A and B:
            keys = [k for k in A if k in B]
            mc = mcnemar({k: A[k] for k in keys}, {k: B[k] for k in keys})
            a, b = sum(A[k] for k in keys), sum(B[k] for k in keys)
            paired = f"{a}-{b}={a-b:+d} {mc['a_only']}/{mc['b_only']} p={mc['p']:.4f}"
        else:
            paired = "n/a (no candidate vectors)"
        cfg_count = len({(c["arm"], c["model"]) for p in pool for c in pool[p]["cands"]})
        draws = max(len(pool[p]["cands"]) for p in pool)
        print(f"  {name:<30s} {draws:>2d} {sel:>4d}/85  {best_fixed:>4d}/85   {orc:>4d}/85   {paired}"
              f"   [{cfg_count} distinct cfg, best={bf_name}]")

    # cross-arm: the two K=4 pools, selected trajectory vs selected trajectory
    a_name, b_name = "S27 rep (K=4, diverse)", "S28 same4 (K=4, one config)"
    if pools[a_name] and pools[b_name]:
        A, B = {}, {}
        for p in pools[a_name]:
            for i, v in enumerate(pools[a_name][p]["vec"]):
                A[(p, i)] = v
        for p in pools[b_name]:
            for i, v in enumerate(pools[b_name][p]["vec"]):
                B[(p, i)] = v
        keys = sorted(set(A) & set(B), key=lambda k: (int(k[0]), k[1]))
        a, b = sum(A[k] for k in keys), sum(B[k] for k in keys)
        mc = mcnemar({k: A[k] for k in keys}, {k: B[k] for k in keys})
        print(f"\n  paired sub-step, {a_name} vs {b_name}: {a} vs {b} (n={len(keys)})"
              f" delta {a-b:+d}  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")


if __name__ == "__main__":
    main()
