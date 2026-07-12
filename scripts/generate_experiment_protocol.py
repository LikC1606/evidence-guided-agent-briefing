#!/usr/bin/env python3
"""Generate matched EGAB experiment protocols for registered prior modes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


PROCESS_METRICS = [
    "verifier_pass_rate",
    "frontier_adoption_rate",
    "invalid_proposal_rate",
    "repeat_failure_rate",
    "pivot_latency",
    "route_entropy",
    "time_to_best",
]

ENDPOINT_METRICS = [
    "best_score",
    "auc_over_rounds",
    "best_at_10",
    "best_at_20",
    "best_at_50",
    "best_at_100",
]

SOFT_PRIOR_ENDPOINT_METRICS = [
    "benchmark_native_final_endpoint",
    "auc_over_rounds",
    "rounds_to_target",
    "time_to_first_valid_experiment",
    "invalid_experiment_rate",
    "token_overhead",
    "wall_time_overhead",
]

SOFT_PRIOR_MECHANISM_METRICS = [
    "prior_read_rate",
    "evidence_access_rate",
    "initial_route_adoption_rate",
    "route_modification_rate",
    "route_deviation_rate",
    "route_switches_after_feedback",
]

BAYESIAN_PRIOR_ENDPOINT_METRICS = [
    "normalized_early_best_so_far_auc",
    "best_at_1",
    "best_at_3",
    "best_at_5",
    "best_at_10",
    "rounds_to_target",
    "benchmark_native_final_endpoint",
    "invalid_experiment_rate",
]

BAYESIAN_PRIOR_MECHANISM_METRICS = [
    "prior_read_rate",
    "initial_route_adoption_rate",
    "selected_route_prior_mass",
    "top_prior_route_adoption_rate",
    "prior_action_rank_correlation",
    "route_level_prior_calibration",
]

DIAGNOSTIC_ARM_CONTRACTS = {
    "IRRELEVANT_BRIEF": {
        "artifact_contract": "Plausible but task-irrelevant negative-control brief only.",
        "analysis_role": "diagnostic_only",
        "must_not_mount": ["agent_brief.md", "policy_ir.json", "evidence_registry.json", "reviewed_memo_v2.md"],
    },
    "SEARCH_ONLY": {
        "artifact_contract": "Retained evidence summaries only; no memo review, agent_brief.md, or policy_ir.json.",
        "analysis_role": "diagnostic_only",
        "must_not_mount": ["agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"],
    },
}

DIAGNOSTIC_COMPARISON_CONTRACTS = {
    "IRRELEVANT_BRIEF": {
        "control_arm": "IRRELEVANT_BRIEF",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "purpose": "Detect generic verbosity or placebo-brief effects.",
        "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
    },
    "SEARCH_ONLY": {
        "control_arm": "SEARCH_ONLY",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "purpose": "Separate retrieval-only evidence from reviewed policy compilation.",
        "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
    },
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--experiment-name", required=True)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--seed", action="append", type=int, dest="seeds", required=True)
    parser.add_argument("--budget", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--metric", required=True)
    parser.add_argument("--agent", default="same downstream agent")
    parser.add_argument("--model-backend", default="same model and API backend")
    parser.add_argument("--control-model", default="gpt-5.6")
    parser.add_argument("--control-reasoning", default="xhigh")
    parser.add_argument("--execution-model", default="gpt-5.4")
    parser.add_argument("--execution-reasoning", default="default")
    parser.add_argument(
        "--framework",
        action="append",
        dest="frameworks",
        choices=["deepscientist", "autoresearch"],
        required=True,
    )
    parser.add_argument("--evaluator", default="same evaluator and metric parser")
    parser.add_argument("--allowed-edit-surface", default="same editable files")
    parser.add_argument(
        "--prior-mode",
        choices=["legacy-policy", "soft-prior", "bayesian-prior", "theory-aligned-prior"],
        default="legacy-policy",
    )
    parser.add_argument(
        "--diagnostic-arms",
        default="",
        help="Comma-separated optional diagnostic arms to record: IRRELEVANT_BRIEF,SEARCH_ONLY.",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def parse_diagnostic_arms(value: str) -> list[str]:
    requested = {item.strip().upper() for item in value.split(",") if item.strip()}
    unknown = sorted(requested - set(DIAGNOSTIC_ARM_CONTRACTS))
    if unknown:
        raise ValueError(f"unknown diagnostic arms: {', '.join(unknown)}")
    return [arm for arm in DIAGNOSTIC_ARM_CONTRACTS if arm in requested]


def diagnostic_arm_rows(arms: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "name": arm,
            **DIAGNOSTIC_ARM_CONTRACTS[arm],
        }
        for arm in arms
    ]


def diagnostic_comparison_rows(arms: list[str]) -> list[dict[str, Any]]:
    return [DIAGNOSTIC_COMPARISON_CONTRACTS[arm] for arm in arms]


def build_protocol(args: argparse.Namespace) -> dict[str, Any]:
    diagnostic_arms = parse_diagnostic_arms(args.diagnostic_arms)
    prior_mode = getattr(args, "prior_mode", "legacy-policy")
    protocol = {
        "contract_version": "egab.experiment_protocol.v1",
        "experiment_name": args.experiment_name,
        "objective": args.objective,
        "arms": [
            {
                "name": "NO_BRIEF",
                "artifact_contract": "No EGAB memo, agent_brief.md, policy_ir.json, or evidence artifact is mounted.",
            },
            {
                "name": "FREE_TEXT_BRIEF",
                "artifact_contract": "A prose evidence summary may be mounted, but no policy_ir.json or verifier-gated route policy is mounted.",
            },
            {
                "name": "VERIFIED_POLICY_BRIEF",
                "artifact_contract": "agent_brief.md is mounted only after policy_ir.json passes verifier and schema validation.",
            },
        ],
        "primary_comparison": {
            "control_arm": "FREE_TEXT_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "rationale": "Isolate verified policy structure beyond equivalent prose evidence context.",
        },
        "evidence_pool_control": {
            "source": "same_retained_evidence_registry",
            "free_text_arm": "FREE_TEXT_BRIEF",
            "verified_policy_arm": "VERIFIED_POLICY_BRIEF",
            "require_matching_evidence_fingerprint": True,
            "purpose": "Control for evidence volume/content so the primary contrast isolates verified policy structure.",
        },
        "secondary_comparisons": [
            {
                "control_arm": "NO_BRIEF",
                "treatment_arm": "FREE_TEXT_BRIEF",
                "purpose": "Estimate the effect of adding unverified evidence context.",
            },
            {
                "control_arm": "NO_BRIEF",
                "treatment_arm": "VERIFIED_POLICY_BRIEF",
                "purpose": "Report the total EGAB intervention effect as a secondary comparison.",
            },
        ],
        "matched_factors": {
            "agent": args.agent,
            "model_backend": args.model_backend,
            "task": args.task,
            "seed_set": args.seeds,
            "budget": args.budget,
            "evaluator": args.evaluator,
            "metric": args.metric,
            "allowed_edit_surface": args.allowed_edit_surface,
        },
        "model_contract": {
            "control": {
                "model": args.control_model,
                "reasoning_effort": args.control_reasoning,
                "responsibilities": [
                    "policy_compilation",
                    "experiment_control",
                    "promotion_gate",
                    "statistical_analysis",
                    "leakage_audit",
                ],
            },
            "execution": {
                "model": args.execution_model,
                "reasoning_effort": args.execution_reasoning,
                "responsibilities": ["downstream_research_agent"],
            },
            "fallback_model_allowed": False,
        },
        "frameworks": args.frameworks,
        "primary_process_metrics": PROCESS_METRICS,
        "endpoint_metrics": ENDPOINT_METRICS,
        "inclusion_criteria": [
            "status == complete",
            "matched seeds",
            "equal budget",
            "same evaluator",
            "same launcher",
            "clean context contract",
        ],
        "exclusion_criteria": [
            "partial or running runs",
            "unmatched seeds",
            "changed evaluator",
            "changed launcher",
            "contaminated context",
            "post-hoc recompilation of treatment brief",
        ],
        "claim_boundaries": [
            "This protocol tests structure-vs-prose process control before universal endpoint superiority.",
            "Endpoint claims require matched seeds, equal budgets, and benchmark-specific uncertainty reporting.",
            "Proxy review is not independent human validation.",
        ],
    }
    if prior_mode in {"bayesian-prior", "theory-aligned-prior"}:
        if diagnostic_arms:
            raise ValueError("diagnostic legacy-policy arms are not available in bayesian-prior mode")
        primary_comparisons = [
            {
                "control_arm": "EVIDENCE_ONLY",
                "treatment_arm": "EGAB_PRIOR",
                "rationale": "Test frozen prior compilation beyond identical downloaded evidence.",
            },
            {
                "control_arm": "UNIFORM_PRIOR",
                "treatment_arm": "EGAB_PRIOR",
                "rationale": "Isolate task-matched probability mass beyond an identical route menu.",
            },
        ]
        protocol.update(
            {
                "prior_mode": prior_mode,
                "arms": [
                    {
                        "name": "NO_PRIOR",
                        "artifact_contract": "No task-prior evidence, routes, or probabilities are mounted.",
                    },
                    {
                        "name": "EVIDENCE_ONLY",
                        "artifact_contract": "Frozen task-local evidence is mounted without compiled routes or probabilities.",
                    },
                    {
                        "name": "UNIFORM_PRIOR",
                        "artifact_contract": "The frozen route menu is mounted with uniform probabilities.",
                    },
                    {
                        "name": "EGAB_PRIOR",
                        "artifact_contract": "The same route menu is mounted with frozen task-matched evidence-conditioned probabilities.",
                    },
                ],
                "primary_comparison": primary_comparisons[1],
                "primary_comparisons": primary_comparisons,
                "evidence_snapshot_control": {
                    "required_equal_arms": [
                        "EVIDENCE_ONLY",
                        "UNIFORM_PRIOR",
                        "EGAB_PRIOR",
                    ],
                    "field": "evidence_snapshot_sha256",
                    "require_matching_snapshot": True,
                    "purpose": "Ensure all nonempty arms use the identical pre-run evidence snapshot.",
                },
                "secondary_comparisons": [
                    {
                        "control_arm": "NO_PRIOR",
                        "treatment_arm": "EVIDENCE_ONLY",
                        "purpose": "Estimate the effect of downloaded evidence alone.",
                    },
                    {
                        "control_arm": "NO_PRIOR",
                        "treatment_arm": "EGAB_PRIOR",
                        "purpose": "Report the total frozen-prior intervention effect.",
                    },
                ],
                "endpoint_metrics": BAYESIAN_PRIOR_ENDPOINT_METRICS,
                "mechanism_metrics": BAYESIAN_PRIOR_MECHANISM_METRICS,
                "claim_boundaries": [
                    "The Bayesian mechanism requires both evidence-only and uniform-prior controls.",
                    "The prior is frozen before execution and EGAB performs no online update.",
                    "Missing usage traces limit mechanism analysis but do not invalidate endpoints.",
                ],
            }
        )
        protocol.pop("primary_process_metrics", None)
        protocol.pop("evidence_pool_control", None)
        if prior_mode == "theory-aligned-prior":
            protocol["arms"].append(
                {
                    "name": "PERMUTED_PRIOR",
                    "artifact_contract": "The same frozen probability multiset is permuted across the identical route menu.",
                    "diagnostic_only": True,
                }
            )
            protocol["primary_arms"] = [
                "NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"
            ]
            protocol["diagnostic_arms"] = ["PERMUTED_PRIOR"]
            protocol["diagnostic_comparisons"] = [
                {"control_arm": "PERMUTED_PRIOR", "treatment_arm": "EGAB_PRIOR"}
            ]
            protocol["evidence_snapshot_control"]["required_equal_arms"].append(
                "PERMUTED_PRIOR"
            )
        return protocol
    if prior_mode == "soft-prior":
        if diagnostic_arms:
            raise ValueError("diagnostic legacy-policy arms are not available in soft-prior mode")
        protocol.update(
            {
                "prior_mode": "soft-prior",
                "arms": [
                    {
                        "name": "NO_PRIOR",
                        "artifact_contract": "No task-prior evidence or compiled prior is mounted.",
                    },
                    {
                        "name": "EVIDENCE_ONLY",
                        "artifact_contract": "Frozen task-local evidence and sources are mounted without a compiled prior.",
                    },
                    {
                        "name": "SOFT_PRIOR",
                        "artifact_contract": "The same frozen evidence plus its advisory compiled prior are mounted.",
                    },
                ],
                "primary_comparison": {
                    "control_arm": "EVIDENCE_ONLY",
                    "treatment_arm": "SOFT_PRIOR",
                    "rationale": "Isolate advisory prior compilation beyond identical downloaded evidence.",
                },
                "evidence_snapshot_control": {
                    "required_equal_arms": ["EVIDENCE_ONLY", "SOFT_PRIOR"],
                    "field": "evidence_snapshot_sha256",
                    "require_matching_snapshot": True,
                    "purpose": "Ensure the primary contrast changes compilation, not retrieved information.",
                },
                "secondary_comparisons": [
                    {
                        "control_arm": "NO_PRIOR",
                        "treatment_arm": "EVIDENCE_ONLY",
                        "purpose": "Estimate the effect of downloaded task-local evidence.",
                    },
                    {
                        "control_arm": "NO_PRIOR",
                        "treatment_arm": "SOFT_PRIOR",
                        "purpose": "Report the total task-local evidence and advisory-prior effect.",
                    },
                ],
                "endpoint_metrics": SOFT_PRIOR_ENDPOINT_METRICS,
                "mechanism_metrics": SOFT_PRIOR_MECHANISM_METRICS,
                "claim_boundaries": [
                    "The primary comparison tests compilation beyond identical downloaded evidence.",
                    "Endpoint claims require matched seeds, budgets, evaluators, starting states, and evidence snapshots.",
                    "Missing or malformed prior-use traces limit mechanism analysis but do not invalidate completed endpoints.",
                ],
            }
        )
        protocol.pop("primary_process_metrics", None)
        protocol.pop("evidence_pool_control", None)
        return protocol
    protocol["prior_mode"] = "legacy-policy"
    if diagnostic_arms:
        protocol["diagnostic_arms"] = diagnostic_arm_rows(diagnostic_arms)
        protocol["diagnostic_comparisons"] = diagnostic_comparison_rows(diagnostic_arms)
    return protocol


def write_protocol(protocol: dict[str, Any], path: Path, overwrite: bool) -> None:
    path = path.expanduser().resolve()
    if path.exists() and not overwrite:
        raise FileExistsError(f"experiment protocol already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(protocol, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output = args.output if args.output else args.task_root / "experiment_protocol.json"
    try:
        protocol = build_protocol(args)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    write_protocol(protocol, output, args.overwrite)
    print(json.dumps({"status": "ok", "experiment_protocol": str(output)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
