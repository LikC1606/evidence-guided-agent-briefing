#!/usr/bin/env python3
"""Analyze the repaired public-only V14 DeepScientist CRN block."""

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

from scripts.analyze_pmlb_ordered_shape_v14_pilot import _ordered_shape_hypothesis
from scripts.run_pmlb_ordered_shape_v14_confirmatory import ARMS, STRATA
from scripts.run_pmlb_ordered_shape_v14_deepscientist_confirmatory_v2 import (
    AUDITOR_PATH,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    _cell,
    _cell_root,
)
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json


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


def same_state_conditional_effects(
    pairs: list[dict[str, object]], contract: dict[str, Any], *, metric: str
) -> tuple[list[dict[str, object]], float]:
    probabilities = contract["estimator"]["stratum_probabilities"]
    same_strata = ("shared_true", "shared_false")
    normalizer = sum(float(probabilities[name]) for name in same_strata)
    task_effects: list[dict[str, object]] = []
    for task_id in contract["task_ids"]:
        task_pairs = [pair for pair in pairs if pair["task_id"] == task_id]
        means: dict[str, float] = {}
        for stratum in same_strata:
            values = [
                float(pair[metric])
                for pair in task_pairs
                if pair["stratum"] == stratum
            ]
            if not values:
                raise ValueError(f"missing same-state stratum {stratum}: {task_id}")
            means[stratum] = sum(values) / len(values)
        estimate = sum(
            float(probabilities[name]) * means[name] for name in same_strata
        ) / normalizer
        task_effects.append(
            {
                "task_id": task_id,
                "stratum_mean_deltas": means,
                "conditional_weighted_delta": estimate,
            }
        )
    overall = sum(
        float(row["conditional_weighted_delta"]) for row in task_effects
    ) / len(task_effects)
    return task_effects, overall


