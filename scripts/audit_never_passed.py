#!/usr/bin/env python3
"""Which held-out sub-steps has NO recorded configuration ever passed?

Reads every `runs_*.jsonl` under plan/ (all arms, models and samples ever run on the held-out
12 problems) and reports (a) the sub-steps never passed by anything, (b) the near-misses that
exactly one or two trajectories get, and (c) the two ceilings those imply: the best whole
trajectory recorded per problem (what selection can reach) and the per-step splice ceiling
(what no prefix-locked system can reach).
"""
from __future__ import annotations
import glob
import json
import os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELD = {"11", "57", "58", "60", "63", "64", "65", "66", "68", "69", "71", "73"}


def main() -> None:
    everpass: dict[str, int] = defaultdict(int)
    npass: dict[str, int] = defaultdict(int)
    prov: dict[str, set] = defaultdict(set)
    best: dict[str, int] = defaultdict(int)
    for f in sorted(glob.glob(str(ROOT / "plan/**/runs_*.jsonl"), recursive=True)):
        try:
            rows = [json.loads(l) for l in open(f)]
        except Exception:
            continue
        rel = os.path.relpath(f, ROOT / "plan")
        tag = "/".join(rel.split("/")[1:-1]) or rel.split("/")[0]
        for r in rows:
            pid = str(r.get("problem_id"))
            if pid not in HELD:
                continue
            if "steps_passed" in r:
                best[pid] = max(best[pid], r["steps_passed"])
            for s in r.get("steps", []):
                k = s["step_number"]
                npass[k] += 1
                if s["all_passed"]:
                    everpass[k] += 1
                    prov[k].add(tag)
    allk = sorted(npass, key=lambda x: (int(x.split(".")[0]), int(x.split(".")[1])))
    never = [k for k in allk if everpass[k] == 0]
    print(f"held-out sub-steps: {len(allk)}   passed by anything: {len(allk)-len(never)}")
    print(f"never passed by any recorded configuration ({len(never)}):")
    print("   " + " ".join(never))
    low = [(k, everpass[k], npass[k]) for k in allk if 0 < everpass[k] <= 2]
    print(f"\nhard but possible (passed by <=2 trajectories):")
    for k, a, n in low:
        print(f"   {k:>6s} {a}/{n}  from {sorted(prov[k])}")
    print(f"\nwhole-trajectory best recorded per problem: {sum(best.values())}/{len(allk)}")
    splice = sum(1 for k in allk if everpass[k] > 0)
    print(f"per-step splice ceiling over everything recorded: {splice}/{len(allk)}")


if __name__ == "__main__":
    main()
