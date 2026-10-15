#!/usr/bin/env python3
"""Paired analysis for the SciCode x EGAB run.

Endpoints per problem: steps passed (all hidden tests of the sub-step), test pass
rate, problem solved. Comparisons are paired at the problem level (exact sign
test on per-problem differences) and at the step level (McNemar over the same
(problem, step) cells, exact binomial). Problems that hit an infrastructure
error in ANY arm are excluded from the paired analysis and reported separately,
so that LLM timeouts cannot masquerade as an EGAB effect.
"""

from __future__ import annotations

import argparse
import json
from math import comb
from pathlib import Path

OUTDIR = Path("/run/determined/workdir/data/egabnn/evidence-guided-agent-briefing-latest/"
              "plan/egab-scicode-r1-20261005/scicode_r3")
ARMS = ("base", "prior", "free_text", "feedback", "egab", "free_text_feedback")


def load(outdirs: list[Path], arms) -> dict[str, dict[str, dict]]:
    data: dict[str, dict[str, dict]] = {}
    for arm in arms:
        data[arm] = {}
    for outdir in outdirs:
        for arm in arms:
            f = outdir / f"runs_{arm}.jsonl"
            if not f.exists():
                continue
            for line in f.open():
                r = json.loads(line)
                data[arm][str(r["problem_id"])] = r
    return data


def steps_of(record: dict) -> dict[str, dict]:
    return {str(s["step_number"]): s for s in record["steps"]}


def exact_binom_two_sided(k: int, n: int) -> float:
    if n == 0:
        return 1.0
    # cumulative binomial with p=0.5
    def cdf(x):
        return sum(comb(n, i) for i in range(0, x + 1)) / 2 ** n
    lo = cdf(k)
    hi = 1 - cdf(k - 1)
    return min(1.0, 2 * min(lo, hi))


def sign_test(diffs: list[float]) -> dict:
    pos = sum(1 for d in diffs if d > 1e-12)
    neg = sum(1 for d in diffs if d < -1e-12)
    n = pos + neg
    return {"pos": pos, "neg": neg, "n": n, "p": exact_binom_two_sided(min(pos, neg), n)}


def mcnemar(a: dict[str, bool], b: dict[str, bool]) -> dict:
    b01 = b10 = 0
    for k in a:
        if k not in b:
            continue
        if a[k] and not b[k]:
            b10 += 1
        elif b[k] and not a[k]:
            b01 += 1
    return {"a_only": b10, "b_only": b01, "n": b10 + b01, "p": exact_binom_two_sided(min(b10, b01), b10 + b01)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=str(OUTDIR))
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    outdirs = [Path(x) for x in args.outdir.split(",") if x]
    arms = [a for a in args.arms.split(",") if a]
    data = load(outdirs, arms)
    arms = [a for a in arms if a in data]
    common = set.intersection(*[set(data[a]) for a in arms]) if arms else set()
    common = sorted(common, key=int)

    print("outdir(s): " + ", ".join(str(d) for d in outdirs))
    print(f"arms: {', '.join(arms)}   problems in all arms: {len(common)}\n")

    # infrastructure attrition
    dirty = set()
    for arm in arms:
        for pid in common:
            if data[arm][pid].get("n_step_errors", 0) > 0:
                dirty.add(pid)
    clean = [p for p in common if p not in dirty]
    print(f"problems with >=1 LLM error in some arm (excluded): {sorted(dirty, key=int)}")
    print(f"clean paired problems: {len(clean)}\n")

    print(f"{'arm':<20s} {'step%':>7s} {'test%':>7s} {'solved':>7s}  n_err  (clean subset)")
    for arm in arms:
        recs = [data[arm][p] for p in clean]
        sp = sum(r["steps_passed"] for r in recs) / max(1, sum(r["n_steps"] for r in recs))
        tp = sum(s["passed"] for r in recs for s in r["steps"]) / max(1, sum(s["total"] for r in recs for s in r["steps"]))
        sol = sum(1 for r in recs if r["problem_solved"]) / max(1, len(recs))
        ne = sum(data[arm][p].get("n_step_errors", 0) for p in common)
        print(f"{arm:<20s} {sp*100:6.1f}% {tp*100:6.1f}% {sol*100:6.1f}%  {ne:4d}")

    print("\n=== problem-level paired comparisons (clean problems) ===")
    print(f"{'contrast':<34s} {'step Δ':>8s} {'W/L':>7s} {'p':>7s} | {'test Δ':>8s} {'W/L':>7s} {'p':>7s} | {'solve Δ':>8s} {'W/L':>7s} {'p':>7s}")
    contrasts = []
    for i, a in enumerate(arms):
        for b in arms[i + 1:]:
            sr = sign_test([data[a][p]["steps_passed"] - data[b][p]["steps_passed"] for p in clean])
            tr = sign_test([data[a][p]["test_pass_rate"] - data[b][p]["test_pass_rate"] for p in clean])
            so = sign_test([int(data[a][p]["problem_solved"]) - int(data[b][p]["problem_solved"]) for p in clean])
            sa = sum(data[a][p]["steps_passed"] for p in clean); sb = sum(data[b][p]["steps_passed"] for p in clean)
            ta = sum(s["passed"] for p in clean for s in data[a][p]["steps"]); tb = sum(s["passed"] for p in clean for s in data[b][p]["steps"])
            contrasts.append({"a": a, "b": b, "step": sr, "test": tr, "solve": so,
                              "step_tot": (sa, sb), "test_tot": (ta, tb)})
            print(f"{a+' vs '+b:<34s} {sr['pos']-sr['neg']:+8d} {sr['pos']}/{sr['neg']:<5d} {sr['p']:7.3f} | "
                  f"{tr['pos']-tr['neg']:+8d} {tr['pos']}/{tr['neg']:<5d} {tr['p']:7.3f} | "
                  f"{so['pos']-so['neg']:+8d} {so['pos']}/{so['neg']:<5d} {so['p']:7.3f}")

    print("\n=== step-level McNemar (clean problems, same (problem, step) cells) ===")
    for c in contrasts:
        a, b = c["a"], c["b"]
        av = {f"{p}.{s['step_number']}": bool(s["all_passed"]) for p in clean for s in data[a][p]["steps"]}
        bv = {f"{p}.{s['step_number']}": bool(s["all_passed"]) for p in clean for s in data[b][p]["steps"]}
        r = mcnemar(av, bv)
        n = len(av)
        pa = sum(av.values()); pb = sum(bv.values())
        print(f"{a+' vs '+b:<34s} {pa}/{n} vs {pb}/{n}  a_only={r['a_only']} b_only={r['b_only']} p={r['p']:.4f}")

    if args.json:
        Path(args.json).write_text(json.dumps({"clean": clean, "dirty": sorted(dirty, key=int),
                                               "contrasts": contrasts}, indent=2))
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
