#!/usr/bin/env python3
"""Audit and summarize the frozen Robertson fixed-prior comparison."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


ARMS = (
    "NATIVE",
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _round(cell: Path, index: int) -> dict[str, Any]:
    root = cell / "rounds" / f"round_{index:03d}"
    agent = _load(root / "agent_report.json")
    evaluation = _load(root / "evaluation.json")
    hypothesis = _load(root / "scientific_hypothesis.json")
    trace = _load(root / "evidence_use_trace.json")
    manifest = _load(root / "round_manifest.json")
    metrics = evaluation.get("metrics")
    selection = agent.get("public_selection")
    audit = agent.get("tool_audit")
    if not all(isinstance(value, dict) for value in (metrics, selection, audit)):
        raise ValueError(f"incomplete round artifacts: {root}")
    return {
        "round": index,
        "hypothesis_id": hypothesis.get("hypothesis_id"),
        "statement": hypothesis.get("statement"),
        "prior_decision": trace.get("prior_decision"),
        "retrieval_decision": trace.get("retrieval_decision"),
        "factor_ids": trace.get("property_ids_used"),
        "evidence_ids": [
            row.get("query_id")
            for row in trace.get("citations", [])
            if isinstance(row, dict)
        ],
        "public_incumbent": selection.get("incumbent_metric"),
        "public_candidate": selection.get("candidate_metric"),
        "promoted": selection.get("candidate_promoted"),
        "evaluation_split": metrics.get("split"),
        "speedup": evaluation.get("metric_value"),
        "correctness_rate": metrics.get("correctness_rate"),
        "valid_count": metrics.get("valid_count"),
        "problem_count": metrics.get("problem_count"),
        "speedup_timing_cv": metrics.get("speedup_timing_cv"),
        "baseline_mean_ms": metrics.get("baseline_mean_ms"),
        "candidate_mean_ms": metrics.get("candidate_mean_ms"),
        "evaluator_sha256": evaluation.get("evaluator_sha256"),
        "runner_code_sha256": manifest.get("runner_code_sha256"),
        "prompt_template_sha256": manifest.get("prompt_template_sha256"),
        "tool_audit_status": audit.get("status"),
        "tool_violations": audit.get("violations"),
        "agent_public_validation_calls": audit.get("public_validation_calls"),
        "model": agent.get("model"),
        "reasoning_effort": agent.get("reasoning_effort"),
    }


def analyze(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    execution = _load(experiment / "execution_manifest.json")
    protocol = str(execution["protocol_id"])
    evaluator_hash = str(
        execution["evaluator_sha256"]["algotune-ode-stiff-robertson-v1"]
    )
    cells: dict[str, Path] = {}
    for status_path in (experiment / "campaigns" / "confirmatory").glob(
        "cell-*/cell_status.json"
    ):
        status = _load(status_path)
        if not str(status.get("cell_id", "")).startswith(protocol + "|"):
            continue
        if status.get("counted") is not True:
            continue
        arm = str(status.get("arm"))
        if arm in cells:
            raise ValueError(f"duplicate current-protocol arm: {arm}")
        if status.get("status") != "complete" or status.get("completed_rounds") != [1, 2]:
            raise ValueError(f"incomplete current-protocol arm: {arm}")
        cells[arm] = status_path.parent
    if set(cells) != set(ARMS):
        raise ValueError(f"expected five current-protocol arms, found {sorted(cells)}")

    rows = []
    violations: list[str] = []
    for arm in ARMS:
        rounds = [_round(cells[arm], index) for index in (1, 2)]
        for item in rounds:
            prefix = f"{arm}:round{item['round']}"
            expected_split = "public" if item["round"] == 1 else "hidden"
            checks = {
                "split": item["evaluation_split"] == expected_split,
                "correctness": item["correctness_rate"] == 1.0,
                "complete_count": item["valid_count"] == item["problem_count"],
                "finite_speedup": isinstance(item["speedup"], (int, float))
                and math.isfinite(float(item["speedup"])),
                "evaluator": item["evaluator_sha256"] == evaluator_hash,
                "runner": item["runner_code_sha256"]
                == execution["runner_code_sha256"],
                "prompt": item["prompt_template_sha256"]
                == execution["prompt_template_sha256"],
                "model": item["model"] == execution["execution_model"],
                "reasoning": item["reasoning_effort"]
                == execution["execution_reasoning_effort"],
                "tool_audit": item["tool_audit_status"] == "ok"
                and not item["tool_violations"],
                "agent_validation": item["agent_public_validation_calls"] == 0,
            }
            violations.extend(
                f"{prefix}:{name}" for name, passed in checks.items() if not passed
            )
        rows.append(
            {
                "arm": arm,
                "cell": cells[arm].name,
                "rounds": rounds,
                "hidden_speedup": rounds[1]["speedup"],
                "hidden_correctness_rate": rounds[1]["correctness_rate"],
                "hidden_speedup_timing_cv": rounds[1]["speedup_timing_cv"],
            }
        )
    if violations:
        raise ValueError("formal result audit failed: " + ", ".join(violations))

    final = {row["arm"]: float(row["hidden_speedup"]) for row in rows}
    deltas = {
        "literature_minus_native": final["LITERATURE_PRIOR"] - final["NATIVE"],
        "literature_minus_evidence_only": final["LITERATURE_PRIOR"]
        - final["EVIDENCE_ONLY"],
        "literature_minus_uniform": final["LITERATURE_PRIOR"]
        - final["UNIFORM_PRIOR"],
        "literature_minus_permuted": final["LITERATURE_PRIOR"]
        - final["PERMUTED_PRIOR"],
    }
    return {
        "contract_version": "egab.robertson_fixed_prior_results.v1",
        "status": "ok",
        "protocol_id": protocol,
        "task_id": "algotune-ode-stiff-robertson-v1",
        "framework": "deepscientist",
        "replicate_id": execution.get(
            "formal_replicate_id", execution.get("formal_seed")
        ),
        "model_sampling_seed": execution.get("model_sampling_seed"),
        "model": execution["execution_model"],
        "reasoning_effort": execution["execution_reasoning_effort"],
        "evaluator_sha256": evaluator_hash,
        "evidence_snapshot_sha256": execution["evidence_snapshot_sha256"],
        "runner_code_sha256": execution["runner_code_sha256"],
        "prompt_template_sha256": execution["prompt_template_sha256"],
        "deepscientist_prompt_contract_sha256": execution[
            "deepscientist_prompt_contract_sha256"
        ],
        "arms": rows,
        "hidden_speedup": final,
        "deltas": deltas,
        "claim_status": "refuted_in_this_single_replication",
        "literature_prior_beats_native": final["LITERATURE_PRIOR"]
        > final["NATIVE"],
        "literature_prior_beats_all_information_controls": all(
            final["LITERATURE_PRIOR"] > final[arm]
            for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR")
        ),
        "limitations": [
            "One stochastic Agent replication per arm; no population-level effect claim is supported.",
            "The hidden split was evaluated once per arm with five internal timing repetitions.",
            "NATIVE found LSODA in round 1, while all information-bearing arms first chose an analytic Jacobian.",
        ],
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Robertson Fixed-Prior Formal Results",
        "",
        f"Protocol: `{report['protocol_id']}`. Model: `{report['model']}` "
        f"(`{report['reasoning_effort']}`). Replicate ID: `{report['replicate_id']}`; "
        f"model sampling seed: `{report['model_sampling_seed']}`.",
        "",
        "| Arm | Round 1 route | Public speedup | Round 2 route | Hidden speedup | Hidden correct | Timing CV |",
        "|---|---|---:|---|---:|---:|---:|",
    ]
    for row in report["arms"]:
        first, second = row["rounds"]
        lines.append(
            f"| {row['arm']} | {first['hypothesis_id']} | {float(first['speedup']):.4f}x "
            f"| {second['hypothesis_id']} | {float(second['speedup']):.4f}x "
            f"| {int(second['valid_count'])}/{int(second['problem_count'])} "
            f"| {float(second['speedup_timing_cv']):.4f} |"
        )
    deltas = report["deltas"]
    lines.extend(
        [
            "",
            "## Result",
            "",
            "The literature prior did not improve the Agent in this replication. "
            f"Its hidden speedup was {report['hidden_speedup']['LITERATURE_PRIOR']:.4f}x, "
            f"versus {report['hidden_speedup']['NATIVE']:.4f}x for NATIVE and "
            f"{report['hidden_speedup']['EVIDENCE_ONLY']:.4f}x for EVIDENCE_ONLY.",
            "",
            f"`LITERATURE_PRIOR - NATIVE = {deltas['literature_minus_native']:.4f}x`; "
            f"`LITERATURE_PRIOR - EVIDENCE_ONLY = {deltas['literature_minus_evidence_only']:.4f}x`; "
            f"`LITERATURE_PRIOR - UNIFORM_PRIOR = {deltas['literature_minus_uniform']:.4f}x`; "
            f"`LITERATURE_PRIOR - PERMUTED_PRIOR = {deltas['literature_minus_permuted']:.4f}x`.",
            "",
            "NATIVE selected LSODA in round 1 and then added an analytic Jacobian. "
            "Every information-bearing arm first selected an analytic Jacobian; their second-round routes were BDF, tolerance relaxation, conservation reduction, and BDF. "
            "The current evidence/prior packet therefore appears to anchor the trajectory away from the highest-value LSODA route on this draw.",
            "",
            "This is a single stochastic replication, so it refutes the positive effect for this run but does not estimate a general treatment effect. Route-hit replication is the next required experiment.",
            "",
            "## Audit",
            "",
            "All five final cells used the same evaluator, runner, prompt, model, replicate identity, and DeepScientist prompt contract. "
            "Round 1 used public evaluation, round 2 alone used hidden evaluation, every hidden result passed all 16 problems, and Agent-side validation calls were zero.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--markdown-output", type=Path)
    args = parser.parse_args(argv)
    report = analyze(args.experiment_root)
    if args.json_output:
        atomic_write_json(args.json_output, report)
    if args.markdown_output:
        args.markdown_output.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
