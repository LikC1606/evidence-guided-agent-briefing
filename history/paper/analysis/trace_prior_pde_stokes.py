"""Post-endpoint N/M replay: unchanged source, instrumented APIs, no gold scoring."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

import numpy as np

from run_prior_pde_screen import digest, execute, verify_plan
from scripts.run_prior_vectorization_autoresearch import atomic_write_json, atomic_write_text


HOOKS = r'''
import atexit
import json
import numpy as np
from dolfinx import fem as _trace_fem, geometry as _trace_geometry
from dolfinx.fem import petsc as _trace_petsc

_trace_events = []
_trace_original_solve = _trace_petsc.LinearProblem.solve
_trace_original_eval = _trace_fem.Function.eval
_trace_original_collisions = _trace_geometry.compute_colliding_cells
_trace_original_nan_to_num = np.nan_to_num

def _trace_array(values):
    array = np.asarray(values)
    finite = array[np.isfinite(array)]
    return {'shape': list(array.shape), 'finite_values': int(finite.size),
            'total_values': int(array.size),
            'minimum_finite': float(finite.min()) if finite.size else None,
            'maximum_finite': float(finite.max()) if finite.size else None}

def _trace_solve(self, *args, **kwargs):
    try:
        result = _trace_original_solve(self, *args, **kwargs)
    except Exception as error:
        _trace_events.append({'event': 'LinearProblem.solve', 'exception': type(error).__name__})
        raise
    solver = self.solver
    _trace_events.append({'event': 'LinearProblem.solve',
                          'ksp_type': solver.getType(), 'pc_type': solver.getPC().getType(),
                          'factor_solver_type': solver.getPC().getFactorSolverType(),
                          'converged_reason': solver.getConvergedReason(),
                          'iterations': solver.getIterationNumber(),
                          'residual_norm': solver.getResidualNorm(),
                          'solution': _trace_array(result.x.array)})
    return result

def _trace_eval(self, *args, **kwargs):
    try:
        result = _trace_original_eval(self, *args, **kwargs)
    except Exception as error:
        _trace_events.append({'event': 'Function.eval', 'exception': type(error).__name__})
        raise
    _trace_events.append({'event': 'Function.eval', 'values': _trace_array(result)})
    return result

def _trace_collisions(*args, **kwargs):
    result = _trace_original_collisions(*args, **kwargs)
    _trace_events.append({'event': 'compute_colliding_cells', 'point_count': len(args[2]),
                          'located_points': sum(len(result.links(i)) > 0 for i in range(len(args[2])))})
    return result

def _trace_nan_to_num(*args, **kwargs):
    _trace_events.append({'event': 'nan_to_num', 'input': _trace_array(args[0])})
    return _trace_original_nan_to_num(*args, **kwargs)

def _trace_save():
    with open('/work/output/trace.json', 'w') as handle:
        json.dump({'events': _trace_events}, handle, allow_nan=False, indent=2)

_trace_petsc.LinearProblem.solve = _trace_solve
_trace_fem.Function.eval = _trace_eval
_trace_geometry.compute_colliding_cells = _trace_collisions
np.nan_to_num = _trace_nan_to_num
atexit.register(_trace_save)
'''


def run(search_root, output_root):
    plan = verify_plan(search_root)
    complete = json.loads((search_root / "search_complete.json").read_text())
    if complete["request_count"] != 56 or complete["status"] != "complete":
        raise ValueError("Trace requires a completed original cohort")
    if output_root.exists():
        raise ValueError("Trace output must be fresh")
    output_root.mkdir(parents=True)
    bundle = output_root / "task_bundle"
    bundle.mkdir()
    atomic_write_text(bundle / "runner.py", HOOKS + "\n" + (search_root / "task_bundle/runner.py").read_text())
    shutil.copyfile(search_root / "task_bundle/stokes_basic.json", bundle / "stokes_basic.json")
    plan = {**plan, "execution": {**plan["execution"], "cpu": 3}}
    rows = []
    for arm in ("N", "M"):
        original = search_root / "runs/stokes_basic/draw-1" / arm
        source = original / "solution.py"
        relative = source.relative_to(search_root).as_posix()
        if digest(source) != complete["artifact_hashes"][relative]:
            raise ValueError("Original source changed")
        directory = output_root / arm
        directory.mkdir()
        shutil.copyfile(source, directory / "solution.py")
        feedback = execute(output_root, directory, plan, {"case_id": "stokes_basic"})
        trace_path = directory / "workspace/output/trace.json"
        if not trace_path.exists():
            raise ValueError(f"Trace was not delivered: {arm}")
        trace = json.loads(trace_path.read_text())
        equivalence = None
        replay_prediction = directory / "prediction.npz"
        if replay_prediction.exists():
            with np.load(replay_prediction, allow_pickle=False) as archive:
                replay_values = archive["u"]
            with np.load(original / "prediction.npz", allow_pickle=False) as archive:
                original_values = archive["u"]
            jointly_finite = np.isfinite(replay_values) & np.isfinite(original_values)
            equivalence = {
                "identical_including_nan": bool(np.array_equal(replay_values, original_values, equal_nan=True)),
                "jointly_finite_points": int(jointly_finite.sum()),
                "max_absolute_difference_jointly_finite": float(np.max(np.abs(replay_values[jointly_finite] - original_values[jointly_finite]))) if jointly_finite.any() else None,
            }
        rows.append({"arm": arm, "source_hash": digest(source), "copied_source_hash": digest(directory / "solution.py"),
                     "trace": trace, "replay_feedback": feedback, "output_equivalence": equivalence})
    result = {
        "schema": "egab.pde_stokes_execution_trace.v1", "model_calls": 0, "candidate_replays": 2,
        "freeze_hash": plan["freeze_hash"], "trace_script_hash": digest(Path(__file__).resolve()),
        "original_search_complete_hash": digest(search_root / "search_complete.json"),
        "instrumented_runner_hash": digest(bundle / "runner.py"), "execution_settings": plan["execution"],
        "rows": rows,
        "interpretation": "Post-hoc instrumented replay on CPU 3; no source repair, reference scoring, original endpoint replacement, or treatment mediation claim.",
    }
    atomic_write_json(output_root / "trace_summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.search_root.resolve(), args.output_root.resolve()), indent=2))


if __name__ == "__main__":
    main()
