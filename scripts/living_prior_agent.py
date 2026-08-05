#!/usr/bin/env python3
"""Agent-facing adapter for EGAB living priors and open hypothesis generation."""

from __future__ import annotations

import hashlib
import math
import os
import re
import stat
from pathlib import Path
from typing import Any

from scripts.living_prior import (
    update_living_prior_from_observation,
    validate_living_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


LEGACY_AGENT_TRACE_CONTRACT = "egab.living_prior_agent_trace.v1"
AGENT_TRACE_CONTRACT = "egab.living_prior_agent_trace.v2"
CONTEXT_MANIFEST_CONTRACT = "egab.living_prior_context.v1"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TRACE_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "hypothesis_id",
    "hypothesis_sha256",
    "knowledge_use",
    "primary_operator_id",
    "operator_definition",
    "source_card_ids",
    "mechanism_trace",
    "predicted_normalized_gain",
    "falsification_condition",
    "literature_query",
    "literature_query_purpose",
}
_LEGACY_TRACE_FIELDS = _TRACE_FIELDS - {
    "literature_query",
    "literature_query_purpose",
}
_DEFINITION_FIELDS = {
    "operator_id",
    "baseline",
    "modification",
    "mechanism",
    "applicability_conditions",
    "failure_modes",
}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _finite(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _bullet_lines(values: list[str]) -> list[str]:
    return [f"  - {value}" for value in values] or ["  - None recorded."]


def render_living_prior_prompt(prior: dict[str, Any]) -> str:
    """Render causal literature knowledge before unconstrained generation."""
    errors = validate_living_prior(prior)
    if errors:
        raise ValueError("; ".join(errors))
    policy = prior["generation_policy"]
    lines = [
        "# EGAB Living Prior Research Context",
        "",
        f"Task: {prior['task_id']}",
        f"Task context: {prior['task_context']}",
        f"Completed experimental rounds: {prior['round']}",
        "",
        "Generate one falsifiable hypothesis directly from the complete open hypothesis space.",
        "The entries below are transferable research modifications, not routes or a shortlist.",
        "Use, adapt, or reject them after reasoning about task fit. You may introduce a new",
        "operator that is absent from this knowledge base. Do not enumerate, score, rank, or",
        "rerank controller-provided candidates.",
        "Posterior values are predictive task memory, not a causal claim, controller score,",
        "or instruction to repeat the highest-valued modification.",
        "",
        "Generation support invariant:",
        f"- native base mass: {float(policy['native_base_mass']):.3f}",
        f"- knowledge mass: {float(policy['knowledge_mass']):.3f}",
        "- positive native mass preserves support for every hypothesis reachable by the native agent",
        "",
        "## Transferable Modifications",
    ]
    for operator in prior["operators"]:
        posterior = operator["posterior"]
        lines.extend(
            [
                "",
                f"### {operator['operator_id']}",
                f"Origin: {operator['origin']}",
                (
                    "Current predictive task-fit belief (uncertain, not ranked): "
                    f"mean {float(posterior['mean']):+.3f}, "
                    f"variance {float(posterior['variance']):.4f}, "
                    f"evidence count {posterior['evidence_count']}"
                ),
                "Baselines:",
                *_bullet_lines(operator["baseline_variants"]),
                "Modifications:",
                *_bullet_lines(operator["modification_variants"]),
                "Why the modification may work:",
            ]
        )
        for mechanism in operator["mechanisms"]:
            lines.append(f"  - {mechanism['summary']}")
            lines.extend(f"    - {step}" for step in mechanism["causal_chain"])
        lines.extend(["Applicability conditions:", *_bullet_lines(operator["applicability_conditions"])])
        lines.extend(["Failure conditions:", *_bullet_lines(operator["failure_modes"])])
        lines.append("Evidence and reported effects:")
        if operator["sources"]:
            for source in operator["sources"]:
                effect = source["effect"]
                mechanism = source["mechanism"]
                lines.extend(
                    [
                        f"  - Delta Card {source['card_id']}",
                        f"    - baseline: {source['baseline']}",
                        f"    - modification: {source['modification']}",
                        (
                            "    - reported effect: "
                            f"{float(effect['normalized_gain']):+.3f} normalized gain, "
                            f"variance {float(effect['variance']):.4f}; "
                            f"{effect['reported_change']}"
                        ),
                        f"    - why: {mechanism['summary']}",
                        (
                            "    - applies when: "
                            + "; ".join(source["applicability_conditions"])
                        ),
                        (
                            "    - can fail when: "
                            + (
                                "; ".join(source["failure_modes"])
                                if source["failure_modes"]
                                else "none reported"
                            )
                        ),
                        (
                            f"    - source: {source['title']}; {source['url']}; "
                            f"{source['locator']}"
                        ),
                    ]
                )
        else:
            lines.append("  - No literature source; learned from task-local discovery.")
        task_evidence = [
            row
            for row in prior.get("task_evidence", [])
            if row["operator_id"] == operator["operator_id"]
        ]
        lines.append("Task-local evidence:")
        if not task_evidence:
            lines.append("  - Not tested on this task yet.")
        for evidence in task_evidence:
            lines.extend(
                [
                    (
                        f"  - Round {evidence['round']} / {evidence['hypothesis_id']}: "
                        f"gain {float(evidence['normalized_gain']):+.6f}, "
                        f"variance {float(evidence['variance']):.4f}, "
                        f"status {evidence['attribution_status']}"
                    ),
                    f"    - observed mechanism: {evidence['mechanism_assessment']}",
                    f"    - failure analysis: {evidence['failure_analysis']}",
                ]
            )
    lines.extend(
        [
            "",
            "## Required Attribution",
            "",
            "After generating the hypothesis, write `living_prior_agent_trace.json`.",
            "Declare whether literature was adopted, adapted, or rejected; the primary operator;",
            "the source cards actually used; the mechanism link; predicted normalized gain; and",
            "one falsification condition. A knowledge-base-external hypothesis must declare its",
            "new operator definition. This declaration records attribution after generation; it",
            "does not constrain generation to the listed operators.",
            "If previous public feedback leaves a specific unresolved mechanism, set one concise",
            "`literature_query` and `literature_query_purpose` for next-round retrieval. Otherwise",
            "set both fields to null. A query requests evidence; it does not choose the hypothesis.",
            "",
        ]
    )
    return "\n".join(lines)


def _valid_definition(value: object, operator_id: str) -> bool:
    if not isinstance(value, dict) or set(value) != _DEFINITION_FIELDS:
        return False
    if value.get("operator_id") != operator_id:
        return False
    if not all(_text(value.get(field)) for field in ("operator_id", "baseline", "modification")):
        return False
    mechanism = value.get("mechanism")
    if not isinstance(mechanism, dict) or set(mechanism) != {"summary", "causal_chain"}:
        return False
    if not _text(mechanism.get("summary")):
        return False
    for field, nonempty in (("causal_chain", True),):
        rows = mechanism.get(field)
        if not isinstance(rows, list) or (nonempty and not rows) or not all(_text(row) for row in rows):
            return False
    for field, nonempty in (("applicability_conditions", True), ("failure_modes", False)):
        rows = value.get(field)
        if not isinstance(rows, list) or (nonempty and not rows) or not all(_text(row) for row in rows):
            return False
    return True


def validate_living_prior_agent_trace(
    prior: dict[str, Any], payload: object
) -> list[str]:
    """Validate post-generation knowledge attribution against the supplied prior."""
    prior_errors = validate_living_prior(prior)
    if prior_errors:
        return prior_errors
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        LEGACY_AGENT_TRACE_CONTRACT,
        AGENT_TRACE_CONTRACT,
    }:
        return ["invalid living-prior agent trace contract"]
    errors: list[str] = []
    expected_fields = (
        _TRACE_FIELDS
        if payload["contract_version"] == AGENT_TRACE_CONTRACT
        else _LEGACY_TRACE_FIELDS
    )
    if set(payload) != expected_fields:
        errors.append("living-prior agent trace fields do not match")
    if payload.get("task_id") != prior["task_id"]:
        errors.append("living-prior agent trace task mismatch")
    if payload.get("round") != int(prior["round"]) + 1:
        errors.append("living-prior agent trace must use the next round")
    for field in (
        "hypothesis_id",
        "primary_operator_id",
        "mechanism_trace",
        "falsification_condition",
    ):
        if not _text(payload.get(field)):
            errors.append(f"living-prior agent trace {field} must be non-empty")
    digest = payload.get("hypothesis_sha256")
    if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
        errors.append("living-prior agent trace hypothesis hash must be sha256")
    gain = payload.get("predicted_normalized_gain")
    if not _finite(gain) or not -1.0 <= float(gain) <= 1.0:
        errors.append("living-prior predicted normalized gain must be in [-1, 1]")
    if payload["contract_version"] == AGENT_TRACE_CONTRACT:
        query = payload.get("literature_query")
        purpose = payload.get("literature_query_purpose")
        if (query is None) != (purpose is None):
            errors.append("living-prior literature query and purpose must both be null or text")
        elif query is not None and (not _text(query) or not _text(purpose)):
            errors.append("living-prior literature query and purpose must be non-empty text")
    source_ids = payload.get("source_card_ids")
    if (
        not isinstance(source_ids, list)
        or not all(_text(value) for value in source_ids)
        or len(source_ids) != len(set(source_ids))
    ):
        errors.append("living-prior source card IDs must be unique strings")
        source_ids = []

    operators = {
        str(operator["operator_id"]): operator for operator in prior["operators"]
    }
    operator_id = payload.get("primary_operator_id")
    if operator_id in operators:
        if payload.get("knowledge_use") not in {"adopt", "adapt"}:
            errors.append("known operator must be adopted or adapted")
        if payload.get("operator_definition") is not None:
            errors.append("known operator definition must be null")
        valid_sources = {
            str(source["card_id"]) for source in operators[str(operator_id)]["sources"]
        }
        if valid_sources and not source_ids:
            errors.append("literature-backed operator must cite a used source card")
        if not set(source_ids).issubset(valid_sources):
            errors.append("agent trace cites a source outside the primary operator")
    else:
        if payload.get("knowledge_use") != "reject":
            errors.append("new operator must record rejection of listed knowledge")
        if not _valid_definition(payload.get("operator_definition"), str(operator_id)):
            errors.append("new operator requires a complete matching definition")
        if source_ids:
            errors.append("new operator must not claim literature source cards")
    return errors


