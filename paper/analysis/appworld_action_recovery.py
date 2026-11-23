#!/usr/bin/env python3
"""Audit empty-action recovery on a complete official AppWorld split."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_split, read_json, summarize
from appworld_commit_results import MATCHED_SETTINGS


def audit(control, treatment, driver):
    base, run = (read_json(path / "run.json") for path in (control, treatment))
    split = run["split"]
    data = Path(run["root"]) / "data"
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    live_control = bool(run.get("resume_at_empty_action"))
    if base["mode"] == "commit-page-check-receipt":
        run_metadata = {"api_base", "driver_sha256", "jobs", "out", "progress",
                        "repair_empty_action", "prefill_empty_action", "resume_at_empty_action", "model_replay"}
        settings = (set(base) | set(run)) - run_metadata
        matched = all((base.get(key) or None) == (run.get(key) or None) for key in settings)
    else:
        matched = (
            base["mode"] == "commit-pagination"
            and all(base[key] == run[key] for key in MATCHED_SETTINGS + ("reference", "split", "mode", "guided"))
            and all(cfg["merge_page_sizes"] for cfg in (base, run))
            and not base.get("reuse_observed_pages") and run["reuse_observed_pages"]
        )
    if (not matched or not base["guided"]
            or any(not cfg["review_on_page_gap"] or cfg["split_sha256"] != digest or cfg["task_ids"] != ids
                   or cfg["smoke"] or cfg.get("task_id") or cfg.get("page_cursors") or cfg.get("write_recovery")
                   for cfg in (base, run))
            or base.get("repair_empty_action") or base.get("resume_at_empty_action")
            or bool(run["repair_empty_action"]) == live_control
            or base.get("model_replay") or run.get("replay_only")
            or Path(run["model_replay"]).resolve() != control.resolve()
            or sha256(driver.read_bytes()).hexdigest() != run["driver_sha256"]):
        raise ValueError("Expected an official pagination run and its matched empty-action recovery arm")

    control_data, treatment_data = (read_json(path / "results.json") for path in (control, treatment))
    if any([row["task_id"] for row in arm] != ids or any("error" in row for row in arm)
           for arm in (control_data, treatment_data)):
        raise ValueError("Both runs must have a native grade for every task")
    count_key = "live_control_empty_actions" if live_control else "repair_turns"
    metrics = dict(eligible_episodes=0, baseline_empty_actions=0,
                   returned_cell_on_next_turn=0, episodes_resuming=0, live_model_calls=0)
    metrics[count_key] = 0
    ignored = {"from_model_replay", "native_dispatches", "reused_observed_pages"}

    def comparable(trace):
        return [{k: v for k, v in row.items() if k not in ignored} for row in trace]

    for original, candidate in zip(control_data, treatment_data, strict=True):
        task_id = original["task_id"]
        saved = audit_case(control / task_id, original)
        trace = audit_case(treatment / task_id, candidate)
        empty = [i for i, step in enumerate(saved) if not step["code"]]
        boundary = empty[0] if empty else len(saved)
        empty_actions = [i for i, step in enumerate(trace) if not step["code"]]
        repairs = [i for i, step in enumerate(trace) if step.get("empty_action")]
        if (comparable(saved[:boundary]) != comparable(trace[:boundary])
                or repairs != ([] if live_control else empty_actions)
                or candidate["new_model_calls"] != sum(not step["from_reference"]
                                                       and not step.get("from_model_replay") for step in trace)
                or candidate["new_model_calls"] != (len(trace) - boundary - 1 if empty else 0)):
            raise ValueError(f"{task_id}: the treatment did not match the control up to the repair boundary")
        if empty:
            if (not empty_actions or empty_actions[0] != boundary
                    or any(saved[boundary][key] != trace[boundary][key]
                           for key in ("code", "response", "usage", "finish_reason", "from_reference"))
                    or (live_control and comparable(saved[boundary:boundary + 1])
                        != comparable(trace[boundary:boundary + 1]))):
                raise ValueError(f"{task_id}: the trigger response differs")
        elif (len(trace) != len(saved) or any(candidate[key] != original[key] for key in
                ("success", "tests_passed", "tests", "complete"))):
            raise ValueError(f"{task_id}: outcome changed without a repair")

        if len(trace) > run["steps"]:
            raise ValueError(f"{task_id}: model turn limit exceeded")
        remaining = run["apis"]
        previous_empty = False
        for step in trace:
            attempts = step["api_calls"]
            remaining -= len(attempts)
            allowed = sum(call.get("exception") != "NumRequestsLimitError" for call in attempts)
            if (remaining < 0 or allowed > run["step_apis"]
                    or step["usage"]["completion_tokens"] > run["output_tokens"]
                    or step.get("empty_action") and (attempts or step["complete"])
                    or not step.get("pending") and remaining != step["remaining_apis"]
                    or bool(step.get("prefilled_code")) != (bool(run.get("prefill_empty_action")) and previous_empty)):
                raise ValueError(f"{task_id}: incorrect bookkeeping at turn {step['step']}")
            previous_empty = bool(step.get("empty_action"))
        recovered = sum(i + 1 < len(trace) and bool(trace[i + 1]["code"]) for i in empty_actions)
        metrics["eligible_episodes"] += bool(empty)
        metrics["baseline_empty_actions"] += len(empty)
        metrics[count_key] += len(empty_actions)
        metrics["returned_cell_on_next_turn"] += recovered
        metrics["episodes_resuming"] += bool(recovered)
        metrics["live_model_calls"] += candidate["new_model_calls"]

    continuation = "live_control" if live_control else "recovery"
    arms = {name: {row["task_id"]: row for row in grades}
            for name, grades in (("control", control_data), (continuation, treatment_data))}
    return {
        "split": split,
        "settings": {key: run[key] for key in MATCHED_SETTINGS if key != "api_base"},
        "driver_sha256": run["driver_sha256"],
        "results_sha256": {name: sha256((path / "results.json").read_bytes()).hexdigest()
                           for name, path in (("control", control), (continuation, treatment))},
        "events": metrics,
        "arms": {name: summarize(arm, ids, scenarios)[0] for name, arm in arms.items()},
        "paired": compare(arms[continuation], arms["control"], scenarios, samples=10_000, seed=20261120),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("control", "treatment", "driver", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--live-control", type=Path, help="Control regenerated after the same first empty reply")
    parser.add_argument("--live-driver", type=Path, help="Frozen driver used by the regenerated control")
    args = parser.parse_args()
    if bool(args.live_control) != bool(args.live_driver):
        parser.error("--live-control and --live-driver must be supplied together")
    report = audit(args.control, args.treatment, args.driver)
    if args.live_control:
        live = audit(args.control, args.live_control, args.live_driver)
        treatment_manifest = read_json(args.treatment / "run.json")
        live_manifest = read_json(args.live_control / "run.json")
        if ("live_control" not in live["arms"] or "recovery" not in report["arms"]
                or any(treatment_manifest[key] != live_manifest[key] for key in ("api_base", "jobs"))
                or live["events"]["eligible_episodes"] != report["events"]["eligible_episodes"]):
            raise ValueError("Both continuations must start at the same empty reply and use the same inference settings")
        data = Path(treatment_manifest["root"]) / "data"
        _, scenarios, _ = load_split(data / "datasets" / f"{report['split']}.txt")
        recovery_rows, live_rows = (
            {row["task_id"]: row for row in read_json(path / "results.json")}
            for path in (args.treatment, args.live_control)
        )
        report["arms"]["live_control"] = live["arms"]["live_control"]
        report["results_sha256"]["live_control"] = live["results_sha256"]["live_control"]
        report["live_control_events"] = live["events"]
        report["live_driver_sha256"] = live["driver_sha256"]
        report["paired_vs_live_control"] = compare(recovery_rows, live_rows, scenarios, samples=10_000, seed=20261120)
    args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
