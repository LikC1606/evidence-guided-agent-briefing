#!/usr/bin/env python3
"""Run and analyze the frozen fresh-target mixed-PMLB campaign."""

from __future__ import annotations

import argparse
import concurrent.futures
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_pmlb_mixed_prospective_pilot import (
    ARMS,
    CAMPAIGN_CONTRACT,
)
from scripts.run_fixed_prior_campaign import _execution_codex_config_sha256
from scripts.run_pmlb_mixed_action_canary import (
    _candidate_source,
    _mechanism_family,
)
from scripts.run_pmlb_mixed_loo_campaign import _execute_cell
from scripts.run_pmlb_structural_loo_campaign import _round_root
from scripts.task_prior_contracts import atomic_write_json


LEDGER_CONTRACT = "egab.pmlb_mixed_prospective_ledger.v1"
ANALYSIS_CONTRACT = "egab.pmlb_mixed_prospective_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact_one_sided_sign_flip(deltas: list[float]) -> float:
    if not deltas or any(not math.isfinite(value) for value in deltas):
        raise ValueError("finite source-family deltas are required")
    observed = sum(deltas) / len(deltas)
    magnitudes = [abs(value) for value in deltas]
    values = [
        sum(sign * magnitude for sign, magnitude in zip(signs, magnitudes, strict=True))
        / len(magnitudes)
        for signs in itertools.product((-1.0, 1.0), repeat=len(magnitudes))
    ]
    tolerance = 1e-15
    return sum(value >= observed - tolerance for value in values) / len(values)


def verify_campaign(campaign_path: Path, campaign: dict[str, Any]) -> None:
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT or campaign.get(
        "status"
    ) != "frozen_confirmatory_before_agent_calls":
        raise ValueError("prospective campaign is not confirmatory-frozen")
    required = {
        "development_only": False,
        "paper_evidence": True,
        "fresh_target_labels_used_to_fit_prior": False,
        "fresh_target_treatment_outcomes_seen": False,
        "candidate_set_used": False,
        "reranking_used": False,
        "utility_bridge_used": False,
        "online_prior_update": False,
        "proposal_action_required": True,
    }
    if any(campaign.get(field) is not expected for field, expected in required.items()):
        raise ValueError("prospective campaign violates the frozen treatment contract")
    if (
        campaign.get("task_count") != 10
        or campaign.get("source_family_count") != 9
        or campaign.get("cell_count") != 40
        or len(campaign.get("cells", [])) != 40
        or campaign.get("replicates_per_task_arm") != 2
    ):
        raise ValueError("prospective campaign dimensions changed")
    if tuple(campaign.get("arms", [])) != ARMS:
        raise ValueError("prospective campaign arms changed")
    codex = Path(str(campaign["codex_binary"])).resolve()
    if _sha256(codex) != campaign.get("codex_binary_sha256"):
        raise ValueError("frozen Codex binary changed")
    home = Path(str(campaign["execution_codex_home"])).resolve()
    if _execution_codex_config_sha256(home / "config.toml") != campaign.get(
        "execution_codex_config_sha256"
    ):
        raise ValueError("frozen Codex config changed")
    code_root = Path(__file__).resolve().parent
    for name, expected in campaign.get("source_code_sha256", {}).items():
        if _sha256(code_root / str(name)) != expected:
            raise ValueError(f"frozen prospective source changed: {name}")
    package = Path(str(campaign["package_root"])).resolve()
    evidence_by_task: dict[str, set[str]] = {}
    for row in campaign["cells"]:
        task_id = str(row["task_id"])
        task = package / task_id
        if _sha256(task / "build_manifest.json") != row["task_build_manifest_sha256"]:
            raise ValueError("prospective task build changed")
        contract = _load(task / "agent_seed" / "task_contract.json")
        if (
            contract.get("proposal_action_required") is not True
            or contract.get("development_only") is not False
            or not isinstance(contract.get("visible_feature_types"), dict)
        ):
            raise ValueError("prospective task context changed")
        arm = package / str(row["arm_bundle_path"])
        if _sha256(arm / "arm_manifest.json") != row["arm_manifest_sha256"]:
            raise ValueError("prospective arm changed")
        manifest = _load(arm / "arm_manifest.json")
        if manifest.get("evidence_packet_sha256") != row["evidence_packet_sha256"]:
            raise ValueError("prospective evidence packet changed")
        evidence_by_task.setdefault(task_id, set()).add(
            str(row["evidence_packet_sha256"])
        )
    if any(len(values) != 1 for values in evidence_by_task.values()):
        raise ValueError("prospective arms do not share evidence within task")
    if not campaign_path.is_file():
        raise FileNotFoundError(campaign_path)


