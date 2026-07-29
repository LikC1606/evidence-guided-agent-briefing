#!/usr/bin/env python3
"""Freeze and execute the fresh-GNW V2 hidden confirmatory method block."""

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

from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


TASK_ID = "anon-directed-network-gnw-fresh-v1"
FRAMEWORKS = ("deepscientist", "autoresearch")
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
HIDDEN_CASE_IDS = ("case-v2-001", "case-v2-002", "case-v2-003")
PLAN_CONTRACT = "egab.gnw_fresh_state_hidden_plan.v2"
PROTOCOL_CONTRACT = "egab.gnw_fresh_state_hidden_protocol.v2"
SOURCE_PROTOCOL_CONTRACT = "egab.gnw_fresh_fixed_prior_protocol.v1"
SCRIPT_PATHS = {
    "builder": Path(__file__).with_name("build_gnw_fresh_hidden_benchmark.py"),
    "owner_launcher": Path(__file__).with_name("gnw_fresh_hidden_owner_launcher.py"),
    "freezer_runner": Path(__file__),
    "analyzer": Path(__file__).with_name("analyze_gnw_fresh_state_hidden.py"),
    "remote_controller": Path(__file__).with_name("task_prior_remote_controller.py"),
    "remote_deployer": Path(__file__).with_name("deploy_heldout_remote_snapshot.py"),
    "scorer": Path(__file__).with_name("directed_network_scorer.py"),
}


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _validate_case_slots(payload: object) -> list[dict[str, Any]]:
    if not isinstance(payload, list) or len(payload) != len(HIDDEN_CASE_IDS):
        raise ValueError("hidden V2 case slots are incomplete")
    expected_sources = ("yeast", "ecoli", "yeast")
    slots: list[dict[str, Any]] = []
    all_seeds: set[int] = set()
    for raw, case_id, source in zip(
        payload, HIDDEN_CASE_IDS, expected_sources, strict=True
    ):
        if not isinstance(raw, dict):
            raise ValueError("hidden V2 case slot must be an object")
        seeds = raw.get("reserve_random_seeds")
        if (
            raw.get("case_id") != case_id
            or raw.get("source_network") != source
            or not isinstance(seeds, list)
            or len(seeds) != 8
            or any(type(value) is not int or value < 1 for value in seeds)
            or len(set(seeds)) != len(seeds)
        ):
            raise ValueError(f"hidden V2 case slot changed: {case_id}")
        if all_seeds.intersection(seeds):
            raise ValueError("hidden V2 reserve seeds must be globally unique")
        all_seeds.update(seeds)
        slots.append(raw)
    return slots


def _source_files(root: Path, framework: str) -> dict[str, Path]:
    if framework == "deepscientist":
        return {
            "contract": root / "DEEPSCIENTIST_STATE_V2_CONTRACT.json",
            "analysis": root / "DEEPSCIENTIST_STATE_V2_AUDIT_ERRATUM.json",
        }
    if framework == "autoresearch":
        return {
            "contract": root / "AUTORESEARCH_STATE_V2_REPLICATION_CONTRACT.json",
            "analysis": root / "AUTORESEARCH_STATE_V2_REPLICATION_ANALYSIS.json",
        }
    raise ValueError(f"unsupported framework: {framework}")


def _validate_source_gate(
    *, framework: str, contract: dict[str, Any], analysis: dict[str, Any]
) -> None:
    if (
        contract.get("task_id") != TASK_ID
        or contract.get("framework") != framework
        or set(contract.get("arms", [])) != set(ARMS)
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("online_prior_update") is not False
        or contract.get("proposal_space") != "open"
        or contract.get("automatic_retry") is not False
    ):
        raise ValueError(f"{framework} source contract changed")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 12:
        raise ValueError(f"{framework} source requires exactly 12 cells")
    if framework == "deepscientist":
        if (
            analysis.get("status") != "development_gate_passed_after_audit_erratum"
            or analysis.get("all_corrected_trace_audits_passed") is not True
            or analysis.get("corrected_gate", {}).get("passed") is not True
            or analysis.get("metrics_recomputed_or_changed") is not False
        ):
            raise ValueError("DeepScientist corrected public gate did not pass")
    elif (
        analysis.get("status") != "replication_gate_passed"
        or analysis.get("decision") != "eligible_to_freeze_hidden_evaluation_protocol"
        or analysis.get("all_execution_and_trace_audits_passed") is not True
        or analysis.get("cell_count") != 12
        or analysis.get("pair_count") != 6
    ):
        raise ValueError("AutoResearch public replication gate did not pass")


