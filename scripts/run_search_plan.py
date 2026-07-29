#!/usr/bin/env python3
"""Run search_plan.md rounds against scholarly metadata APIs.

The script intentionally writes candidates, not retained papers. Retention still
requires human/agent triage and, for important papers, local full-text parsing.
"""

from __future__ import annotations

import argparse
import json
import math
import base64
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


USER_AGENT = "evidence-guided-agent-briefing/0.1 (+https://github.com/openai/codex)"
PLACEHOLDER_RE = re.compile(r"<[^>]+>")
ROUND_RE = re.compile(r"^###\s+Round\s+(\d+)\b", re.I)
FIELD_RE = re.compile(r"^-\s+([^:]+):\s*(.*)$")
NOISE_PATTERNS = [
    re.compile(r"\btask\b", re.I),
    re.compile(r"\bquestion\b", re.I),
    re.compile(r"\bimprove\b", re.I),
    re.compile(r"\bobjective\b", re.I),
    re.compile(r"\bbudget\b", re.I),
    re.compile(r"\bplaceholder\b", re.I),
    re.compile(r"\bfill\b", re.I),
]
IMPLEMENTATION_PATTERNS = [
    re.compile(r"github", re.I),
    re.compile(r"docs?", re.I),
    re.compile(r"implementation", re.I),
    re.compile(r"repository", re.I),
    re.compile(r"issue", re.I),
    re.compile(r"code", re.I),
]
TITLE_NOISE_PATTERNS = [
    re.compile(r"collider|particle|quantum|robotics|biology|protein", re.I),
    re.compile(r"\bbenchmark\b", re.I),
]


@dataclass
class SearchRound:
    index: int
    goal: str
    bucket: str
    query: str
    success_signal: str


@dataclass
class PaperCandidate:
    provider: str
    round_index: int
    bucket: str
    query: str
    provider_rank: int
    title: str
    year: str
    authors: list[str]
    venue: str
    doi: str
    url: str
    pdf_url: str
    cited_by_count: int | None
    abstract: str
    candidate_role: str
    evidence_type: str
    source_type: str
    retrieval_score: float
    task_relevance_score: float = 0.0
    task_relevance_terms: list[str] | None = None


@dataclass
class RetrievalQuality:
    round_index: int
    bucket: str
    query: str
    repair_stage: str
    candidate_count: int
    title_overlap_hits: int
    implementation_hits: int
    noise_hits: int
    source_type_diversity: int
    quality_score: float
    status: str
    repair_hint: str


def read_text(path: Path) -> str:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    return path.read_text(encoding="utf-8")


def strip_ticks(value: str) -> str:
    value = value.strip()
    if value.startswith("`") and value.endswith("`"):
        return value[1:-1].strip()
    return value


def is_placeholder(value: str) -> bool:
    return not value.strip() or bool(PLACEHOLDER_RE.search(value))


def parse_search_plan(path: Path) -> list[SearchRound]:
    rounds: list[SearchRound] = []
    current: dict[str, str] | None = None
    current_index = 0

    def flush() -> None:
        nonlocal current, current_index
        if current is None:
            return
        query = strip_ticks(current.get("query", ""))
        if not is_placeholder(query):
            rounds.append(
                SearchRound(
                    index=current_index,
                    goal=current.get("goal", ""),
                    bucket=current.get("bucket", ""),
                    query=query,
                    success_signal=current.get("success signal", ""),
                )
            )
        current = None

    for line in read_text(path).splitlines():
        round_match = ROUND_RE.match(line.strip())
        if round_match:
            flush()
            current_index = int(round_match.group(1))
            current = {}
            continue
        if current is None:
            continue
        field_match = FIELD_RE.match(line.strip())
        if field_match:
            key = field_match.group(1).strip().lower()
            current[key] = strip_ticks(field_match.group(2))

    flush()
    return rounds


