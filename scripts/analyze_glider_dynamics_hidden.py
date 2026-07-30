#!/usr/bin/env python3
"""Analyze the frozen one-shot glider-dynamics hidden evaluation."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.fixed_prior_v9_statistics import exact_paired_sign_test
from scripts.freeze_run_glider_dynamics_hidden import (
    ARMS,
    AUDIT_NAME,
    EXECUTION_CONTRACT,
    FRAMEWORKS,
    LOCK_NAME,
    PLAN_CONTRACT,
    SCRIPT_PATHS,
    STRATA,
    TASK_ID,
    _load,
    _sha256,
    owner_evaluator_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


OUTPUT_NAME = "HIDDEN_ANALYSIS.json"
MARKDOWN_NAME = "HIDDEN_ANALYSIS.md"


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def weighted_effect(
    pairs: Iterable[dict[str, Any]], probabilities: dict[str, float]
) -> tuple[dict[str, float], float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in pairs:
        grouped[str(row["stratum"])].append(float(row["delta_mean_nmse"]))
    if set(grouped) != set(STRATA):
        raise ValueError("hidden paired strata are incomplete")
    means = {
        stratum: statistics.fmean(grouped[stratum]) for stratum in STRATA
    }
    return means, sum(probabilities[name] * means[name] for name in STRATA)


def hidden_gate(
    *, framework_effects: dict[str, float], all_methods_valid: bool, audit: dict[str, Any]
) -> dict[str, Any]:
    checks = {
        "deepscientist_hidden_effect_strictly_positive": (
            framework_effects.get("deepscientist", 0.0) > 0.0
        ),
        "autoresearch_hidden_effect_strictly_positive": (
            framework_effects.get("autoresearch", 0.0) > 0.0
        ),
        "all_24_methods_valid": all_methods_valid,
        "all_24_methods_evaluated_exactly_once": (
            audit.get("completed_row_count") == 24
            and audit.get("all_methods_evaluated_exactly_once") is True
        ),
        "zero_model_calls": audit.get("model_calls") == 0,
        "no_retry_or_selective_rerun": (
            audit.get("automatic_retry") is False
            and audit.get("selective_rerun") is False
        ),
    }
    return {"checks": checks, "passed": all(checks.values())}


def analyze(
    *, plan_path: Path, benchmark_root: Path, execution_root: Path
) -> dict[str, Any]:
    plan_file = plan_path.expanduser().resolve()
    benchmark = benchmark_root.expanduser().resolve()
    execution = execution_root.expanduser().resolve()
    plan = _load(plan_file)
    audit = _load(execution / AUDIT_NAME)
    lock = _load(plan_file.parent / LOCK_NAME)
    if (
        plan.get("contract_version") != PLAN_CONTRACT
        or plan.get("status") != "frozen_before_hidden_evaluation"
        or plan.get("row_count") != 24
        or plan.get("model_calls_allowed") is not False
        or plan.get("automatic_retry") is not False
        or plan.get("selective_rerun_allowed") is not False
    ):
        raise ValueError("hidden method plan changed")
    for name, path in SCRIPT_PATHS.items():
        if plan.get("script_sha256", {}).get(name) != _sha256(path):
            raise ValueError(f"hidden {name} script changed after freeze")
    evaluator_hash = owner_evaluator_sha256(benchmark / "owner_eval")
    if (
        evaluator_hash != plan.get("owner_evaluator_sha256")
        or audit.get("contract_version") != EXECUTION_CONTRACT
        or audit.get("status") != "complete"
        or audit.get("plan_sha256") != _sha256(plan_file)
        or audit.get("owner_evaluator_sha256_before") != evaluator_hash
        or audit.get("owner_evaluator_sha256_after") != evaluator_hash
        or audit.get("completed_row_count") != 24
        or len(audit.get("rows", [])) != 24
        or lock.get("status") != "complete"
        or lock.get("plan_sha256") != _sha256(plan_file)
        or Path(str(lock.get("execution_root"))).expanduser().resolve() != execution
        or lock.get("execution_audit_sha256") != _sha256(execution / AUDIT_NAME)
        or lock.get("automatic_retry") is not False
        or lock.get("selective_rerun") is not False
    ):
        raise ValueError("hidden execution audit is incomplete or changed")

    plan_rows = {str(row["hidden_job_id"]): row for row in plan["rows"]}
    audit_rows = {str(row["hidden_job_id"]): row for row in audit["rows"]}
    if len(plan_rows) != 24 or set(plan_rows) != set(audit_rows):
        raise ValueError("hidden plan and execution rows disagree")

    cells: list[dict[str, Any]] = []
    all_methods_valid = True
    for job_id, row in plan_rows.items():
        executed = audit_rows[job_id]
        workspace = Path(str(row["frozen_workspace"])).expanduser().resolve()
        if (
            _sha256(workspace / "method.py") != row["method_sha256"]
            or executed.get("method_sha256") != row["method_sha256"]
            or executed.get("evaluation_attempts") != 1
        ):
            raise ValueError(f"hidden method or attempt count changed: {job_id}")
        metrics = _load(Path(str(executed["metrics_path"])))
        valid = (
            executed.get("metrics_status") == "ok"
            and metrics.get("status") == "ok"
            and metrics.get("evaluator_sha256") == evaluator_hash
            and _finite(metrics.get("mean_nmse"))
        )
        all_methods_valid = all_methods_valid and valid
        mean_nmse = metrics.get("mean_nmse")
        if not _finite(mean_nmse):
            raise ValueError(f"non-finite hidden NMSE: {job_id}")
        cells.append(
            {
                "hidden_job_id": job_id,
                "framework": row["framework"],
                "arm": row["arm"],
                "pair_id": row["pair_id"],
                "replicate_id": row["replicate_id"],
                "stratum": row["stratum"],
                "method_sha256": row["method_sha256"],
                "valid": valid,
                "mean_nmse": float(mean_nmse),
                "solved_count": int(metrics.get("solved_count", 0)),
                "success_rate": float(metrics.get("success_rate", 0.0)),
            }
        )

    grouped: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    for cell in cells:
        key = (str(cell["framework"]), str(cell["pair_id"]))
        arm = str(cell["arm"])
        if arm in grouped[key]:
            raise ValueError(f"duplicate hidden arm: {key}/{arm}")
        grouped[key][arm] = cell
    pairs: list[dict[str, Any]] = []
    for (framework, pair_id), arm_rows in sorted(grouped.items()):
        if set(arm_rows) != set(ARMS):
            raise ValueError(f"incomplete hidden pair: {framework}/{pair_id}")
        uniform = arm_rows["UNIFORM_PRIOR"]
        literature = arm_rows["LITERATURE_PRIOR"]
        if uniform["stratum"] != literature["stratum"]:
            raise ValueError(f"hidden stratum mismatch: {framework}/{pair_id}")
        pairs.append(
            {
                "framework": framework,
                "pair_id": pair_id,
                "replicate_id": uniform["replicate_id"],
                "stratum": uniform["stratum"],
                "uniform_mean_nmse": uniform["mean_nmse"],
                "literature_mean_nmse": literature["mean_nmse"],
                "delta_mean_nmse": (
                    float(uniform["mean_nmse"]) - float(literature["mean_nmse"])
                ),
                "both_valid": uniform["valid"] and literature["valid"],
            }
        )
    if len(pairs) != 12:
        raise ValueError("hidden analysis requires 12 framework-pair contrasts")

    probabilities = {
        str(key): float(value)
        for key, value in plan["estimator"]["stratum_probabilities"].items()
    }
    framework_results: dict[str, Any] = {}
    framework_effects: dict[str, float] = {}
    for framework in FRAMEWORKS:
        subset = [row for row in pairs if row["framework"] == framework]
        means, effect = weighted_effect(subset, probabilities)
        framework_effects[framework] = effect
        signs = {
            "positive": sum(row["delta_mean_nmse"] > 0.0 for row in subset),
            "zero": sum(row["delta_mean_nmse"] == 0.0 for row in subset),
            "negative": sum(row["delta_mean_nmse"] < 0.0 for row in subset),
        }
        framework_results[framework] = {
            "primary_hidden_effect": effect,
            "stratum_mean_hidden_effects": means,
            "discordant_stratum_hidden_effect": means["literature_only_true"],
            "paired_effect_signs": signs,
            "paired_sign_test": exact_paired_sign_test(
                [row["delta_mean_nmse"] for row in subset]
            ),
        }
    gate = hidden_gate(
        framework_effects=framework_effects,
        all_methods_valid=all_methods_valid,
        audit=audit,
    )
    result = {
        "contract_version": "egab.glider_dynamics_hidden_analysis.v1",
        "status": "hidden_gate_passed" if gate["passed"] else "hidden_gate_failed",
        "decision": (
            "support_bounded_glider_hidden_claim"
            if gate["passed"]
            else "do_not_claim_glider_hidden_success"
        ),
        "task_id": TASK_ID,
        "primary_estimand": (
            "within each framework, natural-stratum weighted paired Uniform-minus-"
            "Literature hidden mean_nmse difference"
        ),
        "positive_favors": "LITERATURE_PRIOR",
        "framework_results": framework_results,
        "equal_framework_mean_hidden_effect": statistics.fmean(
            framework_effects.values()
        ),
        "all_methods_valid": all_methods_valid,
        "method_count": len(cells),
        "paired_contrast_count": len(pairs),
        "hidden_test_row_count": plan["hidden_test_row_count"],
        "model_calls": audit["model_calls"],
        "automatic_retry": audit["automatic_retry"],
        "selective_rerun": audit["selective_rerun"],
        "hidden_gate": gate,
        "inference_scope": (
            "bounded task-level confirmation on one frozen held-out split; no broad "
            "population or formal significance claim"
        ),
        "pairs": pairs,
        "cells": cells,
    }
    atomic_write_json(execution / OUTPUT_NAME, result)
    (execution / MARKDOWN_NAME).write_text(
        _markdown(result), encoding="utf-8", newline="\n"
    )
    return result


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Glider Dynamics Hidden Confirmatory Result",
        "",
        f"Decision: **{report['decision']}**.",
        "",
        "| Framework | Weighted hidden NMSE improvement | Discordant effect | Pair signs (+/0/-) |",
        "|---|---:|---:|---:|",
    ]
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        signs = row["paired_effect_signs"]
        lines.append(
            f"| {framework} | {row['primary_hidden_effect']:+.6f} | "
            f"{row['discordant_stratum_hidden_effect']:+.6f} | "
            f"{signs['positive']}/{signs['zero']}/{signs['negative']} |"
        )
    lines.extend(
        [
            "",
            "Positive improvement means Literature achieved lower hidden NMSE.",
            f"Equal-framework mean effect: `{report['equal_framework_mean_hidden_effect']:+.6f}`.",
            f"Valid methods: `{report['method_count'] if report['all_methods_valid'] else 'not all'}/24`.",
            f"Model calls during hidden evaluation: `{report['model_calls']}`.",
            "",
            "## Frozen Gate",
            "",
        ]
    )
    for name, passed in report["hidden_gate"]["checks"].items():
        lines.append(f"- [{'x' if passed else ' '}] `{name}`")
    lines.extend(["", report["inference_scope"].capitalize() + ".", ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--benchmark-root", type=Path, required=True)
    parser.add_argument("--execution-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(
        plan_path=args.plan,
        benchmark_root=args.benchmark_root,
        execution_root=args.execution_root,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
