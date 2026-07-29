#!/usr/bin/env python3
"""Freeze and run the V14 DeepScientist Native supplementary baseline."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_fixed_prior_agent_round import FROZEN_IMPLEMENTATION_SKILL_SHA256
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    _execution_codex_config_sha256,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
FRAMEWORK = "deepscientist"
ARM = "NATIVE"
CONTRACT_NAME = "DEEPSCIENTIST_NATIVE_FOLLOWUP_CONTRACT.json"
CONTRACT_VERSION = "egab.v14_deepscientist_native_followup.v1"
EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
DS_ROOT = Path(r"D:\My work\DeepScientist-current")
DEEPSCIENTIST_HOME_ROOT = Path(r"D:\.egabds\egab-v14-ds-native-v1")


@dataclass(frozen=True)
class ParentDefinition:
    parent_id: str
    domain: str
    metric_key: str
    parent_contract_name: str
    parent_analysis_name: str
    baseline_field: str
    strict_gate_field: str


PARENTS = (
    ParentDefinition(
        parent_id="hill",
        domain="Hill-Valley classification",
        metric_key="roc_auc",
        parent_contract_name="DEEPSCIENTIST_CONFIRMATORY_V2_CONTRACT.json",
        parent_analysis_name="PUBLIC_DEEPSCIENTIST_CONFIRMATORY_V2_ANALYSIS.json",
        baseline_field="baseline_public_roc_auc",
        strict_gate_field="deepscientist_confirmatory_gate_passed",
    ),
    ParentDefinition(
        parent_id="dream4",
        domain="DREAM4 network inference",
        metric_key="auprc",
        parent_contract_name="DEEPSCIENTIST_CONFIRMATORY_V3_CONTRACT.json",
        parent_analysis_name="DEEPSCIENTIST_CONFIRMATORY_V3_ANALYSIS.json",
        baseline_field="baseline_remote_public_auprc",
        strict_gate_field="confirmatory_gate_passed",
    ),
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable_codex_config_sha256(home: Path) -> str:
    digest = _execution_codex_config_sha256(home / "config.toml")
    if digest is None:
        raise ValueError("unable to hash stable Codex runtime settings")
    return digest


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "native" / f"cell-{digest}"


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    task_id = str(row["task_id"])
    replicate_id = int(row["replicate_id"])
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|supplementary|counted=true|{task_id}|"
            f"{FRAMEWORK}|{ARM}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=ARM,
        seed=replicate_id,
        rounds=1,
        phase=str(row["execution_phase"]),
        allowed_edit_surface=("method.py",),
        metric_key=str(row["metric_key"]),
        baseline_metric=float(row["baseline_metric"]),
        evaluator_sha256=str(row["evaluator_sha256"]),
        counted=True,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def _replicate_ids(parent_contract: dict[str, Any], task_id: str) -> list[int]:
    rows = parent_contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("parent rows are missing")
    values = sorted(
        {
            int(row["replicate_id"])
            for row in rows
            if isinstance(row, dict) and str(row.get("task_id")) == task_id
        }
    )
    if len(values) != 6:
        raise ValueError(f"six parent replicate ids required: {task_id}")
    return values


def _validate_autoresearch_gate(path: Path) -> dict[str, Any]:
    report = _load(path)
    if (
        report.get("continue_to_deepscientist_native") is not True
        or report.get("cell_count") != 24
        or report.get("native_invalid_count") != 0
        or report.get("hidden_metrics_used") is not False
    ):
        raise ValueError("AutoResearch Native resource gate did not pass")
    domains = report.get("domains")
    if not isinstance(domains, list) or len(domains) != 2 or any(
        not isinstance(row, dict)
        or float(row.get("literature_minus_native_candidate_delta", 0.0)) <= 0.0
        for row in domains
    ):
        raise ValueError("AutoResearch Native domain gate did not pass")
    return report


def prepare(
    *,
    hill_parent_root: Path,
    dream4_parent_root: Path,
    native_asset_root: Path,
    autoresearch_native_analysis: Path,
    output_root: Path,
) -> dict[str, Any]:
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    roots = {
        "hill": hill_parent_root.expanduser().resolve(),
        "dream4": dream4_parent_root.expanduser().resolve(),
    }
    assets = native_asset_root.expanduser().resolve()
    gate_path = autoresearch_native_analysis.expanduser().resolve()
    _validate_autoresearch_gate(gate_path)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    analyzer_path = Path(__file__).with_name(
        "analyze_egab_v14_deepscientist_native_followup.py"
    )
    if not analyzer_path.is_file():
        raise FileNotFoundError(analyzer_path)

    loaded: dict[str, dict[str, Any]] = {}
    parent_records: dict[str, dict[str, Any]] = {}
    for definition in PARENTS:
        parent_root = roots[definition.parent_id]
        contract_path = parent_root / definition.parent_contract_name
        analysis_path = parent_root / definition.parent_analysis_name
        parent_contract = _load(contract_path)
        parent_analysis = _load(analysis_path)
        if parent_analysis.get(definition.strict_gate_field) is not True:
            raise ValueError(f"strict parent gate required: {definition.parent_id}")
        if parent_analysis.get("hidden_metrics_used") is not False:
            raise ValueError(f"public-only parent required: {definition.parent_id}")
        if (
            parent_contract.get("framework") != FRAMEWORK
            or parent_contract.get("model") != MODEL
            or parent_contract.get("reasoning_effort") != REASONING_EFFORT
            or parent_contract.get("hidden_evaluation_allowed") is not False
            or parent_contract.get("execution_phase") != "development"
        ):
            raise ValueError(f"parent execution mismatch: {definition.parent_id}")
        task_ids = [str(value) for value in parent_contract.get("task_ids", [])]
        if len(task_ids) != 2:
            raise ValueError(f"two parent tasks required: {definition.parent_id}")
        loaded[definition.parent_id] = parent_contract
        copy_root = output / "parents" / definition.parent_id
        copy_root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(contract_path, copy_root / "contract.json")
        shutil.copy2(analysis_path, copy_root / "analysis.json")
        parent_records[definition.parent_id] = {
            "domain": definition.domain,
            "metric_key": definition.metric_key,
            "source_contract_path": str(contract_path),
            "source_analysis_path": str(analysis_path),
            "contract_sha256": _sha256(contract_path),
            "analysis_sha256": _sha256(analysis_path),
            "copied_contract_sha256": _sha256(copy_root / "contract.json"),
            "copied_analysis_sha256": _sha256(copy_root / "analysis.json"),
            "literature_and_uniform_outcomes_seen_before_native_freeze": True,
        }

    task_records: list[dict[str, Any]] = []
    for definition in PARENTS:
        parent_contract = loaded[definition.parent_id]
        baselines = parent_contract.get(definition.baseline_field)
        evaluators = parent_contract.get("evaluator_sha256")
        if not isinstance(baselines, dict) or not isinstance(evaluators, dict):
            raise ValueError(f"parent task metadata missing: {definition.parent_id}")
        for task_id in [str(value) for value in parent_contract["task_ids"]]:
            source_seed = roots[definition.parent_id] / "tasks" / task_id / "workspace_seed"
            target_seed = output / "tasks" / task_id / "workspace_seed"
            shutil.copytree(source_seed, target_seed)
            native_source = assets / "arms" / task_id / ARM
            native_target = output / "arms" / task_id / ARM
            shutil.copytree(native_source, native_target)
            manifest = _load(native_target / "arm_manifest.json")
            if manifest.get("arm") != ARM or manifest.get("task_id") != task_id:
                raise ValueError(f"Native arm mismatch: {task_id}")
            task_records.append(
                {
                    "parent_id": definition.parent_id,
                    "domain": definition.domain,
                    "task_id": task_id,
                    "metric_key": definition.metric_key,
                    "baseline_metric": float(baselines[task_id]),
                    "evaluator_sha256": str(evaluators[task_id]),
                    "execution_phase": str(parent_contract["execution_phase"]),
                    "remote_experiment_root": str(
                        parent_contract["remote_experiment_root"]
                    ),
                    "replicate_ids": _replicate_ids(parent_contract, task_id),
                    "workspace_seed_contract_sha256": _sha256(
                        target_seed / "task_contract.json"
                    ),
                    "native_arm_manifest_sha256": _sha256(
                        native_target / "arm_manifest.json"
                    ),
                }
            )

    rows: list[dict[str, Any]] = []
    order = 0
    for rank in range(6):
        for task in task_records:
            replicate_id = int(task["replicate_ids"][rank])
            order += 1
            rows.append(
                {
                    "order": order,
                    "parent_id": task["parent_id"],
                    "domain": task["domain"],
                    "task_id": task["task_id"],
                    "framework": FRAMEWORK,
                    "arm": ARM,
                    "replicate_id": replicate_id,
                    "startup_seed": fixed_startup_seed(
                        str(task["task_id"]), FRAMEWORK, replicate_id
                    ),
                    "metric_key": task["metric_key"],
                    "baseline_metric": task["baseline_metric"],
                    "evaluator_sha256": task["evaluator_sha256"],
                    "execution_phase": task["execution_phase"],
                    "remote_experiment_root": task["remote_experiment_root"],
                    "rounds": 1,
                    "counted": True,
                    "fresh_execution_required": True,
                    "attempt": 1,
                }
            )
    if len(rows) != 24:
        raise ValueError("DeepScientist Native follow-up requires 24 cells")

    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "protocol_id": "egab-v14-deepscientist-native-followup-v1-20260725",
        "status": "frozen_before_deepscientist_native_execution",
        "tier": "supplementary_postoutcome_native_baseline",
        "analysis_timing": (
            "frozen_after_literature_uniform_and_autoresearch_native_outcomes_"
            "before_deepscientist_native_outcomes"
        ),
        "research_question": (
            "Does naturally weighted Literature first-candidate performance exceed "
            "a fresh task-native DeepScientist first-candidate distribution?"
        ),
        "framework": FRAMEWORK,
        "arm": ARM,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "deepscientist_profile": "egab-startup-prior-research",
        "deepscientist_workspace_mode": "copilot",
        "task_count": 4,
        "replicates_per_task": 6,
        "cell_count": 24,
        "rounds": 1,
        "primary_endpoint": "mean_task_literature_minus_native_candidate_public_metric",
        "secondary_endpoints": [
            "mean_task_literature_minus_native_final_public_metric",
            "native_invalid_candidate_count",
            "observed_agent_token_difference",
            "deepscientist_execution_integrity",
        ],
        "estimator": {
            "literature": (
                "For each task, sum_h p(h) times the mean DeepScientist Literature "
                "absolute metric in parent stratum h."
            ),
            "native": "For each task, the mean of six fresh DeepScientist Native cells.",
            "domain": "Mean of the two task-level Literature-minus-Native deltas.",
            "cross_domain_pooling": False,
            "formal_significance_claim_allowed": False,
        },
        "support_gate": {
            "both_domain_candidate_deltas_strictly_positive": True,
            "all_native_cells_valid": True,
            "all_cells_real_deepscientist_public_only": True,
        },
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "native_outcomes_seen_before_freeze": False,
        "literature_uniform_outcomes_seen_before_freeze": True,
        "autoresearch_native_outcomes_seen_before_freeze": True,
        "autoresearch_resource_gate_analysis_path": str(gate_path),
        "autoresearch_resource_gate_analysis_sha256": _sha256(gate_path),
        "autoresearch_resource_gate_passed": True,
        "parent_records": parent_records,
        "task_records": task_records,
        "native_asset_source_root": str(assets),
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "codex_binary_sha256": _sha256(Path(codex)),
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer_path),
        "fixed_prior_agent_round_sha256": _sha256(
            Path(__file__).with_name("run_fixed_prior_agent_round.py")
        ),
        "fixed_prior_campaign_sha256": _sha256(
            Path(__file__).with_name("run_fixed_prior_campaign.py")
        ),
        "frozen_implementation_skill_sha256": FROZEN_IMPLEMENTATION_SKILL_SHA256,
        "rows": rows,
        "claim_boundary": (
            "This is a post-outcome supplementary Native baseline on four already "
            "selected tasks. It tests complete-system competitiveness in a second "
            "research-agent framework but is not blind confirmation, does not remove "
            "task-selection limitations, and supports no cross-domain significance claim."
        ),
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("status") != "frozen_before_deepscientist_native_execution":
        raise ValueError("DeepScientist Native contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist Native follow-up must remain public-only")
    analyzer = Path(__file__).with_name(
        "analyze_egab_v14_deepscientist_native_followup.py"
    )
    frozen_files = {
        Path(__file__): contract["runner_script_sha256"],
        analyzer: contract["analyzer_script_sha256"],
        Path(__file__).with_name("run_fixed_prior_agent_round.py"): contract[
            "fixed_prior_agent_round_sha256"
        ],
        Path(__file__).with_name("run_fixed_prior_campaign.py"): contract[
            "fixed_prior_campaign_sha256"
        ],
    }
    for path, expected in frozen_files.items():
        if _sha256(path) != expected:
            raise ValueError(f"frozen execution file changed: {path.name}")
    codex = shutil.which("codex")
    if codex is None or _sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    if _stable_codex_config_sha256(EXECUTION_CODEX_HOME) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("Codex runtime config changed after freeze")

    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 24:
        raise ValueError("DeepScientist Native rows are incomplete")
    selected = next(
        (row for row in rows if isinstance(row, dict) and int(row["order"]) == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown DeepScientist Native order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        status_path = _cell_root(root, _cell(row, contract)) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior Native cell is incomplete: order {row['order']}")

    cell = _cell(selected, contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "native",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / ARM,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=DEEPSCIENTIST_HOME_ROOT,
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=str(selected["remote_experiment_root"]),
        remote_job_namespace=root.name,
        agent_timeout_seconds=1200,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["deepscientist_native_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--hill-parent-root", type=Path, required=True)
    prepare_parser.add_argument("--dream4-parent-root", type=Path, required=True)
    prepare_parser.add_argument("--native-asset-root", type=Path, required=True)
    prepare_parser.add_argument(
        "--autoresearch-native-analysis", type=Path, required=True
    )
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            hill_parent_root=args.hill_parent_root,
            dream4_parent_root=args.dream4_parent_root,
            native_asset_root=args.native_asset_root,
            autoresearch_native_analysis=args.autoresearch_native_analysis,
            output_root=args.output_root,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