def normalized_terms(text: str) -> set[str]:
    return {token.lower() for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", text)}


def count_matches(patterns: list[re.Pattern[str]], text: str) -> int:
    return sum(1 for pattern in patterns if pattern.search(text))


def assess_round(round_item: SearchRound, candidates: list[PaperCandidate], repair_stage: str = "original") -> RetrievalQuality:
    candidate_count = len(candidates)
    query_terms = normalized_terms(round_item.query.replace('"', " "))
    title_overlap_hits = 0
    implementation_hits = 0
    noise_hits = count_matches(NOISE_PATTERNS, round_item.query)
    source_types: set[str] = set()
    for candidate in candidates:
        source_types.add(candidate.source_type)
        candidate_text = f"{candidate.title} {candidate.abstract}"
        if query_terms & normalized_terms(candidate_text):
            title_overlap_hits += 1
        if count_matches(IMPLEMENTATION_PATTERNS, candidate_text):
            implementation_hits += 1
        if count_matches(TITLE_NOISE_PATTERNS, candidate.title):
            noise_hits += 1
    diversity = len(source_types)
    score = 0.0
    if candidate_count:
        score += min(0.35, candidate_count / 10.0)
    if title_overlap_hits:
        score += min(0.35, title_overlap_hits / max(candidate_count, 1))
    if implementation_hits:
        score += 0.1
    if diversity >= 2:
        score += 0.1
    if noise_hits:
        score -= min(0.35, noise_hits * 0.08)
    if candidate_count == 0:
        score -= 0.25
    status = "good" if score >= 0.55 else "needs_query_repair" if score >= 0.25 else "too_thin"
    if status == "good":
        hint = "none"
    elif status == "needs_query_repair":
        hint = "tighten query terms and remove task boilerplate; prefer benchmark, metric, method, or implementation source terms"
    else:
        hint = "rewrite the query around direct benchmark, metric, method, or implementation evidence"
    return RetrievalQuality(
        round_index=round_item.index,
        bucket=round_item.bucket,
        query=round_item.query,
        repair_stage=repair_stage,
        candidate_count=candidate_count,
        title_overlap_hits=title_overlap_hits,
        implementation_hits=implementation_hits,
        noise_hits=noise_hits,
        source_type_diversity=diversity,
        quality_score=round(score, 3),
        status=status,
        repair_hint=hint,
    )


def fetch_url(url: str, timeout: int, accept: str = "application/json") -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} for {url}: {body}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error for {url}: {exc.reason}") from exc


def fetch_json(url: str, timeout: int) -> dict[str, Any]:
    return json.loads(fetch_url(url, timeout).decode("utf-8"))


def normalize_doi(value: str | None) -> str:
    if not value:
        return ""
    return (
        value.replace("https://doi.org/", "")
        .replace("http://doi.org/", "")
        .removeprefix("doi:")
        .strip()
        .lower()
    )


def exact_doi_query(value: str) -> str:
    doi = normalize_doi(value)
    return doi if re.fullmatch(r"10\.\d{4,9}/\S+", doi) else ""


def first_text(value: Any) -> str:
    if isinstance(value, list) and value:
        value = value[0]
    if value is None:
        return ""
    return str(value).strip()


def openalex_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    if not inverted_index:
        return ""
    positions: list[tuple[int, str]] = []
    for word, indices in inverted_index.items():
        for index in indices:
            positions.append((index, word))
    return " ".join(word for _, word in sorted(positions))[:1200]


def candidate_role(bucket: str) -> str:
    bucket_lower = bucket.lower()
    if "negative" in bucket_lower or "contradiction" in bucket_lower or "failure" in bucket_lower:
        return "negative-evidence"
    if "baseline" in bucket_lower:
        return "baseline-candidate"
    if "benchmark" in bucket_lower or "dataset" in bucket_lower:
        return "benchmark-candidate"
    if "method" in bucket_lower:
        return "method-candidate"
    if "recency" in bucket_lower or "frontier" in bucket_lower:
        return "frontier-candidate"
    return "task-match-candidate"


def score_candidate(rank: int, cited_by_count: int | None, year: str, has_open_url: bool) -> float:
    score = max(0.0, 25.0 - rank)
    if cited_by_count is not None and cited_by_count > 0:
        score += min(12.0, math.log1p(cited_by_count))
    if year.isdigit() and int(year) >= datetime.now(timezone.utc).year - 2:
        score += 2.0
    if has_open_url:
        score += 1.0
    return round(score, 2)


RELEVANCE_STOPWORDS = {
    "about", "after", "again", "against", "also", "before", "benchmark", "budget", "candidate",
    "choose", "direct", "does", "evidence", "fixed", "from", "goal", "improve", "method",
    "methods", "objective", "paper", "query", "result", "results", "route", "search", "signal",
    "task", "test", "that", "this", "under", "using", "validation", "what", "when", "which",
    "with", "without",
}


def relevance_terms(text: str) -> set[str]:
    terms = normalized_terms(text.replace('"', " "))
    return {term for term in terms if term not in RELEVANCE_STOPWORDS and len(term) >= 4}


def task_relevance(round_item: SearchRound, candidate: PaperCandidate) -> tuple[float, list[str]]:
    query_terms = relevance_terms(" ".join([round_item.query, round_item.bucket, round_item.goal]))
    candidate_text = " ".join([candidate.title, candidate.abstract, candidate.venue, candidate.evidence_type, candidate.source_type])
    candidate_text_lower = candidate_text.lower()
    candidate_terms = relevance_terms(candidate_text)
    matched = sorted(query_terms & candidate_terms)
    if not query_terms:
        return 0.0, matched
    score = len(matched) / max(4, min(len(query_terms), 12))
    important_terms = [
        "autoresearch",
        "nanogpt",
        "transformer",
        "language",
        "training",
        "optimizer",
        "schedule",
        "batch",
        "accumulation",
        "attention",
        "embedding",
        "bpb",
        "loss",
    ]
    for term in important_terms:
        if term in query_terms and term in candidate_terms:
            score += 0.12
    if candidate.provider == "github" and any(term in candidate_terms for term in ["github", "repository", "implementation", "pytorch"]):
        score += 0.08
    if re.search(r"\b(unrelated|not related|irrelevant|does not address|outside scope)\b", candidate_text_lower):
        score -= 0.6
    if count_matches(TITLE_NOISE_PATTERNS, candidate.title) and not any(
        term in candidate_terms for term in ["transformer", "nanogpt", "optimizer", "attention", "embedding", "pytorch"]
    ):
        score -= 0.25
    return round(max(0.0, min(score, 1.0)), 3), matched


