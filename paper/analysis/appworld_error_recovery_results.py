#!/usr/bin/env python3
"""Audit paired Guided ReAct runs on all official AppWorld Dev tasks."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS


EVIDENCE = {
    "observe_error_shape": "response_shape", "observe_required_arguments": "required_arguments",
    "retry_session_binding": "session_binding", "recover_repeated_reads": "read_recovery",
    "check_repeated_read_successor": "read_successor",
}
POLICIES = ("recover_repeated_errors", "compact_repeated_errors", "repair_react_example", "session_recovery",
            *EVIDENCE)


def normalize(step, policy):
    row = {key: value for key, value in step.items() if key != "from_model_replay"}
    if policy == "recover_repeated_errors":
        row.pop("execution_recovery", None)
    elif policy == "compact_repeated_errors" and "execution_recovery" in row:
        row["execution_recovery"] = {key: value for key, value in row["execution_recovery"].items()
                                     if key != "compacted_failures"}
    elif policy == "session_recovery":
        row.pop("session_recovery", None)
    elif policy in EVIDENCE:
        event = row.pop(EVIDENCE[policy], None)
        if policy in ("retry_session_binding", "check_repeated_read_successor") and event and (
            attempts := event.get("api_attempts")
        ):
            row["remaining_apis"] += attempts
            row["api_calls"] = row["api_calls"][:-attempts]
    return row


def session_events(runner, trace, docs, mode):
    offered = set()
    for i, step in enumerate(trace[:-1]):
        error = runner.execution_error_key(step["code"], step)
        event = runner.session_recovery_event(error, step, offered, docs, mode)
        if event:
            offered.add(event["app"])
            yield i, event


def session_recovery_counts(counts, trace, index, event, docs):
    app = event["app"]
    following = trace[index + 1:]
    counts["first_session_failures"] += 1
    counts[event["kind"]] += 1

    def successful(row, is_login):
        return any(call.get("app") == app and 200 <= call.get("status", 0) < 300
                   and (call.get("api") == "login" if is_login else (
                       "access_token" in {p["name"] for p in docs.get((app, call.get("api")), {}).get("parameters", ())}
                       and call.get("api") != "logout"
                   )) for call in row["api_calls"])

    counts["next_turn_app_login"] += successful(following[0], True)
    counts["eventual_app_login"] += any(successful(row, True) for row in following)
    counts["eventual_protected_app_call"] += any(successful(row, False) for row in following)


def is_shape_error(step):
    observation = step["observation"].rstrip()
    return (observation.startswith("Execution failed. Traceback:")
            and observation.splitlines()[-1].startswith(("TypeError:", "KeyError:", "IndexError:", "AttributeError:")))


def audit_session_binding(step):
    event = step["session_binding"]
    attempts = event["api_attempts"]
    expected = [("supervisor", "show_profile"), ("supervisor", "show_account_passwords"), (event["app"], "login")]
    calls = step["api_calls"]
    if (not 0 <= attempts <= 3 or len(calls) != attempts
            or [(call.get("app"), call.get("api")) for call in calls] != expected[:attempts]
            or event["bound"] and (attempts != 3 or any(call.get("status") != 200 for call in calls))):
        raise ValueError("Native binding attempted unexpected calls or lacked evidence of login success")


def audit_read_recovery(runner, case, trace, docs, run, compare_successor, counts):
    first = None
    in_repeat = False
    episodes_repeated = False
    checked_successor = False
    dispatches = []
    remaining_apis = run["apis"]
    for turn, current in enumerate(trace, 1):
        calls = current["api_calls"]
        remaining_apis -= len(calls)
        rejected = sum(call.get("exception") == "NumRequestsLimitError" for call in calls)
        if (turn != current["step"] or turn > run["steps"]
                or len(calls) - rejected > run["step_apis"]
                or remaining_apis < 0 or remaining_apis != current["remaining_apis"]
                or current["usage"]["completion_tokens"] > run["output_tokens"]):
            raise ValueError(f"Turn or API cap was exceeded at step {turn}")
        dispatches.extend((call["method"], call["path"]) for call in calls
                          if call.get("exception") != "NumRequestsLimitError")
        repeated = runner.repeated_read_event(trace[turn - 2] if turn > 1 else None, current, docs)
        eligible = repeated and not in_repeat and turn < run["steps"] and remaining_apis and not current["complete"]
        expected = repeated if run.get("recover_repeated_reads") and eligible else None
        if current.get("read_recovery") != expected:
            raise ValueError(f"Unexpected read recovery feedback at step {turn}")
        successor = current.get("read_successor")
        attempts = successor["api_attempts"] if successor else 0
        if attempts not in (0, 1):
            raise ValueError(f"Too many automatic reads at step {turn}")
        page = None
        if compare_successor and eligible and not checked_successor and remaining_apis + attempts > 1:
            page = runner.repeated_read_successor(repeated, calls[0])
        if bool(successor) != bool(page and run.get("check_repeated_read_successor")):
            raise ValueError(f"Unexpected automatic read at step {turn}")
        if successor:
            index, = page["unread_after_full_page"]
            dispatched = calls[-1] if attempts else None
            if (successor["page_index"] != index
                    or dispatched and (
                        dispatched["method"] != "get"
                        or any(dispatched.get(key) != calls[0][key] for key in ("app", "api", "path", "scope"))
                        or runner.page_position(dispatched, docs) != (index, page["limit"])
                    )
                    or "items" in successor and (
                        not dispatched or dispatched.get("status") != 200
                        or dispatched.get("list_length") != successor["items"] or "output" not in successor
                    )):
                raise ValueError(f"Automatic read did not follow the observed query at step {turn}")
            checked_successor = True
            counts["automatic_successor_attempts"] += attempts
            counts["automatic_successors_returning_lists"] += "items" in successor
            counts["items_observed_on_automatic_successors"] += successor.get("items", 0)
            counts["actor_referenced_successor_list"] += any(
                "egab_next_page" in step["code"] for step in trace[turn:]
            )
        if eligible and first is None and (not compare_successor or page):
            first = turn, repeated
        counts["identical_successful_read_turns"] += repeated is not None
        in_repeat = repeated is not None
        episodes_repeated |= in_repeat
    native = read_trace(case / "experiments/outputs/run/tasks" / case.name / "logs/api_calls.jsonl")
    if dispatches != [(call["method"], call["url"]) for call in native]:
        raise ValueError(f"Native request log differs for {case}")
    counts["native_request_logs_audited"] += 1
    counts["tasks_with_identical_successful_reads"] += episodes_repeated
    if first:
        turn, event = first
        call, = runner.actor_cell_requests(trace[turn - 1]) if compare_successor else trace[turn - 1]["api_calls"]
        later = [c for step in trace[turn:] for c in step["api_calls"] if c.get("status") == 200]
        counts["next_turn_leaves_repeated_read"] += runner.repeated_read_event(
            trace[turn - 1], trace[turn], docs,
        ) is None
        if "page_index" in event and event["items"] >= event["page_limit"]:
            expected_position = event["page_index"] + 1, event["page_limit"]
            counts["tasks_reading_same_query_successor"] += any(
                candidate["method"] == "get"
                and all(candidate.get(k) == call[k] for k in ("app", "api", "path", "scope"))
                and runner.page_position(candidate, docs) == expected_position
                for candidate in later
            )
        counts["tasks_with_later_successful_write"] += any(runner.application_write(call, docs) for call in later)
    return first


def audit(data, control, treatment, driver=None):
    task_ids, scenarios, split_digest = load_split(data / "datasets/dev.txt")
    paths = {"control": control, "treatment": treatment}
    baseline, run = [read_json(path / "run.json") for path in paths.values()]
    match = tuple(key for key in MATCHED_SETTINGS if key != "api_base") + ("split", "mode", "guided", "reference")
    changed = [key for key in POLICIES if (baseline.get(key) or None) != (run.get(key) or None)]
    other_flags = ("review_on_page_gap", "merge_page_sizes", "reuse_observed_pages", "reuse_observed_details",
                   "repair_empty_action", "login_recovery", "write_recovery", "identity_check",
                   "batch_write_feedback", "omit_react_example", "compact_react_example")
    if (run["split"] != "dev" or run["mode"] != "react" or not run["guided"] or run["reference"]
            or any(run[key] != baseline[key] for key in match)
            or any(run.get(key) or baseline.get(key) for key in other_flags)
            or run["task_ids"] != task_ids or baseline["task_ids"] != task_ids
            or run["split_sha256"] != split_digest or run["data_version"] != (data / "version.txt").read_text().strip()
            or len(changed) != 1 or not run.get(changed[0])):
        raise ValueError("Expected complete matched Dev Guided ReAct runs with one added policy")
    policy = changed[0]
    read_policy = policy in ("recover_repeated_reads", "check_repeated_read_successor")
    fresh = policy == "repair_react_example"
    session = run.get("session_recovery") if policy == "session_recovery" else None
    shared_control = Path(run["model_replay"]).resolve() if not fresh else None
    control_session = baseline.get("session_recovery")
    session_swap = session and control_session
    if (fresh and (run["driver_sha256"] != baseline["driver_sha256"]
                   or run.get("model_replay") or baseline.get("model_replay"))
            or not (fresh or session_swap) and shared_control != control.resolve()
            or session_swap and (session != "tool" or control_session != "code"
                                  or baseline["driver_sha256"] != run["driver_sha256"]
                                  or Path(baseline["model_replay"]).resolve() != shared_control)):
        raise ValueError("Unexpected model replay for the specified comparison")
    if session or policy == "retry_session_binding" or read_policy:
        if driver is None or sha256(driver.read_bytes()).hexdigest() != run["driver_sha256"]:
            raise ValueError("Supply the frozen driver recorded by the run")
        spec = spec_from_file_location("appworld_session_driver", driver)
        runner = module_from_spec(spec)
        spec.loader.exec_module(runner)
        docs = runner.public_api_docs(data)

    rows = {arm: load_arm(path, "react", task_ids, "dev", split_digest) for arm, path in paths.items()}
    if any(set(scores) != set(task_ids) or any("error" in row for row in scores.values()) for scores in rows.values()):
        raise ValueError("Each arm must have a native grade on every official Dev task")
    counts = {arm: Counter() for arm in paths}
    matched_triggers = 0
    for task in task_ids:
        original, updated = [audit_case(path / task, rows[arm][task]) for arm, path in paths.items()]
        if read_json(control / task / "task.json") != read_json(treatment / task / "task.json"):
            raise ValueError(f"{task}: public task metadata differs")
        if not fresh:
            event = "compacted_failures" if policy == "compact_repeated_errors" else "kind"
            if read_policy:
                expected = [
                    audit_read_recovery(runner, paths[arm] / task, trace, docs, settings,
                                        policy == "check_repeated_read_successor", counts[arm])
                    for arm, trace, settings in zip(paths, (original, updated), (baseline, run))
                ]
                if expected[0] != expected[1]:
                    raise ValueError(f"{task}: first eligible repeated read differs")
                fork = expected[0][0] if expected[0] else None
            elif session:
                expected = [next(session_events(runner, trace, docs, session), None) for trace in (original, updated)]
                if expected[0] != expected[1]:
                    raise ValueError(f"{task}: first eligible authentication failure differs")
                for trace, mode in ((original, control_session), (updated, session)):
                    observed = [(i, step["session_recovery"]) for i, step in enumerate(trace)
                                if "session_recovery" in step]
                    if observed != (list(session_events(runner, trace, docs, mode)) if mode else []):
                        raise ValueError(f"{task}: session recovery did not follow the trigger rule")
                first = expected[0]
                fork = first[0] + 1 if first else None
                if first:
                    for arm, trace in zip(paths, (original, updated)):
                        session_recovery_counts(counts[arm], trace, first[0], first[1], docs)
            elif policy in EVIDENCE:
                fork = next((i + 1 for i, step in enumerate(updated) if step.get(EVIDENCE[policy])), None)
                if fork is not None and policy == "retry_session_binding":
                    binding = updated[fork - 1]["session_binding"] | {"kind": "missing_binding"}
                    for arm, trace in zip(paths, (original, updated)):
                        session_recovery_counts(counts[arm], trace, fork - 1, binding, docs)
                    counts["treatment"]["native_bound_at_first_repair"] += bool(binding.get("bound"))
            else:
                fork = next((i + 1 for i, step in enumerate(updated)
                             if step.get("execution_recovery", {}).get(event)), None)
            prefix = len(original) if fork is None else fork
            replayed = [bool(step.get("from_model_replay")) for step in updated]
            if ([normalize(step, policy) for step in original[:prefix]]
                    != [normalize(step, policy) for step in updated[:prefix]]
                    or not all(replayed[:prefix]) or any(replayed[prefix:])
                    or rows["treatment"][task]["new_model_calls"] != len(updated) - prefix
                    or (fork is None and (len(updated) != len(original)
                                          or read_json(control / task / "score.json")
                                          != read_json(treatment / task / "score.json")))
                    or (fork is not None and prefix >= len(updated))):
                raise ValueError(f"{task}: model or tool execution differed before the first intervention")
            if fork is not None:
                matched_triggers += 1
                for arm, trace in zip(paths, (original, updated)):
                    if prefix < len(trace):
                        counts[arm]["next_turn_changed_code"] += trace[prefix]["code"] != trace[prefix - 1]["code"]
                        if policy in EVIDENCE:
                            following = trace[prefix]
                            counts[arm]["next_cell_succeeded"] += (
                                bool(following["code"])
                                and not following["observation"].startswith("Execution failed.")
                            )
        for arm, trace in zip(paths, (original, updated)):
            counts[arm]["native_tests_passed"] += rows[arm][task]["tests_passed"]
            counts[arm]["unsubmitted_at_turn_limit"] += len(trace) == run["steps"] and not trace[-1]["complete"]
            counts[arm]["identical_failed_turns"] += sum(
                bool(after["code"]) and before["code"] == after["code"]
                and before["observation"] == after["observation"]
                and after["observation"].startswith("Execution failed. Traceback:")
                for before, after in zip(trace, trace[1:])
            )
            counts[arm]["compressed_turns"] += sum(
                bool(step.get("execution_recovery", {}).get("compacted_failures")) for step in trace
            )
            if policy in EVIDENCE:
                counts[arm]["feedback_turns"] += sum(bool(step.get(EVIDENCE[policy])) for step in trace)
            if policy == "observe_error_shape":
                counts[arm]["shape_error_turns"] += sum(map(is_shape_error, trace))
                counts[arm]["identical_shape_error_turns"] += sum(
                    before["code"] == after["code"] and before["observation"] == after["observation"]
                    and is_shape_error(after) for before, after in zip(trace, trace[1:])
                )
            elif policy == "observe_required_arguments":
                counts[arm]["http_422_turns"] += sum(
                    "\nException: Response status code is 422:\n" in step["observation"]
                    and step["observation"].startswith("Execution failed. Traceback:") for step in trace
                )
                counts[arm]["identical_http_422_turns"] += sum(
                    before["code"] == after["code"] and before["observation"] == after["observation"]
                    and "\nException: Response status code is 422:\n" in after["observation"]
                    and after["observation"].startswith("Execution failed. Traceback:")
                    for before, after in zip(trace, trace[1:])
                )
            elif policy == "retry_session_binding":
                for step in trace:
                    if "bound" in step.get("session_binding", {}):
                        audit_session_binding(step)
                        counts[arm]["native_binding_attempts"] += step["session_binding"]["api_attempts"]

    return {
        "model": run["model"],
        "policy": policy,
        **({"session_modes": {"control": control_session, "treatment": session}} if session else {}),
        "native_grades_audited": 2 * len(task_ids),
        "matched_first_interventions": None if fresh else matched_triggers,
        "arms": {arm: summarize(scores, task_ids, scenarios)[0] | {
            "diagnostics": dict(counts[arm]),
            "results_sha256": sha256((paths[arm] / "results.json").read_bytes()).hexdigest(),
        } for arm, scores in rows.items()},
        "paired_treatment_over_control": compare(rows["treatment"], rows["control"], scenarios, 10000, 42),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "treatment", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--driver", type=Path, help="Frozen benchmark driver for session or read recovery")
    args = parser.parse_args()
    report = audit(args.data, args.control, args.treatment, args.driver)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
