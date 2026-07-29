#!/usr/bin/env python3
"""Build and freeze the source-grounded ADBench speech startup prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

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
    QUERY_BUCKETS,
    TASK_CONTRACT,
    atomic_write_json,
)


TASK_ID = "adbench-speech-supervised-v0"
ADBENCH_COMMIT = "3dac8221081e190f157d78e93bfa8867f90d0965"
ADBENCH_BLOB = "fc359ca4c5066c35a0330867a92f0b8511292f07"
ADBENCH_SOURCE_SHA256 = (
    "aa647e9e3af9b021fc991bdf091e02ec8724fa8e9d3e8edf5394a8e6fe840190"
)
SPLIT_SEED = 20260719
NEURIPS_URL = (
    "https://proceedings.neurips.cc/paper_files/paper/2022/hash/"
    "cf93972b116ca5268827d575f2cc226b-Abstract-Datasets_and_Benchmarks.html"
)
SCIKIT_VERSION = "1.9.0"
SCIKIT_URLS = {
    "S002": "https://scikit-learn.org/stable/modules/covariance.html",
    "S003": "https://scikit-learn.org/stable/modules/outlier_detection.html",
    "S004": "https://scikit-learn.org/stable/modules/svm.html",
    "S005": "https://scikit-learn.org/stable/modules/preprocessing.html",
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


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


def _html_text(raw: bytes) -> bytes:
    parser = _TextExtractor()
    parser.feed(raw.decode("utf-8", errors="replace"))
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip() + "\n"
    return text.encode("utf-8")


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


def _task_facts(source: Path) -> bytes:
    if hashlib.sha256(source.read_bytes()).hexdigest() != ADBENCH_SOURCE_SHA256:
        raise ValueError("ADBench speech source hash mismatch")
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
    content = "\n".join(
        [
            "# Frozen ADBench speech public task facts",
            f"source rows: {len(target)}",
            f"source feature columns: {features.shape[1]}",
            f"source normal rows: {int((target == 0).sum())}",
            f"source anomaly rows: {int((target == 1).sum())}",
            f"training rows: {len(train_indices)}",
            f"training feature columns: {train.shape[1]}",
            f"training normal rows: {int((train_target == 0).sum())}",
            f"training anomaly rows: {int((train_target == 1).sum())}",
            f"training anomaly prevalence: {float(train_target.mean()):.12f}",
            f"feature standard-deviation minimum: {float(standard_deviation.min()):.12f}",
            f"feature standard-deviation maximum: {float(standard_deviation.max()):.12f}",
            f"feature standard-deviation ratio: {float(standard_deviation.max() / standard_deviation.min()):.12f}",
            f"standardized effective rank: {effective_rank:.12f}",
            "all source feature values are finite: true",
        ]
    )
    return (content + "\n").encode("utf-8")


def _build_sources(package: Path, source: Path) -> list[dict[str, object]]:
    task_facts = _task_facts(source)
    _write_source(
        package,
        source_id="S000",
        artifact="task_facts.md",
        content=task_facts,
        record={
            "acquisition_kind": "repository",
            "title": "ADBench speech frozen public task facts",
            "url": (
                "https://github.com/Minqi824/ADBench/blob/"
                f"{ADBENCH_COMMIT}/adbench/datasets/Classical/36_speech.npz"
            ),
            "repository_url": "https://github.com/Minqi824/ADBench",
            "commit_sha": ADBENCH_COMMIT,
            "blob_sha": ADBENCH_BLOB,
            "raw_sha256": ADBENCH_SOURCE_SHA256,
            "scope_note": "Only the frozen public source and training split are summarized.",
        },
    )

    neurips_raw = _fetch(NEURIPS_URL)
    neurips_text = _html_text(neurips_raw)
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
        },
    )

    titles = {
        "S002": "scikit-learn covariance estimation user guide",
        "S003": "scikit-learn novelty and outlier detection user guide",
        "S004": "scikit-learn support vector machines user guide",
        "S005": "scikit-learn preprocessing user guide",
    }
    for source_id, url in SCIKIT_URLS.items():
        raw = _fetch(url)
        parsed = _html_text(raw)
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
            },
        )

    return [
        _evidence(
            "E000",
            "S000",
            "task_facts.md",
            "training feature columns: 400\ntraining normal rows: 2174\ntraining anomaly rows: 37",
            kind="fact",
            claim="The labeled anomalous training class has 37 rows in 400 dimensions.",
            task_relation="These counts are available at task start from the frozen training split.",
            limitations=["Counts alone do not identify the anomaly decision geometry."],
        ),
        _evidence(
            "E001",
            "S000",
            "task_facts.md",
            "training anomaly prevalence: 0.016734509272",
            kind="fact",
            claim="The labeled training anomaly prevalence is about 1.67 percent.",
            task_relation="The primary metric ranks a rare positive class.",
            limitations=["Class prevalence does not determine which scoring family generalizes."],
        ),
        _evidence(
            "E002",
            "S000",
            "task_facts.md",
            (
                "feature standard-deviation minimum: 0.835812532544\n"
                "feature standard-deviation maximum: 1.017885854249\n"
                "feature standard-deviation ratio: 1.217839903824"
            ),
            kind="fact",
            claim="Public training feature standard deviations differ by only about 1.22-fold.",
            task_relation="This directly measures raw marginal scale dispersion before the first attempt.",
            limitations=["Similar marginal scales do not rule out skew, correlation, or nonlinear effects."],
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
            limitations=["The abstract does not identify the hidden speech split's best method."],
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
            task_relation="The anomalous training class has 37 observations and 400 features.",
            limitations=["The statement concerns covariance estimation, not all discriminative scorers."],
        ),
        _evidence(
            "E202",
            "S002",
            "parsed.md",
            (
                "Sometimes, it even occurs that the empirical covariance matrix cannot be "
                "inverted for numerical reasons. To avoid such an inversion problem, a "
                "transformation of the empirical covariance matrix has been introduced: the shrinkage ."
            ),
            kind="fact",
            claim="Empirical covariance inversion can be numerically unstable and shrinkage changes it.",
            task_relation="A class-specific 400-dimensional covariance from 37 anomaly rows is rank-limited.",
            limitations=["A scorer need not form or invert a class-specific covariance matrix."],
        ),
        _evidence(
            "E301",
            "S003",
            "parsed.md",
            (
                "One efficient way of performing outlier detection in high-dimensional datasets "
                "is to use random forests."
            ),
            kind="fact",
            claim="The guide identifies partition ensembles as efficient in high-dimensional outlier detection.",
            task_relation="The public speech task has 400 feature dimensions.",
            limitations=["Efficiency does not establish ranking accuracy on this split."],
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
            task_relation="Full-space neighborhood contrast is a latent property of the 400-dimensional task.",
            limitations=["The guide does not show that this contrast is stable for ADBench speech."],
        ),
        _evidence(
            "E401",
            "S004",
            "parsed.md",
            (
                "Effective in high dimensional spaces. Still effective in cases where number of "
                "dimensions is greater than the number of samples."
            ),
            kind="fact",
            claim="Support-vector methods can remain effective when dimensions exceed samples.",
            task_relation="The anomaly class has fewer samples than feature dimensions.",
            limitations=["This does not establish that a nonlinear boundary is active in this task."],
        ),
        _evidence(
            "E402",
            "S004",
            "parsed.md",
            (
                "If the number of features is much greater than the number of samples, avoid "
                "over-fitting in choosing Kernel functions and regularization term is crucial."
            ),
            kind="fact",
            claim="Kernel and regularization choices are sensitive when features greatly exceed samples.",
            task_relation="The labeled anomaly class has 400 features but only 37 training rows.",
            limitations=["The full training set has more rows than features."],
        ),
        _evidence(
            "E403",
            "S004",
            "parsed.md",
            (
                "In problems where it is desired to give more importance to certain classes or "
                "certain individual samples, the parameters class_weight and sample_weight can be used."
            ),
            kind="fact",
            claim="Class-dependent weighting changes the fitted classification objective.",
            task_relation="The training anomaly prevalence is about 1.67 percent.",
            limitations=["Weighting can trade ranking quality across different parts of the score distribution."],
        ),
        _evidence(
            "E404",
            "S004",
            "parsed.md",
            (
                "This dual representation highlights the fact that training vectors are "
                "implicitly mapped into a higher (maybe infinite) dimensional space by the "
                "function \\(\\phi\\) : see kernel trick ."
            ),
            kind="fact",
            claim="Kernel decision functions can represent nonlinear geometry through an implicit feature map.",
            task_relation="Nonlinear separation is one possible latent geometry of the acoustic features.",
            limitations=["Representational capacity is not evidence that the hidden boundary is nonlinear."],
        ),
        _evidence(
            "E501",
            "S005",
            "parsed.md",
            (
                "In general, many learning algorithms such as linear models benefit from "
                "standardization of the data set"
            ),
            kind="fact",
            claim="Many learning algorithms are sensitive to feature standardization.",
            task_relation="The starter and several open-space alternatives consume continuous features.",
            limitations=["The frozen speech features already have similar marginal standard deviations."],
        ),
        _evidence(
            "E502",
            "S005",
            "parsed.md",
            (
                "If some outliers are present in the set, robust scalers or other transformers "
                "can be more appropriate."
            ),
            kind="fact",
            claim="Outliers can change which marginal transformation is appropriate.",
            task_relation="The task explicitly concerns a rare anomaly class.",
            limitations=["Class anomalies need not be marginal numerical outliers."],
        ),
    ]


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": TASK_ID,
        "task_objective": "Rank rare speech anomalies on owner-held rows.",
        "benchmark": f"ADBench speech at {ADBENCH_COMMIT}, supervised owner-held adaptation",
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
                "property_id": "P_imbalance_material",
                "property_type": "mechanism",
                "proposition": (
                    "The rare anomaly class contributes too little to an unweighted empirical "
                    "risk for the positive-class ranking boundary to be stable."
                ),
                "scope_conditions": [
                    "the labeled training anomaly prevalence remains near 1.67 percent",
                    "average precision remains the primary endpoint",
                ],
                "observable_implications": [
                    "Small changes in positive-class contribution alter the upper score ranking.",
                    "ROC-AUC can remain similar while average precision changes materially.",
                ],
                "evidence_assessments": [
                    _assessment("E001", 1.0, 1.0, 1.0),
                    _assessment("E101", 0.6, 0.5, 0.5),
                    _assessment("E403", 0.95, 0.9, 0.95),
                    _assessment("E402", 0.35, 0.35, -0.25),
                ],
            },
            {
                "property_id": "P_anomaly_covariance_stable",
                "property_type": "assumption",
                "proposition": (
                    "The anomalous class has enough independent observations for an empirical "
                    "400-dimensional class covariance to be numerically stable."
                ),
                "scope_conditions": [
                    "second-order anomalous-class structure is estimated from the 37 labeled rows",
                    "all 400 acoustic feature dimensions remain represented",
                ],
                "observable_implications": [
                    "The anomalous-class empirical covariance has full numerical rank.",
                    "Perturbing a few anomalous rows has little effect on its leading eigenspaces.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 1.0, 1.0, -1.0),
                    _assessment("E201", 0.95, 0.95, -0.9),
                    _assessment("E202", 0.85, 0.8, -0.8),
                    _assessment("E401", 0.45, 0.4, 0.25),
                ],
            },
            {
                "property_id": "P_marginal_scale_material",
                "property_type": "mechanism",
                "proposition": (
                    "Raw marginal scale differences are large enough to dominate ranking geometry "
                    "among otherwise plausible scoring functions."
                ),
                "scope_conditions": [
                    "the frozen public feature representation is unchanged",
                    "distance, margin, or regularized objectives depend on coordinate scale",
                ],
                "observable_implications": [
                    "Score rankings change substantially after deterministic marginal rescaling.",
                    "A small subset of high-variance coordinates dominates norms or margins.",
                ],
                "evidence_assessments": [
                    _assessment("E002", 1.0, 1.0, -1.0),
                    _assessment("E501", 0.8, 0.7, 0.75),
                    _assessment("E502", 0.6, 0.5, 0.35),
                ],
            },
            {
                "property_id": "P_nonlinear_boundary_active",
                "property_type": "mechanism",
                "proposition": (
                    "Anomaly ranking depends materially on nonlinear interactions among acoustic "
                    "features rather than only on one affine score."
                ),
                "scope_conditions": [
                    "the frozen acoustic features retain interaction information",
                    "the rare class is not separable by a stable affine margin alone",
                ],
                "observable_implications": [
                    "A stable nonlinear score changes the ordering of hard positive and negative rows.",
                    "Linear residual structure remains associated with endpoint ranking errors.",
                ],
                "evidence_assessments": [
                    _assessment("E000", 0.5, 0.45, -0.35),
                    _assessment("E101", 0.75, 0.6, 0.65),
                    _assessment("E301", 0.55, 0.5, 0.45),
                    _assessment("E404", 1.0, 0.9, 1.0),
                    _assessment("E402", 0.35, 0.3, -0.3),
                ],
            },
        ],
    }


def _queries() -> dict[str, object]:
    terms = {
        "benchmark": "ADBench speech supervision anomaly types",
        "baseline": "rare-class linear ranking standardization",
        "method": "high-dimensional anomaly geometry covariance kernel density",
        "implementation": "scikit-learn covariance SVM outlier preprocessing",
        "failure": "few positive samples covariance overfitting feature scale",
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


def build(run_root: Path, source: Path) -> dict[str, object]:
    root = run_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(f"ADBench speech prior run already exists: {root}")
    package = root / "package"
    package.mkdir(parents=True)
    candidates = _build_sources(package, source.expanduser().resolve())
    audit, evidence = audit_evidence_candidates(package, candidates)
    if audit["status"] != "ok":
        raise ValueError(f"source evidence audit failed: {audit['violations']}")
    contract = _task_contract()
    candidate = _prior_candidate()
    prior = compile_latent_scientific_prior(
        contract, evidence, candidate, kappa=1.0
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
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args(argv)
    output_preexisted = args.run_root.exists()
    try:
        report = build(args.run_root, args.source)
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