def apply_task_relevance(candidates: list[PaperCandidate], min_relevance: float) -> list[PaperCandidate]:
    filtered: list[PaperCandidate] = []
    for candidate in candidates:
        pseudo_round = SearchRound(
            index=candidate.round_index,
            goal="",
            bucket=candidate.bucket,
            query=candidate.query,
            success_signal="",
        )
        relevance, terms = task_relevance(pseudo_round, candidate)
        candidate.task_relevance_score = relevance
        candidate.task_relevance_terms = terms[:16]
        candidate.retrieval_score = round(candidate.retrieval_score + 18.0 * relevance, 3)
        if relevance >= min_relevance:
            filtered.append(candidate)
    return filtered


def evidence_type_for_provider(provider: str) -> str:
    if provider in {"openalex", "crossref", "arxiv", "semantic_scholar"}:
        return "scholarly_metadata"
    if provider == "github":
        return "implementation"
    return "technical_source"


def search_openalex(round_item: SearchRound, per_query: int, timeout: int, mailto: str) -> list[PaperCandidate]:
    exact_doi = exact_doi_query(round_item.query)
    params = {
        **({"filter": f"doi:{exact_doi}"} if exact_doi else {"search": round_item.query}),
        "per-page": str(per_query),
        "select": "id,doi,display_name,publication_year,primary_location,best_oa_location,authorships,cited_by_count,open_access,abstract_inverted_index",
    }
    if mailto:
        params["mailto"] = mailto
    url = "https://api.openalex.org/works?" + urlencode(params)
    data = fetch_json(url, timeout)
    exact_phrase_match = re.search(r'"([^"]+)"', round_item.query)
    exact_phrase = exact_phrase_match.group(1).lower() if exact_phrase_match else ""
    candidates: list[PaperCandidate] = []
    for rank, item in enumerate(data.get("results", []), start=1):
        authors = []
        for authorship in item.get("authorships", [])[:6]:
            author = authorship.get("author") or {}
            name = author.get("display_name")
            if name:
                authors.append(str(name))
        location = item.get("best_oa_location") or item.get("primary_location") or {}
        source = location.get("source") or {}
        open_access = item.get("open_access") or {}
        pdf_url = first_text(location.get("pdf_url")) or first_text(open_access.get("oa_url"))
        url_value = first_text(location.get("landing_page_url")) or first_text(item.get("id"))
        year = str(item.get("publication_year") or "")
        cited_by = item.get("cited_by_count")
        title = first_text(item.get("display_name"))
        retrieval_score = score_candidate(rank, cited_by if isinstance(cited_by, int) else None, year, bool(pdf_url))
        if exact_phrase and title.lower() == exact_phrase:
            retrieval_score += 8.0
        candidates.append(
            PaperCandidate(
                provider="openalex",
                round_index=round_item.index,
                bucket=round_item.bucket,
                query=round_item.query,
                provider_rank=rank,
                title=title,
                year=year,
                authors=authors,
                venue=first_text(source.get("display_name")),
                doi=normalize_doi(item.get("doi")),
                url=url_value,
                pdf_url=pdf_url,
                cited_by_count=int(cited_by) if isinstance(cited_by, int) else None,
                abstract=openalex_abstract(item.get("abstract_inverted_index")),
                candidate_role=candidate_role(round_item.bucket),
                evidence_type=evidence_type_for_provider("openalex"),
                source_type="scholarly",
                retrieval_score=retrieval_score,
            )
        )
    return candidates


