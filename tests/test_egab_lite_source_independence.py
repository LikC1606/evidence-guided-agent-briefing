from __future__ import annotations

from scripts.egab_lite_source_independence import (
    build_lite_source_independence_audit,
)


def _reference_cases() -> dict[str, object]:
    return {
        "contract_version": "egab.reference_class_cases.v1",
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": "a" * 64,
        "target_context": {"domain": "fixture"},
        "reference_class_rule": "Task-relevant external studies.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "property",
                "question": "Does the structural property hold?",
                "state_true": "The property holds.",
                "state_false": "The property does not hold.",
                "observable_if_true": "The diagnostic is positive.",
                "observable_if_false": "The diagnostic is negative.",
                "scope_conditions": ["Same scientific regime."],
                "cases": [
                    {
                        "case_id": f"C{index:03d}",
                        "state": "true" if index < 4 else "false",
                        "source_id": f"S{index:03d}",
                        "source_cluster_id": f"cluster-{index}",
                        "evidence_id": f"E{index:03d}",
                        "context_match": True,
                        "explicit_support": True,
                        "locator": {"artifact": "parsed.md"},
                    }
                    for index in range(1, 6)
                ],
            }
        ],
    }


def _manifest() -> dict[str, object]:
    return {
        "contract_version": "egab.source_family_manifest.v1",
        "task_id": "fixture-task",
        "evidence_scope": "external_task_relevant",
        "target_source_ids": ["TARGET"],
        "sources": [
            {
                "source_id": f"S{index:03d}",
                "source_cluster_id": f"cluster-{index}",
                "source_family_id": f"family-{index}",
                "external_task_relevant": True,
            }
            for index in range(1, 6)
        ],
    }


def test_admits_one_statistical_cluster_per_external_source_family() -> None:
    audit = build_lite_source_independence_audit(
        reference_cases=_reference_cases(),
        source_family_manifest=_manifest(),
    )

    assert audit["contract_version"] == "egab.source_independence_audit.v1"
    assert audit["independent_source_family_count"] == 5
    assert audit["counted_source_cluster_count"] == 5
    assert audit["source_clusters_are_independent_families"] is True
    assert audit["target_leakage_detected"] is False
    assert audit["positive_efficacy_eligible"] is True
    assert audit["reason_codes"] == []


def test_rejects_pseudoreplicated_clusters_from_one_generator_family() -> None:
    manifest = _manifest()
    for row in manifest["sources"]:
        row["source_family_id"] = "one-benchmark-generator"

    audit = build_lite_source_independence_audit(
        reference_cases=_reference_cases(),
        source_family_manifest=manifest,
    )

    assert audit["independent_source_family_count"] == 1
    assert audit["source_clusters_are_independent_families"] is False
    assert audit["positive_efficacy_eligible"] is False
    assert audit["reason_codes"] == [
        "insufficient_independent_source_families",
        "source_clusters_are_not_independent_source_families",
    ]


def test_rejects_target_source_leakage() -> None:
    manifest = _manifest()
    manifest["target_source_ids"] = ["S002"]

    audit = build_lite_source_independence_audit(
        reference_cases=_reference_cases(),
        source_family_manifest=manifest,
    )

    assert audit["target_leakage_detected"] is True
    assert audit["positive_efficacy_eligible"] is False
    assert audit["reason_codes"] == ["target_source_leakage_detected"]
