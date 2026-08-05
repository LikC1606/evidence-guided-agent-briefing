#!/usr/bin/env python3
"""Private numeric scorer for an isolated LLM-SRBench candidate."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np


MAX_ERROR = 1.0e12
ALLOWED_IMPORTS = {"math", "numpy", "scipy.special"}
FORBIDDEN_NAMES = {
    "__import__",
    "breakpoint",
    "compile",
    "delattr",
    "dir",
    "eval",
    "exec",
    "getattr",
    "globals",
    "help",
    "input",
    "locals",
    "object",
    "open",
    "setattr",
    "type",
    "vars",
}
FORBIDDEN_ATTRIBUTES = {
    "core",
    "ctypeslib",
    "dump",
    "dumps",
    "f2py",
    "fromfile",
    "genfromtxt",
    "io",
    "lib",
    "load",
    "load_library",
    "loads",
    "loadtxt",
    "memmap",
    "npyio",
    "open",
    "save",
    "savetxt",
    "testing",
    "tofile",
}


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def audit_candidate_source(source: str) -> list[str]:
    """Reject file, process, network, reflection, and dynamic-code access."""

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax_error:{exc.msg}"]
    violations: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    violations.add(f"forbidden_import:{alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module not in ALLOWED_IMPORTS:
                violations.add(f"forbidden_import:{module}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            violations.add(f"forbidden_name:{node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                violations.add("forbidden_dunder_attribute")
            if node.attr in FORBIDDEN_ATTRIBUTES:
                violations.add(f"forbidden_attribute:{node.attr}")
    return sorted(violations)


def _load_predictor(path: Path):
    source = path.read_text(encoding="utf-8")
    violations = audit_candidate_source(source)
    if violations:
        raise ValueError(";".join(violations))
    module_name = f"egab_llm_srbench_candidate_{time.time_ns()}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ValueError("candidate module could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    predictor = getattr(module, "predict", None)
    if not callable(predictor):
        raise ValueError("solution.py must define callable predict(X)")
    return predictor


def _invalid_metrics(error: str) -> dict[str, Any]:
    return {
        "valid": False,
        "nmse": MAX_ERROR,
        "r2": -MAX_ERROR,
        "acc_0_1": 0,
        "max_relative_error": MAX_ERROR,
        "num_eval_points": 0,
        "error": error[:1000],
    }


def compute_metrics(predictor, X: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    try:
        predicted = np.asarray(predictor(X.copy()), dtype=np.float64).reshape(-1)
    except Exception as exc:  # The private endpoint records candidate failures.
        return _invalid_metrics(f"prediction_error:{type(exc).__name__}:{exc}")
    expected = np.asarray(y, dtype=np.float64).reshape(-1)
    if predicted.shape != expected.shape:
        return _invalid_metrics(
            f"shape_mismatch:predicted={predicted.shape}:expected={expected.shape}"
        )
    if not np.all(np.isfinite(predicted)):
        return _invalid_metrics("nonfinite_prediction")
    residual = expected - predicted
    variance_sum = float(np.sum((expected - float(np.mean(expected))) ** 2))
    if variance_sum <= 0.0 or not math.isfinite(variance_sum):
        return _invalid_metrics("invalid_target_variance")
    squared_error = float(np.sum(residual**2))
    nmse = squared_error / variance_sum
    denominator = np.maximum(np.abs(expected), np.finfo(np.float64).eps)
    max_relative_error = float(np.max(np.abs(residual) / denominator))
    return {
        "valid": True,
        "nmse": float(nmse),
        "r2": float(1.0 - nmse),
        "acc_0_1": int(max_relative_error <= 0.1),
        "max_relative_error": max_relative_error,
        "num_eval_points": int(expected.size),
        "error": None,
    }


def score_candidate(
    *, candidate: Path, owner_root: Path, phase: str
) -> dict[str, Any]:
    if phase not in {"smoke", "development", "final"}:
        raise ValueError(f"unsupported owner phase: {phase}")
    config = json.loads((owner_root / "owner_config.json").read_text(encoding="utf-8"))
    split_name = "public_validation.npz" if phase != "final" else "hidden_test.npz"
    with np.load(owner_root / split_name, allow_pickle=False) as split:
        X = np.asarray(split["X"], dtype=np.float64)
        y = np.asarray(split["y"], dtype=np.float64)
    started = time.perf_counter()
    try:
        predictor = _load_predictor(candidate)
        metrics = compute_metrics(predictor, X, y)
    except (OSError, ValueError) as exc:
        metrics = _invalid_metrics(f"candidate_rejected:{type(exc).__name__}:{exc}")
    candidate_seconds = time.perf_counter() - started
    starter = _load_predictor(owner_root / "starter.py")
    starter_metrics = compute_metrics(starter, X, y)
    if metrics["valid"] and starter_metrics["valid"]:
        ratio = (float(starter_metrics["nmse"]) + 1.0e-12) / (
            float(metrics["nmse"]) + 1.0e-12
        )
        log10_gain = math.log10(max(ratio, 1.0e-300))
    else:
        log10_gain = -MAX_ERROR
    return {
        "contract_version": "egab.llm_srbench_owner_metrics.v1",
        "status": "ok" if metrics["valid"] else "invalid_candidate",
        "task_id": config["task_id"],
        "phase": phase,
        "metric_source": "official_llm_srbench_numeric_split",
        "metrics": metrics,
        "starter_metrics": starter_metrics,
        "log10_nmse_gain_over_starter": float(log10_gain),
        "candidate_wall_time_seconds": candidate_seconds,
        "target_expression_exposed": False,
    }


def decide_native_screen(
    records: list[dict[str, Any]],
    *,
    max_round_seconds: float = 180.0,
    saturation_nmse: float = 1.0e-6,
    minimum_log10_gain: float = 0.25,
) -> dict[str, Any]:
    """Admit tasks with measurable hidden headroom after the first native round."""

    round1_rows = [row for row in records if row.get("phase") == "round1_hidden"]
    if len(round1_rows) != 1:
        return {
            "admitted": False,
            "decision": "reject_missing_single_round1_hidden_metric",
        }
    round1 = round1_rows[0]
    if float(round1.get("round_wall_time_seconds", MAX_ERROR)) > max_round_seconds:
        return {"admitted": False, "decision": "reject_round1_runtime_budget"}
    metrics = round1.get("metrics", {})
    if not isinstance(metrics, dict) or metrics.get("valid") is not True:
        return {"admitted": False, "decision": "reject_invalid_native_candidate"}
    nmse = float(metrics.get("nmse", MAX_ERROR))
    if int(metrics.get("acc_0_1", 0)) == 1 and nmse <= saturation_nmse:
        return {"admitted": False, "decision": "reject_native_turn1_saturation"}
    round1_gain = float(
        round1.get("log10_nmse_gain_over_starter", -MAX_ERROR)
    )
    if round1_gain < minimum_log10_gain:
        return {"admitted": False, "decision": "reject_no_native_turn1_progress"}
    decision = {
        "admitted": True,
        "decision": "admit_startup_prior_feasibility_stage",
        "round1_hidden_nmse": nmse,
        "round1_hidden_acc_0_1": int(metrics.get("acc_0_1", 0)),
        "round1_hidden_log10_nmse_gain_over_starter": round1_gain,
    }
    final_rows = [row for row in records if row.get("phase") == "final"]
    if len(final_rows) == 1:
        final = final_rows[0]
        final_metrics = final.get("metrics", {})
        if isinstance(final_metrics, dict) and final_metrics.get("valid") is True:
            final_nmse = float(final_metrics.get("nmse", MAX_ERROR))
            decision.update(
                {
                    "round2_hidden_nmse": final_nmse,
                    "round2_hidden_acc_0_1": int(
                        final_metrics.get("acc_0_1", 0)
                    ),
                    "native_reaches_round2_saturation": bool(
                        int(final_metrics.get("acc_0_1", 0)) == 1
                        and final_nmse <= saturation_nmse
                    ),
                }
            )
    return decision


def build_egab_lite_native_screen_artifact(
    *,
    reclassification: dict[str, Any],
    trial_manifest: dict[str, Any],
    problem_name: str,
    reclassification_sha256: str,
    trial_manifest_sha256: str,
    max_round_seconds: float = 180.0,
    saturation_nmse: float = 1.0e-6,
    minimum_log10_gain: float = 0.25,
) -> dict[str, Any]:
    """Normalize a legacy Native trial plus its withheld round-1 shadow score."""

    if reclassification.get("contract_version") != (
        "egab.llm_srbench_native_screen_reclassification.v2"
    ):
        raise ValueError("expected the v2 native-screen reclassification")
    if reclassification.get("hidden_feedback_revealed_to_agent") is not False:
        raise ValueError("round-1 hidden feedback must remain withheld from the agent")
    if reclassification.get("paper_endpoint_counted") is not False:
        raise ValueError("native screening evidence must not be a counted paper endpoint")
    if not all(
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value.lower())
        for value in (reclassification_sha256, trial_manifest_sha256)
    ):
        raise ValueError("source artifact hashes must be SHA-256 hex digests")

    rows = reclassification.get("rows")
    if not isinstance(rows, list):
        raise ValueError("reclassification.rows must be a list")
    matches = [row for row in rows if row.get("problem_name") == problem_name]
    if len(matches) != 1:
        raise ValueError("expected exactly one reclassification row for the problem")
    row = matches[0]
    task_id = str(row.get("task_id", ""))
    trial_id = str(row.get("trial_id", ""))
    if not task_id or not trial_id:
        raise ValueError("selected reclassification row is missing task or trial identity")

    build_manifest = trial_manifest.get("source_build_manifest")
    if not isinstance(build_manifest, dict):
        raise ValueError("trial manifest is missing its source build manifest")
    identity_checks = {
        "trial_task": trial_manifest.get("task_id") == task_id,
        "trial_id": trial_manifest.get("trial_id") == trial_id,
        "build_task": build_manifest.get("task_id") == task_id,
        "build_problem": build_manifest.get("problem_name") == problem_name,
    }
    if not all(identity_checks.values()):
        raise ValueError("native-screen source artifact identities do not match")
    if (
        trial_manifest.get("status") != "complete"
        or trial_manifest.get("condition") != "NATIVE_screen_only"
        or trial_manifest.get("counted") is not False
        or trial_manifest.get("prior_mounted") is not False
        or trial_manifest.get("failure") is not None
    ):
        raise ValueError("legacy trial is not a clean completed Native screen")
    if (
        build_manifest.get("proposal_space") != "open_equation_program"
        or build_manifest.get("target_expression_visible_in_agent_seed") is not False
    ):
        raise ValueError("Native screen did not preserve the open, answer-blind task")

    round1 = row.get("round1_hidden")
    round2 = row.get("round2_hidden")
    if not isinstance(round1, dict):
        raise ValueError("selected row is missing its round-1 hidden endpoint")
    if round1.get("revealed_to_agent") is not False:
        raise ValueError("round-1 hidden feedback was revealed to the agent")
    if round1.get("target_expression_exposed") is not False:
        raise ValueError("target expression was exposed during Native screening")
    records = [round1]
    if isinstance(round2, dict):
        if round2.get("target_expression_exposed") is not False:
            raise ValueError("target expression was exposed during Native screening")
        records.append(round2)
    decision = decide_native_screen(
        records,
        max_round_seconds=max_round_seconds,
        saturation_nmse=saturation_nmse,
        minimum_log10_gain=minimum_log10_gain,
    )
    if decision.get("admitted") is not True:
        raise ValueError(f"Native startup window was not admitted: {decision['decision']}")
    recorded_decision = row.get("startup_headroom_decision")
    if not isinstance(recorded_decision, dict) or (
        recorded_decision.get("decision") != decision.get("decision")
    ):
        raise ValueError("recomputed and recorded startup-headroom decisions differ")

    metrics = round1["metrics"]
    round1_nmse = float(metrics["nmse"])
    round1_gain = float(round1["log10_nmse_gain_over_starter"])
    round1_seconds = float(round1["round_wall_time_seconds"])
    saturated_by_round1 = bool(
        int(metrics.get("acc_0_1", 0)) == 1 and round1_nmse <= saturation_nmse
    )
    return {
        "contract_version": "egab.egab_lite_native_screen.v2",
        "task_id": task_id,
        "trial_id": trial_id,
        "problem_name": problem_name,
        "status": "passed",
        "screening_evidence": True,
        "paper_endpoint_counted": False,
        "proposal_space": "open_equation_program",
        "native_headroom_valid": True,
        "round1_meaningful_progress": round1_gain >= minimum_log10_gain,
        "saturated_by_round1": saturated_by_round1,
        "round1_runtime_within_budget": round1_seconds <= max_round_seconds,
        "round1_owner_endpoint_valid": bool(
            round1.get("status") == "ok"
            and metrics.get("valid") is True
            and round1.get("metric_source")
            == "official_llm_srbench_numeric_split"
        ),
        "round1_hidden_feedback_revealed_to_agent": False,
        "native_reaches_round2_saturation": bool(
            decision.get("native_reaches_round2_saturation", False)
        ),
        "treatment_outcomes_seen": False,
        "target_expression_exposed": False,
        "thresholds": {
            "maximum_round1_wall_time_seconds": max_round_seconds,
            "minimum_round1_log10_nmse_gain": minimum_log10_gain,
            "round1_saturation_nmse": saturation_nmse,
        },
        "round1_hidden_metrics": {
            "nmse": round1_nmse,
            "acc_0_1": int(metrics.get("acc_0_1", 0)),
            "log10_nmse_gain_over_starter": round1_gain,
            "round_wall_time_seconds": round1_seconds,
        },
        "startup_headroom_decision": decision,
        "source_artifacts": {
            "reclassification_sha256": reclassification_sha256.lower(),
            "trial_manifest_sha256": trial_manifest_sha256.lower(),
            "source_trial_contract_version": trial_manifest.get("contract_version"),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--owner-root", type=Path, required=True)
    parser.add_argument("--phase", choices=["smoke", "development", "final"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = score_candidate(
        candidate=args.workspace.resolve() / "solution.py",
        owner_root=args.owner_root.resolve(),
        phase=args.phase,
    )
    _write_json(args.output.resolve(), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
