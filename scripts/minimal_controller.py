"""Small feedback loop for improving an existing autonomous agent.

EGAB deliberately does four things only: show compact public feedback, accept
one proposed next action, restore the best result after a failed edit, and stop
after success or stagnation. It is an outer controller, not a planner or search
algorithm.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
from typing import Any, Callable, Mapping, Sequence


MINIMAL_CONTROLLER_VERSION = "egab.minimal_controller.v1"


@dataclass(frozen=True)
class ControllerConfig:
    budget: float
    patience: int = 3
    quality_threshold: float | None = None
    direction: str = "higher"

    def __post_init__(self) -> None:
        budget = float(self.budget)
        patience = int(self.patience)
        threshold = (
            float(self.quality_threshold) if self.quality_threshold is not None else None
        )
        object.__setattr__(self, "budget", budget)
        object.__setattr__(self, "patience", patience)
        object.__setattr__(self, "quality_threshold", threshold)
        if not isfinite(budget) or budget < 0:
            raise ValueError("budget must be a finite non-negative number")
        if patience < 1:
            raise ValueError("patience must be at least 1")
        if self.direction not in {"higher", "lower"}:
            raise ValueError("direction must be 'higher' or 'lower'")
        if threshold is not None and not isfinite(threshold):
            raise ValueError("quality_threshold must be finite when provided")


def _better(score: float, incumbent: float | None, direction: str) -> bool:
    if incumbent is None:
        return True
    return score > incumbent if direction == "higher" else score < incumbent


def _reached(score: float | None, config: ControllerConfig) -> bool:
    if score is None or config.quality_threshold is None:
        return False
    return (
        score >= config.quality_threshold
        if config.direction == "higher"
        else score <= config.quality_threshold
    )


def _actions(valid_actions: Mapping[str, float] | Sequence[str]) -> dict[str, float]:
    if isinstance(valid_actions, str):
        raise ValueError("valid_actions must be a mapping or sequence of action names")
    actions = (
        {str(name): float(cost) for name, cost in valid_actions.items()}
        if isinstance(valid_actions, Mapping)
        else {str(name): 1.0 for name in valid_actions}
    )
    if not actions:
        raise ValueError("valid_actions must not be empty")
    if any(not name or not isfinite(cost) or cost <= 0 for name, cost in actions.items()):
        raise ValueError("every action must have a non-empty name and positive finite cost")
    return actions


def new_state(config: ControllerConfig, *, task_id: str = "task") -> dict[str, Any]:
    return {
        "contract_version": MINIMAL_CONTROLLER_VERSION,
        "task_id": task_id,
        "budget_remaining": float(config.budget),
        "best_candidate": None,
        "best_score": None,
        "last_action": None,
        "no_improvement_rounds": 0,
        "cost_to_success": None,
        "wasted_actions": 0,
        "stop_reason": None,
        "history": [],
    }


def compact_summary(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return only the public state needed for the next proposal."""
    history = state.get("history", [])
    recent_history = []
    if isinstance(history, Sequence) and not isinstance(history, (str, bytes)):
        for item in history[-3:]:
            if isinstance(item, Mapping):
                recent_history.append(
                    {
                        "round": item.get("round"),
                        "action": item.get("action"),
                        "score": item.get("score"),
                        "improved": item.get("improved"),
                        "feedback": item.get("feedback"),
                        "failure": item.get("failure"),
                        "rolled_back": item.get("rolled_back", False),
                        "proposal_reason": item.get("proposal_reason"),
                    }
                )
    return {
        "task_id": state.get("task_id"),
        "budget_remaining": state.get("budget_remaining"),
        "best_candidate": state.get("best_candidate"),
        "best_score": state.get("best_score"),
        "no_improvement_rounds": state.get("no_improvement_rounds", 0),
        "actions_used": len(history) if isinstance(history, Sequence) else 0,
        "recent_history": recent_history,
    }


def choose_action(
    proposal: Any,
    state: Mapping[str, Any],
    valid_actions: Mapping[str, float] | Sequence[str],
) -> tuple[str | None, str]:
    """Validate the single proposed action.

    The proposer owns prioritisation. EGAB only enforces the action allow-list,
    budget, and exact-repeat rule.
    """
    actions = _actions(valid_actions)
    remaining = float(state.get("budget_remaining", 0))
    previous = state.get("last_action")
    if not isinstance(proposal, Mapping):
        return None, "invalid_proposal"
    name = str(proposal.get("next_action", ""))
    if name not in actions:
        return None, "invalid_action"
    if actions[name] > remaining:
        return None, "action_exceeds_budget"
    if name == previous:
        return None, "immediate_repeat"
    return name, "proposed"


