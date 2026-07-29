#!/usr/bin/env python3
"""Freeze the three admitted anonymous UCR targets as the EGAB V15 main set."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_predictive_prior_v15_arms import V15_ARMS
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.ucr_predictive_v15_main_set.v1"
SCREENING_CONTRACT = "egab.ucr_predictive_v15_queue_screening.v1"
V5_TASK_IDS = ("egab-v15q-sequence-01-v1", "egab-v15q-sequence-02-v1")
V6_TASK_IDS = ("egab-v15x-sequence-01-v1",)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_file_manifest(root: Path, rows: object) -> None:
    if not isinstance(rows, list) or not rows:
        raise ValueError("V15 agent seed manifest is missing")
    actual_paths: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("V15 agent seed manifest row is invalid")
        relative = str(row.get("path") or "")
        candidate = root.joinpath(*Path(relative).parts)
        if (
            not relative
            or Path(relative).is_absolute()
            or ".." in Path(relative).parts
            or not candidate.is_file()
            or candidate.stat().st_size != row.get("bytes")
            or _sha256(candidate) != row.get("sha256")
        ):
            raise ValueError(f"V15 agent seed manifest mismatch: {relative}")
        actual_paths.add(relative.replace("\\", "/"))
    disk_paths = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    }
    if actual_paths != disk_paths:
        raise ValueError("V15 agent seed has unbound or missing files")


def _screening_rows(
    summary_path: Path,
    *,
    expected_ids: tuple[str, ...],
    expected_status: str,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    summary = _load(summary_path)
    if (
        summary.get("contract_version") != SCREENING_CONTRACT
        or summary.get("status") != expected_status
        or summary.get("admitted_task_ids") != list(expected_ids)
        or summary.get("admitted_target_count") != len(expected_ids)
        or summary.get("target_agent_calls_seen") is not False
        or summary.get("hidden_metrics_computed") is not False
        or summary.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("V15 screening summary is not eligible for the main set")
    rows = {
        str(row.get("task_id")): row
        for row in summary.get("targets", [])
        if isinstance(row, dict) and row.get("status") == "admitted"
    }
    if set(rows) != set(expected_ids):
        raise ValueError("V15 admitted screening rows do not match the frozen task IDs")
    return summary, rows


def _target_row(
    *, task_id: str, target_root: Path, screening_row: dict[str, Any]
) -> dict[str, object]:
    target = target_root.expanduser().resolve() / task_id
    seed = target / "agent_seed"
    build_path = target / "BUILD_MANIFEST.json"
    admission_path = target / "benchmark_admission.json"
    audit_path = target / "ADMISSION_AUDIT.json"
    posterior_path = target / "task_posterior.json"
    for path in (build_path, admission_path, audit_path, posterior_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    build = _load(build_path)
    admission = _load(admission_path)
    audit = _load(audit_path)
    posterior = _load(posterior_path)
    if (
        build.get("task_id") != task_id
        or posterior.get("task_id") != task_id
        or admission.get("task_id") != task_id
        or admission.get("status") != "admitted"
        or admission.get("planned_rounds") != 3
        or build.get("target_agent_calls_seen") is not False
        or build.get("hidden_metrics_computed") is not False
        or build.get("public_metrics_computed") is not False
        or build.get("source_identity_agent_visible") is not False
        or audit.get("target_agent_calls_seen") is not False
        or audit.get("hidden_metrics_computed") is not False
    ):
        raise ValueError(f"V15 target is not frozen and admitted: {task_id}")
    expected_hashes = {
        build_path: screening_row.get("build_manifest_sha256"),
        admission_path: screening_row.get("benchmark_admission_sha256"),
        audit_path: screening_row.get("admission_audit_sha256"),
        posterior_path: screening_row.get("posterior_sha256"),
    }
    for path, expected in expected_hashes.items():
        if _sha256(path) != expected:
            raise ValueError(f"V15 screening binding mismatch: {path.name}")
    _verify_file_manifest(seed, build.get("agent_seed_manifest"))
    task_contract = _load(seed / "task_contract.json")
    if (
        task_contract.get("task_id") != task_id
        or task_contract.get("round_budget") != 3
        or task_contract.get("allowed_edit_surface") != ["method.py"]
        or task_contract.get("proposal_space") != "open_python_binary_classifier"
    ):
        raise ValueError(f"V15 task contract mismatch: {task_id}")
    return {
        "task_id": task_id,
        "target_root": str(target),
        "agent_seed_path": str(seed),
        "agent_seed_manifest_sha256": canonical_sha256(
            build["agent_seed_manifest"]
        ),
        "build_manifest_sha256": _sha256(build_path),
        "benchmark_admission_sha256": _sha256(admission_path),
        "admission_audit_sha256": _sha256(audit_path),
        "posterior_sha256": _sha256(posterior_path),
        "evaluator_sha256": build["evaluator_sha256"],
        "selection_key": screening_row["selection_key"],
        "native_headroom": screening_row["native_headroom"],
    }


def freeze_main_set(
    *,
    v5_summary_path: Path,
    v6_summary_path: Path,
    v5_target_root: Path,
    v6_target_root: Path,
    reference_build_audit: Path,
    arm_output_root: Path,
    output: Path,
) -> dict[str, object]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    v5_path = v5_summary_path.expanduser().resolve()
    v6_path = v6_summary_path.expanduser().resolve()
    _, v5_rows = _screening_rows(
        v5_path,
        expected_ids=V5_TASK_IDS,
        expected_status="queue_exhausted_before_treatment",
    )
    _, v6_rows = _screening_rows(
        v6_path,
        expected_ids=V6_TASK_IDS,
        expected_status="ready_for_treatment",
    )
    reference_path = reference_build_audit.expanduser().resolve()
    reference = _load(reference_path)
    reference_prior_path = reference_path.parent / "predictive_prior.json"
    reference_prior = _load(reference_prior_path)
    informative_factor_ids = [
        str(row.get("factor_id"))
        for row in reference_prior.get("factors", [])
        if isinstance(row, dict) and row.get("informative") is True
    ]
    if (
        reference.get("status") != "ready"
        or reference.get("informative_factor_count") != 2
        or informative_factor_ids != ["P001", "P003"]
        or reference.get("target_profile_seen") is not False
        or reference.get("target_outcomes_seen") is not False
        or reference.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("V15 reference prior is not the accepted frozen build")
    tasks = [
        *[
            _target_row(
                task_id=task_id,
                target_root=v5_target_root,
                screening_row=v5_rows[task_id],
            )
            for task_id in V5_TASK_IDS
        ],
        *[
            _target_row(
                task_id=task_id,
                target_root=v6_target_root,
                screening_row=v6_rows[task_id],
            )
            for task_id in V6_TASK_IDS
        ],
    ]
    report: dict[str, object] = {
        "contract_version": CONTRACT,
        "status": "frozen_before_arm_generation_or_agent_calls",
        "reference_build_audit_path": str(reference_path),
        "reference_build_audit_sha256": _sha256(reference_path),
        "reference_prior_path": str(reference_prior_path),
        "reference_prior_sha256": _sha256(reference_prior_path),
        "informative_factor_ids": informative_factor_ids,
        "screening_summaries": [
            {"path": str(v5_path), "sha256": _sha256(v5_path)},
            {"path": str(v6_path), "sha256": _sha256(v6_path)},
        ],
        "task_ids": [row["task_id"] for row in tasks],
        "task_count": len(tasks),
        "tasks": tasks,
        "arms": list(V15_ARMS),
        "rounds_per_cell": 3,
        "proposal_space": "open",
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "arm_output_root": str(arm_output_root.expanduser().resolve()),
        "target_agent_calls_seen": False,
        "hidden_metrics_computed": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v5-summary", type=Path, required=True)
    parser.add_argument("--v6-summary", type=Path, required=True)
    parser.add_argument("--v5-target-root", type=Path, required=True)
    parser.add_argument("--v6-target-root", type=Path, required=True)
    parser.add_argument("--reference-build-audit", type=Path, required=True)
    parser.add_argument("--arm-output-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_main_set(
        v5_summary_path=args.v5_summary,
        v6_summary_path=args.v6_summary,
        v5_target_root=args.v5_target_root,
        v6_target_root=args.v6_target_root,
        reference_build_audit=args.reference_build_audit,
        arm_output_root=args.arm_output_root,
        output=args.output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "task_ids": report["task_ids"],
                "arms": report["arms"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
