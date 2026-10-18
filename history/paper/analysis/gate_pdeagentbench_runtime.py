"""Zero-call oracle, independent solver, and evaluator-support admission checks."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.run_prior_vectorization_autoresearch import atomic_write_json, atomic_write_text

COMMIT = "0ba9853f82a78196796fa4eeaf0951eb4c000a00"


def digest(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fixed_support_error(prediction, reference):
    prediction, reference = np.asarray(prediction), np.asarray(reference)
    if prediction.shape != reference.shape or np.iscomplexobj(prediction):
        return {"valid": False, "reason": "shape_or_type_mismatch", "rel_l2": None}
    support = np.isfinite(reference)
    count = int(support.sum())
    finite = int(np.isfinite(prediction[support]).sum())
    if not count or finite != count:
        return {"valid": False, "reason": "missing_required_points", "domain_points": count,
                "finite_prediction_points": finite, "rel_l2": None}
    difference = prediction[support] - reference[support]
    denominator = np.linalg.norm(reference[support])
    error = float(np.linalg.norm(difference) / denominator if denominator >= 1e-15 else np.linalg.norm(difference))
    return {"valid": bool(np.isfinite(error)), "domain_points": count,
            "finite_prediction_points": finite, "rel_l2": error}


def run(args):
    checkout, output = args.checkout.resolve(), args.output_root.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("Admission output root must be fresh")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    if revision != COMMIT:
        raise ValueError("Checkout does not match the previously audited commit")
    output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(checkout))
    from pdebench.oracle import OracleSolver
    from pdebench.oracle._types import compute_rel_L2_grid
    from pdebench.sandbox.executor import _build_agent_case_spec, execute_agent_function

    cases_path = checkout / "data" / "benchmark_v2.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text().splitlines() if line.strip()]
    case = next(row for row in cases if row["id"] == "poisson_basic")
    public = _build_agent_case_spec(case)
    atomic_write_json(output / "agent_case.json", public)
    atomic_write_json(output / "oracle_case.json", case)
    versions = {name: importlib.metadata.version(name) for name in
                ("fenics-dolfinx", "fenics-ufl", "mpi4py", "petsc4py", "numpy", "sympy", "scipy")}
    prefix = Path(sys.prefix)
    package_files = sorted((prefix / "conda-meta").glob("*.json"))
    atomic_write_json(output / "environment_lock.json", {
        "python": sys.version, "prefix": str(prefix), "packages": versions,
        "conda_packages": [json.loads(path.read_text()) for path in package_files],
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "thread_limits": {name: os.getenv(name) for name in
                          ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")},
    })
    started = time.monotonic()
    oracle = OracleSolver().solve(case["oracle_config"])
    if not np.isfinite(oracle.reference).all():
        raise ValueError("Unit-square oracle has nonfinite reference points")
    np.savez(output / "oracle_reference.npz", u=oracle.reference)
    oracle_record = {"case_id": case["id"], "reference_shape": list(oracle.reference.shape),
                     "baseline_error": oracle.baseline_error, "baseline_time": oracle.baseline_time,
                     "wall_seconds": time.monotonic() - started, "solver_info": oracle.solver_info,
                     "num_dofs": int(oracle.num_dofs)}
    atomic_write_json(output / "oracle_result.json", oracle_record)
    reference_source = ROOT / "paper" / "analysis" / "pde_poisson_reference.py"
    reference = execute_agent_function(reference_source, output / "reference_solver", case, timeout_sec=180)
    atomic_write_json(output / "reference_execution.json", reference.to_dict())
    if not reference.success:
        raise ValueError(f"Independent reference failed: {reference.error_message}")
    prediction = np.load(reference.solution_file)["u"]
    checked = fixed_support_error(prediction, oracle.reference)
    threshold = max(oracle.baseline_error * case["evaluation_config"]["accuracy_tolerance"], 1e-6)
    if not checked["valid"] or checked["rel_l2"] > threshold:
        raise ValueError("Independent reference does not pass the existing accuracy threshold")
    malformed = output / "malformed_solver.py"
    atomic_write_text(malformed, "def solve(case_spec):\n    return {'u': [[0.0]], 'solver_info': {}}\n")
    rejection = execute_agent_function(malformed, output / "malformed_solver", case, timeout_sec=30)
    atomic_write_json(output / "malformed_execution.json", rejection.to_dict())
    if rejection.success:
        raise ValueError("Malformed solver was accepted")

    # A score must not let a submitted NaN pattern choose which points count.
    sparse = np.full_like(oracle.reference, np.nan)
    index = np.unravel_index(np.argmax(np.abs(oracle.reference)), oracle.reference.shape)
    sparse[index] = oracle.reference[index]
    np.savez(output / "sparse_mask_probe.npz", u=sparse)
    legacy_error = compute_rel_L2_grid(sparse, oracle.reference)
    sparse_check = fixed_support_error(sparse, oracle.reference)
    atomic_write_json(output / "mask_probe.json", {
        "origin": "local adversarial mutation of oracle, not a generated agent or efficacy result",
        "reference_points": int(np.isfinite(oracle.reference).sum()), "candidate_finite_points": 1,
        "upstream_rel_l2": legacy_error, "upstream_accuracy_pass": legacy_error <= threshold,
        "fixed_support": sparse_check,
    })
    result = {"schema": "egab.pdeagentbench_runtime_gate.v1", "date_utc": datetime.now(timezone.utc).isoformat(),
              "model_calls": 0, "commit": COMMIT, "case_id": case["id"],
              "status": "runtime_and_reference_ready_evaluator_amendment_required",
              "oracle": oracle_record, "independent_reference": checked, "accuracy_threshold": threshold,
              "malformed_rejected": not rejection.success,
              "candidate_mask_bias_reproduced": legacy_error == 0 and not sparse_check["valid"],
              "license": {"readme_explicit_license": "CC BY 4.0", "license_file_present": (checkout / "LICENSE").exists(),
                          "scope": "local attributed research; no upstream asset redistribution"},
              "versions": versions, "source_hashes": {
                  "benchmark": digest(cases_path), "README": digest(checkout / "README.md"),
                  "reference_solver": digest(reference_source), "gate": digest(__file__),
                  "oracle_metric": digest(checkout / "pdebench/oracle/_types.py"),
              },
              "claim_boundary": "One numerical execution gate and scorer probe; no prior or agent effect."}
    atomic_write_json(output / "runtime_gate.json", result)
    atomic_write_json(output / "artifact_manifest.json", {"files": {
        path.relative_to(output).as_posix(): digest(path) for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "artifact_manifest.json"
    }})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args)
    except Exception as exc:
        args.output_root.mkdir(parents=True, exist_ok=True)
        result = {"status": "failed", "model_calls": 0, "error_type": type(exc).__name__, "error": str(exc)}
        atomic_write_json(args.output_root / "runtime_failure.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
        raise
    print(json.dumps({key: result[key] for key in ("status", "model_calls", "case_id", "independent_reference",
                                                  "malformed_rejected", "candidate_mask_bias_reproduced")}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