def _cell_index(root: Path, framework: str) -> dict[tuple[str, int], Path]:
    index: dict[tuple[str, int], Path] = {}
    campaign = root / "campaigns" / "development"
    for directory in sorted(campaign.iterdir()):
        status_path = directory / "cell_status.json"
        if not directory.is_dir() or not status_path.is_file():
            continue
        status = _load(status_path)
        if status.get("framework") != framework:
            continue
        key = (str(status.get("arm")), int(status.get("replicate_id")))
        if key in index:
            raise ValueError(f"duplicate {framework} cell: {key}")
        index[key] = directory
    return index


def _freeze_framework(
    *,
    framework: str,
    source_root: Path,
    contract: dict[str, Any],
    destination: Path,
) -> list[dict[str, Any]]:
    index = _cell_index(source_root, framework)
    rows = contract["rows"]
    expected_keys = {
        (str(row["arm"]), int(row["replicate_id"])) for row in rows
    }
    if set(index) != expected_keys:
        raise ValueError(f"{framework} source cells do not match frozen rows")
    frozen_rows: list[dict[str, Any]] = []
    for row in rows:
        arm = str(row["arm"])
        replicate_id = int(row["replicate_id"])
        directory = index[(arm, replicate_id)]
        status_path = directory / "cell_status.json"
        report_path = directory / "rounds" / "round_001" / "agent_report.json"
        source_method = directory / "rounds" / "round_001" / "method.py"
        status = _load(status_path)
        report = _load(report_path)
        selection = report.get("public_selection")
        if (
            status.get("status") != "complete"
            or status.get("counted") is not True
            or status.get("automatic_retry") is not False
            or status.get("completed_rounds") != [1]
            or not isinstance(selection, dict)
        ):
            raise ValueError(f"source cell is not a frozen terminal run: {directory}")
        expected_hashes = selection.get("final_edit_sha256")
        if not isinstance(expected_hashes, dict):
            raise ValueError(f"public selection hash is missing: {directory}")
        observed_hash = _sha256(source_method)
        if observed_hash != expected_hashes.get("method.py"):
            raise ValueError(f"public-selected method hash mismatch: {directory}")
        frozen = destination / "methods" / framework / arm / f"replicate-{replicate_id}"
        frozen.mkdir(parents=True)
        shutil.copy2(source_method, frozen / "method.py")
        frozen_rows.append(
            {
                "framework": framework,
                "source_order": int(row["order"]),
                "arm": arm,
                "replicate_id": replicate_id,
                "pair_id": str(row["pair_id"]),
                "stratum": str(row["stratum"]),
                "natural_stratum_probability": float(
                    row["natural_stratum_probability"]
                ),
                "sampled_state": str(row["expected_sampled_state"]),
                "source_cell_id": str(status["cell_id"]),
                "source_cell_root": str(directory),
                "source_cell_status_sha256": _sha256(status_path),
                "source_agent_report_sha256": _sha256(report_path),
                "public_final_auprc": float(selection["final_metric"]),
                "public_candidate_valid": selection.get("candidate_valid") is True,
                "method_sha256": observed_hash,
                "local_workspace": str(frozen),
                "hidden_job_id": (
                    f"hidden-{framework}-r{replicate_id}-"
                    f"{arm.lower().replace('_', '-')}"
                ),
            }
        )
    return frozen_rows


