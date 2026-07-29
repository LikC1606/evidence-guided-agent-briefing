#!/usr/bin/env python3
"""Freeze and run the fresh-GNW sampled-state DeepScientist development block."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_gnw_fresh_prior import FACTOR_ID, TASK_ID
from scripts.build_gnw_fresh_state_prior import CONTRACT_VERSION as PRIOR_CONTRACT
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    _execution_codex_config_sha256,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.startup_belief import _predictive_draw, sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_NAME = "DEEPSCIENTIST_STATE_V2_CONTRACT.json"
CONTRACT_VERSION = "egab.gnw_fresh_state_deepscientist.v2"
PROTOCOL_ID = "egab-gnw-fresh-state-prior-v2"
FRAMEWORK = "deepscientist"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
STRATA = ("shared_true", "literature_only_true", "shared_false")
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}
MAXIMUM_REPLICATE_ID = 100_000
RUNNER_PATH = Path(__file__)
ANALYZER_PATH = Path(__file__).with_name("analyze_gnw_fresh_state_deepscientist.py")
FIXED_RUNNER_PATH = Path(__file__).with_name("run_fixed_prior_agent_round.py")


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


def stratum_probabilities(literature_probability: float) -> dict[str, float]:
    if not 0.5 < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    return {
        "shared_true": 0.5,
        "literature_only_true": literature_probability - 0.5,
        "shared_false": 1.0 - literature_probability,
    }


def _stratum(draw: float, literature_probability: float) -> str:
    if draw < 0.5:
        return "shared_true"
    if draw < literature_probability:
        return "literature_only_true"
    return "shared_false"


def select_crn_replicates(
    *, task_id: str, literature_probability: float
) -> tuple[list[dict[str, object]], int]:
    counts = {name: 0 for name in STRATUM_QUOTAS}
    selected: list[dict[str, object]] = []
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
            selected.sort(key=lambda row: int(row["replicate_id"]))
            return selected, replicate_id
    raise ValueError("unable to fill fresh-GNW CRN strata")


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    replicate_id = int(row["replicate_id"])
    arm = str(row["arm"])
    return FixedPriorCell(
        cell_id=(
            f"{PROTOCOL_ID}|development|counted=true|{TASK_ID}|{FRAMEWORK}|"
            f"{arm}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=TASK_ID,
        framework=FRAMEWORK,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="auprc",
        baseline_metric=float(contract["baseline_public_auprc"]),
        evaluator_sha256=str(contract["evaluator_sha256"]),
        counted=True,
        model=str(contract["model"]),
        reasoning_effort=str(contract["reasoning_effort"]),
    )


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def prepare(
    *,
    benchmark: Path,
    state_prior: Path,
    execution_template: Path,
    output: Path,
    remote_root: str,
) -> dict[str, Any]:
    benchmark_root = benchmark.expanduser().resolve()
    prior_root = state_prior.expanduser().resolve()
    execution_path = execution_template.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not remote_root.startswith("/") or ".." in remote_root.split("/"):
        raise ValueError("remote root must be an absolute safe path")
    benchmark_manifest = _load(benchmark_root / "build_manifest.json")
    prior_manifest = _load(prior_root / "build_manifest.json")
    execution = _load(execution_path)
    if (
        benchmark_manifest.get("status") != "ready_for_prior_package"
        or benchmark_manifest.get("task_id") != TASK_ID
        or benchmark_manifest.get("hidden_cases_generated") is not False
    ):
        raise ValueError("fresh-GNW benchmark is not reusable")
    if (
        prior_manifest.get("contract_version") != PRIOR_CONTRACT
        or prior_manifest.get("status") != "ready_for_public_development_repair"
        or prior_manifest.get("hidden_outcomes_seen") is not False
    ):
        raise ValueError("fresh-GNW state prior is not ready")
    if (
        execution.get("execution_model") != "gpt-5.6-terra"
        or execution.get("execution_reasoning_effort") != "medium"
    ):
        raise ValueError("unexpected frozen DeepScientist model template")
    if not ANALYZER_PATH.is_file():
        raise FileNotFoundError(ANALYZER_PATH)

    workspace = destination / "tasks" / TASK_ID / "workspace_seed"
    shutil.copytree(benchmark_root / "agent_seed", workspace)
    task_contract_path = workspace / "task_contract.json"
    task_contract = _load(task_contract_path)
    task_contract["round_budget"] = 1
    task_contract["budget"] = (
        "One public development round; one controller evaluation; "
        "60 CPU seconds per candidate."
    )
    atomic_write_json(task_contract_path, task_contract)
    for arm in ARMS:
        shutil.copytree(
            prior_root / "arms" / arm,
            destination / "arms" / TASK_ID / arm,
        )

    literature_probability = float(prior_manifest["literature_probability_true"])
    probabilities = stratum_probabilities(literature_probability)
    selected, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID, literature_probability=literature_probability
    )
    expected_by_stratum = {
        "shared_true": {"UNIFORM_PRIOR": "true", "LITERATURE_PRIOR": "true"},
        "literature_only_true": {
            "UNIFORM_PRIOR": "false",
            "LITERATURE_PRIOR": "true",
        },
        "shared_false": {"UNIFORM_PRIOR": "false", "LITERATURE_PRIOR": "false"},
    }
    rows: list[dict[str, Any]] = []
    order = 0
    for pair_index, frozen in enumerate(selected, 1):
        replicate_id = int(frozen["replicate_id"])
        startup_seed = int(frozen["startup_seed"])
        stratum = str(frozen["stratum"])
        arm_order = ARMS if pair_index % 2 else tuple(reversed(ARMS))
        for arm in arm_order:
            prior = _load(
                destination / "arms" / TASK_ID / arm / "task_start_prior.json"
            )
            state_card, _ = sample_predictive_state(
                task_id=TASK_ID, seed=startup_seed, predictive_prior=prior
            )
            sampled_state = str(state_card["factors"][0]["sampled_state"])
            if sampled_state != expected_by_stratum[stratum][arm]:
                raise ValueError("sampled state does not match the frozen CRN stratum")
            order += 1
            rows.append(
                {
                    "order": order,
                    "pair_id": f"{TASK_ID}|replicate_id={replicate_id}",
                    "task_id": TASK_ID,
                    "framework": FRAMEWORK,
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "startup_seed": startup_seed,
                    "common_random_number": frozen["common_random_number"],
                    "draw_sha256": frozen["draw_sha256"],
                    "stratum": stratum,
                    "stratum_rank": frozen["stratum_rank"],
                    "natural_stratum_probability": probabilities[stratum],
                    "pair_estimator_weight": probabilities[stratum]
                    / STRATUM_QUOTAS[stratum],
                    "expected_sampled_state": sampled_state,
                    "rounds": 1,
                    "counted": True,
                    "attempt": 1,
                }
            )
    codex_path = Path(str(execution["codex_binary"])).expanduser().resolve()
    config_path = (
        Path(str(execution["execution_codex_home"])).expanduser().resolve()
        / "config.toml"
    )
    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_v2_agent_execution",
        "tier": "public_development_delivery_mechanism_repair",
        "research_question": (
            "Does a source-conditioned prior-predictive task-start state improve "
            "DeepScientist's first open hypothesis on the unchanged fresh-GNW task?"
        ),
        "null_hypothesis": "The natural-stratum weighted paired utility effect is non-positive.",
        "alternative_hypothesis": "The natural-stratum weighted paired utility effect is positive.",
        "task_id": TASK_ID,
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "rounds": 1,
        "pair_count": len(selected),
        "cell_count": len(rows),
        "model": execution["execution_model"],
        "reasoning_effort": execution["execution_reasoning_effort"],
        "proposal_space": "open",
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "source_public_outcomes_seen": True,
        "development_result_not_confirmatory": True,
        "primary_endpoint": "natural_stratum_weighted_paired_round_1_system_utility_auprc_delta",
        "system_utility_definition": (
            "selected final public AUPRC; a rejected or invalid candidate retains the "
            "verified incumbent, and a proposal-stage terminal failure retains the "
            "controller-verified starter"
        ),
        "secondary_endpoints": [
            "discordant_stratum_system_utility_auprc_delta",
            "valid_candidate_auprc_delta",
            "invalid_or_failed_rate_by_arm",
            "sampled_state_factor_use_by_arm",
        ],
        "estimator": {
            "formula": "sum_h p(h) * mean_pair_delta(h)",
            "pair_delta": "LITERATURE_PRIOR minus UNIFORM_PRIOR",
            "stratum_probabilities": probabilities,
            "stratum_quotas": dict(STRATUM_QUOTAS),
            "formal_significance_claim_allowed": False,
        },
        "public_gate": {
            "weighted_utility_delta_strictly_positive": True,
            "discordant_utility_delta_strictly_positive": True,
            "literature_invalid_or_failed_count_not_higher_than_uniform": True,
            "all_startup_state_and_public_execution_audits_pass": True,
        },
        "crn_selection_rule": (
            "Scan positive replicate IDs and retain the earliest draws filling "
            "the predeclared 3 shared-true, 2 literature-only-true, 1 shared-false quotas."
        ),
        "maximum_replicate_id_scanned": maximum_scanned,
        "factor_id": FACTOR_ID,
        "uniform_probability_true": 0.5,
        "literature_probability_true": literature_probability,
        "baseline_public_auprc": float(benchmark_manifest["baseline_metric"]["auprc"]),
        "evaluator_sha256": benchmark_manifest["evaluator_sha256"],
        "remote_experiment_root": remote_root.rstrip("/"),
        "codex_binary": str(codex_path),
        "codex_binary_sha256": _sha256(codex_path),
        "execution_codex_home": execution["execution_codex_home"],
        "execution_codex_config_sha256": _execution_codex_config_sha256(config_path),
        "python": execution["python"],
        "deepscientist_src": execution["deepscientist_src"],
        "deepscientist_home_root": "D:/My work/.egab_ds_gnw_state_v2",
        "deepscientist_home_template": execution["deepscientist_home_template"],
        "autoresearch_root": execution["autoresearch_root"],
        "runner_script_sha256": _sha256(RUNNER_PATH),
        "analyzer_script_sha256": _sha256(ANALYZER_PATH),
        "fixed_prior_agent_round_sha256": _sha256(FIXED_RUNNER_PATH),
        "benchmark_manifest_sha256": _sha256(benchmark_root / "build_manifest.json"),
        "state_prior_manifest_sha256": _sha256(prior_root / "build_manifest.json"),
        "workspace_seed_sha256": _tree_sha256(workspace),
        "arm_tree_sha256": {
            arm: _tree_sha256(destination / "arms" / TASK_ID / arm) for arm in ARMS
        },
        "rows": rows,
    }
    atomic_write_json(destination / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if (
        contract.get("contract_version") != CONTRACT_VERSION
        or contract.get("status") != "frozen_before_v2_agent_execution"
        or contract.get("hidden_evaluation_allowed") is not False
    ):
        raise ValueError("fresh-GNW state experiment is not frozen public development")
    frozen_files = {
        RUNNER_PATH: contract["runner_script_sha256"],
        ANALYZER_PATH: contract["analyzer_script_sha256"],
        FIXED_RUNNER_PATH: contract["fixed_prior_agent_round_sha256"],
    }
    for path, expected in frozen_files.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen execution file changed: {path.name}")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("frozen experiment rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown fresh-GNW state order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        status_path = _cell_root(root, _cell(row, contract)) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") not in {"complete", "failed"}:
            raise RuntimeError(f"prior cell is not terminal: {row['order']}")
    for name in ("DS_JUMP_PASSWORD", "DS_TARGET_PASSWORD"):
        if not os.environ.get(name):
            raise RuntimeError(f"required remote credential is absent: {name}")
    codex_path = Path(str(contract["codex_binary"]))
    if _sha256(codex_path) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    config_path = Path(str(contract["execution_codex_home"])) / "config.toml"
    if (
        _execution_codex_config_sha256(config_path)
        != contract["execution_codex_config_sha256"]
    ):
        raise ValueError("stable Codex config changed after freeze")
    cell = _cell(selected, contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / TASK_ID / "workspace_seed",
        arm_bundle=root / "arms" / TASK_ID / cell.arm,
        codex_binary=codex_path,
        execution_codex_home=Path(str(contract["execution_codex_home"])),
        python=Path(str(contract["python"])),
        deepscientist_src=Path(str(contract["deepscientist_src"])),
        deepscientist_home_root=Path(str(contract["deepscientist_home_root"])),
        deepscientist_home_template=Path(str(contract["deepscientist_home_template"])),
        autoresearch_root=Path(str(contract["autoresearch_root"])),
        remote_experiment_root=str(contract["remote_experiment_root"]),
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    ledger = {
        "contract_version": "egab.gnw_fresh_state_run_order.v2",
        "order": order,
        "pair_id": selected["pair_id"],
        "arm": selected["arm"],
        "status": report,
    }
    atomic_write_json(root / f"RUN_ORDER_{order:02d}.json", ledger)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--benchmark", required=True, type=Path)
    prepare_parser.add_argument("--state-prior", required=True, type=Path)
    prepare_parser.add_argument("--execution-template", required=True, type=Path)
    prepare_parser.add_argument("--output", required=True, type=Path)
    prepare_parser.add_argument("--remote-root", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", required=True, type=Path)
    run_parser.add_argument("--order", required=True, type=int)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            benchmark=args.benchmark,
            state_prior=args.state_prior,
            execution_template=args.execution_template,
            output=args.output,
            remote_root=args.remote_root,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
