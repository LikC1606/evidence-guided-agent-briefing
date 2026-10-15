"""Observe Stokes calibration convergence and a zero-field accuracy control."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.run_prior_vectorization_autoresearch import atomic_write_json, atomic_write_text
from gate_pdeagentbench_runtime import COMMIT, fixed_support_error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_root.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("Diagnosis root must be fresh")
    output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(args.checkout.resolve()))
    from pdebench.oracle import OracleSolver
    from pdebench.oracle import stokes
    from pdebench.sandbox.executor import execute_agent_function

    original = stokes.LinearProblem
    linear_records = []

    class ObservedProblem(original):
        def solve(self):
            solution = super().solve()
            solver = self.solver
            linear_records.append({"reason": int(solver.getConvergedReason()),
                                   "iterations": int(solver.getIterationNumber()),
                                   "residual_norm": float(solver.getResidualNorm()),
                                   "ksp_type": solver.getType(), "pc_type": solver.getPC().getType()})
            return solution

    stokes.LinearProblem = ObservedProblem
    cases = [json.loads(line) for line in (args.checkout / "data/benchmark_v2.jsonl").read_text().splitlines() if line.strip()]
    zero = output / "zero_solver.py"
    atomic_write_text(zero, """import numpy as np
def solve(case_spec):
    grid = case_spec['output']['grid']
    return {'u': np.zeros((grid['ny'], grid['nx'])),
            'solver_info': {'mesh_resolution': 1, 'element_degree': 1,
                            'ksp_type': 'none', 'pc_type': 'none', 'rtol': 1e-10}}
""")
    results = []
    for case_id in ("stokes_basic", "stokes_low_viscosity"):
        case = next(row for row in cases if row["id"] == case_id)
        linear_records.clear()
        oracle = OracleSolver().solve(case["oracle_config"])
        np.savez(output / f"{case_id}_reference.npz", u=oracle.reference)
        threshold = max(1e-6, case["evaluation_config"]["accuracy_tolerance"] * oracle.baseline_error)
        execution = execute_agent_function(zero, output / case_id / "zero", case, timeout_sec=30)
        checked = fixed_support_error(np.load(execution.solution_file)["u"], oracle.reference) if execution.success else None
        results.append({"case_id": case_id, "oracle_error": oracle.baseline_error,
                        "oracle_seconds": oracle.baseline_time, "accuracy_threshold": threshold,
                        "oracle_linear_solves": list(linear_records),
                        "zero_execution_valid": execution.success,
                        "zero_fixed_support": checked,
                        "zero_accuracy_pass": bool(checked and checked["valid"] and checked["rel_l2"] <= threshold),
                        "zero_runtime_pass": bool(execution.success and execution.t_agent_run <=
                                                  case["evaluation_config"]["time_tolerance"] * oracle.baseline_time),
                        "zero_solve_seconds": execution.t_agent_run})
        atomic_write_json(output / "diagnosis.json", {"commit": COMMIT, "model_calls": 0,
                          "probe_role": "local adversarial zero-field control; not an agent submission",
                          "results": results,
                          "source_sha256": "sha256:" + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    print(json.dumps({"model_calls": 0, "results": results}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
