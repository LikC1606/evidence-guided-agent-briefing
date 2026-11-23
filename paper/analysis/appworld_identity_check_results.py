#!/usr/bin/env python3
"""Compare identity verification instruction and receipts on official AppWorld Dev."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS
from appworld_login_recovery_results import load_run


def actor_step(step):
    # The archived agent did not record email-match metadata.
    return {key: value for key, value in step.items()
            if key not in {"from_model_replay", "identity_searches", "identity_check"}}


def audit_pages(step):
    reads = iter(call for call in step["api_calls"]
                 if call["method"] == "get" and call.get("status") == 200)
    for page in step.get("identity_searches", []):
        for call in reads:
            if (f"{call.get('app')}.{call.get('api')}" == page["endpoint"]
                    and call.get("scope") == page["scope"]
                    and call.get("list_length") == page["candidates"]):
                break
        else:
            raise ValueError("Identity evidence lacks a matching observed page")
        if not 0 <= page["exact"] <= page["candidates"]:
            raise ValueError("Identity evidence has an invalid match count")


def audit(data, control, instruction, receipts, driver):
    task_ids, scenarios, split_digest = load_split(data / "datasets/dev.txt")
    paths = {"control": control, "instruction": instruction, "receipts": receipts}
    runs = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    baseline = runs["control"]
    settings = tuple(key for key in MATCHED_SETTINGS if key != "api_base") + (
        "split", "mode", "guided", "reference",
    )
    flags = ("login_recovery", "review_on_page_gap", "merge_page_sizes", "reuse_observed_pages",
             "reuse_observed_details", "reuse_empty_page_tails", "repair_empty_action",
             "page_cursors", "reuse_page_review", "write_recovery")
    driver_digest = sha256(driver.read_bytes()).hexdigest()
    if (baseline.get("identity_check") or baseline["split_sha256"] != split_digest
            or baseline["task_ids"] != task_ids
            or baseline["data_version"] != (data / "version.txt").read_text().strip()
            or len(task_ids) != 57 or runs["instruction"]["api_base"] != runs["receipts"]["api_base"]):
        raise ValueError("Expected the original official Dev control and a shared inference replica")
    for arm in ("instruction", "receipts"):
        run = runs[arm]
        if (any(run[key] != baseline[key] for key in settings)
                or any(bool(run.get(key)) != bool(baseline.get(key)) for key in flags)
                or run["identity_check"] != arm or run["task_ids"] != task_ids
                or Path(run["model_replay"]).resolve() != control.resolve()
                or run["driver_sha256"] != driver_digest):
            raise ValueError(f"{arm}: expected matching settings with only identity verification enabled")

    spec = spec_from_file_location("appworld_identity_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    rows = {arm: load_run(path, task_ids) for arm, path in paths.items()}
    first_checkpoints = Counter()
    triggered_tasks = []
    for task in task_ids:
        archived = audit_case(control / task, rows["control"][task])
        forks = []
        for arm in ("instruction", "receipts"):
            row = rows[arm][task]
            trace = audit_case(paths[arm] / task, row)
            prompted = set()
            first = None
            for turn, step in enumerate(trace, 1):
                audit_pages(step)
                expected = None
                if step.get("identity_searches") and turn < runs[arm]["steps"]:
                    expected = runner.identity_check_event(step, prompted, arm)
                if step.get("identity_check") != expected:
                    raise ValueError(f"{task} {arm}: wrong identity check on turn {turn}")
                if expected:
                    reports = expected["reports"]
                    prompted.update(report["endpoint"] for report in reports)
                    if first is None:
                        first = (turn, reports)

            prefix = first[0] if first else len(archived)
            if ([actor_step(step) for step in trace[:prefix]] != [actor_step(step) for step in archived[:prefix]]
                    or any(not (step["from_reference"] or step.get("from_model_replay"))
                           for step in trace[:prefix])):
                raise ValueError(f"{task} {arm}: different execution before identity feedback")
            if first is None:
                if (len(trace) != len(archived) or row["new_model_calls"]
                        or any(row[key] != rows["control"][task][key]
                               for key in ("success", "tests_passed", "tests"))):
                    raise ValueError(f"{task} {arm}: changed without identity feedback")
            elif (len(trace) <= prefix or row["new_model_calls"] != len(trace) - prefix
                  or any(step["from_reference"] or step.get("from_model_replay") for step in trace[prefix:])):
                raise ValueError(f"{task} {arm}: identity feedback did not start live inference")
            forks.append(first)

        if forks[0] != forks[1]:
            raise ValueError(f"{task}: identity experiments do not share the first checkpoint")
        if forks[0]:
            triggered_tasks.append(task)
            first_checkpoints.update(report["endpoint"] for report in forks[0][1])

    return {
        "native_grades_audited": len(task_ids) * len(paths),
        "matched_triggered_tasks": len(triggered_tasks),
        "matched_first_checks_by_endpoint": dict(first_checkpoints),
        "driver_sha256": driver_digest,
        "arms": {
            arm: summarize(records, task_ids, scenarios)[0] | {
                "results_sha256": sha256((paths[arm] / "results.json").read_bytes()).hexdigest(),
            } for arm, records in rows.items()
        },
        "paired": {f"{right}_over_{left}": compare(rows[right], rows[left], scenarios, 10000, 42)
                   for left, right in (("control", "instruction"), ("control", "receipts"),
                                       ("instruction", "receipts"))},
        "triggered": [{"task_id": task, "tests_passed": {arm: records[task]["tests_passed"]
                                                         for arm, records in rows.items()}}
                      for task in triggered_tasks],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "instruction", "receipts", "driver", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.data, args.control, args.instruction, args.receipts, args.driver)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
