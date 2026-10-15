"""Run a fixed-budget factorial ablation of Stokes prior components."""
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
SOURCE = ROOT / "artifacts/pde-root-cause-prior-20261008"
OUT = ROOT / "artifacts/pde-stokes-prior-factorial-20261008"
PROTOCOL = ROOT / "docs/stokes-prior-factorial-protocol-20261008.md"
sys.path.insert(0, str(ROOT / "paper/analysis"))
sys.path.insert(0, str(ROOT / "scripts"))
import run_prior_pde_screen as core
from run_vectorization_westlake import WestlakeProposalProvider
from run_stokes_root_cause_prior import observed_runner, provenance, digest, write_json

ARMS = ("N", "B", "D", "R")
MAX_TOKENS = 24576
CARDS = {
    "N": "",
    "B": (
        "Environment repair fact: MUMPS is installed and available in this runtime. "
        "When using PETSc LU, select it explicitly with "
        "pc_factor_mat_solver_type='mumps' in petsc_options. Preserve the supplied "
        "weak form, boundary conditions, pressure gauge, mesh, and Function.eval "
        "sampling interface. Do not substitute zeros, analytic values, or nearest "
        "finite values for failed numerical output."
    ),
    "D": (
        "Diagnostic interpretation: KSP reason -11 together with a zero-finite "
        "solution vector localizes the failure to the linear solve/factorization, "
        "before point lookup or field sampling. Changing only the sampling path "
        "cannot repair this state. Preserve the supplied PDE and boundary data, "
        "and make the numerical solver produce a finite converged field before "
        "sampling; do not use synthetic or analytic replacement values."
    ),
    "R": (
        "Matched repair prior: KSP reason -11 and a zero-finite solution vector "
        "show that the default LU factorization failed before sampling. MUMPS is "
        "installed and available; with pc_type='lu', set "
        "pc_factor_mat_solver_type='mumps' in petsc_options. Preserve the weak "
        "form, boundary conditions, pressure gauge, mesh, and Function.eval "
        "sampling. After solving, require a positive KSP reason and finite mixed "
        "and velocity vectors before evaluating the grid; raise an error rather "
        "than fabricating values if any check fails."
    ),
}


def provider():
    return WestlakeProposalProvider(base_url="http://47.114.62.223/v1", model="deepseek-flash",
        max_tokens=MAX_TOKENS, temperature=0.6, timeout=480, schema=core.SCHEMA, stream=True)


def prompt(root: Path, draw: int, arm: str) -> str:
    case = json.loads((root / "task_bundle/stokes_basic.json").read_text())
    guide = (root / "task_bundle/common_api.md").read_text()
    initial = root / "initials" / f"draw-{draw}"
    base = (
        "Repair the complete DOLFINx 0.10.0 Stokes solver in one proposal. Return "
        "strict JSON with solution_py, decision_note, and check_plan. Use top-level "
        "solve(case_spec), petsc.LinearProblem, and Function.eval. Preserve the PDE, "
        "boundary data, pressure gauge, mesh, and required output interface where "
        "possible. Return velocity magnitude under 'u' and solver_info with "
        "mesh_resolution, element_degree, ksp_type, pc_type, and rtol. A negative "
        "KSP reason or non-finite solved field must trigger repair or an error. Do "
        "not replace failed numerical values by zeros, nearest-finite filler, or "
        "analytic expressions. Keep decision_note and check_plan concise; emit one "
        "JSON object and no Markdown. One CPU, 300 seconds, 8 GiB, no network.\n\n"
        "Public case:\n" + json.dumps(case, sort_keys=True)
        + "\n\nCommon API guide:\n" + guide
        + "\n\nOriginal failed program:\n" + (initial / "solution.py").read_text()
        + "\n\nPublic baseline execution observations:\n"
        + (initial / "public_feedback.json").read_text()
    )
    if CARDS[arm]:
        base += "\n\nOptional prior card:\n" + CARDS[arm]
    return base


def plan_cells():
    cells = []
    for repeat in range(3):
        order = ARMS[repeat:] + ARMS[:repeat]
        for draw in (0, 1):
            actual = tuple(reversed(order)) if draw else order
            for arm in actual:
                cells.append({"cell": f"draw-{draw}/repeat-{repeat}/{arm}",
                              "draw": draw, "repeat": repeat, "arm": arm})
    return cells


