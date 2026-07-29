#!/usr/bin/env python3
"""Replay the complete task-belief fixture without model or network calls."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from scripts.analyze_task_belief_experiment import (
    analyze_task_belief_rows,
    join_task_belief_artifacts,
)
from scripts.audit_task_belief_claims import audit_task_belief_claims
from scripts.build_task_belief_packet import build_belief_packet
from scripts.compile_task_beliefs import compile_task_beliefs, initial_belief_state
from scripts.freeze_task_prior import freeze_task_prior, verify_task_prior
from scripts.generate_task_belief_arms import generate_task_belief_arms
from scripts.task_belief_contracts import OBSERVATION_CONTRACT, canonical_sha256
from scripts.task_prior_contracts import atomic_write_json
from scripts.update_task_beliefs import normalized_outcome_score, update_belief_state


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _query_plan() -> dict[str, Any]:
    buckets = ("benchmark", "baseline", "method", "implementation", "failure", "recent")
    return {
        "contract_version": "egab.task_prior_queries.v1",
        "queries": [
            {
                "query_id": f"Q{index:03d}",
                "bucket": bucket,
                "query": f"task belief fixture {bucket}",
                "success_signal": f"Find frozen {bucket} evidence.",
            }
            for index, bucket in enumerate(buckets, start=1)
        ],
    }


def _materialize_package(
    root: Path,
    *,
    task_contract: dict[str, Any],
    evidence: dict[str, Any],
    claims: dict[str, Any],
    state: dict[str, Any],
    audit: dict[str, Any],
    source_text: str,
    shuffled_provenance: dict[str, Any] | None = None,
) -> None:
    source = root / "sources" / "S001"
    source.mkdir(parents=True)
    (source / "parsed.md").write_bytes(source_text.encode("utf-8"))
    source_record = dict(evidence["sources"][0])
    atomic_write_json(source / "source.json", source_record)
    atomic_write_json(root / "task_contract.json", task_contract)
    atomic_write_json(root / "search" / "queries.json", _query_plan())
    atomic_write_json(root / "search" / "candidates.json", [])
    (root / "search" / "retrieval_log.jsonl").write_bytes(b"")
    atomic_write_json(root / "evidence.json", evidence)
    atomic_write_json(root / "claims.json", claims)
    atomic_write_json(root / "claim_audit.json", audit)
    atomic_write_json(root / "belief_states" / "round_000.json", state)
    if shuffled_provenance is not None:
        atomic_write_json(root / "shuffle_provenance.json", shuffled_provenance)
    freeze_task_prior(root)
    if verify_task_prior(root)["status"] != "ok":
        raise ValueError("fixture package failed frozen verification")


def _hypothesis(
    task_id: str, row: dict[str, Any], claim: dict[str, Any]
) -> dict[str, Any]:
    round_index = int(row["round"])
    return {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": task_id,
        "round": round_index,
        "hypothesis_id": str(row["selected_hypothesis_id"]),
        "origin": "claim_linked",
        "statement": "Apply one residual-normalization mechanism.",
        "family": str(row["family"]),
        "primary_claim_id": str(row["primary_claim_id"]),
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only residual normalization changes.",
        "intervention_dimension": claim["intervention_dimension"],
        "forbidden_edit_markers": claim["forbidden_edit_markers"],
    }


def replay_task_belief_fixture(fixture_root: Path, output_root: Path) -> dict[str, Any]:
    fixture = fixture_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"replay output already exists: {output}")
    output.mkdir(parents=True)
    task_contract = _load_json(fixture / "task_contract.json")
    evidence = _load_json(fixture / "evidence.json")
    candidate = _load_json(fixture / "claim_candidate.json")
    round_fixture = _load_json(fixture / "rounds.json")
    shuffled_provenance = _load_json(fixture / "shuffled_provenance.json")
    source_text = (fixture / "sources" / "S001" / "parsed.md").read_text(
        encoding="utf-8"
    )
    source_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    evidence["sources"][0]["sha256"] = source_hash
    quote = str(evidence["evidence"][0]["quote"])
    start = source_text.index(quote)
    evidence["evidence"][0]["locator"] = {
        "artifact": "parsed.md",
        "character_start": start,
        "character_end": start + len(quote),
    }

    claims = compile_task_beliefs(task_contract, evidence, candidate)
    state = initial_belief_state(claims)
    audit_root = output / "audit_source"
    source = audit_root / "sources" / "S001"
    source.mkdir(parents=True)
    (source / "parsed.md").write_text(source_text, encoding="utf-8")
    claim_audit = audit_task_belief_claims(claims, evidence, audit_root)
    if claim_audit["status"] != "ok":
        raise ValueError("fixture claims failed grounding audit")

    correct = output / "packages" / "correct"
    shuffled = output / "packages" / "shuffled"
    _materialize_package(
        correct,
        task_contract=task_contract,
        evidence=evidence,
        claims=claims,
        state=state,
        audit=claim_audit,
        source_text=source_text,
    )
    source_task_id = str(shuffled_provenance["source_task_id"])
    shuffled_contract = copy.deepcopy(task_contract)
    shuffled_contract["task_id"] = source_task_id
    shuffled_claims = copy.deepcopy(claims)
    shuffled_claims["task_id"] = source_task_id
    for index, claim in enumerate(shuffled_claims["claims"], start=1):
        claim["statement"] = f"Source-task routing mechanism {index} is applicable."
        claim["predicted_observation"] = "Source-task routing accuracy increases."
    shuffled_state = initial_belief_state(shuffled_claims)
    shuffled_audit = audit_task_belief_claims(
        shuffled_claims, evidence, audit_root
    )
    _materialize_package(
        shuffled,
        task_contract=shuffled_contract,
        evidence=evidence,
        claims=shuffled_claims,
        state=shuffled_state,
        audit=shuffled_audit,
        source_text=source_text,
        shuffled_provenance=shuffled_provenance,
    )
    arms = generate_task_belief_arms(correct, shuffled, output / "arms")

    rows = round_fixture.get("rounds")
    if not isinstance(rows, list) or len(rows) != 2:
        raise ValueError("fixture must contain exactly two dynamic rounds")
    current_state = state
    artifact_records: list[dict[str, Any]] = []
    update_statuses: list[str] = []
    outcome_scores: list[float] = []
    quality_guard_bound_rounds = 0
    claims_by_id = {
        str(row["claim_id"]): row
        for row in claims["claims"]
        if isinstance(row, dict)
    }
    for round_row in rows:
        if not isinstance(round_row, dict):
            raise ValueError("fixture round must be an object")
        native = round_row.get("native_hypotheses")
        if not isinstance(native, list) or len(native) != 2:
            raise ValueError("each fixture round requires two native hypotheses")
        round_index = int(round_row["round"])
        if current_state["round"] != round_index - 1:
            raise ValueError("fixture state chain is stale")
        packet = build_belief_packet(current_state, claims)
        claim = claims_by_id[str(round_row["primary_claim_id"])]
        hypothesis = _hypothesis(str(task_contract["task_id"]), round_row, claim)
        quality_guard_bound_rounds += 1
        attribution = {
            "contract_version": "egab.attribution_audit.v1",
            "status": "ok",
            "task_id": task_contract["task_id"],
            "round": round_index,
            "hypothesis_id": hypothesis["hypothesis_id"],
            "primary_claim_id": hypothesis["primary_claim_id"],
            "hypothesis_sha256": canonical_sha256(hypothesis),
            "attributable": bool(round_row["attributable"]),
            "reason_code": "isolated_primary_claim",
            "primary_claim_isolated": True,
            "registration_matches_diff": True,
            "metric_definition_changed": False,
            "metric_revealed": False,
            "input_hashes": {},
            "model": "fixture-control",
            "reasoning_effort": "deterministic",
            "model_invocations": 0,
            "automatic_retry": False,
        }
        metric_before = float(round_row["metric_before"])
        metric_after = float(round_row["metric_after"])
        score = normalized_outcome_score(
            metric_before,
            metric_after,
            direction="decrease",
            noise_threshold=0.01,
            normalization_scale=0.1,
        )
        evaluator_hash = "e" * 64
        evaluation = {
            "status": "ok",
            "metric_key": "validation_error",
            "metric_value": metric_after,
            "evaluator_sha256": evaluator_hash,
        }
        observation = {
            "contract_version": OBSERVATION_CONTRACT,
            "task_id": task_contract["task_id"],
            "round": round_index,
            "hypothesis_id": hypothesis["hypothesis_id"],
            "primary_claim_id": hypothesis["primary_claim_id"],
            "metric_key": "validation_error",
            "metric_before": metric_before,
            "metric_after": metric_after,
            "metric_direction": "decrease",
            "noise_threshold": 0.01,
            "normalization_scale": 0.1,
            "outcome_score": score,
            "execution_status": "ok",
            "attributable": attribution["attributable"],
            "metric_revealed_during_audit": False,
            "hypothesis_sha256": canonical_sha256(hypothesis),
            "attribution_audit_sha256": canonical_sha256(attribution),
            "evaluator_sha256": evaluator_hash,
        }
        next_state, update = update_belief_state(
            current_state,
            hypothesis,
            observation,
        )
        artifact_records.append(
            {
                "cell": {
                    "task_id": task_contract["task_id"],
                    "framework": "fixture-agent",
                    "seed": 0,
                    "arm": "DYNAMIC_EGAB",
                    "source_task_id": task_contract["task_id"],
                    "evaluator_sha256": evaluator_hash,
                    "target_metric": 0.5,
                },
                "pre_state": current_state,
                "next_state": next_state,
                "hypothesis": hypothesis,
                "audit": attribution,
                "evaluation": evaluation,
                "observation": observation,
                "update": update,
                "packet": packet,
                "claim_audit": claim_audit,
                "agent": {"wall_time_seconds": 0.0, "model_tokens": 0},
            }
        )
        update_statuses.append(str(update["status"]))
        outcome_scores.append(score)
        current_state = next_state

    trusted_rows = join_task_belief_artifacts(artifact_records)
    analysis = analyze_task_belief_rows(trusted_rows)
    atomic_write_json(output / "claims.json", claims)
    atomic_write_json(output / "final_state.json", current_state)
    atomic_write_json(output / "analysis.json", analysis)
    summary = {
        "contract_version": "egab.task_belief_replay.v1",
        "claims": len(claims["claims"]),
        "arms": len(arms),
        "dynamic_rounds": len(rows),
        "analysis_contract": analysis["contract_version"],
        "model_invocations": 0,
        "claim_audit_status": claim_audit["status"],
        "belief_update_statuses": update_statuses,
        "quality_guard_bound_rounds": quality_guard_bound_rounds,
        "outcome_scores": outcome_scores,
    }
    atomic_write_json(output / "replay_summary.json", summary)
    return summary
