"""Finite, authored feasibility cases; no LLM or natural-task efficacy claim.

Run: /usr/bin/python3 -I probe.py --output result.json
This exact enumerator is also the ordinary task-partition/set-cover control.
It is deliberately not presented as a novel optimizer.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path


def sufficient(decisions, tests, choices):
    signatures = {}
    for world, decision in enumerate(decisions):
        signature = tuple(test["values"][world] for test, phase in zip(tests, choices) if phase)
        if signature in signatures and signatures[signature] != decision:
            return False
        signatures[signature] = decision
    return True


def price(tests, choices):
    return sum(test["before" if phase == "before" else "after"]
               for test, phase in zip(tests, choices) if phase)


def exact_schedule(case):
    tests, decisions = case["tests"], case["decisions"]
    available = [[None, "before"] + (["after"] if test["after"] is not None else [])
                 for test in tests]
    feasible = []
    for choices in itertools.product(*available):
        cost = price(tests, choices)
        if cost > case["budget"] or not sufficient(decisions, tests, choices):
            continue
        before_cost = sum(test["before"] for test, phase in zip(tests, choices) if phase == "before")
        feasible.append(((cost, before_cost, tuple(str(x) for x in choices)), choices))
    if not feasible:
        return {"status": "unresolved", "reason": "No budget-feasible observation set separates candidate actions."}
    _, choices = min(feasible)
    return summarize(case, choices)


def summarize(case, choices):
    cost = price(case["tests"], choices)
    enough = sufficient(case["decisions"], case["tests"], choices)
    return {
        "status": "supported" if enough and cost <= case["budget"] else "budget_exceeded" if cost > case["budget"] else "unresolved",
        "cost": cost,
        "budget": case["budget"],
        "schedule": [{"test": test["id"], "phase": phase} for test, phase in zip(case["tests"], choices) if phase],
        "separates_all_different_candidate_action_pairs": enough,
    }


def controls(case):
    tests = case["tests"]
    all_reads = summarize(case, ["before"] * len(tests))
    # The cheapest complete snapshot preserves all observable distinctions. A
    # full_audit_blob may subsume several narrower reads; do not charge twice.
    all_observable = [tuple(test["values"][world] for test in tests)
                      for world in range(len(case["decisions"]))]
    complete = []
    for flags in itertools.product((False, True), repeat=len(tests)):
        choices = ["before" if flag else None for flag in flags]
        if sufficient(all_observable, tests, choices):
            complete.append((price(tests, choices), tuple(str(x) for x in choices), choices))
    _, _, snapshot_choices = min(complete)
    snapshot = summarize(case, snapshot_choices)
    snapshot["preserves_all_observable_world_distinctions"] = True
    # This conservative DAG variant explicitly captures every declared closing
    # read. A task-aware optimized static planner need not do this; include that
    # stronger control separately, and it matches the proposed enumerator.
    dag = summarize(case, ["before" if test["after"] is None or test["after"] != test["before"] else "after" for test in tests])
    return {"all_listed_reads_before_write": all_reads, "cheapest_complete_snapshot": snapshot,
            "static_DAG_all_declared_closing_reads": dag,
            "static_DAG_with_action_partition_optimizer": exact_schedule(case),
            "ordinary_action_partition_cover": exact_schedule(case)}


def cases():
    worlds = list(range(8))
    repair = ["repair-A" if x < 4 else "repair-B" for x in worlds]
    relevant = [x // 4 for x in worlds]
    nuisance = [x % 4 for x in worlds]
    return [
        {"id": "volatile_decisive", "budget": 1, "decisions": repair, "tests": [
            {"id": "volatile_repair_signature", "before": 1, "after": None, "values": relevant},
            {"id": "volatile_irrelevant_nonce", "before": 1, "after": None, "values": nuisance},
            {"id": "full_audit_blob", "before": 3, "after": None, "values": worlds}]},
        {"id": "all_hypotheses_same_action", "budget": 1, "decisions": ["continue"] * 8, "tests": [
            {"id": "volatile_detail", "before": 2, "after": None, "values": worlds}]},
        {"id": "cheap_recovery_after_action", "budget": 1, "decisions": repair, "tests": [
            {"id": "recoverable_signature", "before": 3, "after": 1, "values": relevant}]},
        {"id": "persistent_decisive_volatile_distractor", "budget": 2, "decisions": repair, "tests": [
            {"id": "persistent_signature", "before": 2, "after": 2, "values": relevant},
            {"id": "volatile_distractor", "before": 1, "after": None, "values": nuisance}]},
        {"id": "insufficient_budget", "budget": 1, "decisions": [str(x % 4) for x in worlds], "tests": [
            {"id": "bit0", "before": 1, "after": None, "values": [x % 2 for x in worlds]},
            {"id": "bit1", "before": 1, "after": None, "values": [(x // 2) % 2 for x in worlds]}]},
    ]


def run():
    rows = [{"case": case, "candidate": exact_schedule(case), "controls": controls(case)} for case in cases()]
    for row in rows:
        assert row["candidate"] == row["controls"]["ordinary_action_partition_cover"]
    by_id = {row["case"]["id"]: row for row in rows}
    assert by_id["all_hypotheses_same_action"]["candidate"]["schedule"] == []
    assert by_id["cheap_recovery_after_action"]["candidate"]["schedule"][0]["phase"] == "after"
    assert by_id["insufficient_budget"]["candidate"]["status"] == "unresolved"
    return {"scope": "five authored finite interface cases, eight possible worlds each; not natural agent episodes",
            "assumptions": ["candidate action partition provided", "test signatures and before/after costs declared",
                            "deterministic finite tests", "no learned opportunity model or generated hypothesis set"],
            "result": "Scheduler is implementable; ordinary action-partition cover matches exactly. No algorithm novelty or natural-task gain demonstrated.",
            "cases": rows, "new_model_calls": 0, "new_environment_calls": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(), ensure_ascii=False, indent=2) + "\n")
