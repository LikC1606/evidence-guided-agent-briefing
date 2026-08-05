#!/usr/bin/env python3
"""Build the frozen literature-calibrated LLM-SRBench MatSci prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_llm_srbench_crk_prior import _load_object, _sha256
from scripts.calibrate_llm_srbench_matsci_prior import (
    CALIBRATION_CONTRACT,
    PROPERTY_ID,
)
from scripts.egab_lite import generate_egab_lite_arms
from scripts.literature_calibrated_prior import (
    EMPIRICAL_CALIBRATION_SCOPE_CONTRACT,
    LITERATURE_GROUNDING_CONTRACT,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.prior_usability_gate import (
    USABILITY_GATE_CONTRACT,
    agent_observable_errors,
)
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


BUILD_CONTRACT = "egab.llm_srbench_matsci_prior_build.v2"
EXPECTED_PROBABILITY_TRUE = 11.0 / 14.0
SOURCE_SPECS: tuple[dict[str, str], ...] = (
    {
        "source_id": "L001",
        "source_key": "Priest2022",
        "title": (
            "A modified Johnson-Cook constitutive model for improved thermal "
            "softening prediction of machining simulations in C45 steel"
        ),
        "authors": (
            "Joshua D. Priest; Hassan Ghadbeigi; Sabino Ayvar-Soberanis; "
            "Anders Liljerehn; Matthew Way"
        ),
        "year": "2022",
        "venue": "Procedia CIRP",
        "doi": "10.1016/j.procir.2022.03.022",
        "url": "https://eprints.whiterose.ac.uk/188196/",
        "quote": (
            "The original JC model has a poor fit with the experimental flow stress "
            "data, shown in Fig. 5, as it does not capture the significant increase "
            "in the thermal softening and strain rate sensitivity"
        ),
        "claim": (
            "Measured flow stress can contain consequential non-linear thermal "
            "softening and strain sensitivity that a simpler constitutive response misses."
        ),
    },
)


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _build_literature_package(
    root: Path, source_dir: Path
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    locators: dict[str, dict[str, Any]] = {}
    for index, spec in enumerate(SOURCE_SPECS, start=1):
        source_id = spec["source_id"]
        text_source = source_dir / f"{spec['source_key']}_plain.txt"
        pdf_source = source_dir / f"{spec['source_key']}.pdf"
        if not text_source.is_file() or not pdf_source.is_file():
            raise FileNotFoundError(text_source if not text_source.is_file() else pdf_source)
        source_root = root / "sources" / source_id
        source_root.mkdir(parents=True)
        shutil.copy2(pdf_source, source_root / "article.pdf")
        parsed_text = _normalise(text_source.read_text(encoding="utf-8")) + "\n"
        parsed = source_root / "parsed.md"
        parsed.write_text(parsed_text, encoding="utf-8", newline="\n")
        quote = spec["quote"]
        start = parsed_text.find(quote)
        if start < 0:
            raise ValueError(f"exact quote not found in {spec['source_key']}")
        locator = {
            "artifact": "parsed.md",
            "character_start": start,
            "character_end": start + len(quote),
        }
        locators[source_id] = locator
        source = {
            "source_id": source_id,
            "status": "retained",
            "title": spec["title"],
            "url": spec["url"],
            "doi": spec["doi"],
            "authors": spec["authors"],
            "year": int(spec["year"]),
            "venue": spec["venue"],
            "full_text_status": "open_pdf",
            "acquisition_kind": "repository_exact_passage",
            "parsed_artifact": "parsed.md",
            "sha256": hashlib.sha256(parsed.read_bytes()).hexdigest(),
        }
        sources.append(source)
        atomic_write_json(source_root / "source.json", source)
        evidence_rows.append(
            {
                "evidence_id": f"LE{index:03d}",
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": spec["claim"],
                "quote": quote,
                "locator": locator,
                "task_relation": (
                    "Target-disjoint materials research on stress response under "
                    "joint strain and temperature variation."
                ),
                "route_implication": (
                    "Test whether consequential non-affinity is present without "
                    "prescribing an equation, operator family, or candidate list."
                ),
                "limitations": [
                    "The source studies C45 steel rather than an LLM-SRBench target.",
                    "The passage supports a qualitative nonlinearity direction, not a target equation.",
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(root / "evidence.json", evidence)
    atomic_write_json(root / "evidence_store.json", build_local_evidence_store(root, evidence))
    return evidence, locators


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
        "task_id": "controller-private-matsci-reference-class-v1",
        "evidence_snapshot_sha256": str(calibration["samples_sha256"]),
        "target_context": {
            "domain": "scientific equation discovery for materials stress laws",
            "inputs": "strain and temperature",
            "objective": "OOD extrapolation beyond observed strain-temperature support",
        },
        "reference_class_rule": (
            "All frozen calibration tasks from the same official LSR-Synth matsci "
            "generation process, coded by one fixed affine-interaction OOD diagnostic."
        ),
        "factors": [
            {
                "factor_id": PROPERTY_ID,
                "factor_type": "property",
                "question": (
                    "Does the stress response exhibit consequential non-affine "
                    "strain-temperature dependence under OOD extrapolation?"
                ),
                "state_true": (
                    "Non-affine strain-temperature dependence remains consequential "
                    "outside observed support."
                ),
                "state_false": (
                    "A single affine strain-temperature interaction remains adequate "
                    "outside observed support."
                ),
                "observable_if_true": (
                    "On task-visible rows, a generic non-affine response surface "
                    "improves support-edge NMSE over the affine interaction by more "
                    "than 10^0.25."
                ),
                "observable_if_false": (
                    "On task-visible rows, generic non-affine response surfaces do not "
                    "improve support-edge NMSE over the affine interaction by more "
                    "than 10^0.25."
                ),
                "scope_conditions": [
                    "The task is drawn from the same frozen materials stress-law family.",
                    "The visible inputs are strain and temperature.",
                    "The endpoint extrapolates beyond observed input support.",
                    "The target expression and target outcomes remain unavailable.",
                ],
                "cases": cases,
            }
        ],
    }


def build_matsci_prior(
    *, output_root: Path, calibration_result: Path, source_dir: Path, task_id: str
) -> dict[str, Any]:
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    calibration_path = calibration_result.expanduser().resolve()
    calibration = _load_object(calibration_path)
    if (
        calibration.get("contract_version") != CALIBRATION_CONTRACT
        or calibration.get("property_id") != PROPERTY_ID
    ):
        raise ValueError("MatSci calibration does not match the frozen property")
    usability = calibration.get("prior_usability", {})
    if (
        usability.get("contract_version") != USABILITY_GATE_CONTRACT
        or usability.get("status") != "admitted"
    ):
        raise ValueError("MatSci prior lacks a predictive agent-visible proxy")
    if calibration.get("status") != "admitted":
        raise ValueError("MatSci calibration is not admitted")

    output.mkdir(parents=True)
    package = output / "prior_package"
    package.mkdir()
    evidence, locators = _build_literature_package(
        package, source_dir.expanduser().resolve()
    )
    reference = _reference_cases(calibration)
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    if abs(float(factor["probability_true"]) - EXPECTED_PROBABILITY_TRUE) > 1e-12:
        raise ValueError("compiled MatSci probability differs from the freeze")

    definition = reference["factors"][0]
    observable_errors = agent_observable_errors(
        definition["observable_if_true"], definition["observable_if_false"]
    )
    if observable_errors:
        raise ValueError(
            "MatSci prior observables are not agent-visible: "
            + ",".join(observable_errors)
        )
    grounding = {
        "contract_version": LITERATURE_GROUNDING_CONTRACT,
        "task_id": task_id,
        "property_id": PROPERTY_ID,
        "calibration_factor_id": PROPERTY_ID,
        "property": definition["question"],
        "state_true": definition["state_true"],
        "state_false": definition["state_false"],
        "observable_if_true": definition["observable_if_true"],
        "observable_if_false": definition["observable_if_false"],
        "scope_conditions": definition["scope_conditions"],
        "literature_direction": "true",
        "direction_rationale": (
            "The exact passage reports consequential thermal-softening and strain-rate "
            "nonlinearity missed by an established constitutive response."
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
        "calibration_id": "llm-srbench-matsci-nonaffinity-v1",
        "target_task_id": task_id,
        "reference_class_id": "lsr-synth-matsci-ood-v1",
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
        "prior_usability_gate_sha256": canonical_sha256(usability),
    }
    atomic_write_json(output / "BUILD_REPORT.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calibration-result", type=Path, required=True)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    args = parser.parse_args(argv)
    report = build_matsci_prior(
        output_root=args.output,
        calibration_result=args.calibration_result,
        source_dir=args.source_dir,
        task_id=args.task_id,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
