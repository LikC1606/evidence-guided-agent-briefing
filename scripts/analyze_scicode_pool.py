#!/usr/bin/env python3
"""Cost/accuracy curve for verifier-based trajectory selection on the SciCode held-out 12.

Every run ever recorded on the held-out 12 problems is a candidate trajectory: each one is a
complete, self-consistent chain, so picking between them is prefix-safe (Part XIII) and reads
only the verifier (per-step hidden-check counts), never the expected values the agent cannot see.

This script answers two questions the single S27 sample cannot:
  1. how much headroom is left above the 4-candidate pool S27 actually ran?
  2. does the selector signal matter (checks vs whole-steps vs the graded test_pass_rate)?
"""
from __future__ import annotations
import json
import glob
import math
import os
import random
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELD = {"11", "57", "58", "60", "63", "64", "65", "66", "68", "69", "71", "73"}
# the four configs S27's pool consists of (its actual cost is 4 whole-problem runs)
S27_POOL = {("egab_v3", "glm-flash"), ("egab_v3", "Qwen"),
            ("egab_spec", "glm-flash"), ("egab_spec", "Qwen")}


MODEL_TOKENS = ["glm-flash", "deepseek", "Qwen"]


def _model_from_path(rel: str) -> str:
    for tok in MODEL_TOKENS:
        if tok in rel:
            return tok
    return "?"


def load_pool():
    pool: dict[str, list[dict]] = defaultdict(list)
    seen: set[tuple] = set()
    for f in sorted(glob.glob(str(ROOT / "plan/**/runs_*.jsonl"), recursive=True)):
        try:
            rows = [json.loads(l) for l in open(f)]
        except Exception:
            continue
        rel = os.path.relpath(f, ROOT / "plan")
        for r in rows:
            pid = str(r.get("problem_id"))
            if pid not in HELD or "steps" not in r:
                continue
            checks = sum(s["passed"] for s in r["steps"])
            ctot = sum(s["total"] for s in r["steps"])
            vec = tuple(bool(s["all_passed"]) for s in r["steps"])
            model = r.get("model") or r.get("model_used") or _model_from_path(rel)
            key = (pid, r.get("arm"), model, checks, ctot, vec)
            if key in seen:      # the same trajectory copied into two directories
                continue
            seen.add(key)
            pool[pid].append({
                "src": rel, "arm": r.get("arm"), "model": model,
                "steps_passed": r["steps_passed"], "n_steps": r["n_steps"],
                "checks": checks, "ctot": ctot, "tpr": r["test_pass_rate"], "vec": vec,
            })
    return pool


def oracle(pool, key, K, rng, tries=400):
    """Expected TOTAL steps passed over the 12 problems when the verifier picks the best of K
    candidates per problem (K random draws), averaged over `tries` independent pool draws."""
    per_problem = []
    for pid, cands in pool.items():
        if not cands:
            continue
        size = min(K, len(cands))
        s = 0
        for _ in range(tries):
            pick = max(rng.sample(cands, size), key=lambda c: (c[key], c["steps_passed"]))
            s += pick["steps_passed"]
        per_problem.append(s / tries)
    return sum(per_problem)


