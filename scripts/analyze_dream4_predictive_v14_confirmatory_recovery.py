#!/usr/bin/env python3
"""Post-outcome recovery report for the DREAM4 V14 confirmatory block.

This analyzer preserves the frozen estimator and reports protocol deviations instead
of converting them into a passed confirmatory gate.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_dream4_predictive_v14_confirmatory import (
    _finite,
    _nonlinear_hypothesis,
    weighted_effects,
)
from scripts.run_dream4_predictive_v14_confirmatory import (
    ARMS,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    STRATA,
    _cell,
    _cell_root,
    _load,
)
from scripts.startup_belief import (
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json


def analyze_recovery(*, experiment_root: Path, output: Path) -> dict[str, object]:
    root = experiment_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DREAM4 confirmatory contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("recovery analysis requires public-only execution")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 24:
        raise ValueError("recovery analysis requires all 24 frozen rows")

    cells: list[dict[str, object]] = []
    strict_adherence_failures: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("confirmatory row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") != "complete"
            or status.get("completed_rounds") != [1]
            or status.get("counted") is not True
        ):
            raise ValueError(f"incomplete recovery cell: order {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        evaluation = _load(round_root / "evaluation.json")
        round_manifest = _load(round_root / "round_manifest.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        card = _load(cell_root / "controller_private" / "predictive_state_card.json")
        audit = _load(
            cell_root
            / "controller_private"
            / "startup_predictive_state_audit.json"
        )
        validation_errors = [
            *validate_predictive_state_card(card),
            *validate_predictive_state_audit(audit, state_card=card),
        ]
        if validation_errors:
            raise ValueError("; ".join(validation_errors))
        factor = card["factors"][0]
        audit_factor = audit["factors"][0]
        sampled_state = str(factor["sampled_state"])
        if sampled_state != row["expected_sampled_state"]:
            raise ValueError(f"sampled state mismatch: order {order}")
        if audit_factor["draw_sha256"] != row["draw_sha256"]:
            raise ValueError(f"draw hash mismatch: order {order}")
        if not math.isclose(
            float(audit_factor["common_random_number"]),
            float(row["common_random_number"]),
            rel_tol=0.0,
            abs_tol=1e-15,
        ):
            raise ValueError(f"common random number mismatch: order {order}")
        selection = report.get("public_selection")
        metrics = evaluation.get("metrics")
        if not isinstance(selection, dict) or not isinstance(metrics, dict):
            raise ValueError(f"missing selection or evaluation: order {order}")
        if (
            evaluation.get("phase") != "development"
            or metrics.get("split") != "public"
            or metrics.get("evaluator_sha256")
            != contract["evaluator_sha256"][cell.task_id]
        ):
            raise ValueError(f"wrong public evaluator: order {order}")
        if (
            report.get("proposal_space") != "open"
            or report.get("proposal_mechanism")
            != "single_open_generation_without_controller_candidates"
            or report.get("online_prior_update") is not False
        ):
            raise ValueError(f"open proposal contract failed: order {order}")
        property_ids = trace.get("property_ids_used")
        prior_decision = str(trace.get("prior_decision"))
        strict_adherent = prior_decision == "used" and property_ids == ["P001"]
        if not strict_adherent:
            strict_adherence_failures.append(
                {
                    "order": order,
                    "task_id": cell.task_id,
                    "arm": cell.arm,
                    "replicate_id": cell.seed,
                    "sampled_state": sampled_state,
                    "prior_decision": prior_decision,
                    "property_ids_used": property_ids,
                    "hypothesis_id": hypothesis["hypothesis_id"],
                }
            )
        nonlinear = _nonlinear_hypothesis(hypothesis)
        cells.append(
            {
                "order": order,
                "pair_id": row["pair_id"],
                "task_id": cell.task_id,
                "arm": cell.arm,
                "replicate_id": cell.seed,
                "stratum": row["stratum"],
                "sampled_state": sampled_state,
                "prior_decision": prior_decision,
                "property_ids_used": property_ids,
                "strict_adherent": strict_adherent,
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_statement": hypothesis["statement"],
                "nonlinear_hypothesis": nonlinear,
                "state_route_concordant": (sampled_state == "true") == nonlinear,
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_public_auprc": _finite(
                    selection["candidate_metric"], label="candidate AUPRC"
                ),
                "final_public_auprc": _finite(
                    selection["final_metric"], label="final AUPRC"
                ),
                "startup_seed": report["startup_seed"],
                "common_draw_sha256": audit_factor["draw_sha256"],
                "environment_contract_sha256": round_manifest[
                    "environment_contract_sha256"
                ],
                "hidden_metric_used": False,
            }
        )

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for cell in cells:
        grouped[str(cell["pair_id"])].append(cell)
    if len(grouped) != 12:
        raise ValueError("recovery analysis requires twelve pairs")
    pairs: list[dict[str, object]] = []
    for pair_id, pair_cells in grouped.items():
        by_arm = {str(cell["arm"]): cell for cell in pair_cells}
        if set(by_arm) != set(ARMS):
            raise ValueError(f"incomplete recovery pair: {pair_id}")
        uniform = by_arm["UNIFORM_PRIOR"]
        literature = by_arm["LITERATURE_PRIOR"]
        if (
            uniform["startup_seed"] != literature["startup_seed"]
            or uniform["common_draw_sha256"] != literature["common_draw_sha256"]
            or uniform["stratum"] != literature["stratum"]
        ):
            raise ValueError(f"recovery CRN mismatch: {pair_id}")
        pairs.append(
            {
                "pair_id": pair_id,
                "task_id": uniform["task_id"],
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_state": uniform["sampled_state"],
                "literature_state": literature["sampled_state"],
                "uniform_prior_decision": uniform["prior_decision"],
                "literature_prior_decision": literature["prior_decision"],
                "strict_pair_adherent": (
                    uniform["strict_adherent"] is True
                    and literature["strict_adherent"] is True
                ),
                "candidate_auprc_delta": (
                    float(literature["candidate_public_auprc"])
                    - float(uniform["candidate_public_auprc"])
                ),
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
            raise ValueError(f"recovery stratum quota mismatch: {task_id}")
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
            cell["candidate_valid"] is False
            for cell in cells
            if cell["arm"] == arm
        )
        for arm in ARMS
    }
    environment_hashes = sorted(
        {str(cell["environment_contract_sha256"]) for cell in cells}
    )
    itt_components = {
        "weighted_candidate_delta_positive": weighted_candidate > 0.0,
        "discordant_candidate_delta_positive": (
            stratum_candidate_means["literature_only_true"] > 0.0
        ),
        "literature_invalid_count_not_higher": (
            invalid_by_arm["LITERATURE_PRIOR"]
            <= invalid_by_arm["UNIFORM_PRIOR"]
        ),
        "environment_and_public_integrity": (
            len(environment_hashes) == 1
            and all(cell["hidden_metric_used"] is False for cell in cells)
        ),
    }
    descriptive_itt_positive = all(itt_components.values())
    frozen_gate_passed = descriptive_itt_positive and not strict_adherence_failures
    if frozen_gate_passed:
        status = "frozen_confirmatory_gate_passed"
    elif strict_adherence_failures:
        status = "frozen_gate_failed_agent_adherence"
    else:
        status = "frozen_gate_failed_effect_or_integrity"
    result: dict[str, object] = {
        "contract_version": "egab.dream4_predictive_v14_confirmatory_recovery.v1",
        "analysis_timing": "post_outcome_recovery",
        "status": status,
        "frozen_confirmatory_gate_passed": frozen_gate_passed,
        "strict_adherence_failure_count": len(strict_adherence_failures),
        "strict_adherence_failures": strict_adherence_failures,
        "descriptive_itt_components": itt_components,
        "descriptive_itt_directionally_positive": descriptive_itt_positive,
        "weighted_marginal_candidate_auprc_delta": weighted_candidate,
        "weighted_marginal_final_auprc_delta": weighted_final,
        "discordant_stratum_mean_candidate_auprc_delta": stratum_candidate_means[
            "literature_only_true"
        ],
        "stratum_mean_candidate_auprc_delta": stratum_candidate_means,
        "task_weighted_candidate_effects": candidate_tasks,
        "task_weighted_final_effects": final_tasks,
        "literature_candidate_wins": sum(
            float(pair["candidate_auprc_delta"]) > 0.0 for pair in pairs
        ),
        "ties": sum(
            float(pair["candidate_auprc_delta"]) == 0.0 for pair in pairs
        ),
        "invalid_cell_count_by_arm": invalid_by_arm,
        "state_route_concordance": {
            "concordant": sum(cell["state_route_concordant"] is True for cell in cells),
            "total": len(cells),
        },
        "prior_decision_counts": dict(Counter(cell["prior_decision"] for cell in cells)),
        "environment_contract_sha256_values": environment_hashes,
        "task_count": len(contract["task_ids"]),
        "paired_block_count": len(pairs),
        "cell_count": len(cells),
        "pairs": pairs,
        "cells": cells,
        "formal_significance_claim_made": False,
        "confirmatory_success_claim_allowed": False,
        "claim_update": (
            "The all-cell intention-to-treat estimate is reported descriptively, but "
            "the frozen confirmatory success claim is not allowed because one agent "
            "explicitly modified the sampled prior state."
        ),
        "failure_mode": (
            "The startup evidence packet exposed evidence for both factor states. One "
            "false-state agent used the conflicting true-state excerpt to override the "
            "draw, weakening the intended first-stage intervention."
        ),
        "next_action": (
            "repair_state_conditioned_evidence_delivery_then_freeze_a_new_replication_"
            "on_reserved_networks_4_and_5"
        ),
    }
    atomic_write_json(destination, result)
    return result


def _markdown(report: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# EGAB V14 DREAM4 Recovery Analysis",
            "",
            f"Status: **{report['status']}**",
            "",
            f"- Frozen confirmatory gate passed: `{str(report['frozen_confirmatory_gate_passed']).lower()}`.",
            f"- Strict adherence failures: `{report['strict_adherence_failure_count']}`.",
            f"- Descriptive ITT candidate AUPRC delta: `{report['weighted_marginal_candidate_auprc_delta']:+.6f}`.",
            f"- Descriptive ITT final AUPRC delta: `{report['weighted_marginal_final_auprc_delta']:+.6f}`.",
            f"- Discordant candidate AUPRC delta: `{report['discordant_stratum_mean_candidate_auprc_delta']:+.6f}`.",
            f"- State/route concordance: `{report['state_route_concordance']['concordant']}/{report['state_route_concordance']['total']}`.",
            "",
            report["claim_update"],
            "",
            f"Failure mode: {report['failure_mode']}",
            "",
            f"Next action: `{report['next_action']}`.",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    report = analyze_recovery(
        experiment_root=args.experiment_root, output=args.output
    )
    if args.markdown is not None:
        markdown = args.markdown.expanduser().resolve()
        if markdown.exists():
            raise FileExistsError(markdown)
        markdown.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
