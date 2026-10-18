#!/usr/bin/env python3
"""Combine saved evaluator diagnostics; no execution, rescoring or model calls."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper/analysis/results/evaluation_binding_synthesis-20261010"
BIRD = ROOT / "artifacts/bird-component-ablation-20261009"
SKILLS = ROOT / "artifacts/semantic-verifier-audit-20261010"
RECOVERY = ROOT / "artifacts/financial-process-audit-20261010/full-input-recovery.json"
ARMS = ("N", "C", "S", "F")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    paths = [BIRD / "manifest.json", BIRD / "tasks.json", BIRD / "results.json",
             BIRD / "robustness-analysis.json", SKILLS / "effective-summary.json",
             SKILLS / "semantic-evidence.json", SKILLS / "semantic-correction/evidence.json",
             RECOVERY, Path(__file__).resolve()]
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    manifest, tasks, results, probes, native, bgp_evidence, income_evidence, recovery = (
        read(p) for p in paths[:-1])
    require(probes["source_results_sha256"] == digest(BIRD / "results.json"),
            "Saved SQL diagnostic is not bound to the original result file")
    expected = {c["cell_id"]: c for c in manifest["cells"]}
    index = {r["cell_id"]: r for r in results}
    require(len(index) == len(results) == manifest["planned_calls"] == len(expected) == 24,
            "Duplicate or missing original BIRD cells")
    require(set(index) == set(expected), "BIRD manifest/result coverage mismatch")
    for key, row in index.items():
        require(all(row[k] == expected[key][k] for k in ("question_id", "group", "arm")),
                f"Cell metadata mismatch: {key}")
        require(type(row["correct"]) is bool, f"Missing Boolean primary score: {key}")
    groups = {}
    for group in ("unrun", "selected_diagnostic"):
        qids = sorted({r["question_id"] for r in results if r["group"] == group})
        require(all(f"Q{qid}-{arm}" in index for qid in qids for arm in ARMS),
                f"Incomplete question/arm matrix: {group}")
        groups[group] = qids
    require(len(groups["unrun"]) == 4 and len(groups["selected_diagnostic"]) == 2,
            "Unexpected study strata")

    task_index = {t["question_id"]: t for t in tasks}
    supplemented = {key: r["correct"] for key, r in index.items()}
    probe_rows, cases = [], []
    for case in probes["cases"]:
        qid = case["question_id"]
        conditions = case["conditions"]
        require(len(conditions) == 4 and {c["arm"] for c in conditions} == set(ARMS),
                f"Incomplete diagnostic arm matrix: Q{qid}")
        require(case["original_reference"] == [[task_index[qid]["expected"]]],
                f"Original reference mismatch: Q{qid}")
        rejected_primary_passes = []
        for c in conditions:
            key = f"Q{qid}-{c['arm']}"
            original = index[key]
            require(c["original_primary_correct"] == original["correct"],
                    f"Primary score mismatch: {key}")
            expected_result = [[original["execution"]["value"]]] if "value" in original["execution"] else original["execution"].get("rows")
            require(c["original_result"] == expected_result,
                    f"Saved original query result mismatch: {key}")
            require(type(c["matches_perturbed_reference"]) is bool and
                    c["matches_perturbed_reference"] == (c["perturbed_result"] == case["perturbed_reference"]),
                    f"Diagnostic comparison mismatch: {key}")
            supplemented[key] = supplemented[key] and c["matches_perturbed_reference"]
            if original["correct"] and not c["matches_perturbed_reference"]:
                rejected_primary_passes.append(key)
            probe_rows.append({"cell_id": key, "question_id": qid, "arm": c["arm"],
                               "original_pass": original["correct"],
                               "diagnostic_pass": c["matches_perturbed_reference"],
                               "supplemented_pass": supplemented[key]})
        cases.append({"case_id": f"BIRD-Q{qid}", "evidence_kind": "saved_model_queries",
                      "binding": "requested_population_filter" if qid == 92 else "unrequested_repayment_state_filter",
                      "obligation_source": task_index[qid]["source_sql"],
                      "intervention": case["intervention"],
                      "original_reference": case["original_reference"],
                      "variant_reference": case["perturbed_reference"],
                      "native_passes_failing_diagnostic": rejected_primary_passes,
                      "scope": "Reference-defined behavior on one selected data variant; not all-input SQL equivalence"})

    strata = {}
    for group, qids in groups.items():
        arm_counts = {}
        for arm in ARMS:
            keys = [f"Q{qid}-{arm}" for qid in qids]
            arm_counts[arm] = {
                "denominator": len(keys),
                "original_passes": sum(index[key]["correct"] for key in keys),
                "supplemented_passes": sum(supplemented[key] for key in keys),
                "diagnosed_cells": sum(row["cell_id"] in keys for row in probe_rows),
                "original_only_cells": [key for key in keys if key not in {r["cell_id"] for r in probe_rows}],
            }
        contrasts = {}
        for arm in ("C", "S", "F"):
            contrasts[f"{arm}-N"] = {
                "original_difference": (arm_counts[arm]["original_passes"] - arm_counts["N"]["original_passes"]) / len(qids),
                "supplemented_difference": (arm_counts[arm]["supplemented_passes"] - arm_counts["N"]["supplemented_passes"]) / len(qids),
                "interpretation": "Post-hoc diagnostic sensitivity; not a treatment effect or prospective semantic accuracy",
            }
        strata[group] = {"question_ids": qids, "arms": arm_counts, "contrasts": contrasts}

    native_index = {task["task"]: task for task in native["task_results"]}
    required = ("sales-pivot-analysis", "azure-bgp-oscillation-route-leak")
    require(set(native["confirmed_semantic_false_accept_tasks"]) == set(required),
            "Confirmed SkillsBench findings changed")
    income = income_evidence["checks"][required[0]]
    bgp = bgp_evidence["checks"][required[1]]
    for name in required:
        entries = {c["variant"]: c for c in native_index[name]["cases"]}
        require(all(entries[v]["native"]["native_accepts"] for v in ("baseline", "incorrect", "equivalent")),
                f"Missing accepted probe/control: {name}")
        support = ({"known_wrong_input_values": income["incorrect_known_numeric_EARNERS"],
                    "known_baseline_matches": income["baseline_numeric_EARNERS_matching_input"],
                    "internally_consistent_numeric_rows": income["numeric_rows_preserving_Total_relationship"],
                    "excluded_unpublished_values": income["non_numeric_or_unpublished_income_rows_excluded"],
                    "obligation": income["public_obligation"]} if name == required[0] else
                   {"input_event": bgp["input_event"], "correct_identity": bgp["correct_leak"],
                    "wrong_identity": bgp["accepted_incorrect_leak"]})
        cases.append({"case_id": name, "evidence_kind": "constructed_output_mutation",
                      "binding": "source_value_correspondence" if name == required[0] else "event_entity_identity",
                      "native_baseline_counts": entries["baseline"]["native"]["counts"],
                      "native_incorrect_counts": entries["incorrect"]["native"]["counts"],
                      "native_equivalent_accepted": entries["equivalent"]["native"]["native_accepts"],
                      "independent_evidence": support,
                      "scope": "One tested output obligation; not a natural-agent error or benchmark prevalence estimate"})
    missing_solutions = next(c for c in native_index[required[1]]["cases"] if c["variant"] == "missing_solutions")
    require(not missing_solutions["native"]["native_accepts"], "Negative field-presence control no longer rejects")
    require(recovery["previous_underidentification_claim_retracted"] and
            recovery["recovered_record_already_in_original_input"] and recovery["answer"] == 23,
            "Missing correction for the retracted financial underdetermination claim")

    body = {
        "analysis_type": "saved_evidence_binding_synthesis",
        "new_model_calls": 0, "new_native_verifier_runs": 0, "new_sql_executions": 0,
        "source_hashes": hashes,
        "bird": {"original_cells": len(results), "probed_questions": [c["question_id"] for c in probes["cases"]],
                 "diagnostic_cells": probe_rows, "strata": strata,
                 "native_passes_failing_diagnostic": [r["cell_id"] for r in probe_rows if r["original_pass"] and not r["diagnostic_pass"]],
                 "original_scores_unchanged": True,
                 "supplement_rule": "original pass AND every saved variant check applied to this cell; unprobed cells keep original score and remain semantically unaudited"},
        "evidence_matrix": cases,
        "excluded_claims": [{"task": "financial-modeling-qa", "claim": "original input underdetermined",
                             "status": "retracted", "complete_records": recovery["complete_records"],
                             "independently_recovered_answer": recovery["answer"],
                             "scope": "Correct numeric answer with an erroneous process is not an incorrect final answer accepted by the verifier"}],
        "negative_control": {"task": required[1], "probe": "missing_solutions", "native_accepts": False},
        "no_pooled_false_accept_rate": True,
        "interpretation": "Task-required input/result bindings can be missed by native endpoint checks; a selected retrospective diagnostic changes the apparent prior contrast, without establishing prior efficacy or evaluator novelty",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n")
    with (OUT / "bird_cells.csv").open("w", newline="") as stream:
        fields = ("cell_id", "question_id", "group", "arm", "original_pass", "variant_probed", "supplemented_pass")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        probed = {r["cell_id"] for r in probe_rows}
        for row in results:
            writer.writerow({"cell_id": row["cell_id"], "question_id": row["question_id"],
                             "group": row["group"], "arm": row["arm"], "original_pass": row["correct"],
                             "variant_probed": row["cell_id"] in probed,
                             "supplemented_pass": supplemented[row["cell_id"]]})
    print(json.dumps({"status": "passed", "original_cells": len(results),
                      "diagnostic_cells": len(probe_rows), "evidence_cases": len(cases),
                      "new_model_calls": 0, "unrun_stratum": strata["unrun"],
                      "output": str(OUT.relative_to(ROOT))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
