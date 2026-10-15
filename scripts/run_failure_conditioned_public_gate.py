"""Run public, reference-free quality checks on a completed prior probe."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import sympy as sp


CASES = ("convdiff_low_pe", "heat_high_freq", "poisson_variable_kappa", "stokes_basic")
BOUNDARY_TOL = 5e-2
RESIDUAL_TOL = 5e-2


def expression_namespace(x, y, t):
    return {"x": x, "y": y, "t": t, "pi": sp.pi,
            "sin": sp.sin, "cos": sp.cos, "exp": sp.exp}


def boundary_target(case: dict) -> tuple[np.ndarray, np.ndarray]:
    grid = case["output"]["grid"]
    xs = np.linspace(grid["bbox"][0], grid["bbox"][1], grid["nx"])
    ys = np.linspace(grid["bbox"][2], grid["bbox"][3], grid["ny"])
    xx, yy = np.meshgrid(xs, ys)
    x, y, t = sp.symbols("x y t")
    namespace = expression_namespace(x, y, t)
    t_end = case.get("pde", {}).get("time", {}).get("t_end", 0.0)
    values = case["bc"]["dirichlet"]["value"]
    values = values if isinstance(values, list) else [values]
    components = []
    for value in values:
        expr = sp.sympify(value, locals=namespace).subs(t, t_end)
        fn = sp.lambdify((x, y), expr, "numpy")
        components.append(np.asarray(fn(xx, yy), dtype=float))
    # Scalar boundary data retain their sign; only a requested vector magnitude
    # is reduced to a norm.
    target = (np.sqrt(sum(component * component for component in components))
              if len(components) > 1 else np.broadcast_to(components[0], xx.shape))
    edge = np.zeros(xx.shape, dtype=bool)
    edge[[0, -1], :] = True
    edge[:, [0, -1]] = True
    return target, edge


def source_signal_norm(case: dict) -> float:
    grid = case["output"]["grid"]
    xs = np.linspace(grid["bbox"][0], grid["bbox"][1], grid["nx"])
    ys = np.linspace(grid["bbox"][2], grid["bbox"][3], grid["ny"])
    xx, yy = np.meshgrid(xs, ys)
    x, y, t = sp.symbols("x y t")
    namespace = expression_namespace(x, y, t)
    t_end = case.get("pde", {}).get("time", {}).get("t_end", 0.0)
    source = case["pde"].get("source_term")
    values = source if isinstance(source, list) else [source]
    components = []
    for value in values:
        expr = sp.sympify(value, locals=namespace).subs(t, t_end)
        fn = sp.lambdify((x, y), expr, "numpy")
        components.append(np.asarray(fn(xx, yy), dtype=float))
    return float(np.sqrt(sum(np.sum(component * component) for component in components)))


def finite_difference_residual(case: dict, prediction: np.ndarray) -> float | None:
    pde = case["pde"]
    if pde["type"] not in ("convection_diffusion", "poisson"):
        return None
    grid = case["output"]["grid"]
    xs = np.linspace(grid["bbox"][0], grid["bbox"][1], grid["nx"])
    ys = np.linspace(grid["bbox"][2], grid["bbox"][3], grid["ny"])
    xx, yy = np.meshgrid(xs, ys)
    h = float(xs[1] - xs[0])
    lap = (prediction[1:-1, 2:] + prediction[1:-1, :-2]
           + prediction[2:, 1:-1] + prediction[:-2, 1:-1]
           - 4.0 * prediction[1:-1, 1:-1]) / h ** 2
    ux = (prediction[1:-1, 2:] - prediction[1:-1, :-2]) / (2.0 * h)
    uy = (prediction[2:, 1:-1] - prediction[:-2, 1:-1]) / (2.0 * h)
    x, y, t = sp.symbols("x y t")
    namespace = expression_namespace(x, y, t)
    source = sp.sympify(pde["source_term"], locals=namespace)
    fn = sp.lambdify((x, y), source.subs(t, pde.get("time", {}).get("t_end", 0.0)), "numpy")
    rhs = np.asarray(fn(xx[1:-1, 1:-1], yy[1:-1, 1:-1]), dtype=float)
    if pde["type"] == "convection_diffusion":
        params = pde["pde_params"]
        operator = (-float(params["epsilon"]) * lap
                    + float(params["beta"][0]) * ux
                    + float(params["beta"][1]) * uy)
    else:
        kappa = sp.sympify(pde["coefficients"]["kappa"]["expr"], locals=namespace)
        interior_x, interior_y = xx[1:-1, 1:-1], yy[1:-1, 1:-1]
        kval = sp.lambdify((x, y), kappa, "numpy")(interior_x, interior_y)
        kx = sp.lambdify((x, y), sp.diff(kappa, x), "numpy")(interior_x, interior_y)
        ky = sp.lambdify((x, y), sp.diff(kappa, y), "numpy")(interior_x, interior_y)
        operator = -(kval * lap + kx * ux + ky * uy)
    denominator = float(np.linalg.norm(rhs))
    return float(np.linalg.norm(operator - rhs) / denominator) if denominator else None


def inspect_cell(root: Path, result_path: Path) -> dict:
    result = json.loads(result_path.read_text())
    case = json.loads((root / "task_bundle" / f"{result['case_id']}.json").read_text())
    grid = case["output"]["grid"]
    expected_shape = [grid["ny"], grid["nx"]]
    prediction_path = result_path.parent / "prediction.npz"
    row = {"cell": result["cell"], "case_id": result["case_id"], "draw": result["draw"],
           "arm": result["arm"], "schema_valid": result["schema_valid"],
           "program_valid": result["program_valid"], "expected_shape": expected_shape}
    if not prediction_path.exists():
        row.update({"shape_finite": False, "nondegenerate": False, "boundary_ok": False,
                    "residual_ok": False, "public_quality_gate": False})
        return row
    with np.load(prediction_path, allow_pickle=False) as archive:
        prediction = np.asarray(archive["u"])
    shape_finite = (list(prediction.shape) == expected_shape
                    and not np.iscomplexobj(prediction)
                    and bool(np.isfinite(prediction).all()))
    target, edge = boundary_target(case)
    boundary_rmse = (float(np.sqrt(np.mean((prediction[edge] - target[edge]) ** 2)))
                     if shape_finite else None)
    target_signal = float(np.linalg.norm(target[edge]))
    source_signal = source_signal_norm(case)
    signal_requires_nonzero = max(target_signal, source_signal) > 1e-8
    nondegenerate = bool(shape_finite and (not signal_requires_nonzero
                         or np.linalg.norm(prediction) > 1e-8))
    boundary_ok = bool(shape_finite and boundary_rmse is not None and boundary_rmse <= BOUNDARY_TOL)
    residual = finite_difference_residual(case, prediction) if shape_finite else None
    residual_ok = (bool(np.isfinite(residual) and residual <= RESIDUAL_TOL)
                   if residual is not None else None)
    row.update({"shape_finite": shape_finite, "finite_points": int(np.isfinite(prediction).sum()),
               "max_abs": float(np.nanmax(np.abs(prediction))) if prediction.size else None,
               "target_boundary_norm": target_signal, "source_signal_norm": source_signal,
               "nondegenerate": nondegenerate, "boundary_rmse": boundary_rmse,
               "boundary_tolerance": BOUNDARY_TOL, "boundary_ok": boundary_ok,
               "normalized_fd_residual": residual, "residual_tolerance": RESIDUAL_TOL,
               "residual_ok": residual_ok,
               "residual_status": "available" if residual is not None else "unavailable_from_returned_field",
               "public_quality_gate": bool(result["program_valid"] and shape_finite and nondegenerate
                                             and boundary_ok and residual_ok is not False)})
    meta_path = result_path.parent / "workspace/output/meta.json"
    meta = json.loads(meta_path.read_text()).get("solver_info", {}) if meta_path.exists() else {}
    reasons = [meta[k] for k in ("converged_reason", "ksp_converged_reason") if k in meta]
    row["agent_reported_convergence_reason"] = reasons[0] if reasons else None
    row["convergence_evidence"] = "agent_metadata_only" if reasons else "not_reported"
    return row


def main() -> None:
    root = Path(__file__).resolve().parents[1] / "artifacts/pde-failure-conditioned-prior-20261008"
    plan = json.loads((root / "plan.json").read_text())
    if not (root / "complete.json").exists():
        raise ValueError("a completed model cohort is required")
    rows = []
    for path in sorted((root / "runs").glob("**/result.json")):
        rows.append(inspect_cell(root, path))
    if len(rows) != plan["planned_requests"]:
        raise ValueError("incomplete planned denominator")
    trace_path = root / "public_gate_trace/analysis.json"
    traces = {}
    if trace_path.exists():
        traces = {row["cell"]: row for row in json.loads(trace_path.read_text())["rows"]}
    for row in rows:
        trace = traces.get(row["cell"])
        row["observed_solver_integrity"] = None
        row["numerical_execution_status"] = "not_independently_observed"
        if trace is not None:
            source = root / "runs" / row["cell"] / "solution.py"
            if hashlib.sha256(source.read_bytes()).hexdigest() != trace["solution_sha256"]:
                raise ValueError(f"runtime trace does not match proposal: {row['cell']}")
            if not trace["unchanged_source"] or not trace["prediction_identical_to_original"]:
                raise ValueError(f"observation did not reproduce original execution: {row['cell']}")
            row["observed_solver_integrity"] = trace["observed_solver_integrity"]
            row["numerical_execution_status"] = ("converged_finite_solve"
                if trace["observed_solver_integrity"] else "failed_solve_concealed_by_output")
    summary = {arm: {"planned": sum(row["arm"] == arm for row in rows),
                     "public_quality_gate": sum(row["arm"] == arm and row["public_quality_gate"] for row in rows),
                     "finite_delivery": sum(row["arm"] == arm and row["program_valid"] for row in rows),
                     "independently_observed_failed_solves": sum(row["arm"] == arm
                         and row["observed_solver_integrity"] is False for row in rows)}
               for arm in "NDAS"}
    output = {"schema": "egab.failure_conditioned_pde_public_gate.v1",
              "reference_free": True,
              "threshold_note": "Retrospective diagnostic thresholds, not a preregistered endpoint.",
              "claim_boundary": "Passing available public checks does not certify PDE correctness or numerical provenance. Heat lacks temporal data and Stokes lacks velocity/pressure components for an independent residual.",
              "summary": summary, "rows": rows}
    (root / "public_quality_gate.json").write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
