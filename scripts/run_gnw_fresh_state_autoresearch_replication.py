#!/usr/bin/env python3
"""Freeze and run the independent fresh-GNW AutoResearch state-prior replication."""

from __future__ import annotations

import argparse
import json
import os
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
from scripts.run_gnw_fresh_state_deepscientist import (
    ARMS,
    FACTOR_ID,
    FIXED_RUNNER_PATH,
    STRATUM_QUOTAS,
    TASK_ID,
    _load,
    _sha256,
    _stratum,
    _tree_sha256,
    stratum_probabilities,
)
from scripts.startup_belief import _predictive_draw, sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_NAME = "AUTORESEARCH_STATE_V2_REPLICATION_CONTRACT.json"
CONTRACT_VERSION = "egab.gnw_fresh_state_autoresearch_replication.v1"
PROTOCOL_ID = "egab-gnw-fresh-state-prior-autoresearch-replication-v1"
FRAMEWORK = "autoresearch"
MAXIMUM_REPLICATE_ID = 100_000
SOURCE_CONTRACT_NAME = "DEEPSCIENTIST_STATE_V2_CONTRACT.json"
SOURCE_ERRATUM_NAME = "DEEPSCIENTIST_STATE_V2_AUDIT_ERRATUM.json"
RUNNER_PATH = Path(__file__)
ANALYZER_PATH = Path(__file__).with_name(
    "analyze_gnw_fresh_state_autoresearch_replication.py"
)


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
    raise ValueError("unable to fill AutoResearch CRN strata")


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
    import hashlib

    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def _validate_frozen_inputs(root: Path, contract: dict[str, Any]) -> None:
    workspace = root / "tasks" / TASK_ID / "workspace_seed"
    if _tree_sha256(workspace) != contract["workspace_seed_sha256"]:
        raise ValueError("frozen replication workspace changed")
    for arm in ARMS:
        arm_root = root / "arms" / TASK_ID / arm
        if _tree_sha256(arm_root) != contract["arm_tree_sha256"][arm]:
            raise ValueError(f"frozen replication arm changed: {arm}")
    for name, expected in contract["copied_provenance_sha256"].items():
        path = root / "provenance" / name
        if not path.is_file() or _sha256(path) != expected:
            raise ValueError(f"frozen replication provenance changed: {name}")


