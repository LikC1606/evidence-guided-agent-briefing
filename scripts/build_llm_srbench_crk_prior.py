#!/usr/bin/env python3
"""Build a separated literature/calibration prior for LLM-SRBench CRK tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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


PROPERTY_ID = "P_standard_mass_action_is_ood_insufficient"
CALIBRATION_CONTRACT = "egab.llm_srbench_crk_calibration.v1"
BUILD_CONTRACT = "egab.llm_srbench_crk_prior_build.v2"
EXPECTED_PROBABILITY_TRUE = 18.0 / 20.0

SOURCE_SPECS: tuple[dict[str, str], ...] = (
    {
        "source_id": "L001",
        "pmcid": "PMC5104833",
        "title": (
            "Product-Form Stationary Distributions for Deficiency Zero Networks "
            "with Non-mass Action Kinetics"
        ),
        "authors": "David F. Anderson; Simon L. Cotter",
        "year": "2016",
        "venue": "Bulletin of Mathematical Biology",
        "doi": "10.1007/s11538-016-0220-y",
        "url": "https://europepmc.org/articles/PMC5104833",
        "quote": (
            "In the context of biochemical reaction networks, quasi-equilibrium "
            "(QE)-based approximations lead to fast subsystems which preserve mass "
            "action kinetics (Goutsias 2005; Janssen 1989; Thomas et al. 2012; Cao "
            "et al. 2005; Weinan et al. 2005). However, more recent improvements in "
            "stochastic averaging can lead to fast subsystems with non-mass action "
            "kinetics, and this observation was the motivation for the present work "
            "(Cotter 2016; Cotter and Erban 2016; Cotter et al. 2011)."
        ),
        "claim": (
            "Reaction-network reduction can produce rate functions outside standard "
            "mass-action kinetics."
        ),
    },
    {
        "source_id": "L002",
        "pmcid": "PMC12333429",
        "title": "Adsorption Kinetics: Classical, Fractal, or Fractional?",
        "authors": "Evangelos Bakalis; Francesco Zerbetto",
        "year": "2025",
        "venue": "Langmuir",
        "doi": "10.1021/acs.langmuir.5c01726",
        "url": "https://europepmc.org/articles/PMC12333429",
        "quote": (
            "When the distribution of solute molecules around the sorbent material "
            "departs from homogeneously uniform, the classical pseudo-first-order "
            "kinetics is forfeited and fractal pseudo-first-order kinetics emerge. "
            "Fractal kinetics modeling has been extended to higher orders."
        ),
        "claim": (
            "Spatial organization can invalidate a classical constant-order kinetic "
            "law and require a more general kinetic mechanism."
        ),
    },
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _parse_jats_paragraphs(path: Path) -> str:
    root = ET.parse(path).getroot()
    paragraphs = []
    for node in root.findall(".//body//p"):
        text = _normalise("".join(node.itertext()))
        if text:
            paragraphs.append(text)
    if not paragraphs:
        raise ValueError(f"JATS source has no body paragraphs: {path}")
    return "\n\n".join(paragraphs) + "\n"


def _build_literature_package(
    root: Path,
    source_xml_dir: Path,
    *,
    source_specs: tuple[dict[str, str], ...] = SOURCE_SPECS,
    task_relation: str = (
        "Target-disjoint reaction-kinetics research defining when a simple "
        "first/second-order mass-action law can be insufficient."
    ),
    route_implication: str = (
        "Test whether an additional kinetic mechanism is needed without "
        "prescribing an equation, operator family, or candidate list."
    ),
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    locators: dict[str, dict[str, Any]] = {}
    for index, spec in enumerate(source_specs, start=1):
        source_id = spec["source_id"]
        xml_source = source_xml_dir / f"{spec['pmcid']}.xml"
        if not xml_source.is_file():
            raise FileNotFoundError(xml_source)
        source_root = root / "sources" / source_id
        source_root.mkdir(parents=True)
        shutil.copy2(xml_source, source_root / "article.xml")
        parsed_text = _parse_jats_paragraphs(xml_source)
        parsed = source_root / "parsed.md"
        parsed.write_text(parsed_text, encoding="utf-8", newline="\n")
        quote = spec["quote"]
        start = parsed_text.find(quote)
        if start < 0:
            raise ValueError(f"exact quote not found in {spec['pmcid']}")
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
            "pmcid": spec["pmcid"],
            "full_text_status": "open_pdf",
            "acquisition_kind": "repository_exact_passage",
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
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
                "task_relation": task_relation,
                "route_implication": route_implication,
                "limitations": [
                    "The source does not evaluate an LLM-SRBench target task.",
                    "The cited systems do not evaluate the synthetic target, so "
                    "transport to a new reaction-kinetics task remains uncertain.",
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
        "task_id": "controller-private-crk-reference-class-v1",
        "evidence_snapshot_sha256": str(calibration["samples_sha256"]),
        "target_context": {
            "domain": "scientific equation discovery for chemical reaction kinetics",
            "inputs": "time and concentration",
            "objective": "OOD prediction of concentration change rate",
        },
        "reference_class_rule": (
            "All frozen calibration tasks from the same official LSR-Synth "
            "chem_react generation process, coded by one fixed diagnostic."
        ),
        "factors": [
            {
                "factor_id": PROPERTY_ID,
                "factor_type": "property",
                "question": (
                    "Does OOD reaction kinetics require a material mechanism beyond "
                    "one autonomous first/second-order law a*A + b*A^2?"
                ),
                "state_true": (
                    "At least one additional kinetic mechanism materially affects "
                    "dA_dt outside the observed training range."
                ),
                "state_false": (
                    "One autonomous first/second-order concentration law is sufficient "
                    "for OOD prediction."
                ),
                "observable_if_true": (
                    "A task-visible in-support validation diagnostic shows that a "
                    "non-baseline kinetic mechanism improves held-out prediction."
                ),
                "observable_if_false": (
                    "A task-visible in-support validation diagnostic does not show "
                    "a reliable improvement from a non-baseline kinetic mechanism."
                ),
                "scope_conditions": [
                    "The task is drawn from the same frozen reaction-kinetics task "
                    "family as the controller-private calibration tasks.",
                    "Only task-visible time, concentration, and training observations are used.",
                    "The target expression and target outcomes remain unavailable.",
                ],
                "cases": cases,
            }
        ],
    }


def build_crk_prior(
    *, output_root: Path, calibration_result: Path, source_xml_dir: Path, task_id: str
) -> dict[str, Any]:
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    calibration = _load_object(calibration_result.expanduser().resolve())
    if calibration.get("contract_version") != CALIBRATION_CONTRACT:
        raise ValueError("CRK calibration contract differs from the frozen contract")
    if calibration.get("property_id") != PROPERTY_ID:
        raise ValueError("CRK calibration property differs from the frozen property")
    usability = calibration.get("prior_usability", {})
    if (
        usability.get("contract_version") != USABILITY_GATE_CONTRACT
        or usability.get("status") != "admitted"
    ):
        raise ValueError("CRK prior lacks a predictive agent-visible proxy")
    if calibration.get("status") != "admitted":
        raise ValueError("CRK calibration is not admitted")
    output.mkdir(parents=True)
    package = output / "prior_package"
    package.mkdir()
    evidence, locators = _build_literature_package(
        package, source_xml_dir.expanduser().resolve()
    )
    reference = _reference_cases(calibration)
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    if abs(float(factor["probability_true"]) - EXPECTED_PROBABILITY_TRUE) > 1e-12:
        raise ValueError("compiled CRK probability differs from the frozen calibration")
    observable_errors = agent_observable_errors(
        factor["observable_if_true"], factor["observable_if_false"]
    )
    if observable_errors:
        raise ValueError(
            "CRK prior observables are not agent-visible: "
            + ",".join(observable_errors)
        )
    grounding = {
        "contract_version": LITERATURE_GROUNDING_CONTRACT,
        "task_id": task_id,
        "property_id": PROPERTY_ID,
        "calibration_factor_id": PROPERTY_ID,
        "property": reference["factors"][0]["question"],
        "state_true": reference["factors"][0]["state_true"],
        "state_false": reference["factors"][0]["state_false"],
        "observable_if_true": reference["factors"][0]["observable_if_true"],
        "observable_if_false": reference["factors"][0]["observable_if_false"],
        "scope_conditions": reference["factors"][0]["scope_conditions"],
        "literature_direction": "true",
        "direction_rationale": (
            "Both exact passages identify reaction-kinetics settings where standard "
            "mass-action or constant-order kinetics can require a more general mechanism."
        ),
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "source_refs": [
            {
                "source_id": spec["source_id"],
                "evidence_id": f"LE{index:03d}",
                "locator": locators[spec["source_id"]],
                "stance": "supports_true",
            }
            for index, spec in enumerate(SOURCE_SPECS, start=1)
        ],
    }
    scope = {
        "contract_version": EMPIRICAL_CALIBRATION_SCOPE_CONTRACT,
        "calibration_id": "llm-srbench-crk-mass-action-v1",
        "target_task_id": task_id,
        "reference_class_id": "lsr-synth-chem-react-v1",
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
        "source_ids": [row["source_id"] for row in SOURCE_SPECS],
        "calibration_result_sha256": _sha256(calibration_result.expanduser().resolve()),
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
    parser.add_argument("--source-xml-dir", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    args = parser.parse_args(argv)
    report = build_crk_prior(
        output_root=args.output,
        calibration_result=args.calibration_result,
        source_xml_dir=args.source_xml_dir,
        task_id=args.task_id,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
