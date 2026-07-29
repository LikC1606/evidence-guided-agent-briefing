#!/usr/bin/env python3
"""Prepare and run the first discordant V14 ordered-shape mechanism pilot."""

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

from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.startup_belief import sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
FRAMEWORK = "autoresearch"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
REMOTE_EXPERIMENT_ROOT = (
    "/workspace/air/egab_runs/pmlb_ordered_shape_native_v2_20260724"
)
DS_ROOT = Path(r"D:\My work\DeepScientist-current")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def _cell(
    row: dict[str, Any], contract: dict[str, Any], *, attempt: int = 1
) -> FixedPriorCell:
    task_id = str(row["task_id"])
    arm = str(row["arm"])
    replicate_id = int(row["replicate_id"])
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|development|counted=false|{task_id}|"
            f"{FRAMEWORK}|{arm}|replicate_id={replicate_id}|rounds=1|attempt={attempt}"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=float(contract["baseline_public_roc_auc"][task_id]),
        evaluator_sha256=str(contract["evaluator_sha256"][task_id]),
        counted=False,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def prepare(
    *, suite_root: Path, arm_root: Path, output_root: Path
) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    crn_path = suite / "PUBLIC_V14_CRN_PROTOCOL.json"
    arm_build_path = arms / "ARM_BUILD_MANIFEST.json"
    crn = _load(crn_path)
    arm_build = _load(arm_build_path)
    if crn.get("status") != "frozen_before_treatment":
        raise ValueError("CRN protocol is not frozen")
    if arm_build.get("status") != "ready_for_paired_pilot":
        raise ValueError("V14 arms are not ready")
    task_ids = [str(value) for value in crn.get("task_ids", [])]
    if task_ids != [str(value) for value in arm_build.get("task_ids", [])]:
        raise ValueError("CRN and arm task identities disagree")
    discordant = {
        str(row["task_id"]): row
        for row in crn.get("rows", [])
        if isinstance(row, dict)
        and row.get("stratum") == "literature_only_true"
        and row.get("stratum_rank") == 1
    }
    if set(discordant) != set(task_ids):
        raise ValueError("each task requires one first discordant replicate")
    build_manifests = {
        task_id: _load(suite / task_id / "build_manifest.json")
        for task_id in task_ids
    }
    rows: list[dict[str, object]] = []
    order = 0
    for task_index, task_id in enumerate(task_ids):
        source_seed = suite / task_id / "agent_seed"
        target_seed = output / "tasks" / task_id / "workspace_seed"
        shutil.copytree(source_seed, target_seed)
        task_contract_path = target_seed / "task_contract.json"
        task_contract = _load(task_contract_path)
        task_contract["round_budget"] = 1
        atomic_write_json(task_contract_path, task_contract)
        for arm in ARMS:
            shutil.copytree(
                arms / task_id / arm,
                output / "arms" / task_id / arm,
            )
        replicate_id = int(discordant[task_id]["replicate_id"])
        startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
        if startup_seed != int(discordant[task_id]["startup_seed"]):
            raise ValueError("frozen startup seed mismatch")
        expected_states: dict[str, str] = {}
        for arm in ARMS:
            prior = _load(output / "arms" / task_id / arm / "task_start_prior.json")
            card, _ = sample_predictive_state(
                task_id=task_id, seed=startup_seed, predictive_prior=prior
            )
            expected_states[arm] = str(card["factors"][0]["sampled_state"])
        if expected_states != {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "true",
        }:
            raise ValueError("selected replicate is not state-discordant")
        arm_order = ARMS if task_index % 2 == 0 else tuple(reversed(ARMS))
        for arm in arm_order:
            order += 1
            rows.append(
                {
                    "order": order,
                    "task_id": task_id,
                    "framework": FRAMEWORK,
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "startup_seed": startup_seed,
                    "common_random_number": discordant[task_id][
                        "common_random_number"
                    ],
                    "expected_sampled_state": expected_states[arm],
                    "rounds": 1,
                    "counted": False,
                    "attempt": 1,
                }
            )
    contract: dict[str, object] = {
        "contract_version": "egab.pmlb_ordered_shape_v14_discordant_pilot.v1",
        "protocol_id": "pmlb-ordered-shape-v14-discordant-pilot-20260724",
        "status": "ready",
        "tier": "auxiliary_development_mechanism_pilot",
        "research_question": (
            "Under a shared draw where Uniform samples false and Literature samples "
            "true, does source-conditioned startup state improve the first open hypothesis?"
        ),
        "null_hypothesis": (
            "The sampled startup state does not change proposal mechanism or public ROC-AUC."
        ),
        "alternative_hypothesis": (
            "The source-conditioned true state yields an ordered-shape hypothesis and "
            "higher public ROC-AUC than the neutral false state on both tasks."
        ),
        "task_ids": task_ids,
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "rounds": 1,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "primary_endpoint": "paired_first_round_public_roc_auc",
        "mechanism_endpoints": [
            "sampled_state_matches_frozen_crn",
            "ordered_curve_structure_in_hypothesis",
            "candidate_validity",
            "state_card_cited_in_evidence_use_trace",
        ],
        "go_gate": (
            "Literature proposes ordered-curve structure and beats Uniform public ROC-AUC "
            "on both tasks without a higher invalid-run rate."
        ),
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "baseline_public_roc_auc": {
            task_id: build_manifests[task_id]["baseline_metric"]["public"]
            for task_id in task_ids
        },
        "evaluator_sha256": {
            task_id: build_manifests[task_id]["evaluator_sha256"]
            for task_id in task_ids
        },
        "source_crn_protocol_sha256": _sha256(crn_path),
        "source_arm_build_sha256": _sha256(arm_build_path),
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "rows": rows,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(output / "PILOT_CONTRACT.json", contract)
    return contract


def _effective_attempt(root: Path, order: int) -> int:
    path = root / "INFRASTRUCTURE_REPLACEMENTS.json"
    if not path.is_file():
        return 1
    audit = _load(path)
    matches = [
        row
        for row in audit.get("replacements", [])
        if isinstance(row, dict) and row.get("order") == order
    ]
    if not matches:
        return 1
    ordered = sorted(matches, key=lambda row: int(row["to_attempt"]))
    for index, row in enumerate(ordered, start=2):
        if int(row["from_attempt"]) != index - 1 or int(row["to_attempt"]) != index:
            raise ValueError("pilot infrastructure replacement chain is not sequential")
    return int(ordered[-1]["to_attempt"])


def _execution_codex_home(root: Path, order: int) -> Path:
    path = root / "INFRASTRUCTURE_REPLACEMENTS.json"
    if not path.is_file():
        return Path(r"D:\My work\ds_runtime_codex_home_v10")
    audit = _load(path)
    all_replacements = [
        row for row in audit.get("replacements", []) if isinstance(row, dict)
    ]
    matches = sorted(
        (
            row
            for row in all_replacements
            if row.get("order") == order
        ),
        key=lambda row: int(row["to_attempt"]),
    )
    if not matches:
        if any(
            row.get("provider_change")
            == "verified_fallback_responses_endpoint_same_model"
            for row in all_replacements
        ):
            return Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
        return Path(r"D:\My work\ds_runtime_codex_home_v10")
    value = matches[-1].get("execution_codex_home")
    return (
        Path(str(value))
        if isinstance(value, str) and value
        else Path(r"D:\My work\ds_runtime_codex_home_v10")
    )


def record_infrastructure_replacement(
    *, pilot_root: Path, order: int
) -> dict[str, object]:
    root = pilot_root.expanduser().resolve()
    contract = _load(root / "PILOT_CONTRACT.json")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("pilot rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown pilot order: {order}")
    from_attempt = _effective_attempt(root, order)
    original = _cell(selected, contract, attempt=from_attempt)
    status_path = _cell_root(root, original) / "cell_status.json"
    status = _load(status_path)
    stage = status.get("stage_report")
    if (
        status.get("status") != "failed"
        or status.get("failure_stage") != "agent"
        or status.get("completed_rounds") != []
        or not isinstance(stage, dict)
        or stage.get("model_tokens") != 0
        or stage.get("model_invocations") != 1
    ):
        raise ValueError("failed cell is not eligible for zero-output replacement")
    stages = stage.get("stages")
    process_log = (
        str(stages[0].get("stderr") or "")
        + "\n"
        + str(stages[0].get("stdout") or "")
        if isinstance(stages, list) and stages and isinstance(stages[0], dict)
        else ""
    )
    if "503 Service Unavailable" not in process_log:
        raise ValueError("replacement requires a documented external 503 failure")
    audit_path = root / "INFRASTRUCTURE_REPLACEMENTS.json"
    existing_rows: list[dict[str, object]] = []
    if audit_path.is_file():
        existing = _load(audit_path)
        rows_value = existing.get("replacements")
        if not isinstance(rows_value, list):
            raise ValueError("infrastructure replacement rows are invalid")
        existing_rows = [dict(row) for row in rows_value if isinstance(row, dict)]
    to_attempt = from_attempt + 1
    execution_home = (
        r"D:\My work\ds_runtime_codex_home_v14_fallback"
        if from_attempt >= 2
        else r"D:\My work\ds_runtime_codex_home_v10"
    )
    replacement = {
        "order": order,
        "task_id": selected["task_id"],
        "arm": selected["arm"],
        "replicate_id": selected["replicate_id"],
        "from_attempt": from_attempt,
        "to_attempt": to_attempt,
        "failed_status_sha256": _sha256(status_path),
        "completed_rounds": [],
        "model_tokens": 0,
        "execution_codex_home": execution_home,
        "provider_change": (
            "verified_fallback_responses_endpoint_same_model"
            if from_attempt >= 2
            else "none"
        ),
    }
    audit: dict[str, object] = {
        "contract_version": "egab.infrastructure_replacement.v1",
        "status": "frozen",
        "reason": "external_503_before_any_model_output",
        "automatic_retry": False,
        "treatment_outcomes_seen": False,
        "replacements": [*existing_rows, replacement],
    }
    atomic_write_json(root / "INFRASTRUCTURE_REPLACEMENTS.json", audit)
    return audit


def run_order(*, pilot_root: Path, order: int) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract = _load(root / "PILOT_CONTRACT.json")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("discordant pilot must remain public-only")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("pilot rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown pilot order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        previous = _cell(
            row,
            contract,
            attempt=_effective_attempt(root, int(row["order"])),
        )
        status_path = _cell_root(root, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior pilot cell is incomplete: order {row['order']}")
    cell = _cell(selected, contract, attempt=_effective_attempt(root, order))
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=_execution_codex_home(root, order),
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_v14"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["pilot_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--suite-root", type=Path, required=True)
    prepare_parser.add_argument("--arm-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--pilot-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    replace_parser = commands.add_parser("replace-infrastructure")
    replace_parser.add_argument("--pilot-root", type=Path, required=True)
    replace_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            output_root=args.output_root,
        )
    elif args.command == "run":
        report = run_order(pilot_root=args.pilot_root, order=args.order)
    else:
        report = record_infrastructure_replacement(
            pilot_root=args.pilot_root, order=args.order
        )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    if args.command in {"prepare", "replace-infrastructure"}:
        return 0
    return 0 if report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
