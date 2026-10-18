"""Frozen, shared-initial N/B/M solver revisions with post-completion scoring."""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
from urllib.request import Request, urlopen

import jsonschema
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.run_prior_vectorization_autoresearch import atomic_write_json, atomic_write_text
from gate_pdeagentbench_runtime import COMMIT, digest, fixed_support_error
from run_vectorization_westlake import WestlakeProposalProvider


PROTOCOL = ROOT / "docs/prior-pde-cross-family-screen-protocol.md"
SCHEMA = ROOT / "schemas/pde_prior_proposal.schema.json"
BACKGROUND = (
    "Finite-element methods approximate a PDE by a weak variational problem on a mesh. "
    "Boundary conditions and the required output field are part of the current problem. "
    "Spatial approximation, time discretization, and linear-solver convergence are distinct "
    "sources of error. A running program does not establish numerical accuracy, and a "
    "small algebraic residual does not establish discretization accuracy."
)
SOURCES = {
    "poisson": "https://docs.fenicsproject.org/dolfinx/v0.10.0/python/demos/demo_poisson.html",
    "stokes": "https://docs.fenicsproject.org/dolfinx/v0.10.0/python/demos/demo_stokes.html",
    "heat": "https://jsdokken.com/dolfinx-tutorial/chapter2/heat_equation.html",
    "convection_diffusion": "https://www.karlin.mff.cuni.cz/~hron/fenics-tutorial/convection_diffusion/doc.html",
    "cg": "https://petsc.org/release/manualpages/KSP/KSPCG/",
}
METHODS = {
    "poisson": (
        "For positive scalar diffusion with all-boundary Dirichlet conditions, a conforming "
        "weak form is integral(kappa*grad(u).grad(v))=integral(f*v). Variable kappa belongs "
        "inside that integral, not outside a constant-coefficient Laplacian. CG requires "
        "a symmetric definite operator and suitable symmetric definite preconditioner; "
        "do not transfer CG to a nonsymmetric transport or saddle-point system. Check "
        "the returned KSP convergence reason and compare coarse/refined solves at common "
        "interior points. If coefficients have high contrast or the difference is large, "
        "test stronger preconditioning or spatial refinement before trusting the residual."
    ),
    "heat": (
        "For a diffusive transient with a supplied initial field, backward Euler solves "
        "a mass-plus-diffusion system at each next time, with the previous field on the "
        "right-hand side. Evaluate time-dependent forcing and boundary values at that next "
        "time, and update the previous field after the solve. This stability choice does "
        "not remove time or spatial truncation error. Compare dt with dt/2 and a spatial "
        "refinement at common points. If differences remain large, reduce the relevant "
        "step/mesh; do not replace the evolved interior by an extrapolated boundary formula."
    ),
    "convection_diffusion": (
        "The transport weak form includes epsilon*grad(u).grad(v) plus (beta.grad(u))*v. "
        "The advective operator is generally nonsymmetric, so diffusion-only CG is not "
        "a justified general default. When cell advection dominates diffusion, a standard "
        "Galerkin method can need streamline stabilization. SUPG adds a streamline-weighted "
        "test of the strong residual, including the forcing term. Diagnose the cell Peclet "
        "scale from beta, epsilon and mesh size and compare stabilization/refinement at "
        "common points. If coarse and refined/stabilized fields disagree, revise the mesh "
        "or stabilization; do not apply a large diffusion correction without checking "
        "whether it erases the transported field."
    ),
    "stokes": (
        "For steady incompressible Stokes, velocity and pressure form a coupled saddle-point "
        "system. Taylor-Hood P2/P1 is a stable mixed example; equal-order spaces require "
        "a justified stabilization. Enforce velocity boundaries on boundary facets rather "
        "than constraining interior nodes, and handle the pressure nullspace/uniqueness "
        "without changing the velocity target. A scalar Poisson CG recipe does not apply "
        "to the full indefinite mixed operator. Check the KSP reason and a discrete "
        "divergence diagnostic; compare a refined solve or direct solve if either fails. "
        "Return the requested velocity magnitude sampled from the solved vector field."
    ),
}


def provider():
    return WestlakeProposalProvider(base_url="http://47.114.62.223/v1", model="deepseek-flash",
        max_tokens=32768, temperature=0.6, timeout=480, schema=SCHEMA, stream=True)


