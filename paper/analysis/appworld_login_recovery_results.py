#!/usr/bin/env python3
"""Audit a matched login recovery comparison on the complete AppWorld Dev split."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from statistics import median

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS


def load_run(path, task_ids):
    records = read_json(path / "results.json")
    if [row["task_id"] for row in records] != task_ids or any("error" in row for row in records):
        raise ValueError(f"Expected a complete native Dev run at {path}")
    return {row["task_id"]: row for row in records}


def strip_replay(step):
    return {key: value for key, value in step.items() if key not in (
        "from_model_replay", "login_recovery",
    )}


def audit(data, control, treatment, driver):
    task_ids, scenarios, split_digest = load_split(data / "datasets/dev.txt")
    baseline, run = [read_json(path / "run.json") for path in (control, treatment)]
    policy_flags = ("review_on_page_gap", "merge_page_sizes", "reuse_observed_pages",
                    "reuse_observed_details", "reuse_empty_page_tails", "repair_empty_action")
    if (any(run[key] != baseline[key] for key in (*MATCHED_SETTINGS, "mode", "guided", "reference"))
            or any(bool(run.get(key)) != bool(baseline.get(key)) for key in policy_flags)
            or run["data_version"] != (data / "version.txt").read_text().strip()
            or baseline["task_ids"] != task_ids or run["task_ids"] != task_ids
            or run["split_sha256"] != split_digest or not run.get("login_recovery")
            or baseline.get("login_recovery") or Path(run["model_replay"]).resolve() != control.resolve()
            or run["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()):
        raise ValueError("Expected matching settings with only login recovery enabled")
    spec = spec_from_file_location("appworld_login_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)
    paths = {"control": control, "recovery": treatment}
    results = {arm: load_run(path, task_ids) for arm, path in paths.items()}
    events = {arm: Counter(rejected_logins=0, repeated_rejections=0, next_turn_logins=0)
              for arm in paths}
    recovery_turns = {arm: [] for arm in paths}
    triggered = Counter()

    for task in task_ids:
        rows = {arm: results[arm][task] for arm in paths}
        traces = {arm: audit_case(path / task, rows[arm]) for arm, path in paths.items()}
        original, updated = traces["control"], traces["recovery"]
        prompted_apps = set()
        for step in updated[:-1]:
            expected = runner.login_recovery_event(step, prompted_apps, docs)
            if step.get("login_recovery") != expected:
                raise ValueError(f"{task}: incorrect login feedback on turn {step['step']}")
            if expected:
                prompted_apps.add(expected["app"])
        index = next((i for i, step in enumerate(original[:-1])
                      if runner.login_recovery_event(step, set(), docs)), None)
        prefix_size = len(original) if index is None else index + 1
        if ([strip_replay(step) for step in original[:prefix_size]]
                != [strip_replay(step) for step in updated[:prefix_size]]
                or any(not (step["from_reference"] or step.get("from_model_replay"))
                       for step in updated[:prefix_size])):
            raise ValueError(f"{task}: tool execution or model output differs before feedback")
        if index is None:
            if (len(updated) != len(original) or rows["control"]["success"] != rows["recovery"]["success"]
                    or rows["control"]["tests_passed"] != rows["recovery"]["tests_passed"]
                    or any(step.get("login_recovery") for step in updated)
                    or rows["recovery"]["new_model_calls"]):
                raise ValueError(f"{task}: episode changed without a login recovery event")
            continue
        event = runner.login_recovery_event(original[index], set(), docs)
        app = event["app"]
        if (updated[index].get("login_recovery") != event or len(updated) <= prefix_size
                or any(step.get("login_recovery") for step in updated[:index])
                or rows["recovery"]["new_model_calls"] != len(updated) - prefix_size
                or any(step["from_reference"] or step.get("from_model_replay")
                       for step in updated[prefix_size:])):
            raise ValueError(f"{task}: missing recovery event or live continuation")
        triggered[app] += 1
        for arm, trace in traces.items():
            rejects = [
                i for i, step in enumerate(trace[index:], start=index)
                if (runner.login_recovery_event(step, set(), docs) or {}).get("app") == app
            ]
            events[arm].update(rejected_logins=len(rejects), repeated_rejections=len(rejects) - 1)
            logged_in = next((turn for turn, step in enumerate(trace[prefix_size:], 1)
                              if any(call.get("app") == app and call.get("api") == "login"
                                     and call.get("status") == 200 for call in step["api_calls"])), None)
            if logged_in is not None:
                recovery_turns[arm].append(logged_in)
                events[arm].update(next_turn_logins=int(logged_in == 1))

    return {
        "native_grades_audited": 2 * len(task_ids),
        "matched_recovery_events": dict(triggered),
        "arms": {
            arm: summarize(rows, task_ids, scenarios)[0] | {
                "recovery": dict(events[arm]) | {
                    "eventual_successful_logins": len(recovery_turns[arm]),
                    "median_turns_to_login_when_successful": (
                        median(recovery_turns[arm]) if recovery_turns[arm] else None
                    ),
                },
                "results_sha256": sha256((paths[arm] / "results.json").read_bytes()).hexdigest(),
            }
            for arm, rows in results.items()
        },
        "paired_recovery_over_control": compare(results["recovery"], results["control"], scenarios, 10000, 42),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "treatment", "driver", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.data, args.control, args.treatment, args.driver)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
