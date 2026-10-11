#!/usr/bin/env python3
"""S30: does enabling the model's thinking template crack the 15 never-passed sub-steps?

Four same-session arms on the held-out 12 (R=3, arm egab_v3):
  s30/ctrl            glm-flash, EGAB_THINK=0   (the incumbent control)
  s30/think_glm       glm-flash, EGAB_THINK=1
  s30/think_deepseek  deepseek,  EGAB_THINK=1
  s30/think_qwen      Qwen,      EGAB_THINK=1
plus the previously recorded s29/v3 (glm-flash, R=3) as an out-of-session reference.
Reports totals, per-problem breakdown, the 15 never-passed sub-steps, and paired
McNemar tests at sub-step level (exact pairing: same problems, same sub-step ids).
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
S30 = ROOT / "plan/egab-crossmodel-20261007/s30"
ARMS = {
    "ctrl(glm,T=0)":      S30 / "ctrl/runs_egab_v3.jsonl",
    "think_glm":          S30 / "think_glm/runs_egab_v3.jsonl",
    "think_deepseek":     S30 / "think_deepseek/runs_egab_v3.jsonl",
    "think_qwen":         S30 / "think_qwen/runs_egab_v3.jsonl",
    "s29/v3(glm,T=0)":    ROOT / "plan/egab-crossmodel-20261007/s29/v3/runs_egab_v3.jsonl",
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
            "n": r["n_steps"], "steps": r["steps_passed"], "tpr": r.get("test_pass_rate"),
            "vec": {s["step_number"]: bool(s["all_passed"]) for s in r["steps"]}}
    return out


def main() -> None:
    data = {a: load(p) for a, p in ARMS.items()}
    print("=== S30 - thinking mode vs the incumbent (held-out 12, arm egab_v3, R=3) ===")
    for a, d in data.items():
        if not d:
            print(f"  {a:<20s} (missing: {ARMS[a].name} not found)")
            continue
        n = sum(v["n"] for v in d.values())
        s = sum(v["steps"] for v in d.values())
        print(f"  {a:<20s} {s:3d}/{n} ({100*s/n:.1f}%)   problems={len(d)}")

    print("\n  per problem (steps passed / n_steps)")
    ids = sorted(set().union(*[set(d) for d in data.values()]), key=int)
    print(f"  {'pid':>4s} " + " ".join(f"{a[:16]:>16s}" for a in data))
    for pid in ids:
        cells = [f"{d[pid]['steps']}/{d[pid]['n']}" if pid in d else "-" for d in data.values()]
        print(f"  {pid:>4s} " + " ".join(f"{c:>16s}" for c in cells))

    print("\n  the 15 never-passed sub-steps under thinking mode")
    hit = False
    for pid in ids:
        for a, d in data.items():
            if pid not in d:
                continue
            got = [k for k in NEVER if d[pid]["vec"].get(k)]
            if got:
                hit = True
                print(f"    {a:<20s} p{pid}: FLIPPED {got}")
    if not hit:
        print("    (nothing listed = no arm passed any of the 15)")

    print("\n  paired McNemar, sub-step level (exact pairing)")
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
            sa, sb = sum(A[k] for k in keys), sum(B[k] for k in keys)
            mc = mcnemar({k: A[k] for k in keys}, {k: B[k] for k in keys})
            print(f"    {a:<20s} {sa:3d}  vs  {b:<20s} {sb:3d}   delta {sa-sb:+d}"
                  f"  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}  (n={len(keys)})")


if __name__ == "__main__":
    main()
