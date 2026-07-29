#!/usr/bin/env python3
"""Build and freeze the source-grounded Matbench expt_gap startup prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_task_prior_evidence import audit_evidence_candidates
from scripts.build_adbench_speech_fixed_prior import (
    _assessment,
    _evidence,
    _html_text,
    _sha256,
    _write_source,
)
from scripts.build_matbench_expt_gap_canary import TASK_ID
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
from scripts.task_prior_contracts import QUERY_BUCKETS, TASK_CONTRACT, atomic_write_json


MATBENCH_COMMIT = "936176db18ca4cd7b38cbd957c017a5bac770c6b"
MATMINER_COMMIT = "8ddb18c74064ab3668d7b5aed7c360abdfdae5de"
MATMINER_METADATA_BLOB = "adf353223dbb9f9cc833ca67a08592b46033deb5"
SCIKIT_VERSION = "1.9.0"
SCIKIT_URLS = {
    "S002": "https://scikit-learn.org/stable/modules/ensemble.html",
    "S003": "https://scikit-learn.org/stable/modules/linear_model.html",
    "S004": "https://scikit-learn.org/stable/modules/feature_extraction.html",
}
FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)([0-9]*\.?[0-9]*)")


def _task_statistics(snapshot: Path) -> dict[str, object]:
    train = pd.read_csv(snapshot / "agent_seed" / "public" / "train.csv")
    elements: set[str] = set()
    element_counts: list[int] = []
    parenthesized = 0
    for formula in train["composition"].astype(str):
        present = {element for element, _ in FORMULA_TOKEN.findall(formula)}
        elements.update(present)
        element_counts.append(len(present))
        parenthesized += int("(" in formula or ")" in formula)
    target = train["target"].to_numpy(dtype=float)
    return {
        "training_rows": len(train),
        "unique_elements": len(elements),
        "element_count_min": min(element_counts),
        "element_count_median": float(np.median(element_counts)),
        "element_count_max": max(element_counts),
        "parenthesized_formula_rows": parenthesized,
        "target_zero_rows": int(np.count_nonzero(np.isclose(target, 0.0))),
        "target_min": float(target.min()),
        "target_median": float(np.median(target)),
        "target_max": float(target.max()),
        "target_std": float(target.std()),
    }


def _task_facts(stats: dict[str, object]) -> bytes:
    lines = [
        "# Frozen Matbench expt_gap public task facts",
        f"training rows: {stats['training_rows']}",
        f"training unique element identities: {stats['unique_elements']}",
        f"elements per composition minimum: {stats['element_count_min']}",
        f"elements per composition median: {stats['element_count_median']:.1f}",
        f"elements per composition maximum: {stats['element_count_max']}",
        f"training formulas containing parentheses: {stats['parenthesized_formula_rows']}",
        f"training targets equal to zero eV: {stats['target_zero_rows']}",
        f"training target minimum eV: {stats['target_min']:.6f}",
        f"training target median eV: {stats['target_median']:.6f}",
        f"training target maximum eV: {stats['target_max']:.6f}",
        f"training target standard deviation eV: {stats['target_std']:.6f}",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _metadata_text(metadata_path: Path) -> bytes:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    task = metadata["matbench_expt_gap"]
    bibtex = str(task["bibtex_refs"][0])
    match = re.search(r"abstract=\{(.*?)\},\nissn=", bibtex, flags=re.DOTALL)
    if match is None:
        raise ValueError("Matbench abstract is missing from frozen metadata")
    abstract = re.sub(r"\s+", " ", match.group(1)).strip()
    return (
        "# Frozen matminer metadata for matbench_expt_gap\n"
        f"description: {task['description']}\n"
        f"entries: {task['num_entries']}\n"
        f"file type: {task['file_type']}\n"
        f"data URL: {task['url']}\n"
        f"data SHA-256: {task['hash']}\n"
        f"dataset reference: {task['reference']}\n"
        f"paper abstract: {abstract}\n"
    ).encode("utf-8")


def _build_sources(
    package: Path,
    *,
    snapshot: Path,
    metadata: Path,
    ensemble_doc: Path,
    linear_doc: Path,
    feature_doc: Path,
) -> list[dict[str, object]]:
    stats = _task_statistics(snapshot)
    facts = _task_facts(stats)
    _write_source(
        package,
        source_id="S000",
        artifact="task_facts.md",
        content=facts,
        record={
            "acquisition_kind": "repository",
            "title": "Matbench expt_gap frozen public training facts",
            "url": (
                "https://github.com/materialsproject/matbench/blob/"
                f"{MATBENCH_COMMIT}/matbench/matbench_v0.1_validation.json"
            ),
            "repository_url": "https://github.com/materialsproject/matbench",
            "commit_sha": MATBENCH_COMMIT,
            "scope_note": "Only agent-visible training rows are summarized.",
        },
    )
    metadata_raw = metadata.read_bytes()
    metadata_text = _metadata_text(metadata)
    _write_source(
        package,
        source_id="S001",
        artifact="metadata.md",
        content=metadata_text,
        extras={"dataset_metadata.json": metadata_raw},
        record={
            "acquisition_kind": "repository",
            "title": "matminer dataset metadata for Matbench expt_gap",
            "url": (
                "https://github.com/hackingmaterials/matminer/blob/"
                f"{MATMINER_COMMIT}/src/matminer/datasets/dataset_metadata.json"
            ),
            "repository_url": "https://github.com/hackingmaterials/matminer",
            "commit_sha": MATMINER_COMMIT,
            "blob_sha": MATMINER_METADATA_BLOB,
            "raw_artifact": "dataset_metadata.json",
            "raw_sha256": hashlib.sha256(metadata_raw).hexdigest(),
            "transformation": "Extracted only expt_gap metadata and paper text.",
        },
    )
    docs = {
        "S002": (ensemble_doc, "scikit-learn ensemble methods user guide"),
        "S003": (linear_doc, "scikit-learn linear models user guide"),
        "S004": (feature_doc, "scikit-learn feature extraction user guide"),
    }
    for source_id, (path, title) in docs.items():
        raw = path.read_bytes()
        _write_source(
            package,
            source_id=source_id,
            artifact="parsed.md",
            content=_html_text(raw),
            extras={"page.html": raw},
            record={
                "acquisition_kind": "page",
                "title": title,
                "url": SCIKIT_URLS[source_id],
                "documentation_version": SCIKIT_VERSION,
                "raw_artifact": "page.html",
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
                "transformation": "HTML text extraction with whitespace normalization",
            },
        )
    return [
        _evidence(
            "E000", "S000", "task_facts.md",
            f"training rows: {stats['training_rows']}\ntraining unique element identities: {stats['unique_elements']}",
            kind="fact",
            claim=f"The visible set has {stats['training_rows']} rows across {stats['unique_elements']} element identities.",
            task_relation="Sample size and representation width are known before route selection.",
            limitations=["Counts alone do not determine response complexity."],
        ),
        _evidence(
            "E001", "S000", "task_facts.md",
            (
                f"training targets equal to zero eV: {stats['target_zero_rows']}\n"
                f"training target minimum eV: {stats['target_min']:.6f}\n"
                f"training target median eV: {stats['target_median']:.6f}\n"
                f"training target maximum eV: {stats['target_max']:.6f}\n"
                f"training target standard deviation eV: {stats['target_std']:.6f}"
            ),
            kind="fact",
            claim="The visible band-gap response includes zero values and spans a broad continuous range.",
            task_relation="Observable response heterogeneity can falsify overly simple response assumptions.",
            limitations=["Response spread does not identify the best estimator."],
        ),
        _evidence(
            "E101", "S001", "metadata.md",
            "Matbench v0.1 test dataset for predicting experimental band gap from composition alone.",
            kind="fact",
            claim="The benchmark predicts experimental band gap from composition alone.",
            task_relation="No crystal structure is available to the downstream method.",
            limitations=["Composition can support many derived representations."],
        ),
        _evidence(
            "E102", "S001", "metadata.md",
            "The reference algorithm, Automatminer, is a highly-extensible, fully automated ML pipeline for predicting materials properties from materials primitives (such as composition and crystal structure) without user intervention or hyperparameter tuning.",
            kind="fact",
            claim="Matbench treats representation and modeling from material primitives as central.",
            task_relation="Composition is the only material primitive exposed in this task.",
            limitations=["The abstract does not reveal the held-out expt_gap route."],
        ),
        _evidence(
            "E103", "S001", "metadata.md",
            "a traditional descriptor-based Random Forest model",
            kind="fact",
            claim="The benchmark paper includes descriptor-based nonlinear ensembles as a general reference family.",
            task_relation="Descriptors and nonlinear interactions are relevant general mechanisms for composition prediction.",
            limitations=["This is suite-wide and contains no target-fold outcome."],
        ),
        _evidence(
            "E201", "S002", "parsed.md",
            "GBDT is an excellent model for both regression and classification, in particular for tabular data.",
            kind="fact",
            claim="The ensemble guide identifies boosted trees as a strong general tabular family.",
            task_relation="Composition features form a tabular regression surface.",
            limitations=["General suitability does not establish held-out performance."],
        ),
        _evidence(
            "E202", "S002", "parsed.md",
            "The sklearn.ensemble module includes two averaging algorithms based on randomized decision trees : the RandomForest algorithm and the Extra-Trees method. Both algorithms are perturb-and-combine techniques",
            kind="fact",
            claim="Random forests and Extra-Trees reduce variance by averaging perturbed trees.",
            task_relation="This provides a source-grounded averaging mechanism without prescribing a target implementation.",
            limitations=["Averaging need not outperform a regularized additive model."],
        ),
        _evidence(
            "E301", "S003", "parsed.md",
            "Ridge regression addresses some of the problems of Ordinary Least Squares by imposing a penalty on the size of the coefficients.",
            kind="fact",
            claim="Ridge controls coefficient size with an explicit penalty.",
            task_relation="Element fractions are correlated by the composition-sum constraint.",
            limitations=["Shrinkage cannot represent arbitrary nonlinear interactions."],
        ),
        _evidence(
            "E302", "S003", "parsed.md",
            "the least-squares estimate becomes highly sensitive to random errors in the observed target, producing a large variance. This situation of multicollinearity can arise",
            kind="fact",
            claim="Multicollinearity can make unregularized least squares high variance.",
            task_relation="Composition fractions lie on a constrained simplex.",
            limitations=["The quote does not quantify this split's collinearity."],
        ),
        _evidence(
            "E401", "S004", "parsed.md",
            "The class DictVectorizer can be used to convert feature arrays represented as lists of standard Python dict objects to the NumPy/SciPy representation used by scikit-learn estimators.",
            kind="fact",
            claim="Named sparse mappings preserve element identities for standard estimators.",
            task_relation="Formulae can be mapped to element-fraction dictionaries.",
            limitations=["Identity fractions omit physical element descriptors."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Predict owner-held experimental band gap from composition.",
        "benchmark": f"Matbench v0.1 expt_gap at {MATBENCH_COMMIT}, official folds",
        "primary_metrics": ["mean absolute error"],
        "secondary_metrics": ["RMSE", "valid submission rate"],
        "budget": "One model call and one open hypothesis in the treatment round",
        "known_baseline": "Normalized element fractions with standardized Ridge regression",
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["owner evaluator", "official folds", "public training data"],
        "forbidden_inputs": [
            "hidden labels or metrics", "Matbench leaderboard outcomes",
            "native canary hypotheses or methods", "native canary metrics",
            "sibling-arm outputs", "current treatment outcomes",
        ],
        "fixed_conditions": ["official folds", "metric", "edit surface", "round budget"],
        "available_capabilities": ["Python", "NumPy", "pandas", "SciPy", "scikit-learn"],
        "reproduction_target": "Preserve the row-level regression interface and finite predictions",
        "source_constraints": [
            "agent-visible task data, frozen metadata, and independent public documentation only",
            "no target-fold outcomes or target implementations",
        ],
        "task_visible_local_files": ["method.py", "public/train.csv", "task contract"],
        "protected_edit_markers": ["owner-only evaluation boundary"],
    }


def _prior_candidate() -> dict[str, object]:
    return {
        "contract_version": LATENT_PRIOR_CANDIDATE_CONTRACT,
        "properties": [
            {
                "property_id": "P_additive_linear_response_sufficient",
                "property_type": "assumption",
                "proposition": "An additive function of normalized element fractions is sufficient for the target experimental-band-gap accuracy.",
                "scope_conditions": ["only composition is visible", "the official held-out fold follows the visible response geometry"],
                "observable_implications": ["Regularized additive residuals show no stable interaction structure.", "Nonlinear partitions do not materially improve public MAE."],
                "evidence_assessments": [
                    _assessment("E000", 0.65, 0.60, 0.20),
                    _assessment("E001", 0.80, 0.75, -0.45),
                    _assessment("E103", 0.90, 0.85, -0.85),
                    _assessment("E201", 0.75, 0.65, -0.75),
                    _assessment("E301", 0.55, 0.50, 0.25),
                ],
            },
            {
                "property_id": "P_element_descriptors_material",
                "property_type": "mechanism",
                "proposition": "Physical element descriptors contain held-out band-gap signal beyond element identity and fraction alone.",
                "scope_conditions": ["no crystal structure is available", "descriptors use no endpoint labels"],
                "observable_implications": ["Descriptor summaries reduce error beyond identity fractions.", "Identity-only residuals align with omitted periodic-property contrasts."],
                "evidence_assessments": [
                    _assessment("E000", 0.45, 0.40, 0.20),
                    _assessment("E101", 0.70, 0.65, -0.20),
                    _assessment("E102", 0.90, 0.85, 0.75),
                    _assessment("E103", 0.95, 0.90, 0.85),
                    _assessment("E401", 0.70, 0.60, -0.55),
                ],
            },
            {
                "property_id": "P_ensemble_variance_reduction_material",
                "property_type": "mechanism",
                "proposition": "Averaging perturbed composition predictors materially reduces held-out prediction variance.",
                "scope_conditions": ["the visible training set is fixed", "base predictors remain individually auditable"],
                "observable_implications": ["Perturbed fits disagree on individual formulas.", "Averaging reduces public error or instability."],
                "evidence_assessments": [
                    _assessment("E000", 0.55, 0.50, 0.15),
                    _assessment("E103", 0.70, 0.60, 0.45),
                    _assessment("E201", 0.70, 0.60, 0.45),
                    _assessment("E202", 1.00, 0.95, 0.90),
                    _assessment("E301", 0.35, 0.30, -0.25),
                ],
            },
            {
                "property_id": "P_regularization_critical",
                "property_type": "mechanism",
                "proposition": "Explicit complexity control materially affects generalization under the frozen composition-data budget.",
                "scope_conditions": ["the training split remains fixed", "the method may add interactions or descriptors"],
                "observable_implications": ["Small complexity changes produce material public-MAE changes.", "Shrinkage, averaging, or leaf-size controls improve stability."],
                "evidence_assessments": [
                    _assessment("E000", 0.75, 0.70, -0.35),
                    _assessment("E202", 0.65, 0.60, 0.45),
                    _assessment("E301", 0.95, 0.90, 0.85),
                    _assessment("E302", 0.90, 0.85, 0.80),
                    _assessment("E401", 0.35, 0.30, 0.15),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "Matbench expt_gap composition experimental band gap official folds",
        "baseline": "composition regression regularized linear baseline",
        "method": "materials composition descriptors nonlinear ensemble",
        "implementation": "scikit-learn composition dictionary regression",
        "failure": "composition band gap regression overfitting omitted descriptors",
        "recent": "current materials property benchmark documentation",
    }
    return {
        "contract_version": "egab.task_prior_queries.v1",
        "queries": [
            {"query_id": f"Q{i:02d}", "bucket": bucket, "query": terms[bucket], "success_signal": f"Find source-grounded {bucket} evidence."}
            for i, bucket in enumerate(QUERY_BUCKETS, start=1)
        ],
    }


def build(
    run_root: Path,
    *,
    snapshot: Path,
    metadata: Path,
    ensemble_doc: Path,
    linear_doc: Path,
    feature_doc: Path,
) -> dict[str, object]:
    root = run_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    package = root / "package"
    package.mkdir(parents=True)
    candidates = _build_sources(
        package,
        snapshot=snapshot.expanduser().resolve(),
        metadata=metadata.expanduser().resolve(),
        ensemble_doc=ensemble_doc.expanduser().resolve(),
        linear_doc=linear_doc.expanduser().resolve(),
        feature_doc=feature_doc.expanduser().resolve(),
    )
    audit, evidence = audit_evidence_candidates(package, candidates)
    if audit["status"] != "ok":
        raise ValueError(f"source evidence audit failed: {audit['violations']}")
    contract = _task_contract()
    prior = compile_latent_scientific_prior(
        contract, evidence, _prior_candidate(), kappa=1.0
    )
    errors = validate_latent_scientific_prior(prior)
    if errors:
        raise ValueError("; ".join(errors))
    (package / "search").mkdir()
    atomic_write_json(package / "search" / "queries.json", _queries())
    atomic_write_json(package / "search" / "candidates.json", [])
    (package / "search" / "retrieval_log.jsonl").write_text("", encoding="utf-8")
    atomic_write_json(package / "task_contract.json", contract)
    atomic_write_json(package / "evidence_candidates.json", candidates)
    atomic_write_json(package / "evidence_audit.json", audit)
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(package / "latent_prior_candidate.json", _prior_candidate())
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
    arms = generate_fixed_prior_arms(package, root / "arms", include_permuted=True)
    priors = {
        arm: json.loads((root / "arms" / arm / "task_start_prior.json").read_text(encoding="utf-8"))
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    actionability = prior_actionability_diagnostics(priors["LITERATURE_PRIOR"])
    arm_audit = {
        "all_arms": list(arms) == list(ALL_ARMS),
        "shared_evidence_hash": len({arms[arm]["evidence_packet_sha256"] for arm in ALL_ARMS if arm != "NATIVE"}) == 1,
        "identical_factor_text": len({factor_text_sha256(value) for value in priors.values()}) == 1,
        "uniform_is_half": all(row["probability_true"] == 0.5 for row in priors["UNIFORM_PRIOR"]["factors"]),
        "permuted_preserves_multiset": sorted(row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]) == sorted(row["probability_true"] for row in priors["LITERATURE_PRIOR"]["factors"]),
        "permuted_changes_assignment": [row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]] != [row["probability_true"] for row in priors["LITERATURE_PRIOR"]["factors"]],
        "proposal_space_open": all(value["proposal_space"] == "open" for value in arms.values()),
        "online_update_disabled": all(value["online_prior_update"] is False for value in arms.values()),
    }
    if not all(arm_audit.values()):
        raise ValueError(f"fixed arm audit failed: {arm_audit}")
    report: dict[str, object] = {
        "task_id": TASK_ID,
        "package_manifest_sha256": _sha256((package / "manifest.json").read_bytes()),
        "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
        "prior_readiness": prior["prior_readiness"],
        "prior_probabilities": {str(row["property_id"]): row["prior_probability"] for row in prior["properties"]},
        "prior_actionability": actionability,
        "arm_audit": arm_audit,
        "treatment_status": "blocked_until_explicit_launch" if actionability["status"] == "ready" else "blocked_prior_not_actionable",
    }
    atomic_write_json(root / "FREEZE_AUDIT.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_root", type=Path)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--ensemble-doc", type=Path, required=True)
    parser.add_argument("--linear-doc", type=Path, required=True)
    parser.add_argument("--feature-doc", type=Path, required=True)
    args = parser.parse_args(argv)
    preexisting = args.run_root.exists()
    try:
        report = build(
            args.run_root,
            snapshot=args.snapshot,
            metadata=args.metadata,
            ensemble_doc=args.ensemble_doc,
            linear_doc=args.linear_doc,
            feature_doc=args.feature_doc,
        )
    except Exception:
        if not preexisting and args.run_root.exists() and not (args.run_root / "FREEZE_AUDIT.json").exists():
            shutil.rmtree(args.run_root)
        raise
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
