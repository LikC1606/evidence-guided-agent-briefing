#!/usr/bin/env python3
"""Build the source-grounded sampled-state prior for fresh shear-flow discovery."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_STATE_ARM_CONTRACT,
    generate_predictive_prior_v14_arms,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.shear_flow_fresh_state_prior.v1"
TASK_ID = "shear_flow"
FACTOR_ID = "P_periodic_angular_state"
EXPECTED_LITERATURE_PROBABILITY = 5 / 7
SEARCH_SNAPSHOT_SHA256 = (
    "24dada249f7cc18d8aa74e0167964c5c81d688c1e82f196e86995f483e762427"
)
ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")

SOURCE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "rank": 1,
        "arxiv_id": "2505.23361v1",
        "title": "Orientation dynamics of a spheroid in the simple shear flow of a weakly elastic fluid",
        "authors": "Pavan Kumar Singeetham; Deepak Madival; Piyush Garg; Ganesh Subramanian",
        "file_stem": "01_2505.23361",
        "pdf_sha256": "bf3daff95685e3d45a3629e1e06cd354f8534090bcf226cba57f6e5e4734644b",
        "text_sha256": "350582d074cc3adfc61ec83c6614ac5b0e282d88d17c3c70830cd200225b6aa7",
        "line_ranges": ((486, 489), (569, 573)),
        "state": "true",
        "source_group": "subramanian_orientation_models",
    },
    {
        "rank": 2,
        "arxiv_id": "2504.15074v1",
        "title": "The orientation dynamics of a massive ellipsoid in simple shear flow",
        "authors": "Giridar Vishwanathan; Sangamesh Gudda; Ganesh Subramanian",
        "file_stem": "02_2504.15074",
        "pdf_sha256": "c256594e110868721ac8cf354dee005c2bc817f63626c092960b9e60041eb3cc",
        "text_sha256": "03de8bf3dd1169fc9ab5c9be306fb69bc7d288282e0ca12274144ae59294527a",
        "line_ranges": ((233, 248),),
        "state": "true",
        "source_group": "subramanian_orientation_models",
    },
    {
        "rank": 3,
        "arxiv_id": "2604.13676v1",
        "title": "Orientation dynamics of a settling spheroid in simple shear flow: bifurcations and stochastic alignment",
        "authors": "Himanshu Mishra; Anubhab Roy",
        "file_stem": "03_2604.13676",
        "pdf_sha256": "d0d5cea65eda46e20066d50a1b42c4d53375ae92a313b362d795fe98f3169b23",
        "text_sha256": "f0e2afa5a963a281d612da9750ca832b1a7d180bcdff4616129dcd431c2db2bc",
        "line_ranges": ((75, 84), (295, 307)),
        "state": "true",
        "source_group": "settling_spheroid_model",
    },
    {
        "rank": 5,
        "arxiv_id": "1404.0596v1",
        "title": "Groebner basis methods for stationary solutions of a low-dimensional model for a shear flow",
        "authors": "Marina Pausch; Florian Grossmann; Bruno Eckhardt; Valery G. Romanovski",
        "file_stem": "05_1404.0596",
        "pdf_sha256": "a7050084b547e473f4d10192bbf22a32a823122f592619cd884f700293d14114",
        "text_sha256": "5a179ddbb17faa8865ed395731c8a31d96dfab3e3838997ae8003f404e2abaa1",
        "line_ranges": ((52, 62), (89, 98)),
        "state": "false",
        "source_group": "galerkin_amplitude_model",
    },
    {
        "rank": 6,
        "arxiv_id": "1202.2432v1",
        "title": "A microfluidic device for the study of the orientational dynamics of microrods",
        "authors": "Y. N. Mishra; J. Einarsson; O. A. John; P. Andersson; B. Mehlig; D. Hanstorp",
        "file_stem": "06_1202.2432",
        "pdf_sha256": "cdcaedcb48fdeda817d08b18050a7f10268ccf5fd634597f80d65913174f11c3",
        "text_sha256": "a51d21017b235c21081ee7a3c9ca684cd15e26c31dbcfac9da30b65dd0133d19",
        "line_ranges": ((297, 312),),
        "state": "true",
        "source_group": "microrod_orientation_experiment",
    },
    {
        "rank": 7,
        "arxiv_id": "2211.09213v2",
        "title": "Asymmetric bistability of chiral particle orientation in viscous shear flows",
        "authors": "Andreas Zottl; Francesca Tesser; Daiki Matsunaga; Justine Laurent; Olivia Du Roure; Anke Lindner",
        "file_stem": "07_2211.09213",
        "pdf_sha256": "b80fa3458e50f3c13232688edc13ce0f56b37680f692f7fe090e4d8b1fed33da",
        "text_sha256": "8552b4a0f33d2e506133b64a74c729f6a5d050ca4dd1531635356be6f256c133",
        "line_ranges": ((160, 173),),
        "state": "true",
        "source_group": "chiral_particle_orientation_model",
    },
)

INELIGIBLE_SCREEN = {
    "rank": 4,
    "arxiv_id": "nlin/0509052v1",
    "title": "Asymmetry of temporal cross-correlations in turbulent shear flows",
    "reason": "The paper gives a modal expansion but delegates the governing ODE system to another source, so the vector-field state cannot be labeled from this document alone.",
    "pdf_sha256": "4594980d68e104af732b9a5cee2c95eb5245462d8adf52cc2344824171f34ad1",
    "text_sha256": "148f17ce2e9e7caa4c9ace707b3de176f0971fea8e0928399cd55e226bc8bfab",
    "line_ranges": ((138, 170),),
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _extract_lines(path: Path, ranges: tuple[tuple[int, int], ...]) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    chunks: list[str] = []
    for start, end in ranges:
        if start < 1 or end < start or end > len(lines):
            raise ValueError(f"invalid source line range {start}-{end}: {path}")
        chunks.append(
            f"Source text lines {start}-{end}:\n"
            + "\n".join(lines[start - 1 : end]).strip()
        )
    return "\n\n".join(chunks)


def _reference_package(
    *,
    audit_root: Path,
    output_root: Path,
    source_specs: tuple[dict[str, Any], ...] = SOURCE_SPECS,
    expected_search_sha256: str = SEARCH_SNAPSHOT_SHA256,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    source_root = audit_root / "sources"
    search_snapshot = source_root / "search_snapshot.xml"
    if _sha256(search_snapshot) != expected_search_sha256:
        raise ValueError("arXiv search snapshot identity mismatch")
    package = output_root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    group_by_case: dict[str, str] = {}
    for index, spec in enumerate(source_specs, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        case_id = f"RC-{index:03d}"
        pdf = source_root / f"{spec['file_stem']}.pdf"
        text_source = source_root / f"{spec['file_stem']}.txt"
        if _sha256(pdf) != spec["pdf_sha256"]:
            raise ValueError(f"PDF identity mismatch: {pdf}")
        if _sha256(text_source) != spec["text_sha256"]:
            raise ValueError(f"text identity mismatch: {text_source}")
        source_dir = package / "sources" / source_id
        source_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, source_dir / "paper.pdf")
        excerpt = _extract_lines(text_source, spec["line_ranges"])
        parsed_text = (
            f"Title: {spec['title']}\n"
            f"Authors: {spec['authors']}\n"
            f"ArXiv: https://arxiv.org/abs/{spec['arxiv_id']}\n"
            f"Frozen retrieval rank: {spec['rank']}\n"
            f"Observed reference state: {spec['state']}\n"
            f"PDF SHA256: {spec['pdf_sha256']}\n\n"
            f"{excerpt}\n"
        )
        parsed = source_dir / "parsed.md"
        parsed.write_text(parsed_text, encoding="utf-8", newline="\n")
        source = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "frozen_arxiv_relevance_reference_case",
            "title": spec["title"],
            "url": f"https://arxiv.org/abs/{spec['arxiv_id']}",
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
            "paper_sha256": spec["pdf_sha256"],
            "retrieval_rank": spec["rank"],
            "provenance_group": spec["source_group"],
        }
        atomic_write_json(source_dir / "source.json", source)
        sources.append(source)
        locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(parsed_text.rstrip("\n")),
        }
        state = str(spec["state"])
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": (
                    "The explicit shear-driven model "
                    + (
                        "uses angular or phase variables with periodic dependence."
                        if state == "true"
                        else "uses non-angular modal amplitudes with an algebraic vector field."
                    )
                ),
                "quote": parsed_text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "A non-target low-dimensional shear-driven system retained by the "
                    "frozen arXiv query and eligibility rule."
                ),
                "route_implication": (
                    "Predicts one uncertain vector-field property without prescribing "
                    "an expression, coefficient, candidate, or search route."
                ),
                "limitations": [
                    "The arXiv relevance sample is not a population-frequency sample.",
                    "Papers sharing a research team are collapsed to one Beta pseudo-count.",
                    "Reference models need not match the anonymous target mechanism.",
                ],
                "confidence": "medium",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": case_id,
                "state": state,
                "source_id": source_id,
                "evidence_id": evidence_id,
                "context_match": True,
                "explicit_support": True,
                "locator": locator,
            }
        )
        group_by_case[case_id] = str(spec["source_group"])
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    reference: dict[str, Any] = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": TASK_ID,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "anonymous reduced two-state nonlinear shear-flow discovery",
            "state_count": 2,
            "proposal_space": "open symbolic expressions",
            "target_source_excluded": True,
        },
        "reference_class_rule": (
            "Inspect the frozen arXiv relevance ranking for the query in PLAN.md and "
            "retain the first six papers with an explicit low-dimensional shear-driven "
            "dynamical model. Label periodic angular vector fields true and non-angular "
            "algebraic amplitude fields false. Collapse overlapping provenance groups "
            "to one Beta pseudo-count before compilation."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "mechanism",
                "question": (
                    "Does at least one state behave as an angle or phase, making periodic "
                    "dependence material to the vector field?"
                ),
                "state_true": (
                    "At least one state is phase-like or angular and the vector field has "
                    "material periodic dependence."
                ),
                "state_false": (
                    "The states are non-angular amplitudes or coordinates and periodic "
                    "dependence is not material to the vector field."
                ),
                "observable_if_true": (
                    "Public residuals should recur with a state coordinate under phase "
                    "wrapping, and periodic features should remain stable across outer states."
                ),
                "observable_if_false": (
                    "Public residuals should not recur under phase wrapping, and an "
                    "algebraic amplitude description should remain stable across outer states."
                ),
                "scope_conditions": [
                    "The task remains an anonymous reduced shear-flow dynamical system.",
                    "The target equation, source metadata, and hidden endpoint remain unavailable.",
                ],
                "cases": cases,
            }
        ],
    }
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    compiled = compile_reference_class_predictive_prior(
        reference, source_group_by_case=group_by_case
    )
    factor = compiled["factors"][0]
    if (
        compiled["prior_readiness"] != "ready"
        or factor["matched_true_count"] != 4
        or factor["matched_false_count"] != 1
        or factor["matched_source_count"] != 5
        or not math.isclose(
            float(factor["probability_true"]),
            EXPECTED_LITERATURE_PROBABILITY,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
        or factor["leave_one_source_out"]["direction_stable"] is not True
    ):
        raise ValueError("shear-flow reference class failed the frozen prior gate")
    protocol = {
        "contract_version": "egab.shear_flow_reference_screen.v1",
        "status": "frozen_before_target_agent_calls",
        "query_snapshot_sha256": expected_search_sha256,
        "eligible_document_count": len(source_specs),
        "true_document_count": sum(row["state"] == "true" for row in source_specs),
        "false_document_count": sum(row["state"] == "false" for row in source_specs),
        "provenance_group_count": len(set(group_by_case.values())),
        "posterior_true_group_count": 4,
        "posterior_false_group_count": 1,
        "compiled_probability_true": EXPECTED_LITERATURE_PROBABILITY,
        "ineligible_screened_before_final_case": INELIGIBLE_SCREEN,
        "target_metadata_used": False,
        "target_treatment_outcomes_seen": False,
    }
    return reference, compiled, protocol


def build(*, benchmark: Path, audit: Path, output: Path) -> dict[str, Any]:
    benchmark_root = benchmark.expanduser().resolve()
    audit_root = audit.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    manifest = _load(benchmark_root / "build_manifest.json")
    metrics = _load(benchmark_root / "workspace_seed" / "public_validation_metrics.json")
    task_contract = _load(benchmark_root / "prior_task_contract.json")
    if (
        manifest.get("contract_version") != "egab.open_dynamics_task.v1"
        or manifest.get("task_id") != TASK_ID
        or manifest.get("proposal_space") != "open"
    ):
        raise ValueError("shear-flow benchmark identity mismatch")
    if metrics.get("status") != "ok" or float(metrics.get("mean_nmse", 0.0)) <= 1.0:
        raise ValueError("shear-flow public starter does not have material headroom")
    leaked = {
        token
        for token in (
            "periodic",
            "bounded",
            "non-monotone",
            "trigonometric",
            "angular",
            "orientation",
            "phase-like",
        )
        if token in str(task_contract.get("known_baseline", "")).lower()
    }
    if leaked:
        raise ValueError(f"common task context leaks the prior state: {sorted(leaked)}")
    root.mkdir(parents=True)
    reference, compiled, protocol = _reference_package(
        audit_root=audit_root, output_root=root
    )
    headroom = build_prospective_headroom_audit(
        task_id=TASK_ID, evaluator_sha256=str(manifest["evaluator_sha256"])
    )
    atomic_write_json(root / "reference_class_cases.json", reference)
    atomic_write_json(root / "predictive_prior_preview.json", compiled)
    atomic_write_json(root / "predictive_headroom_audit.json", headroom)
    atomic_write_json(root / "reference_screen_protocol.json", protocol)
    manifests = generate_predictive_prior_v14_arms(
        package_root=root / "prior_package",
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=headroom,
        output_root=root / "arms",
        include_permuted=False,
    )
    if tuple(manifests) != ARMS or any(
        row.get("contract_version") != PREDICTIVE_STATE_ARM_CONTRACT
        for row in manifests.values()
    ):
        raise ValueError("shear-flow sampled-state arm generation failed")
    report: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_frozen_public_development",
        "task_id": TASK_ID,
        "factor_id": FACTOR_ID,
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "proposal_space": "open",
        "delivery_mode": "controller_private_prior_predictive_state_sample",
        "uniform_probability_true": 0.5,
        "literature_probability_true": EXPECTED_LITERATURE_PROBABILITY,
        "probability_visible_to_agent": False,
        "source_documents_downloaded_before_agent": True,
        "source_target_outcomes_seen": False,
        "hidden_outcomes_seen": False,
        "public_starter_mean_nmse": float(metrics["mean_nmse"]),
        "benchmark_manifest_sha256": _sha256(benchmark_root / "build_manifest.json"),
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(compiled),
        "reference_screen_sha256": canonical_sha256(protocol),
        "arms": list(manifests),
        "tree_sha256_before_manifest": _tree_sha256(root),
    }
    atomic_write_json(root / "build_manifest.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(benchmark=args.benchmark, audit=args.audit, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
