from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_latent_prior_arms import ARMS, generate_latent_prior_arms
from scripts.latent_scientific_prior import validate_latent_scientific_prior
from scripts.task_prior_contracts import atomic_write_json
from test_task_prior_freeze import make_latent_task_prior


def _frozen_package(
    root: Path,
    task_id: str,
    proposition_prefix: str,
    *,
    capped: bool = False,
    property_count: int = 4,
) -> Path:
    package = make_latent_task_prior(root)
    contract = json.loads((package / "task_contract.json").read_text(encoding="utf-8"))
    prior = json.loads((package / "latent_prior.json").read_text(encoding="utf-8"))
    contract["task_id"] = task_id
    prior["task_id"] = task_id
    prior["properties"] = prior["properties"][:property_count]
    prior["property_count"] = len(prior["properties"])
    prior["sampling_eligible_property_count"] = sum(
        bool(row["sampling_eligible"]) for row in prior["properties"]
    )
    prior["prior_readiness"] = (
        "ready" if prior["sampling_eligible_property_count"] else "abstain"
    )
    for index, row in enumerate(prior["properties"], start=1):
        row["proposition"] = f"{proposition_prefix} property {index} is active."
        row["prior_probability"] = 0.45 + 0.1 * index
        row["uncertainty"] = 1.0 - abs(2.0 * row["prior_probability"] - 1.0)
        row["log_evidence"] = float(index)
    if capped:
        prior["properties"][0].update(
            {
                "prior_probability": 0.7,
                "uncapped_prior_probability": 0.85,
                "quality_gate_cap_reasons": ["missing_explicit_counterevidence"],
                "uncertainty": 0.4,
                "log_evidence": 1.5,
            }
        )
    atomic_write_json(package / "task_contract.json", contract)
    atomic_write_json(package / "latent_prior.json", prior)
    freeze_task_prior(package)
    return package


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_refuses_arm_generation_for_an_abstaining_empty_prior(tmp_path: Path) -> None:
    package = _frozen_package(
        tmp_path / "package",
        "target-task",
        "Target",
        property_count=0,
    )

    with pytest.raises(ValueError, match="prior readiness is abstain"):
        generate_latent_prior_arms(package, tmp_path / "arms")

    assert not (tmp_path / "arms").exists()


def test_generates_clean_four_arms_with_identical_retrieval_corpus(tmp_path: Path) -> None:
    correct = _frozen_package(tmp_path / "correct", "target-task", "Target")
    output = tmp_path / "arms"

    manifests = generate_latent_prior_arms(correct, output)

    assert tuple(manifests) == ARMS
    assert not (output / "NATIVE" / "evidence_store.json").exists()
    assert (output / "UNWEIGHTED" / "evidence_store.json").is_file()
    assert (output / "UNWEIGHTED" / "latent_prior.json").is_file()
    assert (output / "CORRECT" / "latent_prior.json").is_file()
    assert (output / "PERMUTED" / "latent_prior.json").is_file()

    for relative in ("evidence_store.json", "sources/S001/parsed.md"):
        assert _sha256(output / "UNWEIGHTED" / relative) == _sha256(
            output / "CORRECT" / relative
        )
        assert _sha256(output / "UNWEIGHTED" / relative) == _sha256(
            output / "PERMUTED" / relative
        )
    for manifest in manifests.values():
        assert manifest["proposal_space"] == "open"
        assert manifest["model_calls_per_round"] == 2
        assert manifest["agent_public_evaluation_budget"] == 3
        assert manifest["online_prior_update"] is False


def test_probability_arms_preserve_semantics_and_change_only_weights(tmp_path: Path) -> None:
    correct = _frozen_package(tmp_path / "correct", "target-task", "Target")
    output = tmp_path / "arms"

    generate_latent_prior_arms(correct, output)

    source = json.loads((correct / "latent_prior.json").read_text(encoding="utf-8"))
    unweighted = json.loads(
        (output / "UNWEIGHTED" / "latent_prior.json").read_text(encoding="utf-8")
    )
    permuted = json.loads(
        (output / "PERMUTED" / "latent_prior.json").read_text(encoding="utf-8")
    )
    assert [row["proposition"] for row in unweighted["properties"]] == [
        row["proposition"] for row in source["properties"]
    ]
    assert [row["prior_probability"] for row in unweighted["properties"]] == [
        0.5
    ] * len(source["properties"])
    source_probabilities = [row["prior_probability"] for row in source["properties"]]
    assert [row["prior_probability"] for row in permuted["properties"]] == (
        source_probabilities[1:] + source_probabilities[:1]
    )


def test_transformed_probability_states_remain_valid_with_quality_caps(
    tmp_path: Path,
) -> None:
    correct = _frozen_package(
        tmp_path / "correct", "target-task", "Target", capped=True
    )
    output = tmp_path / "arms"

    generate_latent_prior_arms(correct, output)

    for arm in ("UNWEIGHTED", "PERMUTED"):
        prior = json.loads(
            (output / arm / "latent_prior.json").read_text(encoding="utf-8")
        )
        assert validate_latent_scientific_prior(prior) == []


def test_legacy_three_argument_call_uses_explicit_output_root(tmp_path: Path) -> None:
    correct = _frozen_package(tmp_path / "correct", "target-task", "Target")
    ignored = _frozen_package(tmp_path / "ignored", "other-task", "Ignored")
    output = tmp_path / "arms"

    manifests = generate_latent_prior_arms(correct, ignored, output)

    assert tuple(manifests) == ARMS
    assert (output / "CORRECT" / "latent_prior.json").is_file()