def source_hashes():
    return {str(path.relative_to(ROOT)): digest(path) for path in (
        Path(__file__).resolve(), Path(__file__).with_name("run_vectorization_westlake.py"),
        Path(__file__).with_name("gate_pdeagentbench_runtime.py"), SCHEMA, PROTOCOL,
        ROOT / "scripts/run_prior_vectorization_autoresearch.py",
    )}


def canonical_hash(payload):
    return "sha256:" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def prepare(root, checkout, runtime):
    if root.exists() and any(root.iterdir()):
        raise ValueError("Prepare requires a fresh campaign root")
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip() != COMMIT:
        raise ValueError("Unexpected upstream commit")
    if runtime != Path(sys.prefix).resolve():
        raise ValueError("Prepare must use the admitted numerical runtime")
    from pdebench.oracle import OracleSolver
    from pdebench.sandbox.executor import _build_agent_case_spec

    admission_path = ROOT / "artifacts/pdeagentbench-task-admission-20261007/admission_manifest.json"
    admission = json.loads(admission_path.read_text())
    identities = [row["case_id"] for row in admission["cases"]
                  if row["admission_status"] == "oracle_ready_for_baseline_screen"]
    if len(identities) != 7:
        raise ValueError("Expected the seven agent-outcome-blind admitted identities")
    all_cases = {row["id"]: row for row in map(json.loads,
                  (checkout / "data/benchmark_v2.jsonl").read_text().splitlines())}
    bundle = root / "task_bundle"
    verifier = root / "verifier_bundle"
    bundle.mkdir(parents=True)
    verifier.mkdir()
    snapshots = bundle / "source_snapshots"
    snapshots.mkdir()
    for name, url in SOURCES.items():
        with urlopen(Request(url, headers={"User-Agent": "EGAB-evidence-freeze"}), timeout=30) as response:
            body = response.read(1_000_001)
        if len(body) > 1_000_000:
            raise ValueError("Source snapshot exceeds archive limit")
        (snapshots / f"{name}.html").write_bytes(body)
    shutil.copyfile(checkout / "pdebench/docs/DOLFINX_GUIDE.md", bundle / "common_api.md")
    wrapper = ROOT / "artifacts/pdeagentbench-runtime-gate-20261007/reference_solver/_runner.py"
    shutil.copyfile(wrapper, bundle / "runner.py")
    shutil.copyfile(SCHEMA, bundle / "proposal_schema.json")
    shutil.copyfile(PROTOCOL, bundle / "protocol.md")
    shutil.copyfile(ROOT / "artifacts/pdeagentbench-runtime-gate-20261007/environment_lock.json",
                    bundle / "environment_lock.json")
    atomic_write_json(bundle / "materials.json", {"B": BACKGROUND, "M": METHODS,
                      "sources": SOURCES, "authorship": "researcher-authored method summaries; public-source grounded"})
    task_rows = []
    for case_id in identities:
        case = all_cases[case_id]
        public = _build_agent_case_spec(case)
        # Threshold-setting metadata is absent from every generation and child execution.
        public.pop("evaluation_config", None)
        oc = case["oracle_config"]
        family = oc["pde"]["type"]
        oracle = OracleSolver().solve(oc)
        if not np.isfinite(oracle.reference).all() or not np.linalg.norm(oracle.reference):
            raise ValueError(f"Unusable unit-square reference: {case_id}")
        admitted = next(row for row in admission["cases"] if row["case_id"] == case_id)
        if admitted["case_sha256"] != canonical_hash(case):
            raise ValueError(f"Case changed since admission: {case_id}")
        atomic_write_json(bundle / f"{case_id}.json", public)
        np.savez(verifier / f"{case_id}.npz", u=oracle.reference)
        task_rows.append({"case_id": case_id, "family": family,
                          "accuracy_threshold": admitted["accuracy_threshold"],
                          "reference_file": f"{case_id}.npz", "reference_shape": list(oracle.reference.shape),
                          "case_file": f"{case_id}.json", "oracle_calibration_error": oracle.baseline_error})
        print(f"frozen reference: {case_id}", flush=True)
    permutations = list(itertools.permutations(("N", "B", "M")))
    blocks = [{"case_id": row["case_id"], "family": row["family"], "draw": draw,
               "revision_order": list(permutations[index % len(permutations)])}
              for index, (row, draw) in enumerate((r, d) for r in task_rows for d in range(2))]
    plan = {"schema": "egab.pde_prior_screen_plan.v1", "status": "frozen_before_requests",
            "commit": COMMIT, "runtime": str(runtime), "home_value": os.environ["HOME"],
            "tasks": task_rows, "blocks": blocks, "planned_request_count": len(blocks) * 4,
            "model": provider().metadata(), "source_hashes": source_hashes(),
            "admission_hash": digest(admission_path), "draws_per_case": 2,
            "execution": {"cpu": 2, "threads": 1, "timeout_seconds": 300,
                          "output_cap_bytes": 1_000_000, "file_size_limit_bytes": 64 * 1024 ** 2,
                          "address_space_limit_bytes": 8 * 1024 ** 3},
            "feedback": "initial execution status, shape, finite coverage, runtime and logs; no reference scores",
            "analysis": {"primary": "planned_loss_M_minus_N", "failure_loss": 1,
                         "valid_loss": "min(relative_L2,1)", "quality": "common_valid_M_minus_N",
                         "minimum_common_valid_cases": 4, "inference": "descriptive; family collapsed"},
            "task_file_hashes": {path.relative_to(root).as_posix(): digest(path)
                                 for folder in (bundle, verifier) for path in sorted(folder.rglob("*")) if path.is_file()},
            "frozen_utc": datetime.now(timezone.utc).isoformat()}
    plan["freeze_hash"] = canonical_hash(plan)
    atomic_write_json(root / "search_plan.json", plan)
    return plan


