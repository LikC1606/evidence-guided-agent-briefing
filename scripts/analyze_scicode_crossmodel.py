#!/usr/bin/env python3
"""Cross-model / cross-sample analysis of the SciCode x EGAB runs.

The earlier analysis (``analyze_scicode.py``) compares arms within one sample. This
script adds the two things the cross-model replication needs:

* a *conditional* repair rate - among sub-steps that failed their first attempt while
  the prefix (every earlier sub-step in that run) was still correct, how many pass by
  the last round. Conditioning on a correct prefix removes the cascade luck that makes
  total step-pass counts swing with a single early sample, because SciCode is
  prefix-locked (a broken prefix makes every later sub-step fail for reasons the repair
  prompt cannot address);
* a single table across samples and base models, plus paired McNemar tests for the
  contrasts that matter (each feedback arm vs base, and feedback_posloc vs feedback_pos).

Usage: ``analyze_scicode_crossmodel.py [--json out.json]``
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import exact_binom_two_sided, mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SAMPLES: list[tuple[str, str, str]] = [
    ("glm-flash", "held-out", "plan/egab-scicode-r1-20261005/scicode_test12_heldout"),
    ("glm-flash", "held-out-2", "plan/egab-crossmodel-20261007/heldout2_glm"),
    ("glm-flash", "S1", "plan/egab-scicode-r1-20261005/scicode_test12"),
    ("deepseek", "held-out", "plan/egab-crossmodel-20261007/deepseek"),
    ("Qwen", "held-out", "plan/egab-crossmodel-20261007/Qwen"),
    ("Qwen", "held-out-2", "plan/egab-crossmodel-20261007/heldout2_Qwen"),
    ("Qwen", "S1", "plan/egab-crossmodel-20261007/Qwen_s1"),
    ("Qwen", "S2", "plan/egab-crossmodel-20261007/Qwen_s2"),
]
ARMS = ("base", "feedback_diag", "feedback_pos", "feedback_loc", "feedback_posloc")


def fisher(r1: float, n1: int, r2: float, n2: int) -> float:
    """Two-sided Fisher exact test on 2x2 counts (closed-form via hypergeometric)."""
    from math import comb
    a = round(r1 * n1)
    b = n1 - a
    c = round(r2 * n2)
    d = n2 - c
    n = a + b + c + d
    row1, col1 = a + b, a + c

    def prob(x: int) -> float:
        return comb(row1, x) * comb(n - row1, col1 - x) / comb(n, col1)

    lo, hi = max(0, col1 - (n - row1)), min(row1, col1)
    obs = prob(a)
    p = sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= obs + 1e-12)
    return min(1.0, p)


def load(outdir: Path, arm: str) -> dict[str, dict] | None:
    f = outdir / f"runs_{arm}.jsonl"
    if not f.exists():
        return None
    rows = {}
    for line in f.open():
        r = json.loads(line)
        rows[str(r["problem_id"])] = r
    return rows or None


def conditional_repair(rows: dict[str, dict]) -> dict:
    """Repair counts split by whether the prefix was correct when the step failed."""
    out = {"good": [0, 0], "bad": [0, 0], "first_pass": 0, "steps": 0}
    for r in rows.values():
        prefix_ok = True
        for st in r["steps"]:
            attempts = st["attempts"]
            out["steps"] += 1
            first_ok = bool(attempts and attempts[0].get("all_passed"))
            repaired = bool(attempts) and any(a.get("all_passed") for a in attempts[1:])
            if first_ok:
                out["first_pass"] += 1
            else:
                key = "good" if prefix_ok else "bad"
                out[key][0] += 1
                out[key][1] += int(repaired)
            prefix_ok = prefix_ok and bool(st["all_passed"])
    return out


def step_vector(rows: dict[str, dict], arm_tag: str) -> dict[str, bool]:
    return {f"{arm_tag}:{p}.{s['step_number']}": bool(s["all_passed"])
            for p, r in rows.items() for s in r["steps"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    data: dict[tuple[str, str], dict[str, dict]] = {}
    for model, tag, rel in SAMPLES:
        outdir = ROOT / rel
        for arm in ARMS:
            rows = load(outdir, arm)
            if rows:
                data[(model, tag, arm)] = rows

    report: dict = {"samples": {}}
    print(f"{'model':10s} {'sample':11s} {'arm':16s} {'steps':>7s} {'step%':>7s} "
          f"{'1st-rd':>7s} {'fail|good':>10s} {'repair%':>8s} {'calls':>6s} {'steps/1k':>9s}")
    for model, tag, _ in SAMPLES:
        if not any((model, tag, a) in data for a in ARMS):
            continue
        key = f"{model}/{tag}"
        report["samples"][key] = {}
        for arm in ARMS:
            rows = data.get((model, tag, arm))
            if not rows:
                continue
            n = sum(r["n_steps"] for r in rows.values())
            passed = sum(r["steps_passed"] for r in rows.values())
            calls = sum(len(st["attempts"]) for r in rows.values() for st in r["steps"])
            cr = conditional_repair(rows)
            good_fail, good_fix = cr["good"]
            rate = 100 * good_fix / good_fail if good_fail else 0.0
            report["samples"][key][arm] = {
                "problems": len(rows), "steps": n, "steps_passed": passed,
                "step_rate": passed / n if n else 0.0, "calls": calls,
                "steps_per_1k_calls": 1000 * passed / calls if calls else 0.0,
                "first_round_passed": cr["first_pass"],
                "fail_good_prefix": good_fail, "repaired_good_prefix": good_fix,
                "repair_rate_good_prefix": rate,
                "fail_bad_prefix": cr["bad"][0], "repaired_bad_prefix": cr["bad"][1],
                "errors": sum(r.get("n_step_errors", 0) for r in rows.values()),
            }
            print(f"{model:10s} {tag:11s} {arm:16s} {passed:3d}/{n:<3d} "
                  f"{100*passed/n:6.1f}% {cr['first_pass']/n*100:6.1f}% "
                  f"{good_fix:4d}/{good_fail:<4d} {rate:7.1f}% {calls:6d} "
                  f"{1000*passed/calls:8.1f}")
        print()

    print("=== paired McNemar, per sample (step cells) ===")
    report["contrasts"] = {}
    for key, arms in report["samples"].items():
        model, tag = key.split("/")
        vectors = {a: step_vector(data[(model, tag, a)], key) for a in arms}
        report["contrasts"][key] = {}
        for a in ("feedback_diag", "feedback_pos", "feedback_loc", "feedback_posloc"):
            for b in ("base", "feedback_pos"):
                if a == b or a not in vectors or b not in vectors:
                    continue
                r = mcnemar(vectors[a], vectors[b])
                r["a_total"] = sum(vectors[a].values())
                r["b_total"] = sum(vectors[b].values())
                report["contrasts"][key][f"{a}_vs_{b}"] = r
                print(f"{key:22s} {a+' vs '+b:34s} {r['a_total']:3d} vs {r['b_total']:3d} "
                      f"a_only={r['a_only']:2d} b_only={r['b_only']:2d} p={r['p']:.4f}")

    # Pool every (model, sample) run: conditional repair is the only endpoint that is
    # comparable across samples, because it holds the prefix and the first attempt fixed
    # and asks only what a repair round buys.
    print("\n=== pooled conditional repair (all samples pooled, unpaired two-proportion) ===")
    pooled: dict[str, dict] = {}
    for arm in ARMS:
        fail = fix = 0
        for (_model, _tag, a), rows in data.items():
            if a != arm:
                continue
            cr = conditional_repair(rows)
            fail += cr["good"][0]
            fix += cr["good"][1]
        if not fail:
            continue
        p_a = fix / fail
        pooled[arm] = {"fail_good_prefix": fail, "repaired": fix, "rate": p_a}
        vs_base = ""
        if arm != "base" and "base" in pooled:
            pb = pooled["base"]
            vs_base = f"  vs base p={fisher(p_a, fail, pb['rate'], pb['fail_good_prefix']):.4f}"
        print(f"  {arm:16s} repaired {fix:3d}/{fail:<3d} = {100*p_a:5.1f}%{vs_base}")
    report["pooled_conditional_repair"] = pooled

    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2))
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
