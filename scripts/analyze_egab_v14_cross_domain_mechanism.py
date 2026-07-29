#!/usr/bin/env python3
"""Audit V14 mechanism localization and observed token cost across four blocks."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import Any, Mapping

from scripts.task_prior_contracts import atomic_write_json


ARMS = ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
STRATA = ("shared_true", "literature_only_true", "shared_false")
SAME_STATE_STRATA = ("shared_true", "shared_false")
OUTPUT_JSON = "CROSS_DOMAIN_MECHANISM_AUDIT.json"
OUTPUT_MD = "CROSS_DOMAIN_MECHANISM_AUDIT.md"


@dataclass(frozen=True)
class BlockDefinition:
    block_id: str
    domain: str
    framework: str
    metric: str
    analysis_name: str
    contract_name: str
    startup_hash_field: str

    @property
    def candidate_delta_field(self) -> str:
        return f"candidate_{self.metric}_delta"

    @property
    def final_delta_field(self) -> str:
        return f"final_{self.metric}_delta"

    @property
    def weighted_candidate_field(self) -> str:
        return f"weighted_marginal_candidate_{self.metric}_delta"

    @property
    def weighted_final_field(self) -> str:
        return f"weighted_marginal_final_{self.metric}_delta"

    @property
    def discordant_field(self) -> str:
        return f"discordant_stratum_mean_candidate_{self.metric}_delta"


BLOCKS = (
    BlockDefinition(
        block_id="hill_autoresearch",
        domain="Hill-Valley classification",
        framework="AutoResearch",
        metric="auc",
        analysis_name="PUBLIC_CONFIRMATORY_ANALYSIS.json",
        contract_name="CONFIRMATORY_CONTRACT.json",
        startup_hash_field="open_proposal_prompt_sha256",
    ),
    BlockDefinition(
        block_id="hill_deepscientist",
        domain="Hill-Valley classification",
        framework="DeepScientist",
        metric="auc",
        analysis_name="PUBLIC_DEEPSCIENTIST_CONFIRMATORY_V2_ANALYSIS.json",
        contract_name="DEEPSCIENTIST_CONFIRMATORY_V2_CONTRACT.json",
        startup_hash_field="open_proposal_prompt_sha256",
    ),
    BlockDefinition(
        block_id="dream4_autoresearch",
        domain="DREAM4 network inference",
        framework="AutoResearch",
        metric="auprc",
        analysis_name="CONFIRMATORY_ANALYSIS.json",
        contract_name="CONFIRMATORY_CONTRACT.json",
        startup_hash_field="open_proposal_prompt_sha256",
    ),
    BlockDefinition(
        block_id="dream4_deepscientist",
        domain="DREAM4 network inference",
        framework="DeepScientist",
        metric="auprc",
        analysis_name="DEEPSCIENTIST_CONFIRMATORY_V3_ANALYSIS.json",
        contract_name="DEEPSCIENTIST_CONFIRMATORY_V3_CONTRACT.json",
        startup_hash_field="startup_evidence_packet_sha256",
    ),
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object, *, label: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"finite value required for {label}")
    return number


def _mean(values: list[float], *, label: str) -> float:
    if not values:
        raise ValueError(f"non-empty values required for {label}")
    return fmean(values)


def _strict_gate_passed(analysis: Mapping[str, Any]) -> bool:
    return any(
        analysis.get(field) is True
        for field in (
            "confirmatory_gate_passed",
            "deepscientist_confirmatory_gate_passed",
        )
    )


def _stratified_effects(
    *,
    pairs: list[dict[str, Any]],
    task_ids: list[str],
    probabilities: Mapping[str, Any],
    delta_field: str,
) -> tuple[list[dict[str, Any]], float]:
    task_effects: list[dict[str, Any]] = []
    for task_id in task_ids:
        task_pairs = [row for row in pairs if row.get("task_id") == task_id]
        means: dict[str, float] = {}
        for stratum in STRATA:
            values = [
                _finite(row[delta_field], label=f"{task_id}:{stratum}")
                for row in task_pairs
                if row.get("stratum") == stratum
            ]
            means[stratum] = _mean(values, label=f"{task_id}:{stratum}")
        weighted = sum(
            _finite(probabilities[stratum], label=f"probability:{stratum}")
            * means[stratum]
            for stratum in STRATA
        )
        task_effects.append(
            {
                "task_id": task_id,
                "stratum_mean_deltas": means,
                "weighted_delta": weighted,
            }
        )
    return task_effects, _mean(
        [float(row["weighted_delta"]) for row in task_effects],
        label="task weighted effects",
    )


def _same_state_effects(
    *,
    pairs: list[dict[str, Any]],
    task_ids: list[str],
    probabilities: Mapping[str, Any],
    delta_field: str,
) -> tuple[list[dict[str, Any]], float]:
    normalizer = sum(
        _finite(probabilities[stratum], label=f"probability:{stratum}")
        for stratum in SAME_STATE_STRATA
    )
    if normalizer <= 0.0:
        raise ValueError("positive same-state probability mass required")
    task_effects: list[dict[str, Any]] = []
    for task_id in task_ids:
        task_pairs = [row for row in pairs if row.get("task_id") == task_id]
        means: dict[str, float] = {}
        for stratum in SAME_STATE_STRATA:
            values = [
                _finite(row[delta_field], label=f"{task_id}:{stratum}")
                for row in task_pairs
                if row.get("stratum") == stratum
            ]
            means[stratum] = _mean(values, label=f"{task_id}:{stratum}")
        conditional = sum(
            _finite(probabilities[stratum], label=f"probability:{stratum}")
            * means[stratum]
            for stratum in SAME_STATE_STRATA
        ) / normalizer
        task_effects.append(
            {
                "task_id": task_id,
                "stratum_mean_deltas": means,
                "conditional_weighted_delta": conditional,
            }
        )
    return task_effects, _mean(
        [float(row["conditional_weighted_delta"]) for row in task_effects],
        label="task same-state effects",
    )


def _startup_hash_audit(
    *,
    cells: list[dict[str, Any]],
    pairs: list[dict[str, Any]],
    hash_field: str,
) -> dict[str, Any]:
    cells_by_pair: dict[str, list[dict[str, Any]]] = {}
    for cell in cells:
        cells_by_pair.setdefault(str(cell.get("pair_id")), []).append(cell)

    same_equal = 0
    discordant_different = 0
    same_count = 0
    discordant_count = 0
    for pair in pairs:
        pair_id = str(pair.get("pair_id"))
        pair_cells = cells_by_pair.get(pair_id, [])
        if len(pair_cells) != 2 or {cell.get("arm") for cell in pair_cells} != set(
            ARMS
        ):
            raise ValueError(f"exactly two matched arms required: {pair_id}")
        by_arm = {str(cell["arm"]): cell for cell in pair_cells}
        literature = by_arm["LITERATURE_PRIOR"]
        uniform = by_arm["UNIFORM_PRIOR"]
        literature_hash = literature.get(hash_field)
        uniform_hash = uniform.get(hash_field)
        if not isinstance(literature_hash, str) or not isinstance(uniform_hash, str):
            raise ValueError(f"missing {hash_field}: {pair_id}")

        stratum = str(pair.get("stratum"))
        states_equal = literature.get("sampled_state") == uniform.get("sampled_state")
        if stratum in SAME_STATE_STRATA:
            same_count += 1
            if not states_equal or literature_hash != uniform_hash:
                raise ValueError(f"same-state startup input mismatch: {pair_id}")
            same_equal += 1
        elif stratum == "literature_only_true":
            discordant_count += 1
            if states_equal or literature_hash == uniform_hash:
                raise ValueError(f"discordant startup input not separated: {pair_id}")
            discordant_different += 1
        else:
            raise ValueError(f"unsupported stratum: {stratum}")

    return {
        "hash_field": hash_field,
        "same_state_equal_pairs": same_equal,
        "same_state_pair_count": same_count,
        "discordant_different_pairs": discordant_different,
        "discordant_pair_count": discordant_count,
        "passed": same_equal == same_count and discordant_different == discordant_count,
    }


def _token_summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
    by_arm: dict[str, dict[str, float]] = {}
    for arm in ARMS:
        arm_cells = [cell for cell in cells if cell.get("arm") == arm]
        if len(arm_cells) != 12:
            raise ValueError(f"12 cells required for {arm}")
        mean_input = _mean(
            [_finite(cell["input_tokens"], label="input_tokens") for cell in arm_cells],
            label=f"{arm} input tokens",
        )
        mean_output = _mean(
            [
                _finite(cell["output_tokens"], label="output_tokens")
                for cell in arm_cells
            ],
            label=f"{arm} output tokens",
        )
        by_arm[arm] = {
            "cell_count": len(arm_cells),
            "mean_input_tokens": mean_input,
            "mean_output_tokens": mean_output,
            "mean_total_tokens": mean_input + mean_output,
        }
    literature = by_arm["LITERATURE_PRIOR"]
    uniform = by_arm["UNIFORM_PRIOR"]
    total_delta = literature["mean_total_tokens"] - uniform["mean_total_tokens"]
    return {
        "by_arm": by_arm,
        "literature_minus_uniform_mean_input_tokens": (
            literature["mean_input_tokens"] - uniform["mean_input_tokens"]
        ),
        "literature_minus_uniform_mean_output_tokens": (
            literature["mean_output_tokens"] - uniform["mean_output_tokens"]
        ),
        "literature_minus_uniform_mean_total_tokens": total_delta,
        "literature_minus_uniform_mean_total_token_fraction": (
            total_delta / uniform["mean_total_tokens"]
        ),
        "claim_boundary": (
            "Observed full-agent token use is reported descriptively. It is not an "
            "isolated estimate of startup-context cost because generated trajectories "
            "can differ after the startup state changes."
        ),
    }


def _analyze_block(definition: BlockDefinition, root: Path) -> dict[str, Any]:
    analysis_path = root / definition.analysis_name
    contract_path = root / definition.contract_name
    analysis = _load(analysis_path)
    contract = _load(contract_path)
    if not _strict_gate_passed(analysis):
        raise ValueError(f"strict confirmatory gate required: {definition.block_id}")
    if int(analysis.get("cell_count", -1)) != 24:
        raise ValueError(f"24 cells required: {definition.block_id}")
    if int(analysis.get("paired_block_count", -1)) != 12:
        raise ValueError(f"12 pairs required: {definition.block_id}")
    if analysis.get("hidden_metrics_used") is not False:
        raise ValueError(f"hidden metrics must be absent: {definition.block_id}")
    invalid = analysis.get("invalid_cell_count_by_arm")
    if not isinstance(invalid, dict) or any(int(invalid.get(arm, -1)) != 0 for arm in ARMS):
        raise ValueError(f"zero invalid cells required: {definition.block_id}")

    cells = analysis.get("cells")
    pairs = analysis.get("pairs")
    if not isinstance(cells, list) or not all(isinstance(row, dict) for row in cells):
        raise ValueError(f"cell rows required: {definition.block_id}")
    if not isinstance(pairs, list) or not all(isinstance(row, dict) for row in pairs):
        raise ValueError(f"pair rows required: {definition.block_id}")
    if len(cells) != 24 or len(pairs) != 12:
        raise ValueError(f"complete rows required: {definition.block_id}")
    if any(cell.get("hidden_metric_used") is not False for cell in cells):
        raise ValueError(f"cell hidden metric violation: {definition.block_id}")
    if any(cell.get("candidate_valid") is not True for cell in cells):
        raise ValueError(f"valid candidates required: {definition.block_id}")

    task_ids = contract.get("task_ids")
    probabilities = contract.get("estimator", {}).get("stratum_probabilities")
    if not isinstance(task_ids, list) or len(task_ids) != 2:
        raise ValueError(f"two task ids required: {definition.block_id}")
    if not isinstance(probabilities, dict) or set(probabilities) != set(STRATA):
        raise ValueError(f"complete stratum probabilities required: {definition.block_id}")
    probability_sum = sum(
        _finite(probabilities[name], label=f"probability:{name}") for name in STRATA
    )
    if not math.isclose(probability_sum, 1.0, abs_tol=1e-12):
        raise ValueError(f"stratum probabilities must sum to one: {definition.block_id}")

    candidate_tasks, candidate = _stratified_effects(
        pairs=pairs,
        task_ids=[str(value) for value in task_ids],
        probabilities=probabilities,
        delta_field=definition.candidate_delta_field,
    )
    final_tasks, final = _stratified_effects(
        pairs=pairs,
        task_ids=[str(value) for value in task_ids],
        probabilities=probabilities,
        delta_field=definition.final_delta_field,
    )
    same_tasks, same_state = _same_state_effects(
        pairs=pairs,
        task_ids=[str(value) for value in task_ids],
        probabilities=probabilities,
        delta_field=definition.candidate_delta_field,
    )
    discordant = _mean(
        [
            _finite(row[definition.candidate_delta_field], label="discordant delta")
            for row in pairs
            if row.get("stratum") == "literature_only_true"
        ],
        label="discordant deltas",
    )
    expected = {
        definition.weighted_candidate_field: candidate,
        definition.weighted_final_field: final,
        definition.discordant_field: discordant,
    }
    for field, recomputed in expected.items():
        if not math.isclose(
            _finite(analysis[field], label=field), recomputed, abs_tol=1e-12
        ):
            raise ValueError(f"reported metric mismatch: {definition.block_id}:{field}")
    if "same_state_conditional_candidate_auc_delta" in analysis and not math.isclose(
        _finite(
            analysis["same_state_conditional_candidate_auc_delta"],
            label="same_state_conditional_candidate_auc_delta",
        ),
        same_state,
        abs_tol=1e-12,
    ):
        raise ValueError(f"reported same-state mismatch: {definition.block_id}")

    startup = _startup_hash_audit(
        cells=cells,
        pairs=pairs,
        hash_field=definition.startup_hash_field,
    )
    model_values = sorted({str(cell.get("model")) for cell in cells})
    reasoning_values = sorted({str(cell.get("reasoning_effort")) for cell in cells})
    if model_values != ["gpt-5.6-terra"] or reasoning_values != ["medium"]:
        raise ValueError(f"model contract mismatch: {definition.block_id}")
    contrast = discordant - same_state
    return {
        "block_id": definition.block_id,
        "domain": definition.domain,
        "framework": definition.framework,
        "metric": "ROC-AUC" if definition.metric == "auc" else "AUPRC",
        "experiment_root": str(root),
        "analysis_path": str(analysis_path),
        "analysis_sha256": _sha256(analysis_path),
        "contract_path": str(contract_path),
        "contract_sha256": _sha256(contract_path),
        "cell_count": len(cells),
        "pair_count": len(pairs),
        "task_weighted_candidate_effects": candidate_tasks,
        "task_weighted_final_effects": final_tasks,
        "task_same_state_candidate_effects": same_tasks,
        "weighted_candidate_delta": candidate,
        "weighted_final_delta": final,
        "discordant_candidate_delta": discordant,
        "same_state_conditional_candidate_delta": same_state,
        "discordant_minus_same_state_candidate_contrast": contrast,
        "startup_hash_placebo": startup,
        "token_usage": _token_summary(cells),
        "model": model_values[0],
        "reasoning_effort": reasoning_values[0],
        "strict_parent_gate_passed": True,
        "hidden_metrics_used": False,
        "invalid_cells": 0,
    }


def analyze(block_roots: Mapping[str, Path]) -> dict[str, Any]:
    expected_ids = {definition.block_id for definition in BLOCKS}
    if set(block_roots) != expected_ids:
        raise ValueError(f"exact block roots required: {sorted(expected_ids)}")
    blocks = [
        _analyze_block(definition, block_roots[definition.block_id].resolve())
        for definition in BLOCKS
    ]
    all_positive = all(float(row["weighted_candidate_delta"]) > 0.0 for row in blocks)
    all_final_positive = all(float(row["weighted_final_delta"]) > 0.0 for row in blocks)
    all_localized = all(
        float(row["discordant_minus_same_state_candidate_contrast"]) > 0.0
        for row in blocks
    )
    all_hash_placebos = all(bool(row["startup_hash_placebo"]["passed"]) for row in blocks)
    lower_or_equal_token_blocks = sum(
        float(row["token_usage"]["literature_minus_uniform_mean_total_tokens"])
        <= 0.0
        for row in blocks
    )
    domains: list[dict[str, Any]] = []
    for domain in sorted({str(row["domain"]) for row in blocks}):
        domain_blocks = [row for row in blocks if row["domain"] == domain]
        domains.append(
            {
                "domain": domain,
                "metric": domain_blocks[0]["metric"],
                "frameworks": {
                    str(row["framework"]): {
                        "weighted_candidate_delta": row["weighted_candidate_delta"],
                        "weighted_final_delta": row["weighted_final_delta"],
                        "discordant_candidate_delta": row["discordant_candidate_delta"],
                        "same_state_conditional_candidate_delta": row[
                            "same_state_conditional_candidate_delta"
                        ],
                        "mechanism_contrast": row[
                            "discordant_minus_same_state_candidate_contrast"
                        ],
                    }
                    for row in domain_blocks
                },
                "both_framework_candidate_effects_positive": all(
                    float(row["weighted_candidate_delta"]) > 0.0
                    for row in domain_blocks
                ),
                "both_framework_mechanism_contrasts_positive": all(
                    float(row["discordant_minus_same_state_candidate_contrast"])
                    > 0.0
                    for row in domain_blocks
                ),
            }
        )
    consistent = all_positive and all_final_positive and all_localized and all_hash_placebos
    return {
        "contract_version": "egab.v14_cross_domain_mechanism_audit.v1",
        "status": (
            "cross_domain_mechanism_pattern_consistent"
            if consistent
            else "cross_domain_mechanism_pattern_mixed"
        ),
        "analysis_type": "retrospective_aggregation_of_predeclared_strata",
        "block_count": len(blocks),
        "cell_count": sum(int(row["cell_count"]) for row in blocks),
        "pair_count": sum(int(row["pair_count"]) for row in blocks),
        "blocks": blocks,
        "domains": domains,
        "mechanism_pattern_consistent": consistent,
        "all_weighted_candidate_effects_positive": all_positive,
        "all_weighted_final_effects_positive": all_final_positive,
        "all_discordant_minus_same_state_contrasts_positive": all_localized,
        "all_startup_hash_placebos_passed": all_hash_placebos,
        "same_state_candidate_delta_range": [
            min(float(row["same_state_conditional_candidate_delta"]) for row in blocks),
            max(float(row["same_state_conditional_candidate_delta"]) for row in blocks),
        ],
        "discordant_candidate_delta_range": [
            min(float(row["discordant_candidate_delta"]) for row in blocks),
            max(float(row["discordant_candidate_delta"]) for row in blocks),
        ],
        "mechanism_contrast_range": [
            min(
                float(row["discordant_minus_same_state_candidate_contrast"])
                for row in blocks
            ),
            max(
                float(row["discordant_minus_same_state_candidate_contrast"])
                for row in blocks
            ),
        ],
        "literature_total_tokens_lower_or_equal_block_count": lower_or_equal_token_blocks,
        "formal_significance_claim_made": False,
        "cross_domain_metric_pooling_performed": False,
        "claim_boundary": (
            "Across four strict public-only blocks, positive candidate effects are "
            "localized to predeclared state-discordant strata while same-state startup "
            "inputs serve as a hash-verified placebo. This strengthens the startup-prior "
            "mechanism claim but does not establish Native-system superiority, broad task "
            "generality, or population-level significance."
        ),
        "next_action": "freeze_native_and_source_ablation_design",
    }


def _markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# EGAB V14 Cross-Domain Mechanism and Cost Audit",
        "",
        f"Status: **{report['status']}**",
        "",
        "| Domain | Framework | Metric | Candidate | Final | Discordant | Same-state | Mechanism contrast |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in report["blocks"]:
        lines.append(
            f"| {row['domain']} | {row['framework']} | {row['metric']} | "
            f"{row['weighted_candidate_delta']:+.6f} | "
            f"{row['weighted_final_delta']:+.6f} | "
            f"{row['discordant_candidate_delta']:+.6f} | "
            f"{row['same_state_conditional_candidate_delta']:+.6f} | "
            f"{row['discordant_minus_same_state_candidate_contrast']:+.6f} |"
        )
    lines.extend(
        [
            "",
            "## Startup Placebo",
            "",
            "| Domain | Framework | Same-state hash equal | Discordant hash different |",
            "|---|---|---:|---:|",
        ]
    )
    for row in report["blocks"]:
        placebo = row["startup_hash_placebo"]
        lines.append(
            f"| {row['domain']} | {row['framework']} | "
            f"{placebo['same_state_equal_pairs']}/{placebo['same_state_pair_count']} | "
            f"{placebo['discordant_different_pairs']}/{placebo['discordant_pair_count']} |"
        )
    lines.extend(
        [
            "",
            "## Observed Token Use",
            "",
            "| Domain | Framework | Literature mean total | Uniform mean total | Delta | Delta % |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in report["blocks"]:
        usage = row["token_usage"]
        literature = usage["by_arm"]["LITERATURE_PRIOR"]["mean_total_tokens"]
        uniform = usage["by_arm"]["UNIFORM_PRIOR"]["mean_total_tokens"]
        lines.append(
            f"| {row['domain']} | {row['framework']} | {literature:.1f} | "
            f"{uniform:.1f} | "
            f"{usage['literature_minus_uniform_mean_total_tokens']:+.1f} | "
            f"{100.0 * usage['literature_minus_uniform_mean_total_token_fraction']:+.2f}% |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            f"- All candidate effects positive: `{str(report['all_weighted_candidate_effects_positive']).lower()}`.",
            f"- All final effects positive: `{str(report['all_weighted_final_effects_positive']).lower()}`.",
            f"- All discordant-minus-same-state contrasts positive: `{str(report['all_discordant_minus_same_state_contrasts_positive']).lower()}`.",
            f"- Same-state candidate range: `[{report['same_state_candidate_delta_range'][0]:+.6f}, {report['same_state_candidate_delta_range'][1]:+.6f}]`.",
            f"- Discordant candidate range: `[{report['discordant_candidate_delta_range'][0]:+.6f}, {report['discordant_candidate_delta_range'][1]:+.6f}]`.",
            f"- Literature used no more observed total tokens in `{report['literature_total_tokens_lower_or_equal_block_count']}/{report['block_count']}` blocks.",
            "",
            str(report["claim_boundary"]),
            "",
            "Token use is descriptive full-agent usage, not an isolated startup-context cost estimate.",
            "",
            f"Next action: `{report['next_action']}`.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hill-autoresearch-root", type=Path, required=True)
    parser.add_argument("--hill-deepscientist-root", type=Path, required=True)
    parser.add_argument("--dream4-autoresearch-root", type=Path, required=True)
    parser.add_argument("--dream4-deepscientist-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    output_root = args.output_root.expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    output_json = output_root / OUTPUT_JSON
    output_md = output_root / OUTPUT_MD
    if output_json.exists() or output_md.exists():
        raise FileExistsError(output_json if output_json.exists() else output_md)
    report = analyze(
        {
            "hill_autoresearch": args.hill_autoresearch_root,
            "hill_deepscientist": args.hill_deepscientist_root,
            "dream4_autoresearch": args.dream4_autoresearch_root,
            "dream4_deepscientist": args.dream4_deepscientist_root,
        }
    )
    atomic_write_json(output_json, report)
    output_md.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
