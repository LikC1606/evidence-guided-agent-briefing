#!/usr/bin/env python3
"""Descriptive, paired analysis of a completed frozen execution block."""
from collections import Counter
import json
from pathlib import Path
import statistics

from run_prior_condition_transfer import ARMS, MODELS, canonical, digest

HERE = Path(__file__).resolve().parent
OUT = HERE / "results/prior_condition_transfer_recovery_47_raw"


def main():
    manifest = json.loads((OUT / "manifest.json").read_text())
    rows = [json.loads(s) for s in (OUT / "runs.jsonl").read_text().splitlines()]
    correction = json.loads((OUT / "scoring_correction.json").read_text())
    assert correction["raw_sha256"] == digest(OUT / "runs.jsonl")
    assert correction["corrected_scores_sha256"] == digest(OUT / "corrected_scores.jsonl")
    scores = {r["cell_id"]: r for r in [json.loads(s) for s in (OUT / "corrected_scores.jsonl").read_text().splitlines()]}
    assert set(scores) == {r["cell_id"] for r in rows}
    legacy_counts = {m: {"correct": sum(r["model"] == m and r["evaluation"]["task_correct"] for r in rows),
                         "valid": sum(r["model"] == m and r["evaluation"]["delivery_valid"] for r in rows)} for m in MODELS}
    for row in rows:
        row["legacy_evaluation"] = row["evaluation"]
        row["evaluation"] = scores[row["cell_id"]]["evaluation"]
    lookup = {r["cell_id"]: r for r in rows}
    n = len(rows)
    assert n in (120, 240, 360, 480), "Analyze only complete, pre-fixed blocks"
    assert len(lookup) == n and set(lookup) == {c["cell_id"] for c in manifest["cells"][:n]}
    arm_rows, contrasts = [], []
    for model in MODELS:
        for regime in {r["regime"] for r in rows}:
            for state in ("initial_wrong", "initial_correct"):
                for arm in ARMS:
                    group = [r for r in rows if (r["model"], r["regime"], r["candidate_state"], r["arm"]) ==
                             (model, regime, state, arm)]
                    if not group:
                        continue
                    calls = [c for r in group for c in r["reply"]["calls"]]
                    good = sum(r["evaluation"]["task_correct"] for r in group)
                    valid = sum(r["evaluation"]["delivery_valid"] for r in group)
                    wrong = sum(r["evaluation"]["delivery_valid"] and not r["evaluation"]["task_correct"] for r in group)
                    assert good == valid - wrong
                    arm_rows.append({"model": model, "regime": regime, "candidate_state": state, "arm": arm,
                                     "planned_in_completed_block": len(group), "responses": sum(r["status"] == "response" for r in group),
                                     "correct": good, "valid": valid, "valid_but_wrong": wrong,
                                     "length_terminated": sum(not r["budget_valid"] for r in group),
                                     "transport_unknown": sum(r["status"] != "response" for r in group),
                                     "checks_executed": sum(r["evaluation"]["check_executed"] for r in group),
                                     "observed_prompt_tokens": sum(c.get("prompt_tokens", 0) for c in calls),
                                     "observed_completion_tokens": sum(c.get("completion_tokens", 0) for c in calls),
                                     "unknown_usage_attempts": sum(not c.get("usage_available", False) for c in calls)})
                for left, right in (("L1", "L0"), ("H1", "H0"), ("L1", "N"), ("H1", "N")):
                    deltas = []
                    for r in rows:
                        if (r["model"], r["regime"], r["candidate_state"], r["arm"]) != (model, regime, state, left):
                            continue
                        key = ":".join(str(right if k == "arm" else r[k]) for k in
                            ("model", "arm", "pair_id", "regime", "candidate_state", "repeat"))
                        other = lookup[key]
                        a, b = r["evaluation"], other["evaluation"]
                        deltas.append({"pair_id": r["pair_id"], "draw": r["repeat"],
                                       "correctness_delta": int(a["task_correct"]) - int(b["task_correct"]),
                                       "delivery_delta": int(a["delivery_valid"]) - int(b["delivery_valid"]),
                                       "valid_wrong_delta": int(a["delivery_valid"] and not a["task_correct"]) - int(b["delivery_valid"] and not b["task_correct"]),
                                       "both_response": r["status"] == other["status"] == "response"})
                    grouped = {p: [d for d in deltas if d["pair_id"] == p] for p in {d["pair_id"] for d in deltas}}
                    contrasts.append({"model": model, "regime": regime, "candidate_state": state,
                                      "contrast": left + "-" + right, "independent_pairs": len(grouped),
                                      "matched_draws": len(deltas), "both_response_draws": sum(d["both_response"] for d in deltas),
                                      "correctness_gain_count": sum(d["correctness_delta"] for d in deltas),
                                      "delivery_gain_count": sum(d["delivery_delta"] for d in deltas),
                                      "valid_wrong_change_count": sum(d["valid_wrong_delta"] for d in deltas),
                                      "family_correctness_deltas": {p: statistics.mean(d["correctness_delta"] for d in ds) for p, ds in grouped.items()}})
    by_model, family_rows, combined_arms = {}, [], []
    for model in MODELS:
        group = [r for r in rows if r["model"] == model]
        calls = [c for r in group for c in r["reply"]["calls"]]
        by_model[model] = {"attempted": len(group), "responses": sum(r["status"] == "response" for r in group),
                           "correct": sum(r["evaluation"]["task_correct"] for r in group),
                           "valid": sum(r["evaluation"]["delivery_valid"] for r in group),
                           "valid_but_wrong": sum(r["evaluation"]["delivery_valid"] and not r["evaluation"]["task_correct"] for r in group),
                           "length_terminated": sum(not r["budget_valid"] for r in group),
                           "failure_codes": dict(Counter(str(c.get("http_status")) for c in calls if c["status"] != "response")),
                           "returned_models": dict(Counter(c.get("response_model") for c in calls if c["status"] == "response"))}
        for pair_id in sorted({r["pair_id"] for r in group}):
            family = [r for r in group if r["pair_id"] == pair_id]
            family_rows.append({"model": model, "pair_id": pair_id, "attempted": len(family),
                                "responses": sum(r["status"] == "response" for r in family),
                                "correct": sum(r["evaluation"]["task_correct"] for r in family),
                                "length_terminated": sum(not r["budget_valid"] for r in family),
                                "length_with_empty_visible_text": sum(
                                    r["status"] == "response" and not r["budget_valid"] and
                                    not r["reply"]["text"].strip() for r in family),
                                "nonlength_invalid_schema": sum(
                                    r["status"] == "response" and r["budget_valid"] and
                                    bool(r["evaluation"]["fixtures"]) and
                                    all(f["executed"] for f in r["evaluation"]["fixtures"]) and
                                    not r["evaluation"]["delivery_valid"] for r in family)})
        for arm in ARMS:
            selected = [r for r in group if r["arm"] == arm]
            combined_arms.append({"model": model, "arm": arm, "attempted": len(selected),
                                  "responses": sum(r["status"] == "response" for r in selected),
                                  "correct": sum(r["evaluation"]["task_correct"] for r in selected),
                                  "length_terminated": sum(not r["budget_valid"] for r in selected)})
    report = {"completed_block_cells": n, "planned_cells": 480, "manifest_sha256": digest(OUT / "manifest.json"),
              "raw_sha256": digest(OUT / "runs.jsonl"), "analysis_script_sha256": digest(Path(__file__)),
              "model_summary": by_model, "arm_summary": arm_rows, "contrasts": contrasts,
              "problem_summary": family_rows, "combined_candidate_arm_summary": combined_arms,
              "legacy_counts": legacy_counts, "scoring_correction": correction,
              "original_wrong_endpoint_http_failures": 120,
              "structural_limitation": "A correct fallback is available, supplied in the candidate, and cheap in every arm. This cohort can detect prior-induced damage or delivery differences, but cannot demonstrate a need for the transferred source method."}
    (OUT / "paired_analysis.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = ["# Paired condition-transfer development analysis", "", f"Completed {n}/480 corrected-endpoint cells. Six authored problem pairs; draws are not new independent problems.", "",
             "Scores below use the documented execution-environment correction: ordinary pure Python builtins omitted by the original executor were restored uniformly for every arm. Scientific references, tolerances and task rules are unchanged; no API response was regenerated. This is a disclosed post-freeze evaluator correction. Legacy counts and every changed score remain in paired_analysis.json/scoring_correction.json.", "",
             "| Model | Attempted | Responses | Correct | Executable valid | Valid but wrong | Length terminated |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for model, r in by_model.items():
        lines.append(f"| {model} | {r['attempted']} | {r['responses']} | {r['correct']} | {r['valid']} | {r['valid_but_wrong']} | {r['length_terminated']} |")
    lines += ["", "Arm definitions: N has no source; L0/L1 provide concrete source code without/with the condition module; H0/H1 provide abstract source procedures without/with that same module.", "",
              "The following totals combine the two initial-candidate states and observed regimes/draws for description only. The contrasts below retain those distinctions.", "",
              "| Model | Arm | Correct / responses | Length terminated |",
              "|---|---|---:|---:|"]
    for r in combined_arms:
        if r["responses"]:
            lines.append(f"| {r['model']} | {r['arm']} | {r['correct']}/{r['responses']} | {r['length_terminated']} |")
    lines += ["", "| Model | Problem | Correct / responses | Length | Length with no visible answer | Executed but invalid output schema |",
              "|---|---|---:|---:|---:|---:|"]
    for r in family_rows:
        if r["responses"]:
            lines.append(f"| {r['model']} | {r['pair_id']} | {r['correct']}/{r['responses']} | {r['length_terminated']} | {r['length_with_empty_visible_text']} | {r['nonlength_invalid_schema']} |")
    lines += ["", "Length with no visible answer records an empty returned text field, not a scored method decision. The raw API reasoning field and token usage remain available. An executed output with the wrong schema is a contract failure and is not counted as a valid-but-wrong scientific result."]
    lines += ["", "Service failures remain in the operational denominator and are separately identified. A model with no usable responses has no scientific condition-effect evidence. Old 120 HTTP 401 failures are preserved separately as wrong-endpoint overhead.", "",
              "| Model | Regime | Candidate | Arm | Correct / planned block | Valid but wrong | Length | Transport |",
              "|---|---|---|---|---:|---:|---:|---:|"]
    for r in arm_rows:
        lines.append(f"| {r['model']} | {r['regime']} | {r['candidate_state']} | {r['arm']} | {r['correct']}/{r['planned_in_completed_block']} | {r['valid_but_wrong']} | {r['length_terminated']} | {r['transport_unknown']} |")
    lines += ["", "| Model | Regime | Candidate | Contrast | Correctness count difference | Delivery difference | Valid-wrong difference | Both-response pairs |",
              "|---|---|---|---|---:|---:|---:|---:|"]
    for c in contrasts:
        if by_model[c["model"]]["responses"]:
            lines.append(f"| {c['model']} | {c['regime']} | {c['candidate_state']} | {c['contrast']} | {c['correctness_gain_count']:+d} | {c['delivery_gain_count']:+d} | {c['valid_wrong_change_count']:+d} | {c['both_response_draws']}/{c['matched_draws']} |")
    lines += ["", "Correctness = valid delivery minus valid-but-wrong programs. Equality of the first two contrast columns describes observed failure locations; it does not prove a reasoning mechanism or hypothetical correctness of missing programs.", ""]
    for model, r in by_model.items():
        if not r["responses"]:
            lines.append(f"{model}: no response evidence; upstream failures cannot validate or reject the applicability hypothesis.")
        elif r["valid"] and not r["valid_but_wrong"]:
            lines.append(f"{model}: every executable valid program passed all three inputs. Observed failures occur at delivery/budget/service endpoints; this does not establish a scientific method-selection gain among executable outputs.")
    lines += ["", "The fallback is already correct, available and cheap in every target and initial candidate. This is a repair/preservation diagnostic with simple injected faults, not evidence that source experience is necessary for useful transfer. A stronger experiment must establish genuine source-method value independently of model outcomes, without hiding the task definition or removing legal alternatives.", "",
              "No held-out generalization, full EGAB gain, interval coverage, or improved actual deployment risk is established by this cohort. The fixed follow-on blocks remain pending if not yet run; the present analysis is descriptive, with no population significance claim."]
    (OUT / "paired_analysis.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"completed": n, "models": by_model}, ensure_ascii=False))


if __name__ == "__main__":
    main()
