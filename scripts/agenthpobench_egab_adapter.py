"""AgentHPOBench adapter for the minimal EGAB three-arm runner.

This adapter keeps benchmark-specific code at the edge. The controller sees
only action ids, public metric feedback, and the current incumbent. Set
``provider`` to ``codex`` for a real proposer or ``scripted`` for a deterministic
CPU smoke run.
"""

from __future__ import annotations

import hashlib
import json
import os
from math import isfinite
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote


BENCHMARK_ROOT = Path(os.environ.get("EGAB_AGENTHPOBENCH_ROOT", "/workspace/external/agenthpobench"))


def _load_benchmark_runtime():
    """Load the optional AgentHPOBench integration only for real adapter runs."""
    try:
        from scripts import run_agenthpobench_sequential_pilot as runtime
    except ModuleNotFoundError as error:
        if error.name not in {"scripts", "scripts.run_agenthpobench_sequential_pilot"}:
            raise
        try:
            import run_agenthpobench_sequential_pilot as runtime
        except ModuleNotFoundError as fallback_error:
            raise RuntimeError(
                "AgentHPOBench execution requires "
                "scripts/run_agenthpobench_sequential_pilot.py"
            ) from fallback_error
    return runtime


def _action_id(key: str, value: Any) -> str:
    encoded = quote(json.dumps(value, ensure_ascii=False, sort_keys=True), safe="")
    return f"set:{quote(key, safe='')}={encoded}"


def _decode_action(action: str) -> tuple[str, Any]:
    if not action.startswith("set:") or "=" not in action:
        raise ValueError(f"invalid AgentHPOBench action: {action}")
    key, raw = action[4:].split("=", 1)
    return unquote(key), json.loads(unquote(raw))


def _action_key(action: Any) -> str | None:
    """Return the changed hyperparameter key for a well-formed action."""
    if not isinstance(action, str):
        return None
    try:
        return _decode_action(action)[0]
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


METRIC_ALIASES = {"roc_auc": ("test_auc",), "auc": ("test_auc",)}


def _resolve_metric_key(metric: str, metrics: dict[str, Any]) -> str:
    """Map task metadata's metric name onto the key the evaluator actually emits."""
    if metric in metrics:
        return metric
    for alias in METRIC_ALIASES.get(metric, ()):
        if alias in metrics:
            return alias
    raise KeyError(f"metric {metric!r} not in evaluator output keys {sorted(metrics)}")


def _minimum_public_gain(run_spec: dict[str, Any]) -> float:
    """Return the preregistered public-effect floor, shared by every arm.

    Reads the same keys as ``run_egab_experiment.py`` so the adapter's
    incumbent and the controller's incumbent use one acceptance margin.
    """
    try:
        value = float(run_spec.get("acceptance_margin", run_spec.get("minimum_public_gain", 0.0)))
    except (TypeError, ValueError) as error:
        raise ValueError("minimum_public_gain must be numeric") from error
    if not isfinite(value) or value < 0:
        raise ValueError("minimum_public_gain must be finite and non-negative")
    return value


# Environment that can change an evaluator's score; part of the cache key.
CACHE_ENV_KEYS = (
    "AUTOREP_SPACE_VARIANT",
    "EGAB_AGENTHPOBENCH_CPU_ONLY",
    "CUDA_VISIBLE_DEVICES",
    "NOISYGL_CUDA_VISIBLE_DEVICES",
    "TIMEXER_CUDA_VISIBLE_DEVICES",
    "QWEN_CUDA_VISIBLE_DEVICES",
)


def evaluator_fingerprint(benchmark_root: Path, task_id: str, runtime_file: Path | None = None) -> str:
    """Hash the task's evaluator sources, shared task helpers, and device env.

    Libraries outside ``tasks/main`` are not covered: clear the cache after
    upgrading the benchmark environment.
    """
    digest = hashlib.sha256()
    task_dir = Path(benchmark_root) / "tasks" / "main" / task_id
    files = sorted(task_dir.glob("*.py")) + sorted(task_dir.parent.glob("*.py"))
    if runtime_file is not None:
        files.append(Path(runtime_file))
    for path in files:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    for key in CACHE_ENV_KEYS:
        digest.update(f"{key}={os.environ.get(key, '')}".encode())
    return digest.hexdigest()[:16]


