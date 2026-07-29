#!/usr/bin/env python3
"""Build and freeze the source-grounded Matbench steels startup prior."""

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


TASK_ID = "matbench-steels-regression-v0"
MATBENCH_COMMIT = "936176db18ca4cd7b38cbd957c017a5bac770c6b"
MATMINER_COMMIT = "8ddb18c74064ab3668d7b5aed7c360abdfdae5de"
MATMINER_METADATA_BLOB = "adf353223dbb9f9cc833ca67a08592b46033deb5"
SCIKIT_VERSION = "1.9.0"
SCIKIT_URLS = {
    "S002": "https://scikit-learn.org/stable/modules/ensemble.html",
    "S003": "https://scikit-learn.org/stable/modules/linear_model.html",
    "S004": "https://scikit-learn.org/stable/modules/feature_extraction.html",
}
FORMULA_TOKEN = re.compile(r"([A-Z][a-z]?)([0-9]*\.?[0-9]+)")


def _task_statistics(snapshot: Path) -> dict[str, object]:
    train = pd.read_csv(snapshot / "agent_seed" / "public" / "train.csv")
    fractions: list[float] = []
    element_counts: list[int] = []
    elements: set[str] = set()
    rows_with_trace = 0
    for formula in train["composition"]:
        values: list[float] = []
        for element, amount in FORMULA_TOKEN.findall(str(formula)):
            elements.add(element)
            values.append(float(amount))
        total = sum(values)
        normalized = [value / total for value in values]
        fractions.extend(normalized)
        element_counts.append(len(normalized))
        rows_with_trace += int(any(value < 0.01 for value in normalized))
    target = train["target"].to_numpy(dtype=float)
    return {
        "training_rows": len(train),
        "unique_elements": len(elements),
        "elements": sorted(elements),
        "element_count_min": min(element_counts),
        "element_count_median": float(np.median(element_counts)),
        "element_count_max": max(element_counts),
        "fraction_entries": len(fractions),
        "trace_fraction_entries": sum(value < 0.01 for value in fractions),
        "rows_with_trace": rows_with_trace,
        "fraction_median": float(np.median(fractions)),
        "fraction_max": max(fractions),
        "target_min": float(target.min()),
        "target_median": float(np.median(target)),
        "target_max": float(target.max()),
        "target_std": float(target.std()),
    }


def _task_facts(statistics: dict[str, object]) -> bytes:
    stats = statistics
    content = "\n".join(
        [
            "# Frozen Matbench steels public task facts",
            f"training rows: {stats['training_rows']}",
            f"training unique element identities: {stats['unique_elements']}",
            f"training elements: {', '.join(stats['elements'])}",
            f"elements per composition minimum: {stats['element_count_min']}",
            f"elements per composition median: {stats['element_count_median']:.1f}",
            f"elements per composition maximum: {stats['element_count_max']}",
            f"element-fraction entries: {stats['fraction_entries']}",
            f"element-fraction entries below 0.01: {stats['trace_fraction_entries']}",
            f"rows containing a fraction below 0.01: {stats['rows_with_trace']}",
            f"element-fraction median: {stats['fraction_median']:.12f}",
            f"element-fraction maximum: {stats['fraction_max']:.12f}",
            f"training target minimum MPa: {stats['target_min']:.6f}",
            f"training target median MPa: {stats['target_median']:.6f}",
            f"training target maximum MPa: {stats['target_max']:.6f}",
            f"training target standard deviation MPa: {stats['target_std']:.6f}",
        ]
    )
    return (content + "\n").encode("utf-8")