def freeze(
    *,
    hidden_protocol_path: Path,
    source_protocol_path: Path,
    deepscientist_root: Path,
    autoresearch_root: Path,
    remote_experiment_root: str,
    output: Path,
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    hidden_protocol_file = hidden_protocol_path.expanduser().resolve()
    source_protocol_file = source_protocol_path.expanduser().resolve()
    hidden_protocol = _load(hidden_protocol_file)
    source_protocol = _load(source_protocol_file)
    case_slots = _validate_case_slots(hidden_protocol.get("case_slots"))
    if (
        hidden_protocol.get("contract_version") != PROTOCOL_CONTRACT
        or hidden_protocol.get("status") != "frozen_before_hidden_generation"
        or tuple(hidden_protocol.get("frameworks", [])) != FRAMEWORKS
        or tuple(hidden_protocol.get("arms", [])) != ARMS
        or tuple(hidden_protocol.get("hidden_case_ids", [])) != HIDDEN_CASE_IDS
    ):
        raise ValueError("hidden confirmatory protocol changed")
    if (
        source_protocol.get("contract_version") != SOURCE_PROTOCOL_CONTRACT
        or source_protocol.get("protocol_id")
        != hidden_protocol.get("source_protocol_id")
    ):
        raise ValueError("hidden and source protocols disagree")

    source_roots = {
        "deepscientist": deepscientist_root.expanduser().resolve(),
        "autoresearch": autoresearch_root.expanduser().resolve(),
    }
    contracts: dict[str, dict[str, Any]] = {}
    source_artifacts: dict[str, dict[str, str]] = {}
    root.mkdir(parents=True)
    frozen_rows: list[dict[str, Any]] = []
    for framework in FRAMEWORKS:
        files = _source_files(source_roots[framework], framework)
        contract = _load(files["contract"])
        analysis = _load(files["analysis"])
        _validate_source_gate(
            framework=framework, contract=contract, analysis=analysis
        )
        contracts[framework] = contract
        source_artifacts[framework] = {
            "root": str(source_roots[framework]),
            "contract_path": str(files["contract"]),
            "contract_sha256": _sha256(files["contract"]),
            "analysis_path": str(files["analysis"]),
            "analysis_sha256": _sha256(files["analysis"]),
        }
        frozen_rows.extend(
            _freeze_framework(
                framework=framework,
                source_root=source_roots[framework],
                contract=contract,
                destination=root,
            )
        )
    reference = contracts[FRAMEWORKS[0]]
    for framework in FRAMEWORKS[1:]:
        compared = contracts[framework]
        for key in (
            "task_id",
            "evaluator_sha256",
            "literature_probability_true",
            "uniform_probability_true",
            "factor_id",
        ):
            if compared.get(key) != reference.get(key):
                raise ValueError(f"cross-framework source mismatch: {key}")
        if compared.get("estimator") != reference.get("estimator"):
            raise ValueError("cross-framework estimator mismatch")
    if len(frozen_rows) != 24 or len(
        {row["hidden_job_id"] for row in frozen_rows}
    ) != 24:
        raise ValueError("hidden freeze requires 24 unique final methods")

    plan: dict[str, Any] = {
        "contract_version": PLAN_CONTRACT,
        "status": "frozen_before_hidden_generation",
        "task_id": TASK_ID,
        "source_protocol_id": source_protocol["protocol_id"],
        "source_protocol_sha256": _sha256(source_protocol_file),
        "hidden_protocol_id": hidden_protocol["protocol_id"],
        "hidden_protocol_sha256": _sha256(hidden_protocol_file),
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "hidden_case_ids": list(HIDDEN_CASE_IDS),
        "case_slots": case_slots,
        "remote_experiment_root": remote_experiment_root,
        "public_evaluator_sha256": reference["evaluator_sha256"],
        "estimator": reference["estimator"],
        "statistics": hidden_protocol["statistics"],
        "model_calls_allowed": False,
        "automatic_retry": False,
        "selective_rerun_allowed": False,
        "method_selection": "public_selection.final_edit_sha256 from round_001",
        "row_count": len(frozen_rows),
        "source_artifacts": source_artifacts,
        "script_sha256": {
            name: _sha256(path) for name, path in SCRIPT_PATHS.items()
        },
        "methods_sha256": _tree_sha256(root / "methods"),
        "rows": frozen_rows,
    }
    atomic_write_json(root / "HIDDEN_CONFIRMATORY_PLAN.json", plan)
    return plan


def _validate_plan_scripts(plan: dict[str, Any]) -> None:
    expected = plan.get("script_sha256")
    if not isinstance(expected, dict) or set(expected) != set(SCRIPT_PATHS):
        raise ValueError("hidden plan script hashes are incomplete")
    for name, path in SCRIPT_PATHS.items():
        if _sha256(path) != expected[name]:
            raise ValueError(f"frozen hidden script changed: {name}")


def _validate_deployment(
    *, benchmark_root: Path, deployment: dict[str, Any], plan: dict[str, Any]
) -> str:
    manifest = _load(benchmark_root / "HIDDEN_BENCHMARK_MANIFEST.json")
    plan_path = Path(str(plan["plan_path"])) if "plan_path" in plan else None
    if (
        manifest.get("status") != "ready_for_immutable_remote_deployment"
        or manifest.get("task_id") != TASK_ID
        or tuple(manifest.get("hidden_case_ids", [])) != HIDDEN_CASE_IDS
        or manifest.get("methods_frozen_before_hidden_generation") is not True
        or manifest.get("metrics_computed") is not False
    ):
        raise ValueError("hidden benchmark manifest is invalid")
    if plan_path is not None and manifest.get("method_plan_sha256") != _sha256(plan_path):
        raise ValueError("hidden benchmark used a different method plan")
    if (
        deployment.get("status") != "ok"
        or deployment.get("task_id") != TASK_ID
        or deployment.get("remote_experiment_root")
        != plan["remote_experiment_root"]
        or deployment.get("owner_read_only") is not True
    ):
        raise ValueError("hidden remote deployment does not match the plan")
    expected_files = {
        f"owner_eval/{key}": value
        for key, value in manifest["owner_eval_sha256"].items()
    }
    expected_files.update(
        {
            f"agent_seed/{key}": value
            for key, value in manifest["agent_seed_sha256"].items()
        }
    )
    deployed_files = {
        str(row["path"]): str(row["sha256"])
        for row in deployment.get("files", [])
        if isinstance(row, dict)
    }
    if deployed_files != expected_files:
        raise ValueError("deployed hidden snapshot hashes differ from the local build")
    return str(manifest["evaluator_sha256"])


def run(
    *,
    plan_path: Path,
    benchmark_root: Path,
    deployment_path: Path,
    output: Path,
    timeout: int = 240,
) -> dict[str, Any]:
    plan_file = plan_path.expanduser().resolve()
    benchmark = benchmark_root.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    plan = _load(plan_file)
    plan["plan_path"] = str(plan_file)
    if (
        plan.get("contract_version") != PLAN_CONTRACT
        or plan.get("status") != "frozen_before_hidden_generation"
        or plan.get("model_calls_allowed") is not False
        or plan.get("automatic_retry") is not False
        or plan.get("selective_rerun_allowed") is not False
        or plan.get("row_count") != 24
    ):
        raise ValueError("hidden method plan is not executable")
    _validate_plan_scripts(plan)
    evaluator_hash = _validate_deployment(
        benchmark_root=benchmark,
        deployment=_load(deployment_path.expanduser().resolve()),
        plan=plan,
    )
    root.mkdir(parents=True)
    completed: list[dict[str, Any]] = []
    audit: dict[str, Any] = {
        "contract_version": "egab.gnw_fresh_state_hidden_execution.v2",
        "status": "running",
        "task_id": TASK_ID,
        "plan_sha256": _sha256(plan_file),
        "evaluator_sha256": evaluator_hash,
        "expected_row_count": 24,
        "completed_row_count": 0,
        "model_calls": 0,
        "automatic_retry": False,
        "selective_rerun": False,
        "rows": completed,
    }
    audit_path = root / "HIDDEN_EXECUTION_AUDIT.json"
    atomic_write_json(audit_path, audit)
    for row in plan["rows"]:
        workspace = Path(str(row["local_workspace"])).expanduser().resolve()
        observed_method_hash = _sha256(workspace / "method.py")
        if observed_method_hash != row.get("method_sha256"):
            raise ValueError(f"frozen method changed: {row['hidden_job_id']}")
        results = (
            root
            / "results"
            / str(row["framework"])
            / str(row["arm"])
            / f"replicate-{row['replicate_id']}"
        )
        report = run_remote_round(
            RemoteRoundPlan(
                experiment_root=str(plan["remote_experiment_root"]),
                task_id=TASK_ID,
                job_id=str(row["hidden_job_id"]),
                phase="confirmatory",
                round_index=1,
                local_workspace=workspace,
                local_results=results,
                allowed_edit_surface=("method.py",),
            ),
            timeout=timeout,
            reuse_workspace=False,
        )
        if report.get("status") != "ok":
            audit["status"] = "aborted_infrastructure_failure"
            audit["failure_job_id"] = row["hidden_job_id"]
            audit["failure_report_path"] = str(
                results / "remote_round_report.json"
            )
            atomic_write_json(audit_path, audit)
            raise RuntimeError(f"hidden remote job failed: {row['hidden_job_id']}")
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("hidden metrics are missing")
        if (
            metrics.get("evaluator_sha256") != evaluator_hash
            or metrics.get("split") != "hidden"
            or tuple(metrics.get("case_ids", [])) != HIDDEN_CASE_IDS
            or metrics.get("case_count") != len(HIDDEN_CASE_IDS)
        ):
            raise ValueError(f"hidden metric contract mismatch: {row['hidden_job_id']}")
        case_metrics = metrics.get("case_metrics")
        if not isinstance(case_metrics, list) or len(case_metrics) != len(
            HIDDEN_CASE_IDS
        ):
            raise ValueError("hidden per-case metrics are incomplete")
        completed.append(
            {
                "hidden_job_id": row["hidden_job_id"],
                "framework": row["framework"],
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "pair_id": row["pair_id"],
                "stratum": row["stratum"],
                "method_sha256": observed_method_hash,
                "metrics_status": metrics.get("status"),
                "metrics_path": str(results / "metrics.json"),
                "remote_round_report_path": str(
                    results / "remote_round_report.json"
                ),
            }
        )
        audit["completed_row_count"] = len(completed)
        atomic_write_json(audit_path, audit)
    audit["status"] = "complete"
    audit["all_methods_valid"] = all(
        row["metrics_status"] == "ok" for row in completed
    )
    atomic_write_json(audit_path, audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    freeze_parser = subparsers.add_parser("freeze")
    freeze_parser.add_argument("--hidden-protocol", type=Path, required=True)
    freeze_parser.add_argument("--source-protocol", type=Path, required=True)
    freeze_parser.add_argument("--deepscientist-root", type=Path, required=True)
    freeze_parser.add_argument("--autoresearch-root", type=Path, required=True)
    freeze_parser.add_argument("--remote-experiment-root", required=True)
    freeze_parser.add_argument("--output", type=Path, required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--plan", type=Path, required=True)
    run_parser.add_argument("--benchmark-root", type=Path, required=True)
    run_parser.add_argument("--deployment", type=Path, required=True)
    run_parser.add_argument("--output", type=Path, required=True)
    run_parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        report = freeze(
            hidden_protocol_path=args.hidden_protocol,
            source_protocol_path=args.source_protocol,
            deepscientist_root=args.deepscientist_root,
            autoresearch_root=args.autoresearch_root,
            remote_experiment_root=args.remote_experiment_root,
            output=args.output,
        )
    else:
        report = run(
            plan_path=args.plan,
            benchmark_root=args.benchmark_root,
            deployment_path=args.deployment,
            output=args.output,
            timeout=args.timeout,
        )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
