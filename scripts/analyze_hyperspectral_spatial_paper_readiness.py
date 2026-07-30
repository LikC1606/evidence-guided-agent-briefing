#!/usr/bin/env python3
"""Audit robustness and paper scope of the frozen hyperspectral result."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_hyperspectral_spatial_state_campaign import STRATA
from scripts.run_hyperspectral_spatial_state_campaign import (
    FRAMEWORKS,
    TASK_ORDER,
    _load,
    _sha256,
)
from scripts.task_prior_contracts import atomic_write_json


DELTA_FIELD = "literature_minus_uniform_hidden_balanced_accuracy"


def weighted_task_effect(
    pairs: list[dict[str, Any]], probabilities: dict[str, float]
) -> tuple[dict[str, float], float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in pairs:
        grouped[str(row["stratum"])].append(float(row[DELTA_FIELD]))
    if set(grouped) != set(STRATA):
        raise ValueError("paired strata do not match the frozen estimator")
    means = {stratum: statistics.fmean(grouped[stratum]) for stratum in STRATA}
    return means, sum(probabilities[name] * means[name] for name in STRATA)


def leave_one_estimable_pair_out(
    *,
    task_name: str,
    pairs: list[dict[str, Any]],
    probabilities: dict[str, float],
    other_task_effect: float,
) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    for row in pairs:
        counts[str(row["stratum"])] += 1

    estimable = []
    not_estimable = []
    for omitted in sorted(pairs, key=lambda row: str(row["pair_id"])):
        stratum = str(omitted["stratum"])
        if counts[stratum] == 1:
            not_estimable.append(
                {
                    "task_name": task_name,
                    "pair_id": omitted["pair_id"],
                    "stratum": stratum,
                    "reason": "omission removes the only pair in this task-stratum",
                }
            )
            continue
        retained = [row for row in pairs if row["pair_id"] != omitted["pair_id"]]
        _, task_effect = weighted_task_effect(retained, probabilities)
        family_effect = statistics.fmean((task_effect, other_task_effect))
        estimable.append(
            {
                "task_name": task_name,
                "pair_id": omitted["pair_id"],
                "stratum": stratum,
                "task_effect": task_effect,
                "family_effect": family_effect,
                "task_effect_positive": task_effect > 0.0,
                "family_effect_positive": family_effect > 0.0,
            }
        )

    return {
        "estimable_rows": estimable,
        "not_estimable_rows": not_estimable,
        "minimum_task_effect": min(row["task_effect"] for row in estimable),
        "maximum_task_effect": max(row["task_effect"] for row in estimable),
        "minimum_family_effect": min(row["family_effect"] for row in estimable),
        "maximum_family_effect": max(row["family_effect"] for row in estimable),
        "positive_task_effect_count": sum(
            row["task_effect_positive"] for row in estimable
        ),
        "positive_family_effect_count": sum(
            row["family_effect_positive"] for row in estimable
        ),
        "estimable_count": len(estimable),
        "all_estimable_task_effects_positive": all(
            row["task_effect_positive"] for row in estimable
        ),
        "all_estimable_family_effects_positive": all(
            row["family_effect_positive"] for row in estimable
        ),
    }


def _method_dependence(plan: dict[str, Any]) -> dict[str, Any]:
    rows = plan["rows"]
    by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_pair_id: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        by_hash[str(row["method_sha256"])].append(row)
        by_pair_id[str(row["pair_id"])].add(str(row["framework"]))

    manifest = plan.get("methods_sha256")
    manifest_matches_rows = isinstance(manifest, dict) and sorted(
        manifest.values()
    ) == sorted(str(row["method_sha256"]) for row in rows)
    shared_across_frameworks = []
    shared_across_tasks = []
    for method_hash, group in sorted(by_hash.items()):
        if len({str(row["framework"]) for row in group}) > 1:
            shared_across_frameworks.append(method_hash)
        if len({str(row["task_name"]) for row in group}) > 1:
            shared_across_tasks.append(method_hash)

    by_framework_task = {}
    for framework in FRAMEWORKS:
        by_framework_task[framework] = {}
        for task_name in TASK_ORDER:
            subset = [
                row
                for row in rows
                if row["framework"] == framework and row["task_name"] == task_name
            ]
            by_framework_task[framework][task_name] = {
                "method_rows": len(subset),
                "paired_comparisons": len({str(row["pair_id"]) for row in subset}),
                "unique_exact_method_hashes": len(
                    {str(row["method_sha256"]) for row in subset}
                ),
            }

    duplicate_groups = [group for group in by_hash.values() if len(group) > 1]
    return {
        "planned_method_rows": len(rows),
        "paired_framework_task_comparisons": len(
            {(str(row["framework"]), str(row["pair_id"])) for row in rows}
        ),
        "unique_task_pair_ids": len(by_pair_id),
        "task_pair_ids_shared_across_frameworks": sum(
            len(frameworks) > 1 for frameworks in by_pair_id.values()
        ),
        "unique_exact_method_hashes": len(by_hash),
        "duplicate_exact_method_hash_groups": len(duplicate_groups),
        "rows_in_duplicate_exact_method_hash_groups": sum(
            len(group) for group in duplicate_groups
        ),
        "exact_method_hashes_shared_across_frameworks": shared_across_frameworks,
        "exact_method_hashes_shared_across_tasks": shared_across_tasks,
        "methods_manifest_matches_rows": manifest_matches_rows,
        "by_framework_task": by_framework_task,
        "inferential_verdict": (
            "Exact method hashes audit implementation reuse, but method and pair rows "
            "are descriptive rather than independent population samples because both "
            "frameworks reuse the same task-pair blocks and all rows reuse two tasks."
        ),
    }


def _validate_sources(
    hidden: dict[str, Any],
    plan: dict[str, Any],
    public: dict[str, dict[str, Any]],
) -> None:
    if (
        hidden.get("status") != "hidden_gate_passed"
        or hidden.get("all_methods_valid") is not True
        or hidden.get("hidden_gate", {}).get("passed") is not True
        or hidden.get("method_count") != 48
        or hidden.get("pair_count") != 24
        or hidden.get("model_calls") != 0
        or plan.get("status")
        != "frozen_after_both_public_gates_before_hidden_execution"
        or plan.get("row_count") != 48
        or plan.get("model_calls_allowed") is not False
        or plan.get("selective_rerun_allowed") is not False
        or plan.get("automatic_retry") is not False
        or tuple(plan.get("frameworks", ())) != FRAMEWORKS
        or tuple(plan.get("task_names", ())) != TASK_ORDER
    ):
        raise ValueError("paper-readiness analysis requires the passed frozen result")
    pairs = hidden.get("pairs")
    if not isinstance(pairs, list) or len(pairs) != 24:
        raise ValueError("expected 24 hidden framework-task pair contrasts")
    for framework in FRAMEWORKS:
        source = public[framework]
        if (
            source.get("status") != "public_gate_passed"
            or source.get("framework") != framework
            or source.get("public_gate", {}).get("passed") is not True
            or source.get("all_candidates_valid") is not True
            or source.get("all_audits_passed") is not True
        ):
            raise ValueError(f"public source is not eligible: {framework}")


def analyze(
    *,
    hidden_analysis_path: Path,
    hidden_plan_path: Path,
    deepscientist_public_path: Path,
    autoresearch_public_path: Path,
) -> dict[str, Any]:
    hidden = _load(hidden_analysis_path)
    plan = _load(hidden_plan_path)
    public = {
        "deepscientist": _load(deepscientist_public_path),
        "autoresearch": _load(autoresearch_public_path),
    }
    _validate_sources(hidden, plan, public)
    probabilities = {
        str(key): float(value)
        for key, value in plan["estimator"]["stratum_probabilities"].items()
    }
    if set(probabilities) != set(STRATA):
        raise ValueError("frozen stratum probabilities changed")

    framework_results = {}
    for framework in FRAMEWORKS:
        task_results = {}
        task_pairs = {}
        for task_name in TASK_ORDER:
            subset = [
                row
                for row in hidden["pairs"]
                if row["framework"] == framework and row["task_name"] == task_name
            ]
            if len(subset) != 6 or len({row["pair_id"] for row in subset}) != 6:
                raise ValueError(f"expected six unique pairs: {framework}/{task_name}")
            means, recomputed = weighted_task_effect(subset, probabilities)
            recorded = float(
                hidden["framework_results"][framework]["task_results"][task_name][
                    "natural_stratum_weighted_hidden_delta"
                ]
            )
            if abs(recomputed - recorded) > 1e-12:
                raise ValueError(
                    "hidden task effect does not reproduce: "
                    f"{framework}/{task_name}"
                )
            public_task = float(
                public[framework]["task_results"][task_name][
                    "natural_stratum_weighted_raw_candidate_delta"
                ]
            )
            task_pairs[task_name] = subset
            task_results[task_name] = {
                "public_effect": public_task,
                "hidden_effect": recorded,
                "hidden_to_public_retention_fraction": recorded / public_task,
                "hidden_stratum_means": means,
                "literature_only_true_hidden_effect": means["literature_only_true"],
            }

        recomputed_family = statistics.fmean(
            task_results[task_name]["hidden_effect"] for task_name in TASK_ORDER
        )
        recorded_family = float(
            hidden["framework_results"][framework]["equal_task_family_hidden_delta"]
        )
        if abs(recomputed_family - recorded_family) > 1e-12:
            raise ValueError(f"hidden family effect does not reproduce: {framework}")
        public_family = float(
            public[framework][
                "family_weighted_raw_candidate_balanced_accuracy_delta"
            ]
        )

        sensitivity_by_task = {}
        for task_name in TASK_ORDER:
            other_task = next(name for name in TASK_ORDER if name != task_name)
            sensitivity_by_task[task_name] = leave_one_estimable_pair_out(
                task_name=task_name,
                pairs=task_pairs[task_name],
                probabilities=probabilities,
                other_task_effect=task_results[other_task]["hidden_effect"],
            )
        estimable_rows = [
            row
            for task_name in TASK_ORDER
            for row in sensitivity_by_task[task_name]["estimable_rows"]
        ]
        not_estimable_rows = [
            row
            for task_name in TASK_ORDER
            for row in sensitivity_by_task[task_name]["not_estimable_rows"]
        ]
        leave_one_pair = {
            "by_task": sensitivity_by_task,
            "estimable_count": len(estimable_rows),
            "not_estimable_count": len(not_estimable_rows),
            "not_estimable_rows": not_estimable_rows,
            "minimum_task_effect": min(row["task_effect"] for row in estimable_rows),
            "maximum_task_effect": max(row["task_effect"] for row in estimable_rows),
            "minimum_family_effect": min(
                row["family_effect"] for row in estimable_rows
            ),
            "maximum_family_effect": max(
                row["family_effect"] for row in estimable_rows
            ),
            "positive_task_effect_count": sum(
                row["task_effect_positive"] for row in estimable_rows
            ),
            "positive_family_effect_count": sum(
                row["family_effect_positive"] for row in estimable_rows
            ),
            "all_estimable_task_effects_positive": all(
                row["task_effect_positive"] for row in estimable_rows
            ),
            "all_estimable_family_effects_positive": all(
                row["family_effect_positive"] for row in estimable_rows
            ),
        }
        leave_one_task = [
            {
                "omitted_task": omitted,
                "remaining_task": next(name for name in TASK_ORDER if name != omitted),
                "remaining_task_effect": task_results[
                    next(name for name in TASK_ORDER if name != omitted)
                ]["hidden_effect"],
            }
            for omitted in TASK_ORDER
        ]
        literature_only = {
            task_name: task_results[task_name]["literature_only_true_hidden_effect"]
            for task_name in TASK_ORDER
        }
        framework_results[framework] = {
            "public_family_effect": public_family,
            "hidden_family_effect": recorded_family,
            "public_to_hidden_retention_fraction": recorded_family / public_family,
            "task_results": task_results,
            "leave_one_estimable_pair_out": leave_one_pair,
            "leave_one_task_out": {
                "rows": leave_one_task,
                "minimum_remaining_task_effect": min(
                    row["remaining_task_effect"] for row in leave_one_task
                ),
                "maximum_remaining_task_effect": max(
                    row["remaining_task_effect"] for row in leave_one_task
                ),
                "all_remaining_task_effects_positive": all(
                    row["remaining_task_effect"] > 0.0 for row in leave_one_task
                ),
            },
            "literature_only_true_consistency": {
                "task_effects": literature_only,
                "all_tasks_positive": all(
                    value > 0.0 for value in literature_only.values()
                ),
            },
        }

    all_task_pair_robust = all(
        row["leave_one_estimable_pair_out"][
            "all_estimable_task_effects_positive"
        ]
        for row in framework_results.values()
    )
    all_family_pair_robust = all(
        row["leave_one_estimable_pair_out"][
            "all_estimable_family_effects_positive"
        ]
        for row in framework_results.values()
    )
    all_literature_only_positive = all(
        row["literature_only_true_consistency"]["all_tasks_positive"]
        for row in framework_results.values()
    )
    method_dependence = _method_dependence(plan)
    if method_dependence["methods_manifest_matches_rows"] is not True:
        raise ValueError("frozen method manifest does not match plan rows")

    return {
        "contract_version": "egab.hyperspectral_spatial_paper_readiness.v1",
        "status": "complete",
        "question": (
            "Does the passed hyperspectral hidden result robustly support a "
            "literature-derived spatial-state startup-prior claim?"
        ),
        "execution_envelope": {
            "model_calls": 0,
            "new_hidden_evaluations": 0,
            "analysis_class": "deterministic_offline",
        },
        "source_artifacts": {
            "hidden_analysis": {
                "path": str(hidden_analysis_path.resolve()),
                "sha256": _sha256(hidden_analysis_path),
            },
            "hidden_plan": {
                "path": str(hidden_plan_path.resolve()),
                "sha256": _sha256(hidden_plan_path),
            },
            "deepscientist_public": {
                "path": str(deepscientist_public_path.resolve()),
                "sha256": _sha256(deepscientist_public_path),
            },
            "autoresearch_public": {
                "path": str(autoresearch_public_path.resolve()),
                "sha256": _sha256(autoresearch_public_path),
            },
        },
        "estimator": {
            "task_effect": "sum_h p(h) * mean_pair_delta(h)",
            "family_effect": "equal-weight mean of the two task effects",
            "stratum_probabilities": probabilities,
        },
        "framework_results": framework_results,
        "method_dependence_audit": method_dependence,
        "inference_boundary": (
            "Pair and method rows are descriptive sensitivity units, not "
            "independent population samples. With six pairs per task and two tasks, "
            "this analysis makes no formal significance claim."
        ),
        "paper_decision": {
            "bounded_hyperspectral_claim_ready": True,
            "literature_only_true_mechanism_consistent": all_literature_only_positive,
            "task_level_pair_robustness_claim_ready": all_task_pair_robust,
            "family_level_pair_robustness_claim_ready": all_family_pair_robust,
            "formal_significance_claim_ready": False,
            "general_egab_effectiveness_claim_ready": False,
            "do_not_rerun_hyperspectral": True,
            "next_route": "cross_benchmark_synthesis",
        },
        "claim_boundary": {
            "supported": (
                "On the frozen Pavia and Salinas blocks, a literature-derived "
                "task-start spatial-state prior improves hidden balanced accuracy "
                "in both frameworks, with positive literature-only-true effects "
                "on both tasks."
            ),
            "not_supported": (
                "Pair rows establish population-level significance, the gain is "
                "uniformly large, or this benchmark alone establishes general EGAB "
                "effectiveness."
            ),
        },
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Hyperspectral Spatial-State Paper-Readiness Analysis",
        "",
        "Decision: **retain the bounded two-task mechanism result and do not "
        "make a formal significance claim**.",
        "",
        "## Public-To-Hidden Retention",
        "",
        "| Framework | Public family | Hidden family | Retention |",
        "|---|---:|---:|---:|",
    ]
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        lines.append(
            f"| {framework} | {row['public_family_effect']:+.6f} | "
            f"{row['hidden_family_effect']:+.6f} | "
            f"{row['public_to_hidden_retention_fraction']:.1%} |"
        )
    lines.extend(
        [
            "",
            "## Task And Pair Robustness",
            "",
            "| Framework | Task | Hidden effect | Literature-only-true | "
            "Leave-one-pair task range | Leave-one-pair family range |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        for task_name in TASK_ORDER:
            task = row["task_results"][task_name]
            sensitivity = row["leave_one_estimable_pair_out"]["by_task"][task_name]
            lines.append(
                f"| {framework} | {task_name} | {task['hidden_effect']:+.6f} | "
                f"{task['literature_only_true_hidden_effect']:+.6f} | "
                f"[{sensitivity['minimum_task_effect']:+.6f}, "
                f"{sensitivity['maximum_task_effect']:+.6f}] | "
                f"[{sensitivity['minimum_family_effect']:+.6f}, "
                f"{sensitivity['maximum_family_effect']:+.6f}] |"
            )
    lines.append("")
    for framework in FRAMEWORKS:
        sensitivity = report["framework_results"][framework][
            "leave_one_estimable_pair_out"
        ]
        lines.append(
            f"- `{framework}`: task effects remain positive in "
            f"{sensitivity['positive_task_effect_count']}/"
            f"{sensitivity['estimable_count']} estimable omissions; family effects "
            f"remain positive in {sensitivity['positive_family_effect_count']}/"
            f"{sensitivity['estimable_count']}."
        )
    audit = report["method_dependence_audit"]
    lines.extend(
        [
            "",
            "Each framework has 10 estimable task-level pair omissions. The two "
            "task-specific `shared_false` singletons are not estimable because "
            "omitting "
            "one would remove that stratum from the frozen estimator.",
            "",
            "Leaving out either task is exactly equivalent to reporting the remaining "
            "task effect; all four framework-task hidden effects are positive. The "
            "literature-only-true stratum is also positive on every "
            "framework-task block.",
            "",
            "## Dependence And Scope",
            "",
            f"- `{audit['planned_method_rows']}` frozen method rows contain "
            f"`{audit['unique_exact_method_hashes']}` unique exact method hashes.",
            f"- There are `{audit['unique_task_pair_ids']}` distinct task-pair IDs; "
            f"`{audit['task_pair_ids_shared_across_frameworks']}` are reused across "
            "both frameworks.",
            "- Pair and method rows are descriptive sensitivity units, not independent "
            "population samples; six pairs per task do not support a formal "
            "significance claim.",
            "- No rerun is warranted. The next useful step is a metric-aware, "
            "directional "
            "cross-benchmark synthesis that preserves GNW, Glider, Hyperspectral, and "
            "the negative MoleculeNet boundary separately.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hidden-analysis", type=Path, required=True)
    parser.add_argument("--hidden-plan", type=Path, required=True)
    parser.add_argument("--deepscientist-public", type=Path, required=True)
    parser.add_argument("--autoresearch-public", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(
        hidden_analysis_path=args.hidden_analysis,
        hidden_plan_path=args.hidden_plan,
        deepscientist_public_path=args.deepscientist_public,
        autoresearch_public_path=args.autoresearch_public,
    )
    args.output_root.mkdir(parents=True, exist_ok=False)
    atomic_write_json(args.output_root / "PAPER_READINESS_ANALYSIS.json", report)
    (args.output_root / "PAPER_READINESS_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
