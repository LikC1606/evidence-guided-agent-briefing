#!/usr/bin/env python3
"""Condition the frozen ordered-shape reference prior on official target documentation."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.source_conditioned_predictive_prior import condition_predictive_prior
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


UCI_API_URL = "https://archive.ics.uci.edu/api/dataset?id=166"
UCI_PAGE_URL = "https://archive.ics.uci.edu/dataset/166/hill+valley"
UCI_DATASET_DOI = "10.24432/C5JC8P"
UCI_SNAPSHOT_SHA256 = "3ae92d2f174ff8b3148131cf966d0ea642828f48f6f4e4a99930778b178489f9"
FACTOR_ID = "P001"
SOURCE_ID = "S009"
EVIDENCE_ID = "E009"
SENSITIVITY_LOWER_BOUND = 0.9
FALSE_POSITIVE_UPPER_BOUND = 0.1


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_uci_snapshot(path: Path) -> dict[str, Any]:
    if _sha256(path) != UCI_SNAPSHOT_SHA256:
        raise ValueError("UCI Hill-Valley source snapshot hash mismatch")
    payload = _load(path)
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("UCI snapshot has no dataset payload")
    additional = data.get("additional_info")
    if not isinstance(additional, dict):
        raise ValueError("UCI snapshot has no additional information")
    checks = {
        "uci_id": data.get("uci_id") == 166,
        "name": data.get("name") == "Hill-Valley",
        "repository_url": data.get("repository_url") == UCI_PAGE_URL,
        "doi": data.get("dataset_doi") == UCI_DATASET_DOI,
        "characteristic": "Sequential" in data.get("characteristics", []),
        "abstract": "100 points on a two-dimensional graph" in str(data.get("abstract")),
        "variable_info": "Binary {0, 1} representing {valley, hill}" in str(
            additional.get("variable_info")
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError("UCI source semantics mismatch: " + ", ".join(failed))
    return data


def _append_target_source(
    *,
    package: Path,
    snapshot: Path,
    source_data: dict[str, Any],
    replace_existing: bool = False,
) -> dict[str, Any]:
    evidence_path = package / "evidence.json"
    evidence = _load(evidence_path)
    source_matches = [
        index
        for index, row in enumerate(evidence.get("sources", []))
        if row.get("source_id") == SOURCE_ID
    ]
    evidence_matches = [
        index
        for index, row in enumerate(evidence.get("evidence", []))
        if row.get("evidence_id") == EVIDENCE_ID
    ]
    if len(source_matches) > 1 or len(evidence_matches) > 1:
        raise ValueError("target source or evidence is duplicated")
    if bool(source_matches or evidence_matches) != bool(
        source_matches and evidence_matches
    ):
        raise ValueError("target source and evidence presence disagree")
    if source_matches and not replace_existing:
        raise ValueError("target source is already present")
    source_root = package / "sources" / SOURCE_ID
    source_root.mkdir(parents=True, exist_ok=replace_existing)
    shutil.copy2(snapshot, source_root / "raw.json")
    additional = source_data["additional_info"]
    abstract = str(source_data["abstract"]).strip()
    variable_info = str(additional["variable_info"]).strip()
    parsed_text = (
        "Official UCI Machine Learning Repository dataset documentation\n"
        f"Dataset: {source_data['name']} (UCI ID {source_data['uci_id']})\n"
        f"Repository URL: {UCI_PAGE_URL}\n"
        f"DOI: {UCI_DATASET_DOI}\n"
        f"Characteristic: {', '.join(source_data['characteristics'])}\n"
        f"Abstract: {abstract}\n"
        f"Variable information: {variable_info}\n"
    )
    parsed = source_root / "parsed.md"
    parsed.write_text(parsed_text, encoding="utf-8", newline="\n")
    source_record = {
        "source_id": SOURCE_ID,
        "status": "retained",
        "acquisition_kind": "official_target_dataset_documentation",
        "title": "UCI Hill-Valley dataset documentation",
        "url": UCI_PAGE_URL,
        "parsed_artifact": "parsed.md",
        "sha256": _sha256(parsed),
    }
    atomic_write_json(source_root / "source.json", source_record)
    quote = parsed_text.rstrip("\n")
    evidence_record = {
        "evidence_id": EVIDENCE_ID,
        "source_id": SOURCE_ID,
        "evidence_kind": "fact",
        "claim": (
            "The official task documentation says each row is an ordered 100-point "
            "trace and the binary class distinguishes valley from hill."
        ),
        "quote": quote,
        "locator": {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(quote),
        },
        "task_relation": (
            "Direct official documentation for the source dataset from which both "
            "anonymous benchmark tasks were frozen."
        ),
        "route_implication": (
            "Supports the ordered level-relative excursion state without selecting "
            "an algorithm, feature map, or implementation."
        ),
        "limitations": [
            "The documentation establishes task semantics, not the best model.",
            "One official record is one correlated source observation, not multiple cases.",
        ],
        "confidence": "high",
        "review_status": "accepted",
    }
    if source_matches:
        evidence["sources"][source_matches[0]] = source_record
        evidence["evidence"][evidence_matches[0]] = evidence_record
    else:
        evidence["sources"].append(source_record)
        evidence["evidence"].append(evidence_record)
    atomic_write_json(evidence_path, evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    return evidence


def build(
    *,
    suite_root: Path,
    source_snapshot: Path,
    output: Path,
    repair_existing: bool = False,
) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    snapshot = source_snapshot.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists() and not repair_existing:
        raise FileExistsError(destination)
    decision_path = suite / "NATIVE_HEADROOM_DECISION.json"
    reference_build_path = suite / "ORDERED_REFERENCE_PRIOR_BUILD.json"
    decision = _load(decision_path)
    reference_build = _load(reference_build_path)
    if decision.get("status") != "admitted":
        raise ValueError("source conditioning is blocked by Native headroom")
    if decision.get("treatment_outcomes_seen") is not False:
        raise ValueError("source conditioning must precede treatment outcomes")
    if reference_build.get("reference_prior_probability") != 0.3:
        raise ValueError("unexpected frozen UCR base prior")
    if reference_build.get("treatment_outcomes_seen") is not False:
        raise ValueError("reference prior was not treatment-blind")
    source_data = _validate_uci_snapshot(snapshot)
    task_ids = [str(value) for value in reference_build.get("task_ids", [])]
    if len(task_ids) != 2:
        raise ValueError("ordered-shape conditioning requires two frozen tasks")

    task_rows: list[dict[str, object]] = []
    conditioned_probabilities: set[float] = set()
    for task_id in task_ids:
        task_root = suite / task_id
        package = task_root / "prior_package"
        evidence = _append_target_source(
            package=package,
            snapshot=snapshot,
            source_data=source_data,
            replace_existing=repair_existing,
        )
        reference_path = task_root / "reference_class_cases.json"
        reference = _load(reference_path)
        reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
        binding_errors = validate_reference_evidence_bindings(reference, evidence)
        if binding_errors:
            raise ValueError("; ".join(binding_errors))
        atomic_write_json(reference_path, reference)
        base_prior = compile_reference_class_predictive_prior(reference)
        base_probability = float(base_prior["factors"][0]["probability_true"])
        if base_probability != 0.3:
            raise ValueError("target documentation changed the base reference count")
        atomic_write_json(task_root / "predictive_prior_reference_base.json", base_prior)
        conditioned, audit = condition_predictive_prior(
            base_prior,
            observations=[
                {
                    "factor_id": FACTOR_ID,
                    "source_id": SOURCE_ID,
                    "evidence_id": EVIDENCE_ID,
                    "observation": "supports_true",
                    "source_scope": "official_documentation_for_the_frozen_target_source",
                    "sensitivity_lower_bound": SENSITIVITY_LOWER_BOUND,
                    "false_positive_upper_bound": FALSE_POSITIVE_UPPER_BOUND,
                }
            ],
        )
        atomic_write_json(package / "source_conditioning.json", audit)
        atomic_write_json(task_root / "predictive_prior_preview.json", conditioned)
        probability = float(conditioned["factors"][0]["probability_true"])
        conditioned_probabilities.add(probability)
        task_rows.append(
            {
                "task_id": task_id,
                "evidence_snapshot_sha256": canonical_sha256(evidence),
                "reference_cases_sha256": canonical_sha256(reference),
                "base_predictive_prior_sha256": canonical_sha256(base_prior),
                "source_conditioning_sha256": canonical_sha256(audit),
                "conditioned_predictive_prior_sha256": canonical_sha256(conditioned),
                "base_probability_true": base_probability,
                "conditioned_probability_true": probability,
            }
        )
    if len(conditioned_probabilities) != 1:
        raise ValueError("conditioned task probabilities disagree")
    conditioned_probability = next(iter(conditioned_probabilities))
    report: dict[str, object] = {
        "contract_version": "egab.pmlb_ordered_shape_conditioned_prior_build.v1",
        "status": "ready",
        "task_ids": task_ids,
        "factor_id": FACTOR_ID,
        "base_prior_role": "context_mismatched_non_target_ucr_base_rate",
        "base_probability_true": 0.3,
        "source_update_role": "one_direct_official_target_source_observation",
        "source_api_url": UCI_API_URL,
        "source_page_url": UCI_PAGE_URL,
        "source_doi": UCI_DATASET_DOI,
        "source_snapshot_sha256": _sha256(snapshot),
        "source_sensitivity_lower_bound": SENSITIVITY_LOWER_BOUND,
        "source_false_positive_upper_bound": FALSE_POSITIVE_UPPER_BOUND,
        "source_likelihood_ratio_lower_bound": (
            SENSITIVITY_LOWER_BOUND / FALSE_POSITIVE_UPPER_BOUND
        ),
        "conditioned_probability_true": conditioned_probability,
        "source_independence_count": 1,
        "agent_source_observation_visible": False,
        "agent_probability_visible": False,
        "proposal_space": "open",
        "online_prior_update": False,
        "source_headroom_decision_sha256": _sha256(decision_path),
        "source_reference_prior_build_sha256": _sha256(reference_build_path),
        "tasks": task_rows,
        "treatment_arms_generated": False,
        "treatment_outcomes_seen": False,
        "automatic_retry": False,
        "pre_treatment_artifact_repair": repair_existing,
        "next_action": "freeze_common_random_numbers",
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite-root", type=Path, required=True)
    parser.add_argument("--source-snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repair-existing", action="store_true")
    args = parser.parse_args(argv)
    report = build(
        suite_root=args.suite_root,
        source_snapshot=args.source_snapshot,
        output=args.output,
        repair_existing=args.repair_existing,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
