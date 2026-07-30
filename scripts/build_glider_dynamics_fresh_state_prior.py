#!/usr/bin/env python3
"""Build the source-grounded sampled-state prior for fresh glider discovery."""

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


CONTRACT_VERSION = "egab.glider_dynamics_fresh_state_prior.v1"
TASK_ID = "glider_dynamics"
FACTOR_ID = "P_flight_angle_first_harmonic"
EXPECTED_LITERATURE_PROBABILITY = 3 / 4
SEARCH_SNAPSHOT_SHA256 = (
    "f489f48510abf539f239a2dd9511c66ce60439cf188cb014d80435d036654a5c"
)
ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")

SOURCE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "rank": 2,
        "arxiv_id": "2407.18056v2",
        "title": "Computing an Aircraft's Gliding Range and Minimal Return Altitude in Presence of Obstacles and Wind",
        "authors": "Giovanni Piccioli",
        "file_stem": "02_2407.18056v2",
        "pdf_sha256": "e9b8e044594d26b642f7eb85199a81ade0abe4448b1876f00a57ef49be36b45b",
        "text_sha256": "8f11c3588315a8065b9bb47d0cf60096df181813114aac5f08519346cee13ce7",
        "line_ranges": ((141, 166),),
        "state": "false",
        "source_group": "piccioli_range_model",
    },
    {
        "rank": 3,
        "arxiv_id": "1711.00716v1",
        "title": "Flight Trajectory Planning for Fixed-Wing Aircraft in Loss of Thrust Emergencies",
        "authors": "Saswata Paul; Frederick Hole; Alexandra Zytek; Carlos A. Varela",
        "file_stem": "03_1711.00716v1",
        "pdf_sha256": "97fbd9f975786ef33229370b3d03981b274ef3bb206dc25d7e76864e5472b9ee",
        "text_sha256": "b286bfbb3a519127e11f2f92159199c020f10faa32e4504947dffd64f37be039",
        "line_ranges": ((169, 200),),
        "state": "true",
        "source_group": "paul_loss_of_thrust_model",
    },
    {
        "rank": 5,
        "arxiv_id": "2607.23839v1",
        "title": "Flight Envelope Protection for a Hypersonic Glide Vehicle Using Adaptive Safety-Critical Control",
        "authors": "Johannes Autenrieb; Peter A. Fisher; Anuradha Annaswamy",
        "file_stem": "05_2607.23839v1",
        "pdf_sha256": "c853d6b04d2a9c072e46495c24d1dccb826a87111a058f28f23938c5cda3e3d8",
        "text_sha256": "adfd4a1950c4b286098144f2dedbcad34b741cea000dc812d8f9da51debe74e1",
        "line_ranges": ((950, 968), (975, 996)),
        "state": "true",
        "source_group": "autenrieb_hypersonic_glide_model",
    },
    {
        "rank": 6,
        "arxiv_id": "2604.22860v1",
        "title": "Airspeed Forward-Invariance for Unpowered Fixed-Wing Aircraft",
        "authors": "Huseyin Emre Tekaslan; Ella M. Atkins",
        "file_stem": "06_2604.22860v1",
        "pdf_sha256": "42e5e51fc3ceb1d806d9300d06424a7dcc58bf93aa4ce14923d38716290aea1f",
        "text_sha256": "7917cb7e7cddf20869948d292bba706892a9a7d7bb68833a3adb7802eb074828",
        "line_ranges": ((115, 140), (148, 154)),
        "state": "true",
        "source_group": "tekaslan_unpowered_airspeed_model",
    },
    {
        "rank": 8,
        "arxiv_id": "2605.15619v1",
        "title": "Wind-Aware Optimal Trajectory Planning for Efficient Gliding of Fixed-Wing Aerial Systems",
        "authors": "Luca Morando; Nishanth Bobbili; Giuseppe Loianno",
        "file_stem": "08_2605.15619v1",
        "pdf_sha256": "beed0dc9b90e6cf1aa00d7b38a959b20707ca9a8d26f45ab11a207e134f6a790",
        "text_sha256": "365f2f354035205e81b16072d1587bda4ae573dd3b6dc006608c5a78afdc333d",
        "line_ranges": ((102, 124), (148, 181)),
        "state": "true",
        "source_group": "morando_glide_planning_model",
    },
    {
        "rank": 9,
        "arxiv_id": "2304.06499v1",
        "title": "Altitude-Loss Optimal Glides in Engine Failure Emergencies -- Accounting for Ground Obstacles and Wind",
        "authors": "Daniel Segal; Aharon Bar-Gill; Nahum Shimkin",
        "file_stem": "09_2304.06499v1",
        "pdf_sha256": "6bd829f545935a34b70d367cf24acd41ca3d97fad822d3cdfaa61789f0a2ff17",
        "text_sha256": "572728574b8172fe994ffe8ae2c4216a4b757bf474ad91c6379e3bb4b12b8104",
        "line_ranges": ((922, 949),),
        "state": "true",
        "source_group": "segal_engine_out_model",
    },
)

