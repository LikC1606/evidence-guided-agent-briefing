#!/usr/bin/env python3
"""Write a benchmark suite plan for external research-agent evaluation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SUITE_VERSION = "egab.research_agent_benchmark_suite.v1"

MINIMUM_PAPER_FACING_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
DIAGNOSTIC_ARMS = ["SEARCH_ONLY", "IRRELEVANT_BRIEF"]
RECOMMENDED_STACK = ["MLAgentBench", "MLE-bench", "ScienceAgentBench"]

EVALUATION_SURFACES = {
    "benchmark_native_endpoint": [
        "official score, reward, pass rate, rank, or benchmark-specific task metric",
        "best@budget and AUC-over-rounds when iterative logs exist",
        "time-to-best and cost-to-best when wall-clock or token logs exist",
    ],
    "egab_mechanism_metrics": [
        "route_adoption_rate",
        "first_route_adoption",
        "invalid_proposal_rate",
        "repeat_failed_route_rate",
        "pivot_latency",
        "evidence_citation_compliance",
        "claim_boundary_violation_rate",
        "artifact_contamination_rate",
    ],
}

VALIDITY_CONTROLS = [
    "same downstream agent and launcher",
    "same model, base URL, reasoning effort, and API configuration",
    "matched seed set and equal round/time/token/GPU budget",
    "same task split, evaluator, and metric parser",
    "clean workspace per arm and seed",
    "no EGAB artifacts visible to NO_BRIEF",
    "matching evidence fingerprint for FREE_TEXT_BRIEF and VERIFIED_POLICY_BRIEF",
    "VERIFIED_POLICY_BRIEF passes policy/brief consistency verification before execution",
    "API failures, preemption, and interrupted rounds are logged or curated",
]

BENCHMARKS: list[dict[str, Any]] = [
    {
        "benchmark_id": "mlagentbench",
        "name": "MLAgentBench",
        "priority": 1,
        "implementation_role": "immediate_external_pilot",
        "evaluates": "LLM agents performing machine-learning experimentation tasks.",
        "endpoint_metrics": ["task_specific_validation_or_test_metric", "best_at_budget", "auc_over_rounds"],
        "fit_for_egab": "high",
        "reason": "Closest to current AutoResearch-style ML experimentation and easiest to instrument for route/process metrics.",
        "risk": "Smaller task set; endpoint gains can saturate, so mechanism metrics remain necessary.",
        "source_url": "https://github.com/snap-stanford/MLAgentBench",
        "first_action": "Run one baseline task, then wrap three clean EGAB arms around the same task and seed.",
    },
    {
        "benchmark_id": "mle_bench",
        "name": "MLE-bench",
        "priority": 2,
        "implementation_role": "objective_endpoint_target",
        "evaluates": "Agents solving Kaggle-style machine-learning engineering competitions.",
        "endpoint_metrics": ["official_competition_score", "normalized_score", "medal_or_rank_threshold", "best_submission"],
        "fit_for_egab": "high",
        "reason": "Objective external endpoint makes reviewer-facing effectiveness claims harder to dismiss.",
        "risk": "Heavier data, container, and GPU setup; use a small subset before broad runs.",
        "source_url": "https://github.com/openai/mle-bench",
        "first_action": "Select 2-3 lightweight tasks after MLAgentBench smoke tests are stable.",
    },
    {
        "benchmark_id": "scienceagentbench",
        "name": "ScienceAgentBench",
        "priority": 3,
        "implementation_role": "non_lm_generalization",
        "evaluates": "Data-driven scientific discovery tasks requiring code and scientific reasoning.",
        "endpoint_metrics": ["pass_or_correctness_score", "execution_success_rate", "error_rate"],
        "fit_for_egab": "medium_high",
        "reason": "Checks whether EGAB route-policy generation transfers beyond nanoGPT/Kaggle-style ML optimization.",
        "risk": "May emphasize code correctness more than autonomous route search.",
        "source_url": "https://github.com/OSU-NLP-Group/ScienceAgentBench",
        "first_action": "Use a small subset only after the ML-agent benchmark wrapper is working.",
    },
    {
        "benchmark_id": "mlgym",
        "name": "MLGym / MLGym-Bench",
        "priority": 4,
        "implementation_role": "route_trajectory_followup",
        "evaluates": "Open-ended ML tasks in Gym-like environments.",
        "endpoint_metrics": ["environment_reward", "benchmark_score", "steps_to_best"],
        "fit_for_egab": "medium_high",
        "reason": "Good fit for measuring route trajectories and policy-conditioned agent behavior.",
        "risk": "Environment setup overhead may exceed a short experiment window.",
        "source_url": "https://github.com/facebookresearch/MLGym",
        "first_action": "Inspect task runtime and logging compatibility after MLE-bench feasibility.",
    },
    {
        "benchmark_id": "paperbench",
        "name": "PaperBench",
        "priority": 5,
        "implementation_role": "long_horizon_reproduction_followup",
        "evaluates": "AI agents reproducing ML research papers.",
        "endpoint_metrics": ["rubric_based_reproduction_score"],
        "fit_for_egab": "medium_high",
        "reason": "Strong conceptual fit for research-agent auditability and claim boundaries.",
        "risk": "High grading and execution cost; not ideal for immediate two-day validation.",
        "source_url": "https://github.com/openai/paperbench",
        "first_action": "Reserve for later paper-facing robustness once cheaper benchmark evidence is stable.",
    },
    {
        "benchmark_id": "blade_discoverybench",
        "name": "BLADE / DiscoveryBench",
        "priority": 6,
        "implementation_role": "data_discovery_diagnostic",
        "evaluates": "Data-analysis and data-driven discovery workflows.",
        "endpoint_metrics": ["task_specific_discovery_correctness", "valid_analysis_rate"],
        "fit_for_egab": "medium",
        "reason": "Useful for testing whether evidence-guided policy improves data-science route planning.",
        "risk": "Less directly aligned with iterative ML model optimization.",
        "source_url": "https://github.com/allenai/discoverybench",
        "first_action": "Use as secondary diagnostic if non-LM generalization is needed.",
    },
    {
        "benchmark_id": "autoresearchbench_deepresearch",
        "name": "AutoResearchBench / DeepResearch-style benchmarks",
        "priority": 7,
        "implementation_role": "retrieval_quality_diagnostic",
        "evaluates": "Deep literature discovery, source triangulation, and research question answering.",
        "endpoint_metrics": ["retrieval_quality", "answer_grounding", "source_coverage"],
        "fit_for_egab": "medium",
        "reason": "Directly stresses EGAB retrieval and memo synthesis, but not the downstream optimizer.",
        "risk": "Should not be used as sole evidence for end-to-end autonomous experimentation gains.",
        "source_url": "https://github.com/",
        "first_action": "Use only as a retrieval-module diagnostic, not the main endpoint benchmark.",
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def build_suite() -> dict[str, Any]:
    return {
        "contract_version": SUITE_VERSION,
        "status": "ok",
        "objective": "Evaluate EGAB with benchmark-native endpoints and separate mechanism metrics.",
        "recommended_stack": RECOMMENDED_STACK,
        "minimum_paper_facing_arms": MINIMUM_PAPER_FACING_ARMS,
        "diagnostic_arms": DIAGNOSTIC_ARMS,
        "evaluation_surfaces": EVALUATION_SURFACES,
        "validity_controls": VALIDITY_CONTROLS,
        "benchmarks": BENCHMARKS,
        "two_day_execution": [
            "Run one MLAgentBench baseline task manually.",
            "Create clean arm workspaces for NO_BRIEF, FREE_TEXT_BRIEF, and VERIFIED_POLICY_BRIEF.",
            "Verify endpoint extraction, route log extraction, artifact isolation, and policy verification.",
            "Scale to 3 tasks x 3 seeds x 3 arms only after the smoke test is clean.",
        ],
        "decision_rules": {
            "strong_endpoint_claim": [
                "VERIFIED_POLICY_BRIEF beats both NO_BRIEF and FREE_TEXT_BRIEF on matched endpoint metrics.",
                "Mechanism metrics improve in the predicted direction.",
                "No artifact contamination exists.",
            ],
            "process_control_claim": [
                "Endpoint is tied or mixed.",
                "Route adoption, invalid proposal rate, or pivot latency improves.",
                "The downstream agent demonstrably uses or responds to the brief.",
            ],
            "downgrade_or_pause": [
                "FREE_TEXT_BRIEF matches VERIFIED_POLICY_BRIEF.",
                "IRRELEVANT_BRIEF matches task-relevant EGAB.",
                "Route adoption does not change.",
                "Retrieval evidence is generic or unrelated.",
            ],
        },
    }


def write_markdown(path: Path, suite: dict[str, Any]) -> None:
    lines = [
        "# EGAB Research-Agent Benchmark Suite",
        "",
        "This file is generated from the EGAB external benchmark plan.",
        "",
        "## Recommended Execution Order",
        "",
    ]
    for index, benchmark_name in enumerate(suite["recommended_stack"], start=1):
        lines.append(f"{index}. {benchmark_name}")
    lines.extend(
        [
            "",
            "## Required Arms",
            "",
            "NO_BRIEF vs FREE_TEXT_BRIEF vs VERIFIED_POLICY_BRIEF",
            "",
            "## Candidate Benchmarks",
            "",
            "| priority | benchmark | role | endpoint metrics | first action | risk |",
            "|---:|---|---|---|---|---|",
        ]
    )
    for benchmark in sorted(suite["benchmarks"], key=lambda item: item["priority"]):
        endpoint_metrics = ", ".join(benchmark["endpoint_metrics"])
        lines.append(
            "| {priority} | {name} | {role} | {metrics} | {first_action} | {risk} |".format(
                priority=benchmark["priority"],
                name=benchmark["name"],
                role=benchmark["implementation_role"],
                metrics=endpoint_metrics,
                first_action=benchmark["first_action"],
                risk=benchmark["risk"],
            )
        )
    lines.extend(
        [
            "",
            "## Validity Controls",
            "",
        ]
    )
    for control in suite["validity_controls"]:
        lines.append(f"- {control}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    suite = build_suite()
    suite_json = output_dir / "research_agent_benchmarks.json"
    suite_md = output_dir / "research_agent_benchmarks.md"
    suite_json.write_text(json.dumps(suite, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(suite_md, suite)
    print(
        json.dumps(
            {
                "status": "ok",
                "benchmark_suite_json": str(suite_json),
                "benchmark_suite_md": str(suite_md),
                "benchmark_count": len(BENCHMARKS),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
