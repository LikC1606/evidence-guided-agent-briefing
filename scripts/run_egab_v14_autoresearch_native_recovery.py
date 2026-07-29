#!/usr/bin/env python3
"""Freeze and run the V14 AutoResearch Native technical recovery."""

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

import scripts.run_fixed_prior_agent_round as fixed_runner
from scripts.run_egab_v14_autoresearch_native_followup import (
    ARM,
    CONTRACT_NAME as PARENT_CONTRACT_NAME,
    DS_ROOT,
    EXECUTION_CODEX_HOME,
    FRAMEWORK,
    MODEL,
    REASONING_EFFORT,
    _cell as parent_cell,
    _cell_root as parent_cell_root,
    _stable_codex_config_sha256,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    _cell_root as campaign_cell_root,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_NAME = "AUTORESEARCH_NATIVE_RECOVERY_CONTRACT.json"
CONTRACT_VERSION = "egab.v14_autoresearch_native_recovery.v3"
PROTOCOL_ID = "egab-v14-autoresearch-native-recovery-v3-20260725"
RECOVERY_ORDERS = (22, 23, 24)
PARENT_ACCEPTED_ORDERS = tuple(range(1, 22))
CODE_SNAPSHOT_DIRECTORY = "failure_recovery_code_snapshot"
INVALID_RECOVERY_ROOT = Path(
    r"D:\My work\egab_runs\egab_v14_autoresearch_native_recovery_v1_20260725"
)
UNEXECUTED_RECOVERY_V2_ROOT = Path(
    r"D:\My work\egab_runs\egab_v14_autoresearch_native_recovery_v2_20260725"
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    task_id = str(row["task_id"])
    replicate_id = int(row["replicate_id"])
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|recovery|counted=true|{task_id}|"
            f"{FRAMEWORK}|{ARM}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=ARM,
        seed=replicate_id,
        rounds=1,
        phase=str(row["execution_phase"]),
        allowed_edit_surface=("method.py",),
        metric_key=str(row["metric_key"]),
        baseline_metric=float(row["baseline_metric"]),
        evaluator_sha256=str(row["evaluator_sha256"]),
        counted=True,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _artifact_hashes(root: Path) -> dict[str, str]:
    paths = {
        "cell_status": root / "cell_status.json",
        "cell_manifest": root / "cell_manifest.json",
        "round_manifest": root / "rounds" / "round_001" / "round_manifest.json",
        "agent_report": root / "rounds" / "round_001" / "agent_report.json",
        "evaluation": root / "rounds" / "round_001" / "evaluation.json",
        "scientific_hypothesis": (
            root / "rounds" / "round_001" / "scientific_hypothesis.json"
        ),
        "evidence_use_trace": (
            root / "rounds" / "round_001" / "evidence_use_trace.json"
        ),
    }
    return {name: _sha256(path) for name, path in paths.items()}


def _tree_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _completed_parent_cells(
    parent_root: Path, parent_contract: dict[str, Any]
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in parent_contract["rows"]:
        order = int(row["order"])
        if order not in PARENT_ACCEPTED_ORDERS:
            continue
        cell = parent_cell(row, parent_contract)
        root = parent_cell_root(parent_root, cell)
        status = _load(root / "cell_status.json")
        if status.get("status") != "complete" or status.get("completed_rounds") != [1]:
            raise ValueError(f"accepted parent cell is incomplete: order {order}")
        records.append(
            {
                "order": order,
                "cell_id": cell.cell_id,
                "cell_root": str(root),
                "artifact_sha256": _artifact_hashes(root),
            }
        )
    if [item["order"] for item in records] != list(PARENT_ACCEPTED_ORDERS):
        raise ValueError("parent accepted orders are incomplete")
    return records


def _command_events(stdout: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "command_execution":
            events.append(item)
    return events


def _validate_failed_order_22(
    parent_root: Path,
    parent_contract: dict[str, Any],
) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    row = next(row for row in parent_contract["rows"] if int(row["order"]) == 22)
    cell = parent_cell(row, parent_contract)
    root = parent_cell_root(parent_root, cell)
    status = _load(root / "cell_status.json")
    report = status.get("stage_report")
    if not isinstance(report, dict):
        raise ValueError("order 22 stage report is missing")
    if (
        status.get("status") != "failed"
        or status.get("failure_stage") != "agent"
        or status.get("completed_rounds") != []
        or report.get("errors") != ["undeclared_shell_command"]
        or report.get("model_invocations") != 1
        or len(report.get("stages", [])) != 1
        or (root / "rounds").exists()
    ):
        raise ValueError("order 22 is not the expected pre-evaluation audit failure")
    stage = report["stages"][0]
    events = _command_events(str(stage.get("stdout", "")))
    expected_alias = str(
        root
        / "workspace"
        / ".agents"
        / "skills"
        / fixed_runner.OPEN_PROPOSAL_SKILL_ID
        / "SKILL.md"
    )
    first = events[0] if events else {}
    normalized_command = str(first.get("command", "")).replace("\\\\", "\\")
    if (
        len(events) != 4
        or first.get("exit_code") != 1
        or expected_alias.casefold() not in normalized_command.casefold()
        or "cannot find path" not in str(first.get("aggregated_output", "")).casefold()
    ):
        raise ValueError("order 22 failure is not the benign missing skill alias read")
    hypothesis = _load(root / "workspace" / "scientific_hypothesis.json")
    trace = _load(root / "workspace" / "evidence_use_trace.json")
    if trace.get("arm") != ARM or hypothesis.get("task_id") != row["task_id"]:
        raise ValueError("order 22 frozen proposal artifacts are invalid")
    return root, row, report


def _validate_invalid_recovery_v1() -> tuple[Path, dict[str, str]]:
    root = INVALID_RECOVERY_ROOT.resolve()
    contract_path = root / CONTRACT_NAME
    contract = _load(contract_path)
    if contract.get("contract_version") != "egab.v14_autoresearch_native_recovery.v1":
        raise ValueError("invalid Recovery V1 contract")
    snapshot_root = root / CODE_SNAPSHOT_DIRECTORY
    snapshot_names = {
        "runner_script_sha256": "run_egab_v14_autoresearch_native_recovery.py",
        "analyzer_script_sha256": "analyze_egab_v14_autoresearch_native_recovery.py",
        "fixed_prior_agent_round_sha256": "run_fixed_prior_agent_round.py",
        "fixed_prior_campaign_sha256": "run_fixed_prior_campaign.py",
    }
    snapshot_hashes = {
        field: _sha256(snapshot_root / filename)
        for field, filename in snapshot_names.items()
    }
    if any(snapshot_hashes[field] != contract[field] for field in snapshot_hashes):
        raise ValueError("Recovery V1 code snapshot does not match its contract")
    row = next(row for row in contract["rows"] if int(row["order"]) == 22)
    cell = _cell(row, contract)
    cell_root = root / "campaigns" / "native" / (
        "cell-" + hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    )
    status = _load(cell_root / "cell_status.json")
    workspace_report = _load(
        cell_root / "workspace" / fixed_runner.STATUS_NAME
    )
    if (
        status.get("status") != "failed"
        or status.get("failure_stage") != "agent"
        or "KeyError: 'open_proposal_tool_audit'" not in str(status.get("error", ""))
        or status.get("completed_rounds") != []
        or (cell_root / "rounds").exists()
        or workspace_report.get("status") != "ok"
        or workspace_report.get("errors") != []
        or workspace_report.get("model_invocations") != 2
        or workspace_report.get("usage_complete") is not True
        or workspace_report.get("public_selection", {}).get("candidate_valid")
        is not True
        or workspace_report.get("tool_audit", {}).get("status") != "ok"
        or workspace_report.get(
            f"{fixed_runner.PROPOSAL_STAGE}_tool_audit", {}
        ).get("status")
        != "ok"
    ):
        raise ValueError("Recovery V1 is not the expected post-agent callback failure")
    return cell_root, snapshot_hashes


def prepare(*, parent_root: Path, output_root: Path) -> dict[str, Any]:
    parent = parent_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    parent_contract_path = parent / PARENT_CONTRACT_NAME
    parent_contract = _load(parent_contract_path)
    if (
        parent_contract.get("contract_version")
        != "egab.v14_autoresearch_native_followup.v2"
        or len(parent_contract.get("rows", [])) != 24
    ):
        raise ValueError("V2 Native parent contract is required")
    accepted = _completed_parent_cells(parent, parent_contract)
    failed_root, _, failed_report = _validate_failed_order_22(
        parent, parent_contract
    )
    invalid_recovery_cell, invalid_recovery_hashes = _validate_invalid_recovery_v1()
    unexecuted_v2_contract_path = UNEXECUTED_RECOVERY_V2_ROOT / CONTRACT_NAME
    unexecuted_v2_contract = _load(unexecuted_v2_contract_path)
    unexecuted_v2_snapshot = (
        UNEXECUTED_RECOVERY_V2_ROOT / "unexecuted_contract_code_snapshot"
    )
    unexecuted_v2_code_hashes = {
        "runner_script_sha256": _sha256(
            unexecuted_v2_snapshot / "run_egab_v14_autoresearch_native_recovery.py"
        ),
        "analyzer_script_sha256": _sha256(
            unexecuted_v2_snapshot
            / "analyze_egab_v14_autoresearch_native_recovery.py"
        ),
    }
    if (
        unexecuted_v2_contract.get("contract_version")
        != "egab.v14_autoresearch_native_recovery.v2"
        or (UNEXECUTED_RECOVERY_V2_ROOT / "campaigns").exists()
        or any(
            unexecuted_v2_code_hashes[field] != unexecuted_v2_contract[field]
            for field in unexecuted_v2_code_hashes
        )
    ):
        raise ValueError("Recovery V2 is not the expected unexecuted contract")

    snapshot_root = parent / CODE_SNAPSHOT_DIRECTORY
    snapshot_names = {
        "runner": "run_egab_v14_autoresearch_native_followup.py",
        "analyzer": "analyze_egab_v14_autoresearch_native_followup.py",
        "agent_round": "run_fixed_prior_agent_round.py",
        "campaign": "run_fixed_prior_campaign.py",
    }
    snapshot_hashes = {
        name: _sha256(snapshot_root / filename)
        for name, filename in snapshot_names.items()
    }
    expected_snapshot_hashes = {
        "runner": parent_contract["runner_script_sha256"],
        "analyzer": parent_contract["analyzer_script_sha256"],
        "agent_round": parent_contract["fixed_prior_agent_round_sha256"],
        "campaign": parent_contract["fixed_prior_campaign_sha256"],
    }
    if snapshot_hashes != expected_snapshot_hashes:
        raise ValueError("V2 code snapshot does not match the frozen parent contract")

    (output / "parent").mkdir(parents=True)
    shutil.copy2(parent_contract_path, output / "parent" / "contract.json")
    shutil.copytree(snapshot_root, output / "parent" / "code_snapshot")
    shutil.copytree(parent / "parents", output / "parents")

    recovery_rows = [
        {**row, "recovery_mode": (
            "completed_agent_round_adoption" if int(row["order"]) == 22 else "fresh"
        )}
        for row in parent_contract["rows"]
        if int(row["order"]) in RECOVERY_ORDERS
    ]
    for row in recovery_rows:
        task_id = str(row["task_id"])
        shutil.copytree(
            parent / "tasks" / task_id / "workspace_seed",
            output / "tasks" / task_id / "workspace_seed",
        )
        shutil.copytree(
            parent / "arms" / task_id / ARM,
            output / "arms" / task_id / ARM,
        )

    recovery_input = output / "recovery_inputs" / "order_022"
    recovery_input.mkdir(parents=True)
    for name in (
        "scientific_hypothesis.json",
        "evidence_use_trace.json",
        "open-proposal.stdout.log",
        "open-proposal.stderr.log",
    ):
        shutil.copy2(failed_root / "workspace" / name, recovery_input / name)
    shutil.copy2(failed_root / "cell_status.json", recovery_input / "cell_status.json")
    completed_agent_input = (
        output / "recovery_inputs" / "order_022_completed_agent_workspace"
    )
    shutil.copytree(invalid_recovery_cell / "workspace", completed_agent_input)
    (output / "invalid_recovery_v1").mkdir()
    shutil.copy2(
        INVALID_RECOVERY_ROOT / CONTRACT_NAME,
        output / "invalid_recovery_v1" / "contract.json",
    )
    shutil.copy2(
        invalid_recovery_cell / "cell_status.json",
        output / "invalid_recovery_v1" / "cell_status.json",
    )
    shutil.copytree(
        INVALID_RECOVERY_ROOT / CODE_SNAPSHOT_DIRECTORY,
        output / "invalid_recovery_v1" / "code_snapshot",
    )

    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    analyzer = Path(__file__).with_name(
        "analyze_egab_v14_autoresearch_native_recovery.py"
    )
    if not analyzer.is_file():
        raise FileNotFoundError(analyzer)
    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_recovery_execution",
        "tier": "supplementary_postoutcome_technical_recovery_v2",
        "parent_root": str(parent),
        "parent_contract_sha256": _sha256(parent_contract_path),
        "copied_parent_contract_sha256": _sha256(output / "parent" / "contract.json"),
        "parent_code_snapshot_sha256": snapshot_hashes,
        "accepted_parent_orders": list(PARENT_ACCEPTED_ORDERS),
        "accepted_parent_cells": accepted,
        "recovery_orders": list(RECOVERY_ORDERS),
        "rows": recovery_rows,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "framework": FRAMEWORK,
        "arm": ARM,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "parent_native_outcomes_seen_before_recovery_freeze": True,
        "recovery_outcomes_seen_before_freeze": True,
        "order_22_proposal_seen_before_freeze": True,
        "order_22_recovery": {
            "source_cell_root": str(failed_root),
            "failure": "benign_missing_workspace_skill_alias_read",
            "failed_read_return_code": 1,
            "failed_read_revealed_bytes": 0,
            "proposal_model_invocations": 1,
            "proposal_stage_report_sha256": hashlib.sha256(
                json.dumps(
                    failed_report["stages"][0],
                    ensure_ascii=True,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest(),
            "scientific_hypothesis_sha256": _sha256(
                recovery_input / "scientific_hypothesis.json"
            ),
            "evidence_use_trace_sha256": _sha256(
                recovery_input / "evidence_use_trace.json"
            ),
            "proposal_stdout_sha256": _sha256(
                recovery_input / "open-proposal.stdout.log"
            ),
            "proposal_stderr_sha256": _sha256(
                recovery_input / "open-proposal.stderr.log"
            ),
            "v2_parent_native_metric_observed": False,
            "recovery_v1_candidate_metric_observed": True,
            "proposal_regeneration_allowed": False,
            "implementation_regeneration_allowed": False,
            "candidate_revalidation_allowed": False,
            "recovery_mode": "completed_agent_round_adoption",
            "completed_agent_workspace_sha256": _tree_hashes(
                completed_agent_input
            ),
            "completed_agent_report_sha256": _sha256(
                completed_agent_input / fixed_runner.STATUS_NAME
            ),
            "candidate_outcome_seen_before_recovery_v2_freeze": True,
        },
        "supersedes_invalid_recovery_v1": {
            "root": str(INVALID_RECOVERY_ROOT),
            "contract_sha256": _sha256(INVALID_RECOVERY_ROOT / CONTRACT_NAME),
            "copied_contract_sha256": _sha256(
                output / "invalid_recovery_v1" / "contract.json"
            ),
            "code_snapshot_sha256": invalid_recovery_hashes,
            "failure_stage": "post_agent_callback_annotation",
            "cause": "Recovery callback used an underscore instead of the stage-hyphen audit key.",
            "agent_round_status": "ok",
            "campaign_round_frozen": False,
            "automatic_retry_used": False,
        },
        "supersedes_unexecuted_recovery_v2": {
            "root": str(UNEXECUTED_RECOVERY_V2_ROOT),
            "contract_sha256": _sha256(unexecuted_v2_contract_path),
            "code_snapshot_sha256": unexecuted_v2_code_hashes,
            "executed_cell_count": 0,
            "cause": "Order 22 row retained the obsolete frozen-proposal-continuation label.",
        },
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer),
        "fixed_prior_agent_round_sha256": _sha256(
            Path(fixed_runner.__file__).resolve()
        ),
        "fixed_prior_campaign_sha256": _sha256(
            Path(__file__).with_name("run_fixed_prior_campaign.py")
        ),
        "codex_binary_sha256": _sha256(Path(codex)),
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "claim_boundary": parent_contract["claim_boundary"],
        "resource_gate": parent_contract["resource_gate"],
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def _resources(
    root: Path, row: dict[str, Any], cell: FixedPriorCell
) -> FixedPriorCampaignResources:
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    return FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "native",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / ARM,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_v14_native_recovery"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=str(row["remote_experiment_root"]),
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )


def _recovery_agent(
    *,
    root: Path,
    contract: dict[str, Any],
):
    source = root / "recovery_inputs" / "order_022_completed_agent_workspace"
    expected_hypothesis = contract["order_22_recovery"][
        "scientific_hypothesis_sha256"
    ]
    expected_trace = contract["order_22_recovery"]["evidence_use_trace_sha256"]
    expected_tree = contract["order_22_recovery"][
        "completed_agent_workspace_sha256"
    ]

    def agent(job):
        if _tree_hashes(source) != expected_tree:
            raise ValueError("completed agent workspace changed after freeze")
        if _sha256(source / "scientific_hypothesis.json") != expected_hypothesis:
            raise ValueError("recovery hypothesis changed after freeze")
        if _sha256(source / "evidence_use_trace.json") != expected_trace:
            raise ValueError("recovery trace changed after freeze")
        shutil.copytree(source, job.workspace, dirs_exist_ok=True)
        report = _load(job.workspace / fixed_runner.STATUS_NAME)
        if report.get("status") != "ok" or report.get("errors") != []:
            raise ValueError("adopted agent round is not complete")
        report["recovery"] = {
            "mode": "completed_agent_round_adoption",
            "source_failed_cell": contract["order_22_recovery"]["source_cell_root"],
            "source_failure": contract["order_22_recovery"]["failure"],
            "proposal_regenerated": False,
            "implementation_regenerated": False,
            "candidate_revalidated": False,
            "scientific_hypothesis_sha256": expected_hypothesis,
            "evidence_use_trace_sha256": expected_trace,
            "invalid_recovery_v1": contract["supersedes_invalid_recovery_v1"],
        }
        atomic_write_json(job.workspace / fixed_runner.STATUS_NAME, report)
        return report

    return agent


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("status") != "frozen_before_recovery_execution":
        raise ValueError("Native recovery contract is not frozen")
    if order not in RECOVERY_ORDERS:
        raise ValueError(f"unknown recovery order: {order}")
    checks = {
        "runner_script_sha256": Path(__file__),
        "analyzer_script_sha256": Path(__file__).with_name(
            "analyze_egab_v14_autoresearch_native_recovery.py"
        ),
        "fixed_prior_agent_round_sha256": Path(fixed_runner.__file__).resolve(),
        "fixed_prior_campaign_sha256": Path(__file__).with_name(
            "run_fixed_prior_campaign.py"
        ),
    }
    for field, path in checks.items():
        if _sha256(path) != contract[field]:
            raise ValueError(f"recovery frozen hash changed: {field}")
    codex = shutil.which("codex")
    if codex is None or _sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after recovery freeze")
    if _stable_codex_config_sha256(EXECUTION_CODEX_HOME) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("Codex runtime config changed after recovery freeze")
    rows = contract["rows"]
    selected = next(row for row in rows if int(row["order"]) == order)
    for row in rows:
        if int(row["order"]) >= order:
            continue
        previous = _cell(row, contract)
        previous_root = campaign_cell_root(
            previous, _resources(root, row, previous)
        )
        status = _load(previous_root / "cell_status.json")
        if status.get("status") != "complete":
            raise RuntimeError(f"prior recovery cell is incomplete: order {row['order']}")
    cell = _cell(selected, contract)
    resources = _resources(root, selected, cell)
    agent = (
        _recovery_agent(
            root=root, contract=contract
        )
        if order == 22
        else None
    )
    report = run_fixed_cell(cell, resources, agent=agent, max_new_rounds=1)
    report["native_recovery_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--parent-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(parent_root=args.parent_root, output_root=args.output_root)
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
