#!/usr/bin/env python3
"""Build and freeze the source-grounded AlgoTune Robertson startup prior."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_task_prior_evidence import audit_evidence_candidates
from scripts.fixed_task_prior import factor_text_sha256, prior_actionability_diagnostics
from scripts.freeze_task_prior import freeze_task_prior, verify_task_prior
from scripts.generate_fixed_prior_arms import ALL_ARMS, generate_fixed_prior_arms
from scripts.latent_scientific_prior import (
    LATENT_PRIOR_CANDIDATE_CONTRACT,
    compile_latent_scientific_prior,
    validate_latent_scientific_prior,
)
from scripts.local_evidence_store import (
    build_local_evidence_store,
    validate_local_evidence_store,
)
from scripts.task_prior_contracts import (
    EVIDENCE_CONTRACT,
    QUERY_BUCKETS,
    TASK_CONTRACT,
    atomic_write_json,
)


TASK_ID = "algotune-ode-stiff-robertson-v1"
ALGOTUNE_COMMIT = "dff9914c10800c7a031c9e8c3d4d1c8cd1b38906"
SCIPY_COMMIT = "ea194aeb77d8e7f1b1c4221ef8e086c3de7e056b"
SCIPY_IVP_BLOB = "fee56ef5eca8e395946e29ad74de57514f47349f"
SUNDIALS_COMMIT = "aedc088437064dd55b35c000145f7f5db6ee49e3"
SUNDIALS_MATH_BLOB = "e4f235bb10bada88746a3bf5e4791ff5bcf48901"
CATALYST_COMMIT = "ae55024af9289d201b353d27859b29909a5e3bde"
CATALYST_CONSERVATION_BLOB = "339f5bd28829381882547690e09194074faa8113"
PMC_ID = "PMC5498684"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fetch(url: str, *, attempts: int = 3) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "EGAB/1.0"})
    error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return response.read()
        except Exception as exc:  # pragma: no cover - network dependent
            error = exc
            if attempt + 1 < attempts:
                time.sleep(2**attempt)
    assert error is not None
    raise error


def _github_blob(repository: str, blob_sha: str) -> bytes:
    payload = json.loads(
        _fetch(f"https://api.github.com/repos/{repository}/git/blobs/{blob_sha}")
    )
    if payload.get("sha") != blob_sha or payload.get("encoding") != "base64":
        raise ValueError(f"unexpected GitHub blob response for {repository}@{blob_sha}")
    return base64.b64decode(str(payload["content"]), validate=False)


def _write_source(
    package: Path,
    *,
    source_id: str,
    artifact: str,
    content: bytes,
    record: dict[str, object],
    extras: dict[str, bytes] | None = None,
) -> None:
    source_root = package / "sources" / source_id
    source_root.mkdir(parents=True)
    (source_root / artifact).write_bytes(content)
    for relative, extra_content in (extras or {}).items():
        (source_root / relative).write_bytes(extra_content)
    atomic_write_json(
        source_root / "source.json",
        {
            "source_id": source_id,
            "status": "retained",
            "artifact": artifact,
            "parsed_artifact": artifact,
            "sha256": _sha256(content),
            **record,
        },
    )


def _paper_text(raw_xml: bytes) -> bytes:
    root = ET.fromstring(raw_xml)
    title = "".join(root.findtext(".//article-title", default=""))
    paragraphs: list[str] = []
    for paragraph in root.findall(".//body//p"):
        text = "".join(paragraph.itertext())
        normalized = " ".join(text.split())
        if normalized:
            paragraphs.append(normalized)
    content = f"# {title}\n\n" + "\n\n".join(paragraphs) + "\n"
    return content.encode("utf-8")


def _evidence(
    evidence_id: str,
    source_id: str,
    artifact: str,
    quote: str,
    *,
    kind: str,
    claim: str,
    task_relation: str,
    limitations: list[str],
    confidence: str = "high",
) -> dict[str, object]:
    return {
        "evidence_id": evidence_id,
        "source_id": source_id,
        "evidence_kind": kind,
        "claim": claim,
        "quote": quote,
        "locator": {"artifact": artifact},
        "task_relation": task_relation,
        "route_implication": (
            "This evidence updates a task-start factor belief but does not prescribe "
            "an implementation or restrict the open proposal space."
        ),
        "limitations": limitations,
        "confidence": confidence,
        "review_status": "accepted",
    }


def _assessment(
    evidence_id: str, relevance: float, scope_match: float, support: float
) -> dict[str, object]:
    return {
        "evidence_id": evidence_id,
        "relevance": relevance,
        "scope_match": scope_match,
        "directional_support": support,
    }


def _build_sources(package: Path, algotune_root: Path) -> list[dict[str, object]]:
    description_path = (
        algotune_root / "AlgoTuneTasks" / "ode_stiff_robertson" / "description.txt"
    )
    if not description_path.is_file():
        raise FileNotFoundError(f"missing public Robertson description: {description_path}")
    description = description_path.read_bytes()
    _write_source(
        package,
        source_id="S000",
        artifact="description.txt",
        content=description,
        record={
            "acquisition_kind": "repository",
            "title": "AlgoTune Robertson Chemical Kinetics Solver Task",
            "url": (
                "https://github.com/oripress/AlgoTune/blob/"
                f"{ALGOTUNE_COMMIT}/AlgoTuneTasks/ode_stiff_robertson/description.txt"
            ),
            "commit_sha": ALGOTUNE_COMMIT,
            "scope_note": "Public task description only; no results, validator, or reference solver.",
        },
    )

    scipy = _github_blob("scipy/scipy", SCIPY_IVP_BLOB)
    _write_source(
        package,
        source_id="S001",
        artifact="ivp.py",
        content=scipy,
        record={
            "acquisition_kind": "page",
            "title": "SciPy solve_ivp documentation source",
            "url": "https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html",
            "repository_url": "https://github.com/scipy/scipy",
            "commit_sha": SCIPY_COMMIT,
            "blob_sha": SCIPY_IVP_BLOB,
        },
    )

    sundials = _github_blob("LLNL/sundials", SUNDIALS_MATH_BLOB)
    _write_source(
        package,
        source_id="S002",
        artifact="Mathematics.rst",
        content=sundials,
        record={
            "acquisition_kind": "page",
            "title": "SUNDIALS CVODE Mathematics",
            "url": "https://sundials.readthedocs.io/en/latest/cvode/Mathematics_link.html",
            "repository_url": "https://github.com/LLNL/sundials",
            "commit_sha": SUNDIALS_COMMIT,
            "blob_sha": SUNDIALS_MATH_BLOB,
        },
    )

    catalyst = _github_blob("SciML/Catalyst.jl", CATALYST_CONSERVATION_BLOB)
    _write_source(
        package,
        source_id="S003",
        artifact="conservation_laws.md",
        content=catalyst,
        record={
            "acquisition_kind": "page",
            "title": "Catalyst conservation-law documentation",
            "url": "https://docs.sciml.ai/Catalyst/stable/model_creation/conservation_laws/",
            "repository_url": "https://github.com/SciML/Catalyst.jl",
            "commit_sha": CATALYST_COMMIT,
            "blob_sha": CATALYST_CONSERVATION_BLOB,
        },
    )

    paper_url = (
        f"https://www.ebi.ac.uk/europepmc/webservices/rest/{PMC_ID}/fullTextXML"
    )
    paper_xml = _fetch(paper_url)
    paper = _paper_text(paper_xml)
    _write_source(
        package,
        source_id="S004",
        artifact="parsed.txt",
        content=paper,
        extras={"fulltext.xml": paper_xml},
        record={
            "acquisition_kind": "paper",
            "title": (
                "Methods of Model Reduction for Large-Scale Biological Systems: "
                "A Survey of Current Methods and Trends"
            ),
            "url": "https://doi.org/10.1007/s11538-017-0277-2",
            "fulltext_url": paper_url,
            "doi": "10.1007/s11538-017-0277-2",
            "pmcid": PMC_ID,
            "raw_artifact": "fulltext.xml",
            "raw_sha256": _sha256(paper_xml),
            "transformation": "UTF-8 XML paragraph text extraction with whitespace normalization",
        },
    )

    return [
        _evidence(
            "E000",
            "S000",
            "description.txt",
            """$$\\frac{dy_1}{dt} = -k_1 y_1 + k_3 y_2 y_3$$
