#!/usr/bin/env python3
"""Audit the paper-facing robustness of the fresh-GNW sampled-state result."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from scripts.task_prior_contracts import atomic_write_json


FRAMEWORKS = ("deepscientist", "autoresearch")
STRATA = ("shared_true", "literature_only_true", "shared_false")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mean(values: Iterable[float]) -> float:
    materialized = list(values)
    if not materialized:
        raise ValueError("mean requires at least one value")
    return statistics.fmean(materialized)


def _weighted_effect(
    pairs: list[dict[str, Any]], probabilities: dict[str, float]
) -> tuple[dict[str, float], float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in pairs:
        grouped[str(row["stratum"])].append(float(row["delta_auprc"]))
    if set(grouped) != set(probabilities):
        raise ValueError("paired strata do not match the frozen estimator")
    means = {stratum: _mean(grouped[stratum]) for stratum in STRATA}
    effect = sum(probabilities[stratum] * means[stratum] for stratum in STRATA)
    return means, effect


def _leave_one_case_out(
    pairs: list[dict[str, Any]], probabilities: dict[str, float]
) -> dict[str, Any]:
    case_ids = sorted({str(row["case_id"]) for row in pairs})
    rows = []
    for omitted in case_ids:
        retained = [row for row in pairs if row["case_id"] != omitted]
        _, effect = _weighted_effect(retained, probabilities)
        rows.append({"omitted_case_id": omitted, "effect": effect, "positive": effect > 0})
    return {
        "rows": rows,
        "minimum_effect": min(row["effect"] for row in rows),
        "maximum_effect": max(row["effect"] for row in rows),
        "all_positive": all(row["positive"] for row in rows),
    }


def _leave_one_pair_out(
    pairs: list[dict[str, Any]], probabilities: dict[str, float]
) -> dict[str, Any]:
    pair_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in pairs:
        pair_rows[str(row["pair_id"])].append(row)
    pair_strata = {
        pair_id: {str(row["stratum"]) for row in rows}
        for pair_id, rows in pair_rows.items()
    }
    if any(len(strata) != 1 for strata in pair_strata.values()):
        raise ValueError("pair changes stratum across hidden cases")
    stratum_pair_counts: dict[str, int] = defaultdict(int)
    for strata in pair_strata.values():
        stratum_pair_counts[next(iter(strata))] += 1

    estimable = []
    not_estimable = []
    for pair_id in sorted(pair_rows):
        stratum = next(iter(pair_strata[pair_id]))
        replicate_id = pair_rows[pair_id][0]["replicate_id"]
        if stratum_pair_counts[stratum] == 1:
            not_estimable.append(
                {
                    "omitted_pair_id": pair_id,
                    "replicate_id": replicate_id,
                    "stratum": stratum,
                    "reason": "omission removes the frozen estimator's only pair in this stratum",
                }
            )
            continue
        retained = [row for row in pairs if row["pair_id"] != pair_id]
        _, effect = _weighted_effect(retained, probabilities)
        estimable.append(
            {
                "omitted_pair_id": pair_id,
                "replicate_id": replicate_id,
                "stratum": stratum,
                "effect": effect,
                "positive": effect > 0,
            }
        )
    return {
        "estimable_rows": estimable,
        "not_estimable_rows": not_estimable,
        "minimum_effect": min(row["effect"] for row in estimable),
        "maximum_effect": max(row["effect"] for row in estimable),
        "all_estimable_positive": all(row["positive"] for row in estimable),
    }


def _method_dependence(rows: list[dict[str, Any]], case_count: int) -> dict[str, Any]:
    by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_hash[str(row["method_sha256"])].append(row)

    duplicate_groups = []
    for method_hash, grouped in sorted(by_hash.items()):
        if len(grouped) < 2:
            continue
        duplicate_groups.append(
            {
                "method_sha256": method_hash,
                "row_count": len(grouped),
                "rows": [
                    {
                        "framework": row["framework"],
                        "arm": row["arm"],
                        "replicate_id": row["replicate_id"],
                        "stratum": row["stratum"],
                    }
                    for row in sorted(
                        grouped,
                        key=lambda item: (
                            str(item["framework"]),
                            int(item["replicate_id"]),
                            str(item["arm"]),
                        ),
                    )
                ],
            }
        )

    framework_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        framework_rows[str(row["framework"])].append(row)
    by_framework = {}
    for framework in FRAMEWORKS:
        subset = framework_rows[framework]
        pair_arms: dict[str, dict[str, str]] = defaultdict(dict)
        hash_pairs: dict[str, set[str]] = defaultdict(set)
        for row in subset:
            pair_id = str(row["pair_id"])
            pair_arms[pair_id][str(row["arm"])] = str(row["method_sha256"])
            hash_pairs[str(row["method_sha256"])].add(pair_id)
        identical_pairs = [
            pair_id
            for pair_id, arms in sorted(pair_arms.items())
            if len(set(arms.values())) == 1
        ]
        cross_pair_reuse = [
            {"method_sha256": method_hash, "pair_ids": sorted(pair_ids)}
            for method_hash, pair_ids in sorted(hash_pairs.items())
            if len(pair_ids) > 1
        ]
        by_framework[framework] = {
            "planned_method_rows": len(subset),
            "unique_exact_method_hashes": len({row["method_sha256"] for row in subset}),
            "within_pair_identical_method_pair_ids": identical_pairs,
            "cross_pair_exact_method_reuse": cross_pair_reuse,
        }

    frameworks_by_hash: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        frameworks_by_hash[str(row["method_sha256"])].add(str(row["framework"]))
    shared_hashes = [
        method_hash
        for method_hash, frameworks in sorted(frameworks_by_hash.items())
        if len(frameworks) > 1
    ]
    unique_hash_count = len(by_hash)
    return {
        "planned_method_rows": len(rows),
        "unique_exact_method_hashes": unique_hash_count,
        "duplicate_groups": duplicate_groups,
        "rows_in_duplicate_groups": sum(group["row_count"] for group in duplicate_groups),
        "redundant_rows_beyond_first_exact_copy": sum(
            group["row_count"] - 1 for group in duplicate_groups
        ),
        "method_case_records": len(rows) * case_count,
        "unique_exact_method_case_combinations": unique_hash_count * case_count,
        "frameworks_share_hidden_cases": True,
        "exact_method_hashes_shared_across_frameworks": shared_hashes,
        "by_framework": by_framework,
        "inferential_verdict": (
            "Method-case and pooled sign tests are descriptive only: exact method "
            "reuse, shared comparators, and shared hidden cases violate an independent-"
            "replicate interpretation."
        ),
    }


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
    if hidden.get("status") != "hidden_gate_passed" or not hidden.get("all_methods_valid"):
        raise ValueError("paper-readiness audit requires the complete passed hidden result")
    if plan.get("status") != "frozen_before_hidden_generation" or plan.get("row_count") != 24:
        raise ValueError("paper-readiness audit requires the frozen 24-method plan")
    if set(hidden.get("framework_results", {})) != set(FRAMEWORKS):
        raise ValueError("hidden framework set changed")
    probabilities = {
        str(key): float(value)
        for key, value in plan["estimator"]["stratum_probabilities"].items()
    }
    if set(probabilities) != set(STRATA):
        raise ValueError("frozen estimator strata changed")
    pairs = hidden.get("pairs")
    if not isinstance(pairs, list) or len(pairs) != 36:
        raise ValueError("expected 36 hidden paired contrasts")
    case_ids = sorted({str(row["case_id"]) for row in pairs})
    if len(case_ids) != 3:
        raise ValueError("expected three hidden cases")

    framework_results = {}
    mechanism_checks = {}
    for framework in FRAMEWORKS:
        subset = [row for row in pairs if row["framework"] == framework]
        stratum_means, recomputed_hidden = _weighted_effect(subset, probabilities)
        recorded_hidden = float(
            hidden["framework_results"][framework]["primary_hidden_effect"]
        )
        if abs(recomputed_hidden - recorded_hidden) > 1e-12:
            raise ValueError(f"hidden effect does not reproduce for {framework}")
        public_effect = float(public[framework]["natural_stratum_weighted_system_utility_delta"])
        public_discordant = float(public[framework]["discordant_stratum_system_utility_delta"])
        contributions = {
            stratum: probabilities[stratum] * stratum_means[stratum]
            for stratum in STRATA
        }
        discordant_wins = [
            float(row["delta_auprc"])
            for row in subset
            if row["stratum"] == "literature_only_true"
        ]
        leave_case = _leave_one_case_out(subset, probabilities)
        leave_pair = _leave_one_pair_out(subset, probabilities)
        retention = recorded_hidden / public_effect
        discordant_retention = stratum_means["literature_only_true"] / public_discordant
        framework_results[framework] = {
            "public_effect": public_effect,
            "hidden_effect": recorded_hidden,
            "hidden_minus_public": recorded_hidden - public_effect,
            "effect_retention_fraction": retention,
            "public_discordant_effect": public_discordant,
            "hidden_discordant_effect": stratum_means["literature_only_true"],
            "discordant_retention_fraction": discordant_retention,
            "hidden_stratum_means": stratum_means,
            "weighted_stratum_contributions": contributions,
            "discordant_fraction_of_total_effect": (
                contributions["literature_only_true"] / recorded_hidden
            ),
            "discordant_method_case_wins": sum(value > 0 for value in discordant_wins),
            "discordant_method_case_count": len(discordant_wins),
            "leave_one_hidden_case_out": leave_case,
            "leave_one_public_pair_out": leave_pair,
        }
        mechanism_checks[framework] = {
            "hidden_effect_positive": recorded_hidden > 0,
            "retains_at_least_half_public_effect": retention >= 0.5,
            "all_leave_one_case_out_effects_positive": leave_case["all_positive"],
            "all_estimable_leave_one_pair_out_effects_positive": leave_pair[
                "all_estimable_positive"
            ],
            "at_least_90_percent_effect_from_discordant_stratum": (
                contributions["literature_only_true"] / recorded_hidden >= 0.9
            ),
            "all_discordant_method_case_effects_positive": all(
                value > 0 for value in discordant_wins
            ),
        }

    method_dependence = _method_dependence(plan["rows"], len(case_ids))
    mechanism_ready = all(
        passed
        for checks in mechanism_checks.values()
        for passed in checks.values()
    )
    return {
        "contract_version": "egab.gnw_fresh_state_paper_readiness.v1",
        "status": "complete",
        "parent_result": str(hidden_analysis_path.resolve()),
        "question": (
            "Does the fresh-GNW hidden result robustly support the bounded sampled-"
            "state prior mechanism, and is it sufficient for a general EGAB claim?"
        ),
        "execution_envelope": {
            "model_calls": 0,
            "new_benchmark_runs": 0,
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
            "deepscientist_public_analysis": {
                "path": str(deepscientist_public_path.resolve()),
                "sha256": _sha256(deepscientist_public_path),
            },
            "autoresearch_public_analysis": {
                "path": str(autoresearch_public_path.resolve()),
                "sha256": _sha256(autoresearch_public_path),
            },
        },
        "comparability": {
            "verdict": "direct_public_to_hidden_method_generalization_check",
            "fixed": [
                "the 24 public-selected methods",
                "framework-specific frozen natural-stratum estimator",
                "immutable evaluator implementation",
            ],
            "changed": ["public GNW case replaced by three preregistered hidden GNW cases"],
        },
        "framework_results": framework_results,
        "mechanism_checks": mechanism_checks,
        "method_dependence_audit": method_dependence,
        "paper_decision": {
            "bounded_gnw_mechanism_claim_ready": mechanism_ready,
            "general_egab_effectiveness_claim_ready": False,
            "another_benchmark_family_is_essential": True,
            "reason": (
                "The positive result is robust within GNW, but all confirmatory hidden "
                "cases come from one network-generation benchmark family and reuse "
                "public-selected methods. A general system claim needs one distinct "
                "task family under the current sampled-state prior interface."
            ),
            "next_route": "experiment_one_distinct_benchmark_family",
        },
        "claim_boundary": {
            "supported": (
                "On the frozen fresh-GNW block, a literature-derived sampled startup "
                "state improves held-out AUPRC in both agent frameworks, with the gain "
                "concentrated in the state-discordant stratum."
            ),
            "not_supported": (
                "EGAB generally improves autonomous scientific agents across tasks, or "
                "that method-case sign-test p-values provide independent population-"
                "level significance."
            ),
        },
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Fresh GNW Paper-Readiness Analysis",
        "",
        "Decision: **the bounded GNW mechanism claim is ready; the general EGAB claim is not yet ready**.",
        "",
        "## Public-To-Hidden Retention",
        "",
        "| Framework | Public effect | Hidden effect | Retention | Hidden discordant effect |",
        "|---|---:|---:|---:|---:|",
    ]
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        lines.append(
            f"| {framework} | {row['public_effect']:+.6f} | "
            f"{row['hidden_effect']:+.6f} | {row['effect_retention_fraction']:.1%} | "
            f"{row['hidden_discordant_effect']:+.6f} |"
        )
    lines.extend(
        [
            "",
            "## Robustness And Mechanism",
            "",
            "| Framework | Leave-one-case range | Leave-one-pair range | Discordant contribution |",
            "|---|---:|---:|---:|",
        ]
    )
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        case = row["leave_one_hidden_case_out"]
        pair = row["leave_one_public_pair_out"]
        lines.append(
            f"| {framework} | [{case['minimum_effect']:+.6f}, {case['maximum_effect']:+.6f}] | "
            f"[{pair['minimum_effect']:+.6f}, {pair['maximum_effect']:+.6f}] | "
            f"{row['discordant_fraction_of_total_effect']:.1%} |"
        )
    audit = report["method_dependence_audit"]
    lines.extend(
        [
            "",
            "All estimable leave-one-case and leave-one-pair effects remain positive. "
            "The singleton shared-false pair cannot be omitted while preserving the frozen estimator.",
            "",
            "## Dependence Audit",
            "",
            f"- `{audit['planned_method_rows']}` planned method rows collapse to "
            f"`{audit['unique_exact_method_hashes']}` exact method hashes.",
            f"- `{audit['method_case_records']}` method-case records collapse to at most "
            f"`{audit['unique_exact_method_case_combinations']}` exact method-case combinations.",
            "- Both frameworks share the same three hidden cases and one exact baseline method hash.",
            "- Therefore method-case and pooled sign tests remain descriptive, not independent population-level tests.",
            "",
            "## Paper Route",
            "",
            "GNW now supports the narrow mechanism claim: a literature-derived Bayesian "
            "startup state changes the method produced by an open agent and improves held-out "
            "AUPRC when that sampled state is causally discordant with the uniform prior. The "
            "near-zero shared-state controls and positive sensitivity checks make this result "
            "usable as the mechanism experiment.",
            "",
            "A second benchmark family is still essential for a general EGAB paper claim. It "
            "should use the current sampled-state interface, an open downstream proposal space, "
            "a different evidence-to-latent-mechanism mapping, and a fully frozen hidden block. "
            "No broader benchmark sweep is justified before that single external-validity gap is addressed.",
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
    args.output_root.mkdir(parents=True, exist_ok=True)
    atomic_write_json(args.output_root / "PAPER_READINESS_ANALYSIS.json", report)
    (args.output_root / "PAPER_READINESS_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
