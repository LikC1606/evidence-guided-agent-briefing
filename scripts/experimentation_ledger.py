#!/usr/bin/env python3
"""Authoritative run ledger and effective-config logic for the unified protocol.

Implements the `egab.pmlbmini.memory_experiment.v1` budget contract:

- one authoritative `run_state_dir` per run, keyed by run_id, so worktree copies
  cannot reset the budget (T10, T13).
- candidate attempts are closed on the ledger; each *submitted request* consumes
  one attempt slot regardless of whether scoring succeeds (JSON error, invalid
  params, no effective change, duplicate config, or training failure) (T08/T09).
- dedup/by-attribution uses the *effective* estimator fields actually consumed by
  `build_estimator`, not the raw full config hash (T06/T08).
- a request_id maps to at most one submitted candidate; resuming the same
  request_id returns the original result and is not counted twice (T10).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ADAPTER_FIELDS = ["scaler", "model_family", "C", "n_estimators", "max_depth"]

# Fields that each model family actually consumes (used for effective config).
MODEL_EFFECTIVE_FIELDS = {
    "logistic_regression": ["scaler", "model_family", "C"],
    "random_forest": ["scaler", "model_family", "n_estimators", "max_depth"],
    "extra_trees": ["scaler", "model_family", "n_estimators", "max_depth"],
}

# Default timeout for an update call (provider-facing callers override).
DEFAULT_UPDATE_TIMEOUT_SECONDS = 120


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def object_hash(payload: object) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def effective_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return the config restricted to fields actually consumed for the model family."""
    family = config.get("model_family")
    fields = MODEL_EFFECTIVE_FIELDS.get(family, ADAPTER_FIELDS)
    return {field: config.get(field) for field in fields}


def effective_config_hash(config: dict[str, Any]) -> str:
    return object_hash(effective_config(config))


def effective_changes(parent: dict[str, Any], child: dict[str, Any]) -> list[str]:
    """Which effective (consumed) fields change from parent to child."""
    return [f for f in ADAPTER_FIELDS if effective_config(parent).get(f) != effective_config(child).get(f)]


def canonical_config(config: dict[str, Any]) -> dict[str, Any]:
    """Normalize a requested candidate to the canonical schema (with defaults)."""
    normalized = {field: config.get(field) for field in ADAPTER_FIELDS}
    return normalized


