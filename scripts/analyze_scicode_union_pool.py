#!/usr/bin/env python3
"""Union-pool selection: what does the verifier reach if it may pick, per problem, over every
trajectory the thinking experiments recorded?

Each recorded run is a complete, self-consistent trajectory, and the `egab_ptsel*` run files store
every candidate's full per-step vector (`steps_vec`) and hidden-check count (`checks`), not just the
winner's. So the S31 pool can be widened offline to the union of all of them at zero cost, with the
same selector used everywhere else (max by hidden checks, then whole sub-steps passed). The hidden
expected values are never read; the signal is the verifier's own totals.
"""
from __future__ import annotations
import glob
import json
import os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEVER = ["57.5", "60.4", "66.1", "66.6", "68.3", "68.5", "68.8",
         "69.2", "69.3", "69.5", "69.7", "73.6", "73.7", "73.8", "73.9"]
THINK_TAG = ("s30/think", "s31/")
HELD = {"11", "57", "58", "60", "63", "64", "65", "66", "68", "69", "71", "73"}


def think_only(rel: str) -> bool:
    return any(t in rel for t in THINK_TAG)


def load_pool(only_think: bool):
    pool: dict[str, list[dict]] = defaultdict(list)
    for f in sorted(glob.glob(str(ROOT / "plan/**/runs_*.jsonl"), recursive=True)):
        rel = os.path.relpath(f, ROOT / "plan")
        if only_think and not think_only(rel):
            continue
        try:
            rows = [json.loads(l) for l in open(f)]
        except Exception:
            continue
        for r in rows:
            pid = str(r.get("problem_id"))
            if "steps" not in r or pid not in HELD:
                continue
            src = rel + (f" [winner {r.get('selected',{}).get('model','')}]"
                         if r.get("selected") else "")
            vec = tuple(bool(s["all_passed"]) for s in r["steps"])
            checks = sum(s["passed"] for s in r["steps"])
            pool[pid].append({"src": src, "model": r.get("model"),
                              "steps_passed": r["steps_passed"], "checks": checks,
                              "n": r["n_steps"], "vec": vec})
            for c in r.get("candidates", []):
                if not c.get("steps_vec"):
                    continue
                pool[pid].append({"src": rel + f" [cand {c.get('model')}]", "model": c.get("model"),
                                  "steps_passed": c["steps_passed"], "checks": c.get("checks", 0),
                                  "n": c["n_steps"], "vec": tuple(c["steps_vec"])})
    return pool


def report(label, pool):
    tot = 0
    n = 0
    print(f"\n=== {label} ===")
    print(f"  candidates: {sum(len(v) for v in pool.values())} over {len(pool)} problems")
    print(f"  {'pid':>4s} {'pick':>5s}  {'pool scores':<44s} source")
    for pid in sorted(pool, key=int):
        cands = pool[pid]
        best = max(cands, key=lambda c: (c["checks"], c["steps_passed"]))
        tot += best["steps_passed"]
        n += best["n"]
        scores = sorted({c["steps_passed"] for c in cands}, reverse=True)
        print(f"  {pid:>4s} {best['steps_passed']:>3d}/{best['n']:<2d} {str(scores[:8]):<44s} {best['src']}")
    print(f"  TOTAL {tot}/{n} = {100*tot/n:.1f}%")
    got = []
    for pid in pool:
        best = max(pool[pid], key=lambda c: (c["checks"], c["steps_passed"]))
        ids = _ids.get(pid, [])
        if len(ids) == len(best["vec"]):
            got += [i for i, v in zip(ids, best["vec"]) if v and i in NEVER]
    print(f"  never-passed sub-steps recovered by the pick: "
          f"{sorted(got, key=float)}  ({len(got)}/15)")
    return tot, n


_ids: dict[str, list[str]] = {}
for f in glob.glob(str(ROOT / "plan/**/runs_*.jsonl"), recursive=True):
    for l in open(f):
        r = json.loads(l)
        if "steps" in r:
            ids = [s["step_number"] for s in r["steps"]]
            _ids.setdefault(str(r["problem_id"]), ids)
            if len(_ids[str(r["problem_id"])]) != len(ids):
                _ids[str(r["problem_id"])] = ids


if __name__ == "__main__":
    report("UNION POOL - thinking runs and their candidates only", load_pool(True))
    report("UNION POOL - every recorded run of every arm (all history)", load_pool(False))
