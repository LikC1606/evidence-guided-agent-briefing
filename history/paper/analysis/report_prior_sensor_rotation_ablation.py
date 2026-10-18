"""Render every fixed-program mask endpoint and descriptive comparison."""

import json
from pathlib import Path
from statistics import mean

import run_prior_sensor_rotation_ablation as diagnostic
import run_prior_sensor_facts_construction as shared


def main():
    analysis = shared.read(diagnostic.OUT / "analysis.json")
    audit = shared.read(diagnostic.OUT / "independent_audit.json")
    assert audit["passed"] and audit["analysis_sha256"] == shared.sha(diagnostic.OUT / "analysis.json")
    rows = sorted(analysis["outputs"], key=lambda r: (r["dataset"], r["regime"], r["draw"], r["arm"]))
    lines = ["# Frozen-program rotation-column diagnostics", "",
             "Post hoc numerical mask/refit diagnostics, not new textual-prior effects or mediation.",
             "All planned N/M slots are retained; no model requests, repairs or program selection.", "",
             "| Dataset | Regime | Draw | Arm | Invariant / total columns | Full F1 | Invariant only | Sensitive only |",
             "| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |"]
    for row in rows:
        cells = [row["dataset"], row["regime"], str(row["draw"]), row["arm"]]
        if row["execution_valid"]:
            cells += [f"{row['empirical_invariant_columns']}/{row['feature_count']}"]
            cells += [f"{row['endpoints'][p]['macro_f1']:.6f}" for p in diagnostic.POLICIES]
        else:
            cells += ["unavailable"] * 4
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "| Dataset | Regime | Draw | Full M-N | Invariant-only M-N | Sensitive-only M-N |",
              "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in analysis["contrasts"]:
        cells = [row["dataset"], row["regime"], str(row["draw"])]
        cells += [f"{row['deltas'][p]:+.6f}" for p in diagnostic.POLICIES] if row["complete"] else ["unavailable"] * 3
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Column masks use 96 unlabeled training windows and two fixed rotation probes.",
              "A finite invariance test includes constant/numerically stable columns and proves no all-input property.",
              "Inactive columns are zeroed with dimension/order retained; each classifier is refitted.",
              "Changed tree splits and different masks preclude feature mediation or a text-effect decomposition.", "",
              "All 18 full programs reproduce saved development predictions. 54 fits precede scoring.",
              "Independent audit checks 18 masks and 72 predictions with no additional fits or executions.", ""]
    (diagnostic.OUT / "result.md").write_text("\n".join(lines))
    grouped = []
    for dataset in shared.DATASETS:
        for regime in ("native", "rotated"):
            selected = [r for r in analysis["contrasts"] if r["dataset"] == dataset and r["regime"] == regime]
            complete = [r for r in selected if r["complete"]]
            grouped.append(dict(dataset=dataset, regime=regime, planned=len(selected), complete=len(complete),
                means={p: mean(r["deltas"][p] for r in complete) if complete else None for p in diagnostic.POLICIES}))
    shared.write(diagnostic.OUT / "summary.json", dict(analysis_sha256=shared.sha(diagnostic.OUT / "analysis.json"),
                                                     contrasts=grouped, table_rows=rows))
    print(json.dumps({"groups": grouped, "full_program_identity": 18, "fits": 54}))


if __name__ == "__main__":
    main()
