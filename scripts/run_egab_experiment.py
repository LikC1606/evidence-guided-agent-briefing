#!/usr/bin/env python3
"""Run a matched Base/EGAB/No-reflection experiment through an adapter.

The adapter is the only benchmark-specific code. It must expose:

    create_adapter(task_id, seed, arm, output_dir, run_spec)
    adapter.valid_actions() -> mapping or sequence
    adapter.propose(summary, valid_actions) -> proposal
    adapter.execute(action, cost) -> result mapping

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
    from scripts.minimal_controller import ControllerConfig, run_loop
except ModuleNotFoundError:
    from minimal_controller import ControllerConfig, run_loop


ARMS = ("Base", "EGAB", "No-reflection")
VERSION = "egab.matched_experiment.v1"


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
    return specs


def _run_arm(factory: Any, spec: dict[str, Any], arm: str, output_root: Path) -> dict[str, Any]:
    task_id = str(spec["task_id"])
    seed = int(spec["seed"])
    arm_root = output_root / task_id / f"seed-{seed}" / arm
    arm_root.mkdir(parents=True, exist_ok=False)
    adapter = factory(task_id, seed, arm, arm_root, spec)
    valid_actions = adapter.valid_actions()
    direction = spec.get("direction", getattr(adapter, "direction", "higher"))
    if getattr(adapter, "direction", direction) != direction:
        raise ValueError(
            f"direction mismatch for {task_id}: adapter={adapter.direction}, run={direction}"
        )
    threshold = spec.get("quality_threshold")
    config = ControllerConfig(
        budget=float(spec["budget"]),
        patience=int(spec.get("patience", 2)),
        min_rounds_before_patience=int(spec.get("min_rounds_before_patience", 3)),
        quality_threshold=float(threshold) if threshold is not None else None,
        direction=direction,
    )

    initial = adapter.initial_result() if hasattr(adapter, "initial_result") else None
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
            proposal = native_propose({}, actions)
            if isinstance(proposal, dict):
                proposal = dict(proposal)
                proposal["transient_retry"] = True
            return proposal

    loop_config = config
    if arm == "Base":
        loop_config = ControllerConfig(
            budget=config.budget,
            patience=1_000_000,
            min_rounds_before_patience=config.min_rounds_before_patience,
            quality_threshold=None,
            direction=config.direction,
        )
    restore_incumbent = (
        getattr(adapter, "restore_incumbent", None) if arm != "Base" else None
    )
    if not callable(restore_incumbent):
        restore_incumbent = None
    state = run_loop(
        loop_config,
        valid_actions,
        propose,
        adapter.execute,
        task_id=task_id,
        initial_result=initial,
        restore_incumbent=restore_incumbent,
    )
    if arm == "Base" and config.quality_threshold is not None:
        spent = 0.0
        if initial is not None and (
            (config.direction == "higher" and float(initial["score"]) >= config.quality_threshold)
            or (config.direction == "lower" and float(initial["score"]) <= config.quality_threshold)
        ):
            state["cost_to_success"] = 0.0
        else:
            for event in state["history"]:
                spent += float(event["cost"])
                if (
                    config.direction == "higher"
                    and float(event["best_score"]) >= config.quality_threshold
                ) or (
                    config.direction == "lower"
                    and float(event["best_score"]) <= config.quality_threshold
                ):
                    state["cost_to_success"] = spent
                    break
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
            "best_score",
            "cost_to_success",
            "wasted_actions",
            "rollback_count",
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
                    "best_score": row["best_score"],
                    "cost_to_success": row["cost_to_success"],
                    "wasted_actions": row["wasted_actions"],
                    "rollback_count": row.get("rollback_count", 0),
                    "stop_reason": row["stop_reason"],
                }
            )
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
