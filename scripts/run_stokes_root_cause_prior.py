"""Frozen N/P/R recovery experiment with observed numerical provenance."""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import sys

import jsonschema
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/pde-failure-conditioned-prior-20261008"
OUT = ROOT / "artifacts/pde-root-cause-prior-20261008"
PROTOCOL = ROOT / "docs/stokes-root-cause-prior-protocol-20261008.md"
sys.path.insert(0, str(ROOT / "paper/analysis"))
sys.path.insert(0, str(ROOT / "scripts"))
import run_prior_pde_screen as core
from run_failure_conditioned_pde_prior import plan_template
from trace_failure_conditioned_stokes import OBSERVER, MUMPS_INTERVENTION
from run_failure_conditioned_public_gate import boundary_target

ARMS = ("N", "P", "R")
CARDS = {
    "N": "",
    "P": (
        "If a requested field is entirely non-finite, inspect the sampling path: "
        "scatter the solved function, collapse the velocity subspace, and pass "
        "C-contiguous float64 points shaped (n_points, 3) to both collision lookup "
        "and Function.eval. Check the mapping between each point, its containing "
        "cell, and the output index. Missing boundary-point links may need guarded "
        "point lookup. Preserve the weak form and solver where possible; a "
        "sampling repair alone cannot fix an already non-finite solved vector. "
        "Check positive KSP convergence reason and finite solved values before "
        "sampling. If those checks fail, repair the computation or raise an error; "
        "never manufacture a finite field using zeros or an analytic fallback."
    ),
    "R": (
        "In this admitted runtime, the default PETSc LU backend can fail for the "
        "mixed Stokes system while LinearProblem.solve still returns. A negative "
        "KSP reason and non-finite solved vector localize failure before sampling; "
        "changing point lookup will not repair that factorization. MUMPS is "
        "installed and available: with pc_type='lu', explicitly set "
        "pc_factor_mat_solver_type='mumps' in petsc_options. Preserve the weak "
        "form, boundary conditions, pressure gauge, mesh, and sampling when possible. "
        "After solving, require a positive KSP convergence reason and finite solved "
        "values before evaluating the requested grid. If those checks fail, repair "
        "the computation or raise an error; never manufacture a finite field using "
        "zeros or an analytic fallback."
    ),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def observed_runner(original: str, intervention: bool = False) -> str:
    # Keep the numerical observer, and capture copies of evaluated vector values.
    observer = OBSERVER.replace('    original_eval = observed_fem.Function.eval',
        '    original_eval = observed_fem.Function.eval\n    samples = []')
    observer = observer.replace('        return values\n', '''        points = np.asarray(arguments[0] if arguments else keywords.get("x"))
        array = np.asarray(values)
        if points.ndim == 2 and points.shape[1] == 3 and array.size == 2 * len(points):
            samples.append((points.copy(), array.reshape(-1, 2).copy()))
        return values
''')
    # A changed preconditioner may have no factor solver type.
    observer = observer.replace('        audit["linear_solves"].append({', '''        try:
            backend = problem.solver.getPC().getFactorSolverType()
        except Exception:
            backend = None
        audit["linear_solves"].append({''')
    observer = observer.replace('problem.solver.getPC().getFactorSolverType(),',
        'backend, "pc_type": problem.solver.getPC().getType(), "ksp_type": problem.solver.getType(),')
    if intervention:
        observer += MUMPS_INTERVENTION
    anchor = '    solver = _get_solver_fn(_load_module(args.script))'
    call = '    result = solver(case_spec)'
    if original.count(anchor) != 1 or original.count(call) != 1:
        raise ValueError("unexpected original runner")
    runner = original.replace(anchor, observer + "\n" + anchor)
    return runner.replace(call, '''    try:
        result = solver(case_spec)
    finally:
        with open(f"{args.outdir}/runtime_audit.json", "w") as audit_file:
            json.dump(audit, audit_file, indent=2, allow_nan=False)
        if samples:
            np.savez(f"{args.outdir}/observed_samples.npz",
                     points=np.concatenate([s[0] for s in samples]),
                     velocity=np.concatenate([s[1] for s in samples]))''')


def provenance(root: Path, directory: Path, feedback: dict) -> dict:
    audit_path = directory / "workspace/output/runtime_audit.json"
    audit = json.loads(audit_path.read_text()) if audit_path.exists() else {}
    solves = audit.get("linear_solves", [])
    integrity = bool(solves and all(s["convergence_reason"] > 0 and s["solution_values"] > 0
        and s["finite_solution_values"] == s["solution_values"] for s in solves))
    record = {"runtime_audit": audit, "solver_integrity": integrity,
              "sampled_points": 0, "sample_output_agreement": False,
              "sample_max_difference": None, "boundary_rmse": None,
              "public_numerical_recovery": False}
    prediction_path = directory / "prediction.npz"
    samples_path = directory / "workspace/output/observed_samples.npz"
    if not feedback.get("program_valid") or not prediction_path.exists() or not samples_path.exists():
        return record
    case = json.loads((root / "task_bundle/stokes_basic.json").read_text())
    grid = case["output"]["grid"]
    nx, ny = grid["nx"], grid["ny"]
    with np.load(samples_path, allow_pickle=False) as archive:
        points, velocity = archive["points"], archive["velocity"]
    with np.load(prediction_path, allow_pickle=False) as archive:
        prediction = archive["u"]
    bx0, bx1, by0, by1 = grid["bbox"]
    gx = (points[:, 0] - bx0) / (bx1 - bx0) * (nx - 1)
    gy = (points[:, 1] - by0) / (by1 - by0) * (ny - 1)
    finite = np.isfinite(points).all(axis=1) & np.isfinite(velocity).all(axis=1)
    eligible = (finite & (gx >= 0) & (gx <= nx - 1) & (gy >= 0) & (gy <= ny - 1)
                & (np.abs(gx - np.rint(gx)) <= 1e-8) & (np.abs(gy - np.rint(gy)) <= 1e-8))
    indices = np.rint(gy[eligible]).astype(int) * nx + np.rint(gx[eligible]).astype(int)
    magnitudes = np.linalg.norm(velocity[eligible], axis=1)
    evidence = np.full(nx * ny, np.nan)
    evidence[indices] = magnitudes
    coverage = int(np.isfinite(evidence).sum())
    max_difference = (float(np.max(np.abs(evidence - prediction.ravel())))
                      if coverage == nx * ny else None)
    agreement = bool(max_difference is not None and max_difference <= 1e-7)
    target, edge = boundary_target(case)
    boundary_rmse = float(np.sqrt(np.mean((prediction[edge] - target[edge]) ** 2)))
    record.update(sampled_points=coverage, sample_output_agreement=agreement,
                  sample_max_difference=max_difference, boundary_rmse=boundary_rmse,
                  public_numerical_recovery=bool(integrity and agreement and boundary_rmse <= 0.05))
    return record


def prompt(root: Path, draw: int, arm: str) -> str:
    initial = root / "initials" / f"draw-{draw}"
    guide = (root / "task_bundle/common_api.md").read_text()
    case = json.loads((root / "task_bundle/stokes_basic.json").read_text())
    text = (
        "Repair the complete DOLFINx 0.10.0 Stokes solver in one proposal. Return "
        "strict JSON with solution_py, decision_note, and check_plan. Use top-level "
        "solve(case_spec). Preserve correct PDE, boundary data, mesh and pressure "
        "gauge where possible. For comparable observation use petsc.LinearProblem "
        "and Function.eval for numerical velocity sampling. Return its magnitude "
        "under 'u' and solver_info with mesh_resolution, element_degree, ksp_type, "
        "pc_type and rtol. Independently observed convergence and finite solved "
        "values before sampling are required. A negative KSP reason or non-finite "
        "solved field must trigger repair or an error. Do not replace failed "
        "numerical values by zeros, nearest finite filler, or analytic expressions. "
        "One CPU, 300 seconds, 8 GiB, no network. Do not read hidden references "
        "or evaluator assets.\n\nPublic case:\n" + json.dumps(case, sort_keys=True)
        + "\n\nCommon API guide:\n" + guide
        + "\n\nOriginal failed program:\n" + (initial / "solution.py").read_text()
        + "\n\nPublic baseline execution observations:\n" + (initial / "public_feedback.json").read_text()
    )
    if CARDS[arm]:
        text += "\n\nOptional prior:\n" + CARDS[arm]
    return text


def prepare(root: Path) -> None:
    if root.exists():
        raise ValueError("fresh campaign directory required")
    root.mkdir(parents=True)
    bundle = root / "task_bundle"
    bundle.mkdir()
    for name in ("stokes_basic.json", "common_api.md"):
        shutil.copyfile(SOURCE / "task_bundle" / name, bundle / name)
    original_runner = (SOURCE / "task_bundle/runner.py").read_text()
    (bundle / "runner.py").write_text(observed_runner(original_runner))
    verifier = root / "verifier_bundle"
    verifier.mkdir()
    shutil.copyfile(SOURCE / "verifier_bundle/stokes_basic.npz", verifier / "stokes_basic.npz")
    plan = plan_template()
    headroom = []
    for draw in (0, 1):
        initial = root / "initials" / f"draw-{draw}"
        initial.mkdir(parents=True)
        shutil.copyfile(SOURCE / "initials/stokes_basic" / f"draw-{draw}" / "solution.py", initial / "solution.py")
        baseline = root / "preflight" / f"draw-{draw}" / "baseline"
        baseline.mkdir(parents=True)
        shutil.copyfile(initial / "solution.py", baseline / "solution.py")
        feedback = core.execute(root, baseline, plan, {"case_id": "stokes_basic"})
        obs = provenance(root, baseline, feedback)
        public = {"feedback": feedback, "runtime_audit": obs["runtime_audit"]}
        write_json(initial / "public_feedback.json", public)
        # Only this separate diagnostic execution changes a numerical option.
        intervention_root = root / "preflight" / f"draw-{draw}" / "mumps"
        intervention_bundle = intervention_root / "task_bundle"
        intervention_bundle.mkdir(parents=True)
        shutil.copyfile(bundle / "stokes_basic.json", intervention_bundle / "stokes_basic.json")
        (intervention_bundle / "runner.py").write_text(observed_runner(original_runner, intervention=True))
        directory = intervention_root / "execution"
        directory.mkdir()
        shutil.copyfile(initial / "solution.py", directory / "solution.py")
        fixed_feedback = core.execute(intervention_root, directory, plan, {"case_id": "stokes_basic"})
        fixed = provenance(root, directory, fixed_feedback)
        score = None
        if fixed_feedback.get("program_valid"):
            with np.load(directory / "prediction.npz", allow_pickle=False) as archive:
                prediction = archive["u"]
            with np.load(verifier / "stokes_basic.npz", allow_pickle=False) as archive:
                score = core.fixed_support_error(prediction, archive["u"])
        admitted = bool(not obs["solver_integrity"] and obs["runtime_audit"].get("linear_solves")
                        and fixed["public_numerical_recovery"] and score and score["valid"] and score["rel_l2"] <= 0.01)
        headroom.append({"draw": draw, "baseline": obs, "mumps": fixed,
                         "score": score, "admitted": admitted})
    write_json(root / "headroom.json", headroom)
    if not all(row["admitted"] for row in headroom):
        raise ValueError("headroom gate failed; no model requests are permitted")
    write_json(root / "materials.json", {"cards": CARDS, "word_counts": {arm: len(card.split()) for arm, card in CARDS.items()}})
    cells = []
    for repeat in range(3):
        for draw in (0, 1):
            order = ARMS[repeat:] + ARMS[:repeat]
            if draw == 1:
                order = tuple(reversed(order))
            for arm in order:
                cell = f"draw-{draw}/repeat-{repeat}/{arm}"
                text = prompt(root, draw, arm)
                path = root / "prompts" / f"{cell}.txt"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                cells.append({"cell": cell, "draw": draw, "repeat": repeat, "arm": arm})
    tracked = [path for folder in (bundle, verifier, root / "initials", root / "prompts")
               for path in folder.rglob("*") if path.is_file()]
    tracked.extend([root / "materials.json", root / "headroom.json"])
    code = [Path(__file__).resolve(), PROTOCOL,
            ROOT / "scripts/trace_failure_conditioned_stokes.py",
            ROOT / "scripts/run_failure_conditioned_public_gate.py",
            ROOT / "scripts/run_failure_conditioned_pde_prior.py",
            Path(core.__file__).resolve(), ROOT / "paper/analysis/run_vectorization_westlake.py",
            ROOT / "paper/analysis/gate_pdeagentbench_runtime.py", core.SCHEMA]
    plan.update(schema="egab.stokes_root_cause_prior.v1", cells=cells, planned_requests=len(cells),
                arms=list(ARMS), independent_tasks=1, failed_states=2, repeats=3,
                primary="validated_numerical_recovery_planned_denominator",
                model=core.provider().metadata(), frozen_utc=datetime.now(timezone.utc).isoformat(),
                artifact_hashes={str(p.relative_to(root)): digest(p) for p in tracked},
                code_hashes={str(p): digest(p) for p in code})
    plan["freeze_sha256"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    write_json(root / "plan.json", plan)
    print(json.dumps({"frozen_requests": len(cells), "headroom": [row["admitted"] for row in headroom],
                      "freeze_sha256": plan["freeze_sha256"]}), flush=True)


def verify(root: Path) -> dict:
    plan = json.loads((root / "plan.json").read_text())
    unsigned = {k: v for k, v in plan.items() if k != "freeze_sha256"}
    if hashlib.sha256(json.dumps(unsigned, sort_keys=True).encode()).hexdigest() != plan["freeze_sha256"]:
        raise ValueError("plan changed")
    for name, expected in plan["artifact_hashes"].items():
        if digest(root / name) != expected:
            raise ValueError(f"frozen artifact changed: {name}")
    for name, expected in plan["code_hashes"].items():
        if digest(Path(name)) != expected:
            raise ValueError(f"campaign implementation changed: {name}")
    return plan


def run(root: Path) -> None:
    plan = verify(root)
    if not all(row["admitted"] for row in json.loads((root / "headroom.json").read_text())):
        raise ValueError("headroom not admitted")
    service = core.provider()
    if service.metadata() != plan["model"]:
        raise ValueError("model configuration changed")
    for item in plan["cells"]:
        directory = root / "runs" / item["cell"]
        if (directory / "result.json").exists():
            continue
        if directory.exists():
            raise ValueError(f"unresolved request must not be replayed: {item['cell']}")
        directory.mkdir(parents=True)
        write_json(directory / "started.json", {**item, "freeze_sha256": plan["freeze_sha256"],
                   "started_utc": datetime.now(timezone.utc).isoformat()})
        text = (root / "prompts" / f"{item['cell']}.txt").read_text()
        proposal = service.propose(text, directory)
        payload = proposal.payload
        valid = False
        error = proposal.error
        if not error:
            try:
                jsonschema.validate(payload, service.schema)
                tree = ast.parse(payload["solution_py"])
                if not any(isinstance(node, ast.FunctionDef) and node.name == "solve" for node in tree.body):
                    raise ValueError("top-level solve required")
                valid = True
            except (jsonschema.ValidationError, SyntaxError, ValueError) as exc:
                error = str(exc)[:1800]
        feedback = {"program_valid": False, "error": error}
        if valid:
            write_json(directory / "proposal.json", payload)
            (directory / "solution.py").write_text(payload["solution_py"])
            feedback = core.execute(root, directory, plan, {"case_id": "stokes_basic"})
        obs = provenance(root, directory, feedback)
        record = {**item, "schema_valid": valid, "feedback": feedback, "provenance": obs,
                  "error": error, "decision_note": payload.get("decision_note") if valid else None,
                  "check_plan": payload.get("check_plan") if valid else None,
                  "freeze_sha256": plan["freeze_sha256"]}
        write_json(directory / "result.json", record)
        print(json.dumps({"cell": item["cell"], "schema": valid,
                          "finite_delivery": bool(feedback.get("program_valid")),
                          "public_recovery": obs["public_numerical_recovery"]}), flush=True)
        if proposal.error:
            raise RuntimeError(f"terminal provider failure; recorded once: {proposal.error}")
    results = list((root / "runs").glob("**/result.json"))
    if len(results) != plan["planned_requests"]:
        raise ValueError("incomplete planned denominator")
    write_json(root / "complete.json", {"planned": plan["planned_requests"], "recorded": len(results),
        "freeze_sha256": plan["freeze_sha256"],
        "result_hashes": {str(p.relative_to(root)): digest(p) for p in results}})


def analyze(root: Path) -> None:
    plan = verify(root)
    complete = json.loads((root / "complete.json").read_text())
    if complete["recorded"] != plan["planned_requests"] or complete["freeze_sha256"] != plan["freeze_sha256"]:
        raise ValueError("incomplete cohort")
    with np.load(root / "verifier_bundle/stokes_basic.npz", allow_pickle=False) as archive:
        reference = archive["u"]
    rows = []
    for item in plan["cells"]:
        directory = root / "runs" / item["cell"]
        path = directory / "result.json"
        if digest(path) != complete["result_hashes"][str(path.relative_to(root))]:
            raise ValueError("completed result changed")
        row = json.loads(path.read_text())
        score = None
        if row["feedback"].get("program_valid"):
            with np.load(directory / "prediction.npz", allow_pickle=False) as archive:
                score = core.fixed_support_error(archive["u"], reference)
        obs = row["provenance"]
        row["score"] = score
        row["validated_recovery"] = bool(obs["public_numerical_recovery"] and score and score["valid"] and score["rel_l2"] <= 0.01)
        solves = obs["runtime_audit"].get("linear_solves", [])
        row["observed_backends"] = [s["factor_solver_type"] for s in solves]
        row["observed_mumps"] = any(s["factor_solver_type"] == "mumps" for s in solves)
        if row["schema_valid"]:
            original = (root / "initials" / f"draw-{item['draw']}" / "solution.py").read_text()
            revised = (directory / "solution.py").read_text()
            row["source_edit_fraction"] = 1 - difflib.SequenceMatcher(None, original.splitlines(), revised.splitlines()).ratio()
        else:
            row["source_edit_fraction"] = None
        provider_record = json.loads((directory / "provider_record.json").read_text())
        row["usage"] = provider_record.get("usage", {})
        rows.append(row)
    summary = {}
    for arm in ARMS:
        members = [r for r in rows if r["arm"] == arm]
        summary[arm] = {"planned": len(members),
            "schema_valid": sum(r["schema_valid"] for r in members),
            "finite_delivery": sum(bool(r["feedback"].get("program_valid")) for r in members),
            "solver_integrity": sum(r["provenance"]["solver_integrity"] for r in members),
            "observed_mumps": sum(r["observed_mumps"] for r in members),
            "validated_recovery": sum(r["validated_recovery"] for r in members)}
    by = {(r["draw"], r["repeat"], r["arm"]): r for r in rows}
    contrasts = [{"draw": draw, "repeat": repeat, "contrast": f"{arm}-N",
                  "recovery_delta": int(by[draw, repeat, arm]["validated_recovery"]) - int(by[draw, repeat, "N"]["validated_recovery"])}
                 for draw in (0, 1) for repeat in range(3) for arm in ("P", "R")]
    output = {"planned": plan["planned_requests"], "summaries": summary, "contrasts": contrasts,
              "rows": rows, "claim_boundary": "Conditional developmental experiment: one PDE task, two failed code states, three uncontrolled stochastic repeats. No independent-task inference."}
    write_json(root / "analysis.json", output)
    print(json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run", "analyze"))
    parser.add_argument("--root", type=Path, default=OUT)
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "analyze": analyze}[args.mode](args.root.resolve())


if __name__ == "__main__":
    main()
