"""Leakage-safe TabMini v3 adapter for the minimal EGAB runner.

The legacy AgentHPOBench adapter executes the benchmark-native wrapper and
therefore exposes ``test_auc`` during development.  This adapter is the
paper-facing development boundary: the proposer sees only cross-validated
``validation_auc`` on a separately materialized public split.  The delayed
endpoint is opened by ``score_agenthpobench_tabmini_protocol_v3.py`` after a
complete matched search and is never imported here.

The adapter intentionally keeps the intervention surface small.  Actions are
one-factor ``set:<field>=<value>`` ids, but every candidate is constructed from
the public incumbent (not from the most recent regressing candidate).  A
configuration hash prevents an already evaluated candidate from being spent
again while preserving the native legal action space.
"""

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
from typing import Any

try:
    from scripts.eval_agenthpobench_tabmini_v3 import (
        TASK_ID,
        file_hash,
        public_validation,
    )
    from scripts.run_agenthpobench_tabmini_protocol_v3 import BASE_CONFIG, SEARCH_SPACE
    from scripts.agenthpobench_egab_adapter import (
        _action_id,
        _decode_action,
        _fresh_step_dir,
        _minimum_public_gain,
        _meaningful_public_improvement,
        _prioritize_routes,
        _proposal_schema,
    )
    from scripts.minimal_controller import external_prior_hash
    from scripts.agenthpobench_protocol_v3 import assert_public_surface, build_search_complete
except ModuleNotFoundError:
    from eval_agenthpobench_tabmini_v3 import TASK_ID, file_hash, public_validation
    from run_agenthpobench_tabmini_protocol_v3 import BASE_CONFIG, SEARCH_SPACE
    from agenthpobench_egab_adapter import _action_id, _decode_action, _fresh_step_dir, _minimum_public_gain, _meaningful_public_improvement, _prioritize_routes, _proposal_schema
    from minimal_controller import external_prior_hash
    from agenthpobench_protocol_v3 import assert_public_surface, build_search_complete


PUBLIC_TASK_ID = TASK_ID
PUBLIC_METRIC = "validation_auc"
PUBLIC_DIRECTION = "higher"
PUBLIC_RESULT_VERSION = "egab.agenthpobench_public_validation.v3"
PUBLIC_TASK = {
    "task_id": PUBLIC_TASK_ID,
    "domain": "molecular-biology tabular classification",
    "public_metric": PUBLIC_METRIC,
    "public_direction": "higher_is_better",
    "endpoint_tokens": {"endpoint_auc", "test_auc", "test_mse", "f1_fake"},
    "prior_claim": "variance-standardized inputs may improve a low-data linear promoter classifier",
    "prior_calibration": None,
    "prior_route": {"field": "scaler", "from": "minmax", "to": "standard", "test": "one_factor"},
}


def _config_key(config: dict[str, Any]) -> str:
    return json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _candidate_from_action(parent: dict[str, Any], action: str) -> dict[str, Any]:
    key, value = _decode_action(action)
    candidate = dict(parent)
    candidate[key] = value
    return candidate


def _strict_proposal_schema(actions: list[str]) -> dict[str, Any]:
    """Build a provider-compatible strict schema for the v3 adapter.

    The Codex JSON-schema transport requires every property to appear in
    ``required``.  Optional metadata are represented as explicit values in
    the proposal contract instead of relying on omitted object keys.
    """
    schema = _proposal_schema(actions)
    schema["required"] = [
        "next_action",
        "reason",
        "route",
        "prior_used",
        "revisit",
        "target_hypotheses",
        "predicted_separation",
        "expected_improvement",
        "belief_update",
    ]
    properties = schema.setdefault("properties", {})
    properties.update(
        {
            "target_hypotheses": {
                "type": "array",
                "items": {"type": "string", "maxLength": 300},
                "maxItems": 8,
            },
            "predicted_separation": {"type": "number", "minimum": 0, "maximum": 1},
            "expected_improvement": {"type": "number"},
            "belief_update": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "supported": {"type": "array", "maxItems": 8},
                    "weakened": {"type": "array", "maxItems": 8},
                    "unresolved": {"type": "array", "maxItems": 8},
                },
                "required": ["supported", "weakened", "unresolved"],
            },
        }
    )
    return schema


