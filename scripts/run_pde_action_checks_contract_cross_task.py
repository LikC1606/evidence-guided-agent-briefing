"""Cross-task ablation of executable repair cards and delivery contracts."""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

import jsonschema
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/pde-failure-conditioned-prior-20261008"
OUT = ROOT / "artifacts/pde-action-checks-contract-cross-task-20261008"
PROTOCOL = ROOT / "docs/pde-action-checks-contract-cross-task-protocol-20261008.md"
sys.path.insert(0, str(ROOT / "paper/analysis"))
import run_prior_pde_screen as core
from run_vectorization_westlake import WestlakeProposalProvider

CASES = (
    ("convdiff_low_pe", 0, "bc_constructor"),
    ("heat_high_freq", 0, "scalar_constant"),
    ("poisson_variable_kappa", 1, "sampling_array"),
    ("stokes_basic", 0, "empty_sampling"),
    ("stokes_basic", 1, "empty_sampling"),
)
ARMS = ("A", "AC", "AK")
MAX_TOKENS = 24576

ACTION = {
    "bc_constructor": (
        "Executable repair: the current dolfinx.fem.dirichletbc API accepts the "
        "Function and boundary DOF array here; remove the incompatible third "
        "space argument from fem.dirichletbc(u_bc, boundary_dofs), then rerun "
        "the same weak form and sampling."
    ),
    "scalar_constant": (
        "Executable repair: this dolfinx scalar Constant stores a scalar value, "
        "so update it with t_const.value = t_val rather than indexing value[0]. "
        "Preserve the time stepping, weak form, and output sampling."
    ),
    "sampling_array": (
        "Executable repair: pass a C-contiguous float64 array shaped "
        "(n_points, 3) to geometry.compute_collisions_points and use that same "
        "point layout for colliding-cell lookup and Function.eval. Preserve the "
        "finite-element solve and requested grid."
    ),
    "empty_sampling": (
        "Executable repair: the mixed Stokes solve fails in the default PETSc LU "
        "factorization before sampling. With pc_type='lu', set "
        "pc_factor_mat_solver_type='mumps' in petsc_options; preserve the weak "
        "form, boundary conditions, pressure gauge, mesh and Function.eval grid."
    ),
}
CHECKS = (
    "After the repair, independently verify the numerical result before returning "
    "it: require a positive solver convergence reason when exposed, finite solved "
    "field values, the exact requested output shape, finite coverage at every "
    "requested grid point, and no zero/analytic/nearest-finite substitute for a "
    "failed solve. If a check fails, raise an error or make a legal repair."
)
CONTRACT = (
    "Exact delivery contract: case_spec is a dictionary, and case_spec['agent_knobs'] "
    "may be a list, so never call .get on agent_knobs. Define top-level solve(case_spec). "
    "Return a non-empty solver_info dictionary containing all five runner keys: "
    "mesh_resolution, element_degree, ksp_type, pc_type, and rtol. Return the requested "
    "field under u with the exact prescribed grid shape. Preserve the numerical solution "
    "and raise on missing or non-finite values rather than fabricating output."
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def provider():
    return WestlakeProposalProvider(base_url="http://47.114.62.223/v1", model="deepseek-flash",
        max_tokens=MAX_TOKENS, temperature=0.6, timeout=480, schema=core.SCHEMA, stream=True)


def patch_for(case_id: str, source: str) -> str:
    """Deterministic public preflight patch for the frozen API/backend errors."""
    if case_id == "convdiff_low_pe":
        return source.replace("fem.dirichletbc(u_bc, boundary_dofs, V)",
                              "fem.dirichletbc(u_bc, boundary_dofs)")
    if case_id == "heat_high_freq":
        return source.replace("t_const.value[0] = t_val", "t_const.value = t_val")
    if case_id == "poisson_variable_kappa":
        return source.replace("geometry.compute_collisions_points(bb_tree, pts.T)",
            "geometry.compute_collisions_points(bb_tree, np.ascontiguousarray(pts))").replace(
                "geometry.compute_colliding_cells(domain, cell_candidates, pts.T)",
                "geometry.compute_colliding_cells(domain, cell_candidates, np.ascontiguousarray(pts))")
    # Stokes source from the admitted screen uses a 3-column point array.
    source = source.replace('"pc_type": pc_type}',
        '"pc_type": pc_type, "pc_factor_mat_solver_type": "mumps"}')
    source = source.replace('"pc_type": "lu"',
        '"pc_type": "lu",\n            "pc_factor_mat_solver_type": "mumps"', 1)
    source = source.replace("    w_h = problem.solve()\n\n    u_h",
        "    w_h = problem.solve()\n    w_h.x.scatter_forward()\n\n    u_h")
    return source


def prepare(root: Path) -> None:
    if root.exists() and any(root.iterdir()):
        raise ValueError("fresh campaign directory required")
    root.mkdir(parents=True)
    bundle, verifier = root / "task_bundle", root / "verifier_bundle"
    shutil.copytree(SOURCE / "task_bundle", bundle)
    shutil.copytree(SOURCE / "verifier_bundle", verifier)
    entries = []
    for case_id, draw, failure_class in CASES:
        source_dir = SOURCE / "initials" / case_id / f"draw-{draw}"
        target = root / "initials" / case_id / f"draw-{draw}"
        target.mkdir(parents=True)
        for name in ("solution.py", "cell_result.json"):
            shutil.copyfile(source_dir / name, target / name)
        entries.append({"case_id": case_id, "draw": draw, "failure_class": failure_class,
                        "solution_sha256": digest(target / "solution.py"),
                        "cell_result_sha256": digest(target / "cell_result.json")})
    write_json(root / "materials.json", {"action": ACTION, "checks": CHECKS, "contract": CONTRACT,
        "authorship": "researcher-authored cards; frozen before requests"})
    cells = []
    for repeat in range(2):
        for case_id, draw, failure_class in CASES:
            order = ARMS if (repeat + draw) % 2 == 0 else tuple(reversed(ARMS))
            for arm in order:
                item = {"case_id": case_id, "draw": draw,
                        "failure_class": failure_class, "repeat": repeat, "arm": arm}
                item["cell"] = f"{case_id}/draw-{draw}/repeat-{repeat}/{arm}"
                cells.append(item)
                p = root / "prompts" / f"{item['cell']}.txt"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(prompt(root, item))
    tracked = [p for folder in (bundle, verifier, root / "initials", root / "prompts")
               for p in folder.rglob("*") if p.is_file()]
    tracked.append(root / "materials.json")
    code = [Path(__file__).resolve(), PROTOCOL, Path(core.__file__).resolve(),
            ROOT / "paper/analysis/run_vectorization_westlake.py",
            ROOT / "paper/analysis/gate_pdeagentbench_runtime.py", core.SCHEMA]
    plan = {"schema": "egab.pde_action_checks_cross_task.v1", "cases": entries,
            "cells": cells, "arms": list(ARMS), "repeats": 2,
            "planned_requests": len(cells), "max_tokens": MAX_TOKENS,
            "runtime": str((ROOT.parent / ".cache/egab-pde-runtime/env").resolve()),
            "home_value": "/home/wengyixuan",
            "execution": {"cpu": 2, "threads": 1, "timeout_seconds": 300,
                           "output_cap_bytes": 1_000_000,
                           "file_size_limit_bytes": 64 * 1024 ** 2,
                           "address_space_limit_bytes": 8 * 1024 ** 3},
            "model": provider().metadata(), "primary": "validated_recovery_planned_denominator",
            "source_campaign": str(SOURCE), "artifact_hashes": {str(p.relative_to(root)): digest(p) for p in tracked},
            "code_hashes": {str(p): digest(p) for p in code},
            "frozen_utc": datetime.now(timezone.utc).isoformat()}
    plan["freeze_sha256"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    write_json(root / "plan.json", plan)
    print(json.dumps({"planned_requests": len(cells), "freeze_sha256": plan["freeze_sha256"]}), flush=True)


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
        (directory / "solution.py").write_text(patch_for(item["case_id"], initial.read_text()))
        case = json.loads((root / "task_bundle" / f"{item['case_id']}.json").read_text())
        feedback = core.execute(root, directory, plan, {"case_id": item["case_id"],
                                                         "family": case["pde"]["type"]})
        score = None
        if feedback.get("program_valid"):
            with np.load(directory / "prediction.npz", allow_pickle=False) as z:
                pred = z["u"]
            with np.load(root / "verifier_bundle" / f"{item['case_id']}.npz", allow_pickle=False) as z:
                score = core.fixed_support_error(pred, z["u"])
        results.append({"case_id": item["case_id"], "draw": item["draw"],
                       "failure_class": item["failure_class"], "feedback": feedback,
                       "score": score})
        write_json(directory / "result.json", results[-1])
    write_json(root / "preflight.json", {
        "results": results,
        "api_error_states_valid": all(r["feedback"].get("program_valid") for r in results[:3]),
        "status": "complete",
        "freeze_sha256": plan["freeze_sha256"],
    })


def prompt(root: Path, item: dict) -> str:
    case = json.loads((root / "task_bundle" / f"{item['case_id']}.json").read_text())
    initial = root / "initials" / item["case_id"] / f"draw-{item['draw']}"
    result = json.loads((initial / "cell_result.json").read_text())
    text = (
        "Revise the complete DOLFINx 0.10.0 solver in one proposal. Return strict "
        "JSON with solution_py, decision_note, and check_plan, and define a top-level "
        "solve(case_spec). Preserve the supplied PDE, boundary data, time/mesh "
        "requirements, and output interface. Return the requested finite field under "
        "'u' and solver_info. Do not read hidden references or evaluator assets. "
        "Do not replace failed numerical values by zeros, analytic formulas, or "
        "nearest-finite filler. One CPU, 300 seconds, 8 GiB, no network. Keep the "
        "decision note and check plan concise; return one JSON object only.\n\n"
        "Public case:\n" + json.dumps(case, sort_keys=True)
        + "\n\nCommon API guide:\n" + (root / "task_bundle/common_api.md").read_text()
        + "\n\nInitial failed program:\n" + (initial / "solution.py").read_text()
        + "\n\nPublic execution feedback:\n" + json.dumps(result["feedback"], sort_keys=True)
        + "\n\nTask-specific executable action card:\n" + ACTION[item["failure_class"]]
    )
    if item["arm"] == "AC":
        text += "\n\nAdditional verification card:\n" + CHECKS
    if item["arm"] == "AK":
        text += "\n\nAdditional exact interface contract:\n" + CONTRACT
    return text


def run(root: Path) -> None:
    plan = verify(root)
    preflight_path = root / "preflight.json"
    if not preflight_path.exists():
        raise ValueError("preflight is required before opening the model endpoint")
    preflight_record = json.loads(preflight_path.read_text())
    if not preflight_record.get("api_error_states_valid"):
        raise ValueError("deterministic API-error preflight failed; model endpoint remains closed")
    service = provider()
    if service.metadata() != plan["model"]:
        raise ValueError("provider configuration changed")
    for item in plan["cells"]:
        d = root / "runs" / item["cell"]
        if (d / "result.json").exists():
            continue
        if d.exists():
            raise ValueError(f"unresolved request must not be replayed: {item['cell']}")
        d.mkdir(parents=True)
        write_json(d / "started.json", {**item, "freeze_sha256": plan["freeze_sha256"],
                   "started_utc": datetime.now(timezone.utc).isoformat()})
        proposal = service.propose((root / "prompts" / f"{item['cell']}.txt").read_text(), d)
        payload, valid, error = proposal.payload, False, proposal.error
        if not error:
            try:
                jsonschema.validate(payload, service.schema)
                tree = ast.parse(payload["solution_py"])
                if not any(isinstance(n, ast.FunctionDef) and n.name == "solve" for n in tree.body):
                    raise ValueError("top-level solve required")
                valid = True
            except (jsonschema.ValidationError, SyntaxError, ValueError) as exc:
                error = str(exc)[:1800]
        feedback = {"program_valid": False, "error": error}
        if valid:
            write_json(d / "proposal.json", payload)
            (d / "solution.py").write_text(payload["solution_py"])
            case = json.loads((root / "task_bundle" / f"{item['case_id']}.json").read_text())
            feedback = core.execute(root, d, plan, {"case_id": item["case_id"],
                                                     "family": case["pde"]["type"]})
        write_json(d / "result.json", {**item, "schema_valid": valid, "feedback": feedback,
            "error": error, "decision_note": payload.get("decision_note") if valid else None,
            "check_plan": payload.get("check_plan") if valid else None,
            "freeze_sha256": plan["freeze_sha256"]})
        print(json.dumps({"cell": item["cell"], "schema": valid,
                          "program_valid": bool(feedback.get("program_valid"))}), flush=True)
        if proposal.error:
            raise RuntimeError(f"terminal provider failure; recorded once: {proposal.error}")
    results = list((root / "runs").glob("**/result.json"))
    if len(results) != plan["planned_requests"]:
        raise ValueError("incomplete planned denominator")
    write_json(root / "complete.json", {"planned": plan["planned_requests"],
        "recorded": len(results), "freeze_sha256": plan["freeze_sha256"],
        "result_hashes": {str(p.relative_to(root)): digest(p) for p in results}})


def analyze(root: Path) -> None:
    plan = verify(root)
    complete = json.loads((root / "complete.json").read_text())
    if complete["recorded"] != plan["planned_requests"]:
        raise ValueError("incomplete cohort")
    rows = []
    for item in plan["cells"]:
        d = root / "runs" / item["cell"]
        result_path = d / "result.json"
        if digest(result_path) != complete["result_hashes"][str(result_path.relative_to(root))]:
            raise ValueError("completed result changed")
        row = json.loads(result_path.read_text())
        score = None
        if row["feedback"].get("program_valid"):
            with np.load(d / "prediction.npz", allow_pickle=False) as z:
                pred = z["u"]
            with np.load(root / "verifier_bundle" / f"{item['case_id']}.npz", allow_pickle=False) as z:
                score = core.fixed_support_error(pred, z["u"])
        row["score"] = score
        row["validated_recovery"] = bool(score and score.get("valid"))
        provider_record = json.loads((d / "provider_record.json").read_text())
        row["finish_reason"] = provider_record.get("finish_reason")
        row["usage"] = provider_record.get("usage", {})
        rows.append(row)
    summaries = {}
    for arm in ARMS:
        m = [r for r in rows if r["arm"] == arm]
        summaries[arm] = {"planned": len(m), "schema_valid": sum(r["schema_valid"] for r in m),
            "finite_delivery": sum(bool(r["feedback"].get("program_valid")) for r in m),
            "validated_recovery": sum(r["validated_recovery"] for r in m)}
    pairs = {(r["case_id"], r["draw"], r["repeat"], r["arm"]): r for r in rows}
    contrasts = []
    for case_id, draw, _ in CASES:
        for repeat in range(2):
            base = {"case_id": case_id, "draw": draw, "repeat": repeat}
            base["AC_minus_A"] = int(pairs[case_id, draw, repeat, "AC"]["validated_recovery"]) - int(pairs[case_id, draw, repeat, "A"]["validated_recovery"])
            base["AK_minus_A"] = int(pairs[case_id, draw, repeat, "AK"]["validated_recovery"]) - int(pairs[case_id, draw, repeat, "A"]["validated_recovery"])
            base["AK_minus_AC"] = int(pairs[case_id, draw, repeat, "AK"]["validated_recovery"]) - int(pairs[case_id, draw, repeat, "AC"]["validated_recovery"])
            contrasts.append(base)
    output = {"planned": plan["planned_requests"], "summaries": summaries,
              "contrasts": contrasts, "rows": rows,
              "claim_boundary": "Five frozen failure states, three task identities, two repeats, one model; delivery-contract ablation only."}
    write_json(root / "analysis.json", output)
    print(json.dumps(summaries, indent=2))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("prepare", "preflight", "run", "analyze"))
    p.add_argument("--root", type=Path, default=OUT)
    a = p.parse_args()
    {"prepare": prepare, "preflight": preflight, "run": run, "analyze": analyze}[a.mode](a.root.resolve())


if __name__ == "__main__":
    main()
