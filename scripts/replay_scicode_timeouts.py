#!/usr/bin/env python3
"""Replay recorded *timed-out* SciCode attempts with a generous evaluator timeout.

``evaluate_accumulated`` caps a step at 180s. Some hidden checks (p57.5's shooting
method over Emax/Estep, p60.5's MC over 9 densities, p64.6's GCMC) are expensive, so
a candidate can score 0 for the harness's patience rather than for a wrong answer.

This reconstructs the exact accumulated namespace each timed-out attempt was run in
(deps + the incumbent code of every earlier sub-step, as ``run_problem`` built it)
and re-scores it with a larger timeout.

Usage:  python scripts/replay_scicode_timeouts.py SECONDS RUN.jsonl [RUN.jsonl ...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scicode_eval import evaluate_step  # noqa: E402

ASSETS = Path("/run/determined/workdir/data/egabnn/scicode_assets")
H5 = str(ASSETS / "test_data.h5")
VENV_PY = "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python"
PROBLEMS = {json.loads(l)["problem_id"]: json.loads(l)
            for l in open(ASSETS / "problems_test.jsonl")}


def best_code(step: dict) -> str:
    real = [a for a in step["attempts"] if "code" in a]
    if not real:
        return ""
    return max(real, key=lambda a: a["passed"]).get("code") or ""


def main() -> None:
    big = int(sys.argv[1])
    for rel in sys.argv[2:]:
        rows = [json.loads(l) for l in open(ROOT / rel)]
        print(f"\n===== {rel}  (budget {big}s)", flush=True)
        for r in rows:
            prob = PROBLEMS.get(r["problem_id"])
            if prob is None:
                continue
            deps = prob["required_dependencies"] or ""
            prefix: list[str] = []
            for st, real_step in zip(r["steps"], prob["sub_steps"]):
                tos = [a for a in st["attempts"]
                       if "code" in a and any("timeout" in str(e) for e in (a.get("errors") or []))]
                if tos:
                    code = tos[0]["code"]
                    full = deps + "\n" + "\n\n".join(c for c in prefix if c) + "\n\n" + code
                    res = evaluate_step(full, real_step, H5, python=VENV_PY, timeout=big)
                    print(f"  p{r['problem_id']} {st['step_number']}: {len(tos)} timed-out "
                          f"attempt(s); recorded {st['passed']}/{st['total']} -> "
                          f"{big}s {res['passed']}/{res['total']}"
                          + ("  " + "; ".join(res["errors"][:1]) if res["errors"] and res["passed"] < res["total"] else ""),
                          flush=True)
                prefix.append(best_code(st))


if __name__ == "__main__":
    main()
