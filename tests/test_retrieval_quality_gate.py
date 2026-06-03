#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "evaluate_retrieval_quality_gate.py"
CLI = ROOT / "egab.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def write_task_context(task_root: Path) -> None:
    write_json(
        task_root / "task_context.json",
        {
            "task_objective": "Improve transformer validation loss under a fixed budget.",
            "benchmark": "nanoGPT fixed-budget validation bpb",
            "metric": "validation bpb, lower is better",
            "search_implications": {
                "methods_to_search": ["attention", "optimizer", "batch schedule"],
                "implementation_sources_to_search": ["GitHub", "official docs"],
            },
        },
    )


def write_strong_retrieval(task_root: Path) -> None:
    write_task_context(task_root)
    write_jsonl(
        task_root / "retrieval" / "raw_results.jsonl",
        [
            {
                "provider": "semantic-scholar",
                "source_type": "scholarly",
                "bucket": "method family",
                "title": "Grouped-query attention for transformer language model training",
                "abstract": "Transformer attention and KV sharing can reduce inference and training cost.",
                "query": "transformer validation loss attention kv sharing fixed budget",
                "task_relevance_score": 0.88,
                "url": "https://example.org/paper",
            },
            {
                "provider": "github",
                "source_type": "implementation",
                "bucket": "implementation repos",
                "title": "nanoGPT training recipes",
                "abstract": "GitHub implementation with optimizer, schedule, and validation loss examples.",
                "query": "nanogpt github optimizer schedule validation loss",
                "task_relevance_score": 0.76,
                "url": "https://github.com/example/nanogpt-recipes",
            },
            {
                "provider": "openalex",
                "source_type": "scholarly",
                "bucket": "contradiction or negative evidence",
                "title": "Failure modes in small language model optimization",
                "abstract": "Reports instability, OOM, and negative results for aggressive architecture changes.",
                "query": "transformer training failure negative result OOM",
                "task_relevance_score": 0.72,
                "url": "https://example.org/failure-paper",
            },
        ],
    )
    write_json(
        task_root / "retrieval" / "retrieval_quality_report.json",
        {
            "summary": {"round_count": 3, "good_rounds": 3, "repair_rounds": 0, "thin_rounds": 0, "errors": []},
            "rounds": [
                {"round_index": 1, "bucket": "method family", "status": "good", "candidate_count": 1},
                {"round_index": 2, "bucket": "implementation repos", "status": "good", "candidate_count": 1},
                {"round_index": 3, "bucket": "contradiction or negative evidence", "status": "good", "candidate_count": 1},
            ],
        },
    )
    write_json(
        task_root / "retrieval" / "nonpaper_sources" / "nonpaper_sources.json",
        {
            "records": [
                {
                    "source_type": "official_docs",
                    "title": "PyTorch compile documentation",
                    "summary_excerpt": "Official implementation documentation for training performance.",
                    "url": "https://pytorch.org/docs/stable/",
                }
            ]
        },
    )


def write_weak_retrieval(task_root: Path) -> None:
    write_task_context(task_root)
    write_jsonl(
        task_root / "retrieval" / "raw_results.jsonl",
        [
            {
                "provider": "openalex",
                "source_type": "scholarly",
                "bucket": "method family",
                "title": "Unrelated protein robotics benchmark",
                "abstract": "Protein robotics benchmark unrelated to transformer validation loss.",
                "query": "task improve objective budget placeholder",
                "task_relevance_score": 0.05,
                "url": "https://example.org/unrelated",
            }
        ],
    )
    write_json(
        task_root / "retrieval" / "retrieval_quality_report.json",
        {
            "summary": {"round_count": 2, "good_rounds": 0, "repair_rounds": 1, "thin_rounds": 1, "errors": []},
            "rounds": [
                {"round_index": 1, "bucket": "method family", "status": "needs_query_repair", "candidate_count": 1},
                {"round_index": 2, "bucket": "implementation repos", "status": "too_thin", "candidate_count": 0},
            ],
        },
    )


def test_retrieval_quality_gate_accepts_diverse_relevant_sources(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_strong_retrieval(task_root)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(task_root)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["passed"] is True
    assert payload["score"] >= 0.85
    assert payload["checks"]["multi_source_coverage"] is True
    assert payload["checks"]["implementation_coverage"] is True
    assert payload["checks"]["negative_or_failure_coverage"] is True
    assert payload["missing_checks"] == []


def test_retrieval_quality_gate_rejects_thin_single_source_retrieval(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_weak_retrieval(task_root)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(task_root), "--pass-threshold", "0.75"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert payload["passed"] is False
    assert "good_rounds" in payload["missing_checks"]
    assert "multi_source_coverage" in payload["missing_checks"]
    assert "implementation_coverage" in payload["missing_checks"]
    assert "negative_or_failure_coverage" in payload["missing_checks"]
    assert "task_relevance" in payload["missing_checks"]


def test_cli_retrieval_quality_forwards_to_gate(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_strong_retrieval(task_root)

    result = subprocess.run(
        [sys.executable, str(CLI), "retrieval-quality", str(task_root)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["passed"] is True


def test_retrieval_quality_uses_missing_check_registry_for_repair_template_keys(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_weak_retrieval(task_root)
    registry_path = tmp_path / "missing_check_registry.json"
    registry_path.write_text(
        json.dumps({"recommended_repair_template_keys": ["task_relevance"]}, ensure_ascii=False),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(task_root),
            "--pass-threshold",
            "0.75",
            "--missing-check-registry",
            str(registry_path),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["missing_check_registry_path"] == str(registry_path.resolve())
    assert "task_relevance" in payload["repair_template_missing_checks"]
    assert "multi_source_coverage" not in payload["repair_template_missing_checks"]
    assert "multi_source_coverage" in payload["missing_checks"]
