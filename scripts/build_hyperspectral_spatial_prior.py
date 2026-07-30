#!/usr/bin/env python3
"""Build a source-grounded additive spatial-context prior for one HSI task."""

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

from scripts.build_hyperspectral_spatial_benchmark import (
    CONTRACT_VERSION as BENCHMARK_CONTRACT,
)
from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_STATE_ARM_CONTRACT,
    generate_predictive_prior_v14_arms,
)
from scripts.hyperspectral_spatial_contract import (
    FACTOR_ID,
    LITERATURE_PROBABILITY_TRUE,
    TASKS_BY_ID,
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


CONTRACT_VERSION = "egab.hyperspectral_spatial_prior.v1"
CONTEXTUAL_PDF = "contextual_cnn_1604.03519.pdf"
CONTEXTUAL_PDF_SHA256 = (
    "4b707b7ee21d308026ec6c94a8ff93bbaadc3ffefe2eef5c13d1cf2e010ebcf9"
)
HYBRIDSN_PDF = "hybridsn_1902.06701.pdf"
HYBRIDSN_PDF_SHA256 = (
    "1f2c4037e98f9206a484f32d6218501aa6f8f2be7f26b680b360bec2caad8955"
)
SST_METADATA = "sst_10.3390_rs13030498_semantic_scholar.json"
SST_METADATA_SHA256 = (
    "765e3ca7ae7fa35ad0f6c780f7a097022ffa44f26db7f283b6138fe6ce8c5ec2"
)
SSAN_METADATA = "ssan_10.3390_rs11080963_openalex.json"
SSAN_METADATA_SHA256 = (
    "02ef06a3b3ab88651502231c7bc6c2ba5988839e233b9ba128d1cd66415bb614"
)
FDSSC_METADATA = "fdssc_10.3390_rs10071068_openalex.json"
FDSSC_METADATA_SHA256 = (
    "e1d64202e3aa24abfc4d5868c3ed645cda26c06a52d415e1554551e415f86d59"
)
CONTEXTUAL_URL = "https://arxiv.org/abs/1604.03519"
HYBRIDSN_URL = "https://arxiv.org/abs/1902.06701"
SST_URL = "https://doi.org/10.3390/rs13030498"
SSAN_URL = "https://doi.org/10.3390/rs11080963"
FDSSC_URL = "https://doi.org/10.3390/rs10071068"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _source_specs(source_root: Path) -> list[dict[str, Any]]:
    contextual = source_root / CONTEXTUAL_PDF
    hybrid = source_root / HYBRIDSN_PDF
    sst = source_root / SST_METADATA
    ssan = source_root / SSAN_METADATA
    fdssc = source_root / FDSSC_METADATA
    expected = {
        contextual: CONTEXTUAL_PDF_SHA256,
        hybrid: HYBRIDSN_PDF_SHA256,
        sst: SST_METADATA_SHA256,
        ssan: SSAN_METADATA_SHA256,
        fdssc: FDSSC_METADATA_SHA256,
    }
    for path, digest in expected.items():
        if not path.is_file() or _sha256(path) != digest:
            raise ValueError(f"frozen HSI source hash mismatch: {path.name}")
    sst_payload = _load(sst)
    abstract = str(sst_payload.get("abstract") or "")
    if (
        sst_payload.get("title")
        != "Spatial-Spectral Transformer for Hyperspectral Image Classification"
        or "CNN is used to extract the spatial features" not in abstract
        or "capture sequential spectra relationships" not in abstract
    ):
        raise ValueError("unexpected SST source metadata")
    ssan_payload = _load(ssan)
    ssan_words = ssan_payload.get("abstract_inverted_index")
    if (
        ssan_payload.get("title")
        != "Spectral-Spatial Attention Networks for Hyperspectral Image Classification"
        or not isinstance(ssan_words, dict)
        or not {"spatial", "spectral", "neighboring", "relevance"}.issubset(ssan_words)
    ):
        raise ValueError("unexpected SSAN source metadata")
    fdssc_payload = _load(fdssc)
    fdssc_words = fdssc_payload.get("abstract_inverted_index")
    if (
        fdssc_payload.get("title")
        != "A Fast Dense Spectral\u2013Spatial Convolution Network Framework for Hyperspectral Images Classification"
        or not isinstance(fdssc_words, dict)
        or not {"spatial", "spectral", "features", "hyperspectral"}.issubset(
            fdssc_words
        )
    ):
        raise ValueError("unexpected FDSSC source metadata")
    return [
        {
            "source_id": "S001",
            "title": "Going Deeper With Contextual CNN for Hyperspectral Image Classification",
            "url": CONTEXTUAL_URL,
            "raw_path": contextual,
            "raw_sha256": CONTEXTUAL_PDF_SHA256,
            "observations": [
                {
                    "evidence_id": "E004",
                    "state": "false",
                    "text": (
                        "The same study reports a boundary failure mode: larger "
                        "portions of false positives occur near class boundaries, "
                        "and contextual spillover is a major source of performance "
                        "degradation there."
                    ),
                    "relation": (
                        "Direct counterevidence that local context is not uniformly "
                        "reliable when neighboring pixels cross class boundaries."
                    ),
                },
            ],
        },
        {
            "source_id": "S002",
            "title": "HybridSN: Exploring 3D-2D CNN Feature Hierarchy for Hyperspectral Image Classification",
            "url": HYBRIDSN_URL,
            "raw_path": hybrid,
            "raw_sha256": HYBRIDSN_PDF_SHA256,
            "observations": [
                {
                    "evidence_id": "E002",
                    "state": "true",
                    "text": (
                        "The study states that hyperspectral classification depends "
                        "on both spatial and spectral information and reports useful "
                        "joint spatial-spectral representations across multiple "
                        "benchmark scenes."
                    ),
                    "relation": (
                        "Independent task-domain evidence that local spatial signal "
                        "can complement ordered spectra."
                    ),
                }
            ],
        },
        {
            "source_id": "S004",
            "title": "Spectral-Spatial Attention Networks for Hyperspectral Image Classification",
            "url": SSAN_URL,
            "raw_path": ssan,
            "raw_sha256": SSAN_METADATA_SHA256,
            "observations": [
                {
                    "evidence_id": "E001",
                    "state": "true",
                    "text": (
                        "The study treats continuous spectral correlations and "
                        "spatial relevance between neighboring pixels as jointly "
                        "class-relevant and reports competitive hyperspectral "
                        "classification performance."
                    ),
                    "relation": (
                        "Independent task-domain evidence for incremental local "
                        "context conditional on spectra."
                    ),
                }
            ],
        },
        {
            "source_id": "S005",
            "title": "A Fast Dense Spectral-Spatial Convolution Network Framework for Hyperspectral Images Classification",
            "url": FDSSC_URL,
            "raw_path": fdssc,
            "raw_sha256": FDSSC_METADATA_SHA256,
            "observations": [
                {
                    "evidence_id": "E005",
                    "state": "true",
                    "text": (
                        "The study reports that jointly learned spectral-spatial "
                        "features carry useful information for hyperspectral image "
                        "classification across multiple benchmark datasets."
                    ),
                    "relation": (
                        "Independent task-domain support for spatial information as "
                        "a complement to central spectra."
                    ),
                }
            ],
        },
        {
            "source_id": "S003",
            "title": "Spatial-Spectral Transformer for Hyperspectral Image Classification",
            "url": SST_URL,
            "raw_path": sst,
            "raw_sha256": SST_METADATA_SHA256,
            "observations": [
                {
                    "evidence_id": "E003",
                    "state": "true",
                    "text": (
                        "The study treats spatial features and long-range spectral "
                        "relationships as complementary information and reports "
                        "competitive classification results on three widely used "
                        "hyperspectral datasets."
                    ),
                    "relation": (
                        "Independent source support for combining rather than "
                        "substituting spatial and spectral information."
                    ),
                }
            ],
        },
    ]


def _build_reference_package(
    *, task_id: str, source_root: Path, root: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    package = root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    case_index = 0
    source_specs = _source_specs(source_root)
    if (
        len(source_specs) != 5
        or sum(len(row["observations"]) for row in source_specs) != 5
    ):
        raise ValueError("HSI prior requires five independent source observations")
    for source_spec in source_specs:
        source_id = str(source_spec["source_id"])
        source_dir = package / "sources" / source_id
        source_dir.mkdir(parents=True, exist_ok=True)
        sections = [
            f"Title: {source_spec['title']}",
            f"URL: {source_spec['url']}",
            f"Frozen raw artifact SHA256: {source_spec['raw_sha256']}",
            "",
        ]
        locators: dict[str, dict[str, int | str]] = {}
        cursor = len("\n".join(sections))
        for observation in source_spec["observations"]:
            text = str(observation["text"])
            start = cursor
            sections.append(text)
            cursor += len(text) + 1
            locators[str(observation["evidence_id"])] = {
                "artifact": "parsed.md",
                "character_start": start,
                "character_end": start + len(text),
            }
        parsed_text = "\n".join(sections).rstrip() + "\n"
        parsed = source_dir / "parsed.md"
        parsed.write_text(parsed_text, encoding="utf-8", newline="\n")
        shutil.copy2(
            Path(source_spec["raw_path"]), source_dir / Path(source_spec["raw_path"]).name
        )
        source = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "task_relevant_preoutcome_literature",
            "title": source_spec["title"],
            "url": source_spec["url"],
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(source)
        atomic_write_json(source_dir / "source.json", source)
        for observation in source_spec["observations"]:
            case_index += 1
            evidence_id = str(observation["evidence_id"])
            state = str(observation["state"])
            locator = locators[evidence_id]
            evidence_rows.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": source_id,
                    "evidence_kind": "fact",
                    "claim": str(observation["text"]),
                    "quote": str(observation["text"]),
                    "locator": locator,
                    "task_relation": str(observation["relation"]),
                    "route_implication": (
                        "Describes an uncertain conditional data property. It does "
                        "not name, select, or rank an implementation."
                    ),
                    "limitations": [
                        "The source studies use their own sampling protocols.",
                        "The observation does not establish the state of the frozen endpoint.",
                    ],
                    "confidence": "high" if state == "true" else "medium",
                    "review_status": "accepted",
                }
            )
            cases.append(
                {
                    "case_id": f"RC-{case_index:03d}",
                    "state": state,
                    "source_id": source_id,
                    "evidence_id": evidence_id,
                    "context_match": True,
                    "explicit_support": True,
                    "locator": locator,
                }
            )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": task_id,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {
            "benchmark": "spatial-tile-held hyperspectral scene classification",
            "input_type": "ordered spectral cube with pixel coordinates",
            "target_count": 2,
        },
        "reference_class_rule": (
            "Five explicit pre-task observations from five frozen hyperspectral "
            "sources. A case is true when it supports class-relevant spatial "
            "information conditional on spectra and false when it documents a "
            "spatial-context failure mode. No target labels or EGAB outcomes enter "
            "the cases."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "property",
                "question": (
                    "Does local spatial context contain stable class-relevant "
                    "information conditional on the central pixel spectrum?"
                ),
                "state_true": (
                    "Local neighboring spectra contain stable class-relevant "
                    "information beyond the central pixel spectrum. This is an "
                    "incremental property: the central spectrum remains relevant."
                ),
                "state_false": (
                    "Local neighboring spectra do not add stable class-relevant "
                    "information beyond the central pixel spectrum because boundary "
                    "mixing offsets local homogeneity. The central spectrum remains relevant."
                ),
                "observable_if_true": (
                    "Conditioning on unlabeled local neighborhoods can improve "
                    "spatial-tile-held balanced accuracy while retaining central-spectrum information."
                ),
                "observable_if_false": (
                    "Conditioning on unlabeled local neighborhoods does not improve "
                    "spatial-tile-held balanced accuracy once central-spectrum information is retained."
                ),
                "scope_conditions": [
                    "A single hyperspectral scene supplies ordered spectra and coordinates.",
                    "Train, public, and hidden labels occupy disjoint spatial tiles.",
                    "The property concerns incremental information, not a choice between exclusive routes.",
                    "The hypothesis and implementation spaces remain open.",
                ],
                "cases": cases,
            }
        ],
    }
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    compiled = compile_reference_class_predictive_prior(reference)
    factor = compiled["factors"][0]
    if (
        compiled["prior_readiness"] != "ready"
        or factor["matched_true_count"] != 4
        or factor["matched_false_count"] != 1
        or not math.isclose(
            float(factor["probability_true"]),
            LITERATURE_PROBABILITY_TRUE,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
        or factor["leave_one_source_out"]["direction_stable"] is not True
    ):
        raise ValueError("HSI additive-property prior failed the frozen gate")
    return reference, compiled


def build(*, benchmark: Path, source_root: Path, output: Path) -> dict[str, Any]:
    benchmark_root = benchmark.expanduser().resolve()
    source_dir = source_root.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    benchmark_manifest = _load(benchmark_root / "build_manifest.json")
    task_id = str(benchmark_manifest.get("task_id") or "")
    if (
        benchmark_manifest.get("contract_version") != BENCHMARK_CONTRACT
        or benchmark_manifest.get("status")
        != "ready_for_additive_state_public_experiment"
        or task_id not in TASKS_BY_ID
        or benchmark_manifest.get("hidden_baseline_computed") is not False
        or benchmark_manifest.get("target_spatial_increment_probe_computed") is not False
        or benchmark_manifest.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("HSI benchmark is not treatment-blind and ready")
    reference, compiled = _build_reference_package(
        task_id=task_id, source_root=source_dir, root=root
    )
    headroom = build_prospective_headroom_audit(
        task_id=task_id,
        evaluator_sha256=str(benchmark_manifest["evaluator_sha256"]),
    )
    atomic_write_json(root / "reference_class_cases.json", reference)
    atomic_write_json(root / "predictive_prior_preview.json", compiled)
    atomic_write_json(root / "predictive_headroom_audit.json", headroom)
    manifests = generate_predictive_prior_v14_arms(
        package_root=root / "prior_package",
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=headroom,
        output_root=root / "arms",
        include_permuted=False,
    )
    if set(manifests) != {
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
    } or any(
        row.get("contract_version") != PREDICTIVE_STATE_ARM_CONTRACT
        for row in manifests.values()
    ):
        raise ValueError("HSI sampled-state arm conversion failed")
    report: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_frozen_public_experiment",
        "task_id": task_id,
        "factor_id": FACTOR_ID,
        "reference_source_count": 5,
        "reference_case_count": 5,
        "reference_true_count": 4,
        "reference_false_count": 1,
        "literature_probability_true": LITERATURE_PROBABILITY_TRUE,
        "uniform_probability_true": 0.5,
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "proposal_space": "open",
        "delivery_mode": "controller_private_prior_predictive_state_sample",
        "probability_visible_to_agent": False,
        "hidden_outcomes_seen": False,
        "target_treatment_outcomes_seen": False,
        "target_spatial_increment_probe_computed": False,
        "reference_loo_direction_stable": True,
        "target_specific_task_domain_sources_used": True,
        "target_labels_or_scores_used_in_prior": False,
        "property_is_incremental_not_exclusive": True,
        "benchmark_manifest_sha256": _sha256(benchmark_root / "build_manifest.json"),
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(compiled),
        "arm_tree_sha256": _tree_sha256(root / "arms"),
    }
    atomic_write_json(root / "build_manifest.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, type=Path)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(
        benchmark=args.benchmark,
        source_root=args.source_root,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
