#!/usr/bin/env python3
"""Preflight, freeze, and run the public-only DREAM4 V14 confirmatory block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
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
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.startup_belief import sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
FRAMEWORK = "autoresearch"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
EXECUTION_PHASE = "development"
REMOTE_EXPERIMENT_ROOT = "/workspace/air/egab_runs/dream4_predictive_v14_v4_20260724"
DS_ROOT = Path(r"D:\My work\DeepScientist-current")
EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
STRATA = ("shared_true", "literature_only_true", "shared_false")
CONTRACT_NAME = "CONFIRMATORY_CONTRACT.json"
CONTRACT_VERSION = "egab.dream4_predictive_v14_confirmatory.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable_codex_config_sha256(home: Path) -> str:
    config = home / "config.toml"
    if not config.is_file():
        raise FileNotFoundError(config)
    digest = _execution_codex_config_sha256(config)
    if digest is None:
        raise ValueError("unable to hash stable Codex runtime settings")
    return digest


def _deployment_path(suite: Path, task_id: str) -> Path:
    return suite / f"DEPLOYMENT_{task_id}.json"


def _remote_baseline_path(suite: Path, task_id: str) -> Path:
    return suite / f"REMOTE_BASELINE_{task_id}.json"


def stratum_probabilities(literature_probability: float) -> dict[str, float]:
    if not 0.5 < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": literature_probability - 0.5,
        "shared_false": 1.0 - literature_probability,
    }
    if not math.isclose(sum(probabilities.values()), 1.0, abs_tol=1e-12):
        raise ValueError("stratum probabilities must sum to one")
    return probabilities


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "confirmatory" / f"cell-{digest}"


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    task_id = str(row["task_id"])
    arm = str(row["arm"])
    replicate_id = int(row["replicate_id"])
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|confirmatory|counted=true|{task_id}|"
            f"{FRAMEWORK}|{arm}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        # Runtime confirmatory maps to hidden evaluation. The paper block is
        # confirmatory in design but deliberately uses only the public route.
        phase=EXECUTION_PHASE,
        allowed_edit_surface=("method.py",),
        metric_key="auprc",
        baseline_metric=float(contract["baseline_remote_public_auprc"][task_id]),
        evaluator_sha256=str(contract["evaluator_sha256"][task_id]),
        counted=True,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def verify_remote_baseline(
    *, suite_root: Path, task_id: str, output: Path
) -> dict[str, Any]:
    """Score the untouched starter remotely before any confirmatory treatment."""
    suite = suite_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    artifacts = destination.with_name(f"{destination.stem}_artifacts")
    if destination.exists() or artifacts.exists():
        raise FileExistsError(destination if destination.exists() else artifacts)
    suite_manifest = _load(suite / "SUITE_MANIFEST.json")
    task_ids = [str(value) for value in suite_manifest["confirmatory_task_ids"]]
    if task_id not in task_ids:
        raise ValueError("remote baseline task is not confirmatory")
    deployment_path = _deployment_path(suite, task_id)
    deployment = _load(deployment_path)
    if (
        deployment.get("status") != "ok"
        or deployment.get("task_id") != task_id
        or deployment.get("remote_experiment_root") != REMOTE_EXPERIMENT_ROOT
        or deployment.get("owner_read_only") is not True
    ):
        raise ValueError("confirmatory remote deployment is not frozen")
    build = _load(suite / task_id / "build_manifest.json")
    report = run_remote_round(
        RemoteRoundPlan(
            experiment_root=REMOTE_EXPERIMENT_ROOT,
            task_id=task_id,
            job_id=f"dream4-v14-preflight-{task_id}",
            phase=EXECUTION_PHASE,
            round_index=1,
            local_workspace=suite / task_id / "agent_seed",
            local_results=artifacts,
            allowed_edit_surface=("method.py",),
        ),
        timeout=300,
        reuse_workspace=False,
    )
    metrics = report.get("metrics")
    if report.get("status") != "ok" or not isinstance(metrics, dict):
        raise RuntimeError("remote baseline preflight failed")
    if metrics.get("split") != "public":
        raise ValueError("remote baseline preflight used a non-public split")
    if metrics.get("evaluator_sha256") != build["evaluator_sha256"]:
        raise ValueError("remote baseline evaluator hash mismatch")
    uploads = report.get("uploads")
    if not isinstance(uploads, list) or uploads != [
        {
            "path": "method.py",
            "bytes": (suite / task_id / "agent_seed" / "method.py").stat().st_size,
            "sha256": build["agent_seed_sha256"]["method.py"],
        }
    ]:
        raise ValueError("remote baseline did not use the frozen starter method")
    remote_auprc = float(metrics["auprc"])
    if not math.isfinite(remote_auprc):
        raise ValueError("remote baseline AUPRC is not finite")
    result = {
        "contract_version": "egab.dream4_predictive_v14_remote_baseline.v1",
        "status": "verified_before_confirmatory_treatment",
        "task_id": task_id,
        "split": "public",
        "metric_key": "auprc",
        "remote_public_auprc": remote_auprc,
        "manifest_public_auprc": float(build["baseline_metric"]["public"]),
        "remote_minus_manifest_auprc": (
            remote_auprc - float(build["baseline_metric"]["public"])
        ),
        "evaluator_sha256": metrics["evaluator_sha256"],
        "starter_method_sha256": build["agent_seed_sha256"]["method.py"],
        "source_deployment_sha256": _sha256(deployment_path),
        "remote_round_report_sha256": _sha256(artifacts / "remote_round_report.json"),
        "treatment_outcomes_seen": False,
        "hidden_metrics_used": False,
    }
    atomic_write_json(destination, result)
    return result


def prepare(
    *,
    suite_root: Path,
    arm_root: Path,
    excluded_pilot_analysis: Path,
    output_root: Path,
) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    pilot_path = excluded_pilot_analysis.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)

    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    crn_path = suite / "PUBLIC_V14_CRN_PROTOCOL.json"
    arm_build_path = arms / "ARM_BUILD_MANIFEST.json"
    suite_manifest = _load(suite_manifest_path)
    crn = _load(crn_path)
    arm_build = _load(arm_build_path)
    pilot = _load(pilot_path)
    if suite_manifest.get("status") != "ready_for_crn_freeze":
        raise ValueError("DREAM4 suite is not frozen")
    if suite_manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("DREAM4 suite saw treatment outcomes before freeze")
    if crn.get("status") != "frozen_before_treatment":
        raise ValueError("DREAM4 CRN protocol is not frozen")
    if crn.get("treatment_outcomes_seen") is not False:
        raise ValueError("DREAM4 CRNs were not frozen before treatment")
    if arm_build.get("status") != "ready_for_discordant_pilot":
        raise ValueError("DREAM4 arms are not frozen")
    if pilot.get("status") != "mechanism_gate_passed":
        raise ValueError("excluded DREAM4 development pilot did not pass")
    if pilot.get("mechanism_gate_passed") is not True:
        raise ValueError("excluded DREAM4 pilot gate is inconsistent")
    if pilot.get("task_id") != suite_manifest.get("development_task_id"):
        raise ValueError("excluded DREAM4 pilot used the wrong task")
    if pilot.get("hidden_metrics_used") is not False:
        raise ValueError("excluded DREAM4 pilot must be public-only")

    task_ids = [str(value) for value in suite_manifest["confirmatory_task_ids"]]
    if task_ids != [str(value) for value in crn["confirmatory_task_ids"]]:
        raise ValueError("suite and CRN confirmatory task identities disagree")
    if task_ids != [str(value) for value in arm_build["confirmatory_task_ids"]]:
        raise ValueError("suite and arm confirmatory task identities disagree")
    if len(task_ids) != 2 or suite_manifest["development_task_id"] in task_ids:
        raise ValueError("confirmatory block requires two non-development tasks")
    crn_rows = [
        row
        for row in crn.get("rows", [])
        if isinstance(row, dict) and str(row.get("task_id")) in task_ids
    ]
    if len(crn_rows) != 12:
        raise ValueError("confirmatory block requires twelve frozen CRN pairs")
    literature_probability = float(crn["literature_probability_true"])
    probabilities = stratum_probabilities(literature_probability)
    quotas = {
        str(key): int(value)
        for key, value in crn["stratum_quotas_per_task"].items()
    }
    if set(quotas) != set(STRATA) or any(quotas[name] < 1 for name in STRATA):
        raise ValueError("each causal stratum requires a positive frozen quota")

    build_manifests: dict[str, dict[str, Any]] = {}
    remote_baselines: dict[str, dict[str, Any]] = {}
    deployment_hashes: dict[str, str] = {}
    for task_id in task_ids:
        build = _load(suite / task_id / "build_manifest.json")
        if build.get("selection_status") != "frozen_before_v14_treatment":
            raise ValueError(f"task was not frozen before treatment: {task_id}")
        if build.get("treatment_outcomes_seen") is not False:
            raise ValueError(f"task treatment outcome leakage: {task_id}")
        deployment_path = _deployment_path(suite, task_id)
        deployment = _load(deployment_path)
        if (
            deployment.get("status") != "ok"
            or deployment.get("task_id") != task_id
            or deployment.get("remote_experiment_root") != REMOTE_EXPERIMENT_ROOT
            or deployment.get("owner_read_only") is not True
        ):
            raise ValueError(f"invalid remote deployment: {task_id}")
        baseline_path = _remote_baseline_path(suite, task_id)
        baseline = _load(baseline_path)
        if (
            baseline.get("status")
            != "verified_before_confirmatory_treatment"
            or baseline.get("task_id") != task_id
            or baseline.get("split") != "public"
            or baseline.get("treatment_outcomes_seen") is not False
            or baseline.get("hidden_metrics_used") is not False
            or baseline.get("evaluator_sha256") != build["evaluator_sha256"]
            or baseline.get("starter_method_sha256")
            != build["agent_seed_sha256"]["method.py"]
            or baseline.get("source_deployment_sha256") != _sha256(deployment_path)
        ):
            raise ValueError(f"invalid remote baseline preflight: {task_id}")
        remote_value = float(baseline["remote_public_auprc"])
        if not math.isfinite(remote_value):
            raise ValueError(f"non-finite remote baseline: {task_id}")
        build_manifests[task_id] = build
        remote_baselines[task_id] = baseline
        deployment_hashes[task_id] = _sha256(deployment_path)

        source_seed = suite / task_id / "agent_seed"
        target_seed = output / "tasks" / task_id / "workspace_seed"
        shutil.copytree(source_seed, target_seed)
        task_contract_path = target_seed / "task_contract.json"
        task_contract = _load(task_contract_path)
        task_contract["round_budget"] = 1
        atomic_write_json(task_contract_path, task_contract)
        for arm in ARMS:
            shutil.copytree(arms / task_id / arm, output / "arms" / task_id / arm)

    rows: list[dict[str, object]] = []
    order = 0
    pair_index = 0
    for replicate_rank in range(6):
        for task_id in task_ids:
            task_rows = sorted(
                (row for row in crn_rows if str(row["task_id"]) == task_id),
                key=lambda row: int(row["replicate_id"]),
            )
            frozen = task_rows[replicate_rank]
            replicate_id = int(frozen["replicate_id"])
            startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
            if startup_seed != int(frozen["startup_seed"]):
                raise ValueError("frozen DREAM4 startup seed mismatch")
            stratum = str(frozen["stratum"])
            expected_states: dict[str, str] = {}
            for arm in ARMS:
                prior = _load(output / "arms" / task_id / arm / "task_start_prior.json")
                card, _ = sample_predictive_state(
                    task_id=task_id, seed=startup_seed, predictive_prior=prior
                )
                expected_states[arm] = str(card["factors"][0]["sampled_state"])
            expected_by_stratum = {
                "shared_true": {
                    "UNIFORM_PRIOR": "true",
                    "LITERATURE_PRIOR": "true",
                },
                "literature_only_true": {
                    "UNIFORM_PRIOR": "false",
                    "LITERATURE_PRIOR": "true",
                },
                "shared_false": {
                    "UNIFORM_PRIOR": "false",
                    "LITERATURE_PRIOR": "false",
                },
            }
            if expected_states != expected_by_stratum[stratum]:
                raise ValueError("sampled states do not match the frozen DREAM4 stratum")

            pair_index += 1
            arm_order = ARMS if pair_index % 2 else tuple(reversed(ARMS))
            pair_id = f"{task_id}|replicate_id={replicate_id}"
            pair_weight = probabilities[stratum] / quotas[stratum] / len(task_ids)
            for arm in arm_order:
                order += 1
                rows.append(
                    {
                        "order": order,
                        "pair_id": pair_id,
                        "task_id": task_id,
                        "framework": FRAMEWORK,
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "startup_seed": startup_seed,
                        "common_random_number": frozen["common_random_number"],
                        "draw_sha256": frozen["draw_sha256"],
                        "stratum": stratum,
                        "stratum_rank": frozen["stratum_rank"],
                        "natural_stratum_probability": probabilities[stratum],
                        "pair_estimator_weight": pair_weight,
                        "expected_sampled_state": expected_states[arm],
                        "rounds": 1,
                        "counted": True,
                        "attempt": 1,
                    }
                )

    if len(rows) != 24:
        raise ValueError("DREAM4 confirmatory block must contain exactly 24 cells")
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    analyzer = Path(__file__).with_name(
        "analyze_dream4_predictive_v14_confirmatory.py"
    )
    contract: dict[str, object] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": "dream4-predictive-v14-public-confirmatory-v1-20260724",
        "status": "frozen_before_confirmatory_execution",
        "tier": "main_independent_scientific_domain_confirmatory_replication",
        "execution_phase": EXECUTION_PHASE,
        "remote_evaluator_phase": "smoke",
        "execution_phase_rationale": (
            "The shared controller maps development to the public split; runtime "
            "confirmatory is forbidden because it maps to hidden evaluation."
        ),
        "research_question": (
            "Does a source-conditioned task-start prior improve the first open "
            "directed-network hypothesis under the natural prior-predictive distribution?"
        ),
        "null_hypothesis": (
            "The stratified marginal paired candidate AUPRC effect is non-positive."
        ),
        "alternative_hypothesis": (
            "The stratified marginal paired candidate AUPRC effect is positive."
        ),
        "task_ids": task_ids,
        "excluded_development_task_id": suite_manifest["development_task_id"],
        "reserved_source_networks": suite_manifest["reserved_source_networks"],
        "task_independence_limit": (
            "The two tasks are distinct DREAM4 networks from one benchmark domain; "
            "they establish domain replication, not two independent scientific domains."
        ),
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "replicates_per_task": 6,
        "paired_block_count": 12,
        "cell_count": 24,
        "rounds": 1,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "codex_binary_sha256": _sha256(Path(codex)),
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer),
        "primary_endpoint": "stratified_marginal_paired_candidate_public_auprc_delta",
        "secondary_endpoints": [
            "stratified_marginal_paired_final_public_auprc_delta",
            "discordant_stratum_candidate_public_auprc_delta",
            "nonlinear_hypothesis_rate_by_state_and_arm",
            "candidate_invalid_rate_by_arm",
        ],
        "estimator": {
            "task_level": "sum_h p(h) * mean_pair_delta(task, h)",
            "overall": "mean of the two task-level estimates",
            "pair_delta": "LITERATURE_PRIOR minus UNIFORM_PRIOR",
            "invalid_candidate_value": (
                "restored incumbent public AUPRC, consistent with zero public utility"
            ),
            "stratum_probabilities": probabilities,
            "stratum_quotas_per_task": quotas,
            "formal_significance_claim_allowed": False,
        },
        "confirmatory_go_gate": {
            "primary_weighted_candidate_delta_strictly_positive": True,
            "discordant_stratum_candidate_delta_strictly_positive": True,
            "literature_invalid_count_not_higher_than_uniform": True,
            "all_state_and_crn_integrity_checks_pass": True,
            "all_cells_use_open_proposal_and_public_only_evaluation": True,
        },
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "baseline_remote_public_auprc": {
            task_id: remote_baselines[task_id]["remote_public_auprc"]
            for task_id in task_ids
        },
        "baseline_manifest_public_auprc": {
            task_id: build_manifests[task_id]["baseline_metric"]["public"]
            for task_id in task_ids
        },
        "baseline_platform_note": (
            "Remote preflight values are the runtime baseline. Manifest values are "
            "retained only to audit cross-platform floating-point tie differences."
        ),
        "evaluator_sha256": {
            task_id: build_manifests[task_id]["evaluator_sha256"]
            for task_id in task_ids
        },
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_crn_protocol_sha256": _sha256(crn_path),
        "source_arm_build_sha256": _sha256(arm_build_path),
        "source_deployment_sha256": deployment_hashes,
        "source_remote_baseline_sha256": {
            task_id: _sha256(_remote_baseline_path(suite, task_id))
            for task_id in task_ids
        },
        "excluded_development_pilot_analysis_sha256": _sha256(pilot_path),
        "development_pilot_outcomes_seen": True,
        "development_pilot_reused_as_confirmatory": False,
        "confirmatory_outcomes_seen": False,
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "rows": rows,
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("status") != "frozen_before_confirmatory_execution":
        raise ValueError("DREAM4 confirmatory contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DREAM4 confirmatory block must remain public-only")
    if contract.get("execution_phase") != EXECUTION_PHASE:
        raise ValueError("DREAM4 confirmatory block does not use the public route")
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("DREAM4 confirmatory runner changed after protocol freeze")
    analyzer = Path(__file__).with_name(
        "analyze_dream4_predictive_v14_confirmatory.py"
    )
    if _sha256(analyzer) != contract["analyzer_script_sha256"]:
        raise ValueError("DREAM4 confirmatory analyzer changed after protocol freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("DREAM4 confirmatory rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown DREAM4 confirmatory order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        previous = _cell(row, contract)
        status_path = _cell_root(root, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(
                f"prior DREAM4 confirmatory cell is incomplete: order {row['order']}"
            )

    cell = _cell(selected, contract)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    if _sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after protocol freeze")
    if _stable_codex_config_sha256(EXECUTION_CODEX_HOME) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("stable Codex runtime config changed after protocol freeze")
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "confirmatory",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_dream4_v14_confirmatory"),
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
    report["confirmatory_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    baseline_parser = commands.add_parser("verify-baseline")
    baseline_parser.add_argument("--suite-root", type=Path, required=True)
    baseline_parser.add_argument("--task-id", required=True)
    baseline_parser.add_argument("--output", type=Path, required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--suite-root", type=Path, required=True)
    prepare_parser.add_argument("--arm-root", type=Path, required=True)
    prepare_parser.add_argument("--excluded-pilot-analysis", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "verify-baseline":
        report = verify_remote_baseline(
            suite_root=args.suite_root, task_id=args.task_id, output=args.output
        )
    elif args.command == "prepare":
        report = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            excluded_pilot_analysis=args.excluded_pilot_analysis,
            output_root=args.output_root,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command != "run" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
