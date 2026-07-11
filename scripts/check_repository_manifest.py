#!/usr/bin/env python3
"""Check that the EGAB repository has the files needed for release use."""

from __future__ import annotations

import sys
from pathlib import Path


REQUIRED_PATHS = [
    "README.md",
    "SKILL.md",
    "pyproject.toml",
    "egab.py",
    "Makefile",
    "LICENSE",
    "CITATION.cff",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    ".github/workflows/ci.yml",
    "configs/missing_check_registry.json",
    "configs/repair_templates.json",
    "configs/external_symbolic_catalog_selection.json",
    "docs/quickstart.md",
    "docs/collaborator-handoff.md",
    "docs/contribution-upgrade.md",
    "docs/venue-readiness-roadmap.md",
    "docs/structure-vs-prose-theoretical-analysis.md",
    "docs/github-release-checklist.md",
    "docs/repository-map.md",
    "docs/repair-template-schema.md",
    "examples/minimal/README.md",
    "examples/minimal/task/agent_brief.md",
    "examples/minimal/task/evidence_registry.json",
    "examples/minimal/task/reviewed_memo_v2.md",
    "examples/minimal/task/retrieval/raw_results.jsonl",
    "examples/minimal/task/retrieval/retrieval_quality_report.json",
    "examples/minimal/task/retrieval/nonpaper_sources/nonpaper_sources.json",
    "examples/minimal/task/arm_artifacts/artifact_hashes.csv",
    "examples/minimal/task/arm_artifacts/IRRELEVANT_BRIEF/irrelevant_brief.md",
    "examples/minimal/task/arm_artifacts/IRRELEVANT_BRIEF/mount_manifest.json",
    "examples/minimal/task/arm_artifacts/SEARCH_ONLY/search_only_brief.md",
    "examples/minimal/task/arm_artifacts/SEARCH_ONLY/mount_manifest.json",
    "schemas/policy_ir.schema.json",
    "schemas/route_trajectory.schema.json",
    "schemas/process_metrics_by_arm.schema.json",
    "schemas/endpoint_metrics_by_arm.schema.json",
    "schemas/matched_arm_comparison.schema.json",
    "schemas/experiment_report.schema.json",
    "schemas/valid_run_curation.schema.json",
    "schemas/failure_diagnosis.schema.json",
    "schemas/experiment_protocol.schema.json",
    "schemas/symbolic_strategy.schema.json",
    "schemas/symbolic_metrics.schema.json",
    "schemas/symbolic_analysis.schema.json",
    "schemas/external_symbolic_source_catalog.schema.json",
    "configs/external_symbolic_policy_experiment.json",
    "benchmarks/external_symbolic_policy/source_catalog.json",
    "benchmarks/external_symbolic_policy/selection_audit.json",
    "benchmarks/external_symbolic_policy/source_manifest.json",
    "benchmarks/external_symbolic_policy/policy_source/evidence_registry.json",
    "benchmarks/external_symbolic_policy/policy_source/reviewed_memo_v2.md",
    "benchmarks/external_symbolic_policy/policy_source/policy_ir.json",
    "benchmarks/external_symbolic_policy/policy_source/agent_brief.md",
    "benchmarks/external_symbolic_policy/policy_source/literature_status.md",
    "benchmarks/external_symbolic_policy/policy_source/rejected_sources.json",
    "benchmarks/external_symbolic_policy/policy_source/task_context.json",
    "templates/external_symbolic_discovery/program.md",
    "templates/external_symbolic_discovery/starter_strategy.json",
    "templates/external_symbolic_discovery/task_context.json",
    "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
    "references/structure-vs-prose-protocol-template.md",
    "examples/minimal/expected/experiment_protocol.json",
    "examples/minimal/expected/process_metrics_by_arm.json",
    "examples/minimal/expected/endpoint_metrics_by_arm.json",
    "examples/minimal/expected/endpoint_comparison/matched_arm_comparison.json",
    "examples/minimal/expected/report/experiment_report.json",
    "examples/minimal/expected/diagnostic/experiment_protocol.json",
    "examples/minimal/expected/diagnostic/experiment_report.json",
    "examples/minimal/expected/diagnostic/experiment_report.md",
    "scripts/__init__.py",
    "scripts/config_validation.py",
    "scripts/run_self_test_with_summary.py",
    "scripts/check_release_cleanliness.py",
    "scripts/plan_release_cleanup.py",
    "scripts/check_doc_links.py",
    "scripts/check_release_safety.py",
    "scripts/run_default_briefing_pipeline.py",
    "scripts/check_wheel_build.py",
    "scripts/check_wheel_install.py",
    "scripts/compile_reviewed_memo_to_brief.py",
    "scripts/verify_policy_ir_artifacts.py",
    "scripts/analyze_route_trajectory.py",
    "scripts/aggregate_process_metrics.py",
    "scripts/aggregate_endpoint_metrics.py",
    "scripts/compare_matched_arms.py",
    "scripts/generate_experiment_report.py",
    "scripts/curate_valid_runs.py",
    "scripts/diagnose_egab_failures.py",
    "scripts/validate_egab_contracts.py",
    "scripts/generate_experiment_protocol.py",
    "scripts/generate_arm_artifacts.py",
    "scripts/plan_dataset_suite.py",
    "scripts/plan_research_agent_benchmarks.py",
    "scripts/generate_benchmark_run_matrix.py",
    "scripts/prepare_benchmark_arm_mounts.py",
    "scripts/generate_benchmark_launch_plan.py",
    "scripts/patch_mlagentbench_for_egab.py",
    "scripts/audit_mlagentbench_traces.py",
    "scripts/extract_internal_trace_dataset.py",
    "scripts/evaluate_internal_trace_quality.py",
    "scripts/replay_trace_brief_compiler.py",
    "scripts/evaluate_agent_brief_quality.py",
    "scripts/evaluate_retrieval_quality_gate.py",
    "scripts/run_pipeline_gate.py",
    "scripts/run_batch_pipeline_gate.py",
    "scripts/prepare_external_symbolic_task.py",
    "scripts/external_symbolic_catalog.py",
    "scripts/external_symbolic_sources.py",
    "scripts/calibrate_external_symbolic_catalog.py",
    "scripts/symbolic_feature_library.py",
    "scripts/build_external_symbolic_suite.py",
    "scripts/external_symbolic_executor.py",
    "scripts/external_symbolic_scorer.py",
    "scripts/build_symbolic_public_feedback.py",
    "scripts/run_external_symbolic_matrix.py",
    "scripts/audit_external_symbolic_run.py",
    "scripts/analyze_external_symbolic_experiment.py",
    "scripts/check_model_contract.py",
    "scripts/symbolic_runtime_metadata.py",
]

