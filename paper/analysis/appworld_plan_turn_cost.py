#!/usr/bin/env python3
"""Grade a fixed receipt trajectory after reserving the recorded planning turns."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
import sys

from appworld_agent_audit import read_trace
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_executable_plan_results import audit, plan_steps, require


def replay_prefix(driver, config, original, prefix, case):
    case.mkdir()
    with (case / "world.log").open("wb") as log, subprocess.Popen(
        driver.setup_worker(config, case.name, case),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, encoding="utf-8",
    ) as worker:
        require(driver.receive(worker) == read_json(original / "task.json"),
                f"Initial task differs in {case.name}")
        for step in prefix:
            if step.get("pending") or step.get("empty_action"):
                require(not step["api_calls"] and not step["complete"],
                        f"Non-executed turn changed the world in {case.name}")
                continue
            observed = driver.execute(worker, step["code"])
            for key in ("observation", "complete", "api_calls", "remaining_apis"):
                require(observed[key] == step[key], f"{case.name} turn {step['step']} differs in {key}")
        worker.stdin.write('{"close": true}\n')
        worker.stdin.flush()
        require(worker.wait(timeout=45) == 0, f"Native replay failed in {case.name}")

    data = case / "data"
    data.symlink_to(config.root / "data", target_is_directory=True)
    try:
        with (case / "grade.log").open("wb") as log:
            subprocess.run(
                [sys.executable, driver.__file__, "_grade", case.name, str(case)],
                env=dict(os.environ, APPWORLD_ROOT=str(case), APPWORLD_CACHE=str(case / "grade-cache"),
                         PYTHONHASHSEED="42", CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1",
                         MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
                stdout=log, stderr=log, check=True, timeout=120,
            )
    finally:
        data.unlink()
    return read_json(case / "score.json")


def run(args):
    report = audit(args.study, args.model, args.split)
    paths = {arm: Path(report["sources"][arm]) for arm in ("baseline", "execute")}
    config = argparse.Namespace(**read_json(paths["baseline"] / "run.json"))
    config.root = Path(config.root)
    ids, scenarios, split_hash = load_split(config.root / "data" / "datasets" / f"{args.split}.txt")
    baseline, execute = (load_arm(path, config.mode, ids, args.split, split_hash) for path in paths.values())

    driver_path = args.study / "frozen" / "benchmark_appworld_agent.py"
    driver_hash = sha256(driver_path.read_bytes()).hexdigest()
    require(driver_hash == read_json(paths["execute"] / "run.json")["driver_sha256"],
            "Native replay driver does not match the archived execution arm")
    spec = spec_from_file_location("appworld_replay_driver", driver_path)
    driver = module_from_spec(spec)
    spec.loader.exec_module(driver)
    args.out.mkdir(parents=True)

    def grade(task):
        ref_case = paths["baseline"] / task
        ref = read_trace(ref_case / "trajectory.jsonl")
        planning_turns = len(plan_steps(read_trace(paths["execute"] / task / "trajectory.jsonl")))
        limit = config.steps - planning_turns
        first_hold = next((row["step"] for row in ref if row.get("pending")), None)
        require(not planning_turns or first_hold is not None and first_hold <= limit,
                f"Reserved turns reach before the shared hold in {task}")
        prefix = ref[:limit]
        shortened = len(prefix) < len(ref)
        score = (replay_prefix(driver, config, ref_case, prefix, args.out / task)
                 if shortened else read_json(ref_case / "score.json"))
        cost = {
            "api_calls": sum(len(row["api_calls"]) for row in prefix),
            "model_calls": len(prefix) + planning_turns,
            "prompt_tokens": sum(row["usage"]["prompt_tokens"] for row in prefix),
            "completion_tokens": sum(row["usage"]["completion_tokens"] for row in prefix),
        }
        return {
            "task_id": task, "planning_turns_reserved": planning_turns,
            "receipt_turns": len(ref), "replayed_receipt_turns": len(prefix),
            "reference_success": baseline[task]["success"], "execution_success": execute[task]["success"],
            "replayed_in_native_world": shortened, "score": score,
            "row": baseline[task] | score | cost,
        }

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(grade, ids))
    reserved = {row["task_id"]: row.pop("row") for row in rows}
    comparison = lambda left, right: compare(left, right, scenarios, 10_000, 20261119)
    prior_losses = [row for row in rows if row["reference_success"] and not row["execution_success"]]
    result = {
        "model": args.model, "split": args.split, "scenario_count": len(scenarios),
        "scope": "Fixed archived receipt continuation, with only the recorded number of planning turns reserved",
        "driver_sha256": driver_hash, "split_sha256": split_hash,
        "source_results_sha256": {arm: report["result_hashes"][arm] for arm in paths},
        "planning_turn_histogram": Counter(row["planning_turns_reserved"] for row in rows),
        "shortened_and_regraded": sum(row["replayed_in_native_world"] for row in rows),
        "original_execution_losses": len(prior_losses),
        "original_execution_losses_still_passing_after_reservation":
            sum(row["score"]["success"] for row in prior_losses),
        "native_scores": {
            arm: {"tgc": stats["tgc"], "sgc": stats["sgc"]}
            for arm, arm_rows in (("baseline", baseline), ("reserved", reserved), ("execute", execute))
            for stats, _ in [summarize(arm_rows, ids, scenarios)]
        },
        "reserved_minus_baseline": comparison(reserved, baseline),
        "execute_minus_reserved": comparison(execute, reserved),
        "tasks": rows,
    }
    (args.out / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=lambda path: Path(path).resolve())
    parser.add_argument("--out", required=True, type=lambda path: Path(path).resolve())
    parser.add_argument("--model", default="qwen3.5-4b")
    parser.add_argument("--split", required=True, choices=("dev", "test_normal", "test_challenge"))
    parser.add_argument("--jobs", default=4, type=int)
    run(parser.parse_args())
