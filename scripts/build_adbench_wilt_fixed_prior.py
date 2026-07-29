#!/usr/bin/env python3
"""Build and freeze the source-grounded ADBench Wilt startup prior."""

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
from scripts.build_adbench_wilt_canary import SPEC, TASK_ID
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
UCI_URL = "https://archive.ics.uci.edu/dataset/285/wilt"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _task_facts(source: Path) -> bytes:
    if _sha256(source.read_bytes()) != SPEC.source_sha256:
        raise ValueError("ADBench Wilt source hash mismatch")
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
    content = "\n".join(
        [
            "# Frozen ADBench Wilt public task facts",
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
    cache: Path, *, cache_id: str, url: str
) -> tuple[bytes, bytes, dict[str, object]]:
    source = cache / cache_id
    record = json.loads((source / "source.json").read_text(encoding="utf-8"))
    if record.get("url") != url:
        raise ValueError(f"cached source URL mismatch: {cache_id}")
    raw = (source / "page.html").read_bytes()
    parsed = (source / "parsed.md").read_bytes()
    if record.get("raw_sha256") != _sha256(raw):
        raise ValueError(f"cached raw source hash mismatch: {cache_id}")
    if record.get("sha256") != _sha256(parsed) or _html_text(raw) != parsed:
        raise ValueError(f"cached parsed source hash mismatch: {cache_id}")
    return raw, parsed, {
        "cache_reused": True,
        "cache_source_id": cache_id,
        "cache_raw_sha256": _sha256(raw),
    }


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
            "title": "ADBench Wilt frozen public task facts",
            "url": (
                "https://github.com/Minqi824/ADBench/blob/"
                f"{ADBENCH_COMMIT}/adbench/datasets/Classical/{SPEC.source_filename}"
            ),
            "repository_url": "https://github.com/Minqi824/ADBench",
            "commit_sha": ADBENCH_COMMIT,
            "blob_sha": SPEC.source_blob_sha,
            "raw_sha256": SPEC.source_sha256,
            "scope_note": "Only the frozen public source and training split are summarized.",
        },
    )

    cached_specs = (
        ("S001", "S001", NEURIPS_URL, "ADBench: Anomaly Detection Benchmark", "paper"),
        ("S003", "S002", SCIKIT_URLS["S002"], "scikit-learn covariance estimation user guide", "page"),
        ("S004", "S003", SCIKIT_URLS["S003"], "scikit-learn novelty and outlier detection user guide", "page"),
        ("S005", "S005", SCIKIT_URLS["S005"], "scikit-learn preprocessing user guide", "page"),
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

    uci_raw = _fetch(UCI_URL)
    uci_text = _html_text(uci_raw)
    class_balance_fact = (
        "Small number of training samples of diseased trees, large number for "
        "other land cover."
    )
    feature_fact = (
        "The segments contain spectral information from the Quickbird multispectral "
        "image bands and texture information from the panchromatic (Pan) image band."
    )
    parsed_uci = uci_text.decode("utf-8", errors="replace")
    for fact in (class_balance_fact, feature_fact):
        if fact not in parsed_uci:
            raise ValueError("official UCI Wilt fact was not found in the fetched page")
    uci_facts = (
        "# Official UCI Wilt dataset facts\n"
        f"class balance: {class_balance_fact}\n"
        f"feature composition: {feature_fact}\n"
    ).encode("utf-8")
    _write_source(
        package,
        source_id="S002",
        artifact="uci_facts.md",
        content=uci_facts,
        extras={"page.html": uci_raw},
        record={
            "acquisition_kind": "dataset_page",
            "title": "UCI Wilt dataset documentation",
            "url": UCI_URL,
            "doi": "10.24432/C5KS4M",
            "raw_artifact": "page.html",
            "raw_sha256": _sha256(uci_raw),
            "transformation": "Verified extraction of two task facts from the retained HTML",
            "cache_reused": False,
        },
    )

    return [
        _evidence(
            "E000",
            "S000",
            "task_facts.md",
            (
                "training negative rows: 2737\ntraining positive rows: 154\n"
                "training positive prevalence: 0.053268765133"
            ),
            kind="fact",
            claim="The visible training split has 154 positives at about 5.33 percent prevalence.",
            task_relation="The endpoint ranks a rare positive class by average precision.",
            limitations=["Prevalence alone does not identify the boundary geometry."],
        ),
        _evidence(
            "E001",
            "S000",
            "task_facts.md",
            "training feature columns: 5\ntraining negative rows: 2737\ntraining positive rows: 154",
            kind="fact",
            claim="The positive training class has 154 observations in five dimensions.",
            task_relation="These counts determine whether low-dimensional second-order summaries are estimable.",
            limitations=["Sample count does not establish class-conditional normality."],
        ),
        _evidence(
            "E002",
            "S000",
            "task_facts.md",
            (
                "feature standard-deviation minimum: 10.244771908095\n"
                "feature standard-deviation maximum: 155.781794017979\n"
                "feature standard-deviation ratio: 15.205979734394"
            ),
            kind="fact",
            claim="Visible feature standard deviations differ by about 15.2-fold.",
            task_relation="Raw magnitudes enter distance, margin, and regularization geometry.",
            limitations=["Scale disparity does not imply that every method needs the same transform."],
        ),
        _evidence(
            "E003",
            "S000",
            "task_facts.md",
            (
                "standardized effective rank: 3.417651453726\n"
                "mean absolute feature correlation: 0.225335610039\n"
                "maximum absolute feature correlation: 0.968456533901"
            ),
            kind="fact",
            claim="The five standardized features have effective rank 3.42 and one very strong correlation.",
            task_relation="Dependence can change which low-dimensional geometry is stable.",
            limitations=["Global correlation does not reveal the class boundary."],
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
            task_relation="Wilt is used here as a supervised owner-held adaptation.",
            limitations=["The benchmark abstract does not identify a method for this split."],
        ),
        _evidence(
            "E201",
            "S002",
            "uci_facts.md",
            (
                "class balance: Small number of training samples of diseased trees, "
                "large number for other land cover."
            ),
            kind="fact",
            claim="The source dataset documents a strongly asymmetric diseased-tree class.",
            task_relation="The frozen binary anomaly label derives from that class structure.",
            limitations=["The frozen ADBench merge has different exact counts."],
        ),
        _evidence(
            "E202",
            "S002",
            "uci_facts.md",
            (
                "feature composition: The segments contain spectral information from the Quickbird multispectral "
                "image bands and texture information from the panchromatic (Pan) image band."
            ),
            kind="fact",
            claim="Wilt combines spectral-band summaries with panchromatic texture information.",
            task_relation="Different sensing summaries can interact in diseased-tree ranking.",
            limitations=["Feature semantics alone do not prove a nonlinear boundary."],
        ),
        _evidence(
            "E301",
            "S003",
            "parsed.md",
            (
                "The covariance matrix of a data set is known to be well approximated by the "
                "classical maximum likelihood estimator (or “empirical covariance”), provided "
                "the number of observations is large enough compared to the number of features "
                "(the variables describing the observations)."
            ),
            kind="fact",
            claim="Empirical covariance quality depends on observations being numerous relative to features.",
            task_relation="The positive class has 154 observations for five coordinates.",
            limitations=["This does not establish Gaussian class geometry."],
        ),
        _evidence(
            "E401",
            "S004",
            "parsed.md",
            "One efficient way of performing outlier detection in high-dimensional datasets is to use random forests.",
            kind="fact",
            claim="Partition ensembles can represent heterogeneous outlier regions.",
            task_relation="Heterogeneous spectral and texture summaries may define interaction regions.",
            limitations=["The statement does not establish accuracy on Wilt."],
        ),
        _evidence(
            "E501",
            "S005",
            "parsed.md",
            "In general, many learning algorithms such as linear models benefit from standardization of the data set",
            kind="fact",
            claim="Many learning objectives are sensitive to feature standardization.",
            task_relation="Visible Wilt feature scales differ by about 15.2-fold.",
            limitations=["Scale-sensitive and scale-invariant methods respond differently."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Rank diseased-tree anomalies on owner-held Wilt rows.",
        "benchmark": f"ADBench Wilt at {ADBENCH_COMMIT}, supervised owner-held adaptation",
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
                "property_id": "P_rare_class_effect_active",
                "property_type": "mechanism",
                "proposition": "Rare positive-class contribution materially affects upper-rank average precision.",
                "scope_conditions": [
                    "visible positive prevalence remains near 5.33 percent",
                    "average precision remains the primary endpoint",
                ],
                "observable_implications": [
                    "Small changes in positive ranking alter average precision materially.",
                    "A scorer can preserve ROC ordering while changing top-rank precision.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 1.0, 1.0, 1.0),
                    _assessment("E201", 0.95, 0.9, 0.95),
                    _assessment("E101", 0.55, 0.5, 0.45),
                ],
            },
            {
                "property_id": "P_positive_covariance_stable",
                "property_type": "assumption",
                "proposition": "The positive class has enough observations relative to dimension for regularized second-order geometry to be stable.",
                "scope_conditions": [
                    "second-order structure is estimated from 154 positive rows",
                    "all five frozen feature coordinates remain represented",
                ],
                "observable_implications": [
                    "Regularized positive-class covariance remains finite and reproducible.",
                    "Moderate resampling does not radically change leading directions.",
                ],
                "evidence_assessments": [
                    _assessment("E001", 1.0, 1.0, 1.0),
                    _assessment("E301", 0.95, 0.95, 0.9),
                    _assessment("E003", 0.65, 0.6, 0.35),
                ],
            },
            {
                "property_id": "P_raw_scale_comparable",
                "property_type": "assumption",
                "proposition": "Raw feature scales are similar enough that magnitude differences do not materially distort scoring geometry.",
                "scope_conditions": [
                    "the frozen five-coordinate representation is unchanged",
                    "the scoring function is sensitive to coordinate magnitude",
                ],
                "observable_implications": [
                    "Raw and standardized score rankings remain similar.",
                    "No coordinate dominates norms or margins solely through scale.",
                ],
                "evidence_assessments": [
                    _assessment("E002", 1.0, 1.0, -0.9),
                    _assessment("E501", 0.9, 0.85, -0.8),
                    _assessment("E202", 0.65, 0.55, -0.45),
                ],
            },
            {
                "property_id": "P_nonlinear_boundary_active",
                "property_type": "mechanism",
                "proposition": "Diseased-tree ranking depends materially on nonlinear interactions among spectral and texture summaries.",
                "scope_conditions": [
                    "the frozen features retain spectral and texture information",
                    "the owner split follows the same data-generating task",
                ],
                "observable_implications": [
                    "A stable nonlinear score changes ordering of hard positives and negatives.",
                    "Affine residual structure remains associated with ranking errors.",
                ],
                "evidence_assessments": [
                    _assessment("E202", 1.0, 0.95, 0.8),
                    _assessment("E401", 0.75, 0.65, 0.55),
                    _assessment("E101", 0.55, 0.45, 0.35),
                    _assessment("E003", 0.5, 0.45, 0.2),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "ADBench Wilt supervision anomaly type",
        "baseline": "rare-class ranking average precision feature scaling",
        "method": "remote sensing spectral texture interaction covariance",
        "implementation": "covariance outlier preprocessing documentation",
        "failure": "rare diseased-tree class scale mismatch overfitting",
        "recent": "current Wilt dataset and anomaly benchmark documentation",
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
        "S002": UCI_URL,
        "S003": SCIKIT_URLS["S002"],
        "S004": SCIKIT_URLS["S003"],
        "S005": SCIKIT_URLS["S005"],
    }
    candidates = [
        {
            "source_id": source_id,
            "url": url,
            "status": "retained",
            "acquisition_mode": (
                "direct_public_source" if source_id in {"S000", "S002"} else "frozen_local_cache"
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
        raise FileExistsError(f"ADBench Wilt prior run already exists: {root}")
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
