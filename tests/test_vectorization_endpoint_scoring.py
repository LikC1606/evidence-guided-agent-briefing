from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from scripts.prior_protocol import read_json, sha256_file, write_json
from scripts.score_prior_vectorization_autoresearch import (
    ANALYSIS_VERSION,
    ARMS,
    ARM_SLUGS,
    OBSERVATIONS_VERSION,
    build_analysis,
    parse_args,
    run,
)


ROOT = Path(__file__).resolve().parents[1]
FREEZE_HASH = "sha256:" + "1" * 64


def fake_evaluator_source() -> str:
    return '''#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--workspace", type=Path, required=True)
parser.add_argument("--config")
parser.add_argument("--environment-lock")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
value = float((args.workspace / "solution.py").read_text().split("=", 1)[1].strip())
payload = {
    "contract_version": "egab.mlagentbench_vectorization_report.v1",
    "status": "ok",
    "valid_endpoint": True,
    "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
    "endpoint_value": value,
    "metric_direction": "lower",
    "errors": [],
}
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(payload) + "\\n", encoding="utf-8")
'''


def build_fixture(tmp_path: Path) -> tuple[Path, Path]:
    search_root = tmp_path / "search"
    materialized_root = tmp_path / "materialized"
    search_root.mkdir()
    values = {
        "NATIVE": 1.20,
        "EVIDENCE_PROSE": 1.10,
        "STATIC_CARDS": 1.00,
        "ADAPTIVE_PRIOR": 0.80,
    }
    run_summary_hashes: dict[str, str] = {}
    artifact_paths: list[Path] = []
    for arm in ARMS:
        arm_root = search_root / "runs" / "repeat-01" / ARM_SLUGS[arm]
        workspace = arm_root / "workspace"
        workspace.mkdir(parents=True)
        candidate = workspace / "solution.py"
        candidate.write_text(f"ENDPOINT = {values[arm]}\n", encoding="utf-8")
        summary = {
            "contract_version": "egab.vectorization_autoresearch_run_summary.v1",
            "status": "complete",
            "freeze_hash": FREEZE_HASH,
            "repeat": 1,
            "arm": arm,
            "proposal_count": 1,
            "final_candidate_id": "candidate-0001",
            "final_public_score": 1.0,
            "final_solution_hash": sha256_file(candidate),
            "endpoint_opened": False,
        }
        summary_path = arm_root / "run_summary.json"
        write_json(summary_path, summary)
        relative_summary = summary_path.relative_to(search_root).as_posix()
        run_summary_hashes[relative_summary] = sha256_file(summary_path)
        artifact_paths.extend([candidate, summary_path])
    plan = {
        "contract_version": "egab.vectorization_autoresearch_search_plan.v1",
        "status": "frozen_before_model_proposals",
        "freeze_hash": FREEZE_HASH,
        "proposal_count": 4,
        "repeats": 1,
        "primary_comparison": "ADAPTIVE_PRIOR - STATIC_CARDS",
        "schedule": [{"repeat": 1, "arm_order": list(ARMS)}],
    }
    plan_path = search_root / "search_plan.json"
    write_json(plan_path, plan)
    artifact_paths.append(plan_path)
    artifact_manifest = {
        "contract_version": "egab.vectorization_autoresearch_artifact_manifest.v1",
        "freeze_hash": FREEZE_HASH,
        "artifact_hashes": {
            path.relative_to(search_root).as_posix(): sha256_file(path)
            for path in artifact_paths
        },
    }
    manifest_path = search_root / "artifact_manifest.json"
    write_json(manifest_path, artifact_manifest)
    completion = {
        "contract_version": "egab.vectorization_autoresearch_search.v1",
        "status": "complete",
        "freeze_hash": FREEZE_HASH,
        "completed_arm_count": 4,
        "expected_arm_count": 4,
        "completed_proposal_count": 4,
        "expected_proposal_count": 4,
        "endpoint_opened": False,
        "run_summary_hashes": run_summary_hashes,
        "artifact_manifest": {
            "path": "artifact_manifest.json",
            "sha256": sha256_file(manifest_path),
            "artifact_count": len(artifact_manifest["artifact_hashes"]),
        },
    }
    write_json(search_root / "search_complete.json", completion)

    verifier = materialized_root / "verifier_bundle"
    verifier.mkdir(parents=True)
    (verifier / "evaluate.py").write_text(fake_evaluator_source(), encoding="utf-8")
    write_json(verifier / "config.json", {"contract_version": "fixture.config.v1"})
    write_json(verifier / "environment_lock.json", {"contract_version": "fixture.environment.v1"})
    verifier_files = ["config.json", "environment_lock.json", "evaluate.py"]
    write_json(
        materialized_root / "materialization_manifest.json",
        {
            "contract_version": "egab.prior_vectorization_materialization.v1",
            "status": "ready",
            "task_identity": {"task_slug": "fixture-vectorization"},
            "environment_lock": {"contract_version": "fixture.environment.v1"},
            "verifier_only_files": [
                {"path": name, "sha256": sha256_file(verifier / name)}
                for name in verifier_files
            ],
        },
    )
    return search_root, materialized_root


