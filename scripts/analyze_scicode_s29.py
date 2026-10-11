#!/usr/bin/env python3
"""S29: does the structural + exception diagnostic beat the incumbent one?

Three same-session arms on the held-out 12 (glm-flash, R=3):
  s29/v3      egab_v3            - routed brief + incumbent diagnostic
  s29/v5      egab_v5            - routed brief + structural/exception diagnostic
  s29/struct  feedback_struct    - structural/exception diagnostic only, no brief

Reports totals, the per-problem breakdown for the 15 never-passed sub-steps, and paired
McNemar tests at sub-step level between the arms (the same problems, so the pairing is exact).
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "plan/egab-crossmodel-20261007/s29"
ARMS = {"egab_v3": PLAN / "v3/runs_egab_v3.jsonl",
        "egab_v5": PLAN / "v5/runs_egab_v5.jsonl",
        "feedback_struct": PLAN / "struct/runs_feedback_struct.jsonl"}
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
            "vec": {s["step_number"]: bool(s["all_passed"]) for s in r["steps"]}}
    return out


def main() -> None:
    data = {a: load(p) for a, p in ARMS.items()}
    print("=== S29 - structural + exception diagnostic vs the incumbent (held-out 12, glm-flash R=3) ===")
    for a, d in data.items():
        if not d:
            continue
        n = sum(v["n"] for v in d.values())
        s = sum(v["steps"] for v in d.values())
        print(f"  {a:<18s} {s:3d}/{n} ({100*s/n:.1f}%)   problems={len(d)}")
    base = "egab_v3"
    print("\n  per problem (steps passed / n_steps)")
    ids = sorted(set().union(*[set(d) for d in data.values()]), key=int)
    print(f"  {'pid':>4s} " + " ".join(f"{a[:16]:>16s}" for a in data))
    for pid in ids:
        cells = []
        for a, d in data.items():
            cells.append(f"{d[pid]['steps']}/{d[pid]['n']}" if pid in d else "-")
        print(f"  {pid:>4s} " + " ".join(f"{c:>16s}" for c in cells))

    print("\n  the 15 never-passed sub-steps under the new channel")
    for pid in ids:
        for a, d in data.items():
            if pid not in d:
                continue
            got = [k for k in NEVER if k in d[pid]["vec"] and d[pid]["vec"][k]]
            if got:
                print(f"    {a:<18s} p{pid}: FLIPPED {got}")
    print("    (nothing listed = no arm passed any of the 15)")

    print("\n  paired McNemar, sub-step level")
    names = [a for a in data if data[a]]
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            A, B = {}, {}
            for pid in data[a]:
                if pid not in data[b]:
                    continue
                for k, v in data[a][pid]["vec"].items():
                    A[(pid, k)] = v
                for k, v in data[b][pid]["vec"].items():
                    B[(pid, k)] = v
            keys = sorted(set(A) & set(B))
            if not keys:
                continue
            mc = mcnemar({k: A[k] for k in keys}, {k: B[k] for k in keys})
            print(f"    {a:<18s} {sum(A[k] for k in keys):3d}  vs  {b:<18s} "
                  f"{sum(B[k] for k in keys):3d}   delta {sum(A[k] for k in keys)-sum(B[k] for k in keys):+d}"
                  f"  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}  (n={len(keys)})")


if __name__ == "__main__":
    main()