INELIGIBLE_SCREEN = (
    {
        "rank": 1,
        "arxiv_id": "0905.2789v3",
        "title": "Neurobiologically Inspired Control of Engineered Flapping Flight",
        "reason": "The frozen title and abstract describe flapping-flight control with many interacting degrees of freedom, not a reduced gliding-flight model.",
        "pdf_downloaded": False,
    },
    {
        "rank": 4,
        "arxiv_id": "2007.03352v1",
        "title": "Modeling, Simulation and Implementation of a Bird-Inspired Morphing Wing Aircraft",
        "reason": "The paper analyzes steady aerodynamic coefficients and explicitly leaves unsteady flight control to future work; it does not provide a classifiable flight vector field.",
        "pdf_sha256": "8cbf3cc6f3c055be32fbedd4d9e0d5cc16e378cd944d8e79c8c76d110660680d",
        "text_sha256": "cc4e318e784da2e944775808ba1d63bde8318fa30020ac88ebd5df6fe4378ff3",
        "line_ranges": ((35, 42), (126, 146), (290, 296)),
    },
    {
        "rank": 7,
        "arxiv_id": "2304.07844v1",
        "title": "Aerodynamic performance of a tandem wing configuration inspired from dragonfly gliding flight for MAV application",
        "reason": "The frozen title and abstract concern aerodynamic performance rather than an explicit finite-dimensional flight vector field.",
        "pdf_downloaded": False,
    },
)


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
                    "The explicit gliding-flight model "
                    + (
                        "uses a flight-path, glide, or attitude angle with material first-harmonic dependence."
                        if state == "true"
                        else "represents direction as a vector control without an angular state or material first-harmonic dependence."
                    )
                ),
                "quote": parsed_text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "A non-target finite-dimensional gliding-flight model retained by "
                    "the frozen arXiv query and eligibility rule."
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
            "benchmark": "anonymous reduced two-state nonlinear dynamics discovery",
            "state_count": 2,
            "proposal_space": "open symbolic expressions",
            "target_source_excluded": True,
        },
        "reference_class_rule": (
            "Inspect the frozen arXiv relevance ranking for the preregistered gliding-flight "
            "query and retain the first six papers that themselves provide an explicit "
            "finite-dimensional gliding-flight ODE or reduced equation of motion. Label "
            "flight-path, glide, or attitude angles with material sine/cosine dependence "
            "true and models without such an angular state false. Collapse overlapping "
            "provenance groups to one Beta pseudo-count before compilation."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "mechanism",
                "question": (
                    "Does one state behave as a flight-path or attitude angle, making "
                    "first-harmonic dependence material to the vector field?"
                ),
                "state_true": (
                    "At least one anonymous state is likely angle-like, and first-harmonic "
                    "sine/cosine dependence is material to the vector field."
                ),
                "state_false": (
                    "Neither anonymous state is likely angle-like, so first-harmonic "
                    "dependence is not expected to be material to the vector field."
                ),
                "observable_if_true": (
                    "On public data, adding first-harmonic features for one state should "
                    "reduce structured residuals across both rate equations."
                ),
                "observable_if_false": (
                    "On public data, first-harmonic features should not add stable explanatory "
                    "value beyond a nonperiodic state description."
                ),
                "scope_conditions": [
                    "The task remains an anonymous reduced two-state dynamical system.",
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
        or factor["matched_true_count"] != 5
        or factor["matched_false_count"] != 1
        or factor["matched_source_count"] != 6
        or not math.isclose(
            float(factor["probability_true"]),
            EXPECTED_LITERATURE_PROBABILITY,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
        or factor["leave_one_source_out"]["direction_stable"] is not True
    ):
        raise ValueError("glider reference class failed the frozen prior gate")
    protocol = {
        "contract_version": "egab.glider_dynamics_reference_screen.v1",
        "status": "frozen_before_target_agent_calls",
        "query_snapshot_sha256": expected_search_sha256,
        "eligible_document_count": len(source_specs),
        "true_document_count": sum(row["state"] == "true" for row in source_specs),
        "false_document_count": sum(row["state"] == "false" for row in source_specs),
        "provenance_group_count": len(set(group_by_case.values())),
        "posterior_true_group_count": 5,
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
        raise ValueError("glider benchmark identity mismatch")
    if (
        metrics.get("status") != "ok"
        or float(metrics.get("mean_nmse", 0.0)) <= 0.1
        or int(metrics.get("solved_count", 0)) != 0
    ):
        raise ValueError("glider public starter does not have material headroom")
    leaked = {
        token
        for token in (
            "periodic",
            "bounded",
            "non-monotone",
            "trigonometric",
            "angular",
            "angle",
            "attitude",
            "flight-path",
            "orientation",
            "phase-like",
            "sine",
            "cosine",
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
        raise ValueError("glider sampled-state arm generation failed")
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
