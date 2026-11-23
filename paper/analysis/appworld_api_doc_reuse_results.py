#!/usr/bin/env python3
"""Audit offline AppWorld replays with documentation, read and write reuse."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import load_arm, load_split, read_json, summarize
from appworld_write_reuse_results import regrade, state_digests


REUSE_COUNT = "reused_api_docs"
READ_COUNTERS = {
    "reuse_observed_pages": "reused_observed_pages",
    "reuse_observed_details": "reused_observed_details",
}
WRITE_FLAG, WRITE_COUNT = "reuse_rejected_writes", "reused_write_rejections"
SUPERVISOR_FLAG, SUPERVISOR_COUNT = "reuse_supervisor_reads", "reused_supervisor_reads"
SUPERVISOR_ROUTES = {
    "show_profile": "/supervisor/profile",
    "show_account_passwords": "/supervisor/account_passwords",
}
CACHE_COUNTS = {REUSE_COUNT, *READ_COUNTERS.values(), WRITE_COUNT, SUPERVISOR_COUNT}
DISPATCH_COUNTS = CACHE_COUNTS | {"native_dispatches"}
TRACE_METADATA = DISPATCH_COUNTS | {"from_model_replay"}
SUMMARY_METADATA = DISPATCH_COUNTS | {"seconds", "new_model_calls"}
RUN_METADATA = {
    "api_base", "driver_sha256", "jobs", "model_replay", "out", "policy", "progress",
    "prompt", "replay_only", "reuse_api_docs", "root",
}


def without(record, metadata):
    return {key: value for key, value in record.items() if key not in metadata}


def audit_episode(control, reuse, baseline, replay, settings, doc_routes, *, data, driver):
    task = baseline["task_id"]
    original, observed = audit_case(control, baseline), audit_case(reuse, replay)
    logical = baseline["api_calls"]
    read_counts = tuple(key for flag, key in READ_COUNTERS.items() if settings.get(flag))
    write_counts = (WRITE_COUNT,) if settings.get(WRITE_FLAG) else ()
    supervisor_counts = (SUPERVISOR_COUNT,) if settings.get(SUPERVISOR_FLAG) else ()
    cache_counts = (REUSE_COUNT, *read_counts, *write_counts, *supervisor_counts)
    recorded_scores = [read_json(case / "score.json") for case in (control, reuse)]
    if (len(original) != len(observed) or len(original) > settings["steps"]
            or baseline["new_model_calls"] != sum(not step["from_reference"] and not step.get("from_model_replay")
                                                   for step in original)
            or replay["new_model_calls"] != 0 or CACHE_COUNTS.intersection(baseline)
            or baseline["reused_api_calls"] or baseline["probe_api_calls"]
            or without(baseline, SUMMARY_METADATA | {"tests_passed"})
            != without(replay, SUMMARY_METADATA | {"tests_passed"})
            or read_json(control / "task.json") != read_json(reuse / "task.json")
            or without(recorded_scores[0], {"tests_passed"})
            != without(recorded_scores[1], {"tests_passed"})):
        raise ValueError(f"Different task, native grade or episode summary at {task}")

    native = Path("experiments/outputs/run/tasks") / task
    control_native, reuse_native = control / native, reuse / native
    for case in (control_native, reuse_native):
        if ((case / "version/data.txt").read_text().strip() != settings["data_version"]
                or (case / "version/code.txt").read_text().strip() != "0.1.3.post1"):
            raise ValueError(f"Different native engine or data version at {case}")
    raw_requests = (control_native / "logs/api_calls.jsonl").read_bytes()
    if raw_requests != (reuse_native / "logs/api_calls.jsonl").read_bytes():
        raise ValueError(f"Native request logs differ at {task}")
    if state_digests(control_native / "dbs") != state_digests(reuse_native / "dbs"):
        raise ValueError(f"Final database bytes differ at {task}")

    requests = [json.loads(line) for line in raw_requests.splitlines()]
    offset = docs_requested = 0
    remaining = settings["apis"]
    cache_keys = set()
    supervisor_reads = set()
    dispatch_totals = Counter()
    for turn, (source, current) in enumerate(zip(original, observed, strict=True), 1):
        calls = source["api_calls"]
        remaining -= len(calls)
        dispatched = [call for call in calls if call.get("exception") != "NumRequestsLimitError"]
        native_calls = requests[offset:offset + len(dispatched)]
        offset += len(native_calls)
        expected_model_replay = not source["from_reference"]
        if (source["step"] != turn or CACHE_COUNTS.intersection(source)
                or source.get("native_dispatches", len(dispatched)) != len(dispatched)
                or current.get("from_model_replay", False) is not expected_model_replay
                or without(current, TRACE_METADATA) != without(source, TRACE_METADATA)
                or source.get("remaining_apis", remaining) != remaining or remaining < 0
                or len(dispatched) > settings["step_apis"]
                or source["usage"]["completion_tokens"] > settings["output_tokens"]):
            raise ValueError(f"Actor trace or budget differs at {task}, turn {turn}")
        if ([(call["method"], call["path"]) for call in dispatched]
                != [(request["method"], request["url"]) for request in native_calls]):
            raise ValueError(f"Tool receipts differ from native requests at {task}, turn {turn}")

        hits = doc_dispatches = supervisor_hits = 0
        for call, request in zip(dispatched, native_calls, strict=True):
            if (supervisor_counts and call["method"] == "get" and call.get("app") == "supervisor"
                    and SUPERVISOR_ROUTES.get(call.get("api")) == request["url"]
                    and call.get("status") == 200 and request["data"] == {}):
                path = request["url"]
                supervisor_hits += path in supervisor_reads
                supervisor_reads.add(path)
            if (call["method"] != "get" or call.get("app") != "api_docs"
                    or doc_routes.get(call.get("api")) != request["url"]):
                continue
            docs_requested += 1
            doc_dispatches += 1
            params = request["data"]
            if (call.get("status") == 200 and isinstance(params, dict)
                    and all(type(value) in (str, int, bool, float, type(None)) for value in params.values())):
                # The response schema setting stays fixed in the original Guided runs.
                key = request["url"], json.dumps(params, sort_keys=True)
                hits += key in cache_keys
                cache_keys.add(key)
        executed = not (source.get("empty_action") or source.get("pending"))
        count = current.get(REUSE_COUNT) if executed else current.get(REUSE_COUNT, 0)
        if type(count) is not int or count != hits:
            raise ValueError(f"Documentation reuse count differs from native requests at {task}, turn {turn}")
        dispatch_totals[REUSE_COUNT] += count
        if supervisor_counts:
            count = current.get(SUPERVISOR_COUNT) if executed else current.get(SUPERVISOR_COUNT, 0)
            if type(count) is not int or count != supervisor_hits:
                raise ValueError(f"Supervisor reuse count differs from native requests at {task}, turn {turn}")
            dispatch_totals[SUPERVISOR_COUNT] += count
        for key in (*read_counts, *write_counts):
            count = current.get(key) if executed else current.get(key, 0)
            if type(count) is not int or count < 0:
                raise ValueError(f"Missing or invalid reuse count at {task}, turn {turn}")
            dispatch_totals[key] += count
        read_hits = sum(current.get(key, 0) for key in read_counts)
        write_hits = sum(current.get(key, 0) for key in write_counts)
        rejected_writes = sum(call["method"] == "post" and
                              (call.get("status") == 422 or call.get("exception") == "Exception")
                              for call in dispatched)
        dispatched_count = len(dispatched) - hits - read_hits - write_hits - supervisor_hits
        if (read_hits + write_hits > len(dispatched) - doc_dispatches
                or write_hits > rejected_writes
                or (executed and "native_dispatches" in replay
                    and current.get("native_dispatches") != dispatched_count)):
            raise ValueError(f"Native dispatch count differs from cache accounting at {task}, turn {turn}")
        dispatch_totals["native_dispatches"] += dispatched_count
    avoided = sum(dispatch_totals[key] for key in cache_counts)
    reported_metrics = cache_counts
    if read_counts or write_counts or supervisor_counts or "native_dispatches" in replay:
        reported_metrics += ("native_dispatches",)
    if (offset != len(requests) or baseline.get("native_dispatches", offset) != offset
            or any(type(replay.get(key)) is not int or replay[key] != dispatch_totals[key]
                   for key in reported_metrics)):
        raise ValueError(f"Native requests and documentation reuse totals differ at {task}")
    regraded = recorded_scores[0] != recorded_scores[1]
    if regraded:
        if driver is None:
            raise ValueError(f"The frozen driver is required to resolve an assertion-count difference at {task}")
        original_grade, replay_grade = (
            regrade(case, reuse.parent.parent, data, driver=driver) for case in (control, reuse)
        )
        if (original_grade != replay_grade or original_grade[0] != baseline["success"]
                or original_grade[2] != baseline["tests"]):
            raise ValueError(f"Native grades still differ at {task} after matched regrading")
    return Counter(
        tasks_with_reuse=int(avoided > 0), logical_api_attempts=logical,
        api_attempts_rejected_by_cell_limit=logical - offset, documentation_requests=docs_requested,
        avoided_native_dispatches=avoided, native_dispatches_before=offset,
        native_dispatches_after=offset - avoided, replayed_model_calls=len(observed),
        **({key: dispatch_totals[key] for key in cache_counts}
           if read_counts or write_counts or supervisor_counts else {}),
        **({"matched_pair_regrades": 1} if regraded else {}),
    )


def audit(data, control, treatment, driver=None):
    base, run = [read_json(path / "run.json") for path in (control, treatment)]
    split = run["split"]
    task_ids, scenarios, split_digest = load_split(data / "datasets" / f"{split}.txt")
    receipt = run["mode"] == "commit-page-check-receipt" and run["review_on_page_gap"]
    cache_flags = {*READ_COUNTERS, WRITE_FLAG}
    ignored_settings = {*cache_flags, "resume_at_page_review"} if receipt else set()
    setting_keys = (set(base) | set(run)) - RUN_METADATA - ignored_settings - {SUPERVISOR_FLAG}
    recovery_source = receipt and base.get("repair_empty_action") is True
    if ((base.get("model_replay") and not recovery_source)
            or base.get("replay_only") or base.get("reuse_api_docs") or base.get(SUPERVISOR_FLAG)
            or any(base.get(flag) for flag in cache_flags) or run.get("resume_at_page_review")
            or run.get("reuse_api_docs") is not True or run.get("replay_only") is not True
            or Path(run.get("model_replay") or "").resolve() != control.resolve()
            or not run["guided"] or (not receipt and (run["mode"] != "react" or run["reference"]))
            or run["smoke"] or run.get("task_id")
            or run["task_ids"] != task_ids or run["split_sha256"] != split_digest
            or run["data_version"] != (data / "version.txt").read_text().strip()
            or any((base.get(key) or None) != (run.get(key) or None) for key in setting_keys)
            or (driver is not None and sha256(driver.read_bytes()).hexdigest() != run["driver_sha256"])):
        raise ValueError("Expected a complete guided control and its matched offline documentation reuse replay")

    paths = {"control": control, "treatment": treatment}
    scores = {arm: load_arm(path, run["mode"], task_ids, split, split_digest) for arm, path in paths.items()}
    if any(set(rows) != set(task_ids) or any("error" in row for row in rows.values()) for rows in scores.values()):
        raise ValueError("Both arms must have a native grade for every official task")
    doc_routes = {name: entry["path"] for name, entry in read_json(data / "api_docs/standard/api_docs.json").items()
                  if entry["method"] == "GET"}
    counts = Counter()
    for task in task_ids:
        counts.update(audit_episode(control / task, treatment / task, scores["control"][task],
                                    scores["treatment"][task], run, doc_routes, data=data, driver=driver))
    return {
        "split": split, "model": run["model"], "policy": "reuse_api_docs",
        "native_grades_audited": 2 * len(task_ids), "identical_trajectories": len(task_ids),
        "identical_native_request_logs": len(task_ids), "identical_final_states": len(task_ids),
        "driver_sha256": run["driver_sha256"],
        "results_sha256": {arm: sha256((path / "results.json").read_bytes()).hexdigest()
                           for arm, path in paths.items()},
        "scores": summarize(scores["control"], task_ids, scenarios)[0], "counts": dict(counts),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "treatment", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--driver", type=Path, help="Frozen runner to verify against the replay manifest")
    args = parser.parse_args()
    report = audit(args.data, args.control, args.treatment, args.driver)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
