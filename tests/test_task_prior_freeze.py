import hashlib
import json
from pathlib import Path

import pytest

from scripts.compile_soft_prior import (
    compile_bayesian_prior,
    compile_soft_prior,
    compile_theory_aligned_prior,
    render_prior_markdown,
)
from scripts.freeze_task_prior import freeze_task_prior, verify_task_prior


def task_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_objective": "Improve score",
        "benchmark": "fixture",
        "primary_metrics": ["score"],
        "secondary_metrics": [],
        "allowed_edits": ["model.py"],
        "forbidden_edits": ["evaluator.py"],
        "budget": "fixed",
        "known_baseline": "official baseline",
        "reproduction_target": "match within tolerance",
        "task_visible_local_files": ["model.py"],
        "source_constraints": ["public sources"],
        "forbidden_inputs": ["current-run endpoints", "hidden evaluator state"],
    }


def route() -> dict[str, object]:
    return {
        "route_id": "R1",
        "role": "baseline",
        "title": "Reproduce baseline",
        "priority": 1,
        "hypothesis": "The baseline is reproducible.",
        "mechanism": "Use the official setup.",
        "evidence_ids": ["E-001"],
        "assumptions": ["The code runs."],
        "first_experiment": {
            "change": "Run baseline",
            "fixed_conditions": ["seed"],
            "metrics": ["score"],
        },
        "success_signal": "Score matches tolerance.",
        "failure_signal": "Score misses tolerance.",
        "pivot": "Inspect implementation differences.",
        "estimated_cost": "low",
        "confidence": "high",
        "advisory": True,
    }


def make_task_prior(root: Path) -> Path:
    source = root / "sources" / "S001"
    source.mkdir(parents=True)
    parsed = source / "parsed.md"
    parsed.write_text("Exact source text.\n", encoding="utf-8")
    source_hash = hashlib.sha256(parsed.read_bytes()).hexdigest()
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": "S001",
                "status": "retained",
                "artifact": "parsed.md",
                "sha256": source_hash,
                "acquisition_kind": "page",
            }
        ),
        encoding="utf-8",
    )
    contract = task_contract()
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": [
            {
                "source_id": "S001",
                "status": "retained",
                "artifact": "parsed.md",
                "sha256": source_hash,
                "acquisition_kind": "page",
            }
        ],
        "evidence": [
            {
                "evidence_id": "E-001",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "Exact claim",
                "quote": "Exact source text.",
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 0,
                    "character_end": 18,
                },
                "task_relation": "Direct",
                "route_implication": "Run baseline",
                "limitations": [],
                "confidence": "high",
                "review_status": "accepted",
            }
        ],
    }
    prior = compile_soft_prior(
        contract,
        evidence,
        {"routes": [route()], "uncertainties": []},
    )
    search = root / "search"
    search.mkdir()
    buckets = ["benchmark", "baseline", "method", "implementation", "failure", "recent"]
    queries = {
        "contract_version": "egab.task_prior_queries.v1",
        "queries": [
            {
                "query_id": f"Q{index}",
                "bucket": bucket,
                "query": f"fixture {bucket}",
                "success_signal": f"Find {bucket}",
            }
            for index, bucket in enumerate(buckets, start=1)
        ],
    }
    (root / "task_contract.json").write_text(json.dumps(contract), encoding="utf-8")
    (search / "queries.json").write_text(json.dumps(queries), encoding="utf-8")
    (search / "candidates.json").write_text("[]\n", encoding="utf-8")
    (search / "retrieval_log.jsonl").write_text("", encoding="utf-8")
    (root / "evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
    (root / "prior.json").write_text(json.dumps(prior), encoding="utf-8")
    (root / "prior.md").write_text(render_prior_markdown(prior, evidence), encoding="utf-8")
    return root


def make_bayesian_task_prior(root: Path, *, theory_aligned: bool = False) -> Path:
    root = make_task_prior(root)
    contract = json.loads((root / "task_contract.json").read_text(encoding="utf-8"))
    evidence = json.loads((root / "evidence.json").read_text(encoding="utf-8"))
    second_evidence = {**evidence["evidence"][0], "evidence_id": "E-002"}
    evidence["evidence"].append(second_evidence)
    candidate_routes = []
    for route_id, evidence_id, role in (
        ("R1", "E-001", "candidate"),
        ("R2", "E-002", "fallback"),
    ):
        candidate_routes.append(
            {
                **route(),
                "route_id": route_id,
                "role": role,
                "title": f"Route {route_id}",
                "priority": len(candidate_routes) + 1,
                "evidence_ids": [evidence_id],
            }
        )
    assessments = [
        {
            "evidence_id": evidence_id,
            "route_id": route_id,
            "task_relevance": 1.0,
            "source_reliability": 1.0,
            "applicability": 1.0,
            "directional_support": direction,
        }
        for route_id, evidence_id, direction in (
            ("R1", "E-001", 1.0),
            ("R2", "E-002", 0.25),
        )
    ]
    compiler = compile_theory_aligned_prior if theory_aligned else compile_bayesian_prior
    prior = compiler(
        contract,
        evidence,
        {
            "routes": candidate_routes,
            "route_evidence_assessments": assessments,
            "uncertainties": [],
        },
    )
    (root / "evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
    (root / "prior.json").write_text(json.dumps(prior), encoding="utf-8")
    (root / "prior.md").write_text(render_prior_markdown(prior, evidence), encoding="utf-8")
    return root


def test_manifest_covers_every_other_package_file_and_not_itself(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")

    manifest = freeze_task_prior(task_prior)

    declared = {row["path"] for row in manifest["files"]}
    actual = {
        path.relative_to(task_prior).as_posix()
        for path in task_prior.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    }
    assert declared == actual
    assert "manifest.json" not in declared


def test_freeze_accepts_bayesian_prior_and_deterministic_markdown(tmp_path: Path) -> None:
    task_prior = make_bayesian_task_prior(tmp_path / "task_prior")

    manifest = freeze_task_prior(task_prior)
    report = verify_task_prior(task_prior)

    assert manifest["contract_version"] == "egab.task_prior_manifest.v1"
    assert report["status"] == "ok"
    assert verify_task_prior(task_prior)["status"] == "ok"


def test_freeze_accepts_theory_aligned_prior_and_binds_evidence_hash(tmp_path: Path) -> None:
    task_prior = make_bayesian_task_prior(
        tmp_path / "task_prior", theory_aligned=True
    )

    manifest = freeze_task_prior(task_prior)
    prior = json.loads((task_prior / "prior.json").read_text(encoding="utf-8"))

    assert prior["contract_version"] == "egab.bayesian_prior.v2"
    assert manifest["evidence_snapshot_sha256"] == prior["evidence_snapshot_sha256"]
    assert verify_task_prior(task_prior)["status"] == "ok"


def test_verification_rejects_changed_frozen_file(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)
    (task_prior / "sources" / "S001" / "parsed.md").write_text("Changed.\n", encoding="utf-8")

    report = verify_task_prior(task_prior)

    assert report["status"] == "failed"
    assert report["violation_codes"] == ["manifest_hash_mismatch"]


def test_freeze_refuses_to_replace_existing_manifest_without_override(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)
    with pytest.raises(FileExistsError, match="manifest already exists"):
        freeze_task_prior(task_prior)
