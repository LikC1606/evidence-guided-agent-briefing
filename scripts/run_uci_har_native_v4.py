#!/usr/bin/env python3
"""Prepare and run UCI HAR Native V4 after a sandbox-write probe."""

from __future__ import annotations

import argparse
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
    _execution_codex_config_sha256,
    run_fixed_cell,
)
from scripts.run_uci_har_native_v2 import (
    ARM,
    DS_ROOT,
    FRAMEWORK,
    MODEL,
    REASONING_EFFORT,
    REMOTE_EXPERIMENT_ROOT,
    TASKS,
    _load,
    _sha256,
    _task_manifest,
)
from scripts.run_uci_har_native_v3 import (
    CONTROLLER_PROBE_NAME,
    CONTROLLER_PYTHON,
    _assert_controller_probe,
)
from scripts.task_prior_contracts import atomic_write_json


EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v16_har")
EXPECTED_CONFIG_STABLE_SHA256 = (
    "08c2a6d5d1dd6894006ef50643c71048bf59031b8eec9a55ddfcdfeea21a647d"
)
RUNTIME_PROBE_NAME = "RUNTIME_WRITE_PROBE_V4.json"
V3_INCIDENT_NAME = "NATIVE_V3_SANDBOX_INCIDENT.md"


def _protocol_id(task_key: str) -> str:
    return f"egab-uci-har-{task_key}-native-screen-v4"


def _cell(task_key: str, contract: dict[str, Any]) -> FixedPriorCell:
    task_id = TASKS[task_key]
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|development|counted=false|{task_id}|"
            f"{FRAMEWORK}|{ARM}|replicate_id=1|rounds=1|attempt=4"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=ARM,
        seed=1,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="macro_roc_auc",
        baseline_metric=float(contract["baseline_public_metric"]),
        evaluator_sha256=str(contract["evaluator_sha256"]),
        counted=False,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _assert_runtime_probe(run_root: Path) -> None:
    probe = _load(run_root / RUNTIME_PROBE_NAME)
    artifact = probe.get("write_artifact")
    if (
        probe.get("status") != "passed"
        or probe.get("task_independent") is not True
        or probe.get("model") != MODEL
        or probe.get("reasoning_effort") != REASONING_EFFORT
        or probe.get("sandbox_mode") != "workspace-write"
        or probe.get("windows_sandbox") != "elevated"
        or not isinstance(artifact, dict)
        or artifact.get("status") != "SANDBOX_WRITE_OK"
    ):
        raise ValueError("the task-independent runtime write probe is invalid")
    actual = _execution_codex_config_sha256(EXECUTION_CODEX_HOME / "config.toml")
    if actual != EXPECTED_CONFIG_STABLE_SHA256:
        raise ValueError("the write-probed Codex runtime configuration changed")


