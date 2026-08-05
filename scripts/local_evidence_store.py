#!/usr/bin/env python3
"""Build and query a frozen task-local corpus without executing source content."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import (
    atomic_write_json,
    evidence_snapshot_sha256,
    validate_evidence_snapshot,
)


EVIDENCE_STORE_CONTRACT = "egab.local_evidence_store.v1"
EVIDENCE_QUERY_CONTRACT = "egab.evidence_queries.v1"
EVIDENCE_RESULTS_CONTRACT = "egab.evidence_retrieval_results.v1"
MAX_TEXT_DOCUMENT_BYTES = 512_000
MAX_DOCUMENTS = 2_000
TEXT_SUFFIXES = {
    ".c",
    ".cc",
    ".cfg",
    ".cpp",
    ".csv",
    ".go",
    ".h",
    ".hpp",
    ".ini",
    ".java",
    ".json",
    ".md",
    ".py",
    ".r",
    ".rst",
    ".sh",
    ".toml",
    ".tex",
    ".tsv",
    ".txt",
    ".yaml",
    ".yml",
}
TOKEN = re.compile(r"[A-Za-z0-9_]+|[\u3400-\u9fff]")


def _safe_relative(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe evidence-store path: {value}")
    return path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _is_text(path: Path) -> bool:
    if path.suffix.lower() not in TEXT_SUFFIXES or path.stat().st_size > MAX_TEXT_DOCUMENT_BYTES:
        return False
    sample = path.read_bytes()[:8192]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _declared_documents(root: Path, source_id: str, source: dict[str, Any]) -> Iterable[Path]:
    source_root = root / "sources" / source_id
    parsed = source.get("parsed_artifact")
    if isinstance(parsed, str) and parsed and parsed != "repo_inventory.json":
        path = source_root.joinpath(*_safe_relative(parsed).parts)
        if path.is_file() and _is_text(path):
            yield path
        return
    inventory_path = source_root / "repo_inventory.json"
    if inventory_path.is_file():
        inventory = _load_json(inventory_path)
        rows = inventory.get("files", [])
        if not isinstance(rows, list):
            raise ValueError(f"repository inventory files must be a list: {source_id}")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("path"), str):
                continue
            relative = _safe_relative(str(row["path"]))
            path = source_root / "repo" / Path(*relative.parts)
            if path.is_file() and _is_text(path):
                yield path


def build_local_evidence_store(
    root: Path, evidence_snapshot: dict[str, object]
) -> dict[str, object]:
    """Build a deterministic catalog over retained local text snapshots."""
    root = root.expanduser().resolve()
    errors = validate_evidence_snapshot(evidence_snapshot)
    if errors:
        raise ValueError("; ".join(errors))
    source_rows = evidence_snapshot.get("sources")
    evidence_rows = evidence_snapshot.get("evidence")
    assert isinstance(source_rows, list) and isinstance(evidence_rows, list)
    evidence_by_source: dict[str, list[str]] = {}
    for row in evidence_rows:
        if isinstance(row, dict):
            evidence_by_source.setdefault(str(row["source_id"]), []).append(
                str(row["evidence_id"])
            )

    sources: list[dict[str, object]] = []
    documents: list[dict[str, object]] = []
    seen_paths: set[str] = set()
    for source_row in sorted(source_rows, key=lambda value: str(value.get("source_id", ""))):
        if not isinstance(source_row, dict):
            raise ValueError("evidence source row must be an object")
        source_id = str(source_row.get("source_id") or "")
        source_root = root / "sources" / source_id
        source_record_path = source_root / "source.json"
        source_record = _load_json(source_record_path) if source_record_path.is_file() else {}
        combined = {**source_row, **source_record}
        if combined.get("status") not in {None, "retained"}:
            continue
        sources.append(
            {
                "source_id": source_id,
                "acquisition_kind": str(combined.get("acquisition_kind") or "unknown"),
                "title": str(combined.get("title") or ""),
                "url": str(combined.get("url") or combined.get("landing_page_url") or ""),
                "evidence_ids": sorted(evidence_by_source.get(source_id, [])),
            }
        )
        declared = list(_declared_documents(root, source_id, combined))
        if not declared:
            for evidence in evidence_rows:
                if not isinstance(evidence, dict) or str(evidence.get("source_id")) != source_id:
                    continue
                locator = evidence.get("locator")
                artifact = locator.get("artifact") if isinstance(locator, dict) else None
                if not isinstance(artifact, str) or not artifact:
                    continue
                path = source_root.joinpath(*_safe_relative(artifact).parts)
                if path.is_file() and _is_text(path):
                    declared.append(path)
        for path in sorted(set(declared), key=lambda value: value.relative_to(root).as_posix()):
            relative = path.relative_to(root).as_posix()
            if relative in seen_paths:
                continue
            seen_paths.add(relative)
            documents.append(
                {
                    "document_id": f"D{len(documents) + 1:05d}",
                    "source_id": source_id,
                    "path": relative,
                    "sha256": _sha256(path),
                    "bytes": path.stat().st_size,
                }
            )
            if len(documents) > MAX_DOCUMENTS:
                raise ValueError("local evidence store exceeds the document limit")
    if not documents:
        raise ValueError("local evidence store contains no queryable text documents")
    store: dict[str, object] = {
        "contract_version": EVIDENCE_STORE_CONTRACT,
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        "source_count": len(sources),
        "document_count": len(documents),
        "sources": sources,
        "documents": documents,
    }
    validation = validate_local_evidence_store(store, root=root)
    if validation:
        raise ValueError("; ".join(validation))
    return store


def validate_local_evidence_store(
    payload: object, *, root: Path | None = None
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != EVIDENCE_STORE_CONTRACT:
        return ["invalid local evidence store contract"]
    errors: list[str] = []
    expected = {
        "contract_version",
        "evidence_snapshot_sha256",
        "source_count",
        "document_count",
        "sources",
        "documents",
    }
    if set(payload) != expected:
        errors.append("local evidence store root fields do not match the contract")
    sources = payload.get("sources")
    documents = payload.get("documents")
    if not isinstance(sources, list) or payload.get("source_count") != len(sources):
        errors.append("local evidence store source count is invalid")
        sources = []
    if not isinstance(documents, list) or payload.get("document_count") != len(documents):
        errors.append("local evidence store document count is invalid")
        documents = []
    source_ids = {
        str(row.get("source_id")) for row in sources if isinstance(row, dict)
    }
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    base = root.expanduser().resolve() if root is not None else None
    for row in documents:
        if not isinstance(row, dict) or set(row) != {
            "document_id",
            "source_id",
            "path",
            "sha256",
            "bytes",
        }:
            errors.append("local evidence document fields do not match the contract")
            continue
        document_id = str(row.get("document_id") or "")
        relative = str(row.get("path") or "")
        if not document_id or document_id in seen_ids:
            errors.append(f"duplicate or missing evidence document ID {document_id}")
        seen_ids.add(document_id)
        if str(row.get("source_id")) not in source_ids:
            errors.append(f"document {document_id} has unresolved source")
        try:
            safe = _safe_relative(relative)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if relative in seen_paths:
            errors.append(f"duplicate evidence document path {relative}")
        seen_paths.add(relative)
        digest = row.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            errors.append(f"document {document_id} has invalid sha256")
        if not isinstance(row.get("bytes"), int) or isinstance(row.get("bytes"), bool) or int(row["bytes"]) < 0:
            errors.append(f"document {document_id} has invalid byte count")
        if base is not None:
            path = base.joinpath(*safe.parts).resolve()
            if not path.is_relative_to(base) or not path.is_file():
                errors.append(f"document {document_id} is missing")
            elif _sha256(path) != digest or path.stat().st_size != row.get("bytes"):
                errors.append(f"document {document_id} content hash mismatch")
    return errors


def validate_evidence_queries(
    payload: object, *, task_id: str, round_index: int, store_available: bool
) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != EVIDENCE_QUERY_CONTRACT:
        return ["invalid evidence query contract"]
    errors: list[str] = []
    if set(payload) != {
        "contract_version",
        "task_id",
        "round",
        "store_available",
        "queries",
    }:
        errors.append("evidence query root fields do not match the contract")
    if payload.get("task_id") != task_id or payload.get("round") != round_index:
        errors.append("evidence query task or round mismatch")
    if payload.get("store_available") is not store_available:
        errors.append("evidence query store availability mismatch")
    rows = payload.get("queries")
    if not isinstance(rows, list):
        return [*errors, "evidence queries must be a list"]
    if store_available and not 1 <= len(rows) <= 3:
        errors.append("retrieval arms require 1 to 3 evidence queries")
    if not store_available and rows:
        errors.append("native arm must not issue evidence-store queries")
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"query_id", "query", "purpose"}:
            errors.append("evidence query fields do not match the contract")
            continue
        query_id = str(row.get("query_id") or "")
        if not query_id or query_id in seen:
            errors.append(f"duplicate or missing query ID {query_id}")
        seen.add(query_id)
        for field in ("query", "purpose"):
            if not isinstance(row.get(field), str) or not str(row[field]).strip():
                errors.append(f"evidence query {query_id} {field} must be non-empty")
    return errors


def _tokens(text: str) -> list[str]:
    return [value.lower() for value in TOKEN.findall(text)]


def _chunks(path: Path, *, maximum_chars: int = 2_400) -> list[tuple[int, int, str]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    chunks: list[tuple[int, int, str]] = []
    start = 0
    while start < len(lines):
        end = start
        size = 0
        while end < len(lines):
            added = len(lines[end]) + 1
            if end > start and size + added > maximum_chars:
                break
            size += added
            end += 1
        content = "\n".join(lines[start:end]).strip()
        if content:
            chunks.append((start + 1, end, content))
        if end >= len(lines):
            break
        start = max(start + 1, end - 3)
    return chunks


def query_local_evidence_store(
    root: Path,
    store: dict[str, object],
    queries: dict[str, object],
    *,
    task_id: str,
    round_index: int,
    top_k: int = 5,
) -> dict[str, object]:
    """Run deterministic lexical retrieval and return source-grounded excerpts."""
    root = root.expanduser().resolve()
    store_errors = validate_local_evidence_store(store, root=root)
    query_errors = validate_evidence_queries(
        queries,
        task_id=task_id,
        round_index=round_index,
        store_available=True,
    )
    if store_errors or query_errors:
        raise ValueError("; ".join([*store_errors, *query_errors]))
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
        raise ValueError("top_k must be an integer in [1, 10]")
    document_rows = store.get("documents")
    assert isinstance(document_rows, list)
    corpus: list[dict[str, object]] = []
    for document in document_rows:
        assert isinstance(document, dict)
        relative = _safe_relative(str(document["path"]))
        path = root.joinpath(*relative.parts)
        for start, end, content in _chunks(path):
            tokens = _tokens(content)
            if tokens:
                corpus.append(
                    {
                        "document": document,
                        "line_start": start,
                        "line_end": end,
                        "content": content,
                        "tokens": tokens,
                    }
                )
    document_frequency: Counter[str] = Counter()
    for chunk in corpus:
        document_frequency.update(set(chunk["tokens"]))
    corpus_size = max(1, len(corpus))
    result_rows: list[dict[str, object]] = []
    seen_excerpt_hashes: set[str] = set()
    query_rows = queries.get("queries")
    assert isinstance(query_rows, list)
    for query in query_rows:
        assert isinstance(query, dict)
        query_text = str(query["query"])
        query_tokens = _tokens(query_text)
        scores: list[tuple[float, dict[str, object]]] = []
        for chunk in corpus:
            frequencies = Counter(chunk["tokens"])
            score = 0.0
            for token in query_tokens:
                if frequencies[token] == 0:
                    continue
                inverse_frequency = math.log(
                    1.0 + (corpus_size - document_frequency[token] + 0.5)
                    / (document_frequency[token] + 0.5)
                )
                score += inverse_frequency * (1.0 + math.log(frequencies[token]))
            if query_text.lower() in str(chunk["content"]).lower():
                score += 2.0
            if score > 0.0:
                scores.append((score, chunk))
        scores.sort(
            key=lambda item: (
                -item[0],
                str(item[1]["document"]["document_id"]),
                int(item[1]["line_start"]),
            )
        )
        hits: list[dict[str, object]] = []
        for score, chunk in scores:
            document = chunk["document"]
            assert isinstance(document, dict)
            content = str(chunk["content"])
            excerpt_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if excerpt_sha256 in seen_excerpt_hashes:
                continue
            seen_excerpt_hashes.add(excerpt_sha256)
            hits.append(
                {
                    "rank": len(hits) + 1,
                    "score": round(score, 8),
                    "document_id": document["document_id"],
                    "source_id": document["source_id"],
                    "path": document["path"],
                    "locator": f"lines {chunk['line_start']}-{chunk['line_end']}",
                    "excerpt_sha256": excerpt_sha256,
                    "content": content,
                }
            )
            if len(hits) == top_k:
                break
        result_rows.append(
            {
                "query_id": query["query_id"],
                "query": query_text,
                "purpose": query["purpose"],
                "hits": hits,
            }
        )
    return {
        "contract_version": EVIDENCE_RESULTS_CONTRACT,
        "task_id": task_id,
        "round": round_index,
        "store_sha256": canonical_sha256(store),
        "top_k": top_k,
        "results": result_rows,
    }


def empty_retrieval_results(*, task_id: str, round_index: int) -> dict[str, object]:
    return {
        "contract_version": EVIDENCE_RESULTS_CONTRACT,
        "task_id": task_id,
        "round": round_index,
        "store_sha256": None,
        "top_k": 0,
        "results": [],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--queries", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--round", required=True, type=int)
    parser.add_argument("--top-k", type=int, default=5)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    store = _load_json(args.store)
    queries = _load_json(args.queries)
    results = query_local_evidence_store(
        args.root,
        store,
        queries,
        task_id=args.task_id,
        round_index=args.round,
        top_k=args.top_k,
    )
    atomic_write_json(args.output, results)
    print(json.dumps({"status": "ok", "result_count": len(results["results"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
