#!/usr/bin/env python3
"""Build and freeze the two-factor C-MAPSS FD002 startup prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

from pypdf import PdfReader

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_task_prior_evidence import audit_evidence_candidates
from scripts.build_adbench_speech_fixed_prior import (
    _assessment,
    _evidence,
    _write_source,
)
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
from scripts.prior_source_robustness import compile_prior_source_robustness
from scripts.task_prior_contracts import QUERY_BUCKETS, TASK_CONTRACT, atomic_write_json


TASK_ID = "anon-sequential-horizon-fd2-v0"
SOURCE_RECORDS = {
    "S001": {
        "filename": "ramasso_saxena_2014.pdf",
        "sha256": "25c158e4a97fcacc797c49a0f1b23a242d13f3a55d5699ee8ca5d72d10001305",
        "title": "Performance Benchmarking and Analysis of Prognostic Methods for CMAPSS Datasets",
        "url": "https://doi.org/10.36001/ijphm.2014.v5i2.2236",
        "fulltext_url": "https://papers.phmsociety.org/index.php/ijphm/article/download/2236/1223",
    },
    "S002": {
        "filename": "zhang_etal_2024_changepoint.pdf",
        "sha256": "4da3c61605c235ed643363cf79cc7e2e63b61e5665ba702f84e195cb1a62ffbf",
        "title": "A Change Point Detection Integrated Remaining Useful Life Estimation Model under Variable Operating Conditions",
        "url": "https://doi.org/10.1016/j.conengprac.2023.105840",
        "fulltext_url": "https://arxiv.org/pdf/2401.04351",
    },
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pdf_text(path: Path) -> bytes:
    text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    text = unicodedata.normalize("NFKC", text).translate(
        str.maketrans(
            {
                "\u2018": "'",
                "\u2019": "'",
                "\u201c": '"',
                "\u201d": '"',
                "\u2013": "-",
                "\u2014": "-",
            }
        )
    )
    text = re.sub(r"(?<=[A-Za-z])-\s+(?=[a-z])", "", text)
    return (re.sub(r"\s+", " ", text).strip() + "\n").encode("utf-8")


def _build_sources(package: Path, source_root: Path) -> list[dict[str, object]]:
    for source_id, record in SOURCE_RECORDS.items():
        path = source_root / str(record["filename"])
        raw = path.read_bytes()
        observed = _sha256(raw)
        if observed != record["sha256"]:
            raise ValueError(f"source hash mismatch for {path.name}: {observed}")
        parsed = _pdf_text(path)
        _write_source(
            package,
            source_id=source_id,
            artifact="parsed.md",
            content=parsed,
            extras={"paper.pdf": raw},
            record={
                "acquisition_kind": "paper",
                "title": record["title"],
                "url": record["url"],
                "fulltext_url": record["fulltext_url"],
                "raw_artifact": "paper.pdf",
                "raw_sha256": observed,
                "transformation": (
                    "pypdf text extraction, NFKC normalization, line-wrap "
                    "dehyphenation, punctuation normalization, and whitespace collapse"
                ),
            },
        )

    return [
        _evidence(
            "E101",
            "S001",
            "parsed.md",
            (
                "These data were then divided into six bins corresponding to the six "
                "operating conditions by using a K-means clustering applied on channels "
                "3,4,and 5 (these columns represent operating conditions)1."
            ),
            kind="fact",
            claim=(
                "A published C-MAPSS workflow recovered six operating regimes from three "
                "operating-condition channels."
            ),
            task_relation=(
                "The anonymous task retains all 24 source measurements, including the "
                "three operating-condition coordinates."
            ),
            limitations=[
                "The excerpt describes one workflow and does not establish a unique clustering rule.",
            ],
        ),
        _evidence(
            "E102",
            "S001",
            "parsed.md",
            (
                "The data processing included data standardization defined specifically "
                "for each operating condition to obtain features in similar scales."
            ),
            kind="fact",
            claim=(
                "Published preprocessing treated sensor scale as conditional on operating regime."
            ),
            task_relation=(
                "The task exposes raw anonymous measurements from a multi-regime source."
            ),
            limitations=[
                "The review reports a prior method and does not isolate the gain from standardization.",
            ],
        ),
        _evidence(
            "E103",
            "S001",
            "parsed.md",
            (
                "The degradation is made of four phases (steady, knee, acceleration of "
                "degradation and failure), and a threshold on maximum RUL estimates is set to130."
            ),
            kind="fact",
            claim=(
                "Prior C-MAPSS analysis describes a steady early phase followed by later "
                "degradation phases."
            ),
            task_relation=(
                "The task currently labels every training cycle by exact distance to terminal failure."
            ),
            limitations=[
                "The reported threshold is method-specific and is not a universal task constant.",
            ],
        ),
        _evidence(
            "E201",
            "S002",
            "parsed.md",
            (
                "Consequently, reliable RUL estimation for devices under variable operating "
                "conditions is challenging as different devices exhibit heterogeneous and "
                "frequently changing degradation dynamics."
            ),
            kind="fact",
            claim=(
                "Variable operating conditions induce heterogeneous and changing degradation dynamics."
            ),
            task_relation=(
                "FD002 is the source of the anonymous multi-regime sequential task."
            ),
            limitations=[
                "Heterogeneity does not imply that every sensor requires regime-specific processing.",
            ],
        ),
        _evidence(
            "E202",
            "S002",
            "parsed.md",
            (
                "The need for representing a device's degradation process in a piecewise "
                "manner arises because its lifecycle can be broadly divided into two states: "
                "a healthy, normally operating state and a degradation state."
            ),
            kind="fact",
            claim=(
                "The literature distinguishes an early healthy state from a later degradation state."
            ),
            task_relation=(
                "The anonymous target is remaining horizon at a truncated terminal observation."
            ),
            limitations=[
                "The transition point can differ by sequence and is not directly observed.",
            ],
        ),
        _evidence(
            "E203",
            "S002",
            "parsed.md",
            (
                "In most existing papers on turbofan engines for instance, a constant value "
                "of 130 [21], [11] is recommended as the upper RUL limit for all devices, "
                "even under variable operating conditions. In contrast, learning the change "
                "point of individual devices allows for the unique RUL upper limit to be "
                "determined for each device according to Eq. (1)."
            ),
            kind="fact",
            claim=(
                "A shared early-life cap is common, but sequence-specific change points make "
                "the cap uncertain."
            ),
            task_relation=(
                "Any early-life target regularization must be selected without owner-held labels."
            ),
            limitations=[
                "The excerpt contrasts labeling assumptions rather than proving one estimator is best.",
            ],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Predict remaining horizon for truncated multivariate sequences.",
        "benchmark": "Anonymous owner-held sequential remaining-horizon regression",
        "budget": "Four fixed agent rounds and one proposal model call per round",
        "known_baseline": "Terminal-row histogram gradient boosting on raw measurements",
        "reproduction_target": "Preserve the method.py CLI and nonnegative row predictions",
        "primary_metrics": ["RMSE"],
        "secondary_metrics": ["MAE", "NASA asymmetric score", "valid submission rate"],
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["owner evaluator", "task split", "public training data"],
        "forbidden_inputs": [
            "hidden labels or metrics",
            "leaderboard result tables",
            "sibling-arm outputs",
            "Native screening outcomes",
            "current treatment outcomes",
        ],
        "task_visible_local_files": [
            "method.py",
            "program.md",
            "public/data_profile.json",
            "task contract",
        ],
        "source_constraints": [
            "public peer-reviewed or openly archived full text only",
            "mechanism excerpts only; no target code or result table",
        ],
        "fixed_conditions": ["data split", "metric", "edit surface", "round budget"],
        "available_capabilities": ["Python", "NumPy", "pandas", "SciPy", "scikit-learn"],
        "protected_edit_markers": ["owner-only evaluation boundary"],
    }


def _prior_candidate() -> dict[str, object]:
    return {
        "contract_version": LATENT_PRIOR_CANDIDATE_CONTRACT,
        "properties": [
            {
                "property_id": "P_regime_baseline_shift",
                "property_type": "mechanism",
                "proposition": (
                    "Sensor baselines vary materially across recurring operating regimes, "
                    "independently of degradation progression."
                ),
                "scope_conditions": [
                    "the sequences contain multiple recurring operating regimes",
                    "the anonymous measurements retain operating-condition coordinates",
                ],
                "observable_implications": [
                    "Low-dimensional operating-coordinate clusters have distinct conditional sensor baselines.",
                    "Regime-conditional baseline removal changes sequence-level validation error relative to global preprocessing.",
                ],
                "evidence_assessments": [
                    _assessment("E101", 1.0, 1.0, 1.0),
                    _assessment("E102", 0.95, 0.95, 0.9),
                    _assessment("E201", 0.9, 0.9, 0.85),
                ],
            },
            {
                "property_id": "P_healthy_stage_plateau",
                "property_type": "mechanism",
                "proposition": (
                    "An early healthy stage with weak RUL-identifying degradation signal "
                    "has approximately shared duration across sequences."
                ),
                "scope_conditions": [
                    "training sequences reach terminal failure",
                    "query sequences are observed only through a truncated endpoint",
                ],
                "observable_implications": [
                    "Early-cycle sensor states have weaker sequence-level association with exact remaining horizon than later-cycle states.",
                    "Public sequence-fold errors at high RUL change under training-target plateau assumptions.",
                ],
                "evidence_assessments": [
                    _assessment("E103", 0.9, 0.9, 0.85),
                    _assessment("E202", 1.0, 0.95, 1.0),
                    _assessment("E203", 0.85, 0.8, -0.7),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "C-MAPSS FD002 task structure operating conditions",
        "baseline": "C-MAPSS remaining useful life baseline preprocessing",
        "method": "C-MAPSS operating regime health stage mechanism",
        "implementation": "C-MAPSS regime normalization piecewise RUL labels",
        "failure": "C-MAPSS fixed RUL cap variable change point limitation",
        "recent": "variable operating conditions change point RUL estimation",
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


def _retrieval_records() -> tuple[list[dict[str, object]], str]:
    candidates = [
        {
            "source_id": source_id,
            "url": str(record["url"]),
            "status": "retained",
            "acquisition_mode": "open_access_full_text",
        }
        for source_id, record in sorted(SOURCE_RECORDS.items())
    ]
    rows = [
        json.dumps(
            {
                "query_id": f"Q{index:02d}",
                "source_id": row["source_id"],
                "url": row["url"],
                "status": "retained",
                "cache_reused": True,
            },
            ensure_ascii=True,
            sort_keys=True,
        )
        for index, row in enumerate(candidates, start=1)
    ]
    return candidates, "\n".join(rows) + "\n"


def build(run_root: Path, source_root: Path) -> dict[str, object]:
    root = run_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(f"C-MAPSS FD002 prior run already exists: {root}")
    package = root / "package"
    package.mkdir(parents=True)
    candidates = _build_sources(package, source_root.expanduser().resolve())
    audit, evidence = audit_evidence_candidates(package, candidates)
    if audit["status"] != "ok":
        raise ValueError(f"source evidence audit failed: {audit['violations']}")
    contract = _task_contract()
    candidate = _prior_candidate()
    prior = compile_latent_scientific_prior(contract, evidence, candidate, kappa=1.0)
    prior_errors = validate_latent_scientific_prior(prior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))

    (package / "search").mkdir()
    atomic_write_json(package / "search" / "queries.json", _queries())
    search_candidates, retrieval_log = _retrieval_records()
    atomic_write_json(package / "search" / "candidates.json", search_candidates)
    (package / "search" / "retrieval_log.jsonl").write_text(
        retrieval_log, encoding="utf-8"
    )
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
    robustness = compile_prior_source_robustness(prior)
    atomic_write_json(root / "PRIOR_SOURCE_ROBUSTNESS.json", robustness)
    arms = generate_fixed_prior_arms(
        package,
        root / "arms",
        include_permuted=True,
        robustness_report=robustness,
    )

    literature = json.loads(
        (root / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    uniform = json.loads(
        (root / "arms" / "UNIFORM_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    permuted = json.loads(
        (root / "arms" / "PERMUTED_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    actionability = prior_actionability_diagnostics(literature)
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
            {factor_text_sha256(value) for value in (uniform, literature, permuted)}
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
        "all_factors_source_robust": not robustness["fragile_factor_ids"],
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
        "contract_version": "egab.cmapss_fd002_prior_freeze.v1",
        "task_id": TASK_ID,
        "status": "frozen_before_agent_canary",
        "counted": False,
        "development_only": True,
        "factor_selection": [
            "P_regime_baseline_shift",
            "P_healthy_stage_plateau",
        ],
        "excluded_primary_factor": {
            "factor": "recent trajectory summaries",
            "reason": "collision-positive in an earlier non-counted Native screen",
        },
        "package_manifest_sha256": _sha256((package / "manifest.json").read_bytes()),
        "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
        "prior_readiness": prior["prior_readiness"],
        "prior_probabilities_before_robustness": {
            str(row["property_id"]): row["prior_probability"]
            for row in prior["properties"]
        },
        "prior_probabilities_after_robustness": {
            str(row["factor_id"]): row["probability_true"]
            for row in literature["factors"]
        },
        "prior_source_robustness": robustness,
        "prior_actionability": actionability,
        "arm_audit": arm_audit,
        "treatment_status": "blocked_until_native_canary_is_frozen",
    }
    atomic_write_json(root / "FREEZE_AUDIT.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_root", type=Path)
    parser.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args(argv)
    output_preexisted = args.run_root.exists()
    try:
        report = build(args.run_root, args.source_root)
    except Exception:
        if (
            not output_preexisted
            and args.run_root.exists()
            and not (args.run_root / "FREEZE_AUDIT.json").exists()
        ):
            shutil.rmtree(args.run_root)
        raise
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
