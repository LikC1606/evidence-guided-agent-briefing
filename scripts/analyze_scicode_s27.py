#!/usr/bin/env python3
"""S27/S28: per-problem trajectory selection (the prefix-safe ensemble unit).

Two kinds of artifact are analysed the same way:
  * a fresh `egab_ptsel*` run, where the driver stored, per problem, the winner plus every
    candidate's own `steps_vec` (and `record`-free metadata);
  * an offline pool assembled from *recorded* runs of the pool's configs (sample 1), where the
    candidate vectors have to be read from the run files themselves.

Both are scored with the same question: what does the verifier-selected trajectory give, what
would each fixed config give on the same problems, and is the paired per-sub-step difference
significant (McNemar)?
"""
from __future__ import annotations
import argparse
import json
import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "plan/egab-crossmodel-20261007"
# the four configurations the S27 pool is made of
S27_POOL = [("egab_v3", "glm-flash"), ("egab_v3", "Qwen"),
            ("egab_spec", "glm-flash"), ("egab_spec", "Qwen")]
SAMPLE1_DIRS = {("egab_v3", "glm-flash"): "s20/glm-flash/runs_egab_v3.jsonl",
                ("egab_v3", "Qwen"): "s20/Qwen/runs_egab_v3.jsonl",
                ("egab_spec", "glm-flash"): "s21/glm-flash/runs_egab_spec.jsonl",
                ("egab_spec", "Qwen"): "s21/Qwen/runs_egab_spec.jsonl"}


def _vec(rec):
    return [bool(s["all_passed"]) for s in rec["steps"]]


def load_sample1() -> dict[str, dict]:
    per_problem: dict[str, list[dict]] = {}
    for cfg, rel in SAMPLE1_DIRS.items():
        for line in (PLAN / rel).open():
            r = json.loads(line)
            per_problem.setdefault(str(r["problem_id"]), []).append({
                "arm": cfg[0], "model": cfg[1],
                "steps_passed": r["steps_passed"], "n_steps": r["n_steps"],
                "checks": sum(s["passed"] for s in r["steps"]),
                "vec": _vec(r)})
    return per_problem


def load_ptsel(path: Path) -> dict[str, dict]:
    per_problem: dict[str, list[dict]] = {}
    if not path.exists():
        return per_problem
    for line in path.open():
        r = json.loads(line)
        pid = str(r["problem_id"])
        cands = []
        for c in r.get("candidates", []):
            if "steps_passed" not in c:
                continue
            vec = c.get("steps_vec")
            if vec is None and c.get("record"):
                vec = _vec(c["record"])
            cands.append({"arm": c["arm"], "model": c["model"], "draw": c.get("draw"),
                          "steps_passed": c["steps_passed"], "n_steps": c["n_steps"],
                          "checks": c.get("checks", 0), "vec": vec})
        if not cands:
            continue
        for c in cands:
            c.setdefault("n_steps", r["n_steps"])
        per_problem[pid] = {"cands": cands, "winner_vec": _vec(r),
                            "winner": r.get("selected", {}), "sel_steps": r["steps_passed"]}
    return per_problem


