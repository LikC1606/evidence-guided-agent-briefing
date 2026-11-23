#!/usr/bin/env python3
"""Audit matched AppWorld continuations with review-local reasoning."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_cross_model_results import audit_dev_followup
from appworld_source_review_results import TRACE_METADATA, native_requests, without


MODE = "commit-page-check-receipt"
ARMS = ("control", "reasoning")
BUDGET = 512
SOURCE_DIFFERENCES = {
    "api_base", "driver_sha256", "jobs", "model_replay", "out", "progress",
    "resume_at_page_review", "review_thinking_budget",
}


def audit_prefix(case, original, trace, original_requests, requests, boundary):
    through = len(original) if boundary is None else boundary + 1
    if [without(step, TRACE_METADATA) for step in trace[:through]] != [
        without(step, TRACE_METADATA) for step in original[:through]
    ]:
        raise ValueError(f"{case}: archived proposal or execution prefix differs")
    if any(bool(step.get("from_model_replay")) != (not step["from_reference"])
           for step in trace[:through]):
        raise ValueError(f"{case}: archived actor response was not replayed")
    dispatched = sum(call.get("exception") != "NumRequestsLimitError"
                     for step in original[:through] for call in step["api_calls"])
    if requests[:dispatched] != original_requests[:dispatched]:
        raise ValueError(f"{case}: shared native requests differ")

    continuation = trace[through:]
    if boundary is None:
        if continuation or requests != original_requests:
            raise ValueError(f"{case}: episode changed without a review")
    elif not continuation or any(step["from_reference"] or step.get("from_model_replay")
                                 for step in continuation):
        raise ValueError(f"{case}: continuation was not generated live")


def audit_turns(case, trace, row, task, run, runner, docs):
    receipts, stages = [], set()
    first_response, review_responses = Counter(), Counter()
    after_review = False
    budget = run.get("review_thinking_budget")
    for index, step in enumerate(trace):
        expected_budget = budget if after_review else None
        if ((expected_budget is None and "thinking_budget" in step)
                or (expected_budget is not None and step.get("thinking_budget") != expected_budget)):
            raise ValueError(f"{case}: incorrect thinking budget at turn {step['step']}")

        if after_review:
            result = Counter(
                turns=1,
                prompt_tokens=step["usage"]["prompt_tokens"],
                completion_tokens=step["usage"]["completion_tokens"],
                api_attempts=len(step["api_calls"]),
                native_dispatches=sum(call.get("exception") != "NumRequestsLimitError"
                                      for call in step["api_calls"]),
                truncated_replies=step["finish_reason"] == "length",
                empty_actions=not step["code"],
                repeated_proposals=step["code"] == trace[index - 1]["code"],
                turns_with_successful_read=any(
                    call["method"] == "get" and call.get("status") == 200
                    and call.get("app") not in (None, "supervisor", "api_docs")
                    for call in step["api_calls"]
                ),
            )
            details = step["usage"].get("completion_tokens_details") or {}
            if (tokens := details.get("reasoning_tokens")) is not None:
                result.update(reported_reasoning_tokens=tokens, turns_reporting_reasoning_tokens=1)
            if not review_responses:
                first_response.update(result)
            review_responses.update(result)

        stage = runner.commit_checkpoint(
            step["code"], receipts, docs, stages, run["review_on_page_gap"],
            merge_page_sizes=run.get("merge_page_sizes", False),
        ) if index + 2 < run["steps"] else None
        after_review = bool(step.get("pending"))
        if bool(stage) != after_review:
            raise ValueError(f"{case}: wrong checkpoint at turn {step['step']}")
        if after_review:
            expected = runner.commit_feedback(
                MODE, stage, task["instruction"], step["code"], receipts, docs,
                merge_page_sizes=run.get("merge_page_sizes", False),
            )
            if (step.get("checkpoint") != stage or step["observation"] != expected
                    or step["api_calls"] or step["complete"]):
                raise ValueError(f"{case}: receipt feedback or held proposal differs at turn {step['step']}")
            stages.add(stage)
        elif bool(step.get("empty_action")) != (not step["code"]):
            raise ValueError(f"{case}: empty-action recovery marker differs at turn {step['step']}")
        receipts.extend(step["api_calls"])
    if (after_review or sorted(stages) != row["checkpoints"] or bool(stages) != row["reviewed"]
            or row["code_cells"] != sum(bool(step["code"]) and not step.get("pending") for step in trace)):
        raise ValueError(f"{case}: incorrect checkpoint or execution accounting")
    return first_response, review_responses


def audit_timeout_recovery(path, original, run, rows, ids, split, digest):
    manifest = read_json(path / "run.json")
    metadata = manifest.get("recovery", {})
    if (Path(metadata.get("source_run", "")).resolve() != original.resolve()
            or without(manifest, {"out", "jobs", "recovery"}) != without(run, {"out", "jobs"})):
        raise ValueError(f"{path}: recovery changed the experiment settings")
    baseline = load_arm(original, MODE, ids, split, digest)
    if set(baseline) != set(ids):
        raise ValueError(f"{original}: recovery requires a terminal full split")
    recovered = []
    for task, row in baseline.items():
        prior, current = original / task, path / task
        if "error" not in row:
            if rows[task] != row or current.resolve() != prior.resolve():
                raise ValueError(f"{current}: recovery replaced a completed task")
            continue
        if not row["error"].startswith("TimeoutError:"):
            raise ValueError(f"{prior}: expected an inference timeout")
        saved = [line for line in (prior / "trajectory.jsonl").read_bytes().splitlines(keepends=True)
                 if line.endswith(b"\n")]
        replayed = (current / "trajectory.jsonl").read_bytes().splitlines(keepends=True)
        resume = read_json(current / "resume.json")
        if (replayed[:len(saved)] != saved or len(replayed) <= len(saved)
                or Path(resume["prior_case"]).resolve() != prior.resolve()
                or resume["preserved_steps"] != len(saved) or resume["new_inference_requests"] <= 0):
            raise ValueError(f"{current}: recovery did not preserve and extend the saved prefix")
        recovered.append(task)
    if not recovered:
        raise ValueError(f"{path}: no timed out task recovered")
    return {"task_ids": recovered, "original_results_sha256": sha256((original / "results.json").read_bytes()).hexdigest(),
            "inference_timeout_seconds": metadata["inference_timeout_seconds"]}


def audit(run_dir, driver, source_driver, recovered_paths=None):
    originals = {arm: run_dir / arm for arm in ARMS}
    paths = originals | (recovered_paths or {})
    runs = {arm: read_json(path / "run.json") for arm, path in originals.items()}
    control, reasoning = (runs[arm] for arm in ARMS)
    arm_fields = {"out", "review_thinking_budget"}
    if (without(control, arm_fields) != without(reasoning, arm_fields)
            or control.get("review_thinking_budget") is not None
            or reasoning.get("review_thinking_budget") != BUDGET
            or control["output_tokens"] <= BUDGET
            or control["mode"] != MODE or not control["guided"] or control["thinking"]
            or not control["review_on_page_gap"] or not control["repair_empty_action"]
            or not control["resume_at_page_review"] or not control.get("model_replay")
            or any(control.get(key) for key in ("smoke", "task_id", "replay_only", "source_review",
                                                "resume_at_empty_action", "reuse_observed_pages", "reuse_api_docs"))
            or control["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()):
        raise ValueError("Expected paired receipt continuations with the same frozen driver and inference service")

    source = Path(control["model_replay"])
    source_run = read_json(source / "run.json")
    if (any((source_run.get(key) or None) != (control.get(key) or None)
            for key in (source_run.keys() | control.keys()) - SOURCE_DIFFERENCES)
            or source_run.get("resume_at_page_review") or source_run.get("review_thinking_budget") is not None
            or not source_run.get("model_replay")
            or source_run["driver_sha256"] != sha256(source_driver.read_bytes()).hexdigest()):
        raise ValueError("Expected matching frozen recovery runs as the shared source")

    data = Path(control["root"]) / "data"
    split = control["split"]
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    if (control["task_ids"] != ids or control["split_sha256"] != digest
            or control["data_version"] != (data / "version.txt").read_text().strip()
            or control["prompt_sha256"] != sha256(Path(control["prompt"]).read_bytes()).hexdigest()):
        raise ValueError("Expected the original prompt and complete official split")
    rows = {arm: load_arm(path, MODE, ids, split, digest)
            for arm, path in (paths | {"source": source}).items()}
    if any(set(scores) != set(ids) or any("error" in row for row in scores.values())
           for scores in rows.values()):
        raise ValueError("Expected a native grade for every official task")
    recoveries = {
        arm: audit_timeout_recovery(path, originals[arm], runs[arm], rows[arm], ids, split, digest)
        for arm, path in (recovered_paths or {}).items()
    }

    spec = spec_from_file_location("appworld_review_reasoning_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)
    reviews = Counter(dict.fromkeys(("write", "submit", "none"), 0))
    costs = {arm: Counter() for arm in ARMS}
    first_turns = {arm: Counter() for arm in ARMS}
    review_turns = {arm: Counter() for arm in ARMS}
    traces = {arm: {} for arm in ARMS}
    for task_id in ids:
        source_case = source / task_id
        task = read_json(source_case / "task.json")
        saved_row = rows["source"][task_id]
        original = audit_case(source_case, saved_row)
        original_requests = native_requests(source_case, original, saved_row, source_run)
        boundary = next((index for index, step in enumerate(original) if step.get("pending")), None)
        reviews["none" if boundary is None else original[boundary]["checkpoint"]] += 1

        for arm, path in paths.items():
            case = path / task_id
            row = rows[arm][task_id]
            if task != read_json(case / "task.json") or row["fork_sha256"] != saved_row["fork_sha256"]:
                raise ValueError(f"{case}: original task or first review inputs differ")
            trace = traces[arm][task_id] = audit_case(case, row)
            requests = native_requests(case, trace, row, runs[arm])
            audit_prefix(case, original, trace, original_requests, requests, boundary)
            first, reviewed = audit_turns(case, trace, row, task, runs[arm], runner, docs)
            first_turns[arm].update(first)
            review_turns[arm].update(reviewed)
            costs[arm].update(
                native_dispatches=len(requests),
                api_attempts_rejected_by_cell_limit=row["api_calls"] - len(requests),
                truncated_replies=sum(step["finish_reason"] == "length" for step in trace),
                empty_actions=sum(bool(step.get("empty_action")) for step in trace),
            )
            if boundary is None:
                if any(row[key] != saved_row[key] for key in ("success", "tests", "complete")):
                    raise ValueError(f"{case}: native outcome changed without a review")
                costs[arm]["unreviewed_archived_assertion_count_differences"] += (
                    row["tests_passed"] != saved_row["tests_passed"]
                )
        if boundary is None and (
            read_json(paths["control"] / task_id / "score.json")
            != read_json(paths["reasoning"] / task_id / "score.json")
        ):
            raise ValueError(f"{task_id}: paired native grades changed without a review")

    followup = audit_dev_followup(ARMS, traces, rows, ids, runner, docs)
    paired_reads = followup["episodes_with_a_read_before_action"]
    paired_reads["reasoning_only"] = paired_reads.pop("receipt_only")
    return {
        "model": control["model"],
        "split": split,
        "native_grades_audited": len(ids) * len(ARMS),
        "first_reviews": sum(reviews[stage] for stage in ("write", "submit")),
        "first_reviews_by_stage": dict(reviews),
        "thinking_budget": BUDGET,
        "driver_sha256": control["driver_sha256"],
        "source_results_sha256": sha256((source / "results.json").read_bytes()).hexdigest(),
        "results_sha256": {arm: sha256((path / "results.json").read_bytes()).hexdigest()
                           for arm, path in paths.items()},
        "arms": {
            arm: summarize(rows[arm], ids, scenarios)[0] | {
                "episode_costs": dict(costs[arm]),
                "first_review_response": dict(first_turns[arm]),
                "all_review_responses": dict(review_turns[arm]),
            }
            for arm in ARMS
        },
        "first_review_followup": followup,
        "paired": compare(rows["reasoning"], rows["control"], scenarios, samples=10_000, seed=20261121),
    } | ({"timeout_recoveries": recoveries} if recoveries else {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "driver", "source-driver", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for arm in ARMS:
        parser.add_argument("--recovered-" + arm, type=Path)
    args = parser.parse_args()
    recovered = {arm: path for arm in ARMS if (path := getattr(args, "recovered_" + arm)) is not None}
    report = audit(args.run, args.driver, args.source_driver, recovered)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
