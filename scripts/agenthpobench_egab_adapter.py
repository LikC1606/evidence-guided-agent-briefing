"""AgentHPOBench adapter for the minimal EGAB three-arm runner.

This adapter keeps benchmark-specific code at the edge. The controller sees
only action ids, public metric feedback, and the current incumbent. Set
``provider`` to ``codex`` for a real proposer or ``scripted`` for a deterministic
CPU smoke run.
"""

from __future__ import annotations

import json
import os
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


def _proposal_schema(actions: list[str]) -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "required": ["next_action", "reason"],
        "properties": {
            "next_action": {"type": "string", "enum": actions},
            "reason": {"type": "string", "minLength": 1, "maxLength": 500},
        },
    }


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
        self.metric = self.task["metric"]
        self.direction = "higher" if self.task["direction"] == "higher_is_better" else "lower"
        self.history: list[dict[str, Any]] = []
        baseline = self._run_task_eval(task_id, self.module, "baseline", 0, self.current)
        self.history.append(baseline)
        self._step = 0
        self._actions = self._build_actions()
        self.provider_kind = str(run_spec.get("provider", "scripted"))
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
        if self.provider_kind == "codex":
            return self.propose({}, actions)
        return {"next_action": self._first_action()}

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
        request = {
            "task_id": self.task_id,
            "seed": self.seed,
            "metric": self.metric,
            "direction": self.direction,
            "current_config": dict(self.current),
            "current_score": summary.get("current_score"),
            "best_config": best_config,
            "best_score": summary.get("best_score"),
            "current_objective_delta": summary.get("current_objective_delta"),
            "current_vs_best": current_vs_best,
            "budget_remaining": summary.get("budget_remaining"),
            "history": recent_history,
            "legal_actions": legal_actions,
        }
        external_prior = summary.get("external_prior")
        if isinstance(external_prior, dict):
            request["external_prior"] = external_prior
        return request

    def propose(self, summary, actions):
        legal_actions = [action for action in actions if self.is_action_applicable(action)]
        if not legal_actions:
            return {"_stop": "no_state_changing_action"}
        if self.provider_kind == "scripted":
            # A deterministic public-feedback policy for smoke and regression tests.
            return {"next_action": legal_actions[0]}
        request = self._public_summary(summary, legal_actions)
        step_dir = self.output_dir / "agent_steps" / f"step-{self._step + 1:02d}"
        step_dir.mkdir(parents=True, exist_ok=False)
        (step_dir / "agent_visible_request.json").write_text(
            json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        prior_rule = ""
        if "external_prior" in request:
            prior_rule = (
                "Use external_prior only to rank routes that public evidence has not "
                "tested. It is advisory, not ground truth. If observed public scores "
                "contradict it, change direction and do not blindly repeat it. "
            )
        prompt = (
            "You are choosing one legal hyperparameter intervention for a fixed-budget "
            "AgentHPOBench task. Use only the public JSON below. Return one JSON object "
            "with next_action from legal_actions and a short reason. Never use "
            "hidden labels, benchmark source files, or endpoint information. A history "
            "entry connects a proposal_reason to its observed score. Use that evidence "
            "to choose one change expected to beat best_score. If the latest trial did "
            "not improve, change direction or explicitly justify why current_vs_best is "
            "a useful intermediate state. If it improved, preserve that gain and test "
            "one complementary factor. current_objective_delta is direction-normalized: "
            "positive is better and negative is worse. "
            + prior_rule
            + "Return only one action.\n\n"
            + json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True)
        )
        result = self.provider.propose(prompt, step_dir)
        if result.error or not result.payload:
            return {"_stop": "proposal_error"}
        action = result.payload.get("next_action")
        if action not in legal_actions:
            return {"_stop": "invalid_action"}
        return {"next_action": action, "reason": str(result.payload["reason"])}

    def execute(self, action: str, cost: float):
        key, value = _decode_action(action)
        if key not in self.search_space or value not in self.search_space[key]["choices"]:
            raise ValueError(f"action is outside search space: {action}")
        self.current = dict(self.current)
        self.current[key] = value
        self._step += 1
        trial = self._run_task_eval(
            self.task_id,
            self.module,
            f"intervention_{self._step}",
            self._step,
            self.current,
        )
        self.history.append(trial)
        metric = float(trial["metrics"][self.metric])
        return {
            "action": action,
            "cost": cost,
            "score": metric,
            "candidate": dict(self.current),
            "feedback": f"{self.metric}={metric:.6f}",
        }


def create_adapter(task_id, seed, arm, output_dir, run_spec):
    return AgentHPOBenchAdapter(task_id, seed, arm, output_dir, run_spec)
