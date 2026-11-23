#!/usr/bin/env python3
"""Aggregate native AppWorld grades and cost from saved run records.

Each arm accepts a run directory, a JSON array of summaries, or a JSONL run
log. Full coverage is required by default. Use --allow-partial for development
diagnostics, where SGC still requires every official variant of a scenario.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
from statistics import quantiles


SPLIT_SIZES = {"dev": 57, "test_normal": 168, "test_challenge": 417}
ARMS = ("react", "generic", "receipt", "probe", "reuse")
COSTS = ("model_calls", "api_calls")
OPTIONAL_COSTS = ("new_model_calls", "prompt_tokens", "completion_tokens",
                  "probe_api_calls", "reused_api_calls")
COMPARISONS = (("receipt", "generic"), ("probe", "generic"), ("probe", "receipt"),
               ("reuse", "react"), ("reuse", "generic"), ("reuse", "receipt"), ("reuse", "probe"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def matches_reference(run, baseline, baseline_dir):
    """Match the reference on disk or its recorded location in a moved archive."""
    references = run["reference"]
    if len(references) != 1:
        return False
    reference = Path(references[0])
    archived_location = baseline.get("out")
    if archived_location and reference == Path(archived_location):
        return True
    return reference.resolve() == baseline_dir.resolve()


def load_split(path):
    if path.stem not in SPLIT_SIZES:
        raise ValueError(f"Expected an official split file for one of {', '.join(SPLIT_SIZES)}")
    raw = path.read_bytes()
    task_ids = raw.decode("utf-8").splitlines()
    if len(task_ids) != SPLIT_SIZES[path.stem] or len(set(task_ids)) != len(task_ids):
        raise ValueError(f"Wrong task count or duplicate task IDs in {path}")
    scenarios = defaultdict(list)
    for task_id in task_ids:
        generator, separator, variant = task_id.rpartition("_")
        if not separator or not generator.isalnum() or not variant.isdecimal():
            raise ValueError(f"Invalid official task ID in {path}: {task_id!r}")
        scenarios[generator].append(task_id)
    return task_ids, scenarios, sha256(raw).hexdigest()


def load_arm(path, arm, task_ids, split_name, split_digest):
    expected = set(task_ids)
    manifest_path = path / "run.json" if path.is_dir() else path.parent / "run.json"
    if manifest_path.is_file():
        manifest = read_json(manifest_path)
        if (manifest["split"] != split_name or manifest["split_sha256"] != split_digest
                or manifest.get("mode", "react") != arm):
            raise ValueError(f"Split or arm differs from {manifest_path}")
        selected = manifest["task_ids"]
        if len(set(selected)) != len(selected) or not set(selected) <= expected:
            raise ValueError(f"Invalid task coverage in {manifest_path}")
        expected = set(selected)

    if path.is_dir() and (path / "results.json").is_file():
        raw = read_json(path / "results.json")
    elif path.is_dir():
        summaries = sorted([*path.glob("*/summary.json"), *path.glob("*/error.json")])
        raw = [read_json(summary) for summary in summaries]
        for summary, row in zip(summaries, raw):
            if row["task_id"] != summary.parent.name:
                raise ValueError(f"Task ID does not match case directory: {summary}")
    elif path.suffix == ".json":
        raw = read_json(path)
        if isinstance(raw, dict):
            raw = [raw]
    else:
        raw = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
               if line.strip()]

    if not isinstance(raw, list):
        raise ValueError(f"Expected a list of summaries in {path}")
    rows = {}
    for row in raw:
        mode = row.get("mode", arm)
        if mode != arm and mode not in ARMS:
            raise ValueError(f"Unknown run mode in {path}: {mode!r}")
        if mode != arm:
            continue  # A combined development log can contain both paired arms.
        task_id = row["task_id"]
        if task_id not in expected or task_id in rows:
            raise ValueError(f"Unexpected or duplicate task in {path}: {task_id}")
        if "error" not in row:
            if type(row.get("success")) is not bool:
                raise ValueError(f"Missing native success flag for {task_id} in {path}")
            metrics = COSTS + tuple(cost for cost in OPTIONAL_COSTS if cost in row)
            for metric in metrics:
                value = row.get(metric)
                if type(value) is not int or value < 0:
                    raise ValueError(f"Invalid {metric} for {task_id} in {path}")
        rows[task_id] = row
    return rows


def merge_initializer_recovery(react_path, recovery_path, react, recovery):
    metadata = read_json(recovery_path / "recovery.json")
    allowed = set(metadata["task_ids"])
    if len(allowed) != len(metadata["task_ids"]) or not set(recovery) <= allowed:
        raise ValueError(f"Recovery rows differ from the frozen coverage in {recovery_path}")
    for task_id in allowed:
        case = react_path / task_id
        if ("error" not in react.get(task_id, {})
                or (case / "task.json").exists() or (case / "trajectory.jsonl").exists()
                or "No such image:" not in (case / "world.log").read_text(encoding="utf-8")):
            raise ValueError(f"No pre-inference image initialization failure for {task_id}")
    react.update(recovery)
    return {"expected": len(allowed), "attempted": len(recovery),
            "scored": sum("error" not in row for row in recovery.values())}


def grade_counts(successes, count):
    # Match the native Metric percentage rounding.
    pct = round(100 * round(successes / count, 4), 1) if count else None
    return {"successes": successes, "count": count, "pct": pct}


def summarize(rows, task_ids, scenarios):
    graded = {task_id: row for task_id, row in rows.items() if "error" not in row}
    coverage = {
        "full_split": len(graded) == len(task_ids),
        "scored": len(graded),
        "missing_task_ids": [task_id for task_id in task_ids if task_id not in rows],
        "errors": {task_id: rows[task_id]["error"] for task_id in task_ids
                   if task_id in rows and task_id not in graded},
    }
    scenario_success = [all(graded[task_id]["success"] for task_id in group)
                        for group in scenarios.values() if all(task_id in graded for task_id in group)]
    metrics = dict(
        coverage=coverage,
        tgc=grade_counts(sum(row["success"] for row in graded.values()), len(graded)),
        sgc=grade_counts(sum(scenario_success), len(scenario_success)),
    )
    if graded and all("reviewed" in row for row in graded.values()):
        metrics["triggered"] = sum(row["reviewed"] for row in graded.values())
    if graded and all("reused_api_calls" in row for row in graded.values()):
        total = sum(row["api_calls"] + row["reused_api_calls"] for row in graded.values())
        metrics["api_attempts"] = {"total": total, "per_scored_task": total / len(graded)}
    for cost in (*COSTS, *OPTIONAL_COSTS):
        if cost not in COSTS and not (graded and all(cost in row for row in graded.values())):
            continue
        total = sum(row[cost] for row in graded.values())
        metrics[cost] = {"total": total, "per_scored_task": total / len(graded) if graded else None}
    return metrics, graded


def paired_stats(deltas, clusters, samples, seed):
    stats = {
        "pairs": len(deltas), "scenario_clusters": len(clusters),
        "wins": deltas.count(1), "losses": deltas.count(-1), "ties": deltas.count(0),
        "delta_pp": 100 * sum(deltas) / len(deltas) if deltas else None,
        "ci95_pp": None,
    }
    if len(clusters) >= 2:
        rng = random.Random(seed)
        estimates = []
        for _ in range(samples):
            draw = rng.choices(clusters, k=len(clusters))
            estimates.append(100 * sum(delta for delta, _ in draw) / sum(size for _, size in draw))
        bounds = quantiles(estimates, n=40, method="inclusive")
        stats["ci95_pp"] = [bounds[0], bounds[-1]]
    return stats


def compare(treatment, control, scenarios, samples, seed):
    task_deltas, task_clusters, scenario_deltas = [], [], []
    for group in scenarios.values():
        shared = [task_id for task_id in group if task_id in treatment and task_id in control]
        if not shared:
            continue
        treatment_outcomes = [treatment[task_id]["success"] for task_id in shared]
        control_outcomes = [control[task_id]["success"] for task_id in shared]
        deltas = [int(a) - int(b) for a, b in zip(treatment_outcomes, control_outcomes)]
        task_deltas.extend(deltas)
        task_clusters.append((sum(deltas), len(deltas)))
        if len(shared) == len(group):
            scenario_deltas.append(int(all(treatment_outcomes)) - int(all(control_outcomes)))
    return {
        "bootstrap_samples": samples, "bootstrap_seed": seed,
        "tgc": paired_stats(task_deltas, task_clusters, samples, seed),
        "sgc": paired_stats(scenario_deltas, [(delta, 1) for delta in scenario_deltas], samples, seed),
    }


def check_matched_runs(paths, rows, task_ids):
    reference = read_json(paths["react"] / "run.json")
    settings = ("data_version", "split_sha256", "driver_sha256", "prompt_sha256",
                "image", "model", "thinking", "steps", "apis", "step_apis",
                "output_tokens", "seed", "api_base", "task_ids")
    policy_arms = [arm for arm in paths if arm != "react"]
    for arm in policy_arms:
        run = read_json(paths[arm] / "run.json")
        if (any(run[key] != reference[key] for key in settings)
                or not matches_reference(run, reference, paths["react"])):
            raise ValueError(f"{arm} did not use the same configuration and ReAct reference")

    unchanged = ("success", "complete", "model_calls", "api_calls",
                 "prompt_tokens", "completion_tokens")
    triggered = 0
    for task_id in task_ids:
        forks = {rows[arm][task_id]["fork_sha256"] for arm in policy_arms}
        if len(forks) != 1:
            raise ValueError(f"Different continuation points on {task_id}")
        if None in forks:
            for arm in policy_arms:
                if any(rows[arm][task_id][key] != rows["react"][task_id][key] for key in unchanged):
                    raise ValueError(f"{arm} changed a task with no intervention: {task_id}")
        else:
            triggered += 1
    return {"matching_triggered_tasks": triggered, "unchanged_tasks": len(task_ids) - triggered}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split-file", type=Path, required=True, help="Official datasets/<split>.txt")
    for arm in ARMS:
        parser.add_argument(f"--{arm}", type=Path, help=f"Path to {arm} grades")
    parser.add_argument("--recovery", type=Path, help="Frozen ReAct initialization recovery directory")
    parser.add_argument("--allow-partial", action="store_true", help="Accept diagnostic subsets")
    parser.add_argument("--check-matched", action="store_true",
                        help="Verify frozen manifests, shared decision points, and unchanged episodes")
    parser.add_argument("--bootstrap-samples", type=int, default=10_000)
    parser.add_argument("--bootstrap-seed", type=int, default=20261119)
    parser.add_argument("--out", type=Path, help="JSON output path (default stdout)")
    args = parser.parse_args()
    if not any(getattr(args, arm) for arm in ARMS):
        parser.error("Provide at least one arm")
    paths = {arm: getattr(args, arm) for arm in ARMS if getattr(args, arm) is not None}
    if args.recovery and not (args.react and args.react.is_dir() and args.recovery.is_dir()):
        parser.error("--recovery requires a recovery directory and the original --react run directory")
    if args.check_matched and (args.allow_partial or args.recovery or "react" not in paths
                               or len(paths) < 2 or not all(path.is_dir() for path in paths.values())):
        parser.error("--check-matched requires complete run directories from a shared ReAct reference")
    if args.bootstrap_samples < 2:
        parser.error("--bootstrap-samples must be at least two")
    try:
        task_ids, scenarios, digest = load_split(args.split_file)
        split_name = args.split_file.stem
        report = {"split": split_name, "split_sha256": digest, "expected_tasks": len(task_ids),
                  "expected_scenarios": len(scenarios), "arms": {}}
        graded = {}
        for arm, path in paths.items():
            rows = load_arm(path, arm, task_ids, split_name, digest)
            if arm == "react" and args.recovery:
                recovery = load_arm(args.recovery, arm, task_ids, split_name, digest)
                report["initializer_recovery"] = merge_initializer_recovery(path, args.recovery, rows, recovery)
            metrics, graded[arm] = summarize(rows, task_ids, scenarios)
            if not args.allow_partial and not metrics["coverage"]["full_split"]:
                coverage = metrics["coverage"]
                raise ValueError(f"{arm}: scored {coverage['scored']}/{len(task_ids)} official tasks "
                                 f"({len(coverage['errors'])} errors, {len(coverage['missing_task_ids'])} missing)")
            report["arms"][arm] = metrics
        if args.check_matched:
            report["match"] = check_matched_runs(paths, graded, task_ids)
        for treatment, control in COMPARISONS:
            if treatment in graded and control in graded:
                report[f"{treatment}_vs_{control}"] = compare(
                    graded[treatment], graded[control], scenarios,
                    args.bootstrap_samples, args.bootstrap_seed,
                )
        text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8")
        else:
            print(text, end="")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