def analyze(
    *, campaign: dict[str, Any], run_root: Path, ledger: dict[str, Any]
) -> dict[str, Any]:
    if (
        ledger.get("contract_version") != LEDGER_CONTRACT
        or ledger.get("status") != "terminal"
        or ledger.get("cell_count") != campaign.get("cell_count")
    ):
        raise ValueError("prospective ledger is not terminal")
    rows: list[dict[str, Any]] = []
    for cell in ledger["cells"]:
        root = _round_root(run_root, str(cell["cell_id"]))
        validation = cell.get("validation") or {}
        base_row: dict[str, Any] = {
            "task_id": str(cell["task_id"]),
            "source_family": str(cell["source_family"]),
            "arm": str(cell["arm"]),
            "replicate_id": int(cell["replicate_id"]),
            "cell_id": str(cell["cell_id"]),
            "valid": validation.get("status") == "valid",
            "metric_value": validation.get("metric_value"),
        }
        required = (
            root / "fixed_prior_agent_round_status.json",
            root / "scientific_hypothesis.json",
            root / "evidence_use_trace.json",
        )
        if not base_row["valid"] or not all(path.is_file() for path in required):
            rows.append(
                {
                    **base_row,
                    "valid": False,
                    "non_null_action": False,
                    "edit_surface_changed": False,
                    "mechanism_family": None,
                    "prior_decision": None,
                    "property_ids_used": [],
                    "reference_kind": None,
                    "failure_stage": (cell.get("status") or {}).get(
                        "failure_stage"
                    ),
                    "failure_error": (cell.get("status") or {}).get("error"),
                }
            )
            continue
        status = _load(required[0])
        hypothesis = _load(required[1])
        trace = _load(required[2])
        selection = status.get("public_selection") or {}
        rows.append(
            {
                **base_row,
                "non_null_action": status.get("incumbent_fallback_selected") is False,
                "edit_surface_changed": selection.get("candidate_edit_sha256")
                != selection.get("incumbent_edit_sha256"),
                "mechanism_family": _mechanism_family(_candidate_source(root)),
                "prior_decision": trace.get("prior_decision"),
                "property_ids_used": trace.get("property_ids_used"),
                "reference_kind": hypothesis.get("reference_kind"),
            }
        )
    valid_count = sum(bool(row["valid"]) for row in rows)
    non_null_count = sum(bool(row["non_null_action"]) for row in rows)
    changed_count = sum(bool(row["edit_surface_changed"]) for row in rows)
    if valid_count != len(rows):
        return {
            "contract_version": ANALYSIS_CONTRACT,
            "paper_evidence": False,
            "status": "invalid_incomplete_cells",
            "decision": "invalid",
            "cell_count": len(rows),
            "valid_cell_count": valid_count,
            "non_null_action_count": non_null_count,
            "changed_edit_surface_count": changed_count,
            "mechanism_separated_replicate_pair_count": None,
            "mechanism_replicate_pair_count": None,
            "source_family_macro_delta": None,
            "one_sided_exact_sign_flip_p_value": None,
            "positive_source_family_count": None,
            "source_family_count": campaign.get("source_family_count"),
            "success_gate": campaign["success_gate"],
            "cells": rows,
            "tasks": [],
            "source_families": [],
        }
    by_task: list[dict[str, Any]] = []
    mechanism_separated_pairs = 0
    for task in campaign["selected_tasks"]:
        task_id = str(task["task_id"])
        task_rows = [row for row in rows if row["task_id"] == task_id]
        means: dict[str, float] = {}
        mechanisms: dict[str, list[str]] = {}
        for arm in ARMS:
            arm_rows = [row for row in task_rows if row["arm"] == arm]
            if len(arm_rows) != campaign["replicates_per_task_arm"]:
                raise ValueError("prospective task replicate count changed")
            means[arm] = sum(float(row["metric_value"]) for row in arm_rows) / len(
                arm_rows
            )
            mechanisms[arm] = [
                str(row["mechanism_family"])
                for row in sorted(arm_rows, key=lambda value: value["replicate_id"])
            ]
        mechanism_separated_pairs += sum(
            left != right
            for left, right in zip(
                mechanisms["UNIFORM_PRIOR"],
                mechanisms["LITERATURE_PRIOR"],
                strict=True,
            )
        )
        by_task.append(
            {
                **task,
                "uniform_mean_roc_auc": means["UNIFORM_PRIOR"],
                "literature_mean_roc_auc": means["LITERATURE_PRIOR"],
                "metric_delta_literature_minus_uniform": (
                    means["LITERATURE_PRIOR"] - means["UNIFORM_PRIOR"]
                ),
                "uniform_mechanism_families": mechanisms["UNIFORM_PRIOR"],
                "literature_mechanism_families": mechanisms[
                    "LITERATURE_PRIOR"
                ],
            }
        )
    families: list[dict[str, Any]] = []
    for family in sorted({str(row["source_family"]) for row in by_task}):
        task_deltas = [
            float(row["metric_delta_literature_minus_uniform"])
            for row in by_task
            if row["source_family"] == family
        ]
        families.append(
            {
                "source_family": family,
                "task_count": len(task_deltas),
                "mean_delta": sum(task_deltas) / len(task_deltas),
            }
        )
    family_deltas = [float(row["mean_delta"]) for row in families]
    macro_delta = sum(family_deltas) / len(family_deltas)
    p_value = exact_one_sided_sign_flip(family_deltas)
    positive = sum(value > 0.0 for value in family_deltas)
    gate = campaign["success_gate"]
    success = (
        valid_count == len(rows)
        and non_null_count == len(rows)
        and changed_count == len(rows)
        and macro_delta >= float(gate["minimum_source_family_macro_delta"])
        and p_value <= float(gate["maximum_one_sided_p_value"])
        and positive >= int(gate["minimum_positive_source_family_count"])
    )
    return {
        "contract_version": ANALYSIS_CONTRACT,
        "paper_evidence": True,
        "status": "complete",
        "decision": "pass" if success else "fail",
        "cell_count": len(rows),
        "valid_cell_count": valid_count,
        "non_null_action_count": non_null_count,
        "changed_edit_surface_count": changed_count,
        "mechanism_separated_replicate_pair_count": mechanism_separated_pairs,
        "mechanism_replicate_pair_count": len(by_task)
        * int(campaign["replicates_per_task_arm"]),
        "source_family_macro_delta": macro_delta,
        "one_sided_exact_sign_flip_p_value": p_value,
        "positive_source_family_count": positive,
        "source_family_count": len(families),
        "success_gate": gate,
        "cells": rows,
        "tasks": by_task,
        "source_families": families,
    }


