#!/usr/bin/env python3
"""Audit saved held-out AppWorld grades and describe where the policies differ."""

import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from appworld_agent_results import ARMS, check_matched_runs, load_arm, load_split, read_json


def read_trace(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def audit_case(case, row):
    score = read_json(case / "score.json")
    if (row != read_json(case / "summary.json")
            or any(row[key] != score[key] for key in ("task_id", "success", "tests_passed", "tests"))
            or not 0 <= score["tests_passed"] <= score["tests"]
            or score["success"] != (score["tests_passed"] == score["tests"] > 0)):
        raise ValueError(f"Inconsistent native grade for {case}")

    trace = read_trace(case / "trajectory.jsonl")
    calls = [call for step in trace for call in step["api_calls"]]
    reused = sum(call.get("reused_probe", False) for call in calls)
    probes = sum(len(step["api_calls"]) for step in trace if step.get("pending"))
    if (len(trace) != row["model_calls"] or reused != row["reused_api_calls"]
            or probes != row["probe_api_calls"] or len(calls) - reused != row["api_calls"]
            or trace[-1]["complete"] != row["complete"]
            or any(row[key] != sum(step["usage"][key] for step in trace)
                   for key in ("prompt_tokens", "completion_tokens"))):
        raise ValueError(f"Trace accounting differs for {case}")
    return trace


def is_submission(code):
    return any(isinstance(node, ast.Call)
               and ast.unparse(node.func) == "apis.supervisor.complete_task"
               for node in ast.walk(ast.parse(code)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Installed official data directory")
    parser.add_argument("--run", type=Path, required=True, help="Directory containing all five arm runs")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    split = args.run.name
    task_ids, scenarios, digest = load_split(args.data / "datasets" / f"{split}.txt")
    paths = {arm: args.run / arm for arm in ARMS}
    rows = {arm: load_arm(path, arm, task_ids, split, digest) for arm, path in paths.items()}
    if any(set(m) != set(task_ids) or any("error" in row for row in m.values()) for m in rows.values()):
        raise ValueError("The audit requires a native grade for every task in every arm")
    match = check_matched_runs(paths, rows, task_ids)

    run = read_json(paths["react"] / "run.json")
    times = {arm: [] for arm in ARMS}
    budgets = {arm: Counter() for arm in ARMS}
    groups = {"one_app": [], "multiple_apps": []}
    forks = Counter()
    read_results = Counter()
    partial_scores = Counter()
    for task_id in task_ids:
        cases = {arm: rows[arm][task_id] for arm in ARMS}
        traces = {arm: audit_case(paths[arm] / task_id, row) for arm, row in cases.items()}
        num_apps = read_json(args.data / "tasks" / task_id / "ground_truth" / "metadata.json")["num_apps"]
        groups["one_app" if num_apps == 1 else "multiple_apps"].append(task_id)
        reference = traces["react"]
        for arm, trace in traces.items():
            row = cases[arm]
            times[arm].append(row["seconds"])
            budgets[arm].update({
                "completion_calls": int(row["complete"]),
                "tasks_at_model_turn_cap": int(len(trace) == run["steps"]),
                "tasks_with_truncated_generation": int(any(step["finish_reason"] == "length" for step in trace)),
                "tasks_at_api_attempt_cap": int(row["api_calls"] + row["reused_api_calls"] == run["apis"]),
            })
            if arm == "react":
                continue
            for base, candidate in zip(reference, trace):
                if candidate.get("pending"):
                    if any(candidate[key] != base[key] for key in ("code", "response", "usage", "finish_reason")):
                        raise ValueError(f"Different pending proposal on {arm} {task_id}")
                    break
                if not candidate["from_reference"]:
                    break
                if (base | {"from_reference": True}) != candidate:
                    raise ValueError(f"Mismatched prefix on {arm} {task_id}, step {candidate['step']}")

        pending = next((step for step in traces["generic"] if step.get("pending")), None)
        if pending:
            kind = "submission" if is_submission(pending["code"]) else "write"
            forks[kind] += 1
            probe = next(step["probe"] for step in traces["probe"] if step.get("pending"))
            items = [response.get("items", 0) for response in probe["probes"]]
            read_results.update({"tasks_with_new_rows": int(any(items)), "rows_returned": sum(items)})
            test_delta = cases["reuse"]["tests_passed"] - cases["receipt"]["tests_passed"]
            partial_scores.update({
                "reuse_passed_more_tests": int(test_delta > 0),
                "targeted_passed_more_tests": int(test_delta < 0),
                "equal_test_counts_passed": int(test_delta == 0),
            })
    by_app_count = {}
    for label, group in groups.items():
        by_app_count[label] = {
            "tasks": len(group),
            "triggered": sum(rows["generic"][task_id]["reviewed"] for task_id in group),
            "passed": {arm: sum(rows[arm][task_id]["success"] for task_id in group) for arm in ARMS},
        }
    report = {
        "split": split,
        "native_grades_audited": len(task_ids) * len(ARMS),
        "scenarios": len(scenarios),
        "match": match,
        "trigger_stage": dict(forks),
        "automatic_read_results": dict(read_results),
        "native_test_counts_among_triggered": dict(partial_scores),
        "by_required_app_count": by_app_count,
        "budgets": budgets,
        # These times include replay, queueing, and grading. They do not
        # estimate the latency of separately executed end-to-end policies.
        "observed_episode_seconds": {
            arm: {"sum": round(sum(seconds), 3), "median": round(median(seconds), 3)}
            for arm, seconds in times.items()
        },
        "results_sha256": {arm: sha256((path / "results.json").read_bytes()).hexdigest()
                           for arm, path in paths.items()},
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
