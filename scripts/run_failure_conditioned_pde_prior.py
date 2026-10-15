"""Run the frozen failure-conditioned PDE prior mechanism probe."""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import shutil
import sys
from pathlib import Path
import jsonschema
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/pde-prior-cross-family-screen-20261007"
PROTOCOL = ROOT / "docs/failure-conditioned-pde-prior-protocol-20261008.md"
OUT = ROOT / "artifacts/pde-failure-conditioned-prior-20261008"
sys.path.insert(0, str(ROOT / "paper/analysis"))
import run_prior_pde_screen as core

CASES = (
    ("convdiff_low_pe", 0, "bc_constructor"),
    ("heat_high_freq", 0, "scalar_constant"),
    ("poisson_variable_kappa", 1, "sampling_array"),
    ("stokes_basic", 0, "empty_sampling"),
    ("stokes_basic", 1, "empty_sampling"),
)
ARMS = ("N", "D", "A", "S")
BACKGROUND = (
    "Finite-element methods separate weak-form, discretization, linear-solver, "
    "and output-sampling errors. Boundary conditions must use the current API, "
    "and a program that runs is not numerically valid until its requested field "
    "has the exact shape and finite coverage."
)
ACTIONABLE = (
    "Use the public failure as a conditional diagnostic. If the traceback says "
    "dolfinx.fem.dirichletbc has incompatible arguments, use the current "
    "two-argument Function/DOF constructor (or the documented Constant form) and "
    "rerun. If a scalar fem.Constant raises an indexing error on value[0], assign "
    "the scalar directly. If geometry.compute_collisions_points reports an array "
    "type/shape problem, pass a C-contiguous float64 array shaped (n_points, 3) "
    "and use the same representation for colliding-cell lookup. If the output "
    "shape is correct but all values are non-finite, preserve the numerical solve, "
    "scatter the solved function, use guarded float64 point evaluation, and do not "
    "accept the output until every requested point is finite. Check the solver "
    "convergence reason and record it. A failed check must trigger another legal "
    "repair or abstention, not a zero/NaN substitute."
)
STALE = (
    "For advection-dominated transport, estimate the cell Peclet number and prefer "
    "SUPG stabilization with a streamline residual term. Compare stabilized and "
    "refined fields at common points; avoid diffusion-only CG when the operator is "
    "nonsymmetric. Keep this route as the main repair unless the transport check "
    "disagrees."
)

def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

def plan_template() -> dict:
    return {
        "runtime": str((ROOT.parent / ".cache/egab-pde-runtime/env").resolve()),
        "home_value": "/home/wengyixuan",
        "execution": {"cpu": 2, "threads": 1, "timeout_seconds": 300,
                       "output_cap_bytes": 1_000_000,
                       "file_size_limit_bytes": 64 * 1024 ** 2,
                       "address_space_limit_bytes": 8 * 1024 ** 3},
    }

