#!/usr/bin/env python3
"""Run a matched Base/EGAB/No-reflection experiment through an adapter.

The adapter is the only benchmark-specific code. It must expose:

    create_adapter(task_id, seed, arm, output_dir, run_spec)
    adapter.initial_result() -> baseline score and candidate
    adapter.valid_actions() -> mapping or sequence
    adapter.propose(summary, valid_actions) -> proposal
    adapter.execute(action, cost) -> result mapping with score and candidate

``propose`` is the real agent integration point. The runner supplies the
compact public summary for EGAB, and an empty summary for the no-reflection
control. A ``propose_base`` method may be provided for the native baseline.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from pathlib import Path
from typing import Any

try:
    from scripts.minimal_controller import (
        ControllerConfig,
        normalize_external_prior,
        run_loop,
    )
except ModuleNotFoundError:
    from minimal_controller import ControllerConfig, normalize_external_prior, run_loop


ARMS = ("Base", "EGAB", "No-reflection")
VERSION = "egab.matched_experiment.v3"


def _load_adapter(path: Path) -> Any:
    spec = importlib.util.spec_from_file_location("egab_experiment_adapter", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load adapter: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    factory = getattr(module, "create_adapter", None)
    if not callable(factory):
        raise ValueError("adapter must define create_adapter(task_id, seed, arm, output_dir)")
    return factory


def _read_specs(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    specs = payload.get("runs")
    if not isinstance(specs, list) or not specs:
        raise ValueError("input must contain a non-empty runs list")
    required = {"task_id", "seed", "budget"}
    for index, item in enumerate(specs):
        if not isinstance(item, dict) or not required <= set(item):
            raise ValueError(f"runs[{index}] must contain task_id, seed, and budget")
        if float(item["budget"]) <= 0:
            raise ValueError(f"runs[{index}].budget must be positive")
        if "external_prior" in item:
            item["external_prior"] = normalize_external_prior(item["external_prior"])
    return specs


def _run_arm(factory: Any, spec: dict[str, Any], arm: str, output_root: Path) -> dict[str, Any]:
    task_id = str(spec["task_id"])
    seed = int(spec["seed"])
    arm_root = output_root / task_id / f"seed-{seed}" / arm
    arm_root.mkdir(parents=True, exist_ok=False)
    arm_spec = dict(spec)
    external_prior = arm_spec.pop("external_prior", None)
    if arm == "EGAB" and external_prior is not None:
        arm_spec["external_prior"] = external_prior
    adapter = factory(task_id, seed, arm, arm_root, arm_spec)
    valid_actions = adapter.valid_actions()
    direction = spec.get("direction", getattr(adapter, "direction", "higher"))
    if getattr(adapter, "direction", direction) != direction:
        raise ValueError(
            f"direction mismatch for {task_id}: adapter={adapter.direction}, run={direction}"
        )
    threshold = spec.get("quality_threshold")
    config = ControllerConfig(
        budget=float(spec["budget"]),
        quality_threshold=float(threshold) if threshold is not None else None,
        direction=direction,
    )

    initial_result = getattr(adapter, "initial_result", None)
    if not callable(initial_result):
        raise ValueError("adapter must define initial_result() for incumbent safety")
    initial = initial_result()
    if not isinstance(initial, dict) or initial.get("candidate") is None:
        raise ValueError("initial_result() must return score and a non-null candidate")
    if arm == "EGAB":
        propose = adapter.propose
    elif arm == "No-reflection":
        is_action_applicable = getattr(adapter, "is_action_applicable", None)

        def propose(_summary, actions):
            for action in actions:
                if not callable(is_action_applicable) or is_action_applicable(action):
                    return {"next_action": action, "reason": "fixed legal-action order"}
            return {"_stop": "no_state_changing_action"}
    else:
        native_propose = getattr(adapter, "propose_base", None)
        if not callable(native_propose):
            native_propose = lambda _summary, actions: adapter.propose({}, actions)

        def propose(_summary, actions):
            return native_propose({}, actions)

    state = run_loop(
        config,
        valid_actions,
        propose,
        adapter.execute,
        task_id=task_id,
        initial_result=initial,
        external_prior=external_prior if arm == "EGAB" else None,
    )
    baseline_score = float(initial["score"])
    best_score = float(state["best_score"])
    state["baseline_score"] = baseline_score
    state["gain_over_baseline"] = (
        best_score - baseline_score
        if direction == "higher"
        else baseline_score - best_score
    )
    state["arm"] = arm
    state["seed"] = seed
    state["direction"] = direction
    state["budget"] = config.budget
    state["adapter"] = str(getattr(adapter, "name", factory.__module__))
    (arm_root / "run.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON file containing an adapter and run specs")
    parser.add_argument("--output", type=Path, required=True, help="Fresh output directory")
    args = parser.parse_args(argv)
    args.input = args.input.resolve()
    args.output = args.output.resolve()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    adapter_path = Path(payload.get("adapter", ""))
    if not adapter_path.is_absolute():
        adapter_path = (args.input.parent / adapter_path).resolve()
    factory = _load_adapter(adapter_path)
    specs = _read_specs(args.input)
    if args.output.exists() and any(args.output.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty output: {args.output}")
    args.output.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    for spec in specs:
        for arm in ARMS:
            results.append(_run_arm(factory, spec, arm, args.output))
    summary = {
        "contract_version": VERSION,
        "arms": list(ARMS),
        "runs": results,
        "run_count": len(results),
    }
    (args.output / "experiment.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with (args.output / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        columns = [
            "task_id",
            "seed",
            "arm",
            "budget",
            "actions_used",
            "baseline_score",
            "best_score",
            "gain_over_baseline",
            "cost_to_success",
            "stop_reason",
        ]
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in results:
            writer.writerow(
                {
                    "task_id": row["task_id"],
                    "seed": row["seed"],
                    "arm": row["arm"],
                    "budget": row["budget"],
                    "actions_used": len(row["history"]),
                    "baseline_score": row["baseline_score"],
                    "best_score": row["best_score"],
                    "gain_over_baseline": row["gain_over_baseline"],
                    "cost_to_success": row["cost_to_success"],
                    "stop_reason": row["stop_reason"],
                }
            )
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