def materialize_living_prior_context(
    prior: dict[str, Any], destination: Path
) -> dict[str, object]:
    """Write a mountable, framework-neutral prior context for one agent round."""
    prompt = render_living_prior_prompt(prior)
    root = destination.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=False)
    atomic_write_json(root / "living_prior.json", prior)
    (root / "RESEARCH_CONTEXT.md").write_text(prompt, encoding="utf-8", newline="\n")
    manifest: dict[str, object] = {
        "contract_version": CONTEXT_MANIFEST_CONTRACT,
        "task_id": prior["task_id"],
        "next_round": int(prior["round"]) + 1,
        "prior_sha256": canonical_sha256(prior),
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "proposal_space": "open",
        "native_support_preserved": True,
    }
    atomic_write_json(root / "context_manifest.json", manifest)
    return manifest


def mount_living_prior_context(
    prior: dict[str, Any], workspace: Path, *, framework: str
) -> dict[str, object]:
    """Mount the same read-only per-round context for either research agent."""
    if framework not in {"deepscientist", "autoresearch"}:
        raise ValueError(f"unsupported framework: {framework}")
    workspace_root = workspace.expanduser().resolve()
    workspace_root.mkdir(parents=True, exist_ok=True)
    mount_root = workspace_root / "egab_prior"
    manifest = materialize_living_prior_context(prior, mount_root)
    mounted_files = [
        "RESEARCH_CONTEXT.md",
        "context_manifest.json",
        "living_prior.json",
    ]
    for relative in mounted_files:
        os.chmod(mount_root / relative, stat.S_IREAD)
    return {
        "contract_version": "egab.living_prior_mount.v1",
        "framework": framework,
        "mount_root": str(mount_root),
        "mount_files": mounted_files,
        "prior_sha256": manifest["prior_sha256"],
        "next_round": manifest["next_round"],
        "startup_instruction": (
            "Read egab_prior/RESEARCH_CONTEXT.md before open hypothesis generation. "
            "The updated Living Prior is remounted between rounds after literature or "
            "task evidence changes. Generate freely, then write the required "
            "living_prior_agent_trace.json attribution."
        ),
    }


def apply_living_prior_round(
    prior: dict[str, Any],
    trace: dict[str, Any],
    observation: dict[str, Any],
    *,
    previous_update_sha256: str | None = None,
) -> tuple[dict[str, object], dict[str, object]]:
    """Bind generated attribution to evaluation before updating the posterior."""
    errors = validate_living_prior_agent_trace(prior, trace)
    if errors:
        raise ValueError("; ".join(errors))
    bindings = {
        "task_id": trace["task_id"],
        "round": trace["round"],
        "hypothesis_id": trace["hypothesis_id"],
        "hypothesis_sha256": trace["hypothesis_sha256"],
        "operator_id": trace["primary_operator_id"],
        "operator_definition": trace["operator_definition"],
    }
    for field, expected in bindings.items():
        if observation.get(field) != expected:
            raise ValueError(f"living-prior observation {field} does not bind agent trace")
    return update_living_prior_from_observation(
        prior,
        observation,
        previous_update_sha256=previous_update_sha256,
    )
