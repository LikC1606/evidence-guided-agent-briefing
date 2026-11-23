#!/usr/bin/env python3
"""Audit matched source review against native grades and tool receipts."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize


MODE = "commit-page-check-receipt"
ARMS = ("control", "receipts")
SOURCE_DIFFERENCES = {
    "driver_sha256", "jobs", "model_replay", "out", "progress",
    "resume_at_page_review", "source_review",
}
TRACE_METADATA = {"from_model_replay", "native_dispatches"}
PROPOSAL_FIELDS = ("step", "code", "response", "usage", "finish_reason",
                   "from_reference", "discarded_history_pairs")
NATIVE = Path("experiments/outputs/run/tasks")


def without(row, fields):
    return {key: value for key, value in row.items() if key not in fields}


def native_requests(case, trace, row, run):
    native = case / NATIVE / case.name
    if ((native / "version/data.txt").read_text().strip() != run["data_version"]
            or (native / "version/code.txt").read_text().strip() != "0.1.3.post1"):
        raise ValueError(f"{case}: unexpected native version")
    requests = read_trace(native / "logs/api_calls.jsonl")
    offset = 0
    remaining = run["apis"]
    live = sum(not step["from_reference"] and not step.get("from_model_replay") for step in trace)
    count_dispatches = bool(run.get("source_review"))
    if (len(trace) > run["steps"] or live != row["new_model_calls"]
            or row["reused_api_calls"] or row["probe_api_calls"]
            or (count_dispatches and row.get("native_dispatches") != len(requests))):
        raise ValueError(f"{case}: mismatched episode costs or model turn budget")
    for turn, step in enumerate(trace, 1):
        calls = step["api_calls"]
        remaining -= len(calls)
        dispatched = [call for call in calls if call.get("exception") != "NumRequestsLimitError"]
        end = offset + len(dispatched)
        executed = not (step.get("pending") or step.get("empty_action"))
        if (step["step"] != turn or remaining < 0 or len(dispatched) > run["step_apis"]
                or step["usage"]["completion_tokens"] > run["output_tokens"]
                or step.get("remaining_apis", remaining) != remaining
                or (count_dispatches and executed and step.get("native_dispatches") != len(dispatched))
                or [(call["method"], call["path"]) for call in dispatched]
                != [(request["method"], request["url"]) for request in requests[offset:end]]):
            raise ValueError(f"{case}: native request or budget mismatch at turn {turn}")
        offset = end
    if offset != len(requests):
        raise ValueError(f"{case}: native request log contains unaccounted calls")
    return requests


def archived_boundary(trace, instruction, run, runner, docs):
    """Locate the first eligible source event using the original episode."""
    sources = runner.named_read_sources(instruction, docs)
    prior_receipts = []
    held_stages = set()
    if not sources:
        return len(trace), None, prior_receipts
    for index, step in enumerate(trace):
        stage = runner.commit_stage(step["code"], docs)
        if stage and stage not in held_stages and index + 2 < run["steps"]:
            missing = runner.missing_read_sources(
                sources, prior_receipts, proposed=runner.planned_apis(step["code"]),
            )
            if missing:
                return index, {"trigger": stage, "missing": missing}, prior_receipts
        if step.get("pending"):
            held_stages.add(step["checkpoint"])
            continue
        calls = step["api_calls"]
        prior_receipts.extend(calls)
        if index + 1 < run["steps"] and step["remaining_apis"] and not step["complete"]:
            missing = runner.missing_read_sources(sources, prior_receipts, competing_reads=calls)
            if missing:
                return index, {"trigger": "read", "missing": missing}, prior_receipts
    return len(trace), None, prior_receipts


def audit_boundary(case, arm, original, trace, task, boundary, event, prior_receipts, runner, docs, run):
    marked = [index for index, step in enumerate(trace) if "source_review" in step]
    if marked != ([] if event is None else [boundary]):
        raise ValueError(f"{case}: source review occurred at a different turn")
    if len(trace) < boundary + (event is not None) or [without(step, TRACE_METADATA) for step in trace[:boundary]] != [
        without(step, TRACE_METADATA) for step in original[:boundary]
    ]:
        raise ValueError(f"{case}: trajectory changed before the source review")

    through_review = boundary + (event is not None)
    if any(bool(step.get("from_model_replay")) != (not step["from_reference"])
           for step in trace[:through_review]):
        raise ValueError(f"{case}: archived actor reply was not replayed")
    continuation = trace[through_review:]
    if event is None:
        if continuation:
            raise ValueError(f"{case}: continuation changed without a source review")
        return
    if not continuation or any(step["from_reference"] or step.get("from_model_replay")
                               for step in continuation):
        raise ValueError(f"{case}: continuation was not generated live")

    anchor, step = original[boundary], trace[boundary]
    if step["source_review"] != event:
        raise ValueError(f"{case}: recorded source review differs from public evidence")
    feedback = runner.source_review_text(arm, event)
    trigger = event["trigger"]
    if trigger == "read":
        if (without(step, TRACE_METADATA | {"source_review", "source_review_feedback"})
                != without(anchor, TRACE_METADATA) or step.get("source_review_feedback") != feedback):
            raise ValueError(f"{case}: executed read or source reminder differs")
    else:
        expected = runner.commit_feedback(
            MODE, trigger, task["instruction"], anchor["code"], prior_receipts, docs,
            merge_page_sizes=run.get("merge_page_sizes", False),
        ) + feedback
        if (any(step.get(key) != anchor.get(key) for key in PROPOSAL_FIELDS)
                or not step.get("pending") or step.get("checkpoint") != trigger
                or step["api_calls"] or step["complete"] or step["observation"] != expected):
            raise ValueError(f"{case}: held proposal or source reminder differs")


def follow_through(steps, event, runner, docs):
    endpoints = {item["endpoint"] for item in event["missing"]}
    before_action, eventually = set(), set()
    next_action = False
    for step in steps:
        for call in step["api_calls"]:
            endpoint = f"{call.get('app')}.{call.get('api')}"
            if endpoint == "supervisor.complete_task" or runner.application_write(call, docs):
                next_action = True
            if endpoint in endpoints and call["method"] == "get" and call.get("status") == 200:
                eventually.add(endpoint)
                if not next_action:
                    before_action.add(endpoint)
    return {
        "tasks_read_missing_before_next_action": int(bool(before_action)),
        "tasks_read_missing_eventually": int(bool(eventually)),
        "tasks_attempted_next_action": int(next_action),
        "missing_endpoints_read_before_next_action": len(before_action),
        "missing_endpoints_read_eventually": len(eventually),
    }


def audit(control, receipts, driver):
    paths = {"control": control, "receipts": receipts}
    runs = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    run = runs["control"]
    if (without(run, {"out", "source_review"}) != without(runs["receipts"], {"out", "source_review"})
            or any(manifest.get("source_review") != arm for arm, manifest in runs.items())
            or run["mode"] != MODE or not run["guided"] or not run.get("review_on_page_gap")
            or not run.get("repair_empty_action") or not run.get("model_replay")
            or any(run.get(key) for key in ("replay_only", "resume_at_page_review", "smoke", "task_id"))):
        raise ValueError("Expected matched live source controls on the full pagination receipt policy")
    source = Path(run["model_replay"])
    source_run = read_json(source / "run.json")
    if (source_run.get("source_review") or any(
            (run.get(key) or None) != (source_run.get(key) or None)
            for key in (run.keys() | source_run.keys()) - SOURCE_DIFFERENCES)):
        raise ValueError("The archived episode and paired runs use different settings")

    split = run["split"]
    data = Path(run["root"]) / "data"
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    if (run["task_ids"] != ids or run["split_sha256"] != digest
            or run["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()
            or run["prompt_sha256"] != sha256(Path(run["prompt"]).read_bytes()).hexdigest()
            or run["data_version"] != (data / "version.txt").read_text().strip()):
        raise ValueError("Expected the frozen driver, original prompt, and complete official split")
    rows = {arm: load_arm(path, MODE, ids, split, digest)
            for arm, path in (paths | {"source": source}).items()}
    if any(set(scores) != set(ids) or any("error" in row for row in scores.values())
           for scores in rows.values()):
        raise ValueError("Expected a native grade for every official task")

    spec = spec_from_file_location("appworld_source_review_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)
    trigger_counts = Counter(dict.fromkeys(("read", "write", "submit", "none"), 0))
    totals = {arm: Counter() for arm in ARMS}
    for task_id in ids:
        source_case = source / task_id
        task = read_json(source_case / "task.json")
        source_row = rows["source"][task_id]
        original = audit_case(source_case, source_row)
        boundary, event, prior_receipts = archived_boundary(original, task["instruction"], run, runner, docs)
        trigger_counts[event["trigger"] if event else "none"] += 1
        archived_requests = read_trace(source_case / NATIVE / task_id / "logs/api_calls.jsonl")
        prefix = original[:boundary + bool(event and event["trigger"] == "read")]
        prefix_dispatches = sum(call.get("exception") != "NumRequestsLimitError"
                                for step in prefix for call in step["api_calls"])
        anchors, scores = {}, {}
        for arm, path in paths.items():
            case = path / task_id
            row = rows[arm][task_id]
            if task != read_json(case / "task.json"):
                raise ValueError(f"{case}: public task differs from archive")
            trace = audit_case(case, row)
            requests = native_requests(case, trace, row, run)
            audit_boundary(case, arm, original, trace, task, boundary, event, prior_receipts,
                           runner, docs, run)
            if requests[:prefix_dispatches] != archived_requests[:prefix_dispatches]:
                raise ValueError(f"{case}: native requests changed in the shared prefix")
            totals[arm]["native_dispatches"] += len(requests)
            totals[arm]["api_attempts_rejected_by_cell_limit"] += row["api_calls"] - len(requests)
            scores[arm] = read_json(case / "score.json")
            if event is None:
                if requests != archived_requests or any(row[key] != source_row[key]
                                                       for key in ("success", "tests", "complete")):
                    raise ValueError(f"{case}: unreviewed episode changed from archive")
                continue
            anchors[arm] = without(trace[boundary], {"observation", "source_review_feedback"})
            totals[arm].update(follow_through(trace[boundary + 1:], event, runner, docs))
            totals[arm]["post_review_api_attempts"] += sum(len(step["api_calls"]) for step in trace[boundary + 1:])
            totals[arm]["post_review_native_dispatches"] += len(requests) - prefix_dispatches
            totals[arm]["reviewed_tasks_passed"] += row["success"]
        if event is None and scores["control"] != scores["receipts"]:
            raise ValueError(f"{task_id}: native grades differ without a source review")
        if event is not None and anchors["control"] != anchors["receipts"]:
            raise ValueError(f"{task_id}: paired source review anchors differ")
    return {
        "model": run["model"],
        "split": split,
        "native_grades_audited": len(ids) * len(ARMS),
        "driver_sha256": run["driver_sha256"],
        "source_results_sha256": sha256((source / "results.json").read_bytes()).hexdigest(),
        "results_sha256": {arm: sha256((path / "results.json").read_bytes()).hexdigest()
                           for arm, path in paths.items()},
        "matched_first_source_reviews": dict(trigger_counts),
        "arms": {arm: summarize(rows[arm], ids, scenarios)[0] | {"source_audit": dict(totals[arm])}
                 for arm in ARMS},
        "paired": compare(rows["receipts"], rows["control"], scenarios, samples=10_000, seed=20261121),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("control", "receipts", "driver", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.control, args.receipts, args.driver)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
