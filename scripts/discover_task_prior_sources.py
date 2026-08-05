#!/usr/bin/env python3
"""Discover task-prior source candidates through existing retrieval providers."""

from __future__ import annotations

import re
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

from scripts.run_search_plan import (
    SearchRound,
    relevance_terms,
    search_arxiv,
    search_crossref,
    search_github,
    search_openalex,
    search_semantic_scholar,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes, validate_query_plan


ProviderSearcher = Callable[[dict[str, str]], list[dict[str, object]]]
RETRIEVAL_COVERAGE_CONTRACT = "egab.task_prior_retrieval_coverage.v1"


def _candidate_relevance(
    query: dict[str, str], candidate: dict[str, object]
) -> tuple[float, list[str]]:
    query_terms = relevance_terms(
        " ".join([query.get("query", ""), query.get("success_signal", "")])
    )
    title_terms = relevance_terms(str(candidate.get("title", "")))
    content_terms = relevance_terms(
        " ".join(
            [
                str(candidate.get("title", "")),
                str(candidate.get("abstract", "")),
                str(candidate.get("venue", "")),
            ]
        )
    )
    matched = sorted(query_terms & content_terms)
    if not query_terms:
        return 0.0, matched
    title_matches = len(query_terms & title_terms)
    denominator = max(4, min(len(query_terms), 12))
    score = min(1.0, (len(matched) + title_matches) / denominator)
    return round(score, 3), matched[:16]


def _deduplication_rank(row: dict[str, object]) -> tuple[object, ...]:
    pdf_url = str(row.get("pdf_url", ""))
    return (
        not ("arxiv.org/pdf/" in pdf_url.casefold()),
        not bool(pdf_url),
        -float(row.get("task_relevance_score", 0.0) or 0.0),
        -float(row.get("retrieval_score", 0.0) or 0.0),
        int(row["_query_order"]),
        int(row["_provider_order"]),
        int(row.get("provider_rank", 0) or 0),
        str(row.get("title", "")).casefold(),
    )


def _screening_rank(row: dict[str, object]) -> tuple[object, ...]:
    return (
        -float(row.get("task_relevance_score", 0.0) or 0.0),
        not bool(row.get("pdf_url")),
        -float(row.get("retrieval_score", 0.0) or 0.0),
        int(row.get("provider_rank", 0) or 0),
        int(row["_provider_order"]),
        str(row.get("title", "")).casefold(),
    )


def _normalize_doi(value: object) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", text)
    return text.rstrip("/")


def _normalize_url(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    parsed = urlsplit(text)
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def _candidate_identity(candidate: dict[str, object]) -> str:
    doi = _normalize_doi(candidate.get("doi"))
    if doi:
        return f"doi:{doi}"
    url = _normalize_url(candidate.get("url"))
    if url:
        return f"url:{url}"
    title = re.sub(r"\W+", " ", str(candidate.get("title", "")).casefold()).strip()
    return f"title:{title}"


def discover_candidates(
    query_plan: dict[str, object],
    *,
    provider_searchers: dict[str, ProviderSearcher],
    max_candidates: int,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    errors = validate_query_plan(query_plan)
    if errors:
        raise ValueError("; ".join(errors))
    if max_candidates < 1:
        raise ValueError("max_candidates must be positive")
    if not provider_searchers:
        raise ValueError("at least one provider searcher is required")

    gathered: list[dict[str, object]] = []
    retrieval_log: list[dict[str, object]] = []
    queries = query_plan["queries"]
    assert isinstance(queries, list)
    for query_order, raw_query in enumerate(queries, start=1):
        assert isinstance(raw_query, dict)
        query = {key: str(value) for key, value in raw_query.items()}
        query["query_index"] = str(query_order)
        for provider_order, (provider, searcher) in enumerate(provider_searchers.items(), start=1):
            started = time.perf_counter()
            try:
                rows = searcher(query)
                if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                    raise TypeError("provider result must be a list of objects")
                retrieval_log.append(
                    {
                        "query_id": query["query_id"],
                        "provider": provider,
                        "status": "ok",
                        "result_count": len(rows),
                        "error_class": "",
                        "elapsed_seconds": round(time.perf_counter() - started, 6),
                    }
                )
                for row in rows:
                    relevance, matched_terms = _candidate_relevance(query, row)
                    gathered.append(
                        {
                            **row,
                            "provider": provider,
                            "query_id": query["query_id"],
                            "bucket": query["bucket"],
                            "query": query["query"],
                            "task_relevance_score": relevance,
                            "task_relevance_terms": matched_terms,
                            "_query_order": query_order,
                            "_provider_order": provider_order,
                        }
                    )
            except Exception as exc:
                retrieval_log.append(
                    {
                        "query_id": query["query_id"],
                        "provider": provider,
                        "status": "failed",
                        "result_count": 0,
                        "error_class": type(exc).__name__,
                        "elapsed_seconds": round(time.perf_counter() - started, 6),
                    }
                )

    best_by_identity: dict[str, dict[str, object]] = {}
    for row in gathered:
        identity = _candidate_identity(row)
        previous = best_by_identity.get(identity)
        if previous is None or _deduplication_rank(row) < _deduplication_rank(previous):
            best_by_identity[identity] = row

    by_query: dict[int, list[dict[str, object]]] = {}
    for row in best_by_identity.values():
        by_query.setdefault(int(row["_query_order"]), []).append(row)
    for rows in by_query.values():
        rows.sort(key=_screening_rank)

    deduplicated: list[dict[str, object]] = []
    depth = 0
    while len(deduplicated) < max_candidates:
        added = False
        for query_order in sorted(by_query):
            rows = by_query[query_order]
            if depth < len(rows):
                deduplicated.append(rows[depth])
                added = True
                if len(deduplicated) == max_candidates:
                    break
        if not added:
            break
        depth += 1
    unique = [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in deduplicated
    ]
    for index, row in enumerate(unique, start=1):
        row["candidate_id"] = f"C{index:03d}"
    return unique, retrieval_log


def audit_retrieval_coverage(
    query_plan: dict[str, object],
    candidates: list[dict[str, object]],
    retrieval_log: list[dict[str, object]],
    *,
    expected_providers: list[str],
) -> dict[str, object]:
    """Distinguish usable partial retrieval from a complete confirmatory search."""
    errors = validate_query_plan(query_plan)
    if errors:
        raise ValueError("; ".join(errors))
    if (
        not expected_providers
        or len(expected_providers) != len(set(expected_providers))
        or not all(isinstance(value, str) and value.strip() for value in expected_providers)
    ):
        raise ValueError("expected providers must be unique non-empty strings")
    queries = query_plan["queries"]
    assert isinstance(queries, list)
    query_ids = [str(row["query_id"]) for row in queries]
    expected = {
        (query_id, provider)
        for query_id in query_ids
        for provider in expected_providers
    }
    attempts: dict[tuple[str, str], dict[str, object]] = {}
    duplicate_attempts: list[str] = []
    invalid_attempts: list[str] = []
    for row in retrieval_log:
        if not isinstance(row, dict):
            invalid_attempts.append("non_object_attempt")
            continue
        key = (str(row.get("query_id") or ""), str(row.get("provider") or ""))
        if key not in expected or row.get("status") not in {"ok", "failed"}:
            invalid_attempts.append(f"{key[0]}:{key[1]}")
            continue
        if key in attempts:
            duplicate_attempts.append(f"{key[0]}:{key[1]}")
            continue
        attempts[key] = row
    missing_attempts = sorted(
        f"{query_id}:{provider}" for query_id, provider in expected - set(attempts)
    )
    failed_attempts = sorted(
        f"{query_id}:{provider}"
        for (query_id, provider), row in attempts.items()
        if row.get("status") == "failed"
    )
    candidate_counts = {query_id: 0 for query_id in query_ids}
    unknown_candidate_queries: list[str] = []
    for row in candidates:
        query_id = str(row.get("query_id") or "")
        if query_id not in candidate_counts:
            unknown_candidate_queries.append(query_id or "<missing>")
            continue
        candidate_counts[query_id] += 1
    successful_provider_counts = {
        query_id: sum(
            attempts.get((query_id, provider), {}).get("status") == "ok"
            for provider in expected_providers
        )
        for query_id in query_ids
    }
    queries_without_success = sorted(
        query_id
        for query_id, count in successful_provider_counts.items()
        if count == 0
    )
    queries_without_candidates = sorted(
        query_id for query_id, count in candidate_counts.items() if count == 0
    )
    structurally_valid = not (
        duplicate_attempts
        or invalid_attempts
        or missing_attempts
        or unknown_candidate_queries
    )
    usable = structurally_valid and not (
        queries_without_success or queries_without_candidates
    )
    complete = usable and not failed_attempts
    return {
        "contract_version": RETRIEVAL_COVERAGE_CONTRACT,
        "mode": "live_providers",
        "status": "complete" if complete else ("partial" if usable else "failed"),
        "usable_for_exploratory_prior": usable,
        "confirmatory_ready": complete,
        "query_count": len(query_ids),
        "expected_provider_count": len(expected_providers),
        "expected_attempt_count": len(expected),
        "observed_attempt_count": len(attempts),
        "expected_providers": list(expected_providers),
        "successful_provider_count_by_query": successful_provider_counts,
        "candidate_count_by_query": candidate_counts,
        "failed_attempts": failed_attempts,
        "missing_attempts": missing_attempts,
        "duplicate_attempts": sorted(set(duplicate_attempts)),
        "invalid_attempts": sorted(set(invalid_attempts)),
        "unknown_candidate_queries": sorted(set(unknown_candidate_queries)),
        "queries_without_successful_provider": queries_without_success,
        "queries_without_candidates": queries_without_candidates,
    }


def production_provider_searchers(
    *, per_query: int, timeout: int, mailto: str
) -> dict[str, ProviderSearcher]:
    if per_query < 1 or timeout < 1:
        raise ValueError("per_query and timeout must be positive")

    def search(provider: str, query: dict[str, str]) -> list[dict[str, object]]:
        round_item = SearchRound(
            index=int(query["query_index"]),
            goal=query["success_signal"],
            bucket=query["bucket"],
            query=query["query"],
            success_signal=query["success_signal"],
        )
        if provider == "openalex":
            rows = search_openalex(round_item, per_query, timeout, mailto)
        elif provider == "crossref":
            rows = search_crossref(round_item, per_query, timeout, mailto)
        elif provider == "arxiv":
            rows = search_arxiv(round_item, per_query, timeout)
        elif provider == "semantic-scholar":
            rows = search_semantic_scholar(round_item, per_query, timeout)
        elif provider == "github":
            rows = search_github(round_item, per_query, timeout)
        else:
            raise ValueError(f"unsupported provider: {provider}")
        return [asdict(row) for row in rows]

    providers = ["openalex", "crossref", "arxiv", "semantic-scholar", "github"]
    return {
        provider: (lambda query, provider=provider: search(provider, query))
        for provider in providers
    }


def write_discovery_artifacts(
    task_prior_root: Path,
    query_plan: dict[str, object],
    candidates: list[dict[str, object]],
    retrieval_log: list[dict[str, object]],
) -> None:
    search_root = task_prior_root / "search"
    atomic_write_json(search_root / "queries.json", query_plan)
    atomic_write_json(search_root / "candidates.json", candidates)
    log_bytes = b"".join(canonical_json_bytes(row) for row in retrieval_log)
    temporary = search_root / ".retrieval_log.jsonl.tmp"
    temporary.write_bytes(log_bytes)
    temporary.replace(search_root / "retrieval_log.jsonl")
