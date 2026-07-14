from __future__ import annotations

import copy
import importlib

import pytest


def hypothesis(hypothesis_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": hypothesis_id,
        "origin": "native_unlinked",
        "statement": f"Test mechanism {hypothesis_id}.",
        "family": f"family-{hypothesis_id}",
        "primary_claim_id": None,
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only one mechanism changes.",
    }


def native_payload() -> dict[str, object]:
    return {
        "contract_version": "egab.native_hypotheses.v2",
        "task_id": "fixture-task",
        "round": 1,
        "hypotheses": [hypothesis("H001"), hypothesis("H002"), hypothesis("H003")],
        "native_scores": [
            {"hypothesis_id": "H001", "score": 0.70},
            {"hypothesis_id": "H002", "score": 0.65},
            {"hypothesis_id": "H003", "score": 0.40},
        ],
    }


def prior_payload(module, native: dict[str, object]) -> dict[str, object]:
    return {
        "contract_version": "egab.prior_scores.v1",
        "task_id": "fixture-task",
        "round": 1,
        "candidate_set_sha256": module.candidate_set_sha256(native),
        "scores": [
            {"hypothesis_id": "H001", "prior_score": -0.25, "evidence_ids": ["E001"]},
            {"hypothesis_id": "H002", "prior_score": 0.50, "evidence_ids": ["E002"]},
            {"hypothesis_id": "H003", "prior_score": 0.00, "evidence_ids": []},
        ],
    }


def test_egab_reweights_without_changing_native_candidates() -> None:
    module = importlib.import_module("scripts.prior_reranking")
    native = native_payload()
    frozen = copy.deepcopy(native)

    selected, selection = module.rerank_native_candidates(
        native, prior_payload(module, native), arm="STATIC_EGAB"
    )

    assert native == frozen
    assert selected == native["hypotheses"][1]
    assert selection == {
        "contract_version": "egab.prior_selection.v1",
        "task_id": "fixture-task",
        "round": 1,
        "arm": "STATIC_EGAB",
        "candidate_set_sha256": module.candidate_set_sha256(native),
        "prior_weight": 0.2,
        "selected_hypothesis_id": "H002",
        "native_score": 0.65,
        "prior_score": 0.5,
        "final_score": 0.75,
        "native_rank_changed": True,
    }


def test_native_arm_uses_same_candidates_with_zero_prior() -> None:
    module = importlib.import_module("scripts.prior_reranking")
    native = native_payload()
    neutral = prior_payload(module, native)
    neutral["scores"] = [
        {"hypothesis_id": row["hypothesis_id"], "prior_score": 0.0, "evidence_ids": []}
        for row in native["native_scores"]
    ]

    selected, selection = module.rerank_native_candidates(
        native, neutral, arm="NATIVE"
    )

    assert selected == native["hypotheses"][0]
    assert selection["native_rank_changed"] is False
    assert selection["final_score"] == 0.7


def test_prior_scores_cannot_add_or_remove_candidates() -> None:
    module = importlib.import_module("scripts.prior_reranking")
    native = native_payload()
    prior = prior_payload(module, native)
    prior["scores"][2]["hypothesis_id"] = "H999"

    with pytest.raises(ValueError, match="exactly match native candidates"):
        module.rerank_native_candidates(native, prior, arm="STATIC_EGAB")


def test_native_arm_rejects_nonzero_prior_signal() -> None:
    module = importlib.import_module("scripts.prior_reranking")
    native = native_payload()

    with pytest.raises(ValueError, match="zero prior scores"):
        module.rerank_native_candidates(
            native, prior_payload(module, native), arm="NATIVE"
        )


@pytest.mark.parametrize("invalid_score", [-1.01, 1.01, float("nan")])
def test_prior_signal_is_bounded(invalid_score: float) -> None:
    module = importlib.import_module("scripts.prior_reranking")
    native = native_payload()
    prior = prior_payload(module, native)
    prior["scores"][0]["prior_score"] = invalid_score

    with pytest.raises(ValueError, match=r"prior_score must be finite and in \[-1, 1\]"):
        module.rerank_native_candidates(native, prior, arm="STATIC_EGAB")
