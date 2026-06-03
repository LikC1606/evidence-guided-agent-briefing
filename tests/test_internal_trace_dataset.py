#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "extract_internal_trace_dataset.py"
EVAL_SCRIPT = ROOT / "scripts" / "evaluate_internal_trace_quality.py"
REPLAY_SCRIPT = ROOT / "scripts" / "replay_trace_brief_compiler.py"
CLI = ROOT / "egab.py"


def write_trace(root: Path, name: str, *, reviewed_name: str = "revised_memo.md") -> Path:
    trace = root / name
    trace.mkdir(parents=True)
    (trace / "memo_for_review.md").write_text(
        "# Memo\n\nTask: improve benchmark.\n\nClaim boundary: route priority only.\n",
        encoding="utf-8",
    )
    (trace / reviewed_name).write_text(
        "# Revised Memo\n\nPreserve route constraints and cite E1.\n\nClaim boundary: route priority only.\n",
        encoding="utf-8",
    )
    (trace / "agent_brief.md").write_text(
        "# Agent Brief\n\nUse evidence-backed routes only.\n\nEvidence IDs: E1\n\nClaim boundary: route priority only.\n",
        encoding="utf-8",
    )
    (trace / "evidence_registry.json").write_text(
        json.dumps(
            [
                {"evidence_id": "E1", "source": "local_artifact", "title": "Benchmark contract"},
                {"evidence_id": "E2", "source": "arxiv", "title": "Route evidence"},
            ],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (trace / "coverage_report.json").write_text(
        json.dumps({"bucket_counts": {"benchmark_documentation": 1}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return trace


def test_extract_internal_trace_dataset_writes_jsonl_and_manifest(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    output_dir = tmp_path / "dataset"
    write_trace(source_root, "trace_a")
    write_trace(source_root, "trace_b", reviewed_name="reviewed_memo_v2.md")

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--source-root",
            str(source_root),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["trace_count"] == 2
    jsonl_path = output_dir / "internal_traces.jsonl"
    manifest_path = output_dir / "internal_traces_manifest.json"
    assert jsonl_path.is_file()
    assert manifest_path.is_file()
    rows = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines()]
    assert {row["trace_id"] for row in rows} == {"trace_a", "trace_b"}
    assert all(row["contract_version"] == "egab.internal_trace.v1" for row in rows)
    assert all(row["artifact_presence"]["memo_for_review"] for row in rows)
    assert all(row["artifact_presence"]["reviewed_memo"] for row in rows)
    assert all(row["artifact_presence"]["agent_brief"] for row in rows)
    assert rows[0]["evidence_count"] == 2
    assert rows[0]["registry_evidence_ids"] == ["E1", "E2"]
    assert rows[0]["texts"]["reviewed_memo"].startswith("# Revised Memo")
    assert rows[0]["texts"]["agent_brief"].startswith("# Agent Brief")
    assert "memo_to_brief_regression" in rows[0]["recommended_uses"]


def test_cli_traces_forwards_to_internal_trace_extractor(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    output_dir = tmp_path / "dataset"
    write_trace(source_root, "trace_a")

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "traces",
            "--source-root",
            str(source_root),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["trace_count"] == 1
    assert (output_dir / "internal_traces.jsonl").is_file()


def test_evaluate_internal_trace_quality_scores_constraints_and_evidence(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    output_dir = tmp_path / "dataset"
    report_dir = tmp_path / "quality"
    write_trace(source_root, "trace_a")
    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--source-root",
            str(source_root),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    result = subprocess.run(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--traces-jsonl",
            str(output_dir / "internal_traces.jsonl"),
            "--output-dir",
            str(report_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["trace_count"] == 1
    assert payload["pass_count"] == 1
    report = json.loads((report_dir / "trace_quality_report.json").read_text(encoding="utf-8"))
    row = report["traces"][0]
    assert row["score"] == 1.0
    assert row["checks"]["reviewed_memo_present"] is True
    assert row["checks"]["brief_present"] is True
    assert row["checks"]["evidence_id_preserved"] is True
    assert row["checks"]["claim_boundary_preserved"] is True


def test_evaluate_internal_trace_quality_accepts_equivalent_claim_boundaries(tmp_path: Path) -> None:
    traces_jsonl = tmp_path / "internal_traces.jsonl"
    output_dir = tmp_path / "quality"
    rows = [
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "route_selection_only",
            "content_hash": "h1",
            "texts": {
                "reviewed_memo": "Use E1. This memo is for route selection only and is not endpoint evidence.",
                "agent_brief": "Evidence IDs: E1. Do not treat reviewed memo evidence as endpoint proof.",
            },
        },
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "prioritization_only",
            "content_hash": "h2",
            "texts": {
                "reviewed_memo": "Use E2. Retrieval evidence guides route prioritization only.",
                "agent_brief": "Evidence IDs: E2. Evidence supports route priority only, not endpoint superiority.",
            },
        },
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "hyphenated_route_selection_context",
            "content_hash": "h3",
            "texts": {
                "reviewed_memo": "Use E3 as leakage-safe route-selection context only.",
                "agent_brief": "Evidence IDs: E3. Use small reversible probes; endpoint claims require comparable downstream runs.",
            },
        },
    ]
    traces_jsonl.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--traces-jsonl",
            str(traces_jsonl),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["pass_count"] == 3


def test_evaluate_internal_trace_quality_does_not_treat_evidence_word_as_id(tmp_path: Path) -> None:
    traces_jsonl = tmp_path / "internal_traces.jsonl"
    output_dir = tmp_path / "quality"
    rows = [
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "no_explicit_id",
            "content_hash": "h1",
            "texts": {
                "reviewed_memo": "Evidence supports route selection only, not endpoint evidence.",
                "agent_brief": "Evidence supports route priority only, not endpoint superiority.",
            },
        }
    ]
    traces_jsonl.write_text(json.dumps(rows[0], ensure_ascii=False) + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--traces-jsonl",
            str(traces_jsonl),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads((output_dir / "trace_quality_report.json").read_text(encoding="utf-8"))
    row = report["traces"][0]
    assert row["checks"]["evidence_id_preserved"] is False
    assert row["missing_checks"] == ["evidence_id_preserved"]


def test_evaluate_internal_trace_quality_uses_registry_ids_when_memo_has_no_ids(tmp_path: Path) -> None:
    traces_jsonl = tmp_path / "internal_traces.jsonl"
    output_dir = tmp_path / "quality"
    row = {
        "contract_version": "egab.internal_trace.v1",
        "trace_id": "registry_fallback",
        "content_hash": "h1",
        "registry_evidence_ids": ["E001", "E_ROUTE"],
        "texts": {
            "reviewed_memo": "Retrieval evidence guides route prioritization only.",
            "agent_brief": "Evidence IDs: E001, E_ROUTE. Evidence supports route priority only, not endpoint superiority.",
        },
    }
    traces_jsonl.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--traces-jsonl",
            str(traces_jsonl),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["pass_count"] == 1


def test_evaluate_internal_trace_quality_writes_failure_report(tmp_path: Path) -> None:
    traces_jsonl = tmp_path / "internal_traces.jsonl"
    output_dir = tmp_path / "quality"
    rows = [
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "good",
            "content_hash": "h1",
            "texts": {
                "reviewed_memo": "Use E1.\n\nClaim boundary: route priority only.",
                "agent_brief": "Evidence IDs: E1.\n\nClaim boundary: route priority only.",
            },
        },
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "missing_evidence",
            "content_hash": "h2",
            "texts": {
                "reviewed_memo": "Use E2.\n\nClaim boundary: route priority only.",
                "agent_brief": "Claim boundary: route priority only.",
            },
        },
        {
            "contract_version": "egab.internal_trace.v1",
            "trace_id": "missing_boundary",
            "content_hash": "h3",
            "texts": {
                "reviewed_memo": "Use E3.\n\nClaim boundary: route priority only.",
                "agent_brief": "Evidence IDs: E3.",
            },
        },
    ]
    traces_jsonl.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(EVAL_SCRIPT),
            "--traces-jsonl",
            str(traces_jsonl),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    failure_report = json.loads((output_dir / "trace_failure_report.json").read_text(encoding="utf-8"))
    assert failure_report["failure_count"] == 2
    assert failure_report["missing_check_counts"]["evidence_id_preserved"] == 1
    assert failure_report["missing_check_counts"]["claim_boundary_preserved"] == 1
    assert failure_report["failures_by_check"]["evidence_id_preserved"] == ["missing_evidence"]
    assert failure_report["failures_by_check"]["claim_boundary_preserved"] == ["missing_boundary"]
    failure_md = (output_dir / "trace_failure_report.md").read_text(encoding="utf-8")
    assert "missing_evidence" in failure_md
    assert "missing_boundary" in failure_md


def test_cli_trace_quality_forwards_to_quality_evaluator(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    output_dir = tmp_path / "dataset"
    report_dir = tmp_path / "quality"
    write_trace(source_root, "trace_a")
    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--source-root",
            str(source_root),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "trace-quality",
            "--traces-jsonl",
            str(output_dir / "internal_traces.jsonl"),
            "--output-dir",
            str(report_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["pass_count"] == 1


def test_replay_trace_brief_compiler_recompiles_traces_and_reports_delta(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    traces_dir = tmp_path / "traces"
    replay_dir = tmp_path / "replay"
    trace = write_trace(source_root, "trace_a")
    (trace / "agent_brief.md").write_text("# Agent Brief\n\nOld brief without IDs or boundary.\n", encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--source-root",
            str(source_root),
            "--output-dir",
            str(traces_dir),
        ],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    result = subprocess.run(
        [
            sys.executable,
            str(REPLAY_SCRIPT),
            "--traces-jsonl",
            str(traces_dir / "internal_traces.jsonl"),
            "--output-dir",
            str(replay_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["trace_count"] == 1
    assert payload["before_pass_count"] == 0
    assert payload["after_pass_count"] == 1
    report = json.loads((replay_dir / "compiler_replay_report.json").read_text(encoding="utf-8"))
    assert report["traces"][0]["before_score"] < report["traces"][0]["after_score"]
    assert (replay_dir / "compiled" / "trace_a" / "agent_brief.md").is_file()


def test_cli_trace_replay_forwards_to_replay_tool(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    traces_dir = tmp_path / "traces"
    replay_dir = tmp_path / "replay"
    write_trace(source_root, "trace_a")
    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--source-root",
            str(source_root),
            "--output-dir",
            str(traces_dir),
        ],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "trace-replay",
            "--traces-jsonl",
            str(traces_dir / "internal_traces.jsonl"),
            "--output-dir",
            str(replay_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["trace_count"] == 1
