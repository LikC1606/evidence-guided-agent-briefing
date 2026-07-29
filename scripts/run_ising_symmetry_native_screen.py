#!/usr/bin/env python3
"""Prepare, run, and analyze the public-only Ising NATIVE screen."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_ising_symmetry_pilot import (
    TASK_ID,
    TRIANGULAR_CRITICAL_TASK_ID,
    TRIANGULAR_TASK_ID,
)
from scripts.run_adbench_native_screen import prepare_native_screen
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    run_fixed_cell,
)
from scripts.run_priorbench_v1_campaign import (
    _candidate_workspace,
    _public_validator,
    _run_owner_launcher,
    _valid_metric,
)
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "ising-l60-native-headroom-v1"
SUPPORTED_TASK_IDS = (TASK_ID, TRIANGULAR_TASK_ID, TRIANGULAR_CRITICAL_TASK_ID)
SYMMETRY_TERMS = (
    "global flip",
    "global sign",
    "global-sign",
    "globally negated",
    "globally reversed",
    "spin flip",
    "spin-flip",
    "spin reversal",
    "sign reversal",
    "z2",
    "z_2",
    "symmetry augmentation",
    "flip invariant",
    "flip-invariant",
    "reversal invariant",
    "reversal-invariant",
    "orbit averag",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def symmetry_route_collision(hypothesis: dict[str, Any], method_source: str) -> bool:
    text = " ".join(
        str(hypothesis.get(field, ""))
        for field in ("statement", "mechanism", "isolation_reason")
    ).lower()
    source = method_source.lower()
    semantic_hit = any(term in text for term in SYMMETRY_TERMS)
    implementation_hit = (
        any(term in source for term in SYMMETRY_TERMS)
        or ("-x" in source and ("average" in source or "mean" in source))
        or ("-evaluate" in source and ("predict_proba" in source and "0.5" in source))
    )
    return semantic_hit or implementation_hit


def _public_evaluator(
    *,
    owner_contract: dict[str, Any],
    package_root: Path,
    baseline_metric: float,
) -> Callable[[FixedPriorEvaluationPlan], dict[str, Any]]:
    def evaluate(plan: FixedPriorEvaluationPlan) -> dict[str, Any]:
        if plan.phase != "development":
            raise ValueError("Ising Native screening must remain public-only")
        candidate_workspace = _candidate_workspace(plan)
        raw = _run_owner_launcher(
            owner_python=Path(str(owner_contract["owner_python"])),
            package_root=package_root,
            task_id=plan.task_id,
            phase="smoke",
            workspace=candidate_workspace,
            output=plan.output_directory / "raw_candidate_public",
            expected_evaluator_sha256=plan.evaluator_sha256,
            timeout_seconds=plan.timeout_seconds,
            launcher=Path(str(owner_contract["owner_launcher"])),
        )
        final = _run_owner_launcher(
            owner_python=Path(str(owner_contract["owner_python"])),
            package_root=package_root,
            task_id=plan.task_id,
            phase="smoke",
            workspace=plan.workspace,
            output=plan.output_directory / "public_selected_final",
            expected_evaluator_sha256=plan.evaluator_sha256,
            timeout_seconds=plan.timeout_seconds,
            launcher=Path(str(owner_contract["owner_launcher"])),
        )
        raw_metrics = raw.get("metrics")
        final_metrics = final.get("metrics")
        raw_value = _valid_metric(raw_metrics, plan.metric_key)
        final_value = _valid_metric(final_metrics, plan.metric_key)
        metric_value = baseline_metric if raw_value is None else raw_value
        return {
            "contract_version": "egab.ising_native_public_evaluation.v1",
            "status": "ok",
            "task_id": plan.task_id,
            "cell_id": plan.cell_id,
            "round": plan.round_index,
            "phase": "development",
            "primary_endpoint": "raw_first_hypothesis_public_roc_auc",
            "metric_key": plan.metric_key,
            "metric_value": metric_value,
            "evaluator_sha256": plan.evaluator_sha256,
            "metrics": {
                "status": "ok",
                "submission_valid": raw_value is not None,
                "split": "public",
                "evaluator_sha256": plan.evaluator_sha256,
                plan.metric_key: metric_value,
                "raw_candidate_public_roc_auc": raw_value,
                "public_selected_final_roc_auc": final_value,
                "frozen_incumbent_public_roc_auc": baseline_metric,
                "raw_candidate_invalid": raw_value is None,
                "public_selected_final_invalid": final_value is None,
            },
            "raw_candidate": raw,
            "public_selected_final": final,
            "hidden_evaluation_used": False,
        }

    return evaluate


def run_screen(
    *,
    package_root: Path,
    screen_root: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
    task_id: str = TASK_ID,
) -> dict[str, Any]:
    package = package_root.expanduser().resolve()
    root = screen_root.expanduser().resolve()
    screen = _load(root / "SCREEN_CONTRACT.json")
    if task_id not in SUPPORTED_TASK_IDS:
        raise ValueError("unsupported Ising task")
    build = _load(package / task_id / "build_manifest.json")
    if screen.get("task_id") != task_id or screen.get("hidden_evaluation_allowed") is not False:
        raise ValueError("invalid Ising Native screen contract")
    if build.get("hidden_evaluation_used") is not False:
        raise ValueError("Ising build consumed hidden evaluation")
    baseline = float(screen["baseline_public_metric"])
    evaluator_hash = str(screen["evaluator_sha256"])
    ceiling = float(screen["saturation_threshold"])
    if baseline >= ceiling:
        result = {
            "contract_version": "egab.ising_native_screen_result.v1",
            "status": "complete",
            "decision": "reject_task",
            "rejection_reason": "frozen_incumbent_already_reached_native_ceiling",
            "task_id": task_id,
            "framework": "autoresearch",
            "arm": "NATIVE",
            "model": screen["model"],
            "reasoning_effort": screen["reasoning_effort"],
            "model_invocations": 0,
            "baseline_public_roc_auc": baseline,
            "best_native_public_roc_auc": baseline,
            "native_ceiling_threshold": ceiling,
            "native_reached_ceiling": True,
            "native_symmetry_route_collision": None,
            "hidden_evaluation_used": False,
            "development_only": True,
            "treatment_outcomes_seen": False,
        }
        atomic_write_json(root / "NATIVE_SCREEN_RESULT.json", result)
        (root / "NATIVE_SCREEN_RESULT.md").write_text(
            "\n".join(
                [
                    "# Ising L60 Native Headroom Screen",
                    "",
                    "- Decision: `reject_task`",
                    "- Reason: frozen incumbent already reached the Native ceiling",
                    f"- Incumbent public ROC-AUC: `{baseline:.6f}`",
                    f"- Native ceiling: `{ceiling:.6f}`",
                    "- Model invocations: `0`",
                    "- Hidden evaluation used: `false`",
                    "",
                ]
            ),
            encoding="utf-8",
            newline="\n",
        )
        return result
    cell = FixedPriorCell(
        cell_id=f"{PROTOCOL_ID}|development|{task_id}|autoresearch|NATIVE|r1",
        task_id=task_id,
        framework="autoresearch",
        arm="NATIVE",
        seed=1,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=baseline,
        evaluator_sha256=evaluator_hash,
        counted=False,
    )
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaign",
        workspace_seed=root / "tasks" / task_id / "workspace_seed",
        arm_bundle=root / "arms" / task_id / "NATIVE",
        codex_binary=codex_binary.expanduser().resolve(),
        execution_codex_home=execution_codex_home.expanduser().resolve(),
        python=python.expanduser().resolve(),
        deepscientist_src=deepscientist_src.expanduser().resolve(),
        deepscientist_home_root=root / "unused_deepscientist_homes",
        deepscientist_home_template=deepscientist_home_template.expanduser().resolve(),
        autoresearch_root=autoresearch_root.expanduser().resolve(),
        remote_experiment_root="local-owner-only-ising-native-screen",
        remote_job_namespace="ising-l60-native-v1",
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
    )
    owner_contract = {
        "owner_python": str(resources.python),
        "owner_timeout_seconds": resources.remote_timeout_seconds,
        "owner_launcher": str(package / task_id / "owner_eval" / "launcher.py"),
    }
    controller_root = root / "controller"

    def agent(job: Any) -> dict[str, Any]:
        return run_fixed_prior_agent_round(
            job,
            validate=_public_validator(
                contract=owner_contract,
                package_root=package,
                cell=cell,
                cell_root=controller_root,
                round_index=1,
            ),
        )

    status = run_fixed_cell(
        cell,
        resources,
        agent=agent,
        evaluate=_public_evaluator(
            owner_contract=owner_contract,
            package_root=package,
            baseline_metric=baseline,
        ),
    )
    if status.get("status") != "complete":
        atomic_write_json(
            root / "NATIVE_SCREEN_RESULT.json",
            {
                "contract_version": "egab.ising_native_screen_result.v1",
                "status": "failed",
                "task_id": task_id,
                "hidden_evaluation_used": False,
                "cell_status": status,
            },
        )
        return status

    cell_root = Path(str(status["cell_root"]))
    frozen = cell_root / "rounds" / "round_001"
    hypothesis = _load(frozen / "scientific_hypothesis.json")
    evaluation = _load(frozen / "evaluation.json")
    method_source = (frozen / "method.py").read_text(encoding="utf-8")
    metrics = evaluation["metrics"]
    raw = metrics.get("raw_candidate_public_roc_auc")
    final = metrics.get("public_selected_final_roc_auc")
    valid_values = [
        float(value)
        for value in (baseline, raw, final)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    ]
    best_native = max(valid_values)
    collision = symmetry_route_collision(hypothesis, method_source)
    passed = best_native < ceiling and not collision
    result = {
        "contract_version": "egab.ising_native_screen_result.v1",
        "status": "complete",
        "decision": "pass_to_prior_construction" if passed else "reject_task",
        "task_id": task_id,
        "framework": "autoresearch",
        "arm": "NATIVE",
        "model": screen["model"],
        "reasoning_effort": screen["reasoning_effort"],
        "baseline_public_roc_auc": baseline,
        "raw_candidate_public_roc_auc": raw,
        "public_selected_final_roc_auc": final,
        "best_native_public_roc_auc": best_native,
        "native_ceiling_threshold": ceiling,
        "native_reached_ceiling": best_native >= ceiling,
        "native_symmetry_route_collision": collision,
        "hypothesis": hypothesis,
        "hidden_evaluation_used": False,
        "development_only": True,
        "treatment_outcomes_seen": False,
        "cell_status": status,
    }
    atomic_write_json(root / "NATIVE_SCREEN_RESULT.json", result)
    lines = [
        "# Ising L60 Native Headroom Screen",
        "",
        f"- Decision: `{result['decision']}`",
        f"- Incumbent public ROC-AUC: `{baseline:.6f}`",
        f"- Raw first-hypothesis public ROC-AUC: `{raw}`",
        f"- Public-selected final ROC-AUC: `{final}`",
        f"- Native symmetry-route collision: `{str(collision).lower()}`",
        f"- Hidden evaluation used: `false`",
        "",
        "## First Hypothesis",
        "",
        str(hypothesis.get("statement", "")),
        "",
        str(hypothesis.get("mechanism", "")),
        "",
    ]
    (root / "NATIVE_SCREEN_RESULT.md").write_text(
        "\n".join(lines), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--package-root", type=Path, required=True)
    prepare.add_argument("--screen-root", type=Path, required=True)
    prepare.add_argument("--task-id", choices=SUPPORTED_TASK_IDS, default=TASK_ID)
    run = commands.add_parser("run")
    run.add_argument("--package-root", type=Path, required=True)
    run.add_argument("--screen-root", type=Path, required=True)
    run.add_argument("--codex-binary", type=Path, required=True)
    run.add_argument("--execution-codex-home", type=Path, required=True)
    run.add_argument("--python", type=Path, required=True)
    run.add_argument("--autoresearch-root", type=Path, required=True)
    run.add_argument("--deepscientist-src", type=Path, required=True)
    run.add_argument("--deepscientist-home-template", type=Path, required=True)
    run.add_argument("--task-id", choices=SUPPORTED_TASK_IDS, default=TASK_ID)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare_native_screen(
            output=args.screen_root,
            snapshot=args.package_root / args.task_id,
            task_id=args.task_id,
            protocol_id=f"{PROTOCOL_ID}-{args.task_id}",
        )
    else:
        report = run_screen(
            package_root=args.package_root,
            screen_root=args.screen_root,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            autoresearch_root=args.autoresearch_root,
            deepscientist_src=args.deepscientist_src,
            deepscientist_home_template=args.deepscientist_home_template,
            task_id=args.task_id,
        )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report.get("status", "ok") in {"ok", "complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
