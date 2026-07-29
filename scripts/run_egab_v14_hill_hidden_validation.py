#!/usr/bin/env python3
"""Freeze and execute the one-time EGAB V14 Hill-Valley hidden audit."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_egab_v14_robustness import describe, weighted_estimate
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_CONTRACT = "egab.v14.hill_hidden_external_validation_protocol.v1"
INVENTORY_CONTRACT = "egab.v14.hill_hidden_artifact_inventory.v1"
RESULT_CONTRACT = "egab.v14.hill_hidden_external_validation.v1"
ARTIFACT_PATHS = {
    "raw_candidate": Path("rounds/round_001/candidate_edit_surface/method.py"),
    "public_selected_final": Path("rounds/round_001/method.py"),
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _analysis_pair_map(analysis: dict[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    pairs = analysis.get("pairs")
    if not isinstance(pairs, list) or len(pairs) != 12:
        raise ValueError("Hill analysis must contain twelve pairs")
    result: dict[tuple[str, int], dict[str, Any]] = {}
    for pair in pairs:
        key = (str(pair["task_id"]), int(pair["replicate_id"]))
        if key in result:
            raise ValueError(f"duplicate analysis pair: {key}")
        result[key] = pair
    return result


def _suite_tasks(protocol: dict[str, Any]) -> dict[str, dict[str, Any]]:
    suite_root = Path(str(protocol["owner_suite_root"]))
    suite = _load(suite_root / "SUITE_MANIFEST.json")
    tasks = {str(row["task_id"]): row for row in suite["tasks"]}
    if set(tasks) != {"anon-vector-e-v0", "anon-vector-f-v0"}:
        raise ValueError("unexpected Hill owner suite tasks")
    for task_id, task in tasks.items():
        owner = suite_root / task_id / "owner_eval"
        if evaluator_sha256(owner) != task["evaluator_sha256"]:
            raise ValueError(f"owner evaluator identity mismatch: {task_id}")
    return tasks


def freeze_inventory(*, protocol_path: Path, output: Path) -> dict[str, Any]:
    protocol = _load(protocol_path)
    if (
        protocol.get("contract_version") != PROTOCOL_CONTRACT
        or protocol.get("status") != "frozen_design_before_candidate_hidden_scoring"
    ):
        raise ValueError("hidden validation protocol is not frozen")
    suite_root = Path(str(protocol["owner_suite_root"]))
    suite_tasks = _suite_tasks(protocol)
    rows: list[dict[str, Any]] = []
    for block in protocol["blocks"]:
        root = Path(str(block["experiment_root"]))
        analysis_path = root / str(block["analysis_file"])
        contract_path = root / str(block["contract_file"])
        analysis = _load(analysis_path)
        contract = _load(contract_path)
        pair_map = _analysis_pair_map(analysis)
        seen: Counter[tuple[str, int, str]] = Counter()
        for cell_root in sorted((root / "campaigns" / "confirmatory").iterdir()):
            if not cell_root.is_dir():
                continue
            cell_manifest_path = cell_root / "cell_manifest.json"
            cell_manifest = _load(cell_manifest_path)
            cell = cell_manifest["cell"]
            task_id = str(cell["task_id"])
            replicate_id = int(cell_manifest["replicate_id"])
            arm = str(cell["arm"])
            key = (task_id, replicate_id)
            if key not in pair_map or arm not in {"LITERATURE_PRIOR", "UNIFORM_PRIOR"}:
                raise ValueError(f"unexpected hidden inventory cell: {key}/{arm}")
            if cell["evaluator_sha256"] != suite_tasks[task_id]["evaluator_sha256"]:
                raise ValueError(f"cell evaluator mismatch: {cell_root}")
            seen[(task_id, replicate_id, arm)] += 1
            artifacts: dict[str, dict[str, str]] = {}
            for artifact_kind, relative in ARTIFACT_PATHS.items():
                path = cell_root / relative
                if not path.is_file():
                    raise ValueError(f"missing archived artifact: {path}")
                artifacts[artifact_kind] = {
                    "path": str(path.resolve()),
                    "sha256": _sha256(path),
                }
            rows.append(
                {
                    "block_id": block["block_id"],
                    "framework": block["framework"],
                    "cell_root": str(cell_root.resolve()),
                    "cell_manifest_path": str(cell_manifest_path.resolve()),
                    "cell_manifest_sha256": _sha256(cell_manifest_path),
                    "task_id": task_id,
                    "replicate_id": replicate_id,
                    "pair_id": pair_map[key]["pair_id"],
                    "stratum": pair_map[key]["stratum"],
                    "arm": arm,
                    "artifacts": artifacts,
                }
            )
        if len(seen) != 24 or any(count != 1 for count in seen.values()):
            raise ValueError(f"block does not contain 24 unique cells: {block['block_id']}")
        if set(contract["task_ids"]) != set(suite_tasks):
            raise ValueError(f"contract task mismatch: {block['block_id']}")
    if len(rows) != 48:
        raise ValueError(f"expected 48 archived cells, found {len(rows)}")
    inventory = {
        "contract_version": INVENTORY_CONTRACT,
        "status": "frozen_before_hidden_candidate_metrics",
        "protocol_path": str(protocol_path.resolve()),
        "protocol_sha256": _sha256(protocol_path),
        "runner_sha256": _sha256(Path(__file__)),
        "owner_suite_manifest_sha256": _sha256(suite_root / "SUITE_MANIFEST.json"),
        "cell_count": len(rows),
        "artifact_count": len(rows) * len(ARTIFACT_PATHS),
        "rows": sorted(
            rows,
            key=lambda row: (
                str(row["block_id"]),
                str(row["task_id"]),
                int(row["replicate_id"]),
                str(row["arm"]),
            ),
        ),
    }
    atomic_write_json(output, inventory)
    return inventory


def _sanitized_environment() -> dict[str, str]:
    blocked = ("PASSWORD", "TOKEN", "SECRET", "API_KEY", "AUTH", "CREDENTIAL")
    environment = {
        key: value
        for key, value in os.environ.items()
        if not any(term in key.upper() for term in blocked)
    }
    environment.update(
        {
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return environment


def _verify_inventory(protocol_path: Path, inventory: dict[str, Any]) -> None:
    if (
        inventory.get("contract_version") != INVENTORY_CONTRACT
        or inventory.get("status") != "frozen_before_hidden_candidate_metrics"
    ):
        raise ValueError("artifact inventory is not frozen")
    if inventory.get("protocol_sha256") != _sha256(protocol_path):
        raise ValueError("hidden protocol changed after inventory freeze")
    if inventory.get("runner_sha256") != _sha256(Path(__file__)):
        raise ValueError("hidden runner changed after inventory freeze")
    for row in inventory["rows"]:
        if _sha256(Path(row["cell_manifest_path"])) != row["cell_manifest_sha256"]:
            raise ValueError(f"cell manifest changed: {row['cell_root']}")
        for artifact in row["artifacts"].values():
            if _sha256(Path(artifact["path"])) != artifact["sha256"]:
                raise ValueError(f"archived method changed: {artifact['path']}")


def _evaluate_artifact(
    *,
    protocol: dict[str, Any],
    row: dict[str, Any],
    artifact_kind: str,
    output_dir: Path,
) -> dict[str, Any]:
    suite_root = Path(str(protocol["owner_suite_root"]))
    task_id = str(row["task_id"])
    owner = suite_root / task_id / "owner_eval"
    source_workspace = (
        Path(str(row["cell_root"])).parents[2]
        / "tasks"
        / task_id
        / "workspace_seed"
    )
    method_path = Path(row["artifacts"][artifact_kind]["path"])
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="egab-hill-hidden-") as temporary:
        workspace = Path(temporary) / "workspace"
        workspace.mkdir()
        (workspace / "public").mkdir()
        shutil.copy2(method_path, workspace / "method.py")
        shutil.copy2(source_workspace / "public" / "train.csv", workspace / "public" / "train.csv")
        command = [
            sys.executable,
            str(owner / "launcher.py"),
            "--task-id",
            task_id,
            "--phase",
            "confirmatory",
            "--experiment-root",
            str(output_dir.parents[3]),
            "--owner-evaluator-root",
            str(owner),
            "--workspace",
            str(workspace),
            "--output-dir",
            str(output_dir),
        ]
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                command,
                cwd=workspace,
                env=_sanitized_environment(),
                capture_output=True,
                text=True,
                check=False,
                timeout=150,
            )
            timed_out = False
        except subprocess.TimeoutExpired as exc:
            completed = None
            timed_out = True
            stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        wall_time = time.perf_counter() - started
    metrics_path = output_dir / "metrics.json"
    metrics = _load(metrics_path) if metrics_path.is_file() else {
        "status": "invalid_submission",
        "submission_valid": False,
        "error": "owner evaluator did not produce metrics",
    }
    record = {
        "block_id": row["block_id"],
        "framework": row["framework"],
        "task_id": task_id,
        "replicate_id": row["replicate_id"],
        "pair_id": row["pair_id"],
        "stratum": row["stratum"],
        "arm": row["arm"],
        "artifact_kind": artifact_kind,
        "artifact_sha256": row["artifacts"][artifact_kind]["sha256"],
        "return_code": completed.returncode if completed is not None else None,
        "timed_out": timed_out,
        "wall_time_seconds": wall_time,
        "stdout": completed.stdout if completed is not None else stdout,
        "stderr": completed.stderr if completed is not None else stderr,
        "metrics": metrics,
    }
    atomic_write_json(output_dir.parent / f"{artifact_kind}_execution.json", record)
    return record


def _valid_metric(record: dict[str, Any]) -> float | None:
    metrics = record["metrics"]
    value = metrics.get("roc_auc")
    if (
        record.get("return_code") != 0
        or record.get("timed_out")
        or metrics.get("status") != "ok"
        or metrics.get("submission_valid") is False
        or isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        return None
    return float(value)


def paired_hidden_effects(
    records: Sequence[dict[str, Any]],
    *,
    baseline_hidden: dict[str, float],
    artifact_kind: str,
) -> list[dict[str, Any]]:
    selected = [row for row in records if row["artifact_kind"] == artifact_kind]
    grouped: dict[tuple[str, str, int], dict[str, dict[str, Any]]] = {}
    for row in selected:
        key = (str(row["block_id"]), str(row["task_id"]), int(row["replicate_id"]))
        grouped.setdefault(key, {})[str(row["arm"])] = row
    pairs: list[dict[str, Any]] = []
    for (block_id, task_id, replicate_id), arms in sorted(grouped.items()):
        if set(arms) != {"LITERATURE_PRIOR", "UNIFORM_PRIOR"}:
            raise ValueError(f"hidden pair is incomplete: {block_id}/{task_id}/{replicate_id}")
        literature_raw = _valid_metric(arms["LITERATURE_PRIOR"])
        uniform_raw = _valid_metric(arms["UNIFORM_PRIOR"])
        literature = literature_raw if literature_raw is not None else baseline_hidden[task_id]
        uniform = uniform_raw if uniform_raw is not None else baseline_hidden[task_id]
        pairs.append(
            {
                "block_id": block_id,
                "task_id": task_id,
                "replicate_id": replicate_id,
                "pair_id": arms["LITERATURE_PRIOR"]["pair_id"],
                "stratum": arms["LITERATURE_PRIOR"]["stratum"],
                "literature_hidden_roc_auc": literature,
                "uniform_hidden_roc_auc": uniform,
                "literature_valid": literature_raw is not None,
                "uniform_valid": uniform_raw is not None,
                "literature_imputed_from_incumbent": literature_raw is None,
                "uniform_imputed_from_incumbent": uniform_raw is None,
                "hidden_delta": literature - uniform,
            }
        )
    return pairs


def _analyze(
    *, protocol: dict[str, Any], inventory: dict[str, Any], records: list[dict[str, Any]]
) -> dict[str, Any]:
    suite_tasks = _suite_tasks(protocol)
    baseline_hidden = {
        task_id: float(row["baseline_metric"]["hidden"])
        for task_id, row in suite_tasks.items()
    }
    candidate_pairs = paired_hidden_effects(
        records, baseline_hidden=baseline_hidden, artifact_kind="raw_candidate"
    )
    final_pairs = paired_hidden_effects(
        records, baseline_hidden=baseline_hidden, artifact_kind="public_selected_final"
    )
    blocks: list[dict[str, Any]] = []
    for block in protocol["blocks"]:
        block_id = str(block["block_id"])
        root = Path(str(block["experiment_root"]))
        contract = _load(root / str(block["contract_file"]))
        public = _load(root / str(block["analysis_file"]))
        probabilities = {
            str(key): float(value)
            for key, value in contract["estimator"]["stratum_probabilities"].items()
        }
        task_ids = [str(value) for value in contract["task_ids"]]
        block_candidate = [row for row in candidate_pairs if row["block_id"] == block_id]
        block_final = [row for row in final_pairs if row["block_id"] == block_id]
        candidate_effect = weighted_estimate(
            block_candidate,
            metric="hidden_delta",
            task_ids=task_ids,
            probabilities=probabilities,
        )
        final_effect = weighted_estimate(
            block_final,
            metric="hidden_delta",
            task_ids=task_ids,
            probabilities=probabilities,
        )
        public_candidate = float(public["weighted_marginal_candidate_auc_delta"])
        public_final = float(public["weighted_marginal_final_auc_delta"])
        blocks.append(
            {
                "block_id": block_id,
                "framework": block["framework"],
                "task_ids": task_ids,
                "stratum_probabilities": probabilities,
                "candidate_pair_count": len(block_candidate),
                "candidate_hidden_weighted_delta": candidate_effect,
                "candidate_public_weighted_delta": public_candidate,
                "candidate_hidden_minus_public_delta": candidate_effect - public_candidate,
                "candidate_distribution": describe([row["hidden_delta"] for row in block_candidate]),
                "candidate_task_effects": [
                    {
                        "task_id": task_id,
                        "weighted_delta": weighted_estimate(
                            [row for row in block_candidate if row["task_id"] == task_id],
                            metric="hidden_delta",
                            task_ids=[task_id],
                            probabilities=probabilities,
                        ),
                    }
                    for task_id in task_ids
                ],
                "candidate_pairs": block_candidate,
                "final_hidden_weighted_delta": final_effect,
                "final_public_weighted_delta": public_final,
                "final_hidden_minus_public_delta": final_effect - public_final,
                "final_distribution": describe([row["hidden_delta"] for row in block_final]),
                "final_task_effects": [
                    {
                        "task_id": task_id,
                        "weighted_delta": weighted_estimate(
                            [row for row in block_final if row["task_id"] == task_id],
                            metric="hidden_delta",
                            task_ids=[task_id],
                            probabilities=probabilities,
                        ),
                    }
                    for task_id in task_ids
                ],
                "final_pairs": block_final,
                "invalid_artifact_count_by_arm": {
                    arm: sum(
                        _valid_metric(row) is None
                        for row in records
                        if row["block_id"] == block_id and row["arm"] == arm
                    )
                    for arm in ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
                },
            }
        )
    return {
        "contract_version": RESULT_CONTRACT,
        "status": "complete",
        "evidence_tier": protocol["evidence_tier"],
        "protocol_sha256": inventory["protocol_sha256"],
        "inventory_sha256": None,
        "model_calls": 0,
        "hidden_feedback": False,
        "artifact_execution_count": len(records),
        "blocks": blocks,
        "claim_boundary": (
            "Post-public, no-feedback external validation of sealed Hill-Valley artifacts. "
            "It is not part of the original public confirmatory protocol and does not "
            "remove benchmark-selection bias."
        ),
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB V14 Hill-Valley Hidden External Validation",
        "",
        "This is a post-public, no-feedback evaluation of sealed artifacts on the disjoint owner test split.",
        "",
        "| Framework | Endpoint | Public delta | Hidden delta | Hidden - public | W/T/L | Invalid artifacts |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for block in report["blocks"]:
        for endpoint in ("candidate", "final"):
            distribution = block[f"{endpoint}_distribution"]
            invalid = sum(block["invalid_artifact_count_by_arm"].values())
            lines.append(
                f"| {block['framework']} | {endpoint} | "
                f"{block[f'{endpoint}_public_weighted_delta']:+.6f} | "
                f"{block[f'{endpoint}_hidden_weighted_delta']:+.6f} | "
                f"{block[f'{endpoint}_hidden_minus_public_delta']:+.6f} | "
                f"{distribution['wins']}/{distribution['ties']}/{distribution['losses']} | {invalid} |"
            )
    lines.extend(
        [
            "",
            "## Boundary",
            "",
            "- Methods, hypotheses, and public selections were not changed.",
            "- No model call, hidden feedback, or automatic retry was used.",
            "- Invalid hidden candidates are assigned the frozen incumbent hidden metric in the primary intention-to-treat estimate.",
            "- The result tests endpoint persistence within Hill-Valley; it does not repair task-selection bias or establish cross-domain generalization.",
            "",
        ]
    )
    return "\n".join(lines)


def execute(
    *, protocol_path: Path, inventory_path: Path, output_root: Path
) -> dict[str, Any]:
    protocol = _load(protocol_path)
    inventory = _load(inventory_path)
    _verify_inventory(protocol_path, inventory)
    output_root.mkdir(parents=True, exist_ok=True)
    status_path = output_root / "RUN_STATUS.json"
    records: list[dict[str, Any]] = []
    total = int(inventory["artifact_count"])
    for cell_index, row in enumerate(inventory["rows"], start=1):
        cell_name = Path(str(row["cell_root"])).name
        for artifact_kind in ARTIFACT_PATHS:
            execution_parent = output_root / "executions" / str(row["block_id"]) / cell_name
            record_path = execution_parent / f"{artifact_kind}_execution.json"
            if record_path.is_file():
                record = _load(record_path)
                if record.get("artifact_sha256") != row["artifacts"][artifact_kind]["sha256"]:
                    raise ValueError(f"completed execution identity mismatch: {record_path}")
            else:
                record = _evaluate_artifact(
                    protocol=protocol,
                    row=row,
                    artifact_kind=artifact_kind,
                    output_dir=execution_parent / artifact_kind / "evaluator_output",
                )
            records.append(record)
            atomic_write_json(
                status_path,
                {
                    "status": "running",
                    "completed_artifacts": len(records),
                    "total_artifacts": total,
                    "model_calls": 0,
                },
            )
    report = _analyze(protocol=protocol, inventory=inventory, records=records)
    report["inventory_sha256"] = _sha256(inventory_path)
    atomic_write_json(output_root / "HIDDEN_EXTERNAL_VALIDATION.json", report)
    (output_root / "HIDDEN_EXTERNAL_VALIDATION.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    atomic_write_json(
        status_path,
        {
            "status": "complete",
            "completed_artifacts": len(records),
            "total_artifacts": total,
            "model_calls": 0,
        },
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", type=Path, required=True)
    subparsers = parser.add_subparsers(dest="command", required=True)
    freeze = subparsers.add_parser("freeze")
    freeze.add_argument("--inventory", type=Path, required=True)
    run = subparsers.add_parser("run")
    run.add_argument("--inventory", type=Path, required=True)
    run.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        report = freeze_inventory(protocol_path=args.protocol, output=args.inventory)
    else:
        report = execute(
            protocol_path=args.protocol,
            inventory_path=args.inventory,
            output_root=args.output_root,
        )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
