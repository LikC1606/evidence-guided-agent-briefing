#!/usr/bin/env python3
"""Prepare and run fresh UCI HAR Native V2 headroom screens."""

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
    _execution_codex_config_sha256,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
FRAMEWORK = "autoresearch"
ARM = "NATIVE"
EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
DS_ROOT = Path(r"D:\My work\DeepScientist-current")
REMOTE_EXPERIMENT_ROOT = (
    "/workspace/air/egab_runs/uci_har_independent_block_v1_20260725"
)
PROBE_NAME = "MODEL_PROVIDER_PROBE_V2.json"
INCIDENT_NAME = "NATIVE_V1_PROVIDER_INCIDENT.md"
EXPECTED_CONFIG_STABLE_SHA256 = (
    "b0b6fd0103423f0c8b8442c1ed82526403fac6b8c727c3a429669aaffee7482b"
)
TASKS = {
    "acc": "anon-inertial-acc-v0",
    "gyro": "anon-inertial-gyro-v0",
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _task_manifest(suite: dict[str, Any], task_id: str) -> dict[str, Any]:
    rows = suite.get("tasks")
    if not isinstance(rows, list):
        raise ValueError("suite task manifests are missing")
    row = next(
        (
            item
            for item in rows
            if isinstance(item, dict) and item.get("task_id") == task_id
        ),
        None,
    )
    if row is None:
        raise ValueError(f"suite task is missing: {task_id}")
    return row


def _protocol_id(task_key: str) -> str:
    return f"egab-uci-har-{task_key}-native-screen-v2"


def _cell(task_key: str, contract: dict[str, Any]) -> FixedPriorCell:
    task_id = TASKS[task_key]
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|development|counted=false|{task_id}|"
            f"{FRAMEWORK}|{ARM}|replicate_id=1|rounds=1|attempt=2"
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


def _assert_runtime_contract(run_root: Path) -> None:
    probe = _load(run_root / PROBE_NAME)
    if (
        probe.get("status") != "passed"
        or probe.get("task_independent") is not True
        or probe.get("provider_response") != "MODEL_PROBE_OK"
        or probe.get("model") != MODEL
        or probe.get("reasoning_effort") != REASONING_EFFORT
    ):
        raise ValueError("the task-independent model provider probe is not valid")
    actual = _execution_codex_config_sha256(EXECUTION_CODEX_HOME / "config.toml")
    if actual != EXPECTED_CONFIG_STABLE_SHA256:
        raise ValueError("the probed Codex runtime configuration changed")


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
    _assert_runtime_contract(root)
    incident_path = root / INCIDENT_NAME
    if not incident_path.is_file():
        raise FileNotFoundError(incident_path)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")

    prepared: list[dict[str, Any]] = []
    for task_key, task_id in TASKS.items():
        task_root = root / f"native_{task_key}_v2"
        if task_root.exists():
            raise FileExistsError(task_root)
        manifest = _task_manifest(suite, task_id)
        if manifest.get("condition") != "NATIVE_screen_only":
            raise ValueError(f"task is not Native-screen-only: {task_id}")
        if manifest.get("prior_package_built") is not False:
            raise ValueError(f"prior package already exists: {task_id}")
        source_task = snapshot / task_id
        source_seed = source_task / "agent_seed"
        if _sha256(source_seed / "method.py") != manifest["starter_sha256"]:
            raise ValueError(f"starter hash changed: {task_id}")
        source_build = _load(source_task / "build_manifest.json")
        if source_build != manifest:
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
            "attempt": 2,
            "automatic_retry": False,
            "baseline_public_metric": manifest["baseline_metric"]["public"],
            "contract_version": "egab.native_public_screen.v2",
            "evaluator_sha256": manifest["evaluator_sha256"],
            "framework": FRAMEWORK,
            "hidden_evaluation_allowed": False,
            "incident_sha256": _sha256(incident_path),
            "metric_direction": "increase",
            "metric_key": "macro_roc_auc",
            "minimum_improvement": manifest["minimum_native_improvement"],
            "model": MODEL,
            "model_probe_sha256": _sha256(root / PROBE_NAME),
            "protocol_id": _protocol_id(task_key),
            "reasoning_effort": REASONING_EFFORT,
            "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
            "rounds": 1,
            "runner_script_sha256": _sha256(Path(__file__)),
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
        "contract_version": "egab.uci_har_native_v2_prepare.v1",
        "status": "ready",
        "screens": prepared,
    }


def run_screen(*, run_root: Path, task_key: str) -> dict[str, Any]:
    root = run_root.expanduser().resolve()
    _assert_runtime_contract(root)
    if task_key not in TASKS:
        raise ValueError(f"unknown task key: {task_key}")
    task_id = TASKS[task_key]
    task_root = root / f"native_{task_key}_v2"
    contract = _load(task_root / "SCREEN_CONTRACT.json")
    if contract.get("protocol_id") != _protocol_id(task_key):
        raise ValueError("Native V2 protocol identity mismatch")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("Native V2 screening must remain public-only")
    if contract.get("runner_script_sha256") != _sha256(Path(__file__)):
        raise ValueError("Native V2 runner changed after protocol freeze")
    if contract.get("model_probe_sha256") != _sha256(root / PROBE_NAME):
        raise ValueError("model probe record changed after protocol freeze")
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
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_v14_uci_har_v2"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=f"{root.name}-native-v2",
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