def prepare(*, run_root: Path) -> dict[str, Any]:
    root = run_root.expanduser().resolve()
    snapshot = root / "snapshot"
    suite_path = snapshot / "SUITE_MANIFEST.json"
    suite = _load(suite_path)
    if suite.get("status") != "ready_for_native_headroom":
        raise ValueError("the frozen UCI HAR suite is not ready for Native screening")
    if suite.get("task_ids") != list(TASKS.values()):
        raise ValueError("the frozen UCI HAR task list changed")
    if suite.get("prior_package_built") is not False:
        raise ValueError("Native screening requires no prior package")
    if suite.get("treatment_outcomes_seen") is not False:
        raise ValueError("treatment outcomes already exist")
    _assert_runtime_probe(root)
    _assert_controller_probe(root)
    incident_path = root / V3_INCIDENT_NAME
    if not incident_path.is_file():
        raise FileNotFoundError(incident_path)
    if shutil.which("codex") is None:
        raise FileNotFoundError("local Codex executable was not found")

    prepared: list[dict[str, Any]] = []
    for task_key, task_id in TASKS.items():
        task_root = root / f"native_{task_key}_v4"
        if task_root.exists():
            raise FileExistsError(task_root)
        manifest = _task_manifest(suite, task_id)
        if (
            manifest.get("condition") != "NATIVE_screen_only"
            or manifest.get("prior_package_built") is not False
        ):
            raise ValueError(f"task is not a clean Native screen: {task_id}")
        source_task = snapshot / task_id
        source_seed = source_task / "agent_seed"
        if _sha256(source_seed / "method.py") != manifest["starter_sha256"]:
            raise ValueError(f"starter hash changed: {task_id}")
        if _load(source_task / "build_manifest.json") != manifest:
            raise ValueError(f"suite/build manifest mismatch: {task_id}")

        target_seed = task_root / "tasks" / task_id / "workspace_seed"
        shutil.copytree(source_seed, target_seed)
        arm_root = task_root / "arms" / task_id / ARM
        arm_root.mkdir(parents=True)
        atomic_write_json(
            arm_root / "arm_manifest.json",
            {
                "arm": ARM,
                "contract_version": "egab.fixed_prior_arm.v1",
                "evidence_enabled": False,
                "evidence_packet_sha256": None,
                "factor_text_sha256": None,
                "files": [],
                "model_calls_per_round": 1,
                "online_prior_update": False,
                "prior_actionability": None,
                "prior_enabled": False,
                "prior_timing": "none",
                "probability_mode": "none",
                "proposal_space": "open",
                "task_id": task_id,
            },
        )
        contract = {
            "arm": ARM,
            "attempt": 4,
            "automatic_retry": False,
            "baseline_public_metric": manifest["baseline_metric"]["public"],
            "contract_version": "egab.native_public_screen.v4",
            "controller_probe_sha256": _sha256(root / CONTROLLER_PROBE_NAME),
            "controller_python": str(CONTROLLER_PYTHON),
            "evaluator_sha256": manifest["evaluator_sha256"],
            "framework": FRAMEWORK,
            "hidden_evaluation_allowed": False,
            "metric_direction": "increase",
            "metric_key": "macro_roc_auc",
            "minimum_improvement": manifest["minimum_native_improvement"],
            "model": MODEL,
            "predecessor_incident_sha256": _sha256(incident_path),
            "protocol_id": _protocol_id(task_key),
            "reasoning_effort": REASONING_EFFORT,
            "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
            "rounds": 1,
            "runner_script_sha256": _sha256(Path(__file__)),
            "runtime_write_probe_sha256": _sha256(root / RUNTIME_PROBE_NAME),
            "saturation_threshold": manifest["native_ceiling_threshold"],
            "source_suite_sha256": _sha256(suite_path),
            "task_id": task_id,
        }
        atomic_write_json(task_root / "SCREEN_CONTRACT.json", contract)
        prepared.append(
            {
                "task_key": task_key,
                "task_id": task_id,
                "root": str(task_root),
                "protocol_id": contract["protocol_id"],
            }
        )
    return {
        "contract_version": "egab.uci_har_native_v4_prepare.v1",
        "status": "ready",
        "screens": prepared,
    }


def run_screen(*, run_root: Path, task_key: str) -> dict[str, Any]:
    root = run_root.expanduser().resolve()
    _assert_runtime_probe(root)
    _assert_controller_probe(root)
    if task_key not in TASKS:
        raise ValueError(f"unknown task key: {task_key}")
    task_id = TASKS[task_key]
    task_root = root / f"native_{task_key}_v4"
    contract = _load(task_root / "SCREEN_CONTRACT.json")
    if contract.get("protocol_id") != _protocol_id(task_key):
        raise ValueError("Native V4 protocol identity mismatch")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("Native V4 screening must remain public-only")
    if contract.get("runner_script_sha256") != _sha256(Path(__file__)):
        raise ValueError("Native V4 runner changed after protocol freeze")
    if contract.get("runtime_write_probe_sha256") != _sha256(
        root / RUNTIME_PROBE_NAME
    ):
        raise ValueError("runtime write probe changed after protocol freeze")
    if contract.get("controller_probe_sha256") != _sha256(
        root / CONTROLLER_PROBE_NAME
    ):
        raise ValueError("controller probe changed after protocol freeze")
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    cell = _cell(task_key, contract)
    resources = FixedPriorCampaignResources(
        campaign_root=task_root / "campaigns" / "development",
        workspace_seed=task_root / "tasks" / task_id / "workspace_seed",
        arm_bundle=task_root / "arms" / task_id / ARM,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=CONTROLLER_PYTHON,
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_v14_uci_har_v4"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=f"{root.name}-native-v4",
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["screen_task_key"] = task_key
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--run-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--run-root", type=Path, required=True)
    run_parser.add_argument("--task", choices=tuple(TASKS), required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(run_root=args.run_root)
    else:
        report = run_screen(run_root=args.run_root, task_key=args.task)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
