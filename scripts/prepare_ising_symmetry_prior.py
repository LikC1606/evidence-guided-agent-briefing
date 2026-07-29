#!/usr/bin/env python3
"""Freeze a source-grounded Z2 property prior for the Ising pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_ISOLATED_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.prepare_ising_symmetry_pilot import TRIANGULAR_CRITICAL_TASK_ID
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    build_headroom_audit,
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


PREPARATION_CONTRACT = "egab.ising_symmetry_prior_preparation.v1"
PROPERTY_ID = "P001"


@dataclass(frozen=True)
class SourceSpec:
    arxiv_id: str
    title: str
    start_marker: str
    end_marker: str
    claim: str
    evidence_kind: str = "fact"


SOURCE_SPECS = (
    SourceSpec(
        arxiv_id="1605.01735",
        title="Machine learning phases of matter",
        start_marker="The two low-temperature blue regions correspond to the two ordered states",
        end_marker="The high-temperature red region identifies the paramagnetic state.",
        claim=(
            "The two opposite spin polarizations are both ordered states and share the "
            "low-temperature phase label."
        ),
    ),
    SourceSpec(
        arxiv_id="1606.00318",
        title="Discovering Phase Transitions with Unsupervised Learning",
        start_marker="the two clusters associated with the low-",
        end_marker="into two phases, thus identifying the phase transition.",
        claim=(
            "Folding the sign-sensitive coordinate merges the two low-temperature "
            "clusters into one phase."
        ),
    ),
    SourceSpec(
        arxiv_id="1703.02435",
        title=(
            "Unsupervised learning of phase transitions: from principal component "
            "analysis to variational autoencoders"
        ),
        start_marker="The Ising model obeys a discrete Z2 -",
        end_marker="It is the expectation value of the absolute value of the",
        claim=(
            "The Ising model has discrete Z2 symmetry and uses a sign-insensitive "
            "absolute order parameter."
        ),
    ),
    SourceSpec(
        arxiv_id="1704.00080",
        title=(
            "Discovering Phases, Phase Transitions, and Crossovers through "
            "Unsupervised Machine Learning: A critical examination"
        ),
        start_marker="We see that above the critical temperature the points",
        end_marker="magnetization from a conventional Monte Carlo analysis.",
        claim=(
            "The two low-temperature sign branches are summarized by absolute "
            "magnetization as one ordered phase."
        ),
    ),
    SourceSpec(
        arxiv_id="1708.04622",
        title="Deep Learning the Ising Model Near Criticality",
        start_marker="determined by the Hamiltonian (or physical energy)",
        end_marker="Ising system displays two distinct phases",
        claim=(
            "The zero-field pair-product Hamiltonian is unchanged by simultaneous "
            "reversal of every physical spin."
        ),
        evidence_kind="inference",
    ),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _extract_quote(text: str, spec: SourceSpec) -> tuple[str, int, int]:
    start = text.find(spec.start_marker)
    if start < 0:
        raise ValueError(f"start marker not found in {spec.arxiv_id}")
    end_start = text.find(spec.end_marker, start)
    if end_start < 0:
        raise ValueError(f"end marker not found in {spec.arxiv_id}")
    end = end_start + len(spec.end_marker)
    return text[start:end], start, end


def _freeze_evidence(source_root: Path, package: Path) -> dict[str, object]:
    sources: list[dict[str, object]] = []
    evidence_rows: list[dict[str, object]] = []
    for index, spec in enumerate(SOURCE_SPECS, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        source_text = source_root / f"{spec.arxiv_id}.txt"
        source_pdf = source_root / f"{spec.arxiv_id}.pdf"
        if not source_text.is_file() or not source_pdf.is_file():
            raise FileNotFoundError(
                f"downloaded source pair is incomplete: {spec.arxiv_id}"
            )
        text = source_text.read_text(encoding="utf-8")
        quote, start, end = _extract_quote(text, spec)
        source_dir = package / "sources" / source_id
        source_dir.mkdir(parents=True)
        parsed = source_dir / "parsed.md"
        pdf = source_dir / "paper.pdf"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        shutil.copy2(source_pdf, pdf)
        record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "paper",
            "title": spec.title,
            "url": f"https://arxiv.org/abs/{spec.arxiv_id}",
            "fulltext_url": f"https://arxiv.org/pdf/{spec.arxiv_id}",
            "parsed_artifact": "parsed.md",
            "parsed_sha256": _sha256(parsed),
            "raw_artifact": "paper.pdf",
            "raw_sha256": _sha256(pdf),
            "transformation": (
                "Frozen text extraction supplied before target treatment; "
                "line endings normalized to LF."
            ),
        }
        atomic_write_json(source_dir / "source.json", record)
        sources.append(record)
        locator = {
            "artifact": "parsed.md",
            "character_start": start,
            "character_end": end,
        }
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": spec.evidence_kind,
                "claim": spec.claim,
                "quote": quote,
                "locator": locator,
                "task_relation": (
                    "The target predicts ordered versus disordered Ising phase from "
                    "signed spin configurations."
                ),
                "route_implication": (
                    "This establishes a task property only and prescribes no feature, "
                    "augmentation, estimator, or implementation route."
                ),
                "limitations": [
                    "The source does not evaluate the target frozen square-to-triangular split.",
                    "The source supports the physical property, not a particular algorithm.",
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
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json",
        build_local_evidence_store(package, evidence),
    )
    return evidence


def _build_reference(evidence: dict[str, Any]) -> dict[str, object]:
    cases = []
    for index, row in enumerate(evidence["evidence"], start=1):
        cases.append(
            {
                "case_id": f"RC-{index:03d}",
                "state": "true",
                "source_id": row["source_id"],
                "evidence_id": row["evidence_id"],
                "context_match": True,
                "explicit_support": True,
                "locator": row["locator"],
            }
        )
    return {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": TRIANGULAR_CRITICAL_TASK_ID,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "system": "zero-field two-dimensional Ising model",
            "label": "ordered versus disordered phase",
            "input": "signed spin configuration",
            "train_geometry": "square lattice",
            "evaluation_geometry": "triangular lattice",
        },
        "reference_class_rule": (
            "Independent papers that explicitly treat sign-opposite ordered Ising "
            "configurations, Z2 symmetry, or a sign-insensitive phase order parameter."
        ),
        "factors": [
            {
                "factor_id": PROPERTY_ID,
                "factor_type": "property",
                "question": (
                    "For zero-field Ising phase classification, is the phase label "
                    "invariant under simultaneous sign reversal of every spin?"
                ),
                "state_true": (
                    "A configuration x and its globally sign-reversed configuration "
                    "-x have the same phase label."
                ),
                "state_false": "Global sign reversal can change the phase label.",
                "observable_if_true": (
                    "Predictions for x and -x should agree up to estimator noise."
                ),
                "observable_if_false": (
                    "Predictions for x and -x may systematically disagree."
                ),
                "scope_conditions": [
                    "The target is ordered-versus-disordered phase in a zero-field Ising model.",
                    "Inputs encode each physical spin by its sign.",
                ],
                "cases": cases,
            }
        ],
    }


def prepare(
    *,
    source_root: Path,
    task_package_root: Path,
    native_screen_result: Path,
    output: Path,
) -> dict[str, object]:
    source_root = source_root.expanduser().resolve()
    task_package_root = task_package_root.expanduser().resolve()
    native_screen_result = native_screen_result.expanduser().resolve()
    output = output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)

    task_root = task_package_root / TRIANGULAR_CRITICAL_TASK_ID
    build = _load(task_root / "build_manifest.json")
    native = _load(native_screen_result)
    evaluator_sha256 = str(build.get("evaluator_sha256") or "")
    if build.get("task_id") != TRIANGULAR_CRITICAL_TASK_ID:
        raise ValueError("Ising task package identity mismatch")
    if native.get("task_id") != TRIANGULAR_CRITICAL_TASK_ID:
        raise ValueError("Native screen task identity mismatch")
    if native.get("status") != "complete" or native.get("decision") != "pass_to_prior_construction":
        raise ValueError("Native screen did not pass to prior construction")
    if native.get("native_reached_ceiling") is not False:
        raise ValueError("Native screen reached the frozen ceiling")
    if native.get("hidden_evaluation_used") is not False:
        raise ValueError("Native screen consumed hidden evaluation")
    if native.get("treatment_outcomes_seen") is not False:
        raise ValueError("Native headroom audit is not treatment-blind")
    if native.get("cell_status", {}).get("evaluator_sha256", evaluator_sha256) != evaluator_sha256:
        raise ValueError("Native screen evaluator does not match task evaluator")

    output.mkdir(parents=True)
    package = output / "prior_package"
    package.mkdir()
    evidence = _freeze_evidence(source_root, package)
    reference = _build_reference(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    if (
        compiled["prior_readiness"] != "ready"
        or factor["posterior_alpha"] != 6.0
        or factor["posterior_beta"] != 1.0
    ):
        raise ValueError("Ising source package did not compile to Beta(6, 1)")
    headroom = build_headroom_audit(
        task_id=TRIANGULAR_CRITICAL_TASK_ID,
        ceiling_reached=False,
        native_artifact_sha256=_sha256(native_screen_result),
        evaluator_sha256=evaluator_sha256,
    )
    atomic_write_json(output / "reference_class_cases.json", reference)
    atomic_write_json(output / "predictive_prior.json", compiled)
    atomic_write_json(output / "headroom_audit.json", headroom)

    arms_root = output / "arms" / TRIANGULAR_CRITICAL_TASK_ID
    manifests = generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=headroom,
        output_root=arms_root,
        include_permuted=False,
        isolate_probability=True,
    )
    if any(
        row["contract_version"] != PREDICTIVE_ISOLATED_ARM_CONTRACT
        for row in manifests.values()
    ):
        raise ValueError("Ising arms are not probability-isolated")

    workspace = output / "tasks" / TRIANGULAR_CRITICAL_TASK_ID / "workspace_seed"
    shutil.copytree(task_root / "agent_seed", workspace)
    loo_probability = float(factor["leave_one_source_out"]["probability_min"])
    report: dict[str, object] = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "prepared_development_only",
        "task_id": TRIANGULAR_CRITICAL_TASK_ID,
        "property_id": PROPERTY_ID,
        "source_count": len(SOURCE_SPECS),
        "posterior_alpha": factor["posterior_alpha"],
        "posterior_beta": factor["posterior_beta"],
        "literature_probability_true": factor["probability_true"],
        "uniform_probability_true": 0.5,
        "leave_one_source_out_probability_true": loo_probability,
        "leave_one_source_out_brier": round((1.0 - loo_probability) ** 2, 12),
        "neutral_brier": 0.25,
        "factor_text_sha256": compiled["factor_text_sha256"],
        "native_screen_result_sha256": _sha256(native_screen_result),
        "evaluator_sha256": evaluator_sha256,
        "arms": sorted(manifests),
        "run_arms": ["UNIFORM_PRIOR", "LITERATURE_PRIOR"],
        "candidate_set_supplied": False,
        "route_directive_supplied": False,
        "online_prior_update": False,
        "hidden_evaluation_used": False,
        "paper_evidence": False,
    }
    atomic_write_json(output / "ISING_SYMMETRY_PRIOR_PREPARATION.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--task-package-root", type=Path, required=True)
    parser.add_argument("--native-screen-result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare(
        source_root=args.source_root,
        task_package_root=args.task_package_root,
        native_screen_result=args.native_screen_result,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
