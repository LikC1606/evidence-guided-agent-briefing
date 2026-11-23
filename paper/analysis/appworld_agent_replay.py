#!/usr/bin/env python3
"""Reexecute AppWorld episodes with reuse, holding actor code fixed."""

from argparse import ArgumentParser, Namespace
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def audit_observed_reads(args, case, actual, trace, observed, differences):
    task_id = case["task_id"]
    metrics = ("native_dispatches", "reused_observed_pages")
    if args.observed_details or args.cached_receipts:
        metrics += ("reused_observed_details",)
    if args.empty_page_tails:
        metrics += ("reused_empty_page_tails",)
    run_only = {"seconds", "new_model_calls", *metrics}
    upstream = {key: value for key, value in case.items() if key not in run_only}
    if upstream != {key: value for key, value in actual.items() if key not in run_only}:
        differences.add("episode_summary")
    if actual["new_model_calls"]:
        differences.add("live_model_calls")
    totals = Counter()
    trace_only = {"from_model_replay", *metrics}
    for previous, current in zip(trace, observed):
        # Native tracking and actor-facing receipts include cache hits.
        if ({key: value for key, value in previous.items() if key not in trace_only}
                != {key: value for key, value in current.items() if key not in trace_only}):
            differences.add("trajectory")
        attempts = len(previous["api_calls"])
        rejected = sum(call.get("exception") == "NumRequestsLimitError" for call in previous["api_calls"])
        totals["api_attempts"] += attempts
        totals["rejected_by_cell_cap"] += rejected
        before = previous.get("native_dispatches", attempts - rejected)
        totals["native_dispatches_before"] += before
        for key in metrics:
            totals[key] += current.get(key, 0)
        if attempts - rejected != sum(current.get(key, 0) for key in metrics):
            differences.add("dispatch_accounting")
        if args.observed_details and (
            before != current.get("native_dispatches", 0) + current.get("reused_observed_details", 0)
            + current.get("reused_empty_page_tails", 0)
            or previous.get("reused_observed_pages", 0) != current.get("reused_observed_pages", 0)
        ):
            differences.add("detail_dispatch_accounting")
    if totals["api_attempts"] != case["api_calls"] or any(totals[key] != actual[key] for key in metrics):
        differences.add("episode_accounting")
    if args.observed_details and (
        totals["native_dispatches_before"] != case["native_dispatches"]
        or totals["reused_observed_pages"] != case["reused_observed_pages"]
    ):
        differences.add("baseline_dispatch_accounting")
    logs = Path("experiments/outputs/run/tasks") / task_id / "logs/api_calls.jsonl"
    if read_rows(args.source / task_id / logs) != read_rows(args.out / task_id / logs):
        differences.add("native_request_log")
    return {"task_id": task_id, "success": actual["success"],
            "model_calls": actual["model_calls"], **totals}


def audit_write_rejections(args, case, actual, trace, observed, differences):
    task_id = case["task_id"]
    cost_fields = {"native_dispatches", "reused_write_rejections"}
    ignored = cost_fields | {"seconds", "new_model_calls"}
    if ({key: value for key, value in case.items() if key not in ignored}
            != {key: value for key, value in actual.items() if key not in ignored}):
        differences.add("episode_summary")
    if actual["new_model_calls"]:
        differences.add("live_model_calls")
    totals = Counter()
    for previous, current in zip(trace, observed):
        ignored_trace = cost_fields | {"from_model_replay"}
        if ({key: value for key, value in previous.items() if key not in ignored_trace}
                != {key: value for key, value in current.items() if key not in ignored_trace}):
            differences.add("trajectory")
        rejected = sum(call.get("exception") == "NumRequestsLimitError" for call in current["api_calls"])
        attempts = len(current["api_calls"])
        before = attempts - rejected
        saved = current.get("reused_write_rejections", 0)
        dispatched = current.get("native_dispatches", 0)
        totals.update(api_attempts=attempts, rejected_by_cell_cap=rejected, native_dispatches_before=before,
                      native_dispatches=dispatched, reused_write_rejections=saved)
        if before != dispatched + saved:
            differences.add("dispatch_accounting")
    if totals["api_attempts"] != case["api_calls"] or any(totals[key] != actual[key] for key in cost_fields):
        differences.add("episode_accounting")
    logs = Path("experiments/outputs/run/tasks") / task_id / "logs/api_calls.jsonl"
    if read_rows(args.source / task_id / logs) != read_rows(args.out / task_id / logs):
        differences.add("native_request_log")
    return {"task_id": task_id, "success": actual["success"],
            "model_calls": actual["model_calls"], **totals}


