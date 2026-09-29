"""Small feedback loop for improving an existing autonomous agent.

EGAB deliberately does four things only: show a short external prior with
compact public feedback, accept one proposed next action, retain the best
result, and use the full evaluation budget. It is an outer controller, not a
planner or search algorithm.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from math import isfinite
import random
import re
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse


MINIMAL_CONTROLLER_VERSION = "egab.minimal_controller.v17"
EXTERNAL_PRIOR_V2 = "egab.external_prior.v2"
FEEDBACK_OBSERVATION_MODES = ("true", "randomized", "masked")
MAX_PRIOR_GUIDANCE_ITEMS = 4
MAX_PRIOR_GUIDANCE_LENGTH = 500
MAX_PRIOR_SOURCES = 5
MAX_PRIOR_ROUTE_HINTS = 4
MAX_PRIOR_ROUTE_LENGTH = 300
MAX_PRIOR_EVIDENCE_ITEMS = 8
MAX_BELIEF_ITEMS = 8
MAX_BELIEF_TEXT_LENGTH = 300
_HASH_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")


@dataclass(frozen=True)
class ControllerConfig:
    budget: float
    quality_threshold: float | None = None
    direction: str = "higher"
    minimum_evidence_gain: float = 0.0
    # After this many prior-bound actions without a supported item, the prior
    # is withdrawn so public feedback takes over. None never withdraws it.
    max_unsupported_prior_actions: int | None = None
    # Debug-style tasks repeat one action ("revise the program") every round.
    allow_repeat_actions: bool = False
    # Stop as soon as best_score reaches quality_threshold, as ScienceAgentBench
    # self-debug stops at the first program that runs and writes its output.
    stop_at_threshold: bool = False

    def __post_init__(self) -> None:
        cap = self.max_unsupported_prior_actions
        if cap is not None and (isinstance(cap, bool) or not isinstance(cap, int) or cap < 1):
            raise ValueError("max_unsupported_prior_actions must be a positive integer or None")
        budget = float(self.budget)
        threshold = (
            float(self.quality_threshold) if self.quality_threshold is not None else None
        )
        minimum_evidence_gain = float(self.minimum_evidence_gain)
        object.__setattr__(self, "budget", budget)
        object.__setattr__(self, "quality_threshold", threshold)
        object.__setattr__(self, "minimum_evidence_gain", minimum_evidence_gain)
        if not isfinite(budget) or budget < 0:
            raise ValueError("budget must be a finite non-negative number")
        if self.direction not in {"higher", "lower"}:
            raise ValueError("direction must be 'higher' or 'lower'")
        if threshold is not None and not isfinite(threshold):
            raise ValueError("quality_threshold must be finite when provided")
        if not isfinite(minimum_evidence_gain) or minimum_evidence_gain < 0:
            raise ValueError("minimum_evidence_gain must be finite and non-negative")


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


def _canonical_json(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _prior_payload(prior: Mapping[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "guidance": list(prior["guidance"]),
        "sources": list(prior["sources"]),
    }
    if "source_snapshot_hash" in prior:
        payload["source_snapshot_hash"] = prior["source_snapshot_hash"]
    if "route_hints" in prior:
        payload["route_hints"] = deepcopy(prior["route_hints"])
    for field in ("contract_version", "evidence", "search_audit"):
        if field in prior:
            payload[field] = deepcopy(prior[field])
    return payload


def _hash_payload(payload: Mapping[str, Any]) -> str:
    digest = hashlib.sha256(_canonical_json(payload)).hexdigest()
    return f"sha256:{digest}"


def external_prior_hash(external_prior: Any) -> str | None:
    """Return the stable hash for a normalized prior, if one is present."""
    prior = normalize_external_prior(external_prior)
    if prior is None:
        return None
    return str(prior.get("prior_hash") or _hash_payload(_prior_payload(prior)))


def _outcome_status(item: Mapping[str, Any]) -> str:
    """Classify one public outcome without treating every positive delta as proof."""
    if bool(item.get("failure")):
        return "failed"
    explicit = item.get("evidence_status")
    if explicit in {
        "improved",
        "tentative_improvement",
        "neutral",
        "regressed",
        "failed",
    }:
        return str(explicit)
    delta = item.get("objective_delta_from_incumbent")
    if item.get("improved") is True:
        return "improved"
    if isinstance(delta, (int, float)) and delta > 0:
        return "tentative_improvement"
    if isinstance(delta, (int, float)) and delta < 0:
        return "regressed"
    return "neutral"


def _normalize_belief_update(update: Any) -> dict[str, list[dict[str, Any]]]:
    """Validate a bounded, qualitative belief transition from public evidence."""
    if update is None:
        return {"supported": [], "weakened": [], "unresolved": []}
    if not isinstance(update, Mapping):
        raise ValueError("belief_update must be an object")
    allowed = {"supported", "weakened", "unresolved"}
    if set(update) - allowed:
        raise ValueError("belief_update contains unknown fields")
    seen_global: dict[str, str] = {}
    normalized: dict[str, list[dict[str, Any]]] = {}
    for bucket in allowed:
        items = update.get(bucket, [])
        if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
            raise ValueError(f"belief_update.{bucket} must be a list")
        if len(items) > MAX_BELIEF_ITEMS:
            raise ValueError(f"belief_update.{bucket} has too many items")
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in items:
            if isinstance(item, str):
                item = {"hypothesis_id": item}
            if not isinstance(item, Mapping):
                raise ValueError(f"belief_update.{bucket} entries must be objects")
            hypothesis_id = item.get("hypothesis_id")
            if not isinstance(hypothesis_id, str) or not hypothesis_id.strip():
                raise ValueError("belief update hypothesis_id must be non-empty")
            hypothesis_id = hypothesis_id.strip()
            if len(hypothesis_id) > MAX_BELIEF_TEXT_LENGTH or hypothesis_id in seen:
                raise ValueError("belief update hypothesis_id must be short and unique")
            description = item.get("description", hypothesis_id)
            evidence = item.get("evidence", "")
            if not isinstance(description, str) or not description.strip() or len(description.strip()) > MAX_BELIEF_TEXT_LENGTH:
                raise ValueError("belief update description must be short text")
            if not isinstance(evidence, str) or len(evidence.strip()) > MAX_BELIEF_TEXT_LENGTH:
                raise ValueError("belief update evidence must be short text")
            entry: dict[str, Any] = {
                "hypothesis_id": hypothesis_id,
                "description": description.strip(),
                "evidence": evidence.strip(),
            }
            if "delta" in item:
                delta = item["delta"]
                if isinstance(delta, bool) or not isinstance(delta, (int, float)) or not isfinite(float(delta)) or not -1.0 <= float(delta) <= 1.0:
                    raise ValueError("belief update delta must be a finite number in [-1, 1]")
                entry["delta"] = float(delta)
            if hypothesis_id in seen_global:
                raise ValueError("a hypothesis cannot appear in multiple belief buckets")
            seen_global[hypothesis_id] = bucket
            result.append(entry)
            seen.add(hypothesis_id)
        normalized[bucket] = result
    return normalized


def _normalize_target_hypotheses(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError("target_hypotheses must be a list of strings")
    if len(value) > MAX_BELIEF_ITEMS:
        raise ValueError("too many target_hypotheses")
    result = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item.strip()) > MAX_BELIEF_TEXT_LENGTH:
            raise ValueError("target_hypotheses entries must be short non-empty strings")
        if item.strip() not in result:
            result.append(item.strip())
    return result


def _belief_hash(ledger: Sequence[Mapping[str, Any]]) -> str:
    return _hash_payload({"belief_ledger": list(ledger)})


def _apply_belief_update(
    ledger: Sequence[Mapping[str, Any]], update: Mapping[str, Any] | None, round_index: int
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    normalized = _normalize_belief_update(update)
    next_ledger = [dict(item) for item in ledger if isinstance(item, Mapping)]
    by_id = {str(item.get("hypothesis_id")): item for item in next_ledger}
    changed = {"supported": [], "weakened": [], "unresolved": []}
    for bucket in ("supported", "weakened", "unresolved"):
        for item in normalized[bucket]:
            hypothesis_id = item["hypothesis_id"]
            record = by_id.get(hypothesis_id)
            if record is None:
                record = {
                    "hypothesis_id": hypothesis_id,
                    "description": item["description"],
                    "status": "unresolved",
                    "support": 0.0,
                    "evidence_for": [],
                    "evidence_against": [],
                    "last_updated_round": round_index,
                }
                next_ledger.append(record)
                by_id[hypothesis_id] = record
            record["description"] = item["description"]
            record["last_updated_round"] = round_index
            if bucket == "supported":
                record["status"] = "supported"
                record["support"] = min(1.0, float(record.get("support", 0.0)) + max(0.05, float(item.get("delta", 0.1))))
                if item["evidence"]:
                    record.setdefault("evidence_for", []).append(item["evidence"])
            elif bucket == "weakened":
                record["status"] = "weakened"
                record["support"] = max(-1.0, float(record.get("support", 0.0)) - max(0.05, abs(float(item.get("delta", 0.1)))))
                if item["evidence"]:
                    record.setdefault("evidence_against", []).append(item["evidence"])
            else:
                record["status"] = "unresolved"
            changed[bucket].append(hypothesis_id)
    for record in next_ledger:
        record["evidence_for"] = list(record.get("evidence_for", []))[-3:]
        record["evidence_against"] = list(record.get("evidence_against", []))[-3:]
    # Retain the most recently updated entries. Sorting by support before
    # truncating would drop weakened (negative-support) hypotheses first and
    # let a contradicted route look untested again.
    if len(next_ledger) > MAX_BELIEF_ITEMS:
        next_ledger.sort(key=lambda item: (-int(item.get("last_updated_round") or 0), item.get("status") != "unresolved", item.get("hypothesis_id", "")))
        next_ledger = next_ledger[:MAX_BELIEF_ITEMS]
    next_ledger.sort(key=lambda item: (item.get("status") != "unresolved", -float(item.get("support", 0.0)), item.get("hypothesis_id", "")))
    return next_ledger, changed


def _belief_summary(ledger: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "active": [
            {
                "hypothesis_id": item.get("hypothesis_id"),
                "description": item.get("description"),
                "status": item.get("status"),
                "support": item.get("support"),
            }
            for item in ledger
            if item.get("status") in {"supported", "unresolved", "weakened"}
        ],
        "unresolved": [item.get("hypothesis_id") for item in ledger if item.get("status") == "unresolved"],
    }


def _feedback_signal(history: Any) -> dict[str, Any]:
    if not isinstance(history, Sequence) or isinstance(history, (str, bytes)) or not history:
        return {"status": "cold_start", "pivot_recommended": False, "last_action": None, "objective_delta": None}
    latest = history[-1]
    if not isinstance(latest, Mapping):
        return {"status": "unknown", "pivot_recommended": False, "last_action": None, "objective_delta": None}
    status = _outcome_status(latest)
    return {
        "status": status,
        "pivot_recommended": status in {"failed", "regressed"},
        "composition_allowed": status == "improved",
        "last_action": latest.get("action"),
        "objective_delta": latest.get("objective_delta_from_incumbent"),
    }


def _decision_focus(history: Any, *, prior_exposed: bool = False) -> str:
    if not isinstance(history, Sequence) or isinstance(history, (str, bytes)) or not history:
        return "explore_prior" if prior_exposed else "explore_untested"
    latest = history[-1]
    if not isinstance(latest, Mapping):
        return "explore_untested"
    status = _outcome_status(latest)
    if status in {"failed", "regressed"}:
        return "test_nearby_sibling"
    if status == "improved":
        return "refine_same_factor"
    if status == "tentative_improvement":
        return "explore_without_composition"
    return "explore_untested"


def _route_memory(history: Any, *, limit: int = 12) -> list[dict[str, Any]]:
    if not isinstance(history, Sequence) or isinstance(history, (str, bytes)):
        return []
    by_action: dict[str, dict[str, Any]] = {}
    for item in history:
        if not isinstance(item, Mapping):
            continue
        action = item.get("action")
        if not isinstance(action, str) or not action:
            continue
        entry = by_action.setdefault(action, {"action": action, "count": 0})
        entry.update({"status": _outcome_status(item), "count": int(entry["count"]) + 1, "last_round": item.get("round"), "last_delta": item.get("objective_delta_from_incumbent")})
    values = list(by_action.values())
    values.sort(key=lambda item: (int(item.get("last_round") or 0), item["action"]), reverse=True)
    return values[:limit]


def _trace_metrics(history: Any) -> dict[str, int]:
    if not isinstance(history, Sequence) or isinstance(history, (str, bytes)):
        return {"actions": 0, "unique_actions": 0, "repeat_action_count": 0, "improvement_count": 0, "tentative_improvement_count": 0, "regression_count": 0, "failure_count": 0, "pivot_count": 0, "prior_used_count": 0, "revisit_count": 0}
    actions = [item.get("action") for item in history if isinstance(item, Mapping) and isinstance(item.get("action"), str)]
    pivot_count = sum(
        1 for previous, current in zip(history, history[1:])
        if isinstance(previous, Mapping) and isinstance(current, Mapping)
        and _outcome_status(previous) in {"failed", "regressed"}
        and current.get("action") != previous.get("action")
    )
    return {
        "actions": len(actions),
        "unique_actions": len(set(actions)),
        "repeat_action_count": max(0, len(actions) - len(set(actions))),
        "improvement_count": sum(_outcome_status(item) == "improved" for item in history if isinstance(item, Mapping)),
        "tentative_improvement_count": sum(_outcome_status(item) == "tentative_improvement" for item in history if isinstance(item, Mapping)),
        "regression_count": sum(_outcome_status(item) == "regressed" for item in history if isinstance(item, Mapping)),
        "failure_count": sum(bool(item.get("failure")) for item in history if isinstance(item, Mapping)),
        "pivot_count": pivot_count,
        "prior_used_count": sum(item.get("prior_used") is True for item in history if isinstance(item, Mapping)),
        "revisit_count": sum(item.get("revisit") is True for item in history if isinstance(item, Mapping)),
    }


def _guidance_bindings(prior: Mapping[str, Any] | None, action: str, refs: Any) -> list[int]:
    """Return guidance indices an executed action tests.

    Route hints bind an action to a guidance item. A proposer may also name
    ``guidance_refs``; out-of-range or malformed refs are dropped.
    """
    if not isinstance(prior, Mapping):
        return []
    count = len(prior.get("guidance", []))
    indices = [
        hint["guidance_index"]
        for hint in prior.get("route_hints", [])
        if isinstance(hint, Mapping) and hint.get("action") == action
    ]
    if isinstance(refs, Sequence) and not isinstance(refs, (str, bytes)):
        for ref in refs:
            if isinstance(ref, int) and not isinstance(ref, bool) and 0 <= ref < count:
                indices.append(ref)
    return sorted(set(indices))


def _prior_status(
    prior: Mapping[str, Any] | None,
    history: Any,
    max_unsupported: int | None = None,
) -> list[dict[str, Any]] | None:
    """Settle each guidance item from public outcomes of the actions bound to it.

    ``supported`` needs an improvement, ``contradicted`` needs a regression or
    failure with no improvement, and anything else tested is ``inconclusive``.
    With ``max_unsupported`` set, once that many prior-bound actions have run
    and no item is supported, every item is ``withdrawn``: the prior has cost
    its allowance and public feedback alone steers the search. The status is
    controller-derived; the proposer cannot assert it.
    """
    if not isinstance(prior, Mapping):
        return None
    hints = [hint for hint in prior.get("route_hints", []) if isinstance(hint, Mapping)]
    records = []
    for index, text in enumerate(prior.get("guidance", [])):
        records.append({
            "guidance_index": index,
            "guidance": text,
            "status": "untested",
            "tested_actions": [],
            "last_round": None,
            "last_delta": None,
            "hint_actions": [
                {"action": hint.get("action"), "confidence": hint.get("confidence")}
                for hint in hints
                if hint.get("guidance_index") == index
            ],
        })
    outcomes: dict[int, set[str]] = {}
    bound_actions = 0
    for event in history if isinstance(history, Sequence) and not isinstance(history, (str, bytes)) else []:
        if not isinstance(event, Mapping):
            continue
        refs = [index for index in event.get("guidance_refs") or [] if isinstance(index, int) and 0 <= index < len(records)]
        if refs:
            bound_actions += 1
        for index in event.get("guidance_refs") or []:
            if not isinstance(index, int) or not 0 <= index < len(records):
                continue
            record = records[index]
            record["tested_actions"] = (record["tested_actions"] + [event.get("action")])[-3:]
            record["last_round"] = event.get("round")
            record["last_delta"] = event.get("objective_delta_from_incumbent")
            outcomes.setdefault(index, set()).add(_outcome_status(event))
    for index, seen in outcomes.items():
        if "improved" in seen:
            records[index]["status"] = "supported"
        elif seen & {"regressed", "failed"} and "tentative_improvement" not in seen:
            records[index]["status"] = "contradicted"
        else:
            records[index]["status"] = "inconclusive"
    if (
        max_unsupported is not None
        and bound_actions >= max_unsupported
        and not any(record["status"] == "supported" for record in records)
    ):
        for record in records:
            record["status"] = "withdrawn"
    return records


def _prior_metrics(
    prior: Mapping[str, Any] | None,
    history: Any,
    max_unsupported: int | None = None,
) -> dict[str, int] | None:
    """Count how the run used the prior, including retries of contradicted items."""
    if not isinstance(prior, Mapping):
        return None
    events = [event for event in history if isinstance(event, Mapping)] if isinstance(history, Sequence) else []
    contradicted_repeats = 0
    for position, event in enumerate(events):
        before = _prior_status(prior, events[:position], max_unsupported) or []
        if any(before[index]["status"] in {"contradicted", "withdrawn"} for index in event.get("guidance_refs") or [] if 0 <= index < len(before)):
            contradicted_repeats += 1
    final = _prior_status(prior, events, max_unsupported) or []
    return {
        "prior_bound_actions": sum(bool(event.get("guidance_refs")) for event in events),
        "guidance_tested": sum(record["status"] != "untested" for record in final),
        "guidance_supported": sum(record["status"] == "supported" for record in final),
        "guidance_contradicted": sum(record["status"] == "contradicted" for record in final),
        "guidance_withdrawn": sum(record["status"] == "withdrawn" for record in final),
        "contradicted_guidance_repeats": contradicted_repeats,
    }


def normalize_external_prior(external_prior: Any) -> dict[str, Any] | None:
    """Validate a small, frozen source-grounded prior for one run."""
    if external_prior is None:
        return None
    if not isinstance(external_prior, Mapping):
        raise ValueError("external_prior must be an object")
    allowed = {
        "contract_version",
        "guidance",
        "sources",
        "route_hints",
        "evidence",
        "search_audit",
        "prior_hash",
        "source_snapshot_hash",
    }
    required = {"guidance", "sources"}
    if not required <= set(external_prior) or not set(external_prior) <= allowed:
        raise ValueError(
            "external_prior must contain guidance and sources, plus optional "
            "prior_hash and source_snapshot_hash"
        )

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

    normalized: dict[str, Any] = {
        "guidance": normalized_guidance,
        "sources": normalized_sources,
    }
    contract_version = external_prior.get("contract_version")
    if contract_version is not None:
        if contract_version != EXTERNAL_PRIOR_V2:
            raise ValueError(f"external_prior.contract_version must be {EXTERNAL_PRIOR_V2}")
        normalized["contract_version"] = EXTERNAL_PRIOR_V2

    normalized_evidence: list[dict[str, Any]] = []
    evidence = external_prior.get("evidence", [])
    if (
        not isinstance(evidence, Sequence)
        or isinstance(evidence, (str, bytes))
        or len(evidence) > MAX_PRIOR_EVIDENCE_ITEMS
    ):
        raise ValueError("external_prior.evidence must contain at most 8 objects")
    seen_evidence_ids: set[str] = set()
    for item in evidence:
        required_evidence_fields = {
            "evidence_id",
            "guidance_index",
            "source_index",
            "locator",
            "quote",
            "read_status",
        }
        if not isinstance(item, Mapping) or set(item) != required_evidence_fields:
            raise ValueError(
                "external_prior.evidence entries must contain evidence_id, "
                "guidance_index, source_index, locator, quote, and read_status"
            )
        evidence_id = item.get("evidence_id")
        guidance_index = item.get("guidance_index")
        source_index = item.get("source_index")
        locator = item.get("locator")
        quote = item.get("quote")
        if (
            not isinstance(evidence_id, str)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{1,63}", evidence_id)
            or evidence_id in seen_evidence_ids
        ):
            raise ValueError("external_prior.evidence evidence_id must be unique and stable")
        if (
            isinstance(guidance_index, bool)
            or not isinstance(guidance_index, int)
            or not 0 <= guidance_index < len(normalized_guidance)
        ):
            raise ValueError("external_prior.evidence guidance_index is out of range")
        if (
            isinstance(source_index, bool)
            or not isinstance(source_index, int)
            or not 0 <= source_index < len(normalized_sources)
        ):
            raise ValueError("external_prior.evidence source_index is out of range")
        if not isinstance(locator, str) or not locator.strip() or len(locator.strip()) > 300:
            raise ValueError("external_prior.evidence locator must be short non-empty text")
        if not isinstance(quote, str) or not quote.strip() or len(quote.strip()) > 1000:
            raise ValueError("external_prior.evidence quote must be short non-empty text")
        if item.get("read_status") != "read":
            raise ValueError("external_prior.evidence read_status must be 'read'")
        normalized_evidence.append(
            {
                "evidence_id": evidence_id,
                "guidance_index": guidance_index,
                "source_index": source_index,
                "locator": locator.strip(),
                "quote": quote.strip(),
                "read_status": "read",
            }
        )
        seen_evidence_ids.add(evidence_id)
    if normalized_evidence:
        normalized["evidence"] = normalized_evidence

    search_audit = external_prior.get("search_audit")
    if search_audit is not None:
        audit_fields = {
            "provider_mode",
            "providers_used",
            "provider_errors",
            "read_source_count",
        }
        if not isinstance(search_audit, Mapping) or set(search_audit) != audit_fields:
            raise ValueError(
                "external_prior.search_audit must contain provider_mode, providers_used, "
                "provider_errors, and read_source_count"
            )
        providers_used = search_audit.get("providers_used")
        provider_errors = search_audit.get("provider_errors")
        read_source_count = search_audit.get("read_source_count")
        if not isinstance(search_audit.get("provider_mode"), str) or not search_audit["provider_mode"].strip():
            raise ValueError("external_prior.search_audit.provider_mode must be non-empty")
        if not isinstance(providers_used, list) or any(not isinstance(item, str) or not item for item in providers_used):
            raise ValueError("external_prior.search_audit.providers_used must be a string list")
        if not isinstance(provider_errors, list) or any(not isinstance(item, str) for item in provider_errors):
            raise ValueError("external_prior.search_audit.provider_errors must be a string list")
        if isinstance(read_source_count, bool) or not isinstance(read_source_count, int) or read_source_count < 0:
            raise ValueError("external_prior.search_audit.read_source_count must be non-negative")
        normalized["search_audit"] = {
            "provider_mode": search_audit["provider_mode"].strip(),
            "providers_used": list(dict.fromkeys(providers_used)),
            "provider_errors": provider_errors,
            "read_source_count": read_source_count,
        }
    route_hints = external_prior.get("route_hints", [])
    if (
        not isinstance(route_hints, Sequence)
        or isinstance(route_hints, (str, bytes))
        or len(route_hints) > MAX_PRIOR_ROUTE_HINTS
    ):
        raise ValueError("external_prior.route_hints must contain at most 4 objects")
    normalized_hints: list[dict[str, Any]] = []
    seen_hint_actions: set[str] = set()
    for hint in route_hints:
        legacy_fields = {"action", "guidance_index"}
        v2_fields = {"action", "guidance_index", "evidence_ids", "confidence"}
        expected_fields = v2_fields if contract_version == EXTERNAL_PRIOR_V2 else legacy_fields
        if not isinstance(hint, Mapping) or set(hint) != expected_fields:
            raise ValueError(
                "external_prior.route_hints entries do not match the prior contract"
            )
        action = hint.get("action")
        guidance_index = hint.get("guidance_index")
        if (
            not isinstance(action, str)
            or not action.strip()
            or len(action.strip()) > MAX_PRIOR_ROUTE_LENGTH
            or action.strip() in seen_hint_actions
        ):
            raise ValueError("external_prior.route_hints actions must be unique short strings")
        if (
            isinstance(guidance_index, bool)
            or not isinstance(guidance_index, int)
            or not 0 <= guidance_index < len(normalized_guidance)
        ):
            raise ValueError("external_prior.route_hints guidance_index is out of range")
        normalized_hint: dict[str, Any] = {
            "action": action.strip(),
            "guidance_index": guidance_index,
        }
        if contract_version == EXTERNAL_PRIOR_V2:
            evidence_ids = hint.get("evidence_ids")
            confidence = hint.get("confidence")
            if (
                not isinstance(evidence_ids, list)
                or not evidence_ids
                or len(evidence_ids) != len(set(evidence_ids))
                or any(item not in seen_evidence_ids for item in evidence_ids)
            ):
                raise ValueError("v2 route_hints must cite one or more admitted evidence_ids")
            if confidence not in {"low", "medium", "high"}:
                raise ValueError("v2 route_hints confidence must be low, medium, or high")
            evidence_by_id = {item["evidence_id"]: item for item in normalized_evidence}
            if any(
                evidence_by_id[item]["guidance_index"] != guidance_index
                for item in evidence_ids
            ):
                raise ValueError("v2 route_hints evidence must support the same guidance item")
            normalized_hint["evidence_ids"] = evidence_ids
            normalized_hint["confidence"] = confidence
        normalized_hints.append(normalized_hint)
        seen_hint_actions.add(action.strip())
    if normalized_hints or contract_version == EXTERNAL_PRIOR_V2:
        normalized["route_hints"] = normalized_hints
    if contract_version == EXTERNAL_PRIOR_V2:
        if not normalized_evidence:
            raise ValueError("v2 external_prior requires at least one read evidence item")
        if search_audit is None or normalized["search_audit"]["read_source_count"] < 1:
            raise ValueError("v2 external_prior requires an audited read source")
    for field in ("source_snapshot_hash", "prior_hash"):
        if field in external_prior:
            value = external_prior[field]
            if not isinstance(value, str) or not _HASH_PATTERN.fullmatch(value):
                raise ValueError(f"external_prior.{field} must be sha256:<64 lowercase hex>")
            normalized[field] = value

    expected_hash = _hash_payload(_prior_payload(normalized))
    supplied_hash = normalized.get("prior_hash")
    if supplied_hash is not None and supplied_hash != expected_hash:
        raise ValueError("external_prior.prior_hash does not match the frozen payload")
    return normalized


def new_state(
    config: ControllerConfig,
    *,
    task_id: str = "task",
    external_prior: Any = None,
    run_context: str = "minimal-egab",
) -> dict[str, Any]:
    prior = normalize_external_prior(external_prior)
    return {
        "contract_version": MINIMAL_CONTROLLER_VERSION,
        "task_id": task_id,
        "run_context": run_context,
        "feedback_observation_mode": "true",
        "feedback_observation_seed": 0,
        "direction": config.direction,
        "minimum_evidence_gain": config.minimum_evidence_gain,
        "max_unsupported_prior_actions": config.max_unsupported_prior_actions,
        "allow_repeat_actions": bool(config.allow_repeat_actions),
        "budget_remaining": float(config.budget),
        "external_prior": prior,
        "external_prior_hash": external_prior_hash(prior),
        "prior_available": prior is not None,
        "prior_visible": prior is not None,
        "search_metrics": _trace_metrics([]),
        "current_candidate": None,
        "current_score": None,
        "best_candidate": None,
        "best_score": None,
        "best_action": None,
        "best_route": None,
        "incumbent_anchor": None,
        "belief_ledger": [],
        "belief_hash": _belief_hash([]),
        "unresolved_hypotheses": [],
        "last_belief_update": None,
        "last_action": None,
        "cost_to_success": None,
        "stop_reason": None,
        "history": [],
    }


def compact_summary(
    state: Mapping[str, Any],
    *,
    available_actions: Mapping[str, float] | Sequence[str] | None = None,
) -> dict[str, Any]:
    """Return only the public state needed for the next proposal."""
    history = state.get("history", [])
    actions_used = len(history) if isinstance(history, Sequence) else 0
    prior_available = bool(
        state.get("prior_available", state.get("prior_visible", False))
    )
    # Show the frozen prior at cold start only. Later rounds keep its hash for
    # audit but let public feedback, rather than repeated source text, steer the
    # next proposal.
    prior_exposed = prior_available and actions_used == 0
    action_costs: dict[str, float] = {}
    if available_actions is not None:
        if isinstance(available_actions, Mapping):
            action_costs = {
                str(action): float(cost)
                for action, cost in available_actions.items()
                if isfinite(float(cost)) and float(cost) > 0
            }
        elif not isinstance(available_actions, (str, bytes)):
            action_costs = {str(action): 1.0 for action in available_actions}
    recent_history = []
    if isinstance(history, Sequence) and not isinstance(history, (str, bytes)):
        window = [item for item in history[-3:] if isinstance(item, Mapping)]
        incumbent_round = None
        # The window is a current-vs-incumbent contrast, so under true feedback
        # it always keeps the event that produced the incumbent: that event plus
        # the two latest. Diagnostic views keep the plain latest three, since
        # which older event was retained would leak an outcome.
        if state.get("feedback_observation_mode", "true") == "true":
            improving = [
                item for item in history
                if isinstance(item, Mapping) and item.get("improved") is True
            ]
            if improving:
                incumbent = improving[-1]
                incumbent_round = incumbent.get("round")
                if all(item is not incumbent for item in window):
                    window = [incumbent] + [item for item in history[-2:] if isinstance(item, Mapping)]
        for item in window:
            if isinstance(item, Mapping):
                recent_history.append(
                    {
                        "round": item.get("round"),
                        "action": item.get("action"),
                        "score": item.get("score"),
                        "candidate": deepcopy(item.get("candidate")),
                        "objective_delta_from_incumbent": item.get(
                            "objective_delta_from_incumbent"
                        ),
                        "improved": item.get("improved"),
                        "observed_improved": item.get("observed_improved"),
                        "evidence_status": item.get("evidence_status"),
                        "feedback": item.get("feedback"),
                        "failure": item.get("failure"),
                        "proposal_reason": item.get("proposal_reason"),
                        "selected_route": item.get("selected_route", item.get("action")),
                        "proposal_route": item.get("proposal_route"),
                        "target_hypotheses": item.get("target_hypotheses", []),
                        "predicted_separation": item.get("predicted_separation"),
                        "belief_update": deepcopy(item.get("belief_update")),
                        "revisit": item.get("revisit"),
                        "prior_used": item.get("prior_used"),
                        "prior_hash": item.get("prior_hash"),
                        "guidance_refs": list(item.get("guidance_refs") or []),
                        "incumbent_event": (
                            incumbent_round is not None and item.get("round") == incumbent_round
                        ),
                    }
                )
    return {
        "task_id": state.get("task_id"),
        "budget_remaining": state.get("budget_remaining"),
        "current_candidate": state.get("current_candidate"),
        "current_score": state.get("current_score"),
        "best_candidate": state.get("best_candidate"),
        "best_score": state.get("best_score"),
        "best_action": state.get("best_action"),
        "best_route": state.get("best_route"),
        "incumbent_anchor": deepcopy(state.get("incumbent_anchor")),
        "belief_ledger": deepcopy(state.get("belief_ledger", [])),
        "unresolved_hypotheses": list(state.get("unresolved_hypotheses", [])),
        "belief_hash": state.get("belief_hash"),
        "current_objective_delta": _objective_delta(
            state.get("current_score"),
            state.get("best_score"),
            str(state.get("direction", "higher")),
        ),
        "minimum_evidence_gain": state.get("minimum_evidence_gain", 0.0),
        "external_prior": deepcopy(state.get("external_prior")) if prior_exposed else None,
        # The full prior is shown once; its per-item public status is shown
        # every round so a contradicted recommendation stays visible.
        "prior_status": _prior_status(
            state.get("external_prior"), history, state.get("max_unsupported_prior_actions")
        ),
        "external_prior_hash": state.get("external_prior_hash"),
        "prior_available": prior_available,
        "prior_exposed": prior_exposed,
        "prior_visible": prior_exposed,
        "actions_used": actions_used,
        "feedback_observation_mode": state.get("feedback_observation_mode", "true"),
        "feedback_observation_seed": state.get("feedback_observation_seed", 0),
        "action_costs": action_costs,
        "feedback_signal": _feedback_signal(history),
        "decision_focus": _decision_focus(
            history,
            prior_exposed=prior_exposed,
        ),
        "route_memory": _route_memory(history),
        "search_metrics": deepcopy(
            state.get("search_metrics", _trace_metrics(history))
        ),
        "recent_history": recent_history,
    }


def transform_public_summary(
    summary: Mapping[str, Any],
    *,
    mode: str = "true",
    seed: int | str = 0,
    round_index: int = 0,
) -> dict[str, Any]:
    """Transform only the Agent-visible feedback for a diagnostic run.

    The controller continues to execute and score actions against the real
    state.  ``randomized`` breaks the binding between an action and its public
    outcome with a deterministic per-round permutation; ``masked`` removes
    outcome values altogether while preserving task context, legal actions,
    budget, and the cold-start prior.  Both modes are diagnostic views, not
    alternate controller policies.
    """
    if mode not in FEEDBACK_OBSERVATION_MODES:
        raise ValueError(
            "feedback_observation_mode must be one of "
            + ", ".join(FEEDBACK_OBSERVATION_MODES)
        )
    view = deepcopy(dict(summary))
    if mode == "true":
        return view

    # A local, stable RNG makes a randomized-feedback trace exactly replayable
    # without changing the caller's global random stream.
    rng = random.Random(f"egab-feedback:{seed}:{int(round_index)}")
    recent = view.get("recent_history")
    recent_items = [item for item in recent if isinstance(item, Mapping)] if isinstance(recent, list) else []
    memory = view.get("route_memory")
    memory_items = [item for item in memory if isinstance(item, Mapping)] if isinstance(memory, list) else []

    if mode == "masked":
        view["current_score"] = None
        view["best_score"] = None
        view["current_objective_delta"] = None
        view["best_action"] = None
        view["best_route"] = None
        # The anchor carries the best score and its delta, and best_candidate
        # names the configuration that scored best.
        view["incumbent_anchor"] = None
        view["best_candidate"] = None
        view["feedback_signal"] = {
            "status": "masked",
            "pivot_recommended": False,
            "last_action": None,
            "objective_delta": None,
        }
        view["decision_focus"] = "masked"
        for item in recent_items:
            for field in (
                "score",
                "objective_delta_from_incumbent",
                "improved",
                "observed_improved",
                "evidence_status",
                "feedback",
                "failure",
            ):
                item[field] = None
        for item in memory_items:
            item["status"] = "masked"
            item["last_delta"] = None
        for item in _tested_prior_records(view):
            item["status"] = "masked"
            item["last_delta"] = None
        metrics = view.get("search_metrics")
        if isinstance(metrics, dict):
            for field in ("improvement_count", "regression_count", "failure_count", "pivot_count"):
                metrics[field] = None
        return view

    # Randomized mode keeps each outcome packet internally consistent, but
    # assigns whole packets to different action records. This mirrors the
    # randomized-feedback diagnostic used in prior sequential-design work and
    # avoids producing impossible mixtures of score/status/reason fields.
    outcome_fields = (
        "score",
        "objective_delta_from_incumbent",
        "improved",
        "observed_improved",
        "evidence_status",
        "feedback",
        "failure",
    )
    packets = [tuple(item.get(field) for field in outcome_fields) for item in recent_items]
    if len(packets) > 1:
        shuffled = list(packets)
        rng.shuffle(shuffled)
        for item, packet in zip(recent_items, shuffled):
            for field, value in zip(outcome_fields, packet):
                item[field] = value
    elif len(packets) == 1:
        # A one-event window cannot be permuted. Mask that event rather than
        # letting the first post-trial proposal receive the true outcome.
        for field in outcome_fields:
            recent_items[0][field] = None

    # Route memory is the main mechanism under audit, so its complete
    # status/delta pair is also detached from the corresponding action while
    # action identities, counts, and legal-action ordering remain visible.
    memory_packets = [(item.get("status"), item.get("last_delta")) for item in memory_items]
    if len(memory_packets) > 1:
        shuffled_memory = list(memory_packets)
        rng.shuffle(shuffled_memory)
        for item, (status, last_delta) in zip(memory_items, shuffled_memory):
            item["status"] = status
            item["last_delta"] = last_delta
    elif len(memory_packets) == 1:
        memory_items[0]["status"] = None
        memory_items[0]["last_delta"] = None

    # Prior status is outcome-derived: permute it among tested items only, so
    # which items were tested (an action fact) stays true.
    prior_items = _tested_prior_records(view)
    prior_packets = [(item.get("status"), item.get("last_delta")) for item in prior_items]
    if len(prior_packets) > 1:
        rng.shuffle(prior_packets)
        for item, (status, last_delta) in zip(prior_items, prior_packets):
            item["status"] = status
            item["last_delta"] = last_delta
    elif len(prior_packets) == 1:
        prior_items[0]["status"] = None
        prior_items[0]["last_delta"] = None

    # Aggregate score and incumbent anchors are outcome-derived too. Masking
    # them prevents a true best/current score from leaking around the shuffled
    # history. Task/config context and legal actions remain available.
    view["current_score"] = None
    view["best_score"] = None
    view["current_objective_delta"] = None
    view["best_action"] = None
    view["best_route"] = None
    view["incumbent_anchor"] = None
    view["best_candidate"] = None
    if recent_items:
        view["feedback_signal"] = _feedback_signal(recent_items)
    else:
        view["feedback_signal"] = {
            "status": "cold_start",
            "pivot_recommended": False,
            "last_action": None,
            "objective_delta": None,
        }
    view["decision_focus"] = (
        "explore_untested" if recent_items else
        ("explore_prior" if view.get("prior_exposed") else "explore_untested")
    )
    metrics = view.get("search_metrics")
    if isinstance(metrics, dict):
        for field in ("improvement_count", "regression_count", "failure_count", "pivot_count"):
            metrics[field] = None
    return view


SUMMARY_VIEWS = ("compact", "legacy")
# Fields every compact proposer view carries: the incumbent/current contrast,
# a three-event window, the prior and its settled status, the belief ledger
# the proposal contract writes to, legal actions, and budget.
COMPACT_SUMMARY_FIELDS = (
    "task_id",
    "budget_remaining",
    "action_costs",
    "actions_used",
    "current_candidate",
    "current_score",
    "best_candidate",
    "best_score",
    "current_objective_delta",
    "minimum_evidence_gain",
    "incumbent_anchor",
    "recent_history",
    "external_prior",
    "prior_status",
    "prior_available",
    "prior_exposed",
    "belief_ledger",
    "unresolved_hypotheses",
)
COMPACT_HISTORY_FIELDS = (
    "round",
    "action",
    "candidate",
    "score",
    "objective_delta_from_incumbent",
    "evidence_status",
    "feedback",
    "failure",
    "proposal_reason",
    "target_hypotheses",
    "guidance_refs",
    "incumbent_event",
)
# Optional cue groups for ablation. route_memory extends outcome memory past
# the three-event window; decision_focus adds hand-written policy cues;
# search_metrics is an aggregate audit count.
SUMMARY_CUES = {
    "route_memory": ("route_memory",),
    "decision_focus": ("decision_focus", "feedback_signal"),
    "search_metrics": ("search_metrics",),
}


def proposer_view(
    summary: Mapping[str, Any],
    *,
    view: str = "compact",
    cues: Sequence[str] = (),
) -> dict[str, Any]:
    """Project the internal summary onto what the proposer sees.

    ``legacy`` returns the full v13 summary unchanged. ``compact`` keeps
    ``COMPACT_SUMMARY_FIELDS`` plus any requested ``SUMMARY_CUES`` and drops
    duplicates (``best_action``/``best_route`` repeat ``incumbent_anchor``)
    and audit metadata (hashes, diagnostic mode and seed) that a proposer
    should not see. Apply after ``transform_public_summary``.
    """
    if view not in SUMMARY_VIEWS:
        raise ValueError("summary_view must be one of " + ", ".join(SUMMARY_VIEWS))
    unknown = set(cues) - set(SUMMARY_CUES)
    if unknown:
        raise ValueError("unknown summary cues: " + ", ".join(sorted(unknown)))
    if view == "legacy":
        return deepcopy(dict(summary))
    fields = list(COMPACT_SUMMARY_FIELDS)
    for cue in SUMMARY_CUES:
        if cue in cues:
            fields.extend(SUMMARY_CUES[cue])
    projected = {field: deepcopy(summary.get(field)) for field in fields if field in summary}
    history = projected.get("recent_history")
    if isinstance(history, list):
        projected["recent_history"] = [
            _compact_event(item) for item in history if isinstance(item, Mapping)
        ]
    anchor = projected.get("incumbent_anchor")
    if isinstance(anchor, dict) and "proposal_reason" in anchor:
        # The incumbent's reason is already on its window event; otherwise keep a short copy.
        if any(item.get("incumbent_event") for item in projected.get("recent_history") or []):
            anchor.pop("proposal_reason")
        else:
            anchor["proposal_reason"] = _clip(anchor["proposal_reason"])
    records = projected.get("prior_status")
    if isinstance(records, list):
        for record in records:
            if not isinstance(record, dict):
                continue
            # A settled-against item only needs to be recognized, not re-read.
            if record.get("status") in {"contradicted", "withdrawn"}:
                record.pop("guidance", None)
            if not record.get("hint_actions"):
                record.pop("hint_actions", None)
    costs = projected.get("action_costs")
    if isinstance(costs, dict) and costs and len(set(costs.values())) == 1:
        # Uniform costs carry no choice information.
        projected.pop("action_costs")
    return projected


# Compact events drop defaults that carry no evidence. Masked outcome fields
# stay as explicit nulls so a diagnostic view still reads as masked.
_EMPTY_EVENT_DEFAULTS = {"failure": None, "target_hypotheses": [], "guidance_refs": [], "incumbent_event": False}
MAX_COMPACT_REASON_CHARS = 240


def _clip(text: Any) -> Any:
    if isinstance(text, str) and len(text) > MAX_COMPACT_REASON_CHARS:
        return text[: MAX_COMPACT_REASON_CHARS - 1].rstrip() + "…"
    return text


def _compact_event(item: Mapping[str, Any]) -> dict[str, Any]:
    event = {}
    for field in COMPACT_HISTORY_FIELDS:
        value = item.get(field)
        if field in _EMPTY_EVENT_DEFAULTS and value in (None, _EMPTY_EVENT_DEFAULTS[field]):
            continue
        event[field] = _clip(value) if field == "proposal_reason" else value
    return event


def _tested_prior_records(view: Mapping[str, Any]) -> list[dict[str, Any]]:
    records = view.get("prior_status")
    if not isinstance(records, list):
        return []
    return [item for item in records if isinstance(item, dict) and item.get("status") != "untested"]


def _selection_priority(coverage: int, separation: float, expected: float, cost: float) -> float:
    return (2.0 * coverage + max(0.0, separation) + 0.25 * max(0.0, expected)) / max(cost, 1e-9)


def _sanitize_belief_update(update: Any, evidence_status: str) -> dict[str, list[dict[str, Any]]]:
    """Accept only belief changes compatible with the observed public result.

    ``evidence_status`` must describe the outcome the proposer had observed
    when it wrote the update (the latest history event), not the outcome of
    the action it is proposing. ``cold_start`` means no intervention has been
    observed yet, so only ``unresolved`` entries can be accepted.
    """
    normalized = _normalize_belief_update(update)
    if evidence_status in {"failed", "neutral", "regressed", "cold_start"}:
        normalized["supported"] = []
    if evidence_status in {"failed", "neutral", "cold_start"}:
        normalized["weakened"] = []
    return normalized


def _proposal_candidates(proposal: Any) -> list[dict[str, Any]]:
    """Normalize legacy single proposals and the v2 proposal list."""
    if not isinstance(proposal, Mapping):
        return []
    candidates = proposal.get("proposals")
    if candidates is None:
        return [dict(proposal)]
    if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
        raise ValueError("proposals must be a list")
    if not 1 <= len(candidates) <= 8:
        raise ValueError("proposals must contain 1 to 8 items")
    normalized: list[dict[str, Any]] = []
    for item in candidates:
        if not isinstance(item, Mapping):
            raise ValueError("proposal entries must be objects")
        candidate = dict(item)
        if "next_action" not in candidate and "action" in candidate:
            candidate["next_action"] = candidate["action"]
        normalized.append(candidate)
    return normalized


def _select_proposal(
    proposal: Any,
    state: Mapping[str, Any],
    valid_actions: Mapping[str, float] | Sequence[str],
) -> tuple[str | None, str, dict[str, Any] | None]:
    actions = _actions(valid_actions)
    remaining = float(state.get("budget_remaining", 0))
    previous = state.get("last_action")
    try:
        candidates = _proposal_candidates(proposal)
    except ValueError as error:
        return None, str(error), None
    if not candidates:
        return None, "invalid_action", None
    ranked: list[tuple[float, int, dict[str, Any]]] = []
    rejected: list[dict[str, Any]] = []
    # The coverage bonus rewards the first test of an unresolved hypothesis.
    # Hypotheses already targeted by an executed action do not earn it again,
    # so a proposer cannot farm priority by re-targeting its own labels.
    targeted_before = {
        target
        for event in state.get("history", [])
        if isinstance(event, Mapping)
        for target in event.get("target_hypotheses") or []
    }
    unresolved = set(state.get("unresolved_hypotheses", [])) - targeted_before
    for index, raw in enumerate(candidates):
        name = str(raw.get("next_action", ""))
        if raw.get("_rejection"):
            rejected.append({"action": name, "reason": raw["_rejection"]})
            continue
        if name not in actions:
            rejected.append({"action": name, "reason": "invalid_action"})
            continue
        if actions[name] > remaining:
            rejected.append({"action": name, "reason": "action_exceeds_budget"})
            continue
        if name == previous and not bool(raw.get("revisit")) and not state.get("allow_repeat_actions"):
            rejected.append({"action": name, "reason": "immediate_repeat"})
            continue
        try:
            targets = _normalize_target_hypotheses(raw.get("target_hypotheses"))
            _normalize_belief_update(raw.get("belief_update"))
        except ValueError as error:
            rejected.append({"action": name, "reason": str(error)})
            continue
        separation = raw.get("predicted_separation", raw.get("information_gain", 0.0))
        expected = raw.get("expected_improvement", 0.0)
        if isinstance(separation, bool) or not isinstance(separation, (int, float)) or not isfinite(float(separation)):
            rejected.append({"action": name, "reason": "invalid_predicted_separation"})
            continue
        if isinstance(expected, bool) or not isinstance(expected, (int, float)) or not isfinite(float(expected)):
            expected = 0.0
        coverage = int(bool(set(targets) & unresolved))
        priority = _selection_priority(coverage, float(separation), float(expected), actions[name])
        selected = dict(raw)
        selected["next_action"] = name
        selected["target_hypotheses"] = targets
        selected["predicted_separation"] = float(separation)
        selected["expected_improvement"] = float(expected)
        ranked.append((priority, -index, selected))
    if not ranked:
        reasons = {item.get("reason") for item in rejected}
        if reasons == {"immediate_repeat"}:
            return None, "immediate_repeat", {"rejected_proposals": rejected}
        if reasons == {"invalid_action"}:
            return None, "invalid_action", {"rejected_proposals": rejected}
        return None, "no_admissible_proposal", {"rejected_proposals": rejected}
    priority, _, selected = max(ranked, key=lambda item: (item[0], item[1]))
    selected["selection_priority"] = priority
    selected["rejected_proposals"] = rejected
    return selected["next_action"], "proposed", selected



def choose_action(
    proposal: Any,
    state: Mapping[str, Any],
    valid_actions: Mapping[str, float] | Sequence[str],
) -> tuple[str | None, str]:
    """Choose the highest-ranked admissible proposal."""
    action, reason, selected = _select_proposal(proposal, state, valid_actions)
    if action is None:
        return None, reason
    if isinstance(state, dict):
        state["_selected_proposal"] = selected
    return action, reason


def update_state(
    state: Mapping[str, Any],
    result: Mapping[str, Any],
    config: ControllerConfig,
    *,
    proposal_reason: Any = None,
    proposal_metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Record one result, retain the best candidate, and settle belief updates."""
    next_state = deepcopy(dict(state))
    action = result.get("action")
    candidate = result.get("candidate")
    if not isinstance(action, str) or not action:
        raise ValueError("result.action must be non-empty text")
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
    observed_improved = not bool(result.get("failure")) and _better(score, previous_best, config.direction)
    improved = bool(observed_improved and (previous_best is None or (objective_delta is not None and objective_delta > config.minimum_evidence_gain)))
    if result.get("failure"):
        evidence_status = "failed"
    elif improved:
        evidence_status = "improved"
    elif observed_improved:
        evidence_status = "tentative_improvement"
    elif objective_delta is not None and objective_delta < 0:
        evidence_status = "regressed"
    else:
        evidence_status = "neutral"

    # An executor may evaluate ``candidate`` but continue editing from another
    # configuration (for example, reverting to the incumbent after a
    # regression). It reports that parent as ``active_candidate`` so the
    # proposer-visible current state matches what the next action modifies.
    active_candidate = result.get("active_candidate", candidate)
    if active_candidate is None:
        raise ValueError("result.active_candidate must be non-null when provided")
    if "active_score" in result:
        try:
            active_score = float(result["active_score"])
        except (TypeError, ValueError) as error:
            raise ValueError("result.active_score must be finite") from error
        if not isfinite(active_score):
            raise ValueError("result.active_score must be finite")
    elif "active_candidate" in result:
        raise ValueError("result.active_candidate requires active_score")
    else:
        active_score = score

    next_state["budget_remaining"] = max(0.0, remaining - cost)
    next_state["last_action"] = action
    next_state["current_candidate"] = active_candidate
    next_state["current_score"] = active_score
    if improved:
        next_state["best_score"] = score
        next_state["best_candidate"] = candidate
    if _reached(next_state.get("best_score"), config) and next_state.get("cost_to_success") is None:
        next_state["cost_to_success"] = config.budget - next_state["budget_remaining"]
    if config.stop_at_threshold and _reached(next_state.get("best_score"), config):
        next_state["stop_reason"] = "quality_reached"
    elif next_state["budget_remaining"] <= 0:
        next_state["stop_reason"] = "budget_exhausted"

    metadata = proposal_metadata if isinstance(proposal_metadata, Mapping) else {}
    route = metadata.get("route") if isinstance(metadata.get("route"), str) else action
    targets = _normalize_target_hypotheses(metadata.get("target_hypotheses"))
    separation = metadata.get("predicted_separation")
    belief_before = list(next_state.get("belief_ledger", []))
    belief_before_hash = next_state.get("belief_hash") or _belief_hash(belief_before)
    proposed_update = metadata.get("belief_update")
    # The update was written before this action ran, so gate it on the latest
    # outcome the proposer could see rather than on this action's result.
    prior_history = next_state.get("history", [])
    belief_basis = prior_history[-1] if prior_history and isinstance(prior_history[-1], Mapping) else None
    belief_basis_status = _outcome_status(belief_basis) if belief_basis is not None else "cold_start"
    belief_basis_round = belief_basis.get("round") if belief_basis is not None else None
    accepted_update = _sanitize_belief_update(proposed_update, belief_basis_status) if proposed_update is not None else None
    if accepted_update is None:
        belief_ledger = belief_before
        belief_changes = {"supported": [], "weakened": [], "unresolved": []}
    else:
        belief_ledger, belief_changes = _apply_belief_update(belief_before, accepted_update, len(next_state.get("history", [])) + 1)
    belief_after_hash = _belief_hash(belief_ledger)
    next_state["belief_ledger"] = belief_ledger
    next_state["belief_hash"] = belief_after_hash
    next_state["unresolved_hypotheses"] = _belief_summary(belief_ledger)["unresolved"]
    next_state["last_belief_update"] = accepted_update
    unresolved_before = [item.get("hypothesis_id") for item in belief_before if item.get("status") == "unresolved"]
    unresolved_after = list(next_state["unresolved_hypotheses"])

    prior_available = bool(next_state.get("prior_available", next_state.get("prior_visible", False)))
    prior_exposed = metadata.get("prior_exposed") if isinstance(metadata.get("prior_exposed"), bool) else (False if not prior_available else None)
    prior_used = metadata.get("prior_used") if isinstance(metadata.get("prior_used"), bool) else (False if prior_exposed is False else None)
    if improved:
        next_state["best_action"] = action
        next_state["best_route"] = route
        next_state["incumbent_anchor"] = {"round": len(next_state["history"]) + 1, "action": action, "route": route, "score": score, "objective_delta": objective_delta, "proposal_reason": proposal_reason}

    selected = next_state.pop("_selected_proposal", {})
    next_state.setdefault("history", []).append({
        "round": len(next_state["history"]) + 1,
        "action": action,
        "cost": cost,
        "score": score,
        "objective_delta_from_incumbent": objective_delta,
        "improved": improved,
        "observed_improved": observed_improved,
        "evidence_status": evidence_status,
        "minimum_evidence_gain": config.minimum_evidence_gain,
        "candidate": candidate,
        "active_candidate": active_candidate,
        "feedback": result.get("feedback"),
        "failure": result.get("failure"),
        "proposal_reason": proposal_reason,
        "selected_route": action,
        "proposal_route": route,
        "guidance_refs": _guidance_bindings(next_state.get("external_prior"), action, metadata.get("guidance_refs")),
        # Order-anchoring diagnostics reported by the adapter, when available.
        "presented_rank": metadata.get("presented_rank") if isinstance(metadata.get("presented_rank"), int) and not isinstance(metadata.get("presented_rank"), bool) else None,
        "presented_count": metadata.get("presented_count") if isinstance(metadata.get("presented_count"), int) and not isinstance(metadata.get("presented_count"), bool) else None,
        "fixed_order_agreement": metadata.get("fixed_order_agreement") if isinstance(metadata.get("fixed_order_agreement"), bool) else None,
        # True when the proposal JSON was recovered from a malformed provider stream.
        "parse_repaired": metadata.get("parse_repaired") if isinstance(metadata.get("parse_repaired"), bool) else None,
        "revisit": metadata.get("revisit"),
        "target_hypotheses": targets,
        "predicted_separation": separation,
        "selection_priority": selected.get("selection_priority"),
        "rejected_proposals": selected.get("rejected_proposals", []),
        "belief_before_hash": belief_before_hash,
        "belief_after_hash": belief_after_hash,
        "belief_update_proposed": proposed_update,
        "belief_update": accepted_update,
        "belief_basis_round": belief_basis_round,
        "belief_basis_status": belief_basis_status,
        "belief_changes": belief_changes,
        "unresolved_before": unresolved_before,
        "unresolved_after": unresolved_after,
        "action_targets_unresolved": bool(set(targets) & set(unresolved_before)),
        "feedback_changed_belief": belief_before_hash != belief_after_hash,
        "prior_available": prior_available,
        "prior_exposed": prior_exposed,
        "prior_visible": prior_exposed,
        "prior_hash": next_state.get("external_prior_hash"),
        "prior_used": prior_used,
        "feedback_observation_mode": metadata.get("feedback_observation_mode", next_state.get("feedback_observation_mode", "true")),
        "feedback_observation_seed": metadata.get("feedback_observation_seed", next_state.get("feedback_observation_seed", 0)),
        "best_score": next_state.get("best_score"),
        "best_action": next_state.get("best_action"),
        "best_route": next_state.get("best_route"),
        "incumbent_anchor": deepcopy(next_state.get("incumbent_anchor")),
        "budget_remaining": next_state["budget_remaining"],
        "stop_reason": next_state["stop_reason"],
    })
    next_state["search_metrics"] = _trace_metrics(next_state["history"])
    next_state["prior_metrics"] = _prior_metrics(
        next_state.get("external_prior"),
        next_state["history"],
        next_state.get("max_unsupported_prior_actions"),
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
    run_context: str = "minimal-egab",
    feedback_observation_mode: str = "true",
    feedback_observation_seed: int | str = 0,
    summary_transform: Callable[[dict[str, Any]], Mapping[str, Any]] | None = None,
    max_proposal_attempts: int = 1,
    fallback_propose: Callable[[dict[str, Any], Sequence[str]], Any] | None = None,
    summary_view: str = "compact",
    summary_cues: Sequence[str] = (),
) -> dict[str, Any]:
    """Run observe -> propose -> rank -> execute until budget exhaustion.

    A failed proposal (exception, malformed or inadmissible output, or a
    ``_stop`` reason in ``PROPOSAL_FAILURE_REASONS``) is retried up to
    ``max_proposal_attempts`` times. If every attempt fails and
    ``fallback_propose`` is given, its proposal is used and the event is marked
    ``fallback_used``; otherwise the run stops. Any other ``_stop`` reason is
    terminal. The defaults keep the original stop-on-first-failure behavior.
    """
    if feedback_observation_mode not in FEEDBACK_OBSERVATION_MODES:
        raise ValueError("feedback_observation_mode must be one of " + ", ".join(FEEDBACK_OBSERVATION_MODES))
    if isinstance(max_proposal_attempts, bool) or not isinstance(max_proposal_attempts, int) or max_proposal_attempts < 1:
        raise ValueError("max_proposal_attempts must be a positive integer")
    actions = _actions(valid_actions)
    state = new_state(config, task_id=task_id, external_prior=external_prior, run_context=run_context)
    state["feedback_observation_mode"] = feedback_observation_mode
    state["feedback_observation_seed"] = feedback_observation_seed
    # Validate the view once up front so a bad config fails before any call.
    proposer_view({}, view=summary_view, cues=summary_cues)
    state["summary_view"] = summary_view
    state["summary_cues"] = sorted(set(summary_cues))
    if initial_result is not None:
        initial_score = float(initial_result["score"])
        if not isfinite(initial_score) or initial_result.get("candidate") is None:
            raise ValueError("initial_result must contain finite score and non-null candidate")
        state.update({"best_score": initial_score, "current_candidate": initial_result["candidate"], "current_score": initial_score, "best_candidate": initial_result["candidate"], "incumbent_anchor": {"round": 0, "action": None, "route": "baseline", "score": initial_score, "objective_delta": None, "proposal_reason": "initial baseline"}})
        if _reached(initial_score, config):
            state["cost_to_success"] = 0.0
            if config.stop_at_threshold:
                state["stop_reason"] = "quality_reached"
    if state["stop_reason"] is None and state["budget_remaining"] <= 0:
        state["stop_reason"] = "budget_exhausted"
    while state["stop_reason"] is None:
        available = tuple(
            name for name, cost in actions.items()
            if cost <= float(state["budget_remaining"])
            and (config.allow_repeat_actions or name != state.get("last_action"))
        )
        if not available:
            state["stop_reason"] = "no_affordable_action"
            break
        controller_summary = compact_summary(state, available_actions={name: actions[name] for name in available})
        summary = transform_public_summary(controller_summary, mode=feedback_observation_mode, seed=feedback_observation_seed, round_index=len(state.get("history", [])) + 1)
        summary = proposer_view(summary, view=summary_view, cues=summary_cues)
        if summary_transform is not None:
            transformed = summary_transform(deepcopy(summary))
            if not isinstance(transformed, Mapping):
                state["stop_reason"] = "observation_transform_error"
                break
            summary = deepcopy(dict(transformed))
        round_index = len(state.get("history", [])) + 1
        failures: list[dict[str, Any]] = []
        action: str | None = None
        proposal: Any = None
        terminal: str | None = None
        for attempt in range(1, max_proposal_attempts + 1):
            action, proposal, reason, is_terminal = _attempt_proposal(propose, summary, available, state, actions)
            if action is not None:
                break
            if is_terminal:
                terminal = reason
                break
            failures.append({"round": round_index, "attempt": attempt, "reason": reason, "source": "proposer"})
        fallback_used = False
        if action is None and terminal is None and fallback_propose is not None:
            action, proposal, reason, is_terminal = _attempt_proposal(fallback_propose, summary, available, state, actions)
            if action is not None:
                fallback_used = True
            elif is_terminal:
                terminal = reason
            else:
                failures.append({"round": round_index, "attempt": len(failures) + 1, "reason": reason, "source": "fallback"})
        state.setdefault("proposal_failures", []).extend(failures)
        if action is None:
            state["stop_reason"] = terminal or failures[-1]["reason"]
            break
        raw_result = execute(action, actions[action])
        if not isinstance(raw_result, Mapping):
            raise TypeError("execute must return a mapping")
        result = dict(raw_result)
        if result.get("action") is not None and result["action"] != action:
            raise ValueError(f"execute returned action {result['action']!r}, expected {action!r}")
        result["action"] = action
        declared_cost = actions[action]
        actual_cost = float(result.get("cost", declared_cost))
        if abs(actual_cost - declared_cost) > 1e-9:
            raise ValueError("executor cost does not match action contract")
        result["cost"] = declared_cost
        selected = state.pop("_selected_proposal", {})
        proposal_metadata = dict(selected or (proposal if isinstance(proposal, Mapping) else {}))
        proposal_metadata["prior_exposed"] = controller_summary.get("prior_exposed", False)
        proposal_metadata["feedback_observation_mode"] = feedback_observation_mode
        proposal_metadata["feedback_observation_seed"] = feedback_observation_seed
        state = update_state(state, result, config, proposal_reason=proposal_metadata.get("reason"), proposal_metadata=proposal_metadata)
        state["history"][-1]["proposal_attempts"] = len(failures) + (0 if fallback_used else 1)
        state["history"][-1]["proposal_failures"] = failures
        state["history"][-1]["fallback_used"] = fallback_used
    state.setdefault("proposal_failures", [])
    state["budget_spent"] = config.budget - float(state["budget_remaining"])
    state["fallback_count"] = sum(bool(event.get("fallback_used")) for event in state.get("history", []))
    return state


# Proposal outcomes that a retry or fallback may recover from. Any other
# ``_stop`` reason (for example ``no_state_changing_action``) ends the run.
PROPOSAL_FAILURE_REASONS = frozenset({
    "proposal_error",
    "invalid_proposal",
    "invalid_action",
    "immediate_repeat",
    "no_admissible_proposal",
})


def _attempt_proposal(
    propose: Callable[[dict[str, Any], Sequence[str]], Any],
    summary: Mapping[str, Any],
    available: Sequence[str],
    state: dict[str, Any],
    actions: Mapping[str, float],
) -> tuple[str | None, Any, str, bool]:
    """Return (action, proposal, reason, terminal) for one proposer call."""
    try:
        proposal = propose(deepcopy(dict(summary)), available)
        if isinstance(proposal, Mapping) and proposal.get("_stop"):
            reason = str(proposal["_stop"])
            return None, proposal, reason, reason not in PROPOSAL_FAILURE_REASONS
        action, selection = choose_action(proposal, state, actions)
    except Exception:
        return None, None, "proposal_error", False
    if action is None:
        return None, proposal, selection, False
    return action, proposal, selection, False
