#!/usr/bin/env python3
"""Build a label-isolated held-out V12 fixed-prior experiment."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_fixed_prior_arms import (
    ALL_ARMS,
    DECISION_ARM_CONTRACT,
    MAIN_ARMS,
)
from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks
from scripts.run_fixed_prior_campaign import (
    _campaign_code_sha256,
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.run_fixed_prior_agent_round import (
    AGENT_PROCESS_FAILURE_POLICY,
    INVALID_CANDIDATE_POLICY,
    OPEN_PROPOSAL_SKILL_SHA256,
)
from scripts.task_prior_contracts import atomic_write_json


EXECUTION_MODEL = "gpt-5.6-terra"
EXECUTION_REASONING = "medium"
PUBLIC_DATA_PROFILE_CONTRACT = "egab.public_data_profile.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> str:
    rows = [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": _sha256(path),
        }
        for path in sorted(value for value in root.rglob("*") if value.is_file())
    ]
    encoded = json.dumps(
        rows, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _safe_remote_root(value: str) -> str:
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts or str(path) == "/":
        raise ValueError("remote experiment root must be an absolute safe path")
    return path.as_posix().rstrip("/")


def _copy_label_isolated_workspace(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination)
    forbidden = destination / "public" / "validation_labels.csv"
    if forbidden.is_file():
        forbidden.unlink()
    generated = (
        "public_validation_metrics.json",
        "submission.public-validation.csv",
        "submission.public-validation.json",
    )
    for name in generated:
        path = destination / name
        if path.is_file():
            path.unlink()
    if forbidden.exists():
        raise ValueError("agent workspace contains public validation labels")


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    if not fields or not rows:
        raise ValueError(f"public profile input is empty: {path}")
    return fields, rows


def _read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    if not fields or not rows:
        raise ValueError(f"public profile input is empty: {path}")
    return fields, rows


def _finite_float(value: str, *, field: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(f"public profile {field} is not numeric") from exc
    if number != number or number in {float("inf"), float("-inf")}:
        raise ValueError(f"public profile {field} is not finite")
    return number


def _terminal_cycle_range(rows: list[dict[str, str]]) -> dict[str, float | int] | None:
    if not rows or "unit_id" not in rows[0] or "cycle" not in rows[0]:
        return None
    terminal: dict[str, float] = {}
    for row in rows:
        unit_id = str(row["unit_id"])
        cycle = _finite_float(str(row["cycle"]), field="cycle")
        terminal[unit_id] = max(terminal.get(unit_id, cycle), cycle)
    values = list(terminal.values())
    return {
        "unit_count": len(values),
        "minimum": min(values),
        "maximum": max(values),
    }


def _build_public_data_profile(workspace: Path, task_id: str) -> dict[str, object]:
    train_path = workspace / "public" / "train.csv"
    validation_path = workspace / "public" / "validation_inputs.csv"
    train_fields, train_rows = _read_csv(train_path)
    validation_fields, validation_rows = _read_csv(validation_path)
    if "target" not in train_fields:
        raise ValueError("public training data requires a target column")
    targets = [
        _finite_float(str(row["target"]), field="target") for row in train_rows
    ]
    maximum = max(targets)
    maximum_count = Counter(targets)[maximum]

    def unit_count(rows: list[dict[str, str]]) -> int | None:
        if not rows or "unit_id" not in rows[0]:
            return None
        return len({str(row["unit_id"]) for row in rows})

    return {
        "contract_version": PUBLIC_DATA_PROFILE_CONTRACT,
        "task_id": task_id,
        "timing": "frozen_before_first_attempt",
        "visibility": "shared_with_all_arms",
        "role": "runtime_public_context_not_prior_compiler_evidence",
        "source_sha256": {
            "public/train.csv": _sha256(train_path),
            "public/validation_inputs.csv": _sha256(validation_path),
        },
        "schema": {
            "train_columns": train_fields,
            "validation_columns": validation_fields,
        },
        "counts": {
            "train_rows": len(train_rows),
            "validation_rows": len(validation_rows),
            "train_units": unit_count(train_rows),
            "validation_units": unit_count(validation_rows),
        },
        "training_target": {
            "column": "target",
            "minimum": min(targets),
            "maximum": maximum,
            "maximum_frequency": {
                "count": maximum_count,
                "fraction": maximum_count / len(targets),
            },
        },
        "terminal_cycle_ranges": {
            "train": _terminal_cycle_range(train_rows),
            "validation": _terminal_cycle_range(validation_rows),
        },
    }


def _rounded(value: float) -> float:
    rounded = round(value, 8)
    return 0.0 if rounded == 0 else rounded


def _moments(rows: list[dict[str, str]], field: str) -> tuple[float, float]:
    values = [_finite_float(str(row[field]), field=field) for row in rows]
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return mean, math.sqrt(variance)


def _build_multidomain_classification_profile(
    workspace: Path, task_id: str
) -> dict[str, object]:
    train_path = workspace / "public" / "train.tsv"
    case_paths = sorted((workspace / "public" / "cases").glob("*.tsv"))
    train_fields, train_rows = _read_tsv(train_path)
    if "label" not in train_fields:
        raise ValueError("public classification training data requires a label column")
    if not case_paths:
        raise ValueError("public classification profile requires at least one case")

    cases: dict[str, tuple[Path, list[str], list[dict[str, str]]]] = {}
    for path in case_paths:
        fields, rows = _read_tsv(path)
        if "label" in fields:
            raise ValueError("public classification cases must not contain labels")
        cases[path.stem] = (path, fields, rows)

    shared_fields = set.intersection(
        set(train_fields), *(set(fields) for _, fields, _ in cases.values())
    )
    feature_fields: list[str] = []
    for field in train_fields:
        if field not in shared_fields or field in {"sample_id", "label"}:
            continue
        try:
            _moments(train_rows, field)
            for _, _, rows in cases.values():
                _moments(rows, field)
        except (KeyError, TypeError, ValueError):
            continue
        feature_fields.append(field)
    if not feature_fields:
        raise ValueError("public classification profile has no shared numeric features")

    feature_marginals: list[dict[str, object]] = []
    for field in feature_fields:
        source_mean, source_std = _moments(train_rows, field)
        case_stats: dict[str, dict[str, float]] = {}
        for case_id, (_, _, rows) in cases.items():
            case_mean, case_std = _moments(rows, field)
            case_stats[case_id] = {
                "mean": _rounded(case_mean),
                "std": _rounded(case_std),
                "standardized_mean_shift": _rounded(
                    (case_mean - source_mean) / max(source_std, 1e-12)
                ),
                "log_scale_ratio": _rounded(
                    math.log(max(case_std, 1e-12) / max(source_std, 1e-12))
                ),
            }
        feature_marginals.append(
            {
                "name": field,
                "source": {
                    "mean": _rounded(source_mean),
                    "std": _rounded(source_std),
                },
                "cases": case_stats,
            }
        )

    label_counts = Counter(str(row["label"]) for row in train_rows)
    source_sha256 = {"public/train.tsv": _sha256(train_path)}
    source_sha256.update(
        {
            f"public/cases/{path.name}": _sha256(path)
            for path, _, _ in cases.values()
        }
    )
    return {
        "contract_version": PUBLIC_DATA_PROFILE_CONTRACT,
        "profile_type": "multidomain_tabular_classification",
        "task_id": task_id,
        "timing": "frozen_before_first_attempt",
        "visibility": "shared_with_all_arms",
        "role": "runtime_public_context_not_prior_compiler_evidence",
        "source_sha256": source_sha256,
        "schema": {
            "train_columns": train_fields,
            "case_columns": {
                case_id: fields for case_id, (_, fields, _) in cases.items()
            },
            "feature_columns": feature_fields,
            "identifier_columns": [
                field for field in train_fields if field == "sample_id"
            ],
            "label_column": "label",
        },
        "counts": {
            "train_rows": len(train_rows),
            "case_rows": {
                case_id: len(rows) for case_id, (_, _, rows) in cases.items()
            },
        },
        "training_labels": {
            "column": "label",
            "class_count": len(label_counts),
            "counts": dict(sorted(label_counts.items())),
        },
        "feature_marginals": feature_marginals,
    }


def _validate_and_copy_arms(
    finalization_root: Path,
    destination: Path,
    task_id: str,
    arms: tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    manifests: dict[str, dict[str, Any]] = {}
    for arm in arms:
        source = finalization_root / "arms" / arm
        manifest = _load(source / "arm_manifest.json")
        if (
            manifest.get("contract_version") != DECISION_ARM_CONTRACT
            or manifest.get("task_id") != task_id
            or manifest.get("arm") != arm
            or manifest.get("proposal_space") != "open"
            or manifest.get("online_prior_update") is not False
        ):
            raise ValueError(f"invalid frozen V12 arm: {arm}")
        shutil.copytree(source, destination / arm)
        manifests[arm] = manifest
    evidence_hashes = {
        manifests[arm].get("evidence_packet_sha256")
        for arm in arms
        if arm != "NATIVE"
    }
    factor_hashes = {
        manifests[arm].get("factor_text_sha256")
        for arm in arms
        if arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"}
    }
    if len(evidence_hashes) != 1 or None in evidence_hashes:
        raise ValueError("V12 evidence arms do not share one evidence packet")
    if len(factor_hashes) != 1 or None in factor_hashes:
        raise ValueError("V12 probability arms do not share factor text")
    return manifests


def build(
    *,
    output: Path,
    finalization_root: Path,
    snapshot: Path,
    baseline_metrics: Path,
    protocol_id: str,
    remote_experiment_root: str,
    replicate_ids: tuple[int, ...] = (1, 2, 3),
    rounds: int = 3,
    randomization_seed: int = 20260721,
    defer_hidden_until_block_complete: bool = False,
    frameworks: tuple[str, ...] = ("autoresearch",),
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    finalization = finalization_root.expanduser().resolve()
    frozen = snapshot.expanduser().resolve()
    baseline_path = baseline_metrics.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if not protocol_id.strip() or "|" in protocol_id or not protocol_id.endswith("-v12"):
        raise ValueError("protocol_id must be a non-empty V12 cell-ID segment")
    if rounds < 1 or not replicate_ids or any(value < 1 for value in replicate_ids):
        raise ValueError("rounds and replicate IDs must be positive")
    if len(set(replicate_ids)) != len(replicate_ids):
        raise ValueError("replicate IDs must be unique")
    if (
        not frameworks
        or len(set(frameworks)) != len(frameworks)
        or any(value not in {"autoresearch", "deepscientist"} for value in frameworks)
    ):
        raise ValueError("frameworks must be unique supported framework IDs")
    remote_root = _safe_remote_root(remote_experiment_root)

    decision = _load(finalization / "FINALIZATION_DECISION.json")
    declared_arms = decision.get("arms")
    if declared_arms == list(MAIN_ARMS):
        arms = MAIN_ARMS
    elif declared_arms == list(ALL_ARMS):
        arms = ALL_ARMS
    else:
        arms = ()
    if (
        decision.get("contract_version") != "egab.fixed_prior_v12_finalization.v1"
        or decision.get("admission_status") != "admitted"
        or decision.get("treatment_arms_generated") is not True
        or not arms
    ):
        raise ValueError("V12 finalization is not admitted and complete")
    task_id = str(decision.get("task_id") or "")
    snapshot_manifest = _load(frozen / "build_manifest.json")
    if snapshot_manifest.get("task_id") != task_id:
        raise ValueError("snapshot task mismatch")
    evaluator_hash = snapshot_manifest.get("evaluator_code_sha256")
    if not isinstance(evaluator_hash, str) or len(evaluator_hash) != 64:
        raise ValueError("snapshot evaluator hash is invalid")
    workspace_seed = frozen / "workspace_seed"
    contract = _load(workspace_seed / "task_contract.json")
    metric_key = contract.get("metric_key")
    metric_direction = contract.get("metric_direction")
    if not isinstance(metric_key, str) or not metric_key:
        raise ValueError("workspace task contract metric_key is missing")
    if metric_direction not in {"increase", "decrease"}:
        raise ValueError("workspace task contract metric_direction is invalid")
    baseline = _load(baseline_path)
    baseline_value = baseline.get(metric_key)
    if (
        baseline.get("status") != "ok"
        or baseline.get("evaluator_sha256") != evaluator_hash
        or isinstance(baseline_value, bool)
        or not isinstance(baseline_value, (int, float))
    ):
        raise ValueError("public baseline is not bound to the frozen evaluator")
    owner = frozen / "owner_eval"
    owner_files = snapshot_manifest.get("owner_evaluator_sha256")
    if isinstance(owner_files, dict) and owner_files:
        for name, expected_hash in owner_files.items():
            path = owner / str(name)
            if not path.is_file():
                raise FileNotFoundError(f"owner evaluator is incomplete: {name}")
            if _sha256(path) != expected_hash:
                raise ValueError(f"owner evaluator hash mismatch: {name}")
    else:
        for name in (
            "launcher.py",
            "scorer.py",
            "public_inputs.csv",
            "public_labels.csv",
            "test_inputs.csv",
            "test_labels.csv",
        ):
            if not (owner / name).is_file():
                raise FileNotFoundError(f"owner evaluator is incomplete: {name}")
    if not (owner / "launcher.py").is_file():
        raise FileNotFoundError("owner evaluator launcher is missing")

    workspace = root / "tasks" / task_id / "workspace_seed"
    _copy_label_isolated_workspace(frozen / "workspace_seed", workspace)
    if contract.get("task_id") != task_id:
        raise ValueError("workspace task contract mismatch: task_id")
    if contract.get("allowed_edit_surface") != ["method.py"]:
        raise ValueError("workspace task contract mismatch: allowed_edit_surface")
    declared_round_budget = contract.get("round_budget")
    if declared_round_budget is not None and declared_round_budget != rounds:
        raise ValueError("workspace task contract round budget mismatch")
    contract["round_budget"] = rounds
    agent_context_files = contract.get("agent_context_files", [])
    if not isinstance(agent_context_files, list) or not all(
        isinstance(value, str) and value.strip() for value in agent_context_files
    ):
        raise ValueError("workspace agent_context_files must be a string list")
    contract["agent_context_files"] = agent_context_files
    public_data_profile_sha256: str | None = None
    public_data_profile: dict[str, object] | None = None
    if (
        (workspace / "public" / "train.csv").is_file()
        and (workspace / "public" / "validation_inputs.csv").is_file()
    ):
        public_data_profile = _build_public_data_profile(workspace, task_id)
    elif (
        (workspace / "public" / "train.tsv").is_file()
        and any((workspace / "public" / "cases").glob("*.tsv"))
    ):
        public_data_profile = _build_multidomain_classification_profile(
            workspace, task_id
        )
    if public_data_profile is not None:
        if "public_data_profile.json" not in agent_context_files:
            agent_context_files.append("public_data_profile.json")
        atomic_write_json(workspace / "public_data_profile.json", public_data_profile)
        public_data_profile_sha256 = _sha256(workspace / "public_data_profile.json")
    atomic_write_json(workspace / "task_contract.json", contract)

    remote_snapshot = root / "remote_snapshot"
    shutil.copytree(workspace, remote_snapshot / "agent_seed")
    shutil.copytree(owner, remote_snapshot / "owner_eval")
    arm_manifests = _validate_and_copy_arms(
        finalization, root / "arms" / task_id, task_id, arms
    )
    literature_prior = _load(
        root / "arms" / task_id / "LITERATURE_PRIOR" / "task_start_prior.json"
    )
    evidence_snapshot = literature_prior.get("evidence_snapshot_sha256")
    if not isinstance(evidence_snapshot, str) or len(evidence_snapshot) != 64:
        raise ValueError("literature prior evidence snapshot is invalid")

    block_rows = build_randomized_replicate_blocks(
        arms=arms,
        replicate_ids=tuple(str(value) for value in replicate_ids),
        randomization_seed=randomization_seed,
    )
    plan_rows = []
    for framework in frameworks:
        for row in block_rows:
            plan_rows.append(
                {"order": len(plan_rows) + 1, "framework": framework, **row}
            )
    plan_name = (
        "PUBLIC_DEVELOPMENT_PLAN.json"
        if defer_hidden_until_block_complete
        else "CONFIRMATORY_PLAN.json"
    )
    atomic_write_json(
        root / plan_name,
        {
            "contract_version": "egab.fixed_prior_randomized_blocks.v2",
            "randomization_seed": randomization_seed,
            "strictly_sequential": True,
            "paired_within_framework_and_replicate": True,
            "model_sampling_seed": None,
            "rows": plan_rows,
        },
    )
    execution = {
        "contract_version": "egab.fixed_prior_execution.v2",
        "protocol_id": protocol_id,
        "task_ids": [task_id],
        "frameworks": list(frameworks),
        "arms": list(arms),
        "baseline_metric": {task_id: float(baseline_value)},
        "evaluator_sha256": {task_id: evaluator_hash},
        "evidence_snapshot_sha256": evidence_snapshot,
        "execution_model": EXECUTION_MODEL,
        "execution_reasoning_effort": EXECUTION_REASONING,
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "open_proposal_skill_sha256": OPEN_PROPOSAL_SKILL_SHA256,
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "remote_experiment_root": remote_root,
        "formal_rounds": rounds,
        "formal_phase": "development" if defer_hidden_until_block_complete else "confirmatory",
        "formal_replicate_ids": list(replicate_ids),
        "model_sampling_seed": None,
        "automatic_retry": False,
        "invalid_candidate_policy": INVALID_CANDIDATE_POLICY,
        "agent_process_failure_policy": AGENT_PROCESS_FAILURE_POLICY,
        "hidden_evaluation_allowed": not defer_hidden_until_block_complete,
        "hidden_evaluation_deferred_until_block_complete": defer_hidden_until_block_complete,
        "hidden_evaluation_round": None if defer_hidden_until_block_complete else rounds,
        "public_feedback_rounds": list(range(1, rounds + 1)),
        "prior_source_robustness": "leave_one_source_out",
        "prior_use_policy": "continuous_expected_utility_open_proposal_space",
        "public_data_profile_sha256": public_data_profile_sha256,
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit = {
        "contract_version": "egab.heldout_fixed_prior_v12_experiment.v1",
        "status": "ok",
        "task_id": task_id,
        "protocol_id": protocol_id,
        "workspace_seed_sha256": _tree_sha256(workspace),
        "remote_agent_seed_sha256": _tree_sha256(remote_snapshot / "agent_seed"),
        "owner_evaluator_sha256": evaluator_hash,
        "arm_sha256": {
            arm: _tree_sha256(root / "arms" / task_id / arm) for arm in arms
        },
        "admission_audit_sha256": arm_manifests["LITERATURE_PRIOR"][
            "admission_audit_sha256"
        ],
        "evidence_snapshot_sha256": evidence_snapshot,
        "plan_sha256": _sha256(root / plan_name),
        "runner_code_sha256": execution["runner_code_sha256"],
        "campaign_code_sha256": execution["campaign_code_sha256"],
        "prompt_template_sha256": execution["prompt_template_sha256"],
        "open_proposal_skill_sha256": execution[
            "open_proposal_skill_sha256"
        ],
        "public_data_profile_sha256": public_data_profile_sha256,
        "public_labels_visible_to_agent": False,
        "owner_public_hidden_phase_split": True,
        "metric_key": metric_key,
        "metric_direction": metric_direction,
        "hidden_evaluation_deferred_until_block_complete": defer_hidden_until_block_complete,
        "rounds": rounds,
        "replicate_count": len(replicate_ids),
        "framework_count": len(frameworks),
        "cell_count": len(plan_rows),
    }
    atomic_write_json(root / "BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--finalization-root", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--baseline-metrics", required=True, type=Path)
    parser.add_argument("--protocol-id", required=True)
    parser.add_argument("--remote-experiment-root", required=True)
    parser.add_argument("--replicate-id", action="append", type=int)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--randomization-seed", type=int, default=20260721)
    parser.add_argument("--defer-hidden-until-block-complete", action="store_true")
    parser.add_argument(
        "--framework",
        action="append",
        choices=("autoresearch", "deepscientist"),
    )
    args = parser.parse_args(argv)
    report = build(
        output=args.output,
        finalization_root=args.finalization_root,
        snapshot=args.snapshot,
        baseline_metrics=args.baseline_metrics,
        protocol_id=args.protocol_id,
        remote_experiment_root=args.remote_experiment_root,
        replicate_ids=tuple(args.replicate_id or (1, 2, 3)),
        rounds=args.rounds,
        randomization_seed=args.randomization_seed,
        defer_hidden_until_block_complete=args.defer_hidden_until_block_complete,
        frameworks=tuple(args.framework or ("autoresearch",)),
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