class AgentHPOBenchTabMiniV3Adapter:
    """Public-validation-only adapter used by ``run_egab_experiment.py``."""

    name = "agenthpobench-tabmini-public-v3-egab-adapter"

    def __init__(self, task_id: str, seed: int, arm: str, output_dir: Path, run_spec: dict[str, Any]):
        if task_id not in {PUBLIC_TASK_ID, "tabmini_molecular_biology_promoters_auc"}:
            raise ValueError(f"unsupported public TabMini task: {task_id}")
        self.task_id = PUBLIC_TASK_ID
        self.seed = int(seed)
        self.arm = arm
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.folds = int(run_spec.get("public_folds", run_spec.get("folds", 3)))
        if self.folds < 2:
            raise ValueError("public_folds must be at least 2")

        raw_root = run_spec.get("public_data_root", run_spec.get("public_root"))
        if not raw_root:
            raise ValueError(
                "public_data_root is required; pass the materialized v3/public directory"
            )
        self.public_root = Path(str(raw_root)).expanduser().resolve()
        self.public_x = self.public_root / "X.csv"
        self.public_y = self.public_root / "y.csv"
        self.public_manifest_path = self.public_root / "split_manifest.json"
        for path in (self.public_x, self.public_y, self.public_manifest_path):
            if not path.is_file():
                raise FileNotFoundError(f"public split file not found: {path}")
        self.public_manifest = json.loads(self.public_manifest_path.read_text(encoding="utf-8"))
        if self.public_manifest.get("contains_endpoint_rows") is not False:
            raise ValueError("public split must declare contains_endpoint_rows=false")
        if self.public_manifest.get("public_x_hash") != file_hash(self.public_x):
            raise ValueError("public X hash does not match split manifest")
        if self.public_manifest.get("public_y_hash") != file_hash(self.public_y):
            raise ValueError("public y hash does not match split manifest")

        self.search_space = SEARCH_SPACE
        self.metric = PUBLIC_METRIC
        self.direction = PUBLIC_DIRECTION
        self.minimum_public_gain = _minimum_public_gain(run_spec)
        self.current = dict(BASE_CONFIG)
        self.incumbent = dict(BASE_CONFIG)
        self.incumbent_score: float | None = None
        self.history: list[dict[str, Any]] = []
        self.evaluated_configs: set[str] = set()
        self._evaluation_cache: dict[str, dict[str, Any]] = {}
        self._step = 0
        self._actions = self._build_actions()
        self.provider_kind = str(run_spec.get("provider", "scripted"))
        self.provider = None
        self.schema_path = self.output_dir / "action_schema.json"
        self.schema_path.write_text(
            json.dumps(_strict_proposal_schema(self._actions), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        baseline = self._evaluate("baseline", 0, self.current)
        self.history.append(baseline)
        self.incumbent_score = float(baseline["public_feedback"]["value"])
        self.evaluated_configs.add(_config_key(self.current))

        if self.provider_kind == "codex":
            try:
                from scripts.run_prior_yelp_autoresearch import CodexProposalProvider
            except ModuleNotFoundError:
                from run_prior_yelp_autoresearch import CodexProposalProvider
            self.provider = CodexProposalProvider(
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
        preferred = ["scaler", "C", "model_family", "max_depth", "min_samples_leaf"]
        keys = preferred + [key for key in self.search_space if key not in preferred]
        for key in keys:
            if key not in self.search_space:
                continue
            for value in self.search_space[key]["choices"]:
                actions.append(_action_id(key, value))
        return actions

    def _evaluate(self, kind: str, trial: int, config: dict[str, Any]) -> dict[str, Any]:
        cache_key = _config_key(config)
        cached = self._evaluation_cache.get(cache_key)
        if cached is not None:
            result = deepcopy(cached)
            result["cache_hit"] = True
            result["trial"] = trial
            result["kind"] = kind
            return result
        result = public_validation(
            x_path=self.public_x,
            y_path=self.public_y,
            config=dict(config),
            seed=self.seed,
            folds=self.folds,
        )
        if result.get("contract_version") != PUBLIC_RESULT_VERSION:
            raise ValueError("public evaluator contract mismatch")
        public_feedback = {
            "signal": result["public_signal"],
            "direction": result["direction"],
            "value": result["value"],
            "fold_count": result["fold_count"],
            "fold_values": result["fold_values"],
        }
        evaluated = {
            "trial": trial,
            "kind": kind,
            "config": dict(config),
            "public_feedback": public_feedback,
            "public_result": result,
            "cache_hit": False,
        }
        self._evaluation_cache[cache_key] = deepcopy(evaluated)
        return evaluated

    def _candidate_is_new(self, action: str) -> bool:
        candidate = _candidate_from_action(self.incumbent, action)
        return _config_key(candidate) not in self.evaluated_configs

    def valid_actions(self):
        return {action: 1.0 for action in self._actions}

    def initial_result(self):
        score = float(self.history[0]["public_feedback"]["value"])
        return {
            "score": score,
            "candidate": dict(self.incumbent),
            "feedback": f"public validation_auc={score:.6f}",
        }

    def is_action_applicable(self, action: str) -> bool:
        try:
            key, value = _decode_action(action)
        except (TypeError, ValueError, json.JSONDecodeError):
            return False
        return (
            key in self.search_space
            and self.incumbent.get(key) != value
            and self._candidate_is_new(action)
        )

    def _first_action(self, actions: Any) -> str | None:
        for action in actions:
            if self.is_action_applicable(action):
                return action
        return None

    def propose_base(self, summary, actions):
        """Native baseline proposer with no EGAB prior/belief surface."""
        action = self._first_action(actions)
        if action is None:
            return {"_stop": "no_new_public_candidate"}
        if self.provider_kind != "codex":
            return {"next_action": action, "reason": "first native legal action"}
        request = {
            "contract_version": "egab.agenthpobench_public_base_request.v1",
            "task_id": PUBLIC_TASK_ID,
            "seed": self.seed,
            "public_metric": PUBLIC_METRIC,
            "direction": self.direction,
            "incumbent_config": dict(self.incumbent),
            "incumbent_public_score": self.incumbent_score,
            "budget_remaining": summary.get("budget_remaining"),
            "history": self._native_public_history(),
            "legal_actions": [item for item in actions if self.is_action_applicable(item)],
        }
        assert_public_surface(request, endpoint_tokens=PUBLIC_TASK["endpoint_tokens"])
        step_dir = _fresh_step_dir(self.output_dir / "agent_steps", f"base-step-{self._step + 1:02d}")
        prompt = (
            "Choose one legal action using only the native public search history. "
            "Return JSON with next_action and reason. Do not use external prior or EGAB belief fields.\n\n"
            + json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True)
        )
        (step_dir / "agent_visible_request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (step_dir / "agent_visible_prompt.txt").write_text(prompt, encoding="utf-8")
        result = self.provider.propose(prompt, step_dir)
        if result.error or not result.payload or result.payload.get("next_action") not in request["legal_actions"]:
            return {"_stop": "proposal_error"}
        return {"next_action": result.payload["next_action"], "reason": str(result.payload.get("reason", "native proposal"))}

    def _native_public_history(self):
        return [
            {
                "trial": item["trial"],
                "config": item["config"],
                "public_feedback": item["public_feedback"],
            }
            for item in self.history
        ]

    def _public_summary(self, summary: dict[str, Any], legal_actions: list[str]) -> dict[str, Any]:
        recent = summary.get("recent_history")
        history = []
        for item in recent if isinstance(recent, list) else []:
            if not isinstance(item, dict):
                continue
            history.append({
                "round": item.get("round"),
                "action": item.get("action"),
                "candidate": item.get("candidate"),
                "public_score": item.get("score"),
                "public_feedback": {"value": item.get("score"), "signal": item.get("evidence_status"), "direction": self.direction},
                "objective_delta_from_incumbent": item.get("objective_delta_from_incumbent"),
                "evidence_status": item.get("evidence_status"),
                "target_hypotheses": item.get("target_hypotheses", []),
                "predicted_separation": item.get("predicted_separation"),
                "belief_update": item.get("belief_update"),
            })
        incumbent_config = summary.get("best_candidate")
        if not isinstance(incumbent_config, dict):
            incumbent_config = self.incumbent
        current_config = summary.get("current_candidate")
        if not isinstance(current_config, dict):
            current_config = self.current
        request = {
            "contract_version": "egab.agenthpobench_public_egab_request.v2",
            "task_id": PUBLIC_TASK_ID,
            "seed": self.seed,
            "public_metric": PUBLIC_METRIC,
            "direction": self.direction,
            "incumbent_config": dict(incumbent_config),
            "incumbent_public_score": summary.get("best_score", self.incumbent_score),
            "current_config": dict(current_config),
            "budget_remaining": summary.get("budget_remaining"),
            "minimum_evidence_gain": summary.get("minimum_evidence_gain", 0.0),
            "belief_ledger": summary.get("belief_ledger", []),
            "unresolved_hypotheses": summary.get("unresolved_hypotheses", []),
            "incumbent_anchor": summary.get("incumbent_anchor"),
            "history": history,
            "legal_actions": legal_actions,
        }
        # Optional cue groups and audit fields are forwarded only when the
        # controller's proposer view includes them.
        for field in ("feedback_signal", "decision_focus", "route_memory", "belief_hash"):
            if field in summary:
                request[field] = summary[field]
        if isinstance(summary.get("prior_status"), list):
            request["prior_status"] = summary["prior_status"]
        prior = summary.get("external_prior")
        if isinstance(prior, dict):
            request["external_prior"] = prior
            request["external_prior_hash"] = external_prior_hash(prior)
        assert_public_surface(request, endpoint_tokens=PUBLIC_TASK["endpoint_tokens"])
        return request

    def propose(self, summary, actions):
        legal_actions = [action for action in actions if self.is_action_applicable(action)]
        legal_actions = _prioritize_routes(legal_actions, summary)
        if not legal_actions:
            return {"_stop": "no_new_public_candidate"}
        if self.provider_kind == "scripted":
            action = legal_actions[0]
            return {"proposals": [{"next_action": action, "reason": "first unseen action from public incumbent", "route": action, "prior_used": False, "revisit": False, "target_hypotheses": [], "predicted_separation": 0.0, "expected_improvement": 0.0, "belief_update": {"supported": [], "weakened": [], "unresolved": []}}]}
        request = self._public_summary(summary, legal_actions)
        step_dir = _fresh_step_dir(self.output_dir / "agent_steps", f"step-{self._step + 1:02d}")
        prompt = (
            "Choose up to three legal actions for a fixed-budget public search. Return JSON with "
            "proposals, each containing next_action, reason, target_hypotheses, predicted_separation, "
            "expected_improvement, and belief_update. Treat weak marginal evidence as unresolved "
            "when conditional interactions remain possible. Public feedback overrides stale prior. "
            "Never use hidden endpoint information.\n\n" + json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True)
        )
        (step_dir / "agent_visible_request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (step_dir / "agent_visible_prompt.txt").write_text(prompt, encoding="utf-8")
        result = self.provider.propose(prompt, step_dir)
        if result.error or not result.payload:
            return {"_stop": "proposal_error"}
        payload = result.payload
        proposals = payload.get("proposals")
        if proposals is None:
            proposals = [payload]
        if not isinstance(proposals, list):
            return {"_stop": "invalid_proposal"}
        legal_set = set(legal_actions)
        proposals = [item for item in proposals if isinstance(item, dict) and item.get("next_action") in legal_set]
        if not proposals:
            return {"_stop": "invalid_action"}
        if len(proposals) == 1:
            return proposals[0]
        return {"proposals": proposals}

    def execute(self, action: str, cost: float):
        if not self.is_action_applicable(action):
            raise ValueError(f"action would repeat an evaluated public candidate: {action}")
        candidate = _candidate_from_action(self.incumbent, action)
        self.current = dict(candidate)
        self._step += 1
        trial = self._evaluate(f"intervention_{self._step}", self._step, candidate)
        self.history.append(trial)
        self.evaluated_configs.add(_config_key(candidate))
        score = float(trial["public_feedback"]["value"])
        if _meaningful_public_improvement(score, self.incumbent_score, self.direction, self.minimum_public_gain):
            self.incumbent = dict(candidate)
            self.incumbent_score = score
        else:
            self.current = dict(self.incumbent)
        # The next action is derived from the incumbent, so report it as the
        # active candidate instead of letting the controller show the edit.
        return {
            "action": action,
            "cost": cost,
            "score": score,
            "candidate": candidate,
            "active_candidate": dict(self.incumbent),
            "active_score": self.incumbent_score,
            "feedback": f"public validation_auc={score:.6f}",
        }

    def run_metadata(self) -> dict[str, Any]:
        return {"public_only": True, "public_metric": PUBLIC_METRIC, "public_split_manifest": {"contract_version": self.public_manifest.get("contract_version"), "public_x_hash": self.public_manifest.get("public_x_hash"), "public_y_hash": self.public_manifest.get("public_y_hash"), "contains_endpoint_rows": False}, "delayed_endpoint_opened": False, "endpoint_scored_by": "scripts/score_agenthpobench_tabmini_protocol_v3.py", "provider": self.provider_kind, "evaluation_cache_entries": len(self._evaluation_cache)}

    def search_complete_marker(self) -> dict[str, Any]:
        history = [{"trial": item["trial"], "kind": item["kind"], "config": item["config"], "public_feedback": item["public_feedback"]} for item in self.history]
        return build_search_complete(task=PUBLIC_TASK, seed=self.seed, arm=self.arm, history=history, interventions=len(history) - 1, public_split_manifest=self.public_manifest, selected_config=self.incumbent)

    def public_history(self) -> list[dict[str, Any]]:
        return [{"trial": item["trial"], "kind": item["kind"], "config": item["config"], "public_feedback": item["public_feedback"]} for item in self.history]


def create_adapter(task_id, seed, arm, output_dir, run_spec):
    return AgentHPOBenchTabMiniV3Adapter(task_id, seed, arm, output_dir, run_spec)
