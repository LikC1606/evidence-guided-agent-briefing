#!/usr/bin/env python3
"""Build the frozen near-future rate-scale prior for LLM-SRBench CRK."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_llm_srbench_crk_prior import (
    _build_literature_package,
    _load_object,
    _sha256,
)
from scripts.calibrate_llm_srbench_crk_stability_prior import (
    CALIBRATION_CONTRACT,
    PROPERTY_ID,
)
from scripts.egab_lite import generate_egab_lite_arms
from scripts.literature_calibrated_prior import (
    EMPIRICAL_CALIBRATION_SCOPE_CONTRACT,
    LITERATURE_GROUNDING_CONTRACT,
)
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


BUILD_CONTRACT = "egab.llm_srbench_crk_stability_prior_build.v1"
EXPECTED_PROBABILITY_TRUE = 18.0 / 20.0
SOURCE_SPECS: tuple[dict[str, str], ...] = (
    {
        "source_id": "L001",
        "pmcid": "PMC12333429",
        "title": "Adsorption Kinetics: Classical, Fractal, or Fractional?",
        "authors": "Evangelos Bakalis; Francesco Zerbetto",
        "year": "2025",
        "venue": "Langmuir",
        "doi": "10.1021/acs.langmuir.5c01726",
        "url": "https://europepmc.org/articles/PMC12333429",
        "quote": (
            "Kopelman, in his seminal work about fractal reaction kinetics, assumed "
            "that the reaction rate, which was once thought to be constant, has a time "
            "dependence of the form k = k 1 t \u2013h , with 0 \u2264 h \u2264 1 for (t > 1). "
            "This time variation is equivalent to a shrinking of time."
        ),
        "claim": (
            "A recognized non-classical kinetic mechanism uses a nonincreasing "
            "power-law time modulation rather than an unconstrained growing trend."
        ),
    },
)


def _reference_cases(calibration: dict[str, Any]) -> dict[str, Any]:
    cases = []
    for index, row in enumerate(calibration["cases_controller_private"], start=1):
        task_hash = str(row["task_id_sha256"])
        cases.append(
            {
                "case_id": f"R{index:03d}",
                "state": row["state"],
                "source_id": f"PRIVATE-{task_hash[:16]}",
                "source_cluster_id": f"PRIVATE-TASK-{task_hash[:16]}",
                "evidence_id": f"PRIVATE-OUTCOME-{index:03d}",
                "context_match": True,
                "explicit_support": True,
                "locator": {"artifact": "controller-private-calibration-result.json"},
            }
        )
    return {
        "contract_version": "egab.reference_class_cases.v1",
        "task_id": "controller-private-crk-stability-reference-class-v1",
        "evidence_snapshot_sha256": str(calibration["samples_sha256"]),
        "target_context": {
            "domain": "scientific equation discovery for chemical reaction kinetics",
            "inputs": "time and concentration",
            "objective": (
                "near-future extrapolation of concentration change rate under bounded "
                "or decaying non-classical time modulation"
            ),
        },
        "reference_class_rule": (
            "All frozen calibration tasks from the same official LSR-Synth "
            "chem_react generation process, coded by one fixed support-edge diagnostic."
        ),
        "factors": [
            {
                "factor_id": PROPERTY_ID,
                "factor_type": "property",
                "question": (
                    "Over the near-future OOD interval, does median absolute dA_dt remain "
                    "at most 1.5 times its median over the latest 20 percent of observed time?"
                ),
                "state_true": (
                    "The near-future reaction-rate scale is nonexpansive relative to the "
                    "observed support edge."
                ),
                "state_false": (
                    "The near-future reaction-rate scale expands by more than 50 percent "
                    "relative to the observed support edge."
                ),
                "observable_if_true": (
                    "Support-edge continuation predicts median absolute dA_dt no greater "
                    "than 1.5 times the latest-20-percent observed median."
                ),
                "observable_if_false": (
                    "Support-edge continuation predicts median absolute dA_dt greater "
                    "than 1.5 times the latest-20-percent observed median."
                ),
                "scope_conditions": [
                    "The task is drawn from the same frozen reaction-kinetics task family.",
                    "The endpoint is near-future extrapolation beyond observed time support.",
                    "Only task-visible time, concentration, and training observations are used.",
                    "The target expression and target outcomes remain unavailable.",
                ],
                "cases": cases,
            }
        ],
    }


def build_crk_stability_prior(
    *, output_root: Path, calibration_result: Path, source_xml_dir: Path, task_id: str
) -> dict[str, Any]:
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    calibration_path = calibration_result.expanduser().resolve()
    calibration = _load_object(calibration_path)
    if (
        calibration.get("contract_version") != CALIBRATION_CONTRACT
        or calibration.get("status") != "admitted"
    ):
        raise ValueError("CRK stability calibration is not admitted")
    if calibration.get("property_id") != PROPERTY_ID:
        raise ValueError("CRK stability calibration property differs from the freeze")

    output.mkdir(parents=True)
    package = output / "prior_package"
    package.mkdir()
    evidence, locators = _build_literature_package(
        package,
        source_xml_dir.expanduser().resolve(),
        source_specs=SOURCE_SPECS,
        task_relation=(
            "Target-disjoint reaction-kinetics research describing bounded or decaying "
            "time modulation in non-classical kinetics."
        ),
        route_implication=(
            "Stress-test near-future rate-scale stability without prescribing an "
            "equation, operator family, or candidate list."
        ),
    )
    reference = _reference_cases(calibration)
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    if abs(float(factor["probability_true"]) - EXPECTED_PROBABILITY_TRUE) > 1e-12:
        raise ValueError("compiled CRK stability probability differs from the freeze")

    property_definition = reference["factors"][0]
    grounding = {
        "contract_version": LITERATURE_GROUNDING_CONTRACT,
        "task_id": task_id,
        "property_id": PROPERTY_ID,
        "calibration_factor_id": PROPERTY_ID,
        "property": property_definition["question"],
        "state_true": property_definition["state_true"],
        "state_false": property_definition["state_false"],
        "observable_if_true": property_definition["observable_if_true"],
        "observable_if_false": property_definition["observable_if_false"],
        "scope_conditions": property_definition["scope_conditions"],
        "literature_direction": "true",
        "direction_rationale": (
            "The exact passage gives a nonincreasing power-law time coefficient as a "
            "recognized non-classical kinetic mechanism."
        ),
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "source_refs": [
            {
                "source_id": "L001",
                "evidence_id": "LE001",
                "locator": locators["L001"],
                "stance": "supports_true",
            }
        ],
    }
    scope = {
        "contract_version": EMPIRICAL_CALIBRATION_SCOPE_CONTRACT,
        "calibration_id": "llm-srbench-crk-rate-scale-v1",
        "target_task_id": task_id,
        "reference_class_id": "lsr-synth-chem-react-near-future-v1",
        "outcome_kind": "comparable_target_disjoint_task_outcome",
        "target_disjoint": True,
        "frozen_before_target_outcomes": True,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "reference_cases_sha256": canonical_sha256(reference),
        "compiled_prior_sha256": canonical_sha256(compiled),
    }
    atomic_write_json(package / "reference_class_cases.json", reference)
    atomic_write_json(package / "compiled_prior.json", compiled)
    atomic_write_json(package / "literature_grounding.json", grounding)
    atomic_write_json(package / "empirical_calibration_scope.json", scope)
    manifests = generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=output / "arms",
        prior_delivery_mode="direct_probability",
        arms=("NATIVE", "EVIDENCE_ONLY", "LITERATURE_PRIOR"),
        literature_grounding=grounding,
        empirical_calibration_scope=scope,
    )
    report = {
        "contract_version": BUILD_CONTRACT,
        "status": "admitted",
        "task_id": task_id,
        "property_id": PROPERTY_ID,
        "probability_true": factor["probability_true"],
        "matched_true_count": factor["matched_true_count"],
        "matched_false_count": factor["matched_false_count"],
        "source_ids": ["L001"],
        "calibration_result_sha256": _sha256(calibration_path),
        "reference_cases_sha256": canonical_sha256(reference),
        "compiled_prior_sha256": canonical_sha256(compiled),
        "arm_manifest_sha256": {
            arm: canonical_sha256(manifest) for arm, manifest in manifests.items()
        },
        "proposal_space": "open_equation_program",
        "prior_delivery_mode": "direct_probability",
        "online_prior_update": False,
    }
    atomic_write_json(output / "BUILD_REPORT.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calibration-result", type=Path, required=True)
    parser.add_argument("--source-xml-dir", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    args = parser.parse_args(argv)
    report = build_crk_stability_prior(
        output_root=args.output,
        calibration_result=args.calibration_result,
        source_xml_dir=args.source_xml_dir,
        task_id=args.task_id,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
