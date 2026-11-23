#!/usr/bin/env python3
"""Audit commit review on a complete official AppWorld split."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from statistics import median

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_split, matches_reference, read_json, summarize


MODES = {
    "guided": "react", "review": "commit-review", "status": "commit-status",
    "evidence": "commit-evidence", "pagination": "commit-pagination",
    "write-read": "commit-write-read", "selective-evidence": "commit-evidence",
    "selective-status": "commit-status", "selective-pagination": "commit-pagination",
    "commit-page-check": "commit-page-check",
    "commit-page-check-history": "commit-page-check-history",
    "commit-page-check-receipt": "commit-page-check-receipt",
    "page-cursors": "commit-pagination", "merged-pagination": "commit-pagination",
    "write-advice": "commit-pagination", "write-receipts": "commit-pagination",
    "write-batch": "commit-pagination",
}
ORIGINAL_ARMS = ("guided", "review", "status", "evidence")
ABLATION_ARMS = ("pagination", "write-read")
SELECTIVE_ARMS = ("selective-status", "selective-evidence", "selective-pagination")
WRITE_RECOVERY_ARMS = {"write-advice": "advice", "write-receipts": "receipts", "write-batch": "batch"}
MERGED_ARMS = ("merged-pagination", *WRITE_RECOVERY_ARMS)
TEST_SELECTIVE_ARMS = ("selective-status", "selective-pagination")
PAGINATION_INSTRUCTION_ARMS = ("commit-page-check", "commit-page-check-receipt")
PAGE_HISTORY_ARM = "commit-page-check-history"
PAGE_GAP_ARMS = (
    *SELECTIVE_ARMS, *PAGINATION_INSTRUCTION_ARMS, PAGE_HISTORY_ARM, "page-cursors", *MERGED_ARMS,
)
MATCHED_SETTINGS = ("data_version", "split_sha256", "prompt_sha256", "image", "model",
                    "thinking", "seed", "api_base", "steps", "apis", "step_apis", "output_tokens")
COMPARISONS = (("review", "guided"), ("status", "review"), ("evidence", "guided"),
               ("evidence", "review"), ("evidence", "status"),
               ("pagination", "status"), ("write-read", "status"),
               ("evidence", "pagination"), ("evidence", "write-read"),
               ("selective-evidence", "evidence"), ("selective-status", "status"),
               ("selective-evidence", "selective-status"), ("selective-evidence", "guided"),
               ("selective-pagination", "pagination"), ("selective-pagination", "guided"),
               ("selective-pagination", "selective-status"), ("selective-pagination", "selective-evidence"),
               ("commit-page-check-receipt", "commit-page-check"), ("commit-page-check", "guided"),
               ("commit-page-check-receipt", "guided"),
               (PAGE_HISTORY_ARM, "commit-page-check"),
               ("commit-page-check-receipt", PAGE_HISTORY_ARM),
               ("page-cursors", "selective-pagination"), ("merged-pagination", "selective-pagination"),
               ("write-advice", "merged-pagination"), ("write-receipts", "merged-pagination"),
               ("write-receipts", "write-advice"), ("write-batch", "merged-pagination"))


def audit_run(run_dir, arm, task_ids, split, split_digest, baseline):
    path = run_dir / arm
    run = read_json(path / "run.json")
    if (run["split"] != split or run["split_sha256"] != split_digest
            or run["mode"] != MODES[arm] or run["guided"] is not True
            or run["task_ids"] != task_ids or run["smoke"] != 0
            or run.get("page_cursors", False) != (arm == "page-cursors")
            or run.get("merge_page_sizes", False) != (arm in MERGED_ARMS)
            or run.get("write_recovery") != WRITE_RECOVERY_ARMS.get(arm)
            or run.get("reuse_observed_pages", False)
            or run.get("review_on_page_gap", False) != (arm in PAGE_GAP_ARMS)):
        raise ValueError(f"{arm} does not match the expected {split} coverage and review policy")
    if arm != "guided" and (any(run[key] != baseline[key] for key in MATCHED_SETTINGS)
                            or not matches_reference(run, baseline, run_dir / "guided")):
        raise ValueError(f"{arm} does not match guided ReAct")
    raw_rows = read_json(path / "results.json")
    rows = {row["task_id"]: row for row in raw_rows}
    if len(raw_rows) != len(task_ids) or rows.keys() != set(task_ids):
        raise ValueError(f"{arm} has incomplete or duplicate results")
    traces = {}
    budgets = Counter()
    for task_id, row in rows.items():
        if "error" in row:
            raise ValueError(f"{arm} {task_id}: {row['error']}")
        trace = traces[task_id] = audit_case(path / task_id, row)
        checkpoints = [step["checkpoint"] for step in trace if step.get("pending")]
        if (len(trace) > run["steps"] or row["api_calls"] > run["apis"]
                or row["new_model_calls"] != sum(not step["from_reference"]
                                                 and not step.get("from_model_replay") for step in trace)
                or row["probe_api_calls"] or row["reused_api_calls"]
                or sorted(checkpoints) != row.get("checkpoints", [])
                or len(set(checkpoints)) != len(checkpoints) or set(checkpoints) - {"write", "submit"}
                or row["reviewed"] != bool(checkpoints)
                or bool(row["fork_sha256"]) != bool(checkpoints)):
            raise ValueError(f"{arm} {task_id}: inconsistent cost or checkpoints")
        remaining_apis = run["apis"]
        api_rejections = 0
        rejected_cells = 0
        for turn, step in enumerate(trace, 1):
            calls = step["api_calls"]
            remaining_apis -= len(calls)
            # The episode ledger charges attempts before AppWorld's cell tracker
            # can reject them. A cell may catch the exception and try again.
            rejected = sum(call.get("exception") == "NumRequestsLimitError" for call in calls)
            api_rejections += rejected
            rejected_cells += bool(rejected)
            if (step["step"] != turn or len(calls) - rejected > run["step_apis"]
                    or remaining_apis < 0
                    or step["usage"]["completion_tokens"] > run["output_tokens"]
                    or (not step.get("pending") and step["remaining_apis"] != remaining_apis)):
                raise ValueError(f"{arm} {task_id}: cap or API ledger mismatch at turn {turn}")
        budgets.update({"ended_with_complete_task": int(row["complete"]),
                        "at_turn_cap": int(len(trace) == run["steps"]),
                        "at_api_attempt_cap": int(remaining_apis == 0),
                        "with_truncated_generation": int(any(s["finish_reason"] == "length" for s in trace))})
        if split != "dev" or arm in ("page-cursors", *MERGED_ARMS):
            budgets.update({"api_attempts_rejected_by_cell_cap": api_rejections,
                            "cells_with_rejected_calls": rejected_cells,
                            "episodes_with_cell_cap_rejections": int(bool(rejected_cells))})
    return rows, traces, budgets, run


def audit_forks(rows, traces, task_ids, arms):
    forks = Counter()
    for task_id in task_ids:
        forks_here = set()
        for arm in arms:
            trace = traces[arm][task_id]
            base = traces["guided"][task_id]
            start = next((i for i, step in enumerate(trace) if step.get("pending")), None)
            fork = rows[arm][task_id]["fork_sha256"]
            if start is None:
                if len(trace) != len(base) or rows[arm][task_id]["success"] != rows["guided"][task_id]["success"]:
                    raise ValueError(f"{arm} {task_id}: different outcome without review")
                forks_here.add(None)
            else:
                keys = ("step", "code", "response", "usage", "finish_reason")
                pending = trace[start]
                if (not pending["from_reference"] or start >= len(base)
                        or any(pending[key] != base[start][key] for key in keys)
                        or any(step["from_reference"] for step in trace[start + 1:])):
                    raise ValueError(f"{arm} {task_id}: different proposal at first checkpoint")
                forks_here.add((start, pending["checkpoint"], fork))
            if any(a != (b | {"from_reference": True}) for a, b in zip(trace[:start], base)):
                raise ValueError(f"{arm} {task_id}: executed prefix differs")
        if len(forks_here) != 1:
            raise ValueError(f"{task_id}: first checkpoint differs between policies")
        first = forks_here.pop()
        forks[first[1] if first else "no_review"] += 1
    return dict(forks)


def audit_feedback(run_dir, arms, traces, runs, data, driver):
    spec = spec_from_file_location("appworld_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)
    cursor_metrics = Counter()
    for arm in arms:
        run = runs[arm]
        gap_options = {"merge_page_sizes": True} if run.get("merge_page_sizes", False) else {}
        for task_id, trace in traces[arm].items():
            instruction = read_json(run_dir / arm / task_id / "task.json")["instruction"]
            receipts, stages = [], set()
            active_cursors = set()
            used_cursor = False
            for step in trace:
                stage = runner.commit_stage(step["code"], docs)
                eligible = stage is not None and stage not in stages and step["step"] + 1 < run["steps"]
                if eligible and arm in PAGE_GAP_ARMS:
                    eligible = bool(runner.commit_evidence(receipts, docs, **gap_options)[runner.PAGE_GAPS])
                if eligible != bool(step.get("pending")):
                    raise ValueError(f"{arm} {task_id}: wrong review decision at turn {step['step']}")
                if eligible:
                    expected = runner.commit_feedback(run["mode"], stage, instruction,
                                                      step["code"], receipts, docs, **gap_options)
                    if arm == "page-cursors":
                        offers = step.get("page_cursors", [])
                        keys = ("endpoint", "scope", "page_limit")
                        valid = Counter((f"{p['app']}.{p['api']}", p["scope"], p["limit"])
                                        for p in runner.commit_page_gaps(receipts, docs))
                        offered = Counter(tuple(offer[key] for key in keys) for offer in offers)
                        active_cursors = {offer["cursor"] for offer in offers}
                        if offered - valid or len(active_cursors) != len(offers):
                            raise ValueError(f"{task_id}: invalid cursor offer")
                        if offers:
                            expected += runner.cursor_feedback(offers)
                            cursor_metrics["checkpoints_with_cursors"] += 1
                            cursor_metrics["offers"] += len(offers)
                    if step["checkpoint"] != stage or step["observation"] != expected:
                        raise ValueError(f"{arm} {task_id}: wrong receipt message at turn {step['step']}")
                    stages.add(stage)
                if arm == "page-cursors":
                    uses = step.get("cursor_uses", [])
                    attempts = sum(use["api_attempts"] for use in uses)
                    if (attempts > len(step["api_calls"])
                            or any(use["cursor"] not in active_cursors
                                   or not 0 <= use["api_attempts"] <= runner.MAX_CURSOR_READS
                                   for use in uses)):
                        raise ValueError(f"{task_id}: cursor request accounting differs")
                    used_cursor |= bool(uses)
                    cursor_metrics.update(calls=len(uses), api_attempts=attempts,
                                          completed_reads=sum(use.get("complete") is True for use in uses),
                                          partial_reads=sum(use.get("complete") is False for use in uses),
                                          failed_reads=sum("complete" not in use for use in uses))
                receipts.extend(step["api_calls"])
            if arm == "page-cursors":
                cursor_metrics["episodes_using_cursor"] += used_cursor
    return dict(cursor_metrics)


def comparisons(rows, scenarios, include_task_ids):
    result = {}
    task_ids = [task_id for cases in scenarios.values() for task_id in cases]
    for treatment, control in COMPARISONS:
        if not {treatment, control} <= rows.keys():
            continue
        stats = compare(rows[treatment], rows[control], scenarios, samples=10_000, seed=20261119)
        if include_task_ids:
            stats["wins"] = [i for i in task_ids if rows[treatment][i]["success"] and not rows[control][i]["success"]]
            stats["losses"] = [i for i in task_ids if rows[control][i]["success"] and not rows[treatment][i]["success"]]
        result[f"{treatment}_vs_{control}"] = stats
    return result


def audit_model_replay(run_dir, run, rows, traces, driver,
                       source_arm="selective-pagination", treatment_arm="merged-pagination"):
    source_path = (run_dir / source_arm).resolve()
    if Path(run["model_replay"]).resolve() != source_path:
        raise ValueError("Expected model replay from the same archived control")
    spec = spec_from_file_location("appworld_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(Path(run["root"]) / "data")
    template = Path(run["prompt"]).read_text()
    saved = traces[source_arm]
    metrics = Counter()
    for task_id, trace in traces[treatment_arm].items():
        original = saved[task_id]
        task = read_json(source_path / task_id / "task.json")
        if task != read_json(run_dir / treatment_arm / task_id / "task.json"):
            raise ValueError(f"{task_id}: different original task in replay")
        initial = runner.prompt_messages(template, task, docs)
        inputs = runner.model_replay_inputs(initial, trace)
        original_inputs = runner.model_replay_inputs(initial, original)
        on_prefix = True
        for index, (step, messages) in enumerate(zip(trace, inputs)):
            if next(original_inputs, None) != messages:
                on_prefix = False
            reused = step.get("from_model_replay", False)
            if reused != (on_prefix and not step["from_reference"]):
                raise ValueError(f"{task_id}: incorrect replay eligibility at turn {index + 1}")
            if reused and any(step[field] != original[index][field]
                              for field in ("response", "usage", "finish_reason")):
                raise ValueError(f"{task_id}: replayed output differs at turn {index + 1}")
            metrics["model_calls_reused_from_selective" if source_arm == "selective-pagination"
                    else "model_calls_reused_from_baseline"] += reused
        if on_prefix:
            stripped = [{key: val for key, val in step.items() if key != "from_model_replay"} for step in trace]
            original = [{key: val for key, val in step.items() if key != "from_model_replay"}
                        for step in original]
            stopped_at_unheld_cell = (
                not trace[-1].get("pending") and original[len(trace) - 1].get("pending")
                and stripped[:-1] == original[:len(trace) - 1]
            )
            if stopped_at_unheld_cell:
                # The same model proposal can now run and terminate instead of being held.
                metrics["episodes_ending_at_skipped_review"] += 1
            elif (stripped != original or any(
                    rows[treatment_arm][task_id][key] != rows[source_arm][task_id][key]
                    for key in ("success", "tests", "tests_passed"))):
                raise ValueError(f"{task_id}: outcomes differ with identical model inputs")
        metrics["episodes_with_changed_input"] += not on_prefix
        live = rows[treatment_arm][task_id]["new_model_calls"]
        metrics.update(episodes_using_live_model=bool(live), live_model_calls=live)
    return dict(metrics)


def audit_write_recoveries(runs, traces, driver):
    spec = spec_from_file_location("appworld_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(Path(runs["merged-pagination"]["root"]) / "data")
    original = traces["merged-pagination"]
    first_by_policy = {}
    report = {}
    for arm, mode in WRITE_RECOVERY_ARMS.items():
        if arm not in traces:
            continue
        first_events = {}
        count = Counter()
        for task_id, trace in traces[arm].items():
            receipts, recovered = [], set()
            for index, step in enumerate(trace):
                event = (runner.write_recovery_event(step, receipts, recovered, docs, mode)
                         if not step.get("pending") and step["step"] < runs[arm]["steps"] else None)
                if step.get("write_recovery") != event:
                    raise ValueError(f"{arm} {task_id}: unexpected recovery at turn {index + 1}")
                if event:
                    if not recovered:
                        first_events[task_id] = (index + 1, event["endpoint"])
                        before = original[task_id][:index + 1]
                        keys = {"from_model_replay", "write_recovery"}
                        for base, actual in zip(before, trace[:index + 1], strict=True):
                            if ({k: v for k, v in base.items() if k not in keys}
                                    != {k: v for k, v in actual.items() if k not in keys}):
                                raise ValueError(f"{arm} {task_id}: different trajectory at first recovery")
                    recovered.add(event["endpoint"])
                    count.update(events=1)
                receipts.extend(step["api_calls"])
        count["episodes"] = len(first_events)
        first_by_policy[arm] = first_events
        report[arm] = dict(count)
    if ({"write-advice", "write-receipts"} <= first_by_policy.keys()
            and first_by_policy["write-advice"] != first_by_policy["write-receipts"]):
        raise ValueError("The recovery variants did not share the first interruption")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="Original AppWorld data directory")
    parser.add_argument("--run", required=True, type=Path, help="Directory containing the comparison arms")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--phase", choices=("original", "ablation", "selective", "test", "cursor", "coverage",
                                             "write-recovery", "write-receipts", "write-batch"),
                        default="original", help="Choose the comparison to audit")
    parser.add_argument("--driver", type=Path,
                        default=Path(__file__).resolve().parents[2] / "scripts/benchmark_appworld_agent.py",
                        help="Runner used to recompute review decisions and feedback")
    args = parser.parse_args()

    run_dir = args.run.resolve()
    baseline = read_json(run_dir / "guided" / "run.json")
    test = args.phase == "test"
    cursor = args.phase == "cursor"
    coverage = args.phase == "coverage"
    recovery = args.phase in ("write-recovery", "write-receipts", "write-batch")
    extensions = (("page-cursors",) if cursor else ("merged-pagination",) if coverage else
                  ("write-advice", "write-receipts") if args.phase == "write-recovery" else
                  (args.phase,) if recovery else ())
    split = baseline["split"] if test or extensions else "dev"
    held_out = split != "dev"
    if test and split not in ("test_normal", "test_challenge"):
        parser.error("--phase test needs a Test Normal or Test Challenge run")
    task_ids, scenarios, digest = load_split(args.data / "datasets" / f"{split}.txt")
    rows, traces, metrics, runs = {}, {}, {}, {}
    if test:
        always_arms = ("guided", "pagination")
        selective_arms = TEST_SELECTIVE_ARMS
    elif extensions:
        always_arms = ("guided",)
        selective_arms = (("merged-pagination" if recovery else "selective-pagination"), *extensions)
    else:
        always_arms = ORIGINAL_ARMS + (ABLATION_ARMS if args.phase != "original" else ())
        selective_arms = SELECTIVE_ARMS if args.phase == "selective" else ()
    arms = always_arms + selective_arms
    for arm in arms:
        rows[arm], traces[arm], budgets, runs[arm] = audit_run(
            run_dir, arm, task_ids, split, digest, baseline,
        )
        report, _ = summarize(rows[arm], task_ids, scenarios)
        times = [row["seconds"] for row in rows[arm].values()]
        report["observed_episode_seconds"] = {"sum": round(sum(times), 3), "median": round(median(times), 3)}
        if args.phase != "original":
            budgets["ended_incomplete_at_turn_cap"] = sum(
                not row["complete"] and row["model_calls"] == runs[arm]["steps"]
                for row in rows[arm].values()
            )
        report["budgets"] = dict(budgets)
        report["review_checkpoints"] = dict(Counter(stage for row in rows[arm].values()
                                                    for stage in row.get("checkpoints", [])))
        metrics[arm] = report
    if test:
        driver_digest = sha256(args.driver.read_bytes()).hexdigest()
        if any(run["driver_sha256"] != driver_digest for run in runs.values()):
            raise ValueError("Test runs must match the frozen driver")
    if any(runs[arm]["driver_sha256"] != sha256(args.driver.read_bytes()).hexdigest() for arm in extensions):
        raise ValueError("The audit requires the frozen treatment driver")
    if args.phase != "original":
        cursor_metrics = audit_feedback(run_dir, arms[1:], traces, runs, args.data, args.driver)
    multi = {i for i in task_ids if read_json(args.data / "tasks" / i / "ground_truth" /
                                             "metadata.json")["num_apps"] >= 2}
    groups = {key: ids for key, ids in scenarios.items() if multi.issuperset(ids)}
    if {i for ids in groups.values() for i in ids} != multi:
        raise ValueError(f"{split} cross-app partition does not preserve complete scenarios")
    report = {
        "split": split, "native_grades_audited": len(arms) * len(task_ids),
        "settings": {key: baseline[key] for key in MATCHED_SETTINGS if key != "api_base"},
        "driver_sha256": {arm: run["driver_sha256"] for arm, run in runs.items()},
        "results_sha256": {arm: sha256((run_dir / arm / "results.json").read_bytes()).hexdigest() for arm in arms},
        "matched_first_checkpoints": audit_forks(rows, traces, task_ids, always_arms[1:]) if not extensions else {},
        "arms": metrics,
        "comparisons": comparisons(rows, scenarios, include_task_ids=not held_out),
        "cross_app": {"tasks": len(multi), "scenarios": len(groups),
                      "arms": {arm: {k: v for k, v in summarize(
                          {i: row for i, row in scores.items() if i in multi}, sorted(multi), groups,
                      )[0].items() if k in ("tgc", "sgc")} for arm, scores in rows.items()},
                      "comparisons": comparisons(rows, groups, include_task_ids=not held_out)},
    }
    if coverage:
        report["first_checkpoints_per_policy"] = {
            arm: audit_forks(rows, traces, task_ids, (arm,)) for arm in selective_arms
        }
        if runs["merged-pagination"].get("model_replay"):
            report["model_replay"] = audit_model_replay(
                run_dir, runs["merged-pagination"], rows, traces, args.driver,
            )
    elif recovery:
        report["write_recovery"] = audit_write_recoveries(runs, traces, args.driver)
        report["model_replays"] = {
            arm: audit_model_replay(run_dir, runs[arm], rows, traces, args.driver, "merged-pagination", arm)
            for arm in extensions
        }
    elif selective_arms:
        report["matched_selective_first_checkpoints"] = audit_forks(rows, traces, task_ids, selective_arms)
    if cursor:
        report["cursor_uses"] = cursor_metrics
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
