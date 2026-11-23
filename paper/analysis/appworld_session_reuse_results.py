#!/usr/bin/env python3
"""Audit session reuse against a matched Guided ReAct run on an official split."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize


SESSION_REUSED = "session_token_reused"
EXECUTION_METADATA = {
    "api_base", "driver_sha256", "jobs", "model_replay", "out", "progress",
    "prompt", "replay_only", "resume", "root", "reuse_read_session",
}
MODEL_REPLY = ("code", "response", "usage", "finish_reason", "discarded_history_pairs")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def audit_episode(case, row, run, supervisor, runner, docs):
    trace = audit_case(case, row)
    native_case = case / "experiments/outputs/run/tasks" / case.name
    native = read_trace(native_case / "logs/api_calls.jsonl")
    if (len(trace) > run["steps"]
            or (native_case / "version/data.txt").read_text().strip() != run["data_version"]
            or (native_case / "version/code.txt").read_text().strip() != "0.1.3.post1"):
        raise ValueError(f"Unexpected AppWorld version or episode budget at {case}")

    counts = Counter(native_request_logs_audited=1, session_reused_reads=0, successful_reused_reads=0)
    remaining, offset = run["apis"], 0
    requests = []
    signed_in = set()
    first_reuse = None
    for turn, step in enumerate(trace, 1):
        attempts = step["api_calls"]
        remaining -= len(attempts)
        binding_attempts = step.get("session_binding", {}).get("api_attempts", 0)
        if not 0 <= binding_attempts <= len(attempts):
            raise ValueError(f"Invalid session binding accounting at {case}, turn {turn}")
        actor_dispatches = sum(call.get("exception") != "NumRequestsLimitError"
                               for call in attempts[:len(attempts) - binding_attempts])
        dispatched = [call for call in attempts if call.get("exception") != "NumRequestsLimitError"]
        counts["session_reuses_rejected_by_cell_limit"] += sum(
            call.get(SESSION_REUSED) is True and call.get("exception") == "NumRequestsLimitError"
            for call in attempts
        )
        if (step["step"] != turn or step.get("from_reference") or step.get("pending")
                or step["remaining_apis"] != remaining or remaining < 0
                or len(dispatched) > run["step_apis"]
                or step["usage"]["completion_tokens"] > run["output_tokens"]):
            raise ValueError(f"Unexpected tool, model or episode budget at {case}, turn {turn}")
        current = native[offset:offset + len(dispatched)]
        if ([(call["method"], call["path"]) for call in dispatched]
                != [(request["method"], request["url"]) for request in current]):
            raise ValueError(f"Native request log differs at {case}, turn {turn}")
        requests.append(current)
        for index, (call, request) in enumerate(zip(dispatched, current)):
            app, endpoint = call.get("app"), call.get("api")
            ok = 200 <= call.get("status", 0) < 300
            if index < actor_dispatches and endpoint in ("login", "logout"):
                signed_in.discard(app)
                field = runner.login_profile_field(docs, app) if endpoint == "login" else None
                username = request["data"].get("username")
                if field and call.get("status") == 200 and isinstance(username, str) and username == supervisor[field]:
                    signed_in.add(app)
            if SESSION_REUSED not in call:
                continue
            key = (app, endpoint)
            token = request["data"].get("access_token")
            if (call[SESSION_REUSED] is not True or not run.get("reuse_read_session") or index >= actor_dispatches
                    or app not in signed_in or call["method"] != "get" or not runner.read_requires_session(key, docs)
                    or not isinstance(token, str) or not token):
                raise ValueError(f"Read did not reuse a documented current-user session at {case}, turn {turn}")
            if first_reuse is None:
                first_reuse = turn - 1, index
            counts["session_reused_reads"] += 1
            counts["successful_reused_reads"] += ok
        offset += len(current)
    replayed = [bool(step.get("from_model_replay")) for step in trace]
    replay_count = sum(replayed)
    if (offset != len(native) or replayed != [True] * replay_count + [False] * (len(trace) - replay_count)
            or row["new_model_calls"] != len(trace) - replay_count
            or (counts["session_reuses_rejected_by_cell_limit"] and not run.get("reuse_read_session"))
            or sum(SESSION_REUSED in call for step in trace for call in step["api_calls"])
            != counts["session_reused_reads"] + counts["session_reuses_rejected_by_cell_limit"]):
        raise ValueError(f"Native requests or replay accounting differs at {case}")
    counts["native_dispatches"] = offset
    counts["replayed_model_calls"] = replay_count
    counts["affected_tasks"] = first_reuse is not None
    counts["tasks_with_successful_reused_read"] = counts["successful_reused_reads"] > 0
    counts["unsubmitted_at_turn_limit"] = len(trace) == run["steps"] and not trace[-1]["complete"]
    return trace, requests, first_reuse, counts


def audit_pair(case, original, updated, old_score, new_score):
    control, old_requests, _, _ = original
    treatment, new_requests, first_reuse, counts = updated
    prefix = first_reuse[0] if first_reuse is not None else len(treatment)
    normalized = [{k: v for k, v in step.items() if k != "from_model_replay"} for step in control[:prefix]]
    updated_prefix = [{k: v for k, v in step.items() if k != "from_model_replay"} for step in treatment[:prefix]]
    if (normalized != updated_prefix or old_requests[:prefix] != new_requests[:prefix]
            or counts["replayed_model_calls"] < prefix + (first_reuse is not None)):
        raise ValueError(f"Execution or replay differs before the first reused session at {case}")
    if first_reuse is None:
        if len(control) != len(treatment) or old_score != new_score:
            raise ValueError(f"Unexposed task changed at {case}")
        return

    turn, index = first_reuse
    replayed = counts["replayed_model_calls"]
    if (replayed > len(control) or index >= len(old_requests[turn])
            or any(control[i].get(key) != treatment[i].get(key)
                   for i in range(turn, replayed) for key in MODEL_REPLY)
            or old_requests[turn][:index] != new_requests[turn][:index]):
        raise ValueError(f"Execution differs before the triggering read at {case}, turn {turn + 1}")
    previous, current = old_requests[turn][index], new_requests[turn][index]
    if (previous["method"] != current["method"] or previous["url"] != current["url"]
            or "access_token" in previous["data"]
            or previous["data"] != {key: value for key, value in current["data"].items() if key != "access_token"}):
        raise ValueError(f"The triggering read changed more than its session token at {case}, turn {turn + 1}")


def audit(data, control, treatment, driver):
    paths = {"control": control, "treatment": treatment}
    manifests = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    original, updated = manifests.values()
    split = updated["split"]
    task_ids, scenarios, split_digest = load_split(data / "datasets" / f"{split}.txt")
    settings = set(original) | set(updated)
    if (not updated.get("reuse_read_session") or original.get("reuse_read_session")
            or updated.get("mode") != "react" or not updated.get("guided") or updated.get("reference")
            or original["task_ids"] != task_ids or updated["task_ids"] != task_ids
            or updated["split_sha256"] != split_digest
            or updated["data_version"] != (data / "version.txt").read_text().strip()
            or Path(updated.get("model_replay") or "").resolve() != control.resolve()
            or any((original.get(key) or None) != (updated.get(key) or None)
                   for key in settings - EXECUTION_METADATA)
            or digest(driver) != updated["driver_sha256"]):
        raise ValueError("Expected complete matched Guided ReAct runs and the frozen session reuse driver")

    spec = spec_from_file_location("appworld_session_reuse_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)
    scores = {arm: load_arm(path, "react", task_ids, split, split_digest) for arm, path in paths.items()}
    if any(set(rows) != set(task_ids) or any("error" in row for row in rows.values()) for rows in scores.values()):
        raise ValueError("Each arm must have a native grade for every official task")
    counts = {arm: Counter() for arm in paths}
    for task_id in task_ids:
        old_task, new_task = [read_json(path / task_id / "task.json") for path in paths.values()]
        if old_task != new_task:
            raise ValueError(f"Public task metadata differs for {task_id}")
        episodes = []
        for arm, path in paths.items():
            episode = audit_episode(path / task_id, scores[arm][task_id], manifests[arm],
                                    old_task["supervisor"], runner, docs)
            counts[arm].update(episode[-1])
            episodes.append(episode)
        old_score, new_score = [read_json(path / task_id / "score.json") for path in paths.values()]
        audit_pair(task_id, *episodes, old_score, new_score)
    return {
        "split": split, "model": updated["model"], "policy": "reuse_read_session",
        "budget_limits": {key: updated[key] for key in ("steps", "apis", "step_apis", "output_tokens")},
        "native_grades_audited": 2 * len(task_ids),
        "matched_first_interventions": counts["treatment"]["affected_tasks"],
        "arms": {arm: summarize(rows, task_ids, scenarios)[0] | {
            "diagnostics": dict(counts[arm]), "run_sha256": digest(paths[arm] / "run.json"),
            "results_sha256": digest(paths[arm] / "results.json"),
        } for arm, rows in scores.items()},
        "paired_treatment_over_control": compare(scores["treatment"], scores["control"], scenarios, 10_000, 42),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "treatment", "driver", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.data, args.control, args.treatment, args.driver)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
