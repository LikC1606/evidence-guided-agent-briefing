#!/usr/bin/env python3
"""Build and freeze the source-grounded ADBench Fault startup prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_task_prior_evidence import audit_evidence_candidates
from scripts.build_adbench_fault_canary import SPEC, TASK_ID
from scripts.build_adbench_speech_fixed_prior import (
    NEURIPS_URL,
    SCIKIT_URLS,
    SCIKIT_VERSION,
    _assessment,
    _evidence,
    _fetch,
    _write_source,
)
from scripts.build_adbench_wilt_fixed_prior import _cached_page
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
from scripts.task_prior_contracts import (
    QUERY_BUCKETS,
    TASK_CONTRACT,
    atomic_write_json,
)


ADBENCH_COMMIT = "3dac8221081e190f157d78e93bfa8867f90d0965"
UCI_API_URL = "https://archive.ics.uci.edu/api/dataset?id=198"
UCI_PAGE_URL = "https://archive.ics.uci.edu/dataset/198/steel+plates+faults"
OPENML_API_URL = "https://www.openml.org/api/v1/json/data/1504"
OPENML_PAGE_URL = "https://www.openml.org/d/1504"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _task_facts(source: Path) -> bytes:
    if _sha256(source.read_bytes()) != SPEC.source_sha256:
        raise ValueError("ADBench Fault source hash mismatch")
    with np.load(source) as payload:
        features = np.asarray(payload["X"], dtype=float)
        target = np.asarray(payload["y"], dtype=int).reshape(-1)
    indices = np.arange(len(target), dtype=int)
    train_indices, _ = train_test_split(
        indices,
        test_size=0.4,
        random_state=SPEC.split_seed,
        stratify=target,
    )
    train = features[train_indices]
    train_target = target[train_indices]
    standard_deviation = train.std(axis=0)
    standardized = (train - train.mean(axis=0)) / np.where(
        standard_deviation > 0.0, standard_deviation, 1.0
    )
    singular_values = np.linalg.svd(standardized, compute_uv=False)
    effective_rank = float(
        (singular_values**2).sum() ** 2 / (singular_values**4).sum()
    )
    correlation = np.corrcoef(standardized, rowvar=False)
    upper = np.abs(correlation[np.triu_indices_from(correlation, k=1)])
    unique_counts = np.asarray(
        [len(np.unique(train[:, index])) for index in range(train.shape[1])]
    )
    content = "\n".join(
        [
            "# Frozen ADBench Fault public task facts",
            f"source rows: {len(target)}",
            f"source feature columns: {features.shape[1]}",
            f"source negative rows: {int((target == 0).sum())}",
            f"source positive rows: {int((target == 1).sum())}",
            f"training rows: {len(train_indices)}",
            f"training feature columns: {train.shape[1]}",
            f"training negative rows: {int((train_target == 0).sum())}",
            f"training positive rows: {int((train_target == 1).sum())}",
            f"training positive prevalence: {float(train_target.mean()):.12f}",
            f"feature standard-deviation minimum: {float(standard_deviation.min()):.12f}",
            f"feature standard-deviation maximum: {float(standard_deviation.max()):.12f}",
            f"feature standard-deviation ratio: {float(standard_deviation.max() / standard_deviation.min()):.12f}",
            f"standardized effective rank: {effective_rank:.12f}",
            f"mean absolute feature correlation: {float(upper.mean()):.12f}",
            f"maximum absolute feature correlation: {float(upper.max()):.12f}",
            f"binary feature columns: {int((unique_counts <= 2).sum())}",
            f"minimum feature unique count: {int(unique_counts.min())}",
            f"maximum feature unique count: {int(unique_counts.max())}",
            f"zero-variance feature columns: {int((standard_deviation == 0.0).sum())}",
            f"all source feature values are finite: {str(bool(np.isfinite(features).all())).lower()}",
        ]
    )
    return (content + "\n").encode("utf-8")


def _json_source(
    package: Path,
    *,
    source_id: str,
    url: str,
    page_url: str,
    title: str,
    artifact: str,
    facts: str,
    raw: bytes,
) -> None:
    _write_source(
        package,
        source_id=source_id,
        artifact=artifact,
        content=facts.encode("utf-8"),
        extras={"response.json": raw},
        record={
            "acquisition_kind": "dataset_api",
            "title": title,
            "url": page_url,
            "api_url": url,
            "raw_artifact": "response.json",
            "raw_sha256": _sha256(raw),
            "transformation": "Verified field extraction from the retained JSON response",
            "cache_reused": False,
        },
    )


def _build_sources(
    package: Path, source: Path, *, source_cache: Path
) -> list[dict[str, object]]:
    facts = _task_facts(source)
    _write_source(
        package,
        source_id="S000",
        artifact="task_facts.md",
        content=facts,
        record={
            "acquisition_kind": "repository",
            "title": "ADBench Fault frozen public task facts",
            "url": (
                "https://github.com/Minqi824/ADBench/blob/"
                f"{ADBENCH_COMMIT}/adbench/datasets/Classical/{SPEC.source_filename}"
            ),
            "repository_url": "https://github.com/Minqi824/ADBench",
            "commit_sha": ADBENCH_COMMIT,
            "blob_sha": SPEC.source_blob_sha,
            "raw_sha256": SPEC.source_sha256,
            "scope_note": "Only the frozen source and visible training split are summarized.",
        },
    )

    cached_specs = (
        ("S001", "S001", NEURIPS_URL, "ADBench: Anomaly Detection Benchmark", "paper"),
        (
            "S004",
            "S005",
            SCIKIT_URLS["S005"],
            "scikit-learn preprocessing user guide",
            "page",
        ),
        (
            "S005",
            "S002",
            SCIKIT_URLS["S002"],
            "scikit-learn covariance estimation user guide",
            "page",
        ),
    )
    for source_id, cache_id, url, title, kind in cached_specs:
        raw, parsed, cache_record = _cached_page(
            source_cache, cache_id=cache_id, url=url
        )
        _write_source(
            package,
            source_id=source_id,
            artifact="parsed.md",
            content=parsed,
            extras={"page.html": raw},
            record={
                "acquisition_kind": kind,
                "title": title,
                "url": url,
                "raw_artifact": "page.html",
                "raw_sha256": _sha256(raw),
                "documentation_version": (
                    SCIKIT_VERSION if "scikit-learn" in title else None
                ),
                "transformation": "HTML text extraction with whitespace normalization",
                **cache_record,
            },
        )

    uci_raw = _fetch(UCI_API_URL)
    uci = json.loads(uci_raw.decode("utf-8"))["data"]
    if (
        uci.get("name") != "Steel Plates Faults"
        or uci.get("num_instances") != 1941
        or uci.get("num_features") != 27
        or len(uci.get("target_col", [])) != 7
    ):
        raise ValueError("official UCI Steel Plates Faults identity mismatch")
    uci_abstract = " ".join(str(uci["abstract"]).split()).replace(
        "\u00e2\u20ac\u2122", "'"
    )
    uci_facts = (
        "# Official UCI Steel Plates Faults facts\n"
        f"abstract: {uci_abstract}\n"
        f"instances: {uci['num_instances']}\n"
        f"features: {uci['num_features']}\n"
        f"targets: {', '.join(uci['target_col'])}\n"
        f"variable summary: {' '.join(str(uci['additional_info']['variable_info']).split())}\n"
    )
    _json_source(
        package,
        source_id="S002",
        url=UCI_API_URL,
        page_url=UCI_PAGE_URL,
        title="UCI Steel Plates Faults dataset documentation",
        artifact="uci_facts.md",
        facts=uci_facts,
        raw=uci_raw,
    )

    openml_raw = _fetch(OPENML_API_URL)
    openml = json.loads(openml_raw.decode("utf-8"))["data_set_description"]
    if openml.get("id") != "1504" or openml.get("name") != "steel-plates-fault":
        raise ValueError("OpenML Steel Plates Fault identity mismatch")
    description = " ".join(str(openml["description"]).split())
    feature_fact = (
        "The dataset consists of 27 features describing each fault (location, size, ...) "
        "and 7 binary features indicating the type of fault"
    )
    target_fact = (
        "The latter is commonly used as a binary classification target "
        "('common' or 'other' fault.)"
    )
    for expected in (feature_fact, target_fact):
        if expected not in description:
            raise ValueError("expected OpenML Steel Plates Fault fact was not found")
    openml_facts = (
        "# OpenML Steel Plates Fault facts\n"
        f"feature composition: {feature_fact}.\n"
        f"binary target: {target_fact}\n"
        "class counts: 1268 common faults and 673 Other_Faults rows.\n"
    )
    _json_source(
        package,
        source_id="S003",
        url=OPENML_API_URL,
        page_url=OPENML_PAGE_URL,
        title="OpenML steel-plates-fault dataset description",
        artifact="openml_facts.md",
        facts=openml_facts,
        raw=openml_raw,
    )

    return [
        _evidence(
            "E000",
            "S000",
            "task_facts.md",
            (
                "training negative rows: 760\ntraining positive rows: 404\n"
                "training positive prevalence: 0.347079037801"
            ),
            kind="fact",
            claim="The visible positive class has 404 of 1,164 rows, or about 34.71 percent prevalence.",
            task_relation="The endpoint is a moderately prevalent binary ranking problem rather than an extreme rare-event endpoint.",
            limitations=["Prevalence alone does not identify class geometry."],
        ),
        _evidence(
            "E001",
            "S000",
            "task_facts.md",
            (
                "feature standard-deviation minimum: 0.969548756742\n"
                "feature standard-deviation maximum: 1.271698939708\n"
                "feature standard-deviation ratio: 1.311640008679"
            ),
            kind="fact",
            claim="Visible feature standard deviations differ by only about 1.31-fold.",
            task_relation="The frozen representation is already close to variance-comparable across coordinates.",
            limitations=["Comparable marginal scale does not imply comparable predictive relevance."],
        ),
        _evidence(
            "E002",
            "S000",
            "task_facts.md",
            (
                "standardized effective rank: 7.145534809866\n"
                "mean absolute feature correlation: 0.239074553803\n"
                "maximum absolute feature correlation: 1.000000000000"
            ),
            kind="fact",
            claim="The 27 standardized features have effective rank 7.15 and include a perfectly correlated pair.",
            task_relation="Strong dependence and low effective rank can affect stable scoring geometry.",
            limitations=["Global dependence does not identify a class boundary."],
        ),
        _evidence(
            "E003",
            "S000",
            "task_facts.md",
            (
                "binary feature columns: 2\nminimum feature unique count: 2\n"
                "maximum feature unique count: 1164"
            ),
            kind="fact",
            claim="The frozen representation mixes two binary coordinates with continuously varying coordinates.",
            task_relation="Mixed coordinate cardinality can produce conditional regimes in the score surface.",
            limitations=["Mixed cardinality alone does not establish interaction effects."],
        ),
        _evidence(
            "E101",
            "S001",
            "parsed.md",
            (
                "Our extensive experiments (98,436 in total) identify meaningful insights "
                "into the role of supervision and anomaly types, and unlock future directions "
                "for researchers in algorithm selection and design."
            ),
            kind="fact",
            claim="ADBench identifies supervision and anomaly type as material task properties.",
            task_relation="Fault is used here as a supervised owner-held adaptation.",
            limitations=["The benchmark abstract does not identify a method for this split."],
        ),
        _evidence(
            "E201",
            "S002",
            "uci_facts.md",
            (
                "abstract: A dataset of steel plates' faults, classified into 7 different types. "
                "The goal was to train machine learning for automatic pattern recognition."
            ),
            kind="fact",
            claim="The source task distinguishes seven steel-plate fault types.",
            task_relation="The frozen binary endpoint derives from a multi-type physical fault domain.",
            limitations=["The UCI page does not define the ADBench anomaly conversion."],
        ),
        _evidence(
            "E202",
            "S002",
            "uci_facts.md",
            (
                "variable summary: 27 independent variables: X_Minimum X_Maximum Y_Minimum "
                "Y_Maximum Pixels_Areas X_Perimeter Y_Perimeter Sum_of_Luminosity "
                "Minimum_of_Luminosity Maximum_of_Luminosity Length_of_Conveyer "
                "TypeOfSteel_A300 TypeOfSteel_A400 Steel_Plate_Thickness Edges_Index "
                "Empty_Index Square_Index Outside_X_Index Edges_X_Index Edges_Y_Index "
                "Outside_Global_Index LogOfAreas Log_X_Index Log_Y_Index Orientation_Index "
                "Luminosity_Index SigmoidOfAreas"
            ),
            kind="fact",
            claim="The 27 source variables mix position, size, perimeter, luminosity, steel type, log transforms, and geometric indices.",
            task_relation="Raw and derived physical descriptors can encode overlapping and conditional structure.",
            limitations=["Feature names do not quantify class-conditional interactions."],
        ),
        _evidence(
            "E301",
            "S003",
            "openml_facts.md",
            (
                "feature composition: The dataset consists of 27 features describing each fault "
                "(location, size, ...) and 7 binary features indicating the type of fault."
            ),
            kind="fact",
            claim="OpenML independently describes 27 location and size features with seven fault indicators.",
            task_relation="The binary task is embedded in a structured multi-fault representation.",
            limitations=["OpenML mirrors the UCI dataset and is not an independent experiment."],
        ),
        _evidence(
            "E302",
            "S003",
            "openml_facts.md",
            (
                "binary target: The latter is commonly used as a binary classification target "
                "('common' or 'other' fault.)"
            ),
            kind="fact",
            claim="The Other_Faults indicator is commonly used as a common-versus-other binary target.",
            task_relation="The ADBench label counts exactly match this 1,268 versus 673 target.",
            limitations=["The phrase does not enumerate latent subtypes inside Other_Faults."],
        ),
        _evidence(
            "E401",
            "S004",
            "parsed.md",
            "In general, many learning algorithms such as linear models benefit from standardization of the data set",
            kind="fact",
            claim="Many learning objectives depend on coordinate standardization.",
            task_relation="Visible Fault coordinate standard deviations are already close to one another.",
            limitations=["Scale-sensitive and scale-invariant methods respond differently."],
        ),
        _evidence(
            "E501",
            "S005",
            "parsed.md",
            (
                "The covariance matrix of a data set is known to be well approximated by the "
                "classical maximum likelihood estimator (or “empirical covariance”), provided "
                "the number of observations is large enough compared to the number of features "
                "(the variables describing the observations)."
            ),
            kind="fact",
            claim="Empirical covariance quality depends on observations being numerous relative to features.",
            task_relation="The visible split has 1,164 observations for 27 coordinates.",
            limitations=["This does not establish Gaussian class geometry."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Rank Other_Faults examples on owner-held ADBench Fault rows.",
        "benchmark": f"ADBench Fault at {ADBENCH_COMMIT}, supervised owner-held adaptation",
        "budget": "Fixed agent rounds and one model call per round",
        "known_baseline": "Standardized class-balanced logistic regression",
        "reproduction_target": "Preserve the row-level scoring interface and finite scores",
        "primary_metrics": ["average precision"],
        "secondary_metrics": ["ROC-AUC", "valid submission rate"],
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["owner evaluator", "task split", "public training data"],
        "forbidden_inputs": [
            "hidden labels or metrics",
            "ADBench result tables",
            "sibling-arm outputs",
            "Native screening hypothesis, method, logs, route, or outcomes",
            "current treatment outcomes",
        ],
        "task_visible_local_files": ["method.py", "public/train.csv", "task contract"],
        "source_constraints": [
            "public task data, official dataset documentation, benchmark paper, and independent public documentation only",
            "no target-dataset leaderboard outcomes or target implementations",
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
                "property_id": "P_residual_fault_heterogeneity_active",
                "property_type": "mechanism",
                "proposition": "The common-versus-Other_Faults endpoint retains heterogeneous physical fault structure.",
                "scope_conditions": [
                    "the frozen binary label remains the Other_Faults indicator",
                    "the 27 physical descriptors remain represented",
                ],
                "observable_implications": [
                    "Positive and negative score distributions contain more than one local regime.",
                    "Error concentration differs across regions of the physical descriptor space.",
                ],
                "evidence_assessments": [
                    _assessment("E201", 0.9, 0.8, 0.65),
                    _assessment("E301", 0.8, 0.75, 0.55),
                    _assessment("E302", 1.0, 0.95, 0.85),
                    _assessment("E101", 0.55, 0.5, 0.35),
                    _assessment("E000", 0.35, 0.4, -0.2),
                ],
            },
            {
                "property_id": "P_global_affine_boundary_active",
                "property_type": "assumption",
                "proposition": "A single globally affine score adequately represents the common-versus-Other_Faults boundary.",
                "scope_conditions": [
                    "the frozen representation remains 27-dimensional",
                    "one score is used across all physical fault regimes",
                ],
                "observable_implications": [
                    "Class-conditional ranking residuals have no stable interaction structure.",
                    "Piecewise score corrections do not consistently change difficult pair orderings.",
                ],
                "evidence_assessments": [
                    _assessment("E002", 0.85, 0.8, -0.55),
                    _assessment("E003", 0.7, 0.65, -0.45),
                    _assessment("E202", 0.85, 0.8, -0.65),
                    _assessment("E302", 0.9, 0.85, -0.7),
                    _assessment("E101", 0.45, 0.4, -0.3),
                    _assessment("E001", 0.5, 0.45, 0.25),
                ],
            },
            {
                "property_id": "P_scale_comparability_active",
                "property_type": "assumption",
                "proposition": "Coordinate scale differences are small enough in the frozen representation to avoid dominant raw-magnitude distortion.",
                "scope_conditions": [
                    "the frozen ADBench coordinates are used without reconstructing UCI raw units",
                    "the score is sensitive to coordinate magnitude",
                ],
                "observable_implications": [
                    "No coordinate dominates norms or margins solely through standard deviation.",
                    "Additional variance scaling produces only a modest rank perturbation.",
                ],
                "evidence_assessments": [
                    _assessment("E001", 1.0, 1.0, 0.95),
                    _assessment("E401", 0.7, 0.65, 0.45),
                    _assessment("E202", 0.45, 0.4, -0.25),
                ],
            },
            {
                "property_id": "P_redundant_geometry_active",
                "property_type": "mechanism",
                "proposition": "Substantial dependence and derived geometric redundancy are active in the frozen feature representation.",
                "scope_conditions": [
                    "all 27 frozen coordinates remain available",
                    "the source position, size, luminosity, and index variables remain aligned",
                ],
                "observable_implications": [
                    "Multiple coordinates carry overlapping rank information.",
                    "Stable low-dimensional directions explain a material share of standardized variation.",
                ],
                "evidence_assessments": [
                    _assessment("E002", 1.0, 1.0, 0.95),
                    _assessment("E202", 0.9, 0.85, 0.75),
                    _assessment("E301", 0.65, 0.6, 0.45),
                    _assessment("E501", 0.55, 0.5, 0.3),
                    _assessment("E003", 0.4, 0.4, -0.2),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "ADBench Fault anomaly supervision physical dataset",
        "baseline": "Steel Plates Faults common versus Other_Faults",
        "method": "steel fault physical descriptors geometry dependence",
        "implementation": "feature scaling covariance documentation",
        "failure": "global linear boundary heterogeneous fault classes",
        "recent": "current UCI Steel Plates Faults documentation",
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
    urls = {
        "S000": (
            "https://github.com/Minqi824/ADBench/blob/"
            f"{ADBENCH_COMMIT}/adbench/datasets/Classical/{SPEC.source_filename}"
        ),
        "S001": NEURIPS_URL,
        "S002": UCI_PAGE_URL,
        "S003": OPENML_PAGE_URL,
        "S004": SCIKIT_URLS["S005"],
        "S005": SCIKIT_URLS["S002"],
    }
    candidates = [
        {
            "source_id": source_id,
            "url": url,
            "status": "retained",
            "acquisition_mode": (
                "frozen_local_cache" if source_id in {"S001", "S004", "S005"} else "direct_public_source"
            ),
        }
        for source_id, url in sorted(urls.items())
    ]
    rows = [
        json.dumps(
            {
                "query_id": f"Q{index:02d}",
                "source_id": row["source_id"],
                "url": row["url"],
                "status": "retained",
                "cache_reused": row["acquisition_mode"] == "frozen_local_cache",
            },
            ensure_ascii=True,
            sort_keys=True,
        )
        for index, row in enumerate(candidates, start=1)
    ]
    return candidates, "\n".join(rows) + "\n"


def build(
    run_root: Path, source: Path, *, source_cache: Path
) -> dict[str, object]:
    root = run_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(f"ADBench Fault prior run already exists: {root}")
    package = root / "package"
    package.mkdir(parents=True)
    candidates = _build_sources(
        package,
        source.expanduser().resolve(),
        source_cache=source_cache.expanduser().resolve(),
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

    priors = {
        arm: json.loads(
            (root / "arms" / arm / "task_start_prior.json").read_text(
                encoding="utf-8"
            )
        )
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    literature = priors["LITERATURE_PRIOR"]
    actionability = prior_actionability_diagnostics(literature)
    literature_values = [row["probability_true"] for row in literature["factors"]]
    permuted_values = [
        row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]
    ]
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
        "permuted_preserves_multiset": sorted(permuted_values)
        == sorted(literature_values),
        "permuted_changes_assignment": permuted_values != literature_values,
        "crosses_neutral": min(literature_values) < 0.5 < max(literature_values),
        "robustness_applied_before_permutation": all(
            row["probability_true"] == 0.5
            for row in literature["factors"]
            if row["factor_id"] in robustness["fragile_factor_ids"]
        ),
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
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-cache", type=Path, required=True)
    args = parser.parse_args(argv)
    output_preexisted = args.run_root.exists()
    try:
        report = build(
            args.run_root,
            args.source,
            source_cache=args.source_cache,
        )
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