def cached_eval(run_eval, cache_dir: Path, fingerprint: str, seed: int, stats: dict[str, int]):
    """Wrap ``run_task_eval`` with a disk cache for deterministic evaluators.

    The key is task, seed, canonical config, and evaluator fingerprint. A hit
    returns the stored metrics with this call's label and trial index and
    ``cache_hit: true``; budget accounting is unchanged.
    """
    cache_dir = Path(cache_dir)

    def wrapped(task_id, module, label, trial_idx, config):
        key_text = json.dumps(
            {"task": task_id, "seed": int(seed), "config": config, "evaluator": fingerprint},
            sort_keys=True,
            default=str,
        )
        path = cache_dir / task_id / f"{hashlib.sha256(key_text.encode()).hexdigest()}.json"
        if path.is_file():
            stored = json.loads(path.read_text(encoding="utf-8"))
            stats["hits"] = stats.get("hits", 0) + 1
            return {**stored, "trial": trial_idx, "kind": label, "config": dict(config), "cache_hit": True}
        result = run_eval(task_id, module, label, trial_idx, config)
        stats["misses"] = stats.get("misses", 0) + 1
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(result, sort_keys=True, default=str) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return result

    return wrapped


def _fresh_step_dir(root: Path, name: str) -> Path:
    """Create a new step directory; retried proposals get a numbered suffix."""
    path = root / name
    attempt = 1
    while path.exists():
        attempt += 1
        path = root / f"{name}-retry{attempt}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def _meaningful_public_improvement(
    score: float,
    incumbent: float | None,
    direction: str,
    minimum_gain: float,
) -> bool:
    """Accept a candidate only when its public gain clears the frozen floor."""
    if incumbent is None:
        return True
    delta = score - incumbent if direction == "higher" else incumbent - score
    return delta > minimum_gain


def _proposal_schema(actions: list[str]) -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "required": ["next_action", "reason", "route", "prior_used", "revisit", "guidance_refs"],
        "properties": {
            "next_action": {"type": "string", "enum": actions},
            "reason": {"type": "string", "minLength": 1, "maxLength": 500},
            "route": {"type": ["string", "null"], "minLength": 1, "maxLength": 200},
            "prior_used": {"type": ["boolean", "null"]},
            "revisit": {"type": ["boolean", "null"]},
            "guidance_refs": {"type": ["array", "null"], "items": {"type": "integer", "minimum": 0}, "maxItems": 4},
        },
    }