def write_analysis_contract(tmp_path: Path, search_root: Path, materialized_root: Path) -> Path:
    contract = tmp_path / "analysis_contract.json"
    payload = {
        "contract_version": "egab.vectorization_endpoint_analysis_contract.v1",
        "study_id": "fixture-vectorization",
        "search_complete_hash": sha256_file(search_root / "search_complete.json"),
        "freeze_hash": FREEZE_HASH,
        "materialization_manifest_hash": sha256_file(
            materialized_root / "materialization_manifest.json"
        ),
        "primary_comparison": "ADAPTIVE_PRIOR - STATIC_CARDS",
        "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
        "metric_direction": "lower",
        "practical_relative_improvement": 0.05,
        "harm_relative_increase": 0.05,
        "alpha": 0.05,
        "minimum_valid_blocks": 1,
        "bootstrap_samples": 10000,
        "frozen_before_endpoint": True,
        "registration_timing": "post_public_search_pre_endpoint",
        "claim_scope": "within_task_endpoint_descriptive",
        "claim_boundary": "Fixture-only within-task endpoint contract.",
    }
    write_json(contract, payload)
    return contract


def test_vectorization_endpoint_audit_and_open_are_separate(tmp_path: Path) -> None:
    search_root, materialized_root = build_fixture(tmp_path)
    audit_output = tmp_path / "audit"
    audit = run(
        parse_args(
            [
                "--search-root",
                str(search_root),
                "--materialized-root",
                str(materialized_root),
                "--output-root",
                str(audit_output),
                "--audit-only",
            ]
        )
    )
    assert audit["ready"] is True
    assert audit["candidate_count"] == 4
    assert audit["endpoint_opened"] is False
    assert not (audit_output / "endpoint_opened.json").exists()

    endpoint_output = tmp_path / "endpoint"
    analysis_contract = write_analysis_contract(
        tmp_path,
        search_root,
        materialized_root,
    )
    opened = run(
        parse_args(
            [
                "--search-root",
                str(search_root),
                "--materialized-root",
                str(materialized_root),
                "--output-root",
                str(endpoint_output),
                "--open",
                "--analysis-contract",
                str(analysis_contract),
            ]
        )
    )
    assert opened["endpoint_opened"] is True
    assert opened["observation_count"] == 4
    assert opened["valid_observation_count"] == 4
    observations = read_json(endpoint_output / "endpoint_observations.json")
    analysis = read_json(endpoint_output / "endpoint_analysis.json")
    assert observations["contract_version"] == OBSERVATIONS_VERSION
    assert analysis["contract_version"] == ANALYSIS_VERSION
    assert analysis["primary"]["mean_relative_delta"] == pytest.approx(-0.2)
    assert analysis["primary"]["recommendation"] == "NO_CLEAR_ENDPOINT_EFFECT"
    Draft202012Validator(
        read_json(ROOT / "schemas" / "vectorization_endpoint_observations.schema.json")
    ).validate(observations)
    Draft202012Validator(
        read_json(ROOT / "schemas" / "vectorization_endpoint_analysis.schema.json")
    ).validate(analysis)
    Draft202012Validator(
        read_json(ROOT / "schemas" / "vectorization_endpoint_analysis_contract.schema.json")
    ).validate(read_json(analysis_contract))


def test_vectorization_endpoint_audit_fails_on_candidate_hash_drift(tmp_path: Path) -> None:
    search_root, materialized_root = build_fixture(tmp_path)
    candidate = search_root / "runs" / "repeat-01" / "native" / "workspace" / "solution.py"
    candidate.write_text("ENDPOINT = 99\n", encoding="utf-8")
    with pytest.raises(ValueError, match="artifact manifest audit failed"):
        run(
            parse_args(
                [
                    "--search-root",
                    str(search_root),
                    "--materialized-root",
                    str(materialized_root),
                    "--output-root",
                    str(tmp_path / "audit"),
                    "--audit-only",
                ]
            )
        )


def test_vectorization_endpoint_primary_analysis_uses_four_arm_pairs() -> None:
    observations = []
    for repeat in range(1, 13):
        for arm, value in {
            "NATIVE": 1.2,
            "EVIDENCE_PROSE": 1.1,
            "STATIC_CARDS": 1.0,
            "ADAPTIVE_PRIOR": 0.8,
        }.items():
            observations.append(
                {
                    "repeat": repeat,
                    "arm": arm,
                    "valid_endpoint": True,
                    "endpoint_value": value,
                }
            )
    analysis = build_analysis(observations, practical=0.05, harm=0.05, alpha=0.05)
    assert analysis["primary"]["valid_block_count"] == 12
    assert analysis["primary"]["wins_left_lower"] == 12
    assert analysis["primary"]["recommendation"] == "ENDPOINT_IMPROVEMENT"
    assert analysis["secondary"]["static_cards_vs_evidence_prose"]["wins_left_lower"] == 12


def test_vectorization_endpoint_open_requires_frozen_analysis_contract(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        parse_args(
            [
                "--search-root",
                str(tmp_path / "search"),
                "--materialized-root",
                str(tmp_path / "materialized"),
                "--output-root",
                str(tmp_path / "endpoint"),
                "--open",
            ]
        )