def verify_plan(root):
    plan = json.loads((root / "search_plan.json").read_text())
    unsigned = {key: value for key, value in plan.items() if key != "freeze_hash"}
    if plan["freeze_hash"] != canonical_hash(unsigned) or plan["source_hashes"] != source_hashes():
        raise ValueError("Campaign code/protocol changed since freeze")
    for relative, expected in plan["task_file_hashes"].items():
        if digest(root / relative) != expected:
            raise ValueError(f"Frozen task artifact changed: {relative}")
    return plan


def execution_command(workspace, plan):
    runtime = Path(plan["runtime"])
    settings = plan["execution"]
    command = ["taskset", "-c", str(settings["cpu"]), "timeout", "--kill-after=5",
               str(settings["timeout_seconds"]), "bwrap", "--unshare-all", "--die-with-parent", "--new-session"]
    for directory in ("/usr", "/lib", "/lib64", "/etc", "/sys"):
        if Path(directory).exists():
            command.extend(["--ro-bind", directory, directory])
    command.extend(["--symlink", "usr/bin", "/bin", "--bind", str(workspace / "home"), plan["home_value"],
                    "--ro-bind", str(runtime), str(runtime), "--bind", str(workspace), "/work",
                    "--chdir", "/work", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                    str(runtime / "bin/python"), "runner.py", "--script", "/work/solution.py",
                    "--case", "/work/case.json", "--outdir", "/work/output"])
    return command


