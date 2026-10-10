#!/usr/bin/env python3
"""Why do the sub-steps that ``feedback_pos`` (S9) does not fix still fail?

Walks the S9 runs and classifies every sub-step the arm leaves failing, so the next
scheme is chosen from the observed failure mechanism rather than from intuition:

* ``prefix_broken`` - an earlier sub-step of the same problem never passed, so this
  step's hidden checks are being run against a wrong prefix (Part R/T: those failures
  are out of reach of a repair at this step);
* ``stuck`` - the repair round produced byte-identical code in every round;
* ``contradictory`` - the failing check's own diagnostic reads "relative error <1e-6",
  i.e. the evidence handed back says the value matches even though the check failed
  (``_mismatch`` reports the *median* elementwise error, so one bad element in a
  3-element tuple is hidden);
* ``exception`` vs ``assertion`` - whether the hidden test raised or asserted;
* how many hidden checks of the step the incumbent passes.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Post-fix runs: the four held-out problems whose hidden tests import
# ``scicode.compare.cmp`` were re-run with the missing helper provided
# (``heldout_fixed/``), the other eight are carried over unchanged from the
# pre-fix runs because their tests never import it.
RUNS = [
    ("glm-flash", "plan/egab-crossmodel-20261007/heldout_merged_glm-flash/runs_feedback_pos.jsonl"),
    ("deepseek", "plan/egab-crossmodel-20261007/heldout_merged_deepseek/runs_feedback_pos.jsonl"),
    ("Qwen", "plan/egab-crossmodel-20261007/heldout_merged_Qwen/runs_feedback_pos.jsonl"),
]


def classify(rows: list[dict]) -> dict:
    out = {"failing": 0, "prefix_broken": 0, "clean": 0, "stuck": 0, "contradictory": 0,
           "clean_stuck": 0, "clean_contradictory": 0, "one_check_short": 0,
           "assertion_only": 0, "has_exception": 0, "codes": [], "steps_total": 0}
    for r in rows:
        prefix_ok = True
        for st in r["steps"]:
            out["steps_total"] += 1
            attempts = st["attempts"]
            if st["all_passed"]:
                prefix_ok = True
                continue
            out["failing"] += 1
            broken = not prefix_ok
            out["prefix_broken"] += int(broken)
            out["clean"] += int(not broken)

            real = [a for a in attempts if "code" in a]
            stuck = len({a["code"] for a in real}) == 1 if real else False
            hyp = any("relative error <1e-6" in str(o) or "relative error ~1e-3" in str(o)
                      for a in real for it in (a.get("failed") or [])
                      for o in it.get("outputs", []))
            assert_only = all(("AssertionError" in e or "Assertion" in e) for e in
                              (real[-1].get("errors") or ["x"])) if real else False
            has_exc = any("Error" in e and "AssertionError" not in e
                          for a in real for e in (a.get("errors") or []))
            out["stuck"] += int(stuck)
            out["contradictory"] += int(hyp)
            out["assertion_only"] += int(assert_only)
            out["has_exception"] += int(has_exc)
            if not broken:
                out["clean_stuck"] += int(stuck)
                out["clean_contradictory"] += int(hyp)
                out["one_check_short"] += int(st["passed"] == st["total"] - 1)
            if broken or hyp or has_exc:
                out["codes"].append(
                    [r["problem_id"], st["step_number"], st["passed"], st["total"],
                     "prefix" if broken else "clean", "stuck" if stuck else "-",
                     "contradictory" if hyp else "-", "exc" if has_exc else "-"])
            prefix_ok = False
    return out


def main() -> None:
    tot = {"failing": 0, "prefix_broken": 0, "clean": 0, "stuck": 0, "clean_stuck": 0,
           "contradictory": 0, "clean_contradictory": 0, "one_check_short": 0,
           "assertion_only": 0, "has_exception": 0, "steps_total": 0}
    for model, rel in RUNS:
        rows = [json.loads(line) for line in (ROOT / rel).open()]
        c = classify(rows)
        print(f"=== {model}: {c['failing']} failing sub-steps of {c['steps_total']}")
        print(f"    prefix already broken : {c['prefix_broken']:3d}")
        print(f"    clean prefix          : {c['clean']:3d}")
        print(f"      stuck (same code every round)     : {c['clean_stuck']:3d}")
        print(f"      contradictory diagnostic          : {c['clean_contradictory']:3d}")
        print(f"      incumbent 1 check short           : {c['one_check_short']:3d}")
        print(f"    assertion-only failure: {c['assertion_only']:3d}   any exception: {c['has_exception']:3d}")
        for k in tot:
            if k in c:
                tot[k] += c[k]
    print("\n=== pooled (3 models, held-out)")
    for k, v in tot.items():
        print(f"  {k:22s} {v}")


if __name__ == "__main__":
    main()
