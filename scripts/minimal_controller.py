"""Small feedback loop for improving an existing autonomous agent.

EGAB deliberately does four things only: show a short external prior with
compact public feedback, accept one proposed next action, retain the best
result, and use the full evaluation budget. It is an outer controller, not a
planner or search algorithm.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse


MINIMAL_CONTROLLER_VERSION = "egab.minimal_controller.v3"
MAX_PRIOR_GUIDANCE_ITEMS = 4
MAX_PRIOR_GUIDANCE_LENGTH = 500
MAX_PRIOR_SOURCES = 5


@dataclass(frozen=True)
class ControllerConfig:
    budget: float
    quality_threshold: float | None = None
    direction: str = "higher"

    def __post_init__(self) -> None:
        budget = float(self.budget)
        threshold = (
            float(self.quality_threshold) if self.quality_threshold is not None else None
        )
        object.__setattr__(self, "budget", budget)
        object.__setattr__(self, "quality_threshold", threshold)
        if not isfinite(budget) or budget < 0:
            raise ValueError("budget must be a finite non-negative number")
        if self.direction not in {"higher", "lower"}:
            raise ValueError("direction must be 'higher' or 'lower'")
        if threshold is not None and not isfinite(threshold):
            raise ValueError("quality_threshold must be finite when provided")


def _better(score: float, incumbent: float | None, direction: str) -> bool:
    if incumbent is None:
        return True
    return score > incumbent if direction == "higher" else score < incumbent


def _objective_delta(score: float | None, reference: float | None, direction: str) -> float | None:
    """Return a signed delta where positive always means better."""
    if score is None or reference is None:
        return None
    return score - reference if direction == "higher" else reference - score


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


def normalize_external_prior(external_prior: Any) -> dict[str, list[str]] | None:
    """Validate a small, frozen source-grounded prior for one run."""
    if external_prior is None:
        return None
    if not isinstance(external_prior, Mapping):
        raise ValueError("external_prior must be an object")
    if set(external_prior) != {"guidance", "sources"}:
        raise ValueError("external_prior must contain only guidance and sources")

    guidance = external_prior.get("guidance")
    if (
        not isinstance(guidance, Sequence)
        or isinstance(guidance, (str, bytes))
        or not 1 <= len(guidance) <= MAX_PRIOR_GUIDANCE_ITEMS
    ):
        raise ValueError("external_prior.guidance must contain 1 to 4 strings")
    normalized_guidance: list[str] = []
    for item in guidance:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("external_prior.guidance entries must be non-empty strings")
        text = item.strip()
        if len(text) > MAX_PRIOR_GUIDANCE_LENGTH:
            raise ValueError("external_prior.guidance entries must be at most 500 characters")
        normalized_guidance.append(text)

    sources = external_prior.get("sources")
    if (
        not isinstance(sources, Sequence)
        or isinstance(sources, (str, bytes))
        or not 1 <= len(sources) <= MAX_PRIOR_SOURCES
    ):
        raise ValueError("external_prior.sources must contain 1 to 5 HTTPS URLs")
    normalized_sources: list[str] = []
    for item in sources:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("external_prior.sources entries must be HTTPS URLs")
        source = item.strip()
        parsed = urlparse(source)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("external_prior.sources entries must be HTTPS URLs")
        normalized_sources.append(source)

    return {"guidance": normalized_guidance, "sources": normalized_sources}


def new_state(
    config: ControllerConfig,
    *,
    task_id: str = "task",
    external_prior: Any = None,
) -> dict[str, Any]:
    prior = normalize_external_prior(external_prior)
    return {
        "contract_version": MINIMAL_CONTROLLER_VERSION,
        "task_id": task_id,
        "direction": config.direction,
        "budget_remaining": float(config.budget),
        "external_prior": prior,
        "current_candidate": None,
        "current_score": None,
        "best_candidate": None,
        "best_score": None,
        "last_action": None,
        "cost_to_success": None,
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
                        "objective_delta_from_incumbent": item.get(
                            "objective_delta_from_incumbent"
                        ),
                        "improved": item.get("improved"),
                        "feedback": item.get("feedback"),
                        "failure": item.get("failure"),
                        "proposal_reason": item.get("proposal_reason"),
                    }
                )
    return {
        "task_id": state.get("task_id"),
        "budget_remaining": state.get("budget_remaining"),
        "current_candidate": state.get("current_candidate"),
        "current_score": state.get("current_score"),
        "best_candidate": state.get("best_candidate"),
        "best_score": state.get("best_score"),
        "current_objective_delta": _objective_delta(
            state.get("current_score"),
            state.get("best_score"),
            str(state.get("direction", "higher")),
        ),
        "external_prior": deepcopy(state.get("external_prior")),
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
    candidate = result.get("candidate")
    if candidate is None:
        raise ValueError("result.candidate must be non-null")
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
    previous_best = next_state.get("best_score")
    objective_delta = _objective_delta(score, previous_best, config.direction)
    improved = not bool(result.get("failure")) and _better(
        score, previous_best, config.direction
    )
    next_state["budget_remaining"] = max(0.0, remaining - cost)
    next_state["last_action"] = action
    next_state["current_candidate"] = candidate
    next_state["current_score"] = score
    if improved:
        next_state["best_score"] = score
        next_state["best_candidate"] = candidate
    reached_quality = _reached(next_state["best_score"], config)
    if reached_quality and next_state["cost_to_success"] is None:
        next_state["cost_to_success"] = config.budget - next_state["budget_remaining"]
    if next_state["budget_remaining"] <= 0:
        next_state["stop_reason"] = "budget_exhausted"

    next_state.setdefault("history", []).append(
        {
            "round": len(next_state["history"]) + 1,
            "action": action,
            "cost": cost,
            "score": score,
            "objective_delta_from_incumbent": objective_delta,
            "improved": improved,
            "candidate": candidate,
            "feedback": result.get("feedback"),
            "failure": result.get("failure"),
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
    external_prior: Any = None,
) -> dict[str, Any]:
    """Run ``observe -> propose -> execute -> keep-best`` until budget exhaustion."""
    actions = _actions(valid_actions)
    state = new_state(config, task_id=task_id, external_prior=external_prior)
    if initial_result is not None:
        try:
            initial_score = float(initial_result["score"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("initial_result must contain a finite score") from error
        if not isfinite(initial_score):
            raise ValueError("initial_result must contain a finite score")
        state["best_score"] = initial_score
        state["current_candidate"] = initial_result.get("candidate")
        state["current_score"] = initial_score
        state["best_candidate"] = initial_result.get("candidate")
        if _reached(initial_score, config):
            state["cost_to_success"] = 0.0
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
    return state