def run_campaign(
    *, campaign_path: Path, output: Path, workers: int = 4
) -> dict[str, Any]:
    if workers < 1 or workers > 4:
        raise ValueError("workers must be between one and four")
    manifest_path = campaign_path.expanduser().resolve()
    campaign = _load(manifest_path)
    verify_campaign(manifest_path, campaign)
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    ordered = sorted(campaign["cells"], key=lambda row: int(row["execution_order"]))
    results: list[dict[str, Any]] = []
    ledger_path = root / "PMLB_MIXED_PROSPECTIVE_LEDGER.json"
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_execute_cell, campaign=campaign, row=row, output=root): row
            for row in ordered
        }
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            results.sort(key=lambda row: int(row["execution_order"]))
            atomic_write_json(
                ledger_path,
                {
                    "contract_version": LEDGER_CONTRACT,
                    "status": "running",
                    "campaign_sha256": _sha256(manifest_path),
                    "cell_count": len(ordered),
                    "terminal_count": len(results),
                    "cells": results,
                },
            )
            print(
                json.dumps(
                    {
                        "completed": len(results),
                        "total": len(ordered),
                        "cell_id": result["cell_id"],
                        "status": result["status"].get("status"),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    ledger = {
        "contract_version": LEDGER_CONTRACT,
        "status": "terminal",
        "campaign_sha256": _sha256(manifest_path),
        "cell_count": len(ordered),
        "complete_count": sum(
            row["status"].get("status") == "complete" for row in results
        ),
        "failed_count": sum(
            row["status"].get("status") != "complete" for row in results
        ),
        "cells": results,
    }
    atomic_write_json(ledger_path, ledger)
    analysis = analyze(campaign=campaign, run_root=root, ledger=ledger)
    atomic_write_json(root / "PMLB_MIXED_PROSPECTIVE_ANALYSIS.json", analysis)
    return analysis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    report = run_campaign(
        campaign_path=args.campaign,
        output=args.output,
        workers=args.workers,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
