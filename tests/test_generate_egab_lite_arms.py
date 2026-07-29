from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_egab_lite_arms import ARMS, generate_egab_lite_arms
from scripts.task_prior_contracts import atomic_write_json
from test_task_prior_freeze import make_latent_task_prior


def _package(root: Path, *, property_count: int = 3) -> Path:
    package = make_latent_task_prior(root)
    prior_path = package / "latent_prior.json"
    prior = json.loads(prior_path.read_text(encoding="utf-8"))
    prior["properties"] = prior["properties"][:property_count]
    for row in prior["properties"]:
        source_locator = dict(row["source_locators"][0])
        source_locator["evidence_id"] = f"{row['property_id']}-COUNTER"
        row["evidence_ids"].append(source_locator["evidence_id"])
        row["counterevidence_ids"] = [source_locator["evidence_id"]]
        row["source_locators"].append(source_locator)
    prior["property_count"] = len(prior["properties"])
    prior["sampling_eligible_property_count"] = sum(
        bool(row["sampling_eligible"]) for row in prior["properties"]
    )
    prior["prior_readiness"] = (
        "ready" if prior["sampling_eligible_property_count"] else "abstain"
    )
    atomic_write_json(prior_path, prior)
    freeze_task_prior(package)
    return package


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_generates_two_arms_with_identical_evidence_and_treatment_only_prior(
    tmp_path: Path,
) -> None:
    package = _package(tmp_path / "package")
    output = tmp_path / "arms"

    manifests = generate_egab_lite_arms(package, output)

    assert tuple(manifests) == ARMS
    for relative in ("evidence_store.json", "sources/S001/parsed.md"):
        assert _sha256(output / "EVIDENCE_ONLY" / relative) == _sha256(
            output / "EGAB_LITE" / relative
        )
    assert not (output / "EVIDENCE_ONLY" / "latent_prior.json").exists()
    assert (output / "EGAB_LITE" / "latent_prior.json").is_file()
    assert manifests["EVIDENCE_ONLY"]["prior_enabled"] is False
    assert manifests["EGAB_LITE"]["prior_enabled"] is True
    assert manifests["EVIDENCE_ONLY"]["exposed_property_count"] == 0
    assert manifests["EVIDENCE_ONLY"]["exposed_property_ids"] == []
    assert manifests["EVIDENCE_ONLY"]["minimum_probability_distance"] is None
    assert manifests["EGAB_LITE"]["exposed_property_count"] == 3
    assert manifests["EGAB_LITE"]["minimum_probability_distance"] == 0.1
    assert manifests["EGAB_LITE"]["exposed_property_ids"] == [
        "Z001",
        "Z002",
        "Z003",
    ]
    assert manifests["EVIDENCE_ONLY"]["source_corpus_sha256"] == manifests[
        "EGAB_LITE"
    ]["source_corpus_sha256"]


def test_rejects_a_startup_card_with_more_than_three_eligible_properties(tmp_path: Path) -> None:
    package = _package(tmp_path / "package", property_count=4)

    with pytest.raises(ValueError, match="exceeds three eligible properties"):
        generate_egab_lite_arms(package, tmp_path / "arms")


def test_refuses_treatment_generation_for_an_abstaining_empty_prior(
    tmp_path: Path,
) -> None:
    package = _package(tmp_path / "package", property_count=0)

    with pytest.raises(ValueError, match="prior readiness is abstain"):
        generate_egab_lite_arms(package, tmp_path / "arms")

    assert not (tmp_path / "arms").exists()