def update_state(
    state: Mapping[str, Any],
    result: Mapping[str, Any],
    config: ControllerConfig,
    *,
    proposal_reason: Any = None,
) -> dict[str, Any]:
    """Record one result, retain the best candidate, and apply stop rules."""
    next_state = deepcopy(dict(state))
    action = result.get("action")
    if not isinstance(action, str) or not action:
        raise ValueError("result.action must be non-empty text")
    try:
        cost = float(result.get("cost", 1.0))
        score = float(result["score"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("result must contain finite score and cost") from error
    if not isfinite(cost) or cost <= 0 or not isfinite(score):
        raise ValueError("result score must be finite and cost must be positive")

    remaining = float(next_state.get("budget_remaining", 0))
    if cost > remaining + 1e-9:
        raise ValueError("result cost exceeds remaining budget")
    improved = not bool(result.get("failure")) and _better(
        score, next_state.get("best_score"), config.direction
    )
    next_state["budget_remaining"] = max(0.0, remaining - cost)
    next_state["last_action"] = action
    if improved:
        next_state["best_score"] = score
        next_state["best_candidate"] = result.get("candidate")
        next_state["no_improvement_rounds"] = 0
    else:
        next_state["no_improvement_rounds"] = int(next_state["no_improvement_rounds"]) + 1
    wasted = bool(result.get("failure")) or not improved
    if wasted:
        next_state["wasted_actions"] = int(next_state.get("wasted_actions", 0)) + 1

    reached_quality = _reached(next_state["best_score"], config)
    if reached_quality:
        next_state["stop_reason"] = "quality_threshold"
        if next_state["cost_to_success"] is None:
            next_state["cost_to_success"] = config.budget - next_state["budget_remaining"]
    elif next_state["no_improvement_rounds"] >= config.patience:
        next_state["stop_reason"] = "patience"
    elif next_state["budget_remaining"] <= 0:
        next_state["stop_reason"] = "budget_exhausted"

    next_state.setdefault("history", []).append(
        {
            "round": len(next_state["history"]) + 1,
            "action": action,
            "cost": cost,
            "score": score,
            "improved": improved,
            "wasted": wasted,
            "candidate": result.get("candidate"),
            "feedback": result.get("feedback"),
            "failure": result.get("failure"),
            "rolled_back": False,
            "proposal_reason": proposal_reason,
            "best_score": next_state["best_score"],
            "budget_remaining": next_state["budget_remaining"],
            "stop_reason": next_state["stop_reason"],
        }
    )
    return next_state


def run_loop(
    config: ControllerConfig,
    valid_actions: Mapping[str, float] | Sequence[str],
    propose: Callable[[dict[str, Any], Sequence[str]], Any],
    execute: Callable[[str, float], Mapping[str, Any]],
    *,
    task_id: str = "task",
    initial_result: Mapping[str, Any] | None = None,
    restore_incumbent: Callable[[Any], None] | None = None,
) -> dict[str, Any]:
    """Run ``observe -> propose -> execute -> keep-or-restore`` until stopping."""
    actions = _actions(valid_actions)
    state = new_state(config, task_id=task_id)
    if initial_result is not None:
        try:
            initial_score = float(initial_result["score"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("initial_result must contain a finite score") from error
        if not isfinite(initial_score):
            raise ValueError("initial_result must contain a finite score")
        state["best_score"] = initial_score
        state["best_candidate"] = initial_result.get("candidate")
        if _reached(initial_score, config):
            state["cost_to_success"] = 0.0
            state["stop_reason"] = "quality_threshold"
    if state["stop_reason"] is None and state["budget_remaining"] <= 0:
        state["stop_reason"] = "budget_exhausted"

    while state["stop_reason"] is None:
        available = tuple(
            name
            for name, cost in actions.items()
            if cost <= float(state["budget_remaining"])
            and name != state.get("last_action")
        )
        if not available:
            state["stop_reason"] = "no_affordable_action"
            break
        try:
            proposal = propose(compact_summary(state), available)
        except Exception:
            state["stop_reason"] = "proposal_error"
            break

        if isinstance(proposal, Mapping) and proposal.get("_stop"):
            state["stop_reason"] = str(proposal["_stop"])
            break
        action, selection = choose_action(proposal, state, actions)
        if action is None:
            state["stop_reason"] = selection
            break

        raw_result = execute(action, actions[action])
        if not isinstance(raw_result, Mapping):
            raise TypeError("execute must return a mapping")
        result = dict(raw_result)
        returned_action = result.get("action")
        if returned_action is not None and returned_action != action:
            raise ValueError(f"execute returned action {returned_action!r}, expected {action!r}")
        result["action"] = action
        result.setdefault("cost", actions[action])
        state = update_state(
            state,
            result,
            config,
            proposal_reason=proposal.get("reason"),
        )
        event = state["history"][-1]
        if (
            restore_incumbent is not None
            and not event["improved"]
            and state["best_candidate"] is not None
        ):
            restore_incumbent(deepcopy(state["best_candidate"]))
            event["rolled_back"] = True
    return state
