"""Post-hoc single-field factor-backend interventions on saved Stokes code."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import shutil

from run_prior_pde_screen import digest, execute, verify_plan
from scripts.run_prior_vectorization_autoresearch import atomic_write_json, atomic_write_text
from trace_prior_pde_stokes import HOOKS


def intervene(source, backend):
    tree = ast.parse(source)
    options = [keyword.value for node in ast.walk(tree) if isinstance(node, ast.Call)
               and ast.unparse(node.func).endswith("LinearProblem")
               for keyword in node.keywords if keyword.arg == "petsc_options"]
    if len(options) != 1 or not isinstance(options[0], ast.Dict):
        raise ValueError("Expected one explicit LinearProblem options dictionary")
    options = options[0]
    indices = [i for i, key in enumerate(options.keys)
               if isinstance(key, ast.Constant) and key.value == "pc_factor_mat_solver_type"]
    if len(indices) > 1:
        raise ValueError("Duplicate factor backend option")
    if backend == "mumps":
        if indices:
            raise ValueError("MUMPS addition requires an absent backend option")
        options.keys.append(ast.Constant("pc_factor_mat_solver_type"))
        options.values.append(ast.Constant("mumps"))
    else:
        if len(indices) != 1 or options.values[indices[0]].value != "mumps":
            raise ValueError("Removal requires the saved MUMPS option")
        index = indices[0]
        del options.keys[index]
        del options.values[index]
    changed = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
    if ast.dump(ast.parse(changed), include_attributes=False) != ast.dump(tree, include_attributes=False):
        raise ValueError("Serialized intervention changes the altered AST")
    return changed


def run(search_root, output_root):
    plan = verify_plan(search_root)
    completion = json.loads((search_root / "search_complete.json").read_text())
    if completion["status"] != "complete" or completion["request_count"] != 56:
        raise ValueError("Probe requires a complete original study")
    if output_root.exists():
        raise ValueError("Probe output must be fresh")
    output_root.mkdir(parents=True)
    bundle = output_root / "task_bundle"
    bundle.mkdir()
    atomic_write_text(bundle / "runner.py", HOOKS + "\n" + (search_root / "task_bundle/runner.py").read_text())
    shutil.copyfile(search_root / "task_bundle/stokes_basic.json", bundle / "stokes_basic.json")
    plan = {**plan, "execution": {**plan["execution"], "cpu": 3}}
    rows = []
    for arm, backend in (("N", "mumps"), ("M", "default")):
        source_path = search_root / "runs/stokes_basic/draw-1" / arm / "solution.py"
        if digest(source_path) != completion["artifact_hashes"][source_path.relative_to(search_root).as_posix()]:
            raise ValueError("Saved source changed")
        directory = output_root / f"{arm}_{backend}"
        directory.mkdir()
        changed = intervene(source_path.read_text(), backend)
        atomic_write_text(directory / "solution.py", changed)
        feedback = execute(output_root, directory, plan, {"case_id": "stokes_basic"})
        trace = json.loads((directory / "workspace/output/trace.json").read_text())
        rows.append({"source_arm": arm, "backend_intervention": backend,
                     "original_source_hash": digest(source_path), "intervened_source_hash": digest(directory / "solution.py"),
                     "feedback": feedback, "trace": trace})
    result = {
        "schema": "egab.pde_stokes_backend_probe.v1", "model_calls": 0, "candidate_executions": 2,
        "probe_script_hash": digest(Path(__file__).resolve()),
        "trace_hooks_script_hash": digest(Path(__file__).with_name("trace_prior_pde_stokes.py")),
        "original_search_complete_hash": digest(search_root / "search_complete.json"), "rows": rows,
        "interpretation": (
            "Post-hoc program-level intervention on pc_factor_mat_solver_type; other AST content unchanged. "
            "No reference scoring or replacement of original agent programs/endpoints. "
            "Local backend sufficiency and reversal evidence does not identify a prior-content treatment mechanism."
        ),
    }
    atomic_write_json(output_root / "probe_summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.search_root.resolve(), args.output_root.resolve()), indent=2))


if __name__ == "__main__":
    main()
