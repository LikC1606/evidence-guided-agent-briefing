#!/usr/bin/env python3
"""Run a matched Base/EGAB/No-reflection experiment through an adapter.

The adapter is the only benchmark-specific code. It must expose:

    create_adapter(task_id, seed, arm, output_dir, run_spec)
    adapter.initial_result() -> baseline score and candidate
    adapter.valid_actions() -> mapping or sequence
    adapter.propose(summary, valid_actions) -> proposal
    adapter.execute(action, cost) -> result mapping with score and candidate

Optional ``run_metadata()``, ``public_history()``, and
``search_complete_marker()`` hooks let a
leakage-safe adapter bind a public split and seal a delayed-endpoint marker
without exposing endpoint values to the controller.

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
VERSION = "egab.matched_experiment.v11"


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
        prior_path = item.pop("external_prior_path", None)
        if prior_path is not None:
            if "external_prior" in item:
                raise ValueError(
                    f"runs[{index}] cannot contain both external_prior and external_prior_path"
                )
            if not isinstance(prior_path, str) or not prior_path.strip():
                raise ValueError(f"runs[{index}].external_prior_path must be a non-empty path")
            resolved_prior_path = (path.parent / prior_path).resolve()
            if not resolved_prior_path.is_file():
                raise FileNotFoundError(
                    f"runs[{index}].external_prior_path not found: {resolved_prior_path}"
                )
            item["external_prior"] = json.loads(
                resolved_prior_path.read_text(encoding="utf-8")
            )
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
    elif arm != "EGAB":
        # Keep the diagnostic treatment-local at the adapter boundary too;
        # controls should not even receive its configuration metadata.
        arm_spec.pop("feedback_observation_mode", None)
        arm_spec.pop("feedback_observation_seed", None)
    adapter = factory(task_id, seed, arm, arm_root, arm_spec)
    valid_actions = adapter.valid_actions()
    direction = spec.get("direction", getattr(adapter, "direction", "higher"))
    if getattr(adapter, "direction", direction) != direction:
        raise ValueError(
            f"direction mismatch for {task_id}: adapter={adapter.direction}, run={direction}"
        )
    threshold = spec.get("quality_threshold")
    margin = float(spec.get("acceptance_margin", spec.get("minimum_public_gain", 0.0)))
    config = ControllerConfig(
        budget=float(spec["budget"]),
        quality_threshold=float(threshold) if threshold is not None else None,
        direction=direction,
        minimum_evidence_gain=margin,
    )

    initial_result = getattr(adapter, "initial_result", None)
    if not callable(initial_result):
        raise ValueError("adapter must define initial_result() for incumbent safety")
    initial = initial_result()
    if not isinstance(initial, dict) or initial.get("candidate") is None:
        raise ValueError("initial_result() must return score and a non-null candidate")
    is_action_applicable = getattr(adapter, "is_action_applicable", None)

    def fixed_order_propose(_summary, actions):
        for action in actions:
            if not callable(is_action_applicable) or is_action_applicable(action):
                return {"next_action": action, "reason": "fixed legal-action order"}
        return {"_stop": "no_state_changing_action"}

    # Retry and fallback apply identically to every arm so a proposer that
    # fails more often cannot silently spend less of the matched budget.
    max_attempts = int(spec.get("max_proposal_attempts", 3))
    fallback_mode = str(spec.get("proposal_fallback", "fixed_order"))
    if fallback_mode not in {"fixed_order", "none"}:
        raise ValueError("proposal_fallback must be 'fixed_order' or 'none'")
    fallback = fixed_order_propose if fallback_mode == "fixed_order" else None

    if arm == "EGAB":
        propose = adapter.propose
    elif arm == "No-reflection":
        propose = fixed_order_propose
    else:
        native_propose = getattr(adapter, "propose_base", None)
        if not callable(native_propose):
            raise ValueError("adapter must define an independent propose_base() for Base")

        def propose(summary, actions):
            return native_propose(summary, actions)

    state = run_loop(
        config,
        valid_actions,
        propose,
        adapter.execute,
        task_id=task_id,
        initial_result=initial,
        external_prior=external_prior if arm == "EGAB" else None,
        run_context={
            "Base": "native-context-reference-under-shared-runner",
            "EGAB": "minimal-egab",
            "No-reflection": "fixed-order-control-under-shared-runner",
        }[arm],
        # The diagnostic is treatment-local: Base and No-reflection retain the
        # normal public observation, while an EGAB run may deliberately
        # randomize or mask only what its proposer sees.
        feedback_observation_mode=(
            str(spec.get("feedback_observation_mode", "true"))
            if arm == "EGAB"
            else "true"
        ),
        feedback_observation_seed=spec.get("feedback_observation_seed", seed),
        max_proposal_attempts=max_attempts,
        fallback_propose=fallback,
        summary_view=str(spec.get("summary_view", "compact")),
        summary_cues=list(spec.get("summary_cues", [])),
    )
    state["max_proposal_attempts"] = max_attempts
    state["proposal_fallback"] = fallback_mode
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
    state["acceptance_margin"] = config.minimum_evidence_gain
    state["minimum_public_gain"] = config.minimum_evidence_gain
    state["completed_successfully"] = state.get("stop_reason") == "budget_exhausted"
    state["official_benchmark_result"] = False
    state["adapter"] = str(getattr(adapter, "name", factory.__module__))
    metadata = getattr(adapter, "run_metadata", None)
    if callable(metadata):
        extra = metadata()
        if not isinstance(extra, dict):
            raise ValueError("adapter.run_metadata() must return an object")
        state.update(extra)
    public_history = getattr(adapter, "public_history", None)
    if callable(public_history):
        history_payload = public_history()
        if not isinstance(history_payload, list):
            raise ValueError("adapter.public_history() must return a list")
        state["public_history"] = history_payload
    completion = getattr(adapter, "search_complete_marker", None)
    if callable(completion) and state.get("stop_reason") == "budget_exhausted":
        marker = completion()
        if not isinstance(marker, dict):
            raise ValueError("adapter.search_complete_marker() must return an object")
        (arm_root / "search_complete.json").write_text(
            json.dumps(marker, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    elif callable(completion):
        state["search_complete_marker_written"] = False
    state["process_metrics"] = {
        "belief_updates": sum(bool(event.get("belief_update")) for event in state["history"]),
        "belief_changes": sum(bool(event.get("feedback_changed_belief")) for event in state["history"]),
        "targeted_actions": sum(bool(event.get("action_targets_unresolved")) for event in state["history"]),
        "proposal_rejections": sum(len(event.get("rejected_proposals", [])) for event in state["history"]),
        "proposal_failures": len(state.get("proposal_failures", [])),
        "fallback_count": state.get("fallback_count", 0),
        "budget_spent": state.get("budget_spent"),
        "mean_predicted_separation": (
            sum(float(event.get("predicted_separation") or 0) for event in state["history"])
            / max(1, len(state["history"]))
        ),
    }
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
            "budget_spent",
            "proposal_failures",
            "fallback_count",
            "baseline_score",
            "best_score",
            "gain_over_baseline",
            "cost_to_success",
            "stop_reason",
            "external_prior_hash",
            "feedback_observation_mode",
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
                    "budget_spent": row.get("budget_spent"),
                    "proposal_failures": len(row.get("proposal_failures", [])),
                    "fallback_count": row.get("fallback_count", 0),
                    "baseline_score": row["baseline_score"],
                    "best_score": row["best_score"],
                    "gain_over_baseline": row["gain_over_baseline"],
                    "cost_to_success": row["cost_to_success"],
                    "stop_reason": row["stop_reason"],
                    "external_prior_hash": row.get("external_prior_hash"),
                    "feedback_observation_mode": row.get("feedback_observation_mode", "true"),
                }
            )
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