def analyze(*, experiment_root: Path, output: Path) -> dict[str, object]:
    root = experiment_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DeepScientist confirmatory contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist confirmatory analysis requires public-only cells")
    if contract.get("execution_phase") != "development":
        raise ValueError("analysis requires the public development route")
    if contract.get("pilot_outputs_reused_as_confirmatory") is not False:
        raise ValueError("pilot output reuse is forbidden")
    if contract.get("v1_outputs_reused_as_v2") is not False:
        raise ValueError("invalidated V1 output reuse is forbidden")
    if _sha256(AUDITOR_PATH) != contract["fixed_prior_agent_round_sha256"]:
        raise ValueError("fixed-prior agent auditor changed after protocol freeze")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist confirmatory analyzer changed after freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 24:
        raise ValueError("DeepScientist confirmatory analysis requires 24 cells")

    cells: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("DeepScientist confirmatory row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") != "complete"
            or status.get("completed_rounds") != [1]
            or status.get("counted") is not True
        ):
            raise ValueError(f"incomplete DeepScientist confirmatory cell: {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        evaluation = _load(round_root / "evaluation.json")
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
            raise ValueError(f"sampled state mismatch: {order}")
        if audit_factor["draw_sha256"] != row["draw_sha256"]:
            raise ValueError(f"frozen DeepScientist draw mismatch: {order}")
        if not math.isclose(
            float(audit_factor["common_random_number"]),
            float(row["common_random_number"]),
            rel_tol=0.0,
            abs_tol=1e-15,
        ):
            raise ValueError(f"frozen DeepScientist CRN mismatch: {order}")

        setup = report.get("deepscientist_setup")
        stages = report.get("stages")
        model_home = report.get("model_home")
        metrics = evaluation.get("metrics")
        if (
            report.get("framework") != "deepscientist"
            or not isinstance(setup, dict)
            or setup.get("status") != "ok"
            or setup.get("profile") != contract["deepscientist_profile"]
            or setup.get("workspace_mode") != contract["deepscientist_workspace_mode"]
            or not isinstance(stages, list)
            or len(stages) != 2
            or any(stage.get("return_code") != 0 for stage in stages)
            or any(stage.get("model") != contract["model"] for stage in stages)
            or any(
                stage.get("reasoning_effort") != contract["reasoning_effort"]
                for stage in stages
            )
            or not isinstance(model_home, dict)
            or model_home.get("status") != "ok"
            or model_home.get("model") != contract["model"]
            or model_home.get("reasoning_effort") != contract["reasoning_effort"]
        ):
            raise ValueError(f"real DeepScientist execution contract failed: {order}")
        if (
            evaluation.get("phase") != "development"
            or not isinstance(metrics, dict)
            or metrics.get("split") != "public"
        ):
            raise ValueError(f"non-public DeepScientist evaluation: {order}")
        if (
            report.get("proposal_space") != "open"
            or report.get("proposal_mechanism")
            != "single_open_generation_without_controller_candidates"
            or report.get("online_prior_update") is not False
            or trace.get("prior_decision") != "used"
            or trace.get("property_ids_used") != ["P001"]
        ):
            raise ValueError(f"DeepScientist mechanism contract failed: {order}")
        selection = report.get("public_selection")
        usage = report.get("usage")
        if not isinstance(selection, dict) or not isinstance(usage, dict):
            raise ValueError(f"DeepScientist report is incomplete: {order}")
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
                "ordered_shape_hypothesis": _ordered_shape_hypothesis(hypothesis),
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_promoted": bool(selection["candidate_promoted"]),
                "candidate_public_roc_auc": _finite(
                    selection["candidate_metric"], label="candidate AUC"
                ),
                "final_public_roc_auc": _finite(
                    selection["final_metric"], label="final AUC"
                ),
                "baseline_public_roc_auc": cell.baseline_metric,
                "deepscientist_profile": setup["profile"],
                "deepscientist_workspace_mode": setup["workspace_mode"],
                "deepscientist_stage_count": len(stages),
                "model": report["model"],
                "reasoning_effort": report["reasoning_effort"],
                "model_config_sha256": model_home["config_sha256"],
                "open_proposal_prompt_sha256": report["open-proposal_prompt_sha256"],
                "implementation_prompt_sha256": report[
                    "frozen-hypothesis-execution_prompt_sha256"
                ],
                "input_tokens": int(usage["input_tokens"]),
                "output_tokens": int(usage["output_tokens"]),
                "evaluation_split": metrics["split"],
                "hidden_metric_used": False,
                "fresh_execution": True,
            }
        )

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for cell in cells:
        grouped[str(cell["pair_id"])].append(cell)
    if len(grouped) != 12:
        raise ValueError("DeepScientist analysis requires twelve fresh arm pairs")
    pairs: list[dict[str, object]] = []
    for pair_id, pair_cells in grouped.items():
        by_arm = {str(cell["arm"]): cell for cell in pair_cells}
        if set(by_arm) != set(ARMS):
            raise ValueError(f"incomplete DeepScientist arm pair: {pair_id}")
        uniform = by_arm["UNIFORM_PRIOR"]
        literature = by_arm["LITERATURE_PRIOR"]
        if (
            uniform["startup_seed"] != literature["startup_seed"]
            or uniform["common_draw_sha256"] != literature["common_draw_sha256"]
            or uniform["stratum"] != literature["stratum"]
        ):
            raise ValueError(f"paired DeepScientist CRN mismatch: {pair_id}")
        pairs.append(
            {
                "pair_id": pair_id,
                "task_id": uniform["task_id"],
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_state": uniform["sampled_state"],
                "literature_state": literature["sampled_state"],
                "uniform_ordered_shape_hypothesis": uniform[
                    "ordered_shape_hypothesis"
                ],
                "literature_ordered_shape_hypothesis": literature[
                    "ordered_shape_hypothesis"
                ],
                "uniform_candidate_valid": uniform["candidate_valid"],
                "literature_candidate_valid": literature["candidate_valid"],
                "uniform_candidate_public_roc_auc": uniform[
                    "candidate_public_roc_auc"
                ],
                "literature_candidate_public_roc_auc": literature[
                    "candidate_public_roc_auc"
                ],
                "candidate_auc_delta": float(literature["candidate_public_roc_auc"])
                - float(uniform["candidate_public_roc_auc"]),
                "uniform_final_public_roc_auc": uniform["final_public_roc_auc"],
                "literature_final_public_roc_auc": literature[
                    "final_public_roc_auc"
                ],
                "final_auc_delta": float(literature["final_public_roc_auc"])
                - float(uniform["final_public_roc_auc"]),
            }
        )
    pairs.sort(key=lambda pair: (str(pair["task_id"]), int(pair["replicate_id"])))

    quotas = contract["estimator"]["stratum_quotas_per_task"]
    for task_id in contract["task_ids"]:
        counts = Counter(
            str(pair["stratum"]) for pair in pairs if pair["task_id"] == task_id
        )
        if counts != Counter({str(key): int(value) for key, value in quotas.items()}):
            raise ValueError(f"DeepScientist stratum quota mismatch: {task_id}")
    candidate_tasks, weighted_candidate = weighted_effects(
        pairs, contract, metric="candidate_auc_delta"
    )
    final_tasks, weighted_final = weighted_effects(
        pairs, contract, metric="final_auc_delta"
    )
    same_tasks, same_state_candidate = same_state_conditional_effects(
        pairs, contract, metric="candidate_auc_delta"
    )
    same_final_tasks, same_state_final = same_state_conditional_effects(
        pairs, contract, metric="final_auc_delta"
    )
    discordant = [
        float(pair["candidate_auc_delta"])
        for pair in pairs
        if pair["stratum"] == "literature_only_true"
    ]
    discordant_final = [
        float(pair["final_auc_delta"])
        for pair in pairs
        if pair["stratum"] == "literature_only_true"
    ]
    discordant_mean = sum(discordant) / len(discordant)
    discordant_final_mean = sum(discordant_final) / len(discordant_final)
    invalid_by_arm = {
        arm: sum(
            cell["candidate_valid"] is False for cell in cells if cell["arm"] == arm
        )
        for arm in ARMS
    }
    invalid_rate_by_arm = {
        arm: invalid_by_arm[arm]
        / sum(cell["arm"] == arm for cell in cells)
        for arm in ARMS
    }
    setup_integrity = (
        len(cells) == 24
        and all(cell["deepscientist_workspace_mode"] == "copilot" for cell in cells)
        and all(cell["deepscientist_stage_count"] == 2 for cell in cells)
        and all(cell["evaluation_split"] == "public" for cell in cells)
        and all(cell["hidden_metric_used"] is False for cell in cells)
        and all(cell["fresh_execution"] is True for cell in cells)
    )
    gate_passed = (
        weighted_candidate > 0.0
        and discordant_mean > 0.0
        and invalid_by_arm["LITERATURE_PRIOR"] <= invalid_by_arm["UNIFORM_PRIOR"]
        and setup_integrity
    )
    result: dict[str, object] = {
        "contract_version": "egab.pmlb_ordered_shape_v14_deepscientist_confirmatory_analysis.v2",
        "status": (
            "deepscientist_confirmatory_gate_passed"
            if gate_passed
            else "deepscientist_confirmatory_gate_failed"
        ),
        "tier": contract["tier"],
        "primary_endpoint": contract["primary_endpoint"],
        "deepscientist_confirmatory_gate_passed": gate_passed,
        "task_count": len(contract["task_ids"]),
        "paired_block_count": len(pairs),
        "cell_count": len(cells),
        "cells": cells,
        "pairs": pairs,
        "task_weighted_candidate_effects": candidate_tasks,
        "task_weighted_final_effects": final_tasks,
        "task_same_state_conditional_candidate_effects": same_tasks,
        "task_same_state_conditional_final_effects": same_final_tasks,
        "weighted_marginal_candidate_auc_delta": weighted_candidate,
        "weighted_marginal_final_auc_delta": weighted_final,
        "unweighted_mean_candidate_auc_delta": sum(
            float(pair["candidate_auc_delta"]) for pair in pairs
        )
        / len(pairs),
        "discordant_stratum_mean_candidate_auc_delta": discordant_mean,
        "discordant_stratum_mean_final_auc_delta": discordant_final_mean,
        "same_state_conditional_candidate_auc_delta": same_state_candidate,
        "same_state_conditional_final_auc_delta": same_state_final,
        "discordant_minus_same_state_candidate_contrast": discordant_mean
        - same_state_candidate,
        "literature_candidate_wins": sum(
            float(pair["candidate_auc_delta"]) > 0.0 for pair in pairs
        ),
        "ties": sum(float(pair["candidate_auc_delta"]) == 0.0 for pair in pairs),
        "invalid_cell_count_by_arm": invalid_by_arm,
        "invalid_cell_rate_by_arm": invalid_rate_by_arm,
        "ordered_shape_hits_by_arm_and_state": {
            arm: {
                state: sum(
                    cell["ordered_shape_hypothesis"] is True
                    for cell in cells
                    if cell["arm"] == arm and cell["sampled_state"] == state
                )
                for state in ("true", "false")
            }
            for arm in ARMS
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
        "hidden_metrics_used": False,
        "pilot_outputs_reused_as_confirmatory": False,
        "v1_outputs_reused_as_v2": False,
        "formal_significance_claim_made": False,
        "claim_boundary": (
            "This is a fresh full-CRN replication in real DeepScientist, but both tasks "
            "are variants of one Hill-Valley dataset. It establishes framework transfer "
            "and a within-domain marginal effect, not cross-domain generality or formal "
            "population-level significance."
        ),
        "next_action": (
            "run_independent_domain_replication"
            if gate_passed
            else "diagnose_deepscientist_stratum_specific_failure"
        ),
    }
    atomic_write_json(destination, result)
    return result


def _markdown(report: dict[str, Any]) -> str:
    final_by_task = {
        row["task_id"]: row for row in report["task_weighted_final_effects"]
    }
    lines = [
        "# EGAB V14 DeepScientist Full CRN Block V2",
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
            f"- Weighted candidate AUC delta: `{report['weighted_marginal_candidate_auc_delta']:+.6f}`.",
            f"- Weighted final AUC delta: `{report['weighted_marginal_final_auc_delta']:+.6f}`.",
            f"- Discordant candidate delta: `{report['discordant_stratum_mean_candidate_auc_delta']:+.6f}`.",
            f"- Same-state conditional candidate delta: `{report['same_state_conditional_candidate_auc_delta']:+.6f}`.",
            f"- Discordant minus same-state contrast: `{report['discordant_minus_same_state_candidate_contrast']:+.6f}`.",
            f"- Literature wins: `{report['literature_candidate_wins']}/{report['paired_block_count']}`; ties: `{report['ties']}`.",
            f"- Invalid cells: `{report['invalid_cell_count_by_arm']}`.",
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
