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
    search_arxiv,
    search_crossref,
    search_github,
    search_openalex,
    search_semantic_scholar,
)
from scripts.task_prior_contracts import atomic_write_json, canonical_json_bytes, validate_query_plan


ProviderSearcher = Callable[[dict[str, str]], list[dict[str, object]]]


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
                    gathered.append(
                        {
                            **row,
                            "provider": provider,
                            "query_id": query["query_id"],
                            "bucket": query["bucket"],
                            "query": query["query"],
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

    gathered.sort(
        key=lambda row: (
            int(row["_query_order"]),
            int(row["_provider_order"]),
            int(row.get("provider_rank", 0) or 0),
            str(row.get("title", "")).casefold(),
        )
    )
    deduplicated: list[dict[str, object]] = []
    seen: set[str] = set()
    for row in gathered:
        identity = _candidate_identity(row)
        if identity in seen:
            continue
        seen.add(identity)
        deduplicated.append(row)
    deduplicated.sort(
        key=lambda row: (
            int(row.get("provider_rank", 0) or 0),
            int(row["_provider_order"]),
            int(row["_query_order"]),
            str(row.get("title", "")).casefold(),
        )
    )
    unique = [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in deduplicated[:max_candidates]
    ]
    for index, row in enumerate(unique, start=1):
        row["candidate_id"] = f"C{index:03d}"
    return unique, retrieval_log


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
