#!/usr/bin/env python3
"""Audit whether EGAB-Lite source clusters are independent source families."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite_task_admission import (
    MINIMUM_INDEPENDENT_SOURCE_FAMILIES,
)
from scripts.reference_class_predictive_prior import (
    validate_reference_class_cases,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SOURCE_FAMILY_MANIFEST_CONTRACT = "egab.source_family_manifest.v1"
SOURCE_INDEPENDENCE_AUDIT_CONTRACT = "egab.source_independence_audit.v1"
MANIFEST_FIELDS = {
    "contract_version",
    "task_id",
    "evidence_scope",
    "target_source_ids",
    "sources",
}
SOURCE_FIELDS = {
    "source_id",
    "source_cluster_id",
    "source_family_id",
    "external_task_relevant",
}


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.expanduser().resolve().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _counted_sources(reference_cases: dict[str, Any]) -> dict[str, str]:
    counted: dict[str, str] = {}
    for factor in reference_cases["factors"]:
        for case in factor["cases"]:
            if not (
                case["context_match"]
                and case["explicit_support"]
                and case["state"] in {"true", "false"}
            ):
                continue
            source_id = str(case["source_id"])
            cluster_id = case.get("source_cluster_id")
            if not _text(cluster_id):
                raise ValueError(
                    "EGAB-Lite source independence requires source_cluster_id "
                    "on every counted case"
                )
            previous = counted.get(source_id)
            if previous is not None and previous != cluster_id:
                raise ValueError("one source_id cannot belong to multiple clusters")
            counted[source_id] = str(cluster_id)
    return counted


def _validate_manifest(
    manifest: dict[str, Any], *, task_id: str, counted: dict[str, str]
) -> list[dict[str, Any]]:
    if manifest.get("contract_version") != SOURCE_FAMILY_MANIFEST_CONTRACT:
        raise ValueError("invalid source family manifest contract")
    if set(manifest) != MANIFEST_FIELDS:
        raise ValueError("source family manifest fields do not match")
    if manifest.get("task_id") != task_id:
        raise ValueError("source family manifest task_id mismatch")
    if not _text(manifest.get("evidence_scope")):
        raise ValueError("source family manifest evidence_scope must be non-empty")
    target_source_ids = manifest.get("target_source_ids")
    if (
        not isinstance(target_source_ids, list)
        or not all(_text(value) for value in target_source_ids)
        or len(target_source_ids) != len(set(target_source_ids))
    ):
        raise ValueError("target_source_ids must be unique non-empty strings")
    rows = manifest.get("sources")
    if not isinstance(rows, list) or not rows:
        raise ValueError("source family manifest sources must be non-empty")
    by_source: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != SOURCE_FIELDS:
            raise ValueError("source family manifest source fields do not match")
        if not all(
            _text(row.get(field))
            for field in ("source_id", "source_cluster_id", "source_family_id")
        ):
            raise ValueError("source family identifiers must be non-empty")
        if type(row.get("external_task_relevant")) is not bool:
            raise ValueError("external_task_relevant must be boolean")
        source_id = str(row["source_id"])
        if source_id in by_source:
            raise ValueError("source family manifest source_id values must be unique")
        by_source[source_id] = row
    if not set(counted) <= set(by_source):
        raise ValueError("source family manifest must cover every counted source")
    for source_id, cluster_id in counted.items():
        if by_source[source_id]["source_cluster_id"] != cluster_id:
            raise ValueError("source family manifest cluster mapping mismatch")
    return [by_source[source_id] for source_id in sorted(counted)]


def build_lite_source_independence_audit(
    *,
    reference_cases: dict[str, Any],
    source_family_manifest: dict[str, Any],
) -> dict[str, object]:
    errors = validate_reference_class_cases(reference_cases)
    if errors:
        raise ValueError("; ".join(errors))
    task_id = str(reference_cases["task_id"])
    counted = _counted_sources(reference_cases)
    rows = _validate_manifest(
        source_family_manifest,
        task_id=task_id,
        counted=counted,
    )

    cluster_to_family: dict[str, str] = {}
    family_to_clusters: dict[str, set[str]] = {}
    for row in rows:
        cluster_id = str(row["source_cluster_id"])
        family_id = str(row["source_family_id"])
        previous = cluster_to_family.get(cluster_id)
        if previous is not None and previous != family_id:
            raise ValueError("one source cluster cannot belong to multiple families")
        cluster_to_family[cluster_id] = family_id
        family_to_clusters.setdefault(family_id, set()).add(cluster_id)

    target_sources = set(source_family_manifest["target_source_ids"])
    target_leakage = bool(target_sources & set(counted))
    family_count = len(family_to_clusters)
    clusters_are_families = all(
        len(cluster_ids) == 1 for cluster_ids in family_to_clusters.values()
    )
    evidence_scope = str(source_family_manifest["evidence_scope"])
    all_external = all(bool(row["external_task_relevant"]) for row in rows)
    reasons: list[str] = []
    if target_leakage:
        reasons.append("target_source_leakage_detected")
    if family_count < MINIMUM_INDEPENDENT_SOURCE_FAMILIES:
        reasons.append("insufficient_independent_source_families")
    if not clusters_are_families:
        reasons.append("source_clusters_are_not_independent_source_families")
    if evidence_scope != "external_task_relevant":
        reasons.append("evidence_not_external_task_relevant")
    if not all_external:
        reasons.append("source_marked_not_external_task_relevant")

    return {
        "contract_version": SOURCE_INDEPENDENCE_AUDIT_CONTRACT,
        "task_id": task_id,
        "reference_cases_sha256": canonical_sha256(reference_cases),
        "source_family_manifest_sha256": canonical_sha256(source_family_manifest),
        "source_independence_unit": "source_family_id",
        "counted_source_count": len(counted),
        "counted_source_cluster_count": len(cluster_to_family),
        "independent_source_family_count": family_count,
        "minimum_independent_source_families": (
            MINIMUM_INDEPENDENT_SOURCE_FAMILIES
        ),
        "source_clusters_are_independent_families": clusters_are_families,
        "target_leakage_detected": target_leakage,
        "evidence_scope": evidence_scope,
        "all_sources_external_task_relevant": all_external,
        "positive_efficacy_eligible": not reasons,
        "reason_codes": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-cases", required=True, type=Path)
    parser.add_argument("--source-family-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    output = args.output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    audit = build_lite_source_independence_audit(
        reference_cases=_load_json(args.reference_cases),
        source_family_manifest=_load_json(args.source_family_manifest),
    )
    atomic_write_json(output, audit)
    print(json.dumps(audit, ensure_ascii=True, sort_keys=True))
    return 0 if audit["positive_efficacy_eligible"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