def replay(args, run, prompt, case):
    task_id = case["task_id"]
    spec = spec_from_file_location("appworld_agent", args.driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    trace = read_rows(args.source / task_id / "trajectory.jsonl")
    responses = iter(row for row in trace if not row["from_reference"])

    def recorded_response(_args, _messages):
        if args.fixed_actor:
            raise RuntimeError("Actor input diverged from the archived episode; live inference is disabled")
        row = next(responses)
        return row["response"], row["usage"], row["finish_reason"]

    runner.model_call = recorded_response
    actual = runner.solve(Namespace(**run), task_id, prompt)
    observed = read_rows(args.out / task_id / "trajectory.jsonl")
    differences = set()
    for field in ("success", "tests_passed", "tests", "complete", "model_calls"):
        if actual[field] != case[field]:
            differences.add(field)
    if len(trace) != len(observed) or (not args.fixed_actor and next(responses, None) is not None):
        differences.add("continuation_length")
    for previous, current in zip(trace, observed):
        for field in ("code", "observation", "complete", "remaining_apis"):
            if previous.get(field) != current.get(field):
                differences.add(field)
        calls = current["api_calls"]
        if args.probe:
            calls = [{key: value for key, value in call.items() if key != "reused_probe"}
                     for call in calls]
        if calls != previous["api_calls"]:
            differences.add("api_receipts")
    if args.rejected_writes:
        result = audit_write_rejections(args, case, actual, trace, observed, differences)
    elif args.fixed_actor:
        result = audit_observed_reads(args, case, actual, trace, observed, differences)
    else:
        if args.probe and case["api_calls"] - actual["api_calls"] != actual["reused_api_calls"]:
            differences.add("api_savings")
        result = {
            "task_id": task_id, "success": actual["success"], "probe_calls": actual["probe_api_calls"],
            "api_calls_no_reuse" if args.probe else "api_calls_original": case["api_calls"],
            "api_calls_reuse": actual["api_calls"],
            "reused_api_calls": actual["reused_api_calls"],
        }
    if differences:
        result["differences"] = sorted(differences)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    as_path = lambda path: Path(path).resolve()
    parser.add_argument("--driver", required=True, type=as_path)
    parser.add_argument("--out", required=True, type=as_path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--probe", type=as_path, help="Compare against automatic reads without reuse")
    source.add_argument("--reuse", type=as_path, help="Compare against an earlier reuse implementation")
    source.add_argument("--observed-pages", type=as_path, help="Reexecute a complete selective pagination run")
    source.add_argument("--observed-details", type=as_path, help="Reexecute a complete run with page reuse")
    source.add_argument("--cached-receipts", type=as_path,
                        help="Reuse page and detail responses in an archived pagination receipt run")
    source.add_argument("--rejected-writes", type=as_path,
                        help="Compare native dispatches with and without known write rejections")
    parser.add_argument("--empty-page-tails", action="store_true",
                        help="Also reuse known empty page tails during the detail replay")
    parser.add_argument("--jobs", type=int, default=10)
    args = parser.parse_args()
    if args.empty_page_tails and not args.observed_details:
        parser.error("--empty-page-tails requires --observed-details")
    args.source = (args.probe or args.reuse or args.observed_pages or args.observed_details
                   or args.cached_receipts or args.rejected_writes)
    args.fixed_actor = bool(args.observed_pages or args.observed_details or args.cached_receipts
                            or args.rejected_writes)
    run = json.loads((args.source / "run.json").read_text())
    cases = json.loads((args.source / "results.json").read_text())
    expected_mode = ("commit-page-check-receipt" if args.rejected_writes or args.cached_receipts else
                     "commit-pagination" if args.fixed_actor else "probe" if args.probe else "reuse")
    if (run["mode"] != expected_mode or not run["reference"]
            or [case["task_id"] for case in cases] != run["task_ids"]
            or any("error" in case for case in cases)):
        parser.error(f"Expected a complete {expected_mode} run with a reference")
    for field in ("root", "prompt"):
        run[field] = Path(run[field])
    run.update(out=args.out, reference=[Path(path) for path in run["reference"]])
    if args.fixed_actor:
        split = run["root"] / "data" / "datasets" / (run["split"] + ".txt")
        if (not run["review_on_page_gap"] or not run["guided"] or run["smoke"]
                or bool(run.get("reuse_observed_pages")) != bool(args.observed_details)
                or run.get("reuse_observed_details") or run.get("reuse_empty_page_tails")
                or run.get("page_cursors") or run.get("write_recovery")
                or ((args.rejected_writes or args.cached_receipts) and any(run.get(flag) for flag in (
                    "reuse_rejected_writes", "batch_write_feedback", "login_recovery", "identity_check",
                    "search_scope_review", "reuse_page_review",
                )))
                or run["task_ids"] != split.read_text().splitlines()
                or run["split_sha256"] != sha256(split.read_bytes()).hexdigest()
                or run["prompt_sha256"] != sha256(run["prompt"].read_bytes()).hexdigest()):
            parser.error("Expected a matching guided selective pagination run on the complete official split")
        run["reuse_observed_pages"] = not args.rejected_writes
        run["reuse_observed_details"] = bool(args.observed_details or args.cached_receipts)
        run["reuse_empty_page_tails"] = args.empty_page_tails
        run["reuse_rejected_writes"] = bool(args.rejected_writes)
        # Bind a response to its original input even when the source itself
        # replayed an earlier policy. Never regenerate any reply in this audit.
        run["model_replay"] = args.source
        run["replay_only"] = True
    else:
        run["mode"] = "reuse"

    spec = spec_from_file_location("appworld_agent", args.driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    run["docs"] = runner.public_api_docs(run["root"] / "data")
    prompt = run["prompt"].read_text()
    args.out.mkdir(parents=True)
    if args.fixed_actor:
        (args.out / "run.json").write_text(json.dumps({
            "source": str(args.source), "split": run["split"], "task_ids": run["task_ids"],
            "split_sha256": run["split_sha256"], "prompt_sha256": run["prompt_sha256"],
            "data_version": run["data_version"], "image": run["image"],
            "merge_page_sizes": run.get("merge_page_sizes", False),
            "reuse_observed_pages": run["reuse_observed_pages"],
            "reuse_observed_details": run["reuse_observed_details"],
            **({"reuse_empty_page_tails": True} if args.empty_page_tails else {}),
            **({"reuse_rejected_writes": True} if args.rejected_writes else {}),
            "source_results_sha256": sha256((args.source / "results.json").read_bytes()).hexdigest(),
            "driver_sha256": sha256(args.driver.read_bytes()).hexdigest(),
            "audit_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        }, indent=2) + "\n")
    selected = cases if args.fixed_actor else [case for case in cases if case["reviewed"]]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = []
        for row in pool.map(lambda case: replay(args, run, prompt, case), selected):
            rows.append(row)
            if args.fixed_actor and (len(rows) % 25 == 0 or len(rows) == len(selected)):
                print(f"{run['split']}: replayed {len(rows)}/{len(selected)}", flush=True)
    (args.out / "equivalence.json").write_text(json.dumps(rows, indent=2) + "\n")
    if failures := sum("differences" in row for row in rows):
        parser.exit(1, f"Replay differed on {failures}/{len(rows)} tasks. See {args.out / 'equivalence.json'}.\n")


if __name__ == "__main__":
    main()
