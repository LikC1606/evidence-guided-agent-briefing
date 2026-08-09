#!/usr/bin/env python3
"""Plan matched-pair sample size for the structured-prior comparison."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import write_json
    from scripts.prior_statistics import load_paired_rows, summarize_paired_rows
except ModuleNotFoundError:
    from prior_protocol import write_json
    from prior_statistics import load_paired_rows, summarize_paired_rows


POWER_VERSION = "egab.prior_power_plan.v1"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plan matched pairs using n ~= 7.84 / d^2 and optional pilot variance diagnostics."
    )
    parser.add_argument("--pilot-deltas", type=Path)
    parser.add_argument("--design-effect-size", type=float, default=0.4)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--power", type=float, default=0.8)
    parser.add_argument("--target-min-pairs", type=int, default=48)
    parser.add_argument("--target-max-pairs", type=int, default=64)
    parser.add_argument("--min-tasks", type=int, default=6)
    parser.add_argument("--practical-effect", type=float, required=True)
    parser.add_argument("--harm-threshold", type=float, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def rough_constant(alpha: float, power: float) -> float:
    if abs(alpha - 0.05) < 1e-12 and abs(power - 0.8) < 1e-12:
        return 7.84
    from statistics import NormalDist

    z_alpha = NormalDist().inv_cdf(1 - alpha / 2)
    z_power = NormalDist().inv_cdf(power)
    return (z_alpha + z_power) ** 2


def required_pairs(effect_size: float, constant: float) -> int:
    return math.ceil(constant / (effect_size**2) - 1e-12)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def render_markdown(payload: dict[str, Any]) -> str:
    recommendation = payload["recommendation"]
    lines = [
        "# Structured-Prior Power Plan",
        "",
        f"Design effect size: {payload['design']['standardized_effect_size']}.",
        f"Formula-only matched pairs: {recommendation['formula_pairs']}.",
        f"Recommended matched pairs: {recommendation['recommended_pairs']} across at least {recommendation['minimum_tasks']} tasks.",
        "",
        "The pilot may estimate variance, task heterogeneity, and within-task seed",
        "correlation. It must not select confirmatory tasks or rewrite prior cards.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not 0 < args.alpha < 1:
        return fail("--alpha must be in (0, 1)")
    if not 0 < args.power < 1:
        return fail("--power must be in (0, 1)")
    if args.design_effect_size <= 0:
        return fail("--design-effect-size must be positive")
    if args.target_min_pairs < 2 or args.target_max_pairs < args.target_min_pairs:
        return fail("target pair bounds are invalid")
    if args.min_tasks < 2:
        return fail("--min-tasks must be at least 2")
    if args.practical_effect < 0 or args.harm_threshold < 0:
        return fail("practical effect and harm threshold must be non-negative")
    output = args.output.expanduser().resolve() if args.output else None
    if output and not args.overwrite:
        existing = [path for path in [output, output.with_suffix(".md")] if path.exists()]
        if existing:
            return fail("output exists; pass --overwrite to replace it: " + ", ".join(map(str, existing)))
    try:
        constant = rough_constant(args.alpha, args.power)
        formula_pairs = required_pairs(args.design_effect_size, constant)
        recommended_pairs = max(args.target_min_pairs, formula_pairs)
        pilot_summary = summarize_paired_rows(load_paired_rows(args.pilot_deltas)) if args.pilot_deltas else None
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return fail(str(exc))
    minimum_detectable_raw_effect = None
    if pilot_summary and pilot_summary["paired_sd"] is not None:
        minimum_detectable_raw_effect = round(
            math.sqrt(constant / recommended_pairs) * float(pilot_summary["paired_sd"]),
            6,
        )
    warnings: list[str] = []
    if recommended_pairs > args.target_max_pairs:
        warnings.append(
            "The formula exceeds the 48-64 target band; increase resources or pre-register a smaller claim."
        )
    if pilot_summary and pilot_summary["task_count"] < args.min_tasks:
        warnings.append("Pilot task coverage is below the confirmatory minimum; heterogeneity is weakly estimated.")
    if pilot_summary and pilot_summary["pair_count"] < 6:
        warnings.append("Pilot has fewer than six pairs; variance and correlation estimates are unstable.")
    payload = {
        "contract_version": POWER_VERSION,
        "status": "ok",
        "estimand": "STRUCTURED_PRIOR - FREE_TEXT on pre-registered DRIY@h",
        "design": {
            "alpha_two_sided": args.alpha,
            "power": args.power,
            "standardized_effect_size": args.design_effect_size,
            "rough_formula": "n_pairs ~= constant / d^2",
            "constant": round(constant, 6),
            "practical_effect": args.practical_effect,
            "harm_threshold": args.harm_threshold,
        },
        "reference_table": [
            {"standardized_effect_size": effect, "required_pairs": required_pairs(effect, constant)}
            for effect in [0.5, 0.4, 0.3]
        ],
        "pilot_summary": pilot_summary,
        "recommendation": {
            "formula_pairs": formula_pairs,
            "recommended_pairs": recommended_pairs,
            "target_band": [args.target_min_pairs, args.target_max_pairs],
            "minimum_tasks": args.min_tasks,
            "pairs_per_task_if_balanced": math.ceil(recommended_pairs / args.min_tasks),
            "minimum_detectable_raw_effect_using_pilot_sd": minimum_detectable_raw_effect,
        },
        "warnings": warnings,
        "guardrails": {
            "pilot_use": "Estimate paired variance, task heterogeneity, and within-task seed correlation only.",
            "forbidden_adaptation": [
                "Do not select confirmatory tasks from pilot endpoint performance.",
                "Do not rewrite prior cards from current-ablation outcomes.",
                "Do not change the primary metric after observing pilot deltas.",
            ],
        },
    }
    if output:
        write_json(output, payload)
        markdown = output.with_suffix(".md")
        markdown.write_text(render_markdown(payload), encoding="utf-8")
    print(json.dumps({**payload, "output": str(output) if output else None}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