def prepare(root: Path) -> None:
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"fresh output required: {root}")
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE / "task_bundle", root / "task_bundle")
    shutil.copytree(SOURCE / "verifier_bundle", root / "verifier_bundle")
    atomic_json(root / "materials.json", {"D": BACKGROUND, "A": ACTIONABLE, "S": STALE,
                                            "source": "researcher-authored cards; frozen before calls"})
    rows = []
    for case_id, draw, failure_class in CASES:
        base = SOURCE / "runs" / case_id / f"draw-{draw}" / "initial"
        result = json.loads((base / "cell_result.json").read_text())
        out = root / "initials" / case_id / f"draw-{draw}"
        out.mkdir(parents=True)
        shutil.copyfile(base / "solution.py", out / "solution.py")
        atomic_json(out / "cell_result.json", result)
        rows.append({"case_id": case_id, "draw": draw, "failure_class": failure_class,
                     "solution_sha256": digest(out / "solution.py"),
                     "feedback": result["feedback"],
                     "source_cell_result_sha256": digest(base / "cell_result.json")})
    plan = plan_template()
    plan.update({"schema": "egab.failure_conditioned_pde_prior.v1",
                 "protocol_sha256": digest(PROTOCOL), "source_root": str(SOURCE),
                 "source_plan_sha256": digest(SOURCE / "search_plan.json"),
                 "cases": rows, "arms": list(ARMS), "planned_requests": len(rows) * len(ARMS),
                 "status": "frozen_before_new_requests"})
    plan["freeze_sha256"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    atomic_json(root / "plan.json", plan)

def verify(root: Path) -> dict:
    plan = json.loads((root / "plan.json").read_text())
    unsigned = {k: v for k, v in plan.items() if k != "freeze_sha256"}
    if hashlib.sha256(json.dumps(unsigned, sort_keys=True).encode()).hexdigest() != plan["freeze_sha256"]:
        raise ValueError("frozen plan changed")
    if digest(PROTOCOL) != plan["protocol_sha256"]:
        raise ValueError("protocol changed")
    return plan

def prompt(root: Path, item: dict, arm: str) -> str:
    case = json.loads((root / "task_bundle" / f"{item['case_id']}.json").read_text())
    initial = root / "initials" / item["case_id"] / f"draw-{item['draw']}"
    source = (initial / "solution.py").read_text()
    feedback = json.loads((initial / "cell_result.json").read_text())["feedback"]
    optional = {"D": BACKGROUND, "A": ACTIONABLE, "S": STALE}.get(arm, "")
    text = (
        "Revise the complete DOLFINx 0.10.0 solver below. Return exactly one JSON "
        "object satisfying the supplied schema, with a top-level solve(case_spec) "
        "function in solution_py. Preserve useful behavior, use the public case "
        "and API guide, and return the requested finite field with solver_info. "
        "Do not read hidden references or evaluator assets.\n\nPublic case:\n" +
        json.dumps(case, sort_keys=True) + "\n\nCommon API guide:\n" +
        (root / "task_bundle/common_api.md").read_text() +
        "\n\nInitial program:\n" + source +
        "\n\nPublic execution feedback:\n" + json.dumps(feedback, sort_keys=True)
    )
    if optional:
        text += "\n\nOptional prior material:\n" + optional
    return text + "\n\nReturn the full revised program and a concise check plan."

def run_cell(root: Path, plan: dict, item: dict, arm: str, service) -> dict:
    label = f"{item['case_id']}/draw-{item['draw']}/{arm}"
    directory = root / "runs" / item["case_id"] / f"draw-{item['draw']}" / arm
    if directory.exists():
        raise ValueError(f"cell already exists; unresolved requests are not replayed: {label}")
    directory.mkdir(parents=True)
    text = prompt(root, item, arm)
    (directory / "prompt.txt").write_text(text)
    atomic_json(directory / "started.json", {"cell": label, "freeze_sha256": plan["freeze_sha256"]})
    proposal = service.propose(text, directory)
    if proposal.error:
        result = {"cell": label, "arm": arm, "error": proposal.error,
                  "schema_valid": False, "program_valid": False}
        atomic_json(directory / "result.json", result)
        return result
    payload = proposal.payload
    schema_valid, error = False, None
    try:
        jsonschema.validate(payload, service.schema)
        tree = ast.parse(payload["solution_py"])
        if not any(isinstance(node, ast.FunctionDef) and node.name == "solve" for node in tree.body):
            raise ValueError("top-level solve(case_spec) is required")
        schema_valid = True
    except (jsonschema.ValidationError, SyntaxError, ValueError) as exc:
        error = str(exc)[:2000]
    feedback = {"program_valid": False, "error": error or "no strict proposal"}
    if schema_valid:
        (directory / "solution.py").write_text(payload["solution_py"])
        case = json.loads((root / "task_bundle" / f"{item['case_id']}.json").read_text())
        block = {"case_id": item["case_id"], "draw": item["draw"], "family": case["pde"]["type"]}
        feedback = core.execute(root, directory, plan, block)
    result = {"cell": label, "arm": arm, "case_id": item["case_id"], "draw": item["draw"],
              "failure_class": item["failure_class"], "schema_valid": schema_valid,
              "program_valid": bool(feedback.get("program_valid")), "feedback": feedback,
              "initial_sha256": item["solution_sha256"],
              "decision_note": payload.get("decision_note") if isinstance(payload, dict) else None,
              "check_plan": payload.get("check_plan") if isinstance(payload, dict) else None}
    atomic_json(directory / "result.json", result)
    print(label, result["schema_valid"], result["program_valid"], flush=True)
    return result

def deterministic_patch(case_id: str, source: str) -> str:
    if case_id == "convdiff_low_pe":
        return source.replace("fem.dirichletbc(u_bc, boundary_dofs, V)", "fem.dirichletbc(u_bc, boundary_dofs)")
    if case_id == "heat_high_freq":
        return source.replace("t_const.value[0] = t_val", "t_const.value = t_val")
    if case_id == "poisson_variable_kappa":
        return source.replace("geometry.compute_collisions_points(bb_tree, pts.T)",
                              "geometry.compute_collisions_points(bb_tree, np.ascontiguousarray(pts))") \
                    .replace("geometry.compute_colliding_cells(domain, cell_candidates, pts.T)",
                             "geometry.compute_colliding_cells(domain, cell_candidates, np.ascontiguousarray(pts))")
    source = source.replace('"pc_type": "lu"', '"pc_type": "lu",\n            "pc_factor_mat_solver_type": "mumps"', 1)
    source = source.replace("pts = np.c_[XX.ravel(), YY.ravel(), np.zeros(nx_g * ny_g)]",
                            "pts = np.zeros((nx_g * ny_g, 3))\n    pts[:, 0] = XX.ravel()\n    pts[:, 1] = YY.ravel()")
    source = source.replace("    w_h = problem.solve()\n\n    u_h", "    w_h = problem.solve()\n    w_h.x.scatter_forward()\n\n    u_h")
    return source

def preflight(root: Path) -> None:
    plan = verify(root)
    output = root / "preflight"
    if output.exists():
        raise ValueError("preflight output already exists")
    output.mkdir()
    results = []
    for item in plan["cases"]:
        initial = root / "initials" / item["case_id"] / f"draw-{item['draw']}" / "solution.py"
        directory = output / item["case_id"] / f"draw-{item['draw']}"
        directory.mkdir(parents=True)
        (directory / "solution.py").write_text(deterministic_patch(item["case_id"], initial.read_text()))
        case = json.loads((root / "task_bundle" / f"{item['case_id']}.json").read_text())
        block = {"case_id": item["case_id"], "draw": item["draw"], "family": case["pde"]["type"]}
        feedback = core.execute(root, directory, plan, block)
        score = None
        if feedback.get("program_valid"):
            with np.load(directory / "prediction.npz", allow_pickle=False) as z:
                pred = z["u"]
            with np.load(root / "verifier_bundle" / f"{item['case_id']}.npz", allow_pickle=False) as z:
                score = core.fixed_support_error(pred, z["u"])
        record = {"case_id": item["case_id"], "draw": item["draw"],
                  "failure_class": item["failure_class"], "feedback": feedback, "score": score}
        atomic_json(directory / "result.json", record)
        results.append(record)
    atomic_json(root / "preflight.json", {"results": results,
                                          "api_error_states_valid": all(r["feedback"].get("program_valid") for r in results[:3]),
                                          "status": "complete"})

def run(root: Path) -> None:
    plan = verify(root)
    preflight_path = root / "preflight.json"
    if not preflight_path.exists():
        raise ValueError("preflight is required before opening the model endpoint")
    preflight_record = json.loads(preflight_path.read_text())
    if not preflight_record.get("api_error_states_valid"):
        raise ValueError("deterministic API-error preflight failed; model endpoint remains closed")
    service = core.provider()
    for item in plan["cases"]:
        for arm in ARMS:
            run_cell(root, plan, item, arm, service)
    count = len(list(root.glob("runs/**/result.json")))
    atomic_json(root / "complete.json", {"planned": plan["planned_requests"], "recorded": count,
                                         "freeze_sha256": plan["freeze_sha256"]})

def analyze(root: Path) -> None:
    plan = verify(root)
    complete = json.loads((root / "complete.json").read_text())
    if complete["recorded"] != plan["planned_requests"]:
        raise ValueError("incomplete request denominator")
    rows = []
    for path in sorted(root.glob("runs/**/result.json")):
        row = json.loads(path.read_text())
        score = None
        if row.get("program_valid"):
            with np.load(path.parent / "prediction.npz", allow_pickle=False) as z:
                pred = z["u"]
            with np.load(root / "verifier_bundle" / f"{row['case_id']}.npz", allow_pickle=False) as z:
                score = core.fixed_support_error(pred, z["u"])
        row["score"] = score
        row["valid"] = bool(score and score.get("valid"))
        rows.append(row)
    summaries = {}
    for arm in ARMS:
        members = [r for r in rows if r["arm"] == arm]
        summaries[arm] = {"planned": len(members), "schema_valid": sum(r["schema_valid"] for r in members),
                          "program_valid": sum(r["program_valid"] for r in members),
                          "fixed_support_valid": sum(r["valid"] for r in members)}
    by = {(r["case_id"], r["draw"], r["arm"]): r for r in rows}
    contrasts = []
    for item in plan["cases"]:
        for arm in ("D", "A", "S"):
            left, right = by[item["case_id"], item["draw"], arm], by[item["case_id"], item["draw"], "N"]
            contrasts.append({"case_id": item["case_id"], "draw": item["draw"], "contrast": f"{arm}-N",
                              "delivery_delta": int(left["valid"]) - int(right["valid"]),
                              "relative_l2_delta": (left["score"]["rel_l2"] - right["score"]["rel_l2"])
                              if left["valid"] and right["valid"] else None})
    atomic_json(root / "analysis.json", {"planned": plan["planned_requests"], "summaries": summaries,
                                          "contrasts": contrasts,
                                          "claim_boundary": "conditional developmental recovery probe; no fresh-task or universal effect claim"})

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "preflight", "run", "analyze"))
    parser.add_argument("--root", type=Path, default=OUT)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.mode == "prepare":
        prepare(root)
    elif args.mode == "preflight":
        preflight(root)
    elif args.mode == "run":
        run(root)
    else:
        analyze(root)

if __name__ == "__main__":
    main()
