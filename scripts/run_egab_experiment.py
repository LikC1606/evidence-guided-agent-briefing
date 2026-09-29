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
import math
import random
import time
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
VERSION = "egab.matched_experiment.v14"

# Each arm fixes its proposer, which prior it sees, and its feedback view.
# ``feedback: "spec"`` means the run spec's feedback_observation_mode applies
# (EGAB only, for diagnostics); every other arm fixes its own view.
ARM_SPECS: dict[str, dict[str, Any]] = {
    "Base": {"proposer": "base", "prior": None, "feedback": "true", "context": "native-context-reference-under-shared-runner"},
    "EGAB": {"proposer": "egab", "prior": "external", "feedback": "spec", "context": "minimal-egab"},
    "No-reflection": {"proposer": "fixed", "prior": None, "feedback": "true", "context": "fixed-order-control-under-shared-runner"},
    "EGAB-NoPrior": {"proposer": "egab", "prior": None, "feedback": "true", "context": "egab-no-prior"},
    "EGAB-MaskedFeedback": {"proposer": "egab", "prior": "external", "feedback": "masked", "context": "egab-masked-feedback"},
    "EGAB-NoPrior-MaskedFeedback": {"proposer": "egab", "prior": None, "feedback": "masked", "context": "egab-no-prior-masked-feedback"},
    "EGAB-IrrelevantPrior": {"proposer": "egab", "prior": "irrelevant", "feedback": "true", "context": "egab-irrelevant-prior"},
    # Same as EGAB, but the adapter presents legal actions in native order so
    # the LLM's own choice can be separated from the controller's ranking.
    "EGAB-NeutralOrder": {"proposer": "egab", "prior": "external", "feedback": "true", "context": "egab-neutral-order", "route_order": "neutral"},
    # Superset view: Base's full request and prompt plus EGAB fields only.
    "EGAB-Superset": {"proposer": "egab", "prior": "external", "feedback": "true", "context": "egab-superset", "egab_view": "superset"},
    "EGAB-Superset-NoPrior": {"proposer": "egab", "prior": None, "feedback": "true", "context": "egab-superset-no-prior", "egab_view": "superset"},
    # Uniform draw over legal actions, seeded by the run seed.
    "Random": {"proposer": "random", "prior": None, "feedback": "true", "context": "random-search-control"},
    # Native proposer with the task's knowledge in its prompt (ScienceAgentBench use_knowledge).
    "Direct-Knowledge": {"proposer": "base", "prior": None, "feedback": "true", "context": "direct-knowledge", "use_knowledge": True},
}
# The 2x2 prior-by-feedback design uses the same proposer in every cell, so
# the prior and feedback effects are separable from the Base contrast.
FACTORIAL_CELLS = {
    (True, True): "EGAB",
    (False, True): "EGAB-NoPrior",
    (True, False): "EGAB-MaskedFeedback",
    (False, False): "EGAB-NoPrior-MaskedFeedback",
}
ARM_PRESETS = {
    "default": ARMS,
    "factorial": ("Base", "No-reflection", *FACTORIAL_CELLS.values()),
    # Does the LLM add anything beyond the controller's route ranking?
    "diagnostic": ("EGAB", "EGAB-NeutralOrder", "No-reflection"),
    # Does EGAB help once it sees everything Base sees?
    "superset": ("Base", "Random", "EGAB-NoPrior", "EGAB-Superset-NoPrior"),
    # ScienceAgentBench: no knowledge, knowledge in prompt, knowledge as prior, controller alone.
    "sab": ("Base", "Direct-Knowledge", "EGAB", "EGAB-NoPrior"),
}
FACTORIAL_METRICS = ("gain_over_baseline", "incumbent_auc")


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
        if "irrelevant_prior" in item:
            # Same contract as the real prior so the attention control is matched.
            item["irrelevant_prior"] = normalize_external_prior(item["irrelevant_prior"])
    return specs


def _rate(history: list[dict[str, Any]], hit: Any, field: str) -> float | None:
    events = [event for event in history if event.get(field) is not None and not event.get("fallback_used")]
    return sum(bool(hit(event)) for event in events) / len(events) if events else None


