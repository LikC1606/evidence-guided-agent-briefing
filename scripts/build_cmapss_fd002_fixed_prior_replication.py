#!/usr/bin/env python3
"""Freeze an independent four-arm replication of the FD002 development pilot."""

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

from scripts.build_cmapss_fd002_benchmark import TASK_ID
from scripts.build_cmapss_fd002_fixed_prior_experiment import _tree_sha256
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-cmapss-fd002-fixed-prior-v13-replication"
ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
REPLICATE_IDS = (2, 3)
ROUNDS = 2
ARM_ORDERS = {
    2: ("LITERATURE_PRIOR", "UNIFORM_PRIOR", "EVIDENCE_ONLY", "NATIVE"),
    3: ("EVIDENCE_ONLY", "NATIVE", "LITERATURE_PRIOR", "UNIFORM_PRIOR"),
}


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    order = 1
    for replicate_id in REPLICATE_IDS:
        for arm in ARM_ORDERS[replicate_id]:
            rows.append(
                {
                    "order": order,
                    "stage": "matched_development_replication",
                    "framework": "deepscientist",
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "rounds": ROUNDS,
                    "phase": "development",
                    "counted": True,
                }
            )
            order += 1
    return rows


def build(*, source: Path, output: Path, remote_experiment_root: str) -> dict[str, Any]:
    frozen = source.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not remote_experiment_root.startswith("/") or ".." in remote_experiment_root.split("/"):
        raise ValueError("remote experiment root must be an absolute safe path")

    source_audit = _load(frozen / "BUILD_AUDIT.json")
    source_execution = _load(frozen / "execution_manifest.json")
    source_analysis = _load(frozen / "DEVELOPMENT_PILOT_ANALYSIS.json")
    if source_audit.get("status") != "ok" or source_audit.get("task_id") != TASK_ID:
        raise ValueError("source pilot build is not valid")
    if source_execution.get("hidden_evaluation_allowed") is not False:
        raise ValueError("source pilot does not forbid hidden evaluation")
    if source_analysis.get("hidden_evaluation_performed") is not False:
        raise ValueError("source pilot touched a hidden endpoint")
    if remote_experiment_root.rstrip("/") != str(
        source_execution["remote_experiment_root"]
    ).rstrip("/"):
        raise ValueError(
            "replication must reuse the source pilot's verified anonymous snapshot root"
        )

    source_workspace = frozen / "tasks" / TASK_ID / "workspace_seed"
    if _tree_sha256(source_workspace) != source_audit["workspace_seed_sha256"]:
        raise ValueError("source workspace changed after the pilot freeze")
    for arm in ARMS:
        source_arm = frozen / "arms" / TASK_ID / arm
        if _tree_sha256(source_arm) != source_audit["arm_sha256"][arm]:
            raise ValueError(f"source arm changed after the pilot freeze: {arm}")

    target_workspace = root / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(source_workspace, target_workspace)
    for arm in ARMS:
        shutil.copytree(
            frozen / "arms" / TASK_ID / arm,
            root / "arms" / TASK_ID / arm,
        )

    rows = _rows()
    protocol = {
        "contract_version": "egab.cmapss_fd002_replication_protocol.v1",
        "protocol_id": PROTOCOL_ID,
        "research_question": (
            "Does the one-shot source-grounded startup prior repeatedly lower public "
            "FD002 RMSE against matched Native, Evidence-only, and Uniform controls?"
        ),
        "primary_endpoint": "best public RMSE after two rounds",
        "metric_direction": "decrease",
        "replicate_ids": list(REPLICATE_IDS),
        "arms": list(ARMS),
        "rounds_per_arm": ROUNDS,
        "replicate_2_continuation_gate": [
            "Literature prior has lower RMSE than each matched control",
            "all eight candidates are valid",
            "no hidden endpoint is evaluated",
        ],
        "aggregate_fd004_gate": [
            "Literature prior wins against every control in at least two of three replicates",
            "mean Literature improvement over Native is positive",
            "all candidates and evidence-use traces are valid",
        ],
        "strictly_sequential": True,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "fd004_reserved_for_confirmation": True,
        "rows": rows,
    }
    atomic_write_json(root / "REPLICATION_PROTOCOL.json", protocol)

    execution = dict(source_execution)
    execution.update(
        {
            "protocol_id": PROTOCOL_ID,
            "arms": list(ARMS),
            "frameworks": ["deepscientist"],
            "formal_replicate_ids": list(REPLICATE_IDS),
            "formal_rounds": ROUNDS,
            "remote_experiment_root": remote_experiment_root.rstrip("/"),
            "source_pilot_root": str(frozen),
            "source_pilot_build_audit_sha256": _sha256(frozen / "BUILD_AUDIT.json"),
            "source_pilot_analysis_sha256": _sha256(
                frozen / "DEVELOPMENT_PILOT_ANALYSIS.json"
            ),
            "codex_binary": (
                "C:/Users/Administrator/.vscode/extensions/"
                "openai.chatgpt-26.5721.30844-win32-x64/bin/windows-x86_64/codex.exe"
            ),
            "execution_codex_home": "D:/My work/ds_runtime_codex_home_v16_har",
            "python": "D:/My work/DeepScientist-current/.venv/Scripts/python.exe",
            "deepscientist_src": "D:/My work/DeepScientist-current",
            "deepscientist_home_root": "D:/My work/.egab_ds_cmapss_fd002_v13_replication",
            "deepscientist_home_template": "D:/My work/ds_local_codex_home",
            "autoresearch_root": "D:/My work/external_benchmarks/autoresearch",
        }
    )
    atomic_write_json(root / "execution_manifest.json", execution)

    audit = {
        "contract_version": "egab.cmapss_fd002_replication_build.v1",
        "status": "frozen_before_replicate_2",
        "task_id": TASK_ID,
        "protocol_id": PROTOCOL_ID,
        "source_pilot_root": str(frozen),
        "source_workspace_sha256": source_audit["workspace_seed_sha256"],
        "workspace_seed_sha256": _tree_sha256(target_workspace),
        "source_arm_sha256": {arm: source_audit["arm_sha256"][arm] for arm in ARMS},
        "arm_sha256": {
            arm: _tree_sha256(root / "arms" / TASK_ID / arm) for arm in ARMS
        },
        "evaluator_sha256": source_execution["evaluator_sha256"][TASK_ID],
        "starter_public_rmse": source_execution["baseline_metric"][TASK_ID],
        "planned_cell_count": len(rows),
        "hidden_evaluation_allowed": False,
    }
    if audit["source_workspace_sha256"] != audit["workspace_seed_sha256"] or any(
        audit["source_arm_sha256"][arm] != audit["arm_sha256"][arm] for arm in ARMS
    ):
        raise ValueError("replication copy does not match the frozen pilot inputs")
    atomic_write_json(root / "BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--remote-experiment-root", required=True)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            build(
                source=args.source,
                output=args.output,
                remote_experiment_root=args.remote_experiment_root,
            ),
            ensure_ascii=True,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
