#!/usr/bin/env python3
"""Build and freeze the source-grounded Matbench glass startup prior."""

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
from scripts.build_matbench_glass_canary import TASK_ID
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
SOURCE_URLS = {
    "S002": "https://www.nature.com/articles/s41524-020-00406-3",
    "S003": "https://www.nature.com/articles/npjcompumats201628",
    "S004": "https://scikit-learn.org/stable/modules/ensemble.html",
    "S005": "https://scikit-learn.org/stable/modules/linear_model.html",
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
    target = train["target"].to_numpy(dtype=int)
    return {
        "training_rows": len(train),
        "unique_elements": len(elements),
        "element_count_min": min(element_counts),
        "element_count_median": float(np.median(element_counts)),
        "element_count_max": max(element_counts),
        "parenthesized_formula_rows": parenthesized,
        "positive_rows": int(target.sum()),
        "negative_rows": int(len(target) - target.sum()),
        "positive_rate": float(target.mean()),
    }


def _task_facts(stats: dict[str, object]) -> bytes:
    lines = [
        "# Frozen Matbench glass public task facts",
        f"training rows: {stats['training_rows']}",
        f"training unique element identities: {stats['unique_elements']}",
        f"elements per composition minimum: {stats['element_count_min']}",
        f"elements per composition median: {stats['element_count_median']:.1f}",
        f"elements per composition maximum: {stats['element_count_max']}",
        f"training formulas containing parentheses: {stats['parenthesized_formula_rows']}",
        f"training glass-forming positives: {stats['positive_rows']}",
        f"training non-glass negatives: {stats['negative_rows']}",
        f"training positive rate: {stats['positive_rate']:.6f}",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _metadata_text(metadata_path: Path) -> bytes:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    task = metadata["matbench_glass"]
    bibtex = str(task["bibtex_refs"][0])
    match = re.search(r"abstract=\{(.*?)\},\nissn=", bibtex, flags=re.DOTALL)
    if match is None:
        raise ValueError("Matbench abstract is missing from frozen metadata")
    abstract = re.sub(r"\s+", " ", match.group(1)).strip()
    return (
        "# Frozen matminer metadata for matbench_glass\n"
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
    matbench_doc: Path,
    ward_doc: Path,
    ensemble_doc: Path,
    linear_doc: Path,
) -> list[dict[str, object]]:
    stats = _task_statistics(snapshot)
    _write_source(
        package,
        source_id="S000",
        artifact="task_facts.md",
        content=_task_facts(stats),
        record={
            "acquisition_kind": "repository",
            "title": "Matbench glass frozen public training facts",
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
    _write_source(
        package,
        source_id="S001",
        artifact="metadata.md",
        content=_metadata_text(metadata),
        extras={"dataset_metadata.json": metadata_raw},
        record={
            "acquisition_kind": "repository",
            "title": "matminer dataset metadata for Matbench glass",
            "url": (
                "https://github.com/hackingmaterials/matminer/blob/"
                f"{MATMINER_COMMIT}/src/matminer/datasets/dataset_metadata.json"
            ),
            "repository_url": "https://github.com/hackingmaterials/matminer",
            "commit_sha": MATMINER_COMMIT,
            "blob_sha": MATMINER_METADATA_BLOB,
            "raw_artifact": "dataset_metadata.json",
            "raw_sha256": hashlib.sha256(metadata_raw).hexdigest(),
            "transformation": "Extracted only Matbench glass metadata and cited paper abstract.",
        },
    )
    docs = {
        "S002": (matbench_doc, "Matbench benchmark paper"),
        "S003": (ward_doc, "Ward et al. general-purpose materials ML framework"),
        "S004": (ensemble_doc, "scikit-learn ensemble methods user guide"),
        "S005": (linear_doc, "scikit-learn linear models user guide"),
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
                "url": SOURCE_URLS[source_id],
                "documentation_version": (
                    SCIKIT_VERSION if source_id in {"S004", "S005"} else "published"
                ),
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
                f"The visible set has {stats['training_rows']} rows across "
                f"{stats['unique_elements']} element identities."
            ),
            task_relation="Sample size and representation width are known before route selection.",
            limitations=["Counts alone do not determine classification geometry."],
        ),
        _evidence(
            "E001",
            "S000",
            "task_facts.md",
            (
                f"training glass-forming positives: {stats['positive_rows']}\n"
                f"training non-glass negatives: {stats['negative_rows']}\n"
                f"training positive rate: {stats['positive_rate']:.6f}"
            ),
            kind="fact",
            claim="The visible class proportion is moderately imbalanced but both classes are substantial.",
            task_relation="Class balance is observable before method selection.",
            limitations=["Class counts do not establish whether weighting improves ROC-AUC."],
        ),
        _evidence(
            "E101",
            "S001",
            "metadata.md",
            "Matbench v0.1 test dataset for predicting full bulk metallic glass formation ability from chemical formula.",
            kind="fact",
            claim="The endpoint is bulk metallic glass formation from chemical formula alone.",
            task_relation="Composition is the only material primitive exposed.",
            limitations=["Many representations can be derived from composition."],
        ),
        _evidence(
            "E102",
            "S001",
            "metadata.md",
            "a traditional descriptor-based Random Forest model",
            kind="fact",
            claim="The benchmark paper includes descriptor-based nonlinear ensembles as a general comparator.",
            task_relation="The comparison family is relevant to composition classification.",
            limitations=["The metadata does not disclose this fold's result."],
        ),
        _evidence(
            "E201",
            "S002",
            "parsed.md",
            "bulk metallic glass classification, experimental band gap regression/classification, exfoliation energy regression",
            kind="fact",
            claim="The Matbench paper explicitly identifies bulk metallic glass classification as a data-scarce task.",
            task_relation="Data-scarce behavior can make representation and complexity control material.",
            limitations=["This passage does not identify a best method for the frozen folds."],
        ),
        _evidence(
            "E202",
            "S002",
            "parsed.md",
            "Four alternative algorithms are used for comparison.",
            kind="fact",
            claim="The Matbench study evaluates one fixed automated pipeline against multiple alternative algorithms.",
            task_relation="Model-family comparisons are part of the benchmark design.",
            limitations=["This sentence alone does not identify the target-fold winner."],
        ),
        _evidence(
            "E301",
            "S003",
            "parsed.md",
            "In total, we use a set of 145 attributes",
            kind="fact",
            claim="Ward et al. define a broad composition-derived attribute set.",
            task_relation="The glass task exposes composition and can support derived descriptors.",
            limitations=["Attribute availability does not guarantee incremental ROC-AUC."],
        ),
        _evidence(
            "E302",
            "S003",
            "parsed.md",
            "Elemental property statistics , which are defined as the mean, mean absolute deviation, range, minimum, maximum and mode of 22 different elemental properties.",
            kind="fact",
            claim="Physical element properties can be aggregated over a composition.",
            task_relation="Such statistics contain information beyond element identity fractions.",
            limitations=["The source covers a general framework, not this held-out fold."],
        ),
        _evidence(
            "E303",
            "S003",
            "parsed.md",
            "ensembles of Random Forest classifiers 62 created using the random subspace technique as the machine learning algorithm, which we found to be the most accurate algorithm for this problem.",
            kind="fact",
            claim="Ward et al. report nonlinear classifier ensembles for metallic-glass formation.",
            task_relation="This is directly about composition-based metallic-glass classification.",
            limitations=["The historical dataset and validation contract need not match Matbench folds."],
        ),
        _evidence(
            "E401",
            "S004",
            "parsed.md",
            "GBDT is an excellent model for both regression and classification, in particular for tabular data.",
            kind="fact",
            claim="The ensemble guide identifies nonlinear trees as a general tabular classification family.",
            task_relation="Composition-derived features form a tabular classification surface.",
            limitations=["General suitability does not prove a target-fold gain."],
        ),
        _evidence(
            "E501",
            "S005",
            "parsed.md",
            "Regularization is applied by default, which is common in machine learning but not in statistics. Another advantage of regularization is that it improves numerical stability.",
            kind="fact",
            claim="Regularized logistic regression is a stable additive classification baseline.",
            task_relation="It provides counterevidence against assuming nonlinear complexity is always necessary.",
            limitations=["Stability does not establish additive sufficiency."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Predict owner-held bulk metallic glass-forming ability from composition.",
        "benchmark": f"Matbench v0.1 glass at {MATBENCH_COMMIT}, official folds",
        "primary_metrics": ["ROC-AUC"],
        "secondary_metrics": ["average precision", "valid submission rate"],
        "budget": "One model call and one open hypothesis in the treatment round",
        "known_baseline": "Normalized element fractions with standardized logistic regression",
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["owner evaluator", "official folds", "public training data"],
        "forbidden_inputs": [
            "hidden labels or metrics",
            "Matbench leaderboard outcomes",
            "native canary hypotheses or methods",
            "native canary metrics",
            "sibling-arm outputs",
            "current treatment outcomes",
        ],
        "fixed_conditions": ["official folds", "metric", "edit surface", "round budget"],
        "available_capabilities": ["Python", "NumPy", "pandas", "SciPy", "scikit-learn"],
        "reproduction_target": "Preserve the row-level scoring interface and finite predictions",
        "source_constraints": [
            "agent-visible task data, frozen metadata, and independent public literature only",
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
                "property_id": "P_additive_element_effects_sufficient",
                "property_type": "assumption",
                "proposition": "Independent additive contributions of normalized element fractions are sufficient for bulk glass-forming classification accuracy.",
                "scope_conditions": ["only composition is visible", "the official held-out fold follows the visible response geometry"],
                "observable_implications": ["Element-pair residual structure is weak.", "Nonlinear composition partitions do not materially improve ranking."],
                "evidence_assessments": [
                    _assessment("E000", 0.55, 0.55, 0.00),
                    _assessment("E101", 0.70, 0.70, -0.40),
                    _assessment("E102", 0.75, 0.65, -0.65),
                    _assessment("E202", 0.65, 0.55, -0.45),
                    _assessment("E303", 0.95, 0.90, -0.90),
                    _assessment("E501", 0.80, 0.70, 0.20),
                ],
            },
            {
                "property_id": "P_elemental_descriptors_informative",
                "property_type": "mechanism",
                "proposition": "Aggregated physical element descriptors contain glass-forming signal beyond element identity and fraction alone.",
                "scope_conditions": ["no crystal structure is available", "descriptors use no endpoint labels"],
                "observable_implications": ["Descriptor summaries separate compositions with similar identity fractions.", "Identity-only residuals align with omitted elemental-property contrasts."],
                "evidence_assessments": [
                    _assessment("E000", 0.50, 0.45, 0.10),
                    _assessment("E102", 0.75, 0.65, 0.55),
                    _assessment("E202", 0.75, 0.65, 0.55),
                    _assessment("E301", 0.90, 0.85, 0.75),
                    _assessment("E302", 0.95, 0.90, 0.85),
                    _assessment("E501", 0.60, 0.50, -0.30),
                ],
            },
            {
                "property_id": "P_nonlinear_composition_response_material",
                "property_type": "mechanism",
                "proposition": "Nonlinear composition response structure materially affects bulk glass-forming ranking.",
                "scope_conditions": ["the training split remains fixed", "the method receives composition-derived inputs"],
                "observable_implications": ["Element combinations have non-additive effects.", "Flexible response surfaces improve ranking beyond additive scores."],
                "evidence_assessments": [
                    _assessment("E000", 0.55, 0.50, 0.10),
                    _assessment("E101", 0.65, 0.60, 0.20),
                    _assessment("E102", 0.75, 0.65, 0.50),
                    _assessment("E201", 0.75, 0.70, 0.35),
                    _assessment("E303", 0.95, 0.90, 0.85),
                    _assessment("E401", 0.85, 0.75, 0.65),
                    _assessment("E501", 0.75, 0.65, -0.45),
                ],
            },
            {
                "property_id": "P_sample_balance_intervention_critical",
                "property_type": "mechanism",
                "proposition": "Observed class proportions materially alter held-out glass-forming ranking under the frozen sample budget.",
                "scope_conditions": ["the official split remains fixed", "both classes remain represented"],
                "observable_implications": ["Class-sensitive fitting changes rank order materially.", "Unweighted fitting underrepresents the minority class geometry."],
                "evidence_assessments": [
                    _assessment("E000", 0.45, 0.45, 0.10),
                    _assessment("E001", 0.95, 0.90, 0.25),
                    _assessment("E201", 0.55, 0.50, 0.10),
                    _assessment("E303", 0.60, 0.55, 0.15),
                    _assessment("E501", 0.55, 0.50, -0.10),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "Matbench glass composition classification official folds",
        "baseline": "metallic glass composition logistic classification baseline",
        "method": "metallic glass formation composition descriptors nonlinear classification",
        "implementation": "scikit-learn composition dictionary classifier",
        "failure": "metallic glass classification additive model limitations class balance",
        "recent": "current metallic glass machine learning benchmark documentation",
    }
    return {
        "contract_version": "egab.task_prior_queries.v1",
        "queries": [
            {
                "query_id": f"Q{i:02d}",
                "bucket": bucket,
                "query": terms[bucket],
                "success_signal": f"Find source-grounded {bucket} evidence.",
            }
            for i, bucket in enumerate(QUERY_BUCKETS, start=1)
        ],
    }


def build(
    run_root: Path,
    *,
    snapshot: Path,
    metadata: Path,
    matbench_doc: Path,
    ward_doc: Path,
    ensemble_doc: Path,
    linear_doc: Path,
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
        matbench_doc=matbench_doc.expanduser().resolve(),
        ward_doc=ward_doc.expanduser().resolve(),
        ensemble_doc=ensemble_doc.expanduser().resolve(),
        linear_doc=linear_doc.expanduser().resolve(),
    )
    audit, evidence = audit_evidence_candidates(package, candidates)
    if audit["status"] != "ok":
        raise ValueError(f"source evidence audit failed: {audit['violations']}")
    contract = _task_contract()
    candidate = _prior_candidate()
    prior = compile_latent_scientific_prior(contract, evidence, candidate, kappa=0.8)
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
    priors = {
        arm: json.loads(
            (root / "arms" / arm / "task_start_prior.json").read_text(
                encoding="utf-8"
            )
        )
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    actionability = prior_actionability_diagnostics(priors["LITERATURE_PRIOR"])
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
            {factor_text_sha256(value) for value in priors.values()}
        )
        == 1,
        "uniform_is_half": all(
            row["probability_true"] == 0.5
            for row in priors["UNIFORM_PRIOR"]["factors"]
        ),
        "permuted_preserves_multiset": sorted(
            row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]
        )
        == sorted(
            row["probability_true"] for row in priors["LITERATURE_PRIOR"]["factors"]
        ),
        "permuted_changes_assignment": [
            row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]
        ]
        != [
            row["probability_true"] for row in priors["LITERATURE_PRIOR"]["factors"]
        ],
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
    parser.add_argument("--matbench-doc", type=Path, required=True)
    parser.add_argument("--ward-doc", type=Path, required=True)
    parser.add_argument("--ensemble-doc", type=Path, required=True)
    parser.add_argument("--linear-doc", type=Path, required=True)
    args = parser.parse_args(argv)
    preexisting = args.run_root.exists()
    try:
        report = build(
            args.run_root,
            snapshot=args.snapshot,
            metadata=args.metadata,
            matbench_doc=args.matbench_doc,
            ward_doc=args.ward_doc,
            ensemble_doc=args.ensemble_doc,
            linear_doc=args.linear_doc,
        )
    except Exception:
        if (
            not preexisting
            and args.run_root.exists()
            and not (args.run_root / "FREEZE_AUDIT.json").exists()
        ):
            shutil.rmtree(args.run_root)
        raise
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