def prepare(root: Path) -> None:
    if root.exists() and any(root.iterdir()):
        raise ValueError("fresh campaign directory required")
    if not SOURCE.exists():
        raise ValueError("previous admitted campaign is missing")
    source_headroom = json.loads((SOURCE / "headroom.json").read_text())
    if not all(row["admitted"] for row in source_headroom):
        raise ValueError("source headroom is not admitted")
    root.mkdir(parents=True)
    bundle, verifier = root / "task_bundle", root / "verifier_bundle"
    bundle.mkdir(); verifier.mkdir()
    for name in ("stokes_basic.json", "common_api.md", "runner.py"):
        shutil.copyfile(SOURCE / "task_bundle" / name, bundle / name)
    shutil.copyfile(SOURCE / "verifier_bundle/stokes_basic.npz", verifier / "stokes_basic.npz")
    for draw in (0, 1):
        initial = root / "initials" / f"draw-{draw}"
        initial.mkdir(parents=True)
        source_initial = SOURCE / "initials" / f"draw-{draw}"
        for name in ("solution.py", "public_feedback.json"):
            shutil.copyfile(source_initial / name, initial / name)
    write_json(root / "materials.json", {"cards": CARDS,
        "word_counts": {arm: len(card.split()) for arm, card in CARDS.items()},
        "source_campaign": str(SOURCE)})
    cells = plan_cells()
    for item in cells:
        path = root / "prompts" / f"{item['cell']}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(prompt(root, item["draw"], item["arm"]))
    source_plan = json.loads((SOURCE / "plan.json").read_text())
    tracked = [p for folder in (bundle, verifier, root / "initials", root / "prompts")
               for p in folder.rglob("*") if p.is_file()]
    tracked += [root / "materials.json"]
    code = [Path(__file__).resolve(), PROTOCOL, Path(core.__file__).resolve(),
            ROOT / "paper/analysis/run_vectorization_westlake.py",
            ROOT / "paper/analysis/gate_pdeagentbench_runtime.py", core.SCHEMA,
            ROOT / "scripts/run_stokes_root_cause_prior.py"]
    plan = {"schema": "egab.stokes_prior_factorial.v1", "status": "frozen_before_requests",
            "arms": list(ARMS), "draws": 2, "repeats": 3, "independent_tasks": 1,
            "planned_requests": len(cells), "cells": cells, "max_tokens": MAX_TOKENS,
            "primary": "validated_numerical_recovery_planned_denominator",
            "source_campaign": str(SOURCE), "source_freeze_sha256": source_plan["freeze_sha256"],
            "runtime": source_plan["runtime"], "home_value": source_plan["home_value"],
            "execution": source_plan["execution"], "model": provider().metadata(),
            "artifact_hashes": {str(p.relative_to(root)): digest(p) for p in tracked},
            "code_hashes": {str(p): digest(p) for p in code},
            "frozen_utc": datetime.now(timezone.utc).isoformat()}
    unsigned = json.dumps(plan, sort_keys=True).encode()
    plan["freeze_sha256"] = hashlib.sha256(unsigned).hexdigest()
    write_json(root / "plan.json", plan)
    print(json.dumps({"planned_requests": len(cells), "max_tokens": MAX_TOKENS,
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
    service = provider()
    if service.metadata() != plan["model"]:
        raise ValueError("provider configuration changed")
    for item in plan["cells"]:
        directory = root / "runs" / item["cell"]
        if (directory / "result.json").exists():
            continue
        if directory.exists():
            raise ValueError(f"unresolved request must not be replayed: {item['cell']}")
        directory.mkdir(parents=True)
        write_json(directory / "started.json", {**item, "freeze_sha256": plan["freeze_sha256"],
                   "started_utc": datetime.now(timezone.utc).isoformat()})
        proposal = service.propose((root / "prompts" / f"{item['cell']}.txt").read_text(), directory)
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
                          "public_recovery": bool(obs["public_numerical_recovery"])}), flush=True)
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
        row["score"] = score
        row["validated_recovery"] = bool(row["provenance"]["public_numerical_recovery"]
            and score and score["valid"] and score["rel_l2"] <= 0.01)
        solves = row["provenance"]["runtime_audit"].get("linear_solves", [])
        row["observed_backends"] = [s["factor_solver_type"] for s in solves]
        row["observed_mumps"] = any(s["factor_solver_type"] == "mumps" for s in solves)
        if row["schema_valid"]:
            original = (root / "initials" / f"draw-{item['draw']}" / "solution.py").read_text()
            row["source_edit_fraction"] = 1 - difflib.SequenceMatcher(
                None, original.splitlines(), (directory / "solution.py").read_text().splitlines()).ratio()
        else:
            row["source_edit_fraction"] = None
        provider_record = json.loads((directory / "provider_record.json").read_text())
        row["usage"] = provider_record.get("usage", {})
        row["finish_reason"] = provider_record.get("finish_reason")
        rows.append(row)
    summaries = {}
    for arm in ARMS:
        members = [r for r in rows if r["arm"] == arm]
        summaries[arm] = {"planned": len(members),
            "schema_valid": sum(r["schema_valid"] for r in members),
            "finite_delivery": sum(bool(r["feedback"].get("program_valid")) for r in members),
            "solver_integrity": sum(r["provenance"]["solver_integrity"] for r in members),
            "observed_mumps": sum(r["observed_mumps"] for r in members),
            "validated_recovery": sum(r["validated_recovery"] for r in members)}
    by = {(r["draw"], r["repeat"], r["arm"]): r for r in rows}
    contrasts = [{"draw": d, "repeat": rep, "contrast": f"{arm}-N",
                  "recovery_delta": int(by[d, rep, arm]["validated_recovery"])
                    - int(by[d, rep, "N"]["validated_recovery"])}
                 for d in (0, 1) for rep in range(3) for arm in ("B", "D", "R")]
    output = {"planned": plan["planned_requests"], "summaries": summaries,
              "contrasts": contrasts, "rows": rows,
              "claim_boundary": "One PDE task, two source states, three repeats, one model; component-ablation evidence only."}
    write_json(root / "analysis.json", output)
    print(json.dumps(summaries, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "run", "analyze"))
    parser.add_argument("--root", type=Path, default=OUT)
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "analyze": analyze}[args.mode](args.root.resolve())


if __name__ == "__main__":
    main()
