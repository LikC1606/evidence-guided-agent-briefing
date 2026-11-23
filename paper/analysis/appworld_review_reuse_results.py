#!/usr/bin/env python3
"""Audit a full AppWorld split replayed with repeated page reviews skipped."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS


def without_replay_marker(step):
    return {key: value for key, value in step.items() if key != "from_model_replay"}


def audit(control, treatment, driver, data):
    base, run = (read_json(arm / "run.json") for arm in (control, treatment))
    split = run["split"]
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    same = MATCHED_SETTINGS + (
        "split", "task_ids", "mode", "reference", "guided", "review_on_page_gap",
        "merge_page_sizes", "reuse_observed_pages", "repair_empty_action",
    )
    if (any(base.get(key) != run.get(key) for key in same)
            or bool(base.get("reuse_observed_details")) != bool(run.get("reuse_observed_details"))
            or run["task_ids"] != ids or run["split_sha256"] != digest
            or run["data_version"] != (data / "version.txt").read_text().strip()
            or not run["reuse_page_review"] or base.get("reuse_page_review")
            or run["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()
            or Path(run["model_replay"]).resolve() != control.resolve()):
        raise ValueError("Expected one complete matched pair with page review reuse enabled only in treatment")

    paths = {"control": control, "treatment": treatment}
    arms = {name: read_json(path / "results.json") for name, path in paths.items()}
    for arm in arms.values():
        if [row["task_id"] for row in arm] != ids or any("error" in row for row in arm):
            raise ValueError("Every official task must have a valid native grade")

    events = Counter(skipped_checkpoints=0, same_terminal_action=0, differing_test_counts=0,
                     wins=0, losses=0, native_tests_passed_delta=0)
    for original, candidate in zip(arms["control"], arms["treatment"], strict=True):
        task = original["task_id"]
        saved = [without_replay_marker(step) for step in audit_case(control / task, original)]
        raw = audit_case(treatment / task, candidate)
        trace = [without_replay_marker(step) for step in raw]
        skipped = [i for i, step in enumerate(trace) if step.get("reused_page_review")]
        if candidate["new_model_calls"] or any(
            not step["from_reference"] and not step.get("from_model_replay") for step in raw
        ):
            raise ValueError(f"Live model inference occurred during fixed reply replay for {task}")
        outcome = ("success", "tests_passed", "tests", "complete")
        if not skipped:
            if trace != saved or any(original[field] != candidate[field] for field in outcome):
                raise ValueError(f"Unexpected change without a reused review for {task}")
            continue
        i, = skipped
        if (trace[:i] != saved[:i] or saved[i].get("checkpoint") != "submit" or not saved[i].get("pending")
                or any(saved[i][key] != trace[i][key] for key in ("response", "usage", "code", "finish_reason"))):
            raise ValueError(f"Unexpected change before the skipped review for {task}")
        events["skipped_checkpoints"] += 1
        if (len(saved) == i + 2 and len(trace) == i + 1
                and all(saved[-1][key] == trace[-1][key] for key in
                        ("code", "complete", "observation", "api_calls", "remaining_apis"))):
            events["same_terminal_action"] += 1
        events["wins"] += candidate["success"] and not original["success"]
        events["losses"] += original["success"] and not candidate["success"]
        delta = candidate["tests_passed"] - original["tests_passed"]
        events["differing_test_counts"] += delta != 0
        events["native_tests_passed_delta"] += delta
    return {
        "split": split,
        "driver_sha256": run["driver_sha256"],
        "split_sha256": digest,
        "model": run["model"],
        "events": dict(events),
        "summaries": {
            name: summarize({row["task_id"]: row for row in arm}, ids, scenarios)[0]
            for name, arm in arms.items()
        },
        "native_dispatches": {name: sum(row["native_dispatches"] for row in arm) for name, arm in arms.items()},
        "results_sha256": {name: sha256((path / "results.json").read_bytes()).hexdigest()
                           for name, path in paths.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("control", "treatment", "driver", "data", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.control, args.treatment, args.driver, args.data)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