class RunLedger:
    """One authoritative accounting ledger bound to a run_id under a fixed dir."""

    def __init__(self, run_state_dir: Path, *, protocol_version: str, candidate_attempt_budget: int,
                 max_evaluator_records: int, max_memory_update_calls: int) -> None:
        self.dir = run_state_dir.expanduser().resolve()
        self.protocol_version = protocol_version
        self.candidate_attempt_budget = int(candidate_attempt_budget)
        self.max_evaluator_records = int(max_evaluator_records)
        self.max_memory_update_calls = int(max_memory_update_calls)
        self.attempts_path = self.dir / "candidate_attempts.jsonl"
        self.events_path = self.dir / "public_events.jsonl"
        self.memory_updates_path = self.dir / "memory_updates.jsonl"

    def init(self, *, run_id: str, arm: str, dataset_id: str, outer_fold: int, split_seed: int,
             estimator_seed: int, repeat_id: str | None = None) -> dict[str, Any]:
        write_json(
            self.dir / "run_state.json",
            {
                "protocol_version": self.protocol_version,
                "run_id": run_id,
                "arm": arm,
                "dataset_id": dataset_id,
                "outer_fold": outer_fold,
                "split_seed": split_seed,
                "estimator_seed": estimator_seed,
                "repeat_id": repeat_id,
                "candidate_attempt_budget": self.candidate_attempt_budget,
                "max_evaluator_records": self.max_evaluator_records,
                "max_memory_update_calls": self.max_memory_update_calls,
                "candidate_mode": "single_proposal",
                "allow_joint_changes": True,
                "completion_status": "in_progress",
            },
        )
        return {
            "run_id": run_id,
            "arm": arm,
            "dataset_id": dataset_id,
            "outer_fold": outer_fold,
            "attempts_used": 0,
            "successful_evaluations": 0,
            "completion_status": "in_progress",
        }

    def attempts(self) -> list[dict[str, Any]]:
        return read_jsonl(self.attempts_path)

    def events(self) -> list[dict[str, Any]]:
        return read_jsonl(self.events_path)

    def memory_updates(self) -> list[dict[str, Any]]:
        return read_jsonl(self.memory_updates_path)

    def last_event(self) -> dict[str, Any] | None:
        events = self.events()
        return events[-1] if events else None

    def open_attempt(self, *, request_id: str, parent_trial_id: str,
                     requested_candidate: dict[str, Any]) -> dict[str, Any]:
        """Register a submitted candidate request, consuming one attempt slot.

        Re-submitting the same request_id returns the already-recorded attempt
        without consuming a new slot (idempotent recovery, T10).
        """
        existing = [a for a in self.attempts() if a.get("request_id") == request_id]
        if existing:
            return existing[0]
        attempts = self.attempts()
        if len(attempts) >= self.candidate_attempt_budget:
            raise BudgetExhausted(
                f"candidate attempt budget {self.candidate_attempt_budget} exhausted for run {self.dir.name}"
            )
        attempt = {
            "request_id": request_id,
            "parent_trial_id": parent_trial_id,
            "attempt_index": len(attempts),
            "requested_candidate": canonical_config(requested_candidate),
            "effective_parent": None,
            "effective_changed_fields": None,
            "attribution_unit": None,
            "status": "open",
            "evaluation_record_ref": None,
            "score": None,
            "reason": None,
        }
        append_jsonl(self.attempts_path, attempt)
        return attempt

    def close_attempt(self, request_id: str, status: str, *, evaluation_record_ref: str | None = None,
                      is_effective_change: bool = False, attribution_unit: str | None = None,
                      effective_changed_fields: list[str] | None = None,
                      parent_effective: dict[str, Any] | None = None,
                      score: float | None = None, reason: str | None = None) -> dict[str, Any]:
        """Record the outcome of an already-registered request_id (single close)."""
        attempts = self.attempts()
        idx = None
        for i, a in enumerate(attempts):
            if a.get("request_id") == request_id:
                idx = i
                break
        if idx is None:
            raise ValueError(f"attempt not registered: {request_id}")
        if attempts[idx].get("status") != "open":
            return attempts[idx]
        entry = dict(attempts[idx])
        entry["status"] = status
        entry["evaluation_record_ref"] = evaluation_record_ref
        entry["is_effective_change"] = bool(is_effective_change)
        entry["attribution_unit"] = attribution_unit or ("joint_change" if not is_effective_change else "atomic")
        entry["effective_changed_fields"] = effective_changed_fields
        entry["parent_effective"] = parent_effective
        entry["score"] = score
        entry["reason"] = reason
        attempts[idx] = entry
        with self.attempts_path.open("w", encoding="utf-8") as handle:
            for a in attempts:
                handle.write(json.dumps(a, ensure_ascii=False, sort_keys=True) + "\n")
        return entry

    def append_public_event(self, event: dict[str, Any]) -> None:
        events = self.events()
        if len(events) >= self.max_evaluator_records:
            raise BudgetExhausted(
                f"max evaluator records {self.max_evaluator_records} reached; cannot append another public event"
            )
        event = dict(event)
        event.setdefault("event_index", len(events))
        event.setdefault("protocol_version", self.protocol_version)
        append_jsonl(self.events_path, event)

    def append_memory_update(self, update: dict[str, Any]) -> None:
        updates = self.memory_updates()
        if len(updates) >= self.max_memory_update_calls:
            raise ValueError("memory update call budget exhausted")
        append_jsonl(self.memory_updates_path, update)

    def snapshot(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "candidate_attempts": len(self.attempts()),
            "successful_evaluations": len(self.events()),
            "memory_updates": len(self.memory_updates()),
            "completion_status": self.status(),
        }

    def status(self) -> str:
        attempts = self.attempts()
        events = self.events()
        done = [a for a in attempts if a.get("status") != "open"]
        if not events:
            return "no_events"
        if len(done) >= self.candidate_attempt_budget:
            return "complete"
        return "in_progress"


class ProtocolContract:
    """Validated unified-protocol budget contract."""

    DEFAULT_CONTRACT = {
        "protocol_version": "egab.pmlbmini.memory_experiment.v1",
        "baseline_evaluations": 1,
        "candidate_attempt_budget": 6,
        "max_evaluator_records": 7,
        "max_memory_update_calls": 5,
        "candidate_mode": "single_proposal",
        "allow_joint_changes": True,
        "tie_policy": "earliest_valid_candidate",
    }

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = dict(self.DEFAULT_CONTRACT)
        self.payload.update(payload or {})

    @property
    def protocol_version(self) -> str:
        return self.payload["protocol_version"]

    def as_dict(self) -> dict[str, Any]:
        return dict(self.payload)

    def validate(self) -> list[str]:
        errors: list[str] = []
        p = self.payload
        if p.get("protocol_version") != "egab.pmlbmini.memory_experiment.v1":
            errors.append("protocol_version must be egab.pmlbmini.memory_experiment.v1")
        if int(p.get("baseline_evaluations", 0)) != 1:
            errors.append("baseline_evaluations must be 1")
        if int(p.get("candidate_attempt_budget", 0)) <= 0:
            errors.append("candidate_attempt_budget must be positive")
        if int(p.get("max_evaluator_records", 0)) < int(p.get("candidate_attempt_budget")):
            errors.append("max_evaluator_records must be >= candidate_attempt_budget")
        if p.get("candidate_mode") != "single_proposal":
            errors.append("candidate_mode must be single_proposal")
        if p.get("allow_joint_changes") is not True:
            errors.append("allow_joint_changes must be true")
        if p.get("tie_policy") != "earliest_valid_candidate":
            errors.append("tie_policy must be earliest_valid_candidate")
        return errors


class BudgetExhausted(Exception):
    pass