def search_crossref(round_item: SearchRound, per_query: int, timeout: int, mailto: str) -> list[PaperCandidate]:
    exact_doi = exact_doi_query(round_item.query)
    params = {"mailto": mailto} if mailto else {}
    if exact_doi:
        url = f"https://api.crossref.org/works/{quote(exact_doi, safe='')}"
        if params:
            url += "?" + urlencode(params)
    else:
        params.update({"query": round_item.query, "rows": str(per_query)})
        url = "https://api.crossref.org/works?" + urlencode(params)
    data = fetch_json(url, timeout)
    message = data.get("message", {})
    items = [message] if exact_doi and isinstance(message, dict) else message.get("items", [])
    candidates: list[PaperCandidate] = []
    for rank, item in enumerate(items, start=1):
        authors = []
        for author in item.get("author", [])[:6]:
            given = first_text(author.get("given"))
            family = first_text(author.get("family"))
            name = " ".join(part for part in [given, family] if part).strip()
            if name:
                authors.append(name)
        date_parts = item.get("issued", {}).get("date-parts") or []
        year = str(date_parts[0][0]) if date_parts and date_parts[0] else ""
        links = item.get("link") or []
        pdf_url = ""
        for link in links:
            if "pdf" in first_text(link.get("content-type")).lower():
                pdf_url = first_text(link.get("URL"))
                break
        cited_by = item.get("is-referenced-by-count")
        candidates.append(
            PaperCandidate(
                provider="crossref",
                round_index=round_item.index,
                bucket=round_item.bucket,
                query=round_item.query,
                provider_rank=rank,
                title=first_text(item.get("title")),
                year=year,
                authors=authors,
                venue=first_text(item.get("container-title")),
                doi=normalize_doi(item.get("DOI")),
                url=first_text(item.get("URL")),
                pdf_url=pdf_url,
                cited_by_count=int(cited_by) if isinstance(cited_by, int) else None,
                abstract=first_text(item.get("abstract"))[:1200],
                candidate_role=candidate_role(round_item.bucket),
                evidence_type=evidence_type_for_provider("crossref"),
                source_type="scholarly",
                retrieval_score=score_candidate(rank, cited_by if isinstance(cited_by, int) else None, year, bool(pdf_url)),
            )
        )
    return candidates


def arxiv_search_expression(query: str) -> str:
    phrase_match = re.search(r'"([^"]+)"', query)
    if phrase_match:
        phrase = phrase_match.group(1)
        return f'ti:"{phrase}" OR all:"{phrase}"'
    return " AND ".join(f"all:{term}" for term in query.split()[:12]) or f"all:{query}"


def search_arxiv(round_item: SearchRound, per_query: int, timeout: int) -> list[PaperCandidate]:
    params = {
        "search_query": arxiv_search_expression(round_item.query),
        "start": "0",
        "max_results": str(per_query),
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    url = "https://export.arxiv.org/api/query?" + urlencode(params)
    xml_bytes = fetch_url(url, timeout, accept="application/atom+xml")
    root = ET.fromstring(xml_bytes)
    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    exact_phrase_match = re.search(r'"([^"]+)"', round_item.query)
    exact_phrase = exact_phrase_match.group(1).lower() if exact_phrase_match else ""
    candidates: list[PaperCandidate] = []
    for rank, entry in enumerate(root.findall("atom:entry", ns), start=1):
        title = " ".join(first_text(entry.findtext("atom:title", default="", namespaces=ns)).split())
        summary = " ".join(first_text(entry.findtext("atom:summary", default="", namespaces=ns)).split())[:1200]
        published = first_text(entry.findtext("atom:published", default="", namespaces=ns))
        year = published[:4] if published else ""
        authors = [
            first_text(author.findtext("atom:name", default="", namespaces=ns))
            for author in entry.findall("atom:author", ns)[:6]
        ]
        doi = normalize_doi(entry.findtext("arxiv:doi", default="", namespaces=ns))
        url_value = first_text(entry.findtext("atom:id", default="", namespaces=ns))
        pdf_url = ""
        for link in entry.findall("atom:link", ns):
            if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                pdf_url = first_text(link.attrib.get("href"))
                break
        retrieval_score = score_candidate(rank, None, year, bool(pdf_url))
        if exact_phrase and title.lower() == exact_phrase:
            retrieval_score += 8.0
        candidates.append(
            PaperCandidate(
                provider="arxiv",
                round_index=round_item.index,
                bucket=round_item.bucket,
                query=round_item.query,
                provider_rank=rank,
                title=title,
                year=year,
                authors=[author for author in authors if author],
                venue="arXiv",
                doi=doi,
                url=url_value,
                pdf_url=pdf_url,
                cited_by_count=None,
                abstract=summary,
                candidate_role=candidate_role(round_item.bucket),
                evidence_type=evidence_type_for_provider("arxiv"),
                source_type="scholarly",
                retrieval_score=retrieval_score,
            )
        )
    return candidates


def search_semantic_scholar(round_item: SearchRound, per_query: int, timeout: int) -> list[PaperCandidate]:
    exact_doi = exact_doi_query(round_item.query)
    fields = "title,abstract,year,url,authors,citationCount,venue,externalIds,openAccessPdf"
    if exact_doi:
        url = (
            "https://api.semanticscholar.org/graph/v1/paper/DOI:"
            f"{quote(exact_doi, safe='')}?" + urlencode({"fields": fields})
        )
    else:
        params = {"query": round_item.query, "limit": str(per_query), "fields": fields}
        url = "https://api.semanticscholar.org/graph/v1/paper/search?" + urlencode(params)
    data = fetch_json(url, timeout)
    candidates: list[PaperCandidate] = []
    items = [data] if exact_doi and data.get("paperId") else data.get("data", [])
    for rank, item in enumerate(items, start=1):
        external_ids = item.get("externalIds") or {}
        open_access = item.get("openAccessPdf") or {}
        year = str(item.get("year") or "")
        cited_by = item.get("citationCount")
        candidates.append(
            PaperCandidate(
                provider="semantic_scholar",
                round_index=round_item.index,
                bucket=round_item.bucket,
                query=round_item.query,
                provider_rank=rank,
                title=first_text(item.get("title")),
                year=year,
                authors=[first_text(author.get("name")) for author in item.get("authors", [])[:6] if first_text(author.get("name"))],
                venue=first_text(item.get("venue")),
                doi=normalize_doi(external_ids.get("DOI")),
                url=first_text(item.get("url")),
                pdf_url=first_text(open_access.get("url")),
                cited_by_count=int(cited_by) if isinstance(cited_by, int) else None,
                abstract=first_text(item.get("abstract"))[:1200],
                candidate_role=candidate_role(round_item.bucket),
                evidence_type=evidence_type_for_provider("semantic_scholar"),
                source_type="scholarly",
                retrieval_score=score_candidate(rank, cited_by if isinstance(cited_by, int) else None, year, bool(item.get("url"))),
            )
        )
    return candidates


def github_readme_excerpt(full_name: str, timeout: int) -> str:
    if "/" not in full_name:
        return ""
    url = f"https://api.github.com/repos/{full_name}/readme"
    try:
        payload = fetch_json(url, timeout)
    except RuntimeError:
        return ""
    content = first_text(payload.get("content"))
    if payload.get("encoding") == "base64" and content:
        try:
            return base64.b64decode(content).decode("utf-8", errors="replace")[:1200]
        except Exception:
            return ""
    return ""


def compact_provider_query(query: str, max_chars: int = 220, max_terms: int = 14) -> str:
    query = re.sub(r"[^\w\s_.:/+-]+", " ", query)
    stopwords = {
        "the", "and", "for", "with", "from", "that", "this", "what", "which", "under",
        "after", "before", "give", "idea", "directly", "target", "evidence", "specific",
        "enough", "transfer", "design", "details", "likely", "break", "checks", "keeps",
    }
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_./+-]{2,}|\d+[A-Za-z0-9_./+-]*", query)
    kept: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        key = token.casefold().strip("._-/+")
        if not key or key in stopwords or len(key) < 3:
            continue
        if key in seen:
            continue
        seen.add(key)
        kept.append(token)
        if len(kept) >= max_terms:
            break
    return " ".join(kept)[:max_chars].strip()


