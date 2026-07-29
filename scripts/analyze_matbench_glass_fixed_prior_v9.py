#!/usr/bin/env python3
"""Audit public or hidden Matbench Glass V9 fixed-prior results."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_matbench_glass_canary import TASK_ID
from scripts.fixed_prior_v9_statistics import (
    candidate_validity_summary,
    paired_arm_comparisons,
)
from scripts.task_prior_contracts import atomic_write_json


PUBLIC_EFFICACY_CONTROLS = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "PERMUTED_PRIOR",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _design(
    execution: dict[str, Any], *, minimum_replicates: int = 5
) -> tuple[list[str], list[str], list[str], int]:
    arms = execution.get("arms")
    frameworks = execution.get("frameworks")
    replicates = execution.get("formal_replicate_ids")
    rounds = execution.get("formal_rounds")
    if not isinstance(arms, list) or "NATIVE" not in arms or "LITERATURE_PRIOR" not in arms:
        raise ValueError("V9 execution requires Native and Literature arms")
    if not isinstance(frameworks, list) or not frameworks:
        raise ValueError("V9 execution frameworks are missing")
    if minimum_replicates < 1:
        raise ValueError("minimum replicates must be positive")
    if not isinstance(replicates, list) or len(replicates) < minimum_replicates:
        if minimum_replicates == 5:
            raise ValueError("V9 execution requires at least five replicates")
        raise ValueError(
            f"V9 execution requires at least {minimum_replicates} replicate(s)"
        )
    if isinstance(rounds, bool) or rounds not in {1, 3}:
        raise ValueError("V9 execution round budget must be 1 or 3")
    return (
        [str(value) for value in arms],
        [str(value) for value in frameworks],
        [str(value) for value in replicates],
        int(rounds),
    )


def _summary(rows: list[dict[str, Any]], arms: list[str]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for arm in arms:
        arm_rows = [row for row in rows if row["arm"] == arm]
        values = [float(row["roc_auc"]) for row in arm_rows]
        output[arm] = {
            "roc_auc_values": values,
            "mean_roc_auc": statistics.mean(values),
            "stdev_roc_auc": statistics.stdev(values) if len(values) > 1 else 0.0,
            "row_count": len(values),
        }
    return output


def _public_efficacy_gate(
    framework_comparisons: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    checks: dict[str, dict[str, Any]] = {}
    for framework in sorted(framework_comparisons):
        comparisons = framework_comparisons[framework]
        for control in PUBLIC_EFFICACY_CONTROLS:
            row = comparisons.get(control)
            mean = row.get("mean_difference") if isinstance(row, dict) else None
            wins = row.get("wins") if isinstance(row, dict) else None
            losses = row.get("losses") if isinstance(row, dict) else None
            passed = (
                _finite(mean)
                and isinstance(wins, int)
                and not isinstance(wins, bool)
                and isinstance(losses, int)
                and not isinstance(losses, bool)
                and float(mean) > 0.0
                and wins > losses
            )
            checks[f"{framework}:{control}"] = {
                "passed": passed,
                "mean_difference": mean,
                "wins": wins,
                "losses": losses,
            }
    expected = len(framework_comparisons) * len(PUBLIC_EFFICACY_CONTROLS)
    return {
        "contract_version": "egab.matbench_glass_v9_public_efficacy_gate.v1",
        "policy": "positive_mean_and_more_wins_than_losses_for_every_framework_control",
        "required_controls": list(PUBLIC_EFFICACY_CONTROLS),
        "check_count": len(checks),
        "passed": len(checks) == expected and all(
            row["passed"] for row in checks.values()
        ),
        "checks": checks,
    }


def analyze_public(root: Path, *, pilot: bool = False) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    execution = _load(experiment / "execution_manifest.json")
    plan = _load(experiment / "PUBLIC_DEVELOPMENT_PLAN.json")
    if execution.get("task_ids") != [TASK_ID]:
        raise ValueError("Glass task is not the only V9 task")
    arms, frameworks, replicates, rounds = _design(
        execution, minimum_replicates=1 if pilot else 5
    )
    protocol = str(execution.get("protocol_id") or "")
    expected = {
        (framework, arm, replicate)
        for framework in frameworks
        for arm in arms
        for replicate in replicates
    }
    planned = {
        (
            str(row.get("framework")),
            str(row.get("arm")),
            str(row.get("replicate_id")),
        )
        for row in plan.get("rows", [])
        if isinstance(row, dict)
    }
    if planned != expected or len(plan.get("rows", [])) != len(expected):
        raise ValueError("V9 public plan does not match the frozen factorial design")

    cells: dict[tuple[str, str, str], Path] = {}
    for status_path in (experiment / "campaigns" / "development").glob(
        "cell-*/cell_status.json"
    ):
        status = _load(status_path)
        if not str(status.get("cell_id") or "").startswith(protocol + "|"):
            continue
        key = (
            str(status.get("framework")),
            str(status.get("arm")),
            str(status.get("replicate_id")),
        )
        if key in cells:
            raise ValueError(f"duplicate V9 public cell: {key}")
        cells[key] = status_path.parent
    if set(cells) != expected:
        raise ValueError("V9 campaign cells do not match the public plan")

    endpoint_rows: list[dict[str, Any]] = []
    validity_rows: list[dict[str, Any]] = []
    violations: list[str] = []
    evaluator_hash = str(execution["evaluator_sha256"][TASK_ID])
    expected_public_rows = int(execution["public_row_count"])
    for key in sorted(expected):
        framework, arm, replicate = key
        cell = cells[key]
        status = _load(cell / "cell_status.json")
        if status.get("status") != "complete" or status.get("completed_rounds") != list(
            range(1, rounds + 1)
        ):
            violations.append(f"{key}:incomplete")
            continue
        final_agent: dict[str, Any] | None = None
        final_evaluation: dict[str, Any] | None = None
        final_method: Path | None = None
        for round_index in range(1, rounds + 1):
            round_root = cell / "rounds" / f"round_{round_index:03d}"
            agent = _load(round_root / "agent_report.json")
            evaluation = _load(round_root / "evaluation.json")
            metrics = evaluation.get("metrics")
            candidate_validation = agent.get("public_validation_candidate")
            selection = agent.get("public_selection")
            candidate_valid = (
                agent.get("status") == "ok"
                and agent.get("model_invocations") == 1
                and isinstance(candidate_validation, dict)
                and candidate_validation.get("status") == "ok"
                and isinstance(selection, dict)
                and isinstance(metrics, dict)
                and metrics.get("status") == "ok"
                and metrics.get("submission_valid") is True
            )
            validity_rows.append(
                {
                    "framework": framework,
                    "arm": arm,
                    "replicate_id": replicate,
                    "round": round_index,
                    "candidate_valid": candidate_valid,
                }
            )
            if round_index == rounds:
                final_agent = agent
                final_evaluation = evaluation
                final_method = round_root / "method.py"
        assert final_agent is not None and final_evaluation is not None and final_method is not None
        selection = final_agent.get("public_selection")
        metrics = final_evaluation.get("metrics")
        checks = {
            "agent": final_agent.get("status") == "ok",
            "soft_prior": final_agent.get("proposal_space") == "open"
            and final_agent.get("online_prior_update") is False,
            "framework": final_agent.get("framework") == framework,
            "selection": isinstance(selection, dict),
            "metrics": isinstance(metrics, dict)
            and metrics.get("status") == "ok"
            and metrics.get("submission_valid") is True
            and metrics.get("split") == "public"
            and metrics.get("row_count") == expected_public_rows
            and metrics.get("evaluator_sha256") == evaluator_hash
            and _finite(metrics.get("roc_auc")),
            "method": final_method.is_file(),
        }
        violations.extend(f"{key}:{name}" for name, passed in checks.items() if not passed)
        if checks["metrics"] and checks["method"] and isinstance(selection, dict):
            endpoint_rows.append(
                {
                    "framework": framework,
                    "arm": arm,
                    "replicate_id": replicate,
                    "roc_auc": float(metrics["roc_auc"]),
                    "candidate_promoted": selection.get("candidate_promoted") is True,
                    "method_sha256": hashlib.sha256(final_method.read_bytes()).hexdigest(),
                }
            )
    if violations or len(endpoint_rows) != len(expected):
        raise ValueError("V9 public audit failed: " + ", ".join(violations))

    comparisons = paired_arm_comparisons(
        endpoint_rows,
        treatment="LITERATURE_PRIOR",
        controls=tuple(arm for arm in arms if arm != "LITERATURE_PRIOR"),
        metric_field="roc_auc",
        metric_direction="increase",
    )
    framework_summaries: dict[str, Any] = {}
    framework_comparisons: dict[str, Any] = {}
    for framework in frameworks:
        framework_rows = [
            row for row in endpoint_rows if row["framework"] == framework
        ]
        framework_summaries[framework] = _summary(framework_rows, arms)
        framework_comparisons[framework] = paired_arm_comparisons(
            framework_rows,
            treatment="LITERATURE_PRIOR",
            controls=tuple(PUBLIC_EFFICACY_CONTROLS),
            metric_field="roc_auc",
            metric_direction="increase",
        )
    efficacy_gate = _public_efficacy_gate(framework_comparisons)
    efficacy_gate["applied"] = not pilot
    formal_passed = not pilot and efficacy_gate["passed"] is True
    return {
        "contract_version": "egab.matbench_glass_v9_public.v1",
        "status": "complete",
        "evidence_tier": "pilot" if pilot else "formal_public_gate",
        "decision": (
            "pilot_only_expand_replicates_before_hidden"
            if pilot
            else "pass_to_frozen_owner_only_hidden_evaluation"
            if formal_passed
            else "stop_public_efficacy_gate_failed"
        ),
        "claim_status": (
            "inconclusive"
            if pilot
            else "eligible_for_hidden_evaluation"
            if formal_passed
            else "not_supported_on_public_development"
        ),
        "task_id": TASK_ID,
        "protocol_id": protocol,
        "frameworks": frameworks,
        "arms": arms,
        "replicate_ids": replicates,
        "round_budget": rounds,
        "rows": endpoint_rows,
        "arm_summary": _summary(endpoint_rows, arms),
        "framework_arm_summary": framework_summaries,
        "literature_paired_comparisons": comparisons,
        "framework_literature_paired_comparisons": framework_comparisons,
        "public_efficacy_gate": efficacy_gate,
        "candidate_validity": candidate_validity_summary(validity_rows),
        "hidden_model_calls_allowed": False,
        "automatic_retry": False,
    }


def analyze_hidden(*, root: Path, snapshot: Path) -> dict[str, Any]:
    hidden = root.expanduser().resolve()
    plan = _load(hidden / "HIDDEN_CONFIRMATORY_PLAN.json")
    audit = _load(hidden / "HIDDEN_EXECUTION_AUDIT.json")
    build = _load(snapshot.expanduser().resolve() / "build_manifest.json")
    source = Path(str(plan.get("source_public_root"))).expanduser().resolve()
    execution = _load(source / "execution_manifest.json")
    arms, frameworks, replicates, rounds = _design(execution)
    expected_count = len(arms) * len(frameworks) * len(replicates)
    if plan.get("task_id") != TASK_ID or build.get("task_id") != TASK_ID:
        raise ValueError("Glass V9 hidden task mismatch")
    if plan.get("round_budget") != rounds:
        raise ValueError("Glass V9 hidden round budget mismatch")
    if audit.get("status") != "complete" or audit.get("model_calls") != 0:
        raise ValueError("Glass V9 hidden execution is not zero-model-call complete")
    if plan.get("row_count") != expected_count or audit.get("row_count") != expected_count:
        raise ValueError("Glass V9 hidden row count mismatch")

    evaluator_hash = str(plan.get("evaluator_sha256") or "")
    hidden_rows = int(execution["hidden_row_count"])
    rows: list[dict[str, Any]] = []
    validity_rows: list[dict[str, Any]] = []
    for frozen in plan.get("rows", []):
        framework = str(frozen.get("framework"))
        arm = str(frozen.get("arm"))
        replicate = str(frozen.get("replicate_id"))
        metrics = _load(
            hidden
            / "results"
            / framework
            / arm
            / f"replicate-{replicate}"
            / "metrics.json"
        )
        if not (
            metrics.get("status") == "ok"
            and metrics.get("submission_valid") is True
            and metrics.get("split") == "hidden"
            and metrics.get("row_count") == hidden_rows
            and metrics.get("evaluator_sha256") == evaluator_hash
            and _finite(metrics.get("roc_auc"))
        ):
            raise ValueError(f"invalid Glass V9 hidden metrics: {framework}:{arm}:{replicate}")
        rows.append(
            {
                "framework": framework,
                "arm": arm,
                "replicate_id": replicate,
                "roc_auc": float(metrics["roc_auc"]),
                "method_sha256": frozen.get("method_sha256"),
            }
        )
        validity_rows.append(
            {
                "framework": framework,
                "arm": arm,
                "candidate_valid": frozen.get("candidate_valid") is not False,
            }
        )
    comparisons = paired_arm_comparisons(
        rows,
        treatment="LITERATURE_PRIOR",
        controls=tuple(arm for arm in arms if arm != "LITERATURE_PRIOR"),
        metric_field="roc_auc",
        metric_direction="increase",
    )
    return {
        "contract_version": "egab.matbench_glass_v9_hidden.v1",
        "status": "complete",
        "task_id": TASK_ID,
        "frameworks": frameworks,
        "arms": arms,
        "replicate_ids": replicates,
        "round_budget": rounds,
        "rows": rows,
        "arm_summary": _summary(rows, arms),
        "literature_paired_comparisons": comparisons,
        "candidate_validity": candidate_validity_summary(validity_rows),
        "model_calls_during_hidden_evaluation": 0,
        "automatic_retry": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("public", "hidden"), required=True)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args(argv)
    if args.pilot and args.phase != "public":
        raise ValueError("pilot mode is public-only")
    if args.phase == "public":
        report = analyze_public(args.root, pilot=args.pilot)
        output = args.root / (
            "PUBLIC_PILOT_ANALYSIS.json" if args.pilot else "PUBLIC_GATE_ANALYSIS.json"
        )
    else:
        if args.snapshot is None:
            raise ValueError("--snapshot is required for hidden analysis")
        report = analyze_hidden(root=args.root, snapshot=args.snapshot)
        output = args.root / "HIDDEN_RESULT.json"
    atomic_write_json(output, report)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
