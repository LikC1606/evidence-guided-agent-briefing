#!/usr/bin/env python3
"""Audit robustness and paper scope of the frozen glider hidden result."""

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

from scripts.freeze_run_glider_dynamics_hidden import FRAMEWORKS, STRATA, _load, _sha256
from scripts.task_prior_contracts import atomic_write_json


def weighted_effect(
    pairs: list[dict[str, Any]], probabilities: dict[str, float]
) -> tuple[dict[str, float], float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in pairs:
        grouped[str(row["stratum"])].append(float(row["delta_mean_nmse"]))
    if set(grouped) != set(STRATA):
        raise ValueError("paired strata do not match the frozen estimator")
    means = {
        stratum: statistics.fmean(grouped[stratum]) for stratum in STRATA
    }
    return means, sum(probabilities[name] * means[name] for name in STRATA)


def leave_one_estimable_pair_out(
    pairs: list[dict[str, Any]], probabilities: dict[str, float]
) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    for row in pairs:
        counts[str(row["stratum"])] += 1
    estimable = []
    not_estimable = []
    for omitted in sorted(pairs, key=lambda row: int(row["replicate_id"])):
        if counts[str(omitted["stratum"])] == 1:
            not_estimable.append(
                {
                    "pair_id": omitted["pair_id"],
                    "replicate_id": omitted["replicate_id"],
                    "stratum": omitted["stratum"],
                    "reason": "omission removes the only pair in this frozen stratum",
                }
            )
            continue
        retained = [row for row in pairs if row["pair_id"] != omitted["pair_id"]]
        _, effect = weighted_effect(retained, probabilities)
        estimable.append(
            {
                "pair_id": omitted["pair_id"],
                "replicate_id": omitted["replicate_id"],
                "stratum": omitted["stratum"],
                "effect": effect,
                "positive": effect > 0.0,
            }
        )
    return {
        "estimable_rows": estimable,
        "not_estimable_rows": not_estimable,
        "minimum_effect": min(row["effect"] for row in estimable),
        "maximum_effect": max(row["effect"] for row in estimable),
        "positive_count": sum(row["positive"] for row in estimable),
        "estimable_count": len(estimable),
        "all_estimable_positive": all(row["positive"] for row in estimable),
    }


def _public_effect(framework: str, payload: dict[str, Any]) -> tuple[float, float]:
    if framework == "deepscientist":
        surface = payload.get("metric_surface")
        if not isinstance(surface, dict):
            raise ValueError("DeepScientist corrected metric surface is missing")
    else:
        surface = payload
    return (
        float(
            surface[
                "weighted_literature_minus_uniform_system_utility_nmse_improvement"
            ]
        ),
        float(
            surface[
                "discordant_literature_minus_uniform_system_utility_nmse_improvement"
            ]
        ),
    )


def _method_dependence(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_hash[str(row["method_sha256"])].append(row)
    by_framework = {}
    for framework in FRAMEWORKS:
        subset = [row for row in rows if row["framework"] == framework]
        pair_methods: dict[str, set[str]] = defaultdict(set)
        for row in subset:
            pair_methods[str(row["pair_id"])].add(str(row["method_sha256"]))
        by_framework[framework] = {
            "method_rows": len(subset),
            "unique_method_hashes": len({row["method_sha256"] for row in subset}),
            "identical_within_pair_count": sum(
                len(methods) == 1 for methods in pair_methods.values()
            ),
        }
    return {
        "method_rows": len(rows),
        "unique_method_hashes": len(by_hash),
        "duplicate_method_groups": sum(len(group) > 1 for group in by_hash.values()),
        "by_framework": by_framework,
        "inferential_verdict": (
            "Pair signs and method rows are descriptive because exact methods and "
            "the same hidden split are reused across rows."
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
    if (
        hidden.get("status") != "hidden_gate_passed"
        or hidden.get("all_methods_valid") is not True
        or plan.get("status") != "frozen_before_hidden_evaluation"
        or plan.get("row_count") != 24
    ):
        raise ValueError("paper-readiness analysis requires the passed frozen result")
    pairs = hidden.get("pairs")
    if not isinstance(pairs, list) or len(pairs) != 12:
        raise ValueError("expected 12 hidden framework-pair contrasts")
    probabilities = {
        str(key): float(value)
        for key, value in plan["estimator"]["stratum_probabilities"].items()
    }
    if set(probabilities) != set(STRATA):
        raise ValueError("frozen stratum probabilities changed")

    framework_results = {}
    for framework in FRAMEWORKS:
        subset = [row for row in pairs if row["framework"] == framework]
        means, recomputed = weighted_effect(subset, probabilities)
        recorded = float(hidden["framework_results"][framework]["primary_hidden_effect"])
        if abs(recomputed - recorded) > 1e-12:
            raise ValueError(f"hidden effect does not reproduce: {framework}")
        public_effect, public_discordant = _public_effect(framework, public[framework])
        contributions = {
            stratum: probabilities[stratum] * means[stratum] for stratum in STRATA
        }
        sensitivity = leave_one_estimable_pair_out(subset, probabilities)
        framework_results[framework] = {
            "public_effect": public_effect,
            "hidden_effect": recorded,
            "hidden_to_public_ratio": recorded / public_effect,
            "public_discordant_effect": public_discordant,
            "hidden_stratum_means": means,
            "weighted_stratum_contributions": contributions,
            "leave_one_estimable_pair_out": sensitivity,
            "pair_robustness_passed": sensitivity["all_estimable_positive"],
        }

    all_pair_robust = all(
        row["pair_robustness_passed"] for row in framework_results.values()
    )
    return {
        "contract_version": "egab.glider_dynamics_paper_readiness.v1",
        "status": "complete",
        "question": (
            "Does the passed glider hidden result robustly support a second-family "
            "sampled-state prior claim?"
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
        "framework_results": framework_results,
        "method_dependence": _method_dependence(plan["rows"]),
        "paper_decision": {
            "bounded_expected_utility_claim_ready": True,
            "second_benchmark_family_observed": True,
            "pair_robustness_claim_ready": all_pair_robust,
            "general_effectiveness_claim_ready": False,
            "do_not_rerun_glider": True,
            "next_route": "new_independent_task_blocks",
            "reason": (
                "Both preregistered framework effects are positive, but at least one "
                "estimable leave-one-pair result is non-positive. Additional evidence "
                "must come from independent tasks rather than Glider retuning or reruns."
            ),
        },
        "claim_boundary": {
            "supported": (
                "On this frozen glider task, the literature-derived startup prior has "
                "positive natural-stratum-weighted hidden utility in both frameworks."
            ),
            "not_supported": (
                "The effect is stable to individual pair removal, improves most runs, "
                "or establishes general EGAB effectiveness."
            ),
        },
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Glider Dynamics Paper-Readiness Analysis",
        "",
        "Decision: **keep the bounded expected-utility result, but do not treat Glider as pair-robust evidence**.",
        "",
        "| Framework | Public effect | Hidden effect | Leave-one-pair range | Positive slices |",
        "|---|---:|---:|---:|---:|",
    ]
    for framework in FRAMEWORKS:
        row = report["framework_results"][framework]
        sensitivity = row["leave_one_estimable_pair_out"]
        lines.append(
            f"| {framework} | {row['public_effect']:+.6f} | {row['hidden_effect']:+.6f} | "
            f"[{sensitivity['minimum_effect']:+.6f}, {sensitivity['maximum_effect']:+.6f}] | "
            f"{sensitivity['positive_count']}/{sensitivity['estimable_count']} |"
        )
    lines.extend(
        [
            "",
            "The preregistered gate remains valid and is not recomputed or changed. "
            "This sensitivity analysis only narrows the claim: Glider supports positive "
            "expected hidden utility under the frozen natural-stratum distribution, but "
            "the estimate is sensitive to individual pairs.",
            "",
            "The next evidence must use new independent task blocks. Glider must not be "
            "rerun, retuned, or used to select a revised gate.",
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
