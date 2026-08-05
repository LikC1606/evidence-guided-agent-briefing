#!/usr/bin/env python3
"""Freeze and audit a 3-arm x 3-replicate x 1-round EGAB-Lite canary."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite import (
    LITE_MAIN_ARMS,
    validate_egab_lite_arm_manifest,
    validate_lite_predictive_prior_card,
)
from scripts.egab_lite_task_admission import CONTRACT_VERSION as ADMISSION_CONTRACT
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


CANARY_CONTRACT = "egab.egab_lite_canary.v2"
CONTROLLER_CASE_FIELDS = {
    "case_id",
    "state",
    "context_match",
    "explicit_support",
    "source_cluster_id",
}


def _startup_seed(task_id: str, framework: str, replicate_index: int) -> int:
    payload = f"{task_id}|{framework}|{replicate_index}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") % (2**31)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _contains_controller_case_fields(value: object) -> bool:
    if isinstance(value, dict):
        return bool(CONTROLLER_CASE_FIELDS & set(value)) or any(
            _contains_controller_case_fields(child) for child in value.values()
        )
    if isinstance(value, list):
        return any(_contains_controller_case_fields(child) for child in value)
    return False


def _without_probability_values(card: dict[str, Any]) -> dict[str, Any]:
    projected = json.loads(json.dumps(card))
    for row in projected.get("properties", []):
        if isinstance(row, dict):
            row.pop("probability_true", None)
            row.pop("probability_false", None)
    return projected


def _audit_arms(arms_root: Path) -> dict[str, object]:
    findings: list[str] = []
    manifests: dict[str, dict[str, Any]] = {}
    stores: dict[str, dict[str, Any]] = {}
    packets: dict[str, dict[str, Any]] = {}
    cards: dict[str, dict[str, Any]] = {}
    for arm in LITE_MAIN_ARMS:
        root = arms_root / arm
        try:
            manifest = _load(root / "arm_manifest.json")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            findings.append(f"{arm}:invalid_manifest:{exc}")
            continue
        manifests[arm] = manifest
        findings.extend(
            f"{arm}:{error}" for error in validate_egab_lite_arm_manifest(manifest)
        )
        for row in manifest.get("files", []):
            if not isinstance(row, dict):
                findings.append(f"{arm}:invalid_file_manifest_row")
                continue
            relative = Path(str(row.get("path") or ""))
            path = root.joinpath(*relative.parts)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not path.is_file()
                or _sha256(path) != row.get("sha256")
            ):
                findings.append(f"{arm}:file_hash_mismatch:{relative.as_posix()}")
        if arm == "NATIVE":
            for name in ("evidence_store.json", "evidence_packet.json", "task_start_prior.json"):
                if (root / name).exists():
                    findings.append(f"NATIVE:forbidden_agent_context:{name}")
            continue
        try:
            store = _load(root / "evidence_store.json")
            packet = _load(root / "evidence_packet.json")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            findings.append(f"{arm}:invalid_evidence_context:{exc}")
            continue
        stores[arm] = store
        packets[arm] = packet
        findings.extend(
            f"{arm}:{error}"
            for error in validate_local_evidence_store(store, root=root)
        )
        if canonical_sha256(packet) != manifest.get("evidence_packet_sha256"):
            findings.append(f"{arm}:evidence_packet_hash_mismatch")
        if _contains_controller_case_fields(store) or (
            _contains_controller_case_fields(packet)
        ):
            findings.append(f"{arm}:controller_case_labels_visible")
        if arm == "LITERATURE_PRIOR":
            try:
                card = _load(root / "task_start_prior.json")
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                findings.append(f"{arm}:invalid_prior_card:{exc}")
            else:
                cards[arm] = card
                findings.extend(
                    f"{arm}:{error}"
                    for error in validate_lite_predictive_prior_card(card)
                )

    if len(stores) == len(LITE_MAIN_ARMS) - 1:
        if len({canonical_sha256(value) for value in stores.values()}) != 1:
            findings.append("non_native_evidence_stores_are_not_identical")
        if len({canonical_sha256(value) for value in packets.values()}) != 1:
            findings.append("non_native_evidence_packets_are_not_identical")
    task_ids = {str(row.get("task_id") or "") for row in manifests.values()}
    reference_hashes = {
        str(row.get("reference_cases_sha256") or "")
        for row in manifests.values()
    }
    if len(task_ids) != 1 or "" in task_ids:
        findings.append("arm_task_identities_do_not_match")
    if len(reference_hashes) != 1 or "" in reference_hashes:
        findings.append("arm_reference_case_identities_do_not_match")
    return {
        "status": "passed" if not findings else "failed",
        "findings": findings,
        "task_id": next(iter(task_ids)) if len(task_ids) == 1 else None,
        "reference_cases_sha256": (
            next(iter(reference_hashes)) if len(reference_hashes) == 1 else None
        ),
        "arm_manifest_sha256": {
            arm: canonical_sha256(manifest) for arm, manifest in manifests.items()
        },
        "non_native_store_sha256": (
            canonical_sha256(next(iter(stores.values()))) if stores else None
        ),
        "non_native_packet_sha256": (
            canonical_sha256(next(iter(packets.values()))) if packets else None
        ),
    }


def _audit_admission(
    admission: dict[str, Any], arm_audit: dict[str, object]
) -> dict[str, object]:
    findings: list[str] = []
    if admission.get("contract_version") != ADMISSION_CONTRACT:
        findings.append("invalid_task_admission_contract")
    if admission.get("status") != "admitted":
        findings.append("task_admission_not_admitted")
    if admission.get("positive_efficacy_campaign_permitted") is not True:
        findings.append("positive_efficacy_campaign_not_permitted")
    if admission.get("selection_basis") != "treatment_blind_pre_endpoint":
        findings.append("task_admission_selection_basis_is_not_treatment_blind")
    if admission.get("open_action_audit_used_for_selection") is not False:
        findings.append("open_action_audit_was_used_for_task_selection")
    if admission.get("task_id") != arm_audit.get("task_id"):
        findings.append("task_admission_arm_task_mismatch")
    if admission.get("reference_cases_sha256") != arm_audit.get(
        "reference_cases_sha256"
    ):
        findings.append("task_admission_arm_reference_cases_mismatch")
    hashes = admission.get("input_artifact_sha256")
    if not isinstance(hashes, dict) or not all(
        isinstance(hashes.get(name), str)
        and len(str(hashes[name])) == 64
        for name in (
            "prior_finalization",
            "source_independence_audit",
            "native_screen",
        )
    ):
        findings.append("task_admission_input_hashes_are_incomplete")
    return {
        "status": "passed" if not findings else "failed",
        "findings": findings,
        "task_admission_sha256": canonical_sha256(admission),
    }


def build_egab_lite_canary(
    *,
    arms_root: Path,
    task_admission_path: Path,
    framework: str,
    randomization_seed: int,
    output_path: Path,
) -> dict[str, object]:
    root = arms_root.expanduser().resolve()
    output = output_path.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"EGAB-Lite canary output already exists: {output}")
    if framework not in {"deepscientist", "autoresearch"}:
        raise ValueError("framework must be deepscientist or autoresearch")
    audit = _audit_arms(root)
    admission = _load(task_admission_path.expanduser().resolve())
    admission_audit = _audit_admission(admission, audit)
    ready = audit["status"] == "passed" and admission_audit["status"] == "passed"
    blocks = build_randomized_replicate_blocks(
        arms=LITE_MAIN_ARMS,
        replicate_ids=("r01", "r02", "r03"),
        randomization_seed=randomization_seed,
    )
    task_id = str(audit.get("task_id") or "")
    cells = [
        {
            "cell_id": f"{framework}-{row['replicate_id']}-{str(row['arm']).lower()}",
            "task_id": task_id or None,
            "framework": framework,
            "replicate_id": row["replicate_id"],
            "replicate_index": int(str(row["replicate_id"])[1:]),
            "block_id": row["block_id"],
            "block_position": row["block_position"],
            "arm": row["arm"],
            "round": 1,
            "round_budget": 1,
            "bundle": str((root / str(row["arm"])).resolve()),
            "model_sampling_seed": None,
            "startup_seed": (
                _startup_seed(
                    task_id,
                    framework,
                    int(str(row["replicate_id"])[1:]),
                )
                if task_id
                else None
            ),
            "phase": "development",
            "counted": False,
            "status": "planned" if ready else "blocked",
        }
        for row in blocks
    ]
    protocol: dict[str, object] = {
        "contract_version": CANARY_CONTRACT,
        "status": "ready" if ready else "blocked",
        "arms": list(LITE_MAIN_ARMS),
        "framework": framework,
        "randomization_seed": randomization_seed,
        "design": {
            "arm_count": len(LITE_MAIN_ARMS),
            "replicate_count": 3,
            "round_count": 1,
            "cell_count": len(LITE_MAIN_ARMS) * 3,
            "scheduled_model_calls_per_cell": 2,
            "metric_blind_repair_calls_per_cell_max": 0,
            "maximum_model_calls_per_cell": 2,
            "realized_model_calls_reported": True,
            "invalid_public_candidate_policy": (
                "restore_frozen_incumbent_zero_public_utility_without_repair"
            ),
            "agent_or_evaluator_failure_policy": (
                "abort_complete_block_without_selective_omission"
            ),
            "model_calls": "independent",
            "paired_model_seeds": False,
            "common_random_numbers": False,
        },
        "execution_binding": {
            "status": "required",
            "protocol_is_directly_executable": False,
            "missing_fields": [
                "workspace_seed",
                "metric_key",
                "baseline_metric",
                "evaluator_sha256",
                "runtime_resources",
            ],
        },
        "treatment_separation_audit": audit,
        "task_admission_audit": admission_audit,
        "cells": cells,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output, protocol)
    return protocol


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arms", required=True, type=Path)
    parser.add_argument("--task-admission", required=True, type=Path)
    parser.add_argument(
        "--framework", required=True, choices=("deepscientist", "autoresearch")
    )
    parser.add_argument("--randomization-seed", type=int, default=20260731)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    protocol = build_egab_lite_canary(
        arms_root=args.arms,
        task_admission_path=args.task_admission,
        framework=args.framework,
        randomization_seed=args.randomization_seed,
        output_path=args.output,
    )
    print(json.dumps(protocol, ensure_ascii=True, sort_keys=True))
    return 0 if protocol["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
