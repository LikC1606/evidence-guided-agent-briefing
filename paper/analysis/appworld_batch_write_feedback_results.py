#!/usr/bin/env python3
"""Audit the batch write feedback comparison on the complete AppWorld Dev split."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from itertools import combinations
import json
from pathlib import Path

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS
from appworld_login_recovery_results import load_run


MODELS = {"qwen": "qwen3.5-27b", "gemma": "gemma-4-31b-it"}
ARMS = ("instruction", "receipts")


def actor_step(step):
    return {key: value for key, value in step.items()
            if key not in {"from_model_replay", "native_write_outcomes", "batch_write_feedback"}}


def replayed(step):
    return step["from_reference"] or step.get("from_model_replay", False)


def audit_feedback(trace, runner, docs, mode, steps, case):
    prompted = set()
    first = None
    for turn, step in enumerate(trace, 1):
        outcomes = step.get("native_write_outcomes", [])
        writes = [(endpoint, call) for call in step["api_calls"]
                  if ("status" in call or call.get("exception") == "Exception")
                  and (endpoint := runner.application_write(call, docs))]
        if len(outcomes) != len(writes) or any(
            outcome["endpoint"] != endpoint or type(outcome["status"]) is not int
            or not 100 <= outcome["status"] <= 599
            or ("status" in call and outcome["status"] != call["status"])
            or ("status" not in call and 200 <= outcome["status"] < 300)
            for outcome, (endpoint, call) in zip(outcomes, writes)
        ):
            raise ValueError(f"{case}: native write evidence differs on turn {turn}")
        expected = runner.batch_write_feedback_event(step, prompted, mode) if outcomes and turn < steps else None
        if step.get("batch_write_feedback") != expected:
            raise ValueError(f"{case}: wrong batch write feedback on turn {turn}")
        if expected:
            reports = expected["reports"]
            prompted.update(report["endpoint"] for report in reports)
            if first is None:
                first = (turn, outcomes, reports)
    return first


def audit_like_repeats(case, trace, fork, runner, docs):
    """Count repeat rejections after an observed success for the same native request."""
    likes = ("spotify", "like_song")
    # The native request tracker checks its cell limit before appending a call.
    calls = [(turn, call) for turn, step in enumerate(trace, 1) for call in step["api_calls"]
             if call.get("exception") != "NumRequestsLimitError"]

    def rejected_like(call):
        if (call.get("app"), call.get("api")) != likes or call["method"] != "post":
            return False
        status = call.get("status")
        return (not 200 <= status < 300) if status is not None else call.get("exception") == "Exception"

    report = Counter(episodes=1, native_logs_aligned=0, native_logs_missing=0, native_logs_unaligned=0,
                     spotify_like_rejections=sum(rejected_like(call) for _, call in calls),
                     rejections_with_exact_arguments=0, repeated_confirmed_like_rejections=0,
                     repeated_confirmed_like_rejections_after_first_feedback=0)
    log = case / "experiments/outputs/run/tasks" / case.name / "logs/api_calls.jsonl"
    if not log.is_file():
        report["native_logs_missing"] = 1
        return report
    native = read_trace(log)
    if [(call["method"], call["path"]) for _, call in calls] != [
        (record["method"], record["url"]) for record in native
    ]:
        report["native_logs_unaligned"] = 1
        return report
    report["native_logs_aligned"] = 1
    confirmed = set()
    for (turn, call), record in zip(calls, native):
        endpoint = (call.get("app"), call.get("api"))
        if endpoint != likes or call["method"] != "post":
            if runner.changes_page_state(call["method"], endpoint, docs):
                confirmed.clear()
            continue
        data = record.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("access_token"), str) or not data["access_token"]:
            continue
        key = (record["url"], json.dumps(data, sort_keys=True))
        if 200 <= call.get("status", 0) < 300:
            confirmed.add(key)
        elif rejected_like(call):
            report["rejections_with_exact_arguments"] += 1
            if key in confirmed:
                report["repeated_confirmed_like_rejections"] += 1
                report["repeated_confirmed_like_rejections_after_first_feedback"] += fork is not None and turn > fork
    return report


def audit_model(data, paths, drivers, model):
    task_ids, scenarios, split_digest = load_split(data / "datasets/dev.txt")
    paths = {"control": Path(read_json(paths["instruction"] / "run.json")["model_replay"]), **paths}
    control = paths["control"]
    runs = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    baseline = runs["control"]
    feedback_arms = tuple(arm for arm in paths if arm != "control")
    settings = (*MATCHED_SETTINGS, "split", "mode", "guided", "reference")
    flags = ("login_recovery", "review_on_page_gap", "merge_page_sizes", "reuse_observed_pages",
             "reuse_observed_details", "reuse_empty_page_tails", "repair_empty_action",
             "page_cursors", "reuse_page_review")
    if (len(task_ids) != 57 or baseline["task_ids"] != task_ids or baseline["split"] != "dev"
            or baseline["split_sha256"] != split_digest or baseline["model"] != model
            or baseline["mode"] != "commit-page-check-receipt" or baseline.get("batch_write_feedback")
            or baseline["data_version"] != (data / "version.txt").read_text().strip()):
        raise ValueError("Expected a complete official Dev pagination receipt control")
    for arm, run in runs.items():
        if run.get("write_recovery") or run.get("identity_check"):
            raise ValueError(f"{arm}: expected batch write feedback in isolation")
        if arm == "control":
            continue
        if (any(baseline[key] != run[key] for key in settings)
                or any(bool(baseline.get(key)) != bool(run.get(key)) for key in flags)
                or run["task_ids"] != task_ids or run["batch_write_feedback"] != arm
                or Path(run["model_replay"]).resolve() != control.resolve()
                or run["driver_sha256"] != sha256(drivers[arm].read_bytes()).hexdigest()):
            raise ValueError(f"{arm}: expected matched Dev settings and the frozen batch write driver")

    runners = {}
    for arm in feedback_arms:
        spec = spec_from_file_location(f"appworld_batch_write_{arm}", drivers[arm])
        runners[arm] = module_from_spec(spec)
        spec.loader.exec_module(runners[arm])
    runner = runners["instruction"]
    docs = runner.public_api_docs(data)
    rows = {arm: load_run(path, task_ids) for arm, path in paths.items()}
    first_endpoints = Counter()
    triggered = []
    costs = {arm: Counter(without_feedback=0, through_first_feedback=0, after_first_feedback=0) for arm in paths}
    repeats = {arm: Counter() for arm in paths}

    for task_id in task_ids:
        cases = {arm: path / task_id for arm, path in paths.items()}
        traces = {arm: audit_case(case, rows[arm][task_id]) for arm, case in cases.items()}
        archived = traces["control"]
        task = read_json(cases["control"] / "task.json")
        first = {}
        for arm in feedback_arms:
            trace = traces[arm]
            case = cases[arm]
            row = rows[arm][task_id]
            if read_json(case / "task.json") != task:
                raise ValueError(f"{case}: different task observation at initialization")
            first[arm] = audit_feedback(trace, runners[arm], docs, arm, runs[arm]["steps"], case)
            prefix = first[arm][0] if first[arm] else len(archived)
            if ([actor_step(step) for step in archived[:prefix]] != [actor_step(step) for step in trace[:prefix]]
                    or any(not replayed(step) for step in trace[:prefix])):
                raise ValueError(f"{case}: execution differs before batch write feedback")
            if first[arm] is None:
                if (len(trace) != prefix or row["new_model_calls"]
                        or any(row[key] != rows["control"][task_id][key]
                               for key in ("success", "tests_passed", "tests"))):
                    raise ValueError(f"{case}: episode changed without batch write feedback")
            elif (len(trace) <= prefix or prefix > len(archived)
                  or row["new_model_calls"] != len(trace) - prefix or any(map(replayed, trace[prefix:]))):
                raise ValueError(f"{case}: expected live continuations only after batch write feedback")

        if any(first[arm] != first["instruction"] for arm in feedback_arms[1:]):
            raise ValueError(f"{task_id}: batch write variants do not share their first feedback")
        fork = None
        if first["instruction"]:
            fork, _, reports = first["instruction"]
            # Verify both variants saw the same instruction with only receipts appended.
            instruction, receipts = (runner.cell_observation(traces[arm][fork - 1]) for arm in ARMS)
            if not receipts.startswith(instruction + "\n"):
                raise ValueError(f"{task_id}: batch write variants do not share their first instruction")
            if "progress" in first and not runners["progress"].cell_observation(
                traces["progress"][fork - 1],
            ).startswith(receipts + "\n"):
                raise ValueError(f"{task_id}: per-target progress did not preserve the receipt")
            first_endpoints.update(report["endpoint"] for report in reports)
            triggered.append({"task_id": task_id, "first_feedback_turn": fork, "tests_passed": {
                arm: rows[arm][task_id]["tests_passed"] for arm in paths
            }})
        for arm, trace in traces.items():
            if fork is None:
                costs[arm]["without_feedback"] += sum(len(step["api_calls"]) for step in trace)
            else:
                costs[arm]["through_first_feedback"] += sum(len(step["api_calls"]) for step in trace[:fork])
                costs[arm]["after_first_feedback"] += sum(len(step["api_calls"]) for step in trace[fork:])
            repeats[arm].update(audit_like_repeats(cases[arm], trace, fork, runner, docs))

    return {
        "model": model,
        "native_grades_audited": len(task_ids) * len(paths),
        "matched_triggered_tasks": len(triggered),
        "matched_first_feedback_by_endpoint": dict(first_endpoints),
        "arms": {
            arm: summarize(records, task_ids, scenarios)[0] | {
                "api_attempts_by_phase": dict(costs[arm]),
                "spotify_like_rejection_audit": dict(repeats[arm]),
                "results_sha256": sha256((paths[arm] / "results.json").read_bytes()).hexdigest(),
            } for arm, records in rows.items()
        },
        "paired": {f"{right}_over_{left}": compare(rows[right], rows[left], scenarios, 10000, 42)
                   for left, right in combinations(paths, 2)},
        "triggered": triggered,
    }


def audit(data, run, driver, overrides=None, progress_run=None):
    overrides = overrides or {}
    drivers = dict.fromkeys(ARMS, driver)
    if progress_run:
        drivers["progress"] = progress_run / "driver.py"
    models = {}
    for name, model in MODELS.items():
        paths = {arm: overrides.get(f"{name}-{arm}") or run / f"{name}-{arm}" for arm in ARMS}
        if progress_run:
            paths["progress"] = progress_run / f"{name}-progress"
        models[name] = audit_model(data, paths, drivers, model)
    return {
        "split": "dev",
        "driver_sha256": sha256(driver.read_bytes()).hexdigest(),
        **({"progress_driver_sha256": sha256(drivers["progress"].read_bytes()).hexdigest()} if progress_run else {}),
        "native_grades_audited": sum(model["native_grades_audited"] for model in models.values()),
        "models": models,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "run", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--driver", type=Path, help="Frozen driver, defaults to RUN/driver.py")
    parser.add_argument("--progress-run", type=Path, help="Include the per-target progress development comparison")
    arms = [f"{name}-{arm}" for name in MODELS for arm in ARMS]
    for arm in arms:
        parser.add_argument(f"--{arm}", type=Path, help="Use a recovered run directory for this arm")
    args = parser.parse_args()
    overrides = {arm: getattr(args, arm.replace("-", "_")) for arm in arms}
    result = audit(args.data, args.run, args.driver or args.run / "driver.py", overrides, args.progress_run)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
