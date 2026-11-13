#!/usr/bin/env python3
"""Build the EGAB wheel and verify release-critical data files are included."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SUFFIXES = [
    "scripts/collaboration_agent.py",
    "scripts/collaboration_evidence.py",
    "scripts/collaboration_domain.py",
    "scripts/collaboration_information.py",
    "scripts/collaboration_reply.py",
    "scripts/collaboration_legacy.py",
    "scripts/run_collaboration.py",
    "scripts/agent.py",
    "scripts/agent_model.py",
    "scripts/agent_tools.py",
    "scripts/run_agent.py",
    "scripts/benchmark_database.py",
    "scripts/database_evidence.py",
    "scripts/database_task_contract.py",
    "scripts/database_assistance.py",
    "scripts/database_investigation.py",
    "scripts/epistemic_coverage_contract.py",
    "scripts/experience_memory.py",
    "scripts/local_model_worker.py",
    "docs/database-experience-benchmark.md",
    "docs/epistemic-coverage-contracts.md",
    "docs/system.md",
    "configs/repair_templates.json",
    "configs/missing_check_registry.json",
    "configs/documentation_link_policy.json",
    "schemas/experiment_report.schema.json",
    "schemas/prior_card.schema.json",
    "schemas/ledger_annotation.schema.json",
    "schemas/free_text_prior.schema.json",
    "schemas/native_manifest.schema.json",
    "schemas/information_efficiency.schema.json",
    "schemas/prior_go_no_go.schema.json",
    "schemas/prior_task_cohort_spec.schema.json",
    "schemas/prior_task_cohort.schema.json",
    "schemas/prior_vectorization_materialization.schema.json",
    "schemas/prior_vectorization_report.schema.json",
    "schemas/prior_cifar10_materialization.schema.json",
    "schemas/prior_cifar10_report.schema.json",
    "schemas/prior_yelp_review_full_materialization.schema.json",
    "schemas/autoresearch_train_proposal.schema.json",
    "schemas/vectorization_autoresearch_proposal.schema.json",
    "schemas/vectorization_endpoint_observations.schema.json",
    "schemas/vectorization_endpoint_analysis.schema.json",
    "schemas/vectorization_endpoint_analysis_contract.schema.json",
    "configs/vectorization_endpoint_analysis_contract.json",
    "schemas/yelp_autoresearch_process_trace.schema.json",
    "schemas/prior_yelp_review_full_report.schema.json",
    "schemas/prior_whoandwhen_materialization.schema.json",
    "schemas/prior_whoandwhen_report.schema.json",
    "schemas/prior_confirmatory_spec.schema.json",
    "schemas/prior_confirmatory_freeze.schema.json",
    "schemas/prior_confirmatory_analysis.schema.json",
    "schemas/prior_endpoint_observations.schema.json",
    "schemas/prior_endpoint_analysis.schema.json",
    "schemas/prior_workspace_audit.schema.json",
    "examples/activescibench-chem/prior_cards.json",
    "examples/activescibench-chem/free_text_prior.md",
    "examples/activescibench-chem/source_snapshots/S001-robinson-2015.txt",
    "examples/minimal/expected/diagnostic/experiment_protocol.json",
    "examples/minimal/expected/diagnostic/experiment_report.json",
    "examples/minimal/task/arm_artifacts/artifact_hashes.csv",
    "examples/minimal/task/arm_artifacts/IRRELEVANT_BRIEF/irrelevant_brief.md",
    "examples/minimal/task/arm_artifacts/SEARCH_ONLY/search_only_brief.md",
    "references/structure-vs-prose-protocol-template.md",
    "docs/quickstart.md",
    "docs/operation-memory.md",
    "docs/operation-study.md",
    "docs/appworld-episode.md",
    "docs/appworld-study.md",
    "docs/appworld-prefix-study.md",
    "docs/os-interaction-episode.md",
    "examples/operation-memory/trace.json",
    "examples/operation-memory/drafts.json",
    "examples/operation-memory/state.json",
    "examples/operation-memory/study-config.json",
    "examples/operation-memory/study-tasks.json",
    "scripts/prior_protocol.py",
    "scripts/render_free_text_prior.py",
    "scripts/run_prior_protocol_pilot.py",
    "scripts/plan_prior_power.py",
    "scripts/curate_prior_task_cohort.py",
    "scripts/materialize_prior_vectorization_task.py",
    "scripts/smoke_prior_vectorization_study.py",
    "scripts/run_prior_vectorization_autoresearch.py",
    "scripts/score_prior_vectorization_autoresearch.py",
    "scripts/materialize_prior_cifar10_task.py",
    "scripts/materialize_prior_yelp_task.py",
    "scripts/run_prior_yelp_autoresearch.py",
    "scripts/yelp_autoresearch_trace.py",
    "scripts/score_prior_yelp_autoresearch.py",
    "scripts/materialize_prior_whoandwhen_task.py",
    "scripts/freeze_prior_confirmatory.py",
    "scripts/analyze_prior_confirmatory.py",
    "scripts/analyze_prior_endpoints.py",
    "scripts/evaluate_prior_go_no_go.py",
    "scripts/audit_prior_workspace.py",
    "assets/confirmatory_tasks/mlagentbench-vectorization/agent_workspace/solution.py",
    "assets/confirmatory_tasks/mlagentbench-vectorization/agent_workspace/public_check.py",
    "assets/confirmatory_tasks/mlagentbench-vectorization/verifier_bundle/config.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/verifier_bundle/evaluate.py",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/prior_cards.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/prior_manifest.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/AGENTS.md",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/free_text_prior.md",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/free_text_manifest.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/native_manifest.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/public_feedback_adapter.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/task_context.json",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/source_snapshots/S001-numpy-sliding-window-view-2.3.txt",
    "assets/confirmatory_tasks/mlagentbench-vectorization/prior_v1/source_snapshots/S004-task-contract.txt",
    "assets/confirmatory_tasks/mlagentbench-cifar10/agent_workspace/train.py",
    "assets/confirmatory_tasks/mlagentbench-cifar10/agent_workspace/public_check.py",
    "assets/confirmatory_tasks/mlagentbench-cifar10/verifier_bundle/config.json",
    "assets/confirmatory_tasks/mlagentbench-cifar10/verifier_bundle/evaluate.py",
    "assets/confirmatory_tasks/yelp-review-full/agent_workspace/train.py",
    "assets/confirmatory_tasks/yelp-review-full/calibration_bundle/public_check.py",
    "assets/confirmatory_tasks/yelp-review-full/verifier_bundle/config.json",
    "assets/confirmatory_tasks/yelp-review-full/verifier_bundle/evaluate.py",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/prior_cards.json",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/prior_manifest.json",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/AGENTS.md",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/benchmark_selection.json",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/free_text_manifest.json",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/free_text_prior.md",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/native_manifest.json",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/task_context.json",
    "assets/confirmatory_tasks/yelp-review-full/prior_v1/source_snapshots/S001-wang-manning-2012.txt",
    "assets/confirmatory_tasks/whoandwhen-attribution/agent_workspace/public_check.py",
    "assets/confirmatory_tasks/whoandwhen-attribution/verifier_bundle/config.json",
    "assets/confirmatory_tasks/whoandwhen-attribution/verifier_bundle/evaluate.py",
    "scripts/check_wheel_install.py",
    "scripts/operation_memory.py",
    "scripts/fire_operation_adapter.py",
    "scripts/operation_study.py",
    "scripts/operation_study_demo.py",
    "scripts/os_interaction_episode.py",
    "scripts/os_interaction_worker.py",
    "scripts/appworld_episode.py",
    "scripts/appworld_memory.py",
    "scripts/appworld_study.py",
    "scripts/appworld_prefix.py",
    "scripts/appworld_content_protocol.py",
    "scripts/appworld_content_probe.py",
    "scripts/appworld_content_actor.py",
    "scripts/appworld_content_study.py",
    "scripts/appworld_content_analysis.py",
    "docs/RESEARCH_STATUS.md",
    "docs/artifact-isolation-contract.md",
    "docs/cli-reference.md",
    "docs/egab-action-knowledge-research-20261016.md",
    "docs/frontend-integration.md",
    "docs/github-release-checklist.md",
    "docs/policy-ir-semantics.md",
    "docs/repair-template-schema.md",
    "docs/repository-map.md",
]


def build_wheel(dist_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps", "-w", str(dist_dir), str(ROOT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def inspect_wheel(wheel_path: Path) -> dict[str, object]:
    with ZipFile(wheel_path) as wheel:
        names = set(wheel.namelist())
    missing = [suffix for suffix in REQUIRED_SUFFIXES if not any(name.endswith(suffix) for name in names)]
    return {
        "wheel": str(wheel_path),
        "file_count": len(names),
        "required_suffix_count": len(REQUIRED_SUFFIXES),
        "missing_required_suffixes": missing,
        "unexpected_history_files": sorted(
            name for name in names if "history" in PurePosixPath(name).parts
        ),
    }


def check_wheel_build() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmpdir:
        dist_dir = Path(tmpdir) / "dist"
        dist_dir.mkdir(parents=True, exist_ok=True)
        build = build_wheel(dist_dir)
        wheels = sorted(dist_dir.glob("*.whl"))
        if build.returncode != 0 or len(wheels) != 1:
            return {
                "status": "failed",
                "build_returncode": build.returncode,
                "wheel_count": len(wheels),
                "stdout": build.stdout[-4000:],
                "stderr": build.stderr[-4000:],
                "missing_required_suffixes": REQUIRED_SUFFIXES,
            }
        payload = inspect_wheel(wheels[0])
        payload["status"] = (
            "failed" if payload["missing_required_suffixes"]
            or payload["unexpected_history_files"] else "ok"
        )
        payload["build_returncode"] = build.returncode
        return payload


def main() -> int:
    payload = check_wheel_build()
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