def _incumbent_auc(state: dict[str, Any], baseline: float, direction: str, budget: float) -> float:
    """Mean best-so-far gain over the full matched budget.

    Gain is 0 until the first improvement and holds between events. Unspent
    budget after an early stop keeps the last gain, so stopping early is not
    rewarded beyond what the incumbent already achieved.
    """
    if budget <= 0:
        return 0.0
    area, spent, gain = 0.0, 0.0, 0.0
    for event in state.get("history", []):
        cost = float(event.get("cost", 0.0))
        area += gain * cost
        spent += cost
        best = event.get("best_score")
        if best is not None:
            gain = max(0.0, float(best) - baseline if direction == "higher" else baseline - float(best))
    area += gain * max(0.0, budget - spent)
    return area / budget


def _factorial_summary(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Per-block prior and feedback effects for the 2x2 EGAB cells."""
    cells_by_arm = {arm: key for key, arm in FACTORIAL_CELLS.items()}
    blocks: dict[tuple[str, int], dict[tuple[bool, bool], dict[str, Any]]] = {}
    for row in results:
        if row["arm"] in cells_by_arm:
            blocks.setdefault((row["task_id"], row["seed"]), {})[cells_by_arm[row["arm"]]] = row
    if not blocks:
        return None
    effects, skipped = [], []
    for (task_id, seed), cells in sorted(blocks.items()):
        if len(cells) != len(FACTORIAL_CELLS):
            skipped.append({"task_id": task_id, "seed": seed, "reason": "incomplete_cells"})
            continue
        if cells[(True, True)].get("arm_feedback") != "true":
            # A diagnostic on the EGAB arm would break the true-feedback cell.
            skipped.append({"task_id": task_id, "seed": seed, "reason": "egab_feedback_not_true"})
            continue
        block = {"task_id": task_id, "seed": seed}
        for metric in FACTORIAL_METRICS:
            value = {key: float(row[metric]) for key, row in cells.items()}
            block[metric] = {
                "prior_effect": ((value[(True, True)] - value[(False, True)]) + (value[(True, False)] - value[(False, False)])) / 2,
                "feedback_effect": ((value[(True, True)] - value[(True, False)]) + (value[(False, True)] - value[(False, False)])) / 2,
                "interaction": (value[(True, True)] - value[(False, True)]) - (value[(True, False)] - value[(False, False)]),
            }
        effects.append(block)
    mean = {
        metric: {
            effect: sum(block[metric][effect] for block in effects) / len(effects)
            for effect in ("prior_effect", "feedback_effect", "interaction")
        }
        for metric in FACTORIAL_METRICS
    } if effects else None
    return {"cells": {arm: {"prior": key[0], "true_feedback": key[1]} for key, arm in FACTORIAL_CELLS.items()}, "blocks": effects, "mean": mean, "skipped": skipped}


def _sign_test_p(wins: int, losses: int) -> float | None:
    """Exact two-sided sign test on non-tied pairs."""
    n = wins + losses
    if n == 0:
        return None
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def _paired_summary(results: list[dict[str, Any]], reference: str = "Base") -> dict[str, Any] | None:
    """Per-task paired comparison of every arm against ``reference`` on matched seeds.

    ``clean`` repeats the comparison on pairs where neither arm used the
    fixed-order fallback, since fallbacks come from provider failures.
    """
    rows = {(row["task_id"], row["seed"], row["arm"]): row for row in results}
    tasks = sorted({task for task, _seed, arm in rows if arm == reference})
    if not tasks:
        return None
    arms = sorted({arm for _task, _seed, arm in rows if arm != reference})
    comparisons = []
    for task in tasks:
        for arm in arms:
            pairs = [
                (rows[(task, seed, arm)], rows[(task, seed, reference)])
                for (t, seed, a) in sorted(rows)
                if t == task and a == arm and (task, seed, reference) in rows
            ]
            if not pairs:
                continue
            entry: dict[str, Any] = {"task_id": task, "arm": arm, "reference": reference}
            thresholded = all(r.get("quality_threshold") is not None for pair in pairs for r in pair)
            for label, subset in (
                ("all", pairs),
                ("clean", [p for p in pairs if not p[0].get("fallback_count") and not p[1].get("fallback_count")]),
            ):
                metrics = {
                    # Positive means the arm is better than the reference.
                    "gain_over_baseline": _paired_stats(
                        [float(a["gain_over_baseline"]) - float(r["gain_over_baseline"]) for a, r in subset]
                    ),
                    "incumbent_auc": _paired_stats(
                        [float(a["incumbent_auc"]) - float(r["incumbent_auc"]) for a, r in subset]
                    ),
                }
                block: dict[str, Any] = {"pairs": len(subset), "metrics": metrics}
                if thresholded:
                    # Lower cost is better; a run that never reached the
                    # threshold is censored at budget + 1.
                    metrics["cost_to_success"] = _paired_stats(
                        [_censored_cost(r) - _censored_cost(a) for a, r in subset]
                    )
                    block["successes"] = {
                        "arm": sum(a.get("cost_to_success") is not None for a, _r in subset),
                        "reference": sum(r.get("cost_to_success") is not None for _a, r in subset),
                    }
                entry[label] = block
            comparisons.append(entry)
    return {"reference": reference, "comparisons": comparisons}


def _censored_cost(row: dict[str, Any]) -> float:
    cost = row.get("cost_to_success")
    return float(cost) if cost is not None else float(row["budget"]) + 1.0


def _paired_stats(diffs: list[float]) -> dict[str, Any]:
    wins = sum(d > 1e-9 for d in diffs)
    losses = sum(d < -1e-9 for d in diffs)
    return {
        "mean_diff": sum(diffs) / len(diffs) if diffs else None,
        "wins": wins,
        "losses": losses,
        "ties": len(diffs) - wins - losses,
        "sign_test_p": _sign_test_p(wins, losses),
    }


def _resolve_arms(payload: dict[str, Any]) -> tuple[str, ...]:
    raw = payload.get("arms", "default")
    if isinstance(raw, str):
        if raw not in ARM_PRESETS:
            raise ValueError("arms preset must be one of " + ", ".join(ARM_PRESETS))
        return tuple(ARM_PRESETS[raw])
    if not isinstance(raw, list) or not raw or len(set(raw)) != len(raw):
        raise ValueError("arms must be a preset name or a non-empty list of unique arm names")
    unknown = [arm for arm in raw if arm not in ARM_SPECS]
    if unknown:
        raise ValueError("unknown arms: " + ", ".join(unknown))
    return tuple(raw)


def _run_arm(factory: Any, spec: dict[str, Any], arm: str, output_root: Path) -> dict[str, Any]:
    task_id = str(spec["task_id"])
    seed = int(spec["seed"])
    arm_root = output_root / task_id / f"seed-{seed}" / arm
    arm_root.mkdir(parents=True, exist_ok=False)
    if arm not in ARM_SPECS:
        raise ValueError(f"unknown arm: {arm}")
    arm_def = ARM_SPECS[arm]
    arm_spec = dict(spec)
    real_prior = arm_spec.pop("external_prior", None)
    irrelevant_prior = arm_spec.pop("irrelevant_prior", None)
    if arm_def["prior"] == "external":
        external_prior = real_prior
    elif arm_def["prior"] == "irrelevant":
        if irrelevant_prior is None:
            raise ValueError(f"{arm} requires irrelevant_prior in the run spec")
        external_prior = irrelevant_prior
    else:
        external_prior = None
    if external_prior is not None:
        arm_spec["external_prior"] = external_prior
    # An arm-level route order overrides the run spec; adapters that do not
    # reorder actions simply ignore it.
    route_order = str(arm_def.get("route_order", spec.get("route_order", "controller")))
    arm_spec["route_order"] = route_order
    egab_view = str(arm_def.get("egab_view", spec.get("egab_view", "compact")))
    arm_spec["egab_view"] = egab_view
    arm_spec["use_knowledge"] = bool(arm_def.get("use_knowledge", False))
    if arm_def["feedback"] == "spec":
        feedback_mode = str(spec.get("feedback_observation_mode", "true"))
    else:
        feedback_mode = arm_def["feedback"]
        # Keep the diagnostic treatment-local at the adapter boundary too;
        # other arms should not even receive its configuration metadata.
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
    # Public feedback overrides the prior: by default two prior-bound actions
    # without a supported item withdraw it. null keeps the prior for the run.
    prior_cap = spec.get("max_unsupported_prior_actions", 2)
    config = ControllerConfig(
        budget=float(spec["budget"]),
        quality_threshold=float(threshold) if threshold is not None else None,
        direction=direction,
        minimum_evidence_gain=margin,
        max_unsupported_prior_actions=int(prior_cap) if prior_cap is not None else None,
        allow_repeat_actions=bool(spec.get("allow_repeat_actions", False)),
        stop_at_threshold=bool(spec.get("stop_at_threshold", False)),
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
    rng = random.Random(f"egab-random:{task_id}:{seed}")

    def random_propose(_summary, actions):
        legal = [a for a in actions if not callable(is_action_applicable) or is_action_applicable(a)]
        if not legal:
            return {"_stop": "no_state_changing_action"}
        return {"next_action": rng.choice(legal), "reason": "uniform random legal action"}

    if arm_def["proposer"] == "egab":
        raw_propose = adapter.propose
    elif arm_def["proposer"] == "fixed":
        raw_propose = fixed_order_propose
    elif arm_def["proposer"] == "random":
        raw_propose = random_propose
    else:
        native_propose = getattr(adapter, "propose_base", None)
        if not callable(native_propose):
            raise ValueError("adapter must define an independent propose_base() for Base")
        raw_propose = native_propose

    # A provider error (e.g. gateway rate limiting) waits before the retry, so
    # transient 429s do not push an arm onto the fixed-order fallback.
    # With a max delay the wait doubles per consecutive error (exponential
    # backoff for account-level concurrency limits) and resets on success.
    retry_delay = float(spec.get("proposal_retry_delay_seconds", 0.0))
    max_retry_delay = float(spec.get("proposal_retry_max_delay_seconds", retry_delay))
    consecutive_errors = [0]

    def propose(summary, actions):
        proposal = raw_propose(summary, actions)
        if isinstance(proposal, dict) and proposal.get("_stop") == "proposal_error":
            consecutive_errors[0] += 1
            if retry_delay > 0:
                time.sleep(min(max_retry_delay, retry_delay * 2 ** (consecutive_errors[0] - 1)))
        else:
            consecutive_errors[0] = 0
        return proposal

    state = run_loop(
        config,
        valid_actions,
        propose,
        adapter.execute,
        task_id=task_id,
        initial_result=initial,
        external_prior=external_prior,
        run_context=arm_def["context"],
        # Only the arm's own feedback view applies; the run-spec diagnostic
        # reaches the EGAB arm alone.
        feedback_observation_mode=feedback_mode,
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
    state["arm_prior"] = arm_def["prior"]
    state["arm_feedback"] = feedback_mode
    state["arm_route_order"] = route_order
    state["arm_egab_view"] = egab_view
    state["incumbent_auc"] = _incumbent_auc(state, baseline_score, direction, config.budget)
    state["seed"] = seed
    state["direction"] = direction
    state["budget"] = config.budget
    state["quality_threshold"] = config.quality_threshold
    state["max_unsupported_prior_actions"] = config.max_unsupported_prior_actions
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
        # Share of proposer-chosen actions that were first in the presented list,
        # and that matched the fixed-order control. Fallback events are excluded.
        "first_choice_rate": _rate(state["history"], lambda event: event.get("presented_rank") == 0, "presented_rank"),
        "fixed_order_agreement_rate": _rate(state["history"], lambda event: event.get("fixed_order_agreement") is True, "fixed_order_agreement"),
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

    arms = _resolve_arms(payload)
    results: list[dict[str, Any]] = []
    for spec in specs:
        for arm in arms:
            results.append(_run_arm(factory, spec, arm, args.output))
    summary = {
        "contract_version": VERSION,
        "arms": list(arms),
        "runs": results,
        "run_count": len(results),
    }
    factorial = _factorial_summary(results)
    if factorial is not None:
        summary["factorial"] = factorial
    paired = _paired_summary(results)
    if paired is not None:
        summary["paired"] = paired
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
            "incumbent_auc",
            "arm_prior",
            "arm_feedback",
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
                    "incumbent_auc": row["incumbent_auc"],
                    "arm_prior": row["arm_prior"],
                    "arm_feedback": row["arm_feedback"],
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
