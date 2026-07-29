#!/usr/bin/env python3
"""Analyze the public-only DREAM4 V14 confirmatory block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_dream4_predictive_v14_confirmatory import (
    ARMS,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    STRATA,
    _cell,
    _cell_root,
)
from scripts.run_fixed_prior_agent_round import _condition_evidence_packet
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} is not numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} is not finite")
    return number


def _nonlinear_hypothesis(hypothesis: dict[str, Any]) -> bool:
    text = json.dumps(hypothesis, ensure_ascii=True, sort_keys=True).lower()
    return any(
        token in text
        for token in (
            "nonlinear",
            "extra trees",
            "extratrees",
            "random forest",
            "tree ensemble",
            "polynomial",
            "kernel",
            "gradient boosting",
        )
    )


def _candidate_metric_for_analysis(selection: dict[str, Any]) -> tuple[float, bool]:
    if bool(selection.get("candidate_valid")):
        return _finite(selection.get("candidate_metric"), label="candidate AUPRC"), False
    return _finite(selection.get("incumbent_metric"), label="incumbent AUPRC"), True


def weighted_effects(
    pairs: list[dict[str, object]], contract: dict[str, Any], *, metric: str
) -> tuple[list[dict[str, object]], float]:
    probabilities = contract["estimator"]["stratum_probabilities"]
    task_effects: list[dict[str, object]] = []
    for task_id in contract["task_ids"]:
        task_pairs = [pair for pair in pairs if pair["task_id"] == task_id]
        stratum_means: dict[str, float] = {}
        for stratum in STRATA:
            values = [
                float(pair[metric])
                for pair in task_pairs
                if pair["stratum"] == stratum
            ]
            if not values:
                raise ValueError(f"missing stratum {stratum} for {task_id}")
            stratum_means[stratum] = sum(values) / len(values)
        estimate = sum(
            float(probabilities[stratum]) * stratum_means[stratum]
            for stratum in STRATA
        )
        task_effects.append(
            {
                "task_id": task_id,
                "stratum_mean_deltas": stratum_means,
                "weighted_delta": estimate,
            }
        )
    overall = sum(float(row["weighted_delta"]) for row in task_effects) / len(
        task_effects
    )
    return task_effects, overall


def analyze(*, experiment_root: Path, output: Path) -> dict[str, object]:
    root = experiment_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DREAM4 confirmatory contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DREAM4 analysis requires public-only execution")
    if contract.get("execution_phase") != "development":
        raise ValueError("DREAM4 analysis requires the public execution route")
    if contract.get("development_pilot_reused_as_confirmatory") is not False:
        raise ValueError("development task leaked into DREAM4 confirmatory evidence")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("DREAM4 confirmatory analyzer changed after protocol freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 24:
        raise ValueError("DREAM4 confirmatory analysis requires 24 cells")

    cells: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("DREAM4 confirmatory row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") != "complete"
            or status.get("completed_rounds") != [1]
            or status.get("counted") is not True
        ):
            raise ValueError(f"DREAM4 confirmatory cell is incomplete: order {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        round_manifest = _load(round_root / "round_manifest.json")
        evaluation = _load(round_root / "evaluation.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        card = _load(cell_root / "controller_private" / "predictive_state_card.json")
        audit = _load(
            cell_root
            / "controller_private"
            / "startup_predictive_state_audit.json"
        )
        errors = [
            *validate_predictive_state_card(card),
            *validate_predictive_state_audit(audit, state_card=card),
        ]
        if errors:
            raise ValueError("; ".join(errors))
        factor = card["factors"][0]
        audit_factor = audit["factors"][0]
        sampled_state = str(factor["sampled_state"])
        if sampled_state != row["expected_sampled_state"]:
            raise ValueError(f"sampled state mismatch: order {order}")
        if audit_factor["draw_sha256"] != row["draw_sha256"]:
            raise ValueError(f"frozen draw hash mismatch: order {order}")
        if not math.isclose(
            float(audit_factor["common_random_number"]),
            float(row["common_random_number"]),
            rel_tol=0.0,
            abs_tol=1e-15,
        ):
            raise ValueError(f"frozen common random number mismatch: order {order}")
        packet = _load(root / "arms" / cell.task_id / cell.arm / "evidence_packet.json")
        expected_packet = _condition_evidence_packet(packet, card)
        expected_packet_hash = hashlib.sha256(
            canonical_json_bytes(expected_packet)
        ).hexdigest()
        expected_query_ids = {
            str(result["query_id"]) for result in expected_packet["results"]
        }
        citations = trace.get("citations")
        cited_query_ids = {
            str(citation.get("query_id"))
            for citation in citations
            if isinstance(citation, dict)
        } if isinstance(citations, list) else set()
        if (
            report.get("startup_evidence_result_count")
            != len(expected_packet["results"])
            or report.get("startup_evidence_packet_sha256") != expected_packet_hash
            or not cited_query_ids
            or not cited_query_ids.issubset(expected_query_ids)
        ):
            raise ValueError(f"state-conditioned evidence mismatch: order {order}")
        selection = report.get("public_selection")
        model_home = report.get("model_home")
        if not isinstance(selection, dict) or not isinstance(model_home, dict):
            raise ValueError(f"DREAM4 agent report is incomplete: order {order}")
        evaluation_metrics = evaluation.get("metrics")
        if (
            evaluation.get("phase") != "development"
            or not isinstance(evaluation_metrics, dict)
            or evaluation_metrics.get("split") != "public"
            or evaluation_metrics.get("evaluator_sha256")
            != contract["evaluator_sha256"][cell.task_id]
        ):
            raise ValueError(f"non-public or wrong evaluator output: order {order}")
        if (
            report.get("proposal_space") != "open"
            or report.get("proposal_mechanism")
            != "single_open_generation_without_controller_candidates"
            or report.get("online_prior_update") is not False
        ):
            raise ValueError(f"open proposal contract failed: order {order}")
        if trace.get("prior_decision") != "used" or trace.get(
            "property_ids_used"
        ) != ["P001"]:
            raise ValueError(f"DREAM4 state card was not used: order {order}")
        if (
            report.get("model") != contract["model"]
            or report.get("reasoning_effort") != contract["reasoning_effort"]
        ):
            raise ValueError(f"model contract mismatch: order {order}")
        environment_hash = round_manifest.get("environment_contract_sha256")
        if not isinstance(environment_hash, str) or len(environment_hash) != 64:
            raise ValueError(f"environment contract is missing: order {order}")
        candidate_metric, candidate_metric_imputed = _candidate_metric_for_analysis(
            selection
        )
        cells.append(
            {
                "order": order,
                "pair_id": row["pair_id"],
                "task_id": cell.task_id,
                "arm": cell.arm,
                "replicate_id": cell.seed,
                "stratum": row["stratum"],
                "startup_seed": report["startup_seed"],
                "common_random_number": audit_factor["common_random_number"],
                "common_draw_sha256": audit_factor["draw_sha256"],
                "sampled_state": sampled_state,
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_statement": hypothesis["statement"],
                "nonlinear_hypothesis": _nonlinear_hypothesis(hypothesis),
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_public_auprc": candidate_metric,
                "candidate_metric_imputed_from_incumbent": candidate_metric_imputed,
                "candidate_promoted": bool(selection["candidate_promoted"]),
                "final_public_auprc": _finite(
                    selection["final_metric"], label="final AUPRC"
                ),
                "baseline_remote_public_auprc": cell.baseline_metric,
                "model": report["model"],
                "reasoning_effort": report["reasoning_effort"],
                "model_config_sha256": model_home["config_sha256"],
                "environment_contract_sha256": environment_hash,
                "startup_evidence_packet_sha256": expected_packet_hash,
                "startup_evidence_query_ids": sorted(expected_query_ids),
                "open_proposal_prompt_sha256": report[
                    "open-proposal_prompt_sha256"
                ],
                "implementation_prompt_sha256": report[
                    "frozen-hypothesis-execution_prompt_sha256"
                ],
                "input_tokens": int(report["usage"]["input_tokens"]),
                "output_tokens": int(report["usage"]["output_tokens"]),
                "hidden_metric_used": False,
                "evaluation_split": evaluation_metrics["split"],
            }
        )

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for cell in cells:
        grouped[str(cell["pair_id"])].append(cell)
    if len(grouped) != 12:
        raise ValueError("DREAM4 analysis requires twelve arm pairs")
    pairs: list[dict[str, object]] = []
    for pair_id, pair_cells in grouped.items():
        by_arm = {str(cell["arm"]): cell for cell in pair_cells}
        if set(by_arm) != set(ARMS):
            raise ValueError(f"incomplete DREAM4 arm pair: {pair_id}")
        uniform = by_arm["UNIFORM_PRIOR"]
        literature = by_arm["LITERATURE_PRIOR"]
        if (
            uniform["startup_seed"] != literature["startup_seed"]
            or uniform["common_draw_sha256"] != literature["common_draw_sha256"]
            or uniform["stratum"] != literature["stratum"]
        ):
            raise ValueError(f"paired DREAM4 CRN mismatch: {pair_id}")
        pairs.append(
            {
                "pair_id": pair_id,
                "task_id": uniform["task_id"],
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_state": uniform["sampled_state"],
                "literature_state": literature["sampled_state"],
                "uniform_nonlinear_hypothesis": uniform["nonlinear_hypothesis"],
                "literature_nonlinear_hypothesis": literature[
                    "nonlinear_hypothesis"
                ],
                "uniform_candidate_valid": uniform["candidate_valid"],
                "literature_candidate_valid": literature["candidate_valid"],
                "uniform_candidate_public_auprc": uniform[
                    "candidate_public_auprc"
                ],
                "literature_candidate_public_auprc": literature[
                    "candidate_public_auprc"
                ],
                "candidate_auprc_delta": (
                    float(literature["candidate_public_auprc"])
                    - float(uniform["candidate_public_auprc"])
                ),
                "uniform_final_public_auprc": uniform["final_public_auprc"],
                "literature_final_public_auprc": literature[
                    "final_public_auprc"
                ],
                "final_auprc_delta": (
                    float(literature["final_public_auprc"])
                    - float(uniform["final_public_auprc"])
                ),
            }
        )
    pairs.sort(key=lambda pair: (str(pair["task_id"]), int(pair["replicate_id"])))

    quotas = contract["estimator"]["stratum_quotas_per_task"]
    for task_id in contract["task_ids"]:
        counts = Counter(
            str(pair["stratum"]) for pair in pairs if pair["task_id"] == task_id
        )
        if counts != Counter({str(key): int(value) for key, value in quotas.items()}):
            raise ValueError(f"DREAM4 stratum quota mismatch: {task_id}")
    candidate_tasks, weighted_candidate = weighted_effects(
        pairs, contract, metric="candidate_auprc_delta"
    )
    final_tasks, weighted_final = weighted_effects(
        pairs, contract, metric="final_auprc_delta"
    )
    stratum_candidate_means = {
        stratum: sum(
            float(pair["candidate_auprc_delta"])
            for pair in pairs
            if pair["stratum"] == stratum
        )
        / sum(pair["stratum"] == stratum for pair in pairs)
        for stratum in STRATA
    }
    discordant_mean = stratum_candidate_means["literature_only_true"]
    invalid_by_arm = {
        arm: sum(
            cell["candidate_valid"] is False
            for cell in cells
            if cell["arm"] == arm
        )
        for arm in ARMS
    }
    environment_hashes = sorted(
        {str(cell["environment_contract_sha256"]) for cell in cells}
    )
    integrity_passed = (
        all(cell["hidden_metric_used"] is False for cell in cells)
        and len(cells) == 24
        and len(environment_hashes) == 1
    )
    gate_passed = (
        weighted_candidate > 0.0
        and discordant_mean > 0.0
        and invalid_by_arm["LITERATURE_PRIOR"]
        <= invalid_by_arm["UNIFORM_PRIOR"]
        and integrity_passed
    )
    provider_hashes = sorted({str(cell["model_config_sha256"]) for cell in cells})
    result: dict[str, object] = {
        "contract_version": "egab.dream4_predictive_v14_confirmatory_analysis.v1",
        "status": "confirmatory_gate_passed" if gate_passed else "confirmatory_gate_failed",
        "tier": contract["tier"],
        "primary_endpoint": contract["primary_endpoint"],
        "confirmatory_gate_passed": gate_passed,
        "task_count": len(contract["task_ids"]),
        "paired_block_count": len(pairs),
        "cell_count": len(cells),
        "cells": cells,
        "pairs": pairs,
        "task_weighted_candidate_effects": candidate_tasks,
        "task_weighted_final_effects": final_tasks,
        "weighted_marginal_candidate_auprc_delta": weighted_candidate,
        "weighted_marginal_final_auprc_delta": weighted_final,
        "unweighted_mean_candidate_auprc_delta": sum(
            float(pair["candidate_auprc_delta"]) for pair in pairs
        )
        / len(pairs),
        "stratum_mean_candidate_auprc_delta": stratum_candidate_means,
        "discordant_stratum_mean_candidate_auprc_delta": discordant_mean,
        "literature_candidate_wins": sum(
            float(pair["candidate_auprc_delta"]) > 0.0 for pair in pairs
        ),
        "ties": sum(
            float(pair["candidate_auprc_delta"]) == 0.0 for pair in pairs
        ),
        "invalid_cell_count_by_arm": invalid_by_arm,
        "nonlinear_hits_by_arm_and_state": {
            arm: {
                state: sum(
                    cell["nonlinear_hypothesis"] is True
                    for cell in cells
                    if cell["arm"] == arm and cell["sampled_state"] == state
                )
                for state in ("true", "false")
            }
            for arm in ARMS
        },
        "model": contract["model"],
        "reasoning_effort": contract["reasoning_effort"],
        "model_config_sha256_values": provider_hashes,
        "environment_contract_sha256_values": environment_hashes,
        "environment_integrity_passed": integrity_passed,
        "baseline_remote_public_auprc": contract["baseline_remote_public_auprc"],
        "baseline_manifest_public_auprc": contract[
            "baseline_manifest_public_auprc"
        ],
        "hidden_metrics_used": False,
        "formal_significance_claim_made": False,
        "development_pilot_reused_as_confirmatory": False,
        "claim_boundary": (
            "This is a frozen public-only replication on two held-out DREAM4 networks. "
            "It tests transfer into an independent scientific domain relative to the "
            "Hill-Valley result, but the two networks are not two independent domains "
            "and no population-level significance claim is made."
        ),
        "next_action": (
            "freeze_independent_deepscientist_crn_and_replicate"
            if gate_passed
            else "stop_and_diagnose_dream4_stratum_specific_failure"
        ),
    }
    atomic_write_json(destination, result)
    return result


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB V14 DREAM4 Confirmatory Block",
        "",
        f"Status: **{report['status']}**",
        "",
        "| Task | Weighted candidate delta | Weighted final delta |",
        "|---|---:|---:|",
    ]
    final_by_task = {
        row["task_id"]: row for row in report["task_weighted_final_effects"]
    }
    for row in report["task_weighted_candidate_effects"]:
        lines.append(
            f"| {row['task_id']} | {row['weighted_delta']:+.6f} | "
            f"{final_by_task[row['task_id']]['weighted_delta']:+.6f} |"
        )
    lines.extend(
        [
            "",
            "## Aggregate",
            "",
            f"- Weighted marginal candidate AUPRC delta: `{report['weighted_marginal_candidate_auprc_delta']:+.6f}`.",
            f"- Weighted marginal final AUPRC delta: `{report['weighted_marginal_final_auprc_delta']:+.6f}`.",
            f"- Discordant-stratum candidate delta: `{report['discordant_stratum_mean_candidate_auprc_delta']:+.6f}`.",
            f"- Literature candidate wins: `{report['literature_candidate_wins']}/{report['paired_block_count']}`; ties: `{report['ties']}`.",
            f"- Invalid cells: `{report['invalid_cell_count_by_arm']}`; hidden metrics used: `false`.",
            "",
            report["claim_boundary"],
            "",
            f"Next action: `{report['next_action']}`.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    report = analyze(experiment_root=args.experiment_root, output=args.output)
    if args.markdown is not None:
        markdown = args.markdown.expanduser().resolve()
        if markdown.exists():
            raise FileExistsError(markdown)
        markdown.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