def prepare(*, source_experiment: Path, output: Path) -> dict[str, Any]:
    source = source_experiment.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_contract = _load(source / SOURCE_CONTRACT_NAME)
    source_erratum = _load(source / SOURCE_ERRATUM_NAME)
    if (
        source_contract.get("hidden_evaluation_allowed") is not False
        or source_contract.get("task_id") != TASK_ID
        or source_erratum.get("status") != "development_gate_passed_after_audit_erratum"
        or source_erratum.get("hidden_evaluation_allowed") is not False
        or source_erratum.get("confirmatory_claim_allowed") is not False
    ):
        raise ValueError("source development result is not eligible for replication")
    if not ANALYZER_PATH.is_file():
        raise FileNotFoundError(ANALYZER_PATH)
    source_workspace = source / "tasks" / TASK_ID / "workspace_seed"
    if _tree_sha256(source_workspace) != source_contract["workspace_seed_sha256"]:
        raise ValueError("source development workspace no longer matches its freeze")
    for arm in ARMS:
        source_arm = source / "arms" / TASK_ID / arm
        if _tree_sha256(source_arm) != source_contract["arm_tree_sha256"][arm]:
            raise ValueError(f"source development arm no longer matches freeze: {arm}")
    shutil.copytree(source / "tasks", destination / "tasks")
    for arm in ARMS:
        shutil.copytree(
            source / "arms" / TASK_ID / arm,
            destination / "arms" / TASK_ID / arm,
        )
    provenance = destination / "provenance"
    provenance.mkdir()
    shutil.copy2(source / SOURCE_CONTRACT_NAME, provenance / SOURCE_CONTRACT_NAME)
    shutil.copy2(source / SOURCE_ERRATUM_NAME, provenance / SOURCE_ERRATUM_NAME)

    literature_probability = float(source_contract["literature_probability_true"])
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
                raise ValueError(
                    "AutoResearch sampled state does not match CRN stratum"
                )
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
    config_path = Path(str(source_contract["execution_codex_home"])) / "config.toml"
    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": PROTOCOL_ID,
        "status": "frozen_before_autoresearch_replication",
        "tier": "independent_cross_framework_public_replication",
        "research_question": (
            "Does the sampled-state literature prior reproduce its positive first-round "
            "utility effect in AutoResearch under fresh framework-specific CRNs?"
        ),
        "null_hypothesis": (
            "The natural-stratum weighted paired AutoResearch utility effect is "
            "non-positive."
        ),
        "alternative_hypothesis": (
            "The natural-stratum weighted paired AutoResearch utility effect is positive."
        ),
        "task_id": TASK_ID,
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "rounds": 1,
        "pair_count": len(selected),
        "cell_count": len(rows),
        "model": source_contract["model"],
        "reasoning_effort": source_contract["reasoning_effort"],
        "proposal_space": "open",
        "prior_timing": "task_start_frozen",
        "online_prior_update": False,
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "primary_endpoint": "natural_stratum_weighted_paired_round_1_system_utility_auprc_delta",
        "system_utility_definition": source_contract["system_utility_definition"],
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
        "public_gate": source_contract["public_gate"],
        "crn_selection_rule": (
            "For AutoResearch, scan positive replicate IDs and retain the earliest "
            "draws filling the frozen 3/2/1 causal-stratum quotas."
        ),
        "maximum_replicate_id_scanned": maximum_scanned,
        "factor_id": FACTOR_ID,
        "uniform_probability_true": 0.5,
        "literature_probability_true": literature_probability,
        "baseline_public_auprc": source_contract["baseline_public_auprc"],
        "evaluator_sha256": source_contract["evaluator_sha256"],
        "remote_experiment_root": source_contract["remote_experiment_root"],
        "codex_binary": source_contract["codex_binary"],
        "codex_binary_sha256": source_contract["codex_binary_sha256"],
        "execution_codex_home": source_contract["execution_codex_home"],
        "execution_codex_config_sha256": _execution_codex_config_sha256(config_path),
        "python": source_contract["python"],
        "deepscientist_src": source_contract["deepscientist_src"],
        "deepscientist_home_root": "D:/My work/.egab_ar_gnw_state_replication_v1",
        "deepscientist_home_template": source_contract["deepscientist_home_template"],
        "autoresearch_root": source_contract["autoresearch_root"],
        "runner_script_sha256": _sha256(RUNNER_PATH),
        "analyzer_script_sha256": _sha256(ANALYZER_PATH),
        "fixed_prior_agent_round_sha256": _sha256(FIXED_RUNNER_PATH),
        "source_deepscientist_contract_sha256": _sha256(source / SOURCE_CONTRACT_NAME),
        "source_deepscientist_erratum_sha256": _sha256(source / SOURCE_ERRATUM_NAME),
        "copied_provenance_sha256": {
            SOURCE_CONTRACT_NAME: _sha256(provenance / SOURCE_CONTRACT_NAME),
            SOURCE_ERRATUM_NAME: _sha256(provenance / SOURCE_ERRATUM_NAME),
        },
        "source_deepscientist_outcomes_seen": True,
        "replication_crn_selection_depends_on_source_outcomes": False,
        "workspace_seed_sha256": _tree_sha256(
            destination / "tasks" / TASK_ID / "workspace_seed"
        ),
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
        or contract.get("status") != "frozen_before_autoresearch_replication"
        or contract.get("hidden_evaluation_allowed") is not False
    ):
        raise ValueError("AutoResearch replication is not frozen public-only")
    for path, expected in {
        RUNNER_PATH: contract["runner_script_sha256"],
        ANALYZER_PATH: contract["analyzer_script_sha256"],
        FIXED_RUNNER_PATH: contract["fixed_prior_agent_round_sha256"],
    }.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen replication file changed: {path.name}")
    _validate_frozen_inputs(root, contract)
    rows = contract.get("rows")
    selected = (
        next(
            (
                row
                for row in rows
                if isinstance(row, dict) and row.get("order") == order
            ),
            None,
        )
        if isinstance(rows, list)
        else None
    )
    if selected is None:
        raise ValueError(f"unknown AutoResearch replication order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        status_path = _cell_root(root, _cell(row, contract)) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") not in {"complete", "failed"}:
            raise RuntimeError(
                f"prior replication cell is not terminal: {row['order']}"
            )
    for name in ("DS_JUMP_PASSWORD", "DS_TARGET_PASSWORD"):
        if not os.environ.get(name):
            raise RuntimeError(f"required remote credential is absent: {name}")
    codex_path = Path(str(contract["codex_binary"]))
    if _sha256(codex_path) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after replication freeze")
    config_path = Path(str(contract["execution_codex_home"])) / "config.toml"
    if (
        _execution_codex_config_sha256(config_path)
        != contract["execution_codex_config_sha256"]
    ):
        raise ValueError("stable Codex config changed after replication freeze")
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
    atomic_write_json(
        root / f"RUN_ORDER_{order:02d}.json",
        {
            "contract_version": "egab.gnw_fresh_state_autoresearch_order.v1",
            "order": order,
            "pair_id": selected["pair_id"],
            "arm": selected["arm"],
            "status": report,
        },
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--source-experiment", required=True, type=Path)
    prepare_parser.add_argument("--output", required=True, type=Path)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", required=True, type=Path)
    run_parser.add_argument("--order", required=True, type=int)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            source_experiment=args.source_experiment,
            output=args.output,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
