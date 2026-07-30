#!/usr/bin/env python3
"""Synthesize current sampled-state evidence without pooling unlike metrics."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_hyperspectral_spatial_state_campaign import (
    FRAMEWORKS,
    _load,
    _sha256,
)
from scripts.task_prior_contracts import atomic_write_json


EXPECTED_CONTRACTS = {
    "gnw": "egab.gnw_fresh_state_paper_readiness.v1",
    "glider": "egab.glider_dynamics_paper_readiness.v1",
    "hyperspectral": "egab.hyperspectral_spatial_paper_readiness.v1",
    "moleculenet": "egab.moleculenet_similarity_state_public_analysis.v1",
}


def _validate(
    gnw: dict[str, Any],
    glider: dict[str, Any],
    hyperspectral: dict[str, Any],
    moleculenet: dict[str, Any],
) -> None:
    readiness = {
        "gnw": gnw,
        "glider": glider,
        "hyperspectral": hyperspectral,
    }
    for name, payload in readiness.items():
        if (
            payload.get("contract_version") != EXPECTED_CONTRACTS[name]
            or payload.get("status") != "complete"
            or set(payload.get("framework_results", {})) != set(FRAMEWORKS)
        ):
            raise ValueError(f"invalid paper-readiness source: {name}")
    if (
        moleculenet.get("contract_version") != EXPECTED_CONTRACTS["moleculenet"]
        or moleculenet.get("status") != "public_gate_failed"
        or moleculenet.get("framework") != "autoresearch"
        or moleculenet.get("public_gate", {}).get("passed") is not False
        or moleculenet.get("all_candidates_valid") is not True
        or moleculenet.get("all_audits_passed") is not True
    ):
        raise ValueError("invalid MoleculeNet boundary source")


def _effects(
    payload: dict[str, Any], field: str
) -> dict[str, float]:
    return {
        framework: float(payload["framework_results"][framework][field])
        for framework in FRAMEWORKS
    }


def synthesize(
    *,
    gnw_path: Path,
    glider_path: Path,
    hyperspectral_path: Path,
    moleculenet_path: Path,
) -> dict[str, Any]:
    gnw = _load(gnw_path)
    glider = _load(glider_path)
    hyperspectral = _load(hyperspectral_path)
    moleculenet = _load(moleculenet_path)
    _validate(gnw, glider, hyperspectral, moleculenet)

    gnw_effects = _effects(gnw, "hidden_effect")
    glider_effects = _effects(glider, "hidden_effect")
    hyperspectral_effects = _effects(hyperspectral, "hidden_family_effect")
    moleculenet_effect = float(
        moleculenet["family_weighted_raw_candidate_roc_auc_delta"]
    )

    rows = [
        {
            "benchmark_id": "fresh_gnw",
            "evidence_role": "claim_carrying_mechanism",
            "stage": "hidden_confirmatory",
            "task_units": "one GNW family with three hidden network cases",
            "metric": "held-out AUPRC",
            "effect_semantics": "Literature minus Uniform",
            "framework_effects": gnw_effects,
            "all_observed_framework_effects_positive": all(
                value > 0.0 for value in gnw_effects.values()
            ),
            "robustness": (
                "all estimable leave-one-case and leave-one-pair effects positive"
            ),
            "robustness_level": "strong_within_block",
        },
        {
            "benchmark_id": "glider_dynamics",
            "evidence_role": "supporting_external_validity",
            "stage": "hidden_confirmatory",
            "task_units": "one frozen glider dynamics task",
            "metric": "mean NMSE improvement",
            "effect_semantics": "Literature minus Uniform utility improvement",
            "framework_effects": glider_effects,
            "all_observed_framework_effects_positive": all(
                value > 0.0 for value in glider_effects.values()
            ),
            "robustness": "leave-one-pair ranges cross zero in both frameworks",
            "robustness_level": "positive_expected_effect_pair_sensitive",
        },
        {
            "benchmark_id": "hyperspectral_spatial_state",
            "evidence_role": "claim_carrying_external_validity",
            "stage": "hidden_confirmatory",
            "task_units": "Pavia and Salinas with equal task weight",
            "metric": "hidden balanced accuracy",
            "effect_semantics": "Literature minus Uniform equal-task family effect",
            "framework_effects": hyperspectral_effects,
            "all_observed_framework_effects_positive": all(
                value > 0.0 for value in hyperspectral_effects.values()
            ),
            "robustness": (
                "all family leave-one-pair effects positive; one DeepScientist "
                "Pavia task-level omission is negative"
            ),
            "robustness_level": "family_robust_task_partially_sensitive",
        },
        {
            "benchmark_id": "moleculenet_similarity_state",
            "evidence_role": "negative_boundary",
            "stage": "public_gate_failed",
            "task_units": "BACE and BBBP with equal task weight",
            "metric": "public raw-candidate ROC-AUC",
            "effect_semantics": "Literature minus Uniform equal-task family effect",
            "framework_effects": {"autoresearch": moleculenet_effect},
            "all_observed_framework_effects_positive": moleculenet_effect > 0.0,
            "robustness": (
                "both task effects and the literature-only-true family effect "
                "are negative"
            ),
            "robustness_level": "clean_negative_public_boundary",
        },
    ]

    hidden_rows = [row for row in rows if row["stage"] == "hidden_confirmatory"]
    hidden_effects = [
        value
        for row in hidden_rows
        for value in row["framework_effects"].values()
    ]
    return {
        "contract_version": "egab.cross_benchmark_sampled_state_synthesis.v1",
        "status": "complete",
        "question": (
            "What do the frozen GNW, Glider, Hyperspectral, and MoleculeNet "
            "blocks jointly support about literature-derived task-start priors?"
        ),
        "execution_envelope": {
            "model_calls": 0,
            "new_evaluations": 0,
            "analysis_class": "deterministic_offline_synthesis",
        },
        "source_artifacts": {
            "gnw": {"path": str(gnw_path.resolve()), "sha256": _sha256(gnw_path)},
            "glider": {
                "path": str(glider_path.resolve()),
                "sha256": _sha256(glider_path),
            },
            "hyperspectral": {
                "path": str(hyperspectral_path.resolve()),
                "sha256": _sha256(hyperspectral_path),
            },
            "moleculenet": {
                "path": str(moleculenet_path.resolve()),
                "sha256": _sha256(moleculenet_path),
            },
        },
        "benchmark_rows": rows,
        "directional_summary": {
            "hidden_confirmatory_benchmark_families": len(hidden_rows),
            "positive_hidden_benchmark_families_in_both_frameworks": sum(
                row["all_observed_framework_effects_positive"] for row in hidden_rows
            ),
            "positive_hidden_framework_benchmark_cells": sum(
                value > 0.0 for value in hidden_effects
            ),
            "hidden_framework_benchmark_cells": len(hidden_effects),
            "negative_public_boundary_blocks": 1,
            "cross_metric_effect_pooling_performed": False,
            "formal_cross_benchmark_significance_test_performed": False,
            "interpretation": (
                "All six hidden framework-benchmark family point estimates are "
                "positive across three scientific families. This count is descriptive: "
                "the metrics differ, framework runs share task blocks and one model "
                "backend, and benchmark families are not population samples."
            ),
        },
        "paper_roles": {
            "main_mechanism": "fresh_gnw",
            "main_external_validity": "hyperspectral_spatial_state",
            "supporting_expected_utility": "glider_dynamics",
            "failure_boundary": "moleculenet_similarity_state",
        },
        "paper_decision": {
            "bounded_startup_prior_story_ready": True,
            "cross_family_directional_replication_ready": True,
            "general_effectiveness_claim_ready": False,
            "formal_population_claim_ready": False,
            "multi_round_efficiency_claim_ready": False,
            "next_required_evidence": (
                "A compact prospectively frozen multi-round experiment on a fast "
                "task, with Native and Uniform controls, is needed to connect the "
                "one-round mechanism evidence to research-search efficiency."
            ),
            "next_route": "design_compact_multi_round_confirmatory_block",
        },
        "claim_boundary": {
            "supported": (
                "Literature-derived task-start states can improve the first open "
                "hypothesis under matched Uniform controls across three distinct "
                "hidden benchmark families, while usefulness depends on relevance "
                "and non-exclusive factor design."
            ),
            "not_supported": (
                "Universal improvement, a pooled cross-metric effect size, formal "
                "population significance, independent model replication, or improved "
                "multi-round research efficiency."
            ),
        },
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB Cross-Benchmark Sampled-State Evidence",
        "",
        "Decision: **the bounded startup-prior story is supported; multi-round "
        "research-search efficiency is not yet prospectively confirmed**.",
        "",
        "| Benchmark | Stage | Role | Native metric | AutoResearch | "
        "DeepScientist | Robustness |",
        "|---|---|---|---|---:|---:|---|",
    ]
    for row in report["benchmark_rows"]:
        effects = row["framework_effects"]
        auto = (
            f"{effects['autoresearch']:+.6f}"
            if "autoresearch" in effects
            else "NA"
        )
        deep = (
            f"{effects['deepscientist']:+.6f}"
            if "deepscientist" in effects
            else "NA"
        )
        lines.append(
            f"| {row['benchmark_id']} | {row['stage']} | {row['evidence_role']} | "
            f"{row['metric']} | {auto} | {deep} | {row['robustness_level']} |"
        )
    summary = report["directional_summary"]
    lines.extend(
        [
            "",
            "## What The Joint Evidence Shows",
            "",
            f"- All `{summary['positive_hidden_framework_benchmark_cells']}/"
            f"{summary['hidden_framework_benchmark_cells']}` hidden "
            "framework-benchmark family point estimates are positive across GNW, "
            "Glider, and Hyperspectral.",
            "- GNW is the strongest mechanism block; Hyperspectral is the strongest "
            "external-validity block; Glider is positive but pair-sensitive.",
            "- MoleculeNet is a clean negative public boundary: an exclusive, poorly "
            "transferring representation prior hurt both tasks and stopped before "
            "hidden.",
            "",
            "## Inference Boundary",
            "",
            "No raw effect is pooled across AUPRC, NMSE improvement, balanced "
            "accuracy, "
            "and ROC-AUC. The 6/6 directional count is descriptive, not a significance "
            "test: task blocks are few, the frameworks share one model backend, and "
            "framework-task rows are not independent population samples.",
            "",
            "## Paper Route",
            "",
            "The current package is sufficient for a bounded mechanism plus external-"
            "validity story. Earlier mixed development evidence is not sufficient "
            "for a claim about improved "
            "multi-round "
            "scientific search. The next experiment should therefore be one compact, "
            "prospectively frozen multi-round block on a fast task, using Native, "
            "Uniform, "
            "and Literature arms under the same downstream budget. Do not open another "
            "broad benchmark sweep first.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gnw", type=Path, required=True)
    parser.add_argument("--glider", type=Path, required=True)
    parser.add_argument("--hyperspectral", type=Path, required=True)
    parser.add_argument("--moleculenet", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = synthesize(
        gnw_path=args.gnw,
        glider_path=args.glider,
        hyperspectral_path=args.hyperspectral,
        moleculenet_path=args.moleculenet,
    )
    args.output_root.mkdir(parents=True, exist_ok=False)
    atomic_write_json(args.output_root / "CROSS_BENCHMARK_SYNTHESIS.json", report)
    (args.output_root / "CROSS_BENCHMARK_SYNTHESIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