REQUIRED_TEXT = {
    "pyproject.toml": [
        'name = "evidence-guided-agent-briefing"',
        'egab = "egab:main"',
        'license = { text = "Apache-2.0" }',
        'authors = [{ name = "EGAB Contributors" }]',
        'keywords = [',
        '"Homepage" = "https://github.com/LikC1606/evidence-guided-agent-briefing"',
        '"Issues" = "https://github.com/LikC1606/evidence-guided-agent-briefing/issues"',
        'classifiers = [',
        'py-modules = ["egab"]',
        'packages = ["scripts"]',
        'include-package-data = true',
        'dependencies = ["PyYAML>=6,<7"]',
        '[tool.setuptools.data-files]',
        '"examples/minimal/expected/diagnostic"',
        '"examples/minimal/task/arm_artifacts/IRRELEVANT_BRIEF"',
        '"examples/minimal/task/arm_artifacts/SEARCH_ONLY"',
        '"templates/external_symbolic_discovery"',
        '"templates/deepscientist_skills/egab-symbolic-experiment"',
        '"benchmarks/external_symbolic_policy"',
        '"benchmarks/external_symbolic_policy/policy_source"',
    ],
    "Makefile": [
        "scripts/run_self_test_with_summary.py",
        "scripts/check_release_cleanliness.py",
        "scripts/plan_release_cleanup.py",
        "scripts/check_wheel_build.py",
        "scripts/check_wheel_install.py",
        "check: self-test test docs manifest safety",
        "release-check: check wheel-check wheel-install-check cleanliness",
        "scripts/check_doc_links.py",
        "scripts/check_repository_manifest.py",
        "scripts/check_release_safety.py",
        "scripts/generate_experiment_protocol.py",
        "scripts/generate_arm_artifacts.py",
        "scripts/aggregate_process_metrics.py",
        "scripts/aggregate_endpoint_metrics.py",
        "scripts/compare_matched_arms.py",
        "scripts/generate_experiment_report.py",
    ],
    ".github/workflows/ci.yml": [
        "python scripts/run_self_test_with_summary.py",
        "pytest -q tests",
        "python scripts/check_doc_links.py",
        "python scripts/check_repository_manifest.py",
        "python scripts/check_wheel_install.py",
        "python scripts/check_release_safety.py",
    ],
    "README.md": [
        "docs/quickstart.md",
        "docs/cli-reference.md",
        "docs/project-initiation-report.md",
        "docs/evidence-to-policy-compiler.md",
        "docs/experiments/t3-gpt55-strict/README.md",
        "docs/collaborator-handoff.md",
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "GPT-5.6",
        "GPT-5.4",
        "passthrough",
    ],
    "docs/repository-map.md": [
        "benchmarks/external_symbolic_policy/",
        "scripts/external_symbolic_sources.py",
        "scripts/calibrate_external_symbolic_catalog.py",
        "scripts/build_external_symbolic_suite.py",
        "scripts/run_external_symbolic_matrix.py",
        "scripts/audit_external_symbolic_run.py",
        "scripts/analyze_external_symbolic_experiment.py",
        "schemas/symbolic_analysis.schema.json",
        "templates/external_symbolic_discovery/",
        "templates/deepscientist_skills/egab-symbolic-experiment/",
    ],
    "docs/cli-reference.md": [
        "python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench",
        "python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench --check-only",
        "python egab.py mlagentbench-trace-audit",
    ],
    "docs/research-agent-benchmark-plan.md": [
        "egab patch-mlagentbench --repo-root /path/to/MLAgentBench",
        "egab mlagentbench-trace-audit",
    ],
    "CHANGELOG.md": [
        "## 0.1.0 - 2026-05-29",
        "wheel build and isolated wheel install acceptance checks",
        "optional diagnostic arms",
    ],
    "CITATION.cff": [
        'date-released: "2026-05-29"',
        'version: "0.1.0"',
        'license: "Apache-2.0"',
    ],
    "docs/contribution-upgrade.md": [
        "evidence-to-policy compiler",
        "policy_ir.json",
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "docs/structure-vs-prose-theoretical-analysis.md",
        "docs/venue-readiness-roadmap.md",
    ],
    "docs/venue-readiness-roadmap.md": [
        "evidence-to-policy compiler",
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "frontier adoption rate",
        "proxy review",
    ],
    "docs/structure-vs-prose-theoretical-analysis.md": [
        "Causal Mechanism Hypothesis",
        "Metrics With Highest Prior Probability of Signal",
        "Claim Boundaries Before Seeing Results",
        "Go / No-Go Judgment",
    ],
    "references/structure-vs-prose-protocol-template.md": [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "validate_egab_contracts.py --experiment-protocol",
    ],
    "examples/minimal/README.md": [
        "egab.py arm-artifacts task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY",
        "egab.py verify task",
        "expected/diagnostic/experiment_report.md",
        "IRRELEVANT_BRIEF",
        "SEARCH_ONLY",
    ],
}


def check_repository(root: Path) -> list[str]:
    findings: list[str] = []
    for rel_path in REQUIRED_PATHS:
        if not (root / rel_path).exists():
            findings.append(f"missing required path: {rel_path}")
    for rel_path, needles in REQUIRED_TEXT.items():
        path = root / rel_path
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                findings.append(f"{rel_path}: missing required text: {needle}")
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[1]
    findings = check_repository(root)
    if findings:
        print("Repository manifest check failed:")
        print("\n".join(findings))
        return 1
    print(f"Repository manifest check passed ({len(REQUIRED_PATHS)} required paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