def _prioritize_routes(actions: list[str], summary: dict[str, Any]) -> list[str]:
    """Order, but never remove, legal actions using compact public memory."""
    memory = summary.get("route_memory")
    prior = summary.get("external_prior")
    hints = prior.get("route_hints", []) if isinstance(prior, dict) else []
    if isinstance(prior, dict) and prior.get("contract_version") == "egab.external_prior.v2":
        # Search cards are not evidence.  Only a read, action-bound v2 hint at
        # medium/high confidence may alter the route order.
        evidence_by_id = {
            item.get("evidence_id"): item
            for item in prior.get("evidence", [])
            if isinstance(item, dict)
            and isinstance(item.get("evidence_id"), str)
            and item.get("read_status") == "read"
        }
        hints = [
            item
            for item in hints
            if isinstance(item, dict)
            and item.get("confidence") in {"medium", "high"}
            and isinstance(item.get("evidence_ids"), list)
            and bool(item["evidence_ids"])
            and all(evidence_id in evidence_by_id for evidence_id in item["evidence_ids"])
            and all(
                evidence_by_id[evidence_id].get("guidance_index")
                == item.get("guidance_index")
                for evidence_id in item["evidence_ids"]
            )
        ]
    if not isinstance(prior, dict) and isinstance(summary.get("prior_status"), list):
        # After cold start the full prior is hidden, so rank from the
        # controller-settled status: keep hints for untested or supported
        # items and drop low-confidence and contradicted ones.
        hints = [
            hint
            for record in summary["prior_status"]
            if isinstance(record, dict) and record.get("status") in {"untested", "supported"}
            for hint in record.get("hint_actions", [])
            if isinstance(hint, dict) and hint.get("confidence") in {None, "medium", "high"}
        ]
    hint_order = {
        item.get("action"): index
        for index, item in enumerate(hints)
        if isinstance(item, dict) and isinstance(item.get("action"), str)
    }
    if isinstance(memory, list):
        memory_items = memory
    else:
        # Compact views omit route_memory; rank from the recent window so a
        # just-tested route is not treated as untested.
        recent = summary.get("recent_history")
        memory_items = [
            {"action": item.get("action"), "status": item.get("evidence_status")}
            for item in recent
            if isinstance(item, dict) and isinstance(item.get("action"), str)
        ] if isinstance(recent, list) else []
    if not memory_items and not hint_order:
        return list(actions)
    status_by_action = {
        item.get("action"): item.get("status")
        for item in memory_items
        if isinstance(item, dict) and isinstance(item.get("action"), str)
    }
    action_costs = summary.get("action_costs", {})
    if not isinstance(action_costs, dict):
        action_costs = {}
    priority = {
        None: 0,  # untested route
        "improved": 1,
        "tentative_improvement": 2,
        "neutral": 3,
        "regressed": 4,
        "failed": 5,
    }
    original_order = {action: index for index, action in enumerate(actions)}
    decision_focus = summary.get("decision_focus")
    anchor = summary.get("incumbent_anchor")
    anchor_action = anchor.get("action") if isinstance(anchor, dict) else summary.get("best_action")
    anchor_key = _action_key(anchor_action)
    feedback_signal = summary.get("feedback_signal")
    last_action = (
        feedback_signal.get("last_action")
        if isinstance(feedback_signal, dict)
        else None
    )
    last_key = _action_key(last_action)

    def focus_priority(action: str) -> int:
        key = _action_key(action)
        if decision_focus in {"refine_same_factor", "test_complementary_change"} and anchor_key is not None:
            return 0 if key == anchor_key else 1
        if decision_focus in {
            "test_nearby_sibling",
            "explore_without_composition",
            "pivot_from_regression",
        } and last_key is not None:
            return 0 if key == last_key else 1
        return 0

    def safe_cost(action: str) -> float:
        try:
            cost = float(action_costs.get(action, 1.0))
        except (TypeError, ValueError):
            return 1.0
        return cost if isfinite(cost) and cost > 0 else 1.0

    has_feedback_focus = decision_focus in {
        "refine_same_factor",
        "test_nearby_sibling",
        "explore_without_composition",
        # Retain compatibility with already frozen v1 traces.
        "test_complementary_change",
        "pivot_from_regression",
    }

    def hint_priority(action: str) -> tuple[int, int]:
        if action not in hint_order or action in status_by_action:
            return (1, len(hint_order))
        return (0, hint_order[action])

    return sorted(
        actions,
        key=lambda action: (
            # Once public feedback exists, the same-factor recovery/refinement
            # focus outranks an untested prior hint in another factor. At cold
            # start every action ties here and the admitted prior leads.
            focus_priority(action) if has_feedback_focus else 0,
            # A prior is a cold-start hint, not a license to repeat a route
            # that public feedback has already tested and contradicted.
            *hint_priority(action),
            priority.get(status_by_action.get(action), 0),
            safe_cost(action),
            original_order[action],
        ),
    )


