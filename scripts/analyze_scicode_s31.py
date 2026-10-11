#!/usr/bin/env python3
"""S31: does the verifier-selected ensemble still pay when every draw thinks?

Pool: 2x egab_v3/deepseek + 2x egab_v3/glm-flash, all with EGAB_THINK=1 (arm egab_ptsel_t).
Baseline: s30/ctrl (egab_v3/glm-flash, EGAB_THINK=0), the same 12 problems.

p73 is reported separately: its glm-flash thinking candidates do not terminate inside the
per-call retry budget, so the arm is complete on 11/12 problems only. Every statistic that
needs the full 85 sub-steps is printed on the 11-problem intersection, so the claim cannot
hide behind the missing problem.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
S30 = ROOT / "plan/egab-crossmodel-20261007/s30"
S31 = ROOT / "plan/egab-crossmodel-20261007/s31"
ARMS = {
    "s31 ptsel_t (think,K=4)":     S31 / "ptsel_t/runs_egab_ptsel_t.jsonl",
    "s31b ptsel_t2 (think,K=2ds)": S31 / "ptsel_t2/runs_egab_ptsel_t2.jsonl",
    "s31c ptsel_t3 (think,K=4ds)": S31 / "ptsel_t3/runs_egab_ptsel_t3.jsonl",
    "s30 ctrl (no think)":         S30 / "ctrl/runs_egab_v3.jsonl",
    "s30 think_deepseek (1 draw)": S30 / "think_deepseek/runs_egab_v3.jsonl",
}
NEVER = ["57.5", "60.4", "66.1", "66.6", "68.3", "68.5", "68.8",
         "69.2", "69.3", "69.5", "69.7", "73.6", "73.7", "73.8", "73.9"]


def load(path: Path):
    out = {}
    if not path.exists():
        return out
    for line in path.open():
        r = json.loads(line)
        out[str(r["problem_id"])] = {
            "n": r["n_steps"], "steps": r["steps_passed"],
            "sel": r.get("selected"),
            "cands": [(c.get("model"), c.get("steps_passed"))
                      for c in r.get("candidates", [])],
            "vec": {s["step_number"]: bool(s["all_passed"]) for s in r["steps"]}}
    return out


def main() -> None:
    data = {a: load(p) for a, p in ARMS.items()}
    print("=== S31 - thinking draws under the verifier-selected ensemble (held-out 12) ===")
    for a, d in data.items():
        if not d:
            continue
        n = sum(v["n"] for v in d.values())
        s = sum(v["steps"] for v in d.values())
        print(f"  {a:<30s} {s:3d}/{n} ({100*s/n:.1f}%)  problems={len(d)}")

    ids = sorted(set().union(*[set(d) for d in data.values()]), key=int)
    print("\n  per problem (steps passed / n_steps)   [sel = verifier's pick]")
    print(f"  {'pid':>4s} " + " ".join(f"{a[:26]:>26s}" for a in data))
    for pid in ids:
        cells = []
        for a, d in data.items():
            if pid not in d:
                cells.append("-")
            else:
                sel = d[pid].get("sel")
                cells.append(f"{d[pid]['steps']}/{d[pid]['n']}" +
                             (f" [{sel['model']}]" if sel else ""))
        print(f"  {pid:>4s} " + " ".join(f"{c:>26s}" for c in cells))

    a0, b0 = "s31 ptsel_t (think,K=4)", "s30 ctrl (no think)"
    if a0 in data and b0 in data:
        common = sorted(set(data[a0]) & set(data[b0]), key=int)
        sa = sum(data[a0][p]["steps"] for p in common)
        sb = sum(data[b0][p]["steps"] for p in common)
        na = sum(data[a0][p]["n"] for p in common)
        print(f"\n  intersection: {len(common)} problems ({na} sub-steps)")
        print(f"    {a0:<30s} {sa}/{na} ({100*sa/na:.1f}%)")
        print(f"    {b0:<30s} {sb}/{na} ({100*sb/na:.1f}%)   delta {sa-sb:+d}")
        A, B = {}, {}
        for p in common:
            for k, v in data[a0][p]["vec"].items():
                A[(p, k)] = v
            for k, v in data[b0][p]["vec"].items():
                B[(p, k)] = v
        keys = sorted(set(A) & set(B))
        mc = mcnemar({k: A[k] for k in keys}, {k: B[k] for k in keys})
        print(f"    paired McNemar: {sum(A[k] for k in keys)} vs {sum(B[k] for k in keys)}"
              f"  delta +{sum(A[k] for k in keys)-sum(B[k] for k in keys)}"
              f"  ({mc['a_only']}/{mc['b_only']} discordant)  p={mc['p']:.4f}  n={len(keys)}")
        miss = sorted(set(data[b0]) - set(data[a0]), key=int)
        print(f"    not run by the arm: {miss}  (control scored "
              f"{sum(data[b0][p]['steps'] for p in miss)}/{sum(data[b0][p]['n'] for p in miss)})")

    print("\n  the 15 never-passed sub-steps")
    hit = False
    for p in ids:
        for a, d in data.items():
            if p in d and any(d[p]["vec"].get(k) for k in NEVER):
                hit = True
                print(f"    {a:<30s} p{p}: FLIPPED {[k for k in NEVER if d[p]['vec'].get(k)]}")
    if not hit:
        print("    (no arm passed any of the 15)")

    print("\n  did the verifier's pick beat the best fixed candidate in its pool?")
    for a in [a0, "s31b ptsel_t2 (think,K=2ds)", "s31c ptsel_t3 (think,K=4ds)"]:
        if a not in data:
            continue
        for p in sorted(data[a], key=int):
            d = data[a][p]
            vals = [v for _, v in d["cands"] if isinstance(v, int)]
            if vals:
                print(f"    p{p:>3s}  picked {d['steps']:2d}  pool {vals}  "
                      f"{'PICKED MAX' if d['steps'] >= max(vals) else 'BELOW MAX'}")


if __name__ == "__main__":
    main()
