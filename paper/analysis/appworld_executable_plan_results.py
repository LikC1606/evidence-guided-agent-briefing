#!/usr/bin/env python3
"""Verify native scores, the shared hold, and evidence across executable-plan arms."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_audit import read_trace
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize


SETTINGS = (
    "model", "api_base", "image", "data_version", "prompt_sha256", "split_sha256",
    "seed", "steps", "apis", "step_apis", "output_tokens", "guided", "thinking",
    "mode", "review_on_page_gap", "repair_empty_action", "reference",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def plan_steps(trace):
    return [step for step in trace if "action_plan" in step]


def without_replay(step):
    return {key: value for key, value in step.items() if key != "from_model_replay"}


def audit_episode(case, row, config, policy):
    trace = read_trace(case / "trajectory.jsonl")
    score = read_json(case / "score.json")
    location = str(case)
    require(row == read_json(case / "summary.json")
            and all(row[key] == score[key] for key in ("task_id", "success", "tests_passed", "tests"))
            and 0 <= score["tests_passed"] <= score["tests"]
            and score["success"] == (score["tests_passed"] == score["tests"] > 0), f"Native grade differs: {location}")
    reviews = []
    states = Counter()
    steps = plan_steps(trace)
    require(len(steps) <= (2 if config.get("repair_action_plan") else 1), f"Exceeded plan attempts: {location}")
    for step in steps:
        plan = step["action_plan"]
        status = plan["status"]
        states[status] += 1
        if plan.get("repair"):
            states["repair_turns"] += 1
        if "inputs" in plan:
            states["materialized"] += 1
            payload = [(call["endpoint"].split("."), call["arguments"]) for call in plan["calls"]]
            require(plan["evidence_sha256"] == digest(plan["inputs"])
                    and plan["calls_sha256"] == digest(payload), f"Packet digest differs: {location}")
            states["repair_materialized"] += int(bool(plan.get("repair")))
        if review := plan.get("review"):
            require(policy == "review", f"Review call in {policy}: {location}")
            reviews.append(review["usage"])
            states["review_approved" if review["approved"] else "review_rejected"] += 1
        applied = plan.get("apply_api_calls", [])
        if applied:
            require(step["api_calls"][-len(applied):] == applied, f"Apply calls are not a suffix: {location}")
        if policy != "execute" and not plan.get("review", {}).get("approved"):
            require(not applied, f"Applied a plan outside its policy: {location}")
    require(len(reviews) == row.get("plan_review_calls", 0), f"Incorrect reviewer count: {location}")
    if policy != "baseline":
        require(row["actor_calls"] == len(trace) and row["reviewer_calls"] == len(reviews),
                f"Actor or verifier count differs: {location}")
        # The initial study did not increment the summary's rejection counter.
        states["rejection_counter_mismatches"] += int(row["reviewer_rejections"] != states["review_rejected"])
    live_calls = sum(not (step["from_reference"] or step.get("from_model_replay")) for step in trace)
    require(len(trace) + len(reviews) == row["model_calls"] <= config["steps"]
            and live_calls + len(reviews) == row["new_model_calls"]
            and sum(len(step["api_calls"]) for step in trace) == row["api_calls"] <= config["apis"]
            and config["apis"] - trace[-1]["remaining_apis"] == row["api_calls"]
            and row["complete"] == trace[-1]["complete"]
            and all(row[key] == sum(usage[key] for usage in [*(s["usage"] for s in trace), *reviews])
                    for key in ("prompt_tokens", "completion_tokens")), f"Budget mismatch: {location}")
    return trace, states


def compare_steps(source, candidate, name, task_id):
    hold = next((i for i, step in enumerate(source) if step.get("pending")), None)
    end = len(source) if hold is None else hold + 1
    require(len(candidate) >= end and
            all(without_replay(a) == without_replay(b) for a, b in zip(source[:end], candidate[:end])),
            f"{name} diverges at or before the first hold for {task_id}")
    if hold is None:
        require(len(candidate) == len(source), f"{name} adds turns without a hold for {task_id}")
    return hold is not None


def compare_evidence(source, candidate, name, task_id):
    left, right = plan_steps(source), plan_steps(candidate)
    require(len(left) == len(right), f"{name} plan count differs for {task_id}")
    for base, control in zip(left, right):
        require(base["step"] == control["step"] and control.get("from_model_replay")
                and all(base[key] == control[key] for key in ("response", "usage", "plan_prompt_sha256")),
                f"{name} did not replay the plan for {task_id}")
        for key in ("prepare_error", "repair_requested", "repair", "evidence_sha256", "calls_sha256"):
            require(base["action_plan"].get(key) == control["action_plan"].get(key),
                    f"{name} changes {key} for {task_id}")
        for_plan = len(base["api_calls"]) - len(base["action_plan"].get("apply_api_calls", []))
        control_reads = len(control["api_calls"]) - len(control["action_plan"].get("apply_api_calls", []))
        require(base["api_calls"][:for_plan] == control["api_calls"][:control_reads],
                f"{name} uses different preparation tool calls for {task_id}")


def review_followthrough(source, candidate, task_id):
    counts = Counter()
    for i, step in enumerate(candidate):
        plan = step.get("action_plan", {})
        if not plan.get("review", {}).get("approved"):
            continue
        executed = source[i]
        require(step["api_calls"] == executed["api_calls"] and step["complete"] == executed["complete"]
                and step["plan_observation"] == executed["plan_observation"],
                f"An approved plan differs from execution for {task_id}")
        if step["complete"]:
            counts["terminal_approvals"] += 1
        elif i + 1 == len(candidate):
            counts["approvals_without_another_actor_turn"] += 1
        elif candidate[i + 1].get("from_model_replay"):
            require(i + 1 < len(source) and all(candidate[i + 1][key] == source[i + 1][key]
                    for key in ("response", "usage", "finish_reason")), f"Actor reply differs for {task_id}")
            counts["actor_reply_replayed_after_approval"] += 1
        else:
            counts["actor_reply_generated_after_approval"] += 1
    return counts


def execution_reach(held, trace):
    steps = plan_steps(trace)
    if any("inputs" in step["action_plan"] for step in steps):
        return "prepared"
    if steps:
        return "attempted_without_preparing"
    return "held_without_attempt" if held else "no_hold"


def audit(run, model, split, *, require_controls=False):
    parent = run / model / split
    execute = read_json(parent / "execute" / "run.json")
    paths = {"baseline": Path(execute["model_replay"]), "execute": parent / "execute"}
    for name in ("redraft", "review"):
        if require_controls or (parent / name).exists():
            require((parent / name).is_dir(), f"Missing required control {name}: {parent}")
            paths[name] = parent / name
    root = Path(execute["root"])
    task_ids, scenarios, split_hash = load_split(root / "data" / "datasets" / f"{split}.txt")
    rows, traces, totals, metrics = {}, {}, {}, {}
    for name, path in paths.items():
        config = read_json(path / "run.json")
        require(config["task_ids"] == task_ids and config["split_sha256"] == split_hash,
                f"Incomplete or modified official split: {path}")
        require(all(config[key] == execute[key] for key in SETTINGS), f"Run settings differ: {path}")
        if name != "baseline":
            exit_file = path.with_suffix(".exit")
            require(config["action_plan"] == name
                    and config["action_plan_sha256"] == execute["action_plan_sha256"]
                    and config["driver_sha256"] == execute["driver_sha256"]
                    and config.get("repair_action_plan") == execute.get("repair_action_plan")
                    and (name == "execute" or Path(config["model_replay"]) == paths["execute"])
                    and exit_file.is_file() and exit_file.read_text().strip() == "0",
                    f"Plan settings differ or run did not finish: {path}")
        rows[name] = load_arm(path, config["mode"], task_ids, split, split_hash)
        require(set(rows[name]) == set(task_ids)
                and all("error" not in row for row in rows[name].values()), f"Incomplete native grades: {path}")
        totals[name] = Counter()
        traces[name] = {}
        for task in task_ids:
            traces[name][task], counts = audit_episode(path / task, rows[name][task], config, name)
            totals[name].update(counts)
        metrics[name] = summarize(rows[name], task_ids, scenarios)[0]

    held = 0
    reach = Counter()
    comparison_strata = {name: {} for name in paths if name != "execute"}
    approval_replay = Counter()
    for task in task_ids:
        base = traces["baseline"][task]
        execute_trace = traces["execute"][task]
        did_hold = compare_steps(base, execute_trace, "execute", task)
        held += did_hold
        stratum = execution_reach(did_hold, execute_trace)
        reach[stratum] += 1
        for name in list(paths)[1:]:
            candidate = traces[name][task]
            require(rows["baseline"][task]["fork_sha256"] == rows[name][task]["fork_sha256"],
                    f"{name} fork digest differs for {task}")
            if name != "execute":
                compare_steps(base, candidate, name, task)
                compare_evidence(execute_trace, candidate, name, task)
            require(did_hold or rows["baseline"][task]["success"] == rows[name][task]["success"],
                    f"{name} changes success without a hold for {task}")
            if name == "review":
                approval_replay.update(review_followthrough(execute_trace, candidate, task))
        success = rows["execute"][task]["success"]
        for name, strata in comparison_strata.items():
            delta = int(success) - int(rows[name][task]["success"])
            strata.setdefault(stratum, Counter())[{1: "wins", 0: "ties", -1: "losses"}[delta]] += 1
    return {
        "model": model, "split": split, "native_grades_audited": len(task_ids) * len(paths),
        "first_holds": held, "sources": {name: str(path) for name, path in paths.items()},
        "result_hashes": {name: sha256((path / "results.json").read_bytes()).hexdigest()
                          for name, path in paths.items()},
        "metrics": metrics, "plan_events": totals,
        "execution_reach": reach, "approval_replay": approval_replay,
        "execute_comparisons_by_reach": comparison_strata,
        "execute_comparisons": {name: compare(rows["execute"], rows[name], scenarios, 10_000, 20261119)
                                for name in paths if name != "execute"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--split", choices=("dev", "test_normal", "test_challenge"), default="dev")
    parser.add_argument("--require-controls", action="store_true", help="Require both redraft and independent review")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.run, args.model, args.split, require_controls=args.require_controls)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
