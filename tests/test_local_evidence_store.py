from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.local_evidence_store import (
    EVIDENCE_QUERY_CONTRACT,
    EVIDENCE_RESULTS_CONTRACT,
    build_local_evidence_store,
    query_local_evidence_store,
    validate_evidence_queries,
    validate_local_evidence_store,
)
from scripts.task_prior_contracts import EVIDENCE_CONTRACT


def _write_source(root: Path) -> tuple[dict[str, object], Path]:
    source = root / "sources" / "S001"
    source.mkdir(parents=True)
    text = (
        "# Findings\n"
        "Residual gradients have strongly unequal scales in the early phase.\n"
        "The imbalance weakens after convergence.\n"
    )
    parsed = source / "parsed.md"
    parsed.write_text(text, encoding="utf-8")
    source_record = {
        "source_id": "S001",
        "status": "retained",
        "acquisition_kind": "paper",
        "parsed_artifact": "parsed.md",
        "title": "Residual scaling study",
        "url": "https://example.test/paper",
    }
    (source / "source.json").write_text(json.dumps(source_record) + "\n", encoding="utf-8")
    snapshot = {
        "contract_version": EVIDENCE_CONTRACT,
        "sources": [
            {
                "source_id": "S001",
                "status": "retained",
                "acquisition_kind": "paper",
                "artifact": "parsed.md",
                "sha256": hashlib.sha256(parsed.read_bytes()).hexdigest(),
            }
        ],
        "evidence": [
            {
                "evidence_id": "E001",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "Residual gradients have unequal scales.",
                "quote": "Residual gradients have strongly unequal scales in the early phase.",
                "locator": {"artifact": "parsed.md"},
                "task_relation": "The task uses residual gradients.",
                "route_implication": "The behavior may be measurable.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": "high",
            }
        ],
    }
    return snapshot, parsed


def _queries() -> dict[str, object]:
    return {
        "contract_version": EVIDENCE_QUERY_CONTRACT,
        "task_id": "fixture-task",
        "round": 1,
        "store_available": True,
        "queries": [
            {
                "query_id": "Q001",
                "query": "residual gradient scale imbalance",
                "purpose": "Check whether unequal residual scales are documented.",
            }
        ],
    }


def test_store_catalog_is_frozen_and_query_returns_citable_excerpt(tmp_path: Path) -> None:
    snapshot, _ = _write_source(tmp_path)
    store = build_local_evidence_store(tmp_path, snapshot)

    assert store["document_count"] == 1
    assert store["documents"][0]["path"] == "sources/S001/parsed.md"
    assert validate_local_evidence_store(store, root=tmp_path) == []

    results = query_local_evidence_store(
        tmp_path,
        store,
        _queries(),
        task_id="fixture-task",
        round_index=1,
        top_k=3,
    )
    assert results["contract_version"] == EVIDENCE_RESULTS_CONTRACT
    hit = results["results"][0]["hits"][0]
    assert hit["document_id"] == "D00001"
    assert hit["source_id"] == "S001"
    assert hit["path"] == "sources/S001/parsed.md"
    assert hit["locator"].startswith("lines ")
    assert "unequal scales" in hit["content"]


def test_store_detects_source_mutation_after_freeze(tmp_path: Path) -> None:
    snapshot, parsed = _write_source(tmp_path)
    store = build_local_evidence_store(tmp_path, snapshot)
    parsed.write_text("changed after freeze\n", encoding="utf-8")

    errors = validate_local_evidence_store(store, root=tmp_path)
    assert any("content hash mismatch" in error for error in errors)


def test_repository_store_keeps_go_and_tex_evidence_documents(tmp_path: Path) -> None:
    source = tmp_path / "sources" / "S001"
    repo = source / "repo"
    repo.mkdir(parents=True)
    documents = {
        "engine/effectivefield.go": "func addThermalField() {}\n",
        "manual/theory.tex": "Thermal and applied fields are additive.\n",
    }
    inventory_rows = []
    for relative, content in documents.items():
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        inventory_rows.append(
            {
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    (source / "repo_inventory.json").write_text(
        json.dumps({"files": inventory_rows}) + "\n", encoding="utf-8"
    )
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": "S001",
                "status": "retained",
                "acquisition_kind": "repository",
                "parsed_artifact": "repo_inventory.json",
                "title": "Magnetic simulator",
                "url": "https://example.test/repo",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    snapshot = {
        "contract_version": EVIDENCE_CONTRACT,
        "sources": [
            {
                "source_id": "S001",
                "status": "retained",
                "acquisition_kind": "repository",
                "artifact": "repo",
                "sha256": "a" * 64,
            }
        ],
        "evidence": [
            {
                "evidence_id": f"E{index:03d}",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "Repository source is queryable.",
                "quote": content.strip(),
                "locator": {"artifact": f"repo/{relative}"},
                "task_relation": "The task uses source-grounded field structure.",
                "route_implication": "The source describes a field structure.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": "high",
            }
            for index, (relative, content) in enumerate(documents.items(), start=1)
        ],
    }

    store = build_local_evidence_store(tmp_path, snapshot)

    assert {row["path"] for row in store["documents"]} == {
        "sources/S001/repo/engine/effectivefield.go",
        "sources/S001/repo/manual/theory.tex",
    }


def test_query_contract_keeps_native_without_external_queries() -> None:
    native = {
        "contract_version": EVIDENCE_QUERY_CONTRACT,
        "task_id": "fixture-task",
        "round": 1,
        "store_available": False,
        "queries": [],
    }
    assert validate_evidence_queries(
        native,
        task_id="fixture-task",
        round_index=1,
        store_available=False,
    ) == []

    broken = _queries()
    broken["queries"] = []
    assert "require 1 to 3" in "; ".join(
        validate_evidence_queries(
            broken,
            task_id="fixture-task",
            round_index=1,
            store_available=True,
        )
    )


def test_query_rejects_invalid_top_k(tmp_path: Path) -> None:
    snapshot, _ = _write_source(tmp_path)
    store = build_local_evidence_store(tmp_path, snapshot)
    with pytest.raises(ValueError, match="top_k"):
        query_local_evidence_store(
            tmp_path,
            store,
            _queries(),
            task_id="fixture-task",
            round_index=1,
            top_k=0,
        )