def report(name: str, per_problem: dict, winner_key=("checks", "steps_passed")) -> None:
    if not per_problem:
        print(f"=== {name}: no data ===\n")
        return
    def cands_of(pid):
        e = per_problem[pid]
        return e["cands"] if isinstance(e, dict) else e

    n_steps = sum(cands_of(p)[0]["n_steps"] for p in per_problem)
    sel = sum((per_problem[p]["sel_steps"] if isinstance(per_problem[p], dict)
               else max(cands_of(p), key=lambda c: (c["checks"], c["steps_passed"]))["steps_passed"])
              for p in per_problem)
    print(f"=== {name}: {len(per_problem)} problems, {n_steps} sub-steps ===")
    print(f"  SELECTED trajectory            {sel:3d}/{n_steps} ({100*sel/n_steps:.1f}%)")

    def cfg_key(c):
        return (c["arm"], c["model"], c.get("draw")) if c.get("draw") is not None \
            else (c["arm"], c["model"])
    def fmt(cfg):
        return "/".join(str(x) for x in cfg)
    cfgs = sorted({cfg_key(c) for c in cands_of(next(iter(per_problem)))})
    totals = {}
    for cfg in cfgs:
        v = 0
        for pid in per_problem:
            m = [c for c in cands_of(pid) if cfg_key(c) == cfg]
            if m:
                v += m[0]["steps_passed"]
        totals[fmt(cfg)] = v
    for k, v in sorted(totals.items(), key=lambda kv: -kv[1]):
        print(f"  fixed config {k:26s} {v:3d}/{n_steps} ({100*v/n_steps:.1f}%)")
    best_fixed = max(totals, key=lambda k: totals[k])
    print(f"\n  best fixed config              {totals[best_fixed]:3d}/{n_steps}"
          f"  -> selection adds {sel - totals[best_fixed]:+d} steps")

    orc = 0
    for pid in per_problem:
        per_cfg = {}
        for c in cands_of(pid):
            key = cfg_key(c)
            if key not in per_cfg or (c["checks"], c["steps_passed"]) > (
                    per_cfg[key]["checks"], per_cfg[key]["steps_passed"]):
                per_cfg[key] = c
        orc += max(c["steps_passed"] for c in per_cfg.values())
    print(f"  oracle over the same candidates {orc:3d}/{n_steps} ({100*orc/n_steps:.1f}%)"
          f"  capture {100*sel/max(orc,1):.1f}%")

    # per-sub-step splice oracle (unattainable under prefix-locking) and the irreducible set
    splice = irr = 0
    irr_steps = []
    for pid in sorted(per_problem, key=int):
        by_cfg = {}
        for c in cands_of(pid):
            k = cfg_key(c)
            if c["vec"] is not None and (k not in by_cfg or c["checks"] > by_cfg[k]["checks"]):
                by_cfg[k] = c
        vecs = [c["vec"] for c in by_cfg.values() if c["vec"] is not None]
        if not vecs:
            continue
        for i in range(len(vecs[0])):
            if any(v[i] for v in vecs):
                splice += 1
            else:
                irr += 1
                irr_steps.append(f"{pid}.{i+1}")
    if irr or splice:
        print(f"  per-step splice oracle (unattainable) {splice:3d}/{n_steps}"
              f" ({100*splice/n_steps:.1f}%)  -> selection loses {splice-sel:+d}")
        print(f"  sub-steps no candidate passes      {irr:3d}/{n_steps} ({100*irr/n_steps:.1f}%)"
              f"  [{' '.join(irr_steps[:26])}{' ...' if len(irr_steps)>26 else ''}]")

    print(f"\n  {'pid':>4s} {'n':>3s} {'sel':>4s}  winner                 candidates")
    for pid in sorted(per_problem, key=int):
        cs = cands_of(pid)
        w = (per_problem[pid]["winner"] if isinstance(per_problem[pid], dict)
             else None)
        wtag = f'{w.get("arm","?")}/{w.get("model","?")}' if w else "?"
        selp = (per_problem[pid]["sel_steps"] if isinstance(per_problem[pid], dict)
                else max(cs, key=lambda c: (c["checks"], c["steps_passed"]))["steps_passed"])
        detail = " ".join(f'{c["arm"].replace("egab_","")}/{c["model"].split("-")[0]}={c["steps_passed"]}'
                          for c in cs)
        nst = cs[0]["n_steps"]
        print(f"  {pid:>4s} {nst:>3d} {selp:>4d}  {wtag:<22s} {detail}")

    # paired per-sub-step test: selected trajectory vs the best fixed config
    arm_s, model_s = best_fixed.split("/")[:2]
    A, B = {}, {}
    for pid in per_problem:
        cs = cands_of(pid)
        w = (per_problem[pid]["winner_vec"] if isinstance(per_problem[pid], dict)
             else max(cs, key=lambda c: (c["checks"], c["steps_passed"]))["vec"])
        f = [c for c in cs if c["arm"] == arm_s and c["model"] == model_s
             and (c.get("draw") is None or c.get("draw") == int(best_fixed.split("/")[2])
                  if best_fixed.count("/") == 2 else True)]
        if not f or w is None or f[0]["vec"] is None:
            continue
        for i, v in enumerate(w):
            A[(pid, i)] = v
        for i, v in enumerate(f[0]["vec"]):
            B[(pid, i)] = v
    keys = [k for k in A if k in B]
    if keys:
        a = sum(A[k] for k in keys)
        b = sum(B[k] for k in keys)
        mc = mcnemar({k: A[k] for k in keys}, {k: B[k] for k in keys})
        print(f"\n  paired per-sub-step, selection vs {best_fixed}: {a} vs {b} (n={len(keys)})"
              f" delta {a-b:+d}  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")
    else:
        print("\n  paired per-sub-step: not computable (candidate vectors were not stored"
              " in this run)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ptsel", default=str(PLAN / "s27/rep/runs_egab_ptsel.jsonl"))
    ap.add_argument("--skip-sample1", action="store_true")
    args = ap.parse_args()
    if not args.skip_sample1:
        report("sample 1 (offline pool from recorded s20/s21 runs)", load_sample1())
        print()
    f = Path(args.ptsel)
    label = str(f.relative_to(ROOT)) if f.is_absolute() and str(f).startswith(str(ROOT)) else str(f)
    report(f"fresh run {label}", load_ptsel(f))


if __name__ == "__main__":
    main()