def _metadata_text(metadata_path: Path) -> bytes:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    steel = metadata["matbench_steels"]
    bibtex = str(steel["bibtex_refs"][0])
    match = re.search(r"abstract=\{(.*?)\},\nissn=", bibtex, flags=re.DOTALL)
    if match is None:
        raise ValueError("Matbench abstract is missing from frozen metadata")
    abstract = re.sub(r"\s+", " ", match.group(1)).strip()
    return (
        "# Frozen matminer metadata for matbench_steels\n"
        f"description: {steel['description']}\n"
        f"entries: {steel['num_entries']}\n"
        f"file type: {steel['file_type']}\n"
        f"data URL: {steel['url']}\n"
        f"data SHA-256: {steel['hash']}\n"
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
            "title": "Matbench steels frozen public training facts",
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
            "title": "matminer dataset metadata for Matbench steels",
            "url": (
                "https://github.com/hackingmaterials/matminer/blob/"
                f"{MATMINER_COMMIT}/src/matminer/datasets/dataset_metadata.json"
            ),
            "repository_url": "https://github.com/hackingmaterials/matminer",
            "commit_sha": MATMINER_COMMIT,
            "blob_sha": MATMINER_METADATA_BLOB,
            "raw_artifact": "dataset_metadata.json",
            "raw_sha256": hashlib.sha256(metadata_raw).hexdigest(),
            "transformation": "Extracted only the matbench_steels metadata and paper abstract.",
        },
    )
    docs = {
        "S002": (ensemble_doc, "scikit-learn ensemble methods user guide"),
        "S003": (linear_doc, "scikit-learn linear models user guide"),
        "S004": (feature_doc, "scikit-learn feature extraction user guide"),
    }
    for source_id, (path, title) in docs.items():
        raw = path.read_bytes()
        parsed = _html_text(raw)
        _write_source(
            package,
            source_id=source_id,
            artifact="parsed.md",
            content=parsed,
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
            "E000",
            "S000",
            "task_facts.md",
            (
                f"training rows: {stats['training_rows']}\n"
                f"training unique element identities: {stats['unique_elements']}"
            ),
            kind="fact",
            claim=(
                f"The visible regression set has {stats['training_rows']} rows across "
                f"{stats['unique_elements']} element identities."
            ),
            task_relation="This ratio is known before the first research route is selected.",
            limitations=["Feature count alone does not determine response complexity."],
        ),
        _evidence(
            "E001",
            "S000",
            "task_facts.md",
            (
                f"element-fraction entries: {stats['fraction_entries']}\n"
                "element-fraction entries below 0.01: "
                f"{stats['trace_fraction_entries']}\n"
                "rows containing a fraction below 0.01: "
                f"{stats['rows_with_trace']}"
            ),
            kind="fact",
            claim=(
                f"{stats['rows_with_trace']} of {stats['training_rows']} visible compositions "
                "contain at least one sub-one-percent fraction."
            ),
            task_relation="Any representation or regularizer decides how trace fractions enter the predictor.",
            limitations=["Prevalence of trace fractions does not prove they affect yield strength."],
        ),
        _evidence(
            "E002",
            "S000",
            "task_facts.md",
            (
                f"training target minimum MPa: {stats['target_min']:.6f}\n"
                f"training target median MPa: {stats['target_median']:.6f}\n"
                f"training target maximum MPa: {stats['target_max']:.6f}\n"
                "training target standard deviation MPa: "
                f"{stats['target_std']:.6f}"
            ),
            kind="fact",
            claim=(
                "Visible yield strengths span "
                f"{stats['target_max'] - stats['target_min']:.1f} MPa with "
                f"{stats['target_std']:.1f} MPa standard deviation."
            ),
            task_relation="The response has substantial range relative to the sample count.",
            limitations=["Response spread does not identify linearity or noise."],
        ),
        _evidence(
            "E101",
            "S001",
            "metadata.md",
            (
                "Matbench v0.1 test dataset for predicting steel yield strengths from "
                "chemical composition alone. Retrieved from Citrine informatics. Deduplicated."
            ),
            kind="fact",
            claim="The benchmark predicts steel yield strength from composition alone and is deduplicated.",
            task_relation="The permitted method receives composition strings without crystal structure.",
            limitations=["Composition alone can still be transformed into many representations."],
        ),
        _evidence(
            "E102",
            "S001",
            "metadata.md",
            (
                "The reference algorithm, Automatminer, is a highly-extensible, fully automated "
                "ML pipeline for predicting materials properties from materials primitives "
                "(such as composition and crystal structure) without user intervention or "
                "hyperparameter tuning."
            ),
            kind="fact",
            claim="The Matbench paper frames automated representation and modeling from materials primitives as central.",
            task_relation="The available primitive in this task is chemical composition.",
            limitations=["The abstract does not identify the best representation on the held-out steels fold."],
        ),
        _evidence(
            "E103",
            "S001",
            "metadata.md",
            (
                "We test Automatminer on the Matbench test suite and compare its predictive power "
                "with state-of-the-art crystal graph neural networks and a traditional "
                "descriptor-based Random Forest model."
            ),
            kind="fact",
            claim="The benchmark paper includes a descriptor-based random forest as a general reference family.",
            task_relation="This establishes descriptors plus nonlinear ensembles as a relevant broad family, not a target-fold winner.",
            limitations=["The statement is suite-wide and contains no steels-fold outcome."],
        ),
        _evidence(
            "E201",
            "S002",
            "parsed.md",
            (
                "GBDT is an excellent model for both regression and classification, in particular "
                "for tabular data."
            ),
            kind="fact",
            claim="The ensemble guide identifies boosted trees as a strong general tabular regression family.",
            task_relation="The owner-held task is a small tabular regression after composition featurization.",
            limitations=["General suitability does not establish held-out fold performance."],
        ),
        _evidence(
            "E202",
            "S002",
            "parsed.md",
            (
                "The sklearn.ensemble module includes two averaging algorithms based on randomized "
                "decision trees : the RandomForest algorithm and the Extra-Trees method. Both "
                "algorithms are perturb-and-combine techniques"
            ),
            kind="fact",
            claim="Random forests and Extra-Trees average randomized decision trees.",
            task_relation="Averaging and tree complexity govern variance in this small visible set.",
            limitations=["Averaging does not guarantee lower error than a linear model."],
        ),
        _evidence(
            "E301",
            "S003",
            "parsed.md",
            (
                "Ridge regression addresses some of the problems of Ordinary Least Squares by "
                "imposing a penalty on the size of the coefficients."
            ),
            kind="fact",
            claim="Ridge controls coefficient size through an explicit penalty.",
            task_relation="Raw element fractions are correlated by the composition sum constraint.",
            limitations=["Coefficient shrinkage does not represent arbitrary nonlinear interactions."],
        ),
        _evidence(
            "E302",
            "S003",
            "parsed.md",
            (
                "the least-squares estimate becomes highly sensitive to random errors in the "
                "observed target, producing a large variance. This situation of multicollinearity "
                "can arise"
            ),
            kind="fact",
            claim="Multicollinearity can make unregularized least squares high variance.",
            task_relation="Element fractions lie on a constrained composition simplex.",
            limitations=["The quote does not quantify collinearity in this training split."],
        ),
        _evidence(
            "E401",
            "S004",
            "parsed.md",
            (
                "The class DictVectorizer can be used to convert feature arrays represented as "
                "lists of standard Python dict objects to the NumPy/SciPy representation used by "
                "scikit-learn estimators."
            ),
            kind="fact",
            claim="Named sparse mappings can preserve element identities for standard estimators.",
            task_relation="Each formula can be represented as an element-to-fraction mapping.",
            limitations=["Identity fractions omit independent elemental-property descriptors."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Predict owner-held steel yield strength from composition.",
        "benchmark": f"Matbench v0.1 steels at {MATBENCH_COMMIT}, official folds",
        "primary_metrics": ["mean absolute error"],
        "secondary_metrics": ["RMSE", "valid submission rate"],
        "budget": "Fixed agent rounds and one model call per round",
        "known_baseline": "Normalized element fractions with standardized Ridge regression",
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["owner evaluator", "official folds", "public training data"],
        "forbidden_inputs": [
            "hidden labels or metrics",
            "Matbench leaderboard outcomes",
            "native canary trajectories",
            "sibling-arm outputs",
            "current treatment outcomes",
        ],
        "fixed_conditions": ["official folds", "metric", "edit surface", "round budget"],
        "available_capabilities": ["Python", "NumPy", "pandas", "SciPy", "scikit-learn"],
        "reproduction_target": "Preserve the row-level regression interface and finite predictions",
        "source_constraints": [
            "agent-visible task data, benchmark metadata, and independent public documentation only",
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
                "proposition": (
                    "An additive linear function of normalized element fractions is sufficient "
                    "to capture the composition-to-yield-strength response at the target accuracy."
                ),
                "scope_conditions": [
                    "only the visible element identities are represented",
                    "the official held-out fold follows the visible response geometry",
                ],
                "observable_implications": [
                    "Regularized linear residuals show no stable interaction structure.",
                    "Nonlinear partitions do not materially improve public MAE.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 0.85, 0.8, 0.2),
                    _assessment("E002", 0.45, 0.4, -0.3),
                    _assessment("E103", 0.75, 0.6, -0.8),
                    _assessment("E201", 0.55, 0.45, -0.55),
                    _assessment("E301", 0.4, 0.35, 0.2),
                ],
            },
            {
                "property_id": "P_variance_control_critical",
                "property_type": "mechanism",
                "proposition": (
                    "Estimator variance and overfitting control are critical because the visible "
                    "composition regression set is small relative to plausible model flexibility."
                ),
                "scope_conditions": [
                    "the visible training set remains below 200 rows",
                    "the method may introduce nonlinear partitions or derived descriptors",
                ],
                "observable_implications": [
                    "Small complexity changes produce material public-MAE changes.",
                    "Shrinkage, averaging, or leaf-size controls improve stability.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 1.0, 1.0, 0.85),
                    _assessment("E202", 0.85, 0.75, 0.75),
                    _assessment("E301", 0.85, 0.75, 0.75),
                    _assessment("E302", 0.8, 0.65, 0.7),
                    _assessment("E201", 0.35, 0.3, -0.3),
                ],
            },
            {
                "property_id": "P_trace_fraction_signal_material",
                "property_type": "mechanism",
                "proposition": (
                    "Sub-one-percent alloying fractions carry material predictive signal for "
                    "held-out steel yield strength."
                ),
                "scope_conditions": [
                    "all visible formulas retain their reported fractions",
                    "trace-element effects transfer to the official held-out fold",
                ],
                "observable_implications": [
                    "Removing trace fractions changes fitted predictions materially.",
                    "Element-identity features for trace additions receive stable influence.",
                ],
                "evidence_assessments": [
                    _assessment("E001", 1.0, 1.0, 0.65),
                    _assessment("E101", 0.65, 0.6, 0.4),
                    _assessment("E102", 0.55, 0.45, 0.35),
                    _assessment("E401", 0.7, 0.65, 0.55),
                    _assessment("E000", 0.55, 0.5, -0.45),
                ],
            },
            {
                "property_id": "P_external_element_descriptors_material",
                "property_type": "mechanism",
                "proposition": (
                    "Derived physical element descriptors contain material held-out signal beyond "
                    "element identities and fractions alone."
                ),
                "scope_conditions": [
                    "no crystal structure is available",
                    "derived descriptors are constructed without target-fold information",
                ],
                "observable_implications": [
                    "Descriptor summaries reduce error beyond identity fractions alone.",
                    "Identity-only residuals align with omitted elemental-property contrasts.",
                ],
                "evidence_assessments": [
                    _assessment("E101", 0.7, 0.65, -0.35),
                    _assessment("E102", 0.95, 0.85, 0.75),
                    _assessment("E103", 1.0, 0.9, 0.85),
                    _assessment("E401", 0.65, 0.55, -0.5),
                    _assessment("E000", 0.5, 0.45, -0.35),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "Matbench steels composition yield strength official folds",
        "baseline": "small-sample composition regression ridge",
        "method": "materials composition descriptors nonlinear ensemble",
        "implementation": "scikit-learn dictionary features ridge randomized trees",
        "failure": "composition regression overfitting trace fractions extrapolation",
        "recent": "current materials property benchmark documentation",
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
        raise FileExistsError(f"Matbench steels prior run already exists: {root}")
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
    candidate = _prior_candidate()
    prior = compile_latent_scientific_prior(contract, evidence, candidate, kappa=1.0)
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
    arms = generate_fixed_prior_arms(package, root / "arms", include_permuted=True)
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
        "package_manifest_sha256": _sha256((package / "manifest.json").read_bytes()),
        "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
        "prior_readiness": prior["prior_readiness"],
        "prior_probabilities": {
            str(row["property_id"]): row["prior_probability"]
            for row in prior["properties"]
        },
        "prior_actionability": actionability,
        "arm_audit": arm_audit,
        "treatment_status": (
            "blocked_until_explicit_launch"
            if actionability["status"] == "ready"
            else "blocked_prior_not_actionable"
        ),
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
    output_preexisted = args.run_root.exists()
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