def github_query(query: str) -> str:
    lower = query.lower()
    language = "" if "language:" in lower else " language:Python"
    if "github" in lower or "repository" in lower or "implementation" in lower or "docs" in lower:
        base = compact_provider_query(query, max_chars=220 - len(language), max_terms=10)
    else:
        base = compact_provider_query(query, max_chars=220 - len(language), max_terms=10)
    if len(base.split()) == 1 and "language:" not in lower:
        language = ""
    if len(base.split()) > 1 and not re.search(
        r"transformer|nanogpt|language model|optimizer|attention", base, re.I
    ):
        base = f"transformer training {base}".strip()
    return (base + language)[:256]


def search_github(round_item: SearchRound, per_query: int, timeout: int) -> list[PaperCandidate]:
    params = {
        "q": github_query(round_item.query),
        "sort": "stars",
        "order": "desc",
        "per_page": str(per_query),
    }
    url = "https://api.github.com/search/repositories?" + urlencode(params)
    data = fetch_json(url, timeout)
    candidates: list[PaperCandidate] = []
    for rank, item in enumerate(data.get("items", []), start=1):
        full_name = first_text(item.get("full_name")) or first_text(item.get("name"))
        readme = github_readme_excerpt(full_name, timeout)
        stars = item.get("stargazers_count")
        year = first_text(item.get("pushed_at"))[:4] or first_text(item.get("updated_at"))[:4]
        description = " ".join([first_text(item.get("description")), readme]).strip()[:1200]
        retrieval_score = score_candidate(rank, stars if isinstance(stars, int) else None, year, bool(item.get("html_url")))
        candidates.append(
            PaperCandidate(
                provider="github",
                round_index=round_item.index,
                bucket=round_item.bucket,
                query=round_item.query,
                provider_rank=rank,
                title=full_name,
                year=year,
                authors=[first_text((item.get("owner") or {}).get("login"))],
                venue="GitHub repository",
                doi="",
                url=first_text(item.get("html_url")),
                pdf_url="",
                cited_by_count=None,
                abstract=description,
                candidate_role="implementation-candidate",
                evidence_type=evidence_type_for_provider("github"),
                source_type="implementation",
                retrieval_score=retrieval_score,
            )
        )
    return candidates


def dedupe_candidates(candidates: list[PaperCandidate]) -> list[PaperCandidate]:
    best_by_key: dict[str, PaperCandidate] = {}
    for candidate in candidates:
        key = candidate.doi or re.sub(r"\W+", " ", candidate.title.lower()).strip()
        if not key:
            key = f"{candidate.provider}:{candidate.round_index}:{candidate.provider_rank}"
        previous = best_by_key.get(key)
        if previous is None or candidate.retrieval_score > previous.retrieval_score:
            best_by_key[key] = candidate
    return sorted(best_by_key.values(), key=lambda item: (-item.retrieval_score, item.round_index, item.provider_rank))


