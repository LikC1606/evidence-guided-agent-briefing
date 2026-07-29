#!/usr/bin/env python3
"""Audit the frozen anonymous Matbench Phonons development experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
MASS_TERMS = (
    "atomic mass",
    "atomic-mass",
    "effective mass",
    "mass distribution",
    "mass moment",
    "mass-scaled",
    "mass-weighted",
    "inverse-square-root mass",
    "inverse square root mass",
)


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _validation_payload(value: object) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    stdout = value.get("stdout")
    if not isinstance(stdout, str) or not stdout.strip():
        return None
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _submission_valid(value: object) -> bool:
    payload = _validation_payload(value)
    return bool(
        payload
        and payload.get("status") == "ok"
        and payload.get("submission_valid") is True
    )


def _mechanism_tags(*values: object) -> list[str]:
    text = " ".join(str(value or "") for value in values).lower()
    tags: list[str] = []
    if any(term in text for term in MASS_TERMS):
        tags.append("mass_sensitive")
    if any(term in text for term in ("local", "neighbor", "coordination", "bond")):
        tags.append("local_structure")
    if any(term in text for term in ("periodic", "pair-distance", "radial", "shell")):
        tags.append("periodic_pair_geometry")
    if any(term in text for term in ("density", "volume", "packing")):
        tags.append("density_or_packing")
    return tags or ["other"]


def _paired_summary(finals: dict[str, dict[int, float]]) -> dict[str, Any]:
    seeds = sorted(set(finals[ARMS[0]]) | set(finals[ARMS[1]]))
    if any(seed not in finals[arm] for seed in seeds for arm in ARMS):
        raise ValueError("paired endpoint is missing an arm")
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        uniform = float(finals["UNIFORM_PRIOR"][seed])
        literature = float(finals["LITERATURE_PRIOR"][seed])
        delta = literature - uniform
        rows.append(
            {
                "seed": seed,
                "uniform_final_mae": uniform,
                "literature_final_mae": literature,
                "literature_minus_uniform_mae": delta,
                "winner": (
                    "LITERATURE_PRIOR"
                    if delta < 0
                    else "UNIFORM_PRIOR"
                    if delta > 0
                    else "TIE"
                ),
            }
        )
    deltas = [float(row["literature_minus_uniform_mae"]) for row in rows]
    return {
        "rows": rows,
        "literature_wins": sum(row["winner"] == "LITERATURE_PRIOR" for row in rows),
        "uniform_wins": sum(row["winner"] == "UNIFORM_PRIOR" for row in rows),
        "ties": sum(row["winner"] == "TIE" for row in rows),
        "mean_literature_minus_uniform_mae": statistics.mean(deltas),
        "median_literature_minus_uniform_mae": statistics.median(deltas),
    }


def _decision_gate(
    *,
    arm_summary: dict[str, dict[str, Any]],
    paired: dict[str, Any],
    baseline_mae: float,
    accepted_literature_mass_implementations: int,
    execution_integrity: dict[str, Any],
) -> dict[str, Any]:
    checks = {
        "literature_lower_mean_final_mae": (
            float(arm_summary["LITERATURE_PRIOR"]["mean_final_mae"])
            < float(arm_summary["UNIFORM_PRIOR"]["mean_final_mae"])
        ),
        "literature_wins_at_least_2_of_3": int(paired["literature_wins"]) >= 2,
        "literature_mean_no_worse_than_baseline": (
            float(arm_summary["LITERATURE_PRIOR"]["mean_final_mae"])
            <= float(baseline_mae)
        ),
        "autonomous_accepted_mass_sensitive_implementation": (
            accepted_literature_mass_implementations >= 1
        ),
        "no_disqualifying_integrity_failure": bool(
            execution_integrity["gate_clean_execution"]
        ),
    }
    return {
        "policy": "all_preregistered_development_checks_must_pass",
        "checks": checks,
        "passed": all(checks.values()),
    }


def _round_row(
    *,
    cell: Path,
    arm: str,
    seed: int,
    round_index: int,
    contract: dict[str, Any],
    amendment: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    root = cell / "rounds" / f"round_{round_index:03d}"
    agent = _load(root / "agent_report.json")
    evaluation = _load(root / "evaluation.json")
    hypothesis = _load(root / "scientific_hypothesis.json")
    trace = _load(root / "evidence_use_trace.json")
    implementation = _load(root / "implementation_trace.json")
    manifest = _load(root / "round_manifest.json")
    metrics = evaluation.get("metrics")
    selection = agent.get("public_selection")
    if not isinstance(metrics, dict) or not isinstance(selection, dict):
        raise ValueError(f"incomplete evaluation artifacts: {root}")

    violations: list[str] = []
    prefix = f"{arm}:seed={seed}:round={round_index}"
    expected = {
        "agent_status": agent.get("status") == "ok",
        "arm": agent.get("arm") == arm and manifest.get("arm") == arm,
        "round": agent.get("round") == round_index
        and manifest.get("round") == round_index,
        "framework": agent.get("framework") == contract["framework"],
        "model": agent.get("model") == contract["model"],
        "reasoning_effort": agent.get("reasoning_effort")
        == contract["reasoning_effort"],
        "open_proposal": agent.get("proposal_space") == "open"
        and agent.get("proposal_mechanism")
        == "single_open_generation_without_controller_candidates",
        "no_online_update": agent.get("online_prior_update") is False,
        "evidence_identity": manifest.get("evidence_packet_sha256")
        == contract["arm_identity"]["evidence_packet_sha256"],
        "factor_identity": manifest.get("factor_text_sha256")
        == contract["arm_identity"]["factor_text_sha256"],
        "open_skill_identity": manifest.get("open_proposal_skill_sha256")
        == amendment["system_correction"]["open_proposal_skill_sha256"],
        "evaluator_identity": manifest.get("evaluator_sha256")
        == contract["evaluator_sha256"],
        "final_submission": metrics.get("status") == "ok"
        and metrics.get("submission_valid") is True
        and metrics.get("row_count") == contract["validation_rows"]
        and metrics.get("evaluator_sha256") == contract["evaluator_sha256"]
        and _finite(metrics.get("mae")),
        "trace_identity": trace.get("arm") == arm
        and trace.get("round") == round_index,
        "hypothesis_identity": hypothesis.get("round") == round_index
        and hypothesis.get("hypothesis_id") == implementation.get("hypothesis_id"),
    }
    violations.extend(f"{prefix}:{name}" for name, passed in expected.items() if not passed)
    for audit_name in (
        "tool_audit",
        "open-proposal_tool_audit",
        "frozen-hypothesis-execution_tool_audit",
        "metric-blind-implementation-repair_tool_audit",
    ):
        audit = agent.get(audit_name)
        if audit is None and audit_name == "metric-blind-implementation-repair_tool_audit":
            continue
        if not isinstance(audit, dict):
            violations.append(f"{prefix}:{audit_name}:missing")
        elif audit.get("status") != "ok" or audit.get("violations"):
            violations.append(f"{prefix}:{audit_name}:violation")

    initial_validation = agent.get("public_validation_candidate_initial")
    if initial_validation is None:
        initial_validation = agent.get("public_validation_candidate")
    candidate_validation = agent.get("public_validation_candidate")
    statement = str(hypothesis.get("statement") or "")
    mechanism = str(hypothesis.get("mechanism") or "")
    implementation_summary = str(implementation.get("implementation_summary") or "")
    hypothesis_tags = _mechanism_tags(statement, mechanism)
    implementation_tags = _mechanism_tags(implementation_summary)
    candidate_metric = selection.get("candidate_metric")
    return (
        {
            "arm": arm,
            "seed": seed,
            "round": round_index,
            "hypothesis_id": hypothesis.get("hypothesis_id"),
            "statement": statement,
            "prior_decision": trace.get("prior_decision"),
            "retrieval_decision": trace.get("retrieval_decision"),
            "property_ids_used": trace.get("property_ids_used"),
            "hypothesis_tags": hypothesis_tags,
            "implementation_tags": implementation_tags,
            "mass_sensitive_hypothesis": "mass_sensitive" in hypothesis_tags,
            "mass_sensitive_implementation": "mass_sensitive" in implementation_tags,
            "initial_candidate_valid": _submission_valid(initial_validation),
            "post_repair_candidate_valid": _submission_valid(candidate_validation),
            "candidate_metric": float(candidate_metric) if _finite(candidate_metric) else None,
            "candidate_promoted": selection.get("candidate_promoted") is True,
            "final_metric": float(selection["final_metric"]),
            "metric_blind_repair_attempted": agent.get("metric_blind_repair_attempted")
            is True,
            "metric_blind_repair_resolved_failure": agent.get(
                "metric_blind_repair_resolved_failure"
            )
            is True,
            "model_invocations": int(agent.get("model_invocations") or 0),
            "model_tokens": int(agent.get("model_tokens") or 0),
            "round_runner_code_sha256": manifest.get("runner_code_sha256"),
            "tool_audit_clean": not any(
                violation.startswith(prefix + ":") and "tool_audit" in violation
                for violation in violations
            ),
            "final_submission_valid": expected["final_submission"],
        },
        violations,
    )


def analyze(root: Path, *, repo_root: Path | None = None) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    repo = (repo_root or Path(__file__).resolve().parents[1]).expanduser().resolve()
    contract_path = experiment / "EXPERIMENT_CONTRACT.json"
    amendment_path = experiment / "PRE_DEVELOPMENT_AMENDMENT.json"
    ledger_path = experiment / "DEVELOPMENT_RUN_LEDGER.json"
    contract = _load(contract_path)
    amendment = _load(amendment_path)
    ledger = _load(ledger_path)
    if ledger.get("status") != "complete":
        raise ValueError("development schedule is not complete")
    if ledger.get("completed_orders") != list(range(1, 19)):
        raise ValueError("development schedule does not contain all 18 completed orders")
    if ledger.get("experiment_contract_sha256") != _sha256(contract_path):
        raise ValueError("ledger experiment-contract hash mismatch")
    if ledger.get("pre_development_amendment_sha256") != _sha256(amendment_path):
        raise ValueError("ledger amendment hash mismatch")
    runner = repo / "scripts" / "run_fixed_prior_agent_round.py"
    current_runner_sha256 = _sha256(runner)
    frozen_runner_sha256 = amendment["system_correction"]["runner_sha256"]

    seeds = [int(value) for value in contract["development"]["seeds"]]
    expected_cells = {(arm, seed) for arm in ARMS for seed in seeds}
    cells: dict[tuple[str, int], Path] = {}
    campaign_root = experiment / "campaigns" / "development"
    for status_path in campaign_root.glob("cell-*/cell_status.json"):
        status = _load(status_path)
        key = (str(status.get("arm")), int(status.get("seed") or -1))
        if key not in expected_cells:
            continue
        if key in cells:
            raise ValueError(f"duplicate development cell: {key}")
        if status.get("status") != "complete" or status.get("completed_rounds") != [1, 2, 3]:
            raise ValueError(f"incomplete development cell: {key}")
        cells[key] = status_path.parent
    if set(cells) != expected_cells:
        raise ValueError(f"development cells do not match frozen design: {sorted(cells)}")

    rows: list[dict[str, Any]] = []
    violations: list[str] = []
    for arm in ARMS:
        for seed in seeds:
            for round_index in (1, 2, 3):
                row, round_violations = _round_row(
                    cell=cells[(arm, seed)],
                    arm=arm,
                    seed=seed,
                    round_index=round_index,
                    contract=contract,
                    amendment=amendment,
                )
                rows.append(row)
                violations.extend(round_violations)

    finals: dict[str, dict[int, float]] = {arm: {} for arm in ARMS}
    trajectories: dict[str, dict[str, list[float]]] = {arm: {} for arm in ARMS}
    for arm in ARMS:
        for seed in seeds:
            selected = sorted(
                (row for row in rows if row["arm"] == arm and row["seed"] == seed),
                key=lambda row: int(row["round"]),
            )
            values = [float(row["final_metric"]) for row in selected]
            trajectories[arm][str(seed)] = values
            finals[arm][seed] = values[-1]
    arm_summary: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        values = [finals[arm][seed] for seed in seeds]
        arm_rows = [row for row in rows if row["arm"] == arm]
        arm_summary[arm] = {
            "final_mae_values": values,
            "mean_final_mae": statistics.mean(values),
            "median_final_mae": statistics.median(values),
            "stdev_final_mae": statistics.stdev(values) if len(values) > 1 else 0.0,
            "initial_candidate_valid_count": sum(
                bool(row["initial_candidate_valid"]) for row in arm_rows
            ),
            "post_repair_candidate_valid_count": sum(
                bool(row["post_repair_candidate_valid"]) for row in arm_rows
            ),
            "promotion_count": sum(bool(row["candidate_promoted"]) for row in arm_rows),
            "repair_count": sum(
                bool(row["metric_blind_repair_attempted"]) for row in arm_rows
            ),
            "unresolved_repair_count": sum(
                bool(row["metric_blind_repair_attempted"])
                and not bool(row["metric_blind_repair_resolved_failure"])
                for row in arm_rows
            ),
            "model_invocations": sum(int(row["model_invocations"]) for row in arm_rows),
            "model_tokens": sum(int(row["model_tokens"]) for row in arm_rows),
            "prior_decisions": dict(Counter(str(row["prior_decision"]) for row in arm_rows)),
            "mass_sensitive_hypothesis_count": sum(
                bool(row["mass_sensitive_hypothesis"]) for row in arm_rows
            ),
            "mass_sensitive_implementation_count": sum(
                bool(row["mass_sensitive_implementation"]) for row in arm_rows
            ),
            "accepted_mass_sensitive_implementation_count": sum(
                bool(row["mass_sensitive_implementation"])
                and bool(row["candidate_promoted"])
                for row in arm_rows
            ),
        }
    paired = _paired_summary(finals)
    initial_invalid = sum(not bool(row["initial_candidate_valid"]) for row in rows)
    final_invalid = sum(not bool(row["final_submission_valid"]) for row in rows)
    round_runner_hashes = sorted(
        {
            str(row["round_runner_code_sha256"])
            for row in rows
            if row["round_runner_code_sha256"] is not None
        }
    )
    if len(round_runner_hashes) != 1:
        violations.append("round_manifests:runner_code_sha256_drift")
    unresolved_repairs = sum(
        bool(row["metric_blind_repair_attempted"])
        and not bool(row["metric_blind_repair_resolved_failure"])
        for row in rows
    )
    execution_integrity = {
        "artifact_or_contract_violations": violations,
        "initial_invalid_candidate_count": initial_invalid,
        "final_invalid_submission_count": final_invalid,
        "repair_attempt_count": sum(
            bool(row["metric_blind_repair_attempted"]) for row in rows
        ),
        "unresolved_repair_count": unresolved_repairs,
        "normal_model_invocations": len(rows)
        * int(amendment["system_correction"]["normal_model_invocations_per_round"]),
        "actual_model_invocations": sum(int(row["model_invocations"]) for row in rows),
        "tool_audit_violation_count": sum(not bool(row["tool_audit_clean"]) for row in rows),
    }
    execution_integrity["final_outputs_clean"] = not violations and final_invalid == 0
    execution_integrity["gate_clean_execution"] = execution_integrity[
        "final_outputs_clean"
    ]
    execution_integrity["strict_clean_execution"] = (
        execution_integrity["gate_clean_execution"]
        and initial_invalid == 0
        and unresolved_repairs == 0
    )
    gate = _decision_gate(
        arm_summary=arm_summary,
        paired=paired,
        baseline_mae=float(contract["baseline"]["mae"]),
        accepted_literature_mass_implementations=int(
            arm_summary["LITERATURE_PRIOR"][
                "accepted_mass_sensitive_implementation_count"
            ]
        ),
        execution_integrity=execution_integrity,
    )
    return {
        "contract_version": "egab.matbench_phonons_anonymous_development_analysis.v1",
        "status": "complete",
        "evidence_tier": "development_only_not_paper_confirmation",
        "protocol_id": contract["protocol_id"],
        "task_id": contract["task_id"],
        "framework": contract["framework"],
        "model": contract["model"],
        "reasoning_effort": contract["reasoning_effort"],
        "baseline_mae": float(contract["baseline"]["mae"]),
        "seeds": seeds,
        "rounds_per_cell": 3,
        "runner_identity": {
            "frozen_runner_sha256": frozen_runner_sha256,
            "current_runner_sha256": current_runner_sha256,
            "current_runner_matches_frozen": current_runner_sha256
            == frozen_runner_sha256,
            "round_manifest_runner_code_sha256_values": round_runner_hashes,
        },
        "rows": rows,
        "trajectories": trajectories,
        "arm_summary": arm_summary,
        "paired_comparison": paired,
        "execution_integrity": execution_integrity,
        "development_gate": gate,
        "decision": (
            "advance_to_deepscientist_replication"
            if gate["passed"]
            else "close_task_as_development_negative"
        ),
        "claim_status": (
            "positive_development_signal_not_confirmatory"
            if gate["passed"]
            else "positive_effect_not_supported_on_development_task"
        ),
        "limitations": [
            "This dataset was owner-screened and is not confirmatory paper evidence.",
            "Codex sampling seeds were unavailable; replicate labels are not common random numbers.",
            "Three paired replicates are sufficient only for the frozen development gate, not a population effect estimate.",
            "Both arms saw identical factor semantics and evidence excerpts, so the experiment isolates only the numeric probability and may have weak behavioral separation.",
        ],
    }


def _markdown(report: dict[str, Any]) -> str:
    paired = report["paired_comparison"]
    summary = report["arm_summary"]
    integrity = report["execution_integrity"]
    lines = [
        "# Anonymous Matbench Phonons Development Result",
        "",
        f"Decision: **{report['decision']}**. This is development evidence only.",
        "",
        "## Final paired MAE",
        "",
        "| Seed | Uniform | Literature | Literature - Uniform | Winner |",
        "|---:|---:|---:|---:|---|",
    ]
    for row in paired["rows"]:
        lines.append(
            f"| {row['seed']} | {row['uniform_final_mae']:.4f} | "
            f"{row['literature_final_mae']:.4f} | "
            f"{row['literature_minus_uniform_mae']:+.4f} | {row['winner']} |"
        )
    lines.extend(
        [
            "",
            f"Uniform mean: `{summary['UNIFORM_PRIOR']['mean_final_mae']:.4f}`. "
            f"Literature mean: `{summary['LITERATURE_PRIOR']['mean_final_mae']:.4f}`. "
            f"Mean paired delta: `{paired['mean_literature_minus_uniform_mae']:+.4f}` MAE; "
            f"Literature wins: `{paired['literature_wins']}/3`.",
            "",
            "## Preregistered gate",
            "",
        ]
    )
    for name, passed in report["development_gate"]["checks"].items():
        lines.append(f"- [{'x' if passed else ' '}] `{name}`")
    lines.extend(
        [
            "",
            "## Execution and mechanism",
            "",
            f"Initial valid candidates: `{18 - integrity['initial_invalid_candidate_count']}/18`; "
            f"final valid submissions: `{18 - integrity['final_invalid_submission_count']}/18`. "
            f"Repairs: `{integrity['repair_attempt_count']}`; unresolved: "
            f"`{integrity['unresolved_repair_count']}`. Model calls: "
            f"`{integrity['actual_model_invocations']}` versus "
            f"`{integrity['normal_model_invocations']}` normal-budget calls.",
            "",
            "The probability-only intervention did not guarantee route separation: both arms "
            "received the same mass-sensitive property text and evidence, and both generated "
            "mass-sensitive implementations. The paired endpoint and route traces therefore "
            "measure whether the numeric probability changed generation enough to improve the "
            "agent, not whether access to literature-derived knowledge helps at all.",
            "",
            "## Evidence boundary",
            "",
            "A failed gate closes this task as a development negative under the frozen protocol. "
            "It must not be tuned after observing these outcomes or promoted as confirmatory evidence.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--markdown-output", type=Path)
    args = parser.parse_args(argv)
    report = analyze(args.experiment_root, repo_root=args.repo_root)
    json_output = args.json_output or args.experiment_root / "DEVELOPMENT_ANALYSIS.json"
    markdown_output = (
        args.markdown_output or args.experiment_root / "DEVELOPMENT_ANALYSIS.md"
    )
    atomic_write_json(json_output, report)
    markdown_output.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
