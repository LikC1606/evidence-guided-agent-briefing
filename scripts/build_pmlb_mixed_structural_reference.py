#!/usr/bin/env python3
"""Compile admitted factors from frozen mixed-PMLB structural diagnostics."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_mixed_replication_selection import (
    CONTRACT_VERSION as SELECTION_CONTRACT,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
)
from scripts.run_pmlb_mixed_structural_diagnostics import (
    CONTRACT_VERSION as DIAGNOSTICS_CONTRACT,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import compile_task_conditioned_prior
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.pmlb_mixed_structural_reference.v1"
REFERENCE_TASK_ID = "pmlb-mixed-n96-structural-reference-v1"
PMLB_URL = "https://github.com/EpistasisLab/pmlb"
CONTEXT = {
    "task_type": "binary_classification",
    "feature_value_type": "mixed_tabular",
    "feature_count_regime": "4_to_50",
    "train_size_regime": "n96",
}
CONTEXT_FIELDS = tuple(CONTEXT)

FACTOR_TEXT = {
    "P001": {
        "factor_id": "P001",
        "factor_type": "mechanism",
        "question": (
            "At a 96-label budget, is task-relevant joint structure learnable "
            "enough to improve ROC-AUC over additive scoring?"
        ),
        "state_true": (
            "A bounded joint-sensitive diagnostic improves mean held-out ROC-AUC "
            "by at least 0.01."
        ),
        "state_false": (
            "Additive scoring is competitive, or joint structure is not recoverable "
            "at the 96-label budget."
        ),
        "observable_if_true": (
            "A fixed depth-six joint-sensitive tree probe gains at least 0.01 mean "
            "held-out ROC-AUC over standardized additive logistic scoring."
        ),
        "observable_if_false": (
            "The same joint-sensitive probe gains less than 0.01 mean held-out "
            "ROC-AUC over additive scoring."
        ),
    },
    "P002": {
        "factor_id": "P002",
        "factor_type": "property",
        "question": (
            "At the available label budget, is stable predictive structure "
            "recoverable above pairwise interaction resolution?"
        ),
        "state_true": (
            "Predictive structure above pairwise resolution is recoverable from "
            "the available data."
        ),
        "state_false": (
            "Pairwise-or-lower structure is sufficient, or higher-order structure "
            "is not recoverable at the available label budget."
        ),
        "observable_if_true": (
            "A common-random-number depth-three tree probe gains at least 0.01 "
            "mean held-out ROC-AUC over its matched depth-two probe."
        ),
        "observable_if_false": (
            "The same depth-three probe gains less than 0.01 mean held-out ROC-AUC "
            "over the matched depth-two probe."
        ),
    },
}


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_inputs(
    selection: dict[str, Any], diagnostics: dict[str, Any], selection_path: Path
) -> None:
    if selection.get("contract_version") != SELECTION_CONTRACT:
        raise ValueError("invalid mixed selection contract")
    if diagnostics.get("contract_version") != DIAGNOSTICS_CONTRACT or diagnostics.get(
        "status"
    ) != "complete_frozen_selection_structural_diagnostics":
        raise ValueError("mixed structural diagnostics are not complete")
    if diagnostics.get("selection_sha256") != _sha256(selection_path):
        raise ValueError("mixed diagnostics use a different frozen selection")
    if diagnostics.get("diagnosed_task_count") != selection.get("task_count"):
        raise ValueError("mixed diagnostics do not cover the full selection")
    if diagnostics.get("source_family_count") != selection.get("source_family_count"):
        raise ValueError("mixed diagnostics source families differ from selection")
    if any(
        diagnostics.get(field) is not False
        for field in (
            "agent_calls_seen",
            "target_agent_metrics_computed",
            "treatment_outcomes_seen",
        )
    ):
        raise ValueError("mixed diagnostics contain agent or treatment outcomes")
    selected = {
        str(row["task_id"]): (
            str(row["dataset"]),
            str(row["source_family"]),
            str(row["dataset_file_sha256"]),
        )
        for row in selection["tasks"]
    }
    observed = {
        str(row["task_id"]): (
            str(row["dataset_owner_only"]),
            str(row["source_family"]),
            str(row["dataset_file_sha256"]),
        )
        for row in diagnostics["diagnostics"]
    }
    if observed != selected:
        raise ValueError("mixed diagnostics task identities differ from selection")


def _diagnostic_text(dataset: str, row: dict[str, Any]) -> tuple[str, str]:
    p001 = row["P001"]
    p002 = row["P002"]
    first = (
        f"Frozen mixed-PMLB reference case: {dataset}\n"
        "Protocol: five fixed stratified 96-row training subsamples; categorical "
        "features are one-hot encoded and ordered features are median-imputed and "
        "standardized from each training split.\n"
        "P001 diagnostic: additive logistic versus a bounded depth-six "
        "joint-sensitive tree ensemble.\n"
        f"Additive mean ROC-AUC: {p001['additive_auc_mean']:.6f}.\n"
        f"Joint mean ROC-AUC: {p001['joint_auc_mean']:.6f}.\n"
        f"Mean joint gain: {p001['gain_mean']:+.6f}.\n"
        f"P001 state at threshold {p001['gain_threshold']:.2f}: {p001['state']}."
    )
    second = (
        "P002 diagnostic: common-random-number depth-two versus depth-three tree "
        "ensembles with all other settings matched.\n"
        f"Depth-two mean ROC-AUC: {p002['depth2_auc_mean']:.6f}.\n"
        f"Depth-three mean ROC-AUC: {p002['depth3_auc_mean']:.6f}.\n"
        f"Mean depth-three gain: {p002['gain_mean']:+.6f}.\n"
        f"P002 state at threshold {p002['gain_threshold']:.2f}: {p002['state']}."
    )
    return first, second


def build_reference(
    *, selection_path: Path, diagnostics_path: Path, output: Path
) -> dict[str, Any]:
    selection_file = selection_path.expanduser().resolve()
    diagnostics_file = diagnostics_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    selection = _load(selection_file)
    diagnostics = _load(diagnostics_file)
    _validate_inputs(selection, diagnostics, selection_file)

    destination.mkdir(parents=True)
    package = destination / "prior_package"
    package.mkdir()
    sources: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    factor_cases: dict[str, list[dict[str, Any]]] = {"P001": [], "P002": []}
    contexts: dict[str, dict[str, object]] = {}
    groups: dict[str, str] = {}
    for index, row in enumerate(diagnostics["diagnostics"], start=1):
        dataset = str(row["dataset_owner_only"])
        source_id = f"S{index:03d}"
        source_root = package / "sources" / source_id
        source_root.mkdir(parents=True)
        first, second = _diagnostic_text(dataset, row)
        text = first + "\n\n" + second + "\n"
        parsed = source_root / "parsed.md"
        parsed.write_text(text, encoding="utf-8", newline="\n")
        source_record = {
            "source_id": source_id,
            "status": "retained",
            "acquisition_kind": "frozen_external_benchmark_case",
            "title": dataset,
            "url": (
                f"{PMLB_URL}/tree/{selection['source_commit']}/datasets/{dataset}"
            ),
            "parsed_artifact": "parsed.md",
            "sha256": _sha256(parsed),
        }
        atomic_write_json(source_root / "source.json", source_record)
        sources.append(source_record)
        first_locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(first),
        }
        second_start = len(first) + 2
        second_locator = {
            "artifact": "parsed.md",
            "character_start": second_start,
            "character_end": second_start + len(second),
        }
        for factor, evidence_id, locator, quote in (
            ("P001", f"E{index:03d}", first_locator, first),
            ("P002", f"E{100 + index:03d}", second_locator, second),
        ):
            state = str(row[factor]["state"])
            evidence_rows.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": source_id,
                    "evidence_kind": "fact",
                    "claim": (
                        f"The frozen mixed-tabular {factor} diagnostic produced "
                        f"state {state}."
                    ),
                    "quote": quote,
                    "locator": locator,
                    "task_relation": (
                        "Same frozen n=96 mixed-tabular binary-classification scope."
                    ),
                    "route_implication": (
                        "Predicts recoverable task structure without prescribing a "
                        "target algorithm or feature subset."
                    ),
                    "limitations": [
                        "The diagnostic state does not identify a target algorithm "
                        "or feature subset."
                    ],
                    "confidence": "high",
                    "review_status": "accepted",
                }
            )
            case_id = (
                f"RC-{index:03d}" if factor == "P001" else f"HO-RC-{index:03d}"
            )
            factor_cases[factor].append(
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
            contexts[case_id] = dict(CONTEXT)
            groups[case_id] = str(row["source_family"])

    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    scope = [
        "Binary classification with 4-50 mixed tabular features and 96 labels.",
        "Categorical and ordered feature semantics come only from frozen metadata.",
    ]
    candidate_reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": REFERENCE_TASK_ID,
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": dict(CONTEXT),
        "reference_class_rule": (
            "All tasks in the prospectively frozen metadata-only mixed-PMLB "
            "selection. Factors enter treatment only if source-family leave-one-out "
            "Brier score beats a uniform binary prior."
        ),
        "factors": [
            {
                **FACTOR_TEXT[factor],
                "scope_conditions": scope,
                "cases": factor_cases[factor],
            }
            for factor in ("P001", "P002")
        ],
    }
    errors = validate_reference_class_cases(candidate_reference)
    if errors:
        raise ValueError("; ".join(errors))
    _, candidate_prior, candidate_audit = compile_task_conditioned_prior(
        candidate_reference,
        case_contexts=contexts,
        required_context_fields=list(CONTEXT_FIELDS),
        factor_scope_context_fields={
            factor: list(CONTEXT_FIELDS) for factor in ("P001", "P002")
        },
        case_source_groups=groups,
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    admitted_ids = [
        str(row["factor_id"])
        for row in candidate_audit["factor_admission"]
        if row["status"] == "admitted"
    ]
    if not admitted_ids:
        raise ValueError("no mixed structural factor passed frozen admission")
    active_reference = copy.deepcopy(candidate_reference)
    active_reference["factors"] = [
        factor
        for factor in active_reference["factors"]
        if str(factor["factor_id"]) in admitted_ids
    ]
    active_case_ids = {
        str(case["case_id"])
        for factor in active_reference["factors"]
        for case in factor["cases"]
    }
    active_contexts = {
        case_id: context
        for case_id, context in contexts.items()
        if case_id in active_case_ids
    }
    active_groups = {
        case_id: group for case_id, group in groups.items() if case_id in active_case_ids
    }
    matched, prior, audit = compile_task_conditioned_prior(
        active_reference,
        case_contexts=active_contexts,
        required_context_fields=list(CONTEXT_FIELDS),
        factor_scope_context_fields={
            factor_id: list(CONTEXT_FIELDS) for factor_id in admitted_ids
        },
        case_source_groups=active_groups,
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    prior_errors = validate_reference_class_predictive_prior(prior)
    if prior_errors or audit["admitted_factor_count"] != len(admitted_ids):
        raise ValueError("; ".join(prior_errors or ["active factor admission changed"]))

    atomic_write_json(destination / "candidate_reference_class_cases.json", candidate_reference)
    atomic_write_json(destination / "candidate_predictive_prior.json", candidate_prior)
    atomic_write_json(destination / "candidate_factor_admission_audit.json", candidate_audit)
    atomic_write_json(destination / "reference_class_cases.json", matched)
    atomic_write_json(destination / "predictive_prior.json", prior)
    atomic_write_json(destination / "task_conditioning_audit.json", audit)
    probability_true = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in prior["factors"]
    }
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "frozen_admitted_mixed_structural_reference_ready",
        "selection_sha256": _sha256(selection_file),
        "diagnostics_sha256": _sha256(diagnostics_file),
        "task_count": int(selection["task_count"]),
        "source_family_count": int(selection["source_family_count"]),
        "candidate_factor_ids": ["P001", "P002"],
        "admitted_factor_ids": admitted_ids,
        "abstained_factor_ids": [
            factor for factor in ("P001", "P002") if factor not in admitted_ids
        ],
        "candidate_factor_admission": candidate_audit["factor_admission"],
        "probability_true": probability_true,
        "reference_class_cases_sha256": canonical_sha256(matched),
        "predictive_prior_sha256": canonical_sha256(prior),
        "task_conditioning_audit_sha256": canonical_sha256(audit),
        "factor_admission_rule_changed_after_diagnostics": False,
        "agent_calls_seen": False,
        "target_agent_metrics_computed": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(destination / "PMLB_MIXED_STRUCTURAL_REFERENCE_BUILD.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--diagnostics", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_reference(
        selection_path=args.selection,
        diagnostics_path=args.diagnostics,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