def main():
    pool = load_pool()
    n_steps = sum(len(c[0]["vec"]) for c in pool.values())
    print("held-out 12 problems, distinct trajectories recorded:", sum(len(v) for v in pool.values()))
    print("sub-steps:", n_steps)
    for pid in sorted(pool, key=int):
        c = pool[pid]
        print(f"  p{pid:>3s} n_cand={len(c):3d}  best={max(x['steps_passed'] for x in c)}"
              f"/{c[0]['n_steps']}  distinct_arms/models="
              f"{len({(x['arm'], x['model']) for x in c})}")

    rng = random.Random(20261010)
    print("\n=== cost curve: verifier-selected best-of-K (random K-subset of all recorded runs) ===")
    print(f"  {'K':>4s} {'steps':>7s} {'acc':>7s}  {'+vs best fixed':>15s}")
    base = oracle(pool, "checks", 1, rng)
    for K in [1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64]:
        v = oracle(pool, "checks", K, rng)
        print(f"  {K:>4d} {v:7.1f} {100*v/n_steps:6.1f}%  {v-base:+14.1f}")

    print("\n=== is it diversity, or just more draws of the same config? ===")
    print("  best-of-K, K draws of ONE config vs K draws of the whole history")
    for lbl, filt in [("egab_v3/glm-flash", ("egab_v3", "glm-flash")),
                      ("feedback_diag/*", (None, None))]:
        if filt[0] is None:
            sub = pool
        else:
            sub = {p: [c for c in cl if (c["arm"], c["model"]) == filt] for p, cl in pool.items()}
            sub = {p: cl for p, cl in sub.items() if cl}
        row = []
        for K in [1, 2, 3, 4, 8]:
            row.append(f"{oracle(sub, 'checks', K, rng):5.1f}")
        print(f"  {lbl:<20s} K=1,2,3,4,8 -> " + " ".join(row)
              + f"   (mean steps/85; n_cand/problem="
              f"{statistics.mean(len(v) for v in sub.values()):.1f})")

    print("\n=== selector signal at K=4 (all recorded runs) ===")
    for key in ["checks", "steps_passed", "tpr"]:
        v = oracle(pool, key, 4, rng)
        print(f"  {key:>12s}: {v:6.1f}/{n_steps} ({100*v/n_steps:.1f}%)")

    print("\n=== per-config table (held-out 12) ===")
    cfg: dict[tuple, list[int]] = defaultdict(list)
    for pid, cands in pool.items():
        for c in cands:
            cfg[(c["arm"], c["model"])].append(c["steps_passed"])
    rows = []
    for k, v in cfg.items():
        if len(v) < 6:
            continue
        rows.append((sum(v) / len(v) / 85 * 12 * 0 + sum(v) / len(v) * 12 / 85, k, len(v),
                     sum(v) / len(v) * 12, max(v)))
    for acc, k, n, mean_steps, mx in sorted(rows, reverse=True)[:14]:
        print(f"  {k[0]:<14s} {k[1]:<10s} n={n:3d}  mean={mean_steps:5.1f}/12 "
              f"({100*acc:4.1f}%)  best-problem-run={mx}")

    def pool_score(configs, key="checks"):
        """Steps passed when the verifier picks, per problem, the best of the given configs."""
        tot = 0
        for pid, cands in pool.items():
            sel = [c for c in cands if (c["arm"], c["model"]) in configs]
            if not sel:
                continue
            tot += max(sel, key=lambda c: (c[key], c["steps_passed"]))["steps_passed"]
        return tot

    print("\n=== candidate-pool design (post-hoc pools, held-out) ===")
    pools = {
        "S27 pool: v3+spec x glm+Qwen (4 cfg)": S27_POOL,
        "v3 x 3 models": {("egab_v3", "glm-flash"), ("egab_v3", "Qwen"), ("egab_v3", "deepseek")},
        "v3+spec+units x 3 models (9 cfg)": {
            (a, m) for a in ("egab_v3", "egab_spec", "egab_units")
            for m in ("glm-flash", "Qwen", "deepseek")},
        "top-8 configs by mean": {k for _, k, _, _, _ in sorted(rows, reverse=True)[:8]},
        "top-16 configs by mean": {k for _, k, _, _, _ in sorted(rows, reverse=True)[:16]},
        "all distinct configs": {k for k in cfg},
    }
    for name, cfgs in pools.items():
        print(f"  {name:<40s} {len(cfgs):2d} cfg -> {pool_score(cfgs)}/85 "
              f"({100*pool_score(cfgs)/85:.1f}%)")


if __name__ == "__main__":
    main()
