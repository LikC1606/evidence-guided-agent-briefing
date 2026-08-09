#!/usr/bin/env python3
"""Shared contracts for evidence-guided prior bundles and belief ledgers."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from statistics import mean
from typing import Any


BUNDLE_VERSION = "egab.prior_bundle.v1"
CARD_VERSION = "egab.prior_card.v1"
MANIFEST_VERSION = "egab.prior_manifest.v1"
LEDGER_VERSION = "egab.belief_ledger.v1"
FREE_TEXT_VERSION = "egab.free_text_prior.v1"
NATIVE_MANIFEST_VERSION = "egab.native_manifest.v1"
ANNOTATION_VERSION = "egab.ledger_annotation.v1"

CARD_STATES = {"dormant", "unresolved", "supported", "contradicted", "retired", "abstained"}
INITIAL_CARD_STATES = {"dormant", "unresolved", "abstained"}
REVIEW_STATUSES = {"unreviewed", "proxy_reviewed", "human_reviewed", "abstained"}
REVIEWER_TYPES = {"none", "proxy_llm", "human", "mixed"}
TRANSFER_LEVELS = {"low", "moderate", "high"}
CRITICALITY_LEVELS = {"critical", "important", "exploratory"}
OBSERVATION_QUALITIES = {"valid", "ambiguous", "invalid", "missing"}
ANNOTATION_MODES = {"deterministic_harness", "blinded_human", "blinded_model", "agent_self_report"}
RESOLUTION_DESIGN_TAGS = {"matched_contrast", "equivalent_discriminating_test"}
SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
CARD_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{1,63}$")

ALLOWED_TRANSITIONS = {
    "dormant": {"dormant", "unresolved", "abstained"},
    "unresolved": {"unresolved", "supported", "contradicted", "retired", "abstained"},
    "supported": {"supported", "contradicted", "retired", "abstained"},
    "contradicted": {"contradicted", "unresolved", "retired", "abstained"},
    "retired": {"retired"},
    "abstained": {"abstained", "dormant", "unresolved"},
}

HIGH_RISK_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in [
        r"\bthe (?:true|exact|hidden) (?:answer|equation|label|mechanism) is\b",
        r"\bground[- ]truth (?:answer|equation|label|value)\b",
        r"\bmust choose from\b",
        r"\bonly choose from\b",
        r"\bdo not consider any other\b",
        r"\bfixed candidate (?:list|set)\b",
        r"\bhidden evaluator\b",
        r"\bsibling[- ]arm\b",
    ]
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def canonical_json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_bytes(payload: bytes) -> str:
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


def sha256_payload(payload: Any) -> str:
    return sha256_bytes(canonical_json_bytes(payload))


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_probability(value: Any) -> bool:
    return is_number(value) and 0 <= float(value) <= 1


def is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def add_required_errors(payload: Any, fields: list[str], prefix: str, errors: list[str]) -> None:
    if not isinstance(payload, dict):
        errors.append(f"{prefix} must be an object")
        return
    for field in fields:
        if field not in payload:
            errors.append(f"{prefix} missing {field}")


def high_risk_text_findings(value: Any, prefix: str) -> list[str]:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    return [f"{prefix} contains answer-space or leakage phrase: {pattern.pattern}" for pattern in HIGH_RISK_PATTERNS if pattern.search(text)]


def source_fingerprint(sources: list[dict[str, Any]]) -> str:
    normalized = [
        {
            "source_id": source.get("source_id"),
            "locator": source.get("locator"),
            "snapshot_path": source.get("snapshot_path"),
            "snapshot_hash": source.get("snapshot_hash"),
            "spans": source.get("spans"),
        }
        for source in sorted(sources, key=lambda item: str(item.get("source_id") or ""))
    ]
    return sha256_payload(normalized)


def validate_card(
    card: Any,
    index: int,
    sources_by_id: dict[str, dict[str, Any]],
    budget: float | None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    prefix = f"cards[{index}]"
    required = [
        "contract_version",
        "card_id",
        "source_ids",
        "role",
        "claim",
        "rival",
        "test",
        "applicability",
        "falsification",
        "abstain_if",
        "provenance",
        "priority",
        "transfer",
        "state",
        "evidence_count",
        "contradiction_count",
    ]
    add_required_errors(card, required, prefix, errors)
    if not isinstance(card, dict):
        return errors, warnings
    if card.get("contract_version") != CARD_VERSION:
        errors.append(f"{prefix}.contract_version must be {CARD_VERSION}")
    for field in ["card_id", "role", "claim", "rival"]:
        if not nonempty_text(card.get(field)):
            errors.append(f"{prefix}.{field} must be non-empty text")
    if nonempty_text(card.get("card_id")) and not CARD_ID_RE.fullmatch(card["card_id"]):
        errors.append(f"{prefix}.card_id has an invalid format")
    if str(card.get("claim") or "").strip().casefold() == str(card.get("rival") or "").strip().casefold():
        errors.append(f"{prefix}.claim and rival must be distinct")
    card_sources = strings(card.get("source_ids"))
    if not card_sources:
        errors.append(f"{prefix}.source_ids must contain at least one source")
    if len(card_sources) != len(set(card_sources)):
        errors.append(f"{prefix}.source_ids must be unique")
    missing_sources = sorted(set(card_sources) - set(sources_by_id))
    if missing_sources:
        errors.append(f"{prefix}.source_ids reference unknown sources: {', '.join(missing_sources)}")
    for field in ["applicability", "falsification", "abstain_if"]:
        if not strings(card.get(field)):
            errors.append(f"{prefix}.{field} must contain at least one item")

    test = card.get("test")
    add_required_errors(test, ["design", "cost", "expected_observation"], f"{prefix}.test", errors)
    if isinstance(test, dict):
        if not nonempty_text(test.get("design")):
            errors.append(f"{prefix}.test.design must be non-empty text")
        if not nonempty_text(test.get("expected_observation")):
            errors.append(f"{prefix}.test.expected_observation must be non-empty text")
        try:
            cost = float(test.get("cost"))
            if cost < 0:
                errors.append(f"{prefix}.test.cost must be non-negative")
            if budget is not None and cost > budget:
                errors.append(f"{prefix}.test.cost exceeds the full task budget")
        except (TypeError, ValueError):
            errors.append(f"{prefix}.test.cost must be numeric")

    provenance = card.get("provenance")
    add_required_errors(provenance, ["source_spans", "source_fingerprint"], f"{prefix}.provenance", errors)
    if isinstance(provenance, dict):
        cited_spans = strings(provenance.get("source_spans"))
        if not cited_spans:
            errors.append(f"{prefix}.provenance.source_spans must contain at least one exact span")
        if len(cited_spans) != len(set(cited_spans)):
            errors.append(f"{prefix}.provenance.source_spans must be unique")
        selected_sources = [sources_by_id[source_id] for source_id in card_sources if source_id in sources_by_id]
        known_spans = {
            span
            for source in selected_sources
            for span in strings(source.get("spans"))
        }
        unknown_spans = sorted(set(cited_spans) - known_spans)
        if unknown_spans:
            errors.append(f"{prefix}.provenance.source_spans contain text absent from frozen sources")
        for source_id in card_sources:
            source = sources_by_id.get(source_id)
            if source and not set(cited_spans).intersection(strings(source.get("spans"))):
                errors.append(f"{prefix}.provenance does not cite an exact span from {source_id}")
        fingerprint = provenance.get("source_fingerprint")
        if not is_sha256(fingerprint):
            errors.append(f"{prefix}.provenance.source_fingerprint must be a sha256 digest")
        elif selected_sources and fingerprint != source_fingerprint(selected_sources):
            errors.append(f"{prefix}.provenance.source_fingerprint does not match its frozen sources")

    priority = card.get("priority")
    add_required_errors(priority, ["decision_relevance", "criticality"], f"{prefix}.priority", errors)
    if isinstance(priority, dict):
        try:
            relevance = float(priority.get("decision_relevance"))
            if not 0 <= relevance <= 1:
                errors.append(f"{prefix}.priority.decision_relevance must be in [0, 1]")
        except (TypeError, ValueError):
            errors.append(f"{prefix}.priority.decision_relevance must be numeric")
        if priority.get("criticality") not in CRITICALITY_LEVELS:
            errors.append(f"{prefix}.priority.criticality must be one of {sorted(CRITICALITY_LEVELS)}")

    transfer = card.get("transfer")
    transfer_fields = ["source_reliability", "task_fit", "transfer_uncertainty"]
    add_required_errors(transfer, transfer_fields, f"{prefix}.transfer", errors)
    if isinstance(transfer, dict):
        for field in transfer_fields:
            if transfer.get(field) not in TRANSFER_LEVELS:
                errors.append(f"{prefix}.transfer.{field} must be one of {sorted(TRANSFER_LEVELS)}")

    state = card.get("state")
    if state not in CARD_STATES:
        errors.append(f"{prefix}.state must be one of {sorted(CARD_STATES)}")
    elif state not in INITIAL_CARD_STATES:
        errors.append(f"{prefix}.state must be a pre-run state, not {state}")
    for field in ["evidence_count", "contradiction_count"]:
        value = card.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            errors.append(f"{prefix}.{field} must be a non-negative integer")
        elif value != 0:
            errors.append(f"{prefix}.{field} must be zero in a frozen pre-run bundle")

    for field in ["role", "claim", "rival", "test", "notes"]:
        if field in card:
            errors.extend(high_risk_text_findings(card[field], f"{prefix}.{field}"))
    if len(str(card.get("claim") or "").split()) > 80:
        warnings.append(f"{prefix}.claim is longer than 80 words")
    return errors, warnings


def validate_bundle(payload: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    required = ["contract_version", "task_id", "prior_version", "objective", "runtime", "sources", "cards", "review", "abstention"]
    add_required_errors(payload, required, "prior_bundle", errors)
    if not isinstance(payload, dict):
        return {"status": "failed", "errors": errors, "warnings": warnings}
    if payload.get("contract_version") != BUNDLE_VERSION:
        errors.append(f"prior_bundle.contract_version must be {BUNDLE_VERSION}")
    for field in ["task_id", "prior_version", "objective"]:
        if not nonempty_text(payload.get(field)):
            errors.append(f"prior_bundle.{field} must be non-empty text")

    runtime = payload.get("runtime")
    add_required_errors(runtime, ["required_reads", "budget", "budget_unit", "finalization_rule"], "prior_bundle.runtime", errors)
    budget: float | None = None
    if isinstance(runtime, dict):
        if not strings(runtime.get("required_reads")):
            errors.append("prior_bundle.runtime.required_reads must contain at least one path")
        try:
            budget = float(runtime.get("budget"))
            if budget <= 0:
                errors.append("prior_bundle.runtime.budget must be positive")
        except (TypeError, ValueError):
            errors.append("prior_bundle.runtime.budget must be numeric")
        for field in ["budget_unit", "finalization_rule"]:
            if not nonempty_text(runtime.get(field)):
                errors.append(f"prior_bundle.runtime.{field} must be non-empty text")

    sources = payload.get("sources")
    if not isinstance(sources, list):
        errors.append("prior_bundle.sources must be a list")
        sources = []
    if not sources:
        errors.append("prior_bundle.sources must contain at least one frozen source")
    sources_by_id: dict[str, dict[str, Any]] = {}
    for index, source in enumerate(sources):
        prefix = f"sources[{index}]"
        add_required_errors(
            source,
            ["source_id", "title", "locator", "snapshot_path", "snapshot_hash", "snapshot_kind", "spans"],
            prefix,
            errors,
        )
        if not isinstance(source, dict):
            continue
        source_id = str(source.get("source_id") or "").strip()
        if not source_id:
            errors.append(f"{prefix}.source_id must be non-empty")
        elif source_id in sources_by_id:
            errors.append(f"duplicate source_id: {source_id}")
        else:
            sources_by_id[source_id] = source
        for field in ["title", "locator", "snapshot_path", "snapshot_hash"]:
            if not nonempty_text(source.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty text")
        if source.get("snapshot_hash") is not None and not is_sha256(source.get("snapshot_hash")):
            errors.append(f"{prefix}.snapshot_hash must be a sha256 digest")
        if source.get("snapshot_kind") not in {"content", "metadata", "local_artifact"}:
            errors.append(f"{prefix}.snapshot_kind is invalid")
        elif source.get("snapshot_kind") == "metadata":
            warnings.append(f"{prefix} has metadata-only provenance; do not treat it as passage-verified evidence")
        source_spans = strings(source.get("spans"))
        if not source_spans:
            errors.append(f"{prefix}.spans must contain at least one exact source span")
        elif len(source_spans) != len(set(source_spans)):
            errors.append(f"{prefix}.spans must be unique")

    abstention = payload.get("abstention")
    add_required_errors(abstention, ["active", "reason"], "prior_bundle.abstention", errors)
    abstaining = bool(abstention.get("active")) if isinstance(abstention, dict) else False
    if abstaining and not nonempty_text(abstention.get("reason")):
        errors.append("prior_bundle.abstention.reason is required when active")

    cards = payload.get("cards")
    if not isinstance(cards, list):
        errors.append("prior_bundle.cards must be a list")
        cards = []
    if abstaining:
        if len(cards) > 7:
            errors.append("an abstaining prior bundle may not contain more than seven cards")
    elif not 3 <= len(cards) <= 7:
        errors.append("a non-abstaining prior bundle must contain 3-7 cards")
    card_ids: set[str] = set()
    for index, card in enumerate(cards):
        card_errors, card_warnings = validate_card(card, index, sources_by_id, budget)
        errors.extend(card_errors)
        warnings.extend(card_warnings)
        if isinstance(card, dict):
            card_id = str(card.get("card_id") or "").strip()
            if card_id in card_ids:
                errors.append(f"duplicate card_id: {card_id}")
            card_ids.add(card_id)

    review = payload.get("review")
    add_required_errors(review, ["status", "reviewer_type"], "prior_bundle.review", errors)
    if isinstance(review, dict):
        if review.get("status") not in REVIEW_STATUSES:
            errors.append(f"prior_bundle.review.status must be one of {sorted(REVIEW_STATUSES)}")
        if review.get("reviewer_type") not in REVIEWER_TYPES:
            errors.append(f"prior_bundle.review.reviewer_type must be one of {sorted(REVIEWER_TYPES)}")
        if review.get("status") == "human_reviewed" and review.get("reviewer_type") not in {"human", "mixed"}:
            errors.append("human_reviewed status requires human or mixed reviewer_type")
        if review.get("status") == "proxy_reviewed" and review.get("reviewer_type") not in {"proxy_llm", "mixed"}:
            errors.append("proxy_reviewed status requires proxy_llm or mixed reviewer_type")
        if review.get("status") == "unreviewed" and review.get("reviewer_type") != "none":
            errors.append("unreviewed status requires reviewer_type none")
        if review.get("status") == "abstained" and not abstaining:
            errors.append("review status abstained requires an active bundle abstention")
        if abstaining and review.get("status") != "abstained":
            errors.append("an active bundle abstention requires review status abstained")

    return {
        "status": "failed" if errors else "ok",
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "card_count": len(cards),
            "source_count": len(sources),
            "abstaining": abstaining,
            "bundle_hash": sha256_payload(payload),
            "source_fingerprint": source_fingerprint([source for source in sources if isinstance(source, dict)]),
        },
    }


def validate_source_snapshots(bundle: dict[str, Any], bundle_root: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    root = bundle_root.resolve()
    checked = 0
    for index, source in enumerate(bundle.get("sources", [])):
        if not isinstance(source, dict):
            continue
        prefix = f"sources[{index}]"
        raw_path = source.get("snapshot_path")
        if not nonempty_text(raw_path):
            errors.append(f"{prefix}.snapshot_path must be non-empty text")
            continue
        relative = Path(raw_path)
        if relative.is_absolute():
            errors.append(f"{prefix}.snapshot_path must be relative to the bundle directory")
            continue
        path = (root / relative).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            errors.append(f"{prefix}.snapshot_path escapes the bundle directory")
            continue
        if not path.is_file():
            errors.append(f"{prefix}.snapshot_path does not exist: {raw_path}")
            continue
        checked += 1
        if sha256_file(path) != source.get("snapshot_hash"):
            errors.append(f"{prefix}.snapshot_hash does not match {raw_path}")
        try:
            snapshot_text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"{prefix}.snapshot_path must be a UTF-8 text snapshot")
            continue
        for span_index, span in enumerate(strings(source.get("spans"))):
            if span not in snapshot_text:
                errors.append(f"{prefix}.spans[{span_index}] is absent from {raw_path}")
        if source.get("snapshot_kind") == "metadata":
            warnings.append(f"{prefix} is metadata-only and cannot support a passage-verified claim")
    return {
        "status": "failed" if errors else "ok",
        "errors": errors,
        "warnings": warnings,
        "stats": {"source_count": len(bundle.get("sources", [])), "checked_snapshot_count": checked},
    }


def render_list(items: list[str]) -> str:
    return "; ".join(items) if items else "none"


def render_prior(bundle: dict[str, Any]) -> str:
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    bundle_hash = validation["stats"]["bundle_hash"]
    runtime = bundle["runtime"]
    lines = [
        "# Evidence-Guided Experiment Planning Prior",
        "",
        f"<!-- prior_bundle_hash: {bundle_hash} -->",
        "",
        f"Objective: {bundle['objective']}",
        "",
        "This is a source-grounded soft prior. Keep the complete legal hypothesis",
        "and action spaces open. Observations and the task contract override this",
        "document. Use routes outside these cards when feedback supports them.",
        "",
        "## Runtime Contract",
        "",
        f"- Read before every decision: {render_list(strings(runtime.get('required_reads')))}.",
        f"- Budget: {runtime['budget']} {runtime['budget_unit']}.",
        f"- Finalization: {runtime['finalization_rule']}",
        "- Preserve a common reference and use matched contrasts when feasible.",
        "- The experiment harness records card state changes and observation references in a verifier-side ledger.",
        "- Reserve a challenge or held-out check when the budget permits.",
        "",
        "## Prior Cards",
        "",
    ]
    if bundle["abstention"]["active"]:
        lines.extend([f"Prior status: abstained. Reason: {bundle['abstention']['reason']}", ""])
    for card in bundle["cards"]:
        test = card["test"]
        transfer = card["transfer"]
        lines.extend(
            [
                f"### {card['card_id']}: {card['role']}",
                "",
                f"- Sources: {', '.join(card['source_ids'])}.",
                f"- Transfer: source reliability {transfer['source_reliability']}; task fit {transfer['task_fit']}; uncertainty {transfer['transfer_uncertainty']}.",
                f"- Claim: {card['claim']}",
                f"- Rival: {card['rival']}",
                f"- Applicability: {render_list(strings(card['applicability']))}.",
                f"- Cheapest test: {test['design']} (cost {test['cost']}); expect {test['expected_observation']}.",
                f"- Falsify with: {render_list(strings(card['falsification']))}.",
                f"- Abstain when: {render_list(strings(card['abstain_if']))}.",
                "",
            ]
        )
    lines.extend(
        [
            "## Decision Rule",
            "",
            "1. Mark inapplicable cards dormant before allocating measurements.",
            "2. Prefer the affordable experiment that best separates an important unresolved claim from its rival.",
            "3. Do not continue a supported card without residual, challenge, or interaction evidence.",
            "4. Demote or retire a card after valid contradictory feedback; do not repeat it without a recorded reason.",
            "5. Do not assign a nonlinear shape or interaction without an identifiable design.",
            "6. Finalize when required and record unresolved uncertainty instead of issuing another experiment.",
            "",
            "## Sources",
            "",
        ]
    )
    for source in bundle["sources"]:
        lines.append(f"- {source['source_id']}: {source['title']}. {source['locator']}")
    return "\n".join(lines).rstrip() + "\n"


def _source_titles(bundle: dict[str, Any]) -> dict[str, str]:
    """Return stable source labels without exposing verifier-only paths."""
    return {
        str(source["source_id"]): str(source["title"])
        for source in bundle.get("sources", [])
        if isinstance(source, dict) and source.get("source_id") and source.get("title")
    }


def render_free_text_prior(bundle: dict[str, Any]) -> str:
    """Render an evidence-equivalent prose control from the same frozen bundle.

    The prose arm intentionally removes card IDs, machine metadata, exact
    snapshot paths, and the structured claim/rival labels.  It retains the
    source-backed semantic content and the same decision tests so that the
    structured-vs-prose comparison changes representation rather than evidence.
    """
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    runtime = bundle["runtime"]
    titles = _source_titles(bundle)
    lines = [
        "# Evidence-Guided Experiment Planning Evidence Brief",
        "",
        "This document is an advisory summary of the same reviewed source material",
        "used to construct the structured prior. It changes attention, not the",
        "legal hypothesis or action space. The task contract and valid observations",
        "override every suggestion below; outside routes remain legal.",
        "",
        f"Objective: {bundle['objective']}",
        "",
        "Before each decision, read the task program, current feedback, and the",
        f"execution contract. The declared budget is {runtime['budget']} {runtime['budget_unit']},",
        f"with finalization rule: {runtime['finalization_rule']}",
        "Use a shared reference and matched contrasts when they are legal, reserve",
        "a challenge or held-out check when affordable, and record uncertainty rather",
        "than inventing a missing mechanism.",
        "",
        "## Evidence Summary",
        "",
    ]
    for index, card in enumerate(bundle["cards"], 1):
        source_names = [titles.get(source_id, source_id) for source_id in strings(card["source_ids"])]
        source_text = ", ".join(source_names)
        applicability = render_list(strings(card["applicability"]))
        falsification = render_list(strings(card["falsification"]))
        abstain = render_list(strings(card["abstain_if"]))
        test = card["test"]
        transfer = card["transfer"]
        lines.extend(
            [
                f"Evidence thread {index}: The task exposes {card['role'].rstrip('.')}. "
                f"Sources ({source_text}) support this local expectation: {card['claim']} "
                f"A competing explanation is that {card['rival'].rstrip('.')}. "
                f"Transfer is {transfer['source_reliability']} reliable, with {transfer['task_fit']} task fit "
                f"and {transfer['transfer_uncertainty']} uncertainty.",
                f"Use the thread when {applicability.rstrip('.')}. The cheapest discriminating measurement "
                f"is to {test['design'].rstrip('.')} (cost {test['cost']}); look for {test['expected_observation'].rstrip('.')}. "
                f"Weaken or reject it when {falsification.rstrip('.')}. Abstain when {abstain.rstrip('.')}.",
                "",
            ]
        )
    lines.extend(
        [
            "## Working Boundary",
            "",
            "Choose the affordable measurement that most clearly separates a relevant",
            "explanation from its alternative. Do not infer a nonlinear shape from one",
            "contrast, do not repeat a contradicted idea without a recorded reason, and",
            "finish when the execution contract requires finalization. The complete",
            "equation, hypothesis, and measurement spaces remain open.",
            "",
            "The evidence was reviewed before execution. A proxy review is not human",
            "validation, and post-run outcomes must not be used to rewrite this brief",
            "for the same comparison.",
            "",
            "## Sources",
            "",
        ]
    )
    for source in bundle["sources"]:
        lines.append(f"- {source['title']} ({source['locator']})")
    rendered = "\n".join(lines).rstrip() + "\n"
    leakage = high_risk_text_findings(rendered, "FREE_TEXT")
    forbidden_artifact_terms = [
        "prior_cards.json",
        "prior_manifest.json",
        "free_text_manifest.json",
        "native_manifest.json",
        "source_snapshots/",
        "policy_ir.json",
        "current_ablation_results",
        "sibling_arm_outputs",
    ]
    leakage.extend(
        f"FREE_TEXT exposes verifier-only artifact term: {term}"
        for term in forbidden_artifact_terms
        if term in rendered
    )
    if leakage:
        raise ValueError("free-text rendering failed leakage audit: " + "; ".join(leakage))
    return rendered


def build_free_text_manifest(
    bundle: dict[str, Any],
    task_contract: Path,
    rendered: str,
    structured_rendered: str | None = None,
) -> dict[str, Any]:
    """Build a reproducible, verifier-side manifest for the prose arm."""
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    if not task_contract.is_file():
        raise ValueError(f"task contract does not exist: {task_contract}")
    if not rendered.strip():
        raise ValueError("rendered free-text prior is empty")
    manifest: dict[str, Any] = {
        "contract_version": FREE_TEXT_VERSION,
        "task_id": bundle["task_id"],
        "prior_version": bundle["prior_version"],
        "task_contract_hash": sha256_file(task_contract),
        "card_bundle_hash": validation["stats"]["bundle_hash"],
        "source_fingerprint": validation["stats"]["source_fingerprint"],
        "rendered_text_hash": sha256_text(rendered),
        "word_count": len(rendered.split()),
        "visible_token_estimate": len(rendered.split()),
        "action_space_unchanged": True,
        "visibility": {
            "agent_visible_artifacts": ["free_text_prior.md"],
            "verifier_only_artifacts": ["prior_cards.json", "free_text_manifest.json", "source_snapshots/", "belief_ledger.json"],
            "forbidden_artifacts": ["AGENTS.md", "hidden_labels", "owner_evaluator", "sibling_arm_outputs", "current_ablation_results"],
        },
        "review": deepcopy(bundle["review"]),
    }
    if structured_rendered is not None:
        manifest["structured_word_count"] = len(structured_rendered.split())
        manifest["relative_word_delta"] = round(
            abs(manifest["word_count"] - manifest["structured_word_count"])
            / max(1, manifest["structured_word_count"]),
            6,
        )
    return manifest


def validate_free_text_manifest(
    manifest: Any,
    bundle: dict[str, Any],
    rendered: str,
    task_contract: Path,
    structured_rendered: str | None = None,
    max_relative_word_delta: float | None = None,
) -> dict[str, Any]:
    """Validate the prose-arm manifest and optional token-balance constraint."""
    errors: list[str] = []
    required = [
        "contract_version",
        "task_id",
        "prior_version",
        "task_contract_hash",
        "card_bundle_hash",
        "source_fingerprint",
        "rendered_text_hash",
        "word_count",
        "visible_token_estimate",
        "action_space_unchanged",
        "visibility",
        "review",
    ]
    add_required_errors(manifest, required, "free_text_manifest", errors)
    if not isinstance(manifest, dict):
        return {"status": "failed", "errors": errors, "warnings": []}
    try:
        expected = build_free_text_manifest(bundle, task_contract, rendered, structured_rendered)
    except (OSError, ValueError) as exc:
        errors.append(str(exc))
        expected = {}
    if rendered != render_free_text_prior(bundle):
        errors.append("free_text_prior.md does not equal the deterministic prose rendering of the frozen bundle")
    compared_fields = [
        "contract_version",
        "task_id",
        "prior_version",
        "task_contract_hash",
        "card_bundle_hash",
        "source_fingerprint",
        "rendered_text_hash",
        "word_count",
        "visible_token_estimate",
        "action_space_unchanged",
    ]
    if structured_rendered is not None:
        compared_fields.extend(["structured_word_count", "relative_word_delta"])
    for field in compared_fields:
        if field in expected and manifest.get(field) != expected[field]:
            errors.append(f"free_text_manifest.{field} does not match frozen inputs")
    visibility = manifest.get("visibility")
    if not isinstance(visibility, dict):
        errors.append("free_text_manifest.visibility must be an object")
    else:
        if set(strings(visibility.get("agent_visible_artifacts"))) != {"free_text_prior.md"}:
            errors.append("free_text_manifest exposes an unexpected agent-visible artifact")
        if set(strings(visibility.get("verifier_only_artifacts"))) != set(expected.get("visibility", {}).get("verifier_only_artifacts", [])):
            errors.append("free_text_manifest.verifier_only_artifacts does not match the prose profile")
        if set(strings(visibility.get("forbidden_artifacts"))) != set(expected.get("visibility", {}).get("forbidden_artifacts", [])):
            errors.append("free_text_manifest.forbidden_artifacts does not match the prose profile")
    if manifest.get("review") != expected.get("review"):
        errors.append("free_text_manifest.review does not match the frozen bundle")
    errors.extend(high_risk_text_findings(rendered, "FREE_TEXT"))
    for term in ["prior_cards.json", "prior_manifest.json", "free_text_manifest.json", "native_manifest.json", "source_snapshots/", "policy_ir.json", "current_ablation_results", "sibling_arm_outputs"]:
        if term in rendered:
            errors.append(f"FREE_TEXT exposes verifier-only artifact term: {term}")
    if structured_rendered is not None and max_relative_word_delta is not None:
        relative = abs(len(rendered.split()) - len(structured_rendered.split())) / max(1, len(structured_rendered.split()))
        if relative > max_relative_word_delta + 1e-12:
            errors.append(
                f"free-text visible word count differs from structured prior by {relative:.6f}, "
                f"exceeding {max_relative_word_delta:.6f}"
            )
    return {
        "status": "failed" if errors else "ok",
        "errors": errors,
        "warnings": [],
        "stats": {
            "word_count": len(rendered.split()),
            "rendered_text_hash": sha256_text(rendered),
        },
    }


def build_manifest(bundle: dict[str, Any], task_contract: Path, rendered: str) -> dict[str, Any]:
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    if not task_contract.is_file():
        raise ValueError(f"task contract does not exist: {task_contract}")
    return {
        "contract_version": MANIFEST_VERSION,
        "task_id": bundle["task_id"],
        "prior_version": bundle["prior_version"],
        "task_contract_hash": sha256_file(task_contract),
        "card_bundle_hash": validation["stats"]["bundle_hash"],
        "rendered_prior_hash": sha256_text(rendered),
        "source_fingerprint": validation["stats"]["source_fingerprint"],
        "action_space_unchanged": True,
        "visibility": {
            "agent_visible_artifacts": ["AGENTS.md"],
            "verifier_only_artifacts": ["prior_cards.json", "prior_manifest.json", "source_snapshots/", "belief_ledger.json"],
            "forbidden_artifacts": ["free_text_prior.md", "hidden_labels", "owner_evaluator", "sibling_arm_outputs", "current_ablation_results"],
        },
        "review": deepcopy(bundle["review"]),
    }


def build_native_manifest(bundle: dict[str, Any], task_contract: Path) -> dict[str, Any]:
    """Build the verifier-side identity for an arm with no visible prior."""
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    if not task_contract.is_file():
        raise ValueError(f"task contract does not exist: {task_contract}")
    return {
        "contract_version": NATIVE_MANIFEST_VERSION,
        "task_id": bundle["task_id"],
        "prior_version": bundle["prior_version"],
        "task_contract_hash": sha256_file(task_contract),
        "card_bundle_hash": validation["stats"]["bundle_hash"],
        "source_fingerprint": validation["stats"]["source_fingerprint"],
        "action_space_unchanged": True,
        "visibility": {
            "agent_visible_artifacts": [],
            "verifier_only_artifacts": ["prior_cards.json", "native_manifest.json", "source_snapshots/", "belief_ledger.json"],
            "forbidden_artifacts": ["AGENTS.md", "free_text_prior.md", "hidden_labels", "owner_evaluator", "sibling_arm_outputs", "current_ablation_results"],
        },
        "review": deepcopy(bundle["review"]),
    }


def validate_native_manifest(
    manifest: Any,
    bundle: dict[str, Any],
    task_contract: Path,
) -> dict[str, Any]:
    """Validate a no-visible-prior arm against the common frozen evaluator bundle."""
    errors: list[str] = []
    required = [
        "contract_version",
        "task_id",
        "prior_version",
        "task_contract_hash",
        "card_bundle_hash",
        "source_fingerprint",
        "action_space_unchanged",
        "visibility",
        "review",
    ]
    add_required_errors(manifest, required, "native_manifest", errors)
    if not isinstance(manifest, dict):
        return {"status": "failed", "errors": errors, "warnings": []}
    try:
        expected = build_native_manifest(bundle, task_contract)
    except (OSError, ValueError) as exc:
        errors.append(str(exc))
        expected = {}
    for field in required:
        if field in expected and manifest.get(field) != expected[field]:
            errors.append(f"native_manifest.{field} does not match frozen inputs")
    visibility = manifest.get("visibility")
    if isinstance(visibility, dict) and strings(visibility.get("agent_visible_artifacts")):
        errors.append("NATIVE must not expose an agent-visible prior artifact")
    return {
        "status": "failed" if errors else "ok",
        "errors": errors,
        "warnings": [],
        "stats": {"task_contract_hash": expected.get("task_contract_hash")},
    }


def validate_manifest_binding(manifest: Any, bundle: dict[str, Any]) -> dict[str, Any]:
    """Validate fields that bind any primary-arm manifest to a card bundle."""
    errors: list[str] = []
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        errors.append("cannot bind a manifest to an invalid prior bundle")
    if not isinstance(manifest, dict):
        return {"status": "failed", "errors": [*errors, "manifest must be an object"], "warnings": []}
    version = manifest.get("contract_version")
    if version not in {MANIFEST_VERSION, FREE_TEXT_VERSION, NATIVE_MANIFEST_VERSION}:
        errors.append("manifest contract_version is not a supported primary-arm profile")
    expected = {
        "task_id": bundle.get("task_id"),
        "prior_version": bundle.get("prior_version"),
        "card_bundle_hash": validation.get("stats", {}).get("bundle_hash"),
        "source_fingerprint": validation.get("stats", {}).get("source_fingerprint"),
        "review": bundle.get("review"),
        "action_space_unchanged": True,
    }
    for field, value in expected.items():
        if manifest.get(field) != value:
            errors.append(f"manifest.{field} does not match the frozen bundle")
    if not is_sha256(manifest.get("task_contract_hash")):
        errors.append("manifest.task_contract_hash must be a sha256 digest")
    rendered_field = {
        MANIFEST_VERSION: "rendered_prior_hash",
        FREE_TEXT_VERSION: "rendered_text_hash",
    }.get(version)
    if rendered_field and not is_sha256(manifest.get(rendered_field)):
        errors.append(f"manifest.{rendered_field} must be a sha256 digest")
    expected_visibility = {
        MANIFEST_VERSION: {
            "agent_visible_artifacts": ["AGENTS.md"],
            "verifier_only_artifacts": ["prior_cards.json", "prior_manifest.json", "source_snapshots/", "belief_ledger.json"],
            "forbidden_artifacts": ["free_text_prior.md", "hidden_labels", "owner_evaluator", "sibling_arm_outputs", "current_ablation_results"],
        },
        FREE_TEXT_VERSION: {
            "agent_visible_artifacts": ["free_text_prior.md"],
            "verifier_only_artifacts": ["prior_cards.json", "free_text_manifest.json", "source_snapshots/", "belief_ledger.json"],
            "forbidden_artifacts": ["AGENTS.md", "hidden_labels", "owner_evaluator", "sibling_arm_outputs", "current_ablation_results"],
        },
        NATIVE_MANIFEST_VERSION: {
            "agent_visible_artifacts": [],
            "verifier_only_artifacts": ["prior_cards.json", "native_manifest.json", "source_snapshots/", "belief_ledger.json"],
            "forbidden_artifacts": ["AGENTS.md", "free_text_prior.md", "hidden_labels", "owner_evaluator", "sibling_arm_outputs", "current_ablation_results"],
        },
    }.get(version)
    if expected_visibility is not None and manifest.get("visibility") != expected_visibility:
        errors.append("manifest.visibility does not match its primary-arm profile")
    return {"status": "failed" if errors else "ok", "errors": errors, "warnings": []}


def validate_manifest(
    manifest: Any,
    bundle: dict[str, Any],
    rendered: str,
    task_contract: Path,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    required = [
        "contract_version",
        "task_id",
        "prior_version",
        "task_contract_hash",
        "card_bundle_hash",
        "rendered_prior_hash",
        "source_fingerprint",
        "visibility",
        "review",
    ]
    add_required_errors(manifest, required, "prior_manifest", errors)
    if not isinstance(manifest, dict):
        return {"status": "failed", "errors": errors, "warnings": warnings}
    expected = build_manifest(bundle, task_contract, rendered)
    if rendered != render_prior(bundle):
        errors.append("AGENTS.md does not equal the deterministic rendering of the frozen bundle")
    for field in [
        "contract_version",
        "task_id",
        "prior_version",
        "task_contract_hash",
        "card_bundle_hash",
        "rendered_prior_hash",
        "source_fingerprint",
        "action_space_unchanged",
    ]:
        if manifest.get(field) != expected.get(field):
            errors.append(f"prior_manifest.{field} does not match the frozen bundle")
    visibility = manifest.get("visibility")
    if not isinstance(visibility, dict):
        errors.append("prior_manifest.visibility must be an object")
    else:
        visible = set(strings(visibility.get("agent_visible_artifacts")))
        if visible != {"AGENTS.md"}:
            errors.append("primary document-only manifest must expose only AGENTS.md to the agent")
        forbidden_visible = visible & {"policy_ir.json", "prior_cards.json", "prior_manifest.json", "source_snapshots/"}
        if forbidden_visible:
            errors.append(f"verifier-only artifacts are agent-visible: {', '.join(sorted(forbidden_visible))}")
        if set(strings(visibility.get("verifier_only_artifacts"))) != set(expected["visibility"]["verifier_only_artifacts"]):
            errors.append("prior_manifest.visibility.verifier_only_artifacts does not match the primary profile")
        if set(strings(visibility.get("forbidden_artifacts"))) != set(expected["visibility"]["forbidden_artifacts"]):
            errors.append("prior_manifest.visibility.forbidden_artifacts does not match the primary profile")
    if manifest.get("review") != expected["review"]:
        errors.append("prior_manifest.review does not match the frozen bundle")
    errors.extend(high_risk_text_findings(rendered, "AGENTS.md"))
    word_count = len(rendered.split())
    if word_count > 1200:
        errors.append(f"AGENTS.md has {word_count} words; maximum is 1200")
    return {
        "status": "failed" if errors else "ok",
        "errors": errors,
        "warnings": warnings,
        "stats": {"word_count": word_count, "rendered_prior_hash": sha256_text(rendered)},
    }


EVENT_REQUIRED_FIELDS = [
    "round",
    "action_id",
    "action_summary",
    "cost",
    "observation_quality",
    "selected_reason",
    "expected_discrimination",
    "actual_discrimination",
    "target_card_ids",
    "design_tags",
    "redundant",
    "challenge",
    "held_out",
    "finalization",
    "pivoted_from_cards",
    "card_updates",
]
EVENT_BOOLEAN_FIELDS = ["redundant", "challenge", "held_out", "finalization"]


def validate_ledger_annotation(annotation: Any, require_primary: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    required = [
        "contract_version",
        "mode",
        "annotator_id",
        "rubric_hash",
        "source_trace_hash",
        "arm_blinded",
        "arm_invariant",
        "double_annotation_rate",
        "agreement_metric",
        "agreement_value",
    ]
    add_required_errors(annotation, required, "ledger_annotation", errors)
    if not isinstance(annotation, dict):
        return {"status": "failed", "errors": errors, "warnings": []}
    if annotation.get("contract_version") != ANNOTATION_VERSION:
        errors.append(f"ledger_annotation.contract_version must be {ANNOTATION_VERSION}")
    mode = annotation.get("mode")
    if mode not in ANNOTATION_MODES:
        errors.append(f"ledger_annotation.mode must be one of {sorted(ANNOTATION_MODES)}")
    if not nonempty_text(annotation.get("annotator_id")):
        errors.append("ledger_annotation.annotator_id must be non-empty text")
    for field in ["rubric_hash", "source_trace_hash"]:
        if not is_sha256(annotation.get(field)):
            errors.append(f"ledger_annotation.{field} must be a sha256 digest")
    for field in ["arm_blinded", "arm_invariant"]:
        if not isinstance(annotation.get(field), bool):
            errors.append(f"ledger_annotation.{field} must be boolean")
    rate = annotation.get("double_annotation_rate")
    if not is_probability(rate):
        errors.append("ledger_annotation.double_annotation_rate must be in [0, 1]")
    agreement_metric = annotation.get("agreement_metric")
    agreement_value = annotation.get("agreement_value")
    if agreement_metric is not None and not nonempty_text(agreement_metric):
        errors.append("ledger_annotation.agreement_metric must be null or non-empty text")
    if agreement_value is not None and not is_probability(agreement_value):
        errors.append("ledger_annotation.agreement_value must be null or in [0, 1]")
    if mode == "deterministic_harness" and annotation.get("arm_invariant") is not True:
        errors.append("deterministic harness annotation must be arm-invariant")
    if mode in {"blinded_human", "blinded_model"}:
        if annotation.get("arm_blinded") is not True:
            errors.append("judgment-based annotation must be blinded to arm")
        if not is_number(rate) or float(rate) <= 0:
            errors.append("judgment-based annotation requires a positive double-annotation rate")
        if not nonempty_text(agreement_metric) or not is_probability(agreement_value):
            errors.append("judgment-based annotation requires an agreement metric and value")
    if require_primary:
        if mode == "agent_self_report":
            errors.append("agent self-report cannot be the sole primary DRIY annotation")
        if annotation.get("arm_invariant") is not True:
            errors.append("primary DRIY annotation must use an arm-invariant rubric")
    return {"status": "failed" if errors else "ok", "errors": errors, "warnings": []}


def initial_ledger(
    bundle: dict[str, Any],
    manifest_hash: str,
    arm: str = "",
    seed: Any = "",
    annotation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    if not is_sha256(manifest_hash):
        raise ValueError("manifest_hash must be a sha256 digest")
    if annotation is not None:
        annotation_validation = validate_ledger_annotation(annotation)
        if annotation_validation["status"] != "ok":
            raise ValueError("invalid ledger annotation: " + "; ".join(annotation_validation["errors"]))
    ledger = {
        "contract_version": LEDGER_VERSION,
        "task_id": bundle["task_id"],
        "prior_manifest_hash": manifest_hash,
        "arm": arm,
        "seed": seed,
        "status": "running",
        "cards": [
            {
                "card_id": card["card_id"],
                "state": card["state"],
                "evidence_count": card["evidence_count"],
                "contradiction_count": card["contradiction_count"],
            }
            for card in bundle["cards"]
        ],
        "rounds": [],
        "final_uncertainties": [],
    }
    if annotation is not None:
        ledger["annotation"] = deepcopy(annotation)
    return ledger


def event_shape_errors(event: Any, card_ids: set[str], expected_round: int) -> list[str]:
    errors: list[str] = []
    prefix = f"rounds[{expected_round - 1}]"
    add_required_errors(event, EVENT_REQUIRED_FIELDS, prefix, errors)
    if not isinstance(event, dict):
        return errors
    if event.get("round") != expected_round:
        errors.append(f"{prefix}.round must be the next contiguous round ({expected_round})")
    for field in ["action_id", "action_summary", "selected_reason"]:
        if not nonempty_text(event.get(field)):
            errors.append(f"{prefix}.{field} must be non-empty text")
    if not is_number(event.get("cost")) or float(event.get("cost", -1)) < 0:
        errors.append(f"{prefix}.cost must be a non-negative number")
    if event.get("observation_quality") not in OBSERVATION_QUALITIES:
        errors.append(f"{prefix}.observation_quality is invalid")
    if not is_probability(event.get("expected_discrimination")):
        errors.append(f"{prefix}.expected_discrimination must be in [0, 1]")
    actual = event.get("actual_discrimination")
    if actual is not None and not is_probability(actual):
        errors.append(f"{prefix}.actual_discrimination must be null or in [0, 1]")
    for field in EVENT_BOOLEAN_FIELDS:
        if not isinstance(event.get(field), bool):
            errors.append(f"{prefix}.{field} must be boolean")
    for field in ["target_card_ids", "design_tags", "pivoted_from_cards"]:
        values = strings(event.get(field))
        if not isinstance(event.get(field), list):
            errors.append(f"{prefix}.{field} must be a list")
        elif len(values) != len(event[field]) or len(values) != len(set(values)):
            errors.append(f"{prefix}.{field} must contain unique non-empty strings")
    referenced_cards = set(strings(event.get("target_card_ids"))) | set(strings(event.get("pivoted_from_cards")))
    unknown_cards = sorted(referenced_cards - card_ids)
    if unknown_cards:
        errors.append(f"{prefix} references unknown cards: {', '.join(unknown_cards)}")
    updates = event.get("card_updates")
    if not isinstance(updates, list):
        errors.append(f"{prefix}.card_updates must be a list")
        return errors
    seen_updates: set[str] = set()
    for update_index, update in enumerate(updates):
        update_prefix = f"{prefix}.card_updates[{update_index}]"
        add_required_errors(update, ["card_id", "state_before", "state_after", "evidence_refs"], update_prefix, errors)
        if not isinstance(update, dict):
            continue
        card_id = str(update.get("card_id") or "").strip()
        if card_id not in card_ids:
            errors.append(f"{update_prefix}.card_id is unknown: {card_id}")
        if card_id in seen_updates:
            errors.append(f"{prefix}.card_updates contains duplicate card: {card_id}")
        seen_updates.add(card_id)
        before = update.get("state_before")
        after = update.get("state_after")
        if before not in CARD_STATES or after not in CARD_STATES:
            errors.append(f"{update_prefix} has an invalid card state")
        evidence_refs = strings(update.get("evidence_refs"))
        if not isinstance(update.get("evidence_refs"), list):
            errors.append(f"{update_prefix}.evidence_refs must be a list")
        elif len(evidence_refs) != len(update["evidence_refs"]) or len(evidence_refs) != len(set(evidence_refs)):
            errors.append(f"{update_prefix}.evidence_refs must contain unique non-empty strings")
        if before != after and event.get("observation_quality") == "valid" and not evidence_refs:
            errors.append(f"{update_prefix} requires evidence_refs for a valid state change")
        if after in {"contradicted", "retired"} and before != after and not nonempty_text(update.get("override_reason")):
            errors.append(f"{update_prefix}.override_reason is required when contradicting or retiring a card")
    if event.get("finalization"):
        if is_number(event.get("cost")) and float(event["cost"]) != 0:
            errors.append(f"{prefix}.cost must be zero for finalization")
        if strings(event.get("target_card_ids")) or updates:
            errors.append(f"{prefix} finalization may not target or update cards")
    return errors


def apply_ledger_event(ledger: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(ledger)
    if result.get("status") != "running":
        raise ValueError("cannot append a round to a non-running ledger")
    cards = {
        card["card_id"]: card
        for card in result.get("cards", [])
        if isinstance(card, dict) and card.get("card_id")
    }
    errors = event_shape_errors(event, set(cards), len(result.get("rounds", [])) + 1)
    action_ids = {
        str(row.get("action_id"))
        for row in result.get("rounds", [])
        if isinstance(row, dict) and row.get("action_id")
    }
    if event.get("action_id") in action_ids:
        errors.append(f"duplicate action_id: {event.get('action_id')}")
    if errors:
        raise ValueError("; ".join(errors))
    quality = event["observation_quality"]
    for update in event["card_updates"]:
        card_id = update["card_id"]
        before = update["state_before"]
        after = update["state_after"]
        if cards[card_id]["state"] != before:
            raise ValueError(f"ledger state mismatch for {card_id}: expected {cards[card_id]['state']}, got {before}")
        if after not in ALLOWED_TRANSITIONS.get(str(before), set()):
            raise ValueError(f"invalid card transition for {card_id}: {before} -> {after}")
        if quality != "valid" and before != after:
            raise ValueError(f"{quality} observation cannot change card state for {card_id}")
        cards[card_id]["state"] = after
        evidence_refs = strings(update["evidence_refs"])
        if evidence_refs:
            cards[card_id]["last_observation_id"] = evidence_refs[-1]
        if quality == "valid" and after == "supported":
            cards[card_id]["evidence_count"] += 1
        if quality == "valid" and after == "contradicted":
            cards[card_id]["contradiction_count"] += 1
        if quality == "valid" and after == "retired" and before not in {"contradicted", "retired"}:
            cards[card_id]["contradiction_count"] += 1
    result["rounds"].append(deepcopy(event))
    if event["finalization"]:
        result["status"] = "finalized"
    return result


def finalize_ledger(
    ledger: dict[str, Any],
    event: dict[str, Any],
    final_uncertainties: list[str],
) -> dict[str, Any]:
    if not event.get("finalization"):
        raise ValueError("final ledger event must set finalization=true")
    if (
        not isinstance(final_uncertainties, list)
        or len(strings(final_uncertainties)) != len(final_uncertainties)
        or len(final_uncertainties) != len(set(final_uncertainties))
    ):
        raise ValueError("final uncertainties must be unique non-empty strings")
    result = apply_ledger_event(ledger, event)
    result["final_uncertainties"] = list(final_uncertainties)
    return result


def validate_ledger(
    ledger: Any,
    bundle: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    required = [
        "contract_version",
        "task_id",
        "prior_manifest_hash",
        "status",
        "cards",
        "rounds",
        "final_uncertainties",
    ]
    add_required_errors(ledger, required, "belief_ledger", errors)
    if not isinstance(ledger, dict):
        return {"status": "failed", "errors": errors, "warnings": warnings}
    if ledger.get("contract_version") != LEDGER_VERSION:
        errors.append(f"belief_ledger.contract_version must be {LEDGER_VERSION}")
    if not nonempty_text(ledger.get("task_id")):
        errors.append("belief_ledger.task_id must be non-empty text")
    if not is_sha256(ledger.get("prior_manifest_hash")):
        errors.append("belief_ledger.prior_manifest_hash must be a sha256 digest")
    if ledger.get("status") not in {"running", "finalized", "aborted"}:
        errors.append("belief_ledger.status is invalid")
    if "annotation" in ledger:
        annotation_validation = validate_ledger_annotation(ledger.get("annotation"))
        errors.extend(annotation_validation["errors"])
    if bundle and ledger.get("task_id") != bundle.get("task_id"):
        errors.append("belief_ledger.task_id does not match prior bundle")
    if manifest:
        if ledger.get("prior_manifest_hash") != sha256_payload(manifest):
            errors.append("belief_ledger.prior_manifest_hash does not match the manifest")
        if ledger.get("task_id") != manifest.get("task_id"):
            errors.append("belief_ledger.task_id does not match the manifest")
        if bundle:
            binding = validate_manifest_binding(manifest, bundle)
            errors.extend(f"belief_ledger manifest binding: {error}" for error in binding["errors"])
    cards = ledger.get("cards")
    rounds = ledger.get("rounds")
    if not isinstance(cards, list):
        errors.append("belief_ledger.cards must be a list")
        cards = []
    if not isinstance(rounds, list):
        errors.append("belief_ledger.rounds must be a list")
        rounds = []
    card_ids = [str(card.get("card_id") or "") for card in cards if isinstance(card, dict)]
    if len(card_ids) != len(cards) or any(not card_id for card_id in card_ids):
        errors.append("belief_ledger cards must be objects with non-empty card IDs")
    if len(card_ids) != len(set(card_ids)):
        errors.append("belief_ledger contains duplicate card IDs")
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        if card.get("state") not in CARD_STATES:
            errors.append(f"belief_ledger.cards[{index}].state is invalid")
        for field in ["evidence_count", "contradiction_count"]:
            if not isinstance(card.get(field), int) or isinstance(card.get(field), bool) or card.get(field) < 0:
                errors.append(f"belief_ledger.cards[{index}].{field} must be a non-negative integer")
    uncertainties = ledger.get("final_uncertainties")
    if not isinstance(uncertainties, list):
        errors.append("belief_ledger.final_uncertainties must be a list")
    elif len(strings(uncertainties)) != len(uncertainties) or len(uncertainties) != len(set(uncertainties)):
        errors.append("belief_ledger.final_uncertainties must contain unique non-empty strings")
    for index, event in enumerate(rounds):
        errors.extend(event_shape_errors(event, set(card_ids), index + 1))
    action_ids = [str(event.get("action_id")) for event in rounds if isinstance(event, dict) and event.get("action_id")]
    if len(action_ids) != len(set(action_ids)):
        errors.append("belief_ledger action IDs must be unique")
    finalization_rounds = [index for index, event in enumerate(rounds) if isinstance(event, dict) and event.get("finalization")]
    if len(finalization_rounds) > 1:
        errors.append("belief_ledger may contain only one finalization round")
    if finalization_rounds and finalization_rounds[-1] != len(rounds) - 1:
        errors.append("belief_ledger finalization must be the last round")
    if ledger.get("status") == "finalized" and not finalization_rounds:
        errors.append("finalized ledger requires a finalization round")
    if ledger.get("status") in {"running", "aborted"} and finalization_rounds:
        errors.append(f"{ledger.get('status')} ledger may not contain a finalization round")
    total_cost = sum(float(event.get("cost") or 0) for event in rounds if isinstance(event, dict) and is_number(event.get("cost")))
    if bundle:
        bundle_validation = validate_bundle(bundle)
        if bundle_validation["status"] != "ok":
            errors.append("cannot validate ledger against an invalid prior bundle")
        expected_ids = [card["card_id"] for card in bundle.get("cards", []) if isinstance(card, dict)]
        if card_ids != expected_ids:
            errors.append("belief_ledger card IDs or order do not match the prior bundle")
        try:
            budget = float(bundle.get("runtime", {}).get("budget"))
            if total_cost > budget + 1e-9:
                errors.append(f"belief_ledger total cost {total_cost:g} exceeds budget {budget:g}")
        except (TypeError, ValueError):
            pass
        if bundle_validation["status"] == "ok" and is_sha256(ledger.get("prior_manifest_hash")):
            replay = initial_ledger(
                bundle,
                ledger["prior_manifest_hash"],
                arm=ledger.get("arm", ""),
                seed=ledger.get("seed", ""),
                annotation=ledger.get("annotation"),
            )
            try:
                for event in rounds:
                    replay = apply_ledger_event(replay, event)
            except (KeyError, TypeError, ValueError) as exc:
                errors.append(f"belief_ledger replay failed: {exc}")
            else:
                if replay["cards"] != cards:
                    errors.append("belief_ledger final card snapshot does not match replayed rounds")
                if ledger.get("status") != "aborted" and replay["status"] != ledger.get("status"):
                    errors.append("belief_ledger status does not match replayed rounds")
    return {
        "status": "failed" if errors else "ok",
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "card_count": len(cards),
            "round_count": len(rounds),
            "total_cost": round(total_cost, 6),
        },
    }


def rounds_through_horizon(
    rounds: list[dict[str, Any]],
    max_cost: float | None,
    max_round: int | None,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    cumulative_cost = 0.0
    for event in rounds:
        if max_round is not None and int(event["round"]) > max_round:
            break
        next_cost = cumulative_cost + float(event["cost"])
        if max_cost is not None and next_cost > max_cost + 1e-9:
            break
        selected.append(event)
        cumulative_cost = next_cost
    return selected


def ledger_metrics(
    ledger: dict[str, Any],
    bundle: dict[str, Any],
    max_cost: float | None = None,
    max_round: int | None = None,
) -> dict[str, Any]:
    validation = validate_ledger(ledger, bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid belief ledger: " + "; ".join(validation["errors"]))
    if max_cost is not None and max_cost <= 0:
        raise ValueError("max_cost must be positive")
    if max_round is not None and max_round < 1:
        raise ValueError("max_round must be positive")
    card_weights = {
        card["card_id"]: float(card["priority"]["decision_relevance"])
        for card in bundle["cards"]
    }
    initial_active = {
        card["card_id"]
        for card in bundle["cards"]
        if card["state"] == "unresolved"
    }
    all_rounds = [event for event in ledger["rounds"] if isinstance(event, dict)]
    rounds = rounds_through_horizon(all_rounds, max_cost, max_round)
    replay = initial_ledger(
        bundle,
        ledger["prior_manifest_hash"],
        arm=ledger.get("arm", ""),
        seed=ledger.get("seed", ""),
    )
    for event in rounds:
        replay = apply_ledger_event(replay, event)
    final_cards = {card["card_id"]: card for card in replay["cards"]}
    qualifying_resolutions: set[str] = set()
    for event in rounds:
        if event["observation_quality"] != "valid":
            continue
        if not RESOLUTION_DESIGN_TAGS.intersection(strings(event["design_tags"])):
            continue
        for update in event["card_updates"]:
            if update["state_before"] == update["state_after"]:
                continue
            if update["state_after"] in {"supported", "contradicted", "retired"} and strings(update["evidence_refs"]):
                qualifying_resolutions.add(update["card_id"])
    resolved = {
        card_id
        for card_id in initial_active & qualifying_resolutions
        if final_cards[card_id]["state"] in {"supported", "contradicted", "retired"}
    }
    valid_measurement_rounds = [
        event
        for event in rounds
        if event["observation_quality"] == "valid" and not event["finalization"]
    ]
    tested = {
        card_id
        for event in valid_measurement_rounds
        for card_id in strings(event["target_card_ids"])
        if card_id in initial_active
    }
    total_cost = sum(float(event["cost"]) for event in rounds)
    resolved_weight = sum(card_weights[card_id] for card_id in resolved)
    active_weight = sum(card_weights[card_id] for card_id in initial_active)
    actual_values = [
        float(event["actual_discrimination"])
        for event in valid_measurement_rounds
        if is_number(event.get("actual_discrimination"))
    ]
    expected_values = [float(event["expected_discrimination"]) for event in valid_measurement_rounds]
    matched = [event for event in valid_measurement_rounds if "matched_contrast" in strings(event["design_tags"])]
    redundant = [event for event in valid_measurement_rounds if event["redundant"]]
    challenges = [event for event in valid_measurement_rounds if event["challenge"]]
    held_out = [event for event in valid_measurement_rounds if event["held_out"]]
    rival_interaction_cards = {
        card_id
        for event in valid_measurement_rounds
        if "rival_interaction" in strings(event["design_tags"])
        for card_id in strings(event["target_card_ids"])
        if card_id in initial_active
    }
    post_contradiction_repeats = 0
    contradicted: set[str] = set()
    pivot_latencies: list[int] = []
    contradicted_at: dict[str, int] = {}
    for event in rounds:
        round_index = int(event["round"])
        targets = set(strings(event["target_card_ids"])) if not event["finalization"] else set()
        post_contradiction_repeats += len(targets & contradicted)
        for card_id in strings(event["pivoted_from_cards"]):
            if card_id in contradicted_at:
                pivot_latencies.append(max(0, round_index - contradicted_at[card_id]))
                contradicted.discard(card_id)
                contradicted_at.pop(card_id, None)
        for update in event["card_updates"]:
            card_id = update["card_id"]
            if update["state_after"] in {"contradicted", "retired"} and update["state_before"] not in {"contradicted", "retired"}:
                contradicted.add(card_id)
                contradicted_at.setdefault(card_id, round_index)
    full_horizon = max_cost is None and max_round is None
    return {
        "task_id": ledger.get("task_id"),
        "arm": ledger.get("arm", ""),
        "seed": ledger.get("seed", ""),
        "status": ledger.get("status"),
        "horizon_cost": max_cost,
        "horizon_round": max_round,
        "rounds": len(rounds),
        "valid_measurement_rounds": len(valid_measurement_rounds),
        "total_cost": round(total_cost, 6),
        "resolved_card_count": len(resolved),
        "resolved_weight": round(resolved_weight, 6),
        "driy": round(resolved_weight / total_cost, 6) if total_cost > 0 else None,
        "weighted_resolution_rate": round(resolved_weight / active_weight, 6) if active_weight > 0 else None,
        "coverage_rate": round(len(tested) / len(initial_active), 6) if initial_active else None,
        "matched_contrast_rate": round(len(matched) / len(valid_measurement_rounds), 6) if valid_measurement_rounds else None,
        "redundant_measurement_rate": round(len(redundant) / len(valid_measurement_rounds), 6) if valid_measurement_rounds else None,
        "post_contradiction_repeat_count": post_contradiction_repeats,
        "pivot_latency_mean": round(mean(pivot_latencies), 6) if pivot_latencies else None,
        "challenge_count": len(challenges),
        "held_out_count": len(held_out),
        "rival_interaction_card_count": len(rival_interaction_cards),
        "finalization_compliant": (
            ledger.get("status") == "finalized" and bool(rounds) and rounds[-1]["finalization"]
            if full_horizon
            else None
        ),
        "expected_discrimination_mean": round(mean(expected_values), 6) if expected_values else None,
        "actual_discrimination_mean": round(mean(actual_values), 6) if actual_values else None,
    }
