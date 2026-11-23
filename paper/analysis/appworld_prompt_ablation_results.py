#!/usr/bin/env python3
"""Audit changes to the worked ReAct example on the complete AppWorld Dev split."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_split, read_json, summarize
from appworld_login_recovery_results import load_run


OFFICIAL_PROMPT = "c41f7852217d46586047a38f68e88b827cb9dcbe624e9651f9db8301547a534b"
OFFICIAL_DEV = "9fa976589300ea8905708257144d801d1604b06d85fb0181e381df8a3ba85001"
EXAMPLE_NOTE = (
    "- Remember that the email addresses, access tokens and variables "
    "(e.g. spotify_password) in the example above are not valid anymore."
)
EMPTY_SESSION_NOTE = "- The live Python session starts with no task variables."
COSTS = ("model_calls", "prompt_tokens", "completion_tokens", "api_attempts")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load_driver(path, arm, settings):
    driver = path.parents[2] / "frozen/benchmark_appworld_agent.py"
    if digest(driver) != settings["driver_sha256"]:
        raise ValueError(f"Frozen runner differs from the {arm} run manifest")
    spec = spec_from_file_location(f"appworld_omission_{arm}", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    return runner, digest(driver.with_name("appworld_chat.py"))


def check_prompt(full, short, case, variant):
    introduction, marker, _ = full[0]["content"].partition(" Let's start with the task\n")
    if not marker or sum(m["role"] == "assistant" for m in full) != 10 or short[-1] != full[-1]:
        raise ValueError(f"The rendered prompt has another change at {case}")
    if variant == "omit":
        valid = (
            [m["role"] for m in short] == ["user"] * 3
            and short[0]["content"].rstrip("\n") == introduction.rstrip("\n")
            and EXAMPLE_NOTE in full[-2]["content"]
            and short[-2]["content"] == full[-2]["content"].replace(EXAMPLE_NOTE, EMPTY_SESSION_NOTE, 1)
        )
    else:
        valid = (
            [m["role"] for m in short] == ["user"] + ["assistant", "user"] * 5 + ["user", "user"]
            and short[0]["content"].startswith(introduction + "\n\nExample task: ")
            and short[-2] == full[-2]
        )
    if not valid:
        raise ValueError(f"The rendered prompt has another change at {case}")


def audit_episode(case, row, settings):
    trace = audit_case(case, row)
    native_case = case / "experiments/outputs/run/tasks" / case.name
    native_calls = read_trace(native_case / "logs/api_calls.jsonl")
    if ((native_case / "version/data.txt").read_text().strip() != settings["data_version"]
            or (native_case / "version/code.txt").read_text().strip() != "0.1.3.post1"
            or not (native_case / "dbs/model_hashes.json").is_file()):
        raise ValueError(f"Missing or mismatched recorded AppWorld state at {case}")
    dispatched = []
    remaining = settings["apis"]
    replay_turns = 0
    for turn, step in enumerate(trace, 1):
        attempts = step["api_calls"]
        remaining -= len(attempts)
        native = [(call["method"], call["path"]) for call in attempts
                  if call.get("exception") != "NumRequestsLimitError"]
        if (step["from_reference"] or step.get("pending") or step.get("verification")
                or step["step"] != turn or step["remaining_apis"] != remaining or remaining < 0
                or len(native) > settings["step_apis"]
                or step["usage"]["completion_tokens"] > settings["output_tokens"]):
            raise ValueError(f"Unexpected turn, policy or budget at {case}, turn {turn}")
        dispatched.extend(native)
        if step.get("from_model_replay"):
            if replay_turns + 1 != turn:
                raise ValueError(f"Model replay resumed after a live turn at {case}")
            replay_turns += 1
    if (row["new_model_calls"] + replay_turns != len(trace) or len(trace) > settings["steps"]
            or row["reviewed"] or row["reused_api_calls"] or row["probe_api_calls"]
            or dispatched != [(call["method"], call["url"]) for call in native_calls]):
        raise ValueError(f"Native request log or model call accounting differs at {case}")
    if replay_turns:
        source = settings.get("model_replay")
        if not source:
            raise ValueError(f"Missing archived model replay source at {case}")
        original = read_trace(Path(source) / case.name / "trajectory.jsonl")[:replay_turns]
        fields = ("code", "response", "usage", "finish_reason", "discarded_history_pairs")
        if len(original) != replay_turns or any(
            step.get(key) != saved.get(key) for step, saved in zip(trace, original) for key in fields
        ):
            raise ValueError(f"Replayed model replies differ from their source at {case}")
    return Counter(
        native_request_logs_audited=1, native_dispatches=len(dispatched), replayed_model_calls=replay_turns,
        first_turn_prompt_tokens=trace[0]["usage"]["prompt_tokens"],
        truncated_generations=sum(step["finish_reason"] == "length" for step in trace),
        turns_without_code=sum(not step["code"] for step in trace),
        submitted=bool(row["complete"]), unsubmitted_at_turn_cap=not row["complete"] and len(trace) == settings["steps"],
        native_bindings=sum(bool(step.get("session_binding", {}).get("bound")) for step in trace),
    )


def audit(data, control, treatment, variant="omit"):
    flag = {"omit": "omit_react_example", "compact": "compact_react_example"}[variant]
    treatment_arm = "without_example" if variant == "omit" else "compact_example"
    paths = {"with_example": control.resolve(), treatment_arm: treatment.resolve()}
    settings = {arm: read_json(path / "run.json") for arm, path in paths.items()}
    full, short = settings.values()
    task_ids, scenarios, split_digest = load_split(data / "datasets/dev.txt")
    differences = {key for key in full.keys() | short.keys() if full.get(key) != short.get(key)}
    allowed = {"out", "effective_prompt_sha256", flag}
    if full.get("model_replay"):
        allowed.update(("driver_sha256", "model_replay"))
        allowed.update(key for key in ("observe_error_shape", "observe_required_arguments")
                       if not full.get(key) and not short.get(key))
    if variant == "compact":
        allowed.add("driver_sha256")
        allowed.update(key for key in ("recover_repeated_reads", "check_repeated_read_successor")
                       if not full.get(key) and not short.get(key))
    if differences - allowed:
        raise ValueError(f"Unexpected run setting differences: {sorted(differences - allowed)}")
    if (split_digest != OFFICIAL_DEV or full["split_sha256"] != split_digest
            or full["data_version"] != (data / "version.txt").read_text().strip()
            or full["task_ids"] != task_ids or full["split"] != "dev" or full["mode"] != "react"
            or not full["guided"] or full["reference"] or full.get("repair_react_example")
            or full.get("omit_react_example") or full.get("compact_react_example")
            or short.get(flag) is not True or short.get("model_replay")
            or (variant == "compact" and full.get("model_replay"))):
        raise ValueError("Expected a complete Dev Guided ReAct baseline and a fresh prompt ablation")

    runners = {arm: load_driver(path, arm, settings[arm]) for arm, path in paths.items()}
    control_driver, control_chat = runners["with_example"]
    treatment_driver, treatment_chat = runners[treatment_arm]
    service = {arm: digest(path.parents[1] / "service.txt") for arm, path in paths.items()}
    if control_chat != treatment_chat or len(set(service.values())) != 1:
        raise ValueError("Model chat client or serving record differs between arms")
    template = Path(full["prompt"]).read_text(encoding="utf-8")
    shorter = getattr(treatment_driver, flag)(template)
    prompt_hash = sha256(template.encode()).hexdigest()
    effective_hash = sha256(shorter.encode()).hexdigest()
    if (prompt_hash != full["prompt_sha256"] or prompt_hash != OFFICIAL_PROMPT
            or full.get("effective_prompt_sha256", prompt_hash) != prompt_hash
            or effective_hash != short["effective_prompt_sha256"]):
        raise ValueError("The prompt template differs from the frozen run")

    docs = control_driver.public_api_docs(data)
    if docs != treatment_driver.public_api_docs(data):
        raise ValueError("Public API docs differ between drivers")
    results = {arm: load_run(path, task_ids) for arm, path in paths.items()}
    counts = {arm: Counter() for arm in paths}
    for task_id in task_ids:
        task, treatment_task = [read_json(path / task_id / "task.json") for path in paths.values()]
        if task != treatment_task:
            raise ValueError(f"Public task differs for {task_id}")
        prompt = control_driver.prompt_messages(template, task, docs)
        if prompt != treatment_driver.prompt_messages(template, task, docs):
            raise ValueError(f"The frozen runners render different original prompts for {task_id}")
        check_prompt(prompt, treatment_driver.prompt_messages(shorter, task, docs), task_id, variant)
        for arm, path in paths.items():
            counts[arm].update(audit_episode(path / task_id, results[arm][task_id], settings[arm]))
    arms = {arm: summarize(rows, task_ids, scenarios)[0] | {
        "diagnostics": dict(counts[arm]), "run_sha256": digest(paths[arm] / "run.json"),
        "results_sha256": digest(paths[arm] / "results.json"),
    } for arm, rows in results.items()}
    delta = {metric: arms[treatment_arm][metric]["total"] - arms["with_example"][metric]["total"]
             for metric in COSTS}
    paired = compare(results[treatment_arm], results["with_example"], scenarios, 10_000, 42)
    return {
        "split": "dev", "model": full["model"], "native_grades_audited": 2 * len(task_ids),
        "rendered_prompt_pairs_audited": len(task_ids), "scenario_count": len(scenarios),
        "control_used_archived_replies": bool(counts["with_example"]["replayed_model_calls"]),
        "prompt": {"original_sha256": prompt_hash,
                   ("omitted_sha256" if variant == "omit" else "compact_sha256"): effective_hash,
                   "original_bytes": len(template.encode()),
                   ("omitted_bytes" if variant == "omit" else "compact_bytes"): len(shorter.encode()),
                   "worked_assistant_messages_removed": 10 if variant == "omit" else 5,
                   "example_note_replaced": variant == "omit"},
        "driver_sha256": {arm: run["driver_sha256"] for arm, run in settings.items()},
        "chat_sha256": control_chat, "service_sha256": service["with_example"],
        "arms": arms,
        ("without_minus_with_total_cost" if variant == "omit" else "compact_minus_full_total_cost"): delta,
        ("paired_without_vs_with" if variant == "omit" else "paired_compact_vs_full"): paired,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "control", "treatment", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--variant", choices=("omit", "compact"), default="omit")
    args = parser.parse_args()
    result = audit(args.data, args.control, args.treatment, args.variant)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
