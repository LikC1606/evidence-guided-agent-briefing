#!/usr/bin/env python3
"""Freeze and run the skill-isolated V3 DeepScientist DREAM4 V14 block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_dream4_predictive_v14_confirmatory import (
    ARMS,
    DS_ROOT,
    EXECUTION_CODEX_HOME,
    EXECUTION_PHASE,
    MODEL,
    REASONING_EFFORT,
    REMOTE_EXPERIMENT_ROOT,
    STRATA,
    _deployment_path,
    _remote_baseline_path,
    _stable_codex_config_sha256,
    stratum_probabilities,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.run_fixed_prior_agent_round import (
    FROZEN_IMPLEMENTATION_SKILL_SHA256,
)
from scripts.startup_belief import _predictive_draw, sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


FRAMEWORK = "deepscientist"
CONTRACT_NAME = "DEEPSCIENTIST_CONFIRMATORY_V3_CONTRACT.json"
CONTRACT_VERSION = "egab.dream4_predictive_v14_deepscientist_confirmatory.v3"
FACTOR_ID = "P001"
UNIFORM_PROBABILITY = 0.5
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}
MAXIMUM_REPLICATE_ID = 100_000
AUDITOR_PATH = Path(__file__).with_name("run_fixed_prior_agent_round.py")
ROUTE_AUDITOR_PATH = Path(__file__).with_name(
    "analyze_dream4_predictive_v14_deepscientist_supplementary.py"
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
        phase=EXECUTION_PHASE,
        allowed_edit_surface=("method.py",),
        metric_key="auprc",
        baseline_metric=float(contract["baseline_remote_public_auprc"][task_id]),
        evaluator_sha256=str(contract["evaluator_sha256"][task_id]),
        counted=True,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _stratum(draw: float, literature_probability: float) -> str:
    if draw < UNIFORM_PROBABILITY:
        return "shared_true"
    if draw < literature_probability:
        return "literature_only_true"
    return "shared_false"


def select_crn_replicates(
    *, task_id: str, literature_probability: float
) -> list[dict[str, object]]:
    if not UNIFORM_PROBABILITY < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    selected: list[dict[str, object]] = []
    counts = {name: 0 for name in STRATUM_QUOTAS}
    for replicate_id in range(1, MAXIMUM_REPLICATE_ID + 1):
        startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = _stratum(draw, literature_probability)
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        selected.append(
            {
                "task_id": task_id,
                "framework": FRAMEWORK,
                "replicate_id": replicate_id,
                "startup_seed": startup_seed,
                "factor_id": FACTOR_ID,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "stratum": stratum,
                "stratum_rank": counts[stratum],
            }
        )
        if counts == STRATUM_QUOTAS:
            return sorted(selected, key=lambda row: int(row["replicate_id"]))
    raise ValueError("unable to fill all DeepScientist CRN strata")


def _validate_source_artifacts(
    suite: Path, arms: Path, parent_analysis_path: Path, parent_audit_path: Path
) -> tuple[list[str], dict[str, Any], dict[str, Any]]:
    suite_manifest = _load(suite / "SUITE_MANIFEST.json")
    arm_build = _load(arms / "ARM_BUILD_MANIFEST.json")
    parent_analysis = _load(parent_analysis_path)
    parent_audit = _load(parent_audit_path)
    if suite_manifest.get("status") != "ready_for_crn_freeze":
        raise ValueError("DREAM4 replication suite is not frozen")
    if arm_build.get("status") != "ready_for_discordant_pilot":
        raise ValueError("DREAM4 replication arms are not frozen")
    if parent_analysis.get("status") != "confirmatory_gate_passed":
        raise ValueError("parent AutoResearch analysis did not pass")
    if parent_audit.get("status") != "passed":
        raise ValueError("parent supplementary audit did not pass")
    task_ids = [str(value) for value in suite_manifest["confirmatory_task_ids"]]
    if task_ids != [str(value) for value in arm_build["confirmatory_task_ids"]]:
        raise ValueError("suite and arm task identities disagree")
    parent_task_ids = [
        str(row["task_id"])
        for row in parent_analysis["task_weighted_candidate_effects"]
    ]
    if task_ids != parent_task_ids:
        raise ValueError("parent analysis task identities disagree")
    if len(task_ids) != 2:
        raise ValueError("DeepScientist replication requires two tasks")
    return task_ids, suite_manifest, arm_build


def prepare(
    *,
    suite_root: Path,
    arm_root: Path,
    parent_autoresearch_analysis: Path,
    parent_supplementary_audit: Path,
    output_root: Path,
) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    parent_analysis_path = parent_autoresearch_analysis.expanduser().resolve()
    parent_audit_path = parent_supplementary_audit.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    task_ids, suite_manifest, arm_build = _validate_source_artifacts(
        suite, arms, parent_analysis_path, parent_audit_path
    )

    literature_probability = float(suite_manifest["literature_probability_true"])
    probabilities = stratum_probabilities(literature_probability)
    crn_rows: list[dict[str, object]] = []
    for task_id in task_ids:
        crn_rows.extend(
            select_crn_replicates(
                task_id=task_id, literature_probability=literature_probability
            )
        )
    for task_id in task_ids:
        counts = Counter(
            str(row["stratum"]) for row in crn_rows if row["task_id"] == task_id
        )
        if counts != Counter(STRATUM_QUOTAS):
            raise ValueError(f"DeepScientist CRN quota mismatch: {task_id}")

    build_manifests: dict[str, dict[str, Any]] = {}
    remote_baselines: dict[str, dict[str, Any]] = {}
    deployment_hashes: dict[str, str] = {}
    for task_id in task_ids:
        build = _load(suite / task_id / "build_manifest.json")
        deployment_path = _deployment_path(suite, task_id)
        deployment = _load(deployment_path)
        baseline_path = _remote_baseline_path(suite, task_id)
        baseline = _load(baseline_path)
        if (
            build.get("selection_status") != "frozen_before_v14_treatment"
            or build.get("treatment_outcomes_seen") is not False
            or deployment.get("status") != "ok"
            or deployment.get("task_id") != task_id
            or deployment.get("remote_experiment_root") != REMOTE_EXPERIMENT_ROOT
            or deployment.get("owner_read_only") is not True
            or baseline.get("status") != "verified_before_confirmatory_treatment"
            or baseline.get("task_id") != task_id
            or baseline.get("split") != "public"
            or baseline.get("hidden_metrics_used") is not False
            or baseline.get("evaluator_sha256") != build["evaluator_sha256"]
            or baseline.get("starter_method_sha256")
            != build["agent_seed_sha256"]["method.py"]
            or baseline.get("source_deployment_sha256") != _sha256(deployment_path)
        ):
            raise ValueError(f"invalid frozen DREAM4 source artifact: {task_id}")
        remote_value = float(baseline["remote_public_auprc"])
        if not math.isfinite(remote_value):
            raise ValueError(f"non-finite remote baseline: {task_id}")
        build_manifests[task_id] = build
        remote_baselines[task_id] = baseline
        deployment_hashes[task_id] = _sha256(deployment_path)

        target_seed = output / "tasks" / task_id / "workspace_seed"
        shutil.copytree(suite / task_id / "agent_seed", target_seed)
        task_contract_path = target_seed / "task_contract.json"
        task_contract = _load(task_contract_path)
        task_contract["round_budget"] = 1
        atomic_write_json(task_contract_path, task_contract)
        for arm in ARMS:
            shutil.copytree(arms / task_id / arm, output / "arms" / task_id / arm)

    expected_by_stratum = {
        "shared_true": {"UNIFORM_PRIOR": "true", "LITERATURE_PRIOR": "true"},
        "literature_only_true": {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "true",
        },
        "shared_false": {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "false",
        },
    }
    rows: list[dict[str, object]] = []
    order = 0
    pair_index = 0
    for replicate_rank in range(sum(STRATUM_QUOTAS.values())):
        for task_id in task_ids:
            task_rows = sorted(
                (row for row in crn_rows if row["task_id"] == task_id),
                key=lambda row: int(row["replicate_id"]),
            )
            frozen = task_rows[replicate_rank]
            replicate_id = int(frozen["replicate_id"])
            startup_seed = int(frozen["startup_seed"])
            stratum = str(frozen["stratum"])
            expected_states: dict[str, str] = {}
            for arm in ARMS:
                prior = _load(output / "arms" / task_id / arm / "task_start_prior.json")
                card, _ = sample_predictive_state(
                    task_id=task_id, seed=startup_seed, predictive_prior=prior
                )
                expected_states[arm] = str(card["factors"][0]["sampled_state"])
            if expected_states != expected_by_stratum[stratum]:
                raise ValueError("sampled states do not match frozen DeepScientist stratum")
            pair_index += 1
            arm_order = ARMS if pair_index % 2 else tuple(reversed(ARMS))
            pair_id = f"{task_id}|replicate_id={replicate_id}"
            pair_weight = (
                probabilities[stratum] / STRATUM_QUOTAS[stratum] / len(task_ids)
            )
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
                        "fresh_execution_required": True,
                    }
                )
    if len(rows) != 24:
        raise ValueError("DeepScientist DREAM4 block requires 24 cells")

    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    analyzer = Path(__file__).with_name(
        "analyze_dream4_predictive_v14_deepscientist_confirmatory_v3.py"
    )
    contract: dict[str, object] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": "dream4-predictive-v14-deepscientist-confirmatory-v3-20260725",
        "status": "frozen_before_deepscientist_execution",
        "tier": "main_cross_framework_independent_domain_replication",
        "research_question": (
            "Does the source-conditioned task-start prior improve DeepScientist's "
            "first open directed-network hypothesis under the natural prior-predictive distribution?"
        ),
        "null_hypothesis": "The stratified marginal paired candidate AUPRC effect is non-positive.",
        "alternative_hypothesis": "The stratified marginal paired candidate AUPRC effect is positive.",
        "framework": FRAMEWORK,
        "deepscientist_profile": "egab-startup-prior-research",
        "deepscientist_workspace_mode": "copilot",
        "task_ids": task_ids,
        "arms": list(ARMS),
        "replicates_per_task": sum(STRATUM_QUOTAS.values()),
        "paired_block_count": 12,
        "cell_count": 24,
        "rounds": 1,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "execution_phase": EXECUTION_PHASE,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "primary_endpoint": "stratified_marginal_paired_candidate_public_auprc_delta",
        "secondary_endpoints": [
            "stratified_marginal_paired_final_public_auprc_delta",
            "discordant_stratum_candidate_public_auprc_delta",
            "semantic_route_adherence_by_state_and_arm",
            "candidate_invalid_rate_by_arm",
        ],
        "estimator": {
            "task_level": "sum_h p(h) * mean_pair_delta(task, h)",
            "overall": "mean of the two task-level estimates",
            "pair_delta": "LITERATURE_PRIOR minus UNIFORM_PRIOR",
            "invalid_candidate_value": "restored incumbent public AUPRC",
            "stratum_probabilities": probabilities,
            "stratum_quotas_per_task": STRATUM_QUOTAS,
            "formal_significance_claim_allowed": False,
        },
        "confirmatory_go_gate": {
            "primary_weighted_candidate_delta_strictly_positive": True,
            "discordant_stratum_candidate_delta_strictly_positive": True,
            "literature_invalid_count_not_higher_than_uniform": True,
            "all_deepscientist_packet_state_route_and_environment_checks_pass": True,
            "all_cells_use_open_proposal_and_public_only_evaluation": True,
        },
        "crn_contract": {
            "status": "frozen_before_deepscientist_outcomes",
            "selection_rule": "earliest replicate IDs filling predeclared strata",
            "framework": FRAMEWORK,
            "factor_id": FACTOR_ID,
            "literature_probability_true": literature_probability,
            "stratum_quotas_per_task": STRATUM_QUOTAS,
            "depends_on_parent_outcomes": False,
            "rows": crn_rows,
        },
        "autoresearch_outcomes_seen_before_freeze": True,
        "crn_selection_depends_on_autoresearch_outcomes": False,
        "confirmatory_outcomes_seen": False,
        "baseline_remote_public_auprc": {
            task_id: remote_baselines[task_id]["remote_public_auprc"]
            for task_id in task_ids
        },
        "baseline_manifest_public_auprc": {
            task_id: build_manifests[task_id]["baseline_metric"]["public"]
            for task_id in task_ids
        },
        "evaluator_sha256": {
            task_id: build_manifests[task_id]["evaluator_sha256"]
            for task_id in task_ids
        },
        "source_suite_manifest_sha256": _sha256(suite / "SUITE_MANIFEST.json"),
        "source_arm_build_sha256": _sha256(arms / "ARM_BUILD_MANIFEST.json"),
        "source_deployment_sha256": deployment_hashes,
        "source_remote_baseline_sha256": {
            task_id: _sha256(_remote_baseline_path(suite, task_id))
            for task_id in task_ids
        },
        "parent_autoresearch_analysis_sha256": _sha256(parent_analysis_path),
        "parent_supplementary_audit_sha256": _sha256(parent_audit_path),
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "codex_binary_sha256": _sha256(Path(codex)),
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer),
        "fixed_prior_agent_round_sha256": _sha256(AUDITOR_PATH),
        "frozen_implementation_skill_sha256": (
            FROZEN_IMPLEMENTATION_SKILL_SHA256
        ),
        "route_auditor_script_sha256": _sha256(ROUTE_AUDITOR_PATH),
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "rows": rows,
        "claim_boundary": (
            "This is a fresh skill-isolation repair replication frozen after V2 "
            "stopped at cell 21. The custom implementation skill and estimator-family "
            "auditor are bound before V3 outcomes, but all earlier outcomes are known."
        ),
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("status") != "frozen_before_deepscientist_execution":
        raise ValueError("DeepScientist DREAM4 contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist DREAM4 block must remain public-only")
    if contract.get("execution_phase") != EXECUTION_PHASE:
        raise ValueError("DeepScientist DREAM4 block is not on the public route")
    analyzer = Path(__file__).with_name(
        "analyze_dream4_predictive_v14_deepscientist_confirmatory_v3.py"
    )
    frozen_files = {
        Path(__file__): contract["runner_script_sha256"],
        analyzer: contract["analyzer_script_sha256"],
        AUDITOR_PATH: contract["fixed_prior_agent_round_sha256"],
        ROUTE_AUDITOR_PATH: contract["route_auditor_script_sha256"],
    }
    for path, expected in frozen_files.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen execution file changed: {path.name}")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("DeepScientist DREAM4 rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown DeepScientist DREAM4 order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        status_path = _cell_root(root, _cell(row, contract)) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior cell is incomplete: {row['order']}")

    cell = _cell(selected, contract)
    codex = shutil.which("codex")
    if codex is None or _sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    if _stable_codex_config_sha256(EXECUTION_CODEX_HOME) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("stable Codex config changed after freeze")
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "confirmatory",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\.egabds\dream4-v14-ds-replication-v3"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=root.name,
        agent_timeout_seconds=1200,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["deepscientist_confirmatory_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--suite-root", type=Path, required=True)
    prepare_parser.add_argument("--arm-root", type=Path, required=True)
    prepare_parser.add_argument("--parent-autoresearch-analysis", type=Path, required=True)
    prepare_parser.add_argument("--parent-supplementary-audit", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            parent_autoresearch_analysis=args.parent_autoresearch_analysis,
            parent_supplementary_audit=args.parent_supplementary_audit,
            output_root=args.output_root,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