def render_markdown(rounds: list[SearchRound], candidates: list[PaperCandidate], provider: str) -> str:
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    lines = [
        "# Retrieval Candidates",
        "",
        f"Generated: `{generated}`",
        f"Provider: `{provider}`",
        "",
        "These are untriaged retrieval candidates, not retained papers.",
        "Promote only after relevance triage and, for important papers, full-text parsing.",
        "",
        "## Rounds Run",
        "",
    ]
    for round_item in rounds:
        lines.extend(
            [
                f"- Round {round_item.index}: `{round_item.query}`",
                f"  - Bucket: {round_item.bucket or '<missing>'}",
            ]
        )
    lines.extend(["", "## Top Candidates", ""])
    if not candidates:
        lines.append("- <no candidates returned>")
    for index, candidate in enumerate(candidates, start=1):
        authors = ", ".join(candidate.authors[:4]) if candidate.authors else "<unknown authors>"
        title = candidate.title or "<untitled>"
        lines.extend(
            [
                f"### {index}. {title}",
                "",
                f"- Role hint: `{candidate.candidate_role}`",
                f"- Year / venue: {candidate.year or '<unknown>'} / {candidate.venue or '<unknown>'}",
                f"- Authors: {authors}",
                f"- DOI: {candidate.doi or '<none>'}",
                f"- URL: {candidate.url or '<none>'}",
                f"- PDF URL: {candidate.pdf_url or '<none>'}",
                f"- Source: `{candidate.provider}` round {candidate.round_index}, rank {candidate.provider_rank}",
                f"- Evidence type: `{candidate.evidence_type}`",
                f"- Source type: `{candidate.source_type}`",
                f"- Query: `{candidate.query}`",
                f"- Retrieval score: `{candidate.retrieval_score}`",
                f"- Task relevance score: `{candidate.task_relevance_score}`",
                f"- Task relevance terms: `{', '.join(candidate.task_relevance_terms or []) or '<none>'}`",
                f"- Citation count signal: {candidate.cited_by_count if candidate.cited_by_count is not None else '<unknown>'}",
                "- Triage decision: `retain|watchlist|reject|unreviewed`",
                "- Triage note: <why>",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_search_log(rounds: list[SearchRound], candidates: list[PaperCandidate], provider: str, errors: list[str]) -> str:
    by_round: dict[int, list[PaperCandidate]] = {}
    for candidate in candidates:
        by_round.setdefault(candidate.round_index, []).append(candidate)
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    lines = ["# Search Log", "", f"Generated: `{generated}`", f"Provider: `{provider}`", ""]
    for round_item in rounds:
        round_candidates = by_round.get(round_item.index, [])
        top_titles = "; ".join(candidate.title for candidate in round_candidates[:3] if candidate.title)
        quality = "not_run" if provider == "dry-run" else ("too-thin" if not round_candidates else "needs-triage")
        lines.extend(
            [
                f"## Round {round_item.index}",
                "",
                f"- Bucket: {round_item.bucket or '<missing>'}",
                f"- Query: `{round_item.query}`",
                f"- Quality: `{quality}`",
                f"- Result summary: {len(round_candidates)} unique candidates. {top_titles or '<none>'}",
                "- Change for next round: <fill after triage>",
                "- Why changed: <fill after triage>",
                "- Relevance improved: `unknown`",
                "",
            ]
        )
    if errors:
        lines.extend(["## Retrieval Errors", ""])
        for error in errors:
            lines.append(f"- {error}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_quality_report(qualities: list[RetrievalQuality], errors: list[str]) -> str:
    payload = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "summary": {
            "round_count": len(qualities),
            "good_rounds": sum(1 for item in qualities if item.status == "good"),
            "repair_rounds": sum(1 for item in qualities if item.status == "needs_query_repair"),
            "thin_rounds": sum(1 for item in qualities if item.status == "too_thin"),
            "errors": errors,
        },
        "rounds": [asdict(item) for item in qualities],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def repair_query(query: str, bucket: str) -> str:
    query = re.sub(r"\b(task|question|improve|objective|budget|placeholder|fill)\b", " ", query, flags=re.I)
    query = re.sub(r"\s+", " ", query).strip()
    if bucket == "benchmark or dataset":
        suffix = "benchmark dataset validation loss"
    elif bucket == "baseline family":
        suffix = "baseline comparison reference implementation"
    elif bucket == "method family":
        suffix = "method implementation optimizer architecture"
    elif bucket == "contradiction or negative evidence":
        suffix = "failure limitation negative result"
    elif bucket == "recency frontier":
        suffix = "recent latest frontier"
    else:
        suffix = "validation loss benchmark"
    combined = f"{query} {suffix}".strip()
    return re.sub(r"\s+", " ", combined)[:220]


def round_should_repair(quality: RetrievalQuality) -> bool:
    return quality.status in {"needs_query_repair", "too_thin"}


def rerun_repair_rounds(
    rounds: list[SearchRound],
    providers: list[str],
    per_query: int,
    timeout: int,
    mailto: str,
    sleep_seconds: float,
    errors: list[str],
) -> tuple[list[SearchRound], list[PaperCandidate], list[RetrievalQuality]]:
    repaired_rounds: list[SearchRound] = []
    repaired_candidates: list[PaperCandidate] = []
    repaired_quality: list[RetrievalQuality] = []
    if not rounds:
        return repaired_rounds, repaired_candidates, repaired_quality

    for round_item in rounds:
        repaired_query = repair_query(round_item.query, round_item.bucket)
        repaired_round = SearchRound(
            index=round_item.index,
            goal=round_item.goal,
            bucket=round_item.bucket,
            query=repaired_query,
            success_signal=round_item.success_signal,
        )
        repaired_rounds.append(repaired_round)
        round_items: list[PaperCandidate] = []
        for provider in providers:
            try:
                if provider == "openalex":
                    round_items.extend(search_openalex(repaired_round, per_query, timeout, mailto))
                elif provider == "crossref":
                    round_items.extend(search_crossref(repaired_round, per_query, timeout, mailto))
                elif provider == "arxiv":
                    round_items.extend(search_arxiv(repaired_round, per_query, timeout))
                elif provider == "semantic-scholar":
                    round_items.extend(search_semantic_scholar(repaired_round, per_query, timeout))
                elif provider == "github":
                    round_items.extend(search_github(repaired_round, per_query, timeout))
            except Exception as exc:
                errors.append(f"Repair round {round_item.index} {provider}: {exc}")
            time.sleep(max(0.0, sleep_seconds))
        for candidate in round_items:
            candidate.round_index = round_item.index
        repaired_candidates.extend(round_items)
        repaired_quality.append(assess_round(repaired_round, round_items, repair_stage="repaired"))
    return repaired_rounds, repaired_candidates, repaired_quality


def write_jsonl(path: Path, candidates: list[PaperCandidate]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for candidate in candidates:
            handle.write(json.dumps(asdict(candidate), ensure_ascii=False, sort_keys=True) + "\n")


def write_summary(path: Path, rounds: list[SearchRound], candidates: list[PaperCandidate], provider: str, errors: list[str]) -> None:
    evidence_type_counts: dict[str, int] = {}
    source_type_counts: dict[str, int] = {}
    for candidate in candidates:
        evidence_type_counts[candidate.evidence_type] = evidence_type_counts.get(candidate.evidence_type, 0) + 1
        source_type_counts[candidate.source_type] = source_type_counts.get(candidate.source_type, 0) + 1
    summary = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "provider": provider,
        "rounds_requested": len(rounds),
        "unique_candidates": len(candidates),
        "errors": errors,
        "evidence_type_counts": evidence_type_counts,
        "source_type_counts": source_type_counts,
        "top_candidates": [asdict(candidate) for candidate in candidates[:10]],
    }
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument(
        "--provider",
        choices=["openalex", "crossref", "arxiv", "semantic-scholar", "github", "both", "all", "full", "dry-run"],
        default="openalex",
    )
    parser.add_argument("--rounds", type=int, default=6, help="Maximum planned rounds to run.")
    parser.add_argument("--per-query", type=int, default=8, help="Maximum results per query per provider.")
    parser.add_argument("--mailto", default="", help="Optional contact email for polite API usage.")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--sleep", type=float, default=0.2, help="Delay between API calls.")
    parser.add_argument("--repair-low-quality", action="store_true", help="Rerun low-quality rounds once after query repair.")
    parser.add_argument("--min-task-relevance", type=float, default=0.22, help="Discard candidates with weak query/task overlap before deduplication.")
    parser.add_argument("--overwrite-log", action="store_true", help="Replace search_log.md with retrieval log.")
    args = parser.parse_args()

    task_root = args.task_root
    search_plan = task_root / "search_plan.md"
    rounds = parse_search_plan(search_plan)[: max(0, args.rounds)]

    retrieval_dir = task_root / "retrieval"
    retrieval_dir.mkdir(parents=True, exist_ok=True)

    if not rounds:
        if args.provider != "dry-run":
            raise SystemExit(f"No runnable queries found in {search_plan}. Review STORM artifacts or use --provider dry-run to validate outputs.")
        errors: list[str] = []
        write_jsonl(retrieval_dir / "raw_results.jsonl", [])
        (retrieval_dir / "candidates.md").write_text(render_markdown([], [], args.provider), encoding="utf-8")
        write_summary(retrieval_dir / "retrieval_summary.json", [], [], args.provider, errors)
        log_text = render_search_log([], [], args.provider, errors)
        (retrieval_dir / "search_log.generated.md").write_text(log_text, encoding="utf-8")
        if args.overwrite_log:
            (task_root / "search_log.md").write_text(log_text, encoding="utf-8")
        print("Rounds run: 0")
        print("Raw candidates: 0")
        print("Unique candidates: 0")
        print(f"Wrote: {retrieval_dir / 'candidates.md'}")
        return 0

    raw_candidates: list[PaperCandidate] = []
    errors: list[str] = []
    if args.provider == "dry-run":
        providers = []
    elif args.provider == "both":
        providers = ["openalex", "crossref"]
    elif args.provider == "all":
        providers = ["openalex", "crossref", "arxiv", "semantic-scholar"]
    elif args.provider == "full":
        providers = ["openalex", "crossref", "arxiv", "semantic-scholar", "github"]
    else:
        providers = [args.provider]

    for round_item in rounds:
        for provider in providers:
            try:
                if provider == "openalex":
                    raw_candidates.extend(search_openalex(round_item, args.per_query, args.timeout, args.mailto))
                elif provider == "crossref":
                    raw_candidates.extend(search_crossref(round_item, args.per_query, args.timeout, args.mailto))
                elif provider == "arxiv":
                    raw_candidates.extend(search_arxiv(round_item, args.per_query, args.timeout))
                elif provider == "semantic-scholar":
                    raw_candidates.extend(search_semantic_scholar(round_item, args.per_query, args.timeout))
                elif provider == "github":
                    raw_candidates.extend(search_github(round_item, args.per_query, args.timeout))
            except Exception as exc:
                errors.append(f"Round {round_item.index} {provider}: {exc}")
            time.sleep(max(0.0, args.sleep))

    relevant_candidates = apply_task_relevance(raw_candidates, args.min_task_relevance)
    round_candidates: dict[int, list[PaperCandidate]] = {}
    for candidate in relevant_candidates:
        round_candidates.setdefault(candidate.round_index, []).append(candidate)
    quality_report = [assess_round(round_item, round_candidates.get(round_item.index, [])) for round_item in rounds]

    repaired_rounds: list[SearchRound] = []
    repaired_candidates: list[PaperCandidate] = []
    repaired_quality: list[RetrievalQuality] = []
    if args.repair_low_quality:
        low_quality_rounds = [round_item for round_item, quality in zip(rounds, quality_report) if round_should_repair(quality)]
        repaired_rounds, repaired_candidates, repaired_quality = rerun_repair_rounds(
            low_quality_rounds,
            providers,
            args.per_query,
            args.timeout,
            args.mailto,
            args.sleep,
            errors,
        )
        for candidate in repaired_candidates:
            candidate.round_index = candidate.round_index
        raw_candidates.extend(repaired_candidates)
        repaired_candidates = apply_task_relevance(repaired_candidates, args.min_task_relevance)
        if repaired_quality:
            repaired_round_candidates: dict[int, list[PaperCandidate]] = {}
            for candidate in repaired_candidates:
                repaired_round_candidates.setdefault(candidate.round_index, []).append(candidate)
            repaired_quality = [
                assess_round(round_item, repaired_round_candidates.get(round_item.index, []), repair_stage="repaired")
                for round_item in repaired_rounds
            ]
            quality_report.extend(repaired_quality)

    relevant_candidates = apply_task_relevance(raw_candidates, args.min_task_relevance)
    candidates = dedupe_candidates(relevant_candidates)
    write_jsonl(retrieval_dir / "raw_results.unfiltered.jsonl", raw_candidates)
    write_jsonl(retrieval_dir / "raw_results.jsonl", relevant_candidates)
    (retrieval_dir / "candidates.md").write_text(render_markdown(rounds, candidates, args.provider), encoding="utf-8")
    write_summary(retrieval_dir / "retrieval_summary.json", rounds, candidates, args.provider, errors)
    quality_text = render_quality_report(quality_report, errors)
    (retrieval_dir / "retrieval_quality_report.json").write_text(quality_text, encoding="utf-8")
    log_text = render_search_log(rounds, candidates, args.provider, errors)
    (retrieval_dir / "search_log.generated.md").write_text(log_text, encoding="utf-8")
    if args.overwrite_log:
        (task_root / "search_log.md").write_text(log_text, encoding="utf-8")
        (task_root / "retrieval_quality_report.json").write_text(quality_text, encoding="utf-8")

    print(f"Rounds run: {len(rounds)}")
    if repaired_rounds:
        print(f"Repaired rounds: {len(repaired_rounds)}")
    print(f"Raw candidates: {len(raw_candidates)}")
    print(f"Relevant candidates: {len(relevant_candidates)}")
    print(f"Unique candidates: {len(candidates)}")
    print(f"Wrote: {retrieval_dir / 'candidates.md'}")
    print(f"Wrote: {retrieval_dir / 'retrieval_quality_report.json'}")
    if errors:
        print(f"Errors: {len(errors)}", file=sys.stderr)
        if candidates:
            print("Continuing with partial retrieval results; inspect retrieval_summary.json for provider errors.", file=sys.stderr)
            return 0
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
