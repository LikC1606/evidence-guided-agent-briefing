#!/usr/bin/env python3
"""S26: verifier-selected cross-model ensemble vs the best single model.

Pool = one round-1 draw from each of glm-flash / deepseek / Qwen with the egab_v3 brief,
selected per sub-step by the visible partial pass count, then repaired with the winner's model.
Cost 5 calls/step (3 draws + 2 repairs) vs 3 for the single-model R=3 arms, so the cost-matched
control is egab_v3 at R=5.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["glm-flash", "deepseek", "Qwen"]


def load(path):
    p = ROOT / path
    return [json.loads(l) for l in p.open()] if p.exists() else []


def cells(rows, tag):
    out = {}
    for r in rows:
        for s in r["steps"]:
            out[(tag, str(r["problem_id"]), str(s["step_number"]))] = bool(s["all_passed"])
    return out


def per_model_cells(m, outdir="plan/egab-crossmodel-20261007/s20"):
    return cells(load(f"{outdir}/{m}/runs_egab_v3.jsonl"), m)


def main():
    xm = cells(load("plan/egab-crossmodel-20261007/s26/ens/runs_egab_xm.jsonl"), "xm")
    v3 = {}
    for m in MODELS:
        v3.update(per_model_cells(m))
    # the R=5 cost-matched control is only complete for glm-flash (the others were stopped)
    r5_full = load("plan/egab-crossmodel-20261007/s26/glm-flash/runs_egab_v3.jsonl")
    r5 = cells(r5_full, "glm-flash")
    v3u_rows = load("plan/egab-crossmodel-20261007/s26/v3u_glm/runs_egab_v3u.jsonl")

    print("=== step pass over the same 85 held-out sub-steps ===")
    print(f"  egab_xm  (3-model ensemble)        {sum(xm.values()):3d}/{len(xm)} "
          f"({100*sum(xm.values())/len(xm):.1f}%)")
    for m in MODELS:
        u = per_model_cells(m)
        print(f"  egab_v3  {m:9s} alone        {sum(u.values()):3d}/{len(u)}")
    print(f"  egab_v3  3-model pool (3x)         {sum(v3.values()):3d}/{len(v3)}")
    n5 = sum(r["n_steps"] for r in r5_full)
    print(f"  egab_v3  glm-flash R=5 (cost ctrl)  {sum(r['steps_passed'] for r in r5_full):3d}/{n5}"
          f"  ({'complete' if n5 == 85 else 'PARTIAL'})")
    if v3u_rows:
        n3u = sum(r["n_steps"] for r in v3u_rows)
        print(f"  egab_v3u glm (v3+constants)        "
              f"{sum(r['steps_passed'] for r in v3u_rows):3d}/{n3u}"
              f"  ({'complete' if n3u == 85 else 'PARTIAL - not a result'})")

    # paired: xm vs each single model, and vs the naive per-step oracle
    xmk = {k[1:]: v for k, v in xm.items()}     # drop the tag -> (problem, step)
    print("\n=== paired contrasts ===")
    for m in MODELS:
        y = {k[1:]: v for k, v in per_model_cells(m).items()}
        keys = sorted(set(xmk) & set(y))
        xm, y = xmk, y
        xk = {k: xm[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  egab_xm vs {m:9s} alone: {sum(xk.values()):3d} vs {sum(yk.values()):3d}"
              f"  delta {sum(xk.values())-sum(yk.values()):+3d}  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")
    xm = {("xm",) + k: v for k, v in xmk.items()}

    r5k = {k[1:]: v for k, v in r5.items()}
    keys = sorted(set(xmk) & set(r5k))
    mc = mcnemar({k: xmk[k] for k in keys}, {k: r5k[k] for k in keys})
    print(f"  egab_xm vs glm-flash R=5 (cost-matched): {sum(xmk[k] for k in keys):3d}"
          f" vs {sum(r5k[k] for k in keys):3d}  delta {sum(xmk[k] for k in keys)-sum(r5k[k] for k in keys):+3d}"
          f"  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")

    # naive per-step oracle over the three single-model arms, on the SAME keys as xm
    oracle = 0
    for k in xmk:
        best = max(v3.get((m,) + k, False) for m in MODELS)
        oracle += int(best)
    print(f"  naive per-step oracle (3 models)   {oracle}/{len(xmk)} "
          f"({100*oracle/len(xmk):.1f}%)  [prefix-naive upper bound]")

    print("\n=== per problem ===")
    names = {str(r["problem_id"]): r["problem_name"] for r in
             load("plan/egab-crossmodel-20261007/s26/ens/runs_egab_xm.jsonl")}
    row = {}
    for tag, rows in (("xm", load("plan/egab-crossmodel-20261007/s26/ens/runs_egab_xm.jsonl")),):
        for r in rows:
            row.setdefault((tag, str(r["problem_id"])), (r["steps_passed"], r["n_steps"]))
    for m in MODELS:
        for r in load(f"plan/egab-crossmodel-20261007/s20/{m}/runs_egab_v3.jsonl"):
            row[(m, str(r["problem_id"]))] = (r["steps_passed"], r["n_steps"])
    for pid in sorted(names, key=int):
        def g(tag):
            v = row.get((tag, pid))
            return f"{v[0]}/{v[1]}" if v else "-"
        print(f"  p{pid:<3s} {names[pid][:26]:<26s} xm={g('xm'):>5s} "
              + " ".join(f"{m[:4]}={g(m):>5s}" for m in MODELS))


if __name__ == "__main__":
    main()
