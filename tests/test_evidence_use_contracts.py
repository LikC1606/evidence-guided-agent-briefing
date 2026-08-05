from scripts.evidence_use_contracts import (
    OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
    validate_scientific_hypothesis,
)


def test_operational_hypothesis_freezes_the_prior_to_implementation_bridge() -> None:
    hypothesis = {
        "contract_version": OPERATIONAL_SCIENTIFIC_HYPOTHESIS_CONTRACT,
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "H001",
        "statement": "Target-wise nonlinear source contribution improves AUPRC.",
        "mechanism": "Conditional response structure separates directed effects.",
        "operationalization": {
            "estimator_family": "target-wise nonlinear predictive model",
            "source_attribution_operator": "direct per-source predictive contribution",
            "direction_mapping": "fit each target separately and map predictor contribution to source-to-target score",
            "implementation_invariants": [
                "condition on all competing measured predictors",
                "emit one finite score for every directed non-self pair",
            ],
        },
        "predicted_direction": "increase",
        "metric_key": "auprc",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only the directed scoring operator changes.",
    }

    assert validate_scientific_hypothesis(
        hypothesis,
        task_id="fixture-task",
        round_index=1,
        allowed_edit_surface=["method.py"],
        require_operationalization=True,
    ) == []


def test_operational_arm_rejects_a_legacy_descriptive_hypothesis() -> None:
    legacy = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "H001",
        "statement": "A nonlinear model may improve AUPRC.",
        "mechanism": "Nonlinearity may capture directed effects.",
        "predicted_direction": "increase",
        "metric_key": "auprc",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only the model family changes.",
    }

    errors = validate_scientific_hypothesis(
        legacy,
        task_id="fixture-task",
        round_index=1,
        allowed_edit_surface=["method.py"],
        require_operationalization=True,
    )

    assert "scientific hypothesis requires operationalization" in errors
