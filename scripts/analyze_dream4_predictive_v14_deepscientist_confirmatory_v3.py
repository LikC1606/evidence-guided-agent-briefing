#!/usr/bin/env python3
"""Analyze the skill-isolated V3 DeepScientist DREAM4 V14 replication."""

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

from scripts.analyze_dream4_predictive_v14_confirmatory import (
    _candidate_metric_for_analysis,
    _finite,
    weighted_effects,
)
from scripts.analyze_dream4_predictive_v14_deepscientist_supplementary import (
    classify_target_conditional_route as classify_method_route,
)
from scripts.analyze_dream4_predictive_v14_supplementary import (
    ROUTE_BY_STATE,
)
from scripts.run_dream4_predictive_v14_deepscientist_confirmatory_v3 import (
    ARMS,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    ROUTE_AUDITOR_PATH,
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


OUTPUT_NAME = "DEEPSCIENTIST_CONFIRMATORY_V3_ANALYSIS.json"
MARKDOWN_NAME = "DEEPSCIENTIST_CONFIRMATORY_V3_ANALYSIS.md"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cited_query_ids(trace: dict[str, Any]) -> set[str]:
    citations = trace.get("citations")
    if not isinstance(citations, list):
        return set()
    return {
        str(citation.get("query_id"))
        for citation in citations
        if isinstance(citation, dict) and citation.get("query_id")
    }


def analyze(*, experiment_root: Path) -> dict[str, object]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DeepScientist DREAM4 contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("analysis requires public-only execution")
    if contract.get("execution_phase") != "development":
        raise ValueError("analysis requires the public execution route")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("analyzer changed after protocol freeze")
    if _sha256(ROUTE_AUDITOR_PATH) != contract["route_auditor_script_sha256"]:
        raise ValueError("route auditor changed after protocol freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 24:
        raise ValueError("DeepScientist DREAM4 analysis requires 24 cells")

    cells: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("DeepScientist DREAM4 row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") != "complete"
            or status.get("completed_rounds") != [1]
            or status.get("counted") is not True
        ):
            raise ValueError(f"incomplete DeepScientist cell: order {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        round_manifest = _load(round_root / "round_manifest.json")
        evaluation = _load(round_root / "evaluation.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        implementation = _load(round_root / "implementation_trace.json")
        card = _load(cell_root / "controller_private" / "predictive_state_card.json")
        audit = _load(
            cell_root / "controller_private" / "startup_predictive_state_audit.json"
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
        cited_query_ids = _cited_query_ids(trace)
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
        setup = report.get("deepscientist_setup")
        stages = report.get("stages")
        if not all(
            isinstance(value, expected)
            for value, expected in (
                (selection, dict),
                (model_home, dict),
                (setup, dict),
                (stages, list),
            )
        ):
            raise ValueError(f"incomplete DeepScientist report: order {order}")
        if (
            setup.get("status") != "ok"
            or setup.get("profile") != contract["deepscientist_profile"]
            or setup.get("workspace_mode")
            != contract["deepscientist_workspace_mode"]
            or len(stages) != 2
            or any(
                not isinstance(stage, dict)
                or stage.get("return_code") != 0
                or stage.get("timed_out") is not False
                for stage in stages
            )
        ):
            raise ValueError(f"DeepScientist setup/stage mismatch: order {order}")
        if (
            report.get("proposal_space") != "open"
            or report.get("proposal_mechanism")
            != "single_open_generation_without_controller_candidates"
            or report.get("online_prior_update") is not False
            or trace.get("prior_decision") != "used"
            or trace.get("property_ids_used") != ["P001"]
            or report.get("frozen_implementation_skill_sha256")
            != contract["frozen_implementation_skill_sha256"]
        ):
            raise ValueError(f"open proposal/prior-use contract failed: order {order}")
        if (
            report.get("model") != contract["model"]
            or report.get("reasoning_effort") != contract["reasoning_effort"]
            or model_home.get("status") != "ok"
            or model_home.get("errors")
        ):
            raise ValueError(f"model contract mismatch: order {order}")
        evaluation_metrics = evaluation.get("metrics")
        if (
            evaluation.get("phase") != "development"
            or not isinstance(evaluation_metrics, dict)
            or evaluation_metrics.get("split") != "public"
            or evaluation_metrics.get("evaluator_sha256")
            != contract["evaluator_sha256"][cell.task_id]
        ):
            raise ValueError(f"non-public or wrong evaluator output: order {order}")
        environment_hash = round_manifest.get("environment_contract_sha256")
        if not isinstance(environment_hash, str) or len(environment_hash) != 64:
            raise ValueError(f"environment contract missing: order {order}")

        if hypothesis.get("hypothesis_id") != implementation.get("hypothesis_id"):
            raise ValueError(f"hypothesis/implementation mismatch: order {order}")
        route = classify_method_route(
            round_root / "candidate_edit_surface" / "method.py"
        )
        expected_route = ROUTE_BY_STATE[sampled_state]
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
                "implementation_summary": implementation.get("implementation_summary"),
                "expected_route": expected_route,
                "semantic_route": route["route"],
                "route_matched": route["route"] == expected_route,
                "candidate_method_sha256": route["method_sha256"],
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_public_auprc": candidate_metric,
                "candidate_metric_imputed_from_incumbent": candidate_metric_imputed,
                "candidate_promoted": bool(selection["candidate_promoted"]),
                "final_public_auprc": _finite(
                    selection["final_metric"], label="final AUPRC"
                ),
                "baseline_remote_public_auprc": cell.baseline_metric,
                "deepscientist_profile": setup["profile"],
                "deepscientist_workspace_mode": setup["workspace_mode"],
                "deepscientist_stage_count": len(stages),
                "model": report["model"],
                "reasoning_effort": report["reasoning_effort"],
                "model_config_sha256": model_home["config_sha256"],
                "environment_contract_sha256": environment_hash,
                "startup_evidence_packet_sha256": expected_packet_hash,
                "startup_evidence_query_ids": sorted(expected_query_ids),
                "input_tokens": int(report["usage"]["input_tokens"]),
                "output_tokens": int(report["usage"]["output_tokens"]),
                "evaluation_split": evaluation_metrics["split"],
                "hidden_metric_used": False,
                "fresh_execution": True,
            }
        )

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for cell in cells:
        grouped[str(cell["pair_id"])].append(cell)
    if len(grouped) != 12:
        raise ValueError("analysis requires twelve paired blocks")
    pairs: list[dict[str, object]] = []
    for pair_id, pair_cells in grouped.items():
        by_arm = {str(cell["arm"]): cell for cell in pair_cells}
        if set(by_arm) != set(ARMS):
            raise ValueError(f"incomplete arm pair: {pair_id}")
        uniform = by_arm["UNIFORM_PRIOR"]
        literature = by_arm["LITERATURE_PRIOR"]
        if (
            uniform["startup_seed"] != literature["startup_seed"]
            or uniform["common_draw_sha256"] != literature["common_draw_sha256"]
            or uniform["stratum"] != literature["stratum"]
        ):
            raise ValueError(f"paired CRN mismatch: {pair_id}")
        pairs.append(
            {
                "pair_id": pair_id,
                "task_id": uniform["task_id"],
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_state": uniform["sampled_state"],
                "literature_state": literature["sampled_state"],
                "uniform_semantic_route": uniform["semantic_route"],
                "literature_semantic_route": literature["semantic_route"],
                "uniform_candidate_valid": uniform["candidate_valid"],
                "literature_candidate_valid": literature["candidate_valid"],
                "uniform_candidate_public_auprc": uniform["candidate_public_auprc"],
                "literature_candidate_public_auprc": literature[
                    "candidate_public_auprc"
                ],
                "candidate_auprc_delta": float(
                    literature["candidate_public_auprc"]
                )
                - float(uniform["candidate_public_auprc"]),
                "uniform_final_public_auprc": uniform["final_public_auprc"],
                "literature_final_public_auprc": literature["final_public_auprc"],
                "final_auprc_delta": float(literature["final_public_auprc"])
                - float(uniform["final_public_auprc"]),
            }
        )
    pairs.sort(key=lambda pair: (str(pair["task_id"]), int(pair["replicate_id"])))

    quotas = contract["estimator"]["stratum_quotas_per_task"]
    for task_id in contract["task_ids"]:
        counts = Counter(
            str(pair["stratum"]) for pair in pairs if pair["task_id"] == task_id
        )
        if counts != Counter({str(key): int(value) for key, value in quotas.items()}):
            raise ValueError(f"stratum quota mismatch: {task_id}")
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
    invalid_by_arm = {
        arm: sum(
            cell["candidate_valid"] is False for cell in cells if cell["arm"] == arm
        )
        for arm in ARMS
    }
    environment_hashes = sorted(
        {str(cell["environment_contract_sha256"]) for cell in cells}
    )
    route_matched = sum(bool(cell["route_matched"]) for cell in cells)
    setup_integrity = (
        len(cells) == 24
        and all(cell["deepscientist_workspace_mode"] == "copilot" for cell in cells)
        and all(cell["deepscientist_stage_count"] == 2 for cell in cells)
        and all(cell["evaluation_split"] == "public" for cell in cells)
        and all(cell["hidden_metric_used"] is False for cell in cells)
        and all(cell["fresh_execution"] is True for cell in cells)
        and len(environment_hashes) == 1
        and route_matched == len(cells)
    )
    discordant_mean = stratum_candidate_means["literature_only_true"]
    gate_passed = (
        weighted_candidate > 0.0
        and discordant_mean > 0.0
        and invalid_by_arm["LITERATURE_PRIOR"]
        <= invalid_by_arm["UNIFORM_PRIOR"]
        and setup_integrity
    )
    result: dict[str, object] = {
        "contract_version": (
            "egab.dream4_predictive_v14_deepscientist_confirmatory_analysis.v3"
        ),
        "status": (
            "deepscientist_confirmatory_gate_passed"
            if gate_passed
            else "deepscientist_confirmatory_gate_failed"
        ),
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
        "stratum_mean_candidate_auprc_delta": stratum_candidate_means,
        "discordant_stratum_mean_candidate_auprc_delta": discordant_mean,
        "literature_candidate_wins": sum(
            float(pair["candidate_auprc_delta"]) > 0.0 for pair in pairs
        ),
        "ties": sum(
            float(pair["candidate_auprc_delta"]) == 0.0 for pair in pairs
        ),
        "invalid_cell_count_by_arm": invalid_by_arm,
        "semantic_route_adherence": {
            "matched_cells": route_matched,
            "cell_count": len(cells),
            "by_arm_and_state": {
                arm: {
                    state: {
                        "matched": sum(
                            cell["route_matched"] is True
                            for cell in cells
                            if cell["arm"] == arm and cell["sampled_state"] == state
                        ),
                        "total": sum(
                            cell["arm"] == arm and cell["sampled_state"] == state
                            for cell in cells
                        ),
                    }
                    for state in ("true", "false")
                }
                for arm in ARMS
            },
        },
        "real_deepscientist_cells": sum(
            cell["deepscientist_workspace_mode"] == "copilot" for cell in cells
        ),
        "deepscientist_setup_integrity_passed": setup_integrity,
        "model": contract["model"],
        "reasoning_effort": contract["reasoning_effort"],
        "model_config_sha256_values": sorted(
            {str(cell["model_config_sha256"]) for cell in cells}
        ),
        "environment_contract_sha256_values": environment_hashes,
        "hidden_metrics_used": False,
        "formal_significance_claim_made": False,
        "autoresearch_outcomes_seen_before_freeze": contract[
            "autoresearch_outcomes_seen_before_freeze"
        ],
        "crn_selection_depends_on_autoresearch_outcomes": contract[
            "crn_selection_depends_on_autoresearch_outcomes"
        ],
        "claim_boundary": (
            "This is a fresh public-only skill-isolation repair replication on two "
            "DREAM4 networks. The custom implementation skill and expanded route "
            "auditor were frozen before V3 outcomes. Earlier outcomes were known, "
            "while CRN selection remained deterministic and outcome-independent."
        ),
        "next_action": (
            "build_cross_framework_cross_domain_summary"
            if gate_passed
            else "diagnose_deepscientist_dream4_failure"
        ),
    }
    return result


def _markdown(report: dict[str, Any]) -> str:
    final_by_task = {
        row["task_id"]: row for row in report["task_weighted_final_effects"]
    }
    lines = [
        "# EGAB V14 DREAM4 DeepScientist V3 Replication",
        "",
        f"Status: **{report['status']}**",
        "",
        "| Task | Weighted candidate delta | Weighted final delta |",
        "|---|---:|---:|",
    ]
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
            f"- Weighted candidate AUPRC delta: `{report['weighted_marginal_candidate_auprc_delta']:+.6f}`.",
            f"- Weighted final AUPRC delta: `{report['weighted_marginal_final_auprc_delta']:+.6f}`.",
            f"- Discordant candidate delta: `{report['discordant_stratum_mean_candidate_auprc_delta']:+.6f}`.",
            f"- Literature wins: `{report['literature_candidate_wins']}/{report['paired_block_count']}`; ties: `{report['ties']}`.",
            f"- Route adherence: `{report['semantic_route_adherence']['matched_cells']}/{report['cell_count']}`.",
            f"- Real DeepScientist cells: `{report['real_deepscientist_cells']}/{report['cell_count']}`; hidden metrics used: `false`.",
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
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    output = root / OUTPUT_NAME
    markdown = root / MARKDOWN_NAME
    if output.exists() or markdown.exists():
        raise FileExistsError(output if output.exists() else markdown)
    result = analyze(experiment_root=root)
    atomic_write_json(output, result)
    markdown.write_text(_markdown(result), encoding="utf-8", newline="\n")
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