$$\\frac{dy_2}{dt} = k_1 y_1 - k_2 y_2^2 - k_3 y_2 y_3$$
$$\\frac{dy_3}{dt} = k_2 y_2^2$$""",
            kind="inference",
            claim=(
                "The three published right-hand sides sum to zero, so the total "
                "species amount is a conserved quantity in the stated dynamics."
            ),
            task_relation="This is an algebraic consequence of the public Robertson equations.",
            limitations=["The invariant can be perturbed by numerical error in a computed trajectory."],
        ),
        _evidence(
            "E001",
            "S000",
            "description.txt",
            (
                "This system is characterized by widely varying timescales due to the "
                "large difference in magnitude between the rate constants, making it "
                "extremely stiff and challenging to solve with standard numerical methods."
            ),
            kind="fact",
            claim="The public task identifies the Robertson system as extremely stiff.",
            task_relation="The statement directly characterizes the benchmark dynamics.",
            limitations=["The statement does not rank stiff solver implementations by runtime."],
        ),
        _evidence(
            "E101",
            "S003",
            "conservation_laws.md",
            (
                "Catalyst can detect, and eliminate for differential-equation based models, "
                "*conserved quantities*, i.e. linear combinations of species which are "
                "conserved via their chemistry."
            ),
            kind="fact",
            claim="Conserved chemical quantities can be eliminated from ODE models.",
            task_relation="Robertson is a chemical-kinetics ODE with an algebraic total-species invariant.",
            limitations=[
                "Catalyst says performance may improve; it does not guarantee a speedup for a three-state system."
            ],
        ),
        _evidence(
            "E102",
            "S004",
            "parsed.txt",
            (
                "As Eq. (4b) is linear following integration, it can be solved explicitly "
                "and used to eliminate up to h state-variables and their associated ODEs "
                "from the system defined by Eq. (4a)."
            ),
            kind="fact",
            claim="Conservation relations can eliminate state variables and their ODEs.",
            task_relation="The Robertson right-hand sides expose one exact linear conservation relation.",
            limitations=[
                "The paper surveys biological systems broadly and reports typical reduction percentages only for large systems."
            ],
        ),
        _evidence(
            "E201",
            "S001",
            "ivp.py",
            (
                "Explicit Runge-Kutta methods ('RK23', 'RK45', 'DOP853') should be used\n"
                "        for non-stiff problems and implicit methods ('Radau', 'BDF') for\n"
                "        stiff problems [9]_."
            ),
            kind="fact",
            claim="SciPy distinguishes implicit Radau/BDF methods as stiff-problem methods.",
            task_relation="The public Robertson task is explicitly described as extremely stiff.",
            limitations=["The documentation does not assert that one implicit method is always fastest."],
        ),
        _evidence(
            "E202",
            "S002",
            "Mathematics.rst",
            (
                "For stiff problems,\nCVODE includes the Backward Differentiation Formulas "
                "(BDF) in\nso-called fixed-leading coefficient (FLC) form"
            ),
            kind="fact",
            claim="CVODE provides BDF formulas for stiff problems.",
            task_relation="The task has severe timescale separation and is labeled stiff.",
            limitations=[
                "This establishes solver-family suitability, not a guaranteed winner among BDF, Radau, and LSODA."
            ],
        ),
        _evidence(
            "E301",
            "S001",
            "ivp.py",
            (
                "It is generally recommended to provide the Jacobian rather than\n"
                "            relying on a finite-difference approximation."
            ),
            kind="fact",
            claim="SciPy generally recommends supplied Jacobians over finite differences.",
            task_relation="Radau and BDF perform implicit work on the three-state Robertson system.",
            limitations=[
                "The documentation does not quantify callback overhead or net benefit for a very small system."
            ],
        ),
        _evidence(
            "E302",
            "S002",
            "Mathematics.rst",
            (
                "the Jacobian may be supplied by a user routine, or approximated\n"
                "by difference quotients, at the user’s option."
            ),
            kind="fact",
            claim="CVODE can use either a supplied Jacobian or difference quotients.",
            task_relation="This identifies a concrete source of implicit-solver work relevant to Robertson.",
            limitations=["It does not establish that supplying derivatives is faster in every dimension."],
        ),
        _evidence(
            "E303",
            "S002",
            "Mathematics.rst",
            (
                "In the dense case, this scheme requires\n"
                ":math:`N` evaluations of :math:`f`, one for each column of :math:`J`."
            ),
            kind="fact",
            claim="Dense finite-difference Jacobian construction requires one RHS evaluation per column.",
            task_relation="Robertson has three state columns, so the mechanism exists but is small in absolute size.",
            limitations=["Only three columns are present in this task, limiting possible savings."],
        ),
        _evidence(
            "E401",
            "S001",
            "ivp.py",
            (
                "If components of y have different scales, it might be\n"
                "            beneficial to set different `atol` values for different components by\n"
                "            passing array_like with shape (n,) for `atol`."
            ),
            kind="fact",
            claim="SciPy supports component-specific absolute tolerances for differently scaled states.",
            task_relation="Robertson's terminal species concentrations can occupy very different scales.",
            limitations=[
                "Relaxing tolerances too far can violate benchmark correctness; documentation does not give task-safe values."
            ],
        ),
        _evidence(
            "E402",
            "S002",
            "Mathematics.rst",
            (
                "The multiplicative weights used are based on the current\n"
                "solution and on the relative and absolute tolerances input by the user,\n"
                "namely\n\n.. math::\n   W_i = 1 / [\\text{rtol} \\cdot |y_i| + \\text{atol}_i ] \\, ."
            ),
            kind="fact",
            claim="CVODE error weights combine relative tolerance with component absolute tolerances.",
            task_relation="The benchmark returns all three components, including small concentrations.",
            limitations=["The weighting formula alone does not identify a correctness-preserving tolerance."],
        ),
        _evidence(
            "E403",
            "S002",
            "Mathematics.rst",
            (
                "At every step, the\nlocal error is estimated and required to satisfy tolerance conditions,\n"
                "and the step is redone with reduced step size whenever that error test\nfails."
            ),
            kind="fact",
            claim="Failed local-error tests cause a repeated step at a smaller step size.",
            task_relation="This links tolerance policy to runtime as well as numerical accuracy.",
            limitations=["Observed speed impact depends on the task instance and solver behavior."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": (
            "Minimize correct-solver runtime for the public Robertson chemical-kinetics task."
        ),
        "benchmark": f"AlgoTune ode_stiff_robertson at {ALGOTUNE_COMMIT}",
        "budget": "Fixed DeepScientist rounds and one model call per round",
        "known_baseline": "Official task-start solver exposed through the isolated evaluator",
        "reproduction_target": "Preserve all public and owner-held correctness checks",
        "primary_metrics": ["paired CPU-pinned speedup versus official baseline"],
        "secondary_metrics": ["correct instances", "paired speedup CV"],
        "allowed_edits": ["solver.py"],
        "forbidden_edits": ["owner evaluator", "validator", "reference solver", "task data"],
        "forbidden_inputs": [
            "AlgoTune results directory",
            "hidden expected values",
            "validator internals",
            "current treatment outcomes",
        ],
        "task_visible_local_files": ["solver.py", "public round context"],
        "source_constraints": [
            "public task description and independent public literature only",
            "no benchmark outcome tables or target implementations",
        ],
        "fixed_conditions": ["CPU affinity", "correctness gate", "round budget"],
        "available_capabilities": ["Python", "NumPy", "SciPy"],
        "protected_edit_markers": ["owner-only evaluation boundary"],
    }


def _prior_candidate() -> dict[str, object]:
    return {
        "contract_version": LATENT_PRIOR_CANDIDATE_CONTRACT,
        "properties": [
            {
                "property_id": "P_conservation_reduction",
                "property_type": "mechanism",
                "proposition": (
                    "A nontrivial linear conservation relation is active in the Robertson "
                    "dynamics, making one represented species algebraically dependent."
                ),
                "scope_conditions": [
                    "the public three-species equations are unchanged",
                    "the conserved total is determined by the initial state",
                ],
                "observable_implications": [
                    "The sum of the three species remains near its initial value across the trajectory.",
                    "The differential dynamics have rank below the represented state dimension.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 1.0, 1.0, 1.0),
                    _assessment("E101", 0.8, 0.65, 0.9),
                    _assessment("E102", 0.8, 0.65, 0.9),
                ],
            },
            {
                "property_id": "P_analytic_jacobian",
                "property_type": "mechanism",
                "proposition": (
                    "Jacobian construction contributes materially to implicit integration "
                    "work in the Robertson task."
                ),
                "scope_conditions": [
                    "an implicit method is active",
                    "finite-difference derivative work is not fully amortized",
                    "the system remains small and dense",
                ],
                "observable_implications": [
                    "Derivative handling changes right-hand-side evaluation counts or wall-clock time.",
                    "Any benefit is bounded by the three-state dimension and callback overhead.",
                ],
                "evidence_assessments": [
                    _assessment("E301", 0.85, 0.7, 1.0),
                    _assessment("E302", 0.8, 0.65, 0.9),
                    _assessment("E303", 0.8, 0.65, 0.9),
                ],
            },
            {
                "property_id": "P_stiff_solver_family",
                "property_type": "mechanism",
                "proposition": (
                    "Timescale separation is strong enough that stiff-stability behavior "
                    "materially governs Robertson runtime."
                ),
                "scope_conditions": [
                    "the published rate-constant scale separation is present",
                    "integration spans both fast transients and slow evolution",
                ],
                "observable_implications": [
                    "Non-stiff explicit integration requires unusually many steps or fails.",
                    "More than one implicit stiff-solver family can remain plausible before measurement.",
                ],
                "evidence_assessments": [
                    _assessment("E001", 1.0, 1.0, 1.0),
                    _assessment("E201", 0.75, 0.65, 0.9),
                    _assessment("E202", 0.75, 0.65, 0.85),
                ],
            },
            {
                "property_id": "P_tolerance_policy",
                "property_type": "mechanism",
                "proposition": (
                    "Component scale differences make error-control policy material to the "
                    "runtime-correctness tradeoff in Robertson integration."
                ),
                "scope_conditions": [
                    "all three terminal components are correctness-relevant",
                    "species magnitudes differ during the integration",
                ],
                "observable_implications": [
                    "Component error weights differ over the trajectory.",
                    "Error-test failures and accepted step sizes respond to tolerance changes.",
                ],
                "evidence_assessments": [
                    _assessment("E001", 0.5, 0.45, 0.5),
                    _assessment("E401", 0.85, 0.75, 0.9),
                    _assessment("E402", 0.8, 0.7, 0.9),
                    _assessment("E403", 0.8, 0.7, 0.9),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "Robertson stiffness conserved total species scales",
        "baseline": "implicit stiff integration local error control",
        "method": "conservation Jacobian BDF Radau component tolerance",
        "implementation": "finite difference Jacobian RHS evaluations error weights",
        "failure": "small system overhead tolerance correctness stability limits",
        "recent": "current SciPy SUNDIALS Catalyst Robertson guidance",
    }
    return {
        "contract_version": "egab.task_prior_queries.v1",
        "queries": [
            {
                "query_id": f"Q{index:02d}",
                "bucket": bucket,
                "query": terms[bucket],
                "success_signal": f"Find source-grounded {bucket} evidence.",
            }
            for index, bucket in enumerate(QUERY_BUCKETS, start=1)
        ],
    }


def build(run_root: Path, algotune_root: Path) -> dict[str, object]:
    run_root = run_root.expanduser().resolve()
    if run_root.exists():
        raise FileExistsError(f"Robertson prior run already exists: {run_root}")
    package = run_root / "package"
    package.mkdir(parents=True)
    candidates = _build_sources(package, algotune_root.expanduser().resolve())

    audit, evidence = audit_evidence_candidates(package, candidates)
    if audit["status"] != "ok":
        raise ValueError(f"source evidence audit failed: {audit['violations']}")
    contract = _task_contract()
    candidate = _prior_candidate()
    prior = compile_latent_scientific_prior(
        contract, evidence, candidate, kappa=0.5
    )
    prior_errors = validate_latent_scientific_prior(prior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))

    (package / "search").mkdir()
    atomic_write_json(package / "search" / "queries.json", _queries())
    atomic_write_json(package / "search" / "candidates.json", [])
    (package / "search" / "retrieval_log.jsonl").write_text("", encoding="utf-8")
    atomic_write_json(package / "task_contract.json", contract)
    atomic_write_json(package / "evidence_candidates.json", candidates)
    atomic_write_json(package / "evidence_audit.json", audit)
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(package / "latent_prior_candidate.json", candidate)
    atomic_write_json(package / "latent_prior.json", prior)
    store = build_local_evidence_store(package, evidence)
    store_errors = validate_local_evidence_store(store, root=package)
    if store_errors:
        raise ValueError("; ".join(store_errors))
    atomic_write_json(package / "evidence_store.json", store)

    manifest = freeze_task_prior(package)
    verification = verify_task_prior(package)
    if verification["status"] != "ok":
        raise ValueError(f"frozen package verification failed: {verification}")
    arms = generate_fixed_prior_arms(package, run_root / "arms", include_permuted=True)

    prior_probabilities = {
        str(row["property_id"]): row["prior_probability"]
        for row in prior["properties"]
    }
    literature = json.loads(
        (run_root / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    uniform = json.loads(
        (run_root / "arms" / "UNIFORM_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    permuted = json.loads(
        (run_root / "arms" / "PERMUTED_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    prior_actionability = prior_actionability_diagnostics(literature)
    arm_audit = {
        "all_arms": list(arms) == list(ALL_ARMS),
        "shared_evidence_hash": len(
            {
                arms[arm]["evidence_packet_sha256"]
                for arm in ALL_ARMS
                if arm != "NATIVE"
            }
        )
        == 1,
        "identical_factor_text": len(
            {
                factor_text_sha256(value)
                for value in (uniform, literature, permuted)
            }
        )
        == 1,
        "uniform_is_half": all(
            row["probability_true"] == 0.5 for row in uniform["factors"]
        ),
        "permuted_preserves_multiset": sorted(
            row["probability_true"] for row in permuted["factors"]
        )
        == sorted(row["probability_true"] for row in literature["factors"]),
        "permuted_changes_assignment": [
            row["probability_true"] for row in permuted["factors"]
        ]
        != [row["probability_true"] for row in literature["factors"]],
        "proposal_space_open": all(
            value["proposal_space"] == "open" for value in arms.values()
        ),
        "online_update_disabled": all(
            value["online_prior_update"] is False for value in arms.values()
        ),
    }
    if not all(arm_audit.values()):
        raise ValueError(f"fixed arm audit failed: {arm_audit}")
    report: dict[str, object] = {
        "task_id": TASK_ID,
        "package_manifest_sha256": _sha256(
            (package / "manifest.json").read_bytes()
        ),
        "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
        "prior_readiness": prior["prior_readiness"],
        "prior_probabilities": prior_probabilities,
        "prior_actionability": prior_actionability,
        "arm_audit": arm_audit,
        "treatment_status": (
            "blocked_until_explicit_launch"
            if prior_actionability["status"] == "ready"
            else "blocked_prior_not_actionable"
        ),
    }
    atomic_write_json(run_root / "FREEZE_AUDIT.json", report)
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_root", type=Path)
    parser.add_argument("--algotune-root", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_preexisted = args.run_root.exists()
    try:
        report = build(args.run_root, args.algotune_root)
    except Exception:
        if (
            not output_preexisted
            and args.run_root.exists()
            and not (args.run_root / "FREEZE_AUDIT.json").exists()
        ):
            shutil.rmtree(args.run_root)
        raise
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
