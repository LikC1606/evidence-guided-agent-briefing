"""Observe unchanged Stokes proposals in fresh, isolated executions; no LLM calls."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
COHORT = ROOT / "artifacts/pde-failure-conditioned-prior-20261008"
CELLS = ("stokes_basic/draw-0/A", "stokes_basic/draw-1/N",
         "stokes_basic/draw-1/A", "stokes_basic/draw-1/S")
sys.path.insert(0, str(ROOT / "paper/analysis"))
import run_prior_pde_screen as core

# These observers never change solver options, arrays, or return values.
# Runtime evidence is written even when the proposal raises an exception.
OBSERVER = '''
    from dolfinx import fem as observed_fem
    from dolfinx.fem import petsc as observed_petsc
    audit = {"linear_solves": [], "eval_calls": 0, "eval_errors": 0,
             "eval_values": 0, "eval_finite_values": 0}
    original_solve = observed_petsc.LinearProblem.solve
    original_eval = observed_fem.Function.eval

    def observed_solve(problem, *arguments, **keywords):
        field = original_solve(problem, *arguments, **keywords)
        reason = int(problem.solver.getConvergedReason())
        residual = float(problem.solver.getResidualNorm())
        fields = field if isinstance(field, (list, tuple)) else [field]
        total = sum(int(f.x.array.size) for f in fields)
        finite = sum(int(np.isfinite(f.x.array).sum()) for f in fields)
        audit["linear_solves"].append({
            "convergence_reason": reason,
            "residual_norm": residual if np.isfinite(residual) else None,
            "solution_values": total, "finite_solution_values": finite,
            "factor_solver_type": problem.solver.getPC().getFactorSolverType(),
        })
        return field

    def observed_eval(function, *arguments, **keywords):
        audit["eval_calls"] += 1
        try:
            values = original_eval(function, *arguments, **keywords)
        except Exception:
            audit["eval_errors"] += 1
            raise
        audit["eval_values"] += int(np.asarray(values).size)
        audit["eval_finite_values"] += int(np.isfinite(values).sum())
        return values

    observed_petsc.LinearProblem.solve = observed_solve
    observed_fem.Function.eval = observed_eval
'''

MUMPS_INTERVENTION = '''
    original_init = observed_petsc.LinearProblem.__init__

    def mumps_init(problem, *arguments, **keywords):
        options = dict(keywords.get("petsc_options") or {})
        if options.get("pc_type") != "lu":
            raise ValueError("backend intervention is scoped to LU proposals")
        options["pc_factor_mat_solver_type"] = "mumps"
        keywords["petsc_options"] = options
        return original_init(problem, *arguments, **keywords)

    observed_petsc.LinearProblem.__init__ = mumps_init
'''


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumps-intervention", action="store_true",
                        help="Explicit deterministic intervention on the LU backend, not an LLM arm.")
    args = parser.parse_args()
    plan = json.loads((COHORT / "plan.json").read_text())
    complete = json.loads((COHORT / "complete.json").read_text())
    if complete["recorded"] != plan["planned_requests"]:
        raise ValueError("the source cohort must be complete")
    name = "public_gate_mumps_intervention" if args.mumps_intervention else "public_gate_trace"
    output = COHORT / name
    if output.exists():
        raise ValueError("trace already started; use its records instead of overwriting")
    bundle = output / "task_bundle"
    bundle.mkdir(parents=True)
    runner_path = COHORT / "task_bundle/runner.py"
    original_runner = runner_path.read_text()
    anchor = '    solver = _get_solver_fn(_load_module(args.script))'
    call = '    result = solver(case_spec)'
    if original_runner.count(anchor) != 1 or original_runner.count(call) != 1:
        raise ValueError("unexpected public runner")
    observer = OBSERVER + (MUMPS_INTERVENTION if args.mumps_intervention else "")
    runner = original_runner.replace(anchor, observer + '\n' + anchor)
    runner = runner.replace(call, '''    try:
        result = solver(case_spec)
    finally:
        with open(f"{args.outdir}/runtime_audit.json", "w") as audit_file:
            json.dump(audit, audit_file, indent=2, allow_nan=False)''')
    (bundle / "runner.py").write_text(runner)
    shutil.copyfile(COHORT / "task_bundle/stokes_basic.json", bundle / "stokes_basic.json")
    manifest = {"source_freeze_sha256": plan["freeze_sha256"],
                "observer_script_sha256": digest(Path(__file__)),
                "original_runner_sha256": digest(runner_path),
                "observed_runner_sha256": digest(bundle / "runner.py"),
                "cells": list(CELLS), "model_requests": 0,
                "intervention": {"pc_factor_mat_solver_type": "mumps"} if args.mumps_intervention else None,
                "purpose": "Retrospective provenance diagnostic, not new experimental arms."}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + '\n')
    rows = []
    for cell in CELLS:
        source = COHORT / "runs" / cell
        source_result = json.loads((source / "result.json").read_text())
        if not source_result["program_valid"]:
            raise ValueError(f"trace expects an originally finite output: {cell}")
        directory = output / "runs" / cell
        directory.mkdir(parents=True)
        shutil.copyfile(source / "solution.py", directory / "solution.py")
        feedback = core.execute(output, directory, plan, {"case_id": "stokes_basic"})
        audit_path = directory / "workspace/output/runtime_audit.json"
        audit = json.loads(audit_path.read_text()) if audit_path.exists() else None
        same = False
        if (directory / "prediction.npz").exists():
            with np.load(source / "prediction.npz", allow_pickle=False) as archive:
                original_prediction = archive["u"]
            with np.load(directory / "prediction.npz", allow_pickle=False) as archive:
                replay_prediction = archive["u"]
            same = bool(np.array_equal(original_prediction, replay_prediction, equal_nan=True))
        solves = audit.get("linear_solves", []) if audit else []
        integrity = bool(solves and all(s["convergence_reason"] > 0
                         and s["solution_values"] > 0
                         and s["finite_solution_values"] == s["solution_values"] for s in solves))
        row = {"cell": cell, "solution_sha256": digest(source / "solution.py"),
               "unchanged_source": digest(source / "solution.py") == digest(directory / "solution.py"),
               "feedback": feedback, "runtime_audit": audit,
               "prediction_identical_to_original": same,
               "observed_solver_integrity": integrity,
               "diagnostic_only": True}
        if args.mumps_intervention:
            row["intervention"] = {"pc_factor_mat_solver_type": "mumps"}
        (directory / "trace_result.json").write_text(json.dumps(row, indent=2) + '\n')
        rows.append(row)
        print(json.dumps({"cell": cell, "same_output": same,
                          "solver_integrity": integrity, "runtime_audit": audit}), flush=True)
    (output / "analysis.json").write_text(json.dumps({"manifest": manifest, "rows": rows}, indent=2) + '\n')


if __name__ == "__main__":
    main()