def execute(root, directory, plan, block):
    workspace = directory / "workspace"
    workspace.mkdir()
    (workspace / "home").mkdir()
    (workspace / "output").mkdir()
    shutil.copyfile(directory / "solution.py", workspace / "solution.py")
    shutil.copyfile(root / "task_bundle/runner.py", workspace / "runner.py")
    case_path = root / "task_bundle" / f"{block['case_id']}.json"
    shutil.copyfile(case_path, workspace / "case.json")
    runtime = plan["runtime"]
    environment = {"PATH": f"{runtime}/bin:/usr/bin:/bin", "HOME": plan["home_value"],
                   "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                   "XDG_CACHE_HOME": "/tmp/cache", "PYTHONDONTWRITEBYTECODE": "1"}
    command = execution_command(workspace.resolve(), plan)
    import resource
    settings = plan["execution"]

    def limits():
        resource.setrlimit(resource.RLIMIT_AS, (settings["address_space_limit_bytes"],) * 2)
        resource.setrlimit(resource.RLIMIT_FSIZE, (settings["file_size_limit_bytes"],) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    started = time.monotonic()
    with (directory / "stdout.log").open("wb") as stdout, (directory / "stderr.log").open("wb") as stderr:
        completed = subprocess.run(command, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=stdout, stderr=stderr, preexec_fn=limits)
    feedback = {"program_valid": False, "returncode": completed.returncode,
                "wall_seconds": time.monotonic() - started,
                "stdout_excerpt": (directory / "stdout.log").read_bytes()[-4000:].decode(errors="replace"),
                "stderr_excerpt": (directory / "stderr.log").read_bytes()[-4000:].decode(errors="replace")}
    output = workspace / "output/solution.npz"
    if completed.returncode == 0 and output.exists() and output.stat().st_size <= settings["output_cap_bytes"]:
        try:
            with np.load(output, allow_pickle=False) as archive:
                values = archive["u"]
            grid = json.loads(case_path.read_text())["output"]["grid"]
            shape = [grid["ny"], grid["nx"]]
            feedback.update(output_shape=list(values.shape), required_shape=shape,
                            finite_points=int(np.isfinite(values).sum()), required_points=int(np.prod(shape)),
                            program_valid=list(values.shape) == shape and not np.iscomplexobj(values) and bool(np.isfinite(values).all()))
            shutil.copyfile(output, directory / "prediction.npz")
        except (OSError, ValueError, KeyError) as exc:
            feedback["output_error"] = str(exc)[:1000]
    return feedback


def prompt(root, block, arm, initial=None):
    case = json.loads((root / "task_bundle" / f"{block['case_id']}.json").read_text())
    material = json.loads((root / "task_bundle/materials.json").read_text())
    optional = "" if arm == "N" else material["B"]
    if arm == "M":
        optional += "\n\n" + material["M"][block["family"]]
    common = (
        "Implement a complete DOLFINx 0.10.0 numerical solver as solve(case_spec). "
        "Return the requested grid field under 'u' and solver_info with mesh_resolution, "
        "element_degree, ksp_type, pc_type, and rtol. Solve the supplied PDE numerically; "
        "do not extrapolate boundary or initial formulas into a final interior answer. "
        "Every prescribed unit-square grid point must be finite. Use the supplied physical "
        "parameters and time endpoint; spatial resolution, numerical method, time step "
        "and linear-solver configuration are your choices. One CPU, 300 seconds, 8 GiB "
        "address space, no network, and a fresh filesystem. You may perform diagnostics "
        "within that execution budget. Return strict JSON, including a concise decision "
        "note and check plan. Do not import this benchmark or read other case assets.\n\n"
        "Public case:\n" + json.dumps(case, sort_keys=True) + "\n\nCommon API reference:\n" +
        (root / "task_bundle/common_api.md").read_text()
    )
    if optional:
        common += "\n\nOptional prior material:\n" + optional
    if initial is not None:
        source = (initial / "solution.py").read_text() if (initial / "solution.py").exists() else "No valid initial source delivered."
        feedback = json.loads((initial / "cell_result.json").read_text())["feedback"]
        common += "\n\nInitial program:\n" + source + "\n\nPublic execution feedback:\n" + json.dumps(feedback, sort_keys=True)
        common += "\nRevise this initial program in one proposal; preserve useful choices and correct any observed errors."
    return common


def run_cell(root, plan, block, arm, service, initial=None):
    label = f"{block['case_id']}/draw-{block['draw']}/{arm}"
    directory = root / "runs" / label
    result_file = directory / "cell_result.json"
    if result_file.exists():
        return json.loads(result_file.read_text())
    if directory.exists():
        raise ValueError(f"Unresolved request cannot be repeated: {label}")
    directory.mkdir(parents=True)
    text = prompt(root, block, "N" if arm == "initial" else arm, initial)
    atomic_write_text(directory / "prompt.txt", text)
    atomic_write_json(directory / "started.json", {"cell": label, "freeze_hash": plan["freeze_hash"],
                                                  "started_utc": datetime.now(timezone.utc).isoformat()})
    proposal = service.propose(text, directory)
    if proposal.error:
        atomic_write_json(directory / "infrastructure_failure.json", {"cell": label, "error": proposal.error})
        raise RuntimeError(f"Terminal provider failure for {label}: {proposal.error}")
    payload = proposal.payload
    feedback = {"program_valid": False, "error": "No complete schema-valid Python proposal"}
    schema_valid = False
    try:
        jsonschema.validate(payload, service.schema)
        tree = ast.parse(payload["solution_py"])
        if not any(isinstance(node, ast.FunctionDef) and node.name == "solve" for node in tree.body):
            raise ValueError("A top-level solve(case_spec) function is required")
        schema_valid = True
    except (jsonschema.ValidationError, SyntaxError, ValueError) as exc:
        feedback["error"] = str(exc)[:1000]
    if schema_valid:
        atomic_write_json(directory / "proposal.json", payload)
        atomic_write_text(directory / "solution.py", payload["solution_py"])
        feedback = execute(root, directory, plan, block)
    result = {"cell": label, "case_id": block["case_id"], "family": block["family"],
              "draw": block["draw"], "arm": arm, "freeze_hash": plan["freeze_hash"],
              "schema_valid": schema_valid, "feedback": feedback,
              "solution_hash": digest(directory / "solution.py") if schema_valid else None,
              "initial_cell_hash": digest(initial / "cell_result.json") if initial else None,
              "decision_note": payload.get("decision_note") if isinstance(payload, dict) else None,
              "check_plan": payload.get("check_plan") if isinstance(payload, dict) else None}
    atomic_write_json(result_file, result)
    print(f"{label}: schema={schema_valid} program={feedback['program_valid']}", flush=True)
    return result


def run(root):
    plan = verify_plan(root)
    service = provider()
    if service.metadata() != plan["model"]:
        raise ValueError("Provider settings differ from the frozen plan")
    for block in plan["blocks"]:
        run_cell(root, plan, block, "initial", service)
    for block in plan["blocks"]:
        initial = root / "runs" / block["case_id"] / f"draw-{block['draw']}" / "initial"
        for arm in block["revision_order"]:
            run_cell(root, plan, block, arm, service, initial)
    results = list((root / "runs").glob("**/cell_result.json"))
    if len(results) != plan["planned_request_count"]:
        raise ValueError("Not every planned cell completed")
    manifest = {path.relative_to(root).as_posix(): digest(path) for path in sorted((root / "runs").rglob("*"))
                if path.is_file() and "__pycache__" not in path.parts}
    atomic_write_json(root / "search_complete.json", {"status": "complete", "freeze_hash": plan["freeze_hash"],
        "request_count": len(results), "expected_request_count": plan["planned_request_count"],
        "endpoint_opened": False, "artifact_hashes": manifest})


def analyze(root):
    plan = verify_plan(root)
    complete_path = root / "search_complete.json"
    if not complete_path.exists():
        raise ValueError("Cannot score an incomplete search")
    complete = json.loads(complete_path.read_text())
    if complete.get("freeze_hash") != plan["freeze_hash"] or complete.get("request_count") != 56:
        raise ValueError("Unexpected search completion")
    for name, expected in complete["artifact_hashes"].items():
        if digest(root / name) != expected:
            raise ValueError(f"Completed search artifact changed: {name}")
    output = root / "endpoint_analysis"
    if output.exists():
        raise ValueError("Endpoint already opened or has partial output")
    rows = []
    for path in sorted((root / "runs").glob("**/cell_result.json")):
        result = json.loads(path.read_text())
        valid = result["feedback"]["program_valid"]
        numerical = None
        if valid:
            with np.load(path.parent / "prediction.npz", allow_pickle=False) as archive:
                prediction = archive["u"]
            with np.load(root / "verifier_bundle" / f"{result['case_id']}.npz", allow_pickle=False) as archive:
                reference = archive["u"]
            numerical = fixed_support_error(prediction, reference)
            valid = numerical["valid"]
        rows.append({"case_id": result["case_id"], "family": result["family"], "draw": result["draw"],
                     "arm": result["arm"], "valid": valid,
                     "relative_l2": numerical["rel_l2"] if numerical else None,
                     "operational_loss": min(numerical["rel_l2"], 1) if valid else 1,
                     "cell_result_hash": digest(path)})
    pairs = []
    for block in plan["blocks"]:
        members = {row["arm"]: row for row in rows if row["case_id"] == block["case_id"] and row["draw"] == block["draw"]}
        n, m, b = (members[arm] for arm in ("N", "M", "B"))
        pairs.append({"case_id": block["case_id"], "family": block["family"], "draw": block["draw"],
                      "M_minus_N_loss": m["operational_loss"] - n["operational_loss"],
                      "B_minus_N_loss": b["operational_loss"] - n["operational_loss"],
                      "M_valid": m["valid"], "N_valid": n["valid"], "B_valid": b["valid"],
                      "M_minus_N_quality": m["relative_l2"] - n["relative_l2"] if m["valid"] and n["valid"] else None,
                      "B_minus_N_quality": b["relative_l2"] - n["relative_l2"] if b["valid"] and n["valid"] else None})
    case_rows = [{"case_id": task["case_id"], "family": task["family"],
                  "M_minus_N_loss": statistics.mean(p["M_minus_N_loss"] for p in pairs if p["case_id"] == task["case_id"]),
                  "B_minus_N_loss": statistics.mean(p["B_minus_N_loss"] for p in pairs if p["case_id"] == task["case_id"])}
                 for task in plan["tasks"]]
    family_rows = [{"family": family, "M_minus_N_loss": statistics.mean(r["M_minus_N_loss"] for r in case_rows if r["family"] == family),
                    "B_minus_N_loss": statistics.mean(r["B_minus_N_loss"] for r in case_rows if r["family"] == family)}
                   for family in sorted({r["family"] for r in case_rows})]
    common_valid_cases = {p["case_id"] for p in pairs if p["M_minus_N_quality"] is not None}
    quality_cases = [{"case_id": case_id, "family": next(p["family"] for p in pairs if p["case_id"] == case_id),
                      "common_valid_draws": sum(p["M_minus_N_quality"] is not None for p in pairs if p["case_id"] == case_id),
                      "M_minus_N_quality": statistics.mean(p["M_minus_N_quality"] for p in pairs
                                            if p["case_id"] == case_id and p["M_minus_N_quality"] is not None)}
                     for case_id in sorted(common_valid_cases)]
    partitions = {label: sum((p["M_valid"], p["N_valid"]) == identity for p in pairs)
                  for label, identity in (("both", (True, True)), ("M_only", (True, False)),
                                          ("N_only", (False, True)), ("neither", (False, False)))}
    output.mkdir()
    atomic_write_json(output / "observations.json", {"rows": rows, "search_complete_hash": digest(complete_path)})
    summary = {"schema": "egab.pde_prior_screen_analysis.v1", "status": "complete", "freeze_hash": plan["freeze_hash"],
               "search_complete_hash": digest(complete_path), "planned_requests": 56,
               "revision_cells": 42, "cases": case_rows, "families": family_rows, "pairs": pairs,
               "case_equal_M_minus_N_loss": statistics.mean(r["M_minus_N_loss"] for r in case_rows),
               "family_equal_M_minus_N_loss": statistics.mean(r["M_minus_N_loss"] for r in family_rows),
               "common_valid_quality": {"status": "DESCRIPTIVE_COMMON_VALID_QUALITY" if len(common_valid_cases) >= 4 else "INSUFFICIENT_COMMON_VALID_CASES",
                                        "common_valid_case_count": len(common_valid_cases), "cases": quality_cases,
                                        "validity_partitions": partitions,
                                        "case_equal_M_minus_N": statistics.mean(r["M_minus_N_quality"] for r in quality_cases) if quality_cases else None},
               "validity_by_arm": {arm: {"valid": sum(r["valid"] for r in rows if r["arm"] == arm),
                                         "planned": sum(r["arm"] == arm for r in rows)} for arm in ("initial", "N", "B", "M")},
               "claim_boundary": "Finite seven-case four-family screen; method and shortcut audit required; no general EGAB effect."}
    atomic_write_json(output / "analysis.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run", "analyze", "run-and-analyze"))
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, default=Path("/tmp/pde-agent-bench-gate.uZp8Rp/repo"))
    parser.add_argument("--runtime", type=Path, default=ROOT.parent / ".cache/egab-pde-runtime/env")
    args = parser.parse_args()
    root = args.output_root.resolve()
    try:
        if args.mode == "prepare":
            sys.path.insert(0, str(args.checkout.resolve()))
            plan = prepare(root, args.checkout.resolve(), args.runtime.resolve())
            print(json.dumps({"status": "frozen", "freeze_hash": plan["freeze_hash"], "requests": plan["planned_request_count"]}), flush=True)
        elif args.mode in ("run", "run-and-analyze"):
            run(root)
            if args.mode == "run-and-analyze":
                analyze(root)
        else:
            result = analyze(root)
            print(json.dumps({key: result[key] for key in ("status", "case_equal_M_minus_N_loss", "family_equal_M_minus_N_loss", "validity_by_arm")}), flush=True)
    except Exception as exc:
        if root.exists():
            atomic_write_json(root / "execution_failure.json", {"mode": args.mode, "error_type": type(exc).__name__, "error": str(exc),
                              "date_utc": datetime.now(timezone.utc).isoformat()})
        raise


if __name__ == "__main__":
    main()
