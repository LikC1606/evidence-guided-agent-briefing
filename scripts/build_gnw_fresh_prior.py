#!/usr/bin/env python3
"""Retarget the frozen directed-network reference class to fresh GNW."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_arms import generate_predictive_prior_v13_arms
from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.source_conditioned_predictive_prior import condition_predictive_prior
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "anon-directed-network-gnw-fresh-v1"
FACTOR_ID = "P_nonlinear_directed_response"
EXPECTED_BASE_PROBABILITY = 0.8
EXPECTED_LITERATURE_PROBABILITY = 0.923076923077
ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")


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


def retarget_reference_class(
    source: dict[str, Any], *, evidence: dict[str, Any], protocol: dict[str, Any]
) -> dict[str, Any]:
    reference = copy.deepcopy(source)
    reference["task_id"] = TASK_ID
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    reference["target_context"] = {
        "benchmark": "anonymous directed-interaction ranking",
        "rows": 100,
        "feature_count": 100,
        "feature_type": "simultaneously perturbed steady-state measurements",
        "target_type": "ranked directed graph",
    }
    factor = reference["factors"][0]
    frozen = protocol["prior"]
    factor["factor_id"] = FACTOR_ID
    factor["factor_type"] = frozen["factor_type"]
    factor["question"] = (
        "Does nonlinear target-conditional response structure carry material "
        "directed-interaction information beyond linear effects?"
    )
    factor["state_true"] = frozen["state_true"]
    factor["state_false"] = frozen["state_false"]
    factor["scope_conditions"] = list(frozen["scope_conditions"])
    return reference


def build(
    *, source_task: Path, benchmark: Path, protocol_path: Path, output: Path
) -> dict[str, Any]:
    source = source_task.expanduser().resolve()
    benchmark_root = benchmark.expanduser().resolve()
    protocol_file = protocol_path.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    benchmark_manifest = _load(benchmark_root / "build_manifest.json")
    protocol = _load(protocol_file)
    if benchmark_manifest.get("task_id") != TASK_ID:
        raise ValueError("fresh GNW benchmark task mismatch")
    if benchmark_manifest.get("status") != "ready_for_prior_package":
        raise ValueError("fresh GNW benchmark is not ready for prior compilation")
    if benchmark_manifest.get("hidden_cases_generated") is not False:
        raise ValueError("hidden GNW cases must remain ungenerated")

    package = root / "prior_package"
    package.mkdir(parents=True)
    shutil.copytree(source / "prior_package" / "sources", package / "sources")
    evidence = _load(source / "prior_package" / "evidence.json")
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    source_reference = _load(source / "reference_class_cases.json")
    reference = retarget_reference_class(
        source_reference, evidence=evidence, protocol=protocol
    )
    binding_errors = validate_reference_evidence_bindings(reference, evidence)
    if binding_errors:
        raise ValueError("; ".join(binding_errors))
    base = compile_reference_class_predictive_prior(reference)
    base_probability = float(base["factors"][0]["probability_true"])
    if abs(base_probability - EXPECTED_BASE_PROBABILITY) > 1e-12:
        raise ValueError(f"unexpected GNW base probability: {base_probability}")
    conditioned, conditioning = condition_predictive_prior(
        base,
        observations=[
            {
                "factor_id": FACTOR_ID,
                "source_id": "S009",
                "evidence_id": "E009",
                "observation": "supports_true",
                "source_scope": "official_documentation_for_frozen_target_generator",
                "sensitivity_lower_bound": 0.75,
                "false_positive_upper_bound": 0.25,
            }
        ],
    )
    literature_probability = float(conditioned["factors"][0]["probability_true"])
    if abs(literature_probability - EXPECTED_LITERATURE_PROBABILITY) > 1e-12:
        raise ValueError(
            f"unexpected GNW literature probability: {literature_probability}"
        )
    headroom = build_prospective_headroom_audit(
        task_id=TASK_ID,
        evaluator_sha256=str(benchmark_manifest["evaluator_sha256"]),
    )
    atomic_write_json(root / "reference_class_cases.json", reference)
    atomic_write_json(root / "predictive_prior_reference_base.json", base)
    atomic_write_json(root / "predictive_prior_preview.json", conditioned)
    atomic_write_json(root / "predictive_headroom_audit.json", headroom)
    atomic_write_json(package / "source_conditioning.json", conditioning)
    manifests = generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=conditioned,
        headroom_audit=headroom,
        output_root=root / "arms",
        include_permuted=False,
    )
    if tuple(manifests) != ARMS:
        raise ValueError(f"unexpected fresh GNW arms: {tuple(manifests)}")
    report: dict[str, Any] = {
        "contract_version": "egab.gnw_fresh_prior_build.v1",
        "status": "ready_for_deepscientist",
        "task_id": TASK_ID,
        "factor_id": FACTOR_ID,
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "proposal_space": "open",
        "base_probability_true": base_probability,
        "literature_probability_true": literature_probability,
        "uniform_probability_true": 0.5,
        "arms": list(manifests),
        "benchmark_manifest_sha256": _sha256(benchmark_root / "build_manifest.json"),
        "protocol_sha256": _sha256(protocol_file),
        "evidence_snapshot_sha256": reference["evidence_snapshot_sha256"],
        "reference_cases_sha256": canonical_sha256(reference),
        "conditioned_prior_sha256": canonical_sha256(conditioned),
        "headroom_status": headroom["status"],
        "tree_sha256_before_manifest": _tree_sha256(root),
    }
    atomic_write_json(root / "build_manifest.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-task", type=Path, required=True)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(
        source_task=args.source_task,
        benchmark=args.benchmark,
        protocol_path=args.protocol,
        output=args.output,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
