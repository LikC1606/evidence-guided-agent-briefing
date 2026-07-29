import json
from pathlib import Path

from scripts.task_prior_contracts import (
    atomic_write_json,
    canonical_json_bytes,
    evidence_snapshot_sha256,
    validate_evidence_snapshot,
    validate_prior_compiler_task_contract,
    validate_query_plan,
    validate_soft_prior,
    validate_task_contract,
)


ROOT = Path(__file__).resolve().parents[1]


def valid_task_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_objective": "Improve the fixed benchmark",
        "benchmark": "fixture",
        "primary_metrics": ["score"],
        "secondary_metrics": [],
        "allowed_edits": ["model.py"],
        "forbidden_edits": ["evaluator.py"],
        "budget": "20 rounds",
        "known_baseline": "official baseline",
        "reproduction_target": "match score within tolerance",
        "task_visible_local_files": ["model.py"],
        "source_constraints": ["public sources"],
        "forbidden_inputs": ["current-run endpoints", "hidden evaluator state"],
    }


def test_task_contract_requires_edit_and_leakage_boundaries() -> None:
    contract = valid_task_contract()
    assert validate_task_contract(contract) == []
    assert validate_task_contract(
        {**contract, "fixed_conditions": ["optimizer=dp_svc", "multi_class=crammer_singer"]}
    ) == []
    assert validate_task_contract({**contract, "fixed_conditions": [""]}) == [
        "fixed_conditions must be a list of non-empty strings"
    ]
    assert validate_task_contract({**contract, "forbidden_inputs": []}) == [
        "forbidden_inputs must be a non-empty list"
    ]


def test_task_contract_accepts_only_frozen_shared_prior_context() -> None:
    contract = {
        **valid_task_contract(),
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": "shared_with_all_arms",
            "descriptors": [
                "continuous-time two-population ecological system",
                "both population states are observed",
            ],
            "exchangeability_scope": (
                "Published systems matching these descriptors define the reference class."
            ),
            "excluded_information": [
                "target labels",
                "validation metrics",
                "hidden benchmark identity",
            ],
        },
    }

    assert validate_task_contract(contract) == []
    invalid = {
        **contract,
        "prior_context": {
            **contract["prior_context"],
            "visibility": "treatment_only",
        },
    }
    assert validate_task_contract(invalid) == [
        "prior_context visibility must be shared_with_all_arms"
    ]


def test_prior_compiler_contract_accepts_only_controller_visible_context() -> None:
    contract = {
        **valid_task_contract(),
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": "controller_prior_compilation_only",
            "descriptors": ["six operating conditions and two fault modes"],
            "exchangeability_scope": "Matching run-to-failure prognostics studies.",
            "excluded_information": ["target labels", "validation metrics"],
        },
    }

    assert validate_prior_compiler_task_contract(contract) == []
    assert validate_task_contract(contract) == [
        "prior_context visibility must be shared_with_all_arms"
    ]
    shared = {
        **contract,
        "prior_context": {
            **contract["prior_context"],
            "visibility": "shared_with_all_arms",
        },
    }
    assert validate_prior_compiler_task_contract(shared) == [
        "prior_context visibility must be controller_prior_compilation_only"
    ]


def test_task_contract_rejects_outcome_information_in_prior_context() -> None:
    contract = {
        **valid_task_contract(),
        "prior_context": {
            "timing": "frozen_before_first_attempt",
            "visibility": "shared_with_all_arms",
            "descriptors": ["validation residuals show a heavy tail"],
            "exchangeability_scope": "Tasks with matching pre-outcome configuration.",
            "excluded_information": ["target labels"],
        },
    }

    assert validate_task_contract(contract) == [
        "prior_context descriptors and exchangeability_scope contain forbidden outcome information: residuals"
    ]


def test_query_plan_requires_each_approved_bucket_once() -> None:
    buckets = ["benchmark", "baseline", "method", "implementation", "failure", "recent"]
    plan = {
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
    assert validate_query_plan(plan) == []
    assert validate_query_plan({**plan, "queries": plan["queries"][:-1]}) == [
        "query buckets must equal benchmark, baseline, method, implementation, failure, recent"
    ]


def test_evidence_id_is_canonical_and_quote_is_required_for_fact() -> None:
    payload = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": [{"source_id": "S001", "status": "retained", "sha256": "a" * 64}],
        "evidence": [
            {
                "evidence_id": "E-001",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "Measured claim",
                "quote": "Exact source text",
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 0,
                    "character_end": 17,
                },
                "task_relation": "Direct task match",
                "route_implication": "Test a bounded route",
                "limitations": [],
                "confidence": "high",
                "review_status": "accepted",
            }
        ],
    }
    assert validate_evidence_snapshot(payload) == []
    broken = {**payload, "evidence": [{**payload["evidence"][0], "quote": ""}]}
    assert "fact E-001 requires quote" in validate_evidence_snapshot(broken)


def test_soft_prior_requires_advisory_routes() -> None:
    prior = {
        "contract_version": "egab.soft_prior.v1",
        "task_objective": "Improve the fixed benchmark",
        "task_contract": valid_task_contract(),
        "evidence_snapshot_sha256": "b" * 64,
        "routes": [
            {
                "route_id": "R1",
                "role": "candidate",
                "title": "Bounded test",
                "hypothesis": "The change improves the primary metric.",
                "mechanism": "A testable mechanism.",
                "evidence_ids": ["E-001"],
                "assumptions": ["The edit surface exists."],
                "first_experiment": {
                    "change": "One change",
                    "fixed_conditions": ["seed"],
                    "metrics": ["score"],
                },
                "success_signal": "Score improves.",
                "failure_signal": "Score does not improve.",
                "pivot": "Try R2.",
                "estimated_cost": "low",
                "confidence": "medium",
                "advisory": True,
                "priority": 1,
            }
        ],
        "uncertainties": [],
    }
    assert validate_soft_prior(prior, accepted_evidence_ids={"E-001"}) == []
    prior["routes"][0]["advisory"] = False
    assert "route R1 must be advisory" in validate_soft_prior(prior, {"E-001"})


def test_snapshot_hash_is_order_independent_for_object_keys() -> None:
    left = {"sources": [{"source_id": "S1"}], "evidence": [{"evidence_id": "E1"}]}
    right = {"evidence": [{"evidence_id": "E1"}], "sources": [{"source_id": "S1"}]}
    assert canonical_json_bytes(left) == canonical_json_bytes(right)
    assert evidence_snapshot_sha256(left) == evidence_snapshot_sha256(right)


def test_atomic_write_json_uses_canonical_content(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "payload.json"
    atomic_write_json(target, {"b": 2, "a": 1})
    assert target.read_bytes() == b'{"a":1,"b":2}\n'
    assert not (target.parent / ".payload.json.tmp").exists()


def test_task_prior_schemas_are_valid_json_with_expected_contracts() -> None:
    expected = {
        "task_prior_task_contract.schema.json": "egab.task_prior_task_contract.v1",
        "task_prior_queries.schema.json": "egab.task_prior_queries.v1",
        "task_prior_evidence.schema.json": "egab.task_prior_evidence.v1",
        "soft_prior.schema.json": "egab.soft_prior.v1",
        "task_prior_manifest.schema.json": "egab.task_prior_manifest.v1",
        "prior_use_trace.schema.json": "egab.prior_use_trace.v2",
    }
    for name, contract in expected.items():
        schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["properties"]["contract_version"]["const"] == contract
