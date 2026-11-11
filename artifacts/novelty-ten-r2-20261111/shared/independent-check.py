"""Independently recount existing public receipts; no model or environment calls."""

import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def normalized(text):
    return " ".join(re.sub(r"^action:\s*", "", text.strip(), flags=re.I).lower().split())


def recount(repo):
    control = repo / "artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3"
    replication = repo / "artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1"
    async_counts = Counter()
    goal_counts = Counter()
    semantic_changes = []
    input_hashes = {}
    for campaign in (control, replication):
        for path in sorted((campaign / "run").glob("*--notice_*.json")):
            raw = path.read_bytes()
            data = json.loads(raw)
            input_hashes[str(path.relative_to(repo))] = hashlib.sha256(raw).hexdigest()
            async_counts["receipts"] += 1
            open_requests = set()
            for event in data["egab_events"]:
                kind = event["event"]
                if kind == "main_request":
                    async_counts["requests"] += 1
                    async_counts["overlapping_requests"] += bool(open_requests)
                    open_requests.add(event["request_id"])
                elif kind == "main_observation":
                    async_counts["observations"] += 1
                    async_counts["observations_in_flight"] += bool(open_requests)
                elif kind == "egab_reply":
                    async_counts["replies"] += 1
                    request_id = event.get("request_id")
                    if request_id not in open_requests:
                        async_counts["replies_without_new_request"] += 1
                        async_counts["unrequested_reply_status_" + event["reply"]["status"]] += 1
                    open_requests.discard(request_id)
            async_counts["unclosed_requests"] += len(open_requests)
            async_counts["historical_helper_calls"] += data["egab_report"]["model_calls"]
            if campaign != control or data["row"]["arm"] != "notice_absent":
                continue
            goal_counts["receipts"] += 1
            records = data["actor_prompt_records"]
            actor = [call for call in data["model_calls"] if call["role"] == "actor"]
            assert len(actor) == len(records), path
            goal = next(line for line in data["initial_observation"].splitlines()
                        if line.startswith("Your task is to:"))
            goal_counts["actor_calls"] += len(actor)
            goal_counts["actual_prompts_with_complete_task"] += sum(goal in call["prompt"] for call in actor)
            goal_counts["native_prompts_with_complete_task"] += sum(goal in r["native_prompt"] for r in records)
            boundaries = [r["public_steps_before"] for r in records]
            assert boundaries == sorted(boundaries)
            changed = False
            for step, event in enumerate(data["trace"]):
                call_index = bisect_right(boundaries, step) - 1
                assert call_index >= 0
                proposed = normalized(actor[call_index]["raw_response"].splitlines()[0])
                executed = normalized(event["action"])
                goal_counts["environment_steps"] += 1
                if proposed != executed:
                    goal_counts["text_differences_not_error_labels"] += 1
                    changed = True
                if re.match(r"^(put|place|move)\s", proposed) and executed.startswith("heat "):
                    semantic_changes.append({"receipt": path.name, "environment_step_0based": step,
                                             "proposal": proposed, "executed": executed})
            goal_counts["receipts_with_text_difference"] += changed
    return {"kind": "independent_read_only_recount", "asynchronous": dict(async_counts),
            "goal_visibility_and_execution": dict(goal_counts),
            "placement_to_heat": semantic_changes, "input_hashes": input_hashes,
            "new_model_calls": 0, "environment_calls": 0,
            "limits": ["Text differences include valid macros and aliases; no overall semantic error rate.",
                       "No counterfactual recovery or new task performance is measured.",
                       "The reused tasks do not become independent samples through repeated audit."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = recount(args.repo.resolve())
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key != "input_hashes"}, ensure_ascii=False))
