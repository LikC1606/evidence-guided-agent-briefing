#!/usr/bin/env python3
"""Audit a full AppWorld pair forked at the first recorded API failure."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize


ARMS = ("instruction", "receipts")
IGNORED_TRACE_FIELDS = {"from_model_replay", "tool_feedback"}


def recorded(step):
    return step["from_reference"] or step.get("from_model_replay", False)


def shared_trace(trace):
    return [{key: value for key, value in step.items() if key not in IGNORED_TRACE_FIELDS}
            for step in trace]


def audit(run, driver):
    paths = {arm: run / arm for arm in ARMS}
    manifests = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    control, treatment = (manifests[arm] for arm in ARMS)
    settings = (control.keys() | treatment.keys()) - {"tool_feedback", "out"}
    if any(control.get(key) != treatment.get(key) for key in settings):
        raise ValueError("Run settings differ beyond feedback and output location")
    if control["driver_sha256"] != sha256(driver.read_bytes()).hexdigest():
        raise ValueError("Expected the frozen benchmark driver")
    if control["prompt_sha256"] != sha256(Path(control["prompt"]).read_bytes()).hexdigest():
        raise ValueError("The prompt differs from the frozen run")

    data = Path(control["root"]) / "data"
    split = control["split"]
    task_ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    if (control["task_ids"] != task_ids or control["split_sha256"] != digest
            or control["data_version"] != (data / "version.txt").read_text().strip()):
        raise ValueError("Expected the complete official split")
    spec = spec_from_file_location("frozen_feedback_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)

    source = Path(control["model_replay"])
    rows = {}
    for arm, path in paths.items():
        if (manifests[arm]["tool_feedback"] != arm
                or path.with_suffix(".exit").read_text().strip() != "0"):
            raise ValueError(f"Expected a completed {arm} run")
        rows[arm] = load_arm(path, control["mode"], task_ids, split, digest)
        if set(rows[arm]) != set(task_ids) or any("error" in row for row in rows[arm].values()):
            raise ValueError(f"Expected a native grade for every task in {arm}")

    checkpoints = {}
    failures = Counter()
    trace_counts = Counter()
    live_tokens = {arm: Counter() for arm in ARMS}
    for task_id in task_ids:
        source_case = source / task_id
        source_trace = audit_case(source_case, read_json(source_case / "summary.json"))
        traces = {}
        for arm, path in paths.items():
            case = path / task_id
            trace = traces[arm] = audit_case(case, rows[arm][task_id])
            if read_json(case / "task.json") != read_json(source_case / "task.json"):
                raise ValueError(f"Public task differs for {arm} {task_id}")
            sent = [i for i, step in enumerate(trace) if "tool_feedback" in step]
            expected = next(((i, event) for i, step in enumerate(trace)
                             if not step.get("pending") and step["step"] < control["steps"]
                             and (event := runner.tool_feedback_event(step, docs, arm))), None)
            if sent != ([] if expected is None else [expected[0]]):
                raise ValueError(f"Wrong feedback turn for {arm} {task_id}")
            boundary = sent[0] + 1 if sent else len(trace)
            if (shared_trace(trace[:boundary]) != shared_trace(source_trace[:boundary])
                    or not all(recorded(step) for step in trace[:boundary])):
                raise ValueError(f"Different archived prefix for {arm} {task_id}")
            if sent:
                if trace[sent[0]]["tool_feedback"] != expected[1]:
                    raise ValueError(f"Wrong receipt for {arm} {task_id}")
                if len(trace) <= boundary or any(recorded(step) for step in trace[boundary:]):
                    raise ValueError(f"No fully live continuation for {arm} {task_id}")
            elif (len(trace) != len(source_trace)
                  or read_json(case / "score.json") != read_json(source_case / "score.json")):
                raise ValueError(f"Changed a task that received no feedback for {arm} {task_id}")

            live = [step for step in trace if not recorded(step)]
            if len(live) != rows[arm][task_id]["new_model_calls"]:
                raise ValueError(f"Unreconciled live model usage for {arm} {task_id}")
            for step in live:
                for key in ("prompt_tokens", "completion_tokens"):
                    live_tokens[arm][key] += step["usage"][key]

        a, b = (traces[arm] for arm in ARMS)
        points = [[i for i, step in enumerate(trace) if "tool_feedback" in step] for trace in (a, b)]
        if points[0] != points[1]:
            raise ValueError(f"Arms triggered at different turns for {task_id}")
        if not points[0]:
            continue
        i = points[0][0]
        trace_counts["shared_turns_through_feedback"] += i + 1
        trace_counts["shared_api_attempts_through_feedback"] += sum(len(step["api_calls"]) for step in a[:i + 1])
        failing = a[i]["tool_feedback"]["failed_call"]
        failing_b = b[i]["tool_feedback"]["failed_call"]
        if failing != failing_b:
            raise ValueError(f"Different failing call for {task_id}")
        failures[failing["endpoint"]] += 1
        trace_counts["checkpoint_has_http_status_in_receipt"] += int(failing["http_status"] is not None)
        match = re.search(r"(?m)^Exception: Response status code is (\d{3}):$", a[i]["observation"])
        trace_counts["checkpoint_has_http_status_in_cell_output"] += int(match is not None)
        trace_counts["next_cell_code_differs"] += int(a[i + 1]["code"] != b[i + 1]["code"])
        trace_counts["next_cell_api_receipts_differ"] += int(a[i + 1]["api_calls"] != b[i + 1]["api_calls"])
        checkpoints[task_id] = {"step": a[i]["step"], "endpoint": failing["endpoint"],
                                "method": failing["method"], "http_status_in_cell_output": int(match[1]) if match else None,
                                "passed": {arm: rows[arm][task_id]["success"] for arm in ARMS}}

    metrics = {}
    for arm in ARMS:
        summary, _ = summarize(rows[arm], task_ids, scenarios)
        metrics[arm] = {key: summary[key] for key in (
            "tgc", "sgc", "model_calls", "new_model_calls", "api_attempts", "prompt_tokens", "completion_tokens",
        )} | {"live_tokens": live_tokens[arm]}
    return {
        "model": control["model"], "split": split, "split_sha256": digest,
        "native_grades_audited": len(task_ids) * len(ARMS),
        "source": str(source),
        "results_sha256": {arm: sha256((path / "results.json").read_bytes()).hexdigest()
                           for arm, path in paths.items()},
        "arms": metrics,
        "paired_receipts_over_instruction": compare(rows["receipts"], rows["instruction"], scenarios, 10_000, 20261119),
        "tasks_with_matched_feedback": len(checkpoints), "tasks_without_feedback": len(task_ids) - len(checkpoints),
        "trace_counts": dict(trace_counts),
        "checkpoint_endpoints": dict(sorted(failures.items())), "checkpoints": checkpoints,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="Directory containing the two feedback arms")
    parser.add_argument("--driver", type=Path, required=True, help="Frozen benchmark driver")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.run, args.driver)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
