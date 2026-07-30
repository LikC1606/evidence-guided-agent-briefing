#!/usr/bin/env python3
"""Freeze and execute the one-shot glider-dynamics hidden evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "glider_dynamics"
FRAMEWORKS = ("deepscientist", "autoresearch")
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
STRATA = ("shared_true", "literature_only_true", "shared_false")
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}
PROTOCOL_CONTRACT = "egab.glider_dynamics_hidden_protocol.v1"
PLAN_CONTRACT = "egab.glider_dynamics_hidden_plan.v1"
EXECUTION_CONTRACT = "egab.glider_dynamics_hidden_execution.v1"
PLAN_NAME = "HIDDEN_CONFIRMATORY_PLAN.json"
AUDIT_NAME = "HIDDEN_EXECUTION_AUDIT.json"
LOCK_NAME = "HIDDEN_EXECUTION_LOCK.json"
SCRIPT_PATHS = {
    "runner": Path(__file__).resolve(),
    "analyzer": Path(__file__).with_name("analyze_glider_dynamics_hidden.py").resolve(),
}
SOURCE_FILES = {
    "deepscientist": {
        "contract": "GLIDER_DYNAMICS_FRESH_STATE_CONTRACT.json",
        "analysis": "GLIDER_DYNAMICS_FRESH_STATE_AUDIT_ERRATUM.json",
    },
    "autoresearch": {
        "contract": "GLIDER_DYNAMICS_AUTORESEARCH_REPLICATION_CONTRACT.json",
        "analysis": "GLIDER_DYNAMICS_AUTORESEARCH_REPLICATION_ANALYSIS.json",
    },
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def owner_evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in ("launcher.py", "scorer.py", "test_inputs.csv", "test_labels.csv"):
        path = root / name
        if not path.is_file():
            raise ValueError(f"owner evaluator file is missing: {path}")
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _validate_source_gate(framework: str, analysis: dict[str, Any]) -> None:
    if framework == "deepscientist":
        valid = (
            analysis.get("status") == "development_gate_passed_after_audit_erratum"
            and analysis.get("corrected_gate", {}).get("passed") is True
            and analysis.get("all_corrected_trace_audits_passed") is True
            and analysis.get("metrics_recomputed_or_changed") is False
            and analysis.get("hidden_evaluation_allowed") is False
        )
    else:
        valid = (
            analysis.get("status") == "replication_gate_passed"
            and analysis.get("decision")
            == "eligible_to_freeze_hidden_evaluation_protocol"
            and analysis.get("gate", {}).get("passed") is True
            and analysis.get("all_audits_passed") is True
            and analysis.get("hidden_evaluation_allowed") is False
            and analysis.get("hidden_metrics_used") is False
        )
    if not valid:
        raise ValueError(f"{framework} public gate is not eligible for hidden freeze")


def _validate_source_contract(
    framework: str, contract: dict[str, Any]
) -> list[dict[str, Any]]:
    rows = contract.get("rows")
    if (
        contract.get("task_id") != TASK_ID
        or contract.get("framework") != framework
        or contract.get("proposal_space") != "open"
        or contract.get("online_prior_update") is not False
        or contract.get("automatic_retry") is not False
        or contract.get("hidden_evaluation_allowed") is not False
        or not isinstance(rows, list)
        or len(rows) != 12
    ):
        raise ValueError(f"{framework} source contract is not frozen public-only")
    for stratum, quota in STRATUM_QUOTAS.items():
        pairs = {
            str(row.get("pair_id"))
            for row in rows
            if isinstance(row, dict) and row.get("stratum") == stratum
        }
        if len(pairs) != quota:
            raise ValueError(f"{framework} stratum quota mismatch: {stratum}")
    return rows


def _job_id(framework: str, row: dict[str, Any]) -> str:
    payload = (
        f"egab-glider-dynamics-hidden-confirmatory-v1|{framework}|"
        f"{row['pair_id']}|{row['arm']}"
    )
    return f"hidden-{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]}"


def _collect_source_rows(
    *, framework: str, source_root: Path, frozen_root: Path
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    files = SOURCE_FILES[framework]
    contract_path = source_root / files["contract"]
    analysis_path = source_root / files["analysis"]
    contract = _load(contract_path)
    analysis = _load(analysis_path)
    _validate_source_gate(framework, analysis)
    source_rows = _validate_source_contract(framework, contract)
    train_source = source_root / "workspace_seed" / "public" / "train.csv"
    if not train_source.is_file():
        raise ValueError(f"source training data is missing: {train_source}")
    label_audit_path = source_root / "PUBLIC_LABEL_ACCESS_AUDIT.json"
    label_audit_hash: str | None = None
    if framework == "deepscientist":
        label_audit = _load(label_audit_path)
        if (
            label_audit.get("audited_cells") != 12
            or label_audit.get("audited_rollout_files") != 24
            or label_audit.get("observed_agent_access") is not False
            or label_audit.get("metric_changes") is not False
        ):
            raise ValueError("DeepScientist public-label access audit is not clean")
        label_audit_hash = _sha256(label_audit_path)

    rows: list[dict[str, Any]] = []
    seen_jobs: set[str] = set()
    for source_row in sorted(source_rows, key=lambda item: int(item["order"])):
        order = int(source_row["order"])
        order_report = _load(source_root / f"RUN_ORDER_{order:02d}.json")
        status = order_report.get("status")
        if (
            order_report.get("order") != order
            or order_report.get("arm") != source_row.get("arm")
            or order_report.get("pair_id") != source_row.get("pair_id")
            or not isinstance(status, dict)
            or status.get("status") != "complete"
            or status.get("counted") is not True
            or status.get("automatic_retry") is not False
            or status.get("framework") != framework
        ):
            raise ValueError(f"invalid source run order: {framework}/{order}")
        cell_root = Path(str(status["cell_root"])).expanduser().resolve()
        if source_root not in cell_root.parents:
            raise ValueError(f"source cell escaped experiment root: {framework}/{order}")
        leaked_labels = list(cell_root.rglob("validation_labels.csv"))
        if leaked_labels and framework == "autoresearch":
            raise ValueError(
                f"agent cell still contains public validation labels: {framework}/{order}"
            )
        round_root = cell_root / "rounds" / "round_001"
        report_path = round_root / "agent_report.json"
        method_path = round_root / "method.py"
        report = _load(report_path)
        selection = report.get("public_selection")
        if not isinstance(selection, dict):
            raise ValueError(f"public selection missing: {framework}/{order}")
        final_hashes = selection.get("final_edit_sha256")
        expected_hash = (
            final_hashes.get("method.py") if isinstance(final_hashes, dict) else None
        )
        if not isinstance(expected_hash, str) or _sha256(method_path) != expected_hash:
            raise ValueError(f"public-selected method hash mismatch: {framework}/{order}")

        job_id = _job_id(framework, source_row)
        if job_id in seen_jobs:
            raise ValueError(f"duplicate hidden job id: {job_id}")
        seen_jobs.add(job_id)
        workspace = frozen_root / "methods" / framework / job_id
        (workspace / "public").mkdir(parents=True)
        shutil.copy2(method_path, workspace / "method.py")
        shutil.copy2(train_source, workspace / "public" / "train.csv")
        if _sha256(workspace / "method.py") != expected_hash:
            raise ValueError(f"frozen method copy mismatch: {job_id}")
        rows.append(
            {
                "hidden_job_id": job_id,
                "framework": framework,
                "source_order": order,
                "arm": source_row["arm"],
                "pair_id": source_row["pair_id"],
                "replicate_id": int(source_row["replicate_id"]),
                "stratum": source_row["stratum"],
                "method_sha256": expected_hash,
                "train_sha256": _sha256(workspace / "public" / "train.csv"),
                "frozen_workspace": str(workspace.resolve()),
                "source_method": str(method_path),
                "source_agent_report_sha256": _sha256(report_path),
                "public_final_mean_nmse": float(selection["final_metric"]),
                "candidate_promoted": selection.get("candidate_promoted") is True,
            }
        )
    hashes = {
        "contract_sha256": _sha256(contract_path),
        "analysis_sha256": _sha256(analysis_path),
    }
    if label_audit_hash is not None:
        hashes["public_label_access_audit_sha256"] = label_audit_hash
    return rows, hashes


def freeze(
    *,
    protocol_path: Path,
    deepscientist_root: Path,
    autoresearch_root: Path,
    benchmark_root: Path,
    output: Path,
) -> dict[str, Any]:
    protocol_file = protocol_path.expanduser().resolve()
    benchmark = benchmark_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    protocol = _load(protocol_file)
    if (
        protocol.get("contract_version") != PROTOCOL_CONTRACT
        or protocol.get("status") != "frozen_before_hidden_evaluation"
        or protocol.get("task_id") != TASK_ID
        or tuple(protocol.get("frameworks", [])) != FRAMEWORKS
        or tuple(protocol.get("arms", [])) != ARMS
        or protocol.get("execution", {}).get("model_calls_allowed") is not False
        or protocol.get("execution", {}).get("automatic_retry") is not False
        or protocol.get("execution", {}).get("selective_rerun_allowed") is not False
    ):
        raise ValueError("glider hidden protocol is not frozen")
    if destination.exists():
        raise FileExistsError(f"hidden freeze output already exists: {destination}")
    destination.mkdir(parents=True)

    benchmark_manifest_path = benchmark / "build_manifest.json"
    benchmark_manifest = _load(benchmark_manifest_path)
    evaluator_hash = owner_evaluator_sha256(benchmark / "owner_eval")
    if (
        benchmark_manifest.get("task_id") != TASK_ID
        or benchmark_manifest.get("evaluator_sha256") != evaluator_hash
        or benchmark_manifest.get("split_counts", {}).get("test") != 80
    ):
        raise ValueError("hidden benchmark identity or evaluator hash changed")

    roots = {
        "deepscientist": deepscientist_root.expanduser().resolve(),
        "autoresearch": autoresearch_root.expanduser().resolve(),
    }
    rows: list[dict[str, Any]] = []
    source_hashes: dict[str, dict[str, str]] = {}
    for framework in FRAMEWORKS:
        collected, hashes = _collect_source_rows(
            framework=framework,
            source_root=roots[framework],
            frozen_root=destination,
        )
        rows.extend(collected)
        source_hashes[framework] = hashes
    if len(rows) != 24 or len({row["hidden_job_id"] for row in rows}) != 24:
        raise ValueError("hidden freeze requires 24 unique methods")

    plan = {
        "contract_version": PLAN_CONTRACT,
        "protocol_id": protocol["protocol_id"],
        "status": "frozen_before_hidden_evaluation",
        "task_id": TASK_ID,
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "row_count": 24,
        "hidden_metrics_computed": False,
        "model_calls_allowed": False,
        "automatic_retry": False,
        "selective_rerun_allowed": False,
        "adaptation_allowed": False,
        "protocol_path": str(protocol_file),
        "protocol_sha256": _sha256(protocol_file),
        "benchmark_root": str(benchmark),
        "benchmark_manifest_sha256": _sha256(benchmark_manifest_path),
        "owner_evaluator_sha256": evaluator_hash,
        "hidden_test_row_count": 80,
        "methods_frozen_after_public_gates": True,
        "source_hashes": source_hashes,
        "script_sha256": {
            name: _sha256(path) for name, path in SCRIPT_PATHS.items()
        },
        "estimator": {
            "pair_effect": "uniform_mean_nmse_minus_literature_mean_nmse",
            "positive_favors": "LITERATURE_PRIOR",
            "stratum_probabilities": protocol["stratum_probabilities"],
        },
        "primary_gate": protocol["primary_gate"],
        "rows": rows,
    }
    atomic_write_json(destination / PLAN_NAME, plan)
    return plan


def _validate_plan(plan_path: Path, benchmark: Path) -> dict[str, Any]:
    plan = _load(plan_path)
    if (
        plan.get("contract_version") != PLAN_CONTRACT
        or plan.get("status") != "frozen_before_hidden_evaluation"
        or plan.get("task_id") != TASK_ID
        or plan.get("row_count") != 24
        or plan.get("hidden_metrics_computed") is not False
        or plan.get("model_calls_allowed") is not False
        or plan.get("automatic_retry") is not False
        or plan.get("selective_rerun_allowed") is not False
        or len(plan.get("rows", [])) != 24
    ):
        raise ValueError("glider hidden method plan is not executable")
    for name, path in SCRIPT_PATHS.items():
        if plan.get("script_sha256", {}).get(name) != _sha256(path):
            raise ValueError(f"hidden {name} script changed after freeze")
    if plan.get("protocol_sha256") != _sha256(Path(str(plan["protocol_path"]))):
        raise ValueError("hidden protocol changed after method freeze")
    manifest_path = benchmark / "build_manifest.json"
    if plan.get("benchmark_manifest_sha256") != _sha256(manifest_path):
        raise ValueError("hidden benchmark manifest changed after method freeze")
    if plan.get("owner_evaluator_sha256") != owner_evaluator_sha256(
        benchmark / "owner_eval"
    ):
        raise ValueError("hidden owner evaluator changed after method freeze")
    return plan


def run(
    *, plan_path: Path, benchmark_root: Path, output: Path, timeout: int = 180
) -> dict[str, Any]:
    plan_file = plan_path.expanduser().resolve()
    benchmark = benchmark_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    plan = _validate_plan(plan_file, benchmark)
    lock_path = plan_file.parent / LOCK_NAME
    if lock_path.exists():
        raise FileExistsError(f"hidden plan already consumed: {lock_path}")
    if destination.exists():
        raise FileExistsError(f"hidden execution output already exists: {destination}")
    lock = {
        "contract_version": "egab.glider_dynamics_hidden_execution_lock.v1",
        "status": "claimed_before_hidden_evaluation",
        "plan_sha256": _sha256(plan_file),
        "execution_root": str(destination),
        "automatic_retry": False,
        "selective_rerun": False,
    }
    atomic_write_json(lock_path, lock)
    destination.mkdir(parents=True)
    audit_path = destination / AUDIT_NAME
    owner_root = benchmark / "owner_eval"
    launcher = owner_root / "launcher.py"
    rows: list[dict[str, Any]] = []
    audit: dict[str, Any] = {
        "contract_version": EXECUTION_CONTRACT,
        "status": "running",
        "task_id": TASK_ID,
        "plan_sha256": _sha256(plan_file),
        "protocol_sha256": plan["protocol_sha256"],
        "owner_evaluator_sha256_before": owner_evaluator_sha256(owner_root),
        "owner_evaluator_sha256_after": None,
        "expected_row_count": 24,
        "completed_row_count": 0,
        "model_calls": 0,
        "automatic_retry": False,
        "selective_rerun": False,
        "rows": rows,
    }
    atomic_write_json(audit_path, audit)

    for index, row in enumerate(plan["rows"], start=1):
        workspace = Path(str(row["frozen_workspace"])).expanduser().resolve()
        method = workspace / "method.py"
        train = workspace / "public" / "train.csv"
        if _sha256(method) != row["method_sha256"] or _sha256(train) != row["train_sha256"]:
            raise ValueError(f"frozen workspace changed: {row['hidden_job_id']}")
        job_root = destination / f"order-{index:02d}-{row['hidden_job_id']}"
        job_root.mkdir()
        results = job_root / "results"
        command = [
            sys.executable,
            str(launcher),
            "--task-id",
            TASK_ID,
            "--phase",
            "confirmatory",
            "--experiment-root",
            str(destination),
            "--owner-evaluator-root",
            str(owner_root),
            "--workspace",
            str(workspace),
            "--output-dir",
            str(results),
        ]
        timed_out = False
        try:
            completed = subprocess.run(
                command,
                cwd=owner_root,
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return_code = completed.returncode
            stdout = completed.stdout
            stderr = completed.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            return_code = None
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
        (job_root / "stdout.log").write_text(str(stdout), encoding="utf-8")
        (job_root / "stderr.log").write_text(str(stderr), encoding="utf-8")
        metrics_path = results / "metrics.json"
        metrics = _load(metrics_path) if metrics_path.is_file() else {}
        row_audit = {
            "order": index,
            "hidden_job_id": row["hidden_job_id"],
            "framework": row["framework"],
            "arm": row["arm"],
            "pair_id": row["pair_id"],
            "replicate_id": row["replicate_id"],
            "stratum": row["stratum"],
            "method_sha256": row["method_sha256"],
            "return_code": return_code,
            "timed_out": timed_out,
            "metrics_status": metrics.get("status", "missing"),
            "metrics_path": str(metrics_path),
            "evaluation_attempts": 1,
        }
        if _sha256(method) != row["method_sha256"]:
            row_audit["metrics_status"] = "method_mutated"
        rows.append(row_audit)
        audit["completed_row_count"] = len(rows)
        atomic_write_json(audit_path, audit)

    audit["status"] = "complete"
    audit["owner_evaluator_sha256_after"] = owner_evaluator_sha256(owner_root)
    audit["all_methods_valid"] = all(
        row["metrics_status"] == "ok" for row in rows
    )
    audit["all_methods_evaluated_exactly_once"] = all(
        row["evaluation_attempts"] == 1 for row in rows
    )
    atomic_write_json(audit_path, audit)
    lock["status"] = "complete"
    lock["execution_audit_sha256"] = _sha256(audit_path)
    atomic_write_json(lock_path, lock)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze_parser = commands.add_parser("freeze")
    freeze_parser.add_argument("--protocol", type=Path, required=True)
    freeze_parser.add_argument("--deepscientist-root", type=Path, required=True)
    freeze_parser.add_argument("--autoresearch-root", type=Path, required=True)
    freeze_parser.add_argument("--benchmark-root", type=Path, required=True)
    freeze_parser.add_argument("--output", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--plan", type=Path, required=True)
    run_parser.add_argument("--benchmark-root", type=Path, required=True)
    run_parser.add_argument("--output", type=Path, required=True)
    run_parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        report = freeze(
            protocol_path=args.protocol,
            deepscientist_root=args.deepscientist_root,
            autoresearch_root=args.autoresearch_root,
            benchmark_root=args.benchmark_root,
            output=args.output,
        )
    else:
        report = run(
            plan_path=args.plan,
            benchmark_root=args.benchmark_root,
            output=args.output,
            timeout=args.timeout,
        )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
