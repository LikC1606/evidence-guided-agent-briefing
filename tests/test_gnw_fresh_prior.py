import copy

from scripts.build_gnw_fresh_prior import FACTOR_ID, TASK_ID, retarget_reference_class


def test_retarget_reference_class_changes_task_and_factor_without_mutating_source() -> None:
    source = {
        "task_id": "old-task",
        "evidence_snapshot_sha256": "0" * 64,
        "target_context": {},
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "old",
                "state_true": "old true",
                "state_false": "old false",
                "scope_conditions": ["old scope"],
                "cases": [],
            }
        ],
    }
    original = copy.deepcopy(source)
    evidence = {"contract_version": "fixture", "sources": [], "evidence": []}
    protocol = {
        "prior": {
            "factor_type": "mechanism",
            "state_true": "new true",
            "state_false": "new false",
            "scope_conditions": ["new scope"],
        }
    }

    result = retarget_reference_class(source, evidence=evidence, protocol=protocol)

    assert source == original
    assert result["task_id"] == TASK_ID
    assert result["factors"][0]["factor_id"] == FACTOR_ID
    assert result["factors"][0]["state_true"] == "new true"
    assert result["factors"][0]["scope_conditions"] == ["new scope"]
