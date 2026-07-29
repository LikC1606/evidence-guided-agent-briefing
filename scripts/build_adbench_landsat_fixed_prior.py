#!/usr/bin/env python3
"""Build and freeze the source-grounded ADBench landsat startup prior."""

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
from scripts.build_adbench_speech_fixed_prior import (
    NEURIPS_URL,
    SCIKIT_URLS,
    SCIKIT_VERSION,
    _assessment,
    _evidence,
    _fetch,
    _html_text,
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
from scripts.task_prior_contracts import (
    QUERY_BUCKETS,
    TASK_CONTRACT,
    atomic_write_json,
)


TASK_ID = "adbench-landsat-supervised-v0"
ADBENCH_COMMIT = "3dac8221081e190f157d78e93bfa8867f90d0965"
ADBENCH_BLOB = "6ea2033dc529e6a770b2391eda78d702dc296ec5"
ADBENCH_SOURCE_SHA256 = (
    "ba17e2158c07469597b89db49d3982c874c6b713ff6670721ddc88969da77987"
)
SPLIT_SEED = 20260720


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _task_facts(source: Path) -> bytes:
    if _sha256(source.read_bytes()) != ADBENCH_SOURCE_SHA256:
        raise ValueError("ADBench landsat source hash mismatch")
    with np.load(source) as payload:
        features = np.asarray(payload["X"], dtype=float)
        target = np.asarray(payload["y"], dtype=int)
    indices = np.arange(len(target), dtype=int)
    train_indices, _ = train_test_split(
        indices,
        test_size=0.4,
        random_state=SPLIT_SEED,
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
    content = "\n".join(
        [
            "# Frozen ADBench landsat public task facts",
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
            "all source feature values are finite: true",
        ]
    )
    return (content + "\n").encode("utf-8")


def _cached_page(
    source_cache: Path | None,
    *,
    source_id: str,
    url: str,
) -> tuple[bytes, bytes, dict[str, object]]:
    if source_cache is None:
        raw = _fetch(url)
        return raw, _html_text(raw), {"cache_reused": False}
    cached = source_cache / source_id
    record = json.loads((cached / "source.json").read_text(encoding="utf-8"))
    if record.get("url") != url:
        raise ValueError(f"cached source URL mismatch: {source_id}")
    raw = (cached / "page.html").read_bytes()
    parsed = (cached / "parsed.md").read_bytes()
    if record.get("raw_sha256") != _sha256(raw):
        raise ValueError(f"cached raw source hash mismatch: {source_id}")
    if record.get("sha256") != _sha256(parsed) or _html_text(raw) != parsed:
        raise ValueError(f"cached parsed source hash mismatch: {source_id}")
    return raw, parsed, {
        "cache_reused": True,
        "cache_source_id": source_id,
        "cache_raw_sha256": _sha256(raw),
    }


def _build_sources(
    package: Path, source: Path, *, source_cache: Path | None = None
) -> list[dict[str, object]]:
    task_facts = _task_facts(source)
    _write_source(
        package,
        source_id="S000",
        artifact="task_facts.md",
        content=task_facts,
        record={
            "acquisition_kind": "repository",
            "title": "ADBench landsat frozen public task facts",
            "url": (
                "https://github.com/Minqi824/ADBench/blob/"
                f"{ADBENCH_COMMIT}/adbench/datasets/Classical/19_landsat.npz"
            ),
            "repository_url": "https://github.com/Minqi824/ADBench",
            "commit_sha": ADBENCH_COMMIT,
            "blob_sha": ADBENCH_BLOB,
            "raw_sha256": ADBENCH_SOURCE_SHA256,
            "scope_note": "Only the frozen public source and training split are summarized.",
        },
    )

    neurips_raw, neurips_text, neurips_cache = _cached_page(
        source_cache, source_id="S001", url=NEURIPS_URL
    )
    _write_source(
        package,
        source_id="S001",
        artifact="parsed.md",
        content=neurips_text,
        extras={"page.html": neurips_raw},
        record={
            "acquisition_kind": "paper",
            "title": "ADBench: Anomaly Detection Benchmark",
            "url": NEURIPS_URL,
            "fulltext_url": NEURIPS_URL,
            "raw_artifact": "page.html",
            "raw_sha256": _sha256(neurips_raw),
            "transformation": "HTML text extraction with whitespace normalization",
            **neurips_cache,
        },
    )

    titles = {
        "S002": "scikit-learn covariance estimation user guide",
        "S003": "scikit-learn novelty and outlier detection user guide",
        "S004": "scikit-learn support vector machines user guide",
        "S005": "scikit-learn preprocessing user guide",
    }
    for source_id, url in SCIKIT_URLS.items():
        raw, parsed, cache_record = _cached_page(
            source_cache, source_id=source_id, url=url
        )
        _write_source(
            package,
            source_id=source_id,
            artifact="parsed.md",
            content=parsed,
            extras={"page.html": raw},
            record={
                "acquisition_kind": "page",
                "title": titles[source_id],
                "url": url,
                "documentation_version": SCIKIT_VERSION,
                "raw_artifact": "page.html",
                "raw_sha256": _sha256(raw),
                "transformation": "HTML text extraction with whitespace normalization",
                **cache_record,
            },
        )

    return [
        _evidence(
            "E000",
            "S000",
            "task_facts.md",
            "training feature columns: 36\ntraining negative rows: 3061\ntraining positive rows: 800",
            kind="fact",
            claim="The labeled training split has 800 positive rows in 36 dimensions.",
            task_relation="These counts are visible before the first research attempt.",
            limitations=["Counts do not identify the class-boundary geometry."],
        ),
        _evidence(
            "E001",
            "S000",
            "task_facts.md",
            "training positive prevalence: 0.207200207200",
            kind="fact",
            claim="The labeled positive class comprises about 20.7 percent of training rows.",
            task_relation="The primary endpoint ranks the positive class.",
            limitations=["Prevalence alone does not determine ranking difficulty."],
        ),
        _evidence(
            "E002",
            "S000",
            "task_facts.md",
            (
                "feature standard-deviation minimum: 0.992182998437\n"
                "feature standard-deviation maximum: 1.005527504270\n"
                "feature standard-deviation ratio: 1.013449641703"
            ),
            kind="fact",
            claim="Public training feature standard deviations differ by only about 1.013-fold.",
            task_relation="This measures raw marginal scale dispersion before the first attempt.",
            limitations=["Comparable marginal scales do not rule out skew or interactions."],
        ),
        _evidence(
            "E003",
            "S000",
            "task_facts.md",
            (
                "standardized effective rank: 2.732113398570\n"
                "mean absolute feature correlation: 0.495360939425\n"
                "maximum absolute feature correlation: 0.959178144760"
            ),
            kind="fact",
            claim="The standardized public feature matrix is strongly correlated and low effective-rank.",
            task_relation="This is task-local geometry available before optimization.",
            limitations=["Global correlation does not establish local class separation."],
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
            claim="ADBench treats supervision and anomaly type as material sources of variation.",
            task_relation="The task is a supervised owner-held adaptation of an ADBench dataset.",
            limitations=["The abstract does not identify the target split's best method."],
        ),
        _evidence(
            "E201",
            "S002",
            "parsed.md",
            (
                "The covariance matrix of a data set is known to be well approximated by the "
                "classical maximum likelihood estimator (or “empirical covariance”), provided "
                "the number of observations is large enough compared to the number of features "
                "(the variables describing the observations)."
            ),
            kind="fact",
            claim="Empirical covariance quality depends on observations being numerous relative to features.",
            task_relation="The positive training class has 800 observations and 36 features.",
            limitations=["The statement does not guarantee class-conditional normality."],
        ),
        _evidence(
            "E301",
            "S003",
            "parsed.md",
            "One efficient way of performing outlier detection in high-dimensional datasets is to use random forests.",
            kind="fact",
            claim="The guide identifies partition ensembles as efficient for high-dimensional outlier detection.",
            task_relation="The task has 36 continuous coordinates and an anomaly-ranking endpoint.",
            limitations=["Efficiency does not establish accuracy on the owner split."],
        ),
        _evidence(
            "E302",
            "S003",
            "parsed.md",
            (
                "It measures the local density deviation of a given data point with respect to "
                "its neighbors. The idea is to detect the samples that have a substantially lower "
                "density than their neighbors. In practice the local density is obtained from the "
                "k-nearest neighbors."
            ),
            kind="fact",
            claim="Local outlier scores depend on neighborhood density contrast.",
            task_relation="Neighborhood contrast is one possible latent property of the feature geometry.",
            limitations=["The guide does not show that local contrast is active in this task."],
        ),
        _evidence(
            "E401",
            "S004",
            "parsed.md",
            (
                "This dual representation highlights the fact that training vectors are "
                "implicitly mapped into a higher (maybe infinite) dimensional space by the "
                "function \\(\\phi\\) : see kernel trick ."
            ),
            kind="fact",
            claim="Kernel decision functions can represent nonlinear geometry through an implicit feature map.",
            task_relation="Nonlinear separation is one possible latent geometry of the features.",
            limitations=["Representational capacity is not evidence that this boundary is nonlinear."],
        ),
        _evidence(
            "E402",
            "S004",
            "parsed.md",
            (
                "In problems where it is desired to give more importance to certain classes or "
                "certain individual samples, the parameters class_weight and sample_weight can be used."
            ),
            kind="fact",
            claim="Class-dependent weighting changes the fitted classification objective.",
            task_relation="The public positive prevalence is about 20.7 percent.",
            limitations=["Weighting can improve or worsen probability ranking."],
        ),
        _evidence(
            "E501",
            "S005",
            "parsed.md",
            "In general, many learning algorithms such as linear models benefit from standardization of the data set",
            kind="fact",
            claim="Many learning algorithms are sensitive to feature standardization.",
            task_relation="The starter and open-space alternatives consume continuous features.",
            limitations=["The frozen features already have nearly identical standard deviations."],
        ),
        _evidence(
            "E502",
            "S005",
            "parsed.md",
            "If some outliers are present in the set, robust scalers or other transformers can be more appropriate.",
            kind="fact",
            claim="Outliers can change which marginal transformation is appropriate.",
            task_relation="The task is framed as anomaly scoring.",
            limitations=["Class anomalies need not be marginal numerical outliers."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Rank landsat anomalies on owner-held rows.",
        "benchmark": f"ADBench landsat at {ADBENCH_COMMIT}, supervised owner-held adaptation",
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
            "Native screening outcomes",
            "current treatment outcomes",
        ],
        "task_visible_local_files": ["method.py", "public/train.csv", "task contract"],
        "source_constraints": [
            "public task data, benchmark paper, and independent public documentation only",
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
                "property_id": "P_covariance_stable",
                "property_type": "assumption",
                "proposition": (
                    "The positive class has enough observations relative to dimension for "
                    "regularized class-conditional second-order geometry to be stable."
                ),
                "scope_conditions": [
                    "the public split retains 800 labeled positive rows",
                    "the 36 frozen coordinates remain unchanged",
                ],
                "observable_implications": [
                    "Moderate resampling does not radically change leading class-conditional directions.",
                    "Regularized second-order summaries remain finite and reproducible.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 1.0, 1.0, 1.0),
                    _assessment("E201", 0.9, 0.9, 0.9),
                    _assessment("E003", 0.5, 0.5, 0.4),
                ],
            },
            {
                "property_id": "P_local_contrast_active",
                "property_type": "mechanism",
                "proposition": (
                    "Positive-class ranking depends materially on local neighborhood contrast "
                    "within the correlated feature geometry."
                ),
                "scope_conditions": [
                    "distances are computed after deterministic coordinate normalization",
                    "the public low-rank correlation structure persists across rows",
                ],
                "observable_implications": [
                    "Near-neighbor class composition varies with endpoint ranking errors.",
                    "Local contrast changes ordering beyond a global class centroid score.",
                ],
                "evidence_assessments": [
                    _assessment("E003", 0.75, 0.7, 0.55),
                    _assessment("E101", 0.5, 0.45, 0.4),
                    _assessment("E302", 0.95, 0.9, 0.95),
                ],
            },
            {
                "property_id": "P_marginal_scale_material",
                "property_type": "mechanism",
                "proposition": (
                    "Raw marginal scale differences are large enough to dominate ranking "
                    "geometry among otherwise plausible scoring functions."
                ),
                "scope_conditions": [
                    "the frozen feature representation is unchanged",
                    "distance, margin, or regularized objectives depend on coordinate scale",
                ],
                "observable_implications": [
                    "Score rankings change substantially after deterministic marginal rescaling.",
                    "A small subset of high-variance coordinates dominates norms or margins.",
                ],
                "evidence_assessments": [
                    _assessment("E002", 1.0, 1.0, -1.0),
                    _assessment("E501", 0.8, 0.7, 0.7),
                    _assessment("E502", 0.55, 0.45, 0.35),
                ],
            },
            {
                "property_id": "P_nonlinear_boundary_active",
                "property_type": "mechanism",
                "proposition": (
                    "Positive-class ranking depends materially on nonlinear conditional "
                    "interactions rather than only on one affine score."
                ),
                "scope_conditions": [
                    "the frozen continuous features retain interaction information",
                    "the owner split follows the same task distribution as public training rows",
                ],
                "observable_implications": [
                    "A stable nonlinear score changes the ordering of hard positive and negative rows.",
                    "Affine residual structure remains associated with ranking errors.",
                ],
                "evidence_assessments": [
                    _assessment("E003", 0.55, 0.5, 0.3),
                    _assessment("E101", 0.7, 0.6, 0.55),
                    _assessment("E301", 0.75, 0.7, 0.65),
                    _assessment("E401", 0.95, 0.85, 0.9),
                    _assessment("E201", 0.25, 0.25, -0.15),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "ADBench landsat supervision anomaly types",
        "baseline": "continuous anomaly ranking class balance",
        "method": "correlated nonlinear local anomaly geometry",
        "implementation": "scikit-learn covariance forest SVM preprocessing",
        "failure": "feature scaling covariance instability neighborhood failure",
        "recent": "current anomaly detection benchmark documentation",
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


def _retrieval_records(*, cache_reused: bool) -> tuple[list[dict[str, object]], str]:
    urls = {
        "S000": (
            "https://github.com/Minqi824/ADBench/blob/"
            f"{ADBENCH_COMMIT}/adbench/datasets/Classical/19_landsat.npz"
        ),
        "S001": NEURIPS_URL,
        **SCIKIT_URLS,
    }
    candidates = [
        {
            "source_id": source_id,
            "url": url,
            "status": "retained",
            "acquisition_mode": (
                "frozen_local_cache"
                if source_id != "S000" and cache_reused
                else "direct_public_source"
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
    run_root: Path, source: Path, *, source_cache: Path | None = None
) -> dict[str, object]:
    root = run_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(f"ADBench landsat prior run already exists: {root}")
    package = root / "package"
    package.mkdir(parents=True)
    cache = source_cache.expanduser().resolve() if source_cache is not None else None
    candidates = _build_sources(
        package, source.expanduser().resolve(), source_cache=cache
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
    search_candidates, retrieval_log = _retrieval_records(
        cache_reused=cache is not None
    )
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
    parser.add_argument("--source-cache", type=Path)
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
