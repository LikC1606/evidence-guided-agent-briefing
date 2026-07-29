#!/usr/bin/env python3
"""Run and compare the two public-only Ising Z2 property-prior arms."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_ising_symmetry_pilot import TRIANGULAR_CRITICAL_TASK_ID
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)
from scripts.run_ising_symmetry_native_screen import (
    _public_evaluator,
    symmetry_route_collision,
)
from scripts.run_priorbench_v1_campaign import _public_validator
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "ising-z2-property-prior-development-v1"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _finite(value: object) -> float | None:
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    ):
        return float(value)
    return None


def _sign_reversed_score_weight(hypothesis: object) -> float | None:
    if not isinstance(hypothesis, dict):
        return None
    statement = str(hypothesis.get("statement") or "")
    matches = re.findall(
        r"([01](?:\.\d+)?)\s*\*?\s*p_[A-Za-z_]+\(-x\)", statement
    )
    values = [_finite(float(value)) for value in matches]
    finite = [value for value in values if value is not None]
    return finite[-1] if finite else None


def run_arm(
    *,
    prior_root: Path,
    task_package_root: Path,
    arm: str,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
    deepscientist_src: Path,
    deepscientist_home_template: Path,
) -> dict[str, object]:
    if arm not in ARMS:
        raise ValueError(f"unsupported Ising prior arm: {arm}")
    prior_root = prior_root.expanduser().resolve()
    task_package_root = task_package_root.expanduser().resolve()
    task_root = task_package_root / TRIANGULAR_CRITICAL_TASK_ID
    build = _load(task_root / "build_manifest.json")
    preparation = _load(prior_root / "ISING_SYMMETRY_PRIOR_PREPARATION.json")
    if preparation.get("status") != "prepared_development_only":
        raise ValueError("Ising prior package is not ready")
    if preparation.get("hidden_evaluation_used") is not False:
        raise ValueError("Ising prior package consumed hidden evaluation")
    baseline = float(build["baseline_metric"]["public"])
    evaluator_sha256 = str(build["evaluator_sha256"])
    cell = FixedPriorCell(
        cell_id=(
            f"{PROTOCOL_ID}|{TRIANGULAR_CRITICAL_TASK_ID}|autoresearch|{arm}|r1"
        ),
        task_id=TRIANGULAR_CRITICAL_TASK_ID,
        framework="autoresearch",
        arm=arm,
        seed=1,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=baseline,
        evaluator_sha256=evaluator_sha256,
        counted=False,
    )
    resources = FixedPriorCampaignResources(
        campaign_root=prior_root / "campaign",
        workspace_seed=(
            prior_root / "tasks" / TRIANGULAR_CRITICAL_TASK_ID / "workspace_seed"
        ),
        arm_bundle=(prior_root / "arms" / TRIANGULAR_CRITICAL_TASK_ID / arm),
        codex_binary=codex_binary.expanduser().resolve(),
        execution_codex_home=execution_codex_home.expanduser().resolve(),
        python=python.expanduser().resolve(),
        deepscientist_src=deepscientist_src.expanduser().resolve(),
        deepscientist_home_root=prior_root / "unused_deepscientist_homes",
        deepscientist_home_template=deepscientist_home_template.expanduser().resolve(),
        autoresearch_root=autoresearch_root.expanduser().resolve(),
        remote_experiment_root="local-owner-only-ising-prior-screen",
        remote_job_namespace="ising-z2-property-prior-v1",
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
    )
    owner_contract = {
        "owner_python": str(resources.python),
        "owner_timeout_seconds": resources.remote_timeout_seconds,
        "owner_launcher": str(task_root / "owner_eval" / "launcher.py"),
    }
    controller_root = prior_root / "controller" / arm

    def agent(job: Any) -> dict[str, Any]:
        return run_fixed_prior_agent_round(
            job,
            validate=_public_validator(
                contract=owner_contract,
                package_root=task_package_root,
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
            package_root=task_package_root,
            baseline_metric=baseline,
        ),
    )
    if status.get("status") != "complete":
        result: dict[str, object] = {
            "contract_version": "egab.ising_symmetry_prior_arm_result.v1",
            "status": "failed",
            "arm": arm,
            "task_id": TRIANGULAR_CRITICAL_TASK_ID,
            "development_only": True,
            "hidden_evaluation_used": False,
            "cell_status": status,
        }
        atomic_write_json(prior_root / f"{arm}_RESULT.json", result)
        return result

    frozen = Path(str(status["cell_root"])) / "rounds" / "round_001"
    hypothesis = _load(frozen / "scientific_hypothesis.json")
    trace = _load(frozen / "evidence_use_trace.json")
    evaluation = _load(frozen / "evaluation.json")
    agent_report = _load(frozen / "agent_report.json")
    method_source = (frozen / "method.py").read_text(encoding="utf-8")
    metrics = evaluation["metrics"]
    raw = _finite(metrics.get("raw_candidate_public_roc_auc"))
    final = _finite(metrics.get("public_selected_final_roc_auc"))
    card = _load(resources.arm_bundle / "task_start_prior.json")
    factor = card["factors"][0]
    used_ids = trace.get("property_ids_used")
    property_used = (
        trace.get("prior_decision") in {"used", "modified"}
        and isinstance(used_ids, list)
        and "P001" in used_ids
    )
    result = {
        "contract_version": "egab.ising_symmetry_prior_arm_result.v1",
        "status": "complete",
        "task_id": TRIANGULAR_CRITICAL_TASK_ID,
        "framework": "autoresearch",
        "arm": arm,
        "model": agent_report.get("model"),
        "reasoning_effort": agent_report.get("reasoning_effort"),
        "model_invocations": agent_report.get("model_invocations"),
        "model_tokens": agent_report.get("model_tokens"),
        "prior_probability_true": factor["probability_true"],
        "factor_text_sha256": card["factor_text_sha256"],
        "prior_decision": trace.get("prior_decision"),
        "property_ids_used": used_ids,
        "z2_property_used": property_used,
        "symmetry_route_implemented": symmetry_route_collision(
            hypothesis, method_source
        ),
        "sign_reversed_score_weight": _sign_reversed_score_weight(hypothesis),
        "baseline_public_roc_auc": baseline,
        "raw_first_hypothesis_public_roc_auc": raw,
        "public_selected_final_roc_auc": final,
        "raw_candidate_invalid": metrics.get("raw_candidate_invalid"),
        "hypothesis": hypothesis,
        "evidence_use_trace": trace,
        "cell_status": status,
        "proposal_space": "open",
        "candidate_set_supplied": False,
        "online_prior_update": False,
        "hidden_evaluation_used": False,
        "development_only": True,
        "paper_evidence": False,
    }
    atomic_write_json(prior_root / f"{arm}_RESULT.json", result)
    return result


def analyze(
    prior_root: Path, *, native_screen_result: Path | None = None
) -> dict[str, object]:
    prior_root = prior_root.expanduser().resolve()
    rows = {arm: _load(prior_root / f"{arm}_RESULT.json") for arm in ARMS}
    if any(row.get("status") != "complete" for row in rows.values()):
        raise ValueError("both Ising prior arms must complete before analysis")
    factor_hashes = {str(row.get("factor_text_sha256")) for row in rows.values()}
    if len(factor_hashes) != 1:
        raise ValueError("Ising prior arms do not share factor text")
    uniform = rows["UNIFORM_PRIOR"]
    literature = rows["LITERATURE_PRIOR"]
    uniform_raw = _finite(uniform.get("raw_first_hypothesis_public_roc_auc"))
    literature_raw = _finite(literature.get("raw_first_hypothesis_public_roc_auc"))
    delta = (
        literature_raw - uniform_raw
        if literature_raw is not None and uniform_raw is not None
        else None
    )
    native_raw = None
    if native_screen_result is not None:
        native = _load(native_screen_result.expanduser().resolve())
        if (
            native.get("status") != "complete"
            or native.get("task_id") != TRIANGULAR_CRITICAL_TASK_ID
            or native.get("hidden_evaluation_used") is not False
        ):
            raise ValueError("invalid Native screen result")
        native_raw = _finite(native.get("raw_candidate_public_roc_auc"))
    literature_minus_native = (
        literature_raw - native_raw
        if literature_raw is not None and native_raw is not None
        else None
    )
    mechanism_separated = bool(literature["symmetry_route_implemented"]) and not bool(
        uniform["symmetry_route_implemented"]
    )
    uniform_weight = _finite(uniform.get("sign_reversed_score_weight"))
    if uniform_weight is None:
        uniform_weight = _sign_reversed_score_weight(uniform.get("hypothesis"))
    literature_weight = _finite(literature.get("sign_reversed_score_weight"))
    if literature_weight is None:
        literature_weight = _sign_reversed_score_weight(literature.get("hypothesis"))
    route_intensity_separated = (
        uniform_weight is not None
        and literature_weight is not None
        and not math.isclose(uniform_weight, literature_weight, abs_tol=1e-12)
    )
    prior_response_separated = (
        mechanism_separated
        or route_intensity_separated
        or uniform.get("prior_decision") != literature.get("prior_decision")
    )
    if delta is None:
        decision = "inconclusive_invalid_candidate"
    elif delta >= 0.002 and prior_response_separated and literature["z2_property_used"]:
        decision = "positive_development_signal"
    elif delta <= -0.002:
        decision = "negative_development_signal"
    elif mechanism_separated:
        decision = "mechanism_separation_without_metric_gain"
    else:
        decision = "no_identifiable_probability_effect"
    result = {
        "contract_version": "egab.ising_symmetry_prior_screen_analysis.v1",
        "status": "complete",
        "decision": decision,
        "task_id": TRIANGULAR_CRITICAL_TASK_ID,
        "primary_endpoint": "raw_first_hypothesis_public_roc_auc",
        "uniform_raw_public_roc_auc": uniform_raw,
        "literature_raw_public_roc_auc": literature_raw,
        "literature_minus_uniform_raw_roc_auc": delta,
        "native_raw_public_roc_auc": native_raw,
        "literature_minus_native_raw_roc_auc": literature_minus_native,
        "uniform_z2_property_used": uniform["z2_property_used"],
        "literature_z2_property_used": literature["z2_property_used"],
        "uniform_symmetry_route_implemented": uniform["symmetry_route_implemented"],
        "literature_symmetry_route_implemented": literature[
            "symmetry_route_implemented"
        ],
        "mechanism_separated": mechanism_separated,
        "uniform_sign_reversed_score_weight": uniform_weight,
        "literature_sign_reversed_score_weight": literature_weight,
        "route_intensity_separated": route_intensity_separated,
        "prior_response_separated": prior_response_separated,
        "factor_text_matched": True,
        "probability_assignment_only_difference": True,
        "candidate_set_supplied": False,
        "hidden_evaluation_used": False,
        "development_only": True,
        "paper_evidence": False,
        "probability_effect_confirmatory_allowed": (
            decision == "positive_development_signal"
        ),
        "system_superiority_confirmatory_allowed": (
            literature_minus_native is not None and literature_minus_native >= 0.002
        ),
        "system_superiority_over_native_supported": (
            literature_minus_native is not None and literature_minus_native > 0.0
        ),
        "arms": rows,
    }
    atomic_write_json(prior_root / "ISING_SYMMETRY_PRIOR_SCREEN_ANALYSIS.json", result)
    lines = [
        "# Ising Z2 Property-Prior Development Screen",
        "",
        f"- Decision: `{decision}`",
        f"- Uniform raw public ROC-AUC: `{uniform_raw}`",
        f"- Literature raw public ROC-AUC: `{literature_raw}`",
        f"- Literature minus uniform: `{delta}`",
        f"- Native raw public ROC-AUC: `{native_raw}`",
        f"- Literature minus Native: `{literature_minus_native}`",
        f"- Uniform implemented symmetry route: `{str(uniform['symmetry_route_implemented']).lower()}`",
        f"- Literature implemented symmetry route: `{str(literature['symmetry_route_implemented']).lower()}`",
        f"- Uniform sign-reversed score weight: `{uniform_weight}`",
        f"- Literature sign-reversed score weight: `{literature_weight}`",
        "- Hidden evaluation used: `false`",
        "- Evidence tier: `development only`",
        "",
    ]
    (prior_root / "ISING_SYMMETRY_PRIOR_SCREEN_ANALYSIS.md").write_text(
        "\n".join(lines), encoding="utf-8", newline="\n"
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run-arm")
    run.add_argument("--prior-root", type=Path, required=True)
    run.add_argument("--task-package-root", type=Path, required=True)
    run.add_argument("--arm", choices=ARMS, required=True)
    run.add_argument("--codex-binary", type=Path, required=True)
    run.add_argument("--execution-codex-home", type=Path, required=True)
    run.add_argument("--python", type=Path, required=True)
    run.add_argument("--autoresearch-root", type=Path, required=True)
    run.add_argument("--deepscientist-src", type=Path, required=True)
    run.add_argument("--deepscientist-home-template", type=Path, required=True)
    analysis = commands.add_parser("analyze")
    analysis.add_argument("--prior-root", type=Path, required=True)
    analysis.add_argument("--native-screen-result", type=Path)
    args = parser.parse_args(argv)
    if args.command == "analyze":
        result = analyze(
            args.prior_root, native_screen_result=args.native_screen_result
        )
    else:
        result = run_arm(
            prior_root=args.prior_root,
            task_package_root=args.task_package_root,
            arm=args.arm,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            autoresearch_root=args.autoresearch_root,
            deepscientist_src=args.deepscientist_src,
            deepscientist_home_template=args.deepscientist_home_template,
        )
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if result.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
