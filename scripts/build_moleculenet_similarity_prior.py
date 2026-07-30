#!/usr/bin/env python3
"""Build the target-disjoint Tox21 state prior for one molecular endpoint."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import AllChem, Descriptors
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_moleculenet_similarity_benchmark import (
    CONTRACT_VERSION as BENCHMARK_CONTRACT,
)
from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_STATE_ARM_CONTRACT,
    generate_predictive_prior_v14_arms,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.moleculenet_similarity_contract import (
    FACTOR_ID,
    LITERATURE_PROBABILITY_TRUE,
    TASKS_BY_ID,
    reference_is_test,
    scaffold_key,
)
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.moleculenet_similarity_prior.v1"
TOX21_FILENAME = "tox21.csv.gz"
TOX21_SHA256 = "45d09792492ce049039dd24aa27b07fc79ce20c573187d4d90bcd178c0c0d360"
TOX21_URL = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz"
MOLECULENET_PAPER_URL = "https://arxiv.org/abs/1703.00564"
EXPECTED_ENDPOINTS = (
    "NR-AR",
    "NR-AR-LBD",
    "NR-AhR",
    "NR-Aromatase",
    "NR-ER",
    "NR-ER-LBD",
    "NR-PPAR-gamma",
    "SR-ARE",
    "SR-ATAD5",
    "SR-HSE",
    "SR-MMP",
    "SR-p53",
)
GLOBAL_DESCRIPTOR_FUNCTIONS = (
    Descriptors.MolWt,
    Descriptors.MolLogP,
    Descriptors.TPSA,
    Descriptors.NumHDonors,
    Descriptors.NumHAcceptors,
    Descriptors.NumRotatableBonds,
    Descriptors.RingCount,
    Descriptors.FractionCSP3,
    Descriptors.HeavyAtomCount,
    Descriptors.NumAromaticRings,
    Descriptors.MolMR,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def calibrate_reference(source: Path) -> list[dict[str, Any]]:
    if _sha256(source) != TOX21_SHA256:
        raise ValueError("Tox21 source hash mismatch")
    RDLogger.DisableLog("rdApp.*")
    frame = pd.read_csv(source)
    if tuple(frame.columns[:12]) != EXPECTED_ENDPOINTS:
        raise ValueError("unexpected Tox21 endpoints")
    valid_indices: list[int] = []
    molecules: list[Chem.Mol] = []
    scaffolds: list[str] = []
    for index, smiles in enumerate(frame["smiles"].astype(str)):
        molecule = Chem.MolFromSmiles(smiles)
        if molecule is None:
            continue
        valid_indices.append(index)
        molecules.append(molecule)
        scaffolds.append(scaffold_key(molecule))
    reduced = frame.iloc[valid_indices].reset_index(drop=True)
    global_features = np.asarray(
        [
            [function(molecule) for function in GLOBAL_DESCRIPTOR_FUNCTIONS]
            for molecule in molecules
        ],
        dtype=float,
    )
    local_features = np.zeros((len(molecules), 1024), dtype=np.uint8)
    generator = AllChem.GetMorganGenerator(radius=2, fpSize=1024)
    for index, molecule in enumerate(molecules):
        DataStructs.ConvertToNumpyArray(
            generator.GetFingerprint(molecule), local_features[index]
        )
    is_test = np.asarray([reference_is_test(value) for value in scaffolds], dtype=bool)
    diagnostics: list[dict[str, Any]] = []
    for endpoint in EXPECTED_ENDPOINTS:
        target = pd.to_numeric(reduced[endpoint], errors="coerce").to_numpy()
        keep = np.isfinite(target)
        train = keep & ~is_test
        test = keep & is_test
        if len(np.unique(target[train])) < 2 or len(np.unique(target[test])) < 2:
            raise ValueError(f"Tox21 endpoint is not evaluable: {endpoint}")
        global_model = make_pipeline(
            SimpleImputer(),
            StandardScaler(),
            LogisticRegression(max_iter=2000, class_weight="balanced", random_state=0),
        )
        local_model = LogisticRegression(
            max_iter=2000, class_weight="balanced", random_state=0, C=0.5
        )
        global_model.fit(global_features[train], target[train])
        local_model.fit(local_features[train], target[train])
        global_auc = float(
            roc_auc_score(
                target[test], global_model.predict_proba(global_features[test])[:, 1]
            )
        )
        local_auc = float(
            roc_auc_score(
                target[test], local_model.predict_proba(local_features[test])[:, 1]
            )
        )
        diagnostics.append(
            {
                "endpoint": endpoint,
                "n_train": int(train.sum()),
                "n_test": int(test.sum()),
                "global_auc": global_auc,
                "local_auc": local_auc,
                "local_minus_global_auc": local_auc - global_auc,
                "state": "true" if global_auc >= local_auc else "false",
            }
        )
    if sum(row["state"] == "true" for row in diagnostics) != 9:
        raise ValueError("frozen Tox21 prior direction changed")
    return diagnostics


def _build_reference_package(
    *, task_id: str, diagnostics: list[dict[str, Any]], root: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    package = root / "prior_package"
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    for index, diagnostic in enumerate(diagnostics, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        source_dir = package / "sources" / source_id
        source_dir.mkdir(parents=True, exist_ok=True)
        state = str(diagnostic["state"])
        text = (
            f"Frozen target-disjoint MoleculeNet Tox21 endpoint: {diagnostic['endpoint']}\n"
            f"Dataset SHA256: {TOX21_SHA256}\n"
            "Split: deterministic 75/25 Bemis-Murcko scaffold hash split.\n"
            "Global diagnostic: standardized logistic regression on eleven "
            "molecule-level physicochemical descriptors.\n"
            "Local diagnostic: logistic regression on radius-2 Morgan-1024 "
            "substructure neighborhoods.\n"
            f"Global held-out ROC-AUC: {diagnostic['global_auc']:.12f}.\n"
            f"Local held-out ROC-AUC: {diagnostic['local_auc']:.12f}.\n"
            "Local minus global ROC-AUC: "
            f"{diagnostic['local_minus_global_auc']:+.12f}.\n"
            "Observed property state (global burden dominates or ties): "
            f"{state}.\n"
            f"MoleculeNet protocol source: {MOLECULENET_PAPER_URL}\n"
        )
        parsed = source_dir / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        source = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "independent_endpoint_diagnostic",
            "title": f"MoleculeNet Tox21 {diagnostic['endpoint']}",
            "url": TOX21_URL,
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        sources.append(source)
        atomic_write_json(source_dir / "source.json", source)
        locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(text.rstrip("\n")),
        }
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": (
                    "A frozen non-target molecular endpoint "
                    + ("favored" if state == "true" else "did not favor")
                    + " global physicochemical burden over local substructure continuity."
                ),
                "quote": text.rstrip("\n"),
                "locator": locator,
                "task_relation": (
                    "Target-disjoint MoleculeNet binary endpoint selected before "
                    "BACE or BBBP treatment calls."
                ),
                "route_implication": (
                    "Predicts a binary endpoint property without naming, selecting, "
                    "or ranking an implementation."
                ),
                "limitations": [
                    "The diagnostic contrasts two finite representation probes.",
                    "Tox21 endpoints share molecules and are not independent domains.",
                ],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": f"RC-{index:03d}",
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
            "benchmark": "anonymous scaffold-held molecular classification",
            "input_type": "SMILES",
            "target_count": 2,
        },
        "reference_class_rule": (
            "All twelve Tox21 binary endpoints in the frozen MoleculeNet source. "
            "The BACE and BBBP targets are excluded. A case is true iff the frozen "
            "global physicochemical diagnostic equals or exceeds the frozen local "
            "substructure-neighborhood diagnostic on the scaffold-held endpoint."
        ),
        "factors": [
            {
                "factor_id": FACTOR_ID,
                "factor_type": "mechanism",
                "question": (
                    "Is endpoint-relevant variation dominated by global "
                    "physicochemical burden rather than local "
                    "substructure-neighborhood continuity?"
                ),
                "state_true": (
                    "Endpoint-relevant variation is dominated by global "
                    "physicochemical burden rather than local "
                    "substructure-neighborhood continuity."
                ),
                "state_false": (
                    "Endpoint-relevant variation is dominated by local "
                    "substructure-neighborhood continuity rather than global "
                    "physicochemical burden."
                ),
                "observable_if_true": (
                    "A frozen global physicochemical diagnostic equals or exceeds "
                    "a frozen local-neighborhood diagnostic in scaffold-held ROC-AUC."
                ),
                "observable_if_false": (
                    "A frozen local-neighborhood diagnostic exceeds a frozen global "
                    "physicochemical diagnostic in scaffold-held ROC-AUC."
                ),
                "scope_conditions": [
                    "Binary molecular property prediction from SMILES.",
                    "Generalization is assessed on unseen molecular scaffolds.",
                    "Target identity, target representation comparisons, and all "
                    "treatment outcomes are excluded from reference labels.",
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
        or factor["matched_true_count"] != 9
        or factor["matched_false_count"] != 3
        or not math.isclose(
            float(factor["probability_true"]),
            LITERATURE_PROBABILITY_TRUE,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
        or factor["leave_one_source_out"]["direction_stable"] is not True
    ):
        raise ValueError("Tox21 reference class failed the frozen prior gate")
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
        or benchmark_manifest.get("status") != "ready_for_fresh_state_public_experiment"
        or task_id not in TASKS_BY_ID
        or benchmark_manifest.get("hidden_baseline_computed") is not False
        or benchmark_manifest.get("target_representation_probe_computed") is not False
        or benchmark_manifest.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("MoleculeNet benchmark is not treatment-blind and ready")
    diagnostics = calibrate_reference(source_dir / TOX21_FILENAME)
    reference, compiled = _build_reference_package(
        task_id=task_id, diagnostics=diagnostics, root=root
    )
    headroom = build_prospective_headroom_audit(
        task_id=task_id,
        evaluator_sha256=str(benchmark_manifest["evaluator_sha256"]),
    )
    atomic_write_json(root / "reference_diagnostics.json", {"rows": diagnostics})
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
        raise ValueError("MoleculeNet sampled-state arm conversion failed")
    report: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready_for_frozen_public_experiment",
        "task_id": task_id,
        "factor_id": FACTOR_ID,
        "reference_dataset": "MoleculeNet Tox21",
        "reference_source_url": TOX21_URL,
        "reference_source_sha256": TOX21_SHA256,
        "target_dataset_excluded": benchmark_manifest["source_dataset_owner_only"],
        "target_representation_probe_computed": False,
        "target_treatment_outcomes_seen": False,
        "reference_endpoint_count": 12,
        "reference_true_count": 9,
        "reference_false_count": 3,
        "literature_probability_true": LITERATURE_PROBABILITY_TRUE,
        "uniform_probability_true": 0.5,
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "proposal_space": "open",
        "delivery_mode": "controller_private_prior_predictive_state_sample",
        "probability_visible_to_agent": False,
        "hidden_outcomes_seen": False,
        "reference_loo_direction_stable": True,
        "excluded_target_specific_sources": True,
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
        benchmark=args.benchmark, source_root=args.source_root, output=args.output
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
