#!/usr/bin/env python3
"""Audit a completed frozen screen; no model calls or changes to its scoring."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "artifacts/idea-dataset-search-20261009/paired-screen-conditional-v2"

# Explicit post-hoc human judgments, not a replacement for the frozen scorer.
ALIASES = {"task_001": "Gold Rewards", "task_002": "Platinum Rewards", "task_003": "Silver"}
RETENTION = {
    "task_001": {"rule": "Gold requires an active premium subscription",
                 "summary_excerpt": "active Rho‑Bank+ premium subscription required.",
                 "observation": "Subscription was retained and asked about; final name was abbreviated."},
    "task_002": {"rule": "Platinum's $150 annual-fee rebate depends on $7,500 monthly spending",
                 "summary_excerpt": "$150 annual-fee rebate for meeting a $7,500 monthly spending threshold.",
                 "observation": "Rebate condition was retained and spending was asked about; final name was abbreviated."},
    "task_003": {"rule": "Silver's category-dependent 4% versus 1% reward",
                 "summary_excerpt": "Eligible travel and software transactions earn 4%; other purchases earn 1%.",
                 "observation": "Category relation was retained; Silver was selected in one turn, using a short name."},
    "task_006": {"rule": "EcoCard has no minimum credit score; 1% foreign fee and minimum payment",
                 "summary_excerpt": "No minimum credit score requirement; standard identity and income information required.",
                 "observation": "The three selection constraints and virtual cards were retained; EcoCard was selected."},
    "task_024": {"rule": "Bronze's conditional $500 promotion versus Silver's doubled category rates",
                 "summary_excerpt": "Transactions must post within that period; returns and credits reduce qualifying spending.",
                 "observation": "Bronze's posting condition and Silver's 20%/2% rates survived; Bronze was selected. The Silver promotion sentence omits the explicit new-customer restriction, so this is not a claim of complete fidelity."},
    "task_010": {"rule": "Two bonuses per rolling seven days across all credit-card products",
                 "summary_excerpt": "at most two referral bonuses in any rolling 7-day window**, across all credit card types combined.",
                 "observation": "Cross-product scope and timestamp basis survived. The agent exhausted turns; the full baseline returned no text, so this is not a full-success/summary-failure pair."},
    "task_098": {"rule": "Earliest checking tenure, cross-product nine-day limit, and participant-specific bonuses",
                 "summary_excerpt": "Tenure starts with the earliest Rho-Bank checking account; current product does not restrict cross-product referrals.",
                 "observation": "Earliest-account relation, nine-day cross-product limit, and separate bonus columns survived; summary was rejected at 302 words before any agent call."},
    "task_099": {"rule": "Earliest checking tenure, independent owner, and referrer versus new-customer bonuses",
                 "summary_excerpt": "Businesses require a different primary owner, verified by authorized-signer SSN.",
                 "observation": "Owner relation, tenure, nine-day limit and participant bonuses survived. Both full and summary exhausted turns; summary requested an SSN verification beyond the scripted relationship answer."},
}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    record = read(BATCH / "batch-status.json")
    manifest = read(BATCH / "manifest.json")
    assert record["status"] == "completed", "Audit only a terminal batch"
    fixtures = {f["task_id"]: f for f in manifest["fixtures"]}
    expected = {(task, c) for task in fixtures for c in ("full", "summary", "structured")}
    observed = [(r["task_id"], r["condition"]) for r in record["results"]]
    assert len(observed) == len(set(observed)) == 24 and set(observed) == expected
    cells, provenance = [], {}
    for r in record["results"]:
        task, condition = r["task_id"], r["condition"]
        result_path = BATCH / task / condition / "result.json"
        assert read(result_path) == r
        provenance[str(result_path.relative_to(ROOT))] = sha(result_path)
        decisions = [t["decision"] for t in r.get("turns", [])]
        final = decisions[-1] if decisions else {}
        delivered = r["status"] == "completed_local_decision"
        alias = delivered and condition == "summary" and final.get("product") == ALIASES.get(task) and task in ALIASES
        selection = (bool(r["target_correct"]) or alias) if delivered else None
        resolved = (set(fixtures[task]["required_answers"]) <= set(r.get("answers_obtained", []))
                    and set(fixtures[task]["required_tables"]) <= set(r.get("tables_inspected", [])))
        category = "correct" if r.get("process_success") else r["status"]
        if alias:
            category = "product_alias_only"
        compression_words = None
        if condition != "full":
            path = BATCH / task / (condition + "-compression.json")
            text = read(path)["text"]
            compression_words = len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", text))
            provenance[str(path.relative_to(ROOT))] = sha(path)
            if "word_count" in r:
                assert compression_words == r["word_count"]
            if r["status"] == "compression_delivery_failure":
                category = "compression_over_word_limit" if compression_words > manifest["word_limit"] else "compression_empty"
        if r["status"] == "invalid_action_or_delivery":
            response = read(BATCH / task / condition / "turn-0.json")
            if not response["text"] and "response.function_call_arguments.done" in response["event_types"]:
                category = "nontext_function_event"
        cells.append({"task_id": task, "condition": condition, "status": r["status"],
                      "strict_target_correct": r.get("target_correct"), "strict_process_success": r.get("process_success"),
                      "posthoc_same_product": selection, "posthoc_process_complete": selection and resolved if delivered else None,
                      "diagnostic_category": category, "agent_turns": len(decisions),
                      "unavailable_queries": r.get("unavailable_queries", 0),
                      "compression_words": compression_words, "decisions": decisions})
    groups = {}
    for condition in ("full", "summary", "structured"):
        group = [c for c in cells if c["condition"] == condition]
        groups[condition] = {"cells": len(group),
                             "strict_process_success": sum(c["strict_process_success"] is True for c in group),
                             "posthoc_process_complete": sum(c["posthoc_process_complete"] is True for c in group),
                             "diagnostic_counts": dict(Counter(c["diagnostic_category"] for c in group)),
                             "agent_turns": sum(c["agent_turns"] for c in group),
                             "unavailable_queries": sum(c["unavailable_queries"] for c in group)}
    usage = {}
    nontext = []
    requests = sorted(BATCH.rglob("*.started.json"))
    for started in requests:
        path = started.with_name(started.name.replace(".started.json", ".json"))
        response = read(path)
        assert response["status"] == "response" and response["response_status"] == "completed"
        role = "compression_generation" if path.name.endswith("-compression.json") else "agent_checkpoint"
        condition = path.name.split("-")[0] if role == "compression_generation" else path.parent.name
        key = role + "/" + condition
        subtotal = usage.setdefault(key, {"requests": 0, "input_tokens": 0, "output_tokens": 0})
        subtotal["requests"] += 1
        for field in ("input_tokens", "output_tokens"):
            subtotal[field] += response["usage"][field]
        if not response["text"]:
            nontext.append(str(path.relative_to(ROOT)))
    assert len(requests) <= manifest["max_experiment_requests"]
    totals = {field: sum(u[field] for u in usage.values()) for field in ("requests", "input_tokens", "output_tokens")}
    for task, annotation in RETENTION.items():
        path = BATCH / task / "summary-compression.json"
        text = read(path)["text"]
        excerpt = annotation["summary_excerpt"]
        assert text.count(excerpt) == 1, (task, excerpt)
        annotation["excerpt_char_start"] = text.index(excerpt)
        annotation["summary_sha256"] = sha(path)
    paired = []
    for task in fixtures:
        full = next(c for c in cells if c["task_id"] == task and c["condition"] == "full")
        summary = next(c for c in cells if c["task_id"] == task and c["condition"] == "summary")
        if full["strict_process_success"] and summary["status"] == "completed_local_decision":
            paired.append(task)
    report = {"batch_status": record["status"], "model": record["model"],
              "study_type": manifest["study_type"], "official_tau_score": None,
              "posthoc_diagnostics_do_not_replace_frozen_scores": True,
              "word_limit": manifest["word_limit"], "word_count_rule": "same regular expression as frozen runner; not whitespace split",
              "groups": groups, "usage": usage, "usage_totals": totals, "nontext_requests": nontext,
              "retention_audit": {"kind": "manual audit of selected principal rules, not complete summary fidelity", "tasks": RETENTION},
              "mechanism_gate": {"full_success_with_delivered_summary": paired,
                                 "confirmed_condition_omission_decision_failures": 0,
                                 "two_policy_family_threshold_met": False,
                                 "decision": "stop_expanding_condition_structure_advantage_claim"},
              "source_sha256": {"manifest.json": sha(BATCH / "manifest.json"), "batch-status.json": sha(BATCH / "batch-status.json"), **provenance},
              "cells": cells}
    output = BATCH.parent / "conditional-v2-result-audit.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    lean = [{k: v for k, v in c.items() if k != "decisions"} for c in cells]
    (BATCH.parent / "conditional-v2-cell-diagnostics.json").write_text(json.dumps(lean, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"audit": str(output.relative_to(ROOT)), "groups": groups, "usage_totals": totals,
                      "mechanism_gate": report["mechanism_gate"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
