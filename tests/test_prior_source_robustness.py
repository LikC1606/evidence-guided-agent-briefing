from __future__ import annotations

import json
import math
from pathlib import Path

from scripts.fixed_task_prior import build_task_start_prior
from scripts.latent_scientific_prior import compile_latent_scientific_prior
from scripts.prior_source_robustness import (
    compile_prior_source_robustness,
    neutralize_fragile_factors,
)
from test_task_prior_freeze import make_latent_task_prior
from test_latent_scientific_prior import candidate, evidence, task_contract


def test_empty_prior_robustness_report_abstains_without_factors() -> None:
    latent = compile_latent_scientific_prior(
        task_contract(), evidence(), candidate(0)
    )

    report = compile_prior_source_robustness(latent)

    assert report["status"] == "abstain"
    assert report["factor_count"] == 0
    assert report["robust_factor_ids"] == []
    assert report["fragile_factor_ids"] == []
    assert report["factors"] == []


def test_leave_one_source_out_marks_single_source_factors_fragile(
    tmp_path: Path,
) -> None:
    package = make_latent_task_prior(tmp_path / "package")
    latent = json.loads((package / "latent_prior.json").read_text(encoding="utf-8"))

    report = compile_prior_source_robustness(latent)
    projected = build_task_start_prior(latent, probability_mode="literature")
    neutral = neutralize_fragile_factors(projected, report)

    assert report["status"] == "abstain"
    assert len(report["fragile_factor_ids"]) == 4
    assert all(row["probability_true"] == 0.5 for row in neutral["factors"])
    assert neutral["prior_readiness"] == "abstain"


def test_source_diverse_sign_stable_factor_remains_informative(
    tmp_path: Path,
) -> None:
    package = make_latent_task_prior(tmp_path / "package")
    latent = json.loads((package / "latent_prior.json").read_text(encoding="utf-8"))
    for factor in latent["properties"]:
        contribution = dict(factor["source_contributions"][0])
        contribution["source_id"] = "S002"
        contribution["evidence_ids"] = ["E-002"]
        contribution["log_evidence_contribution"] = 0.8
        factor["source_contributions"].append(contribution)
        factor["source_ids"].append("S002")
        factor["evidence_ids"].append("E-002")
        factor["source_locators"].append(
            {
                "source_id": "S002",
                "evidence_id": "E-002",
                "path": "sources/S002/parsed.md",
                "locator": "characters 0:18",
            }
        )
        factor["independent_source_count"] = 2
        factor["sampling_eligible"] = True
        factor["log_evidence"] += 0.8
        probability = 1.0 / (1.0 + math.exp(-factor["log_evidence"]))
        factor["prior_probability"] = probability
        factor["uncapped_prior_probability"] = probability
        factor["uncertainty"] = 1.0 - abs(2.0 * probability - 1.0)
    latent["sampling_eligible_property_count"] = 4
    latent["prior_readiness"] = "ready"

    report = compile_prior_source_robustness(latent)

    assert report["status"] == "ready"
    assert report["fragile_factor_ids"] == []


def test_neutralization_recomputes_readiness_with_the_factor_contract(
    tmp_path: Path,
) -> None:
    package = make_latent_task_prior(tmp_path / "package")
    latent = json.loads((package / "latent_prior.json").read_text(encoding="utf-8"))
    projected = build_task_start_prior(latent, probability_mode="literature")
    projected["factors"][0]["probability_true"] = 0.7
    projected["factors"][0]["probability_false"] = 0.3
    projected["factors"][0]["informative"] = True
    report = {
        "contract_version": "egab.prior_source_robustness.v1",
        "task_id": projected["task_id"],
        "fragile_factor_ids": [row["factor_id"] for row in projected["factors"][1:]],
    }

    neutral = neutralize_fragile_factors(projected, report)

    assert neutral["informative_factor_count"] == 1
    assert neutral["prior_readiness"] == "ready"