class AgentHPOBenchAdapter:
    name = "agenthpobench-minimal-adapter"

    def __init__(self, task_id: str, seed: int, arm: str, output_dir: Path, run_spec: dict[str, Any]):
        runtime = _load_benchmark_runtime()
        if task_id not in runtime.TASKS:
            raise ValueError(f"unsupported AgentHPOBench task: {task_id}")
        self.task_id = task_id
        self.seed = seed
        self.arm = arm
        self.output_dir = Path(output_dir)
        self.run_spec = run_spec
        self.task = runtime.TASKS[task_id]
        self.module = runtime.load_task_module(BENCHMARK_ROOT, task_id, self.output_dir, seed)
        self.search_space = runtime.task_search_space(self.task, self.module)
        self.current = runtime.task_base_config(self.task, self.module, self.search_space)
        self._run_task_eval = runtime.run_task_eval
        # Opt-in: evaluators are deterministic per (task, seed, config), so a
        # shared cache lets arms and reruns reuse scores instead of retraining.
        self.cache_stats: dict[str, int] | None = None
        cache_dir = run_spec.get("eval_cache_dir")
        if cache_dir:
            self.cache_stats = {"hits": 0, "misses": 0}
            fingerprint = evaluator_fingerprint(BENCHMARK_ROOT, task_id, Path(runtime.__file__))
            self._run_task_eval = cached_eval(runtime.run_task_eval, Path(cache_dir), fingerprint, seed, self.cache_stats)
        # Runtime metadata normalizes direction to "higher"/"lower"; accept the raw form too.
        self.direction = "higher" if self.task["direction"] in {"higher", "higher_is_better"} else "lower"
        self.history: list[dict[str, Any]] = []
        baseline = self._run_task_eval(task_id, self.module, "baseline", 0, self.current)
        self.metric = _resolve_metric_key(str(self.task["metric"]), baseline["metrics"])
        self.history.append(baseline)
        # Edits start from the incumbent: a trial that does not clear the
        # shared acceptance margin is scored but not built upon.
        self._minimum_gain = _minimum_public_gain(run_spec)
        self._incumbent = dict(self.current)
        self._incumbent_score = float(baseline["metrics"][self.metric])
        self._step = 0
        self._actions = self._build_actions()
        self.provider_kind = str(run_spec.get("provider", "scripted"))
        # "compact" is the controller's bounded view; "superset" is Base's full
        # request and prompt plus EGAB fields, so the arms differ only by EGAB.
        self.egab_view = str(run_spec.get("egab_view", "compact"))
        if self.egab_view not in {"compact", "superset"}:
            raise ValueError("egab_view must be 'compact' or 'superset'")
        self._pending_reason: tuple[str, str] | None = None
        self._trial_notes: dict[int, dict[str, Any]] = {}
        self.route_order = str(run_spec.get("route_order", "controller"))
        if self.route_order not in {"controller", "neutral"}:
            raise ValueError("route_order must be 'controller' or 'neutral'")
        self.provider = None
        self.schema_path = self.output_dir / "action_schema.json"
        self.schema_path.write_text(
            json.dumps(_proposal_schema(self._actions), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if self.provider_kind == "codex":
            self.provider = runtime.CodexProposalProvider(
                codex_bin=str(run_spec.get("codex_bin", "codex")),
                model=str(run_spec.get("model", os.environ.get("AGENTHPOBENCH_MODEL", "gpt-5.6-sol"))),
                reasoning_effort=str(run_spec.get("reasoning_effort", "medium")),
                timeout_seconds=int(run_spec.get("timeout_seconds", 180)),
                schema_path=self.schema_path,
            )
        elif self.provider_kind != "scripted":
            raise ValueError("provider must be 'scripted' or 'codex'")

    def _build_actions(self) -> list[str]:
        actions: list[str] = []
        # Put a useful one-factor change first for deterministic controls.
        preferred = ["scaler", "down_sampling_layers", "ycond", "n_t", "C"]
        keys = preferred + [key for key in self.search_space if key not in preferred]
        for key in keys:
            if key not in self.search_space:
                continue
            for value in self.search_space[key]["choices"]:
                actions.append(_action_id(key, value))
        if not actions:
            raise ValueError(f"no mutable actions for {self.task_id}")
        return actions

    def valid_actions(self):
        return {action: 1.0 for action in self._actions}

    def initial_result(self):
        metric = float(self.history[0]["metrics"][self.metric])
        return {"score": metric, "candidate": dict(self.current), "feedback": f"baseline {self.metric}={metric:.6f}"}

    def is_action_applicable(self, action: str) -> bool:
        key, value = _decode_action(action)
        return key in self.search_space and self.current.get(key) != value

    def _first_action(self) -> str:
        for action in self._actions:
            key, value = _decode_action(action)
            if self.current.get(key) != value:
                return action
        return self._actions[0]

    def propose_base(self, summary, actions):
        if self.provider_kind != "codex":
            return {"next_action": self._first_action()}
        legal_actions = [action for action in actions if self.is_action_applicable(action)]
        if not legal_actions:
            return {"_stop": "no_state_changing_action"}
        request = self._base_request(summary, legal_actions)
        step_dir = _fresh_step_dir(self.output_dir / "agent_steps", f"base-step-{self._step + 1:02d}")
        (step_dir / "agent_visible_request.json").write_text(
            json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        result = self.provider.propose(self._base_prompt(request), step_dir)
        if result.error or not result.payload:
            return {"_stop": "proposal_error"}
        action = result.payload.get("next_action")
        if action not in legal_actions:
            return {"_stop": "invalid_action"}
        return {
            "next_action": action,
            "reason": str(result.payload["reason"]),
            "parse_repaired": bool(getattr(result, "repaired", False)),
            **self._order_metadata(action, legal_actions, legal_actions),
        }

    def _base_request(self, summary, legal_actions: list[str]) -> dict[str, Any]:
        """Native reference: the full public trial log, no EGAB fields or cues."""
        return {
            "task_id": self.task_id,
            "seed": self.seed,
            "metric": self.metric,
            "direction": self.direction,
            "current_config": dict(self.current),
            "budget_remaining": summary.get("budget_remaining"),
            "history": [
                {"step": item["trial"], "config": item["config"], "score": item["metrics"][self.metric]}
                for item in self.history
            ],
            "legal_actions": legal_actions,
        }

    # Shared by Base and the superset EGAB view, so the superset prompt is this
    # text plus an EGAB addendum and nothing is removed.
    BASE_INSTRUCTIONS = (
        "You are tuning one hyperparameter at a time for a fixed-budget "
        "AgentHPOBench task. Use only the public JSON below; never use hidden "
        "labels, benchmark source files, or endpoint information. history lists "
        "every evaluated configuration and its public score. current_config is "
        "the best configuration found so far; each action changes one factor of "
        "it. Choose one next_action from legal_actions that you expect to "
        "improve the best score, and give a short reason. "
    )

    def _base_prompt(self, request: dict[str, Any]) -> str:
        # Deliberately free of EGAB search rules so Base is an independent
        # reference, not the EGAB prompt with an empty summary.
        return (
            self.BASE_INSTRUCTIONS
            + "Set route, prior_used, revisit, and guidance_refs to null.\n\n"
            + json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True)
        )

    def _superset_request(self, summary, legal_actions: list[str]) -> dict[str, Any]:
        """Base's request with EGAB fields added; no Base field is dropped."""
        request = self._base_request(summary, legal_actions)
        for entry in request["history"]:
            entry.update(self._trial_notes.get(int(entry["step"]), {}))
        request["best_score"] = getattr(self, "_incumbent_score", None)
        for field in ("external_prior", "prior_status"):
            if field in summary:
                request[field] = summary[field]
        return request

    def _superset_prompt(self, request: dict[str, Any]) -> str:
        addendum = (
            "Each history entry after the baseline also records the action taken, "
            "your earlier reason for it, and whether it beat the best score at the "
            "time (outcome improved or not_improved). Use these to avoid repeating "
            "a reasoning line the scores already rejected. "
        )
        if "external_prior" in request:
            addendum += (
                "external_prior is advisory source guidance, not ground truth; test "
                "it against public scores and drop any item they contradict. "
            )
        if "prior_status" in request:
            addendum += (
                "prior_status settles each guidance item as untested, supported, "
                "inconclusive, contradicted, or withdrawn; do not spend actions on "
                "a contradicted or withdrawn item. Set guidance_refs to the guidance_index values "
                "your action tests, or null, and set prior_used accordingly. "
            )
        else:
            addendum += "Set prior_used to false and guidance_refs to null. "
        return (
            self.BASE_INSTRUCTIONS
            + addendum
            + "Set route and revisit to null.\n\n"
            + json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True)
        )

    def _public_summary(
        self, summary: dict[str, Any], legal_actions: list[str]
    ) -> dict[str, Any]:
        recent_history = summary.get("recent_history")
        if not isinstance(recent_history, list):
            # Base keeps its native trajectory; EGAB supplies a bounded one.
            recent_history = [
                {
                    "step": item["trial"],
                    "config": item["config"],
                    "score": item["metrics"][self.metric],
                }
                for item in self.history
            ]
        best_config = summary.get("best_candidate")
        current_vs_best = {}
        if isinstance(best_config, dict):
            current_vs_best = {
                key: {"current": self.current.get(key), "best": best_config.get(key)}
                for key in sorted(set(self.current) | set(best_config))
                if self.current.get(key) != best_config.get(key)
            }
        raw_costs = summary.get("action_costs", {})
        if not isinstance(raw_costs, dict):
            raw_costs = {}

        def visible_cost(action: str) -> float:
            try:
                cost = float(raw_costs.get(action, 1.0))
            except (TypeError, ValueError):
                return 1.0
            return cost if isfinite(cost) and cost > 0 else 1.0

        request = {
            "task_id": self.task_id,
            "seed": self.seed,
            "metric": self.metric,
            "direction": self.direction,
            "current_config": dict(self.current),
            "current_score": summary.get("current_score"),
            "best_config": best_config,
            "best_score": summary.get("best_score"),
            "incumbent_anchor": summary.get("incumbent_anchor"),
            "current_objective_delta": summary.get("current_objective_delta"),
            "current_vs_best": current_vs_best,
            "budget_remaining": summary.get("budget_remaining"),
            "minimum_evidence_gain": summary.get("minimum_evidence_gain", 0.0),
            "history": recent_history,
            "legal_actions": legal_actions,
        }
        # Uniform costs and an empty current-vs-best diff carry no choice
        # information, so they are left out of the proposer request.
        costs = {action: visible_cost(action) for action in legal_actions}
        if len(set(costs.values())) > 1:
            request["action_costs"] = costs
        if not current_vs_best:
            request.pop("current_vs_best")
        # Edits start from the incumbent, so current normally equals best.
        # Then best_config, current_score, and a zero delta only repeat
        # current_config and best_score. Masked views (None) are kept.
        if (
            best_config == request["current_config"]
            and request["current_score"] is not None
            and request["current_score"] == request["best_score"]
        ):
            for field in ("best_config", "current_score", "current_objective_delta"):
                request.pop(field)
        if not request["minimum_evidence_gain"]:
            request.pop("minimum_evidence_gain")
        # Duplicates and optional cue groups are forwarded only when the
        # controller's proposer view includes them.
        for field in ("best_action", "best_route", "feedback_signal", "decision_focus", "route_memory", "search_metrics"):
            if field in summary:
                request[field] = summary[field]
        external_prior = summary.get("external_prior")
        if isinstance(external_prior, dict):
            request["external_prior"] = external_prior
        if isinstance(summary.get("prior_status"), list):
            request["prior_status"] = summary["prior_status"]
        if "external_prior_hash" in summary:
            request["external_prior_hash"] = summary.get("external_prior_hash")
        if "prior_available" in summary:
            request["prior_available"] = bool(summary.get("prior_available", False))
            request["prior_exposed"] = bool(summary.get("prior_exposed", False))
        return request

    def _order_metadata(self, action: str, presented: list[str], native: list[str]) -> dict[str, Any]:
        """Record where the chosen action sat, to measure order anchoring."""
        return {
            "presented_rank": presented.index(action) if action in presented else None,
            "presented_count": len(presented),
            "fixed_order_agreement": bool(native) and action == native[0],
        }

    def propose(self, summary, actions):
        native_order = [action for action in actions if self.is_action_applicable(action)]
        if not native_order:
            return {"_stop": "no_state_changing_action"}
        # "controller" presents the controller's route ranking; "neutral"
        # keeps the native action order so the LLM's own choice is measurable.
        superset = getattr(self, "egab_view", "compact") == "superset"
        # The superset view keeps Base's native order, so ranking is not a confound.
        if self.route_order == "controller" and not superset:
            legal_actions = _prioritize_routes(native_order, summary)
        else:
            legal_actions = list(native_order)
        if self.provider_kind == "scripted":
            # A deterministic public-feedback policy for smoke and regression tests.
            return {"next_action": legal_actions[0], **self._order_metadata(legal_actions[0], legal_actions, native_order)}
        if superset:
            request = self._superset_request(summary, legal_actions)
            prompt = self._superset_prompt(request)
        else:
            request = self._public_summary(summary, legal_actions)
            prompt = self._egab_prompt(request)
        step_dir = _fresh_step_dir(self.output_dir / "agent_steps", f"step-{self._step + 1:02d}")
        (step_dir / "agent_visible_request.json").write_text(
            json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        result = self.provider.propose(prompt, step_dir)
        if result.error or not result.payload:
            return {"_stop": "proposal_error"}
        action = result.payload.get("next_action")
        if action not in legal_actions:
            return {"_stop": "invalid_action"}
        self._pending_reason = (action, str(result.payload["reason"]))
        proposal = {
            "next_action": action,
            "reason": str(result.payload["reason"]),
            "parse_repaired": bool(getattr(result, "repaired", False)),
            **self._order_metadata(action, legal_actions, native_order),
        }
        if isinstance(result.payload.get("route"), str):
            proposal["route"] = result.payload["route"]
        if isinstance(result.payload.get("prior_used"), bool):
            proposal["prior_used"] = result.payload["prior_used"]
        if isinstance(result.payload.get("revisit"), bool):
            proposal["revisit"] = result.payload["revisit"]
        if isinstance(result.payload.get("guidance_refs"), list):
            proposal["guidance_refs"] = result.payload["guidance_refs"]
        return proposal

    def _egab_prompt(self, request: dict[str, Any]) -> str:
        prior_rule = ""
        if "external_prior" in request:
            prior_rule = (
                "Use external_prior only to rank routes that public evidence has not "
                "tested. It is advisory, not ground truth. If observed public scores "
                "contradict it, change direction and do not blindly repeat it. "
            )
        if "prior_status" in request:
            prior_rule += (
                "prior_status is the controller's public settlement of each external "
                "guidance item: untested, supported, inconclusive, or contradicted. "
                "Prefer untested items, build on supported ones, and do not spend "
                "actions on a contradicted item. withdrawn means the prior used its "
                "allowance of actions without support: ignore every withdrawn item "
                "and choose from public evidence alone. Set guidance_refs to the "
                "guidance_index values your action tests, or null if none. "
            )
        # Describe optional fields only when the proposer view includes them.
        cue_rules = {
            "route_memory": (
                "Use route_memory as a compact public log of every tested route. "
                if "route_memory" in request else ""
            ),
            "search_metrics": (
                "Use search_metrics only as a compact audit summary; prioritize public "
                "outcomes and legal actions over any aggregate count. "
                if "search_metrics" in request else ""
            ),
            "best_action": (
                "Treat best_action and best_route as incumbent anchors: preserve the "
                "route that produced the best public score while comparing its untried "
                "siblings. "
                if "best_action" in request else ""
            ),
            # The same-factor search policy is a hand-written cue, so it is only
            # given when the decision_focus ablation is switched on.
            "decision_focus": (
                "Follow decision_focus as a descriptive cue: test_nearby_sibling means "
                "stay in the same factor but avoid the exact failed action; "
                "refine_same_factor means compare another sibling from the retained "
                "incumbent. If the latest trial did not improve, compare an untried "
                "value in the same factor before leaving that factor; if it improved "
                "meaningfully, compare one untried sibling in the same factor. These "
                "cues do not change legal_actions. "
                if "decision_focus" in request else ""
            ),
        }
        order_rule = (
            "legal_actions is sorted by a controller heuristic over public evidence. "
            "It is not a recommendation: choose on task reasoning, and a later entry "
            "is as acceptable as the first. "
            if self.route_order == "controller"
            else "legal_actions is in a fixed native order that carries no preference. "
        )
        return (
            "You are choosing one legal hyperparameter intervention for a fixed-budget "
            "AgentHPOBench task. Use only the public JSON below. Return one JSON object "
            "with next_action from legal_actions and a short reason. Never use "
            "hidden labels, benchmark source files, or endpoint information. A history "
            "entry connects a proposal_reason to its observed score. Use that evidence "
            "to choose one change expected to beat best_score. Changing a different "
            "factor, including model_family, is allowed at any step. "
            + (
                "current_objective_delta is direction-normalized: positive is better and "
                "negative is worse. "
                if "current_objective_delta" in request else ""
            )
            + (
                "A small positive delta below minimum_evidence_gain is tentative: do not "
                "stack another factor on it. "
                if "minimum_evidence_gain" in request else ""
            )
            + cue_rules["route_memory"]
            + "Prefer untested actions. "
            "If you select a regressed or failed action, set revisit=true and explain "
            "why that exact retry is informative. Do not retry weak actions without "
            "justification. "
            + order_rule
            + (
                "Use action_costs when choosing between otherwise similar routes: "
                "prefer a cheaper legal action when it preserves expected search value. "
                if "action_costs" in request else ""
            )
            + "Never choose an action outside legal_actions. "
            + cue_rules["search_metrics"]
            + cue_rules["best_action"]
            + "A recent regression does not erase the incumbent. "
            "Use incumbent_anchor as the compact score-and-reason record for the "
            "best observed route; the history entry with incumbent_event=true is "
            "the trial that produced it and always stays in the window. "
            + cue_rules["decision_focus"]
            + prior_rule
            + "Return one action. If external_prior influenced the choice, set "
            + "prior_used=true; otherwise set it to false. You may include a short "
            + "route label.\n\n"
            + json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True)
        )

    def execute(self, action: str, cost: float):
        key, value = _decode_action(action)
        if key not in self.search_space or value not in self.search_space[key]["choices"]:
            raise ValueError(f"action is outside search space: {action}")
        candidate = dict(self._incumbent)
        candidate[key] = value
        self._step += 1
        trial = self._run_task_eval(
            self.task_id,
            self.module,
            f"intervention_{self._step}",
            self._step,
            candidate,
        )
        self.history.append(trial)
        metric = float(trial["metrics"][self.metric])
        improved = _meaningful_public_improvement(metric, self._incumbent_score, self.direction, self._minimum_gain)
        if improved:
            self._incumbent = dict(candidate)
            self._incumbent_score = metric
        self.current = dict(self._incumbent)
        # Per-trial evidence shown by the superset view; a fallback action
        # has no proposer reason.
        pending = getattr(self, "_pending_reason", None)
        note: dict[str, Any] = {"action": action, "outcome": "improved" if improved else "not_improved"}
        if pending is not None and pending[0] == action:
            note["reason"] = pending[1]
        self._pending_reason = None
        if hasattr(self, "_trial_notes"):
            self._trial_notes[self._step] = note
        return {
            "action": action,
            "cost": cost,
            "score": metric,
            "candidate": candidate,
            "active_candidate": dict(self._incumbent),
            "active_score": self._incumbent_score,
            "feedback": f"{self.metric}={metric:.6f}",
        }


    def run_metadata(self) -> dict[str, Any]:
        stats = getattr(self, "cache_stats", None)
        return {"eval_cache": dict(stats)} if stats is not None else {}


def create_adapter(task_id, seed, arm, output_dir, run_spec):
    return AgentHPOBenchAdapter(task_id, seed, arm, output_dir, run_spec)
