#!/usr/bin/env python3
"""Build a cross-task verified-evidence memory for the EGAB memory arm.

The memory stores only artefacts that an *independent evaluator* verified: a
sub-step whose hidden tests all passed. It never stores a target value, and the
consumer arms always exclude entries from the problem currently being solved, so
the memory is cross-task evidence, not a leakage channel.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_scicode_egab import ASSETS, load_problems  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdirs", required=True, help="comma-separated run dirs")
    ap.add_argument("--arms", default="base,feedback_diag,feedback_pos,feedback_quant,feedback_back,egab_v3")
    ap.add_argument("--out", default="plan/egab-mem/scicode_memory.jsonl")
    args = ap.parse_args()

    problems = {str(p["problem_id"]): p for p in load_problems("test")}
    seen: set[tuple] = set()
    rows: list[dict] = []
    for outdir in args.outdirs.split(","):
        outdir = Path(outdir)
        for arm in args.arms.split(","):
            f = outdir / f"runs_{arm}.jsonl"
            if not f.exists():
                continue
            for line in f.open():
                rec = json.loads(line)
                pid = str(rec["problem_id"])
                prob = problems.get(pid)
                if prob is None:
                    continue
                for step_rec, step in zip(rec["steps"], prob["sub_steps"]):
                    if not step_rec.get("all_passed"):
                        continue
                    key = (pid, str(step_rec["step_number"]), arm)
                    if key in seen:
                        continue
                    seen.add(key)
                    code = ""
                    for a in step_rec.get("attempts", []):
                        if a.get("all_passed") and a.get("code"):
                            code = a["code"]
                    if not code:
                        continue
                    rows.append({
                        "problem_id": pid,
                        "problem_name": prob.get("problem_name", ""),
                        "step_number": str(step_rec["step_number"]),
                        "description": (step.get("step_description_prompt") or "")
                                        + "\n" + (step.get("step_background") or ""),
                        "function_header": step.get("function_header") or "",
                        "code": code,
                        "source_arm": arm,
                    })
    # dedupe by (problem, step): keep the first verified implementation
    by_cell: dict[tuple, dict] = {}
    for row in rows:
        by_cell.setdefault((row["problem_id"], row["step_number"]), row)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        for row in by_cell.values():
            fh.write(json.dumps(row) + "\n")
    print(f"wrote {len(by_cell)} verified entries to {out}")


if __name__ == "__main__":
    main()
