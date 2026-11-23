#!/usr/bin/env python3
"""Audit the search scope review comparison on all official AppWorld Dev tasks."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS
from appworld_login_recovery_results import load_run


def audit_queries(case, trace, mode, runner, docs, instruction):
    calls = [call for step in trace for call in step["api_calls"]
             if call.get("exception") != "NumRequestsLimitError"]
    native_log = case / "experiments/outputs/run/tasks" / case.name / "logs/api_calls.jsonl"
    native = read_trace(native_log)
    if [(call["method"], call["path"]) for call in calls] != [
        (request["method"], request["url"]) for request in native
    ]:
        raise ValueError(f"{case}: request log does not match the trajectory")
    requests = iter(native)
    bound_reads, receipts = {}, []
    checkpoints = []
    for turn, step in enumerate(trace, 1):
        if step.get("pending"):
            if step["api_calls"]:
                raise ValueError(f"{case}: the review dispatched requests")
            pages = runner.commit_page_gaps(receipts, docs)
            queries = runner.search_scope_queries(pages, bound_reads, docs)
            recorded = queries if mode != "control" else []
            expected = runner.commit_feedback(
                "commit-page-check-receipt", step["checkpoint"], instruction, step["code"], receipts, docs,
            ) + runner.search_scope_feedback(mode, recorded)
            if step.get("search_scope_queries", []) != recorded or step["observation"] != expected:
                raise ValueError(f"{case}: review does not match native queries at turn {turn}")
            if queries:
                checkpoints.append(turn)
        for call in step["api_calls"]:
            if call.get("exception") != "NumRequestsLimitError":
                args = next(requests).get("data")
                if "list_length" in call and "scope" in call and isinstance(args, dict):
                    key = (call.get("app"), call.get("api"), call["path"], call["scope"])
                    bound_reads[key] = args
            receipts.append(call)
    return checkpoints


def without_replay(step):
    return {key: value for key, value in step.items() if key != "from_model_replay"}


def audit(data, control, instruction, receipts, driver):
    task_ids, scenarios, split_digest = load_split(data / "datasets/dev.txt")
    paths = {"control": control, "instruction": instruction, "receipts": receipts}
    runs = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    baseline = runs["control"]
    if (baseline["split"] != "dev" or baseline["mode"] != "commit-page-check-receipt"
            or baseline["split_sha256"] != split_digest or not baseline["guided"]
            or not baseline["review_on_page_gap"] or baseline["task_ids"] != task_ids
            or baseline["data_version"] != (data / "version.txt").read_text().strip()):
        raise ValueError("Expected the complete guided Dev pagination receipt control")
    for arm in ("instruction", "receipts"):
        run = runs[arm]
        if (run["search_scope_review"] != arm or Path(run["model_replay"]).resolve() != control.resolve()
                or run["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()
                or any(run[key] != baseline[key] for key in (
                    *MATCHED_SETTINGS, "split", "mode", "guided", "reference", "task_ids", "review_on_page_gap",
                ))):
            raise ValueError(f"{arm}: campaign configuration differs from the control")

    spec = spec_from_file_location("appworld_search_scope_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)
    rows = {arm: load_run(path, task_ids) for arm, path in paths.items()}
    first_reviews = Counter()
    metrics = {arm: Counter(native_logs_aligned=0, episodes_with_eligible_review=0, eligible_reviews=0,
                            post_intervention_attempts=0, episodes_using_live_model=0, live_model_calls=0)
               for arm in paths}
    for task_id in task_ids:
        task = read_json(control / task_id / "task.json")
        traces, checkpoints = {}, {}
        for arm, path in paths.items():
            case = path / task_id
            if task != read_json(case / "task.json"):
                raise ValueError(f"{case}: original task differs")
            trace = traces[arm] = audit_case(case, rows[arm][task_id])
            checkpoints[arm] = audit_queries(case, trace, arm, runner, docs, task["instruction"])
            metrics[arm].update(native_logs_aligned=1, episodes_with_eligible_review=bool(checkpoints[arm]),
                                eligible_reviews=len(checkpoints[arm]))

        original = traces["control"]
        first = next(iter(checkpoints["control"]), None)
        first_reviews[original[first - 1]["checkpoint"] if first is not None else "no_scope_check"] += 1
        for arm, trace in traces.items():
            if next(iter(checkpoints[arm]), None) != first:
                raise ValueError(f"{arm} {task_id}: first eligible review differs")
            if first is not None:
                metrics[arm]["post_intervention_attempts"] += sum(len(step["api_calls"]) for step in trace[first:])
            if arm == "control":
                continue
            prefix = [without_replay(step) for step in trace[:first]]
            if first is not None:
                prefix[-1].pop("search_scope_queries")
                prefix[-1]["observation"] = original[first - 1]["observation"]
            if prefix != original[:first] or rows[arm][task_id]["fork_sha256"] != rows["control"][task_id]["fork_sha256"]:
                raise ValueError(f"{arm} {task_id}: execution diverged before the scope check")
            live = sum(not step["from_reference"] and not step.get("from_model_replay") for step in trace)
            if (live != rows[arm][task_id]["new_model_calls"]
                    or live != (len(trace) - first if first is not None else 0)):
                raise ValueError(f"{arm} {task_id}: incorrect replay boundary")
            if first is None and any(rows[arm][task_id][key] != rows["control"][task_id][key]
                                     for key in ("success", "tests_passed", "tests")):
                raise ValueError(f"{arm} {task_id}: native grade changed without a scope check")
            metrics[arm].update(episodes_using_live_model=bool(live), live_model_calls=live)

    return {
        "split": "dev",
        "model": baseline["model"],
        "native_grades_audited": len(paths) * len(task_ids),
        "matched_first_search_scope_checks": dict(first_reviews),
        "arms": {arm: summarize(scores, task_ids, scenarios)[0] | {"scope_checks": dict(metrics[arm])}
                 for arm, scores in rows.items()},
        "comparisons": {
            f"{treatment}_vs_{reference}": compare(rows[treatment], rows[reference], scenarios,
                                                    samples=10_000, seed=20261119)
            for treatment, reference in (("instruction", "control"), ("receipts", "control"),
                                         ("receipts", "instruction"))
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "instruction", "receipts", "driver", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.data, args.control, args.instruction, args.receipts, args.driver)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
