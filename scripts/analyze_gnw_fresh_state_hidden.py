#!/usr/bin/env python3
"""Analyze the frozen fresh-GNW V2 hidden confirmatory block."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.fixed_prior_v9_statistics import exact_paired_sign_test
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "anon-directed-network-gnw-fresh-v1"
FRAMEWORKS = ("deepscientist", "autoresearch")
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
HIDDEN_CASE_IDS = ("case-v2-001", "case-v2-002", "case-v2-003")
PLAN_CONTRACT = "egab.gnw_fresh_state_hidden_plan.v2"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _quantile(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("quantile requires values")
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    fraction = position - lower
    return float(ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction)


def weighted_effect(
    pairs: Iterable[dict[str, Any]], probabilities: dict[str, float]
) -> tuple[dict[str, float], float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in pairs:
        grouped[str(row["stratum"])].append(float(row["delta_auprc"]))
    if set(grouped) != set(probabilities):
        raise ValueError("paired hidden strata do not match the frozen estimator")
    means = {
        stratum: statistics.fmean(grouped[stratum])
        for stratum in sorted(grouped)
    }
    return means, sum(probabilities[key] * means[key] for key in probabilities)


def hierarchical_bootstrap(
    pairs: list[dict[str, Any]],
    *,
    probabilities: dict[str, float],
    samples: int,
    seed: int,
) -> dict[str, Any]:
    grouped: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for row in pairs:
        grouped[str(row["framework"])][str(row["case_id"])][
            str(row["stratum"])
        ].append(float(row["delta_auprc"]))
    if set(grouped) != set(FRAMEWORKS):
        raise ValueError("bootstrap framework set changed")
    for framework in FRAMEWORKS:
        if set(grouped[framework]) != set(HIDDEN_CASE_IDS):
            raise ValueError("bootstrap hidden case set changed")
        for case_id in HIDDEN_CASE_IDS:
            if set(grouped[framework][case_id]) != set(probabilities):
                raise ValueError("bootstrap stratum set changed")

    rng = random.Random(seed)
    draws = {framework: [] for framework in FRAMEWORKS}
    pooled: list[float] = []
    cases = list(HIDDEN_CASE_IDS)
    for _ in range(samples):
        sampled_cases = [rng.choice(cases) for _ in cases]
        framework_draws: dict[str, float] = {}
        for framework in FRAMEWORKS:
            case_effects: list[float] = []
            for case_id in sampled_cases:
                stratum_means: dict[str, float] = {}
                for stratum in probabilities:
                    values = grouped[framework][case_id][stratum]
                    resampled = [rng.choice(values) for _ in values]
                    stratum_means[stratum] = statistics.fmean(resampled)
                case_effects.append(
                    sum(
                        probabilities[stratum] * stratum_means[stratum]
                        for stratum in probabilities
                    )
                )
            framework_draws[framework] = statistics.fmean(case_effects)
            draws[framework].append(framework_draws[framework])
        pooled.append(statistics.fmean(framework_draws.values()))

    return {
        "method": (
            "shared hidden-case resampling, then paired-replicate resampling "
            "within framework, case, and frozen natural stratum"
        ),
        "samples": samples,
        "seed": seed,
        "framework_ci95": {
            framework: [
                _quantile(draws[framework], 0.025),
                _quantile(draws[framework], 0.975),
            ]
            for framework in FRAMEWORKS
        },
        "pooled_equal_framework_ci95": [
            _quantile(pooled, 0.025),
            _quantile(pooled, 0.975),
        ],
        "interpretation": (
            "descriptive interval; three hidden networks and a singleton "
            "shared-false stratum do not support a broad population claim"
        ),
    }


def analyze(
    *, plan_path: Path, benchmark_root: Path, execution_root: Path
) -> dict[str, Any]:
    plan_file = plan_path.expanduser().resolve()
    benchmark = benchmark_root.expanduser().resolve()
    execution = execution_root.expanduser().resolve()
    plan = _load(plan_file)
    manifest = _load(benchmark / "HIDDEN_BENCHMARK_MANIFEST.json")
    audit = _load(execution / "HIDDEN_EXECUTION_AUDIT.json")
    if (
        plan.get("contract_version") != PLAN_CONTRACT
        or plan.get("status") != "frozen_before_hidden_generation"
        or plan.get("row_count") != 24
        or plan.get("model_calls_allowed") is not False
    ):
        raise ValueError("hidden method plan changed")
    if (
        manifest.get("method_plan_sha256") != _sha256(plan_file)
        or manifest.get("metrics_computed") is not False
        or manifest.get("methods_frozen_before_hidden_generation") is not True
    ):
        raise ValueError("hidden benchmark was not generated after method freeze")
    if (
        audit.get("status") != "complete"
        or audit.get("plan_sha256") != _sha256(plan_file)
        or audit.get("completed_row_count") != 24
        or audit.get("model_calls") != 0
        or audit.get("automatic_retry") is not False
        or audit.get("selective_rerun") is not False
        or audit.get("evaluator_sha256") != manifest.get("evaluator_sha256")
    ):
        raise ValueError("hidden execution audit is not complete and frozen")

    plan_rows = {str(row["hidden_job_id"]): row for row in plan["rows"]}
    audit_rows = {str(row["hidden_job_id"]): row for row in audit["rows"]}
    if len(plan_rows) != 24 or set(plan_rows) != set(audit_rows):
        raise ValueError("hidden plan and execution rows disagree")

    cells: list[dict[str, Any]] = []
    all_methods_valid = True
    for job_id, row in plan_rows.items():
        executed = audit_rows[job_id]
        workspace = Path(str(row["local_workspace"])).expanduser().resolve()
        if (
            _sha256(workspace / "method.py") != row["method_sha256"]
            or executed.get("method_sha256") != row["method_sha256"]
        ):
            raise ValueError(f"hidden method hash changed: {job_id}")
        metrics = _load(Path(str(executed["metrics_path"])))
        case_metrics = metrics.get("case_metrics")
        if (
            metrics.get("evaluator_sha256") != manifest["evaluator_sha256"]
            or metrics.get("split") != "hidden"
            or tuple(metrics.get("case_ids", [])) != HIDDEN_CASE_IDS
            or not isinstance(case_metrics, list)
            or len(case_metrics) != len(HIDDEN_CASE_IDS)
        ):
            raise ValueError(f"hidden metric payload changed: {job_id}")
        method_valid = metrics.get("status") == "ok"
        by_case = {str(item.get("case_id")): item for item in case_metrics}
        if set(by_case) != set(HIDDEN_CASE_IDS):
            raise ValueError(f"hidden metric case set changed: {job_id}")
        for case_id in HIDDEN_CASE_IDS:
            case = by_case[case_id]
            if not _finite(case.get("auprc")) or not _finite(case.get("auroc")):
                raise ValueError(f"non-finite hidden metric: {job_id}/{case_id}")
            case_valid = case.get("status") == "ok"
            method_valid = method_valid and case_valid
            cells.append(
                {
                    "framework": row["framework"],
                    "arm": row["arm"],
                    "replicate_id": row["replicate_id"],
                    "pair_id": row["pair_id"],
                    "stratum": row["stratum"],
                    "case_id": case_id,
                    "method_sha256": row["method_sha256"],
                    "valid": case_valid,
                    "auprc": float(case["auprc"]),
                    "auroc": float(case["auroc"]),
                }
            )
        all_methods_valid = all_methods_valid and method_valid

    grouped: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = defaultdict(
        dict
    )
    for cell in cells:
        key = (
            str(cell["framework"]),
            str(cell["pair_id"]),
            str(cell["case_id"]),
        )
        arm = str(cell["arm"])
        if arm in grouped[key]:
            raise ValueError(f"duplicate hidden paired cell: {key}/{arm}")
        grouped[key][arm] = cell
    pairs: list[dict[str, Any]] = []
    for (framework, pair_id, case_id), arm_rows in sorted(grouped.items()):
        if set(arm_rows) != set(ARMS):
            raise ValueError(f"incomplete hidden pair: {framework}/{pair_id}/{case_id}")
        uniform = arm_rows["UNIFORM_PRIOR"]
        literature = arm_rows["LITERATURE_PRIOR"]
        if uniform["stratum"] != literature["stratum"]:
            raise ValueError("hidden paired stratum mismatch")
        pairs.append(
            {
                "framework": framework,
                "pair_id": pair_id,
                "replicate_id": uniform["replicate_id"],
                "case_id": case_id,
                "stratum": uniform["stratum"],
                "uniform_auprc": uniform["auprc"],
                "literature_auprc": literature["auprc"],
                "delta_auprc": literature["auprc"] - uniform["auprc"],
                "both_valid": uniform["valid"] and literature["valid"],
            }
        )
    if len(pairs) != 36:
        raise ValueError("hidden analysis requires 36 framework-pair-case contrasts")

    probabilities = {
        str(key): float(value)
        for key, value in plan["estimator"]["stratum_probabilities"].items()
    }
    framework_results: dict[str, Any] = {}
    framework_effects: list[float] = []
    for framework in FRAMEWORKS:
        subset = [row for row in pairs if row["framework"] == framework]
        case_results: list[dict[str, Any]] = []
        for case_id in HIDDEN_CASE_IDS:
            case_pairs = [row for row in subset if row["case_id"] == case_id]
            stratum_means, effect = weighted_effect(case_pairs, probabilities)
            case_results.append(
                {
                    "case_id": case_id,
                    "natural_stratum_weighted_delta_auprc": effect,
                    "stratum_mean_delta_auprc": stratum_means,
                }
            )
        effect = statistics.fmean(
            row["natural_stratum_weighted_delta_auprc"] for row in case_results
        )
        framework_effects.append(effect)
        framework_results[framework] = {
            "primary_hidden_effect": effect,
            "case_effects": case_results,
            "method_case_sign_test": exact_paired_sign_test(
                [row["delta_auprc"] for row in subset]
            ),
            "case_effect_sign_test": exact_paired_sign_test(
                [row["natural_stratum_weighted_delta_auprc"] for row in case_results]
            ),
        }

    statistics_contract = plan["statistics"]
    bootstrap = hierarchical_bootstrap(
        pairs,
        probabilities=probabilities,
        samples=int(statistics_contract["bootstrap_samples"]),
        seed=int(statistics_contract["bootstrap_seed"]),
    )
    for framework in FRAMEWORKS:
        framework_results[framework]["hierarchical_bootstrap_ci95"] = bootstrap[
            "framework_ci95"
        ][framework]
    pooled_effect = statistics.fmean(framework_effects)
    gate_checks = {
        "deepscientist_hidden_effect_positive": framework_results["deepscientist"][
            "primary_hidden_effect"
        ]
        > 0.0,
        "autoresearch_hidden_effect_positive": framework_results["autoresearch"][
            "primary_hidden_effect"
        ]
        > 0.0,
        "all_hidden_methods_valid": all_methods_valid,
        "all_24_methods_evaluated_on_all_3_cases": len(cells) == 72,
        "zero_model_calls": audit["model_calls"] == 0,
        "no_retry_or_selective_rerun": (
            audit["automatic_retry"] is False and audit["selective_rerun"] is False
        ),
    }
    gate = {"passed": all(gate_checks.values()), "checks": gate_checks}
    return {
        "contract_version": "egab.gnw_fresh_state_hidden_analysis.v2",
        "status": "hidden_gate_passed" if gate["passed"] else "hidden_gate_failed",
        "decision": (
            "support_confirmatory_sampled_state_prior_claim"
            if gate["passed"]
            else "do_not_claim_confirmatory_hidden_success"
        ),
        "task_id": TASK_ID,
        "primary_estimand": (
            "within each framework, mean over three hidden cases of the natural-"
            "stratum weighted paired Literature-minus-Uniform AUPRC difference"
        ),
        "framework_results": framework_results,
        "pooled_equal_framework_effect": pooled_effect,
        "pooled_method_case_sign_test": exact_paired_sign_test(
            [row["delta_auprc"] for row in pairs]
        ),
        "hierarchical_bootstrap": bootstrap,
        "all_methods_valid": all_methods_valid,
        "method_count": len(plan_rows),
        "method_case_count": len(cells),
        "paired_contrast_count": len(pairs),
        "model_calls": audit["model_calls"],
        "hidden_gate": gate,
        "pairs": pairs,
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Fresh GNW Hidden Confirmatory Result",
        "",
        f"Decision: **{report['decision']}**.",
        "",
        "| Framework | Hidden effect | 95% hierarchical bootstrap interval |",
        "|---|---:|---:|",
    ]
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        lines.append(
            f"| {framework} | {row['primary_hidden_effect']:+.6f} | "
            f"`{row['hierarchical_bootstrap_ci95']}` |"
        )
    lines.extend(
        [
            "",
            f"- Equal-framework pooled effect: `{report['pooled_equal_framework_effect']:+.6f}`.",
            "- Pooled bootstrap interval: "
            f"`{report['hierarchical_bootstrap']['pooled_equal_framework_ci95']}`.",
            f"- Valid methods: `{report['method_count'] if report['all_methods_valid'] else 'not all'}/24`.",
            f"- Model calls during hidden evaluation: `{report['model_calls']}`.",
            "",
            "## Hidden Gate",
            "",
        ]
    )
    for name, passed in report["hidden_gate"]["checks"].items():
        lines.append(f"- [{'x' if passed else ' '}] `{name}`")
    lines.extend(
        [
            "",
            "The interval and sign tests are supplementary. The frozen primary gate "
            "remains positive framework-specific natural-stratum weighted effects "
            "with every method valid.",
            "",
        ]
    )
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
    atomic_write_json(args.execution_root / "HIDDEN_ANALYSIS.json", report)
    (args.execution_root / "HIDDEN_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
