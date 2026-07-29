#!/usr/bin/env python3
"""Prepare and run a development-only mixed-PMLB action-separation canary."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import _file_manifest
from scripts.contextual_metadata_prior import (
    condition_predictive_prior_on_metadata,
    metadata_context,
)
from scripts.freeze_pmlb_structural_loo_campaign import _score_baseline
from scripts.generate_predictive_prior_arms import generate_predictive_prior_v13_arms
from scripts.pmlb_gametes_owner_launcher import (
    audit_candidate_source,
    evaluator_sha256,
)
from scripts.run_fixed_prior_campaign import _execution_codex_config_sha256
from scripts.run_fixed_prior_agent_round import CANDIDATE_EDIT_SURFACE_NAME
from scripts.run_pmlb_mixed_loo_campaign import _execute_cell
from scripts.run_pmlb_structural_loo_campaign import _round_root
from scripts.task_prior_contracts import atomic_write_json


CANARY_CONTRACT = "egab.pmlb_mixed_action_canary.v1"
LEDGER_CONTRACT = "egab.pmlb_mixed_action_canary_ledger.v1"
ANALYSIS_CONTRACT = "egab.pmlb_mixed_action_canary_analysis.v1"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
TASKS_PER_STATE = 2

NEUTRAL_STARTER = """from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    prevalence = float(train["target"].mean())
    pd.DataFrame(
        {
            "row_id": evaluate["row_id"].to_numpy(),
            "prediction": [prevalence] * len(evaluate),
        }
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def select_canary_tasks(suite: dict[str, Any]) -> list[dict[str, Any]]:
    tasks = suite.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("mixed suite tasks are missing")
    selected: list[dict[str, Any]] = []
    for state in ("false", "true"):
        matches = sorted(
            (row for row in tasks if row.get("target_p001_state_owner_only") == state),
            key=lambda row: str(row.get("task_id") or ""),
        )
        if len(matches) < TASKS_PER_STATE:
            raise ValueError(f"insufficient P001={state} tasks for canary")
        selected.extend(matches[:TASKS_PER_STATE])
    return sorted(selected, key=lambda row: str(row["task_id"]))


def _configure_task(task_root: Path) -> dict[str, Any]:
    agent = task_root / "agent_seed"
    owner = task_root / "owner_eval"
    (agent / "method.py").write_text(NEUTRAL_STARTER, encoding="utf-8", newline="\n")
    (owner / "starter.py").write_text(NEUTRAL_STARTER, encoding="utf-8", newline="\n")
    contract = _load(agent / "task_contract.json")
    contract.update(
        {
            "proposal_action_required": True,
            "starter_role": "intercept_only_neutral_baseline",
            "development_only": True,
        }
    )
    atomic_write_json(agent / "task_contract.json", contract)
    build = _load(task_root / "build_manifest.json")
    build["starter_sha256"] = _sha256(agent / "method.py")
    build["evaluator_sha256"] = evaluator_sha256(owner)
    build["agent_seed_manifest"] = _file_manifest(agent)
    build["owner_eval_manifest"] = _file_manifest(owner)
    build["development_only_action_canary"] = True
    atomic_write_json(task_root / "build_manifest.json", build)
    return build


def _contextual_cases(
    selection: dict[str, Any], diagnostics: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    diagnostic_by_task = {
        str(row["task_id"]): row for row in diagnostics.get("diagnostics", [])
    }
    cases: list[dict[str, Any]] = []
    targets: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(selection.get("tasks", []), start=1):
        task_id = str(row.get("task_id") or "")
        diagnostic = diagnostic_by_task.get(task_id)
        if not task_id or diagnostic is None:
            raise ValueError("contextual selection and diagnostics do not align")
        context = metadata_context(dict(row["feature_type_counts"]))
        targets[task_id] = context
        cases.append(
            {
                "source_id": f"S{index:03d}",
                "source_family": str(row["source_family"]),
                "state": str(diagnostic["P001"]["state"]),
                "context": context,
            }
        )
    if len(cases) != 22 or len(targets) != 22:
        raise ValueError("contextual mixed reference must contain 22 cases")
    return cases, targets


def _condition_task_prior(
    task_root: Path,
    *,
    all_cases: list[dict[str, Any]],
    target_context: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    base = _load(task_root / "predictive_prior.json")
    source_ids = {str(row["source_id"]) for row in base["factors"][0]["source_refs"]}
    cases = [row for row in all_cases if row["source_id"] in source_ids]
    conditioned, audit = condition_predictive_prior_on_metadata(
        base,
        cases=cases,
        target_context=target_context,
    )
    shutil.copy2(
        task_root / "predictive_prior.json",
        task_root / "base_predictive_prior.json",
    )
    atomic_write_json(task_root / "predictive_prior.json", conditioned)
    atomic_write_json(task_root / "contextual_metadata_prior_audit.json", audit)
    arms = task_root / "arms_loo"
    shutil.rmtree(arms)
    generate_predictive_prior_v13_arms(
        package_root=task_root / "prior_package",
        reference_cases=_load(task_root / "reference_class_cases.json"),
        compiled_prior=conditioned,
        headroom_audit=_load(task_root / "prospective_headroom_audit.json"),
        output_root=arms,
        include_permuted=False,
        isolate_probability=False,
        balance_evidence_states=True,
    )
    build = _load(task_root / "build_manifest.json")
    build["contextual_metadata_prior_sha256"] = _sha256(
        task_root / "predictive_prior.json"
    )
    build["contextual_metadata_prior_audit_sha256"] = _sha256(
        task_root / "contextual_metadata_prior_audit.json"
    )
    atomic_write_json(task_root / "build_manifest.json", build)
    return conditioned, audit


def prepare_canary(
    *,
    frozen_campaign_path: Path,
    output: Path,
    contextual_selection_path: Path | None = None,
    contextual_diagnostics_path: Path | None = None,
) -> dict[str, Any]:
    campaign_path = frozen_campaign_path.expanduser().resolve()
    source_campaign = _load(campaign_path)
    source_package = Path(str(source_campaign["package_root"])).resolve()
    suite_path = source_package / "PMLB_MIXED_LOO_SUITE.json"
    suite = _load(suite_path)
    if source_campaign.get("status") != "frozen_before_first_target_agent_call":
        raise ValueError("source mixed campaign is not frozen")
    if source_campaign.get("cell_count") != 88 or suite.get("task_count") != 22:
        raise ValueError("source mixed campaign dimensions changed")
    if _sha256(suite_path) != source_campaign.get("package_suite_sha256"):
        raise ValueError("source mixed suite hash changed")
    if audit_candidate_source(NEUTRAL_STARTER):
        raise ValueError("neutral starter violates owner audit")
    if (contextual_selection_path is None) != (contextual_diagnostics_path is None):
        raise ValueError(
            "contextual selection and diagnostics must be supplied together"
        )
    all_contextual_cases: list[dict[str, Any]] | None = None
    target_contexts: dict[str, dict[str, Any]] = {}
    contextual_input_hashes: dict[str, str] = {}
    if (
        contextual_selection_path is not None
        and contextual_diagnostics_path is not None
    ):
        selection_path = contextual_selection_path.expanduser().resolve()
        diagnostics_path = contextual_diagnostics_path.expanduser().resolve()
        selection = _load(selection_path)
        diagnostics = _load(diagnostics_path)
        all_contextual_cases, target_contexts = _contextual_cases(
            selection, diagnostics
        )
        contextual_input_hashes = {
            "selection_sha256": _sha256(selection_path),
            "diagnostics_sha256": _sha256(diagnostics_path),
        }
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)

    selected = select_canary_tasks(suite)
    source_rows = {
        (str(row["task_id"]), str(row["arm"]), int(row["replicate_id"])): row
        for row in source_campaign["cells"]
    }
    python = Path(str(source_campaign["python"])).resolve()
    baseline_root = destination / "baseline_evaluations"
    baseline_root.mkdir()
    cells: list[dict[str, Any]] = []
    selected_rows: list[dict[str, Any]] = []
    for task in selected:
        task_id = str(task["task_id"])
        task_root = destination / task_id
        shutil.copytree(source_package / task_id, task_root)
        build = _configure_task(task_root)
        conditioned_prior: dict[str, Any] | None = None
        if all_contextual_cases is not None:
            conditioned_prior, _ = _condition_task_prior(
                task_root,
                all_cases=all_contextual_cases,
                target_context=target_contexts[task_id],
            )
            build = _load(task_root / "build_manifest.json")
        baseline = _score_baseline(
            task_root=task_root,
            task_id=task_id,
            python=python,
            output=baseline_root / task_id,
        )
        if baseline.get("roc_auc") != 0.5:
            raise ValueError(f"neutral starter is not a valid 0.5 baseline: {task_id}")
        selected_rows.append(
            {
                "task_id": task_id,
                "source_family": task["target_source_family"],
                "target_p001_state_owner_only": task["target_p001_state_owner_only"],
                "selection_rank_rule": "lowest_task_id_within_p001_state",
            }
        )
        for arm in ARMS:
            source = dict(source_rows[(task_id, arm, 1)])
            arm_root = task_root / "arms_loo" / arm
            arm_manifest = _load(arm_root / "arm_manifest.json")
            identity = f"{task_id}|{arm}|action-canary"
            source.update(
                {
                    "cell_id": f"pmlb-action-{_key(identity)[:16]}",
                    "replicate_id": 1,
                    "execution_key": _key("pmlb-action-execution", identity),
                    "baseline_metric": 0.5,
                    "evaluator_sha256": build["evaluator_sha256"],
                    "task_build_manifest_sha256": _sha256(
                        task_root / "build_manifest.json"
                    ),
                    "arm_manifest_sha256": _sha256(arm_root / "arm_manifest.json"),
                    "evidence_packet_sha256": arm_manifest["evidence_packet_sha256"],
                    "factor_probabilities": {
                        str(row["factor_id"]): float(row["probability_true"])
                        for row in (
                            conditioned_prior
                            or _load(task_root / "predictive_prior.json")
                        )["factors"]
                    },
                    "proposal_action_required": True,
                    "starter_role": "intercept_only_neutral_baseline",
                    "contextual_metadata_prior": conditioned_prior is not None,
                }
            )
            cells.append(source)
    cells.sort(key=lambda row: str(row["execution_key"]))
    for index, row in enumerate(cells, start=1):
        row["execution_order"] = index

    report = {
        "contract_version": CANARY_CONTRACT,
        "status": "frozen_development_only_before_agent_calls",
        "development_only": True,
        "paper_evidence": False,
        "purpose": "mechanism_and_action_separation_only",
        "source_campaign": str(campaign_path),
        "source_campaign_sha256": _sha256(campaign_path),
        "source_campaign_results_read_for_selection": False,
        "source_suite_sha256": _sha256(suite_path),
        "package_root": str(destination),
        "neutral_starter_sha256": hashlib.sha256(
            NEUTRAL_STARTER.encode("utf-8")
        ).hexdigest(),
        "proposal_action_required": True,
        "candidate_set_used": False,
        "reranking_used": False,
        "online_prior_update": False,
        "selection_uses_owner_p001_state_for_balance_only": True,
        "selection_rule": "lowest two task IDs within each P001 state",
        "contextual_metadata_prior": all_contextual_cases is not None,
        "contextual_metadata_features": (
            ["log_feature_count", "categorical_fraction"]
            if all_contextual_cases is not None
            else []
        ),
        "contextual_metadata_input_hashes": contextual_input_hashes,
        "task_count": len(selected_rows),
        "cell_count": len(cells),
        "arms": list(ARMS),
        "replicates_per_task_arm": 1,
        "model": source_campaign["model"],
        "reasoning_effort": source_campaign["reasoning_effort"],
        "codex_binary": source_campaign["codex_binary"],
        "codex_binary_sha256": source_campaign["codex_binary_sha256"],
        "execution_codex_home": source_campaign["execution_codex_home"],
        "execution_codex_config_sha256": source_campaign[
            "execution_codex_config_sha256"
        ],
        "python": source_campaign["python"],
        "autoresearch_root": source_campaign["autoresearch_root"],
        "selected_tasks": selected_rows,
        "cells": cells,
    }
    atomic_write_json(destination / "PMLB_MIXED_ACTION_CANARY.json", report)
    return report


def _mechanism_family(source: str) -> str:
    lowered = source.casefold()
    has_joint_tree = any(
        token in lowered
        for token in (
            "decisiontree",
            "extratrees",
            "gradientboost",
            "histgradient",
            "randomforest",
        )
    )
    has_logistic = "logisticregression" in lowered
    if has_joint_tree and has_logistic:
        return "additive_joint_hybrid"
    if has_joint_tree:
        return "joint_tree"
    if has_logistic and ("interaction" in lowered or "pairwise" in lowered):
        return "interaction_logistic"
    if has_logistic:
        return "additive_logistic"
    if 'prediction": [prevalence]' in lowered:
        return "neutral_intercept"
    return "other"


def _candidate_source(round_root: Path) -> str:
    path = round_root / CANDIDATE_EDIT_SURFACE_NAME / "method.py"
    if not path.is_file():
        raise FileNotFoundError(path)
    return path.read_text(encoding="utf-8")


def _analyze(
    root: Path, manifest: dict[str, Any], ledger: dict[str, Any]
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for cell in ledger["cells"]:
        round_root = _round_root(root, str(cell["cell_id"]))
        status = _load(round_root / "fixed_prior_agent_round_status.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        selection = status.get("public_selection") or {}
        incumbent_hashes = selection.get("incumbent_edit_sha256")
        candidate_hashes = selection.get("candidate_edit_sha256")
        source = _candidate_source(round_root)
        rows.append(
            {
                "task_id": cell["task_id"],
                "arm": cell["arm"],
                "cell_id": cell["cell_id"],
                "valid": (cell.get("validation") or {}).get("status") == "valid",
                "metric_value": (cell.get("validation") or {}).get("metric_value"),
                "proposal_action_required": status.get("proposal_action_required"),
                "incumbent_fallback_selected": status.get(
                    "incumbent_fallback_selected"
                ),
                "edit_surface_changed": candidate_hashes != incumbent_hashes,
                "reference_kind": hypothesis.get("reference_kind"),
                "mechanism_family": _mechanism_family(source),
                "prior_decision": trace.get("prior_decision"),
                "property_ids_used": trace.get("property_ids_used"),
            }
        )
    by_task: list[dict[str, Any]] = []
    for task in manifest["selected_tasks"]:
        task_id = str(task["task_id"])
        pair = {row["arm"]: row for row in rows if row["task_id"] == task_id}
        literature = pair["LITERATURE_PRIOR"]
        uniform = pair["UNIFORM_PRIOR"]
        by_task.append(
            {
                **task,
                "uniform_mechanism_family": uniform["mechanism_family"],
                "literature_mechanism_family": literature["mechanism_family"],
                "mechanism_family_separated": (
                    uniform["mechanism_family"] != literature["mechanism_family"]
                ),
                "metric_delta_literature_minus_uniform": (
                    float(literature["metric_value"]) - float(uniform["metric_value"])
                ),
            }
        )
    valid = sum(bool(row["valid"]) for row in rows)
    changed = sum(bool(row["edit_surface_changed"]) for row in rows)
    non_null = sum(row["incumbent_fallback_selected"] is False for row in rows)
    separated = sum(bool(row["mechanism_family_separated"]) for row in by_task)
    analysis = {
        "contract_version": ANALYSIS_CONTRACT,
        "development_only": True,
        "paper_evidence": False,
        "cell_count": len(rows),
        "valid_cell_count": valid,
        "non_null_action_count": non_null,
        "changed_edit_surface_count": changed,
        "mechanism_separated_task_count": separated,
        "mechanism_separation_gate": separated >= 1,
        "execution_integrity_gate": (
            valid == len(rows) and non_null == len(rows) and changed == len(rows)
        ),
        "cells": rows,
        "tasks": by_task,
    }
    analysis["decision"] = (
        "pass"
        if analysis["execution_integrity_gate"]
        and analysis["mechanism_separation_gate"]
        else "fail"
    )
    return analysis


def analyze_canary(*, manifest_path: Path, run_root: Path) -> dict[str, Any]:
    manifest = _load(manifest_path.expanduser().resolve())
    root = run_root.expanduser().resolve()
    ledger = _load(root / "PMLB_MIXED_ACTION_CANARY_LEDGER.json")
    if (
        manifest.get("contract_version") != CANARY_CONTRACT
        or manifest.get("development_only") is not True
        or ledger.get("contract_version") != LEDGER_CONTRACT
        or ledger.get("status") != "terminal"
        or ledger.get("complete_count") != manifest.get("cell_count")
    ):
        raise ValueError("mixed action canary is not ready for analysis")
    analysis = _analyze(root, manifest, ledger)
    atomic_write_json(root / "PMLB_MIXED_ACTION_CANARY_ANALYSIS.json", analysis)
    return analysis


def run_canary(
    *, manifest_path: Path, output: Path, workers: int = 4
) -> dict[str, Any]:
    if workers < 1 or workers > 4:
        raise ValueError("workers must be between 1 and 4")
    manifest_file = manifest_path.expanduser().resolve()
    manifest = _load(manifest_file)
    if (
        manifest.get("contract_version") != CANARY_CONTRACT
        or manifest.get("status") != "frozen_development_only_before_agent_calls"
        or manifest.get("development_only") is not True
        or manifest.get("paper_evidence") is not False
    ):
        raise ValueError("invalid mixed action canary")
    if manifest.get("task_count") != 4 or manifest.get("cell_count") != 8:
        raise ValueError("mixed action canary dimensions changed")
    codex = Path(str(manifest["codex_binary"])).resolve()
    if _sha256(codex) != manifest.get("codex_binary_sha256"):
        raise ValueError("Codex binary changed")
    home = Path(str(manifest["execution_codex_home"])).resolve()
    if _execution_codex_config_sha256(home / "config.toml") != manifest.get(
        "execution_codex_config_sha256"
    ):
        raise ValueError("Codex configuration changed")
    package = Path(str(manifest["package_root"])).resolve()
    for row in manifest["cells"]:
        task = package / str(row["task_id"])
        contract = _load(task / "agent_seed" / "task_contract.json")
        if contract.get("proposal_action_required") is not True:
            raise ValueError("canary task does not require an action")
        expected_starter_sha256 = row.get(
            "starter_sha256", manifest.get("neutral_starter_sha256")
        )
        if (
            not isinstance(expected_starter_sha256, str)
            or _sha256(task / "agent_seed" / "method.py")
            != expected_starter_sha256
        ):
            raise ValueError("canary starter changed")
        if _sha256(task / "build_manifest.json") != row["task_build_manifest_sha256"]:
            raise ValueError("canary task build changed")
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    root.mkdir(parents=True)
    rows = sorted(manifest["cells"], key=lambda row: int(row["execution_order"]))
    results: list[dict[str, Any]] = []
    ledger_path = root / "PMLB_MIXED_ACTION_CANARY_LEDGER.json"
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_execute_cell, campaign=manifest, row=row, output=root): row
            for row in rows
        }
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            results.sort(key=lambda row: int(row["execution_order"]))
            atomic_write_json(
                ledger_path,
                {
                    "contract_version": LEDGER_CONTRACT,
                    "status": "running",
                    "development_only": True,
                    "paper_evidence": False,
                    "cell_count": len(rows),
                    "terminal_count": len(results),
                    "cells": results,
                },
            )
            print(
                json.dumps(
                    {
                        "completed": len(results),
                        "total": len(rows),
                        "cell_id": result["cell_id"],
                        "status": result["status"].get("status"),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    ledger = {
        "contract_version": LEDGER_CONTRACT,
        "status": "terminal",
        "development_only": True,
        "paper_evidence": False,
        "cell_count": len(rows),
        "complete_count": sum(
            row["status"].get("status") == "complete" for row in results
        ),
        "cells": results,
    }
    atomic_write_json(ledger_path, ledger)
    analysis = _analyze(root, manifest, ledger)
    atomic_write_json(root / "PMLB_MIXED_ACTION_CANARY_ANALYSIS.json", analysis)
    return analysis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--frozen-campaign", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--contextual-selection", type=Path)
    prepare.add_argument("--contextual-diagnostics", type=Path)
    run = commands.add_parser("run")
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--workers", type=int, default=4)
    analyze = commands.add_parser("analyze")
    analyze.add_argument("--manifest", type=Path, required=True)
    analyze.add_argument("--run-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare_canary(
            frozen_campaign_path=args.frozen_campaign,
            output=args.output,
            contextual_selection_path=args.contextual_selection,
            contextual_diagnostics_path=args.contextual_diagnostics,
        )
    elif args.command == "run":
        report = run_canary(
            manifest_path=args.manifest,
            output=args.output,
            workers=args.workers,
        )
    else:
        report = analyze_canary(
            manifest_path=args.manifest,
            run_root=args.run_root,
        )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
