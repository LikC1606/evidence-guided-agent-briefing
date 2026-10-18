#!/usr/bin/env python3
"""Build the EGAB wheel and verify release-critical data files are included."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SUFFIXES = [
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
    "docs/appworld-prefix-study-20261016.md",
    "docs/appworld-candidate-screen-20261016.md",
    "docs/appworld-candidate-baselines-20261016.md",
    "docs/appworld-bulk-state-20261017.md",
    "docs/appworld-bulk-target-baselines-20261017.md",
    "docs/appworld-content-protocol-20261017.md",
    "docs/appworld-content-study-20261017.md",
    "docs/appworld-next-candidate-screen-20261017.md",
    "docs/appworld-existing-trajectory-audit-20261017.md",
    "docs/experience-next-direction-20261017.md",
    "docs/os-interaction-episode.md",
    "docs/os-source-discovery-20261017.md",
    "docs/os-source-discovery-v2-20261017.md",
    "docs/os-public-diagnostics-20261017.md",
    "docs/os-294-format-diagnostics-20261017.md",
    "docs/os-source-recovery-20261017.md",
    "docs/os-independent-source-audit-20261017.md",
    "docs/os-provider-stream-diagnostics-20261017.md",
    "docs/os48-technical-rebuild-20261017.md",
    "docs/swe-source-preparation-20261017.md",
    "docs/swe-public-resources-20261018.md",
    "docs/swe-native-preflight-20261018.md",
    "docs/swe-image-state-diagnostics-20261018.md",
    "docs/swe-native-initialization-20261018.md",
    "docs/appworld-study-20261016.md",
    "docs/appworld-readiness-20261016.md",
    "docs/appworld-baseline-20261016.md",
    "examples/operation-memory/trace.json",
    "examples/operation-memory/drafts.json",
    "examples/operation-memory/state.json",
    "examples/operation-memory/study-config.json",
    "examples/operation-memory/study-tasks.json",
    "docs/confirmatory-protocol-v1.md",
    "docs/yelp-autoresearch-pilot-v2.md",
    "docs/yelp-autoresearch-v3-preregistration.md",
    "docs/yelp-autoresearch-pilot-v3.md",
    "docs/vectorization-autoresearch-preregistration.md",
    "docs/vectorization-autoresearch-infrastructure-pilots.md",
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
        payload["status"] = "ok" if not payload["missing_required_suffixes"] else "failed"
        payload["build_returncode"] = build.returncode
        return payload


def main() -> int:
    payload = check_wheel_build()
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
