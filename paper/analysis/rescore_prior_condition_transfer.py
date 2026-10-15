#!/usr/bin/env python3
"""Apply the documented pure-builtin correction uniformly, without API calls."""
import hashlib
import json
from pathlib import Path

import prior_condition_evaluator as evaluator
from run_prior_condition_transfer import canonical, digest

HERE = Path(__file__).resolve().parent
OUT = HERE / "results/prior_condition_transfer_recovery_47_raw"
EXECUTOR = HERE / "prior_condition_executor_corrected.py"
AMENDMENT = HERE.parents[1] / "docs/prior-condition-transfer-scoring-amendment.md"


def main():
    rows = [json.loads(s) for s in (OUT / "runs.jsonl").read_text().splitlines()]
    m = json.loads((OUT / "manifest.json").read_text())
    assert len(rows) in (120, 240, 360, 480), "Wait for a fixed complete block"
    assert {r["cell_id"] for r in rows} == {c["cell_id"] for c in m["cells"][:len(rows)]}
    evaluator.EXECUTOR = EXECUTOR
    # A hand-authored generic program checks the corrected interface. Scientific
    # formulas and reference thresholds themselves are unchanged.
    code = "def analyze(data):\n    return [hash(3), next(iter([4])), len(list(filter(None, [0, 1])))]"
    trial = evaluator.execute(code, {})
    assert trial["executed"] and trial["output"] == [3, 4, 1], trial
    forbidden = evaluator.execute("def analyze(data):\n    return open('forbidden.txt','w')", {})
    assert not forbidden["executed"]
    tasks = {p["id"]: p for p in json.loads((HERE / "prior_condition_transfer_tasks.json").read_text())["pairs"]}
    existing = OUT / "corrected_scores.jsonl"
    scores = [json.loads(s) for s in existing.read_text().splitlines()] if existing.exists() else []
    done = {r["cell_id"]: r for r in scores}
    assert len(done) == len(scores)
    for previous in scores:
        assert previous["executor_sha256"] == digest(EXECUTOR)
    with existing.open("a") as handle:
        for row in rows:
            if row["cell_id"] in done:
                continue
            if row["status"] == "response" and row["budget_valid"] and row["code"]:
                corrected = evaluator.evaluate_code(tasks[row["pair_id"]], row["regime"], row["code"])
            else:
                corrected = row["evaluation"]
            record = {"cell_id": row["cell_id"], "executor_sha256": digest(EXECUTOR),
                      "code_sha256": hashlib.sha256((row["code"] or "").encode()).hexdigest(),
                      "legacy_evaluation_sha256": hashlib.sha256(canonical(row["evaluation"])).hexdigest(),
                      "legacy_correct": row["evaluation"]["task_correct"],
                      "legacy_delivery_valid": row["evaluation"]["delivery_valid"],
                      "corrected_delivery_valid": corrected["delivery_valid"],
                      "corrected_correct": corrected["task_correct"], "evaluation": corrected}
            handle.write(json.dumps(record, allow_nan=False) + "\n")
            handle.flush()
            scores.append(record)
    changed = [{"cell_id": r["cell_id"], "legacy_correct": r["legacy_correct"],
                "corrected_correct": r["corrected_correct"],
                "legacy_delivery_valid": r["legacy_delivery_valid"],
                "corrected_delivery_valid": r["corrected_delivery_valid"]} for r in scores
               if r["legacy_correct"] != r["corrected_correct"] or
                  r["legacy_delivery_valid"] != r["corrected_delivery_valid"]]
    provenance = {"raw_sha256": digest(OUT / "runs.jsonl"), "corrected_scores_sha256": digest(existing),
                  "executor_sha256": digest(EXECUTOR), "amendment_sha256": digest(AMENDMENT),
                  "rescore_script_sha256": digest(Path(__file__)), "scored_cells": len(scores),
                  "changed_cells": changed, "scientific_reference_or_threshold_changed": False,
                  "new_model_calls": 0}
    (OUT / "scoring_correction.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(json.dumps({"scored_cells": len(scores), "changed_cells": changed, "new_model_calls": 0}))


if __name__ == "__main__":
    main()
